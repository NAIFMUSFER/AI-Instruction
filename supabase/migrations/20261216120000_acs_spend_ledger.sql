-- NOT APPLIED BY THIS BRANCH: the general manager applies it.
--
-- ACS 2026-12-16 (FB-02, issues D4-01, D4-19): one money ledger for every paid
-- path. Before a paid provider call or job the server reserves its ceiling in
-- US cents; after it, it settles the reservation to the measured cost. A start
-- is allowed only when, for the UTC day,
--
--     settled + open reservations + this ceiling <= cap
--
-- for the path's own limit and for the public total, or, for the owner and QA
-- accounts (ACS_DESIGNER_USER_IDS, explicit ids only), for their own team
-- bucket, which counts against neither.
--
--   acs_private.acs_spend_holds    one row per reservation: path (designer,
--                                  quick, edit, retry, reading, photo), bucket
--                                  (public | team), UTC day, held, reported
--                                  and settled cents, state HELD | SETTLED |
--                                  RELEASED. A HELD row counts its held cents,
--                                  a SETTLED row its spent cents, a RELEASED row
--                                  (never sent) nothing.
--   acs_private.acs_spend_alerts   the 50% and 80% thresholds crossed, once per
--                                  scope (total, team or a path) and UTC day
--   acs_private.acs_spend_writer   one row: the SHA-256 of the server's ledger
--                                  key (ACS_SPEND_LEDGER_KEY)
--   public.acs_spend_reserve       reserve, or refuse with the scope that is full
--   public.acs_spend_raise         a running job's measured spend so far: the
--                                  hold becomes max(held, spent + margin)
--   public.acs_spend_settle        the real cost; null = unknown, kept at held
--   public.acs_spend_release       a reservation never sent: counts nothing
--   public.acs_spend_status        the owner's page: today's sums and alerts
--   public.acs_release_stale_job,
--   public.acs_release_dead_job    as before, and the released job's hold is
--                                  settled from progress.measure when it has a
--                                  cost, else kept at its held amount
--
-- Every write takes ONE transaction-scoped advisory lock, reads the day's sums
-- and writes its row in the same transaction, so concurrent starts from any
-- number of processes cannot pass a cap together.
--
-- Who may write: the server holds no service key; it calls with the signed-in
-- member's own token (role authenticated), like every other RPC. A member's
-- token alone must not fill the ledger (closing paid work for everyone) nor
-- settle a reservation low, so each write also takes the server's ledger key
-- and runs only when its SHA-256 matches the one row of acs_spend_writer
-- (the journey write key's pattern, 20261208120000). The caps are passed by the
-- server on each call, under the same key.
--
-- The server fails closed: when this is not applied, the key is not set or
-- not registered, or the database does not answer, no paid work starts.
--
-- Deployment, in this order:
--   1. set ACS_SPEND_LEDGER_KEY on Render to a random value of 32 to 256
--      characters (for example: openssl rand -hex 32);
--   2. apply this file;
--   3. register the key's SHA-256 (the owner's page shows the line):
--        insert into acs_private.acs_spend_writer(id, key_sha256) values (true, '<sha256>')
--        on conflict (id) do update set key_sha256 = excluded.key_sha256, updated_at = now();
--   4. deploy the server.

create schema if not exists acs_private;

-- ── 1. Tables ───────────────────────────────────────────────────────────────
create table if not exists acs_private.acs_spend_holds (
  hold_key text primary key
    check (hold_key ~ '^[a-z]{3,8}:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'),
  path text not null check (path in ('designer', 'quick', 'edit', 'retry', 'reading', 'photo')),
  bucket text not null check (bucket in ('public', 'team')),
  day date not null,
  actor uuid,
  job_id uuid,
  held_cents numeric(14, 4) not null check (held_cents >= 0),
  reported_cents numeric(14, 4) not null default 0 check (reported_cents >= 0),
  spent_cents numeric(14, 4) check (spent_cents >= 0),
  state text not null default 'HELD' check (state in ('HELD', 'SETTLED', 'RELEASED')),
  basis text check (basis in ('measured', 'reserved', 'released')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  settled_at timestamptz,
  check ((state = 'HELD') = (spent_cents is null))
);
create index if not exists acs_spend_holds_day on acs_private.acs_spend_holds (day, bucket, path);
create index if not exists acs_spend_holds_job on acs_private.acs_spend_holds (job_id) where state = 'HELD';
alter table acs_private.acs_spend_holds enable row level security;
revoke all on table acs_private.acs_spend_holds from public, anon, authenticated;

create table if not exists acs_private.acs_spend_alerts (
  day date not null,
  scope text not null check (scope in ('total', 'team', 'designer', 'quick', 'edit', 'retry', 'reading', 'photo')),
  threshold integer not null check (threshold in (50, 80)),
  counted_cents numeric(14, 4) not null,
  cap_cents numeric(14, 4) not null,
  noted_at timestamptz not null default now(),
  primary key (day, scope, threshold)
);
alter table acs_private.acs_spend_alerts enable row level security;
revoke all on table acs_private.acs_spend_alerts from public, anon, authenticated;

create table if not exists acs_private.acs_spend_writer (
  id boolean primary key default true check (id),
  key_sha256 text not null check (key_sha256 ~ '^[0-9a-f]{64}$'),
  updated_at timestamptz not null default now()
);
alter table acs_private.acs_spend_writer enable row level security;
revoke all on table acs_private.acs_spend_writer from public, anon, authenticated;

-- ── 2. Helpers (not callable by members) ────────────────────────────────────
create or replace function acs_private.acs_spend_key_ok(p_key text)
returns boolean language plpgsql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  expected text;
begin
  select w.key_sha256 into expected from acs_private.acs_spend_writer w where w.id;
  return expected is not null and p_key is not null and char_length(p_key) between 32 and 256
     and encode(sha256(convert_to(p_key, 'UTF8')), 'hex') = expected;
end $$;
revoke all on function acs_private.acs_spend_key_ok(text) from public, anon, authenticated;

-- The caps the server passed: every scope a number of cents, 0 or more.
create or replace function acs_private.acs_spend_caps_ok(p_caps jsonb)
returns boolean language sql immutable
set search_path = pg_catalog, pg_temp
as $$
  select coalesce(jsonb_typeof(p_caps) = 'object'
     and (select bool_and(coalesce(jsonb_typeof(p_caps -> s) = 'number' and (p_caps ->> s)::numeric >= 0, false))
            from unnest(array['total', 'team', 'designer', 'quick', 'edit', 'retry', 'reading', 'photo']) s), false)
$$;
revoke all on function acs_private.acs_spend_caps_ok(jsonb) from public, anon, authenticated;

-- What one day counts, per scope: {"total": .., "team": .., "<path>": ..}.
-- A path's figure is the public bucket's; the team bucket counts only as team.
create or replace function acs_private.acs_spend_counted(p_day date)
returns jsonb language sql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
  with c as (
    select h.path, h.bucket,
           case h.state when 'HELD' then h.held_cents when 'SETTLED' then h.spent_cents else 0 end as cents
      from acs_private.acs_spend_holds h where h.day = p_day
  )
  select jsonb_build_object(
           'total', coalesce((select sum(cents) from c where bucket = 'public'), 0),
           'team', coalesce((select sum(cents) from c where bucket = 'team'), 0))
         || coalesce((select jsonb_object_agg(p, coalesce((select sum(cents) from c where bucket = 'public' and path = p), 0))
                        from unnest(array['designer', 'quick', 'edit', 'retry', 'reading', 'photo']) p), '{}'::jsonb)
$$;
revoke all on function acs_private.acs_spend_counted(date) from public, anon, authenticated;

-- Notes the thresholds crossed for the first time today; returns them (the
-- server writes one log line each). Called under the ledger's lock.
create or replace function acs_private.acs_spend_note_alerts(p_day date, p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  counted jsonb := acs_private.acs_spend_counted(p_day);
  noted jsonb := '[]'::jsonb;
  s text;
  t integer;
  cap numeric;
  got numeric;
begin
  if not acs_private.acs_spend_caps_ok(p_caps) then
    return noted;
  end if;
  foreach s in array array['total', 'team', 'designer', 'quick', 'edit', 'retry', 'reading', 'photo'] loop
    cap := (p_caps ->> s)::numeric;
    got := (counted ->> s)::numeric;
    continue when cap <= 0;
    foreach t in array array[50, 80] loop
      if got * 100 >= cap * t then
        insert into acs_private.acs_spend_alerts(day, scope, threshold, counted_cents, cap_cents)
        values (p_day, s, t, got, cap)
        on conflict do nothing;
        if found then
          noted := noted || jsonb_build_object('scope', s, 'threshold', t, 'counted_cents', got, 'cap_cents', cap);
        end if;
      end if;
    end loop;
  end loop;
  return noted;
end $$;
revoke all on function acs_private.acs_spend_note_alerts(date, jsonb) from public, anon, authenticated;

create or replace function acs_private.acs_spend_lock()
returns void language sql
set search_path = pg_catalog, pg_temp
as $$ select pg_advisory_xact_lock(hashtextextended('acs_spend_ledger', 0)) $$;
revoke all on function acs_private.acs_spend_lock() from public, anon, authenticated;

create or replace function acs_private.acs_spend_refuse_key(p_key text)
returns void language plpgsql
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  if not acs_private.acs_spend_key_ok(p_key) then
    raise exception using errcode = 'P0001', message = 'ACS_SPEND_REFUSED';
  end if;
end $$;
revoke all on function acs_private.acs_spend_refuse_key(text) from public, anon, authenticated;

-- ── 3. Reserve ──────────────────────────────────────────────────────────────
-- {"ok": true, "hold", "held_cents", "day", "alerts"} or, when a scope is full,
-- {"ok": false, "scope": "total" | "team" | <path>, "counted_cents", "cap_cents"}.
-- The same hold key twice answers the first reservation (a retried request
-- does not count twice).
create or replace function public.acs_spend_reserve(p_key text, p_hold text, p_path text, p_team boolean,
                                                    p_job uuid, p_cents numeric, p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  v_day date := (now() at time zone 'utc')::date;
  v_bucket text := case when p_team then 'team' else 'public' end;
  counted jsonb;
  row_ acs_private.acs_spend_holds%rowtype;
  s text;
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  if p_path is null or p_path not in ('designer', 'quick', 'edit', 'retry', 'reading', 'photo')
     or p_team is null or p_cents is null or p_cents <= 0 or p_cents > 100000
     or p_hold is null or not acs_private.acs_spend_caps_ok(p_caps) then
    raise exception using errcode = 'P0001', message = 'ACS_SPEND_INVALID';
  end if;
  perform acs_private.acs_spend_lock();
  select * into row_ from acs_private.acs_spend_holds h where h.hold_key = p_hold;
  if found then
    return jsonb_build_object('ok', true, 'hold', row_.hold_key, 'held_cents', row_.held_cents,
                              'state', row_.state, 'day', row_.day, 'again', true, 'alerts', '[]'::jsonb);
  end if;
  counted := acs_private.acs_spend_counted(v_day);
  foreach s in array case when p_team then array['team'] else array[p_path, 'total'] end loop
    if (counted ->> s)::numeric + p_cents > (p_caps ->> s)::numeric then
      return jsonb_build_object('ok', false, 'scope', s, 'counted_cents', (counted ->> s)::numeric,
                                'cap_cents', (p_caps ->> s)::numeric, 'cents', p_cents, 'day', v_day);
    end if;
  end loop;
  insert into acs_private.acs_spend_holds(hold_key, path, bucket, day, actor, job_id, held_cents)
  values (p_hold, p_path, v_bucket, v_day, auth.uid(), p_job, p_cents);
  return jsonb_build_object('ok', true, 'hold', p_hold, 'held_cents', p_cents, 'state', 'HELD', 'day', v_day,
                            'alerts', acs_private.acs_spend_note_alerts(v_day, p_caps));
end $$;
revoke all on function public.acs_spend_reserve(text, text, text, boolean, uuid, numeric, jsonb) from public, anon;
grant execute on function public.acs_spend_reserve(text, text, text, boolean, uuid, numeric, jsonb) to authenticated;

-- ── 4. Raise: a running job's spend so far ──────────────────────────────────
-- Never lowers a hold and is never refused: the money is being spent. Other
-- starts see the larger figure at once.
create or replace function public.acs_spend_raise(p_key text, p_hold text, p_spent numeric, p_margin numeric, p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  row_ acs_private.acs_spend_holds%rowtype;
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  if p_spent is null or p_spent < 0 or p_spent > 1000000 or p_margin is null or p_margin < 0 or p_margin > 100000 then
    raise exception using errcode = 'P0001', message = 'ACS_SPEND_INVALID';
  end if;
  perform acs_private.acs_spend_lock();
  update acs_private.acs_spend_holds h
     set reported_cents = greatest(h.reported_cents, p_spent),
         held_cents = greatest(h.held_cents, p_spent + p_margin),
         updated_at = now()
   where h.hold_key = p_hold and h.state = 'HELD'
  returning * into row_;
  if not found then
    select * into row_ from acs_private.acs_spend_holds h where h.hold_key = p_hold;
    return jsonb_build_object('ok', found, 'hold', p_hold, 'state', row_.state, 'held_cents', row_.held_cents,
                              'alerts', '[]'::jsonb);
  end if;
  return jsonb_build_object('ok', true, 'hold', p_hold, 'state', 'HELD', 'held_cents', row_.held_cents,
                            'alerts', acs_private.acs_spend_note_alerts(row_.day, p_caps));
end $$;
revoke all on function public.acs_spend_raise(text, text, numeric, numeric, jsonb) from public, anon;
grant execute on function public.acs_spend_raise(text, text, numeric, numeric, jsonb) to authenticated;

-- ── 5. Settle ───────────────────────────────────────────────────────────────
-- p_cents: the measured cost, never below what the server reported during the
-- run; null when the cost is unknown: the hold is kept at its held amount
-- (basis 'reserved'). A hold settled as unknown may later be corrected by a
-- measured figure; a measured settlement is final.
create or replace function public.acs_spend_settle(p_key text, p_hold text, p_cents numeric, p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  row_ acs_private.acs_spend_holds%rowtype;
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  if p_cents is not null and (p_cents < 0 or p_cents > 1000000) then
    raise exception using errcode = 'P0001', message = 'ACS_SPEND_INVALID';
  end if;
  perform acs_private.acs_spend_lock();
  select * into row_ from acs_private.acs_spend_holds h where h.hold_key = p_hold for update;
  if not found then
    return jsonb_build_object('ok', false, 'hold', p_hold, 'state', null);
  end if;
  if row_.state = 'HELD' or (row_.state = 'SETTLED' and row_.basis = 'reserved' and p_cents is not null) then
    update acs_private.acs_spend_holds h
       set state = 'SETTLED',
           spent_cents = case when p_cents is null then greatest(h.held_cents, h.reported_cents)
                              else greatest(p_cents, h.reported_cents) end,
           basis = case when p_cents is null then 'reserved' else 'measured' end,
           settled_at = now(), updated_at = now()
     where h.hold_key = p_hold
    returning * into row_;
    return jsonb_build_object('ok', true, 'hold', p_hold, 'state', row_.state, 'spent_cents', row_.spent_cents,
                              'basis', row_.basis, 'alerts', acs_private.acs_spend_note_alerts(row_.day, p_caps));
  end if;
  return jsonb_build_object('ok', true, 'hold', p_hold, 'state', row_.state, 'spent_cents', row_.spent_cents,
                            'basis', row_.basis, 'again', true, 'alerts', '[]'::jsonb);
end $$;
revoke all on function public.acs_spend_settle(text, text, numeric, jsonb) from public, anon;
grant execute on function public.acs_spend_settle(text, text, numeric, jsonb) to authenticated;

-- ── 6. Release: reserved but never sent ─────────────────────────────────────
-- Only a HELD hold with nothing reported; one with a reported spend settles at
-- it instead (a cost once seen is never released to zero).
create or replace function public.acs_spend_release(p_key text, p_hold text)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  row_ acs_private.acs_spend_holds%rowtype;
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  perform acs_private.acs_spend_lock();
  update acs_private.acs_spend_holds h
     set state = case when h.reported_cents > 0 then 'SETTLED' else 'RELEASED' end,
         spent_cents = h.reported_cents,
         basis = case when h.reported_cents > 0 then 'measured' else 'released' end,
         settled_at = now(), updated_at = now()
   where h.hold_key = p_hold and h.state = 'HELD'
  returning * into row_;
  if not found then
    select * into row_ from acs_private.acs_spend_holds h where h.hold_key = p_hold;
    return jsonb_build_object('ok', found, 'hold', p_hold, 'state', row_.state, 'again', true);
  end if;
  return jsonb_build_object('ok', true, 'hold', p_hold, 'state', row_.state, 'spent_cents', row_.spent_cents);
end $$;
revoke all on function public.acs_spend_release(text, text) from public, anon;
grant execute on function public.acs_spend_release(text, text) to authenticated;

-- ── 7. A released job's hold (crash, stuck or dead worker) ──────────────────
-- The job's progress.measure (acs_ai_usage.JobMeasure.view) when it priced
-- every request it counted (at least one): settled at that cost, never below what the server
-- reported. Otherwise the hold stays at its held amount (basis 'reserved'):
-- never released to zero while the real cost is unknown.
-- The job row is the member's to write, so its measure is believed only within
-- what the server vouched for: never above the hold (a run's ceiling, or what
-- the server's reports raised it to) and never below the reported spend. A
-- measure written larger cannot use up the day's money for everyone.
create or replace function acs_private.acs_spend_settle_job(p_job uuid, p_progress jsonb)
returns integer language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  m jsonb := case when jsonb_typeof(p_progress) = 'object' then p_progress -> 'measure' end;
  cents numeric;
  settled integer;
begin
  if jsonb_typeof(m) = 'object' and jsonb_typeof(m -> 'cost_usd') = 'number'
     and jsonb_typeof(m -> 'requests') = 'number' and (m ->> 'requests')::numeric > 0
     and (m ->> 'cost_usd')::numeric between 0 and 10000
     and (m -> 'unpriced_requests' is null
          or (jsonb_typeof(m -> 'unpriced_requests') = 'number' and (m ->> 'unpriced_requests')::numeric = 0)) then
    cents := round((m ->> 'cost_usd')::numeric * 100, 4);
  end if;
  perform acs_private.acs_spend_lock();
  update acs_private.acs_spend_holds h
     set state = 'SETTLED',
         spent_cents = case when cents is null then greatest(h.held_cents, h.reported_cents)
                            else greatest(least(cents, greatest(h.held_cents, h.reported_cents)),
                                          h.reported_cents) end,
         basis = case when cents is null then 'reserved' else 'measured' end,
         settled_at = now(), updated_at = now()
   where h.job_id = p_job and h.state = 'HELD';
  get diagnostics settled = row_count;
  return settled;
end $$;
revoke all on function acs_private.acs_spend_settle_job(uuid, jsonb) from public, anon, authenticated;

create or replace function public.acs_release_stale_job(p_project uuid)
returns integer language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  released integer := 0;
  j record;
begin
  if auth.uid() is null
     or not acs_private.acs_has_project_role(p_project, array['owner','editor']) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  for j in
    update public.acs_workspace_jobs
       set state = 'FAILED', error_code = 'PROVIDER_OUTCOME_UNKNOWN', finished_at = now()
     where project_id = p_project
       and state = 'RUNNING'
       and created_at < now() - case when checkpoint->>'kind' = 'designer'
                                     then interval '3 hours' else interval '35 minutes' end
    returning id, progress
  loop
    released := released + 1;
    perform acs_private.acs_spend_settle_job(j.id, j.progress);
  end loop;
  return released;
end $$;
revoke all on function public.acs_release_stale_job(uuid) from public, anon;
grant execute on function public.acs_release_stale_job(uuid) to authenticated;

create or replace function public.acs_release_dead_job(p_project uuid, p_job uuid, p_worker text)
returns integer language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  released integer := 0;
  j record;
begin
  if auth.uid() is null
     or not acs_private.acs_has_project_role(p_project, array['owner','editor']) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  for j in
    update public.acs_workspace_jobs
       set state = 'FAILED', error_code = 'PROVIDER_OUTCOME_UNKNOWN', finished_at = now()
     where id = p_job
       and project_id = p_project
       and state = 'RUNNING'
       and worker_id::text = p_worker
       and (checkpoint->>'kind') is distinct from 'designer'
    returning id, progress
  loop
    released := released + 1;
    perform acs_private.acs_spend_settle_job(j.id, j.progress);
  end loop;
  return released;
end $$;
revoke all on function public.acs_release_dead_job(uuid, uuid, text) from public, anon;
grant execute on function public.acs_release_dead_job(uuid, uuid, text) to authenticated;

-- ── 8. The owner's page ─────────────────────────────────────────────────────
-- Today's (UTC) counted cents per scope, with open holds and settled spend
-- apart, and today's alerts. The caps are the server's and added by it.
-- Refused (ACS_ADMIN_NOT_LISTED) to anyone not in acs_private.acs_admin_accounts.
create or replace function public.acs_spend_status()
returns jsonb language plpgsql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  v_day date := (now() at time zone 'utc')::date;
begin
  if not acs_private.acs_is_admin() then
    raise exception using errcode = 'P0001', message = 'ACS_ADMIN_NOT_LISTED';
  end if;
  return jsonb_build_object(
    'day', v_day,
    'writer_registered', exists (select 1 from acs_private.acs_spend_writer),
    'writer_sha256', (select w.key_sha256 from acs_private.acs_spend_writer w where w.id),
    'counted', acs_private.acs_spend_counted(v_day),
    'rows', coalesce((
      select jsonb_agg(jsonb_build_object('path', g.path, 'bucket', g.bucket, 'open', g.open, 'open_cents', g.open_cents,
                                          'settled', g.settled, 'settled_cents', g.settled_cents,
                                          'unknown', g.unknown) order by g.bucket, g.path)
        from (select h.path, h.bucket,
                     count(*) filter (where h.state = 'HELD') as open,
                     coalesce(sum(h.held_cents) filter (where h.state = 'HELD'), 0) as open_cents,
                     count(*) filter (where h.state = 'SETTLED') as settled,
                     coalesce(sum(h.spent_cents) filter (where h.state = 'SETTLED'), 0) as settled_cents,
                     count(*) filter (where h.state = 'SETTLED' and h.basis = 'reserved') as unknown
                from acs_private.acs_spend_holds h where h.day = v_day
               group by h.path, h.bucket) g), '[]'::jsonb),
    'alerts', coalesce((
      select jsonb_agg(jsonb_build_object('scope', a.scope, 'threshold', a.threshold, 'counted_cents', a.counted_cents,
                                          'cap_cents', a.cap_cents, 'noted_at', a.noted_at) order by a.noted_at)
        from acs_private.acs_spend_alerts a where a.day = v_day), '[]'::jsonb));
end $$;
revoke all on function public.acs_spend_status() from public, anon;
grant execute on function public.acs_spend_status() to authenticated;
