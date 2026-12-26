from uuid import uuid4

import psycopg
import pytest

from app import ingestion
from app.tracker import ApiError


def test_connection_is_project_bound_and_requires_verified_tls(monkeypatch, tmp_path):
    ca = tmp_path / "fixture.crt"
    ca.touch()
    monkeypatch.setattr(ingestion, "local_settings", lambda: {})
    monkeypatch.setattr(ingestion, "supabase_settings", lambda: ("https://fixture.supabase.co", ""))
    monkeypatch.setenv("INGESTION_DB_CA", str(ca))
    monkeypatch.setenv("INGESTION_DB_PASSWORD", "synthetic")
    monkeypatch.setenv("PGUSER", "postgres")
    monkeypatch.setenv("PGSSLMODE", "disable")
    calls = []

    def connect(**kwargs):
        calls.append(kwargs["user"])
        assert kwargs["host"] == "db.fixture.supabase.co"
        assert kwargs["sslrootcert"] == str(ca)
        assert kwargs["sslmode"] == "verify-full"
        assert kwargs["port"] == 5432
        raise psycopg.OperationalError("private details")

    monkeypatch.setattr(ingestion.psycopg, "connect", connect)
    with pytest.raises(ApiError) as failure:
        ingestion.check_capacity(uuid4())
    assert failure.value.status == 503
    assert "private details" not in failure.value.message
    ca.unlink()
    with pytest.raises(ApiError):
        ingestion.check_capacity(uuid4())
    ca.touch()
    monkeypatch.setenv("INGESTION_DB_PASSWORD", "")
    with pytest.raises(ApiError):
        ingestion.check_capacity(uuid4())
    assert calls == ["coop_ingestor"]
