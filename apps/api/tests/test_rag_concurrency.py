"""Real concurrent sessions. Only ever start and use our own temporary cluster."""
import json
import os
import secrets
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest


@pytest.fixture
def cluster(tmp_path):
    home = os.getenv("RAG_TEST_PG_BIN")
    if not home:
        pytest.skip("Set RAG_TEST_PG_BIN for the disposable multi-session pgvector test")
    import psycopg

    data = tmp_path / "data"
    password = secrets.token_urlsafe(32)
    password_file = tmp_path / "init.pw"
    password_file.write_text(password, encoding="ascii")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    def run(exe, *options):
        binary = Path(home) / (exe + ".exe" if os.name == "nt" else exe)
        subprocess.run([str(binary), "-D", str(data), *options], check=True,
                       env={k: v for k, v in os.environ.items() if not k.startswith("PG")})

    try:
        run("initdb", "-U", "postgres", "-A", "scram-sha-256", "--pwfile",
            str(password_file), "-E", "UTF8", "--no-locale", "--no-sync")
    finally:
        password_file.unlink()
    with (data / "postgresql.conf").open("a", encoding="ascii") as config:
        config.write("\nunix_socket_directories = ''\n")
    run("pg_ctl", "-l", str(tmp_path / "postgres.log"), "-o",
        f"-h 127.0.0.1 -p {port}", "-w", "start")
    try:
        def connect(user="postgres", secret=password):
            return psycopg.connect(host="127.0.0.1", hostaddr="127.0.0.1", port=port,
                                   dbname="postgres", user=user, password=secret,
                                   sslmode="disable", connect_timeout=5, autocommit=True)
        yield connect
    finally:
        run("pg_ctl", "-m", "fast", "-w", "stop")


@pytest.fixture
def database(cluster):
    from psycopg import sql
    from app import ingestion

    owner, other = uuid4(), uuid4()
    with cluster() as a:
        a.execute("""
            create role anon;
            create role authenticated;
            create schema auth;
            create table auth.users(id uuid primary key);
            create function auth.jwt() returns jsonb language sql stable as $$
                select current_setting('request.jwt.claims',true)::jsonb
            $$;
            create function auth.uid() returns uuid language sql stable as $$
                select (auth.jwt()->>'sub')::uuid
            $$;
            grant usage on schema auth, public to authenticated, anon;
        """)
        a.execute("insert into auth.users values (%s)", (owner,))
        for migration in sorted((Path(__file__).parents[1] / "migrations").glob("*.sql")):
            a.execute(migration.read_text(encoding="utf-8"))
        a.execute("insert into auth.users values (%s)", (other,))
        role = a.execute("""
            select rolcanlogin, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls,
                   rolreplication, rolinherit from pg_roles where rolname='coop_ingestor'
        """).fetchone()
        assert role == (False,) * 7
        secret = secrets.token_urlsafe(32)
        verifier = a.pgconn.encrypt_password(secret.encode(), b"coop_ingestor").decode()
        a.execute(sql.SQL("alter role coop_ingestor login password {}").format(sql.Literal(verifier)))

        def connect():
            return cluster(ingestion.ROLE, secret)

        yield a, connect, owner, other


CHUNKS = [{"page": 1, "content": "synthetic", "embedding": [1] + [0] * 1535}]


def test_private_ingestion(database, monkeypatch):
    import psycopg
    from app import ingestion
    from app.tracker import ApiError

    admin, connect, owner, other = database
    monkeypatch.setattr(ingestion, "_connect", connect)
    # A wrong login must fail before the preflight, even for an administrator.
    with monkeypatch.context() as patch:
        from contextlib import nullcontext
        patch.setattr(ingestion, "_connect", lambda: nullcontext(admin))
        with pytest.raises(ApiError) as denied:
            ingestion.check_capacity(owner)
        assert denied.value.status == 503

    ingestion.check_capacity(owner)
    doc = ingestion.store(owner, "sample.pdf", CHUNKS)
    assert admin.execute("select user_id from rag.documents").fetchone() == (owner,)
    assert admin.execute("select user_id from rag.document_chunks").fetchone() == (owner,)
    with pytest.raises(ApiError):
        ingestion.store(other, "invalid.pdf", CHUNKS + [dict(CHUNKS[0], page=21)])
    assert admin.execute("select count(*) from rag.documents").fetchone()[0] == 1
    with connect() as conn:
        for rollback in (False, True):
            conn.execute("begin")
            conn.execute("select set_config('rag.verified_owner', %s, true)", (str(owner),))
            assert str(conn.execute("select id from rag.documents").fetchone()[0]) == doc["id"]
            conn.execute("rollback" if rollback else "commit")
            assert conn.execute("select id from rag.documents").fetchall() == []
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("select rag.ingest_document('x.pdf',%s)", (json.dumps(CHUNKS),))
        with conn.transaction():
            conn.execute("select set_config('rag.verified_owner', %s, true)", (str(other),))
            assert conn.execute("select id from rag.documents").fetchall() == []
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select content from rag.document_chunks")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("update rag.documents set filename='forged.pdf'")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("insert into rag.documents(user_id,filename,chunk_count) values (%s,'x.pdf',1)", (owner,))
    admin.execute("set role authenticated")
    for sub, visible in ((other, False), (owner, True)):
        claims = json.dumps({"sub": str(sub), "is_anonymous": False})
        admin.execute("select set_config('request.jwt.claims',%s,false)", (claims,))
        assert bool(admin.execute("select get_document(%s)", (doc["id"],)).fetchone()[0]) == visible
        assert admin.execute("select delete_document(%s)", (doc["id"],)).fetchone()[0] == visible
    admin.execute("reset role")
    assert admin.execute("select count(*) from rag.document_chunks").fetchone()[0] == 0


def test_concurrent_last_slot(database, monkeypatch):
    import psycopg
    from app import ingestion
    from app.tracker import ApiError

    admin, connect, owner, other = database
    monkeypatch.setattr(ingestion, "_connect", connect)

    def ingest(conn):
        conn.execute("select set_config('rag.verified_owner', %s, true)", (str(owner),))
        return conn.execute("select rag.ingest_document('test.pdf', %s::jsonb)",
                            (json.dumps(CHUNKS),)).fetchone()[0]

    def compete(conn):
        with conn.transaction():
            return ingest(conn)

    with connect() as a, connect() as b, ThreadPoolExecutor(max_workers=1) as worker:
        for conn in (a, b):
            conn.execute("set statement_timeout='10s'")
        for _ in range(9):
            compete(a)

        for release in ("rollback", "commit"):
            ingestion.check_capacity(owner)
            a.execute("begin")
            first = ingest(a)
            waiting = worker.submit(compete, b)
            try:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    blockers = a.execute("select pg_blocking_pids(%s)", (b.info.backend_pid,)).fetchone()[0]
                    if a.info.backend_pid in blockers:
                        break
                    time.sleep(0.02)
                else:
                    pytest.fail("second session did not wait on the first")
            finally:
                a.execute(release)
            if release == "rollback":
                winner = waiting.result(timeout=5)
            else:
                with pytest.raises(psycopg.Error) as error:
                    waiting.result(timeout=5)
                assert error.value.sqlstate == "PT409"
                winner = first
            assert admin.execute("select count(*) from rag.documents").fetchone()[0] == 10
            assert admin.execute("select count(*) from rag.document_chunks").fetchone()[0] == 10
            ingestion.check_capacity(other)
            for action in (lambda: ingestion.check_capacity(owner),
                           lambda: ingestion.store(owner, "extra.pdf", CHUNKS)):
                with pytest.raises(ApiError) as error:
                    action()
                assert error.value.status == 409
            admin.execute("delete from rag.documents where id=%s", (winner["id"],))
