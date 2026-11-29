-- Audit 2026-11-29 (DB-02): the paid designer's deliverables (model.glb, the
-- drawings, renders, the PDF report, building.json, ...) were served live from
-- the AI provider's session, which ACS does not keep. The server now copies
-- them into this private bucket once a design is saved
-- (acs_designer_workspace.mirror), with the signed-in user's own token:
--
--   <project>/<job>/<provider file id>   one deliverable
--   <project>/<job>/manifest.json        its list, written last: the copy is complete
--
-- Members of the project read them; its owner and editors write and delete
-- them; nobody replaces one (no UPDATE policy, no upsert). Deleting a project
-- now removes these objects too: acs_project_delete_prepare lists both buckets
-- (this one's names prefixed 'acs-design-files:'), the server deletes each
-- object from its own bucket through the Storage API, and acs_delete_project
-- refuses while any object of the project is left in either bucket.

-- 40 MiB, the server's own limit on one deliverable (FILE_MAX_BYTES). The server
-- sends one of these media types, chosen from the file name.
insert into storage.buckets(id, name, public, file_size_limit, allowed_mime_types)
values ('acs-design-files', 'acs-design-files', false, 41943040,
        array['application/pdf','image/vnd.dxf','model/gltf-binary','image/png','text/markdown',
              'application/json','application/octet-stream'])
on conflict (id) do nothing;

drop policy if exists acs_design_file_objects_read on storage.objects;
create policy acs_design_file_objects_read on storage.objects for select to authenticated
using (bucket_id = 'acs-design-files' and exists (select 1 from public.acs_project_members m
  where m.project_id::text = (storage.foldername(name))[1] and m.user_id = (select auth.uid())
  and m.role in ('owner','editor','viewer')));

drop policy if exists acs_design_file_objects_insert on storage.objects;
create policy acs_design_file_objects_insert on storage.objects for insert to authenticated
with check (bucket_id = 'acs-design-files'
  and name ~ '^[0-9a-f-]{36}/[0-9a-f-]{36}/([A-Za-z0-9_-]+|manifest\.json)$'
  and exists (select 1 from public.acs_project_members m
    where m.project_id::text = (storage.foldername(name))[1] and m.user_id = (select auth.uid())
    and m.role in ('owner','editor')));

drop policy if exists acs_design_file_objects_delete on storage.objects;
create policy acs_design_file_objects_delete on storage.objects for delete to authenticated
using (bucket_id = 'acs-design-files' and exists (select 1 from public.acs_project_members m
  where m.project_id::text = (storage.foldername(name))[1] and m.user_id = (select auth.uid())
  and m.role in ('owner','editor')));
-- No UPDATE policy: a stored deliverable is never replaced in place.

-- Step 1 (20261129104749, now both buckets): the plan-source rows go first, so
-- the Storage delete policy lets the owner remove those files; then every stored
-- object under the project: plan files by their plain name, the designer's
-- deliverables as 'acs-design-files:<name>'. Owner only, never while a job runs.
create or replace function public.acs_project_delete_prepare(p_project uuid)
returns text[] language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  names text[];
begin
  perform acs_private.acs_project_delete_check(p_project);
  delete from public.acs_plan_sources where project_id = p_project;
  select coalesce(array_agg(s.entry order by s.entry), '{}') into names
  from (
    select o.name as entry from storage.objects o
    where o.bucket_id = 'acs-plan-sources' and o.name like p_project::text || '/%'
    union all
    select 'acs-design-files:' || o.name from storage.objects o
    where o.bucket_id = 'acs-design-files' and o.name like p_project::text || '/%'
  ) s;
  return names;
end $$;
revoke all on function public.acs_project_delete_prepare(uuid) from public, anon;
grant execute on function public.acs_project_delete_prepare(uuid) to authenticated;

-- Step 2: the project and everything in it, refused while a stored object of the
-- project is left in either bucket, so no file outlives its project unseen.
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
  select count(*) into revisions from public.acs_plan_revisions where project_id = p_project;
  delete from public.acs_projects where id = p_project;
  return jsonb_build_object('deleted', p_project, 'revisions', revisions);
end $$;
revoke all on function public.acs_delete_project(uuid) from public, anon;
grant execute on function public.acs_delete_project(uuid) to authenticated;
