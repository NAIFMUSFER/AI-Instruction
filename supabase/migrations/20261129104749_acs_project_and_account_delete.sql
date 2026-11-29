-- Audit 2026-11-29 (DB-01): projects and accounts could not be deleted.
--
-- 1. The membership guard raised "ACS project owner is missing" on every
--    cascade: deleting a project (or the owner's account) deletes its member
--    rows after or before the project row, and the guard read either a missing
--    project or the owner's own row. A delete caused by the project or the
--    member's account going away is now let through; a member deleting the
--    owner's row by hand is still refused.
-- 2. Rows a user wrote in a project they do not own (revisions, approvals,
--    jobs, plan sources) blocked the deletion of that user's account. The
--    project keeps them, without the departed user's id (ON DELETE SET NULL).
-- 3. Owner-only RPCs: acs_project_delete_prepare frees a project's stored plan
--    files for deletion and lists them (the server deletes them through the
--    Storage API, which also removes the bytes; storage.protect_delete forbids
--    SQL deletes); acs_delete_project then removes the project, and refuses
--    while a file is left or a job runs; acs_delete_my_account removes the
--    caller's account once they own no project.

create or replace function acs_private.acs_guard_membership_mutation()
returns trigger
language plpgsql
security definer
set search_path to 'public', 'pg_temp'
as $function$
declare
  project_owner uuid;
begin
  if tg_op = 'DELETE' then
    select p.owner_id into project_owner
    from public.acs_projects p
    where p.id = old.project_id;
    -- The project is being deleted (ON DELETE CASCADE from acs_projects).
    if project_owner is null then
      return old;
    end if;
    -- The member's account is being deleted (ON DELETE CASCADE from auth.users);
    -- the owner's projects go with it in the same statement.
    if not exists (select 1 from auth.users u where u.id = old.user_id) then
      return old;
    end if;
    if old.user_id = project_owner then
      raise exception 'ACS project owner membership is immutable';
    end if;
    return old;
  end if;

  if new.project_id <> old.project_id or new.user_id <> old.user_id then
    raise exception 'ACS membership identity is immutable';
  end if;

  select p.owner_id into project_owner
  from public.acs_projects p
  where p.id = new.project_id;
  if project_owner is null then
    raise exception 'ACS project owner is missing';
  end if;
  if new.user_id = project_owner and new.role <> 'owner' then
    raise exception 'ACS project owner role is immutable';
  end if;
  if new.user_id <> project_owner and new.role = 'owner' then
    raise exception 'ACS owner role cannot be delegated by membership update';
  end if;
  return new;
end;
$function$;

-- Authorship of rows in someone else's project outlives the author's account.
alter table public.acs_plan_revisions alter column created_by drop not null;
alter table public.acs_plan_revisions drop constraint acs_plan_revisions_created_by_fkey,
  add constraint acs_plan_revisions_created_by_fkey foreign key (created_by) references auth.users(id) on delete set null;
alter table public.acs_plan_approvals alter column approved_by drop not null;
alter table public.acs_plan_approvals drop constraint acs_plan_approvals_approved_by_fkey,
  add constraint acs_plan_approvals_approved_by_fkey foreign key (approved_by) references auth.users(id) on delete set null;
alter table public.acs_workspace_jobs alter column created_by drop not null;
alter table public.acs_workspace_jobs drop constraint acs_workspace_jobs_created_by_fkey,
  add constraint acs_workspace_jobs_created_by_fkey foreign key (created_by) references auth.users(id) on delete set null;
alter table public.acs_plan_sources alter column created_by drop not null;
alter table public.acs_plan_sources drop constraint acs_plan_sources_created_by_fkey,
  add constraint acs_plan_sources_created_by_fkey foreign key (created_by) references auth.users(id) on delete set null;

create or replace function acs_private.acs_project_delete_check(p_project uuid)
returns void language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  if auth.uid() is null or not acs_private.acs_is_project_owner(p_project, auth.uid()) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  if exists (select 1 from public.acs_workspace_jobs j where j.project_id = p_project and j.state = 'RUNNING') then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_BUSY';
  end if;
end $$;
revoke all on function acs_private.acs_project_delete_check(uuid) from public, anon, authenticated;

-- Step 1: the plan-source rows go first, so the Storage delete policy (owner or
-- editor, and no row left that refers to the object) lets the owner remove the
-- files. Returns every stored object under the project, rows or not.
create or replace function public.acs_project_delete_prepare(p_project uuid)
returns text[] language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  names text[];
begin
  perform acs_private.acs_project_delete_check(p_project);
  delete from public.acs_plan_sources where project_id = p_project;
  select coalesce(array_agg(o.name order by o.name), '{}') into names
  from storage.objects o
  where o.bucket_id = 'acs-plan-sources' and o.name like p_project::text || '/%';
  return names;
end $$;
revoke all on function public.acs_project_delete_prepare(uuid) from public, anon;
grant execute on function public.acs_project_delete_prepare(uuid) to authenticated;

-- Step 2: the project and everything in it (members, revisions, approvals,
-- handoffs, jobs). Refused while a stored file is left, so no file outlives
-- its project unseen.
create or replace function public.acs_delete_project(p_project uuid)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  revisions integer;
begin
  perform acs_private.acs_project_delete_check(p_project);
  if exists (select 1 from storage.objects o
             where o.bucket_id = 'acs-plan-sources' and o.name like p_project::text || '/%') then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_FILES_REMAIN';
  end if;
  select count(*) into revisions from public.acs_plan_revisions where project_id = p_project;
  delete from public.acs_projects where id = p_project;
  return jsonb_build_object('deleted', p_project, 'revisions', revisions);
end $$;
revoke all on function public.acs_delete_project(uuid) from public, anon;
grant execute on function public.acs_delete_project(uuid) to authenticated;

-- The caller's account, once each project they own was deleted above (so its
-- files went through Storage). Sessions, identities and memberships go with
-- auth.users; rows in other people's projects keep no author.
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
  if exists (select 1 from public.acs_projects p where p.owner_id = me) then
    raise exception using errcode = 'P0001', message = 'ACS_ACCOUNT_HAS_PROJECTS';
  end if;
  delete from auth.users where id = me;
  return jsonb_build_object('deleted', me);
end $$;
revoke all on function public.acs_delete_my_account() from public, anon;
grant execute on function public.acs_delete_my_account() to authenticated;
