import os
import re

_DEFAULT_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
_LOCAL_ORIGIN = re.compile(r"http://(?:localhost|127\.0\.0\.1):([1-9][0-9]{0,4})")


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", _DEFAULT_ORIGINS)
    origins = [value.strip() for value in raw.split(",") if value.strip()]
    for origin in origins:
        match = _LOCAL_ORIGIN.fullmatch(origin)
        if not match or int(match.group(1)) > 65535:
            raise ValueError("CORS_ORIGINS requires local HTTP origins with valid ports")
    return origins
