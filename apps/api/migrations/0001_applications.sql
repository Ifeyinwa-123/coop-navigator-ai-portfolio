begin;

create table public.applications (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
    company text not null,
    position text not null,
    job_description text not null,
    source_url text,
    application_deadline date,
    status text not null default 'saved',
    interview_date timestamptz,
    notes text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),

    constraint applications_company_valid check (
        char_length(company) between 1 and 150
        and company !~ '^[[:space:]]|[[:space:]]$'
    ),
    constraint applications_position_valid check (
        char_length(position) between 1 and 150
        and position !~ '^[[:space:]]|[[:space:]]$'
    ),
    constraint applications_description_valid check (
        char_length(job_description) between 1 and 8000
        and job_description !~ '^[[:space:]]|[[:space:]]$'
    ),
    constraint applications_source_url_valid check (
        char_length(source_url) <= 2048
        and source_url ~* '^https://[^[:space:]/?#:@]+(:[0-9]{1,5})?([/?#][^[:space:]]*)?$'
    ),
    constraint applications_status_valid check (
        status in ('saved', 'applied', 'interviewing', 'offered', 'rejected', 'withdrawn', 'accepted')
    ),
    constraint applications_notes_valid check (char_length(notes) <= 4000),
    constraint applications_deadline_finite check (isfinite(application_deadline)),
    constraint applications_interview_finite check (isfinite(interview_date))
);

create index applications_user_created_id_idx
    on public.applications (user_id, created_at desc, id desc);

create function public.applications_touch_updated_at()
returns trigger language plpgsql security invoker set search_path = ''
as $$
begin
    new.updated_at := pg_catalog.clock_timestamp();
    return new;
end;
$$;

revoke all on function public.applications_touch_updated_at() from public, anon, authenticated;

create trigger applications_before_update before update on public.applications
    for each row execute function public.applications_touch_updated_at();

alter table public.applications enable row level security;
alter table public.applications force row level security;

-- Remove default grants. Clients cannot set owner, identifier or timestamps.
revoke all on table public.applications from public, anon, authenticated;
grant select, delete on table public.applications to authenticated;
grant insert (
    company, position, job_description, source_url,
    application_deadline, status, interview_date, notes
), update (
    company, position, job_description, source_url,
    application_deadline, status, interview_date, notes
) on table public.applications to authenticated;

-- Require an explicit JSON boolean false. Missing claims must never grant access.
create policy applications_require_nonanonymous_session
    on public.applications as restrictive for all to authenticated
    using ((select auth.jwt()) -> 'is_anonymous' = 'false'::jsonb)
    with check ((select auth.jwt()) -> 'is_anonymous' = 'false'::jsonb);

create policy applications_select_own on public.applications for select to authenticated
    using (user_id = (select auth.uid()));

create policy applications_insert_own on public.applications for insert to authenticated
    with check (user_id = (select auth.uid()));

create policy applications_update_own on public.applications for update to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

create policy applications_delete_own on public.applications for delete to authenticated
    using (user_id = (select auth.uid()));

commit;
