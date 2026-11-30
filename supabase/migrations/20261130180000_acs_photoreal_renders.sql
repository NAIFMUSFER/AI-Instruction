-- AI photoreal stills of a project's 3D view (owner 2026-11-30, acs_photoreal).
--
-- One row per render: the project, the revision the view showed when known, the
-- account, the model and its unit price at the time, fal's request id, the
-- state, the times and the stored objects. The capture and the result live in
-- the project's private bucket acs-design-files (20261129192814) as
--
--   <project>/<render>/capture   the PNG of the view the owner placed
--   <project>/<render>/render    the image fal returned
--
-- so its policies (members read; owners and editors write; nothing replaced)
-- and the project's deletion (acs_project_delete_prepare lists every object
-- under <project>/ in that bucket) cover them with no change. A render is a
-- presentation image only: never an engineering deliverable, never read back
-- into the model.
--
-- Members of the project read the rows. The member who starts a render writes
-- its row, RUNNING, with only the columns below, and updates it while it runs
-- (the server, with that member's own token); nobody deletes one, and the
-- request id and the time it was sent are written once. One render runs per
-- project (acs_photoreal_renders_one_running). acs_photoreal_usage counts, for
-- the limits: the caller's renders of the last 24 hours that did not fail
-- (5 a day), and the price of every account's renders of the last 24 hours
-- except the exempt accounts named by the server and renders fal never took
-- (failed without a request id) (USD 10 a day). The server also keeps its own
-- count of what it sent, so rewriting rows cannot lower either count.
-- acs_photoreal_release_stale fails a render still RUNNING after 15 minutes
-- (the server closes one at 10), for any owner or editor of the project.

create table if not exists public.acs_photoreal_renders (
  id uuid primary key,
  project_id uuid not null references public.acs_projects(id) on delete cascade,
  revision_id text,
  created_by uuid not null default auth.uid() references auth.users(id),
  model text not null check (model ~ '^[a-z0-9][a-z0-9./-]{0,119}$'),
  unit_price_usd numeric(8,4) not null check (unit_price_usd >= 0 and unit_price_usd <= 5),
  lighting text not null check (lighting in ('day','sunset','night')),
  view_source text not null check (view_source in ('approved','designer')),
  state text not null default 'RUNNING' check (state in ('RUNNING','SUCCEEDED','FAILED')),
  fal_request_id text check (fal_request_id ~ '^[A-Za-z0-9-]{8,80}$'),
  capture_path text not null,
  result_path text,
  error_code text check (length(error_code) <= 80),
  created_at timestamptz not null default now(),
  submitted_at timestamptz,
  finished_at timestamptz,
  foreign key (project_id, revision_id) references public.acs_plan_revisions(project_id, revision_id),
  constraint acs_photoreal_capture_path check (capture_path = project_id::text || '/' || id::text || '/capture'),
  constraint acs_photoreal_result_path check (result_path is null
                                              or result_path = project_id::text || '/' || id::text || '/render'),
  constraint acs_photoreal_succeeded check (state <> 'SUCCEEDED'
                                            or (result_path is not null and fal_request_id is not null))
);

alter table public.acs_photoreal_renders enable row level security;
revoke all on public.acs_photoreal_renders from public, anon, authenticated;
grant select on public.acs_photoreal_renders to authenticated;
-- created_by, state and created_at come from their defaults: a member cannot
-- back-date a render or write one already finished.
grant insert (id, project_id, revision_id, model, unit_price_usd, lighting, view_source, capture_path)
  on public.acs_photoreal_renders to authenticated;
grant update (state, fal_request_id, submitted_at, result_path, error_code, finished_at)
  on public.acs_photoreal_renders to authenticated;

drop policy if exists acs_photoreal_render_read on public.acs_photoreal_renders;
create policy acs_photoreal_render_read on public.acs_photoreal_renders for select to authenticated
  using (exists (select 1 from public.acs_project_members m
    where m.project_id = acs_photoreal_renders.project_id and m.user_id = (select auth.uid())
    and m.role in ('owner','editor','viewer')));

drop policy if exists acs_photoreal_render_insert on public.acs_photoreal_renders;
create policy acs_photoreal_render_insert on public.acs_photoreal_renders for insert to authenticated
  with check (created_by = (select auth.uid()) and state = 'RUNNING' and fal_request_id is null
    and submitted_at is null and result_path is null and error_code is null and finished_at is null
    and exists (select 1 from public.acs_project_members m
      where m.project_id = acs_photoreal_renders.project_id and m.user_id = (select auth.uid())
      and m.role in ('owner','editor')));

drop policy if exists acs_photoreal_render_update on public.acs_photoreal_renders;
create policy acs_photoreal_render_update on public.acs_photoreal_renders for update to authenticated
  using (created_by = (select auth.uid()) and state = 'RUNNING' and exists (
    select 1 from public.acs_project_members m
    where m.project_id = acs_photoreal_renders.project_id and m.user_id = (select auth.uid())
    and m.role in ('owner','editor')))
  with check (created_by = (select auth.uid()) and exists (
    select 1 from public.acs_project_members m
    where m.project_id = acs_photoreal_renders.project_id and m.user_id = (select auth.uid())
    and m.role in ('owner','editor')));
-- No DELETE policy: a render leaves only with its project.

-- fal's request id and the time it was sent are written once.
create or replace function acs_private.acs_photoreal_write_once()
returns trigger language plpgsql
set search_path = pg_catalog, public, pg_temp
as $$
begin
  if old.fal_request_id is not null and new.fal_request_id is distinct from old.fal_request_id
     or old.submitted_at is not null and new.submitted_at is distinct from old.submitted_at then
    raise exception using errcode = 'P0001', message = 'ACS_PHOTOREAL_WRITE_ONCE';
  end if;
  return new;
end $$;
revoke all on function acs_private.acs_photoreal_write_once() from public, anon, authenticated;
drop trigger if exists acs_photoreal_write_once on public.acs_photoreal_renders;
create trigger acs_photoreal_write_once before update on public.acs_photoreal_renders
  for each row execute function acs_private.acs_photoreal_write_once();

create unique index if not exists acs_photoreal_renders_one_running
  on public.acs_photoreal_renders (project_id) where state = 'RUNNING';
create index if not exists acs_photoreal_renders_project on public.acs_photoreal_renders(project_id, created_at desc);
create index if not exists acs_photoreal_renders_actor on public.acs_photoreal_renders(created_by, created_at desc);
create index if not exists acs_photoreal_renders_day on public.acs_photoreal_renders(created_at);

-- The two counts of the limits, for the signed-in caller: numbers only, no row.
create or replace function public.acs_photoreal_usage(p_exclude uuid[] default '{}')
returns jsonb language plpgsql stable security definer
set search_path = pg_catalog, public, pg_temp
as $$
declare
  uid uuid := auth.uid();
begin
  if uid is null then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  return jsonb_build_object(
    'account', (select count(*) from public.acs_photoreal_renders r
                where r.created_by = uid and r.created_at > now() - interval '24 hours' and r.state <> 'FAILED'),
    'spend_usd', (select coalesce(sum(r.unit_price_usd), 0) from public.acs_photoreal_renders r
                  where r.created_at > now() - interval '24 hours'
                  and not (r.created_by = any(coalesce(p_exclude, '{}'::uuid[])))
                  and not (r.state = 'FAILED' and r.fal_request_id is null)));
end $$;
revoke all on function public.acs_photoreal_usage(uuid[]) from public, anon;
grant execute on function public.acs_photoreal_usage(uuid[]) to authenticated;

-- A render no server can still finish no longer holds the project.
create or replace function public.acs_photoreal_release_stale(p_project uuid)
returns integer language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  released integer;
begin
  if auth.uid() is null
     or not acs_private.acs_has_project_role(p_project, array['owner','editor']) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  update public.acs_photoreal_renders
     set state = 'FAILED', error_code = 'PHOTOREAL_TIMEOUT', finished_at = now()
   where project_id = p_project and state = 'RUNNING' and created_at < now() - interval '15 minutes';
  get diagnostics released = row_count;
  return released;
end $$;
revoke all on function public.acs_photoreal_release_stale(uuid) from public, anon;
grant execute on function public.acs_photoreal_release_stale(uuid) to authenticated;
