# --- Stage 1: Build the React (TrafficLens AI) frontend ---
FROM node:22-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# --- Stage 2: Python FastAPI + Computer Vision runtime ---
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LOG_FORMAT=json \
    PORT=7860 \
    HOME=/home/appuser \
    DATABASE_URL=sqlite:////app/data/users.db \
    DB_PATH=/app/data/users.db \
    ARTIFACTS_DIR=/app/artifacts \
    MODEL_PATH=/app/models/yolov8s.pt

# ffmpeg enables browser-playable H.264 (+faststart) output videos
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libglib2.0-0 \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
# Use opencv-python-headless exclusively inside containers (avoid dual GUI + headless conflict)
RUN sed 's/^opencv-python==/opencv-python-headless==/' requirements.txt > /tmp/requirements-docker.txt \
    && pip install --no-cache-dir -r /tmp/requirements-docker.txt \
    && rm /tmp/requirements-docker.txt

# Copy backend code, pipeline modules, and built React SPA
COPY app.py config.py index.html bytetrack_bikes.yaml ./
COPY pipeline ./pipeline
COPY --from=frontend-builder /frontend/dist ./frontend/dist

# UID 1000 matches Hugging Face Spaces' required non-root container user
RUN useradd --create-home --uid 1000 --shell /bin/bash appuser \
    && mkdir -p /app/artifacts /app/data /app/models /home/appuser/.EasyOCR /home/appuser/.config/Ultralytics \
    && chown -R appuser:appuser /app /home/appuser

USER appuser

# Pre-download YOLO weights and EasyOCR English reader for faster cold starts
RUN python -c "import os, shutil; from ultralytics import YOLO; YOLO('yolov8s.pt'); os.path.exists('yolov8s.pt') and shutil.move('yolov8s.pt', '/app/models/yolov8s.pt')" || true
RUN python -c "import easyocr; easyocr.Reader(['en'], gpu=False)" || true

EXPOSE 7860 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/health || exit 1

CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-7860}"]
