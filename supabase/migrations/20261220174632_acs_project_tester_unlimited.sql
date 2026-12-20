-- Existing testers retain two owned projects. Only a database administrator
-- can opt an enrolled account into the exception or withdraw it. A downgrade
-- leaves the account's projects and its recorded usage intact.
alter table acs_private.acs_project_testers
  add column if not exists unlimited_access boolean not null default false;
alter table acs_private.acs_project_testers enable row level security;
revoke all on table acs_private.acs_project_testers from public, anon, authenticated;

create or replace function public.acs_project_tester_unlimited()
returns boolean language sql stable security definer
set search_path = pg_catalog, pg_temp as $$
  select exists(select 1 from acs_private.acs_project_testers
                 where actor = auth.uid() and unlimited_access)
$$;
revoke all on function public.acs_project_tester_unlimited() from public, anon, authenticated;
grant execute on function public.acs_project_tester_unlimited() to authenticated;

-- The signed-in caller must also be the proposed owner. Keep the existing
-- maintenance path for statements run without a signed-in account.
create or replace function acs_private.acs_project_daily_cap()
returns trigger language plpgsql security definer
set search_path = pg_catalog, pg_temp as $$
declare
  uid uuid := auth.uid();
begin
  if uid is null or (uid = new.owner_id and public.acs_project_tester_unlimited()) then
    return new;
  end if;
  if (select count(*) from public.acs_projects p
       where p.owner_id = new.owner_id and p.created_at > now() - interval '1 day') >= 30 then
    raise exception 'ACS_PROJECT_DAILY_LIMIT' using errcode = 'P0001';
  end if;
  return new;
end $$;
revoke all on function acs_private.acs_project_daily_cap() from public, anon, authenticated;

-- Serialize admissions and changes in eligibility on the new owner's row.
-- Only that owner's status determines the two-project cap on a transfer.
create or replace function acs_private.acs_check_tester_projects()
returns trigger language plpgsql security definer
set search_path = pg_catalog, pg_temp as $$
declare
  unbounded boolean;
begin
  if tg_op = 'UPDATE' and old.owner_id = new.owner_id then return null; end if;
  update acs_private.acs_project_testers set actor = new.owner_id where actor = new.owner_id
    returning unlimited_access into unbounded;
  if found and not unbounded and exists (
      select 1 from public.acs_projects where owner_id = new.owner_id offset 2) then
    raise exception 'ACS_PROJECT_TEST_LIMIT' using errcode = 'P0001';
  end if;
  return null;
end $$;
revoke all on function acs_private.acs_check_tester_projects() from public, anon, authenticated;

-- public.acs_rate_limit_check already binds the subject and clamps every
-- configured ceiling. Preserve its validation, cleanup and BOTH global checks.
-- Only skip the caller's personal windows. No client-supplied entitlement.
create or replace function acs_private.acs_rate_limit_take(
  p_subject text, p_kind text, p_gen_hour integer, p_gen_day integer, p_edit_hour integer,
  p_global_day integer, p_now timestamptz default now())
returns jsonb language plpgsql security definer
set search_path = pg_catalog, pg_temp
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
  if p_subject = 'actor:' || auth.uid()::text and public.acs_project_tester_unlimited() then
    null;
  elsif p_kind = 'gen' then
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
