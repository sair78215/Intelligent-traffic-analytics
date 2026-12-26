"""
Phase 3 accuracy, calibration, geometry, directed gate, and debounced alert tests.

Run with:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_phase3_accuracy.py -v
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

import app as traffic_app
from pipeline.alerts import AlertEngine, SEVERITY_CRITICAL, SEVERITY_WARNING
from pipeline.calibration import JobConfig, parse_job_config
from pipeline.geometry import (
    BEVSpeedEstimator,
    DirectedGate,
    compute_congestion,
    compute_roi_crop_rect,
    ground_point,
    point_in_polygon,
    polygon_area,
    remap_box_to_full_frame,
)


class TestPhase3Accuracy(unittest.TestCase):
    def test_parse_job_config_defaults_and_validation(self):
        # Empty / None -> safe defaults
        default_cfg = parse_job_config(None)
        self.assertEqual(default_cfg.speed_limit_kmh, 60.0)
        self.assertEqual(default_cfg.flow_direction, "DOWN")
        self.assertIsNone(default_cfg.roi_polygon)
        self.assertEqual(parse_job_config("   ").speed_limit_kmh, 60.0)

        # Valid full config
        valid = json.dumps({
            "roi_polygon": [[0, 200], [400, 200], [400, 800], [0, 800]],
            "counting_line": [[0, 500], [400, 500]],
            "homography_src": [[100, 300], [300, 300], [380, 700], [20, 700]],
            "homography_dst": [[0, 0], [10, 0], [10, 20], [0, 20]],
            "speed_limit_kmh": 50,
            "flow_direction": "AUTO",
            "alert_persistence_frames": 4,
        })
        cfg = parse_job_config(valid)
        self.assertEqual(cfg.speed_limit_kmh, 50.0)
        self.assertEqual(cfg.flow_direction, "AUTO")

        # Invalid JSON, <3 ROI points, half homography, bad flow direction
        with self.assertRaises(ValueError):
            parse_job_config("{bad json")
        with self.assertRaises(ValueError):
            parse_job_config(json.dumps({"roi_polygon": [[0, 0], [10, 10]]}))
        with self.assertRaises(ValueError):
            parse_job_config(json.dumps({"homography_src": [[0, 0], [1, 0], [1, 1], [0, 1]]}))
        with self.assertRaises(ValueError):
            parse_job_config(json.dumps({"flow_direction": "SIDEWAYS"}))

    def test_roi_polygon_crop_and_full_frame_remap(self):
        poly = [[100, 300], [400, 300], [450, 750], [50, 750]]
        self.assertTrue(point_in_polygon((250, 500), poly))
        self.assertFalse(point_in_polygon((250, 100), poly))  # sky excluded
        self.assertTrue(point_in_polygon((10, 10), None))  # unset ROI accepts all
        self.assertGreater(polygon_area(poly), 100000)

        x1, y1, x2, y2 = compute_roi_crop_rect(poly, 478, 850, pad=10)
        self.assertEqual((x1, y1, x2, y2), (40, 290, 460, 760))
        self.assertEqual(remap_box_to_full_frame([10, 20, 60, 90], x1, y1), (50, 310, 100, 380))
        self.assertEqual(ground_point(50, 310, 100, 380), (75.0, 380.0))

    def test_bev_homography_speed_and_outlier_rejection(self):
        # Perspective trapezoid mapping to a 10m x 20m road rectangle
        src = [[100, 300], [300, 300], [400, 700], [0, 700]]
        dst = [[0, 0], [10, 0], [10, 20], [0, 20]]
        est = BEVSpeedEstimator(effective_fps=10.0, homography_src=src, homography_dst=dst)

        # Verify corners map exactly to meter coordinates
        mx, my = est.project((300, 300))
        self.assertAlmostEqual(mx, 10.0, places=2)
        self.assertAlmostEqual(my, 0.0, places=2)
        mx2, my2 = est.project((200, 700))
        self.assertAlmostEqual(mx2, 5.0, places=2)
        self.assertAlmostEqual(my2, 20.0, places=2)

        # Constant world speed: move 1m per frame at 10 fps -> 10 m/s -> 36 km/h
        fb = BEVSpeedEstimator(effective_fps=10.0, pixels_per_meter=10.0)
        for i in range(6):
            spd, _, _ = fb.update(tid=1, curr_ground=(100.0, 100.0 + i * 10.0))
        self.assertAlmostEqual(spd, 36.0, delta=0.5)

        # Single massive spike should be heavily dampened by median + jump clamp
        spd_spike, raw_spike, prev_spd = fb.update(tid=1, curr_ground=(100.0, 150.0 + 150.0))
        self.assertGreater(raw_spike, 150.0)
        self.assertLess(spd_spike - prev_spd, 15.0)

    def test_directed_gate_signed_crossing_and_single_count(self):
        gate = DirectedGate((0, 300), (400, 300))
        self.assertEqual(gate.check(1, (200, 280), (200, 320)), "IN")
        # Crossing back with same ID must NOT double count
        self.assertIsNone(gate.check(1, (200, 320), (200, 280)))
        self.assertEqual(gate.check(2, (200, 320), (200, 280)), "OUT")
        # Hovering without intersecting segment -> None
        self.assertIsNone(gate.check(3, (200, 290), (200, 298)))
        # Moving outside segment endpoints -> None
        self.assertIsNone(gate.check(4, (500, 280), (500, 320)))
        self.assertEqual(gate.in_count, 1)
        self.assertEqual(gate.out_count, 1)

        # Diagonal gate works identically
        dgate = DirectedGate((0, 0), (100, 100))
        self.assertIsNotNone(dgate.check(10, (20, 80), (80, 20)))

    def test_alert_engine_debouncing_and_parked_vehicle_suppression(self):
        eng = AlertEngine(speed_limit_kmh=60.0, flow_direction="DOWN", persistence_frames=3, min_track_age=4)

        # Parked/jittering vehicle (speed < 3 km/h) produces ZERO alerts
        for age in range(1, 20):
            eng.evaluate(tid=3, vehicle_label="Car", age=age, dx=1.0, dy=-1.0, frame_w=480, smoothed_speed=1.5, raw_speed=2.0, prev_speed=1.2)
        self.assertEqual(len(eng.alerts), 0)

        # Single-frame overspeed spike should NOT trigger debounced alert
        eng.evaluate(tid=5, vehicle_label="Car", age=5, dx=0.0, dy=10.0, frame_w=480, smoothed_speed=75.0, raw_speed=75.0, prev_speed=50.0)
        self.assertEqual(len(eng.alerts), 0)

        # Persistent overspeed across 3 frames triggers exactly once with severity
        for age in range(6, 10):
            eng.evaluate(tid=5, vehicle_label="Car", age=age, dx=0.0, dy=10.0, frame_w=480, smoothed_speed=75.0, raw_speed=75.0, prev_speed=72.0)
        spd_alerts = [a for a in eng.alerts if a["type"] == "OVERSPEED"]
        self.assertEqual(len(spd_alerts), 1)
        self.assertEqual(spd_alerts[0]["severity"], SEVERITY_WARNING)

        # Persistent wrong-way moving UP triggers CRITICAL alert
        eng.evaluate(tid=9, vehicle_label="Bus", age=5, dx=0.0, dy=-12.0, frame_w=480, smoothed_speed=30.0, raw_speed=30.0, prev_speed=30.0)
        eng.evaluate(tid=9, vehicle_label="Bus", age=6, dx=0.0, dy=-12.0, frame_w=480, smoothed_speed=30.0, raw_speed=30.0, prev_speed=30.0)
        abn = eng.evaluate(tid=9, vehicle_label="Bus", age=7, dx=0.0, dy=-12.0, frame_w=480, smoothed_speed=30.0, raw_speed=30.0, prev_speed=30.0)
        self.assertTrue(abn)
        ww = [a for a in eng.alerts if a["type"] == "WRONG-WAY DRIVING"]
        self.assertEqual(len(ww), 1)
        self.assertEqual(ww[0]["severity"], SEVERITY_CRITICAL)

        # ANY flow direction disables wrong-way alerts
        eng_any = AlertEngine(flow_direction="ANY", persistence_frames=2, min_track_age=1)
        for age in range(1, 6):
            eng_any.evaluate(tid=1, vehicle_label="Car", age=age, dx=0.0, dy=-15.0, frame_w=480, smoothed_speed=30.0, raw_speed=30.0, prev_speed=30.0)
        self.assertEqual([a for a in eng_any.alerts if a["type"] == "WRONG-WAY DRIVING"], [])

    def test_congestion_roi_occupancy_and_fallback(self):
        # Free-flowing road inside large ROI -> LOW
        boxes = [(10, 10, 60, 60), (100, 10, 150, 60)]
        self.assertEqual(compute_congestion(boxes, roi_area_px=100000.0, mean_speed_kmh=45.0), "LOW")
        # High occupancy + slow speed -> HIGH
        big_boxes = [(0, 0, 200, 200), (200, 0, 400, 200)]
        self.assertEqual(compute_congestion(big_boxes, roi_area_px=200000.0, mean_speed_kmh=10.0), "HIGH")
        # Fallback count thresholds when ROI unset (roi_area_px=0)
        self.assertEqual(compute_congestion([(0, 0, 10, 10)] * 10, roi_area_px=0.0, mean_speed_kmh=40.0), "HIGH")
        self.assertEqual(compute_congestion([(0, 0, 10, 10)] * 5, roi_area_px=0.0, mean_speed_kmh=40.0), "MODERATE")
        self.assertEqual(compute_congestion([(0, 0, 10, 10)] * 2, roi_area_px=0.0, mean_speed_kmh=40.0), "LOW")

    def test_api_rejects_invalid_config_json_with_400(self):
        orig_db = traffic_app.DB_PATH
        orig_art = traffic_app.ARTIFACTS_DIR
        with tempfile.TemporaryDirectory() as tmp:
            traffic_app.DB_PATH = os.path.join(tmp, "cfg_test.db")
            traffic_app.ARTIFACTS_DIR = (Path(tmp) / "artifacts").resolve()
            traffic_app.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
            traffic_app.init_db()
            try:
                client = TestClient(traffic_app.app)
                client.post("/login", data={"username": "admin", "password": os.getenv("INITIAL_ADMIN_PASSWORD", "admin123")})
                client.post("/admin/users", json={"username": "cfguser", "password": "pw123", "role": "user"})
                client.post("/logout")
                client.post("/login", data={"username": "cfguser", "password": "pw123"})
                r = client.post(
                    "/api/v1/jobs",
                    data={"config_json": '{"roi_polygon": [[0,0]]}'},
                    files={"file": ("clip.mp4", b"data", "video/mp4")},
                )
                self.assertEqual(r.status_code, 400)
                self.assertIn("roi_polygon", r.json()["detail"])
            finally:
                traffic_app.DB_PATH = orig_db
                traffic_app.ARTIFACTS_DIR = orig_art


if __name__ == "__main__":
    unittest.main()
