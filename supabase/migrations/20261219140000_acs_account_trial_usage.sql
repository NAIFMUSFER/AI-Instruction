-- Requires 20261219130000_acs_design_trial_admission. Apply transactionally.
-- No backfill. The outcome of a deleted job cannot be inferred from spend.
-- Each surviving record holds only the account and original start time.
-- Equal timestamps are legitimate for two jobs in the same transaction.
create table if not exists acs_private.acs_deleted_trial_uses (
  actor uuid not null references auth.users(id) on delete cascade,
  started_at timestamptz not null
);
alter table acs_private.acs_deleted_trial_uses enable row level security;
revoke all on table acs_private.acs_deleted_trial_uses from public, anon, authenticated;
create index if not exists acs_deleted_trial_actor_time on acs_private.acs_deleted_trial_uses (actor, started_at);
create index if not exists acs_deleted_trial_time on acs_private.acs_deleted_trial_uses (started_at);

-- Keep in sync with acs_designer_workspace.trial_admission. The database
-- also needs these defaults at deletion, when there is no worker request.
create or replace function acs_private.acs_trial_slot(
  cp jsonb, err text, job_state text, policy jsonb)
returns text language sql immutable security invoker
set search_path = pg_catalog, pg_temp as $$
  select case
    when cp->>'kind' is distinct from 'designer' or cp ? 'reused_reading' then null
    when coalesce(policy->'skip_errors',
       '["DESIGNER_PROVIDER_BUSY","DESIGNER_PROVIDER_CREDIT","DESIGNER_PROVIDER_LIMIT",
         "DESIGNER_NOT_CONFIGURED","DESIGNER_START_FAILED","DESIGNER_SESSION_GONE"]'::jsonb) ? err then null
    when coalesce(policy->'skip_failures',
       '["DESIGNER_PROVIDER_BUSY","DESIGNER_PROVIDER_CREDIT","DESIGNER_PROVIDER_LIMIT",
         "DESIGNER_NOT_CONFIGURED"]'::jsonb) ? (cp->>'provider_failure') then null
    when jsonb_typeof(cp->'session_id') = 'string' and cp->>'session_id' <> '' then 'used'
    when job_state = 'RUNNING' then 'pending'
  end
$$;
revoke all on function acs_private.acs_trial_slot(jsonb,text,text,jsonb) from public, anon, authenticated;

-- Acquire the account FK before the project's job cascade. Acquiring it
-- after removing a job could deadlock with a simultaneous account deletion
-- that holds the account row and must clear authorship of that same job.
-- The account owner may already be gone during a direct auth.users cascade.
create or replace function acs_private.acs_keep_trial_use()
returns trigger language plpgsql security definer
set search_path = pg_catalog, pg_temp as $$
declare
  item record;
begin
  for item in
    select j.created_by, j.created_at
      from public.acs_workspace_jobs j join auth.users u on u.id = j.created_by
     where j.project_id = old.id and j.checkpoint->>'kind' = 'designer'
       and acs_private.acs_trial_slot(j.checkpoint, j.error_code, j.state, null) = 'used'
       and not exists (select 1 from acs_private.acs_spend_holds h
                        where h.hold_key = 'job:' || j.id::text and h.actor = j.created_by
                          and h.path = 'designer' and h.bucket = 'team')
     order by j.created_by
  loop
    begin
      insert into acs_private.acs_deleted_trial_uses(actor, started_at)
        values (item.created_by, item.created_at);
    exception when foreign_key_violation then
      -- An editor was deleted while the FK was waiting. There is no longer
      -- an account to count against. Unrelated failures must not disappear.
      if exists (select 1 from auth.users u where u.id = item.created_by) then raise; end if;
    end;
  end loop;
  return old;
end $$;
revoke all on function acs_private.acs_keep_trial_use() from public, anon, authenticated;
create or replace trigger acs_keep_trial_use before delete on public.acs_projects
  for each row execute function acs_private.acs_keep_trial_use();

-- One statement snapshot sees the original job OR its deletion marker.
-- Membership changes do not change who used the trial. Only aggregates leave
-- the private schema. The existing ledger identifies exempt staff accounts,
-- never whether the provider actually opened or refunded a session.
create or replace function acs_private.acs_trial_totals(
  account uuid, since_at timestamptz, except_job uuid, policy jsonb)
returns table (used bigint, pending bigint) language sql stable security invoker
set search_path = pg_catalog, pg_temp as $$
  select count(*) filter (where slot = 'used'), count(*) filter (where slot = 'pending')
    from (
      select acs_private.acs_trial_slot(j.checkpoint, j.error_code, j.state, policy) as slot
        from public.acs_workspace_jobs j
       where j.created_by = account and j.created_at >= since_at and j.id is distinct from except_job
         and j.checkpoint->>'kind' = 'designer'
         and not exists (select 1 from acs_private.acs_spend_holds h
                          where h.hold_key = 'job:' || j.id::text and h.actor = j.created_by
                            and h.path = 'designer' and h.bucket = 'team')
      union all
      select 'used' from acs_private.acs_deleted_trial_uses d
       where d.actor = account and d.started_at >= since_at
    ) slots
$$;
revoke all on function acs_private.acs_trial_totals(uuid,timestamptz,uuid,jsonb) from public, anon, authenticated;

-- Only the verified subject's aggregate. No actor or project parameter.
create or replace function public.acs_server_design_usage(p_key text, p_trial jsonb)
returns jsonb language plpgsql stable security definer
set search_path = pg_catalog, pg_temp as $$
declare
  uid uuid := auth.uid();
  since_at timestamptz;
begin
  if uid is null or not acs_private.acs_spend_key_ok(p_key) or not acs_private.acs_member_writes_closed()
     or jsonb_typeof(p_trial->'since') is distinct from 'string'
     or jsonb_typeof(p_trial->'skip_errors') is distinct from 'array'
     or jsonb_typeof(p_trial->'skip_failures') is distinct from 'array' then
    raise exception 'ACS_WRITE_UNAVAILABLE';
  end if;
  since_at := (p_trial->>'since')::timestamptz;
  if not isfinite(since_at) then raise exception 'ACS_WRITE_UNAVAILABLE'; end if;
  return (select to_jsonb(t) from acs_private.acs_trial_totals(uid,since_at,null,p_trial) t);
end $$;
revoke all on function public.acs_server_design_usage(text,jsonb) from public, anon, authenticated;
grant execute on function public.acs_server_design_usage(text,jsonb) to authenticated;

-- The key-gated background finisher calls this ONLY in rolling-day mode.
-- The database chooses the cutoff. Never run this while a fixed trial is open.
create or replace function public.acs_finisher_prune_trial(p_key text)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, pg_temp as $$
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  delete from acs_private.acs_deleted_trial_uses
   where started_at < date_trunc('second', now() - interval '24 hours');
  return jsonb_build_object('ok', true);
end $$;
revoke all on function public.acs_finisher_prune_trial(text) from public, authenticated;
grant execute on function public.acs_finisher_prune_trial(text) to anon;

-- Preserve the 20261219130000 signature, actor lock, grants and replay checks.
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
  trial jsonb := p_limits->'design_trial';
  trial_cap numeric;
  trial_since timestamptz;
  trial_used bigint;
  trial_occupied bigint;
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
    if trial is not null then
      -- A VOLATILE function at READ COMMITTED takes a fresh snapshot for
      -- the SELECT after the lock. A transaction-wide snapshot is unsafe.
      if action <> 'design' or p_row->'checkpoint'->>'kind' is distinct from 'designer'
          or (p_row->'checkpoint') ? 'reused_reading'
          or current_setting('transaction_isolation') not in ('read committed', 'read uncommitted')
          or jsonb_typeof(trial->'limit') is distinct from 'number'
          or (trial->>'limit') !~ '^[0-9]+$'
          or jsonb_typeof(trial->'since') is distinct from 'string'
          or jsonb_typeof(trial->'skip_errors') is distinct from 'array'
          or jsonb_typeof(trial->'skip_failures') is distinct from 'array' then
        raise exception 'ACS_WRITE_UNAVAILABLE';
      end if;
      trial_cap := (trial->>'limit')::numeric;
      trial_since := (trial->>'since')::timestamptz;
      if not isfinite(trial_since) then raise exception 'ACS_WRITE_UNAVAILABLE'; end if;
      perform pg_advisory_xact_lock(hashtextextended('acs.design.trial:' || uid::text, 0));
      select t.used, t.used + t.pending into trial_used, trial_occupied
        from acs_private.acs_trial_totals(uid, trial_since, p_job, trial) t;
      if trial_occupied >= trial_cap then
        return jsonb_build_object('rows','[]'::jsonb,'decision',jsonb_build_object(
          'allowed',false,'scope',case when trial_used >= trial_cap then 'design_trial' else 'design_pending' end));
      end if;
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
