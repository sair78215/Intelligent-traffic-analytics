# Intelligent Traffic Analytics System (v2.0)

A production-structured, CPU-friendly web application for automated vehicle detection, deterministic multi-object tracking, ROI/BEV-calibrated speed estimation, debounced driving alerts, 2-stage ANPR with regional plate validation, and defensible Section 183 E-Challan evidence workflows.

## Architecture Overview
- **API & Auth (`app.py`, `config.py`):** FastAPI with salted `scrypt` password hashing (transparent SHA-256 auto-upgrade on login), signed HMAC-SHA256 `HttpOnly` cookie / Bearer sessions, CSRF same-origin protection, RBAC (`require_user` / `require_admin`), upload validation, isolated per-job storage (`artifacts/{job_id}/`), background job processing with live progress, structured JSON logging, `X-Request-ID`, `/health`, `/ready`, and admin-protected `/metrics`.
- **Modular CV Pipeline (`pipeline/`):**
  - `pipeline/calibration.py` — Pydantic-validated per-job `config_json` (`roi_polygon`, `counting_line`, 4-point homography, `speed_limit_kmh`, `flow_direction`, `plate_region`).
  - `pipeline/geometry.py` — ROI cropping with full-frame box remapping, 4-point BEV homography speed estimation (median window + jump rejection), signed cross-product `DirectedGate`, and ROI-occupancy congestion scoring.
  - `pipeline/alerts.py` — Debounced stateful alert engine with minimum track age, persistence streaks, stationary vehicle suppression, `AUTO`/`ANY`/`UP`/`DOWN` flow direction, and severities (`INFO`/`WARNING`/`CRITICAL`).
  - `pipeline/anpr.py` — Pluggable 2-stage ANPR (`PLATE_MODEL_PATH` optional detector + lower-vehicle fallback), Top-K (`K=5`) sharpness crop buffer, character-level majority voting, `IN`/`PH`/`GENERIC` validators, and E-Challan evidence bundles (`frame.jpg`, `vehicle.jpg`, `plate.jpg`, `metadata.json`).
- **Database:** SQLite in WAL mode (`PRAGMA foreign_keys=ON`) with `users`, `jobs`, `detection_logs`, and `fines` tables + indexes. Cascade cleanup on user deletion removes logs, fines, jobs, and validated artifact folders.
- **Dashboard (`index.html`):** XSS-escaped (`escapeHtml`) single-file UI verifying session via `GET /me`, live job progress bar, inline `<video controls>` player, E-Challan evidence preview modal, and human-in-the-loop review controls (`PENDING_REVIEW` → `APPROVED` / `PAID` / `DISMISSED`).

## Project Structure
```text
├── app.py                   # FastAPI server, auth/RBAC, async jobs, evidence & metrics API
├── config.py                # Centralized .env-aware Settings loader
├── index.html               # XSS-safe web dashboard, video player & evidence modal
├── pipeline/
│   ├── calibration.py       # JobConfig Pydantic schema & homography validation
│   ├── geometry.py          # ROI crop/remap, BEV speed, directed gate, congestion
│   ├── alerts.py            # Debounced alert engine
│   └── anpr.py              # 2-stage ANPR, Top-K buffer, voting, validators & evidence
├── bytetrack_bikes.yaml     # Custom ByteTrack config tuned for two-wheelers
├── main.py                  # Standalone desktop OpenCV tracking script
├── benchmark.py             # Standalone YOLOv8n/s/WBF ensemble benchmark
├── tests/                   # 37 automated tests across Phases 0–5
├── Dockerfile               # Non-root container with ffmpeg + opencv-python-headless
├── docker-compose.yml       # API + optional PostgreSQL/Redis scale profile
├── .env.example             # Environment variable template
├── pyproject.toml           # Project metadata & extras
├── requirements.txt         # Pinned runtime dependencies
└── .github/workflows/ci.yml # Fast bytecode & pure-unit CI checks
```

## Quick Start (Windows PowerShell)

Run from the project root folder (no venv activation needed):
```powershell
.\venv\Scripts\python.exe -m uvicorn app:app --reload
```
Open **http://127.0.0.1:8000** (API docs: **http://127.0.0.1:8000/docs**).

For persistent sessions across restarts and a custom admin password on a fresh DB, copy `.env.example` to `.env` and set `APP_SECRET_KEY` and `INITIAL_ADMIN_PASSWORD`.

## Docker Deployment
```bash
cp .env.example .env
docker compose up --build -d
# Optional PostgreSQL & Redis scale profile:
docker compose --profile scale up -d
```

## Key API Endpoints
- **Auth:** `POST /register`, `POST /login`, `POST /logout`, `GET /me`
- **Jobs:** `POST /api/v1/jobs` (`202`, optional `config_json`), `GET /api/v1/jobs`, `GET /api/v1/jobs/{job_id}`, `GET /api/v1/jobs/{job_id}/video`, `GET /api/v1/jobs/{job_id}/report`
- **Legacy Aliases (authenticated):** `POST /detect`, `GET /download`, `GET /download-report`
- **Evidence:** `GET /api/v1/fines/{fine_id}/evidence/{asset}` (`frame.jpg` | `vehicle.jpg` | `plate.jpg` | `metadata.json`)
- **Admin (`role=admin`):** `GET /admin/users`, `GET /admin/users/{id}`, `DELETE /admin/users/{id}`, `GET /admin/logs`, `GET /admin/fines`, `PATCH /admin/fines/{fine_id}`, `GET /admin/analytics`, `GET /admin/export-history`, `GET /metrics`
- **Ops:** `GET /health`, `GET /ready`

## Running All Tests
```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```
