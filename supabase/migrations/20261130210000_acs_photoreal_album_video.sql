-- «ألبوم صور واقعية» and «جولة فيديو» (owner 2026-11-30, acs_photoreal) on the
-- renders of 20261130180000_acs_photoreal_renders.sql.
--
-- A row is now one of three kinds:
--
--   image       one photoreal still of the owner's view (as before; the default)
--   album_item  one of an album's six views: album_id groups them, album_index
--               0-5 orders them (0 is the first, sent first and the reference of
--               the other five), view_name says which view it is
--   video       a Kling clip of duration_s 5 or 10 seconds made from a finished
--               still of the project (source_render_id), optionally ending on a
--               second one (end_render_id); stored as <project>/<render>/video.mp4
--               and it has no capture of its own
--
-- One job runs per project, an album being one job: its views run together and
-- nothing else runs beside them (acs_photoreal_one_job replaces the unique index
-- acs_photoreal_renders_one_running and refuses with the same name). A later
-- view joins its album only for the member who opened it, with the album's time
-- of day and view source, within 10 minutes. A video starts only from a finished
-- still of the same project. RLS, the columns a member may write and the
-- write-once request id are as before; the new columns are written once, at
-- insert.
--
-- acs_photoreal_usage counts the caller's images, albums (one per album with a
-- view that did not fail) and videos of the last 24 hours that did not fail, and
-- the price of every kind together for the day's cap. acs_photoreal_release_stale
-- frees an album's views after 25 minutes (they may wait 10 for the first, then
-- run 10), everything else after 15.
--
-- Storage: the private bucket acs-design-files takes video/mp4 (its 40 MiB limit
-- covers a 10-second clip), and a member may write <project>/<render>/video.mp4
-- besides the names it took before.

alter table public.acs_photoreal_renders
  add column if not exists kind text not null default 'image',
  add column if not exists album_id uuid,
  add column if not exists album_index smallint,
  add column if not exists view_name text,
  add column if not exists duration_s smallint,
  add column if not exists source_render_id uuid,
  add column if not exists end_render_id uuid;
alter table public.acs_photoreal_renders alter column capture_path drop not null;

alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_kind;
alter table public.acs_photoreal_renders add constraint acs_photoreal_kind
  check (kind in ('image','album_item','video'));
alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_capture_path;
alter table public.acs_photoreal_renders add constraint acs_photoreal_capture_path
  check ((kind = 'video' and capture_path is null)
         or (kind <> 'video' and capture_path = project_id::text || '/' || id::text || '/capture'));
alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_result_path;
alter table public.acs_photoreal_renders add constraint acs_photoreal_result_path
  check (result_path is null
         or (kind = 'video' and result_path = project_id::text || '/' || id::text || '/video.mp4')
         or (kind <> 'video' and result_path = project_id::text || '/' || id::text || '/render'));
alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_album;
alter table public.acs_photoreal_renders add constraint acs_photoreal_album
  check ((kind = 'album_item') = (album_id is not null)
         and (kind = 'album_item') = (album_index is not null)
         and (kind = 'album_item') = (view_name is not null)
         and (album_index is null or album_index between 0 and 5)
         and (view_name is null or view_name in ('front','rear','pool','aerial','living','entrance')));
alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_video;
alter table public.acs_photoreal_renders add constraint acs_photoreal_video
  check ((kind = 'video') = (duration_s is not null)
         and (kind = 'video') = (source_render_id is not null)
         and (duration_s is null or duration_s in (5, 10))
         and (end_render_id is null or (kind = 'video' and end_render_id <> source_render_id)));
-- A video's stills are renders of the same project.
alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_video_source;
alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_video_end;
alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_renders_project_render;
alter table public.acs_photoreal_renders add constraint acs_photoreal_renders_project_render unique (project_id, id);
alter table public.acs_photoreal_renders add constraint acs_photoreal_video_source
  foreign key (project_id, source_render_id) references public.acs_photoreal_renders(project_id, id);
alter table public.acs_photoreal_renders add constraint acs_photoreal_video_end
  foreign key (project_id, end_render_id) references public.acs_photoreal_renders(project_id, id);
-- One view per place in an album, and an album id is opened once.
create unique index if not exists acs_photoreal_album_views
  on public.acs_photoreal_renders (album_id, album_index) where album_id is not null;
create index if not exists acs_photoreal_renders_album on public.acs_photoreal_renders(project_id, album_id)
  where album_id is not null;

grant insert (kind, album_id, album_index, view_name, duration_s, source_render_id, end_render_id)
  on public.acs_photoreal_renders to authenticated;

drop policy if exists acs_photoreal_render_insert on public.acs_photoreal_renders;
create policy acs_photoreal_render_insert on public.acs_photoreal_renders for insert to authenticated
  with check (created_by = (select auth.uid()) and state = 'RUNNING' and fal_request_id is null
    and submitted_at is null and result_path is null and error_code is null and finished_at is null
    and exists (select 1 from public.acs_project_members m
      where m.project_id = acs_photoreal_renders.project_id and m.user_id = (select auth.uid())
      and m.role in ('owner','editor'))
    -- a later view joins the album its own member opened, as it was opened, within 10 minutes
    and (acs_photoreal_renders.kind <> 'album_item' or acs_photoreal_renders.album_index = 0
      or exists (select 1 from public.acs_photoreal_renders l
        where l.project_id = acs_photoreal_renders.project_id and l.album_id = acs_photoreal_renders.album_id
        and l.album_index = 0 and l.created_by = (select auth.uid())
        and l.lighting = acs_photoreal_renders.lighting and l.view_source = acs_photoreal_renders.view_source
        and l.created_at > now() - interval '10 minutes'))
    -- a video starts from finished stills
    and (acs_photoreal_renders.kind <> 'video'
      or (exists (select 1 from public.acs_photoreal_renders s
            where s.project_id = acs_photoreal_renders.project_id and s.id = acs_photoreal_renders.source_render_id
            and s.state = 'SUCCEEDED' and s.kind <> 'video')
          and (acs_photoreal_renders.end_render_id is null
            or exists (select 1 from public.acs_photoreal_renders e
              where e.project_id = acs_photoreal_renders.project_id and e.id = acs_photoreal_renders.end_render_id
              and e.state = 'SUCCEEDED' and e.kind <> 'video')))));

-- One job per project: every RUNNING row of a project belongs to the same album,
-- or there is only one. Serialised per project, so two starts cannot both pass.
drop index if exists public.acs_photoreal_renders_one_running;
create or replace function acs_private.acs_photoreal_one_job()
returns trigger language plpgsql security definer
set search_path = pg_catalog, public, pg_temp
as $$
begin
  if new.state = 'RUNNING' then
    perform pg_advisory_xact_lock(hashtextextended('acs_photoreal_one_job:' || new.project_id::text, 0));
    if exists (select 1 from public.acs_photoreal_renders r
               where r.project_id = new.project_id and r.state = 'RUNNING' and r.id <> new.id
               and (new.album_id is null or r.album_id is distinct from new.album_id)) then
      raise exception using errcode = 'unique_violation', constraint = 'acs_photoreal_renders_one_running',
        message = 'acs_photoreal_renders_one_running: another photoreal job is running for this project';
    end if;
  end if;
  return new;
end $$;
revoke all on function acs_private.acs_photoreal_one_job() from public, anon, authenticated;
drop trigger if exists acs_photoreal_one_job on public.acs_photoreal_renders;
create trigger acs_photoreal_one_job before insert or update of state on public.acs_photoreal_renders
  for each row execute function acs_private.acs_photoreal_one_job();

-- The counts of the limits, for the signed-in caller: numbers only, no row.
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
                where r.created_by = uid and r.created_at > now() - interval '24 hours' and r.state <> 'FAILED'
                and r.kind = 'image'),
    'albums', (select count(distinct r.album_id) from public.acs_photoreal_renders r
               where r.created_by = uid and r.created_at > now() - interval '24 hours' and r.state <> 'FAILED'
               and r.kind = 'album_item'),
    'videos', (select count(*) from public.acs_photoreal_renders r
               where r.created_by = uid and r.created_at > now() - interval '24 hours' and r.state <> 'FAILED'
               and r.kind = 'video'),
    'spend_usd', (select coalesce(sum(r.unit_price_usd), 0) from public.acs_photoreal_renders r
                  where r.created_at > now() - interval '24 hours'
                  and not (r.created_by = any(coalesce(p_exclude, '{}'::uuid[])))
                  and not (r.state = 'FAILED' and r.fal_request_id is null)));
end $$;
revoke all on function public.acs_photoreal_usage(uuid[]) from public, anon;
grant execute on function public.acs_photoreal_usage(uuid[]) to authenticated;

-- A job no server can still finish no longer holds the project.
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
   where project_id = p_project and state = 'RUNNING'
     and created_at < now() - case when kind = 'album_item' then interval '25 minutes' else interval '15 minutes' end;
  get diagnostics released = row_count;
  return released;
end $$;
revoke all on function public.acs_photoreal_release_stale(uuid) from public, anon;
grant execute on function public.acs_photoreal_release_stale(uuid) to authenticated;

-- The private bucket takes the MP4; a member writes <project>/<render>/video.mp4.
update storage.buckets set allowed_mime_types = allowed_mime_types || array['video/mp4']
 where id = 'acs-design-files' and allowed_mime_types is not null
   and not ('video/mp4' = any(allowed_mime_types));

drop policy if exists acs_design_file_objects_insert on storage.objects;
create policy acs_design_file_objects_insert on storage.objects for insert to authenticated
with check (bucket_id = 'acs-design-files'
  and name ~ '^[0-9a-f-]{36}/[0-9a-f-]{36}/([A-Za-z0-9_-]+|manifest\.json|video\.mp4)$'
  and exists (select 1 from public.acs_project_members m
    where m.project_id::text = (storage.foldername(name))[1] and m.user_id = (select auth.uid())
    and m.role in ('owner','editor')));
