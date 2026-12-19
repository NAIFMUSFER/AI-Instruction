-- Apply after 20261218130000_acs_server_writes.sql, before upgrading workers.
-- Same signature, grants, writer gate and retry token. Existing clients and
-- explicitly unlimited accounts send no design_trial policy. Reused readings
-- have no p_limits. Only workers sending the policy enforce the trial cap.
--
-- Rollback, if needed, restores just the acs_server_start_job definition and
-- grants from 20261218130000 with paid starts paused. No data conversion.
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
      -- Match designs_counted and the caller's job read policy. The second
      -- count also holds a place while a worker opens or recovers a session.
      -- A failed start without a session immediately returns that place.
      select count(j.checkpoint->>'session_id'), count(*) into trial_used, trial_occupied
        from public.acs_workspace_jobs j
       where j.created_by = uid and j.id <> p_job and j.created_at >= trial_since
         and j.checkpoint->>'kind' = 'designer'
         and (j.checkpoint->>'session_id' is not null
              or (j.state = 'RUNNING' and not (j.checkpoint ? 'reused_reading')))
         and ((trial->'skip_errors') ? j.error_code) is not true
         and ((trial->'skip_failures') ? (j.checkpoint->>'provider_failure')) is not true
         and exists (select 1 from public.acs_project_members m
                      where m.project_id = j.project_id and m.user_id = uid and m.role in ('owner','editor'));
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
