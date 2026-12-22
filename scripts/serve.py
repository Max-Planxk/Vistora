"""Start one Uvicorn process with an environment-configured host and port."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_ARTIFACTS = (
    "index_mappings.json", "movies.csv", "train_matrix.npz",
    "models/popularity_scores.csv", "models/content_config.json",
    "models/content_model.npz", "models/collaborative_model.npz",
    "models/matrix_factorization_model.npz",
    "evaluation/rating_metrics.csv", "evaluation/ranking_metrics.csv",
)


def get_port():
    try:
        port = int(os.getenv("PORT", "8000"))
    except ValueError as exc:
        raise ValueError("PORT must be an integer from 1 to 65535.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("PORT must be an integer from 1 to 65535.")
    return port


def missing_artifacts(data_dir):
    return [name for name in REQUIRED_ARTIFACTS
            if not (data_dir / name).is_file() or (data_dir / name).stat().st_size == 0]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start the Vistora web service.")
    parser.add_argument("--prepare-if-missing", action="store_true",
                        help="Build artifacts before serving if needed; for local containers.")
    args = parser.parse_args(argv)
    host = os.getenv("HOST", "127.0.0.1")
    try:
        port = get_port()
    except ValueError as exc:
        parser.error(str(exc))
    if os.getenv("VISTORA_REQUIRE_AUTH", "0") == "1" and len(os.getenv("VISTORA_DEMO_PASSWORD", "")) < 16:
        parser.error("Set a private VISTORA_DEMO_PASSWORD (at least 16 characters).")
    data_dir = Path(os.getenv("VISTORA_DATA_DIR") or ROOT / "datasets" / "processed").resolve()
    missing = missing_artifacts(data_dir)
    if missing and args.prepare_if_missing:
        if data_dir != (ROOT / "datasets" / "processed").resolve():
            parser.error("Automatic build only supports the default processed data path.")
        subprocess.run([sys.executable, str(ROOT / "scripts" / "bootstrap.py")],
                       cwd=ROOT, check=True)
        missing = missing_artifacts(data_dir)
    if missing:
        parser.error("Run python scripts/bootstrap.py first. Missing: " + ", ".join(missing))
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.chdir(ROOT)
    print(f"Starting Vistora on {host}:{port}", flush=True)
    # Replace the startup process so container/platform shutdown signals reach Uvicorn.
    os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "vistora.api:app",
                            "--host", host, "--port", str(port), "--workers", "1",
                            "--timeout-keep-alive", "5"])


if __name__ == "__main__":
    main()
