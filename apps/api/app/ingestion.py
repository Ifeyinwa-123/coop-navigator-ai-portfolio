"""Backend-only PostgreSQL boundary for verified résumé uploads."""
import os
import re
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from app.config import local_settings, supabase_settings
from app.tracker import ApiError, unavailable

ROLE = "coop_ingestor"


def quota_error():
    return ApiError(409, "document_quota_exceeded", "Delete a résumé before uploading another.")


def _connect():
    # Pin the direct database endpoint to the same project that verified the
    # session. No caller-supplied DSN, fallback admin login or TLS downgrade.
    url, _ = supabase_settings()
    project = re.fullmatch(r"https://([a-z0-9-]+)\.supabase\.co", url)
    local = local_settings()
    password = os.getenv("INGESTION_DB_PASSWORD", local.get("INGESTION_DB_PASSWORD"))
    root = os.getenv("INGESTION_DB_CA", local.get("INGESTION_DB_CA"))
    if not project or not password or not root or not Path(root).is_absolute() or not Path(root).is_file():
        raise unavailable()
    return psycopg.connect(
        host=f"db.{project[1]}.supabase.co", port=5432, dbname="postgres",
        user=ROLE, password=password, sslmode="verify-full", sslrootcert=root,
        connect_timeout=5, autocommit=True, prepare_threshold=None,
        options="-c search_path=pg_catalog -c statement_timeout=10000 -c lock_timeout=5000",
    )


@contextmanager
def _transaction(owner: UUID):
    # Both the preflight and the write have a short, independent transaction.
    # Never hold a database connection during PDF parsing or an OpenAI call.
    try:
        with _connect() as conn, conn.transaction():
            role, login, bypass, privileged = conn.execute(
                "select current_user, session_user, rolbypassrls, rolsuper "
                "from pg_catalog.pg_roles where rolname = current_user"
            ).fetchone()
            if role != ROLE or login != ROLE or bypass or privileged:
                raise unavailable()
            conn.execute("select set_config('rag.verified_owner', %s, true)", (str(owner),))
            yield conn
    except psycopg.Error as exc:
        if exc.sqlstate == "PT409":
            raise quota_error() from None
        # Database diagnostics can contain filenames, row data or connection details.
        raise unavailable() from None


def check_capacity(owner: UUID):
    with _transaction(owner) as conn:
        count, allowed = conn.execute(
            "select count(id), has_function_privilege(current_user, "
            "'rag.ingest_document(text,jsonb)', 'EXECUTE') from rag.documents "
            "where user_id = %s", (owner,),
        ).fetchone()
        if not allowed:
            raise unavailable()
        if count >= 10:
            raise quota_error()


def store(owner: UUID, filename: str, chunks: list[dict]):
    with _transaction(owner) as conn:
        doc = conn.execute(
            "select rag.ingest_document(%s, %s)", (filename, Jsonb(chunks))
        ).fetchone()[0]
        if not doc or doc.get("chunk_count") != len(chunks):
            raise unavailable()
        return doc
