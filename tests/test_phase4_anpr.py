"""
Phase 4 tests: 2-stage ANPR helpers, regional validators, Top-K buffer,
character majority voting, evidence bundles, path-traversal guard,
and fine review RBAC/state machine.

Run with:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_phase4_anpr.py -v
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient

import app as traffic_app
from pipeline.anpr import (
    TopKCropBuffer,
    compute_sharpness_score,
    majority_vote_plates,
    save_evidence_package,
    validate_plate,
)


class TestPhase4ANPRAndEvidence(unittest.TestCase):
    def setUp(self):
        self._orig_db = traffic_app.DB_PATH
        self._orig_art = traffic_app.ARTIFACTS_DIR
        self._tmpdir = tempfile.TemporaryDirectory()
        traffic_app.DB_PATH = os.path.join(self._tmpdir.name, "anpr_test.db")
        traffic_app.ARTIFACTS_DIR = (Path(self._tmpdir.name) / "artifacts").resolve()
        traffic_app.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        traffic_app.init_db()
        self.client = TestClient(traffic_app.app)
        self.admin_pw = os.getenv("INITIAL_ADMIN_PASSWORD", "admin123")

    def tearDown(self):
        traffic_app.DB_PATH = self._orig_db
        traffic_app.ARTIFACTS_DIR = self._orig_art
        self._tmpdir.cleanup()

    def test_regional_plate_validators(self):
        # Indian standard & Bharat series
        self.assertEqual(validate_plate("MH12AB1234", "IN"), "MH12AB1234")
        self.assertEqual(validate_plate("mh 1z ab 12o4", "IN"), "MH12AB1204")
        self.assertEqual(validate_plate("22BH1234AA", "IN"), "22BH1234AA")
        self.assertEqual(validate_plate("ABC1234", "IN"), "")

        # Philippines format
        self.assertEqual(validate_plate("ABC 1234", "PH"), "ABC1234")
        self.assertEqual(validate_plate("XYZ123", "PH"), "XYZ123")
        self.assertEqual(validate_plate("MH12AB1234", "PH"), "")

        # Generic alphanumeric
        self.assertEqual(validate_plate("KA05MN9988", "GENERIC"), "KA05MN9988")
        self.assertEqual(validate_plate("ABC1234", "GENERIC"), "ABC1234")
        self.assertEqual(validate_plate("ABCDEF", "GENERIC"), "")  # no digit
        self.assertEqual(validate_plate("123456", "GENERIC"), "")  # no letter

    def test_sharpness_and_topk_buffer_eviction(self):
        # Flat blurry image vs high-contrast sharp checkerboard image
        blurry = np.full((60, 140, 3), 120, dtype=np.uint8)
        sharp = np.zeros((60, 140, 3), dtype=np.uint8)
        sharp[::4, ::4] = 255
        sharp[2::4, 2::4] = 255

        s_blur = compute_sharpness_score(blurry)
        s_sharp = compute_sharpness_score(sharp)
        self.assertGreater(s_sharp, s_blur)
        self.assertEqual(compute_sharpness_score(np.zeros((5, 5, 3), dtype=np.uint8)), 0.0)

        buf = TopKCropBuffer(k=2)
        buf.add(tid=7, crop=blurry, frame_idx=1, timestamp_sec=0.1)
        # Add 3 distinct sharp crops; buffer should keep top 2 sorted desc
        mid = sharp.copy()
        mid[:30, :] = 100
        buf.add(tid=7, crop=mid, frame_idx=2, timestamp_sec=0.2)
        buf.add(tid=7, crop=sharp, frame_idx=3, timestamp_sec=0.3)

        entries = buf.get(7)
        self.assertEqual(len(entries), 2)
        self.assertGreaterEqual(entries[0]["score"], entries[1]["score"])
        self.assertEqual(entries[0]["frame_idx"], 3)

    def test_character_majority_voting(self):
        reads = [
            ("MH12AB1234", 0.80),
            ("MH12AB1234", 0.75),
            ("MH12A81234", 0.30),  # single B->8 OCR glitch
            ("BAD", 0.10),         # minority wrong length ignored
        ]
        plate, conf = majority_vote_plates(reads)
        self.assertEqual(plate, "MH12AB1234")
        self.assertGreater(conf, 0.5)
        self.assertEqual(majority_vote_plates([]), ("", 0.0))

    def test_evidence_bundle_serving_allowlist_and_rbac(self):
        # Create owner user & other user via admin
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.client.post("/admin/users", json={"username": "owner", "password": "pw123", "role": "user"})
        self.client.post("/admin/users", json={"username": "stranger", "password": "pw123", "role": "user"})
        self.client.post("/logout")

        dummy_frame = np.full((120, 200, 3), 60, dtype=np.uint8)
        dummy_veh = np.full((60, 80, 3), 100, dtype=np.uint8)
        dummy_plate = np.full((24, 60, 3), 200, dtype=np.uint8)
        ev_dir = save_evidence_package(
            traffic_app.ARTIFACTS_DIR,
            job_id="job-ev-1",
            track_id=42,
            full_frame=dummy_frame,
            vehicle_crop=dummy_veh,
            plate_crop=dummy_plate,
            metadata={"plate": "MH12AB1234", "max_speed_kmh": 78.4},
        )
        self.assertTrue((ev_dir / "frame.jpg").exists())
        self.assertTrue((ev_dir / "vehicle.jpg").exists())
        self.assertTrue((ev_dir / "plate.jpg").exists())
        self.assertTrue((ev_dir / "metadata.json").exists())

        with traffic_app.get_db() as conn:
            cur = conn.execute(
                """
                INSERT INTO fines (username, filename, track_id, vehicle_type, plate, speed_kmh, speed_limit,
                                   fine_amount, status, created_at, job_id, plate_confidence, evidence_dir)
                VALUES ('owner', 'test.mp4', 42, 'Car', 'MH12AB1234', 78.4, 60.0, 1000, 'PENDING_REVIEW',
                        '2026-12-26 15:00:00', 'job-ev-1', 0.87, ?)
                """,
                (str(ev_dir),),
            )
            fine_id = cur.lastrowid
            conn.commit()

        # Stranger gets 403
        self.client.post("/login", data={"username": "stranger", "password": "pw123"})
        self.assertEqual(self.client.get(f"/api/v1/fines/{fine_id}/evidence/plate.jpg").status_code, 403)
        # Non-admin cannot review fines
        self.assertEqual(self.client.patch(f"/admin/fines/{fine_id}", json={"status": "APPROVED"}).status_code, 403)
        self.client.post("/logout")

        # Owner CAN fetch allowed evidence assets, blocked on invalid/traversal asset
        self.client.post("/login", data={"username": "owner", "password": "pw123"})
        r_img = self.client.get(f"/api/v1/fines/{fine_id}/evidence/plate.jpg")
        self.assertEqual(r_img.status_code, 200)
        self.assertEqual(r_img.headers["content-type"], "image/jpeg")
        r_meta = self.client.get(f"/api/v1/fines/{fine_id}/evidence/metadata.json")
        self.assertEqual(r_meta.status_code, 200)
        self.assertEqual(r_meta.json()["plate"], "MH12AB1234")
        self.assertEqual(self.client.get(f"/api/v1/fines/{fine_id}/evidence/../../users.db").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/fines/{fine_id}/evidence/secret.txt").status_code, 400)
        self.client.post("/logout")

        # Admin reviews fine through valid state machine
        self.client.post("/login", data={"username": "admin", "password": self.admin_pw})
        self.assertEqual(self.client.patch(f"/admin/fines/{fine_id}", json={"status": "BOGUS"}).status_code, 400)
        # Cannot jump directly from PENDING_REVIEW -> PAID
        self.assertEqual(self.client.patch(f"/admin/fines/{fine_id}", json={"status": "PAID"}).status_code, 400)
        r_ok = self.client.patch(f"/admin/fines/{fine_id}", json={"status": "APPROVED"})
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["reviewed_by"], "admin")
        r_paid = self.client.patch(f"/admin/fines/{fine_id}", json={"status": "PAID"})
        self.assertEqual(r_paid.status_code, 200)
        # Terminal state PAID cannot transition to DISMISSED
        self.assertEqual(self.client.patch(f"/admin/fines/{fine_id}", json={"status": "DISMISSED"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
