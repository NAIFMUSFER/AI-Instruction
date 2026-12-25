-- The day's shared counts are written by the server alone.
--
-- NOT APPLIED BY THE BRANCH THAT ADDED IT.
--
-- Three functions a signed-in account could call by itself move counts that
-- every customer shares: acs_rate_limit_check spends the platform's quick
-- requests of the day (400), and acs_photoreal_begin and acs_photoreal_record
-- start, finish and fail renders that the photo budget of the day is counted
-- from. One account with its own browser token could use them up for everybody.
--
-- The server already proves itself with the spend ledger's key
-- (acs_private.acs_spend_writer; 20261216120000). This file asks the same key
-- of the two photo functions, through acs_server_photoreal_begin and
-- acs_server_photoreal_record. acs_rate_limit_check is called inside
-- acs_server_start_job already, and there by its owner, so it needs no twin.
--
-- Expand first, as 20261218130000 does:
--   1. apply this file. Nothing changes for the running server;
--   2. start the server that calls acs_server_photoreal_* (until this file is
--      there it falls back to the member's functions);
--   3. as the database owner: select acs_private.acs_close_member_counters();
--      then:                 select acs_private.acs_member_counters_closed();  -- true
-- To go back to an older server, grant the three functions of
-- acs_close_member_counters to authenticated again before starting it.

create or replace function public.acs_server_photoreal_begin(
  p_key text, p_project uuid, p_render uuid, p_kind text,
  p_lighting text default null, p_view_source text default null, p_revision text default null,
  p_album uuid default null, p_album_index integer default null, p_view_name text default null,
  p_duration integer default null, p_source uuid default null, p_end uuid default null,
  p_limit integer default null, p_cap_usd numeric default null,
  p_images integer default null, p_albums integer default null, p_videos integer default null)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, pg_temp
as $$
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  -- The member's own token still decides whose render it is and whether the
  -- project is theirs: the key never stands for a membership.
  return public.acs_photoreal_begin(p_project, p_render, p_kind, p_lighting, p_view_source, p_revision,
                                    p_album, p_album_index, p_view_name, p_duration, p_source, p_end,
                                    p_limit, p_cap_usd, p_images, p_albums, p_videos);
end $$;
revoke all on function public.acs_server_photoreal_begin(text, uuid, uuid, text, text, text, text, uuid, integer, text,
  integer, uuid, uuid, integer, numeric, integer, integer, integer) from public, anon, authenticated;
grant execute on function public.acs_server_photoreal_begin(text, uuid, uuid, text, text, text, text, uuid, integer,
  text, integer, uuid, uuid, integer, numeric, integer, integer, integer) to authenticated;

create or replace function public.acs_server_photoreal_record(
  p_key text, p_project uuid, p_render uuid, p_event text,
  p_request_id text default null, p_error_code text default null)
returns jsonb language plpgsql security definer
set search_path = pg_catalog, pg_temp
as $$
begin
  perform acs_private.acs_spend_refuse_key(p_key);
  return public.acs_photoreal_record(p_project, p_render, p_event, p_request_id, p_error_code);
end $$;
revoke all on function public.acs_server_photoreal_record(text, uuid, uuid, text, text, text)
  from public, anon, authenticated;
grant execute on function public.acs_server_photoreal_record(text, uuid, uuid, text, text, text) to authenticated;

create or replace function acs_private.acs_member_counters_closed()
returns boolean language sql stable security invoker
set search_path = pg_catalog, pg_temp
as $$
  select not exists (
    select 1
      from pg_proc p
      join pg_namespace n on n.oid = p.pronamespace and n.nspname = 'public'
      cross join (values ('authenticated'::name), ('anon'::name)) as r(member)
     where p.proname in ('acs_rate_limit_check', 'acs_photoreal_begin', 'acs_photoreal_record')
       and has_function_privilege(r.member, p.oid, 'EXECUTE'));
$$;
revoke all on function acs_private.acs_member_counters_closed() from public, anon, authenticated;

create or replace function acs_private.acs_close_member_counters()
returns void language plpgsql security invoker
set search_path = pg_catalog, pg_temp
as $$
begin
  -- Without a registered key the server could not start a photo either.
  if not exists (select 1 from acs_private.acs_spend_writer where id) then
    raise exception 'ACS_WRITER_UNREGISTERED';
  end if;
  revoke execute on function
    public.acs_rate_limit_check(text, integer, integer, integer, integer),
    public.acs_photoreal_begin(uuid, uuid, text, text, text, text, uuid, integer, text, integer, uuid, uuid,
                               integer, numeric, integer, integer, integer),
    public.acs_photoreal_record(uuid, uuid, text, text, text)
    from public, anon, authenticated;
  if not acs_private.acs_member_counters_closed() then
    raise exception 'ACS_COUNTERS_OPEN';
  end if;
end $$;
revoke all on function acs_private.acs_close_member_counters() from public, anon, authenticated;
