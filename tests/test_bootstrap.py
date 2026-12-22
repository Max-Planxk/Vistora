"""Test bootstrap safety without downloading data in unit tests."""
import hashlib
import io
import ssl
from urllib.error import URLError
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import bootstrap
from scripts.run_notebook import run


class BootstrapTests(unittest.TestCase):
    def make_archive(self, directory, missing=None):
        path = Path(directory) / "test.zip"
        with ZipFile(path, "w") as z:
            for name in bootstrap.REQUIRED:
                if name != missing:
                    z.writestr("ml-100k/" + name, "sample " + name)
            z.writestr("../escaped.txt", "never extract")
        return path

    def test_extract_only_required_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = self.make_archive(tmp)
            raw = Path(tmp) / "raw"
            with patch.object(bootstrap, "ARCHIVE_MD5", bootstrap.file_md5(archive)):
                bootstrap.extract_required(archive, raw)
            self.assertEqual({p.name for p in raw.iterdir()}, set(bootstrap.REQUIRED))
            self.assertFalse((Path(tmp) / "escaped.txt").exists())

    def test_wrong_checksum_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = self.make_archive(tmp)
            raw = Path(tmp) / "raw"
            with self.assertRaises(ValueError):
                bootstrap.extract_required(archive, raw)
            self.assertFalse(raw.exists())

    def test_missing_member_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = self.make_archive(tmp, missing="u1.test")
            raw = Path(tmp) / "raw"
            raw.mkdir()
            (raw / "u.data").write_text("existing")
            with patch.object(bootstrap, "ARCHIVE_MD5", bootstrap.file_md5(archive)):
                with self.assertRaises(ValueError):
                    bootstrap.extract_required(archive, raw)
            self.assertEqual((raw / "u.data").read_text(), "existing")

    def test_existing_raw_does_not_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            for name in bootstrap.REQUIRED:
                (raw / name).write_text("present")
            with patch.object(bootstrap, "RAW", raw), patch.object(bootstrap, "download_archive") as download:
                bootstrap.ensure_dataset()
                download.assert_not_called()

    def test_download_verifies_publisher_checksum(self):
        payload = b"fixture archive payload"
        checksum = hashlib.md5(payload, usedforsecurity=False).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "download.zip"
            with patch.object(bootstrap, "ARCHIVE_MD5", checksum), patch.object(bootstrap, "urlopen", return_value=io.BytesIO(payload)) as call:
                bootstrap.download_archive(path)
            self.assertEqual(path.read_bytes(), payload)
            call.assert_called_once()
            context = call.call_args.kwargs["context"]
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)

    def test_tls_failure_uses_secure_curl_fallback(self):
        payload = b"fixture verified curl archive"
        checksum = hashlib.md5(payload, usedforsecurity=False).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "download.zip"
            def fake_curl(args, **kwargs):
                self.assertIn("--no-insecure", args)
                self.assertIn("=https", args)
                self.assertNotIn("-k", args)
                self.assertNotIn("--insecure", args)
                self.assertEqual(args[-1], bootstrap.DATA_URL)
                path.write_bytes(payload)
            error = URLError(ssl.SSLCertVerificationError("fixture verification failure"))
            with patch.object(bootstrap, "ARCHIVE_MD5", checksum), \
                 patch.object(bootstrap, "urlopen", side_effect=error), \
                 patch.object(bootstrap.shutil, "which", return_value="/usr/bin/curl"), \
                 patch.object(bootstrap.subprocess, "run", side_effect=fake_curl):
                bootstrap.download_archive(path)
            self.assertEqual(path.read_bytes(), payload)

    def test_notebook_execution_does_not_modify_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.ipynb"
            content = b'{"cells":[{"cell_type":"code","source":["x = 2\\n"]},{"cell_type":"markdown","source":["skip"]},{"cell_type":"code","source":["assert x == 2\\n"]}]}'
            path.write_bytes(content)
            run(path)
            self.assertEqual(path.read_bytes(), content)


if __name__ == "__main__":
    unittest.main()
