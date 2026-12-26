"""
Phase 1 unit tests for core bug fixes and rendering helpers.

Run with:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_phase1.py -v
"""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock
import cv2
import numpy as np
from ultralytics.trackers.basetrack import BaseTrack

import app as traffic_app


class TestPhase1Fixes(unittest.TestCase):
    def test_colors_bgr_no_collision_with_alert_red(self):
        for cls_id, bgr in traffic_app.COLORS.items():
            self.assertNotEqual(
                bgr,
                traffic_app.ALERT_COLOR,
                f"Class {cls_id} color collides with ALERT_COLOR",
            )
        # Motorcycle must have stronger red than blue in BGR (orange/amber, not blue)
        b, g, r = traffic_app.COLORS[3]
        self.assertGreater(r, b)

    def test_resolve_stable_class_weighted_vote(self):
        # Single high-confidence Truck overrides two tiny Car flickers
        self.assertEqual(traffic_app.resolve_stable_class({2: 0.25, 7: 0.85}), 7)
        self.assertEqual(traffic_app.resolve_stable_class({2: 1.4, 5: 0.7}), 2)

    def test_check_line_crossing_non_overlapping(self):
        line_y = 300
        self.assertEqual(traffic_app.check_line_crossing(290, 305, line_y), "IN")
        self.assertEqual(traffic_app.check_line_crossing(299, 300, line_y), "IN")
        self.assertEqual(traffic_app.check_line_crossing(300, 299, line_y), "OUT")
        self.assertEqual(traffic_app.check_line_crossing(310, 290, line_y), "OUT")
        # Hovering above or below line must never trigger crossing
        self.assertIsNone(traffic_app.check_line_crossing(290, 299, line_y))
        self.assertIsNone(traffic_app.check_line_crossing(301, 310, line_y))
        self.assertIsNone(traffic_app.check_line_crossing(300, 300, line_y))

    def test_compute_label_rect_clamps_and_avoids_overlap(self):
        occupied = []
        r1, _, _, _ = traffic_app.compute_label_rect(
            450, 200, "ID:999 Car | 65.5km/h", cv2.FONT_HERSHEY_SIMPLEX, 0.40, 1, 478, 850, occupied
        )
        # Strictly inside frame and below header bar
        self.assertGreaterEqual(r1[0], 0)
        self.assertLessEqual(r1[2], 478)
        self.assertGreaterEqual(r1[1], traffic_app.HEADER_BAR_HEIGHT + 2)
        self.assertLessEqual(r1[3], 850)

        # Second identical label should be nudged so it doesn't overlap r1
        r2, _, _, _ = traffic_app.compute_label_rect(
            450, 200, "ID:999 Car | 65.5km/h", cv2.FONT_HERSHEY_SIMPLEX, 0.40, 1, 478, 850, occupied
        )
        self.assertFalse(traffic_app._rects_overlap(r1, r2))

    def test_draw_label_pill_does_not_crash_on_edges(self):
        frame = np.zeros((200, 300, 3), dtype=np.uint8)
        occupied = []
        traffic_app.draw_label_pill(frame, "ID:123 Truck | 99.9km/h", 295, 10, traffic_app.COLORS[7], occupied)
        self.assertEqual(len(occupied), 1)
        self.assertTrue(np.any(frame > 0))

    def test_reset_tracker_resets_ids_and_calls_tracker_reset(self):
        BaseTrack._count = 742
        mock_tracker = MagicMock()
        mock_model = SimpleNamespace(
            predictor=SimpleNamespace(trackers=[mock_tracker], vid_path={"a": 1})
        )
        traffic_app.reset_tracker(mock_model)
        self.assertEqual(BaseTrack._count, 0)
        mock_tracker.reset.assert_called_once()
        self.assertEqual(mock_model.predictor.vid_path, {})

    def test_get_db_closes_on_exception(self):
        with self.assertRaises(RuntimeError):
            with traffic_app.get_db() as conn:
                conn.execute("SELECT 1")
                raise RuntimeError("boom")
        # After exit, connection must be closed (calling execute raises ProgrammingError)
        with self.assertRaises(Exception):
            conn.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
