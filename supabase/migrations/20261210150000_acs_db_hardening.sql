-- ACS 2026-12-10, audit DB-10 and SEC-AUTHZ-09: three small hardenings.
--
-- 1. acs_projects(owner_id) has an index. Every "my projects" read and the
--    daily project cap (20261209200000_acs_daily_caps.sql) filter by owner.
-- 2. A member can no longer write acs_plan_handoffs. No page or server code
--    writes that table; a member keeps reading it.
-- 3. A table, sequence or function that a later migration creates in schema
--    public (as role postgres) is no longer open to anon or authenticated by
--    default. Supabase's own role keeps its defaults; ACS creates nothing as
--    that role. Every ACS migration already revokes and grants by hand; this
--    stops a future one that forgets from opening a table to every visitor.
--    A function still gets PostgreSQL's
--    own EXECUTE for PUBLIC, which is not schema-specific: every ACS migration
--    revokes it by hand ("revoke all on function ... from public"), and a new
--    one must too. Changing that global default would also strip it from
--    functions of extensions enabled later.
--
-- Left for after launch (KNOWN-ISSUES KI-39): writes to jobs, revisions and
-- approvals through server-signed functions (SEC-AUTHZ-02, DB-04), the
-- policies' (select auth.uid()) rewrite and acs_release_stale_job's move to
-- acs_private (DB-10).

create index if not exists acs_projects_owner_id_idx on public.acs_projects (owner_id);

revoke insert, update, delete on table public.acs_plan_handoffs from anon, authenticated;

alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;
alter default privileges in schema public revoke all on functions from anon, authenticated;
