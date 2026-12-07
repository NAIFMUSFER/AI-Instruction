-- Applied to production (Supabase) on 2026-12-07 by the general manager, before this branch merged.
-- Review 65 (2026-12-07): any owner or editor of a project could store any
-- object under <project>/<job>/ in acs-design-files, the manifest.json of a
-- design included. A copy finds a manifest there complete and the reads trust
-- the hashes it lists, so a member who did not run the design could have its
-- files served from objects they chose.
--
-- The designer's own names (its deliverables by provider file id, and
-- manifest.json) are now stored only by the member who ran that job: its row
-- in acs_workspace_jobs, of this project, is theirs. That member is the only
-- one who copies them (acs_designer_workspace.mirror runs with the token of the
-- member whose job row it read, and a job row is readable by its creator only).
-- The photoreal names of 20261130210000_acs_photoreal_album_video.sql
-- (capture, render, video.mp4) stay as they were: any owner or editor. Reads
-- and deletes are unchanged.

drop policy if exists acs_design_file_objects_insert on storage.objects;
create policy acs_design_file_objects_insert on storage.objects for insert to authenticated
with check (bucket_id = 'acs-design-files'
  and name ~ '^[0-9a-f-]{36}/[0-9a-f-]{36}/([A-Za-z0-9_-]+|manifest\.json|video\.mp4)$'
  and exists (select 1 from public.acs_project_members m
    where m.project_id::text = (storage.foldername(name))[1] and m.user_id = (select auth.uid())
    and m.role in ('owner','editor'))
  and (name ~ '/(capture|render|video\.mp4)$'
    or exists (select 1 from public.acs_workspace_jobs j
      where j.id::text = (storage.foldername(name))[2] and j.project_id::text = (storage.foldername(name))[1]
      and j.created_by = (select auth.uid()))));
