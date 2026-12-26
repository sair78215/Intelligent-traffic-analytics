# UI Implementation & Functional Parity Inventory

**Branch:** `feat/ui-redesign` (branched safely from `upgrade/v2` commit `9bca8f8`)

## 1. Functional Parity Checklist (Verified Against `app.py`)

| Capability | Status | Notes |
| :--- | :--- | :--- |
| Authentication (single login, server role) | **IMPLEMENTED** | Salted `scrypt` + HMAC-SHA256 `HttpOnly` cookies + CSRF origin check |
| Public registration disabled | **IMPLEMENTED** | `ALLOW_PUBLIC_REGISTRATION=false` by default; `POST /register` returns `403` |
| Admin-only account creation & deactivation | **IMPLEMENTED** | `POST /admin/users`, `PATCH /admin/users/{id}`, last-admin lockout protection |
| Video uploading & validation | **IMPLEMENTED** | Drag-and-drop wizard, extension allowlist, size limit from `/api/v1/meta` |
| Vehicle detection & classification | **IMPLEMENTED** | YOLOv8s (OpenVINO IR) across `Bicycle`, `Car`, `Motorcycle`, `Bus`, `Truck` |
| Vehicle tracking & duplicate-count prevention | **IMPLEMENTED** | Per-job ByteTrack reset + confidence-weighted class majority voting |
| Entry & exit counting | **IMPLEMENTED** | Signed cross-product `DirectedGate` with hysteresis |
| Traffic congestion | **IMPLEMENTED** | ROI occupancy + mean speed when ROI set; box count fallback |
| Vehicle speed estimation | **PARTIALLY IMPLEMENTED** | Uncalibrated fallback by default; 4-point BEV homography supported via `config_json` |
| Day & night analysis | **IMPLEMENTED** | Auto CLAHE LAB enhancement when mean frame brightness `< 85` |
| Number plate recognition (ANPR) | **PARTIALLY IMPLEMENTED** | 2-stage Top-K buffer + voting + `IN`/`PH`/`GENERIC` validators; no bundled plate-detector weights (`PLATE_MODEL_PATH` optional) |
| Abnormal driving alerts | **IMPLEMENTED** | Debounced `AlertEngine` with severity tags (`INFO`/`WARNING`/`CRITICAL`) |
| Simulated E-Challan records | **IMPLEMENTED** | Marked clearly as academic simulation; human-in-the-loop review required |
| Evidence package management | **IMPLEMENTED** | `frame.jpg`, `vehicle.jpg`, `plate.jpg`, `metadata.json` with allowlist guard |
| Analysis history & job deletion | **IMPLEMENTED** | Searchable table, thumbnails, delete with confirmation modal |
| Administrative analytics & logs | **IMPLEMENTED** | Real SQLite-backed KPIs, ECharts, detection logs & CSV export |
| Video downloads & CSV reports | **IMPLEMENTED** | Per-job isolated downloads (`/api/v1/jobs/{id}/video`, `/report`) |
| Browser inline H.264 transcoding | **PARTIALLY IMPLEMENTED** | Auto-enabled when `ffmpeg` is installed; `mp4v` fallback locally (warning shown in UI) |
| Camera calibration & ROI JSON config | **IMPLEMENTED** | Collapsible advanced inputs in New Analysis wizard |
| Interactive canvas ROI/gate drawing editor | **UNAVAILABLE** | Not shown as functional; JSON config input is exposed instead |
| Live RTSP/CCTV stream monitoring | **UNAVAILABLE** | Application analyzes recorded footage only; no fake live feed claims |
| Real-time payment / gov enforcement | **UNAVAILABLE** | Intentionally excluded (academic project only) |
| Processing progress | **IMPLEMENTED** | Real backend progress `0–100%` & stage polling on `/api/v1/jobs/{id}` |
| System health telemetry | **IMPLEMENTED** | Admin-only `/admin/system-health` querying live DB, model & disk status |

## 2. Frontend Architecture (`frontend/src/`)
- `config/branding.ts` — Centralized product name & optional academic fields (hidden while blank).
- `services/api.ts` — Typed centralized API client with `credentials: "same-origin"`.
- `types/api.ts` — Full TypeScript interfaces for all backend responses.
- `hooks/useAuth.tsx` — Server-verified session provider (`GET /me`), never trusts `localStorage.role`.
- `hooks/useTheme.tsx` — Dark/Light/System theme provider with reduced-motion CSS support.
- `components/ui/` — Accessible reusable Button, Card, Input, Label, Badge, Dialog, Tabs.
- `components/layout/` — Original SVG `BrandLogo` and collapsible role-aware `AppShell`.
- `components/charts/` — Apache ECharts wrapper (`EChartBox`) + domain charts.
- `components/analytics/` & `components/feedback/` — `KpiCard`, `PageHeader`, `SkeletonBlock`, `ErrorState`, `EmptyState`.
- `pages/` — `LoginPage`, `DashboardPage`, `NewAnalysisPage`, `AnalysisResultPage`, `TrafficAnalyticsPage`, `HistoryPage`, `ViolationsPage`, `PlatesPage`, `ReportsPage`, `AdminOverviewPage`, `AdminUsersPage`, `AdminLogsPage`, `AdminHealthPage`, `SettingsPage`, `AboutPage`.

## 3. Startup & Production Build Commands

```powershell
# 1. Build frontend bundle (served automatically by FastAPI from frontend/dist)
$env:Path = "$env:LOCALAPPDATA\nodejs-lts;$env:Path"
Set-Location frontend
npm.cmd run build
Set-Location ..

# 2. Start FastAPI backend serving both API and built React UI
.\venv\Scripts\python.exe -m uvicorn app:app --reload
```

For hot-reload frontend development: run FastAPI on `:8000` and `npm.cmd run dev` inside `frontend/` on `:5173` (Vite proxies all API calls automatically).

## 4. Rollback Instructions
```powershell
git checkout upgrade/v2   # returns immediately to pre-redesign v2.0 single-file HTML
```
Your existing `users.db`, `.env`, videos, and `main` branch remain untouched.
