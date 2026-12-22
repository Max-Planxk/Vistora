"""Build Vistora's notebook artifacts reproducibly without changing notebooks.

Uses the official MovieLens 100K archive and its published checksum.
Only the five required data files are extracted, not arbitrary ZIP paths.
Notebook 02, 03 and 04 run in separate fresh Python processes.
"""
import argparse
import hashlib
from http.client import HTTPException
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from urllib.error import URLError
from zipfile import ZipFile, BadZipFile

import certifi

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "datasets" / "raw" / "ml-100k"
LOGS = ROOT / "datasets" / "processed" / "build_logs"
DATA_URL = "https://files.grouplens.org/datasets/movielens/ml-100k.zip"
# GroupLens publishes this checksum at DATA_URL + ".md5".
ARCHIVE_MD5 = "0e33842e24a9c977be4e0107933c0723"
REQUIRED = ("u.data", "u.item", "u.genre", "u1.base", "u1.test")
PIPELINE = ("02_data_preprocessing.ipynb", "03_recommendation_models.ipynb", "04_model_evaluation.ipynb")
MAX_DOWNLOAD = 10 * 1024 * 1024


def file_md5(path):
    # MD5 is used only to compare the dataset publisher's integrity checksum,
    # not for passwords, signatures or cryptographic security.
    digest = hashlib.md5(usedforsecurity=False)
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified_ssl_context():
    """Retain default verification and supplement it with OS and certifi roots."""
    context = ssl.create_default_context()
    # Python from a tool cache can have different CA paths from the OS.
    # Keep the default roots (including an explicitly configured SSL_CERT_FILE)
    # and add common Linux certificate bundles plus the maintained certifi bundle.
    paths = ("/etc/ssl/certs/ca-certificates.crt",
             "/etc/pki/tls/certs/ca-bundle.crt",
             "/etc/ssl/cert.pem", certifi.where())
    for path in dict.fromkeys(paths):
        if Path(path).is_file():
            context.load_verify_locations(cafile=path)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    return context


def validate_download(destination):
    if Path(destination).stat().st_size > MAX_DOWNLOAD:
        raise ValueError("Unexpectedly large MovieLens response.")
    if file_md5(destination) != ARCHIVE_MD5:
        raise ValueError("Downloaded archive checksum does not match GroupLens.")


def download_with_curl(destination):
    """Use curl's native trust store as a second HTTPS client, never insecure TLS."""
    curl = shutil.which("curl")
    if curl is None:
        raise RuntimeError("curl is not installed for the HTTPS fallback.")
    subprocess.run(
        [curl, "--disable", "--no-insecure", "--proto", "=https",
         "--proto-redir", "=https", "--fail", "--location", "--silent",
         "--show-error", "--connect-timeout", "15", "--max-time", "180",
         "--max-filesize", str(MAX_DOWNLOAD), "--output", str(destination), DATA_URL],
        check=True,
    )
    validate_download(destination)


def download_archive(destination):
    """Download the official archive using verified HTTPS and its checksum."""
    last = None
    for attempt in range(1, 4):
        try:
            request = Request(DATA_URL, headers={"User-Agent": "Vistora/1.0 educational MovieLens bootstrap"})
            with urlopen(request, timeout=45, context=verified_ssl_context()) as response, Path(destination).open("wb") as out:
                total = 0
                while chunk := response.read(65536):
                    total += len(chunk)
                    if total > MAX_DOWNLOAD:
                        raise ValueError("Unexpectedly large MovieLens response.")
                    out.write(chunk)
            validate_download(destination)
            return
        except (URLError, OSError, ValueError, HTTPException) as exc:
            last = exc
            print(f"Python HTTPS attempt {attempt}/3 failed: {exc}", flush=True)
            # Try a different certificate store/client before retrying the same
            # connection. Both methods still verify HTTPS and the archive checksum.
            if attempt == 1 and shutil.which("curl"):
                try:
                    print("Retrying with verified curl HTTPS and system trust…", flush=True)
                    download_with_curl(destination)
                    return
                except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as curl_error:
                    last = curl_error
                    print(f"Verified curl download failed: {curl_error}", flush=True)
            if attempt < 3:
                time.sleep(2 ** attempt)
    raise RuntimeError("Could not download MovieLens 100K securely. Download the official ZIP manually and pass --archive. Do not disable TLS verification.") from last


def extract_required(archive, raw_dir):
    """Extract explicitly named files only and verify CRCs before replacing them."""
    archive, raw_dir = Path(archive), Path(raw_dir)
    if file_md5(archive) != ARCHIVE_MD5:
        raise ValueError("Archive checksum does not match official MovieLens 100K ZIP.")
    raw_dir.mkdir(parents=True, exist_ok=True)
    # Stage before installation so a malformed ZIP cannot leave a partial dataset.
    with tempfile.TemporaryDirectory(prefix="vistora-extract-", dir=raw_dir.parent) as staging:
        staged = Path(staging)
        with ZipFile(archive) as z:
            for name in REQUIRED:
                member = "ml-100k/" + name
                try:
                    info = z.getinfo(member)
                except KeyError as exc:
                    raise ValueError(f"Archive is missing {member}") from exc
                if not 0 < info.file_size <= MAX_DOWNLOAD:
                    raise ValueError(f"Invalid size for {member}")
                with z.open(info) as source, (staged / name).open("wb") as dest:
                    shutil.copyfileobj(source, dest)
        for name in REQUIRED:
            os.replace(staged / name, raw_dir / name)


def ensure_dataset(archive=None):
    """Keep a complete existing dataset; otherwise download the official ZIP."""
    if archive is not None:
        extract_required(archive, RAW)
        print("Verified and extracted local MovieLens ZIP.", flush=True)
        return
    if all((RAW / name).is_file() and (RAW / name).stat().st_size > 0 for name in REQUIRED):
        print("Existing MovieLens files found; reusing them.", flush=True)
        return
    RAW.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vistora-download-", dir=RAW.parent) as tmp:
        path = Path(tmp) / "ml-100k.zip"
        print("Downloading MovieLens 100K from GroupLens…", flush=True)
        download_archive(path)
        extract_required(path, RAW)
    print("Official archive verified and extracted.", flush=True)


def run_notebook(filename):
    LOGS.mkdir(parents=True, exist_ok=True)
    source = ROOT / "notebooks" / filename
    log_path = LOGS / (source.stem + ".log")
    env = os.environ.copy()
    env.setdefault("OPENBLAS_NUM_THREADS", "4")
    env.setdefault("OMP_NUM_THREADS", "4")
    env["MPLBACKEND"] = "Agg"
    env.setdefault("MPLCONFIGDIR", str(LOGS / ".matplotlib"))
    print(f"Running {filename}…", flush=True)
    with log_path.open("w", encoding="utf-8") as log:
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "run_notebook.py"), str(source)],
                                cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-30:]
        print("\n".join(tail), file=sys.stderr)
        raise RuntimeError(f"{filename} failed. Full log: {log_path}")
    print(f"  PASS — {log_path.relative_to(ROOT)}", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build Vistora model and evaluation artifacts.")
    parser.add_argument("--archive", type=Path, help="Path to the original GroupLens ml-100k.zip; otherwise auto-download if needed.")
    parser.add_argument("--with-eda", action="store_true", help="Also run the exploratory notebook.")
    parser.add_argument("--skip-evaluation", action="store_true", help="Build inference artifacts only; run without this flag for current metrics.")
    args = parser.parse_args(argv)
    try:
        ensure_dataset(args.archive)
        if args.with_eda:
            run_notebook("01_data_exploration.ipynb")
        for filename in PIPELINE[:2] if args.skip_evaluation else PIPELINE:
            run_notebook(filename)
        print("\nVistora artifacts ready. Start: python -m uvicorn vistora.api:app --reload")
    except (OSError, ValueError, RuntimeError, BadZipFile) as exc:
        parser.exit(1, f"Vistora setup failed: {exc}\n")


if __name__ == "__main__":
    main()
