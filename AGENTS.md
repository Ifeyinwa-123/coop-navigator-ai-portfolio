# Contributor instructions

Read [release criteria](docs/requirements.md) and the relevant design documents before changing behavior. These documents describe planned interfaces. Check the actual tree before running commands.

- Keep Next.js, TypeScript and Tailwind in `apps/web`. Use npm and commit its lockfile when scaffolding is authorized.
- Keep FastAPI, LangGraph and versioned database migrations in `apps/api`. Use a local Python virtual environment and pip. Keep environments, credentials and student data out of Git.
- Maintain [API](docs/api-contract.md), [database](docs/database-design.md) and [agent](docs/agents.md) contracts together. Document deliberate changes and migration effects.
- Derive identity from verified Supabase sessions. For tracker requests use the Supabase Data API with the verified user token and publishable key. Enforce ownership with RLS and keep privileged keys out of runtime paths. Use only the backend coop_ingestor login for document writes and transaction-local verified identity. Never grant ingestion to browser roles. Never trust owner IDs from clients or models.
- Use synthetic fixtures. Keep real uploads disabled until the [isolation gate](docs/requirements.md#isolation-gate) passes in the target environment. Repeat after auth, database policy or retrieval changes.
- For future implementation, run applicable web type checks, lint, build, API tests and integration tests against a disposable database. Test both allowed and denied access. Mock OpenAI by default. Report checks run, failures and anything unverified. See README.md for local Pytest, lint and build commands.
- Keep the two-week scope. Avoid introducing queues, streaming, Docker, scraping or application submission during the pilot.

## Product boundaries

- Limit every workflow to university co-op and internship applications. Keep tracker CRUD independent of OpenAI. Never fetch source URLs or let model output change an application.
- Route simple requests to one of Career, Interview or Application. Use only the explicit full review for the typed Career → Interview → Application sequence. Preserve citation provenance and test stage failures, stale selections and call limits.
- Test application CRUD, ranking and review with two accounts. Reject mixed-owner selections before model calls.
