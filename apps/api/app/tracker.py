import base64
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter,
    field_validator, model_validator,
)

from app.config import supabase_settings

router = APIRouter(prefix="/api/v1")
Status = Literal[
    "saved", "applied", "interviewing", "offered", "rejected", "withdrawn", "accepted"
]


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


async def api_error(request: Request, exc: ApiError):
    return JSONResponse(
        status_code=exc.status,
        content={"error": {"code": exc.code, "message": exc.message,
                           "request_id": str(uuid4())}},
        headers={"WWW-Authenticate": "Bearer"} if exc.status == 401 else (
            {"Retry-After": "60"} if exc.status == 429 else {}
        ),
    )


def unauthorized():
    return ApiError(401, "invalid_session", "Sign in again.")


def unavailable():
    return ApiError(503, "service_unavailable", "Please try again later.")


def invalid_input():
    return ApiError(422, "invalid_input", "Check application fields and request parameters.")


class User(BaseModel):
    id: UUID
    email: str = Field(min_length=1)


@dataclass
class Session:
    user: User
    client: httpx.AsyncClient = field(repr=False)
    nonanonymous: bool = False


async def session(credentials: Annotated[
    HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
]):
    if not credentials or not re.fullmatch(r"[A-Za-z0-9_.-]+", credentials.credentials):
        raise unauthorized()
    url, key = supabase_settings()
    if not re.fullmatch(r"sb_publishable_[a-zA-Z0-9_-]+", key) or "REPLACE_ME" in key:
        raise unavailable()
    try:
        parts = urlsplit(url)
        if (not parts.hostname or parts.username or parts.password or parts.path
                or parts.query or parts.fragment or not (parts.scheme == "https" or
                (parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1"}))):
            raise unavailable()
        headers = {"apikey": key, "Authorization": f"Bearer {credentials.credentials}"}
        client = httpx.AsyncClient(base_url=url, headers=headers, timeout=10, follow_redirects=False)
    except (ValueError, httpx.InvalidURL):
        raise unavailable() from None
    async with client:
        try:
            response = await client.get("/auth/v1/user")
        except httpx.HTTPError:
            raise unavailable() from None
        if response.status_code in {400, 401, 403, 422}:
            raise unauthorized()
        if response.status_code != 200:
            raise unavailable()
        try:
            data = response.json()
            user = User.model_validate(data)
        except ValueError:
            raise unauthorized() from None
        if data.get("is_anonymous") or data.get("role") != "authenticated":
            raise unauthorized()
        yield Session(user, client, nonanonymous=data.get("is_anonymous") is False)


Auth = Annotated[Session, Depends(session)]


class Editable(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    company: str | None = Field(None, min_length=1, max_length=150)
    position: str | None = Field(None, min_length=1, max_length=150)
    job_description: str | None = Field(None, min_length=1, max_length=8000)
    source_url: str | None = Field(None, max_length=2048)
    application_deadline: date | None = None
    status: Status | None = None
    interview_date: AwareDatetime | None = None
    notes: str | None = Field(None, max_length=4000)

    @field_validator("source_url")
    @classmethod
    def validate_url(cls, value):
        if value is not None:
            url = TypeAdapter(HttpUrl).validate_python(value)
            if url.scheme != "https" or url.username or url.password or any(c.isspace() for c in value):
                raise ValueError("HTTPS required")
        return value

    @field_validator("application_deadline", "interview_date", mode="before")
    @classmethod
    def iso_input(cls, value, info):
        if value is None:
            return None
        if not isinstance(value, str) or (
            info.field_name == "application_deadline" and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)
        ) or (info.field_name == "interview_date" and "T" not in value):
            raise ValueError("ISO date or timestamp required")
        return value

    @field_validator("interview_date")
    @classmethod
    def utc(cls, value):
        return value.astimezone(timezone.utc) if value else None


class Create(Editable):
    company: str = Field(min_length=1, max_length=150)
    position: str = Field(min_length=1, max_length=150)
    job_description: str = Field(min_length=1, max_length=8000)
    status: Status = "saved"


class Patch(Editable):
    @model_validator(mode="after")
    def require_changes(self):
        required = {"company", "position", "job_description", "status"}
        if not self.model_fields_set or any(
            getattr(self, key) is None for key in self.model_fields_set & required
        ):
            raise ValueError("Supply editable fields and preserve required values")
        return self


class Application(Create):
    id: UUID
    created_at: AwareDatetime
    updated_at: AwareDatetime


class Page(BaseModel):
    items: list[Application]
    next_cursor: str | None


async def rows(auth: Session, method: str, record_id: UUID | None = None,
               body: Editable | None = None, **params) -> list[Application]:
    if method != "POST":
        params["user_id"] = f"eq.{auth.user.id}"
    if record_id:
        params["id"] = f"eq.{record_id}"
    params["select"] = ",".join(Application.model_fields)
    try:
        response = await auth.client.request(
            method, "/rest/v1/applications", params=params,
            headers={"Prefer": "return=representation"},
            json=body.model_dump(mode="json", exclude_unset=True) if body else None,
        )
    except httpx.HTTPError:
        raise unavailable() from None
    if response.status_code == 401:
        raise unauthorized()
    if response.status_code == 400 and body:
        raise invalid_input()
    if response.status_code not in {200, 201}:
        raise unavailable()
    try:
        result = TypeAdapter(list[Application]).validate_python(response.json())
    except ValueError:
        raise unavailable() from None
    if record_id and not result:
        raise ApiError(404, "not_found", "Application not found.")
    if (record_id or method == "POST") and len(result) != 1:
        raise unavailable()
    return result


@router.get("/me")
async def me(auth: Auth) -> User:
    return auth.user


@router.post("/applications", status_code=201)
async def create_application(body: Create, auth: Auth) -> Application:
    return (await rows(auth, "POST", body=body))[0]


@router.get("/applications")
async def list_applications(auth: Auth, limit: int = Query(20, ge=1, le=50),
                            cursor: str | None = Query(None, max_length=160)) -> Page:
    params = {"order": "created_at.desc,id.desc", "limit": limit + 1}
    if cursor is not None:
        try:
            raw = base64.b64decode(cursor, altchars=b"-_", validate=True).decode()
            stamp, key = raw.split("|")
            parsed = datetime.fromisoformat(stamp)
            if parsed.tzinfo is None:
                raise ValueError()
            timestamp = parsed.astimezone(timezone.utc).isoformat()
            params["or"] = (
                f"(created_at.lt.{timestamp},"
                f"and(created_at.eq.{timestamp},id.lt.{UUID(key)}))"
            )
        except (ValueError, OverflowError):
            raise invalid_input() from None
    items = await rows(auth, "GET", **params)
    next_cursor = None
    if len(items) > limit:
        last = items[limit - 1]
        key = f"{last.created_at.isoformat()}|{last.id}"
        next_cursor = base64.urlsafe_b64encode(key.encode()).decode()
    return Page(items=items[:limit], next_cursor=next_cursor)


@router.get("/applications/{id}")
async def read_application(id: UUID, auth: Auth) -> Application:
    return (await rows(auth, "GET", id))[0]


@router.patch("/applications/{id}")
async def update_application(id: UUID, body: Patch, auth: Auth) -> Application:
    return (await rows(auth, "PATCH", id, body))[0]


@router.delete("/applications/{id}", status_code=204)
async def delete_application(id: UUID, auth: Auth) -> Response:
    await rows(auth, "DELETE", id)
    return Response(status_code=204)
