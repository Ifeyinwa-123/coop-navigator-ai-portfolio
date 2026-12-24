from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import cors_origins


def create_app() -> FastAPI:
    api = FastAPI(title="Co-op Navigator AI", version="0.1.0")
    api.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["GET"],
        allow_credentials=False,
    )

    @api.get("/api/v1/health")
    def health() -> dict[str, Literal["ok"]]:
        return {"status": "ok"}

    return api


app = create_app()
