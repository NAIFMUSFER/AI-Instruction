-- The cost ledger of the AI photoreal renders (acs_photoreal: images, album
-- views, video tours) after review round 5 (findings #4, #18, #19, #15), on the
-- table of 20261130180000_acs_photoreal_renders.sql and
-- 20261130210000_acs_photoreal_album_video.sql.
--
-- #4  Members wrote the rows themselves (insert with a price of their choice,
--     update of the state and fal's request id), and the day's cap summed every
--     account's rows, so one account could write priced rows and close the
--     service for everyone. Members now only read the rows (the project's
--     gallery); the server records and advances a render through the SECURITY
--     DEFINER functions below, with the signed-in member's own token (no
--     service key): acs_photoreal_begin writes a RUNNING row whose model and
--     price come from acs_private.acs_photoreal_settings, for an owner or
--     editor of the project, and refuses past the limits; acs_photoreal_record
--     moves the starter's own row only along RUNNING -> SUCCEEDED | FAILED |
--     UNCERTAIN and UNCERTAIN -> SUCCEEDED | FAILED, fal's request id written
--     once and on one render only. These functions are the server's path, but a
--     member's token can call them too; what that buys is bounded: the price is
--     the real one, the moves are the real ones, and in the spend the cap is
--     checked against no account counts for more than its own day's allowance
--     (the server's per-account limits, which it passes), so an account weighs
--     on the shared cap no more than one that used its whole allowance. Nor does
--     it get anything sent: the server sends only the renders it started, and an
--     album's later views only for an album it opened (after a restart, once fal
--     confirms the first view's request id, which no other render may carry).
-- #18 acs_photoreal_usage took the accounts to leave out from the caller and
--     returned every account's spend. It now returns the caller's own counts per
--     kind and nothing else. The platform's spend is computed only inside
--     acs_photoreal_begin (acs_private.acs_photoreal_spend, not executable by
--     members), leaving out the exempt accounts named in the settings, never by
--     the caller; begin answers whether a start fits under the cap, never the sum.
-- #19 A start whose answer from fal was lost (a timeout) was FAILED without a
--     request id, so only the server's memory counted it and a restart forgot
--     it. Such a render is now UNCERTAIN: it was sent and may be charged, so the
--     day's cap counts it (for its 24 hours, like every sent render) while it
--     does not count for the account and does not hold the project. It settles
--     with fal's answer when the server learns its request id (SUCCEEDED, or
--     FAILED with the id), or after 30 minutes (acs_photoreal_release_stale:
--     FAILED, still counted, because it was sent). A FAILED render is left out of
--     the cap only when it was never sent: no request id and no time it was sent.
--     A render still RUNNING past its deadline without a request id becomes
--     UNCERTAIN for the same reason (the server may have sent it and died).
-- #15 The project's deletion (acs_private.acs_project_delete_check, used by
--     acs_project_delete_prepare and acs_delete_project) proceeded while a render
--     ran, and its follower kept paying for a result with nowhere to go. It now
--     refuses (ACS_PROJECT_BUSY, its Arabic hint naming the render) while an
--     image, album view or video is RUNNING within its deadline (15 minutes; an
--     album's views 25) or UNCERTAIN within 30 minutes.
--
-- Deployment: the server of 4ef0ed8 writes the table directly and calls
-- acs_photoreal_usage(p_exclude); after this migration those calls are refused,
-- so its photoreal starts are refused (nothing written, nothing sent to fal)
-- until the matching server code is deployed. The rest of the site is unchanged.
--
-- The settings row (one row): the models and prices must match acs_photoreal.MODEL
-- and VIDEO_MODEL; exempt_accounts lists the accounts named in the server's
-- ACS_DESIGNER_USER_IDS (the owner, QA) whose renders the shared cap leaves out.
-- Change them with SQL as the database owner, e.g.
--   update acs_private.acs_photoreal_settings set exempt_accounts = array['<uuid>']::uuid[];

-- ── 1. The server's configuration, held by the database ─────────────────────
create table if not exists acs_private.acs_photoreal_settings (
  id boolean primary key default true check (id),
  image_model text not null check (image_model ~ '^[a-z0-9][a-z0-9./-]{0,119}$'),
  image_price_usd numeric(8,4) not null check (image_price_usd >= 0 and image_price_usd <= 5),
  video_model text not null check (video_model ~ '^[a-z0-9][a-z0-9./-]{0,119}$'),
  video_usd_per_second numeric(8,4) not null check (video_usd_per_second >= 0 and video_usd_per_second <= 0.5),
  exempt_accounts uuid[] not null default '{}'
);
alter table acs_private.acs_photoreal_settings enable row level security;
revoke all on table acs_private.acs_photoreal_settings from public, anon, authenticated;
insert into acs_private.acs_photoreal_settings(id, image_model, image_price_usd, video_model, video_usd_per_second)
values (true, 'fal-ai/nano-banana-2/edit', 0.08, 'fal-ai/kling-video/v2.6/pro/image-to-video', 0.07)
on conflict (id) do nothing;

-- ── 2. UNCERTAIN: sent, fal's answer lost ───────────────────────────────────
alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_renders_state_check;
alter table public.acs_photoreal_renders add constraint acs_photoreal_renders_state_check
  check (state in ('RUNNING','UNCERTAIN','SUCCEEDED','FAILED'));
alter table public.acs_photoreal_renders drop constraint if exists acs_photoreal_uncertain;
alter table public.acs_photoreal_renders add constraint acs_photoreal_uncertain
  check (state <> 'UNCERTAIN' or (submitted_at is not null and finished_at is not null));
create index if not exists acs_photoreal_renders_open
  on public.acs_photoreal_renders(project_id) where state in ('RUNNING','UNCERTAIN');
-- One fal request belongs to one render (acs_photoreal_record refuses an id
-- already recorded on another row): after a restart the server trusts an
-- album's first view by its request id, so an id cannot be copied onto another.
create index if not exists acs_photoreal_renders_request
  on public.acs_photoreal_renders(fal_request_id) where fal_request_id is not null;

-- ── 3. Members read the rows; only the functions below write them ──────────
-- Revoking the table privileges revokes the column grants of 20261130180000 and
-- 20261130210000 with them.
revoke all on table public.acs_photoreal_renders from public, anon, authenticated;
grant select on table public.acs_photoreal_renders to authenticated;
drop policy if exists acs_photoreal_render_insert on public.acs_photoreal_renders;
drop policy if exists acs_photoreal_render_update on public.acs_photoreal_renders;
-- acs_photoreal_render_read stays: members of the project read its renders.

-- ── 4. The counts ───────────────────────────────────────────────────────────
-- An account's jobs of one kind in the last 24 hours that hold its allowance:
-- running or finished (a failed or uncertain one is not counted for it). An
-- album counts once.
create or replace function acs_private.acs_photoreal_own(p_account uuid, p_kind text)
returns integer language sql stable security definer
set search_path = pg_catalog, public, pg_temp
as $$
  select case p_kind
    when 'album' then (select count(distinct r.album_id)::integer from public.acs_photoreal_renders r
                       where r.created_by = p_account and r.kind = 'album_item'
                       and r.created_at > now() - interval '24 hours' and r.state in ('RUNNING','SUCCEEDED'))
    else (select count(*)::integer from public.acs_photoreal_renders r
          where r.created_by = p_account and r.kind = p_kind
          and r.created_at > now() - interval '24 hours' and r.state in ('RUNNING','SUCCEEDED'))
  end
$$;
revoke all on function acs_private.acs_photoreal_own(uuid, text) from public, anon, authenticated;

-- The platform's spend for the day's cap: every render of the last 24 hours that
-- was or may have been sent (all but a FAILED one never sent), except the exempt
-- accounts of the settings. Each account counts, per kind, for at most its
-- allowance (p_images images, p_albums albums of six, p_videos videos of ten
-- seconds at today's prices); null: not bounded. Server-only: called by
-- acs_photoreal_begin, never granted to a member.
create or replace function acs_private.acs_photoreal_spend(p_images integer, p_albums integer, p_videos integer)
returns numeric language sql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
  with cfg as (select * from acs_private.acs_photoreal_settings where id),
  counted as (
    select r.created_by, r.kind, sum(r.unit_price_usd) as spent
    from public.acs_photoreal_renders r, cfg
    where r.created_at > now() - interval '24 hours'
      and not (r.state = 'FAILED' and r.fal_request_id is null and r.submitted_at is null)
      and (r.created_by is null or not (r.created_by = any(cfg.exempt_accounts)))
    group by r.created_by, r.kind
  )
  select coalesce(sum(least(c.spent, case c.kind
           when 'image' then p_images * cfg.image_price_usd
           when 'album_item' then p_albums * 6 * cfg.image_price_usd
           else p_videos * 10 * cfg.video_usd_per_second end)), 0)
  from counted c, cfg
$$;
revoke all on function acs_private.acs_photoreal_spend(integer, integer, integer) from public, anon, authenticated;

-- The caller's own counts of the day, per kind: numbers only, no spend.
drop function if exists public.acs_photoreal_usage(uuid[]);
create or replace function public.acs_photoreal_usage()
returns jsonb language plpgsql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  uid uuid := auth.uid();
begin
  if uid is null then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  return jsonb_build_object('account', acs_private.acs_photoreal_own(uid, 'image'),
                            'albums', acs_private.acs_photoreal_own(uid, 'album'),
                            'videos', acs_private.acs_photoreal_own(uid, 'video'));
end $$;
revoke all on function public.acs_photoreal_usage() from public, anon;
grant execute on function public.acs_photoreal_usage() to authenticated;

-- ── 5. Starting a render ────────────────────────────────────────────────────
-- p_kind 'image' | 'album_item' | 'video'. An album's first view (index 0) opens
-- it; a later view joins the album its own member opened within 10 minutes and
-- takes its time of day, view source and revision; a video starts from a
-- finished still of the project (and may end on another) and takes its time of
-- day and source. The server's limits: p_limit, the caller's allowance of this
-- kind (an album's later views are held by its first); p_cap_usd, the day's cap
-- (null: the caller is exempt, or not checked); p_images / p_albums / p_videos,
-- every account's allowance, for the spend. Returns {"created", "render"} or
-- {"refused": code}; the same render sent again returns it unchanged.
create or replace function public.acs_photoreal_begin(
  p_project uuid, p_render uuid, p_kind text,
  p_lighting text default null, p_view_source text default null, p_revision text default null,
  p_album uuid default null, p_album_index integer default null, p_view_name text default null,
  p_duration integer default null, p_source uuid default null, p_end uuid default null,
  p_limit integer default null, p_cap_usd numeric default null,
  p_images integer default null, p_albums integer default null, p_videos integer default null)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  uid uuid := auth.uid();
  cfg acs_private.acs_photoreal_settings%rowtype;
  found_row public.acs_photoreal_renders%rowtype;
  lead public.acs_photoreal_renders%rowtype;
  src public.acs_photoreal_renders%rowtype;
  fin public.acs_photoreal_renders%rowtype;
  made public.acs_photoreal_renders%rowtype;
  lighting text := p_lighting;
  view_source text := p_view_source;
  revision text := p_revision;
  price numeric;
  held numeric;
  model text;
  allowance text;
begin
  if uid is null or p_project is null
     or not acs_private.acs_has_project_role(p_project, array['owner','editor']) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  if p_render is null or p_kind is null or p_kind not in ('image','album_item','video')
     or coalesce(p_limit, 0) < 0 or coalesce(p_cap_usd, 0) < 0 or coalesce(p_images, 0) < 0
     or coalesce(p_albums, 0) < 0 or coalesce(p_videos, 0) < 0 then
    return jsonb_build_object('refused', 'PHOTOREAL_INVALID');
  end if;
  -- One start at a time on the platform: the limits and the cap are read and
  -- the row written together.
  perform pg_advisory_xact_lock(hashtextextended('acs_photoreal_begin', 0));
  select * into found_row from public.acs_photoreal_renders where id = p_render;
  if found then
    if found_row.project_id <> p_project then
      return jsonb_build_object('refused', 'PHOTOREAL_INVALID');
    end if;
    return jsonb_build_object('created', false, 'render', to_jsonb(found_row));
  end if;
  select * into strict cfg from acs_private.acs_photoreal_settings where id;

  if p_kind = 'image' then
    if p_album is not null or p_album_index is not null or p_view_name is not null or p_duration is not null
       or p_source is not null or p_end is not null then
      return jsonb_build_object('refused', 'PHOTOREAL_INVALID');
    end if;
  elsif p_kind = 'album_item' then
    if p_album is null or p_album = p_render or p_album_index is null or p_album_index not between 0 and 5
       or p_view_name is null or p_view_name not in ('front','rear','pool','aerial','living','entrance')
       or p_duration is not null or p_source is not null or p_end is not null then
      return jsonb_build_object('refused', 'PHOTOREAL_INVALID');
    end if;
    if p_album_index = 0 then
      if exists (select 1 from public.acs_photoreal_renders r where r.album_id = p_album) then
        return jsonb_build_object('refused', 'PHOTOREAL_INVALID');           -- an album id is opened once
      end if;
    else
      select * into lead from public.acs_photoreal_renders r
       where r.project_id = p_project and r.album_id = p_album and r.album_index = 0;
      if not found or lead.created_by is distinct from uid then
        return jsonb_build_object('refused', 'PHOTOREAL_INVALID');
      end if;
      if lead.created_at <= now() - interval '10 minutes' then
        return jsonb_build_object('refused', 'PHOTOREAL_ALBUM_CLOSED');
      end if;
      if exists (select 1 from public.acs_photoreal_renders r
                 where r.album_id = p_album and r.album_index = p_album_index) then
        return jsonb_build_object('refused', 'PHOTOREAL_INVALID');
      end if;
      lighting := lead.lighting;
      view_source := lead.view_source;
      revision := lead.revision_id;
    end if;
  else
    if p_album is not null or p_album_index is not null or p_view_name is not null
       or p_duration is null or p_duration not in (5, 10) or p_source is null
       or p_source = p_render or p_end = p_render or p_end = p_source then
      return jsonb_build_object('refused', 'PHOTOREAL_INVALID');
    end if;
    select * into src from public.acs_photoreal_renders r
     where r.project_id = p_project and r.id = p_source and r.state = 'SUCCEEDED' and r.kind <> 'video'
       and r.result_path = p_project::text || '/' || p_source::text || '/render';
    if not found then
      return jsonb_build_object('refused', 'PHOTOREAL_SOURCE_INVALID');
    end if;
    if p_end is not null then
      select * into fin from public.acs_photoreal_renders r
       where r.project_id = p_project and r.id = p_end and r.state = 'SUCCEEDED' and r.kind <> 'video'
         and r.result_path = p_project::text || '/' || p_end::text || '/render';
      if not found then
        return jsonb_build_object('refused', 'PHOTOREAL_SOURCE_INVALID');
      end if;
    end if;
    lighting := src.lighting;
    view_source := src.view_source;
    revision := src.revision_id;
  end if;
  if lighting is null or lighting not in ('day','sunset','night')
     or view_source is null or view_source not in ('approved','designer') then
    return jsonb_build_object('refused', 'PHOTOREAL_INVALID');
  end if;
  if revision is not null and not exists (select 1 from public.acs_plan_revisions v
                                          where v.project_id = p_project and v.revision_id = revision) then
    return jsonb_build_object('refused', 'PHOTOREAL_INVALID');
  end if;

  -- One job per project (an album's views being one); the trigger
  -- acs_photoreal_one_job refuses the same under concurrency.
  if exists (select 1 from public.acs_photoreal_renders r
             where r.project_id = p_project and r.state = 'RUNNING'
             and (p_kind <> 'album_item' or r.album_id is distinct from p_album)) then
    return jsonb_build_object('refused', 'PHOTOREAL_IN_PROGRESS');
  end if;

  if p_kind = 'video' then
    price := round(p_duration * cfg.video_usd_per_second, 4);
    model := cfg.video_model;
    held := price;
    allowance := 'video';
  else
    price := cfg.image_price_usd;
    model := cfg.image_model;
    held := case when p_kind = 'album_item' then 6 * price else price end;
    allowance := case when p_kind = 'album_item' then 'album' else 'image' end;
  end if;
  -- The limits, once per job: an album's later views were held by its first.
  if not (p_kind = 'album_item' and p_album_index > 0) then
    if p_limit is not null and acs_private.acs_photoreal_own(uid, allowance) >= p_limit then
      return jsonb_build_object('refused', case allowance when 'album' then 'PHOTOREAL_ALBUM_DAILY_LIMIT'
                                                          when 'video' then 'PHOTOREAL_VIDEO_DAILY_LIMIT'
                                                          else 'PHOTOREAL_ACCOUNT_DAILY_LIMIT' end);
    end if;
    if p_cap_usd is not null
       and acs_private.acs_photoreal_spend(p_images, p_albums, p_videos) + held > p_cap_usd + 0.000000001 then
      return jsonb_build_object('refused', 'PHOTOREAL_DAILY_CAP_REACHED');
    end if;
  end if;

  insert into public.acs_photoreal_renders(id, project_id, revision_id, created_by, model, unit_price_usd, lighting,
                                           view_source, state, capture_path, kind, album_id, album_index, view_name,
                                           duration_s, source_render_id, end_render_id)
  values (p_render, p_project, revision, uid, model, price, lighting, view_source, 'RUNNING',
          case when p_kind = 'video' then null else p_project::text || '/' || p_render::text || '/capture' end,
          p_kind, p_album, p_album_index, p_view_name, p_duration, p_source, p_end)
  returning * into made;
  return jsonb_build_object('created', true, 'render', to_jsonb(made));
end $$;
revoke all on function public.acs_photoreal_begin(uuid, uuid, text, text, text, text, uuid, integer, text, integer,
                                                   uuid, uuid, integer, numeric, integer, integer, integer)
  from public, anon;
grant execute on function public.acs_photoreal_begin(uuid, uuid, text, text, text, text, uuid, integer, text, integer,
                                                      uuid, uuid, integer, numeric, integer, integer, integer)
  to authenticated;

-- ── 6. Moving a render on ───────────────────────────────────────────────────
-- The member who started a render (still an owner or editor) records:
--   submitted   fal took it: its request id (written once, and carried by no
--               other render); the state stays
--   uncertain   RUNNING without a request id -> UNCERTAIN: sent, fal's answer lost
--   succeeded   -> SUCCEEDED with the stored result (<project>/<render>/render or
--               video.mp4, named here) and a request id (the row's or p_request_id)
--   failed      -> FAILED with p_error_code; from UNCERTAIN only with a request id
--               (fal's answer); from RUNNING without one: never sent, not counted
-- Returns the row as written, or null when the move does not apply (not this
-- member's render, or not in a state it moves from).
create or replace function public.acs_photoreal_record(p_project uuid, p_render uuid, p_event text,
                                                       p_request_id text default null, p_error_code text default null)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  uid uuid := auth.uid();
  r public.acs_photoreal_renders%rowtype;
  request text;
begin
  if uid is null or p_project is null
     or not acs_private.acs_has_project_role(p_project, array['owner','editor']) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  if p_event is null or p_event not in ('submitted','uncertain','succeeded','failed')
     or (p_request_id is not null and p_request_id !~ '^[A-Za-z0-9-]{8,80}$')
     or (p_error_code is not null and p_error_code !~ '^[A-Z][A-Z_]{0,79}$') then
    raise exception using errcode = 'P0001', message = 'ACS_PHOTOREAL_INVALID';
  end if;
  select * into r from public.acs_photoreal_renders
   where id = p_render and project_id = p_project for update;
  if not found or r.created_by is distinct from uid or r.state not in ('RUNNING','UNCERTAIN') then
    return null;
  end if;
  if r.fal_request_id is not null and p_request_id is not null and p_request_id <> r.fal_request_id then
    return null;                                    -- fal's request id is written once
  end if;
  if r.fal_request_id is null and p_request_id is not null
     and exists (select 1 from public.acs_photoreal_renders o
                 where o.fal_request_id = p_request_id and o.id <> r.id) then
    return null;                                    -- one fal request, one render
  end if;
  request := coalesce(r.fal_request_id, p_request_id);
  if p_event = 'submitted' then
    if p_request_id is null then
      return null;
    end if;
    update public.acs_photoreal_renders
       set fal_request_id = request, submitted_at = coalesce(submitted_at, now())
     where id = r.id returning * into r;
  elsif p_event = 'uncertain' then
    if r.state <> 'RUNNING' or request is not null then
      return null;
    end if;
    update public.acs_photoreal_renders
       set state = 'UNCERTAIN', error_code = coalesce(p_error_code, 'PHOTOREAL_TIMEOUT'),
           submitted_at = coalesce(submitted_at, now()), finished_at = now()
     where id = r.id returning * into r;
  elsif p_event = 'succeeded' then
    if request is null then
      return null;
    end if;
    update public.acs_photoreal_renders
       set state = 'SUCCEEDED', fal_request_id = request, submitted_at = coalesce(submitted_at, now()),
           result_path = project_id::text || '/' || id::text || case when kind = 'video' then '/video.mp4' else '/render' end,
           error_code = null, finished_at = now()
     where id = r.id returning * into r;
  else
    if r.state = 'UNCERTAIN' and request is null then
      return null;                                  -- an uncertain render settles with fal's answer
    end if;
    update public.acs_photoreal_renders
       set state = 'FAILED', fal_request_id = request,
           submitted_at = case when request is null then submitted_at else coalesce(submitted_at, now()) end,
           error_code = coalesce(p_error_code, 'PHOTOREAL_FAILED'), finished_at = now()
     where id = r.id returning * into r;
  end if;
  return to_jsonb(r);
end $$;
revoke all on function public.acs_photoreal_record(uuid, uuid, text, text, text) from public, anon;
grant execute on function public.acs_photoreal_record(uuid, uuid, text, text, text) to authenticated;

-- ── 7. Jobs no server can still finish ──────────────────────────────────────
-- A RUNNING render past its deadline (an album's views 25 minutes, the rest 15)
-- no longer holds the project: FAILED as timed out when fal had its request id
-- (counted), UNCERTAIN when it has none (it may have been sent: counted). An
-- UNCERTAIN render settles after 30 minutes: FAILED, still counted. For any
-- owner or editor of the project; returns the RUNNING renders released.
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
     set state = case when fal_request_id is null then 'UNCERTAIN' else 'FAILED' end,
         error_code = 'PHOTOREAL_TIMEOUT', finished_at = now(),
         submitted_at = case when fal_request_id is null then coalesce(submitted_at, now()) else submitted_at end
   where project_id = p_project and state = 'RUNNING'
     and created_at < now() - case when kind = 'album_item' then interval '25 minutes' else interval '15 minutes' end;
  get diagnostics released = row_count;
  update public.acs_photoreal_renders
     set state = 'FAILED'
   where project_id = p_project and state = 'UNCERTAIN' and created_at < now() - interval '30 minutes';
  return released;
end $$;
revoke all on function public.acs_photoreal_release_stale(uuid) from public, anon;
grant execute on function public.acs_photoreal_release_stale(uuid) to authenticated;

-- ── 8. A project is not deleted under a running render (#15) ────────────────
-- As 20261129104749 (owner only; never while a workspace job runs), and never
-- while a photoreal image, album view or video is RUNNING within its deadline or
-- UNCERTAIN within 30 minutes. The message is the one the server already maps
-- (ACS_PROJECT_BUSY); the hint says it in Arabic of the render.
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
  if exists (select 1 from public.acs_photoreal_renders r
             where r.project_id = p_project
             and ((r.state = 'RUNNING' and r.created_at >= now() - case when r.kind = 'album_item'
                                                                     then interval '25 minutes'
                                                                     else interval '15 minutes' end)
               or (r.state = 'UNCERTAIN' and r.created_at >= now() - interval '30 minutes'))) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_BUSY', detail = 'ACS_PHOTOREAL_RUNNING',
      hint = 'توجد صور واقعية أو جولة فيديو قيد الإعداد لهذا المشروع. انتظر حتى تكتمل ثم احذفه؛ لم يُحذف شيء.';
  end if;
end $$;
revoke all on function acs_private.acs_project_delete_check(uuid) from public, anon, authenticated;
