# System architecture

## Current milestone

Next.js dashboard → FastAPI authentication → isolated PDF extraction → OpenAI embeddings → private PostgreSQL ingestion transaction → private pgvector storage. For analysis, FastAPI loads a saved posting, retrieves only the selected owner’s evidence and validates structured model output. See [RAG implementation and verification](rag.md). Tracker CRUD stays independent of AI. FastAPI now runs a request-scoped [LangGraph workflow](agents.md) for one saved application. The dashboard runs the four explicit modes for one application. Results and checklist state are scoped to the current selection and session. Conversation history and multi-application ranking remain future milestones.

## Product and execution paths

The pilot serves university co-op and internship applicants only. A simple list and edit form track applications without model calls. Students enter postings manually and choose records for each turn. The tracker remains usable during an OpenAI outage.

- An explicit mode routes through the coordinator to one specialist. Career compares résumé evidence to job requirements and suggests edits. Interview runs technical or behavioural practice. Application orders preparation steps using the saved status and event dates.
- Explicit review runs Career → Interview → Application once for one saved posting and one résumé. Typed findings connect the stages. FastAPI returns a single validated answer or an error. The [graph contract](agents.md) defines limits and failures. No route submits applications or edits the tracker.

## Deployment

Use one managed Next.js deployment and one long-running managed Python service with native builds. Proposed hosts are Vercel and Render, subject to budget and timeout checks. Place the API near Supabase PostgreSQL. Use HTTPS, separate test and pilot configuration and an explicit allowlist of web origins. Browser uploads go straight to FastAPI.

| Boundary | Responsibility |
| --- | --- |
| Next.js | Supabase Auth session, tracker CRUD, application and document pickers, conversation list, mode selector, rendered plain text and citation labels |
| FastAPI | Verify identity, enforce limits, parse PDFs, run the graph and control database transactions |
| Supabase | Email/password Auth and RLS-protected PostgreSQL tables with pgvector |
| OpenAI | Embed extracted text and queries, route ambiguous turns and generate structured answers |

Only the Supabase URL, publishable key and API base URL belong in public web configuration. Keep database credentials and OpenAI key server-side. Configure model IDs, allowed origins and upload switch on the API. Use separate migration credentials outside the runtime.

## Request paths

1. The web app signs in through Supabase. FastAPI validates each bearer token with Supabase Auth's user lookup. Reject invalid tokens and fail closed on service outage. Derive identity from the returned user. Refresh expired sessions through the web client.
2. FastAPI calls the Supabase Data API with the publishable key and the verified user bearer token. The [tracker policy](database-design.md) enforces ownership even for direct requests. The rag schema is private. Chat and history in steps 4 and 5 remain planned.
3. For uploads, check the server switch before parsing. [Private ingestion](document-security.md) uses the verified UUID for a pre-embedding quota check and a separate atomic write. The Data API has no ingestion route. Validate bounded input, extract and embed in memory, then commit the document and all chunks together. Discard source bytes on success or failure. The UI shows pending during this single request.
4. For agent runs, verify all selections through the authenticated Data API, execute the bounded graph without a checkpointer and recheck the application revision and document before returning. The graph receives no session credentials. The endpoint shares the match rate limit.
5. For future chat, read owned context, run [LangGraph](agents.md) and save both messages together. Keep external calls outside transactions. Recheck ownership, selected documents, selected application revisions and thread version at commit. Return a conflict for a stale thread or changed posting. On an uncertain network result reload history before retrying.
6. Delete via owner-scoped database cascades. Prior messages can retain quotations and source metadata and application details. To remove them, delete the conversation as well.

## Operations and privacy

Use a single API process with per-user in-memory throttling for the pilot. Counters reset on restart. Apply request deadlines and bound PDF parser resources. Log request ID, route template, status, duration and token counts only. Disable body logging and prompt tracing. Never log credentials, filenames, prompts, excerpts or answers.

Before upload and first chat, disclose that selected role details, extracted text, questions and relevant history may go to OpenAI and that Supabase stores application records, extracted chunks, vectors and chat history. Proposed application retention is until deletion. Confirm institutional approval, provider retention and backup handling before real student use.

Deploy migrations first, then API with uploads disabled, then web. Verify health, sign-in and the [release gates](requirements.md). If checks fail, disable uploads and restrict access to testers. For suspected disclosure take the affected API offline pending investigation.

## Decisions still needed

Confirm hosting accounts, region, spending ceiling, chat model access, email confirmation redirects and provider timeouts. Test representative PDFs and reduce caps if synchronous requests exceed host limits. Confirm privacy wording and retention before launch.

Implementation references include [Supabase JWT verification](https://supabase.com/docs/guides/auth/jwts) and [PostgreSQL row security in Supabase](https://supabase.com/docs/guides/database/postgres/row-level-security).
