"""Pure geometry, ROI cropping, BEV speed estimation, and directed gate helpers."""

import math
from collections import deque
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

Pt = Tuple[float, float]


def ground_point(x1: float, y1: float, x2: float, y2: float) -> Pt:
    """Bottom-center ground contact point of a bounding box."""
    return ((x1 + x2) / 2.0, float(y2))


def point_in_polygon(pt: Pt, polygon: Optional[Sequence[Sequence[float]]]) -> bool:
    """Return True if pt is inside or on the boundary of polygon (or if polygon is None)."""
    if not polygon:
        return True
    poly_np = np.array(polygon, dtype=np.float32)
    return cv2.pointPolygonTest(poly_np, (float(pt[0]), float(pt[1])), False) >= 0


def polygon_area(polygon: Optional[Sequence[Sequence[float]]]) -> float:
    """Compute polygon area in square pixels."""
    if not polygon or len(polygon) < 3:
        return 0.0
    poly_np = np.array(polygon, dtype=np.float32)
    return float(abs(cv2.contourArea(poly_np)))


def compute_roi_crop_rect(
    polygon: Optional[Sequence[Sequence[float]]],
    frame_w: int,
    frame_h: int,
    pad: int = 16,
) -> Tuple[int, int, int, int]:
    """Compute clamped bounding rectangle (x1, y1, x2, y2) covering an ROI polygon."""
    if not polygon:
        return (0, 0, frame_w, frame_h)
    xs = [p[0] for p in polygon]
    ys = [p[1] for p in polygon]
    x1 = max(0, int(math.floor(min(xs))) - pad)
    y1 = max(0, int(math.floor(min(ys))) - pad)
    x2 = min(frame_w, int(math.ceil(max(xs))) + pad)
    y2 = min(frame_h, int(math.ceil(max(ys))) + pad)
    if x2 - x1 < 32 or y2 - y1 < 32:
        return (0, 0, frame_w, frame_h)
    return (x1, y1, x2, y2)


def remap_box_to_full_frame(
    box: Sequence[float],
    offset_x: int,
    offset_y: int,
) -> Tuple[int, int, int, int]:
    """Map an ROI-cropped bounding box [x1, y1, x2, y2] back to full-frame coordinates."""
    return (
        int(round(box[0] + offset_x)),
        int(round(box[1] + offset_y)),
        int(round(box[2] + offset_x)),
        int(round(box[3] + offset_y)),
    )


class BEVSpeedEstimator:
    """
    Estimate vehicle speed in km/h using either a 4-point Bird's-Eye View
    homography (meters) or a fallback pixels-per-meter factor, with
    median sliding-window smoothing and outlier jump rejection.
    """

    def __init__(
        self,
        effective_fps: float,
        pixels_per_meter: float = 10.0,
        homography_src: Optional[Sequence[Sequence[float]]] = None,
        homography_dst: Optional[Sequence[Sequence[float]]] = None,
        window_size: int = 6,
        max_jump_kmh: float = 35.0,
        max_speed_kmh: float = 200.0,
    ) -> None:
        self.effective_fps = max(1e-3, float(effective_fps))
        self.pixels_per_meter = max(1e-3, float(pixels_per_meter))
        self.window_size = max(1, int(window_size))
        self.max_jump_kmh = float(max_jump_kmh)
        self.max_speed_kmh = float(max_speed_kmh)
        self.homography: Optional[np.ndarray] = None
        if homography_src is not None and homography_dst is not None:
            src_np = np.array(homography_src, dtype=np.float32)
            dst_np = np.array(homography_dst, dtype=np.float32)
            self.homography = cv2.getPerspectiveTransform(src_np, dst_np)

        self._prev_ground: Dict[int, Pt] = {}
        self._history: Dict[int, deque] = {}
        self._smoothed: Dict[int, float] = {}

    def project(self, pt: Pt) -> Pt:
        """Project pixel ground point to world coordinates (meters)."""
        if self.homography is None:
            return (pt[0] / self.pixels_per_meter, pt[1] / self.pixels_per_meter)
        arr = np.array([[[pt[0], pt[1]]]], dtype=np.float32)
        mapped = cv2.perspectiveTransform(arr, self.homography)[0][0]
        return (float(mapped[0]), float(mapped[1]))

    def update(self, tid: int, curr_ground: Pt) -> Tuple[float, float, float]:
        """
        Update track speed from its bottom-center ground point.
        Returns (smoothed_kmh, raw_kmh, prev_smoothed_kmh).
        """
        if tid not in self._prev_ground:
            self._prev_ground[tid] = curr_ground
            self._history[tid] = deque(maxlen=self.window_size)
            self._smoothed[tid] = 0.0
            return 0.0, 0.0, 0.0

        prev_ground = self._prev_ground[tid]
        self._prev_ground[tid] = curr_ground
        p_world = self.project(prev_ground)
        c_world = self.project(curr_ground)
        dist_m = math.hypot(c_world[0] - p_world[0], c_world[1] - p_world[1])
        raw_kmh = min(self.max_speed_kmh, dist_m * self.effective_fps * 3.6)

        prev_spd = self._smoothed.get(tid, raw_kmh)
        hist = self._history[tid]

        # Reject isolated single-frame spikes caused by bounding-box jitter
        if len(hist) >= 2 and abs(raw_kmh - prev_spd) > self.max_jump_kmh:
            clamped = prev_spd + math.copysign(self.max_jump_kmh * 0.35, raw_kmh - prev_spd)
            hist.append(max(0.0, clamped))
        else:
            hist.append(raw_kmh)

        med_spd = float(median(hist))
        smoothed = 0.65 * prev_spd + 0.35 * med_spd if len(hist) > 1 else med_spd
        self._smoothed[tid] = smoothed
        return smoothed, raw_kmh, prev_spd

    @property
    def speeds(self) -> Dict[int, float]:
        return self._smoothed


def _cross(ax: float, ay: float, bx: float, by: float) -> float:
    return ax * by - ay * bx


def _segments_intersect(p1: Pt, p2: Pt, q1: Pt, q2: Pt) -> bool:
    """Return True if closed segment p1-p2 intersects closed segment q1-q2."""
    d1 = _cross(q2[0] - q1[0], q2[1] - q1[1], p1[0] - q1[0], p1[1] - q1[1])
    d2 = _cross(q2[0] - q1[0], q2[1] - q1[1], p2[0] - q1[0], p2[1] - q1[1])
    d3 = _cross(p2[0] - p1[0], p2[1] - p1[1], q1[0] - p1[0], q1[1] - p1[1])
    d4 = _cross(p2[0] - p1[0], p2[1] - p1[1], q2[0] - p1[0], q2[1] - p1[1])
    return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and (
        (d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)
    )


class DirectedGate:
    """
    Signed cross-product counting gate.
    Each track ID is counted at most once (with hysteresis) when its motion
    segment crosses the directed gate segment A -> B.
    """

    def __init__(self, p1: Pt, p2: Pt, hysteresis_px: float = 1.5) -> None:
        self.p1 = (float(p1[0]), float(p1[1]))
        self.p2 = (float(p2[0]), float(p2[1]))
        self.length = max(1e-3, math.hypot(self.p2[0] - self.p1[0], self.p2[1] - self.p1[1]))
        self.hysteresis_px = float(hysteresis_px)
        self.crossed: Dict[int, str] = {}

    def _signed_distance(self, pt: Pt) -> float:
        return _cross(
            self.p2[0] - self.p1[0],
            self.p2[1] - self.p1[1],
            pt[0] - self.p1[0],
            pt[1] - self.p1[1],
        ) / self.length

    def check(self, tid: int, prev_pt: Pt, curr_pt: Pt) -> Optional[str]:
        if tid in self.crossed:
            return None
        d_prev = self._signed_distance(prev_pt)
        d_curr = self._signed_distance(curr_pt)
        if abs(d_prev) < self.hysteresis_px and abs(d_curr) < self.hysteresis_px:
            return None
        if not _segments_intersect(prev_pt, curr_pt, self.p1, self.p2):
            return None
        direction = "IN" if d_prev < 0 <= d_curr else "OUT"
        self.crossed[tid] = direction
        return direction

    @property
    def in_count(self) -> int:
        return sum(1 for d in self.crossed.values() if d == "IN")

    @property
    def out_count(self) -> int:
        return sum(1 for d in self.crossed.values() if d == "OUT")


def compute_congestion(
    active_boxes: Sequence[Tuple[int, int, int, int]],
    roi_area_px: float,
    mean_speed_kmh: float,
    high_count: int = 10,
    mod_count: int = 5,
) -> str:
    """
    Estimate congestion level.
    Uses ROI occupancy ratio + mean speed when ROI area is configured;
    otherwise falls back gracefully to active box count thresholds.
    """
    if roi_area_px > 0:
        box_area = sum(max(0, x2 - x1) * max(0, y2 - y1) for x1, y1, x2, y2 in active_boxes)
        occupancy = box_area / roi_area_px
        if occupancy >= 0.35 or (occupancy >= 0.18 and mean_speed_kmh < 15.0):
            return "HIGH"
        if occupancy >= 0.15 or (len(active_boxes) >= 3 and mean_speed_kmh < 25.0):
            return "MODERATE"
        return "LOW"

    count = len(active_boxes)
    if count >= high_count:
        return "HIGH"
    if count >= mod_count:
        return "MODERATE"
    return "LOW"
