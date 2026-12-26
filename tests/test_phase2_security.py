"""
Phase 2 security, RBAC, password migration, upload validation, and job isolation tests.
Updated for admin-provisioned operator accounts (`ALLOW_PUBLIC_REGISTRATION=false`).
"""

import hashlib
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

    def _create_user_as_admin(self, username: str, password: str, role: str = "user"):
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        r = self.client.post("/admin/users", json={"username": username, "password": password, "role": role})
        self.assertEqual(r.status_code, 201)
        self.client.post("/logout")
        return r.json()

    def test_unauthenticated_access_blocked_401(self):
        for path in (
            "/me", "/admin/users", "/admin/logs", "/admin/fines", "/admin/analytics",
            "/admin/export-history", "/admin/system-health", "/api/v1/jobs",
            "/api/v1/analytics/overview", "/api/v1/fines", "/api/v1/plates",
            "/download", "/download-report",
        ):
            self.assertEqual(self.client.get(path).status_code, 401, path)
        self.assertEqual(self.client.post("/detect", files={"file": ("a.mp4", b"123", "video/mp4")}).status_code, 401)
        self.assertEqual(self.client.post("/api/v1/jobs", files={"file": ("a.mp4", b"123", "video/mp4")}).status_code, 401)

    def test_public_register_blocks_signup(self):
        self.assertEqual(self.client.post("/register", data={"username": "evil", "password": "secret", "role": "admin"}).status_code, 403)
        self.assertEqual(self.client.post("/register", data={"username": "anon", "password": "secret", "role": "user"}).status_code, 403)

    def test_user_cannot_access_admin_or_other_users_job(self):
        self._create_user_as_admin("alice", "pw123")
        self._create_user_as_admin("bob", "pw123")

        self.client.post("/login", data={"username": "alice", "password": "pw123"})
        for path in ("/admin/users", "/admin/logs", "/admin/fines", "/admin/analytics", "/admin/export-history", "/admin/system-health"):
            self.assertEqual(self.client.get(path).status_code, 403, path)

        with patch.object(traffic_app, "_background_job_runner", return_value=None):
            r1 = self.client.post("/api/v1/jobs", files={"file": ("alice.mp4", b"fake-mp4-bytes", "video/mp4")})
        self.assertEqual(r1.status_code, 202)
        alice_job_id = r1.json()["job_id"]
        self.assertEqual(self.client.get(f"/api/v1/jobs/{alice_job_id}").status_code, 200)

        self.client.post("/logout")
        self.client.post("/login", data={"username": "bob", "password": "pw123"})
        self.assertEqual(self.client.get(f"/api/v1/jobs/{alice_job_id}").status_code, 403)
        self.assertEqual(self.client.get(f"/api/v1/jobs/{alice_job_id}/video").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/v1/jobs/{alice_job_id}").status_code, 403)

        self.client.post("/logout")
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.assertEqual(self.client.get(f"/api/v1/jobs/{alice_job_id}").status_code, 200)

    def test_legacy_sha256_auto_upgrades_to_scrypt(self):
        legacy_hash = hashlib.sha256(b"oldpass").hexdigest()
        with traffic_app.get_db() as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash, role, is_active, created_at) VALUES (?, ?, 'user', 1, '2026-01-01 00:00:00')",
                ("legacyuser", legacy_hash),
            )
            conn.commit()
        self.assertEqual(self.client.post("/login", data={"username": "legacyuser", "password": "oldpass"}).status_code, 200)
        with traffic_app.get_db() as conn:
            new_hash = conn.execute("SELECT password_hash FROM users WHERE username = 'legacyuser'").fetchone()[0]
        self.assertTrue(new_hash.startswith("scrypt$"))

    def test_csrf_same_origin_check_blocks_cross_origin_cookie_post(self):
        self._create_user_as_admin("csrfuser", "pw123")
        self.client.post("/login", data={"username": "csrfuser", "password": "pw123"})
        r = self.client.post(
            "/api/v1/jobs",
            headers={"Origin": "https://evil.example.com"},
            files={"file": ("x.mp4", b"data", "video/mp4")},
        )
        self.assertEqual(r.status_code, 403)

    def test_upload_validation_and_job_isolation(self):
        self._create_user_as_admin("upuser", "pw123")
        self.client.post("/login", data={"username": "upuser", "password": "pw123"})
        self.assertEqual(self.client.post("/api/v1/jobs", files={"file": ("malware.exe", b"mz", "application/octet-stream")}).status_code, 400)
        self.assertEqual(self.client.post("/api/v1/jobs", files={"file": ("empty.mp4", b"", "video/mp4")}).status_code, 400)
        with patch.object(traffic_app, "MAX_UPLOAD_BYTES", 10):
            self.assertEqual(self.client.post("/api/v1/jobs", files={"file": ("big.mp4", b"x" * 20, "video/mp4")}).status_code, 413)

        with patch.object(traffic_app, "_background_job_runner", return_value=None):
            j1 = self.client.post("/api/v1/jobs", files={"file": ("same.mp4", b"aaaa", "video/mp4")}).json()["job_id"]
            j2 = self.client.post("/api/v1/jobs", files={"file": ("same.mp4", b"bbbb", "video/mp4")}).json()["job_id"]
        self.assertNotEqual(j1, j2)
        self.assertEqual((traffic_app.ARTIFACTS_DIR / j1 / "input.mp4").read_bytes(), b"aaaa")
        self.assertEqual((traffic_app.ARTIFACTS_DIR / j2 / "input.mp4").read_bytes(), b"bbbb")

    def test_delete_user_cascades_logs_fines_jobs_and_artifacts(self):
        created = self._create_user_as_admin("delme", "pw123")
        uid = created["id"]
        self.client.post("/login", data={"username": "delme", "password": "pw123"})
        with patch.object(traffic_app, "_background_job_runner", return_value=None):
            jid = self.client.post("/api/v1/jobs", files={"file": ("clip.mp4", b"video", "video/mp4")}).json()["job_id"]
        job_dir = traffic_app.ARTIFACTS_DIR / jid
        self.assertTrue(job_dir.exists())

        with traffic_app.get_db() as conn:
            conn.execute("INSERT INTO detection_logs (username, filename, cars, motorcycles, buses, trucks, avg_speed, plates_json, created_at) VALUES ('delme', 'clip.mp4', 1, 0, 0, 0, 30.0, '{}', '2026-01-01 00:00:00')")
            conn.execute("INSERT INTO fines (username, filename, track_id, vehicle_type, plate, speed_kmh, speed_limit, fine_amount, status, created_at) VALUES ('delme', 'clip.mp4', 1, 'Car', 'MH12AB1234', 75.0, 60.0, 1000, 'UNPAID', '2026-01-01 00:00:00')")
            conn.commit()

        self.assertFalse(traffic_app._is_within_artifacts(Path(self._tmpdir.name) / "sec_test.db"))
        self.client.post("/logout")
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.assertEqual(self.client.delete(f"/admin/users/{uid}").status_code, 200)
        with traffic_app.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM users WHERE username = 'delme'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM detection_logs WHERE username = 'delme'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM fines WHERE username = 'delme'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM jobs WHERE username = 'delme'").fetchone()[0], 0)
        self.assertFalse(job_dir.exists())

    def test_delete_job_and_log_cascade_analytics(self):
        self._create_user_as_admin("opA", "pw123")
        self._create_user_as_admin("opB", "pw123")
        self.client.post("/logout")
        self.client.post("/login", data={"username": "opA", "password": "pw123"})

        with patch.object(traffic_app, "_background_job_runner", return_value=None):
            jid1 = self.client.post("/api/v1/jobs", files={"file": ("v1.mp4", b"vid1", "video/mp4")}).json()["job_id"]
            jid2 = self.client.post("/api/v1/jobs", files={"file": ("v2.mp4", b"vid2", "video/mp4")}).json()["job_id"]

        with traffic_app.get_db() as conn:
            # Linked job_id row for jid1
            conn.execute(
                "INSERT INTO detection_logs (username, filename, cars, motorcycles, buses, trucks, avg_speed, plates_json, created_at, job_id) VALUES ('opA', 'v1.mp4', 5, 2, 0, 1, 40.0, '{\"1\":\"MH12AB1234\"}', '2026-01-01 10:00:00', ?)",
                (jid1,),
            )
            conn.execute(
                "INSERT INTO fines (username, filename, track_id, vehicle_type, plate, speed_kmh, speed_limit, fine_amount, status, created_at, job_id) VALUES ('opA', 'v1.mp4', 1, 'Car', 'MH12AB1234', 75.0, 60.0, 1000, 'PENDING_REVIEW', '2026-01-01 10:00:00', ?)",
                (jid1,),
            )
            # Legacy NULL job_id row matching jid2 completed_at
            conn.execute("UPDATE jobs SET completed_at = '2026-01-01 11:00:00' WHERE id = ?", (jid2,))
            conn.execute(
                "INSERT INTO detection_logs (username, filename, cars, motorcycles, buses, trucks, avg_speed, plates_json, created_at) VALUES ('opA', 'v2.mp4', 3, 1, 0, 0, 32.0, '{}', '2026-01-01 11:00:00')"
            )
            # Orphaned legacy row with no job
            cur = conn.execute(
                "INSERT INTO detection_logs (username, filename, cars, motorcycles, buses, trucks, avg_speed, plates_json, created_at) VALUES ('opA', 'old.mp4', 4, 0, 0, 0, 28.0, '{}', '2026-01-01 09:00:00')"
            )
            orphan_log_id = cur.lastrowid
            conn.execute(
                "INSERT INTO fines (username, filename, track_id, vehicle_type, plate, speed_kmh, speed_limit, fine_amount, status, created_at) VALUES ('opA', 'old.mp4', 2, 'Car', 'MH14XY9999', 80.0, 60.0, 1000, 'PENDING_REVIEW', '2026-01-01 09:00:00')"
            )
            conn.commit()

        # Deleting jid1 cascades to detection_logs, fines, jobs, and artifacts
        res1 = self.client.delete(f"/api/v1/jobs/{jid1}")
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(res1.json()["deleted_logs"], 1)
        self.assertFalse((traffic_app.ARTIFACTS_DIR / jid1).exists())

        # Deleting jid2 cascades to legacy NULL job_id detection_log matched by completed_at
        res2 = self.client.delete(f"/api/v1/jobs/{jid2}")
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.json()["deleted_logs"], 1)

        # Other operator cannot delete opA's orphaned log
        self.client.post("/logout")
        self.client.post("/login", data={"username": "opB", "password": "pw123"})
        self.assertEqual(self.client.delete(f"/api/v1/logs/{orphan_log_id}").status_code, 403)

        # Owner can delete orphaned log, cascading matching fine and clearing overview
        self.client.post("/logout")
        self.client.post("/login", data={"username": "opA", "password": "pw123"})
        res_log = self.client.delete(f"/api/v1/logs/{orphan_log_id}")
        self.assertEqual(res_log.status_code, 200)
        self.assertEqual(self.client.delete(f"/api/v1/logs/{orphan_log_id}").status_code, 404)

        ov = self.client.get("/api/v1/analytics/overview").json()
        self.assertEqual(ov["total_analyses"], 0)
        self.assertEqual(ov["total_vehicles"], 0)
        self.assertEqual(ov["total_plates"], 0)
        self.assertEqual(ov["total_fines_records"], 0)
        self.assertEqual(self.client.get("/api/v1/logs").json()["logs"], [])
        self.assertEqual(self.client.get("/api/v1/plates").json()["plates"], [])
        self.assertEqual(self.client.get("/api/v1/fines").json()["fines"], [])

    def test_logout_invalidates_cookie_session(self):
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.assertEqual(self.client.get("/me").status_code, 200)
        self.assertEqual(self.client.post("/logout").status_code, 200)
        self.assertEqual(self.client.get("/me").status_code, 401)

    def test_index_html_security_hygiene(self):
        html = Path("index.html").read_text(encoding="utf-8")
        self.assertIn("function escapeHtml(", html)
        self.assertIn('fetch("/me"', html)
        self.assertNotIn("admin123", html)


if __name__ == "__main__":
    unittest.main()
