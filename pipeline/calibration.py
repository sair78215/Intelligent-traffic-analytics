"""Pydantic configuration and calibration schemas for per-job traffic analytics."""

import json
import math
from typing import List, Literal, Optional

import cv2
import numpy as np
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

Point = List[float]


def _validate_point(pt: Point, label: str) -> Point:
    if len(pt) != 2:
        raise ValueError(f"{label} points must have exactly 2 coordinates [x, y].")
    if not (math.isfinite(pt[0]) and math.isfinite(pt[1])):
        raise ValueError(f"{label} coordinates must be finite numbers.")
    return [float(pt[0]), float(pt[1])]


class JobConfig(BaseModel):
    """Per-job optional geometry, calibration, and rule configuration."""

    roi_polygon: Optional[List[Point]] = Field(default=None, description="Active road ROI polygon (>=3 [x,y] points)")
    counting_line: Optional[List[Point]] = Field(default=None, description="Two endpoints [[x1,y1],[x2,y2]]")
    homography_src: Optional[List[Point]] = Field(default=None, description="4 image [x,y] points on the road plane")
    homography_dst: Optional[List[Point]] = Field(default=None, description="4 corresponding real-world [x,y] points in meters")
    pixels_per_meter: float = Field(default=10.0, gt=0.0, le=1000.0)
    speed_limit_kmh: float = Field(default=60.0, gt=0.0, le=250.0)
    flow_direction: Literal["DOWN", "UP", "AUTO", "ANY"] = "DOWN"
    alert_persistence_frames: int = Field(default=3, ge=1, le=30)
    min_track_age: int = Field(default=4, ge=1, le=60)
    plate_region: Literal["IN", "PH", "GENERIC"] = "IN"

    @field_validator("roi_polygon")
    @classmethod
    def check_roi(cls, val: Optional[List[Point]]) -> Optional[List[Point]]:
        if val is None:
            return None
        if len(val) < 3:
            raise ValueError("roi_polygon must contain at least 3 points.")
        return [_validate_point(p, "roi_polygon") for p in val]

    @field_validator("counting_line")
    @classmethod
    def check_line(cls, val: Optional[List[Point]]) -> Optional[List[Point]]:
        if val is None:
            return None
        if len(val) != 2:
            raise ValueError("counting_line must contain exactly 2 points [[x1, y1], [x2, y2]].")
        p1 = _validate_point(val[0], "counting_line")
        p2 = _validate_point(val[1], "counting_line")
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1.0:
            raise ValueError("counting_line endpoints must be distinct.")
        return [p1, p2]

    @model_validator(mode="after")
    def check_homography(self) -> "JobConfig":
        src, dst = self.homography_src, self.homography_dst
        if (src is None) != (dst is None):
            raise ValueError("homography_src and homography_dst must both be provided together.")
        if src is not None and dst is not None:
            if len(src) != 4 or len(dst) != 4:
                raise ValueError("homography_src and homography_dst must each contain exactly 4 points.")
            src_pts = np.array([_validate_point(p, "homography_src") for p in src], dtype=np.float32)
            dst_pts = np.array([_validate_point(p, "homography_dst") for p in dst], dtype=np.float32)
            matrix = cv2.getPerspectiveTransform(src_pts, dst_pts)
            if not np.all(np.isfinite(matrix)) or abs(float(np.linalg.det(matrix))) < 1e-12:
                raise ValueError("Homography points are degenerate or collinear.")
            self.homography_src = src_pts.tolist()
            self.homography_dst = dst_pts.tolist()
        return self


def parse_job_config(raw_json: Optional[str]) -> JobConfig:
    """Parse and validate optional JSON string into JobConfig; raises ValueError on invalid input."""
    if raw_json is None or not raw_json.strip():
        return JobConfig()
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid config_json: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError("config_json must be a JSON object.")
    try:
        return JobConfig.model_validate(data)
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Invalid configuration.")
        raise ValueError(f"Invalid config_json: {first_err}") from exc
