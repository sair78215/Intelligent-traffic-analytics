import csv
import hashlib
import io
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import bcrypt
import cv2
import easyocr
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from jose import JWTError, jwt
from pydantic_settings import BaseSettings
from ultralytics import YOLO


class Settings(BaseSettings):
    initial_admin_password: str = "ChangeMe123!"
    jwt_secret: str = "replace_with_a_long_random_secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    anpr_mode: str = "legacy"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
app = FastAPI()

DB_PATH = "users.db"
ARTIFACTS_DIR = "artifacts"
os.makedirs(ARTIFACTS_DIR, exist_ok=True)

MODEL_PATH = "yolov8s_openvino_model"
VEHICLE_CLASSES = {1: "Bicycle", 2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck"}

COLORS = {
    1: (255, 255, 0),    # Bicycle: Cyan
    2: (0, 200, 0),      # Car: Emerald Green
    3: (0, 165, 255),    # Motorcycle: Orange/Amber
    5: (200, 0, 200),    # Bus: Purple
    7: (255, 144, 30),   # Truck: Dodger Blue
}

FINE_AMOUNTS = {1: 1000, 2: 1000, 3: 1000, 5: 2000, 7: 2000}

# Phase 3: Tuned for higher motorcycle recall + cleaner counting
FRAME_SKIP = 2
PROCESS_WIDTH = 960
ROI_TOP_RATIO = 0.40          # Crop top 22% horizon clutter so vehicles are larger for YOLO
COUNT_LINE_RATIO = 0.70       # Lower counting line into clear midground/foreground zone
MIN_MOVE_PX_FOR_COUNT = 30.0  # Ignore parked vehicles (like #3 on sidewalk)
MIN_CONF = 0.06               # Slightly lower threshold to catch missed motorcycles
MAX_OCR_TRIES = 1
PIXELS_PER_METER_NEAR = 14.0  # Bottom of frame (closest to camera)
PIXELS_PER_METER_FAR = 6.0    # Top of ROI (farthest from camera)
OVERSPEED_THRESHOLD = 60.0
CONGESTION_HIGH_THRESHOLD = 10
CONGESTION_MOD_THRESHOLD = 5
NIGHT_BRIGHTNESS_THRESHOLD = 85

NORMAL_FLOW_DIRECTION = "DOWN"
RAPID_ACCEL_THRESHOLD = 25.0
ZIGZAG_MIN_DX = 6.0
ZIGZAG_REVERSALS = 3
MIN_TRACK_AGE_FOR_ALERTS = 5

ALLOWED_VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv"}

print("Loading EasyOCR reader for number plates...")
ocr_reader = easyocr.Reader(["en"], gpu=False)

print("Loading YOLO model...")
model = YOLO(MODEL_PATH)

LATEST_OUTPUT_PATH = "web_output.mp4"
LATEST_REPORT_PATH = "latest_traffic_report.csv"


def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def legacy_sha256(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(plain: str, stored_hash: str) -> tuple[bool, bool]:
    if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            return bcrypt.checkpw(plain.encode("utf-8"), stored_hash.encode("utf-8")), False
        except ValueError:
            return False, False
    if legacy_sha256(plain) == stored_hash:
        return True, True
    return False, False


def create_access_token(username: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": username, "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        username = payload.get("sub")
        role = payload.get("role")
        if not username or not role:
            raise HTTPException(status_code=401, detail="Invalid token")
        return {"username": username, "role": role}
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def reset_tracker(yolo_model):
    predictor = getattr(yolo_model, "predictor", None)
    if predictor is not None:
        if hasattr(predictor, "trackers"):
            predictor.trackers = None
        if hasattr(predictor, "vid_path"):
            predictor.vid_path = None
        yolo_model.predictor = None


def pixels_per_meter_at_y(cy: float, roi_y: int, frame_h: int) -> float:
    """Phase 3: Linear perspective scaling between far (ROI top) and near (bottom edge)."""
    span = max(1.0, float(frame_h - roi_y))
    t = max(0.0, min(1.0, (cy - roi_y) / span))
    return PIXELS_PER_METER_FAR + t * (PIXELS_PER_METER_NEAR - PIXELS_PER_METER_FAR)


def compute_bev_speed_kmh(p1, p2, H_bev, effective_fps: float) -> float:
    """Compute real-world speed (km/h) between two ground points using a 4-point BEV homography matrix."""
    import numpy as np
    pts = np.array([[p1, p2]], dtype=np.float32)
    world_pts = cv2.perspectiveTransform(pts, H_bev)[0]
    dist_m = math.hypot(float(world_pts[1][0] - world_pts[0][0]), float(world_pts[1][1] - world_pts[0][1]))
    return (dist_m * effective_fps) * 3.6


def transcode_to_h264(input_mp4: str, output_mp4: str) -> bool:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False
    cmd = [
        ffmpeg_bin, "-y",
        "-i", input_mp4,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", "23",
        "-preset", "veryfast",
        "-movflags", "+faststart",
        output_mp4,
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        return res.returncode == 0 and os.path.exists(output_mp4) and os.path.getsize(output_mp4) > 0
    except Exception:
        return False


def draw_label_pill(frame, text, x1, y1, color, w, h, occupied_rects):
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.42
    thickness = 1
    (tw, th), baseline = cv2.getTextSize(text, font, scale, thickness)
    pad_x, pad_y = 4, 3
    box_w = tw + pad_x * 2
    box_h = th + baseline + pad_y * 2

    lx1 = max(0, min(x1, w - box_w))
    ly1 = max(36, y1 - box_h - 2)

    for _ in range(6):
        rect = (lx1, ly1, lx1 + box_w, ly1 + box_h)
        hit = False
        for ox1, oy1, ox2, oy2 in occupied_rects:
            if not (rect[2] < ox1 or rect[0] > ox2 or rect[3] < oy1 or rect[1] > oy2):
                hit = True
                break
        if not hit:
            break
        ly1 = ly1 - box_h - 2 if ly1 - box_h - 2 >= 36 else ly1 + box_h + 2
        ly1 = max(36, min(ly1, h - box_h))

    occupied_rects.append((lx1, ly1, lx1 + box_w, ly1 + box_h))
    cv2.rectangle(frame, (lx1, ly1), (lx1 + box_w, ly1 + box_h), (20, 20, 20), -1)
    cv2.rectangle(frame, (lx1, ly1), (lx1 + box_w, ly1 + box_h), color, 1)
    cv2.putText(frame, text, (lx1 + pad_x, ly1 + th + pad_y), font, scale, (255, 255, 255), thickness, cv2.LINE_AA)


def init_db():
    conn = get_db()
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
    new_cols = [
        ("entries", "INTEGER DEFAULT 0"),
        ("exits", "INTEGER DEFAULT 0"),
        ("congestion_level", "TEXT DEFAULT 'LOW'"),
        ("lighting_mode", "TEXT DEFAULT 'DAY'"),
        ("duplicate_count", "INTEGER DEFAULT 0"),
        ("alerts_json", "TEXT DEFAULT '[]'"),
        ("total_fines", "INTEGER DEFAULT 0"),
        ("job_id", "TEXT DEFAULT ''"),
    ]
    for col_name, col_def in new_cols:
        try:
            c.execute(f"ALTER TABLE detection_logs ADD COLUMN {col_name} {col_def}")
        except sqlite3.OperationalError:
            pass
    try:
        c.execute("ALTER TABLE fines ADD COLUMN job_id TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass

    c.execute("SELECT id FROM users WHERE username = 'admin'")
    if not c.fetchone():
        c.execute(
            "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            ("admin", hash_password(settings.initial_admin_password), "admin", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
    conn.commit()
    conn.close()


init_db()


def enhance_night_frame(frame):
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    cl = clahe.apply(l)
    return cv2.cvtColor(cv2.merge((cl, a, b)), cv2.COLOR_LAB2BGR)


TO_DIGIT = str.maketrans("OQILZSGB", "00112568")
TO_LETTER = str.maketrans("012568", "OIZSGB")
PLATE_REGION = os.getenv("PLATE_REGION", "IN").upper()
INDIAN_PLATE_RE = re.compile(r"^(?:[A-Z]{2}\d{2}[A-Z]{1,2}\d{4}|\d{2}BH\d{4}[A-Z]{1,2})$")
PH_PLATE_RE = re.compile(r"^[A-Z]{2,3}\d{3,4}$")
GENERIC_PLATE_RE = re.compile(r"^[A-Z0-9]{5,10}$")


def clean_plate_text(text: str, region: str = None) -> str:
    region = (region or PLATE_REGION).upper()
    cleaned = re.sub(r"[^A-Z0-9]", "", text.upper())
    if region == "IN":
        if len(cleaned) == 10:
            if cleaned[2:4] == "BH":
                cleaned = cleaned[:2].translate(TO_DIGIT) + "BH" + cleaned[4:8].translate(TO_DIGIT) + cleaned[8:].translate(TO_LETTER)
            else:
                cleaned = cleaned[:2].translate(TO_LETTER) + cleaned[2:4].translate(TO_DIGIT) + cleaned[4:6].translate(TO_LETTER) + cleaned[6:].translate(TO_DIGIT)
        elif len(cleaned) == 9:
            cleaned = cleaned[:2].translate(TO_LETTER) + cleaned[2:4].translate(TO_DIGIT) + cleaned[4:5].translate(TO_LETTER) + cleaned[5:].translate(TO_DIGIT)
        return cleaned if INDIAN_PLATE_RE.match(cleaned) else ""
    if region == "PH":
        return cleaned if PH_PLATE_RE.match(cleaned) else ""
    return cleaned if GENERIC_PLATE_RE.match(cleaned) else ""


def save_evidence_snapshot(job_id: str, tid: int, frame, x1: int, y1: int, x2: int, y2: int, meta: dict) -> str:
    ev_dir = os.path.join("artifacts", str(job_id), "evidence", str(tid))
    os.makedirs(ev_dir, exist_ok=True)
    cv2.imwrite(os.path.join(ev_dir, "context.jpg"), frame)
    crop = frame[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
    if crop.size > 0:
        cv2.imwrite(os.path.join(ev_dir, "vehicle.jpg"), crop)
    with open(os.path.join(ev_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    return ev_dir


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


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def home():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()


@app.post("/register")
def register(username: str = Form(...), password: str = Form(...), role: str = Form("user")):
    assigned_role = "user"
    clean_user = username.strip()
    if len(clean_user) < 3 or len(password) < 4:
        raise HTTPException(status_code=400, detail="Username min 3 chars, password min 4 chars")
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute(
            "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            (clean_user, hash_password(password), assigned_role, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
        conn.close()
        return {"message": "User account created successfully!", "username": clean_user, "role": assigned_role}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Username already exists")


@app.post("/login")
def login(response: Response, username: str = Form(...), password: str = Form(...)):
    clean_user = username.strip()
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, username, password_hash, role FROM users WHERE username = ?", (clean_user,))
    row = c.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=401, detail="Invalid username or password")

    uid, uname, stored_hash, role = row
    valid, needs_rehash = verify_password(password, stored_hash)
    if not valid:
        conn.close()
        raise HTTPException(status_code=401, detail="Invalid username or password")

    if needs_rehash:
        c.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), uid))
        conn.commit()
    conn.close()

    token = create_access_token(uname, role)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=settings.jwt_expire_minutes * 60,
    )
    return {"message": "Login successful", "username": uname, "role": role, "access_token": token}


@app.post("/logout")
def logout(response: Response):
    response.delete_cookie("access_token")
    return {"message": "Logged out"}


@app.get("/admin/users")
def get_all_users(_admin: dict = Depends(require_admin)):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, username, role, created_at FROM users ORDER BY id ASC")
    rows = [
        {"id": r[0], "serial_no": i + 1, "username": r[1], "role": r[2], "created_at": r[3]}
        for i, r in enumerate(c.fetchall())
    ]
    conn.close()
    return {"users": rows}


@app.get("/admin/logs")
def get_all_logs(_admin: dict = Depends(require_admin)):
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT id, username, filename, cars, motorcycles, buses, trucks, avg_speed,
               plates_json, created_at, entries, exits, congestion_level, lighting_mode,
               duplicate_count, alerts_json, total_fines, job_id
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
            "total_fines": r[16] or 0, "job_id": r[17] or "",
        }
        for r in c.fetchall()
    ]
    conn.close()
    return {"logs": rows}


@app.get("/admin/fines")
def get_all_fines(_admin: dict = Depends(require_admin)):
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT id, username, filename, track_id, vehicle_type, plate,
               speed_kmh, speed_limit, fine_amount, status, created_at, job_id
        FROM fines ORDER BY id DESC
    """)
    rows = [
        {
            "id": r[0], "username": r[1], "filename": r[2], "track_id": r[3],
            "vehicle_type": r[4], "plate": r[5], "speed_kmh": r[6],
            "speed_limit": r[7], "fine_amount": r[8], "status": r[9],
            "created_at": r[10], "job_id": r[11] or "",
        }
        for r in c.fetchall()
    ]
    conn.close()
    return {"fines": rows}


@app.get("/admin/analytics")
def get_historical_analytics(_admin: dict = Depends(require_admin)):
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT cars, motorcycles, buses, trucks, avg_speed, congestion_level,
               lighting_mode, duplicate_count, alerts_json, total_fines
        FROM detection_logs
    """)
    rows = c.fetchall()
    conn.close()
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
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, username, role, created_at FROM users WHERE id = ?", (user_id,))
    user = c.fetchone()
    if not user:
        conn.close()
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
    conn.close()
    return {
        "profile": {"id": user[0], "username": user[1], "role": user[2], "created_at": user[3], "total_runs": len(logs)},
        "logs": logs,
    }


@app.delete("/admin/users/{user_id}")
def delete_user(user_id: int, _admin: dict = Depends(require_admin)):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT username FROM users WHERE id = ?", (user_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")
    if row[0] == "admin":
        conn.close()
        raise HTTPException(status_code=400, detail="Default admin account cannot be deleted")
    c.execute("DELETE FROM users WHERE id = ?", (user_id,))
    c.execute("DELETE FROM detection_logs WHERE username = ?", (row[0],))
    c.execute("DELETE FROM fines WHERE username = ?", (row[0],))
    conn.commit()
    conn.close()
    return {"message": f"User '{row[0]}' and their logs/fines were deleted."}


@app.post("/detect")
def detect_vehicles(file: UploadFile = File(...), username: str = Form("guest")):
    global LATEST_OUTPUT_PATH, LATEST_REPORT_PATH

    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_VIDEO_EXTS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTS))}")

    job_id = str(uuid.uuid4())
    job_dir = os.path.join(ARTIFACTS_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    input_path = os.path.join(job_dir, f"input{ext}")
    raw_output_path = os.path.join(job_dir, "output_raw.mp4")
    output_path = os.path.join(job_dir, "output.mp4")
    report_path = os.path.join(job_dir, "report.csv")

    with open(input_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    reset_tracker(model)

    cap = cv2.VideoCapture(input_path)
    out = None

    track_class_votes = defaultdict(lambda: defaultdict(float))
    track_age = defaultdict(int)
    track_origin = {}
    track_total_dist = defaultdict(float)
    prev_positions, vehicle_speeds, vehicle_max_speed, overspeed_streak = {}, {}, {}, {}
    vehicle_last_dx_dir, vehicle_zigzag_count = {}, {}
    vehicle_plates, plate_owner, ocr_attempts = {}, {}, {}
    fined_tids = {}
    fines_list = []
    duplicate_events, alerts, seen_alert_keys = [], [], set()
    crossed_in, crossed_out, crossed_any = set(), set(), set()
    peak_frame_vehicles, night_frames, raw_frame_idx, frames_processed = 0, 0, 0, 0

    def get_stable_class(tid: int, fallback_cls: int) -> int:
        votes = track_class_votes.get(tid)
        if not votes:
            return fallback_cls
        return max(votes.items(), key=lambda kv: kv[1])[0]

    def add_alert(key, alert_type, message):
        if key not in seen_alert_keys:
            seen_alert_keys.add(key)
            alerts.append({"type": alert_type, "message": message})

    def maybe_issue_fine(tid, cls_id, speed_now):
        if tid in fined_tids:
            return
        max_spd = max(vehicle_max_speed.get(tid, 0.0), speed_now)
        vehicle_max_speed[tid] = max_spd
        if max_spd > OVERSPEED_THRESHOLD and tid in vehicle_plates:
            plate = vehicle_plates[tid]
            amount = FINE_AMOUNTS.get(cls_id, 1000)
            fined_tids[tid] = amount
            fines_list.append({
                "track_id": tid,
                "vehicle_type": VEHICLE_CLASSES[cls_id],
                "plate": plate,
                "speed_kmh": round(max_spd, 1),
                "speed_limit": OVERSPEED_THRESHOLD,
                "fine_amount": amount,
            })
            add_alert(f"fine_{tid}", "E-CHALLAN ISSUED", f"Plate {plate} ({VEHICLE_CLASSES[cls_id]}, ID {tid}) fined Rs.{amount} for {max_spd:.1f} km/h.")

    try:
        orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        if orig_w > PROCESS_WIDTH:
            w, h = PROCESS_WIDTH, int(orig_h * (PROCESS_WIDTH / orig_w))
        else:
            w, h = orig_w, orig_h

        roi_y = int(h * ROI_TOP_RATIO)
        line_y = int(h * COUNT_LINE_RATIO)
        effective_fps = fps / FRAME_SKIP
        out = cv2.VideoWriter(raw_output_path, cv2.VideoWriter_fourcc(*"mp4v"), effective_fps, (w, h))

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

            # Phase 3: Crop top horizon clutter so YOLO sees larger bikes & cars
            roi_frame = frame[roi_y:, :]

            results = model.track(
                roi_frame,
                persist=True,
                tracker="bytetrack_bikes.yaml",
                imgsz=640,
                conf=MIN_CONF,
                iou=0.45,
                classes=[1, 2, 3, 5, 7],
                verbose=False,
            )[0]

            moving_in_frame = 0
            occupied_rects = []
            # Subtle ROI top boundary line + bright yellow counting line
            cv2.line(frame, (0, roi_y), (w, roi_y), (90, 90, 90), 1)
            cv2.line(frame, (0, line_y), (w, line_y), (0, 255, 255), 2)

            if results.boxes.id is not None:
                boxes = results.boxes.xyxy.cpu().numpy()
                ids = results.boxes.id.int().cpu().numpy()
                clss = results.boxes.cls.int().cpu().numpy()
                confs = results.boxes.conf.cpu().numpy()

                for box, track_id, cls_id, conf in zip(boxes, ids, clss, confs):
                    tid = int(track_id)
                    cls_id = int(cls_id)
                    track_age[tid] += 1
                    track_class_votes[tid][cls_id] += float(conf)
                    stable_cls = get_stable_class(tid, cls_id)

                    x1, y1_r, x2, y2_r = map(int, box)
                    y1 = y1_r + roi_y
                    y2 = y2_r + roi_y
                    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0

                    if tid not in track_origin:
                        track_origin[tid] = (cx, cy)

                    speed_kmh = 0.0
                    is_abnormal = False

                    if tid in prev_positions:
                        px, py = prev_positions[tid]
                        dx, dy = cx - px, cy - py
                        step_dist = math.hypot(dx, dy)
                        track_total_dist[tid] += step_dist
                        ppm = pixels_per_meter_at_y(cy, roi_y, h)
                        raw_speed = min((step_dist / ppm) * effective_fps * 3.6, 120.0)
                        prev_spd = vehicle_speeds.get(tid, raw_speed)
                        if abs(raw_speed - prev_spd) > 30.0:
                            raw_speed = prev_spd + (30.0 if raw_speed > prev_spd else -30.0)
                        speed_kmh = 0.7 * prev_spd + 0.3 * raw_speed
                        vehicle_speeds[tid] = speed_kmh

                    prev_positions[tid] = (cx, cy)

                    # Phase 3: Check if vehicle is parked/stationary
                    ox, oy = track_origin[tid]
                    net_disp = math.hypot(cx - ox, cy - oy)
                    is_parked = (net_disp < MIN_MOVE_PX_FOR_COUNT and track_total_dist[tid] < MIN_MOVE_PX_FOR_COUNT * 1.5)

                    if is_parked:
                        continue

                    moving_in_frame += 1

                    if track_age[tid] >= MIN_TRACK_AGE_FOR_ALERTS and tid in vehicle_speeds:
                        prev_spd = vehicle_speeds[tid]
                        if prev_spd > 28.0 and speed_kmh < 4.0:
                            add_alert(f"acc_{tid}", "ACCIDENT/ABNORMAL", f"Vehicle ID {tid} ({VEHICLE_CLASSES[stable_cls]}) stopped suddenly.")
                            is_abnormal = True
                        if abs(dx) > w * 0.14:
                            add_alert(f"swerve_{tid}", "ABNORMAL MOVEMENT", f"Vehicle ID {tid} ({VEHICLE_CLASSES[stable_cls]}) swerved suddenly.")
                            is_abnormal = True
                        if NORMAL_FLOW_DIRECTION == "DOWN" and dy < -6.0 and speed_kmh > 5.0:
                            add_alert(f"wrong_{tid}", "WRONG-WAY DRIVING", f"Vehicle ID {tid} ({VEHICLE_CLASSES[stable_cls]}) moved against traffic flow.")
                            is_abnormal = True
                        elif NORMAL_FLOW_DIRECTION == "UP" and dy > 6.0 and speed_kmh > 5.0:
                            add_alert(f"wrong_{tid}", "WRONG-WAY DRIVING", f"Vehicle ID {tid} ({VEHICLE_CLASSES[stable_cls]}) moved against traffic flow.")
                            is_abnormal = True
                        if abs(dx) >= ZIGZAG_MIN_DX:
                            curr_dir = 1 if dx > 0 else -1
                            last_dir = vehicle_last_dx_dir.get(tid, 0)
                            if last_dir != 0 and curr_dir != last_dir:
                                vehicle_zigzag_count[tid] = vehicle_zigzag_count.get(tid, 0) + 1
                                if vehicle_zigzag_count[tid] >= ZIGZAG_REVERSALS:
                                    add_alert(f"zig_{tid}", "ZIG-ZAG/RASH DRIVING", f"Vehicle ID {tid} ({VEHICLE_CLASSES[stable_cls]}) showed repeated lane weaving.")
                                    is_abnormal = True
                            vehicle_last_dx_dir[tid] = curr_dir
                        if speed_kmh > OVERSPEED_THRESHOLD:
                            overspeed_streak[tid] = overspeed_streak.get(tid, 0) + 1
                            if overspeed_streak[tid] >= 4:
                                add_alert(f"spd_{tid}", "OVERSPEED", f"Vehicle ID {tid} ({VEHICLE_CLASSES[stable_cls]}) at {speed_kmh:.1f} km/h.")
                        else:
                            overspeed_streak[tid] = 0

                    if tid not in crossed_any:
                        ax, ay, bx, by = 0, line_y, w, line_y
                        s1 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
                        s2 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
                        if s1 * s2 <= 0 and s1 != s2:
                            t = s1 / (s1 - s2)
                            ix = px + t * (cx - px)
                            if ax <= ix <= bx:
                                if s1 < 0 and s2 >= 0:
                                    crossed_in.add(tid)
                                else:
                                    crossed_out.add(tid)
                                crossed_any.add(tid)

                    tries = ocr_attempts.get(tid, 0)
                    if tid not in vehicle_plates and tries < MAX_OCR_TRIES and speed_kmh > OVERSPEED_THRESHOLD:
                        ocr_attempts[tid] = tries + 1
                        plate = read_plate_from_vehicle(frame, x1, y1, x2, y2)
                        if plate:
                            vehicle_plates[tid] = plate
                            if plate in plate_owner and plate_owner[plate] != tid:
                                msg = f"Duplicate plate '{plate}' on ID {tid} (prev ID {plate_owner[plate]})."
                                duplicate_events.append(msg)
                                add_alert(f"dup_{plate}_{tid}", "DUPLICATE VEHICLE", msg)
                            else:
                                plate_owner[plate] = tid

                    maybe_issue_fine(tid, stable_cls, speed_kmh)

                    plate_text = vehicle_plates.get(tid, "...")
                    is_fined = tid in fined_tids
                    color = (0, 0, 255) if (speed_kmh > OVERSPEED_THRESHOLD or is_fined or is_abnormal) else COLORS[stable_cls]

                    if (y2 - y1) < 42:
                        label = f"#{tid} {VEHICLE_CLASSES[stable_cls][:3]}"
                    else:
                        label = f"ID:{tid} {VEHICLE_CLASSES[stable_cls]} | {speed_kmh:.1f}km/h"
                        if plate_text != "...":
                            label += f" | [{plate_text}]"
                        if is_fined:
                            label += f" | FINE:Rs.{fined_tids[tid]}"
                        elif is_abnormal:
                            label += " | ABNORMAL"

                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    draw_label_pill(frame, label, x1, y1, color, w, h, occupied_rects)

            peak_frame_vehicles = max(peak_frame_vehicles, moving_in_frame)
            moving_total = sum(
                1 for tid in track_class_votes
                if track_total_dist.get(tid, 0.0) >= MIN_MOVE_PX_FOR_COUNT
            )
            mode_str = "NIGHT" if is_night else "DAY"
            cong_str = "HIGH" if moving_in_frame >= CONGESTION_HIGH_THRESHOLD else ("MODERATE" if moving_in_frame >= CONGESTION_MOD_THRESHOLD else "LOW")
            cv2.rectangle(frame, (0, 0), (w, 34), (0, 0, 0), -1)
            cv2.putText(frame, f"TOT:{moving_total} IN:{len(crossed_in)} OUT:{len(crossed_out)} | {mode_str} | CONG:{cong_str} | FINES:{len(fines_list)}", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (255, 255, 255), 1, cv2.LINE_AA)
            out.write(frame)
    finally:
        cap.release()
        if out is not None:
            out.release()

    if not transcode_to_h264(raw_output_path, output_path):
        shutil.move(raw_output_path, output_path)
    elif os.path.exists(raw_output_path):
        os.remove(raw_output_path)

    LATEST_OUTPUT_PATH = output_path
    LATEST_REPORT_PATH = report_path

    # Phase 3: Exclude parked vehicles from final counts
    final_counts = {1: 0, 2: 0, 3: 0, 5: 0, 7: 0}
    moving_speeds = []
    for tid in track_class_votes:
        if track_total_dist.get(tid, 0.0) < MIN_MOVE_PX_FOR_COUNT:
            continue
        voted_cls = get_stable_class(tid, 2)
        final_counts[voted_cls] += 1
        if tid in vehicle_speeds:
            moving_speeds.append(vehicle_speeds[tid])

    total_two_wheelers = final_counts[1] + final_counts[3]
    total_fine_amount = sum(f["fine_amount"] for f in fines_list)
    overall_lighting = "NIGHT" if night_frames > (frames_processed * 0.4) else "DAY"
    avg_speed_final = round(sum(moving_speeds) / len(moving_speeds), 1) if moving_speeds else 0.0
    if peak_frame_vehicles >= CONGESTION_HIGH_THRESHOLD and avg_speed_final < 25.0:
        overall_congestion = "HIGH"
        add_alert("cong_high", "CONGESTION", f"High congestion detected (peak {peak_frame_vehicles} vehicles, avg {avg_speed_final:.1f} km/h).")
    elif peak_frame_vehicles >= CONGESTION_HIGH_THRESHOLD or (peak_frame_vehicles >= CONGESTION_MOD_THRESHOLD and avg_speed_final < 35.0):
        overall_congestion = "MODERATE"
    else:
        overall_congestion = "LOW"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with open(report_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Metric", "Value"])
        writer.writerow(["Job ID", job_id])
        writer.writerow(["Video File", file.filename])
        writer.writerow(["Analyzed By", username])
        writer.writerow(["Frames Processed", frames_processed])
        writer.writerow(["Cars", final_counts[2]])
        writer.writerow(["Motorcycles/Bicycles", total_two_wheelers])
        writer.writerow(["Buses", final_counts[5]])
        writer.writerow(["Trucks", final_counts[7]])
        writer.writerow(["Entries (IN)", len(crossed_in)])
        writer.writerow(["Exits (OUT)", len(crossed_out)])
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

    conn = get_db()
    c = conn.cursor()
    c.execute("""
        INSERT INTO detection_logs
        (username, filename, cars, motorcycles, buses, trucks, avg_speed, plates_json,
         created_at, entries, exits, congestion_level, lighting_mode, duplicate_count, alerts_json, total_fines, job_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        username, file.filename, final_counts[2], total_two_wheelers, final_counts[5], final_counts[7],
        avg_speed_final, json.dumps(vehicle_plates), now_str,
        len(crossed_in), len(crossed_out), overall_congestion, overall_lighting, len(duplicate_events),
        json.dumps(alerts), total_fine_amount, job_id,
    ))
    for fn in fines_list:
        c.execute("""
            INSERT INTO fines
            (username, filename, track_id, vehicle_type, plate, speed_kmh, speed_limit, fine_amount, status, created_at, job_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'UNPAID', ?, ?)
        """, (
            username, file.filename, fn["track_id"], fn["vehicle_type"], fn["plate"],
            fn["speed_kmh"], fn["speed_limit"], fn["fine_amount"], now_str, job_id,
        ))
    conn.commit()
    conn.close()

    return {
        "job_id": job_id,
        "frames_processed": frames_processed,
        "total_detections": {
            "Car": final_counts[2],
            "Motorcycle": total_two_wheelers,
            "Bus": final_counts[5],
            "Truck": final_counts[7],
        },
        "avg_speed_kmh": avg_speed_final,
        "entries": len(crossed_in),
        "exits": len(crossed_out),
        "congestion_level": overall_congestion,
        "lighting_mode": overall_lighting,
        "duplicate_events": duplicate_events,
        "alerts": alerts,
        "detected_plates": vehicle_plates,
        "fines": fines_list,
        "total_fine_amount": total_fine_amount,
        "download_url": f"/download/{job_id}",
        "report_url": f"/download-report/{job_id}",
    }


@app.get("/download")
def download_video():
    return FileResponse(LATEST_OUTPUT_PATH, media_type="video/mp4", filename="traffic_output.mp4")


@app.get("/download/{job_id}")
def download_job_video(job_id: str):
    path = os.path.join(ARTIFACTS_DIR, job_id, "output.mp4")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Job video not found")
    return FileResponse(path, media_type="video/mp4", filename=f"traffic_output_{job_id[:8]}.mp4")


@app.get("/download-report")
def download_report():
    return FileResponse(LATEST_REPORT_PATH, media_type="text/csv", filename="traffic_report.csv")


@app.get("/download-report/{job_id}")
def download_job_report(job_id: str):
    path = os.path.join(ARTIFACTS_DIR, job_id, "report.csv")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Job report not found")
    return FileResponse(path, media_type="text/csv", filename=f"traffic_report_{job_id[:8]}.csv")


@app.get("/admin/export-history")
def export_history_csv(_admin: dict = Depends(require_admin)):
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT id, username, filename, cars, motorcycles, buses, trucks, avg_speed,
               entries, exits, congestion_level, lighting_mode, duplicate_count, total_fines, created_at
        FROM detection_logs ORDER BY id DESC
    """)
    rows = c.fetchall()
    conn.close()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "User", "File", "Cars", "Motorcycles", "Buses", "Trucks", "Avg Speed", "Entries", "Exits", "Congestion", "Lighting", "Duplicates", "Fines (INR)", "Date"])
    writer.writerows(rows)
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=historical_traffic_data.csv"})

@app.get("/ready")
def ready_check():
    db_ok = os.path.isfile("users.db")
    art_ok = os.path.isdir("artifacts")
    return {"ready": db_ok and art_ok, "db": db_ok, "artifacts": art_ok}
