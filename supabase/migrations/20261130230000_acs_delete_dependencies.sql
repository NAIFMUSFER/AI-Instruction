-- Review 2026-11-30 (#14, #16, #3): deleting a project or an account. NOT
-- APPLIED BY THIS BRANCH: the general manager applies it. Until then the server
-- refuses an account deletion before deleting anything (it cannot ask
-- acs_account_delete_blockers), and project deletion behaves as before.
--
-- #14 A render an editor made in someone else's project (acs_photoreal_renders,
--     20261130180000) referred to its author with NO ACTION: deleting that
--     account failed (23503) after the server had already deleted every project
--     the account owned, and the owner read that nothing was deleted. The render
--     now outlives its author's account without the id, like the revisions,
--     approvals, jobs and plan sources (20261129104749). Before deleting any
--     project, the server asks acs_account_delete_blockers whether anything
--     would still hold the account, and acs_delete_my_account says
--     ACS_ACCOUNT_HAS_DEPENDENCIES instead of a bare foreign-key error.
-- #16 acs_project_delete_prepare deleted the plan-source rows before the server
--     had removed their files through Storage: a Storage error left a project
--     whose stored originals no list showed. The rows are now marked
--     (deleting_at), which lets the Storage delete policy remove their objects,
--     and only acs_delete_project removes them, once no object of the project
--     is left. A retry runs the same steps again.
-- #3  acs_project_delete_prepare also lists the owner's drawings a design run
--     uploaded to the AI provider and could not delete when it ended (the job's
--     checkpoint plan_files), as 'provider-file:<file id>'; the server deletes
--     them at the provider before the project.

-- ── #14 ──────────────────────────────────────────────────────────────────────
alter table public.acs_photoreal_renders alter column created_by drop not null;
alter table public.acs_photoreal_renders drop constraint acs_photoreal_renders_created_by_fkey,
  add constraint acs_photoreal_renders_created_by_fkey foreign key (created_by) references auth.users(id) on delete set null;

-- What would still hold the caller's account once the projects it owns are
-- deleted: every table (in public and acs_private) whose reference to
-- auth.users neither cascades nor goes null, with a row of the caller outside
-- those projects. Empty when the account can go. Read by the server before it
-- deletes anything.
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

-- The caller's account, once each project they own was deleted (so its files
-- went through Storage). A row that still refers to it is named, not raised as
-- a bare foreign-key error.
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
  begin
    delete from auth.users where id = me;
  exception when foreign_key_violation then
    raise exception using errcode = 'P0001', message = 'ACS_ACCOUNT_HAS_DEPENDENCIES';
  end;
  return jsonb_build_object('deleted', me);
end $$;
revoke all on function public.acs_delete_my_account() from public, anon;
grant execute on function public.acs_delete_my_account() to authenticated;

-- ── #16 ──────────────────────────────────────────────────────────────────────
alter table public.acs_plan_sources add column if not exists deleting_at timestamptz;

-- A new row is never written already marked.
drop policy if exists acs_plan_sources_insert on public.acs_plan_sources;
create policy acs_plan_sources_insert on public.acs_plan_sources for insert to authenticated
with check (created_by = (select auth.uid()) and deleting_at is null and exists (
  select 1 from public.acs_project_members m
  where m.project_id = acs_plan_sources.project_id and m.user_id = (select auth.uid())
  and m.role in ('owner','editor')));

-- A stored object: only once no source row of its project refers to it (by
-- source id, or by content hash for a shared original), not counting rows
-- marked for their project's deletion. Otherwise as 20261126120000.
drop policy if exists acs_plan_source_objects_delete_unreferenced on storage.objects;
create policy acs_plan_source_objects_delete_unreferenced on storage.objects
for delete to authenticated
using (bucket_id = 'acs-plan-sources'
  and name ~ '^[0-9a-f-]{36}/[0-9a-f-]{36}/(original|preview)$'
  and exists (select 1 from public.acs_project_members m
    where m.project_id::text = (storage.foldername(name))[1] and m.user_id = (select auth.uid())
    and m.role in ('owner','editor'))
  -- objects.name is qualified: acs_plan_sources has its own "name" column.
  and not exists (select 1 from public.acs_plan_sources s
    where s.project_id::text = (storage.foldername(objects.name))[1] and s.deleting_at is null
    and ((storage.foldername(objects.name))[2] = s.id::text
      or (storage.foldername(objects.name))[2] = (substr(s.sha256, 1, 32))::uuid::text)));

-- Step 1: the plan-source rows are marked, not deleted, so the owner can remove
-- their files through Storage while the list still shows them; then every
-- stored object under the project (plan files by their plain name, the
-- designer's deliverables as 'acs-design-files:<name>') and every drawing a
-- design run left at the AI provider ('provider-file:<file id>'). Owner only,
-- never while a job runs.
create or replace function public.acs_project_delete_prepare(p_project uuid)
returns text[] language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  names text[];
begin
  perform acs_private.acs_project_delete_check(p_project);
  update public.acs_plan_sources set deleting_at = coalesce(deleting_at, now()) where project_id = p_project;
  select coalesce(array_agg(s.entry order by s.entry), '{}') into names
  from (
    select o.name as entry from storage.objects o
    where o.bucket_id = 'acs-plan-sources' and o.name like p_project::text || '/%'
    union all
    select 'acs-design-files:' || o.name from storage.objects o
    where o.bucket_id = 'acs-design-files' and o.name like p_project::text || '/%'
    union all
    select distinct 'provider-file:' || f.id from public.acs_workspace_jobs j
    cross join lateral jsonb_array_elements_text(
      case when jsonb_typeof(j.checkpoint -> 'plan_files') = 'array' then j.checkpoint -> 'plan_files' else '[]'::jsonb end) f(id)
    where j.project_id = p_project and j.checkpoint ->> 'kind' = 'designer' and f.id ~ '^file_[A-Za-z0-9]{8,64}$'
  ) s;
  return names;
end $$;
revoke all on function public.acs_project_delete_prepare(uuid) from public, anon;
grant execute on function public.acs_project_delete_prepare(uuid) to authenticated;

-- Step 2: refused while a stored object of the project is left in either
-- bucket; then the plan-source rows, and the project with everything in it.
create or replace function public.acs_delete_project(p_project uuid)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  revisions integer;
begin
  perform acs_private.acs_project_delete_check(p_project);
  if exists (select 1 from storage.objects o
             where o.bucket_id in ('acs-plan-sources', 'acs-design-files')
             and o.name like p_project::text || '/%') then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_FILES_REMAIN';
  end if;
  delete from public.acs_plan_sources where project_id = p_project;
  select count(*) into revisions from public.acs_plan_revisions where project_id = p_project;
  delete from public.acs_projects where id = p_project;
  return jsonb_build_object('deleted', p_project, 'revisions', revisions);
end $$;
revoke all on function public.acs_delete_project(uuid) from public, anon;
grant execute on function public.acs_delete_project(uuid) to authenticated;
