"""
Baseline smoke tests for Intelligent Traffic Analytics (updated for v2.0 admin-provisioned accounts).

Covers core endpoints and helpers using an isolated temporary SQLite DB and
temporary artifacts directory so the real `users.db` and `artifacts/` are untouched.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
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

    def test_01_home_page_and_meta(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("html", r.headers.get("content-type", "").lower())

        r_meta = self.client.get("/api/v1/meta")
        self.assertEqual(r_meta.status_code, 200)
        self.assertEqual(r_meta.json()["brand_name"], "TrafficLens AI")

    def test_02_public_registration_disabled_and_admin_creates_operator(self):
        # Default: public registration disabled
        r_pub = self.client.post("/register", data={"username": "smokeuser", "password": "secret", "role": "user"})
        self.assertEqual(r_pub.status_code, 403)

        # Admin logs in and provisions operator
        self.assertEqual(self.client.post("/login", data={"username": "admin", "password": self.admin_pw}).status_code, 200)
        r_create = self.client.post("/admin/users", json={"username": "smokeuser", "password": "secret", "role": "user"})
        self.assertEqual(r_create.status_code, 201)
        self.assertEqual(r_create.json()["username"], "smokeuser")
        # Duplicate rejected
        self.assertEqual(
            self.client.post("/admin/users", json={"username": "smokeuser", "password": "secret", "role": "user"}).status_code,
            400,
        )
        self.client.post("/logout")

        # Operator logs in
        r_login = self.client.post("/login", data={"username": "smokeuser", "password": "secret"})
        self.assertEqual(r_login.status_code, 200)
        self.assertEqual(r_login.json()["role"], "user")
        self.assertEqual(self.client.get("/me").json()["username"], "smokeuser")
        # Wrong password rejected
        self.assertEqual(self.client.post("/login", data={"username": "smokeuser", "password": "wrong"}).status_code, 401)
        self.client.post("/logout")

    def test_02b_legacy_register_validations_when_enabled(self):
        with patch.object(traffic_app.settings, "allow_public_registration", True):
            self.assertEqual(
                self.client.post("/register", data={"username": "ab", "password": "12", "role": "user"}).status_code, 400
            )
            self.assertEqual(
                self.client.post("/register", data={"username": "badrole", "password": "secret", "role": "superadmin"}).status_code, 400
            )
            self.assertEqual(
                self.client.post("/register", data={"username": "hacker", "password": "secret", "role": "admin"}).status_code, 403
            )

    def test_03_admin_endpoints_and_delete(self):
        self.assertEqual(self.client.post("/login", data={"username": "admin", "password": self.admin_pw}).status_code, 200)

        r_users = self.client.get("/admin/users")
        self.assertEqual(r_users.status_code, 200)
        users = r_users.json()["users"]
        admin_id = next(u["id"] for u in users if u["username"] == "admin")
        smoke_id = next(u["id"] for u in users if u["username"] == "smokeuser")

        self.assertEqual(self.client.get(f"/admin/users/{smoke_id}").status_code, 200)
        self.assertEqual(self.client.get("/admin/users/999999").status_code, 404)
        self.assertEqual(self.client.get("/admin/logs").status_code, 200)
        self.assertEqual(self.client.get("/admin/fines").status_code, 200)
        self.assertEqual(self.client.get("/admin/analytics").status_code, 200)
        self.assertEqual(self.client.get("/admin/system-health").status_code, 200)
        self.assertIn("ID,User,File", self.client.get("/admin/export-history").text)

        # Last active admin cannot be deactivated or deleted
        self.assertEqual(self.client.patch(f"/admin/users/{admin_id}", json={"is_active": False}).status_code, 400)
        self.assertEqual(self.client.delete(f"/admin/users/{admin_id}").status_code, 400)
        self.assertEqual(self.client.delete("/admin/users/999999").status_code, 404)

        # Deactivate & delete operator
        self.assertEqual(self.client.patch(f"/admin/users/{smoke_id}", json={"is_active": False}).status_code, 200)
        self.client.post("/logout")
        self.assertEqual(self.client.post("/login", data={"username": "smokeuser", "password": "secret"}).status_code, 403)

        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.assertEqual(self.client.delete(f"/admin/users/{smoke_id}").status_code, 200)
        self.client.post("/logout")

    def test_04_download_endpoints_and_overview(self):
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.assertEqual(self.client.get("/download").status_code, 404)
        self.assertEqual(self.client.get("/download-report").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/analytics/overview").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/fines").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/plates").status_code, 200)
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
        self.assertNotEqual(h1, h2)
        self.assertEqual(traffic_app.verify_password("demo123", h1), (True, False))
        self.assertEqual(traffic_app.verify_password("wrong", h1), (False, False))


if __name__ == "__main__":
    unittest.main()
