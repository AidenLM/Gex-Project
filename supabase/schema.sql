-- GEX database schema for Supabase (PostgreSQL)
-- Source: SRS ERD + SDD class diagram (Figure 1) and component diagram (Figure 9).
-- Run once in the Supabase SQL Editor on an empty project.
--
-- Access model
--   * Login and passwords live in Supabase Auth (auth.users). User is abstract in the class
--     diagram, so every user has exactly one profile row: applicant OR company_representative.
--   * The role is decided ONLY by which profile table holds the user. It is copied once from the
--     sign-up form by a trigger; user_metadata is never used for authorization afterwards.
--   * Writes that need checks outside the database (GitHub validation, evaluation results) are
--     done by the controllers / evaluation server with the service role key, never by the browser.

begin;

-- =====================================================================
-- Private schema for helper functions (not exposed through the Data API)
-- =====================================================================
create schema if not exists private;

-- =====================================================================
-- Tables
-- =====================================================================

create table public.company (
  company_id   bigint generated always as identity primary key,
  name         text not null check (length(trim(name)) > 0),
  phone_number text,
  created_at   timestamptz not null default now()
);

-- CompanyRepresentative (subclass of User). id = auth.users.id
create table public.company_representative (
  rep_id     uuid primary key references auth.users (id) on delete cascade,
  company_id bigint not null references public.company (company_id) on delete restrict,
  full_name  text not null check (length(trim(full_name)) > 0),
  created_at timestamptz not null default now()
);

-- Applicant (subclass of User). id = auth.users.id
create table public.applicant (
  applicant_id    uuid primary key references auth.users (id) on delete cascade,
  full_name       text not null check (length(trim(full_name)) > 0),
  github_username text not null check (github_username ~ '^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$'),
  cv_path         text,            -- path of the CV file in Storage (optional)
  education_info  text,
  created_at      timestamptz not null default now()
);

-- A user is either an applicant or a representative, never both
create function private.applicant_is_not_representative() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if exists (select 1 from public.company_representative where rep_id = new.applicant_id) then
    raise exception 'user is already a company representative';
  end if;
  return new;
end;
$$;

create function private.representative_is_not_applicant() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if exists (select 1 from public.applicant where applicant_id = new.rep_id) then
    raise exception 'user is already an applicant';
  end if;
  return new;
end;
$$;

create trigger applicant_single_role before insert on public.applicant
  for each row execute function private.applicant_is_not_representative();
create trigger representative_single_role before insert on public.company_representative
  for each row execute function private.representative_is_not_applicant();

create table public.job_position (
  position_id         bigint generated always as identity primary key,
  rep_id              uuid not null references public.company_representative (rep_id) on delete restrict,
  title               text not null check (length(trim(title)) > 0),
  -- GEX only supports the technology the model was trained on (SRS 1.4.4)
  required_technology text not null default 'java_spring'
                      check (required_technology in ('java_spring')),
  description         text not null default '',
  is_published        boolean not null default true,
  created_at          timestamptz not null default now()
);

create table public.application (
  application_id   bigint generated always as identity primary key,
  position_id      bigint not null references public.job_position (position_id) on delete restrict,
  applicant_id     uuid not null references public.applicant (applicant_id) on delete cascade,
  repository_urls  text[] not null check (cardinality(repository_urls) >= 1),
  cover_letter     text,
  status           text not null default 'waiting'
                   check (status in ('waiting', 'queued', 'evaluated', 'failed')),
  status_message   text,             -- e.g. "repository not public" when status = failed
  submitted_at     timestamptz not null default now(),
  -- An applicant can apply to a position only once (SRS 2.5)
  constraint application_once_per_position unique (applicant_id, position_id)
);

-- Evaluation is part of exactly one Application (composition, 0..1)
create table public.evaluation (
  evaluation_id    bigint generated always as identity primary key,
  application_id   bigint not null unique references public.application (application_id) on delete cascade,
  experienced      boolean not null,                               -- predict() result
  confidence_score numeric(4, 3) not null check (confidence_score between 0 and 1),
  low_data_warning boolean not null default false,                 -- too few commits
  evaluated_at     timestamptz not null default now()
);

-- =====================================================================
-- Indexes on foreign keys and on columns used in RLS policies
-- =====================================================================
create index company_representative_company_id_idx on public.company_representative (company_id);
create index job_position_rep_id_idx on public.job_position (rep_id);
create index application_position_id_idx on public.application (position_id);
-- application (applicant_id, position_id) is already covered by the unique constraint

-- =====================================================================
-- Sign-up: create the profile row from the registration form
-- The web app passes the form fields in options.data of supabase.auth.signUp():
--   applicant:       { role: 'applicant', full_name, github_username }
--   representative:  { role: 'representative', full_name, company_name, phone_number }
-- =====================================================================
create function private.handle_new_user() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  meta        jsonb := coalesce(new.raw_user_meta_data, '{}'::jsonb);
  new_company bigint;
begin
  if meta ->> 'role' = 'applicant' then
    insert into public.applicant (applicant_id, full_name, github_username)
    values (new.id, meta ->> 'full_name', meta ->> 'github_username');
  elsif meta ->> 'role' = 'representative' then
    insert into public.company (name, phone_number)
    values (meta ->> 'company_name', meta ->> 'phone_number')
    returning company_id into new_company;
    insert into public.company_representative (rep_id, company_id, full_name)
    values (new.id, new_company, meta ->> 'full_name');
  else
    raise exception 'role must be applicant or representative';
  end if;
  return new;
end;
$$;

revoke execute on function private.handle_new_user() from public, anon, authenticated;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function private.handle_new_user();

-- =====================================================================
-- Row Level Security
-- =====================================================================
alter table public.company                enable row level security;
alter table public.company_representative enable row level security;
alter table public.applicant              enable row level security;
alter table public.job_position           enable row level security;
alter table public.application            enable row level security;
alter table public.evaluation             enable row level security;

-- company: names are shown next to job positions
create policy "company: signed-in users can read"
  on public.company for select
  to authenticated
  using (true);

create policy "company: representatives update their own company"
  on public.company for update
  to authenticated
  using (exists (select 1 from public.company_representative r
                 where r.company_id = company.company_id and r.rep_id = (select auth.uid())))
  with check (exists (select 1 from public.company_representative r
                      where r.company_id = company.company_id and r.rep_id = (select auth.uid())));

-- company_representative: only the representative themself
create policy "representative: read own profile"
  on public.company_representative for select
  to authenticated
  using (rep_id = (select auth.uid()));

create policy "representative: update own profile"
  on public.company_representative for update
  to authenticated
  using (rep_id = (select auth.uid()))
  with check (rep_id = (select auth.uid()));

-- applicant: the applicant, and representatives of positions they applied to
-- (one SELECT policy with OR: Supabase lint 0006, multiple permissive policies)
create policy "applicant: read own or as representative"
  on public.applicant for select
  to authenticated
  using (
    applicant_id = (select auth.uid())
    or exists (select 1
               from public.application a
               join public.job_position p on p.position_id = a.position_id
               where a.applicant_id = applicant.applicant_id
                 and p.rep_id = (select auth.uid()))
  );

create policy "applicant: update own profile"
  on public.applicant for update
  to authenticated
  using (applicant_id = (select auth.uid()))
  with check (applicant_id = (select auth.uid()));

-- job_position: published positions are public to signed-in users; owners manage their own
create policy "job_position: read published or own"
  on public.job_position for select
  to authenticated
  using (is_published or rep_id = (select auth.uid()));

create policy "job_position: representatives create their own"
  on public.job_position for insert
  to authenticated
  with check (rep_id = (select auth.uid())
              and exists (select 1 from public.company_representative r where r.rep_id = (select auth.uid())));

create policy "job_position: representatives update their own"
  on public.job_position for update
  to authenticated
  using (rep_id = (select auth.uid()))
  with check (rep_id = (select auth.uid()));

-- application: the applicant sees their own; the representative sees applications to their positions.
-- INSERT/UPDATE are not granted to users: ApplicationController validates GitHub first and then
-- inserts with the service role ("never trust the client").
create policy "application: read own or as representative"
  on public.application for select
  to authenticated
  using (
    applicant_id = (select auth.uid())
    or exists (select 1 from public.job_position p
               where p.position_id = application.position_id
                 and p.rep_id = (select auth.uid()))
  );

-- evaluation: only the representative who owns the position. Written only by the evaluation
-- server with the service role key.
create policy "evaluation: representatives read their positions"
  on public.evaluation for select
  to authenticated
  using (exists (select 1
                 from public.application a
                 join public.job_position p on p.position_id = a.position_id
                 where a.application_id = evaluation.application_id
                   and p.rep_id = (select auth.uid())));

-- =====================================================================
-- Grants (tables are reachable through the Data API only with these)
-- anon gets nothing: every screen requires login. Supabase default grants are reset first.
-- =====================================================================
revoke all on public.company, public.company_representative, public.applicant,
              public.job_position, public.application, public.evaluation from anon, authenticated;

grant select, update            on public.company                to authenticated;
grant select, update            on public.company_representative to authenticated;
grant select, update            on public.applicant              to authenticated;
grant select, insert, update    on public.job_position           to authenticated;
grant select                    on public.application            to authenticated;
grant select                    on public.evaluation             to authenticated;

-- Users may not change keys or ownership columns
revoke update on public.company_representative from authenticated;
grant  update (full_name) on public.company_representative to authenticated;
revoke update on public.applicant from authenticated;
grant  update (full_name, github_username, cv_path, education_info) on public.applicant to authenticated;
revoke update on public.job_position from authenticated;
grant  update (title, description, is_published) on public.job_position to authenticated;

-- service_role bypasses RLS; it is used only by the Edge Functions and the evaluation server
grant all on all tables in schema public to service_role;

-- =====================================================================
-- Storage: private bucket for the trained model (experience_model.joblib)
-- Only the evaluation server (service role) reads it.
-- =====================================================================
insert into storage.buckets (id, name, public)
values ('models', 'models', false)
on conflict (id) do nothing;

commit;
