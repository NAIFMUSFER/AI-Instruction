-- NOT APPLIED BY THIS BRANCH: the general manager applies it, after
-- 20261208120000_acs_journey_events.sql.
--
-- ACS 2026-12-15 (FB-03, measurement readiness): the owner's journey report
-- counted the owner's and QA's own runs, and every row since the table began.
-- public.acs_admin_journey_since is the same report (the same shape as
-- public.acs_admin_journey: for 7 and 30 days, per surface, the distinct ids
-- that reached each step, the pairs of steps, the 10 most frequent failure
-- codes), with two differences:
--
--   p_since    no row before it counts: each window starts at the later of
--              "7 (or 30) days ago" and p_since (the trial's start, which the
--              server reads from ACS_JOURNEY_TRIAL_START);
--   p_exclude  the accounts left out (the server's owner and QA list,
--              ACS_DESIGNER_USER_IDS, the same list that exempts them from
--              the free designer limit). Left out with them is every anonymous
--              id one of them used, so their visitor rows from the same
--              browser do not count either.
--
-- It only reads: unlike acs_admin_journey it deletes no row (no expiry call),
-- changes no table and no grant. Refused (ACS_ADMIN_NOT_LISTED) to anyone not
-- in acs_private.acs_admin_accounts, like the report it stands beside.
-- Deployment: the code ships first. Until this is applied PostgREST answers
-- 404 (PGRST202), the owner's page shows no journey numbers and says to apply
-- this file.

create or replace function public.acs_admin_journey_since(p_since timestamptz, p_exclude uuid[])
returns jsonb language plpgsql stable security definer
set search_path = pg_catalog, public, acs_private, pg_temp
as $$
declare
  v_days integer;
  v_side text;
  v_from timestamptz;
  v_since timestamptz := coalesce(p_since, '-infinity'::timestamptz);
  v_exclude uuid[] := coalesce(p_exclude, '{}'::uuid[]);
  agg record;
  fails jsonb;
  sides jsonb;
  windows jsonb := '[]'::jsonb;
begin
  if not acs_private.acs_is_admin() then
    raise exception using errcode = 'P0001', message = 'ACS_ADMIN_NOT_LISTED';
  end if;
  if cardinality(v_exclude) > 100 then
    raise exception using errcode = '22023', message = 'ACS_JOURNEY_EXCLUDE_TOO_LONG';
  end if;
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
             count(*) filter (where a.brief) as brief_started,
             count(*) filter (where a.preview) as preview_shown,
             count(*) filter (where a.drawn) as plan_drawn,
             count(*) filter (where a.saved) as saved,
             count(*) filter (where a.failed) as failed,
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
                   bool_or(k.event = 'brief_started') as brief,
                   bool_or(k.event = 'preview_shown') as preview,
                   bool_or(k.event = 'plan_drawn') as drawn,
                   bool_or(k.event = 'saved') as saved,
                   bool_or(k.event = 'failed') as failed
            from kept k
            group by k.anon_id) a;
      sides := sides || jsonb_build_object(v_side, jsonb_build_object(
        'ids', agg.ids,
        'reached', jsonb_build_object('brief_started', agg.brief_started, 'preview_shown', agg.preview_shown,
                                      'plan_drawn', agg.plan_drawn, 'saved', agg.saved, 'failed', agg.failed),
        'both', jsonb_build_object('brief_started>preview_shown', agg.brief_preview,
                                   'preview_shown>plan_drawn', agg.preview_drawn,
                                   'plan_drawn>saved', agg.drawn_saved),
        'failures', agg.failures));
    end loop;
    windows := windows || jsonb_build_array(jsonb_build_object('days', v_days, 'from', v_from, 'surfaces', sides));
  end loop;
  return jsonb_build_object('windows', windows, 'since', p_since, 'excluded', cardinality(v_exclude), 'as_of', now());
end $$;
revoke all on function public.acs_admin_journey_since(timestamptz, uuid[]) from public, anon;
grant execute on function public.acs_admin_journey_since(timestamptz, uuid[]) to authenticated;
