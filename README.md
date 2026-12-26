# Co-op Navigator AI

**A university co-op and internship assistant that connects job requirements to résumé evidence, interview practice and a preparation checklist.**

[Explore the public demo](https://coop-navigator-ai.ifeyinwambielu6.workers.dev/) · [Mobile preview](docs/images/demo-mobile.png) · [Architecture](docs/architecture.md) · [API contract](docs/api-contract.md)

Students juggling applications need to know which requirements they can substantiate, where to improve and what to do before each deadline. Co-op Navigator AI brings those decisions into one workspace. Students can inspect the evidence behind a match before deciding how to describe their experience.

[![Harbour Labs career review showing a cited Python match and an unverified SQL requirement](docs/images/demo-desktop.png)](https://coop-navigator-ai.ifeyinwambielu6.workers.dev/)

**Try the demo.** Expand the Python citation on page 2, see how the missing SQL evidence shapes a hypothetical interview question, then check off preparation tasks. The [standalone portfolio](apps/demo/README.md) displays selected results recorded during a live test with fictional data. It requires no account or upload, contacts no application backend and makes no paid API calls. Checklist progress resets on reload.

**The restricted application** implements authenticated, live AI workflows. Normal résumé uploads remain disabled pending release checks. Use synthetic data only.

## What students can do

- **Track applications** with company, position, posting, source URL, status, deadline, interview date and notes. Create, update and delete records independently of OpenAI.
- **Review a résumé** against one saved posting. Inspect expandable page citations, distinguish supported qualifications from evidence gaps and review suggested edits. The gated document manager supports upload, selection and deletion.
- **Practise interviews** with technical and behavioural questions and practice objectives. A complete review uses Career findings to address a gap without assuming prior experience.
- **Plan next steps** from saved dates and status. Run one specialist or combine all three, then inspect the ordered checklist and execution trace. Agents cannot edit tracker records or submit applications.

## System architecture

```mermaid
flowchart LR
    Student[Student] --> Web[Next.js dashboard]
    Web <-->|Email sign-in and session| Auth[Supabase Auth]
    Web -->|Bearer JWT| API[FastAPI]
    API -->|Verify user| Auth
    API -->|User token| Data[Supabase Data API]
    Data --> DB[(PostgreSQL + pgvector)]
    API -->|Gated PDF| Ingest[Private ingestion]
    Ingest -->|TLS transaction| DB
    API --> Graph[LangGraph]
    Graph -->|Scoped retrieval| Data
    Graph -->|Query embeddings and generation| AI[OpenAI API]
    Ingest -->|Chunk embeddings| AI
    Visitor[Portfolio visitor] --> Demo[Static demo with recorded results]
```

| Technology | Responsibility |
| --- | --- |
| Next.js, React, TypeScript, Tailwind CSS | Authenticated dashboard, forms, accessible controls and responsive results |
| Python, FastAPI, Pydantic | Request validation, authentication boundary and structured responses |
| LangGraph | Conditional routing and typed handoffs within one request |
| pypdf, OpenAI API | Page extraction, embeddings and structured generation with a configurable model (default `gpt-6-luna`) |
| Supabase Auth and Data API | Email/password sessions and user-scoped data access |
| PostgreSQL, pgvector | Relational constraints, ownership policies, atomic writes and cosine search |
| HTML, CSS, TypeScript | Independent static demo with local interactions |
| Pytest, PGlite, Playwright, axe-core | Backend regression tests, SQL policy checks, browser interaction and accessibility scans |

## LangGraph workflow

[`POST /api/v1/agents/run`](docs/api-contract.md#agent-workflows) checks ownership before inference. The coordinator follows the selected mode. A specialist request ends after one specialist. Complete preparation follows the full chain.

```mermaid
flowchart TD
    C[Coordinator] -->|career or review| R[Career Agent]
    C -->|interview| I[Interview Agent]
    C -->|application| A[Application Agent]
    R -->|review: matches and gaps| I
    I -->|review: objectives and Career findings| A
    R -->|career only| V[Validate and recheck selections]
    I -->|interview only| V
    A --> V
    V --> O[Results and sanitized trace]
```

The [graph](apps/api/app/agent_graph.py) carries a verified context, optional Career report, Interview questions and objectives, Application plan and trace. The planner combines dates with available recommendations and objectives using deterministic rules. Standalone planning makes **zero model calls**. Only Career and complete review require a résumé.

A run allows four nodes, a 30-second deadline and at most four provider attempts. A typical full review uses one query embedding and up to two generations, separate from upload. Weak evidence can yield general preparation. Invalid outputs and timeouts stop the run without a partial report. The trace exposes agent names, statuses and durations. There is no persistent conversation state.

## Retrieval and grounding

1. **Extract.** An isolated parser reads selectable PDF text, preserves page numbers and rejects malformed, encrypted or textless documents. Limits are 5 MiB, 20 pages and 40,000 extracted characters.
2. **Chunk and embed.** Split within pages near word boundaries at up to 1,800 characters with 270 characters of overlap. Validate the 1,536-dimensional vectors from `text-embedding-3-small` and store metadata, chunks and embeddings atomically.
3. **Retrieve.** Embed the saved job description and search only the selected owner's document using pgvector cosine similarity. Keep up to five passages scoring at least 0.20.
4. **Check the evidence.** Validate structured findings against posting phrases, retrieved references and verbatim quotes. Check negation, compound skills, durations and credentials. The server supplies citation labels. Insufficient support is **unverified**, which says nothing conclusive about the student's actual ability.

[Retrieval implementation and limitations](docs/rag.md) · [Agent design](docs/agents.md)

## Defence in depth

- **Identity.** FastAPI verifies the bearer JWT through Supabase Auth's user lookup. It derives ownership from the verified session and forwards the user token for ordinary Data API operations.
- **Isolation.** Forced row-level security protects applications, documents and chunks. User policies require an explicit non-anonymous claim. Composite foreign keys bind chunks to their owner's document and deletion cascades to chunks.
- **Private writes.** Browser roles cannot call ingestion. The backend uses a dedicated least-privilege `coop_ingestor` login with no RLS bypass, transaction-local ownership and TLS certificate and hostname verification (`verify-full`). Keep the `rag` schema outside the exposed Data API schemas.
- **Resource limits.** A quota preflight precedes embedding. Transaction locks and unique storage slots enforce ten documents per user under concurrency. Each document allows 50 chunks and 50,000 stored characters including overlap.
- **Untrusted inputs.** Schema checks, file limits and per-user throttling bound requests. Postings and retrieved text cannot choose routes or grant tools. Models receive no database credentials or write tools.

[Database design](docs/database-design.md) · [Ingestion security and provisioning](docs/document-security.md)

## Verification

| Scope | Evidence |
| --- | --- |
| Offline API tests | **108 passed, 2 skipped.** Synthetic PDFs and mocked Supabase and OpenAI responses exercise authentication, cross-user rejection, citation checks, handoffs, timeouts and provider budgets. The two skipped tests require a separate PostgreSQL instance with pgvector for private ingestion and concurrent quota checks. |
| Database policies | **7 passed.** PGlite ran the migrations with pgvector and simulated claims to check ownership and database restrictions. |
| Static demo | Local Chrome tests passed at 1,440, 390 and 320 px, including 24 automated axe scans. Network monitoring observed only the HTML, CSS and JavaScript files. |

**Historical live integration.** In [one controlled browser run](docs/requirements.md#synthetic-browser-verification), local Next.js and FastAPI used hosted Supabase, two synthetic accounts and four real OpenAI requests including upload. The review returned in 6.737 seconds. The tester verified the page-two Python citation, hypothetical SQL question, dated checklist and four-node trace. Five unauthorized operations returned 404 with zero provider calls. Test records were removed.

That run predates subsequent grounding changes. It demonstrates one scenario and provides no general accuracy or latency benchmark.

## Repository guide

| Path | Contents |
| --- | --- |
| [apps/web/app](apps/web/app) | Landing page, sign-in, tracker and preparation dashboard |
| [apps/api/app](apps/api/app) | FastAPI routes, retrieval, validation, graph and specialists |
| [apps/api/migrations](apps/api/migrations) | Ordered SQL migrations for applications, vector storage and backend-only ingestion |
| [apps/api/tests](apps/api/tests) | Synthetic fixtures, workflow tests, database policies and separate hosted harness |
| [apps/demo](apps/demo) | Independent static portfolio, build and browser tests |
| [docs](docs) | Architecture, contracts, security guidance and release criteria |

## Run locally

Use PowerShell from the repository root with Node.js 24, npm 11 and Python 3.14. Start each terminal at the root.

### Portfolio only

```powershell
Set-Location apps/demo
npm.cmd ci --ignore-scripts
npm.cmd run build
npm.cmd run preview
```

Open [the demo on port 4173](http://127.0.0.1:4173/). No environment files or hosted services are required.

### Restricted application

Use an approved Supabase test project with email confirmation, the exact redirect `http://127.0.0.1:3000/dashboard` and the Data API enabled for `public`. Tracker CRUD requires [migration 0001](apps/api/migrations/0001_applications.sql). Document features also require 0002 and 0003 plus [private role provisioning](docs/document-security.md#hosted-checklist). Review the target and obtain approval before applying any migration. Startup never migrates the database.

```powershell
if (!(Test-Path apps/web/.env.local)) { Copy-Item apps/web/.env.example apps/web/.env.local }
if (!(Test-Path apps/api/.env)) { Copy-Item apps/api/.env.example apps/api/.env }
```

Set the same Supabase project URL and publishable key in both files. Use `http://127.0.0.1:8000` as the web API base URL. Keep private database and provider settings exclusively in the backend. Leave OpenAI unconfigured for tracker-only use. Live analysis and interview requests can incur charges even with uploads disabled.

**Terminal 1 · FastAPI**

```powershell
Set-Location apps/api
if (!(Test-Path .venv/Scripts/python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B run_local.py --check
.\.venv\Scripts\python.exe -B run_local.py
```

The local launcher isolates file-based OpenAI settings from inherited overrides and forces uploads off. The configuration check makes no model request.

**Terminal 2 · Next.js**

```powershell
Set-Location apps/web
npm.cmd ci
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Open [the dashboard](http://127.0.0.1:3000/dashboard) or [FastAPI docs](http://127.0.0.1:8000/docs). Confirm registration in the same browser profile. The health indicator reports API liveness only.

## Local checks

After setup, stop the development servers and run from the repository root. The demo browser suite needs Chrome. The [optional multi-session tests](docs/document-security.md#local-regression-checks) require local PostgreSQL with pgvector.

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m pytest -q
Set-Location tests/rls
npm.cmd ci
npm.cmd test
Set-Location ../../../web
npm.cmd run lint
npm.cmd run build
npm.cmd run typecheck
Set-Location ../demo
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
npm.cmd test
```

## Two-account integration procedure

<details>
<summary>Manual isolation checks with synthetic accounts</summary>

After configuration and approved migration, use two isolated browser profiles A and B with separate test inboxes. Use only fictional records. Keep tokens out of screenshots, reports and terminal history.

1. Before signing in, visit /dashboard and confirm private data stays hidden. Check that GET /api/v1/me and GET /api/v1/applications without a bearer token return 401. Repeat with an invalid token.
2. Register and confirm each address. Sign in, refresh, and check GET /api/v1/me in each browser's Network panel. Verify distinct IDs. Check sign-out clears the view and a fresh sign-in restores it.
3. A creates North Fixture / QA Intern / Test sample workflows. B creates South Fixture / Design Intern / Test sample layouts. Record only the application IDs from the network responses. Set dates, status and fictional notes, reload and verify each sees only its own entry.
4. In B's browser use the network inspector's Edit and Resend feature (Firefox) on B's authenticated requests. Keep B's headers. Replace B's application ID in the URL with A's for GET, PATCH and DELETE. Expect 404 each time. Try inserting or patching with A's user_id in the JSON body. Expect 422. Refresh A and verify no changes. Repeat in reverse.
5. Verify database enforcement separately with the [direct policy checks](docs/database-design.md#direct-policy-checks). A privileged SQL Editor query without role switching does not exercise user policies.
6. Edit and clear optional fields on each profile's own record, delete it and verify it disappears on refresh. Sign out both profiles. Record results and revision without identifiers or credentials. Keep uploads disabled until the full [isolation gate](docs/requirements.md#isolation-gate) passes.

</details>

## Status and next steps

The portfolio is public. The authenticated application remains a restricted pilot. Retrieval can miss relevant passages, and exact quotations cannot prove every interpretation. Scanned PDFs need OCR, in-memory rate limits reset on restart, and the current workflow handles one application at a time.

Before accepting real student data, repeat the [isolation and release checks](docs/requirements.md#isolation-gate) against the target deployment, confirm retention and privacy requirements, and evaluate grounding across representative synthetic résumés. Future work includes multi-application prioritization and follow-up interview practice.
