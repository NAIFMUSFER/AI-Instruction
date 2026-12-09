-- ACS 2026-12-09, audit SEC-02: a signed-in account could create projects and
-- upload plan files without any limit. Both cost storage, and an upload also
-- costs the server's work to check and preview it.
--
-- The database now holds a rolling 24-hour cap per account, whichever server
-- instance or page sends the row:
--   - 30 new projects (the busiest account so far made 11 in one day);
--   - 100 uploaded plan files (each page of a PDF is one row).
--
-- Rows written without a signed-in account (migrations, SQL by the general
-- manager) are not counted. The refusal is a plain marker:
--   - acs_supabase_plan_store maps ACS_UPLOAD_DAILY_LIMIT to Arabic;
--   - acs_auth_gateway maps ACS_PROJECT_DAILY_LIMIT to Arabic.

create or replace function acs_private.acs_project_daily_cap()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if (select auth.uid()) is not null and (
      select count(*) from public.acs_projects p
      where p.owner_id = new.owner_id and p.created_at > now() - interval '1 day') >= 30 then
    raise exception 'ACS_PROJECT_DAILY_LIMIT' using errcode = 'P0001';
  end if;
  return new;
end;
$$;
revoke all on function acs_private.acs_project_daily_cap() from public, anon, authenticated;

drop trigger if exists acs_projects_daily_cap on public.acs_projects;
create trigger acs_projects_daily_cap before insert on public.acs_projects
  for each row execute function acs_private.acs_project_daily_cap();

create or replace function acs_private.acs_upload_daily_cap()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if (select auth.uid()) is not null and (
      select count(*) from public.acs_plan_sources s
      where s.created_by = new.created_by and s.created_at > now() - interval '1 day') >= 100 then
    raise exception 'ACS_UPLOAD_DAILY_LIMIT' using errcode = 'P0001';
  end if;
  return new;
end;
$$;
revoke all on function acs_private.acs_upload_daily_cap() from public, anon, authenticated;

drop trigger if exists acs_plan_sources_daily_cap on public.acs_plan_sources;
create trigger acs_plan_sources_daily_cap before insert on public.acs_plan_sources
  for each row execute function acs_private.acs_upload_daily_cap();
