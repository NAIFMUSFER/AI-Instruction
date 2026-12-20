-- Personal photo limits may be lifted for a verified project tester. Preserve
-- the full cost of those renders after a downgrade without exposing tester
-- membership on the project's shared gallery. No client writes to this ledger.
create table if not exists acs_private.acs_full_cost_photos (
  render_id uuid primary key references public.acs_photoreal_renders(id) on delete cascade
);
alter table acs_private.acs_full_cost_photos enable row level security;
revoke all on table acs_private.acs_full_cost_photos from public, anon, authenticated;

create or replace function acs_private.acs_mark_full_cost_photo()
returns trigger language plpgsql security definer
set search_path = pg_catalog, pg_temp as $$
begin
  if new.kind in ('image','album_item') and exists (
    select 1 from acs_private.acs_project_testers where actor = new.created_by and unlimited_access
  ) then
    insert into acs_private.acs_full_cost_photos(render_id) values (new.id);
  end if;
  return new;
end $$;
revoke all on function acs_private.acs_mark_full_cost_photo() from public, anon, authenticated;
create or replace trigger acs_mark_full_cost_photo after insert on public.acs_photoreal_renders
  for each row execute function acs_private.acs_mark_full_cost_photo();

-- Keep the existing 24h window, failure treatment and ordinary account caps.
-- Marked images and album items contribute their actual recorded prices.
create or replace function acs_private.acs_photoreal_spend(p_images integer, p_albums integer, p_videos integer)
returns numeric language sql stable security definer
set search_path = pg_catalog, pg_temp
as $$
  with cfg as (select * from acs_private.acs_photoreal_settings where id),
  counted as (
    select r.created_by, r.kind, m.render_id is not null as full_cost, sum(r.unit_price_usd) as spent
    from public.acs_photoreal_renders r
    left join acs_private.acs_full_cost_photos m on m.render_id = r.id
    cross join cfg
    where r.created_at > now() - interval '24 hours'
      and not (r.state = 'FAILED' and r.fal_request_id is null and r.submitted_at is null)
      and (r.created_by is null or not (r.created_by = any(cfg.exempt_accounts)))
    group by r.created_by, r.kind, m.render_id is not null
  )
  select coalesce(sum(case when c.full_cost then c.spent else least(c.spent, case c.kind
           when 'image' then p_images * cfg.image_price_usd
           when 'album_item' then p_albums * 6 * cfg.image_price_usd
           else p_videos * 10 * cfg.video_usd_per_second end) end), 0)
  from counted c, cfg
$$;
revoke all on function acs_private.acs_photoreal_spend(integer, integer, integer) from public, anon, authenticated;
