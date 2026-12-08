-- NOT APPLIED BY THIS BRANCH: the general manager applies it.
--
-- ACS 2026-12-08: first-party journey events (review finding 22). Where people
-- leave the way from a brief to a saved design: five fixed steps, recorded in
-- our own database, no third party.
--
--   brief_started   the first character typed or file attached in the brief
--   preview_shown   the first plan or 3D of the visitor's own design, or the
--                   workspace's first drawing, shown on a page load
--   plan_drawn      a generation ended with a plan (kind quick | designer)
--   saved           a design or version saved, or a version approved
--                   (kind save | approve)
--   failed          a generation, save or upload failed (code = the failure
--                   code the page already had, never its message)
--
-- Each row carries the surface (visitor | workspace) and the browser's random
-- id (crypto.randomUUID, renewed every 30 days). The account is the one the
-- server verified from the session token the request carried, never a value
-- of the body, and the project only when that account is a member of it. No
-- brief, name, file, size, IP address, user agent or referrer is stored.
-- A browser that sends Do Not Track or Global Privacy Control sends nothing.
--
--   acs_private.acs_journey_events   the rows; RLS on, no grant to anon or
--                                    authenticated
--   acs_private.acs_journey_writer   one row: the SHA-256 of the server's
--                                    write key (ACS_JOURNEY_WRITE_KEY)
--   acs_private.acs_journey_expire   deletes rows older than 180 days, a few
--                                    at a time (skipping rows another call holds)
--   public.acs_journey_record        the server's one write
--   public.acs_admin_journey         the owner's page (public/admin/,
--                                    acs_admin): for 7 and 30 days, per
--                                    surface, the distinct ids that reached
--                                    each step, those that reached two steps
--                                    in a row, and the 10 most frequent failure
--                                    codes. Counts only.
--
-- The server holds no service key (20261207120000_acs_admin_page.sql), and a
-- visitor has no session, so the write cannot run as the visitor's own account
-- either. The server calls acs_journey_record with the publishable key (role
-- anon) and its own write key; the function stores rows only when the key's
-- hash matches the one row of acs_journey_writer, so a direct call through
-- PostgREST without the key stores nothing (ACS_JOURNEY_REFUSED). The table
-- itself is no role's but its owner's.
--
-- Old rows: acs_journey_record deletes up to 64 rows older than 180 days on
-- each call, and the owner's report up to 1000 when it is read (the same
-- bounded delete as the rate-limit windows, 20261201120000), so the table
-- keeps about 180 days.
--
-- Deployment: the code ships first. Until this is applied the server's write
-- is answered 404 (PGRST202); the endpoint still answers 204, nothing is kept,
-- and the admin page says to apply this file. After it:
--   1. set ACS_JOURNEY_WRITE_KEY on Render to a random value of 32 to 256
--      characters (for example: openssl rand -hex 32);
--   2. the admin page («رحلة المستخدم») then shows the line to run, with the
--      key's SHA-256 (never the key):
--        insert into acs_private.acs_journey_writer(id, key_sha256) values (true, '<sha256>')
--        on conflict (id) do update set key_sha256 = excluded.key_sha256, updated_at = now();
-- A new key replaces the old one the same way.

-- ── 1. The rows ─────────────────────────────────────────────────────────────
create table if not exists acs_private.acs_journey_events (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  event text not null check (event in ('brief_started', 'preview_shown', 'plan_drawn', 'saved', 'failed')),
  surface text not null check (surface in ('visitor', 'workspace')),
  kind text check (char_length(kind) between 1 and 16),
  code text check (char_length(code) between 2 and 64 and code ~ '^[A-Z][A-Z0-9_]+$'),
  anon_id uuid not null,
  -- An account or project deleted later leaves its rows without the id.
  account_id uuid references auth.users(id) on delete set null,
  project_id uuid references public.acs_projects(id) on delete set null,
  constraint acs_journey_events_kind check (
    (event = 'plan_drawn' and kind is not null and kind in ('quick', 'designer'))
    or (event = 'saved' and kind is not null and kind in ('save', 'approve'))
    or (event not in ('plan_drawn', 'saved') and kind is null)),
  constraint acs_journey_events_code check (
    (event = 'failed' and code is not null) or (event <> 'failed' and code is null))
);
create index if not exists acs_journey_events_created on acs_private.acs_journey_events(created_at);
create index if not exists acs_journey_events_account on acs_private.acs_journey_events(account_id)
  where account_id is not null;
create index if not exists acs_journey_events_project on acs_private.acs_journey_events(project_id)
  where project_id is not null;
alter table acs_private.acs_journey_events enable row level security;
revoke all on table acs_private.acs_journey_events from public, anon, authenticated;

-- ── 2. The server's write key (its SHA-256, never the key) ──────────────────
create table if not exists acs_private.acs_journey_writer (
  id boolean primary key default true check (id),
  key_sha256 text not null check (key_sha256 ~ '^[0-9a-f]{64}$'),
  updated_at timestamptz not null default now()
);
alter table acs_private.acs_journey_writer enable row level security;
revoke all on table acs_private.acs_journey_writer from public, anon, authenticated;

-- ── 3. Rows older than 180 days, a few at a time ────────────────────────────
create or replace function acs_private.acs_journey_expire(p_limit integer)
returns integer language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  gone integer;
begin
  delete from acs_private.acs_journey_events e
  where e.id in (select x.id from acs_private.acs_journey_events x
                 where x.created_at < now() - interval '180 days'
                 order by x.created_at
                 limit greatest(0, least(coalesce(p_limit, 0), 1000))
                 for update skip locked);
  get diagnostics gone = row_count;
  return gone;
end $$;
revoke all on function acs_private.acs_journey_expire(integer) from public, anon, authenticated;

-- ── 4. The server's write ───────────────────────────────────────────────────
-- At most 20 events a call; an element that is not one of the five steps, or
-- whose kind or code does not fit its step, is left out, never an error. The
-- account is kept only when it exists, the project only for a member of it.
create or replace function public.acs_journey_record(p_key text, p_anon uuid, p_account uuid, p_events jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  expected text;
  account uuid;
  stored integer := 0;
  expired integer;
begin
  select w.key_sha256 into expected from acs_private.acs_journey_writer w where w.id;
  if expected is null or p_key is null or char_length(p_key) not between 32 and 256
     or encode(sha256(convert_to(p_key, 'UTF8')), 'hex') <> expected then
    raise exception using errcode = 'P0001', message = 'ACS_JOURNEY_REFUSED';
  end if;
  expired := acs_private.acs_journey_expire(64);
  if p_anon is null or p_events is null or jsonb_typeof(p_events) <> 'array' then
    return jsonb_build_object('stored', 0, 'expired', expired);
  end if;
  if p_account is not null then
    select u.id into account from auth.users u where u.id = p_account;
  end if;
  insert into acs_private.acs_journey_events(event, surface, kind, code, anon_id, account_id, project_id)
  select v.event, v.surface, v.kind, v.code, p_anon, account,
         case when account is not null and v.project is not null and exists (
           select 1 from public.acs_project_members m where m.project_id = v.project and m.user_id = account)
         then v.project end
  from jsonb_array_elements(p_events) with ordinality as e(item, n)
  cross join lateral (
    select e.item ->> 'event' as event, e.item ->> 'surface' as surface,
           e.item ->> 'kind' as kind, e.item ->> 'code' as code,
           case when e.item ->> 'project' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
                then (e.item ->> 'project')::uuid end as project
    where jsonb_typeof(e.item) = 'object'
  ) v
  where e.n <= 20
    and v.event in ('brief_started', 'preview_shown', 'plan_drawn', 'saved', 'failed')
    and v.surface in ('visitor', 'workspace')
    and ((v.event = 'plan_drawn' and v.kind is not null and v.kind in ('quick', 'designer'))
      or (v.event = 'saved' and v.kind is not null and v.kind in ('save', 'approve'))
      or (v.event not in ('plan_drawn', 'saved') and v.kind is null))
    and ((v.event = 'failed' and v.code is not null and char_length(v.code) between 2 and 64
          and v.code ~ '^[A-Z][A-Z0-9_]+$')
      or (v.event <> 'failed' and v.code is null));
  get diagnostics stored = row_count;
  return jsonb_build_object('stored', stored, 'expired', expired);
end $$;
revoke all on function public.acs_journey_record(text, uuid, uuid, jsonb) from public;
grant execute on function public.acs_journey_record(text, uuid, uuid, jsonb) to anon, authenticated;

-- ── 5. The owner's report ───────────────────────────────────────────────────
-- For 7 and 30 days, per surface: the distinct ids that reached each step;
-- those that reached both steps of each pair in the order of the way
-- (brief → preview → drawing → save), from which the page reads the
-- step-to-step conversion; and the 10 most frequent failure codes with their
-- events and distinct ids. Refused (ACS_ADMIN_NOT_LISTED) to anyone not in
-- acs_private.acs_admin_accounts.
create or replace function public.acs_admin_journey()
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  v_days integer;
  v_side text;
  agg record;
  fails jsonb;
  sides jsonb;
  windows jsonb := '[]'::jsonb;
  expired integer;
begin
  if not acs_private.acs_is_admin() then
    raise exception using errcode = 'P0001', message = 'ACS_ADMIN_NOT_LISTED';
  end if;
  expired := acs_private.acs_journey_expire(1000);
  foreach v_days in array array[7, 30] loop
    sides := '{}'::jsonb;
    foreach v_side in array array['visitor', 'workspace'] loop
      select count(*) as ids,
             count(*) filter (where a.brief) as brief_started,
             count(*) filter (where a.preview) as preview_shown,
             count(*) filter (where a.drawn) as plan_drawn,
             count(*) filter (where a.saved) as saved,
             count(*) filter (where a.failed) as failed,
             count(*) filter (where a.brief and a.preview) as brief_preview,
             count(*) filter (where a.preview and a.drawn) as preview_drawn,
             count(*) filter (where a.drawn and a.saved) as drawn_saved
      into agg
      from (select e.anon_id,
                   bool_or(e.event = 'brief_started') as brief,
                   bool_or(e.event = 'preview_shown') as preview,
                   bool_or(e.event = 'plan_drawn') as drawn,
                   bool_or(e.event = 'saved') as saved,
                   bool_or(e.event = 'failed') as failed
            from acs_private.acs_journey_events e
            where e.surface = v_side and e.created_at >= now() - make_interval(days => v_days)
            group by e.anon_id) a;
      select coalesce(jsonb_agg(jsonb_build_object('code', f.code, 'events', f.events, 'ids', f.ids)
                                order by f.events desc, f.code), '[]'::jsonb)
      into fails
      from (select e.code, count(*) as events, count(distinct e.anon_id) as ids
            from acs_private.acs_journey_events e
            where e.surface = v_side and e.event = 'failed'
              and e.created_at >= now() - make_interval(days => v_days)
            group by e.code
            order by count(*) desc, e.code
            limit 10) f;
      sides := sides || jsonb_build_object(v_side, jsonb_build_object(
        'ids', agg.ids,
        'reached', jsonb_build_object('brief_started', agg.brief_started, 'preview_shown', agg.preview_shown,
                                      'plan_drawn', agg.plan_drawn, 'saved', agg.saved, 'failed', agg.failed),
        'both', jsonb_build_object('brief_started>preview_shown', agg.brief_preview,
                                   'preview_shown>plan_drawn', agg.preview_drawn,
                                   'plan_drawn>saved', agg.drawn_saved),
        'failures', fails));
    end loop;
    windows := windows || jsonb_build_array(jsonb_build_object('days', v_days, 'surfaces', sides));
  end loop;
  return jsonb_build_object('windows', windows, 'expired', expired, 'as_of', now());
end $$;
revoke all on function public.acs_admin_journey() from public, anon;
grant execute on function public.acs_admin_journey() to authenticated;
