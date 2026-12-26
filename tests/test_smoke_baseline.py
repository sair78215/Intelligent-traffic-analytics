"""
Baseline smoke tests for Intelligent Traffic Analytics (updated for Phase 2 auth & scrypt).

Covers core endpoints and helpers using an isolated temporary SQLite DB and
temporary artifacts directory so the real `users.db` and `artifacts/` are untouched.

Run with:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_smoke_baseline.py -v
"""

import os
import tempfile
import unittest
from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient

import app as traffic_app


class TestBaselineSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db_path = traffic_app.DB_PATH
        cls._orig_artifacts = traffic_app.ARTIFACTS_DIR
        cls._tmpdir = tempfile.TemporaryDirectory()
        traffic_app.DB_PATH = os.path.join(cls._tmpdir.name, "test_users.db")
        traffic_app.ARTIFACTS_DIR = (Path(cls._tmpdir.name) / "artifacts").resolve()
        traffic_app.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        traffic_app.init_db()
        cls.client = TestClient(traffic_app.app)
        cls.admin_pw = os.getenv("INITIAL_ADMIN_PASSWORD", "admin123")

    @classmethod
    def tearDownClass(cls):
        traffic_app.DB_PATH = cls._orig_db_path
        traffic_app.ARTIFACTS_DIR = cls._orig_artifacts
        cls._tmpdir.cleanup()

    def test_01_home_page(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Intelligent Traffic Analytics System", r.text)

    def test_02_register_and_login_flow(self):
        # Register valid standard user
        r = self.client.post(
            "/register",
            data={"username": "smokeuser", "password": "secret", "role": "user"},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["username"], "smokeuser")
        self.assertEqual(r.json()["role"], "user")

        # Duplicate username rejected
        r_dup = self.client.post(
            "/register",
            data={"username": "smokeuser", "password": "secret", "role": "user"},
        )
        self.assertEqual(r_dup.status_code, 400)

        # Short credentials rejected
        r_short = self.client.post(
            "/register",
            data={"username": "ab", "password": "12", "role": "user"},
        )
        self.assertEqual(r_short.status_code, 400)

        # Invalid role rejected
        r_role = self.client.post(
            "/register",
            data={"username": "badrole", "password": "secret", "role": "superadmin"},
        )
        self.assertEqual(r_role.status_code, 400)

        # Admin role self-registration blocked (403)
        r_adm = self.client.post(
            "/register",
            data={"username": "hacker", "password": "secret", "role": "admin"},
        )
        self.assertEqual(r_adm.status_code, 403)

        # Valid login sets session cookie
        r_login = self.client.post(
            "/login",
            data={"username": "smokeuser", "password": "secret"},
        )
        self.assertEqual(r_login.status_code, 200)
        self.assertEqual(r_login.json()["role"], "user")
        self.assertEqual(self.client.get("/me").json()["username"], "smokeuser")

        # Wrong password rejected
        r_bad = self.client.post(
            "/login",
            data={"username": "smokeuser", "password": "wrong"},
        )
        self.assertEqual(r_bad.status_code, 401)
        self.client.post("/logout")

    def test_03_admin_endpoints_and_delete(self):
        # Log in as seeded admin
        r_login = self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.assertEqual(r_login.status_code, 200)

        r_users = self.client.get("/admin/users")
        self.assertEqual(r_users.status_code, 200)
        users = r_users.json()["users"]
        usernames = {u["username"] for u in users}
        self.assertIn("admin", usernames)
        self.assertIn("smokeuser", usernames)

        admin_id = next(u["id"] for u in users if u["username"] == "admin")
        smoke_id = next(u["id"] for u in users if u["username"] == "smokeuser")

        # Profile endpoint works + 404 on unknown
        r_prof = self.client.get(f"/admin/users/{smoke_id}")
        self.assertEqual(r_prof.status_code, 200)
        self.assertEqual(r_prof.json()["profile"]["username"], "smokeuser")
        self.assertEqual(self.client.get("/admin/users/999999").status_code, 404)

        # Logs, fines, analytics, export CSV
        self.assertEqual(self.client.get("/admin/logs").status_code, 200)
        self.assertEqual(self.client.get("/admin/fines").status_code, 200)
        r_analytics = self.client.get("/admin/analytics")
        self.assertEqual(r_analytics.status_code, 200)
        self.assertIn("total_videos", r_analytics.json())
        r_csv = self.client.get("/admin/export-history")
        self.assertEqual(r_csv.status_code, 200)
        self.assertIn("ID,User,File", r_csv.text)

        # Default admin cannot be deleted
        self.assertEqual(self.client.delete(f"/admin/users/{admin_id}").status_code, 400)
        # Missing user returns 404
        self.assertEqual(self.client.delete("/admin/users/999999").status_code, 404)
        # Non-admin user can be deleted
        self.assertEqual(self.client.delete(f"/admin/users/{smoke_id}").status_code, 200)
        self.client.post("/logout")

    def test_04_download_endpoints_require_completed_job(self):
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        # Fresh temp DB has no completed job yet -> clean 404 (not leaking another user's files)
        self.assertEqual(self.client.get("/download").status_code, 404)
        self.assertEqual(self.client.get("/download-report").status_code, 404)
        self.client.post("/logout")

    def test_05_clean_plate_text_helper(self):
        self.assertEqual(traffic_app.clean_plate_text("MH12AB1234"), "MH12AB1234")
        self.assertEqual(traffic_app.clean_plate_text("mh 12 ab 1234"), "MH12AB1234")
        self.assertEqual(traffic_app.clean_plate_text("DL1C1234"), "")
        self.assertEqual(traffic_app.clean_plate_text("DL01C1234"), "DL01C1234")
        self.assertEqual(traffic_app.clean_plate_text("MH1ZAB12O4"), "MH12AB1204")
        self.assertEqual(traffic_app.clean_plate_text("22BH1234AA"), "22BH1234AA")
        self.assertEqual(traffic_app.clean_plate_text("NOT-A-PLATE"), "")

    def test_06_enhance_night_frame_and_scrypt_hash(self):
        dummy = np.full((64, 64, 3), 40, dtype=np.uint8)
        out = traffic_app.enhance_night_frame(dummy)
        self.assertEqual(out.shape, dummy.shape)
        self.assertEqual(out.dtype, dummy.dtype)

        h1 = traffic_app.hash_password("demo123")
        h2 = traffic_app.hash_password("demo123")
        self.assertTrue(h1.startswith("scrypt$"))
        self.assertNotEqual(h1, h2)  # unique random salt per hash
        self.assertEqual(traffic_app.verify_password("demo123", h1), (True, False))
        self.assertEqual(traffic_app.verify_password("wrong", h1), (False, False))


if __name__ == "__main__":
    unittest.main()
