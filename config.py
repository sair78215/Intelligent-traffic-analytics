"""Centralized runtime configuration loaded from environment variables (and optional .env file)."""

import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


def _load_dotenv_file(env_path: Path = Path(".env")) -> None:
    """Minimal zero-dependency .env loader; never overrides already-set environment variables."""
    if not env_path.is_file():
        return
    try:
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


class Settings(BaseModel):
    app_name: str = "Intelligent Traffic Analytics System"
    brand_name: str = "TrafficLens AI"
    app_version: str = "2.0.0"

    # Security & sessions
    app_secret_key: Optional[str] = None
    initial_admin_password: Optional[str] = None
    allow_public_registration: bool = False
    cookie_secure: bool = False
    session_ttl_seconds: int = Field(default=24 * 3600, gt=60)

    # Storage & database
    database_url: str = "sqlite:///users.db"
    db_path: str = "users.db"
    artifacts_dir: str = "artifacts"
    max_upload_mb: int = Field(default=200, ge=1, le=2048)

    # Computer vision & ANPR
    model_path: str = "yolov8s_openvino_model"
    plate_model_path: str = ""
    anpr_mode: str = "v2"
    anpr_all_vehicles: bool = False
    frame_skip: int = Field(default=2, ge=1, le=10)
    process_width: int = Field(default=960, ge=320, le=3840)

    # Observability
    log_format: str = "text"  # "text" or "json"
    log_level: str = "INFO"


def load_settings(load_env_file: bool = True) -> Settings:
    """Build a Settings instance from current environment variables."""
    if load_env_file:
        _load_dotenv_file()

    db_url = os.getenv("DATABASE_URL", "sqlite:///users.db")
    db_path = os.getenv("DB_PATH")
    if not db_path:
        if db_url.startswith("sqlite:///"):
            db_path = db_url[len("sqlite:///"):]
        else:
            db_path = "users.db"

    return Settings(
        app_name=os.getenv("APP_NAME", "Intelligent Traffic Analytics System"),
        brand_name=os.getenv("BRAND_NAME", "TrafficLens AI"),
        app_secret_key=os.getenv("APP_SECRET_KEY") or None,
        initial_admin_password=os.getenv("INITIAL_ADMIN_PASSWORD") or None,
        allow_public_registration=os.getenv("ALLOW_PUBLIC_REGISTRATION", "false").lower() == "true",
        cookie_secure=os.getenv("COOKIE_SECURE", "false").lower() == "true",
        session_ttl_seconds=int(os.getenv("SESSION_TTL_SECONDS", str(24 * 3600))),
        database_url=db_url,
        db_path=db_path,
        artifacts_dir=os.getenv("ARTIFACTS_DIR", "artifacts"),
        max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "200")),
        model_path=os.getenv("MODEL_PATH", "yolov8s_openvino_model"),
        plate_model_path=os.getenv("PLATE_MODEL_PATH", ""),
        anpr_mode=os.getenv("ANPR_MODE", "v2").lower(),
        anpr_all_vehicles=os.getenv("ANPR_ALL_VEHICLES", "false").lower() == "true",
        frame_skip=int(os.getenv("FRAME_SKIP", "2")),
        process_width=int(os.getenv("PROCESS_WIDTH", "960")),
        log_format=os.getenv("LOG_FORMAT", "text").lower(),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )
