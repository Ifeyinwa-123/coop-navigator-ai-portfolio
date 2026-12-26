# PostgreSQL and pgvector

The tracker uses public.applications in the Supabase Data API. See [the migration](../apps/api/migrations/0001_applications.sql). [Migration 0002](../apps/api/migrations/0002_documents.sql) creates rag.documents and rag.document_chunks with extensions.vector(1536). Conversations and messages remain planned.

Keep rag unexposed. The public invoker functions list_documents, get_document, delete_document and match_document use the caller's verified JWT. Both tables force RLS. Composite ownership keys prevent cross-user links. [Migration 0003](../apps/api/migrations/0003_secure_ingestion.sql) removes the public ingestion function and client insert privileges. The [backend-only path](document-security.md) uses a transaction-local verified UUID with a separate login and policies. No user ID is accepted in the upload form.

See [document storage invariants](document-security.md#storage-invariants) for the slot quota, batch limits and query validation.

## Ownership

Every application table has `id uuid` primary key, `user_id uuid` referencing `auth.users(id)` on delete cascade and `created_at timestamptz` defaulting to database time. Fields are required except where marked nullable.

| Table | Additional columns | Constraints |
| --- | --- | --- |
| applications | company text, position text, job_description text, source_url text nullable, application_deadline date nullable, status text default saved, interview_date timestamptz nullable, notes text nullable, updated_at timestamptz default database time | Enforce [field limits and status values](api-contract.md#applications) with checks. Set updated_at on every update via trigger. |
| documents | filename text, chunk_count integer, storage_slot smallint | Unique (user_id, id) and (user_id, storage_slot), slots 1–10, chunk count 1–50 |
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

FastAPI validates the bearer token using Supabase Auth and forwards that token with the publishable key to PostgREST. PostgreSQL derives user_id from auth.uid(). The authenticated role can select and delete its own rows and insert or update only the eight editable columns. Owner policies enforce both current and proposed ownership. Anonymous sign-ins are excluded by an additional restrictive policy. The anon role receives no table privileges. No service-role key or custom identity setting is used.

## Direct policy checks

After approval and migration, use only the two test accounts and synthetic entries from the [integration procedure](../README.md#two-account-integration-procedure). In the Supabase SQL Editor run the following transaction with B’s test user UUID and A’s application UUID substituted. Ensure the first query returns only B’s rows and both mutations return no rows. Repeat with the accounts swapped. Roll back any open transaction on error.

```sql
begin;
set local role authenticated;
select set_config('request.jwt.claims',
  '{"sub":"B_TEST_USER_UUID","role":"authenticated","is_anonymous":false}', true);
select id from public.applications;
update public.applications set notes = 'synthetic' where id = 'A_APPLICATION_UUID' returning id;
delete from public.applications where id = 'A_APPLICATION_UUID' returning id;
rollback;
```

Repeat in a separate transaction with role anon and no claims. Expect SELECT permission denied. Roll back after the expected error. These checks exercise SQL policies independently of the API. They do not verify gateway JWT validation.

## Consistency and search

- Insert document and chunks in one transaction after embeddings succeed. Check actual count matches chunk_count. Only committed documents are visible.
- Use OpenAI text-embedding-3-small at 1,536 dimensions for both queries and chunks. Restrict to the verified owner and selected documents. Rank by exact cosine distance `<=>`, ascending, then chunk ID. Return at most five qualifying rows. Tune the cutoff on fixtures. Re-embed the entire corpus before switching embedding spaces. Defer ANN indexes.
- Read conversation version with history. At commit lock the owned thread, compare the version, recheck and lock selected documents then applications in stable ID order and reject missing sources. Compare application updated_at with the pre-generation snapshot and abort with 409 stale_application on change. For version v insert user and assistant at 2v+1 and 2v+2. Advance version once and save phase in the same transaction. Roll back on any failure.
- Validate [isolation](requirements.md#isolation-gate) against actual runtime permissions, including connection reuse after commit and rollback.
