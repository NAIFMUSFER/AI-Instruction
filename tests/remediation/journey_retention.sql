-- Disposable migrated PostgreSQL only. The harness first sets
-- acs.test_database = 'disposable' on an empty local connection.
-- No keys, accounts or projects from any hosted environment are used.
begin;
do $$
begin
  if current_setting('acs.test_database', true) is distinct from 'disposable'
    or exists (select from auth.users)
    or exists (select from acs_private.acs_journey_writer)
    or exists (select from acs_private.acs_journey_events) then
    raise exception 'Empty local test database required';
  end if;
  if has_function_privilege('authenticated', 'public.acs_journey_record(text,uuid,uuid,jsonb)', 'EXECUTE')
    or not has_function_privilege('anon', 'public.acs_journey_record(text,uuid,uuid,jsonb)', 'EXECUTE')
    or has_function_privilege('anon', 'acs_private.acs_journey_expire(integer)', 'EXECUTE')
    or has_function_privilege('authenticated', 'acs_private.acs_journey_expire(integer)', 'EXECUTE') then
    raise exception 'Unexpected writer grant';
  end if;
end $$;

select set_config('acs.test_writer', gen_random_uuid()::text, true);
insert into acs_private.acs_journey_writer(id, key_sha256)
  values (true, encode(sha256(convert_to(current_setting('acs.test_writer'), 'UTF8')), 'hex'));
insert into acs_private.acs_journey_events(created_at, event, surface, anon_id)
  select now() - interval '181 days', 'visited', 'visitor', gen_random_uuid() from generate_series(1,65);
insert into acs_private.acs_journey_events(created_at, event, surface, anon_id)
  values (now() - interval '180 days', 'visited', 'visitor', gen_random_uuid()),
         (now(), 'visited', 'visitor', gen_random_uuid());

set local role anon;
do $$
declare
  writer text := current_setting('acs.test_writer');
begin
  begin
    perform public.acs_journey_record(null, null, null, '[]');
    raise exception 'Writer proof required';
  exception when raise_exception then
    if sqlerrm <> 'ACS_JOURNEY_REFUSED' then raise; end if;
  end;
  if public.acs_journey_record(writer, null, null, '[]') <> '{"stored":0,"expired":64}'::jsonb
    then raise exception 'Expected a bounded first batch'; end if;
  if public.acs_journey_record(writer, null, null, '[]') <> '{"stored":0,"expired":1}'::jsonb
    then raise exception 'Expected one remaining overdue event'; end if;
  if public.acs_journey_record(writer, null, null, '[]') <> '{"stored":0,"expired":0}'::jsonb
    then raise exception 'Empty cleanup must be idempotent'; end if;
  if public.acs_journey_record(writer, gen_random_uuid(), null,
       '[{"event":"visited","surface":"visitor"}]') <> '{"stored":1,"expired":0}'::jsonb
    then raise exception 'Real events must still work'; end if;
end $$;
reset role;
do $$
begin
  if (select count(*) from acs_private.acs_journey_events) <> 3
    or (select min(created_at) from acs_private.acs_journey_events) <> now() - interval '180 days' then
    raise exception 'Preserve recent and boundary events and never record a cleanup as a visit';
  end if;
end $$;

-- A server rollback can still call the legacy admin RPC. The additional
-- account allowlist is required for both versions.
alter table auth.users add column if not exists created_at timestamptz default now();
insert into auth.users(id) values ('00000000-0000-4000-8000-00000000000a'), ('00000000-0000-4000-8000-00000000000b');
insert into acs_private.acs_admin_accounts(user_id) values ('00000000-0000-4000-8000-00000000000a');
insert into auth.users(id) values ('00000000-0000-4000-8000-00000000000c');
insert into public.acs_projects(id, owner_id, name)
 values ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-00000000000a', 'Disposable');
insert into public.acs_project_members(project_id, user_id, role)
 values ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-00000000000b', 'viewer'),
        ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-00000000000c', 'editor');
set local role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-4000-8000-00000000000b', true);
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-00000000000b"}', true);
do $$
begin
  if current_user <> 'authenticated' or auth.uid() is distinct from '00000000-0000-4000-8000-00000000000b'::uuid
    or not row_security_active('public.acs_project_members') then
    raise exception 'Viewer checks require the authenticated role, its subject and active RLS';
  end if;
  delete from public.acs_project_members where user_id <> auth.uid();
  if found then raise exception 'A member cannot remove another member'; end if;
  update public.acs_project_members set role = 'editor' where user_id = auth.uid();
  if found then raise exception 'A viewer cannot promote themselves'; end if;
  delete from public.acs_project_members where user_id = auth.uid();
  if not found then raise exception 'A non-owner may leave'; end if;
  begin
    perform public.acs_admin_journey();
    raise exception 'Legacy report must require owner access';
  exception when raise_exception then
    if sqlerrm <> 'ACS_ADMIN_NOT_LISTED' then raise; end if;
  end;
  begin
    perform public.acs_admin_journey_since(now(), '{}'::uuid[]);
    raise exception 'New report must require owner access';
  exception when raise_exception then
    if sqlerrm <> 'ACS_ADMIN_NOT_LISTED' then raise; end if;
  end;
end $$;
select set_config('request.jwt.claim.sub', '00000000-0000-4000-8000-00000000000a', true);
select set_config('request.jwt.claims', '{"sub":"00000000-0000-4000-8000-00000000000a"}', true);
do $$
begin
  if current_user <> 'authenticated' or auth.uid() is distinct from '00000000-0000-4000-8000-00000000000a'::uuid
    or not row_security_active('public.acs_project_members') then
    raise exception 'Owner checks require the authenticated role, its subject and active RLS';
  end if;
  if (select count(*) from public.acs_project_members) <> 2
    or exists (select from public.acs_project_members where user_id = '00000000-0000-4000-8000-00000000000b') then
    raise exception 'The viewer alone must have left';
  end if;
  delete from public.acs_project_members where user_id = auth.uid();
  if found then raise exception 'The owner cannot leave'; end if;
  update public.acs_project_members set role = 'viewer' where role = 'editor';
  if not found then raise exception 'The owner may update a member role'; end if;
  delete from public.acs_project_members where user_id <> auth.uid();
  if not found then raise exception 'The owner may remove another member'; end if;
  if jsonb_typeof(public.acs_admin_journey()->'windows') is distinct from 'array'
    or jsonb_typeof(public.acs_admin_journey_since(now(), '{}'::uuid[])->'windows') is distinct from 'array' then
    raise exception 'Owner must retain access to both reports';
  end if;
end $$;
reset role;
do $$
begin
  if (select count(*) from public.acs_project_members) <> 1
    or not exists (select from public.acs_project_members where role = 'owner'
      and user_id = '00000000-0000-4000-8000-00000000000a'
      and project_id = '00000000-0000-4000-8000-000000000001') then
    raise exception 'Only the original owner membership must remain';
  end if;
end $$;
rollback;
do $$
begin
  if exists (select from auth.users)
    or exists (select from acs_private.acs_journey_writer)
    or exists (select from acs_private.acs_journey_events)
    or exists (select from public.acs_projects where id = '00000000-0000-4000-8000-000000000001') then
    raise exception 'The retention fixture must roll back completely';
  end if;
  raise notice 'PASS idle expiry, active membership RLS, both admin reports and fixture rollback';
end $$;
