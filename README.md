# Co-op Navigator AI

A university co-op and internship application assistant in development. The local scaffold includes a Next.js landing page and a live FastAPI health indicator. Authentication, uploads, tracking, AI workflows and deployment remain planned. No credentials or external services are needed to run this version.

## Windows PowerShell quick start

Use two terminals. The commands below use the checkout under your home directory. Local tooling used for this setup includes Node.js 24.13.0, npm 11.6.2, Python 3.14.2 and Git 2.52.0.windows.1.

### Terminal 1 — FastAPI

```powershell
Set-Location "$HOME\coop-navigator-ai\apps\api"
if (!(Test-Path .\.venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:CORS_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Terminal 2 — Next.js

```powershell
Set-Location "$HOME\coop-navigator-ai\apps\web"
npm.cmd ci
$env:NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:8000"
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Open [the landing page](http://127.0.0.1:3000) and check the API status. [GET /api/v1/health](http://127.0.0.1:8000/api/v1/health) should return `{"status":"ok"}`. This checks process liveness only. Stop each service with Ctrl+C. Skip dependency installation on later starts unless dependencies change.

[.env.example](.env.example) lists defaults. The commands set variables per terminal, so no root environment file loader is required. The public base URL excludes the API path. Restart Next.js after changes and rebuild for production. Keep secrets out of public variables. If changing the web port, update the API origin list and restart FastAPI.

## Local checks

Stop the dev servers before building. Run after dependency installation.

```powershell
Set-Location "$HOME\coop-navigator-ai\apps\api"
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\web
npm.cmd run lint
npm.cmd run build
```

## Planned MVP

Compare a résumé PDF with a posting, identify missing evidence, practise interviews and prioritize tracked applications. Simple questions route to one specialist. A full review passes Career findings to Interview and then Application. Keep real uploads disabled until authentication and isolation tests pass.

Start with [requirements and schedule](docs/requirements.md). See [architecture](docs/architecture.md), [HTTP contract](docs/api-contract.md), [database](docs/database-design.md), [agent behavior](docs/agents.md) and [contributor instructions](AGENTS.md).
