# UI Redesign — Verified Test & QA Report

**Branch:** `feat/ui-redesign`  
**Build Tooling:** Portable Node.js `v22.24.0` LTS · npm `10.9.9` · Vite `6.4.6` · TypeScript `5.7.2`  
**Backend:** Python `3.14.3` · FastAPI · SQLite WAL

## 1. Automated Verification Executed

| Check | Command | Result |
| :--- | :--- | :--- |
| TypeScript type check | `npm.cmd run typecheck` | **PASSED (0 errors)** |
| Vite production build | `npm.cmd run build` | **PASSED** (`dist/index.html`, `hero-traffic.jpg`, CSS, JS bundle) |
| Backend regression suite (38 tests) | `.\venv\Scripts\python.exe -m unittest discover -s tests -v` | **PASSED (38/38 OK in 14.911s)** |

New backend coverage verified in this branch:
- `GET /api/v1/meta` (returns `TrafficLens AI`, real limits, model/tracker names, `ffmpeg_available`)
- `POST /register` disabled by default (`403`)
- `POST /admin/users` (admin-only account creation, duplicate check `400`)
- `PATCH /admin/users/{id}` (deactivate/reactivate + last-admin lockout guard `400` + login blocked `403` for deactivated accounts)
- `GET /api/v1/analytics/overview`, `GET /api/v1/fines`, `GET /api/v1/plates`, `GET /admin/system-health`
- `DELETE /api/v1/jobs/{job_id}` ownership check (`403` for non-owner)

## 2. Live Browser Visual QA Executed (`http://127.0.0.1:8000`)

Executed via built-in browser automation against the running FastAPI server serving `frontend/dist/`:

| Screen / Check | Viewport | Observed Result |
| :--- | :--- | :--- |
| Login page split-screen layout | `1366 × 768` | **PASS** — Real urban traffic frame, minimal SVG CV overlays (`Demonstration visualization` badge), `TrafficLens AI`, `Intelligent Traffic Analytics System`, 3 capability items, clean right-side sign-in form. **Zero vertical/horizontal scrolling** (`scroll: 0px`). |
| No public registration / hints | `1366 × 768` | **PASS** — No registration tab, no role selector, no default password hint. |
| Password visibility toggle | `1366 × 768` | **PASS** — Toggles cleanly between `password` and `text`. |
| Invalid login error handling | `1366 × 768` | **PASS** — Inline `role="alert"` banner (`Invalid username or password`), zero browser `alert()` dialogs. |
| JavaScript console & network | `1366 × 768` | **PASS** — Zero JS console errors; only expected `401` on initial unauthenticated `/me` and invalid login test. |
| About Project page | `1366 × 768` | **PASS** (with 2 layout refinements applied below) |
| Mobile Login layout | `390 × 844` | **PASS** — Clean vertical stack, zero horizontal overflow (`0px`). |

### Issues Found During QA & Fixed
1. **System Workflow wrapping on `/about` (`1366×768`):** 7 steps wrapped into 5 + 2 leaving a dangling arrow at the end of row 1 → fixed with single balanced row (`lg:flex-row lg:justify-between`) and compact pills.
2. **Frontend Stack Card wrapping on `/about`:** Shortened label to `React · TS · Tailwind · ECharts` with uniform single-line truncation.
3. **Helper/Footer contrast & mobile spacing on `/login`:** Brightened muted text from `#8996AC` to `#A6B2C7` and tightened mobile padding so the form sits higher on `390×844` screens.

## 3. Known Unexecuted Browser Checks & Limitations
- Authenticated browser click-through screenshots (Admin Overview, Operator Dashboard, New Analysis upload progress, Analysis Results playback, Violations modal, User Management modal, Light Theme toggle) were **not executed in the automated browser session** to avoid passing credentials into subagents or mutating the user's real `users.db`. All underlying API endpoints for those pages are verified by the 38-test backend suite and type-checked end-to-end by TypeScript + Vite.
- `ffmpeg` is not installed locally on Windows PATH, so processed video downloads use `mp4v` (the UI displays an explicit notice and download button on the Results page). Installing `ffmpeg` or running via `Dockerfile` enables inline H.264 `+faststart` playback.
- Interactive canvas ROI/line drawing is intentionally not exposed as a fake button; JSON calibration fields are provided in Step 2 (Advanced Settings).
