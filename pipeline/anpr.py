"""Pluggable 2-stage ANPR (crop/detector + Top-K sharpness buffer + consensus voting) and violation evidence."""

import json
import logging
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

logger = logging.getLogger("traffic_analytics.anpr")

TO_DIGIT = str.maketrans("OQILZSGB", "00112568")
TO_LETTER = str.maketrans("012568", "OIZSGB")

INDIAN_PLATE_RE = re.compile(r"^(?:[A-Z]{2}\d{2}[A-Z]{1,2}\d{4}|\d{2}BH\d{4}[A-Z]{1,2})$")
PH_PLATE_RE = re.compile(r"^(?:[A-Z]{3}\d{3,4}|\d{4}[A-Z]{2}|[A-Z]{2}\d{4,5})$")
GENERIC_PLATE_RE = re.compile(r"^(?=.*[A-Z])(?=.*\d)[A-Z0-9]{5,10}$")

ALLOWED_EVIDENCE_ASSETS = frozenset({"frame.jpg", "vehicle.jpg", "plate.jpg", "metadata.json"})

VALID_FINE_STATUSES = frozenset({
    "PENDING_REVIEW", "APPROVED", "UNPAID", "PAID", "DISPUTED", "DISMISSED",
})

ALLOWED_FINE_TRANSITIONS: Dict[str, frozenset] = {
    "PENDING_REVIEW": frozenset({"APPROVED", "UNPAID", "DISMISSED"}),
    "APPROVED": frozenset({"UNPAID", "PAID", "DISPUTED", "DISMISSED"}),
    "UNPAID": frozenset({"PAID", "DISPUTED", "DISMISSED"}),
    "DISPUTED": frozenset({"UNPAID", "PAID", "DISMISSED"}),
    "PAID": frozenset(),
    "DISMISSED": frozenset(),
}


def validate_plate(text: str, region: str = "IN") -> str:
    """Clean and validate OCR text according to a pluggable regional plate profile."""
    cleaned = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    if not cleaned:
        return ""
    reg = (region or "IN").upper()
    if reg == "IN":
        if len(cleaned) == 10:
            if cleaned[2:4] == "BH":
                cleaned = (
                    cleaned[:2].translate(TO_DIGIT)
                    + "BH"
                    + cleaned[4:8].translate(TO_DIGIT)
                    + cleaned[8:].translate(TO_LETTER)
                )
            else:
                cleaned = (
                    cleaned[:2].translate(TO_LETTER)
                    + cleaned[2:4].translate(TO_DIGIT)
                    + cleaned[4:6].translate(TO_LETTER)
                    + cleaned[6:].translate(TO_DIGIT)
                )
        elif len(cleaned) == 9:
            cleaned = (
                cleaned[:2].translate(TO_LETTER)
                + cleaned[2:4].translate(TO_DIGIT)
                + cleaned[4:5].translate(TO_LETTER)
                + cleaned[5:].translate(TO_DIGIT)
            )
        return cleaned if INDIAN_PLATE_RE.match(cleaned) else ""
    if reg == "PH":
        return cleaned if PH_PLATE_RE.match(cleaned) else ""
    # GENERIC fallback
    return cleaned if GENERIC_PLATE_RE.match(cleaned) else ""


def compute_sharpness_score(crop: np.ndarray) -> float:
    """Score a candidate plate crop using Laplacian variance, width, and aspect sanity."""
    if crop is None or crop.size == 0:
        return 0.0
    h, w = crop.shape[:2]
    if h < 12 or w < 24:
        return 0.0
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    size_factor = min(2.0, w / 120.0)
    return lap_var * size_factor


class TopKCropBuffer:
    """Keep the top-K sharpest candidate plate crops per track ID."""

    def __init__(self, k: int = 5) -> None:
        self.k = max(1, int(k))
        self._items: Dict[int, List[dict]] = defaultdict(list)

    def add(
        self,
        tid: int,
        crop: np.ndarray,
        frame_idx: int,
        timestamp_sec: float,
    ) -> float:
        score = compute_sharpness_score(crop)
        if score <= 0.0:
            return 0.0
        bucket = self._items[tid]
        entry = {
            "score": score,
            "crop": crop.copy(),
            "frame_idx": int(frame_idx),
            "timestamp_sec": float(timestamp_sec),
        }
        if len(bucket) < self.k:
            bucket.append(entry)
            bucket.sort(key=lambda e: e["score"], reverse=True)
        elif score > bucket[-1]["score"]:
            bucket[-1] = entry
            bucket.sort(key=lambda e: e["score"], reverse=True)
        return score

    def get(self, tid: int) -> List[dict]:
        return list(self._items.get(tid, ()))

    def best_crop(self, tid: int) -> Optional[np.ndarray]:
        bucket = self._items.get(tid)
        return bucket[0]["crop"] if bucket else None


def majority_vote_plates(reads: Sequence[Tuple[str, float]]) -> Tuple[str, float]:
    """
    Combine multiple (plate_text, confidence) OCR reads using
    confidence-weighted length selection and character-level majority voting.
    """
    valid = [(p.strip().upper(), float(c)) for p, c in reads if p and float(c) > 0.0]
    if not valid:
        return "", 0.0

    # Pick dominant length by total confidence weight
    len_weights: Dict[int, float] = defaultdict(float)
    for text, conf in valid:
        len_weights[len(text)] += conf
    target_len = max(len_weights.items(), key=lambda kv: kv[1])[0]

    filtered = [(t, c) for t, c in valid if len(t) == target_len]
    chars: List[str] = []
    pos_confs: List[float] = []
    for idx in range(target_len):
        char_weights: Counter = Counter()
        total_w = 0.0
        for text, conf in filtered:
            char_weights[text[idx]] += conf
            total_w += conf
        best_char, best_w = char_weights.most_common(1)[0]
        chars.append(best_char)
        pos_confs.append(best_w / total_w if total_w > 0 else 0.0)

    voted_plate = "".join(chars)
    mean_read_conf = sum(c for _, c in filtered) / len(filtered)
    consensus_ratio = sum(pos_confs) / len(pos_confs)
    return voted_plate, round(mean_read_conf * consensus_ratio, 3)


def _preprocess_plate_crop(crop: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    if gray.shape[1] < 180:
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    return gray


class TwoStageANPR:
    """
    Pluggable 2-stage ANPR:
      Stage 1: Optional YOLOv8/ONNX plate detector (PLATE_MODEL_PATH),
               falling back cleanly to enhanced lower-vehicle crop.
      Stage 2: Top-K sharpness buffer + OCR + character-level majority voting.
    """

    def __init__(self, plate_model_path: str = "", top_k: int = 5) -> None:
        self.plate_model = None
        self.top_k = max(1, int(top_k))
        if plate_model_path and os.path.exists(plate_model_path):
            try:
                from ultralytics import YOLO
                self.plate_model = YOLO(plate_model_path)
                logger.info("Loaded dedicated plate detector from %s", plate_model_path)
            except Exception as exc:
                logger.warning("Could not load PLATE_MODEL_PATH=%s (%s); falling back to heuristic crop.", plate_model_path, exc)

    def extract_plate_crop(self, frame: np.ndarray, x1: int, y1: int, x2: int, y2: int) -> Optional[np.ndarray]:
        fh, fw = frame.shape[:2]
        vx1, vy1 = max(0, int(x1)), max(0, int(y1))
        vx2, vy2 = min(fw, int(x2)), min(fh, int(y2))
        if (vy2 - vy1) < 35 or (vx2 - vx1) < 45:
            return None

        veh_crop = frame[vy1:vy2, vx1:vx2]
        if veh_crop.size == 0:
            return None

        if self.plate_model is not None:
            try:
                res = self.plate_model.predict(veh_crop, conf=0.25, verbose=False)[0]
                if len(res.boxes) > 0:
                    best_i = int(res.boxes.conf.argmax())
                    px1, py1, px2, py2 = map(int, res.boxes.xyxy[best_i].cpu().numpy())
                    crop = veh_crop[max(0, py1):py2, max(0, px1):px2]
                    if crop.size > 0:
                        return crop
            except Exception:
                pass

        # Fallback: lower 55% of vehicle bounding box
        top = int(vy1 + (vy2 - vy1) * 0.45)
        fallback = frame[max(0, top):vy2, vx1:vx2]
        return fallback if fallback.size > 0 else None

    def read_single_crop(self, crop: np.ndarray, ocr_reader, region: str = "IN") -> Tuple[str, float]:
        if crop is None or crop.size == 0 or ocr_reader is None:
            return "", 0.0
        gray = _preprocess_plate_crop(crop)
        results = ocr_reader.readtext(gray, detail=1, allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
        best_text, best_conf = "", 0.0
        for (_, text, conf) in results:
            cleaned = validate_plate(text, region)
            if cleaned and conf > 0.15 and conf > best_conf:
                best_text, best_conf = cleaned, float(conf)
        return best_text, best_conf

    def resolve_from_buffer(self, entries: Sequence[dict], ocr_reader, region: str = "IN") -> Tuple[str, float]:
        reads: List[Tuple[str, float]] = []
        for entry in entries:
            plate, conf = self.read_single_crop(entry["crop"], ocr_reader, region)
            if plate:
                reads.append((plate, conf))
        if not reads:
            return "", 0.0
        voted, score = majority_vote_plates(reads)
        final_plate = validate_plate(voted, region)
        return (final_plate, score) if final_plate else (reads[0][0], round(reads[0][1], 3))


def save_evidence_package(
    artifacts_dir: Path,
    job_id: str,
    track_id: int,
    full_frame: np.ndarray,
    vehicle_crop: Optional[np.ndarray],
    plate_crop: Optional[np.ndarray],
    metadata: dict,
) -> Path:
    """Persist defensible E-Challan evidence bundle under artifacts/{job_id}/evidence/{track_id}/."""
    ev_dir = artifacts_dir / job_id / "evidence" / str(int(track_id))
    ev_dir.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(ev_dir / "frame.jpg"), full_frame)
    if vehicle_crop is not None and vehicle_crop.size > 0:
        cv2.imwrite(str(ev_dir / "vehicle.jpg"), vehicle_crop)
    else:
        cv2.imwrite(str(ev_dir / "vehicle.jpg"), full_frame)
    if plate_crop is not None and plate_crop.size > 0:
        cv2.imwrite(str(ev_dir / "plate.jpg"), plate_crop)
    else:
        cv2.imwrite(str(ev_dir / "plate.jpg"), full_frame)
    with open(ev_dir / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    return ev_dir
