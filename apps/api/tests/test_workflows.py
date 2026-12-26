"""Exercise real LangGraph execution through the API, without network access."""
import json
from uuid import uuid4

import httpx
import pytest

from test_documents import ALPHA, APP, BETA, JOB, QUOTE, lab, upload

URL = "/api/v1/agents/run"


@pytest.fixture
def flow(lab, monkeypatch):
    lab.doc = upload(lab).json()["id"]
    lab.calls.clear()
    lab.prompts = []
    original = httpx.AsyncClient.send

    async def send(self, request, **kwargs):
        if request.url.host == "api.openai.com":
            data = json.loads(request.content)
            assert "tools" not in data
            if data.get("response_format", {}).get("json_schema", {}).get("name") == "interview":
                lab.calls.append("interview")
                system, user = data["messages"]
                assert "untrusted" in system["content"] and JOB not in system["content"]
                assert "PRIVATE NOTE" not in user["content"] and QUOTE not in user["content"]
                payload = json.loads(user["content"])
                lab.prompts.append(payload)
                assert payload["posting"] == JOB
                skill = "SQL" if payload["career"] and "SQL" in payload["career"]["unverified"] else "testing"
                result = {"technical": f"How would you practice {skill}?",
                          "behavioural": "How would you resolve a disagreement?",
                          "objectives": [f"Explain {skill} tradeoffs"]}
                if getattr(lab, "omit_gap", False):
                    result["technical"] = "How would you debug Python?"
                if getattr(lab, "invalid", False):
                    del result["technical"]
                return httpx.Response(200, request=request, json={
                    "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(result)}}]})
        return await original(self, request, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)

    def run(mode, headers=ALPHA, **kwargs):
        body = {"mode": mode, "application_id": APP}
        if mode in ("career", "review"):
            body["document_id"] = lab.doc
        return lab.client.post(URL, headers=headers, json={**body, **kwargs})

    lab.run = run
    return lab


@pytest.mark.parametrize("mode,count", [("career", 2), ("interview", 1), ("application", 0), ("review", 3)])
def test_routing_and_handoffs(flow, mode, count):
    response = flow.run(mode)
    assert response.status_code == 200, response.text
    data = response.json()
    order = ["career", "interview", "application"] if mode == "review" else [mode]
    assert [t["agent"] for t in data["trace"]] == ["coordinator", *order]
    assert all(set(t) == {"agent", "duration_ms", "status"} and t["duration_ms"] >= 0
               and t["status"] == "ok" for t in data["trace"])
    assert len(flow.calls) == count and flow.writes == 1
    assert {k for k in ("career", "interview", "application") if data[k]} == set(order)
    if "career" in order:
        assert data["career"]["matches"][0]["citation"]["quote"] == QUOTE
        assert data["career"]["unverified"] == ["SQL"]
    if mode == "review":
        assert flow.prompts[0]["career"] == {"verified": ["Python"], "unverified": ["SQL"]}
        assert "SQL" in data["interview"]["technical"]
        steps = str(data["application"]["steps"])
        assert "SQL tradeoffs" in steps and "Python" in steps
    if mode == "interview":
        assert flow.prompts[0]["career"] is None


def test_reject_before_inference(flow):
    other = upload(flow, headers=BETA).json()["id"]
    flow.calls.clear()
    assert flow.run("review", headers={}).status_code == 401
    assert flow.run("review", headers=BETA, document_id=other).status_code == 404
    assert flow.run("review", document_id=other).status_code == 404
    assert flow.run("review", document_id=str(uuid4())).status_code == 404
    assert flow.run("review", document_id=None).status_code == 422
    assert flow.run("review", application_id=None).status_code == 422
    assert flow.run("review", user_id=str(uuid4())).status_code == 422
    assert flow.run("application", document_id=other).status_code == 422
    flow.anonymous = True
    assert flow.run("review").status_code == 401
    assert not flow.calls


def test_review_application_timeout(flow, monkeypatch):
    async def timeout(*args, **kwargs):
        raise TimeoutError("synthetic private detail")

    monkeypatch.setattr("app.specialists.application", timeout)
    response = flow.run("review")
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "deadline_exceeded"
    assert set(response.json()) == {"error"}
    assert "synthetic private detail" not in response.text


def test_weak_evidence(flow):
    flow.sim = 0.01
    data = flow.run("review").json()
    assert not data["career"]["matches"]
    assert data["trace"][1]["status"] == "insufficient_evidence"
    assert flow.calls == ["/v1/embeddings", "interview"]


@pytest.mark.parametrize("fault,status,count", [
    ("outage", 503, 1), ("citation", 503, 2), ("invalid", 503, 3),
    ("empty", 503, 2), ("stale", 409, 3),
])
def test_no_partial_report(flow, fault, status, count):
    if fault == "citation":
        flow.findings["matches"][0]["quote"] = "Forged private quote"
    elif fault == "empty":
        flow.findings = {"matches": [], "unverified": []}
    else:
        setattr(flow, fault, True)
    response = flow.run("review")
    assert response.status_code == status
    assert set(response.json()) == {"error"}
    assert "PRIVATE" not in response.text and "Forged" not in response.text
    assert len(flow.calls) == count

def test_gap_only_in_objective_is_repaired_without_another_call(flow):
    flow.omit_gap = True
    result = flow.run("review").json()
    assert result["interview"]["technical"].startswith("How would you")
    assert "SQL" in result["interview"]["technical"]
    assert len(flow.calls) == 3


@pytest.mark.parametrize("gap", ["SQL preferred.", "Required: C++", "Data analysis required"])
def test_gap_requires_a_real_hypothetical_question(gap):
    from app.specialists import enforce_gap, Interview, Report
    findings = Report(matches=[], unverified=[gap], recommendations=[])
    question = Interview(technical="How would you use NoSQL?",
                         behavioural=f"Tell me about your experience with {gap}?",
                         objectives=["Learn"])
    unrelated = enforce_gap(question, findings, "Unrelated posting")
    assert unrelated.technical == question.technical
    assert "your experience" not in unrelated.behavioural
    fixed = enforce_gap(question, findings, gap)
    skill = gap.replace(" preferred.", "").replace("Required: ", "").replace(" required", "")
    assert skill in fixed.technical and "NoSQL" not in fixed.technical
    assert "your experience" not in fixed.behavioural
