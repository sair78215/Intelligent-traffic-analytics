import csv
import hashlib
import io
import json
import math
import re
import shutil
import sqlite3
from datetime import datetime
import cv2
import easyocr
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse
from ultralytics import YOLO

app = FastAPI()

DB_PATH = "users.db"
MODEL_PATH = "yolov8s_openvino_model"
VEHICLE_CLASSES = {1: "Bicycle", 2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck"}
COLORS = {1: (255, 255, 0), 2: (0, 255, 0), 3: (255, 165, 0), 5: (255, 0, 0), 7: (0, 0, 255)}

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

print("Loading EasyOCR reader for number plates...")
ocr_reader = easyocr.Reader(["en"], gpu=False)

print("Loading YOLO model...")
model = YOLO(MODEL_PATH)


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def init_db():
    conn = sqlite3.connect(DB_PATH)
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
    ]
    for col_name, col_def in new_cols:
        try:
            c.execute(f"ALTER TABLE detection_logs ADD COLUMN {col_name} {col_def}")
        except sqlite3.OperationalError:
            pass
    c.execute("SELECT id FROM users WHERE username = 'admin'")
    if not c.fetchone():
        c.execute(
            "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            ("admin", hash_password("admin123"), "admin", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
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
INDIAN_PLATE_RE = re.compile(r"^(?:[A-Z]{2}\d{2}[A-Z]{1,2}\d{4}|\d{2}BH\d{4}[A-Z]{1,2})$")

def clean_plate_text(text: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", text.upper())
    if len(cleaned) == 10:
        if cleaned[2:4] == "BH":
            cleaned = cleaned[:2].translate(TO_DIGIT) + "BH" + cleaned[4:8].translate(TO_DIGIT) + cleaned[8:].translate(TO_LETTER)
        else:
            cleaned = cleaned[:2].translate(TO_LETTER) + cleaned[2:4].translate(TO_DIGIT) + cleaned[4:6].translate(TO_LETTER) + cleaned[6:].translate(TO_DIGIT)
    elif len(cleaned) == 9:
        cleaned = cleaned[:2].translate(TO_LETTER) + cleaned[2:4].translate(TO_DIGIT) + cleaned[4:5].translate(TO_LETTER) + cleaned[5:].translate(TO_DIGIT)
    return cleaned if INDIAN_PLATE_RE.match(cleaned) else ""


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


@app.get("/", response_class=HTMLResponse)
def home():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()


@app.post("/register")
def register(username: str = Form(...), password: str = Form(...), role: str = Form("user")):
    role = role.lower()
    if role not in ("user", "admin"):
        raise HTTPException(status_code=400, detail="Role must be 'user' or 'admin'")
    if len(username.strip()) < 3 or len(password) < 4:
        raise HTTPException(status_code=400, detail="Username min 3 chars, password min 4 chars")
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute(
            "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            (username.strip(), hash_password(password), role, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
        conn.close()
        return {"message": f"{role.title()} account created successfully!", "username": username.strip(), "role": role}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Username already exists")


@app.post("/login")
def login(username: str = Form(...), password: str = Form(...)):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "SELECT username, role FROM users WHERE username = ? AND password_hash = ?",
        (username.strip(), hash_password(password)),
    )
    row = c.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return {"message": "Login successful", "username": row[0], "role": row[1]}


@app.get("/admin/users")
def get_all_users():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, username, role, created_at FROM users ORDER BY id ASC")
    rows = [
        {"id": r[0], "serial_no": i + 1, "username": r[1], "role": r[2], "created_at": r[3]}
        for i, r in enumerate(c.fetchall())
    ]
    conn.close()
    return {"users": rows}


@app.get("/admin/logs")
def get_all_logs():
    conn = sqlite3.connect(DB_PATH)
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
    conn.close()
    return {"logs": rows}


@app.get("/admin/fines")
def get_all_fines():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT id, username, filename, track_id, vehicle_type, plate,
               speed_kmh, speed_limit, fine_amount, status, created_at
        FROM fines ORDER BY id DESC
    """)
    rows = [
        {
            "id": r[0], "username": r[1], "filename": r[2], "track_id": r[3],
            "vehicle_type": r[4], "plate": r[5], "speed_kmh": r[6],
            "speed_limit": r[7], "fine_amount": r[8], "status": r[9], "created_at": r[10],
        }
        for r in c.fetchall()
    ]
    conn.close()
    return {"fines": rows}


@app.get("/admin/analytics")
def get_historical_analytics():
    conn = sqlite3.connect(DB_PATH)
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
def get_user_profile(user_id: int):
    conn = sqlite3.connect(DB_PATH)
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
def delete_user(user_id: int):
    conn = sqlite3.connect(DB_PATH)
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
    conn.commit()
    conn.close()
    return {"message": f"User '{row[0]}' and their logs were deleted."}


@app.post("/detect")
def detect_vehicles(file: UploadFile = File(...), username: str = Form("guest")):
    input_path, output_path, report_path = "uploaded_video.mp4", "web_output.mp4", "latest_traffic_report.csv"
    with open(input_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    cap = cv2.VideoCapture(input_path)
    orig_w, orig_h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    if orig_w > PROCESS_WIDTH:
        w, h = PROCESS_WIDTH, int(orig_h * (PROCESS_WIDTH / orig_w))
    else:
        w, h = orig_w, orig_h

    line_y = int(h * 0.55)
    effective_fps = fps / FRAME_SKIP
    out = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*"mp4v"), effective_fps, (w, h))

    counted_ids = {1: set(), 2: set(), 3: set(), 5: set(), 7: set()}
    prev_positions, vehicle_speeds, vehicle_max_speed = {}, {}, {}
    vehicle_last_dx_dir, vehicle_zigzag_count = {}, {}
    vehicle_plates, plate_owner, ocr_attempts = {}, {}, {}
    fined_tids = {}
    fines_list = []
    duplicate_events, alerts, seen_alert_keys = [], [], set()
    crossed_in, crossed_out = set(), set()
    peak_frame_vehicles, night_frames, raw_frame_idx, frames_processed = 0, 0, 0, 0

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

        results = model.track(frame, persist=True, tracker="bytetrack_bikes.yaml", imgsz=640, conf=0.07, iou=0.45, classes=[1, 2, 3, 5, 7], verbose=False)[0]
        active_in_frame = 0
        cv2.line(frame, (0, line_y), (w, line_y), (0, 255, 255), 2)

        if results.boxes.id is not None:
            boxes = results.boxes.xyxy.cpu().numpy()
            ids = results.boxes.id.int().cpu().numpy()
            clss = results.boxes.cls.int().cpu().numpy()
            active_in_frame = len(ids)

            for box, track_id, cls_id in zip(boxes, ids, clss):
                tid = int(track_id)
                counted_ids[cls_id].add(tid)
                x1, y1, x2, y2 = map(int, box)
                cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                speed_kmh = 0.0
                is_abnormal = False

                if tid in prev_positions:
                    px, py = prev_positions[tid]
                    dx, dy = cx - px, cy - py
                    raw_speed = (math.hypot(dx, dy) / PIXELS_PER_METER) * effective_fps * 3.6
                    prev_spd = vehicle_speeds.get(tid, raw_speed)
                    speed_kmh = 0.7 * prev_spd + 0.3 * raw_speed

                    if prev_spd > 28.0 and raw_speed < 4.0:
                        add_alert(f"acc_{tid}", "ACCIDENT/ABNORMAL", f"Vehicle ID {tid} ({VEHICLE_CLASSES[cls_id]}) stopped suddenly.")
                        is_abnormal = True
                    if (raw_speed - prev_spd) > RAPID_ACCEL_THRESHOLD and prev_spd > 2.0:
                        add_alert(f"accel_{tid}", "RAPID ACCELERATION", f"Vehicle ID {tid} ({VEHICLE_CLASSES[cls_id]}) accelerated suddenly.")
                        is_abnormal = True
                    if abs(dx) > w * 0.14:
                        add_alert(f"swerve_{tid}", "ABNORMAL MOVEMENT", f"Vehicle ID {tid} ({VEHICLE_CLASSES[cls_id]}) swerved suddenly.")
                        is_abnormal = True
                    if NORMAL_FLOW_DIRECTION == "DOWN" and dy < -6.0:
                        add_alert(f"wrong_{tid}", "WRONG-WAY DRIVING", f"Vehicle ID {tid} ({VEHICLE_CLASSES[cls_id]}) moved against traffic flow.")
                        is_abnormal = True
                    elif NORMAL_FLOW_DIRECTION == "UP" and dy > 6.0:
                        add_alert(f"wrong_{tid}", "WRONG-WAY DRIVING", f"Vehicle ID {tid} ({VEHICLE_CLASSES[cls_id]}) moved against traffic flow.")
                        is_abnormal = True
                    if abs(dx) >= ZIGZAG_MIN_DX:
                        curr_dir = 1 if dx > 0 else -1
                        last_dir = vehicle_last_dx_dir.get(tid, 0)
                        if last_dir != 0 and curr_dir != last_dir:
                            vehicle_zigzag_count[tid] = vehicle_zigzag_count.get(tid, 0) + 1
                            if vehicle_zigzag_count[tid] >= ZIGZAG_REVERSALS:
                                add_alert(f"zig_{tid}", "ZIG-ZAG/RASH DRIVING", f"Vehicle ID {tid} ({VEHICLE_CLASSES[cls_id]}) showed repeated lane weaving.")
                                is_abnormal = True
                        vehicle_last_dx_dir[tid] = curr_dir
                    if speed_kmh > OVERSPEED_THRESHOLD:
                        add_alert(f"spd_{tid}", "OVERSPEED", f"Vehicle ID {tid} ({VEHICLE_CLASSES[cls_id]}) at {speed_kmh:.1f} km/h.")
                    if (py < line_y + 15 and cy >= line_y - 15):
                        crossed_in.add(tid)
                    elif (py > line_y - 15 and cy <= line_y + 15):
                        crossed_out.add(tid)
                    vehicle_speeds[tid] = speed_kmh
                prev_positions[tid] = (cx, cy)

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

                maybe_issue_fine(tid, cls_id, speed_kmh)

                plate_text = vehicle_plates.get(tid, "...")
                is_fined = tid in fined_tids
                color = (0, 0, 255) if (speed_kmh > OVERSPEED_THRESHOLD or is_fined or is_abnormal) else COLORS[cls_id]
                label = f"ID:{tid} {VEHICLE_CLASSES[cls_id]} | {speed_kmh:.1f}km/h | [{plate_text}]"
                if is_fined:
                    label += f" | FINE:Rs.{fined_tids[tid]}"
                elif is_abnormal:
                    label += " | ABNORMAL"
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(frame, label, (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.43, color, 2)

        peak_frame_vehicles = max(peak_frame_vehicles, active_in_frame)
        total = sum(len(v) for v in counted_ids.values())
        mode_str = "NIGHT" if is_night else "DAY"
        cong_str = "HIGH" if active_in_frame >= CONGESTION_HIGH_THRESHOLD else ("MODERATE" if active_in_frame >= CONGESTION_MOD_THRESHOLD else "LOW")
        cv2.rectangle(frame, (0, 0), (w, 34), (0, 0, 0), -1)
        cv2.putText(frame, f"TOT:{total} IN:{len(crossed_in)} OUT:{len(crossed_out)} | {mode_str} | CONG:{cong_str} | FINES:{len(fines_list)}", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (255, 255, 255), 1)
        out.write(frame)

    cap.release()
    out.release()

    total_two_wheelers = len(counted_ids[1]) + len(counted_ids[3])
    total_fine_amount = sum(f["fine_amount"] for f in fines_list)
    overall_lighting = "NIGHT" if night_frames > (frames_processed * 0.4) else "DAY"
    if peak_frame_vehicles >= CONGESTION_HIGH_THRESHOLD:
        overall_congestion = "HIGH"
        add_alert("cong_high", "CONGESTION", f"High congestion detected (peak {peak_frame_vehicles} vehicles).")
    elif peak_frame_vehicles >= CONGESTION_MOD_THRESHOLD:
        overall_congestion = "MODERATE"
    else:
        overall_congestion = "LOW"
    avg_speed_final = round(sum(vehicle_speeds.values()) / len(vehicle_speeds), 1) if vehicle_speeds else 0.0
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with open(report_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Metric", "Value"])
        writer.writerow(["Video File", file.filename])
        writer.writerow(["Analyzed By", username])
        writer.writerow(["Frames Processed", frames_processed])
        writer.writerow(["Cars", len(counted_ids[2])])
        writer.writerow(["Motorcycles/Bicycles", total_two_wheelers])
        writer.writerow(["Buses", len(counted_ids[5])])
        writer.writerow(["Trucks", len(counted_ids[7])])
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

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO detection_logs
        (username, filename, cars, motorcycles, buses, trucks, avg_speed, plates_json,
         created_at, entries, exits, congestion_level, lighting_mode, duplicate_count, alerts_json, total_fines)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        username, file.filename, len(counted_ids[2]), total_two_wheelers, len(counted_ids[5]), len(counted_ids[7]),
        avg_speed_final, json.dumps(vehicle_plates), now_str,
        len(crossed_in), len(crossed_out), overall_congestion, overall_lighting, len(duplicate_events),
        json.dumps(alerts), total_fine_amount,
    ))
    for fn in fines_list:
        c.execute("""
            INSERT INTO fines
            (username, filename, track_id, vehicle_type, plate, speed_kmh, speed_limit, fine_amount, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'UNPAID', ?)
        """, (
            username, file.filename, fn["track_id"], fn["vehicle_type"], fn["plate"],
            fn["speed_kmh"], fn["speed_limit"], fn["fine_amount"], now_str,
        ))
    conn.commit()
    conn.close()

    return {
        "frames_processed": frames_processed,
        "total_detections": {"Car": len(counted_ids[2]), "Motorcycle": total_two_wheelers, "Bus": len(counted_ids[5]), "Truck": len(counted_ids[7])},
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
        "download_url": "/download",
        "report_url": "/download-report",
    }


@app.get("/download")
def download_video():
    return FileResponse("web_output.mp4", media_type="video/mp4", filename="ensemble_traffic_output.mp4")


@app.get("/download-report")
def download_report():
    return FileResponse("latest_traffic_report.csv", media_type="text/csv", filename="traffic_report.csv")


@app.get("/admin/export-history")
def export_history_csv():
    conn = sqlite3.connect(DB_PATH)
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

