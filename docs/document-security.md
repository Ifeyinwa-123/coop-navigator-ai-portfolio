# Backend-only r?sum? ingestion

## Trust boundary

[0003_secure_ingestion.sql](../apps/api/migrations/0003_secure_ingestion.sql) follows the already applied 0002. It removes public.ingest_document, revokes the original column-level INSERT grants from browser roles and creates rag.ingest_document as SECURITY INVOKER. Neither a browser token nor the publishable key authorizes ingestion. Never restore the old authenticated grant. The private rag schema must remain outside the Data API.

- FastAPI authenticates via Supabase Auth. Upload requires an explicit false is_anonymous value from the verified user. The multipart form accepts only file. Authorization, feature gate, rate limit and PDF validation precede paid calls.
- The dedicated coop_ingestor role starts NOLOGIN and has no role memberships, table ownership, superuser, role management or RLS bypass privileges. Within rag it has schema usage, execution of the owner helper and ingestion function, INSERT on required columns and SELECT on document metadata for quota and consistency checks. It cannot select chunk content, update records or delete documents. As with other logins, audit inherited PUBLIC privileges on unrelated objects.
- FastAPI uses two short, separate direct PostgreSQL transactions. Each verifies the login and role, then binds the verified UUID with transaction-local set_config. No JWT claims are fabricated. Empty context sees no rows and cannot insert. SELECT and INSERT policies for this role use only that owner context. Defaults and the allocation trigger use the same source. User-token reads, matching and deletion continue through the Data API and 0002 owner policies.
- The first transaction checks capacity and private function execution before embeddings. It releases its connection before the provider call. The second stores all rows atomically. A race can still incur embedding cost before a final quota rejection. Connection or configuration errors fail closed with a generic 503. There is no fallback to an administrator or public RPC.
- The trusted backend binds identity. A stolen database login could set a different owner and insert synthetic records or inspect metadata. Protect and rotate its password, restrict network access and monitor usage. The invoker model needs underlying INSERT grants for this login. It is not a function-only capability.

## Hosted checklist

Only perform remote changes after explicit approval. Database setup and paid provider testing require separate approval. Keep UPLOADS_ENABLED=false throughout provisioning.

1. Verify the target project and backup. 0002 is already applied here. Do not rerun or edit it. In Supabase Data API settings retain public for the tracker and approved RPCs. Exclude rag from both Exposed schemas and Extra search path. If an old pilot grant is active, treat the old RPC as reachable until 0003 commits.
2. In Supabase Connect choose **Direct connection** on port 5432. The implementation requires the standard https://PROJECT_REF.supabase.co project URL and db.PROJECT_REF.supabase.co host. Ensure IPv6 reachability or the Supabase IPv4 add-on. No shared pooler, custom domain or port override is configured. Limit network access to the backend and authorized administrative addresses.
3. Under Database settings, download the project server root certificate for SSL verification. Store it outside the repository, for example in the local directory below. Use a current PostgreSQL psql client for administrative setup. The API uses psycopg independently of psql.
4. With approval, run the complete 0003 file once in the Supabase SQL Editor as the project database administrator. It is transactional. Stop on any unexpected role or object conflict. Never grant coop_ingestor to authenticated, anon, authenticator or client roles.
5. Verify the following before enabling login. The old function should be absent. The private function should be executable by coop_ingestor alone among the three listed roles. Both tables should force RLS. The ingestion function should be invoker and the role initially cannot log in.

```sql
select to_regprocedure('public.ingest_document(text,jsonb)') is null as old_route_absent;
select role_name,
       has_function_privilege(role_name, 'rag.ingest_document(text,jsonb)', 'EXECUTE') as can_ingest,
       has_any_column_privilege(role_name, 'rag.documents', 'INSERT') as can_insert,
       has_any_column_privilege(role_name, 'rag.document_chunks', 'INSERT') as can_insert_chunks
from (values ('anon'), ('authenticated'), ('coop_ingestor')) as roles(role_name);
select relname, relrowsecurity, relforcerowsecurity
from pg_class where relnamespace = 'rag'::regnamespace and relkind = 'r';
select prosecdef from pg_proc where oid = 'rag.ingest_document(text,jsonb)'::regprocedure;
select rolcanlogin, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, rolinherit
from pg_roles where rolname = 'coop_ingestor';
```

6. With provisioning approval, use a trusted administrative shell. Save the downloaded certificate at the indicated path. Enter the administrator password only at the prompt. Avoid placing any password in SQL text, command lines, shell history, tickets or the web project.

```powershell
$ref = Read-Host "Supabase project reference"
$env:PGSSLMODE = "verify-full"
$env:PGSSLROOTCERT = "$HOME\.postgresql\prod-ca.crt"
psql -h "db.$ref.supabase.co" -p 5432 -U postgres -d postgres -W
```

Inside psql set a newly generated, unique password via the hidden prompts. Enable login only after that succeeds.

```text
SET password_encryption = 'scram-sha-256';
\password coop_ingestor
ALTER ROLE coop_ingestor LOGIN;
\q
```

7. Confirm a read-only GET /rest/v1/documents?select=id&limit=0 with Accept-Profile set to rag returns 406 PGRST106. The previous check predates 0003. After PostgREST refreshes its cache, a POST to /rest/v1/rpc/ingest_document with an empty JSON object should have no exposed route. Use synthetic accounts and avoid logging request headers. Repeat the [two-account procedure](../README.md#two-account-integration-procedure).
8. To close access, set UPLOADS_ENABLED=false in the API and restart it. With administrator approval use ALTER ROLE coop_ingestor NOLOGIN to block new logins. Existing sessions must finish or be separately terminated. Rotate passwords with the same prompt procedure. Do not restore the public RPC.

See [Supabase direct connections](https://supabase.com/docs/guides/database/connecting-to-postgres), [SSL configuration](https://supabase.com/docs/guides/platform/ssl-enforcement) and [psql password prompts](https://www.postgresql.org/docs/current/app-psql.html).

## Backend setup

In apps/api only, install requirements and edit the ignored .env. Preserve existing Supabase and CORS settings. Never copy database credentials into the root or web configuration. Deployment may use process settings alone. OpenAI key or model conflicts block provider calls. The [normal local launcher](../README.md#run-locally) isolates file-based OpenAI settings and disables uploads.

```powershell
Set-Location "$HOME\coop-navigator-ai\apps\api"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad.exe .env
```

```dotenv
UPLOADS_ENABLED=false
INGESTION_DB_PASSWORD=
INGESTION_DB_CA=C:/Users/YOUR_WINDOWS_USER/.postgresql/prod-ca.crt
OPENAI_API_KEY=
OPENAI_GENERATION_MODEL=gpt-6-luna
```

Fill the password locally only after provisioning. Use the absolute path to the downloaded certificate. The API pins the login, database, direct host and port and requires verify-full. No service-role key or postgres administrator password belongs here. Only enable the feature and configure OpenAI for an approved [synthetic integration check](rag.md#controlled-integration-check). Listing and tracker access work without ingestion settings.

## Storage invariants

- At most 10 retained documents per owner. A transaction-scoped advisory lock serializes allocation. The independent unique constraint on (user_id, storage_slot) and slot range 1–10 enforce the hard bound under concurrency. Deletion and transaction rollback free capacity. A full quota raises PT409, translated to HTTP 409 document_quota_exceeded. Concurrent deletes may require retrying. The advisory preflight does not reserve a slot.
- Each PDF has up to 20 pages and 40,000 extracted characters. Each additional split advances at least 1,330 characters (1,800 minus a 200-character boundary search and 270 overlap). At most 30 extra chunks plus 20 initial page chunks fit. At most 48,100 characters including overlaps fit under the 50,000 stored-character cap. This bounds retained payloads per user to 500 chunks and 500,000 characters, excluding database overhead and indexes.
- The ingestion function checks the JSONB datum size (4 MiB), 1–50 chunks, per-chunk size of 1–1,800 characters, aggregate size and 1,536-element vectors before casting. HTTP and JSON parsing happen earlier. Enforce request size at the gateway too. Table checks and a statement trigger independently require one complete, contiguous zero-based batch. The index on (document_id, chunk_index) prevents appending another batch. All writes are atomic.
- Similarity requests require a non-null, nonzero vector with exactly 1,536 dimensions before any search. SQLSTATE 22023 rejects invalid input even when no document is visible. The owner check and explicit boolean false anonymous claim remain mandatory.

## Local regression checks

Run the [standard checks](../README.md#local-checks) including npm test under apps/api/tests/rls. PGlite uses pgvector but serializes connections. The additional Pytest fixture starts a separate disposable PostgreSQL cluster on loopback, runs all three migrations, and verifies two real transactions competing for the final slot. It uses synthetic identities, a random temporary password and no hosted URL. Set RAG_TEST_PG_BIN to the directory containing initdb and pg_ctl from a local PostgreSQL installation with pgvector. Run as a non-root OS user.

```powershell
Set-Location "$HOME\coop-navigator-ai\apps\api"
.\.venv\Scripts\python.exe -m pip install -r tests\requirements-postgres.txt
$env:RAG_TEST_PG_BIN = "C:\path\to\postgresql\bin"
.\.venv\Scripts\python.exe -m pytest -q
```

Without that variable the real login and race tests skip. With it, the test confirms PostgreSQL reports the second session blocked before resolving the first transaction. Both commit and rollback outcomes are checked.
