from typing import Literal

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.config import cors_origins
from app.documents import router as documents_router
from app.tracker import ApiError, api_error, invalid_input, router
from app.workflows import router as workflows_router


def create_app() -> FastAPI:
    api = FastAPI(title="Co-op Navigator AI", version="0.2.0")
    api.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        allow_credentials=False,
    )
    api.include_router(router)
    api.include_router(documents_router)
    api.include_router(workflows_router)
    api.add_exception_handler(ApiError, api_error)

    @api.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return await api_error(request, invalid_input())

    @api.get("/api/v1/health")
    def health() -> dict[str, Literal["ok"]]:
        return {"status": "ok"}

    return api


app = create_app()
