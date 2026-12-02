-- NOT APPLIED BY THIS BRANCH: the general manager applies it.
--
-- ACS 2026-12-02 (launch test): a job whose worker died in a live server frees
-- its project at once, not after 35 minutes.
--
-- A workspace job runs with the member's own access token (the server holds no
-- service key). Live 2026-12-02 a chat edit's token ended mid-job: the worker
-- was refused, the same ended token could not write the failure, and the row
-- stayed RUNNING. The page said the job had stopped and offered «أرسل الطلب مرة
-- أخرى», but the one-running-job index refused the resend for 35 minutes, the
-- age at which acs_release_stale_job
-- (20261128180000_acs_one_running_job_per_project.sql) may assume no worker
-- of any server can still finish a job.
--
-- The server that ran the job can prove more: a RUNNING row carrying its own
-- worker_id (one random id per server process) whose job it no longer runs is
-- over. acs_release_dead_job lets that server mark exactly that row FAILED with
-- PROVIDER_OUTCOME_UNKNOWN, as acs_release_stale_job does, so the next job can
-- start. The proof of death stays in the server (acs_workspace_http._dead); the
-- database checks the rest:
--   * the caller is an owner or editor of the project (the role check of
--     acs_release_stale_job; the server calls with the member's own token);
--   * the row is that job, of that project, still RUNNING;
--   * its worker_id is the one given;
--   * it is not an ACS Designer job, whose run lives in its Managed Agents
--     session and is released by acs_release_stale_job after 3 hours.
-- An owner or editor calling it directly can end no more than a job of a
-- project they may already edit, which acs_release_stale_job lets them do
-- after 35 minutes.
--
-- Until this is applied PostgREST answers 404 (PGRST202) and the server keeps
-- the 35-minute release alone, as before.

create or replace function public.acs_release_dead_job(p_project uuid, p_job uuid, p_worker text)
returns integer language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  released integer;
begin
  if auth.uid() is null
     or not acs_private.acs_has_project_role(p_project, array['owner','editor']) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  update public.acs_workspace_jobs
     set state = 'FAILED', error_code = 'PROVIDER_OUTCOME_UNKNOWN', finished_at = now()
   where id = p_job
     and project_id = p_project
     and state = 'RUNNING'
     and worker_id::text = p_worker
     and (checkpoint->>'kind') is distinct from 'designer';
  get diagnostics released = row_count;
  return released;
end $$;

revoke all on function public.acs_release_dead_job(uuid, uuid, text) from public, anon;
grant execute on function public.acs_release_dead_job(uuid, uuid, text) to authenticated;
