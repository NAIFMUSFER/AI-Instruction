-- NOT APPLIED BY THIS BRANCH: the general manager applies it, after
-- 20261216120000_acs_spend_ledger.sql, 20261216130000_acs_spend_queue.sql,
-- 20261216140000_acs_spend_extend.sql and 20261216150000_acs_spend_designer_steps.sql.
-- Every statement can run again: functions are replaced.
--
-- FB-02 round 4 (review 2026-12-15, item 3a): a hold key found again was
-- answered "again" whatever its state. A job id whose hold had been released
-- (its start refused after the hold, by the member's hourly count) or settled
-- was admitted as "the same request": its paid requests ran with no limit
-- check, the server did not release a hold it took for an earlier copy's, and
-- nothing was booked. Only a hold still HELD on the same path and UTC day is
-- the same request sent twice; any other is refused ({"ok": false, "scope":
-- "hold"}): nothing is held, booked or queued, and the server starts nothing.
-- This supersedes the found branch of 20261216120000 (line 228),
-- 20261216130000 (line 59) and 20261216140000 (lines 108-112).

-- ── 1. Reserve: a hold key is the same request only while it is open ────────
-- As 20261216140000_acs_spend_extend.sql, except the found branch.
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
    -- The same request sent twice: its hold is still open on this path today.
    if row_.state = 'HELD' and row_.path = p_path and row_.day = v_day then
      return jsonb_build_object('ok', true, 'hold', row_.hold_key, 'held_cents', row_.held_cents,
                                'state', row_.state, 'day', row_.day, 'path', row_.path, 'again', true,
                                'alerts', '[]'::jsonb);
    end if;
    -- A hold key used before and no longer open: refused, nothing held or booked.
    return jsonb_build_object('ok', false, 'scope', 'hold', 'hold', row_.hold_key, 'state', row_.state,
                              'path', row_.path, 'day', row_.day);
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

-- ── 2. The owner's page: this migration is applied ──────────────────────────
-- As 20261216150000_acs_spend_designer_steps.sql, with "migration" 20261216160000.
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
    'migration', '20261216160000',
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
