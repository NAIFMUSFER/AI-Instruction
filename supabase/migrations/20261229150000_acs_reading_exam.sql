-- The exam of the reading of descriptions (acs_reading_exam.py): invented
-- descriptions that nobody who builds the reading has seen, and what the AI
-- answered to each. The server reads them one by one; the score is counted
-- outside, against labels that are not here.
--
-- NOT APPLIED BY THE BRANCH THAT ADDED IT.
--
--   acs_private.acs_reading_exam      one row per description, and its record:
--     {"state": "sent", "id", "worst_cents"} is written before a request leaves, then
--     {"state": "done", "id", "worst_cents", "raw", "usage", "seconds", "error"}.
--   public.acs_reading_exam           how far it is, what it cost, the next text.
--   public.acs_reading_exam_write     writes a record, or refuses it.
--
-- The money: all requests of all exams together stay under the ceiling below.
-- A record counts at its usage; at nothing when the service took nothing
-- (error.sent is false); in every other case, a crash too, at the most it can
-- cost. A text is asked again only when the service took nothing. The day's
-- limits are the money ledger's, beside this.
--
-- Both functions ask for an account of acs_private.acs_admin_accounts and for
-- the server's ledger key, so no browser can write a record or read a text.
-- To load an exam, as the database owner:
--   insert into acs_private.acs_reading_exam(exam, place, words) values (…);

create table if not exists acs_private.acs_reading_exam (
  exam text not null check (exam ~ '^[a-z0-9-]{1,40}$'),
  place integer not null check (place > 0),
  words text not null check (char_length(words) between 1 and 20000),
  record jsonb check (record is null or jsonb_typeof(record) = 'object'),
  written_at timestamptz,
  primary key (exam, place)
);
alter table acs_private.acs_reading_exam enable row level security;
revoke all on table acs_private.acs_reading_exam from public, anon, authenticated;

-- US cents, the owner's limit for every request of every exam in the table.
create or replace function acs_private.acs_reading_exam_ceiling()
returns numeric language sql immutable set search_path = pg_catalog, pg_temp
as $$ select 900::numeric $$;
revoke all on function acs_private.acs_reading_exam_ceiling() from public, anon, authenticated;

create or replace function acs_private.acs_reading_exam_cents(r jsonb)
returns numeric language sql immutable set search_path = pg_catalog, pg_temp
as $$
  select case
    when r is null then 0
    when r ->> 'state' = 'done' and r -> 'error' -> 'sent' = 'false'::jsonb then 0
    when r ->> 'state' = 'done' and jsonb_typeof(r -> 'usage' -> 'cents') = 'number'
      then greatest(0, (r -> 'usage' ->> 'cents')::numeric)
    when jsonb_typeof(r -> 'worst_cents') = 'number' then greatest(0, (r ->> 'worst_cents')::numeric)
    else 20 end
$$;
revoke all on function acs_private.acs_reading_exam_cents(jsonb) from public, anon, authenticated;

-- Not asked yet, or asked and taken by nobody. A text too long stays read as failed.
create or replace function acs_private.acs_reading_exam_waits(r jsonb)
returns boolean language sql immutable set search_path = pg_catalog, pg_temp
as $$
  select r is null or (r ->> 'state' is not distinct from 'done'
                       and r -> 'error' -> 'sent' is not distinct from 'false'::jsonb
                       and r -> 'error' ->> 'code' is distinct from 'FACTS_TOO_LONG')
$$;
revoke all on function acs_private.acs_reading_exam_waits(jsonb) from public, anon, authenticated;

create or replace function acs_private.acs_reading_exam_owner()
returns void language plpgsql stable set search_path = pg_catalog, pg_temp
as $$
begin
  if not coalesce(acs_private.acs_is_admin(), false) then
    raise exception using errcode = 'P0001', message = 'ACS_ADMIN_NOT_LISTED';
  end if;
end $$;
revoke all on function acs_private.acs_reading_exam_owner() from public, anon, authenticated;

create or replace function public.acs_reading_exam(p_key text)
returns jsonb language plpgsql stable security definer
set search_path = pg_catalog, pg_temp
as $$
begin
  perform acs_private.acs_reading_exam_owner();
  perform acs_private.acs_spend_refuse_key(p_key);
  return (select jsonb_build_object(
      'texts', count(*),
      'read', count(*) filter (where record ->> 'state' = 'done' and jsonb_typeof(record -> 'raw') = 'string'),
      'waiting', count(*) filter (where acs_private.acs_reading_exam_waits(record)),
      'spent_cents', coalesce(sum(acs_private.acs_reading_exam_cents(record)), 0),
      'ceiling_cents', acs_private.acs_reading_exam_ceiling())
    from acs_private.acs_reading_exam)
    || jsonb_build_object('next', (
      select jsonb_build_object('exam', e.exam, 'place', e.place, 'words', e.words)
        from acs_private.acs_reading_exam e where acs_private.acs_reading_exam_waits(e.record)
       order by e.record is not null, e.written_at, e.exam, e.place limit 1));   -- what the service refused comes last
end $$;
revoke all on function public.acs_reading_exam(text) from public, anon, authenticated;
grant execute on function public.acs_reading_exam(text) to authenticated;

-- {"ok": true}, or {"ok": false, "why": "taken" | "ceiling"} and nothing is written.
create or replace function public.acs_reading_exam_write(p_key text, p_exam text, p_place integer, p_record jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, pg_temp
as $$
declare
  was jsonb;
  spent numeric;
begin
  perform acs_private.acs_reading_exam_owner();
  perform acs_private.acs_spend_refuse_key(p_key);
  if p_record is null or p_record ->> 'state' is null or p_record ->> 'state' not in ('sent', 'done')
     or jsonb_typeof(p_record -> 'worst_cents') is distinct from 'number'
     or (p_record ->> 'worst_cents')::numeric < 0 then
    raise exception using errcode = 'P0001', message = 'ACS_SPEND_INVALID';
  end if;
  perform acs_private.acs_spend_lock();
  select e.record into was from acs_private.acs_reading_exam e where e.exam = p_exam and e.place = p_place for update;
  if not found then
    raise exception using errcode = 'P0001', message = 'ACS_SPEND_INVALID';
  end if;
  -- A request may leave once; its answer is kept once, and only that request's
  -- (a late answer to an earlier one is refused). An answer with no request
  -- before it is that of a text no request was sent for.
  if p_record ->> 'state' = 'done' and was ->> 'state' is not distinct from 'sent'
     and was ->> 'id' is not distinct from p_record ->> 'id' then
    null;
  elsif not acs_private.acs_reading_exam_waits(was)
        or (p_record ->> 'state' = 'done' and p_record -> 'error' -> 'sent' is distinct from 'false'::jsonb) then
    return jsonb_build_object('ok', false, 'why', 'taken');
  elsif p_record ->> 'state' = 'sent' then
    select coalesce(sum(acs_private.acs_reading_exam_cents(e.record)), 0) into spent from acs_private.acs_reading_exam e;
    if spent + (p_record ->> 'worst_cents')::numeric > acs_private.acs_reading_exam_ceiling() then
      return jsonb_build_object('ok', false, 'why', 'ceiling');
    end if;
  end if;
  update acs_private.acs_reading_exam e set record = p_record, written_at = now()
   where e.exam = p_exam and e.place = p_place;
  return jsonb_build_object('ok', true);
end $$;
revoke all on function public.acs_reading_exam_write(text, text, integer, jsonb) from public, anon, authenticated;
grant execute on function public.acs_reading_exam_write(text, text, integer, jsonb) to authenticated;
