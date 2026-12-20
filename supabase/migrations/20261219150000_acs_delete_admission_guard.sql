-- Apply in one transaction. Narrow changes to the checks from the design
-- finisher and delete dependencies migrations. No new public entry points,
-- no changes to the provider dashboard's auth.users cascade or storage API.
create or replace function acs_private.acs_project_delete_check(p_project uuid)
returns void language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  -- Both preparation and final deletion enter here. Acquiring the parent
  -- first excludes a job admission, including ordinary FK KEY SHARE inserts
  -- for photos. A subsequent statement must see writers that just committed.
  perform 1 from public.acs_projects
   where id = p_project and owner_id = auth.uid() for update nowait;
  if not found then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  if current_setting('transaction_isolation') <> 'read committed' then
    raise exception 'ACS_PROJECT_BUSY';
  end if;
  -- Pin possible trial marker FKs before locking member and job rows.
  -- Account closure goes from auth.users to members to jobs. A member writer
  -- can hold a membership before acquiring the project. A finisher can hold a
  -- job before locking its project. Never wait on those reversed lock orders.
  perform 1 from auth.users u
   where u.id in (select j.created_by from public.acs_workspace_jobs j
                   where j.project_id = p_project and j.checkpoint->>'kind' = 'designer')
   order by u.id for key share nowait;
  perform 1 from public.acs_project_members where project_id = p_project
   order by user_id for update nowait;
  perform 1 from public.acs_workspace_jobs where project_id = p_project and state = 'RUNNING'
   for update nowait;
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
exception when lock_not_available then
  raise exception 'ACS_PROJECT_BUSY';
end $$;
revoke all on function acs_private.acs_project_delete_check(uuid) from public, anon, authenticated;

-- A self-service deletion could strand the caller's own work on a shared
-- project by nulling created_by during its paid request. Limit the delay for
-- shared work even if an unattended daily hold has not been rechecked. The
-- existing owner checks protect owned projects. Reveal no project or peer.
create or replace function acs_private.acs_guard_shared_work(me uuid)
returns void language plpgsql stable security definer
set search_path = pg_catalog, pg_temp as $$
begin
  if exists (
    select 1 from public.acs_workspace_jobs j join public.acs_projects p on p.id = j.project_id
      left join acs_private.acs_spend_holds h
        on h.hold_key = 'job:' || j.id::text and h.actor = me and h.path = 'designer'
     where j.created_by = me and p.owner_id <> me and j.state = 'RUNNING'
       and greatest(j.created_at, h.wait_until) >= now() - interval '3 hours'
       and not acs_private.acs_job_stale(j.id, j.checkpoint, j.created_at)
  ) or exists (
    select 1 from public.acs_photoreal_renders r join public.acs_projects p on p.id = r.project_id
     where r.created_by = me and p.owner_id <> me
       and ((r.state = 'RUNNING' and r.created_at >= now() - case when r.kind = 'album_item'
                                                                   then interval '25 minutes'
                                                                   else interval '15 minutes' end)
         or (r.state = 'UNCERTAIN' and r.created_at >= now() - interval '30 minutes'))
  ) then
    raise exception 'ACS_ACCOUNT_JOB_RUNNING';
  end if;
end $$;
revoke all on function acs_private.acs_guard_shared_work(uuid) from public, anon, authenticated;

create or replace function public.acs_account_delete_blockers()
returns text[] language plpgsql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  me uuid := auth.uid();
  fk record;
  held boolean;
  blockers text[] := '{}';
begin
  if me is null then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  perform acs_private.acs_guard_shared_work(me);
  for fk in
    select c.conrelid::regclass as tbl, a.attname as col,
           exists (select 1 from pg_attribute p where p.attrelid = c.conrelid and p.attname = 'project_id'
                   and not p.attisdropped) as in_project
    from pg_constraint c
    join pg_attribute a on a.attrelid = c.conrelid and a.attnum = c.conkey[1]
    join pg_class t on t.oid = c.conrelid
    join pg_namespace n on n.oid = t.relnamespace
    where c.contype = 'f' and c.confrelid = 'auth.users'::regclass and array_length(c.conkey, 1) = 1
      and c.confdeltype not in ('c', 'n', 'd') and n.nspname in ('public', 'acs_private')
  loop
    if fk.in_project then
      execute format('select exists (select 1 from %s t where t.%I = $1 and not exists '
                     '(select 1 from public.acs_projects p where p.id = t.project_id and p.owner_id = $1))',
                     fk.tbl, fk.col) into held using me;
    else
      execute format('select exists (select 1 from %s t where t.%I = $1)', fk.tbl, fk.col) into held using me;
    end if;
    if held then
      blockers := blockers || fk.tbl::text;
    end if;
  end loop;
  return blockers;
end $$;
revoke all on function public.acs_account_delete_blockers() from public, anon;
grant execute on function public.acs_account_delete_blockers() to authenticated;

create or replace function public.acs_delete_my_account()
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  me uuid := auth.uid();
begin
  if me is null then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  -- No project or job may acquire a new FK to this actor during the
  -- last check. A simultaneous member write must finish before a retry.
  if current_setting('transaction_isolation') <> 'read committed' then
    raise exception 'ACS_ACCOUNT_BUSY';
  end if;
  perform 1 from auth.users where id = me for update nowait;
  perform 1 from public.acs_project_members where user_id = me order by project_id for update nowait;
  if exists (select 1 from public.acs_projects p where p.owner_id = me) then
    raise exception using errcode = 'P0001', message = 'ACS_ACCOUNT_HAS_PROJECTS';
  end if;
  perform acs_private.acs_guard_shared_work(me);
  begin
    delete from auth.users where id = me;
  exception when foreign_key_violation then
    raise exception using errcode = 'P0001', message = 'ACS_ACCOUNT_HAS_DEPENDENCIES';
  end;
  return jsonb_build_object('deleted', me);
exception when lock_not_available then
  raise exception 'ACS_ACCOUNT_BUSY';
end $$;
revoke all on function public.acs_delete_my_account() from public, anon;
grant execute on function public.acs_delete_my_account() to authenticated;
