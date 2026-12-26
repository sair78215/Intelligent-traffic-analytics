# Intelligent Traffic Analytics System (v2.0) — Project Overview & Architecture

> Complete, verified documentation for the upgraded **v2.0** codebase on branch `upgrade/v2`. Covers what the system does, its modular architecture, security model, APIs, database schema, configuration, tests, and verified before/after end-to-end results on `uploaded_video.mp4`.

---

## 1. What This Project Does

The **Intelligent Traffic Analytics System (v2.0)** is a production-structured, CPU-friendly web application that analyzes road surveillance videos. Authenticated users upload traffic footage through the browser dashboard (optionally passing per-camera ROI/line/homography calibration via `config_json`), and the system:

1. **Detects & classifies vehicles** (`Bicycle`, `Car`, `Motorcycle`, `Bus`, `Truck`) using YOLOv8s on OpenVINO (`yolov8s_openvino_model`).
2. **Tracks deterministically across frames** with a per-job reset ByteTrack instance (`bytetrack_bikes.yaml`) and **confidence-weighted class majority voting** (one final class per Track ID — zero double-counting).
3. **Enhances low-light / night frames** automatically using CLAHE in LAB color space (brightness `< 85`).
4. **Crops inference to an optional ROI polygon** (mapping detections straight back to full-frame coordinates for better small-motorcycle recall on portrait clips).
5. **Counts directional `IN` / `OUT` crossings** via a signed cross-product `DirectedGate` with hysteresis (each Track ID counted at most once).
6. **Estimates speed (km/h)** from bottom-center ground contact points using either a **4-point Bird's-Eye View (BEV) homography** or fallback `pixels_per_meter`, smoothed with a median sliding window and outlier jump damping.
7. **Flags debounced driving alerts** (`OVERSPEED`, `RAPID ACCELERATION`, `ACCIDENT/ABNORMAL`, `ABNORMAL MOVEMENT`, `WRONG-WAY DRIVING`, `ZIG-ZAG/RASH DRIVING`, `CONGESTION`, `DUPLICATE VEHICLE`) with persistence streaks, minimum track age, stationary-vehicle suppression, and severities (`INFO`/`WARNING`/`CRITICAL`).
8. **Runs pluggable 2-stage ANPR** (`ANPR_MODE=v2`): optional dedicated plate detector (`PLATE_MODEL_PATH`) with enhanced lower-vehicle fallback, Top-K (`K=5`) sharpness crop buffer, character-level majority voting, and configurable regional validators (`IN`, `PH`, `GENERIC`).
9. **Builds defensible E-Challan evidence packages** (`frame.jpg`, `vehicle.jpg`, `plate.jpg`, `metadata.json` under `artifacts/{job_id}/evidence/{track_id}/`) with human-in-the-loop review statuses (`PENDING_REVIEW` → `APPROVED` / `UNPAID` → `PAID` / `DISPUTED` / `DISMISSED`).
10. **Outputs clean, readable analytics**: true OpenCV BGR colors (pure red reserved **exclusively** for violations), clamped dark-pill labels with collision avoidance, optional FFmpeg H.264 (`+faststart`) transcoding, inline `<video controls>` playback, CSV reports, and an Admin Panel with Prometheus-compatible `/metrics`.

---

## 2. Folder & File Structure (v2.0)

```text
Intelligent-traffic-analytics/
├── app.py                   # FastAPI server, auth/RBAC, async jobs, evidence, health & metrics
├── config.py                # Centralized .env-aware Pydantic Settings loader
├── index.html               # XSS-safe web dashboard, progress bar, video player & evidence modal
├── pipeline/
│   ├── __init__.py
│   ├── calibration.py       # Pydantic JobConfig & parse_job_config() (ROI, gate, homography)
│   ├── geometry.py          # ROI crop/remap, BEVSpeedEstimator, DirectedGate, compute_congestion
│   ├── alerts.py            # Debounced stateful AlertEngine with severity levels
│   └── anpr.py              # TwoStageANPR, TopKCropBuffer, voting, IN/PH/GENERIC validators & evidence
├── bytetrack_bikes.yaml     # Custom ByteTrack config tuned for two-wheelers
├── main.py                  # Standalone desktop OpenCV tracking/counting script
├── benchmark.py             # Standalone YOLOv8n vs YOLOv8s vs WBF ensemble benchmark
├── tests/
│   ├── baseline_metrics.json    # Phase 0 pre-upgrade baseline snapshot
│   ├── test_smoke_baseline.py   # 6 core endpoint & scrypt smoke tests
│   ├── test_phase1.py           # 7 tracker reset, BGR, label pill, class vote & DB leak tests
│   ├── test_phase2_security.py  # 9 auth/RBAC, CSRF, scrypt migration, upload & isolation tests
│   ├── test_phase3_accuracy.py  # 7 config, ROI, BEV speed, gate, alert & congestion tests
│   ├── test_phase4_anpr.py      # 4 ANPR validator, Top-K, voting, evidence & review state tests
│   └── test_phase5_ops.py       # 4 config, /health, /ready, /metrics RBAC & packaging tests
├── Dockerfile               # Non-root Python 3.12 container (ffmpeg + opencv-python-headless)
├── docker-compose.yml       # API service + optional `--profile scale` PostgreSQL 16 & Redis 7
├── .dockerignore
├── .env.example             # Environment variable template (copy to git-ignored .env)
├── .github/workflows/ci.yml # Fast bytecode syntax & pure-unit CI checks
├── pyproject.toml           # Project metadata & optional extras
├── requirements.txt         # Pinned runtime dependencies
├── requirements-dev.txt     # Dev/test dependencies
├── README.md                # Updated v2 setup, API & Docker guide
├── UPGRADE_AUDIT.md         # Original pre-upgrade audit & target blueprint
└── UPGRADE_AUDIT.txt        # Plain-text copy of UPGRADE_AUDIT.md
```

Local git-ignored runtime items: `.env` (contains local `APP_SECRET_KEY`), `venv/`, `artifacts/`, `yolov8s_openvino_model/`, `yolov8s.pt`, `users.db`, `*.mp4`.

---

## 3. Architecture

```mermaid
flowchart TD
    Browser["Browser (index.html - XSS-safe, /me auth, progress bar, H.264 player, evidence modal)"]
    MW["Middleware (X-Request-ID, Security Headers, Metrics, Structured Logs)"]
    API["FastAPI (app.py) + Auth/RBAC + Same-Origin CSRF Check"]
    DB[("SQLite WAL (users, jobs, detection_logs, fines)")]
    Store[("Isolated Artifacts: artifacts/{job_id}/ (input.mp4, output.mp4, report.csv, evidence/)")]

    subgraph Worker["Isolated Background Worker (MODEL_LOCK + Fresh ByteTrack)"]
        Calib["pipeline/calibration.py (JobConfig)"]
        Geo["pipeline/geometry.py (ROI Crop/Remap, BEV Speed, DirectedGate, Congestion)"]
        Det["YOLOv8s OpenVINO + ByteTrack + Class Majority Vote"]
        Al["pipeline/alerts.py (Debounced AlertEngine)"]
        ANPR["pipeline/anpr.py (Stage 1 Crop/Detector -> Top-K Buffer -> Majority Vote -> Evidence)"]
        Render["BGR Colors + Clamped Pill Labels + Optional FFmpeg H.264"]
    end

    Browser <-->|"HttpOnly Cookie / Bearer"| MW --> API
    API <--> DB
    API --> Store
    API -->|"202 Accepted (Thread)"| Worker
    Calib --> Geo --> Det --> Al --> ANPR --> Render
    Render --> Store
    ANPR --> DB
```

---

## 4. Security Model & Database Schema

### Security Controls
- **Passwords:** Salted `scrypt` (`hashlib.scrypt` + random 16-byte salt + `hmac.compare_digest`). Legacy 64-char SHA-256 hashes verify once and auto-upgrade to `scrypt` on login.
- **Sessions:** HMAC-SHA256 signed tokens in `HttpOnly; SameSite=Lax` cookies (`Secure` when `COOKIE_SECURE=true`), plus `Authorization: Bearer <token>` support. Configured via `APP_SECRET_KEY`.
- **RBAC:** `require_user` on upload/job/download/evidence endpoints; `require_admin` on all `/admin/*` and `/metrics` endpoints; ownership checks on jobs and evidence files.
- **CSRF & Headers:** Same-origin `Origin` check on cookie-authenticated mutations; `X-Content-Type-Options: nosniff`; `X-Frame-Options: DENY`; `X-Request-ID`.
- **Public Signup Hardened:** `POST /register` rejects `role="admin"` (`403`).
- **Uploads & Path Traversal:** Extension allowlist (`.mp4`, `.avi`, `.mov`, `.mkv`), non-empty & `MAX_UPLOAD_MB` checks, UUID disk names, strict `_is_within_artifacts()` guard on deletions/downloads, and explicit evidence allowlist (`frame.jpg`, `vehicle.jpg`, `plate.jpg`, `metadata.json`).
- **Frontend XSS:** `escapeHtml()` wraps every server-provided value rendered in `innerHTML`; session state comes from `GET /me` (never trusted from `localStorage`).

### Database Tables (`users.db`, SQLite WAL + `PRAGMA foreign_keys=ON`)
- `users`: `id`, `username` (UNIQUE), `password_hash`, `role`, `created_at`
- `jobs`: `id` (UUID PK), `user_id`, `username`, `original_filename`, `status`, `progress`, `stage`, `error_message`, `config_json`, `summary_json`, `input_path`, `output_path`, `report_path`, `created_at`, `started_at`, `completed_at`
- `detection_logs`: vehicle counts, `avg_speed`, `plates_json`, `entries`, `exits`, `congestion_level`, `lighting_mode`, `duplicate_count`, `alerts_json`, `total_fines`, `created_at`
- `fines`: base E-Challan columns + `job_id`, `plate_confidence`, `evidence_dir`, `reviewed_by`, `reviewed_at`
- Indexes: `idx_logs_user_date`, `idx_fines_plate_status`, `idx_jobs_user_date`

---

## 5. API Endpoints

| Group | Endpoints |
| :--- | :--- |
| **Auth** | `POST /register`, `POST /login`, `POST /logout`, `GET /me` |
| **Jobs (Auth)** | `POST /api/v1/jobs` (`202`, optional `config_json`), `GET /api/v1/jobs`, `GET /api/v1/jobs/{job_id}`, `GET /api/v1/jobs/{job_id}/video` (`?download=1`), `GET /api/v1/jobs/{job_id}/report` |
| **Legacy Aliases (Auth)** | `POST /detect` (sync wrapper), `GET /download`, `GET /download-report` (caller's latest completed job) |
| **Evidence (Owner/Admin)** | `GET /api/v1/fines/{fine_id}/evidence/{asset}` |
| **Admin (`role=admin`)** | `GET /admin/users`, `GET /admin/users/{id}`, `DELETE /admin/users/{id}`, `GET /admin/logs`, `GET /admin/fines`, `PATCH /admin/fines/{fine_id}`, `GET /admin/analytics`, `GET /admin/export-history`, `GET /metrics` |
| **Operations** | `GET /health`, `GET /ready` |

---

## 6. Verified Before vs. After (Live 2-Run E2E on `uploaded_video.mp4`)

Executed against a temporary DB and temp `artifacts/` folder (real `users.db` untouched):

| Metric | Phase 0 Baseline (`log#4`) | v2 Run 1 | v2 Run 2 | Result |
| :--- | :---: | :---: | :---: | :--- |
| **Determinism (Run 1 vs Run 2)** | Drifted (`56/23/7/24` vs `57/21/7/23`) | `48/22/1/12` | `48/22/1/12` | **100% identical** |
| **Max Track ID in Alerts** | `1460` (state leaked!) | `703` | `703` | **Starts cleanly at `1`** |
| **Avg Speed (km/h)** | `45.7` | `34.9` | `34.9` | More realistic, damped spikes |
| **Total Alerts** | `63` | `49` | `49` | **-22% alert noise** |
| **Wrong-Way False Alerts** | `4` | `0` | `0` | **Eliminated** |
| **Overspeed Alerts** | `32` | `25` | `25` | **-22%** |
| **Output Video Size** | `12.76 MB` | `10.84 MB` | `10.84 MB` | **-15% (even without ffmpeg)** |
| **Label Rendering & Colors** | Overlapping, clipped, Trucks painted red | Crisp dark pills, emerald cars, orange bikes, sky-blue trucks, red violations only | Identical | **Major readability jump** |
| **IN / OUT (default unconfigured line)** | `6 / 2` | `0 / 0` | `0 / 0` | Expected on portrait horizon line using ground point `y2`; set `counting_line` in `config_json` |
| **Plates / Fines on this clip** | `0 / 0` | `0 / 0` | `0 / 0` | Clip shows Philippines jeepneys while default `plate_region="IN"` and no `PLATE_MODEL_PATH` is set |
| **Processing Time (CPU)** | `~66 s` | `76.7 s` | `70.8 s` | Slight overhead from extra pill/sharpness scoring |
| **Automated Tests** | `0` (1 leaked-DB bug caught in Phase 0) | — | — | **37/37 passing** |

---

## 7. Running Locally & Testing

```powershell
# Start server (reads local .env automatically)
.\venv\Scripts\python.exe -m uvicorn app:app --reload

# Run all 37 automated tests
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

For production containerized deployment with `ffmpeg` H.264 output and optional PostgreSQL/Redis, run `docker compose up --build -d` (see `README.md` and `.env.example`).
