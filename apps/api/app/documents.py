"""Authenticated document lifecycle and one-shot job matching."""
import asyncio
import base64
import json
import os
import re
import subprocess
import sys
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from uuid import UUID

import httpx
from fastapi import APIRouter, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, TypeAdapter
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app import ingestion, rag_ai
from app.config import local_settings
from app.tracker import ApiError, Auth, Session, invalid_input, rows, unauthorized, unavailable

router = APIRouter(prefix="/api/v1")
MAX_BYTES = 5 * 1024 * 1024
_attempts = defaultdict(deque)


class Document(BaseModel):
    id: UUID
    filename: str
    created_at: AwareDatetime
    chunk_count: int


class Documents(BaseModel):
    items: list[Document]
    next_cursor: str | None


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: UUID


class Citation(BaseModel):
    document_id: UUID
    filename: str
    page: int
    chunk_index: int
    quote: str


class Match(BaseModel):
    qualification: str
    citation: Citation


class Report(BaseModel):
    matches: list[Match]
    unverified: list[str]
    recommendations: list[str]


def missing():
    return ApiError(404, "not_found", "Document not found.")


def too_large():
    return ApiError(413, "document_too_large", "Use up to 5 MiB, 20 pages and 40,000 characters.")


@asynccontextmanager
async def budget(user_id: UUID, action: str):
    limit, seconds = (3, 60) if action == "upload" else (10, 30)
    now = monotonic()
    for key in list(_attempts):
        if _attempts[key][-1] <= now - 60:
            del _attempts[key]
    attempts = _attempts[user_id, action]
    while attempts and attempts[0] <= now - 60:
        attempts.popleft()
    if len(attempts) >= limit:
        raise ApiError(429, "rate_limited", "Wait one minute before retrying.")
    attempts.append(now)
    try:
        async with asyncio.timeout(seconds):
            yield
    except TimeoutError:
        raise ApiError(504, "deadline_exceeded", "Processing timed out. Refresh before retrying.") from None


async def rpc(auth: Session, name: str, **arguments):
    try:
        response = await auth.client.post("/rest/v1/rpc/" + name, json=arguments)
        if response.status_code == 401:
            raise unauthorized()
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        raise unavailable() from None


async def metadata(auth: Session, doc_id: UUID):
    doc = await rpc(auth, "get_document", p_id=str(doc_id))
    if not doc:
        raise missing()
    if doc.get("id") != str(doc_id):
        raise unavailable()
    return doc


@router.get("/documents")
async def documents(auth: Auth, limit: int = Query(20, ge=1, le=50),
                    cursor: str | None = Query(None, max_length=160)) -> Documents:
    before = key = None
    if cursor is not None:
        try:
            stamp, raw_id = base64.b64decode(cursor, altchars=b"-_", validate=True).decode().split("|")
            before = TypeAdapter(AwareDatetime).validate_python(stamp).isoformat()
            key = str(UUID(raw_id))
        except ValueError:
            raise invalid_input() from None
    data = await rpc(auth, "list_documents", p_limit=limit + 1, p_before=before, p_id=key)
    next_cursor = None
    if len(data) > limit:
        last = data[limit - 1]
        raw = f"{last['created_at']}|{last['id']}"
        next_cursor = base64.urlsafe_b64encode(raw.encode()).decode()
    return Documents(items=data[:limit], next_cursor=next_cursor)


@router.delete("/documents/{id}", status_code=204)
async def delete_document(id: UUID, auth: Auth) -> Response:
    if await rpc(auth, "delete_document", p_id=str(id)) is not True:
        raise missing()
    return Response(status_code=204)


async def read_pdf(request: Request):
    # Authenticate and check the feature gate before consuming the multipart body.
    if request.headers.get("content-type", "").split(";")[0].lower() != "multipart/form-data":
        raise ApiError(415, "unsupported_format", "Use a multipart PDF upload.")
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > MAX_BYTES + 65536:
            raise too_large()
        body.extend(part)

    async def stream():
        yield bytes(body)

    try:
        form = await MultiPartParser(request.headers, stream(), max_files=1, max_fields=0).parse()
    except (MultiPartException, ValueError):
        raise invalid_input() from None
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise invalid_input()
        name = re.split(r"[/\\]", file.filename or "")[-1].strip()
        if not name.lower().endswith(".pdf") or file.content_type not in (
            "application/pdf", "application/octet-stream"
        ):
            raise ApiError(415, "unsupported_format", "Upload a PDF file.")
        if len(name) > 255 or not name.isprintable():
            raise invalid_input()
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise too_large()
        if not data.startswith(b"%PDF-"):
            raise ApiError(415, "unsupported_format", "Choose a valid PDF file.")
        return name, data
    finally:
        await form.close()


def parse_pdf(data: bytes):
    # Bound CPU time and keep parser diagnostics and API credentials out of the child.
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).with_name("pdf_text.py"))],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
            env={k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "TEMP", "TMP"}},
        )
    except subprocess.TimeoutExpired:
        raise ApiError(504, "deadline_exceeded", "PDF extraction timed out.") from None
    if result.returncode == 2:
        raise too_large()
    if result.returncode:
        raise ApiError(422, "unreadable_pdf", "Use an unencrypted PDF with selectable text.")
    return json.loads(result.stdout)


@router.post("/documents", status_code=201, openapi_extra={"requestBody": {
    "required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["file"],
        "properties": {"file": {"type": "string", "format": "binary"}},
    }}},
}})
async def upload(request: Request, auth: Auth) -> Document:
    if not auth.nonanonymous:
        raise unauthorized()
    enabled = os.getenv("UPLOADS_ENABLED")
    if enabled is None:
        enabled = local_settings().get("UPLOADS_ENABLED")
    if enabled != "true":
        raise ApiError(403, "uploads_disabled", "Uploads are disabled during privacy checks.")
    async with budget(auth.user.id, "upload"):
        name, data = await read_pdf(request)
        chunks = await asyncio.to_thread(parse_pdf, data)
        await asyncio.to_thread(ingestion.check_capacity, auth.user.id)
        vectors = await rag_ai.embed([c["content"] for c in chunks])
        for chunk, vector in zip(chunks, vectors, strict=True):
            chunk["embedding"] = vector
        doc = await asyncio.to_thread(ingestion.store, auth.user.id, name, chunks)
        return Document.model_validate(doc)


async def retrieve(auth: Session, job: str, document_id: UUID) -> list[dict]:
    parts = [job[i:i + 1800] for i in range(0, len(job), 1800) if job[i:i + 1800].strip()]
    vectors = await rag_ai.embed(parts)
    query = [sum(col) / len(vectors) for col in zip(*vectors)]
    hits = await rpc(auth, "match_document", p_id=str(document_id), p_query=query)
    return [h for h in hits[:5] if h["similarity"] >= 0.20]


@router.post("/applications/{id}/match")
async def match_application(id: UUID, body: Selection, auth: Auth) -> Report:
    async with budget(auth.user.id, "match"):
        application = (await rows(auth, "GET", id))[0]
        doc = await metadata(auth, body.document_id)
        job = application.job_description
        evidence = await retrieve(auth, job, body.document_id)
        report = await rag_ai.analyze(job, evidence, doc)
        # Do not return a stale analysis if the user removed the PDF or edited the posting.
        await metadata(auth, body.document_id)
        if (await rows(auth, "GET", id))[0].updated_at != application.updated_at:
            raise ApiError(409, "stale_application", "The posting changed. Refresh and retry.")
        return Report.model_validate(report)
