-- KI-39 / DB-04. Expand first. Register the spend writer's digest as usual,
-- drain old workers, activate as the database owner in the cutover window:
--   select acs_private.acs_enforce_server_writes();
--   select acs_private.acs_member_writes_closed(); -- must return true
-- Then start the new server. Installing this file alone is NOT activation.
-- Old clients keep their reads. New writes fail closed until cutover, or if
-- someone restores a legacy grant. Earlier receipts are explicitly marked historical.

create table if not exists acs_private.acs_approval_witnesses (
  project_id uuid not null,
  revision_id text not null,
  origin text not null check (origin in ('historical', 'server')),
  witnessed_at timestamptz not null default clock_timestamp(),
  receipt_sha256 bytea not null check (octet_length(receipt_sha256) = 32),
  primary key (project_id, revision_id),
  foreign key (project_id, revision_id)
    references public.acs_plan_approvals(project_id, revision_id) on delete cascade
);
alter table acs_private.acs_approval_witnesses enable row level security;
revoke all on acs_private.acs_approval_witnesses from public, anon, authenticated;

-- An opaque per-invocation token makes a lost INSERT reply recoverable
-- without re-spending quota or authorizing a second worker.
alter table public.acs_workspace_jobs add column if not exists admission_attempt uuid;

create or replace function acs_private.acs_approval_intact(
  p_project uuid, p_revision text, p_actor uuid, p_document jsonb)
returns boolean language plpgsql stable security definer
set search_path = pg_catalog, pg_temp as $$
begin
  if not acs_private.acs_has_project_role(p_project, array['owner','editor','viewer']) then
    return false;
  end if;
  if not exists (
    select 1 from acs_private.acs_approval_witnesses w
    where w.project_id = p_project and w.revision_id = p_revision
      and w.receipt_sha256 = sha256(convert_to(jsonb_build_array(p_actor,p_document)::text,'UTF8'))
  ) then
    raise exception 'ACS_APPROVAL_RECEIPT_CHANGED';
  end if;
  return true;
end $$;
revoke all on function acs_private.acs_approval_intact(uuid,text,uuid,jsonb) from public, anon, authenticated;
grant execute on function acs_private.acs_approval_intact(uuid,text,uuid,jsonb) to authenticated;

create or replace function acs_private.acs_member_writes_closed()
returns boolean language sql stable security invoker
set search_path = pg_catalog, pg_temp as $$
  select exists (select 1 from pg_policy where polrelid = 'public.acs_plan_approvals'::regclass
                 and polname = 'acs_read_intact_approval' and not polpermissive)
  and not exists (
    select 1 from (values ('authenticated'::name), ('anon'::name)) as r(member)
     where has_function_privilege(member, 'public.acs_save_plan_revision(uuid,text,jsonb)', 'EXECUTE')
        or has_function_privilege(member, 'public.acs_save_plan_approval(uuid,text,jsonb)', 'EXECUTE')
        or has_function_privilege(member, 'acs_private.acs_save_plan_revision(uuid,text,jsonb)', 'EXECUTE')
        or has_function_privilege(member, 'acs_private.acs_save_plan_approval(uuid,text,jsonb)', 'EXECUTE')
        or has_any_column_privilege(member, 'public.acs_plan_revisions', 'INSERT,UPDATE')
        or has_any_column_privilege(member, 'public.acs_plan_approvals', 'INSERT,UPDATE')
        or has_any_column_privilege(member, 'public.acs_workspace_jobs', 'INSERT,UPDATE')
  );
$$;
revoke all on function acs_private.acs_member_writes_closed() from public, anon, authenticated;

create or replace function acs_private.acs_enforce_server_writes()
returns void language plpgsql security invoker
set search_path = pg_catalog, pg_temp as $$
begin
  if not exists (select 1 from acs_private.acs_spend_writer where id) then
    raise exception 'ACS_WRITER_UNREGISTERED';
  end if;
  revoke execute on function public.acs_save_plan_revision(uuid,text,jsonb),
    public.acs_save_plan_approval(uuid,text,jsonb),
    acs_private.acs_save_plan_revision(uuid,text,jsonb),
    acs_private.acs_save_plan_approval(uuid,text,jsonb) from public, anon, authenticated;
  revoke insert, update on public.acs_workspace_jobs, public.acs_plan_revisions,
    public.acs_plan_approvals from public, anon, authenticated;
  revoke update (state, revision_id, error_code, finished_at, phase, progress, checkpoint, provider_calls)
    on public.acs_workspace_jobs from public, anon, authenticated;
  if not exists (select 1 from pg_policy where polrelid = 'public.acs_plan_approvals'::regclass
                 and polname = 'acs_read_intact_approval') then
    -- Freeze the exact historical bytes at cutover. Their pre-cutover origin
    -- cannot be established. No historical row ever gets a server witness.
    lock table public.acs_plan_approvals in share row exclusive mode;
    insert into acs_private.acs_approval_witnesses(project_id, revision_id, origin, receipt_sha256)
    select a.project_id, a.revision_id, 'historical',
           sha256(convert_to(jsonb_build_array(a.approved_by,a.approval_json)::text,'UTF8'))
      from public.acs_plan_approvals a
    on conflict (project_id,revision_id) do nothing;
    create policy acs_read_intact_approval on public.acs_plan_approvals
      as restrictive for select to authenticated
      using (acs_private.acs_approval_intact(project_id,revision_id,approved_by,approval_json));
  end if;
  if not acs_private.acs_member_writes_closed() then
    raise exception 'ACS_WRITES_OPEN';
  end if;
end $$;
revoke all on function acs_private.acs_enforce_server_writes() from public, anon, authenticated;

-- The server credential never substitutes for project membership. Lock the
-- membership row through the write so that a concurrent revocation serializes.
create or replace function acs_private.acs_check_writer(p_key text, p_project uuid)
returns void language plpgsql security invoker
set search_path = pg_catalog, pg_temp as $$
begin
  if auth.uid() is null or not acs_private.acs_spend_key_ok(p_key) then
    raise exception 'ACS_WRITE_UNAVAILABLE';
  end if;
  if not acs_private.acs_member_writes_closed() then
    raise exception 'ACS_WRITE_UNAVAILABLE';
  end if;
  perform 1 from public.acs_project_members
   where project_id = p_project and user_id = auth.uid() and role in ('owner','editor') for share;
  if not found then
    raise exception 'ACS_PROJECT_ACCESS_DENIED';
  end if;
end $$;
revoke all on function acs_private.acs_check_writer(text,uuid) from public, anon, authenticated;

create or replace function public.acs_server_plan_write(
  p_key text, p_project uuid, p_expected_head text, p_kind text, p_document jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, pg_temp as $$
declare
  receipt jsonb;
begin
  perform acs_private.acs_check_writer(p_key, p_project);
  if p_kind = 'revision' and p_document->>'schema' = 'acs.plan-store-revision/1.0' then
    return acs_private.acs_save_plan_revision(p_project, p_expected_head, p_document);
  elsif p_kind = 'approval' and p_document->>'schema' = 'acs.plan-store-approval/1.0'
        and p_document->>'scope' = 'CONCEPTUAL_DESIGN_ONLY' then
    receipt := acs_private.acs_save_plan_approval(p_project, p_expected_head, p_document);
    -- approved_by in the parent row is auth.uid(), never the display label.
    insert into acs_private.acs_approval_witnesses(project_id, revision_id, origin, receipt_sha256)
    values (p_project, p_expected_head, 'server',
            sha256(convert_to(jsonb_build_array(auth.uid(),receipt)::text, 'UTF8')));
    return receipt;
  end if;
  raise exception 'ACS_WRITE_UNAVAILABLE';
end $$;
revoke all on function public.acs_server_plan_write(text,uuid,text,text,jsonb) from public, anon, authenticated;
grant execute on function public.acs_server_plan_write(text,uuid,text,text,jsonb) to authenticated;

-- A fresh job and its quota hits commit together. The money reservation was
-- made before admission, independently, and is released by the caller on a
-- refusal. The only free path records an already saved reused design.
create or replace function public.acs_server_start_job(
  p_key text, p_project uuid, p_job uuid, p_row jsonb, p_limits jsonb, p_attempt uuid)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, pg_temp as $$
declare
  uid uuid := auth.uid();
  action text := p_row->'resume_command'->>'action';
  kind text := case when action in ('chat_edit','read_brief') then 'edit' else 'gen' end;
  ledger_path text := case when action = 'design' then 'designer'
    when action = 'chat_edit' then 'edit' when action = 'read_brief' then 'reading'
    when p_row->'resume_command'->>'resume_job_id' is not null then 'retry' else 'quick' end;
  current_head text;
  inserted uuid;
  decision jsonb;
  oldest timestamptz;
  edit_day integer := (p_limits->>'edit_day')::integer;
begin
  perform acs_private.acs_check_writer(p_key, p_project);
  if p_attempt is null or p_row->>'created_by' is distinct from uid::text or p_row->>'id' is distinct from p_job::text
      or p_row->>'project_id' is distinct from p_project::text or action is null
      or p_row->>'state' is distinct from 'RUNNING' then
    raise exception 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  if p_limits is null then
    if action <> 'design' or jsonb_typeof(p_row->'checkpoint'->'reused_reading') is distinct from 'object' then
      raise exception 'ACS_WRITE_UNAVAILABLE';
    end if;
  else
    perform 1 from acs_private.acs_spend_holds h
     where h.hold_key = 'job:' || p_job::text and h.actor = uid and h.job_id = p_job
       and h.path = ledger_path and h.state = 'HELD' for update;
    if not found then raise exception 'ACS_WRITE_UNAVAILABLE'; end if;
    select head_revision_id into current_head from public.acs_projects where id = p_project for update;
    if exists (select 1 from public.acs_workspace_jobs w where w.id = p_job and w.project_id = p_project
               and w.created_by = uid and w.state = 'RUNNING' and w.admission_attempt = p_attempt
               and w.worker_id = (p_row->>'worker_id')::uuid and w.input_hash = p_row->>'input_hash') then
      return jsonb_build_object('rows',jsonb_build_array(jsonb_build_object('id',p_job,'state','RUNNING')),
                                'decision',jsonb_build_object('allowed',true));
    end if;
    if action <> 'read_brief' and current_head is distinct from p_row->>'expected_head' then
      raise exception 'ACS_STALE_REVISION';
    end if;
    if kind = 'edit' and edit_day is not null then
      -- Serialize this actor's rolling cap even across different projects.
      perform pg_advisory_xact_lock(hashtextextended('acs.edit.day:' || uid::text, 0));
      select min(d.created_at) into oldest from (
        select j.created_at from public.acs_workspace_jobs j
         where j.created_by = uid and j.created_at >= now() - interval '1 day'
           and j.resume_command->>'action' in ('chat_edit','read_brief')
           and j.error_code is distinct from 'SERVER_RESTART'
         order by j.created_at desc offset (edit_day - 1) limit 1
      ) d;
      if oldest is not null then
        return jsonb_build_object('rows','[]'::jsonb,'decision',jsonb_build_object(
          'allowed',false,'scope','edit_day','retry_after',
          greatest(60, ceil(extract(epoch from oldest + interval '1 day' - now()))::integer)));
      end if;
    end if;
  end if;
  begin
    insert into public.acs_workspace_jobs(id,project_id,created_by,input_hash,expected_head,worker_id,
      phase,progress,checkpoint,resume_command,provider_calls,admission_attempt)
    values (p_job,p_project,uid,p_row->>'input_hash',p_row->>'expected_head',(p_row->>'worker_id')::uuid,
      p_row->>'phase',p_row->'progress',p_row->'checkpoint',p_row->'resume_command',
      coalesce((p_row->>'provider_calls')::integer,0),p_attempt)
    on conflict (id) do nothing returning id into inserted;
    if inserted is null then
      if p_limits is null and exists (select 1 from public.acs_workspace_jobs w where w.id = p_job
           and w.project_id = p_project and w.created_by = uid and w.state = 'RUNNING'
           and w.admission_attempt = p_attempt and w.worker_id = (p_row->>'worker_id')::uuid
           and w.input_hash = p_row->>'input_hash') then
        return jsonb_build_object('rows',jsonb_build_array(jsonb_build_object('id',p_job,'state','RUNNING')));
      end if;
      return jsonb_build_object('rows','[]'::jsonb);
    end if;
    if p_limits is not null then
      decision := public.acs_rate_limit_check(kind,
        (p_limits->>'gen_hour')::integer,(p_limits->>'gen_day')::integer,
        (p_limits->>'edit_hour')::integer,(p_limits->>'global_day')::integer);
      if (decision->>'allowed')::boolean is distinct from true then
        raise exception using errcode = 'AC001', message = 'ACS_QUOTA_REFUSED';
      end if;
    end if;
  exception when sqlstate 'AC001' then
    -- The subtransaction also rolls back any earlier hits on other windows.
    return jsonb_build_object('rows','[]'::jsonb,'decision',decision);
  end;
  return jsonb_build_object('rows',jsonb_build_array(jsonb_build_object('id',inserted,'state','RUNNING')),
                            'decision',decision);
end $$;
revoke all on function public.acs_server_start_job(text,uuid,uuid,jsonb,jsonb,uuid) from public, anon, authenticated;
grant execute on function public.acs_server_start_job(text,uuid,uuid,jsonb,jsonb,uuid) to authenticated;

-- Equivalent to the former update policy and column grants. A stale terminal
-- write never changes a finished row. A response never includes checkpoints.
create or replace function public.acs_server_patch_job(
  p_key text, p_project uuid, p_job uuid, p_patch jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, pg_temp as $$
declare
  j public.acs_workspace_jobs%rowtype;
begin
  perform acs_private.acs_check_writer(p_key, p_project);
  if jsonb_typeof(p_patch) is distinct from 'object'
     or (p_patch - array['state','revision_id','error_code','finished_at','phase','progress','checkpoint',
                         'provider_calls']) <> '{}'::jsonb then
    raise exception 'ACS_WRITE_UNAVAILABLE';
  end if;
  select * into j from public.acs_workspace_jobs w
   where w.id = p_job and w.project_id = p_project and w.created_by = auth.uid() and w.state = 'RUNNING'
   for update;
  if not found then return jsonb_build_object('rows','[]'::jsonb); end if;
  j := jsonb_populate_record(j,p_patch);
  update public.acs_workspace_jobs w set state = j.state, revision_id = j.revision_id,
    error_code = j.error_code, finished_at = j.finished_at, phase = j.phase, progress = j.progress,
    checkpoint = j.checkpoint, provider_calls = j.provider_calls where w.id = j.id;
  return jsonb_build_object('rows',jsonb_build_array(jsonb_build_object('id',j.id,'state',j.state)));
end $$;
revoke all on function public.acs_server_patch_job(text,uuid,uuid,jsonb) from public, anon, authenticated;
grant execute on function public.acs_server_patch_job(text,uuid,uuid,jsonb) to authenticated;
