# Deploying TrafficLens AI on Hugging Face Spaces (Docker)

Hugging Face Spaces provides a free **CPU Basic (2 vCPU, 16 GB RAM)** Docker runtime — ideal for running FastAPI, PyTorch, YOLOv8, EasyOCR, OpenCV, `ffmpeg`, and the built React (**TrafficLens AI**) frontend together without out-of-memory crashes.

---

## 1. Create the Hugging Face Space

1. Sign in at <https://huggingface.co> and click **New Space**.
2. Configure:
   - **Space name:** e.g. `trafficlens-ai`
   - **SDK:** **Docker** → **Blank**
   - **Hardware:** **CPU basic · 2 vCPU · 16 GB · FREE**
   - **Visibility:** Public (or Private if you prefer)
3. Click **Create Space**.

---

## 2. Add Space Secrets (Environment Variables)

In your new Space, open **Settings → Variables and secrets**:

**Secrets** (click *New secret*):
| Name | Value |
| --- | --- |
| `APP_SECRET_KEY` | Generate locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `INITIAL_ADMIN_PASSWORD` | Choose a strong password for the `admin` account on the deployed Space |

**Variables** (click *New variable*):
| Name | Value |
| --- | --- |
| `COOKIE_SECURE` | `true` |
| `ALLOW_PUBLIC_REGISTRATION` | `false` |
| `ANPR_MODE` | `v2` |
| `FRAME_SKIP` | `2` |
| `PROCESS_WIDTH` | `960` |
| `LOG_FORMAT` | `json` |

---

## 3. Add the Space `README.md` Header

Hugging Face reads YAML frontmatter from the Space repository's root `README.md`. When pushing to your Space branch, make sure the top of its `README.md` starts with:

```yaml
---
title: TrafficLens AI
emoji: 🚦
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
---
```

*(You can keep this project's existing GitHub `README.md` untouched if you only add the YAML header on the Space remote.)*

---

## 4. Push This Branch to Hugging Face Spaces

From your project folder in PowerShell:

```powershell
# Add your Hugging Face Space as a separate git remote (replace USERNAME and SPACE_NAME)
git remote add hf https://huggingface.co/spaces/USERNAME/SPACE_NAME

# Push your current branch to the Space's main branch
git push hf feat/ui-redesign:main
```

When prompted for a password, paste a **Hugging Face Access Token** with **Write** permission (create one at <https://huggingface.co/settings/tokens>).

*(Security check: `.env`, `users.db`, `artifacts/`, `*.mp4`, and model weights are already git-ignored and will not be uploaded.)*

---

## 5. Wait for the First Build & Open the Direct URL

- First Docker build takes roughly **4–8 minutes** (builds the React app, installs Python CV dependencies + `ffmpeg`, and prefetches `yolov8s.pt` and EasyOCR weights).
- Watch the **Logs** tab until you see:
  `Uvicorn running on http://0.0.0.0:7860`
- **Important for login cookies:** Open the direct Space URL:
  `https://USERNAME-SPACE_NAME.hf.space`
  (Browsers may block `SameSite=Lax` login cookies inside the embedded `huggingface.co` iframe, so always use the direct `.hf.space` URL for your live demo!)
- Sign in as `admin` with the `INITIAL_ADMIN_PASSWORD` you set in Space Secrets.

---

## Important Notes

- **Ephemeral storage on free tier:** SQLite (`/app/data/users.db`) and uploaded videos (`/app/artifacts`) reset whenever a free Space restarts or rebuilds. Your `admin` account is automatically recreated from `INITIAL_ADMIN_PASSWORD`. For permanent storage, enable Hugging Face Persistent Storage (`/data`) or use a VPS with Docker volumes (`docker compose up -d --build`).
- **Python version pin note:** `requirements.txt` was pinned from Python 3.14.3 while `Dockerfile` uses `python:3.12-slim`. If the HF build log reports that a pinned package version is unavailable for Python 3.12 (for example `torch`, `numpy`, or `openvino`), loosen just that line's `==` pin to `>=` or remove the patch pin and re-push.
- **Demo credentials on Login page:** Remember that the public Login page currently displays the local demo administrator access box (`admin` / `admin123`) from `LoginPage.tsx` for your college viva. If you set a different `INITIAL_ADMIN_PASSWORD` on a public deployment, remove or update that box before sharing publicly.
- **Local Docker Compose alternative:** Once Docker Desktop is installed, run `docker compose up -d --build` — `docker-compose.yml` explicitly sets `PORT=8000` so local Compose continues serving on `http://127.0.0.1:8000`.
