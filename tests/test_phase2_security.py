"""
Phase 2 security, RBAC, password migration, upload validation, and job isolation tests.

Run with:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_phase2_security.py -v
"""

import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

import app as traffic_app


class TestPhase2SecurityAndJobs(unittest.TestCase):
    def setUp(self):
        self._orig_db = traffic_app.DB_PATH
        self._orig_artifacts = traffic_app.ARTIFACTS_DIR
        self._tmpdir = tempfile.TemporaryDirectory()
        traffic_app.DB_PATH = os.path.join(self._tmpdir.name, "sec_test.db")
        traffic_app.ARTIFACTS_DIR = (Path(self._tmpdir.name) / "artifacts").resolve()
        traffic_app.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        traffic_app.init_db()
        self.client = TestClient(traffic_app.app)
        self.admin_pw = os.getenv("INITIAL_ADMIN_PASSWORD", "admin123")

    def tearDown(self):
        traffic_app.DB_PATH = self._orig_db
        traffic_app.ARTIFACTS_DIR = self._orig_artifacts
        self._tmpdir.cleanup()

    def test_unauthenticated_access_blocked_401(self):
        for path in ("/me", "/admin/users", "/admin/logs", "/admin/fines", "/admin/analytics", "/admin/export-history", "/api/v1/jobs", "/download", "/download-report"):
            self.assertEqual(self.client.get(path).status_code, 401, path)
        r_det = self.client.post("/detect", files={"file": ("a.mp4", b"123", "video/mp4")})
        self.assertEqual(r_det.status_code, 401)
        r_job = self.client.post("/api/v1/jobs", files={"file": ("a.mp4", b"123", "video/mp4")})
        self.assertEqual(r_job.status_code, 401)

    def test_public_register_blocks_admin_role(self):
        r = self.client.post("/register", data={"username": "evil", "password": "secret", "role": "admin"})
        self.assertEqual(r.status_code, 403)

    def test_user_cannot_access_admin_or_other_users_job(self):
        self.client.post("/register", data={"username": "alice", "password": "pw123"})
        self.client.post("/register", data={"username": "bob", "password": "pw123"})

        # Login as Alice
        self.client.post("/login", data={"username": "alice", "password": "pw123"})
        for path in ("/admin/users", "/admin/logs", "/admin/fines", "/admin/analytics", "/admin/export-history"):
            self.assertEqual(self.client.get(path).status_code, 403, path)

        # Alice creates a job (background runner mocked so no heavy video inference needed)
        with patch.object(traffic_app, "_background_job_runner", return_value=None):
            r1 = self.client.post("/api/v1/jobs", files={"file": ("alice.mp4", b"fake-mp4-bytes", "video/mp4")})
        self.assertEqual(r1.status_code, 202)
        alice_job_id = r1.json()["job_id"]
        self.assertEqual(self.client.get(f"/api/v1/jobs/{alice_job_id}").status_code, 200)

        # Bob cannot view Alice's job
        self.client.post("/logout")
        self.client.post("/login", data={"username": "bob", "password": "pw123"})
        self.assertEqual(self.client.get(f"/api/v1/jobs/{alice_job_id}").status_code, 403)
        self.assertEqual(self.client.get(f"/api/v1/jobs/{alice_job_id}/video").status_code, 403)

        # Admin CAN view Alice's job
        self.client.post("/logout")
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.assertEqual(self.client.get(f"/api/v1/jobs/{alice_job_id}").status_code, 200)

    def test_legacy_sha256_auto_upgrades_to_scrypt(self):
        legacy_hash = hashlib.sha256(b"oldpass").hexdigest()
        with traffic_app.get_db() as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, 'user', '2026-01-01 00:00:00')",
                ("legacyuser", legacy_hash),
            )
            conn.commit()

        r = self.client.post("/login", data={"username": "legacyuser", "password": "oldpass"})
        self.assertEqual(r.status_code, 200)

        with traffic_app.get_db() as conn:
            new_hash = conn.execute("SELECT password_hash FROM users WHERE username = 'legacyuser'").fetchone()[0]
        self.assertTrue(new_hash.startswith("scrypt$"))
        self.assertNotEqual(new_hash, legacy_hash)

    def test_csrf_same_origin_check_blocks_cross_origin_cookie_post(self):
        self.client.post("/register", data={"username": "csrfuser", "password": "pw123"})
        self.client.post("/login", data={"username": "csrfuser", "password": "pw123"})
        r = self.client.post(
            "/api/v1/jobs",
            headers={"Origin": "https://evil.example.com"},
            files={"file": ("x.mp4", b"data", "video/mp4")},
        )
        self.assertEqual(r.status_code, 403)

    def test_upload_validation_and_job_isolation(self):
        self.client.post("/register", data={"username": "upuser", "password": "pw123"})
        self.client.post("/login", data={"username": "upuser", "password": "pw123"})

        # Bad extension
        r_ext = self.client.post("/api/v1/jobs", files={"file": ("malware.exe", b"mz", "application/octet-stream")})
        self.assertEqual(r_ext.status_code, 400)

        # Empty file
        r_empty = self.client.post("/api/v1/jobs", files={"file": ("empty.mp4", b"", "video/mp4")})
        self.assertEqual(r_empty.status_code, 400)

        # Oversized file
        with patch.object(traffic_app, "MAX_UPLOAD_BYTES", 10):
            r_big = self.client.post("/api/v1/jobs", files={"file": ("big.mp4", b"x" * 20, "video/mp4")})
        self.assertEqual(r_big.status_code, 413)

        # Two uploads get distinct isolated UUID folders
        with patch.object(traffic_app, "_background_job_runner", return_value=None):
            j1 = self.client.post("/api/v1/jobs", files={"file": ("same.mp4", b"aaaa", "video/mp4")}).json()["job_id"]
            j2 = self.client.post("/api/v1/jobs", files={"file": ("same.mp4", b"bbbb", "video/mp4")}).json()["job_id"]
        self.assertNotEqual(j1, j2)
        self.assertEqual((traffic_app.ARTIFACTS_DIR / j1 / "input.mp4").read_bytes(), b"aaaa")
        self.assertEqual((traffic_app.ARTIFACTS_DIR / j2 / "input.mp4").read_bytes(), b"bbbb")

    def test_delete_user_cascades_logs_fines_jobs_and_artifacts(self):
        self.client.post("/register", data={"username": "delme", "password": "pw123"})
        self.client.post("/login", data={"username": "delme", "password": "pw123"})
        with patch.object(traffic_app, "_background_job_runner", return_value=None):
            jid = self.client.post("/api/v1/jobs", files={"file": ("clip.mp4", b"video", "video/mp4")}).json()["job_id"]
        job_dir = traffic_app.ARTIFACTS_DIR / jid
        self.assertTrue(job_dir.exists())

        with traffic_app.get_db() as conn:
            conn.execute(
                "INSERT INTO detection_logs (username, filename, cars, motorcycles, buses, trucks, avg_speed, plates_json, created_at) VALUES ('delme', 'clip.mp4', 1, 0, 0, 0, 30.0, '{}', '2026-01-01 00:00:00')"
            )
            conn.execute(
                "INSERT INTO fines (username, filename, track_id, vehicle_type, plate, speed_kmh, speed_limit, fine_amount, status, created_at) VALUES ('delme', 'clip.mp4', 1, 'Car', 'MH12AB1234', 75.0, 60.0, 1000, 'UNPAID', '2026-01-01 00:00:00')"
            )
            uid = conn.execute("SELECT id FROM users WHERE username = 'delme'").fetchone()[0]
            conn.commit()

        # Attempt unsafe path check
        self.assertFalse(traffic_app._is_within_artifacts(Path(self._tmpdir.name) / "sec_test.db"))
        self.assertFalse(traffic_app._is_within_artifacts(traffic_app.ARTIFACTS_DIR))

        self.client.post("/logout")
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        r_del = self.client.delete(f"/admin/users/{uid}")
        self.assertEqual(r_del.status_code, 200)

        with traffic_app.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM users WHERE username = 'delme'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM detection_logs WHERE username = 'delme'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM fines WHERE username = 'delme'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM jobs WHERE username = 'delme'").fetchone()[0], 0)
        self.assertFalse(job_dir.exists())

    def test_logout_invalidates_cookie_session(self):
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.assertEqual(self.client.get("/me").status_code, 200)
        self.assertEqual(self.client.post("/logout").status_code, 200)
        self.assertEqual(self.client.get("/me").status_code, 401)

    def test_index_html_security_hygiene(self):
        html = Path("index.html").read_text(encoding="utf-8")
        self.assertIn("function escapeHtml(", html)
        self.assertIn('fetch("/me"', html)
        self.assertIn("/api/v1/jobs", html)
        self.assertIn("<video id=\"resultVideo\"", html)
        self.assertNotIn("admin123", html)
        self.assertNotIn('id="roleField"', html)


if __name__ == "__main__":
    unittest.main()
