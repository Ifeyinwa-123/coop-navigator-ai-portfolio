# Co-op Navigator AI

University co-op and internship tracker. This milestone adds Supabase email authentication and personal applications to the Next.js and FastAPI scaffold. The [résumé retrieval and job matching guide](docs/rag.md) covers the optional, gated PDF pipeline. The [backend agent workflow](docs/agents.md) supports individual specialists and a complete review. Choose a saved application in the dashboard. Select a résumé for Career Review or Complete Application Preparation. Interview Preparation and Application Planning work without a résumé. Only complete preparation transfers Career findings to Interview. Deployment remains future work. Use synthetic data only.

## Local setup on Windows

Use Node 24, npm 11 and Python 3.14. From a PowerShell terminal in your checkout, create only missing configuration files.

```powershell
Set-Location "$HOME\coop-navigator-ai"
if (!(Test-Path apps/web/.env.local)) { Copy-Item apps/web/.env.example apps/web/.env.local }
if (!(Test-Path apps/api/.env)) { Copy-Item apps/api/.env.example apps/api/.env }
notepad.exe apps/web/.env.local
notepad.exe apps/api/.env
```

1. Use the same project URL and publishable key from Supabase Connect in both files. Replace the two Supabase placeholders in each. Never put a service-role key, secret key, personal token or database password in these files. The root example is reference only.
2. Keep the API base URL at http://127.0.0.1:8000 without a path. CORS allows the two local web origins in the template. Use http://127.0.0.1:3000 consistently for browser sessions. Restart both processes after configuration changes. Rebuild Next.js when changing public settings for a production build.
3. In an approved test project, enable the email provider and email confirmations. Allow the exact redirect URL `http://127.0.0.1:3000/dashboard` in Auth URL Configuration. Use the standard confirmation link template. Open the link in the same browser profile used to register.
4. Tracker CRUD needs the Data API enabled with public exposed. Review [0001_applications.sql](apps/api/migrations/0001_applications.sql). **Only after explicit approval**, check the target project and run the entire migration once in its SQL Editor. Stop on conflicts with existing objects. The app never migrates on startup. The migration creates the table, index, trigger, grants and policies in one transaction.

## Private document ingestion

Use the [0003 configuration and verification guide](docs/document-security.md) for the dedicated database role. The current project already has 0002. Never reapply it or grant browser roles ingestion rights. Only the API needs the private database settings. Keep uploads off until approved.

## Agent workflow

Install the updated API requirements below. From the local API docs, authenticate and use [POST /api/v1/agents/run](docs/api-contract.md#agent-workflows). The application-only mode requires a saved application and uses no AI requests. Other modes can incur charges even with uploads disabled. Keep the backend key private and check for stale process overrides before any authorized live run. The offline tests mock external services.

## Run locally

Terminal 1 — API

```powershell
Set-Location "$HOME\coop-navigator-ai\apps\api"
if (!(Test-Path .venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B run_local.py --check
.\.venv\Scripts\python.exe -B run_local.py
```

The launcher uses only the ignored `apps/api/.env` for OpenAI settings. It reports inherited conflicts by setting name, removes those overrides only inside the launcher process and its children, and forces uploads off. The check command makes no provider request. If no file key exists, the tracker remains usable. Restart after changes.

For deployment, provide the key and optional model through the server environment without a local file and start `python -m uvicorn app.main:app` with the host and port required by the platform. Conflicting nonempty file and process settings stop provider calls with HTTP 503. Never print either value when diagnosing conflicts.

Terminal 2 — web

```powershell
Set-Location "$HOME\coop-navigator-ai\apps\web"
npm.cmd ci
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Open [the web app](http://127.0.0.1:3000) or [API docs](http://127.0.0.1:8000/docs). The [health endpoint](http://127.0.0.1:8000/api/v1/health) checks API process liveness only. A green indicator cannot verify Supabase settings or migrations.

See the [synthetic browser verification and remaining release gates](docs/requirements.md#synthetic-browser-verification).

## Local checks

See the [document security review](docs/document-security.md) before enabling ingestion. The [multi-session test](docs/document-security.md#local-regression-checks) needs a local PostgreSQL installation with pgvector and an explicit binary path.

Stop the development servers before building. The API tests use simulated Supabase responses. The separate Node suite runs all three migrations with pgvector in a disposable in-memory PostgreSQL engine with synthetic auth functions. Neither needs a hosted project.

```powershell
Set-Location "$HOME\coop-navigator-ai\apps\api"
.\.venv\Scripts\python.exe -m pytest -q
Set-Location tests\rls
npm.cmd ci
npm.cmd test
Set-Location ..\..\..\web
npm.cmd run lint
npm.cmd run build
npm.cmd run typecheck
```

## Two-account integration procedure

After configuration and approved migration, use two isolated browser profiles A and B with separate test inboxes. Use only fictional records. Keep tokens out of screenshots, reports and terminal history.

1. Before signing in, visit /dashboard and confirm private data stays hidden. Check that GET /api/v1/me and GET /api/v1/applications without a bearer token return 401. Repeat with an invalid token.
2. Register and confirm each address. Sign in, refresh, and check GET /api/v1/me in each browser's Network panel. Verify distinct IDs. Check sign-out clears the view and a fresh sign-in restores it.
3. A creates North Fixture / QA Intern / Test sample workflows. B creates South Fixture / Design Intern / Test sample layouts. Record only the application IDs from the network responses. Set dates, status and fictional notes, reload and verify each sees only its own entry.
4. In B's browser use the network inspector's Edit and Resend feature (Firefox) on B's authenticated requests. Keep B's headers. Replace B's application ID in the URL with A's for GET, PATCH and DELETE. Expect 404 each time. Try inserting or patching with A's user_id in the JSON body. Expect 422. Refresh A and verify no changes. Repeat in reverse.
5. Verify database enforcement separately with the [direct policy checks](docs/database-design.md#direct-policy-checks). A privileged SQL Editor query without role switching does not exercise user policies.
6. Edit and clear optional fields on each profile's own record, delete it and verify it disappears on refresh. Sign out both profiles. Record results and revision without identifiers or credentials. Keep uploads disabled until the full [isolation gate](docs/requirements.md#isolation-gate) passes.

See [architecture](docs/architecture.md), [HTTP contract](docs/api-contract.md), [database](docs/database-design.md), [agents](docs/agents.md) and [contributor instructions](AGENTS.md).
