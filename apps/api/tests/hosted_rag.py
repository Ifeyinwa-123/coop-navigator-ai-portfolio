"""Explicitly invoked hosted smoke test. Never collected by pytest or imported by FastAPI."""
import json
import logging
import os
import re
import runpy
import sys
import warnings
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
import psycopg
from dotenv import dotenv_values
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
JOB = "Python required. SQL preferred."
QUOTE = "Built a Python test suite"
UNIT = [1.0] + [0.0] * 1535
DOC = "/api/v1/documents"
APP = "/api/v1/applications"
stage = "startup"


class TestFailure(Exception):
    pass


def check(condition, message):
    if not condition:
        raise TestFailure(message)


def status(response, expected):
    if response.status_code != expected:
        raise TestFailure(f"HTTP {response.status_code} expected {expected}")
    return response.json() if expected != 204 else None


def mark(label):
    global stage
    stage = label
    print("CHECK", label, flush=True)


def quota(ingestion, owner):
    marker = "quota-" + uuid4().hex + ".pdf"
    chunk = dict(page=1, content="Synthetic quota fixture", embedding=UNIT)

    def count(conn):
        return conn.execute("select count(id) from rag.documents where user_id=%s", (owner,)).fetchone()[0]

    def put(conn, parts):
        conn.execute("select rag.ingest_document(%s,%s)", (marker, Jsonb(parts))).fetchone()

    with ingestion._transaction(owner) as conn:
        check(count(conn) == 1, "unexpected initial document count")
        with conn.transaction(force_rollback=True):
            try:
                with conn.transaction():
                    put(conn, [chunk, dict(chunk, page=21)])
            except psycopg.Error as exc:
                check(exc.sqlstate == "23514", "unexpected invalid page response")
            else:
                raise TestFailure("invalid chunk accepted")
            check(count(conn) == 1, "partial insertion")
            for _ in range(9):
                put(conn, [chunk])
            check(count(conn) == 10, "ten slots unavailable")
            try:
                with conn.transaction():
                    put(conn, [chunk])
            except psycopg.Error as exc:
                check(exc.sqlstate == "PT409", "unexpected quota response")
            else:
                raise TestFailure("quota exceeded")
            check(count(conn) == 10, "unexpected count after quota failure")
    with ingestion._transaction(owner) as conn:
        check(count(conn) == 1, "quota rollback failed")
    print("PASS invalid chunk rollback, ten slots, PT409, fresh-connection rollback")


def run():
    if sys.argv[1:] != ["--synthetic-hosted"] or Path.cwd() != ROOT:
        raise TestFailure("run from apps/api with --synthetic-hosted")
    sys.path.insert(0, str(ROOT))
    from app import ingestion, pdf_text
    from app.config import local_settings, supabase_settings
    from app.main import create_app
    from fastapi.testclient import TestClient

    mark("configuration and gate")
    check(os.getenv("UPLOADS_ENABLED", local_settings().get("UPLOADS_ENABLED")) != "true",
          "external uploads must be off")
    url, key = supabase_settings()
    check(re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", url)
          and key.startswith("sb_publishable_"), "invalid project configuration")
    accounts = dotenv_values(ROOT / ".env.e2e", encoding="utf-8-sig", interpolate=False)
    check(all(accounts.get(f"TEST_{s}_{k}") for s in "AB" for k in ("EMAIL", "PASSWORD")),
          "two confirmed test accounts required")
    check(accounts["TEST_A_EMAIL"].casefold() != accounts["TEST_B_EMAIL"].casefold(),
          "test accounts must be distinct")
    pdf = runpy.run_path(str(ROOT / "tests/test_documents.py"))["pdf"]
    tag = uuid4().hex
    labels = {s: f"fixture-{tag}-{s}" for s in "AB"}
    calls, tokens, owners, docs, jobs = [], {}, {}, {}, {}
    expected = {}
    original = httpx.AsyncClient.send

    async def guarded(self, request, **kwargs):
        if request.url.host == httpx.URL(url).host and request.url.scheme == "https":
            return await original(self, request, **kwargs)
        check(request.url.host == "api.openai.com" and "apikey" not in request.headers,
              "unexpected outbound HTTP")
        data = json.loads(request.content)
        path = request.url.path
        calls.append(path)
        if path == "/v1/embeddings":
            check(data["model"] == "text-embedding-3-small" and data["dimensions"] == 1536,
                  "embedding configuration")
            texts = data["input"]
            if len(texts) > 1:
                check(len(texts) == 3 and texts[0][-270:] == texts[1][:270]
                      and all(len(t) <= 1800 for t in texts) and QUOTE in texts[2],
                      "PDF extraction or overlap")
            items = [{"index": i, "embedding": UNIT if QUOTE in text or text == JOB
                      else [0, 1] + [0] * 1534} for i, text in enumerate(texts)]
            payload = {"data": items[::-1]}
        else:
            check(path == "/v1/chat/completions" and data["store"] is False, "unexpected generation")
            system, user = data["messages"]
            prompt = json.loads(user["content"])
            check("untrusted" in system["content"] and prompt["posting"] == JOB,
                  "untrusted source handling")
            sources = prompt["sources"]
            check(len(sources) == 1 and sources[0]["text"] == expected["text"], "wrong evidence")
            result = dict(matches=[dict(qualification="Python", ref=sources[0]["ref"], quote=QUOTE)],
                          unverified=["SQL"])
            payload = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(result)}}]}
        return httpx.Response(200, request=request, json=payload)

    def headers(s):
        return {"Authorization": "Bearer " + tokens[s]}

    def req(s, method, path, code=200, **kwargs):
        return status(client.request(method, path, headers=headers(s), **kwargs), code)

    def rpc(s, name, **args):
        return status(remote.post("/rest/v1/rpc/" + name, headers=headers(s), json=args), 200)

    def hits(s, doc_id):
        return rpc(s, "match_document", p_id=doc_id, p_query=UNIT)

    def listing(s, path):
        page = req(s, "GET", path + "?limit=50")
        check(page["next_cursor"] is None, "unexpected paging")
        return page["items"]

    def cleanup():
        problems = []
        for s in "AB":
            for path, field, marker in [(DOC, "filename", labels[s]+".pdf"), (APP, "company", labels[s])]:
                try:
                    for item in listing(s, path):
                        if item[field] == marker:
                            req(s, "DELETE", path + "/" + item["id"], 204)
                            if path == DOC:
                                check(hits(s, item["id"]) == [], "residual chunks")
                    check(not any(x[field] == marker for x in listing(s, path)), "residue")
                    print("CLEAN", s, path)
                except Exception:
                    problems.append(s + path)
        if problems:
            print("RECHECK cleanup", problems, "synthetic marker", tag)
            raise TestFailure("cleanup incomplete")

    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {"OPENAI_API_KEY":"offline-synthetic-only",
                                                     "UPLOADS_ENABLED":"false"}))
        stack.enter_context(patch("app.rag_ai.local_settings", return_value={}))
        stack.enter_context(patch.object(httpx.AsyncClient, "send", guarded))
        remote = stack.enter_context(httpx.Client(base_url=url, headers={"apikey": key},
                                                 timeout=15, follow_redirects=False))
        client = stack.enter_context(TestClient(create_app()))

        def logout(s):
            try:
                r = remote.post("/auth/v1/logout?scope=local", headers=headers(s))
                check(r.status_code in (200, 204), "logout failure")
            except Exception:
                print("WARNING session logout incomplete", s)

        for s in "AB":
            mark(s + " sign-in and empty synthetic account check")
            result = status(remote.post("/auth/v1/token?grant_type=password", json={
                "email": accounts[f"TEST_{s}_EMAIL"], "password": accounts[f"TEST_{s}_PASSWORD"]
            }), 200)
            tokens[s] = result["access_token"]
            stack.callback(logout, s)
            check(result["user"].get("email_confirmed_at") and result["user"].get("is_anonymous") is False,
                  "confirmed synthetic identity required")
            owners[s] = UUID(req(s, "GET", "/api/v1/me")["id"])
            check(str(owners[s]) == result["user"]["id"], "identity mismatch")
            with ingestion._transaction(owners[s]) as conn:
                check(conn.execute("select count(id) from rag.documents").fetchone()[0] == 0,
                      "test account has documents")
            check(status(remote.get("/rest/v1/applications?select=id&limit=1",
                                    headers=headers(s)), 200) == [], "test account has applications")
            req(s, "POST", DOC, 403)
            check(not listing(s, DOC), "unexpected documents")
        check(owners["A"] != owners["B"], "same owner")
        stack.callback(cleanup)
        with patch.dict(os.environ, {"UPLOADS_ENABLED":"true"}):
            for s in "AB":
                mark(s + " hosted PDF and saved application")
                source = pdf("x"*1530 + "y"*270 + "z"*1500, labels[s] + " " + QUOTE)
                chunks = pdf_text.extract(source)
                check(len(chunks) == 3 and chunks[2]["page"] == 2, "fixture shape")
                d = req(s, "POST", DOC, 201, files={"file":(labels[s]+".pdf",source,"application/pdf")})
                docs[s] = d["id"]
                check(d["filename"] == labels[s]+".pdf" and d["chunk_count"] == 3, "metadata mismatch")
                jobs[s] = req(s, "POST", APP, 201, json=dict(company=labels[s], position="QA Intern",
                                                          job_description=JOB))["id"]
                result = hits(s, docs[s])
                check(len(result)==3 and result[0]["chunk_index"]==2 and result[0]["similarity"]>0.99,
                      "cosine ranking")
                check(all((h["content"],h["page"]) == (chunks[h["chunk_index"]]["content"],
                      chunks[h["chunk_index"]]["page"]) for h in result), "chunk round trip")
                print("PASS",s,"three chunks, metadata, hosted cosine ranking")
            for s, other in (("A","B"),("B","A")):
                mark(s + " isolation and citation")
                check([d["id"] for d in listing(s,DOC)] == [docs[s]], "foreign document")
                check([j["id"] for j in listing(s,APP)] == [jobs[s]], "foreign application")
                check(rpc(s,"get_document",p_id=docs[other]) is None, "foreign metadata")
                check(hits(s,docs[other]) == [], "foreign text")
                req(s, "DELETE", DOC+"/"+docs[other], 404)
                check(len(hits(other,docs[other]))==3, "foreign deletion")
                before = len(calls)
                for job, doc_id in ((jobs[s],docs[other]),(jobs[other],docs[s])):
                    req(s,"POST",APP+"/"+job+"/match",404,json={"document_id":doc_id})
                check(len(calls)==before,"unauthorized model call")
                expected["text"] = labels[s] + " " + QUOTE
                report = req(s,"POST",APP+"/"+jobs[s]+"/match",json={"document_id":docs[s]})
                check(report["matches"] == [dict(qualification="Python",
                    citation=dict(document_id=docs[s],filename=labels[s]+".pdf",page=2,
                                  chunk_index=2,quote=QUOTE))], "citation mismatch")
                check(report["unverified"]==["SQL"] and report["recommendations"]
                      and labels[other] not in str(report),"invalid report")
                print("PASS",s,"foreign reads, matches and deletion denied; exact page-two quote")
            mark("rollback and quota")
            quota(ingestion, owners["A"])
            mark("owner deletion and cascade")
            for s in "AB":
                check(len(hits(s,docs[s]))==3, "missing pre-delete hits")
                req(s,"DELETE",DOC+"/"+docs[s],204)
                check(hits(s,docs[s])==[] and not listing(s,DOC), "residual chunks")
                req(s,"POST",APP+"/"+jobs[s]+"/match",404,json={"document_id":docs[s]})
            check(len(calls)==6,"provider count")
            print("PASS both cascades, six mock provider calls")
        mark("gate restored")
        req("A","POST",DOC,403)


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    logging.disable(logging.CRITICAL)
    try:
        run()
    except Exception as exc:
        print("FAILED", stage, type(exc).__name__, str(exc) if type(exc) is TestFailure else "",
              "line", __import__("traceback").extract_tb(exc.__traceback__)[-1].lineno)
        sys.exit(1)
    print("PASS hosted integration and cleanup")
