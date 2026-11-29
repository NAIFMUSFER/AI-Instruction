-- Audit 2026-11-29 (DB-05): an owner could add any account to their project as
-- editor or viewer without that person's consent, and could insert a project
-- with a chosen id and backdated created_at/updated_at.
--
-- ACS has no sharing feature yet, and the only membership rows are the owners'
-- own (written by the SECURITY DEFINER seed trigger, which needs no client
-- grant). So:
-- - nobody inserts membership rows through the API; an invitation with the
--   invitee's acceptance comes with the sharing feature;
-- - a member who is not the owner may leave a project (delete their own row);
-- - a project is created with its owner and name only; the database sets the
--   id and the times.

revoke insert on public.acs_project_members from authenticated;
drop policy if exists acs_members_insert_owner on public.acs_project_members;

drop policy if exists acs_members_leave on public.acs_project_members;
create policy acs_members_leave on public.acs_project_members
for delete to authenticated
using (user_id = (select auth.uid()) and role <> 'owner');

revoke insert on public.acs_projects from authenticated;
revoke insert (id, created_at, updated_at, head_revision_id, baseline_revision_id) on public.acs_projects from authenticated;
grant insert (owner_id, name) on public.acs_projects to authenticated;
