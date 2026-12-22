import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from vistora.api import create_app
from scripts.serve import get_port, missing_artifacts, REQUIRED_ARTIFACTS


class DeploymentTests(unittest.TestCase):
    def test_required_auth_fails_closed(self):
        with patch.dict(os.environ, {"VISTORA_REQUIRE_AUTH": "1", "VISTORA_DEMO_PASSWORD": ""}):
            with self.assertRaises(RuntimeError):
                create_app()

    def test_private_demo_routes(self):
        password = "test-demo-password-not-a-secret"
        with patch.dict(os.environ, {"VISTORA_REQUIRE_AUTH": "1", "VISTORA_DEMO_PASSWORD": password}):
            with TestClient(create_app()) as client:
                self.assertEqual(client.get("/health").status_code, 200)
                for route in ("/", "/discover", "/api/search?q=Star", "/docs", "/static/app.js"):
                    with self.subTest(route=route):
                        response = client.get(route)
                        self.assertEqual(response.status_code, 401)
                        self.assertIn("Basic", response.headers["www-authenticate"])
                self.assertEqual(client.get("/", auth=("vistora", "wrong-password")).status_code, 401)
                self.assertEqual(client.get("/", headers={"Authorization": "Basic invalid!"}).status_code, 401)
                response = client.get("/", auth=("vistora", password))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["cache-control"], "no-store")
                result = client.post("/api/ask", auth=("vistora", password),
                                     json={"query": "top 3 action movies"})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(len(result.json()["recommendations"]), 3)

    def test_local_mode_remains_accessible(self):
        with patch.dict(os.environ, {"VISTORA_REQUIRE_AUTH": "0", "VISTORA_DEMO_PASSWORD": ""}):
            with TestClient(create_app()) as client:
                self.assertEqual(client.get("/").status_code, 200)
                self.assertEqual(client.get("/health").status_code, 200)

    def test_port_validation(self):
        for value in ("not-a-port", "0", "65536"):
            with patch.dict(os.environ, {"PORT": value}), self.assertRaises(ValueError):
                get_port()
        with patch.dict(os.environ, {"PORT": "12345"}):
            self.assertEqual(get_port(), 12345)

    def test_missing_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(len(missing_artifacts(root)), len(REQUIRED_ARTIFACTS))
            for name in REQUIRED_ARTIFACTS:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test")
            self.assertEqual(missing_artifacts(root), [])


if __name__ == "__main__":
    unittest.main()
