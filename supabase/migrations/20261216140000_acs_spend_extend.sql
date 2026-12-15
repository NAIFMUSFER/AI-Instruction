-- NOT APPLIED BY THIS BRANCH: the general manager applies it, after
-- 20261216120000_acs_spend_ledger.sql and 20261216130000_acs_spend_queue.sql.
-- Every statement can run again: tables and columns are added if missing,
-- functions are replaced.
--
-- FB-02, the general manager's decisions of 2026-12-15:
--
-- 1. A job is held as it goes. Its first hold is its path's ceiling. Before each
--    further AI request the server asks public.acs_spend_extend to raise the
--    hold to the spend measured so far plus the worst cost of the requests in
--    flight and the next one. The raise passes the same check as a start, under
--    the same lock: the path's limit and the public total, or the team bucket.
--    Refused, the request is not sent and the job stops where it is (it can be
--    resumed). It is settled to its real cost at the end, as before.
-- 2. A design nobody watches. The designer is advanced only by the page's polls,
--    and each poll raises its hold (public.acs_spend_raise). A designer hold not
--    raised for ten minutes counts at max(held, the design's session budget),
--    which the hold carries from its start (max_cents), until a poll raises it
--    again or it is settled. Settled with no known cost, it is settled at that
--    figure too, so a run nobody followed is never booked below what it could
--    have spent.
-- 3. A place in line not retried for two minutes lapses (it was ten); the page
--    retries by itself every 30 seconds while it shows the place. The owner's
--    page reads each line: how many wait now, and how many took a place today.

-- ── 1. Tables ───────────────────────────────────────────────────────────────
-- The most a hold can come to: a design's session budget (null for the other
-- paths, which grow only through acs_spend_extend).
alter table acs_private.acs_spend_holds add column if not exists max_cents numeric(14, 4)
  check (max_cents is null or max_cents >= 0);

-- How many members took a place in each line today (a place kept across
-- retries counts once; a place taken again after it lapsed counts again).
create table if not exists acs_private.acs_spend_queue_day (
  day date not null,
  path text not null check (path in ('designer', 'quick', 'edit', 'retry', 'reading', 'photo')),
  bucket text not null check (bucket in ('public', 'team')),
  joined integer not null default 0 check (joined >= 0),
  primary key (day, path, bucket)
);
alter table acs_private.acs_spend_queue_day enable row level security;
revoke all on table acs_private.acs_spend_queue_day from public, anon, authenticated;

-- ── 2. What an open hold counts ─────────────────────────────────────────────
-- Its held cents; a design not raised by a poll for ten minutes counts the most
-- it can come to, when that is more.
create or replace function acs_private.acs_spend_open_cents(p_path text, p_held numeric, p_max numeric,
                                                            p_updated timestamptz)
returns numeric language sql stable
set search_path = pg_catalog, pg_temp
as $$
  select case when p_path = 'designer' and p_max is not null and p_updated < now() - interval '10 minutes'
              then greatest(p_held, p_max) else p_held end
$$;
revoke all on function acs_private.acs_spend_open_cents(text, numeric, numeric, timestamptz) from public, anon, authenticated;

create or replace function acs_private.acs_spend_counted(p_day date)
returns jsonb language sql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
  with c as (
    select h.path, h.bucket,
           case h.state
             when 'HELD' then acs_private.acs_spend_open_cents(h.path, h.held_cents, h.max_cents, h.updated_at)
             when 'SETTLED' then h.spent_cents else 0 end as cents
      from acs_private.acs_spend_holds h where h.day = p_day
  )
  select jsonb_build_object(
           'total', coalesce((select sum(cents) from c where bucket = 'public'), 0),
           'team', coalesce((select sum(cents) from c where bucket = 'team'), 0))
         || coalesce((select jsonb_object_agg(p, coalesce((select sum(cents) from c where bucket = 'public' and path = p), 0))
                        from unnest(array['designer', 'quick', 'edit', 'retry', 'reading', 'photo']) p), '{}'::jsonb)
$$;
revoke all on function acs_private.acs_spend_counted(date) from public, anon, authenticated;

-- ── 3. Reserve: the line lapses after two minutes; a design carries its budget ─
-- As 20261216130000_acs_spend_queue.sql, with three changes: a place not retried
-- for two minutes lapses; a design's hold carries p_caps.designer_session as its
-- max_cents; a new place is counted in acs_spend_queue_day.
create or replace function public.acs_spend_reserve(p_key text, p_hold text, p_path text, p_team boolean,
                                                    p_job uuid, p_cents numeric, p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  v_day date := (now() at time zone 'utc')::date;
  v_bucket text := case when p_team then 'team' else 'public' end;
  v_actor uuid := auth.uid();
  v_max numeric;
  v_mine bigint;
  v_ahead integer := 0;
  v_full text;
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
  if p_path = 'designer' and jsonb_typeof(p_caps -> 'designer_session') = 'number'
     and (p_caps ->> 'designer_session')::numeric between 0 and 100000 then
    v_max := (p_caps ->> 'designer_session')::numeric;
  end if;
  perform acs_private.acs_spend_lock();
  select * into row_ from acs_private.acs_spend_holds h where h.hold_key = p_hold;
  if found then
    return jsonb_build_object('ok', true, 'hold', row_.hold_key, 'held_cents', row_.held_cents,
                              'state', row_.state, 'day', row_.day, 'again', true, 'alerts', '[]'::jsonb);
  end if;
  -- Places of an earlier day, or not retried for two minutes, lapse.
  delete from acs_private.acs_spend_queue q
   where q.day < v_day or q.seen_at < clock_timestamp() - interval '2 minutes';
  if v_actor is not null then
    select q.ticket into v_mine from acs_private.acs_spend_queue q
     where q.day = v_day and q.path = p_path and q.bucket = v_bucket and q.actor = v_actor;
    select count(*) into v_ahead from acs_private.acs_spend_queue q
     where q.day = v_day and q.path = p_path and q.bucket = v_bucket and q.actor <> v_actor
       and (v_mine is null or q.ticket < v_mine);
  end if;
  if v_ahead = 0 then
    counted := acs_private.acs_spend_counted(v_day);
    foreach s in array case when p_team then array['team'] else array[p_path, 'total'] end loop
      if (counted ->> s)::numeric + p_cents > (p_caps ->> s)::numeric then
        v_full := s;
        exit;
      end if;
    end loop;
  end if;
  if v_ahead > 0 or v_full is not null then
    -- Refused: the member keeps (or takes) a place in this path's line.
    if v_actor is not null then
      insert into acs_private.acs_spend_queue as q (day, path, bucket, actor) values (v_day, p_path, v_bucket, v_actor)
      on conflict (day, path, bucket, actor) do update set seen_at = clock_timestamp();
      if v_mine is null then
        insert into acs_private.acs_spend_queue_day as d (day, path, bucket, joined) values (v_day, p_path, v_bucket, 1)
        on conflict (day, path, bucket) do update set joined = d.joined + 1;
      end if;
    end if;
    if v_ahead > 0 then
      return jsonb_build_object('ok', false, 'scope', 'queue', 'position', v_ahead + 1, 'cents', p_cents,
                                'day', v_day);
    end if;
    return jsonb_build_object('ok', false, 'scope', v_full, 'counted_cents', (counted ->> v_full)::numeric,
                              'cap_cents', (p_caps ->> v_full)::numeric, 'cents', p_cents, 'day', v_day,
                              'position', case when v_actor is null then null else v_ahead + 1 end);
  end if;
  if v_actor is not null then
    delete from acs_private.acs_spend_queue q
     where q.day = v_day and q.path = p_path and q.bucket = v_bucket and q.actor = v_actor;
  end if;
  insert into acs_private.acs_spend_holds(hold_key, path, bucket, day, actor, job_id, held_cents, max_cents)
  values (p_hold, p_path, v_bucket, v_day, v_actor, p_job, p_cents, v_max);
  return jsonb_build_object('ok', true, 'hold', p_hold, 'held_cents', p_cents, 'state', 'HELD', 'day', v_day,
                            'alerts', acs_private.acs_spend_note_alerts(v_day, p_caps));
end $$;
revoke all on function public.acs_spend_reserve(text, text, text, boolean, uuid, numeric, jsonb) from public, anon;
grant execute on function public.acs_spend_reserve(text, text, text, boolean, uuid, numeric, jsonb) to authenticated;

-- ── 4. Extend: a running job's hold, before its next AI request ─────────────
-- p_need: the hold the next request needs (the spend measured so far, p_spent,
-- plus the worst cost of the requests in flight and the next one). Within the
-- hold it is answered at once. Beyond it, the hold grows to p_need only when
-- the day's figure with this hold at p_need stays within the path's limit and
-- the public total (or the team cap); otherwise {"ok": false, "scope"} and
-- nothing changes. Never lowers a hold. A hold that is not HELD (settled,
-- released, unknown) is refused with scope "hold".
create or replace function public.acs_spend_extend(p_key text, p_hold text, p_spent numeric, p_need numeric,
                                                   p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  row_ acs_private.acs_spend_holds%rowtype;
  counted jsonb;
  mine numeric;
  grows boolean;
  s text;
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  if p_spent is null or p_spent < 0 or p_spent > 1000000 or p_need is null or p_need <= 0 or p_need > 100000
     or p_hold is null or not acs_private.acs_spend_caps_ok(p_caps) then
    raise exception using errcode = 'P0001', message = 'ACS_SPEND_INVALID';
  end if;
  perform acs_private.acs_spend_lock();
  select * into row_ from acs_private.acs_spend_holds h where h.hold_key = p_hold for update;
  if not found or row_.state <> 'HELD' then
    return jsonb_build_object('ok', false, 'scope', 'hold', 'hold', p_hold, 'state', row_.state);
  end if;
  grows := p_need > row_.held_cents;
  if grows then
    counted := acs_private.acs_spend_counted(row_.day);
    mine := acs_private.acs_spend_open_cents(row_.path, row_.held_cents, row_.max_cents, row_.updated_at);
    foreach s in array case when row_.bucket = 'team' then array['team'] else array[row_.path, 'total'] end loop
      if (counted ->> s)::numeric - mine + greatest(p_need, mine) > (p_caps ->> s)::numeric then
        return jsonb_build_object('ok', false, 'scope', s, 'hold', p_hold, 'held_cents', row_.held_cents,
                                  'need_cents', p_need, 'counted_cents', (counted ->> s)::numeric,
                                  'cap_cents', (p_caps ->> s)::numeric, 'day', row_.day);
      end if;
    end loop;
  end if;
  update acs_private.acs_spend_holds h
     set held_cents = greatest(h.held_cents, p_need),
         reported_cents = greatest(h.reported_cents, p_spent),
         updated_at = now()
   where h.hold_key = p_hold
  returning * into row_;
  return jsonb_build_object('ok', true, 'hold', p_hold, 'state', 'HELD', 'held_cents', row_.held_cents,
                            'alerts', case when grows then acs_private.acs_spend_note_alerts(row_.day, p_caps)
                                           else '[]'::jsonb end);
end $$;
revoke all on function public.acs_spend_extend(text, text, numeric, numeric, jsonb) from public, anon;
grant execute on function public.acs_spend_extend(text, text, numeric, numeric, jsonb) to authenticated;

-- ── 5. Settle, and a released job's hold: an unwatched design at its budget ─
-- As 20261216120000_acs_spend_ledger.sql, except that a cost not known
-- (p_cents null, or a job's measure without a full price) settles at what the
-- open hold counts: for a design not raised for ten minutes, its session budget.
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
           spent_cents = case when p_cents is null
                              then greatest(acs_private.acs_spend_open_cents(h.path, h.held_cents, h.max_cents, h.updated_at),
                                            h.reported_cents)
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
         spent_cents = case when cents is null
                            then greatest(acs_private.acs_spend_open_cents(h.path, h.held_cents, h.max_cents, h.updated_at),
                                          h.reported_cents)
                            else greatest(least(cents, greatest(h.held_cents, h.reported_cents)),
                                          h.reported_cents) end,
         basis = case when cents is null then 'reserved' else 'measured' end,
         settled_at = now(), updated_at = now()
   where h.job_id = p_job and h.state = 'HELD';
  get diagnostics settled = row_count;
  return settled;
end $$;
revoke all on function acs_private.acs_spend_settle_job(uuid, jsonb) from public, anon, authenticated;

-- ── 6. The owner's page: the lines, and the designs nobody watches ──────────
-- As 20261216120000_acs_spend_ledger.sql, plus "waiting": per path and bucket,
-- the members in line now (a place retried in the last two minutes) and those
-- who took a place today; and per row "unwatched": designs counted at their
-- session budget.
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
                                          'unknown', g.unknown, 'unwatched', g.unwatched) order by g.bucket, g.path)
        from (select h.path, h.bucket,
                     count(*) filter (where h.state = 'HELD') as open,
                     coalesce(sum(h.held_cents) filter (where h.state = 'HELD'), 0) as open_cents,
                     count(*) filter (where h.state = 'SETTLED') as settled,
                     coalesce(sum(h.spent_cents) filter (where h.state = 'SETTLED'), 0) as settled_cents,
                     count(*) filter (where h.state = 'SETTLED' and h.basis = 'reserved') as unknown,
                     count(*) filter (where h.state = 'HELD' and acs_private.acs_spend_open_cents(
                       h.path, h.held_cents, h.max_cents, h.updated_at) > h.held_cents) as unwatched
                from acs_private.acs_spend_holds h where h.day = v_day
               group by h.path, h.bucket) g), '[]'::jsonb),
    'waiting', coalesce((
      select jsonb_agg(jsonb_build_object('path', w.path, 'bucket', w.bucket, 'now', w.waiting, 'today', w.joined)
                       order by w.bucket, w.path)
        from (select coalesce(n.path, t.path) as path, coalesce(n.bucket, t.bucket) as bucket,
                     coalesce(n.waiting, 0) as waiting, coalesce(t.joined, 0) as joined
                from (select q.path, q.bucket, count(*) as waiting from acs_private.acs_spend_queue q
                       where q.day = v_day and q.seen_at >= clock_timestamp() - interval '2 minutes'
                       group by q.path, q.bucket) n
                full join (select qd.path, qd.bucket, qd.joined from acs_private.acs_spend_queue_day qd
                            where qd.day = v_day) t on t.path = n.path and t.bucket = n.bucket) w), '[]'::jsonb),
    'alerts', coalesce((
      select jsonb_agg(jsonb_build_object('scope', a.scope, 'threshold', a.threshold, 'counted_cents', a.counted_cents,
                                          'cap_cents', a.cap_cents, 'noted_at', a.noted_at) order by a.noted_at)
        from acs_private.acs_spend_alerts a where a.day = v_day), '[]'::jsonb));
end $$;
revoke all on function public.acs_spend_status() from public, anon;
grant execute on function public.acs_spend_status() to authenticated;
