-- NOT APPLIED BY THIS BRANCH: the general manager applies it, after
-- 20261216120000_acs_spend_ledger.sql, 20261216130000_acs_spend_queue.sql,
-- 20261216140000_acs_spend_extend.sql, 20261216150000_acs_spend_designer_steps.sql
-- and 20261216160000_acs_spend_reserve_once.sql. Every statement can run again:
-- the columns are added if missing and functions are replaced.
--
-- FB-02 round 4, the general manager's decision of 2026-12-15: a design whose
-- session is paused at its cap (budget_reached), whose next step the day's
-- limit refused and whose hold is still held is NOT released by the 3-hour
-- stale rule. It waits until the next daily reset (00:00 UTC, 03:00 in Saudi
-- Arabia) after its first refusal, plus 60 minutes, so it can be given its
-- step once the day turns over. Refused again after that, the job ends
-- (DESIGNER_DAY_LIMIT: the day's limit stopped it, nothing more was charged,
-- its session is kept). One turnover at most (about 27 hours).
--
-- 1. The hold records the wait: wait_until (set at the first refusal of a
--    design's step, never moved later) and refused_at (the latest refusal;
--    cleared when a step is granted). public.acs_spend_extend writes both and
--    answers "wait_until"; the watcher's extend calls it, so a refusal with no
--    page open is recorded too.
-- 2. public.acs_release_stale_job: a design is stale 3 hours after it started
--    or after the end of its wait, whichever is later. While it waits it is
--    never released; refused again after its wait ended, it is ended with
--    DESIGNER_DAY_LIMIT; past its wait but not asked again since, it is left
--    for the next poll or the watcher, which ask the ledger again.
-- 3. The owner's page tells this migration apart ("migration" in the status).
-- 4. FB-02 round 4, the independent review: a released job's hold settles at
--    what the hold counts, never at the measure in the job's own row. That row's
--    progress is written with the member's token and its creator may update it
--    while the job runs, and acs_release_dead_job takes a worker id the member
--    can read: a member could write a low measure, release the job and book it
--    below its cost. The basis is 'reserved', so the server's own measured
--    settlement still corrects it when the job's worker is alive.

-- ── 1. The hold records a design's wait for the day's limit ─────────────────
alter table acs_private.acs_spend_holds add column if not exists wait_until timestamptz;
alter table acs_private.acs_spend_holds add column if not exists refused_at timestamptz;

-- The end of a wait that began at p_since: the next reset (00:00 UTC) plus 60 minutes.
create or replace function acs_private.acs_spend_wait_until(p_since timestamptz)
returns timestamptz language sql immutable
set search_path = pg_catalog, pg_temp
as $$
  select (((p_since at time zone 'utc')::date + 1)::timestamp + interval '60 minutes') at time zone 'utc'
$$;
revoke all on function acs_private.acs_spend_wait_until(timestamptz) from public, anon, authenticated;

-- As 20261216150000_acs_spend_designer_steps.sql, except that a design's step
-- refused by the day's limit records its wait (and answers "wait_until"), and a
-- step granted clears refused_at.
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
        -- A design's step refused by the day's limit: it waits, from its first
        -- refusal, until the next reset plus 60 minutes (never moved later).
        if row_.path = 'designer' then
          update acs_private.acs_spend_holds h
             set wait_until = coalesce(h.wait_until, acs_private.acs_spend_wait_until(now())),
                 refused_at = now()
           where h.hold_key = p_hold
          returning * into row_;
        end if;
        return jsonb_build_object('ok', false, 'scope', s, 'hold', p_hold, 'held_cents', row_.held_cents,
                                  'need_cents', p_need, 'counted_cents', (counted ->> s)::numeric,
                                  'cap_cents', (p_caps ->> s)::numeric,
                                  'day', case when moves then v_today else row_.day end,
                                  'wait_until', row_.wait_until);
      end if;
    end loop;
  end if;
  update acs_private.acs_spend_holds h
     set held_cents = greatest(h.held_cents, p_need),
         reported_cents = greatest(h.reported_cents, p_spent),
         day = case when moves then v_today else h.day end,
         refused_at = null,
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

-- ── 2. The 3-hour stale rule and a design waiting on the day's limit ────────
-- A design refused its step after its wait ended: the day's limit stopped it.
create or replace function acs_private.acs_spend_day_stopped(p_job uuid)
returns boolean language sql stable
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
  select coalesce((select h.state = 'HELD' and h.refused_at >= h.wait_until
                     from acs_private.acs_spend_holds h where h.hold_key = 'job:' || p_job::text), false)
$$;
revoke all on function acs_private.acs_spend_day_stopped(uuid) from public, anon, authenticated;

-- A design is stale 3 hours after it started or after the end of its wait,
-- whichever is later; never while it waits, nor once its wait has ended until
-- it is asked again (a poll or the watcher), and at once when that ask was
-- refused again (acs_spend_day_stopped).
create or replace function acs_private.acs_spend_design_stale(p_job uuid, p_created timestamptz)
returns boolean language sql stable
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
  select case
           when h.hold_key is null then p_created < now() - interval '3 hours'
           when h.state = 'HELD' and h.refused_at is not null then h.refused_at >= h.wait_until
           else greatest(p_created, coalesce(h.wait_until, p_created)) < now() - interval '3 hours'
         end
    from (select 1) one
    left join acs_private.acs_spend_holds h on h.hold_key = 'job:' || p_job::text
$$;
revoke all on function acs_private.acs_spend_design_stale(uuid, timestamptz) from public, anon, authenticated;

-- As 20261216120000_acs_spend_ledger.sql, except a design's stale age and its end
-- by the day's limit (above).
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
    update public.acs_workspace_jobs w
       set state = 'FAILED',
           error_code = case when w.checkpoint->>'kind' = 'designer' and acs_private.acs_spend_day_stopped(w.id)
                             then 'DESIGNER_DAY_LIMIT' else 'PROVIDER_OUTCOME_UNKNOWN' end,
           finished_at = now()
     where w.project_id = p_project
       and w.state = 'RUNNING'
       and case when w.checkpoint->>'kind' = 'designer' then acs_private.acs_spend_design_stale(w.id, w.created_at)
                else w.created_at < now() - interval '35 minutes' end
    returning w.id, w.progress
  loop
    released := released + 1;
    perform acs_private.acs_spend_settle_job(j.id, j.progress);
  end loop;
  return released;
end $$;
revoke all on function public.acs_release_stale_job(uuid) from public, anon;
grant execute on function public.acs_release_stale_job(uuid) to authenticated;

-- ── 3. The owner's page: this migration is applied ──────────────────────────
-- As 20261216160000_acs_spend_reserve_once.sql, with "migration" 20261216170000.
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
    'migration', '20261216170000',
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

-- ── 4. A released job settles at its hold, never at its row's own measure ───
-- As 20261216140000_acs_spend_extend.sql, except that p_progress (kept in the
-- signature: its callers pass it) is not read. The hold settles at what it
-- counts (its held amount; a design not raised for ten minutes, its budget),
-- never below what the server reported, with basis 'reserved'.
create or replace function acs_private.acs_spend_settle_job(p_job uuid, p_progress jsonb)
returns integer language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  settled integer;
begin
  perform acs_private.acs_spend_lock();
  update acs_private.acs_spend_holds h
     set state = 'SETTLED',
         spent_cents = greatest(acs_private.acs_spend_open_cents(h.path, h.held_cents, h.max_cents, h.updated_at),
                                h.reported_cents),
         basis = 'reserved',
         settled_at = now(), updated_at = now()
   where h.job_id = p_job and h.state = 'HELD';
  get diagnostics settled = row_count;
  return settled;
end $$;
revoke all on function acs_private.acs_spend_settle_job(uuid, jsonb) from public, anon, authenticated;
