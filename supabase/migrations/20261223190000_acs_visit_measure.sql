-- ACS 2026-12-23 (measurement): the journey began at the first character typed, so
-- whoever opened the page and left was never counted, and our own accounts were left out
-- only when the server's list named them. This adds:
--
--   visited    a sixth step, first of all: the page stayed in view for three seconds
--              (public/app/core/journey.mjs). Stored like the others: a random browser id,
--              the surface, and the account when the server verified one. Nothing else.
--   acs_private.acs_internal_accounts
--              our own accounts that no other list names. Filled by a database
--              administrator only; nobody signed in can read or write it.
--   acs_admin_journey_since
--              the same report, with the new step and its pair; without the accounts of the
--              server's list, the admins, the invited test accounts and the table above;
--              and, per window, the outside accounts opened in it: how many started a
--              design, hold a version, approved one. Counts only.
--
-- It changes no row. Safe before or after the code: the earlier server ignores the new
-- keys, and the earlier page sends no "visited".

alter table acs_private.acs_journey_events drop constraint if exists acs_journey_events_event_check;
alter table acs_private.acs_journey_events add constraint acs_journey_events_event_check
  check (event in ('visited', 'brief_started', 'preview_shown', 'plan_drawn', 'saved', 'failed'));

create table if not exists acs_private.acs_internal_accounts (
  actor uuid primary key references auth.users(id) on delete cascade,
  created_at timestamptz not null default now()
);
alter table acs_private.acs_internal_accounts enable row level security;
revoke all on table acs_private.acs_internal_accounts from public, anon, authenticated;

create or replace function public.acs_journey_record(p_key text, p_anon uuid, p_account uuid, p_events jsonb)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  expected text;
  account uuid;
  stored integer := 0;
  expired integer;
begin
  select w.key_sha256 into expected from acs_private.acs_journey_writer w where w.id;
  if expected is null or p_key is null or char_length(p_key) not between 32 and 256
     or encode(sha256(convert_to(p_key, 'UTF8')), 'hex') <> expected then
    raise exception using errcode = 'P0001', message = 'ACS_JOURNEY_REFUSED';
  end if;
  expired := acs_private.acs_journey_expire(64);
  if p_anon is null or p_events is null or jsonb_typeof(p_events) <> 'array' then
    return jsonb_build_object('stored', 0, 'expired', expired);
  end if;
  if p_account is not null then
    select u.id into account from auth.users u where u.id = p_account;
  end if;
  insert into acs_private.acs_journey_events(event, surface, kind, code, anon_id, account_id, project_id)
  select v.event, v.surface, v.kind, v.code, p_anon, account,
         case when account is not null and v.project is not null and exists (
           select 1 from public.acs_project_members m where m.project_id = v.project and m.user_id = account)
         then v.project end
  from jsonb_array_elements(p_events) with ordinality as e(item, n)
  cross join lateral (
    select e.item ->> 'event' as event, e.item ->> 'surface' as surface,
           e.item ->> 'kind' as kind, e.item ->> 'code' as code,
           case when e.item ->> 'project' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
                then (e.item ->> 'project')::uuid end as project
    where jsonb_typeof(e.item) = 'object'
  ) v
  where e.n <= 20
    and v.event in ('visited', 'brief_started', 'preview_shown', 'plan_drawn', 'saved', 'failed')
    and v.surface in ('visitor', 'workspace')
    and ((v.event = 'plan_drawn' and v.kind is not null and v.kind in ('quick', 'designer'))
      or (v.event = 'saved' and v.kind is not null and v.kind in ('save', 'approve'))
      or (v.event not in ('plan_drawn', 'saved') and v.kind is null))
    and ((v.event = 'failed' and v.code is not null and char_length(v.code) between 2 and 64
          and v.code ~ '^[A-Z][A-Z0-9_]+$')
      or (v.event <> 'failed' and v.code is null));
  get diagnostics stored = row_count;
  return jsonb_build_object('stored', stored, 'expired', expired);
end $$;
revoke all on function public.acs_journey_record(text, uuid, uuid, jsonb) from public;
grant execute on function public.acs_journey_record(text, uuid, uuid, jsonb) to anon, authenticated;

create or replace function public.acs_admin_journey_since(p_since timestamptz, p_exclude uuid[])
returns jsonb language plpgsql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  v_days integer;
  v_side text;
  v_from timestamptz;
  v_since timestamptz := coalesce(p_since, '-infinity'::timestamptz);
  v_exclude uuid[];
  agg record;
  people jsonb;
  fails jsonb;
  sides jsonb;
  windows jsonb := '[]'::jsonb;
begin
  if not acs_private.acs_is_admin() then
    raise exception using errcode = 'P0001', message = 'ACS_ADMIN_NOT_LISTED';
  end if;
  if cardinality(p_exclude) > 100 then
    raise exception using errcode = '22023', message = 'ACS_JOURNEY_EXCLUDE_TOO_LONG';
  end if;
  -- Ours: the server's list, the admins, the invited test accounts and the accounts
  -- a database administrator named.
  select coalesce(array_agg(distinct o.id), '{}'::uuid[]) into v_exclude
  from (select unnest(p_exclude) as id
        union all select a.user_id from acs_private.acs_admin_accounts a
        union all select t.actor from acs_private.acs_project_testers t
        union all select i.actor from acs_private.acs_internal_accounts i) o
  where o.id is not null;
  foreach v_days in array array[7, 30] loop
    v_from := greatest(now() - make_interval(days => v_days), v_since);
    sides := '{}'::jsonb;
    foreach v_side in array array['visitor', 'workspace'] loop
      with kept as (
        select e.anon_id, e.event, e.code
        from acs_private.acs_journey_events e
        where e.surface = v_side and e.created_at >= v_from
          and (e.account_id is null or not (e.account_id = any(v_exclude)))
          and not exists (select 1 from acs_private.acs_journey_events x
                          where x.anon_id = e.anon_id and x.account_id = any(v_exclude))
      )
      select count(*) as ids,
             count(*) filter (where a.visit) as visited,
             count(*) filter (where a.brief) as brief_started,
             count(*) filter (where a.preview) as preview_shown,
             count(*) filter (where a.drawn) as plan_drawn,
             count(*) filter (where a.saved) as saved,
             count(*) filter (where a.failed) as failed,
             count(*) filter (where a.visit and a.brief) as visit_brief,
             count(*) filter (where a.brief and a.preview) as brief_preview,
             count(*) filter (where a.preview and a.drawn) as preview_drawn,
             count(*) filter (where a.drawn and a.saved) as drawn_saved,
             coalesce((select jsonb_agg(jsonb_build_object('code', f.code, 'events', f.events, 'ids', f.ids)
                                        order by f.events desc, f.code)
                       from (select k.code, count(*) as events, count(distinct k.anon_id) as ids
                             from kept k where k.event = 'failed'
                             group by k.code
                             order by count(*) desc, k.code
                             limit 10) f), '[]'::jsonb) as failures
      into agg
      from (select k.anon_id,
                   bool_or(k.event = 'visited') as visit,
                   bool_or(k.event = 'brief_started') as brief,
                   bool_or(k.event = 'preview_shown') as preview,
                   bool_or(k.event = 'plan_drawn') as drawn,
                   bool_or(k.event = 'saved') as saved,
                   bool_or(k.event = 'failed') as failed
            from kept k
            group by k.anon_id) a;
      sides := sides || jsonb_build_object(v_side, jsonb_build_object(
        'ids', agg.ids,
        'reached', jsonb_build_object('visited', agg.visited,
                                      'brief_started', agg.brief_started, 'preview_shown', agg.preview_shown,
                                      'plan_drawn', agg.plan_drawn, 'saved', agg.saved, 'failed', agg.failed),
        'both', jsonb_build_object('visited>brief_started', agg.visit_brief,
                                   'brief_started>preview_shown', agg.brief_preview,
                                   'preview_shown>plan_drawn', agg.preview_drawn,
                                   'plan_drawn>saved', agg.drawn_saved),
        'failures', agg.failures));
    end loop;
    -- The accounts opened in the window, ours left out, from the tables themselves:
    -- true whatever a browser sent. A project is made at the first sign-in, so it is not a step.
    select jsonb_build_object(
             'signed_up', count(*),
             'started', count(*) filter (where exists (
               select 1 from public.acs_workspace_jobs w where w.created_by = u.id)),
             'version', count(*) filter (where exists (
               select 1 from public.acs_plan_revisions r where r.created_by = u.id)),
             'approved', count(*) filter (where exists (
               select 1 from public.acs_projects p where p.owner_id = u.id and p.baseline_revision_id is not null)))
    into people
    from auth.users u
    where u.created_at >= v_from and not (u.id = any(v_exclude));
    windows := windows || jsonb_build_array(jsonb_build_object('days', v_days, 'from', v_from, 'surfaces', sides,
                                                               'accounts', people));
  end loop;
  return jsonb_build_object('windows', windows, 'since', p_since, 'excluded', cardinality(v_exclude), 'as_of', now());
end $$;
revoke all on function public.acs_admin_journey_since(timestamptz, uuid[]) from public, anon;
grant execute on function public.acs_admin_journey_since(timestamptz, uuid[]) to authenticated;
