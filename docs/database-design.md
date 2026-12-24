# PostgreSQL and pgvector

Use Supabase PostgreSQL with the vector extension and a private application schema excluded from the Data API. Put future migrations in `apps/api/migrations`. Use a restricted login through a server-side PostgreSQL driver. No Storage bucket is needed because original PDFs are discarded.

## Ownership

Every application table has `id uuid` primary key, `user_id uuid` referencing `auth.users(id)` on delete cascade and `created_at timestamptz` defaulting to database time. Fields are required except where marked nullable.

| Table | Additional columns | Constraints |
| --- | --- | --- |
| applications | company text, position text, job_description text, source_url text nullable, application_deadline date nullable, status text default saved, interview_date timestamptz nullable, notes text nullable, updated_at timestamptz default database time | Enforce [field limits and status values](api-contract.md#applications) with checks. Set updated_at on every update via trigger. |
| documents | filename text, chunk_count integer | Unique (user_id, id), positive count |
| document_chunks | document_id uuid, chunk_index integer, page integer, content text, embedding vector(1536) | Unique (document_id, chunk_index), index ≥ 0, page ≥ 1 |
| conversations | title text, version bigint default 0, interview_phase text default idle | Unique (user_id, id), version ≥ 0, phase idle or awaiting_answer |
| messages | conversation_id uuid, ordinal bigint, role text, content text, agent text nullable, citations jsonb default empty array | Unique (conversation_id, ordinal), positive ordinal, citations must be an array |

- One user owns many applications. Only user_id links the tracker to its owner. Application selection is per turn. Deleting an application removes it from future selections but leaves existing conversation text intact.
- Index applications on (user_id, created_at descending, id descending) for listing. Rank small selected sets in memory.
- One document owns many chunks via (user_id, document_id) referencing documents(user_id, id) on delete cascade.
- One conversation owns many messages via (user_id, conversation_id) referencing conversations(user_id, id) on delete cascade.
- User messages require null agent and empty citations. Assistant messages require coordinator, career, interview or application. Full reviews use coordinator. Store validated [citation metadata](api-contract.md#wire-types) as snapshots without excerpts or foreign keys so history survives source deletion.
- Index both parents on (user_id, created_at descending, id descending), chunks on (user_id, document_id) and messages on (user_id, conversation_id, ordinal).

## Access policy

Use a runtime login that cannot own tables, bypass RLS, assume privileged roles or modify policies. Revoke schema and table access from PUBLIC, anon and authenticated. Grant the runtime only schema usage, select/insert on all five tables, deletes on documents, conversations and applications, and updates to conversation version and phase and the eight editable application fields. Enable and force row-level security on all five tables.

For each explicit transaction, set `app.user_id` transaction-locally via parameterized `set_config` with the verified UUID. Apply both USING and WITH CHECK policies comparing user_id to `nullif(current_setting('app.user_id', true), '')::uuid`. Missing or cleared context matches no rows. Also filter by owner in application queries. Never use session-wide settings on pooled connections. Only the trusted API can establish this context. No client or model can submit SQL.

## Consistency and search

- Insert document and chunks in one transaction after embeddings succeed. Check actual count matches chunk_count. Only committed documents are visible.
- Use OpenAI text-embedding-3-small at 1,536 dimensions for both queries and chunks. Restrict to the verified owner and selected documents. Rank by exact cosine distance `<=>`, ascending, then chunk ID. Return at most five qualifying rows. Tune the cutoff on fixtures. Re-embed the entire corpus before switching embedding spaces. Defer ANN indexes.
- Read conversation version with history. At commit lock the owned thread, compare the version, recheck and lock selected documents then applications in stable ID order and reject missing sources. Compare application updated_at with the pre-generation snapshot and abort with 409 stale_application on change. For version v insert user and assistant at 2v+1 and 2v+2. Advance version once and save phase in the same transaction. Roll back on any failure.
- Validate [isolation](requirements.md#isolation-gate) against actual runtime permissions, including connection reuse after commit and rollback.
