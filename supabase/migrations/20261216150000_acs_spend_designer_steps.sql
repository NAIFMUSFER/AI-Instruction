-- NOT APPLIED BY THIS BRANCH: the general manager applies it, after
-- 20261216120000_acs_spend_ledger.sql, 20261216130000_acs_spend_queue.sql and
-- 20261216140000_acs_spend_extend.sql. Every statement can run again: functions
-- are replaced.
--
-- FB-02, the general manager's decisions of 2026-12-15 (round 3):
--
-- 1. A design's session cap on the provider is its hold. The server starts the
--    session capped at its first hold (the hold's max_cents is that figure, so
--    a design started from now on is counted at its hold, watched or not). When
--    the session pauses at its cap, the hold grows by one step through
--    public.acs_spend_extend, under the ledger's lock, and only then is the
--    session's cap set to the same figure. Refused, the session stays paused and
--    spends nothing more. A design started before this rule (its session cap of
--    max_cents above its hold) is still counted at that cap when unwatched.
-- 2. A raise is never refused, so its margin stops at the session's cap: past
--    it the session pauses. The hold is never below what was spent (the request
--    that crosses the cap completes).
-- 3. A hold of an earlier UTC day that must grow moves to today, all of it, and
--    is checked against today's figure: a design paused overnight resumes on
--    today's limit (the day turns at 03:00 in Saudi Arabia).
-- 4. The server's own watcher of designs no page follows, which has no member's
--    token: public.acs_spend_watch_* for the anon role with the ledger key,
--    designer holds only. It lists the open designs no poll has touched lately,
--    with their running jobs' sessions, and raises, extends or settles them as a
--    poll would. It reads its list from here, so a restart loses nothing.
-- 5. The owner's page tells this migration apart ("migration" in the status).

-- ── 1. Raise: the margin within the session's cap ───────────────────────────
-- As 20261216120000_acs_spend_ledger.sql, except that a hold with max_cents (a
-- design) is raised to greatest(held, spent, least(spent + margin, max_cents)).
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
         held_cents = greatest(h.held_cents, p_spent,
                               least(p_spent + p_margin, coalesce(h.max_cents, p_spent + p_margin))),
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

-- ── 2. Extend: a hold of an earlier day grows on today's figure ─────────────
-- As 20261216140000_acs_spend_extend.sql, except that a hold of an earlier UTC
-- day that grows is checked against today's figure with all of it (it is not in
-- today's figure yet) and, granted, moves to today.
create or replace function public.acs_spend_extend(p_key text, p_hold text, p_spent numeric, p_need numeric,
                                                   p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  v_today date := (now() at time zone 'utc')::date;
  row_ acs_private.acs_spend_holds%rowtype;
  counted jsonb;
  mine numeric;
  less numeric;
  grows boolean;
  moves boolean;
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
  moves := grows and row_.day < v_today;
  if grows then
    counted := acs_private.acs_spend_counted(case when moves then v_today else row_.day end);
    mine := acs_private.acs_spend_open_cents(row_.path, row_.held_cents, row_.max_cents, row_.updated_at);
    -- Moving, the hold is not in today's figure: nothing of it to take out.
    less := case when moves then 0 else mine end;
    foreach s in array case when row_.bucket = 'team' then array['team'] else array[row_.path, 'total'] end loop
      if (counted ->> s)::numeric - less + greatest(p_need, mine) > (p_caps ->> s)::numeric then
        return jsonb_build_object('ok', false, 'scope', s, 'hold', p_hold, 'held_cents', row_.held_cents,
                                  'need_cents', p_need, 'counted_cents', (counted ->> s)::numeric,
                                  'cap_cents', (p_caps ->> s)::numeric,
                                  'day', case when moves then v_today else row_.day end);
      end if;
    end loop;
  end if;
  update acs_private.acs_spend_holds h
     set held_cents = greatest(h.held_cents, p_need),
         reported_cents = greatest(h.reported_cents, p_spent),
         day = case when moves then v_today else h.day end,
         updated_at = now()
   where h.hold_key = p_hold
  returning * into row_;
  return jsonb_build_object('ok', true, 'hold', p_hold, 'state', 'HELD', 'held_cents', row_.held_cents,
                            'day', row_.day,
                            'alerts', case when grows then acs_private.acs_spend_note_alerts(row_.day, p_caps)
                                           else '[]'::jsonb end);
end $$;
revoke all on function public.acs_spend_extend(text, text, numeric, numeric, jsonb) from public, anon;
grant execute on function public.acs_spend_extend(text, text, numeric, numeric, jsonb) to authenticated;

-- ── 3. The server's watcher: the anon role with the ledger key ──────────────
-- Every function refuses a call without the registered key (ACS_SPEND_REFUSED)
-- and touches designer holds only; another hold is answered {"ok": false,
-- "scope": "hold"} and left as it is.
create or replace function acs_private.acs_spend_designer_hold(p_hold text)
returns boolean language sql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
  select exists (select 1 from acs_private.acs_spend_holds h where h.hold_key = p_hold and h.path = 'designer')
$$;
revoke all on function acs_private.acs_spend_designer_hold(text) from public, anon, authenticated;

-- The open designs no poll has touched for p_quiet_seconds, oldest first, with
-- their running jobs' sessions (at most 200 a pass).
create or replace function public.acs_spend_watch_designs(p_key text, p_quiet_seconds integer)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  if p_quiet_seconds is null or p_quiet_seconds < 10 or p_quiet_seconds > 3600 then
    raise exception using errcode = 'P0001', message = 'ACS_SPEND_INVALID';
  end if;
  return jsonb_build_object('ok', true, 'designs', coalesce((
    select jsonb_agg(jsonb_build_object('hold', d.hold_key, 'job_id', d.job_id, 'project_id', d.project_id,
                                        'session_id', d.session_id, 'held_cents', d.held_cents,
                                        'max_cents', d.max_cents) order by d.updated_at)
      from (select h.hold_key, h.job_id, j.project_id, j.checkpoint ->> 'session_id' as session_id, h.held_cents,
                   h.max_cents, h.updated_at
              from acs_private.acs_spend_holds h
              join public.acs_workspace_jobs j on j.id = h.job_id
             where h.state = 'HELD' and h.path = 'designer'
               and h.updated_at < now() - make_interval(secs => p_quiet_seconds)
               and j.state = 'RUNNING' and j.checkpoint ->> 'kind' = 'designer'
               and coalesce(j.checkpoint ->> 'session_id', '') ~ '^sesn_[A-Za-z0-9]{8,64}$'
             order by h.updated_at
             limit 200) d), '[]'::jsonb));
end $$;
revoke all on function public.acs_spend_watch_designs(text, integer) from public, authenticated;
grant execute on function public.acs_spend_watch_designs(text, integer) to anon;

create or replace function public.acs_spend_watch_raise(p_key text, p_hold text, p_spent numeric, p_margin numeric,
                                                        p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  if not acs_private.acs_spend_designer_hold(p_hold) then
    return jsonb_build_object('ok', false, 'scope', 'hold', 'hold', p_hold, 'state', null, 'alerts', '[]'::jsonb);
  end if;
  return public.acs_spend_raise(p_key, p_hold, p_spent, p_margin, p_caps);
end $$;
revoke all on function public.acs_spend_watch_raise(text, text, numeric, numeric, jsonb) from public, authenticated;
grant execute on function public.acs_spend_watch_raise(text, text, numeric, numeric, jsonb) to anon;

create or replace function public.acs_spend_watch_extend(p_key text, p_hold text, p_spent numeric, p_need numeric,
                                                         p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  if not acs_private.acs_spend_designer_hold(p_hold) then
    return jsonb_build_object('ok', false, 'scope', 'hold', 'hold', p_hold, 'state', null);
  end if;
  return public.acs_spend_extend(p_key, p_hold, p_spent, p_need, p_caps);
end $$;
revoke all on function public.acs_spend_watch_extend(text, text, numeric, numeric, jsonb) from public, authenticated;
grant execute on function public.acs_spend_watch_extend(text, text, numeric, numeric, jsonb) to anon;

-- A known cost only: an unknown end is the member's poll's to settle.
create or replace function public.acs_spend_watch_settle(p_key text, p_hold text, p_cents numeric, p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  if p_cents is null then
    raise exception using errcode = 'P0001', message = 'ACS_SPEND_INVALID';
  end if;
  if not acs_private.acs_spend_designer_hold(p_hold) then
    return jsonb_build_object('ok', false, 'scope', 'hold', 'hold', p_hold, 'state', null);
  end if;
  return public.acs_spend_settle(p_key, p_hold, p_cents, p_caps);
end $$;
revoke all on function public.acs_spend_watch_settle(text, text, numeric, jsonb) from public, authenticated;
grant execute on function public.acs_spend_watch_settle(text, text, numeric, jsonb) to anon;

-- ── 4. The owner's page: this migration is applied ──────────────────────────
-- As 20261216140000_acs_spend_extend.sql, plus "migration" and, per row,
-- "unwatched" counting only the designs started before the step rule.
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
    'migration', '20261216150000',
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
