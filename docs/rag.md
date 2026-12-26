# Résumé retrieval and job matching

This milestone compares one selected PDF with one saved application. The dashboard displays the result in memory. The separate [agent endpoint](agents.md) shares retrieval and citation checks. No graph, chat history, job submission or automated résumé rewrite runs in this path.

## Request flow

1. FastAPI verifies the Supabase bearer token. The user-scoped Data API client forwards that token for reads, matching and deletion. Only ingestion uses a separate PostgreSQL login. The OpenAI client uses a separate backend key and receives no authentication data from Supabase.
2. A server switch gates uploads before multipart parsing. The API caps multipart overhead at 64 KiB beyond the file limit. A separate Python process has 12 seconds to extract selectable text. Encrypted, malformed and textless PDFs fail. Blank pages are skipped. Mixed PDFs retain only their text layer.
3. Normalize whitespace within each page and split near word boundaries at up to 1,800 characters with 270 characters of overlap. These are character approximations to the planned token windows. Page numbering starts at one. Global chunk numbering starts at zero.
4. Check capacity through a short private transaction before any paid operation. Send batches of at most 32 chunks to text-embedding-3-small. Validate response indices, nonzero finite vectors and 1,536 dimensions. Only then call rag.ingest_document through the dedicated backend role once. Its transaction rolls back on any missing or invalid chunk. A lost HTTP response can still mean a complete commit. Refresh before retrying.
5. For a match, resolve both owned IDs before any model calls. Embed the saved job description in segments of at most 1,800 characters and average their vectors. Retrieve up to five chunks using exact cosine distance for that document. Exclude similarities below 0.20, a provisional threshold requiring evaluation with real embeddings.
6. GPT-6 Luna receives the posting and selected text as untrusted JSON with numeric references. No tools are available. Validate structured output, exact posting phrases, hit references and exact quotations. The server supplies source labels and creates recommendations. Weak or unsupported findings remain unverified. Invalid references fail the request. Recheck the document and application revision before returning.
7. Dashboard selection changes and local edits clear old results. Deleting a document cascades to its chunks. Only the extracted chunks, embeddings and metadata persist in Supabase. The API retains no original PDF or report.

Set `OPENAI_GENERATION_MODEL=gpt-6-luna` in `apps/api/.env`. For the API key and model, the local launcher isolates file settings. Deployment can use process settings alone. A direct server process with conflicting nonempty values rejects provider requests before transport. Missing or blank values select [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna). Overrides must support Chat Completions, strict JSON Schema, `reasoning_effort=none`, `store=false` and `max_completion_tokens=2200`. Generation changes do not require re-embedding documents.

## Evidence decisions

A verified match needs an exact quote from its referenced hit. The validator checks all material terms within that quote, inspects its sentence for negative or uncertain language and requires explicit wording for levels, durations and credentials. Partial compound matches and doubtful evidence move to `unverified`. An invalid citation still fails the response. Separate passages are never combined to prove one claim.

These are conservative English lexical checks. They can miss synonyms, reject valid qualifications, misunderstand negation or connect unrelated facts within a sentence. They cannot detect every implied claim or confirm an external credential. Students must check source passages before using recommendations.

## Offline verification

Follow the [local checks](../README.md#local-checks). The backend suite synthesizes PDFs in memory and intercepts Auth, Data API and OpenAI requests. The PostgreSQL suite uses PGlite with pgvector, executes all three migrations and simulates JWT claims locally. No hosted services or model credits are needed.

To create a synthetic fixture in PowerShell from apps/api, run the following command in a test workspace. It writes a new file in the temporary directory and refuses to overwrite one.

```powershell
.\.venv\Scripts\python.exe -c "import runpy,tempfile,pathlib; h=runpy.run_path('tests/test_documents.py'); p=pathlib.Path(tempfile.gettempdir())/'navigator-fixture.pdf'; p.open('xb').write(h['pdf']('',h['QUOTE'])); print(p)"
```

## Controlled integration check

Follow the [backend-only provisioning instructions](document-security.md#hosted-checklist) first. Never grant ingestion to browser roles. Each user can store up to 10 documents. Each document is limited to 50 chunks and 50,000 characters including overlap.

1. Obtain separate approval for database changes and paid model calls. Keep real files disabled pending the isolation gate.
2. Verify migration 0003 and configure the dedicated login and certificate. Confirm private schema exclusion and denial of the old RPC.
3. Before enabling uploads, confirm tracker access and HTTP 403 on authenticated POST /api/v1/documents. Do not expose rag or grant execution to authenticated to troubleshoot errors.
4. Only after cost approval, set OPENAI_API_KEY in apps/api/.env or the backend process environment and set UPLOADS_ENABLED=true for the restricted test API. Never add the key to Next.js. Use a separately isolated, explicitly authorized test harness. The normal local launcher always disables uploads. Uploading calls embeddings. Matching calls embeddings and chat. Disabling uploads alone does not turn off analysis of existing documents.
5. Follow the [two-account procedure](../README.md#two-account-integration-procedure). In account A save a fictional QA Intern posting with “Python required. SQL preferred.” Upload the synthetic fixture. Verify progress, successful listing after refresh and selection. Run **Career Review**. Compare any Python evidence with “Built a Python test suite” on page 2. SQL should remain unverified. Verify no inferred durations or invented accomplishments.
6. In account B confirm A's résumé is absent. Replay B's own authenticated requests with A's document ID for deletion and for matching B's posting. Also test A's posting ID with B's document. Expect 404 in each case. Verify direct RPC calls under B cannot retrieve A's metadata or chunks. Confirm anonymous and missing-claim access is denied. Avoid logging request headers or document text.
7. Try a corrupt file, an encrypted PDF and a scanned-only PDF. Confirm no new list entries. Allow a minute after three upload attempts. Delete A's résumé. Confirm it is absent after refresh and cannot be matched. Check the stored chunk count is zero for that ID with approved database access.
8. Close the test gate with UPLOADS_ENABLED=false and remove the test provider key. Follow the [shutdown instructions](document-security.md#hosted-checklist) for login rotation or suspension.

## Limits before release

- Exact quote checks establish provenance. Term overlap does not establish entailment, especially for negation, proficiency or compound requirements. Review the cited text. Retrieval can miss relevant evidence. Unverified means the selected evidence was insufficient.
- The PDF child has a wall-clock limit but no OS-level memory sandbox. Rate limits are per process. Keep the project restricted to testers.
- See the [prior synthetic browser run](requirements.md#synthetic-browser-verification). Repeat verification before releasing these changes. Real-world retrieval quality remains unevaluated. No automatic background retries or OCR are included.
