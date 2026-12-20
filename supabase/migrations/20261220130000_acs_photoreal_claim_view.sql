-- One album reservation covers six sends. The lead has its own unique begin,
-- but two followers may read the same later view before either records a
-- provider ID. Commit this one-way claim before sending. A lost reply remains
-- uncertain and must never authorise another send, even after a restart.
alter table public.acs_photoreal_renders
  add column if not exists album_dispatch_at timestamptz;

-- The ledger remains read-only to members. Only the creator, still an editor
-- of this project, can claim one of their own pending album views.
create or replace function acs_private.acs_photoreal_claim_view(p_project uuid, p_render uuid)
returns boolean language plpgsql volatile security definer
set search_path = ''
as $$
declare
  actor_id uuid := auth.uid();
begin
  if actor_id is null or p_project is null
     or acs_private.acs_has_project_role(p_project, array['owner', 'editor']) is not true then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;

  -- A concurrent UPDATE rechecks this predicate after the first writer commits.
  update public.acs_photoreal_renders
     set album_dispatch_at = pg_catalog.clock_timestamp()
   where project_id = p_project and id = p_render and created_by = actor_id
     and kind = 'album_item' and album_id is not null and album_index between 1 and 5
     and state = 'RUNNING' and fal_request_id is null and submitted_at is null
     and album_dispatch_at is null;
  return found;
end;
$$;
revoke all on function acs_private.acs_photoreal_claim_view(uuid, uuid) from public, anon;
grant execute on function acs_private.acs_photoreal_claim_view(uuid, uuid) to authenticated;

create or replace function public.acs_photoreal_claim_view(p_project uuid, p_render uuid)
returns boolean language sql volatile security invoker
set search_path = ''
as $$
  select acs_private.acs_photoreal_claim_view(p_project, p_render);
$$;
revoke all on function public.acs_photoreal_claim_view(uuid, uuid) from public, anon;
grant execute on function public.acs_photoreal_claim_view(uuid, uuid) to authenticated;

notify pgrst, 'reload schema';
