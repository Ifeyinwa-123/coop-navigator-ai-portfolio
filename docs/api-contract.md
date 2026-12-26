# FastAPI contract

Health, me, applications, documents, job matching and agent workflows are implemented. Conversations remain planned. All paths below use `/api/v1`. Only health is public. Send `Authorization: Bearer <Supabase access token>`. Sign-up, login, refresh and logout use Supabase Auth directly. Use JSON except multipart upload and empty 204 responses. Reject unknown request fields including owner IDs. IDs are UUID strings, timestamps are UTC ISO 8601 and field names use snake_case.

| Method and path | Input | Success |
| --- | --- | --- |
| GET /health | None | 200 `{"status":"ok"}` for process liveness |
| GET /me | None | 200 verified user with id and email |
| POST /applications | Application input | 201 Application |
| GET /applications | List parameters | 200 Page of Application |
| GET /applications/{id} | None | 200 Application |
| PATCH /applications/{id} | Partial application input | 200 updated Application |
| DELETE /applications/{id} | None | 204 |
| POST /agents/run | AgentRequest | 200 AgentResult |
| POST /applications/{id}/match | JSON object with one document_id UUID | 200 JobMatch |
| POST /documents | Multipart field `file` | 201 Document after indexing |
| GET /documents | List parameters | 200 Page of Document |
| DELETE /documents/{id} | None | 204 |
| POST /conversations | Optional `title` in JSON object, default “New conversation” | 201 Conversation |
| GET /conversations | List parameters | 200 Page of Conversation |
| GET /conversations/{id}/messages | List parameters | 200 Page of Message |
| POST /conversations/{id}/messages | Turn | 201 `{user_message: Message, assistant_message: Message}` |
| DELETE /conversations/{id} | None | 204 |

## Applications

All five operations require a verified session. FastAPI sets the owner and filters lists and mutations by that owner. Missing and foreign IDs both return 404. Never accept user_id, id or timestamps in a write.

| Input field | Rule |
| --- | --- |
| company, position | Required trimmed strings, 1–150 characters each |
| job_description | Required trimmed posting text, 1–8000 characters |
| source_url | Nullable absolute HTTPS URL up to 2048 characters, display only |
| application_deadline | Nullable inclusive YYYY-MM-DD date, interpreted in America/New_York for the pilot |
| status | saved (default), applied, interviewing, offered, rejected, withdrawn or accepted |
| interview_date | Nullable ISO 8601 timestamp with offset, returned in UTC |
| notes | Nullable private text up to 4000 characters |

POST defaults omitted nullable fields to null. PATCH requires at least one supplied field. Omitted fields stay unchanged and null clears only nullable fields. Validate the resulting record. Return all fields plus `id, created_at, updated_at`. Tracker operations never invoke the graph.

## Job matching

The match path takes a saved application ID and accepts only one document_id. Both resources must belong to the authenticated caller. Return 404 for either missing or inaccessible ID. A changed posting returns 409. Results are transient. JobMatch contains matches (an array of qualification strings paired with a citation object), unverified (posting phrases) and recommendations (strings). Each entry in matches has the following shape.

```json
{
  "qualification": "Python",
  "citation": {
    "document_id": "1f8d131c-e650-4ed4-bd26-475ce42626b7",
    "filename": "fixture.pdf",
    "page": 2,
    "chunk_index": 0,
    "quote": "Built a Python test suite"
  }
}
```

Upload accepts exactly one file and rejects extra fields, including owner IDs. A full quota returns 409 before embedding when visible at preflight. A race can still cause a 409 at the final database insert. Private database configuration or connection failures return 503. Upload and match allow three and ten attempts per user per minute respectively, with 60 and 30 second processing deadlines. See [retrieval and validation](rag.md).

## Agent workflows

Send an authenticated POST to `/api/v1/agents/run` with a confirmed nonanonymous session.

```json
{
  "mode": "review",
  "application_id": "d88c1809-01f8-4199-9816-465d19dd56f8",
  "document_id": "1f8d131c-e650-4ed4-bd26-475ce42626b7"
}
```

All modes require one application UUID. Career and review require one document UUID. Omit the document for interview and application. Unknown fields, invalid modes and invalid selections return 422. Missing or inaccessible records return 404 before any provider call.

| mode | Returned sections | Maximum normal provider attempts |
| --- | --- | --- |
| career | career | 2 |
| interview | interview | 1 |
| application | application | 0 |
| review | career, interview, application | 3 |

The JSON object contains all three section keys, with null for unselected sections. Career uses the existing JobMatch schema. Interview contains technical and behavioural question strings and an objectives array. Application contains ordered steps and nullable deadline and interview_date fields. The trace array contains only agent, status (ok or insufficient_evidence) and integer duration_ms. Treat all strings as untrusted plain text. The dashboard clears previous output on a new run, application change, résumé selection change or sign-out. Only the review mode supplies Career findings to Interview for gap-specific questions.

A weak retrieval can produce a successful review with no verified matches. See [execution rules](agents.md). A stale application returns 409. The endpoint shares the match limit of ten requests per user per minute, a 30-second deadline and the error envelope below. Provider or validation failures return 503 without partial sections. No history or tracker writes occur.

## Wire types

- Document has `id, filename, created_at, chunk_count`. All listed documents are ready. Sanitize filename to a basename of at most 255 characters.
- Conversation has `id, title, created_at`. Title is 1–100 trimmed characters.
- Page has `items` and `next_cursor` (opaque string or null). Accept optional `cursor` and `limit` (default 20, range 1–50). Parents sort newest first by creation time then ID. Messages sort by ascending ordinal. Scope every page to the caller and requested resource.
- Turn requires trimmed `content` of 1–8000 characters. Optional `mode` is auto (default), career, interview, application or review. Optional `document_ids` defaults to an empty array and accepts up to three distinct owned IDs. Optional `application_ids` defaults to an empty array. Accept up to ten distinct owned IDs for application ranking, at most one for career or interview. With multiple IDs auto routes to application. Explicit review requires exactly one application and one document. Invalid counts return 422. Selection applies only to this turn. Reject the whole request if any ID is unavailable.
- Message has `id, role, content, agent, created_at, citations`. Role is user or assistant. Agent is null for user, otherwise coordinator, career, interview or application. Full reviews use coordinator attribution and one answer with Career, Interview and Application headings. Citations are an ordered array, empty for user messages. Inline [1] refers to the first entry. Each entry has `document_id, filename, page, chunk_index` with one-based page and zero-based chunk index. No raw vectors or hidden graph state.

Example turn body

```json
{
  "content": "Review this internship and recommend my next action.",
  "mode": "review",
  "application_ids": ["d88c1809-01f8-4199-9816-465d19dd56f8"],
  "document_ids": ["1f8d131c-e650-4ed4-bd26-475ce42626b7"]
}
```

## Limits and failures

One text PDF per request, maximum 5 MiB, 20 pages and 40,000 extracted characters. Validate format and parsing. Reject encrypted, scanned-only and empty files. Limit each user to 3 uploads and 10 chat sends per minute. Set total deadlines of 60 seconds for ingestion and 30 seconds for chat.

Every API failure uses the same envelope. Show the safe message and retain the request ID for support.

```json
{"error":{"code":"unreadable_pdf","message":"Upload a PDF with selectable text.","request_id":"req_123"}}
```

| HTTP | Codes |
| --- | --- |
| 401 | invalid_session |
| 403 | uploads_disabled |
| 404 | not_found for missing or inaccessible resources |
| 409 | document_quota_exceeded (delete one of 10 stored documents), stale_conversation or stale_application (reload before resending) |
| 413 | document_too_large for any document cap |
| 415 | unsupported_format |
| 422 | invalid_input or unreadable_pdf |
| 429 | rate_limited with Retry-After in seconds |
| 503 | provider_configuration_conflict (resolve conflicting backend settings), provider_unavailable, invalid_model_output or service_unavailable |
| 504 | deadline_exceeded |
| 500 | internal_error without stack traces |

No partial uploads or half-turns. POST requests have no automatic retry guarantee. Refresh lists or history after a lost response.
