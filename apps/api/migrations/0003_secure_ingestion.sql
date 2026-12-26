-- Apply once after 0002. No login or password is enabled by this migration.
begin;

create role coop_ingestor nologin noinherit nocreatedb nocreaterole
    noreplication connection limit 8;

-- Remove the exposed route, including any old pilot grant. Table-level
-- revocation alone would leave the original column privileges intact.
revoke all on function public.ingest_document(text,jsonb) from public, anon, authenticated;
drop function public.ingest_document(text,jsonb);
revoke insert (filename, chunk_count) on rag.documents from public, anon, authenticated;
revoke insert (document_id, chunk_index, page, content, embedding)
    on rag.document_chunks from public, anon, authenticated;

grant usage on schema rag, extensions to coop_ingestor;
grant select (id, user_id, filename, chunk_count, created_at, storage_slot),
      insert (filename, chunk_count) on rag.documents to coop_ingestor;
grant insert (document_id, chunk_index, page, content, embedding)
    on rag.document_chunks to coop_ingestor;

-- Only FastAPI connects as this role. A transaction-local setting is empty
-- after COMMIT or ROLLBACK. Browser roles never consult this setting.
create function rag.ingestion_owner()
returns uuid language sql stable security invoker set search_path = ''
as $$
    select nullif(current_setting('rag.verified_owner', true), '')::uuid
$$;
revoke all on function rag.ingestion_owner() from public, anon, authenticated;
grant execute on function rag.ingestion_owner() to coop_ingestor;

alter table rag.documents alter column user_id set default rag.ingestion_owner();
alter table rag.document_chunks alter column user_id set default rag.ingestion_owner();

-- The original owner policies still guard all Data API reads and deletes.
create policy ingestion_metadata on rag.documents for select to coop_ingestor
    using (user_id = (select rag.ingestion_owner()));
create policy ingestion_document on rag.documents for insert to coop_ingestor
    with check (user_id = (select rag.ingestion_owner()));
create policy ingestion_chunks on rag.document_chunks for insert to coop_ingestor
    with check (user_id = (select rag.ingestion_owner()));

-- Retain the 0002 lock, slot allocation and unique constraint. No JWT
-- impersonation is needed for a direct database connection.
create or replace function rag.allocate_slot()
returns trigger language plpgsql security invoker set search_path = ''
as $$
begin
    if new.user_id is null or new.user_id is distinct from rag.ingestion_owner() then
        raise exception 'Session required' using errcode = '42501';
    end if;
    perform pg_advisory_xact_lock(72931, hashtext(new.user_id::text));
    select min(slot) into new.storage_slot
    from generate_series(1, 10) as slots(slot)
    where not exists (
        select 1 from rag.documents d
        where d.user_id = new.user_id and d.storage_slot = slot
    );
    if new.storage_slot is null then
        raise exception 'document_quota_exceeded' using errcode = 'PT409';
    end if;
    return new;
end;
$$;

create function rag.ingest_document(p_filename text, p_chunks jsonb)
returns jsonb language plpgsql volatile security invoker set search_path = ''
as $$
declare
    doc_id uuid;
    inserted integer;
begin
    if jsonb_typeof(p_chunks) is distinct from 'array' then
        raise exception 'Expected chunk array' using errcode = '22023';
    end if;
    if rag.ingestion_owner() is null then
        raise exception 'Verified owner required' using errcode = '42501';
    end if;
    if jsonb_array_length(p_chunks) not between 1 and 50
       or pg_column_size(p_chunks) > 4194304 then
        raise exception 'Invalid document payload size' using errcode = '22023';
    end if;
    if exists (
        select 1 from jsonb_array_elements(p_chunks) as c(item)
        where jsonb_typeof(item->'content') is distinct from 'string'
           or char_length(item->>'content') not between 1 and 1800
           or jsonb_typeof(item->'embedding') is distinct from 'array'
           or jsonb_array_length(item->'embedding') <> 1536
           or jsonb_typeof(item->'page') is distinct from 'number'
    ) or (select sum(char_length(item->>'content'))
          from jsonb_array_elements(p_chunks) as c(item)) > 50000 then
        raise exception 'Invalid document chunks' using errcode = '22023';
    end if;
    insert into rag.documents (filename, chunk_count)
    values (p_filename, jsonb_array_length(p_chunks))
    returning id into doc_id;

    insert into rag.document_chunks (document_id, chunk_index, page, content, embedding)
    select doc_id, (n - 1)::integer, (item->>'page')::integer,
           item->>'content', (item->'embedding')::text::extensions.vector(1536)
    from jsonb_array_elements(p_chunks) with ordinality as c(item, n)
    where jsonb_typeof(item->'content') = 'string'
      and jsonb_typeof(item->'embedding') = 'array';

    get diagnostics inserted = row_count;
    if inserted <> jsonb_array_length(p_chunks) then
        raise exception 'Invalid chunks' using errcode = '22023';
    end if;
    return (select jsonb_build_object('id', d.id, 'filename', d.filename,
                        'chunk_count', d.chunk_count, 'created_at', d.created_at)
            from rag.documents d where d.id = doc_id);
end;
$$;

revoke all on function rag.ingest_document(text,jsonb) from public, anon, authenticated;
grant execute on function rag.ingest_document(text,jsonb) to coop_ingestor;

-- Fail the migration on unexpected inherited ingestion privileges.
do $$
declare
    browser_role text;
begin
    foreach browser_role in array array['anon', 'authenticated'] loop
        if pg_has_role(browser_role, 'coop_ingestor', 'MEMBER')
           or has_function_privilege(browser_role, 'rag.ingest_document(text,jsonb)', 'EXECUTE')
           or has_any_column_privilege(browser_role, 'rag.documents', 'INSERT')
           or has_any_column_privilege(browser_role, 'rag.document_chunks', 'INSERT') then
            raise exception 'Unsafe ingestion privileges';
        end if;
    end loop;
end;
$$;
notify pgrst, 'reload schema';
commit;
