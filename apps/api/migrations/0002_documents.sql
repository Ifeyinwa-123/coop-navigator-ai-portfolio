begin;

create schema if not exists extensions;
create extension if not exists vector with schema extensions;
create schema rag;
revoke all on schema rag from public, anon, authenticated;
grant usage on schema rag, extensions to authenticated;

create table rag.documents (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
    filename text not null check (
        char_length(filename) between 1 and 255
        and filename !~ '[[:cntrl:]/]' and strpos(filename, chr(92)) = 0
        and lower(right(filename, 4)) = '.pdf'
    ),
    chunk_count integer not null check (chunk_count between 1 and 50),
    storage_slot smallint not null check (storage_slot between 1 and 10),
    unique (user_id, storage_slot),
    created_at timestamptz not null default now(),
    unique (user_id, id)
);

create table rag.document_chunks (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
    document_id uuid not null,
    chunk_index integer not null check (chunk_index between 0 and 49),
    page integer not null check (page between 1 and 20),
    content text not null check (
        char_length(content) between 1 and 1800 and content ~ '[^[:space:]]'
    ),
    embedding extensions.vector(1536) not null check (extensions.vector_norm(embedding) > 0),
    created_at timestamptz not null default now(),
    foreign key (user_id, document_id) references rag.documents(user_id, id) on delete cascade,
    unique (document_id, chunk_index)
);

create index documents_owner_created_idx on rag.documents (user_id, created_at desc, id desc);
create index document_chunks_owner_document_idx on rag.document_chunks (user_id, document_id);

alter table rag.documents enable row level security;
alter table rag.documents force row level security;
alter table rag.document_chunks enable row level security;
alter table rag.document_chunks force row level security;

-- Keep rag outside the Data API's exposed schemas. RPCs run as the caller.
revoke all on rag.documents, rag.document_chunks from public, anon, authenticated;
grant select, delete on rag.documents to authenticated;
grant insert (filename, chunk_count) on rag.documents to authenticated;
grant select on rag.document_chunks to authenticated;
grant insert (document_id, chunk_index, page, content, embedding)
    on rag.document_chunks to authenticated;

create policy documents_owner on rag.documents for all to authenticated
    using (user_id = (select auth.uid())
           and (select auth.jwt()) -> 'is_anonymous' = 'false'::jsonb)
    with check (user_id = (select auth.uid())
                and (select auth.jwt()) -> 'is_anonymous' = 'false'::jsonb);

create policy document_chunks_owner on rag.document_chunks for all to authenticated
    using (user_id = (select auth.uid())
           and (select auth.jwt()) -> 'is_anonymous' = 'false'::jsonb)
    with check (user_id = (select auth.uid())
                and (select auth.jwt()) -> 'is_anonymous' = 'false'::jsonb);

-- Serialize allocation per owner. The bounded unique slots enforce the cap even
-- under stale transaction snapshots. Deletion and rollback release a slot.
create function rag.allocate_slot()
returns trigger language plpgsql security invoker set search_path = ''
as $$
begin
    if new.user_id is distinct from auth.uid() or auth.uid() is null
       or (auth.jwt() -> 'is_anonymous') is distinct from 'false'::jsonb then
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

create trigger enforce_document_quota before insert on rag.documents
    for each row execute function rag.allocate_slot();

-- Each parent receives one complete zero-based batch. Every valid batch must
-- include index 0, so the unique index also blocks concurrent append attempts.
create function rag.validate_batch()
returns trigger language plpgsql security invoker set search_path = ''
as $$
begin
    if exists (
        select 1 from inserted_chunks c
        left join rag.documents d on (d.user_id, d.id) = (c.user_id, c.document_id)
        group by c.user_id, c.document_id, d.chunk_count
        having d.chunk_count is null or count(*) <> d.chunk_count
            or min(c.chunk_index) <> 0 or max(c.chunk_index) <> d.chunk_count - 1
            or sum(char_length(c.content)) > 50000
    ) then
        raise exception 'Invalid document batch' using errcode = '23514';
    end if;
    return null;
end;
$$;

create trigger validate_document_batch after insert on rag.document_chunks
    referencing new table as inserted_chunks
    for each statement execute function rag.validate_batch();

revoke all on function rag.allocate_slot(), rag.validate_batch() from public, anon, authenticated;

create function public.get_document(p_id uuid)
returns jsonb language sql stable security invoker set search_path = ''
as $$
    select jsonb_build_object(
        'id', d.id, 'filename', d.filename,
        'chunk_count', d.chunk_count, 'created_at', d.created_at
    )
    from rag.documents d
    where d.user_id = auth.uid() and d.id = p_id
$$;

create function public.list_documents(p_limit integer, p_before timestamptz, p_id uuid)
returns table(id uuid, filename text, chunk_count integer, created_at timestamptz)
language sql stable security invoker set search_path = ''
as $$
    select d.id, d.filename, d.chunk_count, d.created_at
    from rag.documents d
    where d.user_id = auth.uid()
      and ((p_before is null and p_id is null)
           or (d.created_at, d.id) < (p_before, p_id))
    order by d.created_at desc, d.id desc
    limit least(greatest(coalesce(p_limit, 20), 1), 51)
$$;

-- One PostgREST transaction. A chunk failure rolls back the parent.
create function public.ingest_document(p_filename text, p_chunks jsonb)
returns jsonb language plpgsql volatile security invoker set search_path = ''
as $$
declare
    doc_id uuid;
    inserted integer;
begin
    if jsonb_typeof(p_chunks) is distinct from 'array' then
        raise exception 'Expected chunk array' using errcode = '22023';
    end if;
    -- Reject excess input before vector casting. The gateway must also bound
    -- HTTP request size before PostgREST parses JSON.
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
    return public.get_document(doc_id);
end;
$$;

create function public.delete_document(p_id uuid)
returns boolean language sql volatile security invoker set search_path = ''
as $$
    with removed as (
        delete from rag.documents where user_id = auth.uid() and id = p_id
        returning id
    )
    select exists(select 1 from removed)
$$;

create function public.match_document(p_id uuid, p_query extensions.vector)
returns table(chunk_index integer, page integer, content text, similarity float8)
language plpgsql stable security invoker set search_path = ''
as $$
begin
    if p_query is null or extensions.vector_dims(p_query) <> 1536
       or extensions.vector_norm(p_query) <= 0 then
        raise exception 'Expected a nonzero 1536-dimensional query' using errcode = '22023';
    end if;
    return query
    select c.chunk_index, c.page, c.content,
           1.0 - (c.embedding operator(extensions.<=>) p_query) as similarity
    from rag.document_chunks c
    where c.user_id = auth.uid() and c.document_id = p_id
    order by c.embedding operator(extensions.<=>) p_query, c.id
    limit 5;
end;
$$;

revoke all on function
    public.get_document(uuid),
    public.list_documents(integer, timestamptz, uuid),
    public.ingest_document(text, jsonb),
    public.delete_document(uuid),
    public.match_document(uuid, extensions.vector)
from public, anon, authenticated;

grant execute on function
    public.get_document(uuid),
    public.list_documents(integer, timestamptz, uuid),
    public.delete_document(uuid),
    public.match_document(uuid, extensions.vector)
to authenticated;

-- Explicit opt-in after approval, initially on a synthetic-only test project.
-- grant execute on function public.ingest_document(text,jsonb) to authenticated;
commit;
