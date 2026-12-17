-- NOT APPLIED BY THIS BRANCH: the general manager applies it, after
-- 20261216170000_acs_spend_design_day_wait.sql (it uses that file's ledger key
-- check, design stale rule and job settlement). Every statement can run again:
-- functions are replaced.
--
-- FB-23 (audit D4-02, D4-03): jobs finish and release on the server.
--
-- D4-03: a full design was saved only while a signed-in page polled its job;
-- of 42 saved designs the median time from start to save was 1854 s, the
-- slowest 13255 s. The server now finishes designs itself (acs_design_finisher,
-- about every 90 seconds), with the identity its designs watcher already has:
-- the anon role with the ledger key (20261216150000), never a member's token
-- and never a service key.
--
-- D4-02: a job left RUNNING by a dead process was released only when a new job
-- of the same project was inserted, and acs_project_delete_check refused the
-- project's and its owner's account deletion for any RUNNING job, however old.
--
--   1. acs_private.acs_release_stale_rows(p_project): the release of
--      public.acs_release_stale_job (20261216170000) without its caller check,
--      for one project or, given null, every project. A job is stale 35 minutes
--      after it started; a design 3 hours after it started or after the end of
--      its wait for the day's limit (acs_spend_design_stale), and one the day's
--      limit stopped ends DESIGNER_DAY_LIMIT. Its hold settles at what it counts.
--      public.acs_release_stale_job keeps its contract (an owner or editor of
--      the project) and calls it.
--   2. acs_private.acs_project_delete_check releases the project's stale rows
--      before its busy check. A job still within its limits keeps refusing the
--      deletion with ACS_PROJECT_BUSY, exactly as before.
--   3. The server's finisher (anon with the ledger key; nothing else may call):
--        public.acs_finisher_designs     the running designs (or one job)
--        public.acs_finisher_project     one running design's project, as
--                                        the plan store reads it
--        public.acs_finisher_revisions   that project's revision rows
--        public.acs_finisher_save        the design saved as a new version,
--                                        by the job's creator
--        public.acs_finisher_job         the job's progress and its end; the
--                                        end's time is the database's clock
--        public.acs_finisher_release_stale  section 1 for every project
--      Each one-job function acts only on a RUNNING ACS Designer job whose
--      creator is still an owner or editor of its project. A version is saved
--      only on the head the job started from, with the job's own note
--      («task:<job id>»), under the same head lock and chain rules as
--      acs_private.acs_save_plan_revision. A job is written only while RUNNING:
--      a poll and the finisher racing on one job end it once.

-- ── 1. One release rule, for a project or for all of them ──────────────────
create or replace function acs_private.acs_job_stale(p_job uuid, p_checkpoint jsonb, p_created timestamptz)
returns boolean language sql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
  select case when p_checkpoint ->> 'kind' = 'designer' then acs_private.acs_spend_design_stale(p_job, p_created)
              else p_created < now() - interval '35 minutes' end
$$;
revoke all on function acs_private.acs_job_stale(uuid, jsonb, timestamptz) from public, anon, authenticated;

create or replace function acs_private.acs_release_stale_rows(p_project uuid)
returns integer language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  released integer := 0;
  j record;
begin
  for j in
    update public.acs_workspace_jobs w
       set state = 'FAILED',
           error_code = case when w.checkpoint->>'kind' = 'designer' and acs_private.acs_spend_day_stopped(w.id)
                             then 'DESIGNER_DAY_LIMIT' else 'PROVIDER_OUTCOME_UNKNOWN' end,
           finished_at = now()
     where (p_project is null or w.project_id = p_project)
       and w.state = 'RUNNING'
       and acs_private.acs_job_stale(w.id, w.checkpoint, w.created_at)
    returning w.id, w.progress
  loop
    released := released + 1;
    perform acs_private.acs_spend_settle_job(j.id, j.progress);
  end loop;
  return released;
end $$;
revoke all on function acs_private.acs_release_stale_rows(uuid) from public, anon, authenticated;

-- As 20261216170000_acs_spend_design_day_wait.sql: an owner or editor of the
-- project, never null (acs_has_project_role answers false for it).
create or replace function public.acs_release_stale_job(p_project uuid)
returns integer language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  if auth.uid() is null or p_project is null
     or not acs_private.acs_has_project_role(p_project, array['owner','editor']) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  return acs_private.acs_release_stale_rows(p_project);
end $$;
revoke all on function public.acs_release_stale_job(uuid) from public, anon;
grant execute on function public.acs_release_stale_job(uuid) to authenticated;

-- ── 2. A project is deleted once its stale rows are released ───────────────
-- As 20261130231500_acs_photoreal_ledger.sql (owner only; never while a job or
-- a render runs within its limits), with section 1 first for the project.
create or replace function acs_private.acs_project_delete_check(p_project uuid)
returns void language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  if auth.uid() is null or not acs_private.acs_is_project_owner(p_project, auth.uid()) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  perform acs_private.acs_release_stale_rows(p_project);
  if exists (select 1 from public.acs_workspace_jobs j where j.project_id = p_project and j.state = 'RUNNING') then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_BUSY';
  end if;
  if exists (select 1 from public.acs_photoreal_renders r
             where r.project_id = p_project
             and ((r.state = 'RUNNING' and r.created_at >= now() - case when r.kind = 'album_item'
                                                                     then interval '25 minutes'
                                                                     else interval '15 minutes' end)
               or (r.state = 'UNCERTAIN' and r.created_at >= now() - interval '30 minutes'))) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_BUSY', detail = 'ACS_PHOTOREAL_RUNNING',
      hint = 'توجد صور واقعية أو جولة فيديو قيد الإعداد لهذا المشروع. انتظر حتى تكتمل ثم احذفه؛ لم يُحذف شيء.';
  end if;
end $$;
revoke all on function acs_private.acs_project_delete_check(uuid) from public, anon, authenticated;

-- ── 3. The server's finisher ────────────────────────────────────────────────
-- The job a one-job call may act on: a RUNNING ACS Designer job whose creator
-- is still an owner or editor of its project; locked when it will be written.
create or replace function acs_private.acs_finisher_running_job(p_key text, p_job uuid, p_lock boolean)
returns public.acs_workspace_jobs language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  j public.acs_workspace_jobs%rowtype;
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  if p_lock then
    select * into j from public.acs_workspace_jobs w where w.id = p_job for update;
  else
    select * into j from public.acs_workspace_jobs w where w.id = p_job;
  end if;
  if not found or j.state <> 'RUNNING' or (j.checkpoint ->> 'kind') is distinct from 'designer' then
    raise exception using errcode = 'P0001', message = 'ACS_FINISHER_JOB_DONE';
  end if;
  if j.created_by is null or not exists (
       select 1 from public.acs_project_members m
        where m.project_id = j.project_id and m.user_id = j.created_by and m.role in ('owner', 'editor')) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  return j;
end $$;
revoke all on function acs_private.acs_finisher_running_job(text, uuid, boolean) from public, anon, authenticated;

-- The running designs, oldest first (at most 50 a pass); given a job, that job
-- whatever its state (a finished one says so), when it is a design.
create or replace function public.acs_finisher_designs(p_key text, p_job uuid)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  return jsonb_build_object('ok', true, 'designs', coalesce((
    select jsonb_agg(to_jsonb(d) order by d.created_at)
      from (select w.id, w.project_id, w.created_by, w.expected_head, w.worker_id, w.state, w.revision_id,
                   w.error_code, w.created_at, w.finished_at, w.phase, w.progress, w.checkpoint,
                   w.resume_command, w.provider_calls
              from public.acs_workspace_jobs w
             where w.checkpoint ->> 'kind' = 'designer'
               and case when p_job is null then w.state = 'RUNNING' else w.id = p_job end
             order by w.created_at
             limit 50) d), '[]'::jsonb));
end $$;
revoke all on function public.acs_finisher_designs(text, uuid) from public, authenticated;
grant execute on function public.acs_finisher_designs(text, uuid) to anon;

-- The job's project as acs_supabase_plan_store reads it (its head, baseline,
-- the creator's role and, after p_after, 25 revisions' metadata).
create or replace function public.acs_finisher_project(p_key text, p_job uuid, p_after integer)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  j public.acs_workspace_jobs%rowtype;
  p record;
  role_name text;
begin
  select * into j from acs_private.acs_finisher_running_job(p_key, p_job, false);
  select pr.id, pr.head_revision_id, pr.baseline_revision_id into p from public.acs_projects pr where pr.id = j.project_id;
  select m.role into role_name from public.acs_project_members m
   where m.project_id = j.project_id and m.user_id = j.created_by;
  return jsonb_build_object(
    'id', p.id, 'head_revision_id', p.head_revision_id, 'baseline_revision_id', p.baseline_revision_id,
    'memberships', jsonb_build_array(jsonb_build_object('user_id', j.created_by, 'role', role_name)),
    'revisions', case when p_after is null then null else coalesce((
      select jsonb_agg(jsonb_build_object('revision_id', r.revision_id, 'number', r.revision_number,
                                          'parent_id', r.parent_revision_id, 'created_by', r.created_by,
                                          'created_at', r.created_at, 'content_hash', r.content_hash,
                                          'bound_content_hash', r.bound_content_hash) order by r.revision_number)
        from (select * from public.acs_plan_revisions x
               where x.project_id = j.project_id and x.revision_number > p_after
               order by x.revision_number limit 25) r), '[]'::jsonb) end);
end $$;
revoke all on function public.acs_finisher_project(text, uuid, integer) from public, authenticated;
grant execute on function public.acs_finisher_project(text, uuid, integer) to anon;

-- Up to 25 revision rows of the job's project, each with its approval or null.
create or replace function public.acs_finisher_revisions(p_key text, p_job uuid, p_numbers integer[])
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  j public.acs_workspace_jobs%rowtype;
begin
  select * into j from acs_private.acs_finisher_running_job(p_key, p_job, false);
  if p_numbers is null or cardinality(p_numbers) < 1 or cardinality(p_numbers) > 25 then
    raise exception using errcode = 'P0001', message = 'ACS_FINISHER_INVALID';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object(
             'project_id', r.project_id, 'revision_number', r.revision_number, 'revision_json', r.revision_json,
             'approval', (select jsonb_build_object('approval_json', a.approval_json) from public.acs_plan_approvals a
                           where a.project_id = r.project_id and a.revision_id = r.revision_id))
           order by r.revision_number)
      from public.acs_plan_revisions r
     where r.project_id = j.project_id and r.revision_number = any(p_numbers)), '[]'::jsonb);
end $$;
revoke all on function public.acs_finisher_revisions(text, uuid, integer[]) from public, authenticated;
grant execute on function public.acs_finisher_revisions(text, uuid, integer[]) to anon;

-- The design saved as the next version, by the job's creator: as
-- acs_private.acs_save_plan_revision, on the head the job started from only,
-- and only with the job's own note.
create or replace function public.acs_finisher_save(p_key text, p_job uuid, p_expected_head text, p_revision jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  j public.acs_workspace_jobs%rowtype;
  marker text;
  current_head text;
  rid text := p_revision ->> 'revision_id';
  parent_id text := nullif(p_revision ->> 'parent_id', '');
  rev_number integer;
  previous_number integer := 0;
begin
  select * into j from acs_private.acs_finisher_running_job(p_key, p_job, true);
  marker := 'task:' || j.id::text;
  if p_revision is null or jsonb_typeof(p_revision) <> 'object'
     or right(coalesce(p_revision ->> 'note', ''), char_length(marker)) <> marker then
    raise exception using errcode = 'P0001', message = 'ACS_FINISHER_NOT_THIS_JOB';
  end if;
  if p_expected_head is distinct from j.expected_head then
    raise exception using errcode = 'P0001', message = 'ACS_STALE_REVISION';
  end if;
  select p.head_revision_id into current_head from public.acs_projects p where p.id = j.project_id for update;
  if not found then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_NOT_FOUND';
  end if;
  if current_head is distinct from p_expected_head then
    raise exception using errcode = 'P0001', message = 'ACS_STALE_REVISION';
  end if;
  if parent_id is distinct from p_expected_head then
    raise exception using errcode = 'P0001', message = 'ACS_INVALID_REVISION_CHAIN';
  end if;
  begin
    rev_number := (p_revision ->> 'number')::integer;
  exception when others then
    raise exception using errcode = 'P0001', message = 'ACS_INVALID_REVISION_CHAIN';
  end;
  if p_expected_head is not null then
    select r.revision_number into previous_number from public.acs_plan_revisions r
     where r.project_id = j.project_id and r.revision_id = p_expected_head;
    if not found then
      raise exception using errcode = 'P0001', message = 'ACS_INVALID_REVISION_CHAIN';
    end if;
  end if;
  if rev_number is null or rev_number <> previous_number + 1 then
    raise exception using errcode = 'P0001', message = 'ACS_INVALID_REVISION_CHAIN';
  end if;
  begin
    insert into public.acs_plan_revisions(
      project_id, revision_id, revision_number, parent_revision_id, revision_json,
      model_hash, content_hash, bound_content_hash, semantic_lock_manifest_hash, created_by, created_at
    ) values (
      j.project_id, rid, rev_number, parent_id, p_revision,
      p_revision ->> 'model_hash', p_revision ->> 'content_hash', p_revision ->> 'bound_content_hash',
      nullif(p_revision ->> 'semantic_lock_manifest_hash', ''), j.created_by,
      (p_revision ->> 'created_at')::timestamptz
    );
  exception when unique_violation then
    raise exception using errcode = 'P0001', message = 'ACS_REVISION_EXISTS';
  when foreign_key_violation then
    raise exception using errcode = 'P0001', message = 'ACS_INVALID_REVISION_CHAIN';
  end;
  update public.acs_projects set head_revision_id = rid, updated_at = now() where id = j.project_id;
  return p_revision;
end $$;
revoke all on function public.acs_finisher_save(text, uuid, text, jsonb) from public, authenticated;
grant execute on function public.acs_finisher_save(text, uuid, text, jsonb) to anon;

-- The job's progress, or its end. Only these fields; the kind stays a design;
-- a version is named only when it is this job's own; the end is stamped with
-- the database's clock, and the job's hold, if still open, settles at what it
-- counts (a known cost was settled by the server before). A job no longer
-- RUNNING is not written: {"updated": 0}.
create or replace function public.acs_finisher_job(p_key text, p_job uuid, p_patch jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  j public.acs_workspace_jobs%rowtype;
  k text;
  next_state text;
  marker text;
begin
  begin
    select * into j from acs_private.acs_finisher_running_job(p_key, p_job, true);
  exception when others then
    if sqlstate = 'P0001' and sqlerrm = 'ACS_FINISHER_JOB_DONE' then
      return jsonb_build_object('ok', true, 'updated', 0);
    end if;
    raise;
  end;
  if p_patch is null or jsonb_typeof(p_patch) <> 'object' then
    raise exception using errcode = 'P0001', message = 'ACS_FINISHER_INVALID';
  end if;
  for k in select jsonb_object_keys(p_patch) loop
    if k not in ('phase', 'progress', 'checkpoint', 'state', 'error_code', 'revision_id', 'finished_at') then
      raise exception using errcode = 'P0001', message = 'ACS_FINISHER_INVALID';
    end if;
  end loop;
  next_state := coalesce(p_patch ->> 'state', 'RUNNING');
  marker := 'task:' || j.id::text;
  if next_state not in ('RUNNING', 'SUCCEEDED', 'FAILED')
     or (p_patch ? 'checkpoint' and (jsonb_typeof(p_patch -> 'checkpoint') <> 'object'
                                     or (p_patch -> 'checkpoint' ->> 'kind') is distinct from 'designer'))
     or char_length(coalesce(p_patch ->> 'phase', '')) > 40
     or char_length(coalesce(p_patch ->> 'error_code', '')) > 80
     or (p_patch ->> 'revision_id' is not null and (next_state <> 'SUCCEEDED' or not exists (
           select 1 from public.acs_plan_revisions r
            where r.project_id = j.project_id and r.revision_id = p_patch ->> 'revision_id'
              and right(coalesce(r.revision_json ->> 'note', ''), char_length(marker)) = marker))) then
    raise exception using errcode = 'P0001', message = 'ACS_FINISHER_INVALID';
  end if;
  update public.acs_workspace_jobs w
     set phase = case when p_patch ? 'phase' then p_patch ->> 'phase' else w.phase end,
         progress = case when p_patch ? 'progress' then nullif(p_patch -> 'progress', 'null'::jsonb) else w.progress end,
         checkpoint = case when p_patch ? 'checkpoint' then p_patch -> 'checkpoint' else w.checkpoint end,
         state = next_state,
         error_code = case when p_patch ? 'error_code' then p_patch ->> 'error_code' else w.error_code end,
         revision_id = case when p_patch ? 'revision_id' then p_patch ->> 'revision_id' else w.revision_id end,
         finished_at = case when next_state = 'RUNNING' then w.finished_at else now() end
   where w.id = j.id and w.state = 'RUNNING';
  if next_state <> 'RUNNING' then
    perform acs_private.acs_spend_settle_job(j.id, j.progress);
  end if;
  return jsonb_build_object('ok', true, 'updated', 1, 'state', next_state);
end $$;
revoke all on function public.acs_finisher_job(text, uuid, jsonb) from public, authenticated;
grant execute on function public.acs_finisher_job(text, uuid, jsonb) to anon;

-- Section 1 for every project, each pass of the finisher: how many it released.
create or replace function public.acs_finisher_release_stale(p_key text)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  return jsonb_build_object('ok', true, 'released', acs_private.acs_release_stale_rows(null));
end $$;
revoke all on function public.acs_finisher_release_stale(text) from public, authenticated;
grant execute on function public.acs_finisher_release_stale(text) to anon;
