FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LOG_FORMAT=json \
    ARTIFACTS_DIR=/app/artifacts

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

COPY app.py config.py index.html bytetrack_bikes.yaml ./
COPY pipeline ./pipeline

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/artifacts /app/data \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
