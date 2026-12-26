# Frontend ↔ Backend API Mapping

All endpoints use same-origin `HttpOnly` session cookies (`credentials: "same-origin"`) or `Authorization: Bearer <token>`.

| UI Screen | Method & Endpoint | Auth | Notes |
| :--- | :--- | :--- | :--- |
| Login / About / Upload | `GET /api/v1/meta` | Public | Real app identity, upload limits, model/tracker names, `ffmpeg` status |
| Login | `POST /login` | Public | Verifies `scrypt` (auto-upgrades legacy SHA-256), sets `HttpOnly` cookie, blocks inactive users (`403`) |
| Logout | `POST /logout` | Public | Clears session cookie |
| Auth Bootstrap | `GET /me` | User | Authoritative server-side `{id, username, role}` |
| Public Register | `POST /register` | Disabled | Returns `403` unless `ALLOW_PUBLIC_REGISTRATION=true` |
| Operator & Admin Dashboards | `GET /api/v1/analytics/overview` | User | Caller-scoped KPIs, distributions, history series, recent alerts |
| Analytics Charts | `GET /api/v1/analytics/overview` | User | Same real SQLite aggregation |
| New Analysis (Submit) | `POST /api/v1/jobs` | User | Multipart `file` + optional `config_json` → `202` `{job_id}` |
| New Analysis / Results Poll | `GET /api/v1/jobs/{job_id}` | Owner/Admin | Real `status`, `progress`, `stage`, `summary` |
| History / Reports / Dashboard | `GET /api/v1/jobs` | User/Admin | Job list with summary metrics |
| Video Player (Processed) | `GET /api/v1/jobs/{job_id}/video` | Owner/Admin | Inline MP4 (`?download=1` triggers attachment download) |
| Video Player (Original) | `GET /api/v1/jobs/{job_id}/input-video` | Owner/Admin | Enables Original vs. Processed toggle |
| Table & Poster Thumbnails | `GET /api/v1/jobs/{job_id}/thumbnail` | Owner/Admin | Cached JPEG extracted via OpenCV |
| CSV Download | `GET /api/v1/jobs/{job_id}/report` | Owner/Admin | Per-job isolated CSV report |
| Delete Analysis | `DELETE /api/v1/jobs/{job_id}` | Owner/Admin | Deletes job, linked fines, and validated artifact directory |
| Violations & Review | `GET /api/v1/fines` | User/Admin | Caller-scoped fines (`admin` sees all) |
| Evidence Modal | `GET /api/v1/fines/{fine_id}/evidence/{asset}` | Owner/Admin | Strict allowlist: `frame.jpg`, `vehicle.jpg`, `plate.jpg`, `metadata.json` |
| Fine Review Action | `PATCH /admin/fines/{fine_id}` | Admin | Validates status transition state machine + optional `remarks` |
| Number Plates | `GET /api/v1/plates` | User/Admin | Validated plates from `detection_logs` |
| Admin User List | `GET /admin/users` | Admin | Includes `is_active` and `total_runs` |
| Admin Create Operator | `POST /admin/users` | Admin | Provisions `user` or `admin` account (`scrypt`) |
| Admin Deactivate/Activate | `PATCH /admin/users/{user_id}` | Admin | Prevents disabling/demoting last active admin |
| Admin Delete User | `DELETE /admin/users/{user_id}` | Admin | Cascades logs, fines, jobs, and artifact folders |
| Admin Detection Logs | `GET /admin/logs` | Admin | Full SQLite audit log |
| Admin Export CSV | `GET /admin/export-history` | Admin | Streams `historical_traffic_data.csv` |
| Admin System Health | `GET /admin/system-health` | Admin | Live API, DB, YOLO, EasyOCR, FFmpeg, queue & storage telemetry |
| Ops Probes | `GET /health`, `GET /ready`, `GET /metrics` | Public / Admin | Liveness, readiness, and Prometheus counters |
