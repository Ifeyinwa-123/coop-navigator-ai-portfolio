import os
import re
from pathlib import Path

from dotenv import dotenv_values

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def local_settings():
    # Uvicorn's Python reloader does not watch .env. Keep file values out
    # of os.environ so later edits are visible and process settings win.
    return dotenv_values(ENV_FILE, encoding="utf-8-sig", interpolate=False)


def supabase_settings() -> tuple[str, str]:
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    if url is None or key is None:
        values = local_settings()
        if url is None:
            url = values.get("SUPABASE_URL")
        if key is None:
            key = values.get("SUPABASE_PUBLISHABLE_KEY")
    return (url or "").strip().rstrip("/"), (key or "").strip()


_DEFAULT_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
_LOCAL_ORIGIN = re.compile(r"http://(?:localhost|127\.0\.0\.1):([1-9][0-9]{0,4})")


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS")
    if raw is None:
        raw = local_settings().get("CORS_ORIGINS", _DEFAULT_ORIGINS) or ""
    origins = [value.strip() for value in raw.split(",") if value.strip()]
    for origin in origins:
        match = _LOCAL_ORIGIN.fullmatch(origin)
        if not match or int(match.group(1)) > 65535:
            raise ValueError("CORS_ORIGINS requires local HTTP origins with valid ports")
    return origins
