"""Offline provider boundary and process-local startup tests."""
import asyncio
import os

import httpx
import pytest

import run_local
from app import rag_ai
from app.tracker import ApiError


@pytest.fixture
def transport(monkeypatch):
    sent = []

    async def intercept(self, request, **kwargs):
        sent.append(request.headers["Authorization"])
        return httpx.Response(200, json={"ok": True}, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", intercept)
    monkeypatch.delenv("OPENAI_GENERATION_MODEL", raising=False)
    return sent


@pytest.mark.parametrize("path", ["chat/completions", "embeddings"])
def test_conflict_blocks_transport(monkeypatch, transport, path):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-inherited")
    monkeypatch.setattr(rag_ai, "local_settings", lambda: {"OPENAI_API_KEY": "dummy-local"})
    with pytest.raises(ApiError) as error:
        asyncio.run(rag_ai._openai(path, {}))
    assert error.value.status == 503 and error.value.code == "provider_configuration_conflict"
    assert "dummy" not in error.value.message and not transport


@pytest.mark.parametrize("process,file", [(None, "dummy"), ("dummy", None), ("dummy", "dummy")])
def test_unambiguous_provider(monkeypatch, transport, process, file):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    if process:
        monkeypatch.setenv("OPENAI_API_KEY", process)
    monkeypatch.setattr(rag_ai, "local_settings", lambda: {"OPENAI_API_KEY": file})
    asyncio.run(rag_ai._openai("embeddings", {}))
    assert transport == ["Bearer dummy"]


def test_project_local_startup(monkeypatch, transport, capsys):
    for name in ("LANGSMITH_TRACING", "UPLOADS_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-inherited")
    monkeypatch.setenv("OPENAI_GENERATION_MODEL", "dummy-model")
    settings = {"OPENAI_API_KEY": "dummy-file", "OPENAI_GENERATION_MODEL": "gpt-6-luna"}
    monkeypatch.setattr(run_local, "local_settings", lambda: settings)
    monkeypatch.setattr(rag_ai, "local_settings", lambda: settings)
    run_local.configure_local()
    output = capsys.readouterr().out
    assert "conflicting" in output and "dummy" not in output
    assert os.environ["UPLOADS_ENABLED"] == "false"
    assert "OPENAI_API_KEY" not in os.environ and rag_ai.generation_model() == "gpt-6-luna"
    asyncio.run(rag_ai._openai("embeddings", {}))
    assert transport == ["Bearer dummy-file"]


def test_model_conflict_blocks_transport(monkeypatch, transport):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    monkeypatch.setenv("OPENAI_GENERATION_MODEL", "different-model")
    monkeypatch.setattr(rag_ai, "local_settings", lambda: {"OPENAI_GENERATION_MODEL": "gpt-6-luna"})
    with pytest.raises(ApiError) as error:
        asyncio.run(rag_ai._openai("chat/completions", {}))
    assert error.value.code == "provider_configuration_conflict"
    assert not transport
