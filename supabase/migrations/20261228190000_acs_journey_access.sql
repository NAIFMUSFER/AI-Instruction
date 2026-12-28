-- The server records events and runs expiry with the publishable key and a
-- separate writer proof. It never forwards the member's JWT to this RPC.
-- Keep both owner reports for old servers and rollback. Do not grant access
-- to the private expiry helper or to any tables.
revoke execute on function public.acs_journey_record(text, uuid, uuid, jsonb)
  from public, authenticated;
grant execute on function public.acs_journey_record(text, uuid, uuid, jsonb) to anon;

-- Resolve the current account once per statement, keeping each role check
-- and each WITH CHECK predicate intact. Origin: plan_store_v2, subsequently
-- moved to acs_private and amended by membership_consent.
alter policy acs_projects_insert_owner on public.acs_projects
  with check (owner_id = (select auth.uid()));
alter policy acs_projects_update_owner on public.acs_projects
  using (owner_id = (select auth.uid()))
  with check (owner_id = (select auth.uid()));
alter policy acs_members_update_owner on public.acs_project_members
  using (acs_private.acs_is_project_owner(project_id, (select auth.uid())))
  with check (acs_private.acs_is_project_owner(project_id, (select auth.uid())));
alter policy acs_approvals_insert_editor on public.acs_plan_approvals
  with check (approved_by = (select auth.uid())
              and acs_private.acs_has_project_role(project_id, array['owner','editor']));

-- Previously two permissive DELETE policies for the same role were ORed.
-- Preserve both actions in their union: leave as a non-owner, or as the
-- owner remove someone else. Membership mutation triggers still apply.
alter policy acs_members_delete_owner on public.acs_project_members
  using (role <> 'owner' and (
    user_id = (select auth.uid()) or
    (user_id <> (select auth.uid()) and
     acs_private.acs_is_project_owner(project_id, (select auth.uid())))
  ));
drop policy if exists acs_members_leave on public.acs_project_members;
