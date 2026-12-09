-- Applied on 2026-12-06 as migration merge_select_policies. Fixes the performance advisor warning
-- "multiple_permissive_policies" on public.applicant and public.application (SELECT, authenticated).
-- Each pair of SELECT policies is merged into one policy with OR, so Postgres evaluates one
-- policy per row instead of two. Who can see which rows does not change.

-- schema.sql already contains the merged policies; run this only on a database built from the old schema.

begin;

-- applicant: the applicant themself, or a representative of a position they applied to
drop policy "applicant: read own profile" on public.applicant;
drop policy "applicant: representatives read their applicants" on public.applicant;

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

-- application: the applicant's own, or applications to the representative's positions
drop policy "application: applicants read their own" on public.application;
drop policy "application: representatives read their positions" on public.application;

create policy "application: read own or as representative"
  on public.application for select
  to authenticated
  using (
    applicant_id = (select auth.uid())
    or exists (select 1 from public.job_position p
               where p.position_id = application.position_id
                 and p.rep_id = (select auth.uid()))
  );

commit;
