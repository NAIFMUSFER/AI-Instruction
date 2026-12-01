-- NOT APPLIED BY THIS BRANCH: the general manager applies it.
--
-- The quick-request limits, shared by every server instance and kept across a
-- restart (review 2026-11-30, finding #21). acs_rate_limit kept the window
-- counters of a member's quick generations and plan reads (8 an hour, 25 a
-- day), chat edits and brief reads (30 an hour) and the platform's day (400) in
-- one process's memory: a restart reset every count, and a second instance
-- would have doubled every limit. The server now counts them here as well, one
-- row per (limit, subject, window start):
--
--   acs_private.acs_rate_limit_windows   the counters: hits in a fixed window
--                                        aligned to the hour or the UTC day
--   acs_private.acs_rate_limit_settings  the highest limits a call may use
--   acs_private.acs_rate_limit_hit       one counter: the decision and the
--                                        count in one upsert on its row, so
--                                        two instances never both take the
--                                        last place
--   acs_private.acs_rate_limit_take      the limiter's order (acs_rate_limit.
--                                        RateLimiter.check): the platform's day
--                                        read without counting, the member's
--                                        limits counted, the platform's day
--                                        counted last
--   public.acs_rate_limit_check          the server's one call
--
-- The server holds no service key: like acs_photoreal_begin it calls with the
-- signed-in member's own token, so the entry point is executable by
-- `authenticated` (not anon, not public), while the table, the settings and
-- the functions behind it are no member's. The subject is the token's account
-- ('actor:' || auth.uid(), the subject the server's in-process check keys on),
-- never a parameter, so a call counts only for its caller and the platform's
-- day. The limits the server passes are held under acs_rate_limit_settings, so
-- a direct call cannot raise any of them: what it buys is bounded, the
-- caller's own allowance and the platform's day spent exactly as the same
-- number of real requests would spend them.
--
-- Old windows are deleted a few at a time by later calls, two days after they
-- started (skipping rows another call holds), so the table keeps about two
-- days of rows.
--
-- Deployment: the code ships first. Until this migration is applied PostgREST
-- answers the server's call 404 (PGRST202); the server keeps its in-process
-- limits alone, as before, and /health says rate_limit.store "memory" with
-- rate_limit.shared.state "not_installed". After it, the first quick request
-- turns /health to rate_limit.store "postgres", shared.state "active".
-- The settings below are render.yaml's ACS_RL_* values. When those are raised,
-- raise these as the database owner too, e.g.
--   update acs_private.acs_rate_limit_settings set gen_day = 30;

-- ── 1. The counters ─────────────────────────────────────────────────────────
create table if not exists acs_private.acs_rate_limit_windows (
  limit_name text not null check (limit_name in ('global_day','gen_hour','gen_day','edit_hour')),
  subject text not null check (char_length(subject) between 1 and 160),
  window_start timestamptz not null,
  hits integer not null check (hits >= 0),
  primary key (limit_name, subject, window_start)
);
create index if not exists acs_rate_limit_windows_start on acs_private.acs_rate_limit_windows(window_start);
alter table acs_private.acs_rate_limit_windows enable row level security;
revoke all on table acs_private.acs_rate_limit_windows from public, anon, authenticated;

-- ── 2. The highest limits a call may use (one row) ──────────────────────────
create table if not exists acs_private.acs_rate_limit_settings (
  id boolean primary key default true check (id),
  gen_hour integer not null check (gen_hour >= 1),
  gen_day integer not null check (gen_day >= 1),
  edit_hour integer not null check (edit_hour >= 1),
  global_day integer not null check (global_day >= 1)
);
alter table acs_private.acs_rate_limit_settings enable row level security;
revoke all on table acs_private.acs_rate_limit_settings from public, anon, authenticated;
insert into acs_private.acs_rate_limit_settings(id, gen_hour, gen_day, edit_hour, global_day)
values (true, 8, 25, 30, 400)
on conflict (id) do nothing;

-- ── 3. One counter ──────────────────────────────────────────────────────────
-- Returns {allowed 0|1, retry_after_s, hits}. p_consume: count one when the
-- window has room (a refusal counts nothing); false only reads. The window
-- starts at p_now rounded down to p_window_s (the hour, or the UTC day), and a
-- refusal waits until it ends (at least 1 s, at most the window).
create or replace function acs_private.acs_rate_limit_hit(
  p_limit_name text, p_subject text, p_window_s integer, p_limit integer, p_consume boolean,
  p_now timestamptz)
returns integer[] language plpgsql security definer
set search_path = pg_catalog, acs_private, pg_temp
as $$
declare
  start timestamptz := to_timestamp((floor(extract(epoch from p_now) / p_window_s) * p_window_s)::double precision);
  wait integer := greatest(1, least(p_window_s,
                    ceil(extract(epoch from (start - p_now)) + p_window_s)::integer));
  n integer;
begin
  if p_consume then
    insert into acs_private.acs_rate_limit_windows as w(limit_name, subject, window_start, hits)
    values (p_limit_name, p_subject, start, 1)
    on conflict (limit_name, subject, window_start) do update set hits = w.hits + 1
      where w.hits < p_limit
    returning w.hits into n;
    if found then
      return array[1, 0, n];
    end if;
  end if;
  select w.hits into n from acs_private.acs_rate_limit_windows w
   where w.limit_name = p_limit_name and w.subject = p_subject and w.window_start = start;
  n := coalesce(n, 0);
  if n >= p_limit then
    return array[0, wait, n];
  end if;
  return array[1, 0, n];
end $$;
revoke all on function acs_private.acs_rate_limit_hit(text, text, integer, integer, boolean, timestamptz)
  from public, anon, authenticated;

-- ── 4. The limiter's order ──────────────────────────────────────────────────
-- p_kind 'gen' (a quick generation, a plan read, the designer's start) or
-- 'edit' (a chat edit, a brief read). Returns {"allowed": true, "scope": null,
-- "retry_after": 0} or {"allowed": false, "scope": <the limit>, "retry_after":
-- <seconds>}. As in the server's own check, a limit passed counts even when a
-- later one refuses, and a refusal of the platform's day counts nothing.
create or replace function acs_private.acs_rate_limit_take(
  p_subject text, p_kind text, p_gen_hour integer, p_gen_day integer, p_edit_hour integer,
  p_global_day integer, p_now timestamptz default now())
returns jsonb language plpgsql security definer
set search_path = pg_catalog, acs_private, pg_temp
as $$
declare
  r integer[];
begin
  if p_subject is null or p_kind is null or p_kind not in ('gen','edit') or p_now is null
     or p_gen_hour is null or p_gen_hour < 1 or p_gen_day is null or p_gen_day < 1
     or p_edit_hour is null or p_edit_hour < 1 or p_global_day is null or p_global_day < 1 then
    raise exception using errcode = '22023', message = 'ACS_RATE_LIMIT_INVALID';
  end if;
  -- Windows two days old go a few at a time; a row another call holds is left.
  delete from acs_private.acs_rate_limit_windows w
   where (w.limit_name, w.subject, w.window_start) in (
     select x.limit_name, x.subject, x.window_start from acs_private.acs_rate_limit_windows x
      where x.window_start < p_now - interval '2 days'
      order by x.window_start limit 32 for update skip locked);

  r := acs_private.acs_rate_limit_hit('global_day', 'ALL', 86400, p_global_day, false, p_now);
  if r[1] = 0 then
    return jsonb_build_object('allowed', false, 'scope', 'global_day', 'retry_after', r[2]);
  end if;
  if p_kind = 'gen' then
    r := acs_private.acs_rate_limit_hit('gen_hour', p_subject, 3600, p_gen_hour, true, p_now);
    if r[1] = 0 then
      return jsonb_build_object('allowed', false, 'scope', 'gen_hour', 'retry_after', r[2]);
    end if;
    r := acs_private.acs_rate_limit_hit('gen_day', p_subject, 86400, p_gen_day, true, p_now);
    if r[1] = 0 then
      return jsonb_build_object('allowed', false, 'scope', 'gen_day', 'retry_after', r[2]);
    end if;
  else
    r := acs_private.acs_rate_limit_hit('edit_hour', p_subject, 3600, p_edit_hour, true, p_now);
    if r[1] = 0 then
      return jsonb_build_object('allowed', false, 'scope', 'edit_hour', 'retry_after', r[2]);
    end if;
  end if;
  r := acs_private.acs_rate_limit_hit('global_day', 'ALL', 86400, p_global_day, true, p_now);
  if r[1] = 0 then
    return jsonb_build_object('allowed', false, 'scope', 'global_day', 'retry_after', r[2]);
  end if;
  return jsonb_build_object('allowed', true, 'scope', null, 'retry_after', 0);
end $$;
revoke all on function acs_private.acs_rate_limit_take(text, text, integer, integer, integer, integer, timestamptz)
  from public, anon, authenticated;

-- ── 5. The server's call ────────────────────────────────────────────────────
-- The caller's own counters ('actor:' || auth.uid()) and the platform's day,
-- under the server's limits held to the settings (null: the setting).
create or replace function public.acs_rate_limit_check(
  p_kind text, p_gen_hour integer default null, p_gen_day integer default null,
  p_edit_hour integer default null, p_global_day integer default null)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  uid uuid := auth.uid();
  cfg acs_private.acs_rate_limit_settings%rowtype;
begin
  if uid is null then
    raise exception using errcode = '42501', message = 'ACS_RATE_LIMIT_ACCESS_DENIED';
  end if;
  select * into strict cfg from acs_private.acs_rate_limit_settings where id;
  return acs_private.acs_rate_limit_take('actor:' || uid::text, p_kind,
    least(coalesce(p_gen_hour, cfg.gen_hour), cfg.gen_hour),
    least(coalesce(p_gen_day, cfg.gen_day), cfg.gen_day),
    least(coalesce(p_edit_hour, cfg.edit_hour), cfg.edit_hour),
    least(coalesce(p_global_day, cfg.global_day), cfg.global_day));
end $$;
revoke all on function public.acs_rate_limit_check(text, integer, integer, integer, integer) from public, anon;
grant execute on function public.acs_rate_limit_check(text, integer, integer, integer, integer) to authenticated;
