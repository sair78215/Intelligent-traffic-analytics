import base64
import csv
import hashlib
import hmac
import io
import json
import logging
import math
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import cv2
import easyocr
import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel
from ultralytics import YOLO
from ultralytics.trackers.basetrack import BaseTrack

from config import load_settings
from pipeline.alerts import AlertEngine, SEVERITY_CRITICAL, SEVERITY_WARNING
from pipeline.anpr import (
    ALLOWED_EVIDENCE_ASSETS,
    ALLOWED_FINE_TRANSITIONS,
    TopKCropBuffer,
    TwoStageANPR,
    VALID_FINE_STATUSES,
    save_evidence_package,
    validate_plate,
)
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

settings = load_settings()


class _JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


_log_handler = logging.StreamHandler()
if settings.log_format == "json":
    _log_handler.setFormatter(_JsonLogFormatter())
else:
    _log_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logging.basicConfig(level=getattr(logging, settings.log_level, logging.INFO), handlers=[_log_handler], force=True)
logger = logging.getLogger("traffic_analytics")

app = FastAPI(title=settings.app_name, version=settings.app_version)

# Lightweight in-memory Prometheus-compatible metrics
METRICS_LOCK = threading.Lock()
METRICS = {
    "http_requests_total": 0,
    "jobs_started_total": 0,
    "jobs_completed_total": 0,
    "jobs_failed_total": 0,
    "last_job_fps": 0.0,
}


def _inc_metric(name: str, delta: float = 1.0) -> None:
    with METRICS_LOCK:
        METRICS[name] = METRICS.get(name, 0) + delta


def _set_metric(name: str, value: float) -> None:
    with METRICS_LOCK:
        METRICS[name] = value


@app.middleware("http")
async def request_id_and_metrics_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    _inc_metric("http_requests_total", 1)
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    logger.info("request method=%s path=%s status=%s ms=%s rid=%s", request.method, request.url.path, response.status_code, elapsed_ms, request_id)
    return response


# --- Paths & Environment Settings (backed by config.py) ---
DB_PATH = settings.db_path
ARTIFACTS_DIR = Path(settings.artifacts_dir).resolve()
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
MODEL_PATH = settings.model_path

if settings.app_secret_key:
    SECRET_KEY = settings.app_secret_key
else:
    # Ephemeral key for local dev; restarting the server invalidates existing sessions.
    # Set APP_SECRET_KEY in your environment (.env) to keep sessions across restarts.
    SECRET_KEY = secrets.token_urlsafe(32)
    logger.warning("APP_SECRET_KEY is not set; using an ephemeral key (restarts will log out sessions).")

COOKIE_NAME = "traffic_session"
COOKIE_SECURE = settings.cookie_secure
SESSION_TTL_SECONDS = settings.session_ttl_seconds

MAX_UPLOAD_MB = settings.max_upload_mb
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv"}

ANPR_MODE = settings.anpr_mode
ANPR_ALL_VEHICLES = settings.anpr_all_vehicles
PLATE_MODEL_PATH = settings.plate_model_path

VEHICLE_CLASSES = {1: "Bicycle", 2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck"}
# True OpenCV BGR colors; pure red (0, 0, 255) is reserved exclusively for alerts/violations.
COLORS = {
    1: (255, 220, 0),   # Bicycle: cyan-aqua
    2: (80, 200, 120),  # Car: emerald green
    3: (0, 165, 255),   # Motorcycle: amber-orange
    5: (200, 100, 255), # Bus: violet-purple
    7: (255, 180, 60),  # Truck: sky-slate blue
}
ALERT_COLOR = (0, 0, 255)  # Red: overspeed, fined, or abnormal driving only

FINE_AMOUNTS = {1: 1000, 2: 1000, 3: 1000, 5: 2000, 7: 2000}

# Balanced settings: accurate bike/scooter detection + faster CPU processing
FRAME_SKIP = 2
PROCESS_WIDTH = 960
MAX_OCR_TRIES = 1
PIXELS_PER_METER = 10.0
OVERSPEED_THRESHOLD = 60.0
CONGESTION_HIGH_THRESHOLD = 10
CONGESTION_MOD_THRESHOLD = 5
NIGHT_BRIGHTNESS_THRESHOLD = 85

NORMAL_FLOW_DIRECTION = "DOWN"
RAPID_ACCEL_THRESHOLD = 25.0
ZIGZAG_MIN_DX = 6.0
ZIGZAG_REVERSALS = 3
MIN_TRACK_AGE_FOR_ALERTS = 3
MIN_MOVING_SPEED_FOR_ACCEL = 3.0
COMPACT_LABEL_BOX_HEIGHT = 45
HEADER_BAR_HEIGHT = 34

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

MODEL_LOCK = threading.Lock()

print("Loading EasyOCR reader for number plates...")
ocr_reader = easyocr.Reader(["en"], gpu=False)

print("Loading YOLO model...")
model = YOLO(MODEL_PATH)

anpr_engine = TwoStageANPR(plate_model_path=PLATE_MODEL_PATH, top_k=5)


# --- Database & Security Helpers ---
@contextmanager
def get_db():
    """Open a SQLite connection in WAL mode with foreign keys enabled, always closing on exit."""
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn
    finally:
        conn.close()


def hash_password(password: str) -> str:
    """Hash a password with salted scrypt (Python stdlib)."""
    salt = os.urandom(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> tuple[bool, bool]:
    """
    Verify password against stored hash.
    Returns (is_valid, needs_upgrade_to_scrypt).
    Supports legacy 64-char hex SHA-256 hashes for seamless auto-migration on login.
    """
    if not stored_hash:
        return False, False
    if stored_hash.startswith("scrypt$"):
        parts = stored_hash.split("$")
        if len(parts) != 6:
            return False, False
        try:
            n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
            salt = bytes.fromhex(parts[4])
            expected = bytes.fromhex(parts[5])
            derived = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=n,
                r=r,
                p=p,
                dklen=len(expected),
            )
            return hmac.compare_digest(derived, expected), False
        except (ValueError, TypeError):
            return False, False
    if _HEX64_RE.match(stored_hash):
        legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
        ok = hmac.compare_digest(legacy, stored_hash)
        return ok, ok
    return False, False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_session_token(user_id: int, username: str, role: str) -> str:
    """Create an HMAC-SHA256 signed session token with expiry."""
    payload = {
        "uid": int(user_id),
        "username": username,
        "role": role,
        "exp": int(time.time()) + SESSION_TTL_SECONDS,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(SECRET_KEY.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def decode_session_token(token: str) -> Optional[dict]:
    """Validate signature and expiration; return payload dict or None."""
    if not token or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    payload_b64, sig_b64 = parts
    expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    try:
        given_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, given_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def _extract_auth_token(request: Request) -> tuple[Optional[str], bool]:
    """Return (token, used_cookie). Bearer header takes precedence over cookie."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip(), False
    cookie_token = request.cookies.get(COOKIE_NAME)
    if cookie_token:
        return cookie_token, True
    return None, False


def _enforce_same_origin(request: Request) -> None:
    """Reject cross-origin state-changing requests authenticated via cookie."""
    if request.method.upper() not in ("POST", "PUT", "PATCH", "DELETE"):
        return
    origin = request.headers.get("origin")
    if not origin:
        return
    parsed = urlparse(origin)
    origin_netloc = (parsed.netloc or "").lower()
    request_host = (request.headers.get("host") or "").lower()
    if not origin_netloc or origin_netloc != request_host:
        raise HTTPException(status_code=403, detail="Cross-origin request blocked.")


def require_user(request: Request) -> dict:
    """FastAPI dependency returning the authenticated user row from DB."""
    token, used_cookie = _extract_auth_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")
    payload = decode_session_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    if used_cookie:
        _enforce_same_origin(request)
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT id, username, role FROM users WHERE id = ?", (payload["uid"],))
        row = c.fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Account no longer exists.")
    return {"id": row[0], "username": row[1], "role": row[2]}


def require_admin(user: dict = Depends(require_user)) -> dict:
    """FastAPI dependency ensuring the authenticated user has admin role."""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return user


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=SESSION_TTL_SECONDS,
        path="/",
    )


def _is_within_artifacts(target: Path) -> bool:
    """Verify target path resolves strictly inside ARTIFACTS_DIR (prevents path traversal)."""
    base = ARTIFACTS_DIR.resolve()
    resolved = target.resolve()
    try:
        resolved.relative_to(base)
        return resolved != base
    except ValueError:
        return False


def safe_delete_job_dir(job_id: str) -> None:
    """Safely remove an isolated job folder strictly inside ARTIFACTS_DIR."""
    if not job_id or "/" in job_id or "\\" in job_id or ".." in job_id:
        return
    target = ARTIFACTS_DIR / job_id
    if target.exists() and _is_within_artifacts(target):
        shutil.rmtree(target, ignore_errors=True)


def save_validated_upload(upload: UploadFile, dest_path: Path) -> int:
    """Validate extension, non-empty content, and max size before writing strictly to dest_path."""
    raw_name = upload.filename or ""
    ext = Path(raw_name).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        allowed_str = ", ".join(sorted(ALLOWED_VIDEO_EXTENSIONS))
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: {allowed_str}")

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    total_bytes = 0
    chunk_size = 1024 * 1024  # 1 MB
    try:
        with open(dest_path, "wb") as out_f:
            while True:
                chunk = upload.file.read(chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail=f"File exceeds maximum size limit of {MAX_UPLOAD_MB} MB.")
                out_f.write(chunk)
    except HTTPException:
        if dest_path.exists():
            dest_path.unlink(missing_ok=True)
        raise

    if total_bytes == 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    return total_bytes


# --- Database Initialization ---
def init_db():
    with get_db() as conn:
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'admin')),
                created_at TEXT NOT NULL
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS detection_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                filename TEXT NOT NULL,
                cars INTEGER,
                motorcycles INTEGER,
                buses INTEGER,
                trucks INTEGER,
                avg_speed REAL,
                plates_json TEXT,
                created_at TEXT NOT NULL
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS fines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                filename TEXT NOT NULL,
                track_id INTEGER,
                vehicle_type TEXT,
                plate TEXT NOT NULL,
                speed_kmh REAL,
                speed_limit REAL,
                fine_amount INTEGER,
                status TEXT DEFAULT 'UNPAID',
                created_at TEXT NOT NULL
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                user_id INTEGER,
                username TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                status TEXT NOT NULL,
                progress INTEGER DEFAULT 0,
                stage TEXT DEFAULT 'QUEUED',
                error_message TEXT,
                summary_json TEXT,
                input_path TEXT,
                output_path TEXT,
                report_path TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT
            )
        """)
        new_cols = [
            ("entries", "INTEGER DEFAULT 0"),
            ("exits", "INTEGER DEFAULT 0"),
            ("congestion_level", "TEXT DEFAULT 'LOW'"),
            ("lighting_mode", "TEXT DEFAULT 'DAY'"),
            ("duplicate_count", "INTEGER DEFAULT 0"),
            ("alerts_json", "TEXT DEFAULT '[]'"),
            ("total_fines", "INTEGER DEFAULT 0"),
        ]
        for col_name, col_def in new_cols:
            try:
                c.execute(f"ALTER TABLE detection_logs ADD COLUMN {col_name} {col_def}")
            except sqlite3.OperationalError:
                pass

        # Additive migrations for jobs & fines tables
        try:
            c.execute("ALTER TABLE jobs ADD COLUMN config_json TEXT")
        except sqlite3.OperationalError:
            pass
        fine_new_cols = [
            ("job_id", "TEXT"),
            ("plate_confidence", "REAL DEFAULT 0.0"),
            ("evidence_dir", "TEXT"),
            ("reviewed_by", "TEXT"),
            ("reviewed_at", "TEXT"),
        ]
        for col_name, col_def in fine_new_cols:
            try:
                c.execute(f"ALTER TABLE fines ADD COLUMN {col_name} {col_def}")
            except sqlite3.OperationalError:
                pass

        # Performance indexes (additive, idempotent)
        c.execute("CREATE INDEX IF NOT EXISTS idx_logs_user_date ON detection_logs(username, created_at)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_fines_plate_status ON fines(plate, status)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_user_date ON jobs(user_id, created_at)")

        c.execute("SELECT id FROM users WHERE username = 'admin'")
        if not c.fetchone():
            init_pw = os.getenv("INITIAL_ADMIN_PASSWORD")
            if not init_pw:
                init_pw = "admin123"
                logger.warning("INITIAL_ADMIN_PASSWORD not set; seeded default admin account with fallback password.")
            c.execute(
                "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
                ("admin", hash_password(init_pw), "admin", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
        conn.commit()


init_db()


# --- Computer Vision & Rendering Helpers (Phase 1) ---
def reset_tracker(yolo_model) -> None:
    """Reset ByteTrack state and global Track ID counter for deterministic per-video runs."""
    predictor = getattr(yolo_model, "predictor", None)
    if predictor is not None:
        trackers = getattr(predictor, "trackers", None)
        if trackers:
            for tracker in trackers:
                if hasattr(tracker, "reset"):
                    tracker.reset()
        if hasattr(predictor, "vid_path"):
            predictor.vid_path = {}
    if hasattr(BaseTrack, "reset_id"):
        BaseTrack.reset_id()


def resolve_stable_class(votes: dict[int, float]) -> int:
    """Return the class ID with the highest accumulated detection confidence."""
    return max(votes.items(), key=lambda kv: kv[1])[0]


def check_line_crossing(prev_y: float, curr_y: float, line_y: int):
    """Non-overlapping directed crossing check across a horizontal counting line."""
    if prev_y < line_y <= curr_y:
        return "IN"
    if prev_y >= line_y > curr_y:
        return "OUT"
    return None


def _rects_overlap(a, b) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def compute_label_rect(x1, y1, text, font, font_scale, thickness, frame_w, frame_h, occupied_rects, min_y=HEADER_BAR_HEIGHT + 2):
    """Compute a clamped, collision-avoiding pill rectangle (lx1, ly1, lx2, ly2) for a label."""
    (tw, th), baseline = cv2.getTextSize(text, font, font_scale, thickness)
    pad_x, pad_y = 4, 3
    box_w = tw + pad_x * 2
    box_h = th + baseline + pad_y * 2

    lx1 = max(0, min(x1, max(0, frame_w - box_w)))
    lx2 = min(frame_w, lx1 + box_w)
    ly2 = max(min_y + box_h, min(y1 - 2, frame_h))
    ly1 = ly2 - box_h

    step = box_h + 2
    for _ in range(8):
        candidate = (lx1, ly1, lx2, ly2)
        if not any(_rects_overlap(candidate, r) for r in occupied_rects):
            break
        if ly1 - step >= min_y:
            ly1 -= step
            ly2 -= step
        elif ly2 + step <= frame_h:
            ly1 += step
            ly2 += step
        else:
            break

    rect = (int(lx1), int(ly1), int(lx2), int(ly2))
    occupied_rects.append(rect)
    return rect, pad_x, pad_y, baseline


def draw_label_pill(frame, text, x1, y1, accent_color, occupied_rects, font=cv2.FONT_HERSHEY_SIMPLEX, font_scale=0.40, thickness=1):
    """Draw a high-contrast dark pill label clamped inside frame bounds."""
    frame_h, frame_w = frame.shape[:2]
    (lx1, ly1, lx2, ly2), pad_x, pad_y, baseline = compute_label_rect(
        x1, y1, text, font, font_scale, thickness, frame_w, frame_h, occupied_rects
    )
    cv2.rectangle(frame, (lx1, ly1), (lx2, ly2), (15, 23, 42), -1)
    cv2.rectangle(frame, (lx1, ly1), (lx2, ly2), accent_color, 1)
    text_org = (lx1 + pad_x, ly2 - pad_y - baseline)
    cv2.putText(frame, text, text_org, font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)


def transcode_to_h264(video_path: str) -> bool:
    """Transcode MP4 to browser-friendly H.264 (+faststart) when ffmpeg is available."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    tmp_path = f"{video_path}.h264.mp4"
    try:
        subprocess.run(
            [
                ffmpeg, "-y", "-loglevel", "error", "-i", video_path,
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-crf", "23", "-preset", "veryfast",
                "-movflags", "+faststart", tmp_path,
            ],
            check=True,
        )
        os.replace(tmp_path, video_path)
        return True
    except (subprocess.SubprocessError, OSError):
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return False


def enhance_night_frame(frame):
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    cl = clahe.apply(l)
    return cv2.cvtColor(cv2.merge((cl, a, b)), cv2.COLOR_LAB2BGR)


def clean_plate_text(text: str, region: str = "IN") -> str:
    return validate_plate(text, region)


def read_plate_from_vehicle(frame, x1, y1, x2, y2):
    if (y2 - y1) < 35 or (x2 - x1) < 45:
        return ""
    crop = frame[max(0, int(y1 + (y2 - y1) * 0.45)):y2, max(0, x1):x2]
    if crop.size == 0:
        return ""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    if gray.shape[1] < 160:
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    results = ocr_reader.readtext(gray, detail=1, allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
    best_text, best_conf = "", 0.0
    for (_, text, conf) in results:
        cleaned = clean_plate_text(text)
        if cleaned and conf > 0.15 and conf > best_conf:
            best_text, best_conf = cleaned, conf
    return best_text


# --- Job Persistence & Pipeline ---
def _update_job(job_id: str, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    vals = list(fields.values()) + [job_id]
    with get_db() as conn:
        conn.execute(f"UPDATE jobs SET {cols} WHERE id = ?", vals)
        conn.commit()


def _create_job_record(user: dict, upload: UploadFile, config_json: Optional[str] = None) -> tuple[str, Path, Path, Path, str, JobConfig]:
    try:
        job_config = parse_job_config(config_json)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    job_id = str(uuid.uuid4())
    job_dir = ARTIFACTS_DIR / job_id
    input_path = job_dir / "input.mp4"
    output_path = job_dir / "output.mp4"
    report_path = job_dir / "report.csv"
    original_filename = Path(upload.filename or "video.mp4").name

    save_validated_upload(upload, input_path)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO jobs (id, user_id, username, original_filename, status, progress, stage,
                              config_json, input_path, output_path, report_path, created_at)
            VALUES (?, ?, ?, ?, 'QUEUED', 0, 'Queued for processing', ?, ?, ?, ?, ?)
            """,
            (
                job_id, user["id"], user["username"], original_filename,
                job_config.model_dump_json(), str(input_path), str(output_path), str(report_path), now_str,
            ),
        )
        conn.commit()
    return job_id, input_path, output_path, report_path, original_filename, job_config


def run_video_job(
    job_id: str,
    input_path: Path,
    output_path: Path,
    report_path: Path,
    original_filename: str,
    username: str,
    job_config: Optional[JobConfig] = None,
) -> dict:
    """Process a single isolated video job with calibration, ROI, BEV speed, and debounced alerts."""
    cfg = job_config or JobConfig()
    speed_limit = cfg.speed_limit_kmh
    job_t0 = time.perf_counter()
    _inc_metric("jobs_started_total", 1)
    _update_job(job_id, status="RUNNING", progress=2, stage="Opening video", started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    cap = None
    out = None
    try:
        cap = cv2.VideoCapture(str(input_path))
        if not cap.isOpened():
            _update_job(job_id, status="FAILED", progress=0, stage="Failed", error_message="Could not open uploaded video file.", completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            raise ValueError("Could not open uploaded video file.")

        orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_raw_frames = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1)
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        if orig_w > PROCESS_WIDTH:
            w, h = PROCESS_WIDTH, int(orig_h * (PROCESS_WIDTH / orig_w))
        else:
            w, h = orig_w, orig_h

        effective_fps = fps / FRAME_SKIP
        out = cv2.VideoWriter(str(output_path), cv2.VideoWriter_fourcc(*"mp4v"), effective_fps, (w, h))

        # Geometry, ROI cropping, BEV speed estimator, directed gate & debounced alert engine
        roi_poly = cfg.roi_polygon
        roi_area_px = polygon_area(roi_poly)
        roi_x1, roi_y1, roi_x2, roi_y2 = compute_roi_crop_rect(roi_poly, w, h)
        roi_poly_np = np.array(roi_poly, dtype=np.int32) if roi_poly else None

        if cfg.counting_line:
            gate_p1 = tuple(cfg.counting_line[0])
            gate_p2 = tuple(cfg.counting_line[1])
        else:
            default_line_y = int(h * 0.55)
            gate_p1 = (0.0, float(default_line_y))
            gate_p2 = (float(w), float(default_line_y))

        speed_estimator = BEVSpeedEstimator(
            effective_fps=effective_fps,
            pixels_per_meter=cfg.pixels_per_meter,
            homography_src=cfg.homography_src,
            homography_dst=cfg.homography_dst,
        )
        gate = DirectedGate(gate_p1, gate_p2)
        alert_engine = AlertEngine(
            speed_limit_kmh=speed_limit,
            flow_direction=cfg.flow_direction,
            persistence_frames=cfg.alert_persistence_frames,
            min_track_age=cfg.min_track_age,
            rapid_accel_delta_kmh=RAPID_ACCEL_THRESHOLD,
            zigzag_min_dx=ZIGZAG_MIN_DX,
            zigzag_reversals=ZIGZAG_REVERSALS,
        )

        track_class_votes = {}
        track_ages = {}
        prev_ground_pts = {}
        vehicle_max_speed = {}
        vehicle_plates, vehicle_plate_confs, plate_owner, ocr_attempts = {}, {}, {}, {}
        crop_buffer = TopKCropBuffer(k=5)
        best_snapshots = {}  # tid -> (score, full_frame, vehicle_crop, frame_idx, timestamp_sec)
        fined_tids = {}
        fines_list = []
        duplicate_events = []
        peak_frame_vehicles, night_frames, raw_frame_idx, frames_processed = 0, 0, 0, 0
        peak_congestion = "LOW"
        congestion_rank = {"LOW": 0, "MODERATE": 1, "HIGH": 2}
        use_anpr_v2 = ANPR_MODE == "v2"
        default_fine_status = "PENDING_REVIEW" if use_anpr_v2 else "UNPAID"

        def maybe_issue_fine(tid, cls_id, speed_now, frame_ref, vx1, vy1, vx2, vy2):
            if tid in fined_tids:
                return
            max_spd = max(vehicle_max_speed.get(tid, 0.0), speed_now)
            vehicle_max_speed[tid] = max_spd
            if max_spd > speed_limit and tid in vehicle_plates:
                plate = vehicle_plates[tid]
                plate_conf = round(float(vehicle_plate_confs.get(tid, 0.0)), 3)
                amount = FINE_AMOUNTS.get(cls_id, 1000)
                fined_tids[tid] = amount

                ev_dir_str = None
                try:
                    snap = best_snapshots.get(tid)
                    ev_frame = snap[1] if snap else frame_ref
                    ev_veh = snap[2] if snap else frame_ref[max(0, vy1):vy2, max(0, vx1):vx2]
                    ev_plate = crop_buffer.best_crop(tid) if use_anpr_v2 else None
                    ev_fidx = snap[3] if snap else raw_frame_idx
                    ev_ts = snap[4] if snap else round(raw_frame_idx / max(fps, 1e-3), 2)
                    ev_meta = {
                        "job_id": job_id,
                        "track_id": tid,
                        "vehicle_type": VEHICLE_CLASSES[cls_id],
                        "plate": plate,
                        "plate_confidence": plate_conf,
                        "plate_region": cfg.plate_region,
                        "max_speed_kmh": round(max_spd, 1),
                        "speed_limit_kmh": speed_limit,
                        "fine_amount": amount,
                        "frame_idx": ev_fidx,
                        "timestamp_sec": ev_ts,
                        "anpr_mode": ANPR_MODE,
                    }
                    ev_path = save_evidence_package(
                        ARTIFACTS_DIR, job_id, tid, ev_frame, ev_veh, ev_plate, ev_meta
                    )
                    ev_dir_str = str(ev_path)
                except Exception as exc:
                    logger.warning("Could not save evidence for job %s track %s: %s", job_id, tid, exc)

                fines_list.append({
                    "track_id": tid,
                    "vehicle_type": VEHICLE_CLASSES[cls_id],
                    "plate": plate,
                    "plate_confidence": plate_conf,
                    "speed_kmh": round(max_spd, 1),
                    "speed_limit": speed_limit,
                    "fine_amount": amount,
                    "status": default_fine_status,
                    "evidence_dir": ev_dir_str,
                })
                alert_engine.add_alert(
                    f"fine_{tid}",
                    "E-CHALLAN ISSUED",
                    f"Plate {plate} ({VEHICLE_CLASSES[cls_id]}, ID {tid}) fined Rs.{amount} for {max_spd:.1f} km/h.",
                    SEVERITY_CRITICAL,
                )

        _update_job(job_id, progress=5, stage="Waiting for AI engine")
        with MODEL_LOCK:
            reset_tracker(model)
            _update_job(job_id, progress=8, stage="Analyzing video frames")
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                raw_frame_idx += 1
                if raw_frame_idx % FRAME_SKIP != 0:
                    continue
                frames_processed += 1
                if orig_w > PROCESS_WIDTH:
                    frame = cv2.resize(frame, (w, h))

                is_night = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).mean() < NIGHT_BRIGHTNESS_THRESHOLD
                if is_night:
                    night_frames += 1
                    frame = enhance_night_frame(frame)

                # Crop inference to ROI bounding box when ROI is configured (improves small-bike recall)
                infer_frame = frame[roi_y1:roi_y2, roi_x1:roi_x2] if roi_poly else frame
                results = model.track(
                    infer_frame, persist=True, tracker="bytetrack_bikes.yaml",
                    imgsz=640, conf=0.07, iou=0.45, classes=[1, 2, 3, 5, 7], verbose=False,
                )[0]

                active_boxes = []
                frame_speeds = []
                occupied_rects = []
                if roi_poly_np is not None:
                    cv2.polylines(frame, [roi_poly_np], isClosed=True, color=(56, 189, 248), thickness=2)
                cv2.line(frame, (int(gate_p1[0]), int(gate_p1[1])), (int(gate_p2[0]), int(gate_p2[1])), (0, 255, 255), 2)

                if results.boxes.id is not None:
                    boxes = results.boxes.xyxy.cpu().numpy()
                    ids = results.boxes.id.int().cpu().numpy()
                    clss = results.boxes.cls.int().cpu().numpy()
                    confs = results.boxes.conf.cpu().numpy() if results.boxes.conf is not None else [1.0] * len(ids)

                    for box, track_id, cls_id, det_conf in zip(boxes, ids, clss, confs):
                        # Always remap ROI-cropped box back to full-frame coordinates first
                        x1, y1, x2, y2 = remap_box_to_full_frame(box, roi_x1, roi_y1) if roi_poly else map(int, box)
                        g_pt = ground_point(x1, y1, x2, y2)
                        if not point_in_polygon(g_pt, roi_poly):
                            continue

                        tid = int(track_id)
                        cls_int = int(cls_id)
                        votes = track_class_votes.setdefault(tid, {})
                        votes[cls_int] = votes.get(cls_int, 0.0) + float(det_conf)
                        stable_cls = resolve_stable_class(votes)
                        track_ages[tid] = track_ages.get(tid, 0) + 1
                        age = track_ages[tid]
                        active_boxes.append((x1, y1, x2, y2))

                        speed_kmh, raw_speed, prev_spd = speed_estimator.update(tid, g_pt)
                        if speed_kmh > 0:
                            frame_speeds.append(speed_kmh)

                        is_abnormal = False
                        if tid in prev_ground_pts:
                            pg = prev_ground_pts[tid]
                            dx, dy = g_pt[0] - pg[0], g_pt[1] - pg[1]
                            is_abnormal = alert_engine.evaluate(
                                tid=tid,
                                vehicle_label=VEHICLE_CLASSES[stable_cls],
                                age=age,
                                dx=dx,
                                dy=dy,
                                frame_w=w,
                                smoothed_speed=speed_kmh,
                                raw_speed=raw_speed,
                                prev_speed=prev_spd,
                            )
                            gate.check(tid, pg, g_pt)
                        prev_ground_pts[tid] = g_pt

                        if use_anpr_v2:
                            # Cheap sharpness scoring for Top-K buffer (OCR itself is gated below for CPU speed)
                            p_crop = anpr_engine.extract_plate_crop(frame, x1, y1, x2, y2)
                            if p_crop is not None:
                                ts_sec = round(raw_frame_idx / max(fps, 1e-3), 2)
                                score = crop_buffer.add(tid, p_crop, raw_frame_idx, ts_sec)
                                if score > 0 and (tid not in best_snapshots or score > best_snapshots[tid][0]):
                                    best_snapshots[tid] = (
                                        score,
                                        frame.copy(),
                                        frame[max(0, y1):y2, max(0, x1):x2].copy(),
                                        raw_frame_idx,
                                        ts_sec,
                                    )

                        tries = ocr_attempts.get(tid, 0)
                        should_ocr = (
                            tid not in vehicle_plates
                            and age >= cfg.min_track_age
                            and (ANPR_ALL_VEHICLES or speed_kmh > speed_limit)
                        )
                        if use_anpr_v2:
                            entries = crop_buffer.get(tid)
                            if should_ocr and entries and tries < 2 and (len(entries) >= 3 or age >= cfg.min_track_age + 2):
                                ocr_attempts[tid] = tries + 1
                                plate, p_conf = anpr_engine.resolve_from_buffer(entries, ocr_reader, cfg.plate_region)
                                if plate:
                                    vehicle_plates[tid] = plate
                                    vehicle_plate_confs[tid] = p_conf
                                    if plate in plate_owner and plate_owner[plate] != tid:
                                        msg = f"Duplicate plate '{plate}' on ID {tid} (prev ID {plate_owner[plate]})."
                                        duplicate_events.append(msg)
                                        alert_engine.add_alert(f"dup_{plate}_{tid}", "DUPLICATE VEHICLE", msg, SEVERITY_CRITICAL)
                                    else:
                                        plate_owner[plate] = tid
                        elif should_ocr and tries < MAX_OCR_TRIES:
                            ocr_attempts[tid] = tries + 1
                            plate = read_plate_from_vehicle(frame, x1, y1, x2, y2)
                            if plate:
                                vehicle_plates[tid] = plate
                                vehicle_plate_confs[tid] = 0.0
                                if plate in plate_owner and plate_owner[plate] != tid:
                                    msg = f"Duplicate plate '{plate}' on ID {tid} (prev ID {plate_owner[plate]})."
                                    duplicate_events.append(msg)
                                    alert_engine.add_alert(f"dup_{plate}_{tid}", "DUPLICATE VEHICLE", msg, SEVERITY_CRITICAL)
                                else:
                                    plate_owner[plate] = tid

                        maybe_issue_fine(tid, stable_cls, speed_kmh, frame, x1, y1, x2, y2)

                        plate_text = vehicle_plates.get(tid, "...")
                        is_fined = tid in fined_tids
                        is_violation = (speed_kmh > speed_limit and age >= cfg.min_track_age) or is_fined or is_abnormal
                        color = ALERT_COLOR if is_violation else COLORS[stable_cls]

                        if (y2 - y1) < COMPACT_LABEL_BOX_HEIGHT:
                            label = f"ID:{tid}"
                        else:
                            label = f"ID:{tid} {VEHICLE_CLASSES[stable_cls]} | {speed_kmh:.1f}km/h"
                            if plate_text != "...":
                                label += f" | {plate_text}"
                            if is_fined:
                                label += f" | FINE:Rs.{fined_tids[tid]}"
                            elif is_abnormal:
                                label += " | ABNORMAL"

                        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                        draw_label_pill(frame, label, x1, y1, color, occupied_rects)

                active_in_frame = len(active_boxes)
                peak_frame_vehicles = max(peak_frame_vehicles, active_in_frame)
                mean_frame_speed = (sum(frame_speeds) / len(frame_speeds)) if frame_speeds else 0.0
                cong_str = compute_congestion(active_boxes, roi_area_px, mean_frame_speed, CONGESTION_HIGH_THRESHOLD, CONGESTION_MOD_THRESHOLD)
                if congestion_rank[cong_str] > congestion_rank[peak_congestion]:
                    peak_congestion = cong_str

                total = len(track_class_votes)
                mode_str = "NIGHT" if is_night else "DAY"
                cv2.rectangle(frame, (0, 0), (w, HEADER_BAR_HEIGHT), (15, 23, 42), -1)
                cv2.putText(
                    frame,
                    f"TOT:{total} IN:{gate.in_count} OUT:{gate.out_count} | {mode_str} | CONG:{cong_str} | FINES:{len(fines_list)}",
                    (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (255, 255, 255), 1, cv2.LINE_AA,
                )
                out.write(frame)

                if frames_processed % 10 == 0:
                    pct = min(88, 8 + int((raw_frame_idx / total_raw_frames) * 80))
                    _update_job(job_id, progress=pct, stage=f"Processed {frames_processed} frames")
    except ValueError:
        raise
    except Exception:
        _inc_metric("jobs_failed_total", 1)
        logger.exception("Video job %s failed", job_id)
        _update_job(
            job_id,
            status="FAILED",
            progress=0,
            stage="Failed",
            error_message="Video processing failed. Please check the video file and try again.",
            completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        raise RuntimeError("Video processing failed.")
    finally:
        if cap is not None:
            cap.release()
        if out is not None:
            out.release()

    _update_job(job_id, progress=92, stage="Finalizing video and report")
    transcode_to_h264(str(output_path))

    counted_ids = {1: set(), 2: set(), 3: set(), 5: set(), 7: set()}
    for tid, votes in track_class_votes.items():
        counted_ids[resolve_stable_class(votes)].add(tid)

    for fn in fines_list:
        final_cls = resolve_stable_class(track_class_votes[fn["track_id"]])
        fn["vehicle_type"] = VEHICLE_CLASSES[final_cls]

    crossed_in_total = gate.in_count
    crossed_out_total = gate.out_count
    total_two_wheelers = len(counted_ids[1]) + len(counted_ids[3])
    total_fine_amount = sum(f["fine_amount"] for f in fines_list)
    overall_lighting = "NIGHT" if night_frames > (frames_processed * 0.4) else "DAY"
    overall_congestion = peak_congestion
    if overall_congestion == "HIGH":
        alert_engine.add_alert("cong_high", "CONGESTION", f"High congestion detected (peak {peak_frame_vehicles} vehicles).", SEVERITY_WARNING)
    alerts = alert_engine.alerts
    vehicle_speeds = speed_estimator.speeds
    avg_speed_final = round(sum(vehicle_speeds.values()) / len(vehicle_speeds), 1) if vehicle_speeds else 0.0
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with open(report_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Metric", "Value"])
        writer.writerow(["Video File", original_filename])
        writer.writerow(["Analyzed By", username])
        writer.writerow(["Frames Processed", frames_processed])
        writer.writerow(["Cars", len(counted_ids[2])])
        writer.writerow(["Motorcycles/Bicycles", total_two_wheelers])
        writer.writerow(["Buses", len(counted_ids[5])])
        writer.writerow(["Trucks", len(counted_ids[7])])
        writer.writerow(["Entries (IN)", crossed_in_total])
        writer.writerow(["Exits (OUT)", crossed_out_total])
        writer.writerow(["Avg Speed (km/h)", avg_speed_final])
        writer.writerow(["Congestion Level", overall_congestion])
        writer.writerow(["Lighting Mode", overall_lighting])
        writer.writerow(["Duplicates", len(duplicate_events)])
        writer.writerow(["Total Fines Issued (INR)", total_fine_amount])
        writer.writerow([])
        writer.writerow(["Overspeeding E-Challans (Visible Plate Only)"])
        writer.writerow(["Vehicle ID", "Type", "Plate", "Speed (km/h)", "Limit (km/h)", "Fine (INR)"])
        for fn in fines_list:
            writer.writerow([fn["track_id"], fn["vehicle_type"], fn["plate"], fn["speed_kmh"], fn["speed_limit"], fn["fine_amount"]])
        writer.writerow([])
        writer.writerow(["Vehicle ID", "Plate"])
        for tid, plate in vehicle_plates.items():
            writer.writerow([tid, plate])
        writer.writerow([])
        writer.writerow(["Alert Type", "Message"])
        for al in alerts:
            writer.writerow([al["type"], al["message"]])

    summary = {
        "job_id": job_id,
        "frames_processed": frames_processed,
        "total_detections": {
            "Car": len(counted_ids[2]),
            "Motorcycle": total_two_wheelers,
            "Bus": len(counted_ids[5]),
            "Truck": len(counted_ids[7]),
        },
        "class_breakdown": {VEHICLE_CLASSES[k]: len(counted_ids[k]) for k in (1, 2, 3, 5, 7)},
        "avg_speed_kmh": avg_speed_final,
        "entries": crossed_in_total,
        "exits": crossed_out_total,
        "congestion_level": overall_congestion,
        "lighting_mode": overall_lighting,
        "duplicate_events": duplicate_events,
        "alerts": alerts,
        "detected_plates": vehicle_plates,
        "fines": fines_list,
        "total_fine_amount": total_fine_amount,
        "download_url": f"/api/v1/jobs/{job_id}/video",
        "report_url": f"/api/v1/jobs/{job_id}/report",
    }

    with get_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            INSERT INTO detection_logs
            (username, filename, cars, motorcycles, buses, trucks, avg_speed, plates_json,
             created_at, entries, exits, congestion_level, lighting_mode, duplicate_count, alerts_json, total_fines)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                username, original_filename, len(counted_ids[2]), total_two_wheelers, len(counted_ids[5]), len(counted_ids[7]),
                avg_speed_final, json.dumps(vehicle_plates), now_str,
                crossed_in_total, crossed_out_total, overall_congestion, overall_lighting, len(duplicate_events),
                json.dumps(alerts), total_fine_amount,
            ),
        )
        for fn in fines_list:
            c.execute(
                """
                INSERT INTO fines
                (username, filename, track_id, vehicle_type, plate, speed_kmh, speed_limit, fine_amount,
                 status, created_at, job_id, plate_confidence, evidence_dir)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username, original_filename, fn["track_id"], fn["vehicle_type"], fn["plate"],
                    fn["speed_kmh"], fn["speed_limit"], fn["fine_amount"], fn.get("status", "PENDING_REVIEW"),
                    now_str, job_id, fn.get("plate_confidence", 0.0), fn.get("evidence_dir"),
                ),
            )
        conn.execute(
            """
            UPDATE jobs
            SET status = 'COMPLETED', progress = 100, stage = 'Completed',
                summary_json = ?, completed_at = ?
            WHERE id = ?
            """,
            (json.dumps(summary), now_str, job_id),
        )
        conn.commit()

    elapsed_sec = max(1e-3, time.perf_counter() - job_t0)
    _inc_metric("jobs_completed_total", 1)
    _set_metric("last_job_fps", round(frames_processed / elapsed_sec, 2))
    return summary


# --- Routes: Frontend & Auth ---
@app.get("/", response_class=HTMLResponse)
def home():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()


@app.post("/register")
def register(username: str = Form(...), password: str = Form(...), role: str = Form("user")):
    role_clean = role.lower().strip()
    if role_clean == "admin":
        raise HTTPException(status_code=403, detail="Public registration cannot create admin accounts.")
    if role_clean != "user":
        raise HTTPException(status_code=400, detail="Role must be 'user'")
    clean_user = username.strip()
    if len(clean_user) < 3 or len(password) < 4:
        raise HTTPException(status_code=400, detail="Username min 3 chars, password min 4 chars")
    try:
        with get_db() as conn:
            c = conn.cursor()
            c.execute(
                "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, 'user', ?)",
                (clean_user, hash_password(password), datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
            conn.commit()
        return {"message": "User account created successfully!", "username": clean_user, "role": "user"}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Username already exists")


@app.post("/login")
def login(username: str = Form(...), password: str = Form(...)):
    clean_user = username.strip()
    with get_db() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = ?",
            (clean_user,),
        )
        row = c.fetchone()
        if not row:
            raise HTTPException(status_code=401, detail="Invalid username or password")
        user_id, uname, stored_hash, role = row
        valid, needs_upgrade = verify_password(password, stored_hash)
        if not valid:
            raise HTTPException(status_code=401, detail="Invalid username or password")
        if needs_upgrade:
            c.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), user_id))
            conn.commit()

    token = create_session_token(user_id, uname, role)
    resp = JSONResponse({"message": "Login successful", "id": user_id, "username": uname, "role": role})
    _set_session_cookie(resp, token)
    return resp


@app.post("/logout")
def logout(response: Response):
    response.delete_cookie(key=COOKIE_NAME, path="/")
    return {"message": "Logged out"}


@app.get("/me")
def get_me(user: dict = Depends(require_user)):
    return user


# --- Routes: Admin (Protected) ---
@app.get("/admin/users")
def get_all_users(_admin: dict = Depends(require_admin)):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT id, username, role, created_at FROM users ORDER BY id ASC")
        rows = [
            {"id": r[0], "serial_no": i + 1, "username": r[1], "role": r[2], "created_at": r[3]}
            for i, r in enumerate(c.fetchall())
        ]
    return {"users": rows}


@app.get("/admin/logs")
def get_all_logs(_admin: dict = Depends(require_admin)):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("""
            SELECT id, username, filename, cars, motorcycles, buses, trucks, avg_speed,
                   plates_json, created_at, entries, exits, congestion_level, lighting_mode,
                   duplicate_count, alerts_json, total_fines
            FROM detection_logs ORDER BY id DESC
        """)
        rows = [
            {
                "id": r[0], "username": r[1], "filename": r[2], "cars": r[3],
                "motorcycles": r[4], "buses": r[5], "trucks": r[6], "avg_speed": r[7],
                "plates": json.loads(r[8] or "{}"), "created_at": r[9],
                "entries": r[10] or 0, "exits": r[11] or 0,
                "congestion_level": r[12] or "LOW", "lighting_mode": r[13] or "DAY",
                "duplicate_count": r[14] or 0, "alerts": json.loads(r[15] or "[]"),
                "total_fines": r[16] or 0,
            }
            for r in c.fetchall()
        ]
    return {"logs": rows}


class FineReviewBody(BaseModel):
    status: str


@app.get("/admin/fines")
def get_all_fines(_admin: dict = Depends(require_admin)):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("""
            SELECT id, username, filename, track_id, vehicle_type, plate,
                   speed_kmh, speed_limit, fine_amount, status, created_at,
                   job_id, plate_confidence, evidence_dir, reviewed_by, reviewed_at
            FROM fines ORDER BY id DESC
        """)
        rows = [
            {
                "id": r[0], "username": r[1], "filename": r[2], "track_id": r[3],
                "vehicle_type": r[4], "plate": r[5], "speed_kmh": r[6],
                "speed_limit": r[7], "fine_amount": r[8], "status": r[9], "created_at": r[10],
                "job_id": r[11], "plate_confidence": r[12] or 0.0,
                "has_evidence": bool(r[13]), "reviewed_by": r[14], "reviewed_at": r[15],
            }
            for r in c.fetchall()
        ]
    return {"fines": rows}


@app.patch("/admin/fines/{fine_id}")
def review_fine(fine_id: int, body: FineReviewBody, admin: dict = Depends(require_admin)):
    target_status = (body.status or "").strip().upper()
    if target_status not in VALID_FINE_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid fine status '{target_status}'.")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT id, status FROM fines WHERE id = ?", (fine_id,))
        row = c.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Fine not found")
        current_status = (row[1] or "UNPAID").upper()
        allowed = ALLOWED_FINE_TRANSITIONS.get(current_status, frozenset())
        if target_status != current_status and target_status not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot transition fine from {current_status} to {target_status}.",
            )
        c.execute(
            "UPDATE fines SET status = ?, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
            (target_status, admin["username"], now_str, fine_id),
        )
        conn.commit()
    return {"id": fine_id, "status": target_status, "reviewed_by": admin["username"], "reviewed_at": now_str}


@app.get("/api/v1/fines/{fine_id}/evidence/{asset}")
def get_fine_evidence(fine_id: int, asset: str, user: dict = Depends(require_user)):
    # Strict allowlist blocks path traversal (e.g. ../../users.db)
    if asset not in ALLOWED_EVIDENCE_ASSETS:
        raise HTTPException(status_code=400, detail="Unsupported evidence asset.")
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT username, evidence_dir FROM fines WHERE id = ?", (fine_id,))
        row = c.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Fine not found")
    owner_username, evidence_dir = row
    if user["role"] != "admin" and owner_username != user["username"]:
        raise HTTPException(status_code=403, detail="Access denied.")
    if not evidence_dir:
        raise HTTPException(status_code=404, detail="Evidence package not available for this fine.")
    target_path = Path(evidence_dir) / asset
    if not target_path.exists() or not _is_within_artifacts(target_path):
        raise HTTPException(status_code=404, detail="Evidence asset not found.")
    media_type = "application/json" if asset.endswith(".json") else "image/jpeg"
    return FileResponse(str(target_path), media_type=media_type)


@app.get("/admin/analytics")
def get_historical_analytics(_admin: dict = Depends(require_admin)):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("""
            SELECT cars, motorcycles, buses, trucks, avg_speed, congestion_level,
                   lighting_mode, duplicate_count, alerts_json, total_fines
            FROM detection_logs
        """)
        rows = c.fetchall()
    if not rows:
        return {
            "total_videos": 0, "total_vehicles": 0, "avg_speed_overall": 0.0,
            "high_congestion_runs": 0, "night_runs": 0, "total_duplicates": 0,
            "total_alerts": 0, "total_fines": 0, "top_vehicle_class": "N/A",
        }
    cars = sum(r[0] or 0 for r in rows)
    bikes = sum(r[1] or 0 for r in rows)
    buses = sum(r[2] or 0 for r in rows)
    trucks = sum(r[3] or 0 for r in rows)
    totals = {"Car": cars, "Motorcycle": bikes, "Bus": buses, "Truck": trucks}
    top_cls = max(totals, key=totals.get) if sum(totals.values()) > 0 else "N/A"
    return {
        "total_videos": len(rows),
        "total_vehicles": cars + bikes + buses + trucks,
        "avg_speed_overall": round(sum(r[4] or 0.0 for r in rows) / len(rows), 1),
        "high_congestion_runs": sum(1 for r in rows if (r[5] or "") == "HIGH"),
        "night_runs": sum(1 for r in rows if (r[6] or "") == "NIGHT"),
        "total_duplicates": sum(r[7] or 0 for r in rows),
        "total_alerts": sum(len(json.loads(r[8] or "[]")) for r in rows),
        "total_fines": sum(r[9] or 0 for r in rows),
        "top_vehicle_class": top_cls,
    }


@app.get("/admin/users/{user_id}")
def get_user_profile(user_id: int, _admin: dict = Depends(require_admin)):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT id, username, role, created_at FROM users WHERE id = ?", (user_id,))
        user = c.fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        c.execute("""
            SELECT id, filename, cars, motorcycles, buses, trucks, avg_speed, plates_json,
                   created_at, entries, exits, congestion_level, lighting_mode, duplicate_count
            FROM detection_logs WHERE username = ? ORDER BY id DESC
        """, (user[1],))
        logs = [
            {
                "id": r[0], "filename": r[1], "cars": r[2], "motorcycles": r[3],
                "buses": r[4], "trucks": r[5], "avg_speed": r[6],
                "plates": json.loads(r[7] or "{}"), "created_at": r[8],
                "entries": r[9] or 0, "exits": r[10] or 0,
                "congestion_level": r[11] or "LOW", "lighting_mode": r[12] or "DAY",
                "duplicate_count": r[13] or 0,
            }
            for r in c.fetchall()
        ]
    return {
        "profile": {"id": user[0], "username": user[1], "role": user[2], "created_at": user[3], "total_runs": len(logs)},
        "logs": logs,
    }


@app.delete("/admin/users/{user_id}")
def delete_user(user_id: int, _admin: dict = Depends(require_admin)):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT username FROM users WHERE id = ?", (user_id,))
        row = c.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
        uname = row[0]
        if uname == "admin":
            raise HTTPException(status_code=400, detail="Default admin account cannot be deleted")
        c.execute("SELECT id FROM jobs WHERE user_id = ? OR username = ?", (user_id, uname))
        job_ids = [r[0] for r in c.fetchall()]
        c.execute("DELETE FROM users WHERE id = ?", (user_id,))
        c.execute("DELETE FROM detection_logs WHERE username = ?", (uname,))
        c.execute("DELETE FROM fines WHERE username = ?", (uname,))
        c.execute("DELETE FROM jobs WHERE user_id = ? OR username = ?", (user_id, uname))
        conn.commit()
    for jid in job_ids:
        safe_delete_job_dir(jid)
    return {"message": f"User '{uname}' and all associated logs, fines, and jobs were deleted."}


@app.get("/admin/export-history")
def export_history_csv(_admin: dict = Depends(require_admin)):
    with get_db() as conn:
        c = conn.cursor()
        c.execute("""
            SELECT id, username, filename, cars, motorcycles, buses, trucks, avg_speed,
                   entries, exits, congestion_level, lighting_mode, duplicate_count, total_fines, created_at
            FROM detection_logs ORDER BY id DESC
        """)
        rows = c.fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "User", "File", "Cars", "Motorcycles", "Buses", "Trucks", "Avg Speed", "Entries", "Exits", "Congestion", "Lighting", "Duplicates", "Fines (INR)", "Date"])
    writer.writerows(rows)
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=historical_traffic_data.csv"})


# --- Routes: Isolated Async Jobs & Legacy Aliases ---
def _get_authorized_job(job_id: str, user: dict) -> dict:
    with get_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            SELECT id, user_id, username, original_filename, status, progress, stage,
                   error_message, summary_json, input_path, output_path, report_path,
                   created_at, started_at, completed_at
            FROM jobs WHERE id = ?
            """,
            (job_id,),
        )
        r = c.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Job not found")
    if user["role"] != "admin" and r[1] != user["id"]:
        raise HTTPException(status_code=403, detail="Access denied.")
    return {
        "job_id": r[0],
        "user_id": r[1],
        "username": r[2],
        "original_filename": r[3],
        "status": r[4],
        "progress": r[5] or 0,
        "stage": r[6] or "",
        "error_message": r[7],
        "summary": json.loads(r[8]) if r[8] else None,
        "input_path": r[9],
        "output_path": r[10],
        "report_path": r[11],
        "created_at": r[12],
        "started_at": r[13],
        "completed_at": r[14],
    }


def _background_job_runner(job_id: str, input_path: Path, output_path: Path, report_path: Path, original_filename: str, username: str, job_config: Optional[JobConfig] = None) -> None:
    try:
        run_video_job(job_id, input_path, output_path, report_path, original_filename, username, job_config)
    except Exception:
        pass


@app.post("/api/v1/jobs", status_code=202)
def create_job(
    file: UploadFile = File(...),
    config_json: Optional[str] = Form(None),
    user: dict = Depends(require_user),
):
    job_id, input_path, output_path, report_path, original_filename, job_config = _create_job_record(user, file, config_json)
    thread = threading.Thread(
        target=_background_job_runner,
        args=(job_id, input_path, output_path, report_path, original_filename, user["username"], job_config),
        daemon=True,
    )
    thread.start()
    return {"job_id": job_id, "status": "QUEUED", "original_filename": original_filename}


@app.get("/api/v1/jobs")
def list_jobs(user: dict = Depends(require_user)):
    with get_db() as conn:
        c = conn.cursor()
        if user["role"] == "admin":
            c.execute(
                "SELECT id, username, original_filename, status, progress, stage, error_message, created_at, completed_at FROM jobs ORDER BY created_at DESC LIMIT 100"
            )
        else:
            c.execute(
                "SELECT id, username, original_filename, status, progress, stage, error_message, created_at, completed_at FROM jobs WHERE user_id = ? ORDER BY created_at DESC LIMIT 100",
                (user["id"],),
            )
        rows = [
            {
                "job_id": r[0], "username": r[1], "original_filename": r[2],
                "status": r[3], "progress": r[4] or 0, "stage": r[5] or "",
                "error_message": r[6], "created_at": r[7], "completed_at": r[8],
            }
            for r in c.fetchall()
        ]
    return {"jobs": rows}


@app.get("/api/v1/jobs/{job_id}")
def get_job_status(job_id: str, user: dict = Depends(require_user)):
    job = _get_authorized_job(job_id, user)
    return {
        "job_id": job["job_id"],
        "username": job["username"],
        "original_filename": job["original_filename"],
        "status": job["status"],
        "progress": job["progress"],
        "stage": job["stage"],
        "error_message": job["error_message"],
        "summary": job["summary"],
        "created_at": job["created_at"],
        "started_at": job["started_at"],
        "completed_at": job["completed_at"],
    }


@app.get("/api/v1/jobs/{job_id}/video")
def get_job_video(job_id: str, download: bool = False, user: dict = Depends(require_user)):
    job = _get_authorized_job(job_id, user)
    out_path = Path(job["output_path"]) if job["output_path"] else None
    if job["status"] != "COMPLETED" or not out_path or not out_path.exists() or not _is_within_artifacts(out_path):
        raise HTTPException(status_code=404, detail="Processed video not available.")
    if download:
        return FileResponse(str(out_path), media_type="video/mp4", filename=f"traffic_output_{job_id[:8]}.mp4")
    return FileResponse(str(out_path), media_type="video/mp4")


@app.get("/api/v1/jobs/{job_id}/report")
def get_job_report(job_id: str, user: dict = Depends(require_user)):
    job = _get_authorized_job(job_id, user)
    rep_path = Path(job["report_path"]) if job["report_path"] else None
    if job["status"] != "COMPLETED" or not rep_path or not rep_path.exists() or not _is_within_artifacts(rep_path):
        raise HTTPException(status_code=404, detail="CSV report not available.")
    return FileResponse(str(rep_path), media_type="text/csv", filename=f"traffic_report_{job_id[:8]}.csv")


@app.post("/detect")
def detect_vehicles(
    file: UploadFile = File(...),
    config_json: Optional[str] = Form(None),
    user: dict = Depends(require_user),
):
    """Synchronous backward-compatible wrapper around the isolated per-job pipeline."""
    job_id, input_path, output_path, report_path, original_filename, job_config = _create_job_record(user, file, config_json)
    try:
        return run_video_job(job_id, input_path, output_path, report_path, original_filename, user["username"], job_config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError:
        raise HTTPException(status_code=500, detail="Video processing failed.")


def _get_latest_completed_job_for_user(user: dict) -> Optional[dict]:
    with get_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            SELECT id, output_path, report_path
            FROM jobs
            WHERE user_id = ? AND status = 'COMPLETED'
            ORDER BY completed_at DESC, created_at DESC LIMIT 1
            """,
            (user["id"],),
        )
        row = c.fetchone()
    if not row:
        return None
    return {"id": row[0], "output_path": row[1], "report_path": row[2]}


@app.get("/download")
def download_video(user: dict = Depends(require_user)):
    latest = _get_latest_completed_job_for_user(user)
    if not latest or not latest["output_path"]:
        raise HTTPException(status_code=404, detail="No completed video found for your account.")
    out_path = Path(latest["output_path"])
    if not out_path.exists() or not _is_within_artifacts(out_path):
        raise HTTPException(status_code=404, detail="Processed video file not found.")
    return FileResponse(str(out_path), media_type="video/mp4", filename="traffic_analytics_output.mp4")


@app.get("/download-report")
def download_report(user: dict = Depends(require_user)):
    latest = _get_latest_completed_job_for_user(user)
    if not latest or not latest["report_path"]:
        raise HTTPException(status_code=404, detail="No completed report found for your account.")
    rep_path = Path(latest["report_path"])
    if not rep_path.exists() or not _is_within_artifacts(rep_path):
        raise HTTPException(status_code=404, detail="Report file not found.")
    return FileResponse(str(rep_path), media_type="text/csv", filename="traffic_report.csv")


# --- Routes: Health, Readiness & Metrics ---
@app.get("/health")
def health():
    """Liveness probe."""
    return {"status": "ok", "version": settings.app_version}


@app.get("/ready")
def ready():
    """Readiness probe verifying database connectivity and loaded AI models."""
    db_ok = False
    try:
        with get_db() as conn:
            conn.execute("SELECT 1").fetchone()
        db_ok = True
    except Exception:
        db_ok = False
    model_ok = model is not None
    ocr_ok = ocr_reader is not None
    is_ready = db_ok and model_ok and ocr_ok
    payload = {
        "status": "ready" if is_ready else "degraded",
        "db": db_ok,
        "yolo_model": model_ok,
        "ocr_reader": ocr_ok,
    }
    if not is_ready:
        return JSONResponse(payload, status_code=503)
    return payload


@app.get("/metrics")
def metrics(_admin: dict = Depends(require_admin)):
    """Admin-protected Prometheus-compatible text exposition metrics."""
    with METRICS_LOCK:
        snap = dict(METRICS)
    lines = [
        "# HELP traffic_http_requests_total Total HTTP requests served",
        "# TYPE traffic_http_requests_total counter",
        f"traffic_http_requests_total {int(snap['http_requests_total'])}",
        "# HELP traffic_jobs_started_total Total video analysis jobs started",
        "# TYPE traffic_jobs_started_total counter",
        f"traffic_jobs_started_total {int(snap['jobs_started_total'])}",
        "# HELP traffic_jobs_completed_total Total video analysis jobs completed",
        "# TYPE traffic_jobs_completed_total counter",
        f"traffic_jobs_completed_total {int(snap['jobs_completed_total'])}",
        "# HELP traffic_jobs_failed_total Total video analysis jobs failed",
        "# TYPE traffic_jobs_failed_total counter",
        f"traffic_jobs_failed_total {int(snap['jobs_failed_total'])}",
        "# HELP traffic_last_job_fps Processing FPS of the most recent completed job",
        "# TYPE traffic_last_job_fps gauge",
        f"traffic_last_job_fps {float(snap['last_job_fps']):.2f}",
    ]
    return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
