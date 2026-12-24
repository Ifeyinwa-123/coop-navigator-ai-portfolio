import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app

APPS = "/api/v1/applications"
ME = "/api/v1/me"
INPUT = {"company": "Fixture", "position": "Intern", "job_description": "Test forms"}
USERS = {name: str(uuid4()) for name in ("alpha", "beta", "anonymous")}


def bearer(name):
    return {"Authorization": f"Bearer {name}"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://synthetic.invalid")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    records = {}

    async def send(self, request, **kwargs):
        assert request.url.host == "synthetic.invalid"
        assert request.headers["apikey"] == "sb_publishable_test"
        name = request.headers["authorization"].removeprefix("Bearer ")
        if request.url.path == "/auth/v1/user":
            if name == "down":
                raise httpx.ConnectError("synthetic outage")
            if name not in USERS:
                return httpx.Response(401)
            return httpx.Response(200, json={
                "id": USERS[name], "email": name + "@example.invalid",
                "role": "authenticated", "is_anonymous": name == "anonymous",
            })
        assert request.url.path == "/rest/v1/applications"
        owner = USERS[name]
        assert name != "anonymous"
        params = request.url.params
        body = json.loads(request.content or b"{}")
        assert "user_id" not in body
        assert "user_id" not in params["select"]
        if request.method == "POST":
            key = str(uuid4())
            stamp = "2026-01-01T00:00:00Z"
            row = dict(body, id=key, created_at=stamp, updated_at=stamp)
            records[key] = (owner, row)
            return httpx.Response(201, json=[row])
        assert params["user_id"] == "eq." + owner
        found = []
        for key, (uid, row) in list(records.items()):
            if uid != owner or ("id" in params and params["id"] != "eq." + key):
                continue
            if request.method == "PATCH":
                row.update(body)
            if request.method == "DELETE":
                del records[key]
            found.append(row)
        return httpx.Response(200, json=found)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    with TestClient(create_app()) as api:
        yield api


@pytest.mark.parametrize("name", [None, "invalid", "expired", "anonymous"])
def test_auth_required(client, name):
    headers = bearer(name) if name else {}
    item = APPS + "/" + str(uuid4())
    for method, url in [("GET", ME), ("POST", APPS), ("GET", APPS),
                        ("GET", item), ("PATCH", item), ("DELETE", item)]:
        response = client.request(method, url, headers=headers, json=INPUT)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_session"


def test_unavailable(client, monkeypatch):
    assert client.get(ME, headers=bearer("down")).status_code == 503
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_secret_invalid")
    assert client.get(ME, headers=bearer("alpha")).status_code == 503



def test_supabase_config_created_after_startup(client, tmp_path, monkeypatch):
    from app import config

    local = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_FILE", local, raising=False)
    monkeypatch.delenv("SUPABASE_URL")
    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY")
    assert client.get(ME, headers=bearer("alpha")).status_code == 503
    local.write_text(
        "SUPABASE_URL=https://synthetic.invalid\n"
        "SUPABASE_PUBLISHABLE_KEY=sb_publishable_test\n",
        encoding="utf-8",
    )
    assert client.get(ME, headers=bearer("alpha")).status_code == 200
    assert client.get(ME, headers=bearer("invalid")).status_code == 401
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "invalid")
    assert client.get(ME, headers=bearer("alpha")).status_code == 503

def test_two_users(client):
    a, b = bearer("alpha"), bearer("beta")
    assert client.get(ME, headers=a).json()["id"] == USERS["alpha"]
    response = client.post(APPS, headers=a, json=INPUT)
    assert response.status_code == 201
    item = APPS + "/" + response.json()["id"]
    assert client.post(APPS, headers=b, json={**INPUT, "user_id": USERS["alpha"]}).status_code == 422
    own = client.post(APPS, headers=b, json={**INPUT, "company": "Other"}).json()
    assert client.get(APPS, headers=b).json()["items"] == [own]
    assert client.get(item, headers=b).status_code == 404
    assert client.patch(item, headers=b, json={"notes": "blocked"}).status_code == 404
    assert client.delete(item, headers=b).status_code == 404
    assert client.get(item, headers=a).json() == response.json()
    assert client.patch(item, headers=a, json={"status": "applied"}).json()["status"] == "applied"
    assert client.delete(item, headers=a).status_code == 204
    assert client.get(item, headers=a).status_code == 404


@pytest.mark.parametrize("body", [{}, {"company": None}, {"status": "bad"}, {"user_id": USERS["beta"]},
                                  {"source_url": "http://example.invalid"}, {"interview_date": "2026-01-01T12:00"}])
def test_bad_patch(client, body):
    response = client.patch(APPS + "/" + str(uuid4()), headers=bearer("alpha"), json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_preflight(client):
    response = client.options(APPS, headers={
        "Origin": "http://127.0.0.1:3000",
        "Access-Control-Request-Method": "PATCH",
        "Access-Control-Request-Headers": "authorization,content-type",
    })
    assert response.status_code == 200
