# Intelligent Traffic Analytics — Output Audit & Industry-Level Upgrade Blueprint

> **Audit Mode:** Strictly **read-only**. Zero existing project files were modified.  
> **Evidence Inspected:** [app.py](file:///c:/Users/reddy/OneDrive/Desktop/project/Intelligent-traffic-analytics/app.py), [index.html](file:///c:/Users/reddy/OneDrive/Desktop/project/Intelligent-traffic-analytics/index.html), [bytetrack_bikes.yaml](file:///c:/Users/reddy/OneDrive/Desktop/project/Intelligent-traffic-analytics/bytetrack_bikes.yaml), [main.py](file:///c:/Users/reddy/OneDrive/Desktop/project/Intelligent-traffic-analytics/main.py), [benchmark.py](file:///c:/Users/reddy/OneDrive/Desktop/project/Intelligent-traffic-analytics/benchmark.py), `latest_traffic_report.csv`, `users.db` (metadata & logs only, no password hashes), `uploaded_video.mp4`, `web_output.mp4` (metadata + 4 visually inspected output frames).

---

## 1. Executive Summary

Your app **runs end-to-end**, processes videos, draws bounding boxes, logs summaries to SQLite, and exports MP4/CSV reports — a solid working prototype. However, inspecting the **actual output video frames, CSV report, and SQLite logs** reveals several **critical engineering, accuracy, reliability, and security defects** that cause:

- **Non-deterministic counts** across identical runs of the same video (`56/23/7/24` vs. `57/21/7/23`).
- **Severe tracker ID leakage** across uploads (Track IDs climbing past `1460` and a parked car `ID:3` persisting from an earlier run).
- **0% license plate / E-Challan capture rate** across **all 4 recorded runs** (`0` plates, `0` fines).
- **Missed foreground motorcycles** (in sampled frame 160, **all 5 visible motorcycles** had no bounding box; in frame 230, **3 of 4** were missed).
- **91% line-crossing miss rate** (`90` total vehicles counted, only `6 IN + 2 OUT = 8` crossed the counting line).
- **Alert fatigue** (**63 alerts in 18.38 seconds** = `3.4 alerts/sec`), including a **parked car** triggering `RAPID ACCELERATION`.
- **Bloated, slow, browser-unfriendly output video** (`18.38 s`, `3.7 MB` H.264 input → `66 s` processing time, `12.7 MB` `FMP4`/`mp4v` output with **half the frames**).
- **Major security gaps** (no backend auth/RBAC, open `admin` self-registration, unsalted SHA-256, stored XSS via `innerHTML`).

Below is the verified issue breakdown, followed by an **industry-level target architecture** and a **safe, non-breaking phased upgrade plan**.

---

## 2. Verified Snapshot of Actual Project Output

### 2.1 Run Comparison from `users.db` (`detection_logs`)

All 4 runs analyzed the **exact same video** (`WhatsApp Video 2026-12-23 at 9.06.50 PM.mp4`):

| Log ID | User | Timestamp | Cars | Moto/Bike | Bus | Truck | Avg Speed | IN / OUT | Cong. | Light | Plates | Fines | Alerts |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `#1` | `divya` | `2026-12-23 21:51:33` | 56 | 23 | 7 | 24 | 44.9 | 6 / 2 | HIGH | DAY | **0** | **0** | 63 |
| `#2` | `divya` | `2026-12-24 11:50:39` | 56 | 23 | 7 | 24 | 45.0 | 6 / 2 | HIGH | DAY | **0** | **0** | 62 |
| `#3` | `admin` | `2026-12-25 15:16:09` | 56 | 23 | 7 | 24 | 45.0 | 6 / 2 | HIGH | DAY | **0** | **0** | 62 |
| `#4` | `admin` | `2026-12-25 15:17:46` | **57** | **21** | 7 | **23** | **45.7** | 6 / 2 | HIGH | DAY | **0** | **0** | **63** |

> Notice **`log#3` → `log#4`** (same server session, back-to-back runs ~97 seconds apart): counts, average speed, and alert counts **mutated on the exact same video** because the tracker state was never reset.

### 2.2 Latest Run Breakdown (`latest_traffic_report.csv`, `log#4`)

- **Processed Frames:** `275` of `550` (`FRAME_SKIP = 2`)
- **Total Alerts:** `63` in `18.38 s` (`3.4 alerts/sec`):
  - `OVERSPEED`: **32** (min `60.0 km/h`, max **`129.5 km/h`**, top 5: `129.5, 123.9, 118.0, 88.6, 86.9`)
  - `RAPID ACCELERATION`: **25** (includes parked `ID 3`!)
  - `WRONG-WAY DRIVING`: **4**
  - `ABNORMAL MOVEMENT`: **1**
  - `CONGESTION`: **1**
- **IDs Switching Class Inside Alerts Alone (`log#4`):** **4 IDs** (`740`: Car/Truck, `1081`: Car/Truck, `1357`: Car/Truck, `1377`: Bus/Car). Additionally, `ID 746` was logged as **`Bus`** in the CSV alerts (`L28–L30`) and rendered as **`Truck`** in output frame 10.
- **Max Track ID Seen in Alerts:** **`1460`** (for a video with ~90 counted vehicles — direct proof of tracker ID leak from `log#3`!).

### 2.3 Video Performance & Encoding Comparison

| Metric | Input (`uploaded_video.mp4`) | Output (`web_output.mp4`) | Change |
| :--- | :--- | :--- | :--- |
| Resolution | `478 × 850` (portrait) | `478 × 850` | Same |
| Codec | `h264` | `FMP4` (`mp4v`) | **Worse browser compatibility** |
| FPS | `29.92` | `14.96` | **-50% smoothness** |
| Frames | `550` | `275` | **-50% frames** |
| Duration | `18.38 s` | `18.38 s` | Same |
| File Size | **`3.72 MB`** | **`12.76 MB`** | **+243% (3.4× larger!)** |
| Processing Time | — | **`~66 s`** (mtime `15:16:40` → `15:17:46`) | **3.6× slower than real-time** (`~4.2` processed FPS) |
| Mean Brightness | — | `130.0–132.1` (sampled frames 10, 80, 160, 230) | Correctly detected as `DAY` (`>= 85`) |

### 2.4 Visual Frame Inspection Summary (`web_output.mp4`)

| Frame # | Observed Ground Truth & Rendering Issues |
| :--- | :--- |
| **10** | `TOT:16 IN:1 OUT:0`. IDs already start at `743, 746, 763, 764`, while the **parked brown car** on the far left carries **`ID:3`** (leaked from the previous run). **3 visible motorcycles** in the road have **no bounding box**. `ID:746` (jeepney) is labeled `Truck` in **red** at `10.2 km/h`. Distant labels pile on top of each other along the yellow line. `ID:743` text clips slightly at the right edge. |
| **80** | `TOT:47 IN:2 OUT:0`. Motorcycles are drawn in **blue** (BGR bug). **2 of 4** foreground/midground motorcycles are missed. `ID:865` (jeepney) is `Truck` in **red** at `18.7 km/h`. Right-edge labels (`ID:741`, `ID:893`) are clipped off-screen. Far-lane cars show `2.9–5.8 km/h` while foreground cars show `51.5–52.3 km/h` (huge perspective error). |
| **160** | `TOT:66 IN:4 OUT:0`. **All 5 visible motorcycles have ZERO detections.** `ID:902` (foreground SUV) turns red at `65.5 km/h` with plate `[...]` (unreadable). Heavy label collision across the yellow line. |
| **230** | `TOT:90 IN:6 OUT:2` (only **8/90** crossed the line!). **3 of 4** visible motorcycles are missed (including a scooter right beside the white jeepney). `ID:1081` (white jeepney) shows red `Truck | 41.7 km/h` with clipped label. `ID:3` parked car is still tracked at `1.5 km/h`. |

---

## 3. Complete Issue Registry (Verified & Prioritized)

### P0 — Critical (Breaks Accuracy, Determinism, or Security)

| ID | Issue | Location | Proof / Impact |
| :--- | :--- | :--- | :--- |
| **P0-1** | **ByteTrack state leaks across uploads** | `app.py:44, 419` | Global `model` with `persist=True` never resets predictor/tracker between calls. Caused `ID:3` parked car leak, Track ID `1460`, and mutated counts between `log#3` and `log#4`. |
| **P0-2** | **Concurrent uploads overwrite each other** | `app.py:353, 616, 621` | Single hardcoded `uploaded_video.mp4`, `web_output.mp4`, and `latest_traffic_report.csv`, plus shared global `model`. Two users uploading simultaneously corrupt both runs and downloads. |
| **P0-3** | **No backend authentication or RBAC** | `app.py:169–349, 352, 614–645` | `/admin/*`, `DELETE /admin/users/{id}`, `/detect`, `/download`, `/download-report` have **zero** token/session/role checks. Role gating is client-side only (`localStorage`). Anyone can call `DELETE /admin/users/2` or register as `role="admin"`. |
| **P0-4** | **Weak password storage & default credentials** | `app.py:47–48, 108–112` | Unsalted `SHA-256` hash + hardcoded `admin`/`admin123` seeded automatically and printed on the login page. |
| **P0-5** | **Stored XSS in frontend tables & alerts** | `index.html` (`renderResults`, `loadAdmin*`) | Server strings (`filename`, `username`, `plate`, `message`) are injected via `innerHTML` without HTML escaping. A malicious filename executes arbitrary JS in an admin's browser. |
| **P0-6** | **Uncalibrated pixel-based speed & distance** | `app.py:29, 440` | `PIXELS_PER_METER = 10.0` ignores camera perspective. Far cars read `1.6–6.9 km/h`, near cars read `52–129.5 km/h` on the exact same road — invalidating overspeed alerts, rapid-accel alerts, and E-Challans. |

### P1 — High (Degrades Core AI Results & Usability)

| ID | Issue | Location | Proof / Impact |
| :--- | :--- | :--- | :--- |
| **P1-1** | **Severe motorcycle/two-wheeler miss rate** | `app.py:419` + `bytetrack_bikes.yaml` | In portrait `478×850` video with ~50% sky/buildings, motorcycles are tiny; `imgsz=640` letterboxing + `new_track_thresh: 0.25` + `FRAME_SKIP = 2` misses 50–100% of visible motorcycles in sampled frames. |
| **P1-2** | **0% ANPR / E-Challan capture rate** | `app.py:28, 143–159, 477–487` | (a) OCR runs on the entire lower 55% of the vehicle crop (no plate detector); (b) `MAX_OCR_TRIES = 1` tries only **once**; (c) strict **Indian-only** regex rejects non-Indian plates (note: test video shows jeepneys — Philippines-style plates); (d) `conf > 0.15` has no multi-frame consensus. Result: **0 plates, 0 fines** across all 4 runs. |
| **P1-3** | **Alert storm / false positives** | `app.py:444–469` | **63 alerts in 18.38 s** (`3.4/s`). Parked `ID 3` triggered `RAPID ACCELERATION` due to box jitter; perspective growth triggered 25 `RAPID ACCELERATION` alerts; hardcoded `NORMAL_FLOW_DIRECTION = "DOWN"` triggers false `WRONG-WAY DRIVING` for opposite lanes/cameras. |
| **P1-4** | **Counting line misplaced + overlapping band** | `app.py:365, 470–473` | Fixed `line_y = int(h * 0.55)` lands near the horizon on portrait videos (**8/90 crossed = 91% missed**). Also `py < line_y + 15 and cy >= line_y - 15` overlaps with the `OUT` check across a 30-px band, allowing a slow vehicle to be counted as both `IN` and `OUT`. |
| **P1-5** | **Class flicker double-counting** | `app.py:431` | `counted_ids[cls_id].add(tid)` counts the same vehicle in multiple classes (`740`, `1081`, `1357`, `1377`, `746`). Also merges `Bicycle` (1) and `Motorcycle` (3) into `motorcycles`. |
| **P1-6** | **No ROI / parked-vehicle / congestion filtering** | `app.py:31–32, 431, 500–507` | Distant horizon traffic and parked curb cars (`ID:3`) inflate `TOT` and force `CONGESTION: HIGH` (`>= 10` active boxes) on a free-flowing road. |
| **P1-7** | **Blocking synchronous `/detect` with no progress** | `app.py:352` | Takes `~66 s` for an `18.38 s` clip. Longer videos risk HTTP timeouts, browser tab freezes, and zero progress/ETA feedback. |
| **P1-8** | **Output codec bloat & poor browser playback** | `app.py:367` | `mp4v`/`FMP4` produces **3.4× larger files** (`12.76 MB` vs `3.72 MB`) with half the frames, and does not play inline in most browsers (`<video>` requires H.264 `avc1` + `yuv420p` + `faststart`). |

### P2 — Medium (Quality, Maintainability & Visual Polish)

| ID | Issue | Location | Proof / Impact |
| :--- | :--- | :--- | :--- |
| **P2-1** | **RGB vs. BGR color bug** | `app.py:21` | `COLORS` was written in RGB, but OpenCV uses BGR: `Motorcycle` renders **blue**, `Bus` renders **blue**, `Bicycle` renders **cyan**, and `Truck` renders **red** `(0,0,255)` — **identical to the overspeed/violation alert color**. |
| **P2-2** | **Unreadable overlapping labels & clipping** | `app.py:495–500` | No dark background pill, no vertical collision avoidance, no right/top edge clamping. Dense labels blur together and clip off-screen. |
| **P2-3** | **Orphaned DB records & missing constraints** | `app.py:63–107, 344–345` | `DELETE /admin/users/{id}` deletes `detection_logs` but **not** `fines`. No foreign keys, no indexes on `username`/`created_at`/`plate`, no `job_id` linking logs to fines. |
| **P2-4** | **No upload validation or resource cleanup** | `app.py:352–368, 513–514` | Accepts any file size/extension/duration; `cap` and `out` aren't wrapped in `try...finally` (errors leak file handles and leave corrupt MP4s). |
| **P2-5** | **No `requirements.txt`, tests, or Docker** | Repo root | Unreproducible setup; `ensemble-boxes` missing for `benchmark.py`; both `opencv-python` and `opencv-python-headless` installed simultaneously (potential `cv2.imshow` conflict in `main.py`). |
| **P2-6** | **Doc / code mismatch ("Ensemble") & dead file** | `README.md`, `index.html`, `app.py:616`, `fix_plate.py` | Claims an "ensemble AI framework" in UI/docs/filename while `app.py` runs **one model**. `fix_plate.py` is an unfinished 2-line script. `README.md` cuts off mid-instructions. `GET /admin/users/{user_id}` is unused. |
| **P2-7** | **Missing violation evidence artifacts** | `app.py:488–510` | E-Challans store only text metadata — no saved full-frame snapshot, vehicle crop, plate crop, timestamp offset, or confidence score (mandatory for real-world/defensible enforcement). |

### P3 — Low (Polish & Observability)

- Static placeholder metrics on the landing page preview card (`1,284`, `48.6 km/h`, etc.) aren't marked as demo data or fetched from `/admin/analytics`.
- No structured logging (`logging` / JSON logs), request IDs, health endpoint (`/health`, `/ready`), or processing telemetry (FPS, inference latency, OCR time).
- No configurable settings file (`.env` / Pydantic `BaseSettings`); all thresholds are hardcoded globals.
- No pagination/search/filtering on Admin `Users`, `Logs`, and `Fines` tables; no fine status update endpoint (`UNPAID` → `PAID` / `DISPUTED` / `DISMISSED`).

---

## 4. Industry-Level Target Architecture

Below is the production-grade blueprint that keeps the same core strengths (Python, FastAPI, Ultralytics YOLO, ByteTrack, OpenVINO) while fixing every flaw cleanly.

```mermaid
flowchart TD
    Client["Web Dashboard (React/HTML + Inline H.264 Player + ROI Editor)"]
    GW["API Layer (FastAPI + RBAC/JWT + Rate Limit + Upload Validation)"]
    Queue["Job Queue (Celery / ARQ + Redis, or SQLite-backed worker for small setups)"]
    Store[("Object Storage (Local ./artifacts/{job_id}/ or S3/MinIO)")]
    DB[("PostgreSQL (or SQLite WAL mode for local) + Alembic Migrations")]
    Obs["Observability (Structured JSON Logs + /health + Prometheus Metrics)"]

    subgraph Worker["Isolated Per-Job CV Worker (Fresh Tracker Per Job!)"]
        Decode["FFmpeg/OpenCV Decode + ROI Polygon Mask + Auto-Orientation"]
        Detect["YOLOv8s/YOLOv8m (OpenVINO/ONNX/TensorRT, imgSz tuned, dynamic batch)"]
        Track["Fresh ByteTrack / BoT-SORT Instance + Class Majority Voting"]
        Calib["Homography BEV Speed Estimator + Per-Lane Direction Vectors"]
        Gate["Directed Line-Crossing Gate (Signed Cross-Product, Hysteresis)"]
        Rules["Debounced Alert Engine (Min Duration, Cooldown, ROI-Scoped)"]
        ANPR["2-Stage ANPR: Plate Detector -> Best-K Sharpness Crops -> OCR + Majority Vote"]
        Render["Anti-Overlap Pill Renderer + FFmpeg H.264 (avc1, yuv420p, +faststart)"]
    end

    Client <-->|"HTTPS / JWT Cookie / SSE Progress"| GW
    GW <--> DB
    GW --> Queue
    Queue --> Worker
    Worker --> Store
    Worker --> DB
    GW --> Store
    GW --> Obs
    Worker --> Obs
```

### Detailed Upgrades by Engineering Domain

#### A. Detection, Tracking & Counting (Huge Accuracy Jump)
1. **Fresh tracker instance per video job** (fixes **P0-1** permanently): Instantiate/reset the ByteTrack tracker cleanly at the start of every job (`supervision.ByteTrack` or a fresh `YOLO` predictor/reset call). Track IDs always start at `1`, runs become **100% deterministic**.
2. **ROI (Region of Interest) polygon mask** (fixes **P1-1, P1-6**): Restrict detection/counting/congestion to the active road polygon — excludes sky, buildings, distant horizon noise, and parked curb cars like `ID:3`. On portrait videos, cropping tightly to the road ROI **doubles effective pixel size for motorcycles** without increasing inference cost!
3. **Model & tracker tuning for bikes**:
   - Upgrade from raw `imgsz=640` full-frame to **ROI-cropped inference** (or `imgsz=960` / `yolov8m` / `yolo11s` benchmarked against your current `yolov8s`).
   - Run **frame-by-frame or adaptive skip** (if CPU-constrained, skip only when motion is low; or use OpenVINO INT8/FP16 quantization so you can run `FRAME_SKIP = 1` at the same speed!).
   - Replace `counted_ids[cls_id].add(tid)` with **per-track class majority voting** (weighted by detection confidence across frames) so every Track ID gets **one final stable class** — zero double counting (`Bicycle` and `Motorcycle` kept separate, optionally grouped only in UI totals).
4. **Upgrade tracker to BoT-SORT or tuned ByteTrack**: Add `track_buffer` scaled to `effective_fps` (not hardcoded `30` frames!) and optional appearance/ReID matching for occlusions behind buses/trucks.
5. **Signed cross-product counting gates** (fixes **P1-4**): Replace the overlapping `±15 px` band with a proper **directed line segment crossing test** (checking whether trajectory segment `(prev_pt -> curr_pt)` intersects gate segment `(A -> B)` with direction given by the cross product, counting each `tid` **at most once** with a cooldown). Support **user-drawn line & multiple lanes**.

#### B. Speed Calibration & Noise-Free Alert Engine
1. **4-point Homography / Bird's-Eye View (BEV) calibration** (fixes **P0-6**): Map 4 known road corners (e.g., lane markings of known length/width) via `cv2.getPerspectiveTransform` to real-world meters. Every vehicle is measured at its **bottom-center ground contact point** `( (x1+x2)/2, y2 )`, NOT box center!
2. **Robust speed smoothing**: Use a **Savitzky-Golay / Kalman / median sliding window** (e.g., last 5–7 observations) with a physical plausibility clamp (e.g., discard single-frame jumps `> 30 km/h` from box jitter) and minimum track age (`>= 5` frames) before issuing any speed/accel/wrong-way alert.
3. **Debounced, stateful alerts** (fixes **P1-3**):
   - Require condition to persist for **`N` consecutive frames** (e.g., 4+ frames) before firing.
   - Ignore stationary/parked vehicles (`speed < 3 km/h` unless stopped inside an active lane for `> X` seconds).
   - Derive **expected flow direction per lane** (or auto-infer dominant motion vector when not user-configured).
   - Measure **congestion** using a real traffic metric: **ROI occupancy ratio + mean lane speed** (Highway Capacity Manual Level of Service A–F), not raw box count.
   - Severity levels (`INFO`, `WARNING`, `CRITICAL`) + per-track cooldowns.

#### C. Industry-Grade 2-Stage ANPR & E-Challan Pipeline
1. **Stage 1 — Dedicated License Plate Detector**: Use a lightweight YOLOv8/YOLOv11 plate-detection model on the vehicle crop (instead of running OCR blindly on the lower 55% of the car).
2. **Stage 2 — Quality-Gated Multi-Frame OCR**:
   - Score each plate crop by **sharpness (Laplacian variance)**, **width**, **aspect ratio**, and **skew**.
   - Keep the **top `K = 5` sharpest crops** across the vehicle's entire track lifetime (not just 1 frame when `speed > 60`!).
   - Deskew + super-resolve/upscale + CLAHE before OCR.
   - Evaluate **PaddleOCR** (typically faster & more accurate than EasyOCR on CPU) or retain EasyOCR behind a pluggable OCR interface.
   - Apply **character-level majority voting** across the `K` reads to produce a single high-confidence plate + overall confidence score.
3. **Configurable region/plate validators**: Move the Indian regex into a pluggable validator profile (`IN`, `PH`, `US`, `GENERIC`) selectable per job or deployment config — so non-Indian test videos still read plates cleanly while Indian deployments enforce exact Section 183 / Bharat Series validation.
4. **Defensible Evidence Package** (fixes **P2-7**): For every E-Challan, save to `artifacts/{job_id}/evidence/{tid}/`:
   - Full context frame (with timestamp & camera/job metadata overlay)
   - Cropped vehicle image
   - Cropped plate image
   - JSON metadata (`max_speed`, `median_speed`, `ocr_confidence`, `frame_idx`, `timestamp_sec`, `rule_version`)
   - Workflow status: `PENDING_REVIEW` → `APPROVED` / `UNPAID` → `PAID` / `DISPUTED` / `DISMISSED` (human-in-the-loop verification — **industry standard** before issuing real fines).

#### D. Visualization & Browser Video UX
1. **Fix `COLORS` to true BGR** (fixes **P2-1**): Reserve bright red `(0, 0, 255)` **exclusively** for violations/alerts. Use distinct colorblind-safe colors for normal classes (e.g., Car: emerald, Motorcycle: amber/orange, Bicycle: cyan, Bus: purple, Truck: slate-blue).
2. **Clean anti-overlap label renderer** (fixes **P2-2**):
   - Draw dark translucent rounded-rect pill backgrounds behind every label.
   - Clamp every label strictly within `[0, w]` and `[header_h, h]`.
   - Hide verbose plate/speed text on tiny far-away boxes (show compact `ID` badge only when box height `< 45 px`).
   - Add vertical nudge / greedy collision avoidance when boxes overlap.
   - Optional motion trajectory trails (last 15 ground points) and ROI/gate overlay with live `IN` / `OUT` counters.
3. **FFmpeg H.264 Encoding** (fixes **P1-8**): Pipe frames (or post-transcode) with `libx264`, `-pix_fmt yuv420p`, `-crf 23`, `-preset veryfast`, `-movflags +faststart`. Result: **~3–5× smaller files** than `mp4v` AND **native inline `<video>` playback** in every browser with instant scrubbing!
4. **Honest naming**: Either rename UI/download strings from "Ensemble" to "YOLOv8s + ByteTrack + OpenVINO" OR actually make WBF ensemble a selectable accuracy mode (backed by `benchmark.py`).

#### E. Backend, Concurrency, Storage & Database
1. **Async Job Architecture** (fixes **P0-2, P1-7**):
   - `POST /api/v1/jobs` validates & saves upload to `artifacts/{job_id}/input.mp4`, inserts a `QUEUED` job row, enqueues background work, and immediately returns `202 Accepted` + `{job_id}`.
   - `GET /api/v1/jobs/{job_id}` (or **SSE** `/api/v1/jobs/{job_id}/events`) streams live progress (`0–100%`, stage, ETA, FPS).
   - Per-job isolated outputs: `artifacts/{job_id}/output.mp4`, `report.csv`, `report.json`, `evidence/`. Zero collisions!
2. **Normalized DB Schema** (SQLite **WAL mode** now → drop-in **PostgreSQL** later via SQLAlchemy + Alembic):
   - `users` (`id`, `username`, `password_hash`, `role`, `is_active`, `created_at`)
   - `jobs` (`id` UUID, `user_id` FK, `original_filename`, `status`, `progress`, `config_json`, `input_meta_json`, `summary_json`, `error_message`, `started_at`, `completed_at`, `created_at`)
   - `tracks` (`id`, `job_id` FK, `track_id`, `final_class`, `class_confidence`, `max_speed_kmh`, `avg_speed_kmh`, `plate`, `plate_confidence`, `crossed_direction`, `first_frame`, `last_frame`)
   - `alerts` (`id`, `job_id` FK, `track_id`, `alert_type`, `severity`, `message`, `frame_idx`, `timestamp_sec`, `evidence_path`)
   - `fines` (`id`, `job_id` FK, `user_id` FK, `track_id`, `vehicle_type`, `plate`, `plate_confidence`, `speed_kmh`, `speed_limit`, `fine_amount`, `status`, `evidence_path`, `reviewed_by`, `created_at`)
   - `audit_logs` (`id`, `actor_user_id`, `action`, `target_type`, `target_id`, `created_at`)
   - Proper **foreign keys**, **`ON DELETE CASCADE`** (or soft-delete for audit compliance), and **indexes** on `jobs(user_id, created_at)`, `fines(plate, status)`, `alerts(job_id, alert_type)`.
3. **Config & Resource Hygiene**: Pydantic `BaseSettings` reading `.env`, `try/finally` around `cv2.VideoCapture` / `cv2.VideoWriter` / temp files, clean `logging` (JSON format), `/health` & `/ready` endpoints, and configurable retention cleanup for old MP4 artifacts.

#### F. Security Hardening (Fixes P0-3, P0-4, P0-5, P2-4)
- **Password hashing:** `argon2-cffi` or `bcrypt` (with transparent upgrade on next login from legacy SHA-256).
- **Authentication:** Signed **JWT** in `HttpOnly; SameSite=Lax; Secure` cookies (or `Authorization: Bearer`) with expiration.
- **RBAC dependencies:** FastAPI `Depends(require_user)` on `/jobs`, `/download*`, and `Depends(require_admin)` on all `/admin/*` endpoints. Enforce job ownership (`job.user_id == current_user.id` or `admin`).
- **Close open admin signup:** `/register` always assigns `role="user"`. Only an existing admin can promote roles; default admin password comes from env var `INITIAL_ADMIN_PASSWORD` (no hardcoded `admin123` in production or UI).
- **XSS elimination:** Replace every `innerHTML` with `textContent` / DOM builders (or a strict HTML escape helper `escapeHtml()` everywhere).
- **Upload security:** Enforce extension allowlist (`.mp4`, `.avi`, `.mov`, `.mkv`), MIME/magic-byte check via `ffprobe`, max file size (e.g., `200 MB`), max duration (e.g., `10 min`), sanitize displayed filenames, store on disk using UUIDs only.
- **HTTP hardening:** Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `CSP`), rate limiting on `/login`, `/register`, and `/jobs`.

#### G. Engineering Quality, Packaging & Deployment
- Pin dependencies cleanly in `pyproject.toml` + `requirements.txt` (and remove duplicate `opencv-python-headless` where GUI is used, or keep headless only inside Docker!).
- Remove dead `fix_plate.py`, finish `README.md`, add `.env.example`.
- Add `Dockerfile` + `docker-compose.yml` (API + Worker + optional Redis/PostgreSQL + persistent volumes).
- Automated **`pytest` suite**: unit tests for plate regex/OCR voting, signed gate crossing, homography speed, class majority voting, auth/RBAC, XSS escaping, and upload validation.
- **Golden-Video Regression Suite**: 2–3 short labeled sample clips (day, night, Indian plates) run in CI/manually to verify counts, speed MAE, plate accuracy, and FPS never regress!

---

## 5. Non-Breaking Phased Implementation Plan

To guarantee **nothing breaks** while upgrading, follow **strict incremental phases** with backward compatibility and a baseline snapshot first:

```mermaid
flowchart LR
    P0["Phase 0: Safety Net (Baseline + Git Branch + Tests)"]
    P1["Phase 1: Zero-Risk Bug Fixes (Tracker Reset, BGR, Labels, H.264)"]
    P2["Phase 2: Security & Async Jobs (Auth/RBAC, Per-Job Dirs, SQLite WAL)"]
    P3["Phase 3: Accuracy Upgrades (ROI, BEV Speed, Class Vote, Alert Debounce)"]
    P4["Phase 4: 2-Stage ANPR & Evidence (Plate YOLO, Top-K OCR, Review UI)"]
    P5["Phase 5: Production Scale (PostgreSQL, Redis/Celery, Docker, CI)"]
    P0 --> P1 --> P2 --> P3 --> P4 --> P5
```

| Phase | Changes Included | How "Nothing Breaks" Is Guaranteed |
| :--- | :--- | :--- |
| **Phase 0 — Safety Net** | Create git branch (`git checkout -b upgrade/v2`), pin `requirements.txt`, write baseline smoke tests covering existing 13 endpoints & save current output metrics as baseline JSON. | Zero behavior change. Full rollback anytime via git. |
| **Phase 1 — Immediate Fixes** | Reset tracker per job, fix BGR `COLORS`, anti-overlap pill renderer with edge clamping, class majority voting, fix overlapping IN/OUT line band, `try/finally` video cleanup, optional FFmpeg H.264 transcode (fallback to `mp4v` if FFmpeg unavailable), fix `fix_plate.py` removal & docs. | **Exact same API contracts, DB schema, and UI.** Every response JSON matches existing schema. Verify same video run twice produces **100% identical** results! |
| **Phase 2 — Security & Isolation** | Add per-job `artifacts/{job_id}/` folders (keep `/download` & `/download-report` redirecting/serving latest job for backward compat), migrate password hashing transparently on login (accept legacy SHA-256 once, re-hash to bcrypt/Argon2), add JWT cookie auth + RBAC, disable `role=admin` self-signup, escape all `innerHTML`, enable SQLite WAL + safe additive schema columns (`job_id`, `status`, `progress`), background job runner with live progress bar. | Additive DB migrations (`ALTER TABLE` / new tables only) preserve all existing `users`, `detection_logs`, and `fines` rows. Keep legacy `/detect` alias behind a feature flag until UI switches to `/api/v1/jobs`. |
| **Phase 3 — Accuracy Engine** | Add ROI polygon & calibration config (defaulting to full-frame/legacy constants if unconfigured so old behavior still works), 4-point BEV homography speed estimator, signed cross-product counting gates, debounced stateful alert engine, HCM congestion metric, benchmark `yolov8s` vs `yolo11s`/INT8 OpenVINO. | Feature-flagged per job config (`calibration: null` falls back gracefully). Compare every metric against Phase 0 golden-video baseline — keep only upgrades that beat it. |
| **Phase 4 — 2-Stage ANPR & Evidence** | Add plate detector stage + Top-K sharpness crop buffer + multi-frame character majority voting + pluggable plate region validator (`IN` / `PH` / `GENERIC`) + evidence snapshots + human-review status buttons (`APPROVED` / `DISMISSED` / `PAID`). | Pluggable behind `ANPR_MODE=legacy|v2`. Existing `/admin/fines` stays backward compatible with new optional fields. |
| **Phase 5 — Production Scale** | Move DB to PostgreSQL + Alembic, queue to Redis + Celery/ARQ, storage to S3/MinIO, Docker Compose, structured JSON logging, Prometheus metrics, CI pipeline running pytest + lint + golden benchmark. | All services run behind identical FastAPI contracts and env-var config (`DATABASE_URL`, `STORAGE_BACKEND`). |

---

## 6. Top 5 Quick Wins (Biggest Immediate Jump, Lowest Risk)

If you want the **biggest noticeable improvement right away** before tackling the full roadmap:

1. **Reset ByteTrack per video job** → fixes random counts & leaked IDs like `ID:3` / `1460` instantly.
2. **Fix BGR colors + anti-overlap pill labels + edge clamping** → makes output video immediately readable and stops slow trucks from looking like violations.
3. **Add class majority voting + signed line-crossing gate + minimum track age for alerts** → eliminates class-flicker double counts, overlapping IN/OUT double counts, and parked-car alerts.
4. **Add ROI crop + multi-try Top-K plate OCR + configurable plate regex** → dramatically boosts motorcycle detection and moves plate capture above `0%`.
5. **Transcode output to H.264 (`+faststart`) via FFmpeg + add inline `<video>` player** → cuts file size ~3–5× and plays smoothly right inside the dashboard.

---

## 7. Measurable Acceptance Criteria (Before vs. Target)

Use these objective KPIs on your golden test video(s) to prove every upgrade improved the system without breaking anything:

| Metric | Current Verified Baseline | Target After Upgrades |
| :--- | :--- | :--- |
| **Determinism** (same video run twice) | Counts & alerts drift (`56/23/7/24` vs `57/21/7/23`) | **100% identical** Track IDs, counts, alerts |
| **Track ID Leakage** | Starts at `743`, parked `ID:3` leaked, max `1460` | Always starts at **`1`** per video |
| **Class Flicker / Double Count** | `4+` IDs changed class in alerts alone | **`0`** (1 final class per Track ID) |
| **Line-Crossing Capture Rate** | `8 / 90` (**8.9%**) | **`>= 90%`** inside configured ROI |
| **Motorcycle Recall (visual spot-check)** | `0–50%` on sampled frames | **`>= 85%`** in foreground/midground ROI |
| **False Alerts on Parked Vehicles** | `>= 1` (`ID 3` rapid accel) | **`0`** |
| **Total Alerts / 18s Free-Flow Clip** | `63` (`3.4/s` alert storm) | **`< 5`** actionable, evidence-backed alerts |
| **Plate Recognition Rate (clear-plate clip)** | `0%` (`0` across 4 runs) | **`>= 75%`** (Indian/regional golden clip) |
| **Output Video Size vs. Input** | `3.4×` larger (`12.76 MB` vs `3.72 MB`) | **`<= 1.2×` input size**, inline H.264 playable |
| **Concurrent 2-User Upload Safety** | Corrupts files & tracker | **100% isolated** per `job_id` |
| **Unauthorized `/admin/*` Request** | `200 OK` (fully exposed) | **`401 / 403`** enforced server-side |
| **Automated Test Coverage** | `0` tests | Core logic + API + auth tests passing in `pytest` |

---

*Audit complete. No existing project files were modified — only this new `UPGRADE_AUDIT.md` file was created.*
