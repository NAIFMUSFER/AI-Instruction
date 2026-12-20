-- Short-lived pilot accounts. Enrol only verified auth.users IDs with <= 2
-- owned projects. Removing a row restores the usual policy without touching
-- projects, jobs, trials, money or account data. No member can enrol themself.
create table if not exists acs_private.acs_project_testers (
  actor uuid primary key references auth.users(id) on delete cascade
);
alter table acs_private.acs_project_testers enable row level security;
revoke all on table acs_private.acs_project_testers from public, anon, authenticated;

create or replace function public.acs_project_tester()
returns boolean language sql stable security definer
set search_path = pg_catalog, pg_temp as $$
  select exists(select 1 from acs_private.acs_project_testers where actor = auth.uid())
$$;
revoke all on function public.acs_project_tester() from public, anon, authenticated;
grant execute on function public.acs_project_tester() to authenticated;

-- Run after RLS has checked the proposed owner. Count the bootstrap project
-- and transfers but never memberships. Serialize only the enrolled owner:
-- writing that row makes a concurrent fixed-snapshot transaction fail safely,
-- while READ COMMITTED takes a fresh snapshot for the following count.
create or replace function acs_private.acs_check_tester_projects()
returns trigger language plpgsql security definer
set search_path = pg_catalog, pg_temp as $$
begin
  if tg_op = 'UPDATE' and old.owner_id = new.owner_id then return null; end if;
  update acs_private.acs_project_testers set actor = new.owner_id where actor = new.owner_id;
  if found and exists (select 1 from public.acs_projects where owner_id = new.owner_id offset 2) then
    raise exception 'ACS_PROJECT_TEST_LIMIT' using errcode = 'P0001';
  end if;
  return null;
end $$;
revoke all on function acs_private.acs_check_tester_projects() from public, anon, authenticated;
create or replace trigger acs_check_tester_projects after insert or update of owner_id
  on public.acs_projects for each row execute function acs_private.acs_check_tester_projects();

-- Retain the 20261219140000 writer, including the required live spend hold,
-- trial admission and replay protection. Only personal chat-edit counters
-- change, based on the signed-in subject. No client-supplied exemption flag.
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
  tester_edit boolean := false;
  global_limit integer;
  hit integer[];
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
    tester_edit := action = 'chat_edit' and public.acs_project_tester();
    if kind = 'edit' and not tester_edit and edit_day is not null then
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
      if tester_edit then
        -- Same platform-wide fixed window and upper bound as
        -- acs_rate_limit_check. A refusal rolls back the job as usual.
        select least(global_day, (p_limits->>'global_day')::integer) into strict global_limit
          from acs_private.acs_rate_limit_settings where id;
        if global_limit < 1 then
          raise exception using errcode = '22023', message = 'ACS_RATE_LIMIT_INVALID';
        end if;
        hit := acs_private.acs_rate_limit_hit('global_day', 'ALL', 86400, global_limit, true, now());
        decision := jsonb_build_object('allowed', hit[1] = 1,
          'scope', case when hit[1] = 0 then 'global_day' end, 'retry_after', hit[2]);
      else
        decision := public.acs_rate_limit_check(kind,
          (p_limits->>'gen_hour')::integer,(p_limits->>'gen_day')::integer,
          (p_limits->>'edit_hour')::integer,(p_limits->>'global_day')::integer);
      end if;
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
