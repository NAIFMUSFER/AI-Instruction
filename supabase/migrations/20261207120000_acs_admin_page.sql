-- Applied to production (Supabase) on 2026-12-07 by the general manager, before this branch merged.
--
-- ACS 2026-12-07: the owner's private admin page (public/admin/, acs_admin.py):
-- what is left of the Anthropic balance, and the details behind it.
--
-- The server holds no service key: it reads the database with the signed-in
-- owner's own token, so the page's database half is two SECURITY DEFINER
-- functions that answer only the accounts of their own list. The database
-- cannot read Render's environment (ACS_ADMIN_USER_IDS, which the server checks
-- before it calls), and a member's token can call these functions directly
-- through PostgREST, so the list is kept here too:
--
--   insert into acs_private.acs_admin_accounts(user_id) values ('<the owner''s account id>');
--
-- (the page shows this line with the account's own id when the list lacks it).
--
--   acs_private.acs_admin_accounts     who may read the report; written by SQL only.
--   acs_private.acs_anthropic_balance  one row: the balance the owner read in the
--                                      Claude Console and when (Anthropic has no API
--                                      for it). The page subtracts the cost the
--                                      Cost API reports since then: an estimate.
--   public.acs_admin_set_balance       the owner's form writes that row.
--   public.acs_admin_report            one aggregate read: accounts, projects,
--                                      finished designs and quick generations,
--                                      failures by code over 7 days, the photoreal
--                                      ledger's sums (with the day's counted spend
--                                      of acs_private.acs_photoreal_spend), and
--                                      the balance row. Counts and sums only: no
--                                      account, project, brief or e-mail leaves it.
--
-- Both tables: RLS on and no grant to anon or authenticated. Both functions:
-- executable by authenticated only, refused (ACS_ADMIN_NOT_LISTED) to anyone not
-- in the list. Until this is applied PostgREST answers 404 (PGRST202) and the
-- page says to apply it; nothing else changes.

-- ── 1. Who may read the report ─────────────────────────────────────────────
create table if not exists acs_private.acs_admin_accounts (
  user_id uuid primary key references auth.users(id) on delete cascade,
  added_at timestamptz not null default now()
);
alter table acs_private.acs_admin_accounts enable row level security;
revoke all on table acs_private.acs_admin_accounts from public, anon, authenticated;

create or replace function acs_private.acs_is_admin()
returns boolean language sql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
  select auth.uid() is not null
     and exists (select 1 from acs_private.acs_admin_accounts a where a.user_id = auth.uid())
$$;
revoke all on function acs_private.acs_is_admin() from public, anon, authenticated;

-- ── 2. The balance the owner read, and when ────────────────────────────────
-- Cents, as the Cost API reports; at most USD 1,000,000. The time is on or
-- after 2026-01-01, the first day the Cost API reports.
create table if not exists acs_private.acs_anthropic_balance (
  id boolean primary key default true check (id),
  balance_cents bigint not null check (balance_cents between 0 and 100000000),
  as_of timestamptz not null check (as_of >= timestamptz '2026-01-01 00:00:00+00'),
  updated_by uuid references auth.users(id) on delete set null,
  updated_at timestamptz not null default now()
);
alter table acs_private.acs_anthropic_balance enable row level security;
revoke all on table acs_private.acs_anthropic_balance from public, anon, authenticated;

create or replace function public.acs_admin_set_balance(p_cents bigint, p_as_of timestamptz)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  saved acs_private.acs_anthropic_balance%rowtype;
begin
  if not acs_private.acs_is_admin() then
    raise exception using errcode = 'P0001', message = 'ACS_ADMIN_NOT_LISTED';
  end if;
  if p_cents is null or p_cents < 0 or p_cents > 100000000 or p_as_of is null
     or p_as_of < timestamptz '2026-01-01 00:00:00+00' or p_as_of > now() + interval '5 minutes' then
    raise exception using errcode = 'P0001', message = 'ACS_ADMIN_BALANCE_INVALID';
  end if;
  insert into acs_private.acs_anthropic_balance(id, balance_cents, as_of, updated_by, updated_at)
  values (true, p_cents, p_as_of, auth.uid(), now())
  on conflict (id) do update
     set balance_cents = excluded.balance_cents, as_of = excluded.as_of,
         updated_by = excluded.updated_by, updated_at = excluded.updated_at
  returning * into saved;
  return jsonb_build_object('cents', saved.balance_cents, 'as_of', saved.as_of, 'updated_at', saved.updated_at);
end $$;
revoke all on function public.acs_admin_set_balance(bigint, timestamptz) from public, anon;
grant execute on function public.acs_admin_set_balance(bigint, timestamptz) to authenticated;

-- ── 3. The report ──────────────────────────────────────────────────────────
-- Days and months are UTC, as the Cost API's. A job's kind follows
-- acs_workspace_http._kind_of: a design (its checkpoint's kind), a chat edit, a
-- brief read, a plan read (a generation from an uploaded plan) or a quick
-- generation. p_images / p_albums / p_videos are the server's per-account
-- allowances, passed on to acs_private.acs_photoreal_spend for the day's spend
-- as the shared cap counts it (acs_photoreal_begin's own figure).
create or replace function public.acs_admin_report(p_images integer default null, p_albums integer default null,
                                                   p_videos integer default null)
returns jsonb language plpgsql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  day_start timestamptz := date_trunc('day', now() at time zone 'UTC') at time zone 'UTC';
  month_start timestamptz := date_trunc('month', now() at time zone 'UTC') at time zone 'UTC';
  week_start timestamptz := now() - interval '7 days';
  jobs jsonb;
  failures jsonb;
  photoreal jsonb;
  balance jsonb;
begin
  if not acs_private.acs_is_admin() then
    raise exception using errcode = 'P0001', message = 'ACS_ADMIN_NOT_LISTED';
  end if;
  if coalesce(p_images, 0) < 0 or coalesce(p_albums, 0) < 0 or coalesce(p_videos, 0) < 0 then
    raise exception using errcode = 'P0001', message = 'ACS_ADMIN_BALANCE_INVALID';
  end if;

  with k as (
    select j.state, j.created_at, j.created_by,
           case when j.checkpoint->>'kind' = 'designer' then 'design'
                when j.resume_command->>'action' = 'chat_edit' then 'chat_edit'
                when j.resume_command->>'action' = 'read_brief' then 'read_brief'
                when j.resume_command->>'action' = 'generate'
                     and coalesce(j.resume_command->>'source_id', '') <> '' then 'read_plan'
                when j.resume_command->>'action' = 'generate' then 'generate'
                else 'other' end as kind
    from public.acs_workspace_jobs j
  )
  select jsonb_build_object(
    'designs', jsonb_build_object(
      'finished', count(*) filter (where kind = 'design' and state = 'SUCCEEDED'),
      'finished_month', count(*) filter (where kind = 'design' and state = 'SUCCEEDED' and created_at >= month_start),
      'finished_today', count(*) filter (where kind = 'design' and state = 'SUCCEEDED' and created_at >= day_start),
      'failed_month', count(*) filter (where kind = 'design' and state = 'FAILED' and created_at >= month_start),
      'running', count(*) filter (where kind = 'design' and state = 'RUNNING')),
    'quick', jsonb_build_object(
      'finished', count(*) filter (where kind = 'generate' and state = 'SUCCEEDED'),
      'finished_month', count(*) filter (where kind = 'generate' and state = 'SUCCEEDED' and created_at >= month_start),
      'finished_today', count(*) filter (where kind = 'generate' and state = 'SUCCEEDED' and created_at >= day_start),
      'failed_month', count(*) filter (where kind = 'generate' and state = 'FAILED' and created_at >= month_start)),
    'active_accounts_7d', count(distinct created_by) filter (where created_at >= week_start))
  into jobs from k;

  with k as (
    select case when j.checkpoint->>'kind' = 'designer' then 'design'
                when j.resume_command->>'action' = 'chat_edit' then 'chat_edit'
                when j.resume_command->>'action' = 'read_brief' then 'read_brief'
                when j.resume_command->>'action' = 'generate'
                     and coalesce(j.resume_command->>'source_id', '') <> '' then 'read_plan'
                when j.resume_command->>'action' = 'generate' then 'generate'
                else 'other' end as kind,
           left(coalesce(j.error_code, 'UNKNOWN'), 80) as code
    from public.acs_workspace_jobs j
    where j.state = 'FAILED' and j.created_at >= week_start
  ), grouped as (
    select kind, code, count(*) as n from k group by kind, code order by n desc, kind, code limit 50
  )
  select coalesce(jsonb_agg(jsonb_build_object('kind', kind, 'code', code, 'count', n)
                            order by n desc, kind, code), '[]'::jsonb)
  into failures from grouped;

  -- A render was (or may have been) sent unless it FAILED with no request id
  -- and no time it was sent: the ledger's own condition (acs_photoreal_spend).
  select jsonb_build_object(
    'spend_24h_usd', coalesce(sum(r.unit_price_usd) filter (where r.created_at > now() - interval '24 hours'), 0),
    'spend_today_usd', coalesce(sum(r.unit_price_usd) filter (where r.created_at >= day_start), 0),
    'spend_month_usd', coalesce(sum(r.unit_price_usd) filter (where r.created_at >= month_start), 0),
    'images_month', count(*) filter (where r.kind = 'image' and r.created_at >= month_start),
    'albums_month', count(distinct r.album_id) filter (where r.kind = 'album_item' and r.created_at >= month_start),
    'videos_month', count(*) filter (where r.kind = 'video' and r.created_at >= month_start),
    'counted_24h_usd', acs_private.acs_photoreal_spend(p_images, p_albums, p_videos))
  into photoreal
  from public.acs_photoreal_renders r
  where r.created_at >= least(month_start, now() - interval '24 hours')
    and not (r.state = 'FAILED' and r.fal_request_id is null and r.submitted_at is null);

  select jsonb_build_object('cents', b.balance_cents, 'as_of', b.as_of, 'updated_at', b.updated_at)
  into balance from acs_private.acs_anthropic_balance b where b.id;

  return jsonb_build_object(
    'day_start', day_start,
    'month_start', month_start,
    'balance', balance,
    'accounts', jsonb_build_object('total', (select count(*) from auth.users),
                                   'active_7d', jobs->'active_accounts_7d'),
    'projects', jsonb_build_object('total', (select count(*) from public.acs_projects),
                                   'new_7d', (select count(*) from public.acs_projects p
                                              where p.created_at >= week_start)),
    'designs', jobs->'designs',
    'quick', jobs->'quick',
    'failures_7d', failures,
    'photoreal', photoreal);
end $$;
revoke all on function public.acs_admin_report(integer, integer, integer) from public, anon;
grant execute on function public.acs_admin_report(integer, integer, integer) to authenticated;
