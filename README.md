# Co-op Navigator AI

Co-op Navigator AI helps university students apply for co-ops and internships. Track opportunities, compare a résumé PDF with a job description, identify skill gaps, improve résumé bullets and practice technical and behavioural interviews.

Ask one specialist a question or request a full review. The coordinator passes Career findings to Interview and then Application for a prioritized next action. Only the student edits the tracker.

**Status** — Design only. The two-week goal is a working hosted pilot. There is no runnable app, deployment or dependency manifest yet.

## Planned workspace

| Path | Responsibility | Local tooling |
| --- | --- | --- |
| `apps/web` | Next.js, TypeScript, Tailwind CSS, Supabase sign-in and chat UI | npm |
| `apps/api` | Python, FastAPI, LangGraph, OpenAI calls and database migrations | Python venv and pip |
| `docs` | Release criteria and design contracts | Markdown |

Supabase hosts Auth and PostgreSQL with pgvector. FastAPI owns all application data access. The browser only talks directly to Supabase for authentication.

## Build sequence

1. Scaffold the two apps and deploy a health check. Keep uploads off.
2. Prove authentication and database isolation with synthetic data and two users.
3. Deliver application tracking and cited résumé matching, then interview practice, prioritization and the full review.
4. Test deletion, failures and privacy on the hosted app before inviting students.

Start with [requirements and schedule](docs/requirements.md). See [architecture](docs/architecture.md), [HTTP contract](docs/api-contract.md), [database](docs/database-design.md), [agent behavior](docs/agents.md) and [contributor instructions](AGENTS.md).
