"""
Phase 5 tests: configuration defaults, health/readiness probes,
security/request-ID headers, admin-protected Prometheus metrics,
and packaging artifacts check.

Run with:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_phase5_ops.py -v
"""

import os
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

import app as traffic_app
from config import load_settings


class TestPhase5Ops(unittest.TestCase):
    def setUp(self):
        self._orig_db = traffic_app.DB_PATH
        self._orig_art = traffic_app.ARTIFACTS_DIR
        self._tmpdir = tempfile.TemporaryDirectory()
        traffic_app.DB_PATH = os.path.join(self._tmpdir.name, "ops_test.db")
        traffic_app.ARTIFACTS_DIR = (Path(self._tmpdir.name) / "artifacts").resolve()
        traffic_app.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        traffic_app.init_db()
        self.client = TestClient(traffic_app.app)
        self.admin_pw = os.getenv("INITIAL_ADMIN_PASSWORD", "admin123")

    def tearDown(self):
        traffic_app.DB_PATH = self._orig_db
        traffic_app.ARTIFACTS_DIR = self._orig_art
        self._tmpdir.cleanup()

    def test_config_defaults(self):
        s = load_settings(load_env_file=False)
        self.assertEqual(s.app_version, "2.0.0")
        self.assertIn(s.anpr_mode, ("v2", "legacy"))
        self.assertGreaterEqual(s.max_upload_mb, 1)

    def test_health_ready_and_security_headers(self):
        r_health = self.client.get("/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["status"], "ok")
        self.assertIn("x-request-id", r_health.headers)
        self.assertEqual(r_health.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r_health.headers.get("x-frame-options"), "DENY")

        r_ready = self.client.get("/ready")
        self.assertEqual(r_ready.status_code, 200)
        self.assertTrue(r_ready.json()["db"])
        self.assertTrue(r_ready.json()["yolo_model"])

    def test_metrics_requires_admin_and_returns_prometheus_format(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get("/metrics").status_code, 401)

        # Standard user -> 403
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.client.post("/admin/users", json={"username": "opsuser", "password": "pw123", "role": "user"})
        self.client.post("/logout")
        self.client.post("/login", data={"username": "opsuser", "password": "pw123"})
        self.assertEqual(self.client.get("/metrics").status_code, 403)
        self.client.post("/logout")

        # Admin -> 200 Prometheus text exposition
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        r = self.client.get("/metrics")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/plain", r.headers.get("content-type", ""))
        self.assertIn("traffic_http_requests_total", r.text)
        self.assertIn("traffic_jobs_completed_total", r.text)

    def test_packaging_files_exist(self):
        for path in ("config.py", ".env.example", "pyproject.toml", "Dockerfile", "docker-compose.yml", ".dockerignore", ".github/workflows/ci.yml"):
            self.assertTrue(Path(path).is_file(), f"Missing {path}")
        dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
        self.assertIn("opencv-python-headless", dockerfile)
        self.assertIn("ffmpeg", dockerfile)
        self.assertIn("USER appuser", dockerfile)


if __name__ == "__main__":
    unittest.main()
