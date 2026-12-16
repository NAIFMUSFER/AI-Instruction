-- FB-02 item 9: a first-in, first-out line for paid requests the money ledger
-- refused (20261216120000_acs_spend_ledger.sql).
--
-- A member whose paid start is refused because the day's money is spent takes
-- a place in the line of that path (and bucket: the owner/QA accounts have their
-- own line). Once anyone is waiting on a path, a new request on that path may
-- not start ahead of them, even when money has come free: only the first in
-- line may. The answer names the place («أنت رقم N في الانتظار»).
--
-- A place is the member's, not one click's: every retry of that member keeps it
-- (the page sends a new job id with each click). A place not retried for ten
-- minutes lapses, so a member who left does not hold the line. The line starts
-- empty each UTC day. Requests on other paths are not affected, and a path with
-- nobody waiting behaves exactly as before.
--
-- Not applied to production by this change: rehearsed on local PostgreSQL only
-- (tests/remediation/test_spend_ledger_postgres.py). Apply after
-- 20261216120000_acs_spend_ledger.sql.

create table if not exists acs_private.acs_spend_queue (
  day date not null,
  path text not null check (path in ('designer', 'quick', 'edit', 'retry', 'reading', 'photo')),
  bucket text not null check (bucket in ('public', 'team')),
  actor uuid not null,
  ticket bigint generated always as identity,
  queued_at timestamptz not null default clock_timestamp(),
  seen_at timestamptz not null default clock_timestamp(),
  primary key (day, path, bucket, actor)
);
create index if not exists acs_spend_queue_line on acs_private.acs_spend_queue (day, path, bucket, ticket);
alter table acs_private.acs_spend_queue enable row level security;
revoke all on table acs_private.acs_spend_queue from public, anon, authenticated;

-- The same reservation as before, with the line checked first, under the same
-- single advisory lock and in the same transaction.
create or replace function public.acs_spend_reserve(p_key text, p_hold text, p_path text, p_team boolean,
                                                    p_job uuid, p_cents numeric, p_caps jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  v_day date := (now() at time zone 'utc')::date;
  v_bucket text := case when p_team then 'team' else 'public' end;
  v_actor uuid := auth.uid();
  v_mine bigint;
  v_ahead integer := 0;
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
  -- Places of an earlier day, or not retried for ten minutes, lapse.
  delete from acs_private.acs_spend_queue q
   where q.day < v_day or q.seen_at < clock_timestamp() - interval '10 minutes';
  if v_actor is not null then
    select q.ticket into v_mine from acs_private.acs_spend_queue q
     where q.day = v_day and q.path = p_path and q.bucket = v_bucket and q.actor = v_actor;
    select count(*) into v_ahead from acs_private.acs_spend_queue q
     where q.day = v_day and q.path = p_path and q.bucket = v_bucket and q.actor <> v_actor
       and (v_mine is null or q.ticket < v_mine);
    if v_ahead > 0 then
      insert into acs_private.acs_spend_queue as q (day, path, bucket, actor) values (v_day, p_path, v_bucket, v_actor)
      on conflict (day, path, bucket, actor) do update set seen_at = clock_timestamp();
      return jsonb_build_object('ok', false, 'scope', 'queue', 'position', v_ahead + 1, 'cents', p_cents,
                                'day', v_day);
    end if;
  end if;
  counted := acs_private.acs_spend_counted(v_day);
  foreach s in array case when p_team then array['team'] else array[p_path, 'total'] end loop
    if (counted ->> s)::numeric + p_cents > (p_caps ->> s)::numeric then
      if v_actor is not null then
        insert into acs_private.acs_spend_queue as q (day, path, bucket, actor) values (v_day, p_path, v_bucket, v_actor)
        on conflict (day, path, bucket, actor) do update set seen_at = clock_timestamp();
      end if;
      return jsonb_build_object('ok', false, 'scope', s, 'counted_cents', (counted ->> s)::numeric,
                                'cap_cents', (p_caps ->> s)::numeric, 'cents', p_cents, 'day', v_day,
                                'position', case when v_actor is null then null else v_ahead + 1 end);
    end if;
  end loop;
  if v_actor is not null then
    delete from acs_private.acs_spend_queue q
     where q.day = v_day and q.path = p_path and q.bucket = v_bucket and q.actor = v_actor;
  end if;
  insert into acs_private.acs_spend_holds(hold_key, path, bucket, day, actor, job_id, held_cents)
  values (p_hold, p_path, v_bucket, v_day, v_actor, p_job, p_cents);
  return jsonb_build_object('ok', true, 'hold', p_hold, 'held_cents', p_cents, 'state', 'HELD', 'day', v_day,
                            'alerts', acs_private.acs_spend_note_alerts(v_day, p_caps));
end $$;
revoke all on function public.acs_spend_reserve(text, text, text, boolean, uuid, numeric, jsonb) from public, anon;
grant execute on function public.acs_spend_reserve(text, text, text, boolean, uuid, numeric, jsonb) to authenticated;
