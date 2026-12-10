-- ACS 2026-12-11: the library of reference designs (owner 2026-12-10, option «أ»).
--
-- The quick generator and the designer may learn from designs that are ACS's own
-- or that a member approved and agreed to share. Nothing comes from the web or
-- from another company's plans, and nothing here calls a paid service.
--
-- public.acs_design_references holds a cleaned copy of each design:
--   - the building type, the storeys, the plot's width and depth, the area;
--   - each storey's rooms by role (named by role in ACS's own Arabic words and
--     numbered afresh), their rects, walls, doors, windows and loading doors,
--     and the stair a stair room states;
--   - which roles share a wall, and the side the entrance faces.
-- It never holds a project name, brief, note, chat, city, coordinates, file
-- name, e-mail or account. acs_private.acs_design_reference_of makes the copy;
-- acs_design_library.sanitize is the same copy written in Python, and
-- tests/remediation/test_design_references_postgres.py proves the two agree.
--
-- Two sources:
--   - 'example': ACS's ready examples. The general manager writes them with SQL
--     in the SQL editor, never the server or a page. tools/seed_design_references.py
--     prints that SQL; in short:
--       insert into public.acs_design_references (source, example_id, building_type,
--         typology, levels_count, plot_w, plot_d, gross_area, entrance_side,
--         program, adjacency, model)
--       select 'example', e.id, r->>'building_type', r->>'typology', ...
--       from public.acs_ready_examples e
--       cross join lateral (select acs_private.acs_design_reference_of(e.model) as r) s
--       where e.id in ('apartments', 'poolvilla', 'foodstore') and s.r is not null
--       on conflict (example_id) do update set ...;
--   - 'member': a member's approved version, only after the member ticked the box
--     «أسمح لـ ACS باستخدام هذا التصميم المعتمد مرجعًا ...». The server calls
--     acs_design_reference_share with the member's own token. The function copies
--     the member's own approved version from the database: nothing the page or the
--     server sends becomes the reference. One reference per version; asking again
--     changes nothing.
--
-- Who owns a member's reference lives apart, in acs_private, which no account
-- reads. acs_design_reference_withdraw deletes the reference at once («إيقاف
-- استخدامه مرجعًا»). Deleting the version, the project or the account deletes it
-- too (the link's cascades and its trigger).
--
-- Any signed-in account reads the cleaned copies; a visitor reads nothing; no
-- account writes the table directly. The server holds no service key
-- (20261207120000_acs_admin_page.sql): it reads with the member's own token.
-- Generation reads the library only while ACS_DESIGN_REFERENCES is "1" (render.yaml).
-- acs_design_reference_counts gives the owner's page the number of references of
-- each source, in one aggregate read.

create table if not exists public.acs_design_references (
  id             bigint generated always as identity primary key,
  source         text not null check (source in ('example', 'member')),
  example_id     text unique check (example_id ~ '^[a-z][a-z0-9_]{0,39}$'),
  building_type  text not null check (building_type ~ '^[a-z][a-z0-9_]{0,39}$'),
  typology       text check (typology ~ '^[a-z][a-z0-9_]{0,39}$'),
  levels_count   integer not null check (levels_count between 1 and 200),
  plot_w         numeric not null check (plot_w > 0 and plot_w <= 10000),
  plot_d         numeric not null check (plot_d > 0 and plot_d <= 10000),
  gross_area     numeric not null check (gross_area >= 0),
  entrance_side  text check (entrance_side in ('N', 'E', 'S', 'W')),
  program        jsonb not null check (jsonb_typeof(program) = 'object'),
  adjacency      jsonb not null check (jsonb_typeof(adjacency) = 'array'),
  model          jsonb not null check (jsonb_typeof(model) = 'object' and octet_length(model::text) <= 2000000),
  -- The day only: a member's reference is not tied to the minute of an approval.
  created_at     timestamptz not null default date_trunc('day', now()),
  check ((source = 'example') = (example_id is not null))
);

create index if not exists acs_design_references_type_idx
  on public.acs_design_references (building_type, id);

alter table public.acs_design_references enable row level security;
revoke all on table public.acs_design_references from public, anon, authenticated;
grant select on table public.acs_design_references to authenticated;
drop policy if exists acs_design_references_read on public.acs_design_references;
create policy acs_design_references_read on public.acs_design_references
  for select to authenticated using (true);

-- Whose reference it is: never readable by any account.
create table if not exists acs_private.acs_design_reference_members (
  reference_id  bigint primary key references public.acs_design_references (id) on delete cascade,
  owner_id      uuid not null references auth.users (id) on delete cascade,
  project_id    uuid not null,
  revision_id   text not null,
  created_at    timestamptz not null default now(),
  unique (project_id, revision_id),
  foreign key (project_id, revision_id)
    references public.acs_plan_revisions (project_id, revision_id) on delete cascade
);

create index if not exists acs_design_reference_members_owner_idx
  on acs_private.acs_design_reference_members (owner_id);

alter table acs_private.acs_design_reference_members enable row level security;
revoke all on table acs_private.acs_design_reference_members from public, anon, authenticated;

-- A link that goes (its version, project or account deleted) takes its reference.
create or replace function acs_private.acs_design_reference_unlinked()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from public.acs_design_references where id = old.reference_id;
  return null;
end;
$$;

revoke all on function acs_private.acs_design_reference_unlinked() from public, anon, authenticated;

drop trigger if exists acs_design_reference_unlinked on acs_private.acs_design_reference_members;
create trigger acs_design_reference_unlinked
  after delete on acs_private.acs_design_reference_members
  for each row execute function acs_private.acs_design_reference_unlinked();

-- ── The cleaned copy (acs_design_library.sanitize in Python) ───────────────
-- A JSON number within 10000, else null. A cast is only made once the type is
-- known: a string never reaches ::numeric.
create or replace function acs_private.acs_ref_num(p jsonb)
returns numeric
language sql
immutable
set search_path = ''
as $$
  select case when jsonb_typeof(p) = 'number' then
    case when abs(p::numeric) <= 10000 then p::numeric end end;
$$;

create or replace function acs_private.acs_ref_pos(p jsonb)
returns numeric
language sql
immutable
set search_path = ''
as $$
  select case when acs_private.acs_ref_num(p) > 0 then acs_private.acs_ref_num(p) end;
$$;

create or replace function acs_private.acs_ref_int(p jsonb, p_lo integer, p_hi integer)
returns integer
language sql
immutable
set search_path = ''
as $$
  select case when acs_private.acs_ref_num(p) = trunc(acs_private.acs_ref_num(p))
              and acs_private.acs_ref_num(p) between p_lo and p_hi
         then acs_private.acs_ref_num(p)::integer end;
$$;

create or replace function acs_private.acs_ref_rect(p jsonb)
returns jsonb
language sql
immutable
set search_path = ''
as $$
  select case when jsonb_typeof(p) = 'array' then
    case when jsonb_array_length(p) = 4
              and acs_private.acs_ref_num(p -> 0) is not null
              and acs_private.acs_ref_num(p -> 1) is not null
              and acs_private.acs_ref_pos(p -> 2) is not null
              and acs_private.acs_ref_pos(p -> 3) is not null
         then p end end;
$$;

-- The valid rooms of one storey template, in their order.
create or replace function acs_private.acs_ref_rooms(p_floor jsonb)
returns table (room jsonb, ord bigint)
language sql
immutable
set search_path = ''
as $$
  select e.value, e.ord
  from jsonb_array_elements(case when jsonb_typeof(p_floor -> 'rooms') = 'array'
                                 then p_floor -> 'rooms' else '[]'::jsonb end) with ordinality as e (value, ord)
  where jsonb_typeof(e.value) = 'object'
    and jsonb_typeof(e.value -> 'id') = 'string'
    and char_length(e.value ->> 'id') between 1 and 160
    and acs_private.acs_ref_rect(e.value -> 'rect') is not null
  order by e.ord;
$$;

-- acs_validate._core_key, ASCII only: 'stair_l0' and 'stair_l1' are one core.
create or replace function acs_private.acs_ref_key(p text)
returns text
language plpgsql
immutable
set search_path = ''
as $$
declare
  v text := regexp_replace(translate(p, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),
                           '[^a-z0-9_]', '_', 'g');
  v_suffix text;
begin
  foreach v_suffix in array array['_l0', '_l1', '_l2', '_l3', '_l4', '_l5', '_g', '_ground', '_typical', '_roof'] loop
    if right(v, char_length(v_suffix)) = v_suffix then
      return left(v, char_length(v) - char_length(v_suffix));
    end if;
  end loop;
  return v;
end;
$$;

-- Doors ('d'), windows ('w') or loading doors ('k'), numbered from p_start + 1.
create or replace function acs_private.acs_ref_openings(p_items jsonb, p_prefix text, p_start integer)
returns jsonb
language plpgsql
immutable
set search_path = ''
as $$
declare
  v_out jsonb := '[]'::jsonb;
  v_x jsonb;
  v_o jsonb;
  v_n integer := p_start;
  v_width jsonb;
  v_height jsonb;
  v_field text;
begin
  if jsonb_typeof(p_items) is distinct from 'array' then
    return v_out;
  end if;
  for v_x in select e.value from jsonb_array_elements(p_items) with ordinality as e (value, ord) order by e.ord loop
    continue when jsonb_typeof(v_x) <> 'object';
    if p_prefix = 'k' then
      continue when acs_private.acs_ref_num(v_x -> 'x') is null or acs_private.acs_ref_num(v_x -> 'z') is null
                 or acs_private.acs_ref_pos(v_x -> 'width') is null;
      v_n := v_n + 1;
      v_o := jsonb_build_object('id', 'k' || v_n, 'x', v_x -> 'x', 'z', v_x -> 'z', 'width', v_x -> 'width');
      if v_x -> 'edge' in ('"N"', '"E"', '"S"', '"W"') then
        v_o := v_o || jsonb_build_object('edge', v_x -> 'edge');
      end if;
      if acs_private.acs_ref_int(v_x -> 'count', 1, 100) is not null then
        v_o := v_o || jsonb_build_object('count', acs_private.acs_ref_int(v_x -> 'count', 1, 100));
      end if;
      v_out := v_out || jsonb_build_array(v_o);
      continue;
    end if;
    v_width := case when acs_private.acs_ref_pos(v_x -> 'width') is not null then v_x -> 'width'
                    when acs_private.acs_ref_pos(v_x -> 'w') is not null then v_x -> 'w' end;
    v_height := case when acs_private.acs_ref_pos(v_x -> 'height') is not null then v_x -> 'height'
                     when acs_private.acs_ref_pos(v_x -> 'h') is not null then v_x -> 'h' end;
    continue when (v_x -> 'edge') is null or v_x -> 'edge' not in ('"N"', '"E"', '"S"', '"W"')
               or acs_private.acs_ref_num(v_x -> 'offset') is null or v_width is null or v_height is null;
    v_n := v_n + 1;
    v_o := jsonb_build_object('id', p_prefix || v_n, 'edge', v_x -> 'edge', 'offset', v_x -> 'offset',
                              'width', v_width, 'height', v_height);
    if p_prefix = 'd' then
      foreach v_field in array array['kind', 'material'] loop
        if jsonb_typeof(v_x -> v_field) = 'string' and (v_x ->> v_field) ~ '^[A-Za-z][A-Za-z0-9_]{0,23}$' then
          v_o := v_o || jsonb_build_object(v_field, v_x -> v_field);
        end if;
      end loop;
      foreach v_field in array array['main', 'entrance'] loop
        if jsonb_typeof(v_x -> v_field) = 'boolean' then
          v_o := v_o || jsonb_build_object(v_field, v_x -> v_field);
        end if;
      end loop;
    elsif acs_private.acs_ref_num(v_x -> 'sill') >= 0 then
      v_o := v_o || jsonb_build_object('sill', v_x -> 'sill');
    end if;
    v_out := v_out || jsonb_build_array(v_o);
  end loop;
  return v_out;
end;
$$;

-- The stair a stair room states: sizes, the storeys it joins, the sides it starts from.
create or replace function acs_private.acs_ref_stair(p jsonb)
returns jsonb
language plpgsql
immutable
set search_path = ''
as $$
declare
  v_out jsonb := '{}'::jsonb;
  v_field text;
begin
  if jsonb_typeof(p) is distinct from 'object' then
    return v_out;
  end if;
  foreach v_field in array array['risers', 'riser_m', 'tread_m', 'tread', 'flight_w', 'flight_width_m',
                                 'flight_width', 'landing_m', 'mid_landing_m'] loop
    if acs_private.acs_ref_pos(p -> v_field) is not null then
      v_out := v_out || jsonb_build_object(v_field, p -> v_field);
    end if;
  end loop;
  foreach v_field in array array['target_level_index', 'source_level_index'] loop
    if acs_private.acs_ref_int(p -> v_field, 0, 200) is not null then
      v_out := v_out || jsonb_build_object(v_field, acs_private.acs_ref_int(p -> v_field, 0, 200));
    end if;
  end loop;
  foreach v_field in array array['first_flight', 'start', 'floor_landing_end'] loop
    if p -> v_field in ('"N"', '"E"', '"S"', '"W"') then
      v_out := v_out || jsonb_build_object(v_field, p -> v_field);
    end if;
  end loop;
  if jsonb_typeof(p -> 'type') = 'string' and (p ->> 'type') ~ '^[A-Za-z][A-Za-z0-9_]{0,23}$' then
    v_out := v_out || jsonb_build_object('type', p -> 'type');
  end if;
  if jsonb_typeof(p -> 'run') = 'string' and (p ->> 'run') ~ '^[NESW]-[NESW]$' then
    v_out := v_out || jsonb_build_object('run', p -> 'run');
  end if;
  if p -> 'to' = '"roof"' then
    v_out := v_out || '{"to": "roof"}'::jsonb;
  end if;
  if jsonb_typeof(p -> 'reaches_roof') = 'boolean' then
    v_out := v_out || jsonb_build_object('reaches_roof', p -> 'reaches_roof');
  end if;
  return v_out;
end;
$$;

-- Two rects share a wall at least 0.6 m long (acs_validate._shared_edge).
create or replace function acs_private.acs_ref_contact(a jsonb, b jsonb)
returns boolean
language sql
immutable
set search_path = ''
as $$
  select case
    when abs(ax + aw - bx) <= 0.05 or abs(bx + bw - ax) <= 0.05
      then least(az + ad, bz + bd) - greatest(az, bz) >= 0.6
    when abs(az + ad - bz) <= 0.05 or abs(bz + bd - az) <= 0.05
      then least(ax + aw, bx + bw) - greatest(ax, bx) >= 0.6
    else false end
  from (select (a ->> 0)::numeric as ax, (a ->> 1)::numeric as az, (a ->> 2)::numeric as aw,
               (a ->> 3)::numeric as ad, (b ->> 0)::numeric as bx, (b ->> 1)::numeric as bz,
               (b ->> 2)::numeric as bw, (b ->> 3)::numeric as bd) as s;
$$;

-- (building type, typology) from the plan's own type words (acs_programs.json).
create or replace function acs_private.acs_ref_classify(p_meta jsonb)
returns text[]
language plpgsql
immutable
set search_path = ''
as $$
declare
  c_programs constant jsonb := '{"apartment": "residential", "auto_showroom": "retail", "auto_workshop": "industrial", "bank_branch": "workplace", "clinic": "healthcare", "cold_store": "industrial", "commercial": "retail", "event_hall": "hospitality", "factory": "industrial", "government": "workplace", "hospital": "healthcare", "hotel": "hospitality", "industrial": "industrial", "istiraha": "hospitality", "logistics": "industrial", "mixed_use": "mixed", "mosque": "worship", "office": "workplace", "parking": "parking", "residential": "residential", "resort": "hospitality", "restaurant": "hospitality", "retail": "retail", "school": "education", "university": "education", "villa": "residential", "warehouse": "industrial"}';
  c_aliases constant jsonb := '{"apartments": "apartment", "flat": "apartment", "flats": "apartment", "home": "villa", "house": "villa", "villas": "villa", "warehouses": "warehouse"}';
  v_word text;
  v_pid text;
  v_found text[] := '{}';
begin
  if jsonb_typeof(p_meta) is distinct from 'object'
     or (jsonb_typeof(p_meta -> 'typology') is distinct from 'string'
         and jsonb_typeof(p_meta -> 'type') is distinct from 'string') then
    return array[c_programs ->> 'residential', 'residential'];
  end if;
  for v_word in
    select x.w
    from (select 1 as f, 'typology' as field union all select 2, 'type') as k
    cross join lateral regexp_split_to_table(
      case when jsonb_typeof(p_meta -> k.field) = 'string'
           then translate(p_meta ->> k.field, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')
           else '' end, '[^a-z]+') with ordinality as x (w, o)
    where x.w <> ''
    order by k.f, x.o
  loop
    v_pid := coalesce(c_aliases ->> v_word, v_word);
    if not (c_programs ? v_pid) and right(v_pid, 1) = 's' and c_programs ? left(v_pid, -1) then
      v_pid := left(v_pid, -1);
    end if;
    if c_programs ? v_pid then
      v_found := v_found || v_pid;
    end if;
  end loop;
  foreach v_pid in array v_found loop
    if v_pid <> 'residential' then
      return array[c_programs ->> v_pid, v_pid];
    end if;
  end loop;
  if cardinality(v_found) > 0 then
    return array[c_programs ->> 'residential', 'residential'];
  end if;
  return array['other', null];
end;
$$;

-- The side the ground storey's entrance faces (plan top is north), or null.
create or replace function acs_private.acs_ref_entrance(p_rooms jsonb)
returns text
language plpgsql
immutable
set search_path = ''
as $$
declare
  v_side text;
  v_role text;
  x0 numeric; z0 numeric; x1 numeric; z1 numeric;
begin
  select min((r.value -> 'rect' ->> 0)::numeric), min((r.value -> 'rect' ->> 1)::numeric),
         max((r.value -> 'rect' ->> 0)::numeric + (r.value -> 'rect' ->> 2)::numeric),
         max((r.value -> 'rect' ->> 1)::numeric + (r.value -> 'rect' ->> 3)::numeric)
    into x0, z0, x1, z1
  from jsonb_array_elements(p_rooms) as r;
  select d.value ->> 'edge' into v_side
  from jsonb_array_elements(p_rooms) with ordinality as r (value, ord)
  cross join lateral jsonb_array_elements(r.value -> 'doors') with ordinality as d (value, ord)
  where d.value -> 'main' = 'true'::jsonb or d.value -> 'entrance' = 'true'::jsonb
  order by r.ord, d.ord
  limit 1;
  if v_side is not null then
    return v_side;
  end if;
  foreach v_role in array array['entrance', 'lobby'] loop
    select d.value ->> 'edge' into v_side
    from jsonb_array_elements(p_rooms) with ordinality as r (value, ord)
    cross join lateral jsonb_array_elements(r.value -> 'doors') with ordinality as d (value, ord)
    cross join lateral (select (r.value -> 'rect' ->> 0)::numeric as x, (r.value -> 'rect' ->> 1)::numeric as z,
                               (r.value -> 'rect' ->> 2)::numeric as w, (r.value -> 'rect' ->> 3)::numeric as dd) as g
    where r.value ->> 'role' = v_role
      and abs(case d.value ->> 'edge' when 'N' then g.z - z0 when 'S' then g.z + g.dd - z1
                                      when 'W' then g.x - x0 else g.x + g.w - x1 end) <= 0.05
    order by r.ord, d.ord
    limit 1;
    if v_side is not null then
      return v_side;
    end if;
  end loop;
  return null;
end;
$$;

-- The reference record of a plan, or null when it holds no usable plan:
-- {building_type, typology, levels_count, plot_w, plot_d, gross_area,
--  entrance_side, program, adjacency, model}.
create or replace function acs_private.acs_design_reference_of(p_model jsonb)
returns jsonb
language plpgsql
immutable
set search_path = ''
as $$
declare
  c_labels constant jsonb := '{"balcony": "شرفة", "bathroom": "حمام أو دورة مياه", "bedroom": "غرفة نوم", "charging": "منطقة الشحن الكهربائي", "closet": "خزانة", "corridor": "ممر", "courtyard": "فناء", "dining": "غرفة طعام", "dressing": "غرفة ملابس", "driver_room": "غرفة سائق", "electrical": "غرفة كهرباء", "elevator": "مصعد", "ensuite": "حمام خاص", "entrance": "مدخل", "family": "صالة", "garage": "مرآب", "guest_bedroom": "غرفة ضيوف", "inspection": "منطقة الفحص", "kitchen": "مطبخ", "laundry": "غرفة غسيل", "light_well": "منور", "living": "صالة", "lobby": "بهو", "lockers": "خزائن الموظفين", "maid_room": "غرفة خادمة", "majlis": "مجلس", "master_bedroom": "غرفة نوم رئيسية", "office": "مكتب", "packing": "منطقة التغليف", "pantry": "مخزن مطبخ", "parking": "موقف سيارات", "picking": "منطقة التجهيز", "quarantine": "منطقة الحجز", "receiving": "منطقة الاستلام", "rest_room": "غرفة استراحة", "roof_deck": "سطح", "shipping": "منطقة الشحن", "staff_room": "غرفة استراحة", "stair": "درج", "stairs": "درج", "storage": "مخزن", "storage_zone": "منطقة التخزين", "store": "مخزن", "study": "مكتب", "terrace": "تراس", "toilet": "دورة مياه", "toilet_accessible": "دورة مياه لذوي الإعاقة", "wc": "دورة مياه"}';
  v_site jsonb := p_model -> 'site';
  v_floors jsonb := p_model -> 'floors';
  v_levels jsonb := p_model -> 'levels';
  v_meta jsonb := p_model -> 'meta';
  v_w numeric;
  v_d numeric;
  v_class text[];
  v_kept jsonb := '[]'::jsonb;      -- [{index, level}] by storey
  v_item jsonb;
  v_names jsonb := '{}'::jsonb;     -- original template -> tN
  v_order text[] := '{}';
  v_tmpl text;
  v_ids jsonb := '{}'::jsonb;       -- room key -> new id
  v_units jsonb := '{}'::jsonb;
  v_cores jsonb := '{}'::jsonb;
  v_n integer := 0;
  v_dn integer := 0;
  v_wn integer := 0;
  v_kn integer := 0;
  v_used text[];
  v_room jsonb;
  v_role text;
  v_key text;
  v_rid text;
  v_out_room jsonb;
  v_rooms jsonb;
  v_part jsonb;
  v_out_floors jsonb := '{}'::jsonb;
  v_out_levels jsonb := '[]'::jsonb;
  v_level jsonb;
  v_streets jsonb := '[]'::jsonb;
  v_street jsonb;
  v_out jsonb;
  v_meta_out jsonb;
  v_field text;
  v_top numeric;
  v_storeys jsonb;
  v_program jsonb;
  v_area numeric;
  v_adjacency jsonb;
begin
  if jsonb_typeof(p_model) is distinct from 'object' or jsonb_typeof(v_site) is distinct from 'object' then
    return null;
  end if;
  v_w := acs_private.acs_ref_pos(v_site -> 'w');
  v_d := acs_private.acs_ref_pos(v_site -> 'd');
  if v_w is null or v_d is null or jsonb_typeof(v_floors) is distinct from 'object'
     or jsonb_typeof(v_levels) is distinct from 'array' then
    return null;
  end if;
  v_class := acs_private.acs_ref_classify(v_meta);

  -- Storeys by index; the first of an index wins; a template with no valid room is left out.
  select coalesce(jsonb_agg(jsonb_build_object('index', s.idx, 'level', s.lv) order by s.idx), '[]'::jsonb)
    into v_kept
  from (
    select distinct on (c.idx) c.idx, c.lv
    from (
      select e.value as lv, e.ord, acs_private.acs_ref_int(e.value -> 'index', 0, 200) as idx
      from jsonb_array_elements(v_levels) with ordinality as e (value, ord)
      where jsonb_typeof(e.value) = 'object'
    ) as c
    where c.idx is not null
      and jsonb_typeof(c.lv -> 'template') = 'string'
      and exists (select 1 from acs_private.acs_ref_rooms(v_floors -> (c.lv ->> 'template')))
    order by c.idx, c.ord
  ) as s;
  if jsonb_array_length(v_kept) = 0
     or not exists (select 1 from jsonb_array_elements(v_kept) as k
                    where k.value -> 'level' -> 'kind' is distinct from '"roof"'::jsonb) then
    return null;
  end if;

  for v_item in select k.value from jsonb_array_elements(v_kept) with ordinality as k (value, ord) order by k.ord loop
    v_tmpl := v_item -> 'level' ->> 'template';
    if not (v_names ? v_tmpl) then
      v_order := v_order || v_tmpl;
      v_names := v_names || jsonb_build_object(v_tmpl, 't' || cardinality(v_order));
    end if;
  end loop;

  foreach v_tmpl in array v_order loop
    v_rooms := '[]'::jsonb;
    v_used := '{}';
    for v_room in select r.room from acs_private.acs_ref_rooms(v_floors -> v_tmpl) as r order by r.ord loop
      v_role := case when jsonb_typeof(v_room -> 'role') = 'string' and (v_room ->> 'role') ~ '^[a-z][a-z0-9_]{0,39}$'
                     then v_room ->> 'role' else 'room' end;
      v_key := acs_private.acs_ref_key(v_room ->> 'id');
      if not (v_ids ? v_key) then
        v_n := v_n + 1;
        v_ids := v_ids || jsonb_build_object(v_key, v_role || '_' || v_n);
      end if;
      v_rid := v_ids ->> v_key;
      if v_rid = any (v_used) then
        v_n := v_n + 1;
        v_rid := v_role || '_' || v_n;
      end if;
      v_used := v_used || v_rid;
      v_out_room := jsonb_build_object('id', v_rid, 'role', v_role,
                                       'name', coalesce(c_labels ->> v_role, 'فراغ'), 'rect', v_room -> 'rect');
      if jsonb_typeof(v_room -> 'unit_id') = 'string' and (v_room ->> 'unit_id') <> '' then
        if not (v_units ? (v_room ->> 'unit_id')) then
          v_units := v_units || jsonb_build_object(v_room ->> 'unit_id', 'u' || ((select count(*) from jsonb_object_keys(v_units)) + 1));
        end if;
        v_out_room := v_out_room || jsonb_build_object('unit_id', v_units -> (v_room ->> 'unit_id'));
      end if;
      if jsonb_typeof(v_room -> 'core_id') = 'string' and (v_room ->> 'core_id') <> '' then
        if not (v_cores ? (v_room ->> 'core_id')) then
          v_cores := v_cores || jsonb_build_object(v_room ->> 'core_id', 'c' || ((select count(*) from jsonb_object_keys(v_cores)) + 1));
        end if;
        v_out_room := v_out_room || jsonb_build_object('core_id', v_cores -> (v_room ->> 'core_id'));
      end if;
      if jsonb_typeof(v_room -> 'walls') = 'string'
         and (v_room ->> 'walls') = any (array['all', 'full', 'none', 'line', 'low', 'rail', 'partial']) then
        v_out_room := v_out_room || jsonb_build_object('walls', v_room -> 'walls');
      elsif jsonb_typeof(v_room -> 'walls') = 'array' then
        v_out_room := v_out_room || jsonb_build_object('walls', coalesce((
          select jsonb_agg(e.value order by e.ord)
          from jsonb_array_elements(v_room -> 'walls') with ordinality as e (value, ord)
          where e.value in ('"N"', '"E"', '"S"', '"W"')
            and not exists (select 1 from jsonb_array_elements(v_room -> 'walls') with ordinality as f (value, ord)
                            where f.ord < e.ord and f.value = e.value)), '[]'::jsonb));
      end if;
      if acs_private.acs_ref_pos(v_room -> 'wall_h') <= 100 then
        v_out_room := v_out_room || jsonb_build_object('wall_h', v_room -> 'wall_h');
      end if;
      v_part := acs_private.acs_ref_openings(v_room -> 'doors', 'd', v_dn);
      v_dn := v_dn + jsonb_array_length(v_part);
      v_out_room := v_out_room || jsonb_build_object('doors', v_part);
      v_part := acs_private.acs_ref_openings(v_room -> 'windows', 'w', v_wn);
      v_wn := v_wn + jsonb_array_length(v_part);
      v_out_room := v_out_room || jsonb_build_object('windows', v_part);
      v_part := acs_private.acs_ref_openings(v_room -> 'docks', 'k', v_kn);
      v_kn := v_kn + jsonb_array_length(v_part);
      if jsonb_array_length(v_part) > 0 then
        v_out_room := v_out_room || jsonb_build_object('docks', v_part);
      end if;
      v_part := acs_private.acs_ref_stair(v_room -> 'stair');
      if v_part <> '{}'::jsonb then
        v_out_room := v_out_room || jsonb_build_object('stair', v_part);
      end if;
      v_rooms := v_rooms || jsonb_build_array(v_out_room);
    end loop;
    v_out_floors := v_out_floors || jsonb_build_object(v_names ->> v_tmpl, jsonb_build_object('rooms', v_rooms));
  end loop;

  for v_item in select k.value from jsonb_array_elements(v_kept) with ordinality as k (value, ord) order by k.ord loop
    v_level := jsonb_build_object('id', 'L' || (v_item ->> 'index'), 'index', v_item -> 'index',
                                  'template', v_names -> (v_item -> 'level' ->> 'template'));
    if v_item -> 'level' -> 'kind' = '"roof"'::jsonb then
      v_level := v_level || '{"kind": "roof"}'::jsonb;
    end if;
    if acs_private.acs_ref_num(v_item -> 'level' -> 'elevation') is not null then
      v_level := v_level || jsonb_build_object('elevation', v_item -> 'level' -> 'elevation');
    end if;
    v_out_levels := v_out_levels || jsonb_build_array(v_level);
  end loop;

  v_meta_out := jsonb_build_object('type', coalesce(v_class[2], v_class[1]));
  if jsonb_typeof(v_meta) = 'object' and acs_private.acs_ref_int(v_meta -> 'units', 1, 1000) is not null then
    v_meta_out := v_meta_out || jsonb_build_object('units', acs_private.acs_ref_int(v_meta -> 'units', 1, 1000));
  end if;
  if jsonb_typeof(v_site -> 'streets') = 'array' then
    for v_street in select e.value from jsonb_array_elements(v_site -> 'streets') with ordinality as e (value, ord) order by e.ord loop
      v_street := case when jsonb_typeof(v_street) = 'string' then v_street
                       when jsonb_typeof(v_street) = 'object' then v_street -> 'side' end;
      if v_street in ('"N"', '"E"', '"S"', '"W"') and not (v_streets @> jsonb_build_array(v_street)) then
        v_streets := v_streets || jsonb_build_array(v_street);
      end if;
    end loop;
  end if;
  v_out := jsonb_build_object('meta', v_meta_out,
                              'site', jsonb_build_object('w', v_site -> 'w', 'd', v_site -> 'd', 'streets', v_streets));
  foreach v_field in array array['floor_height', 'wall_h', 'wall_t'] loop
    v_top := case v_field when 'floor_height' then 20 when 'wall_h' then 100 else 2 end;
    if acs_private.acs_ref_pos(p_model -> v_field) <= v_top then
      v_out := v_out || jsonb_build_object(v_field, p_model -> v_field);
    end if;
  end loop;
  v_out := v_out || jsonb_build_object('levels', v_out_levels, 'floors', v_out_floors);

  -- The numbers retrieval compares and the summary a prompt quotes.
  select coalesce(jsonb_agg(l.value order by l.ord), '[]'::jsonb) into v_storeys
  from jsonb_array_elements(v_out_levels) with ordinality as l (value, ord)
  where l.value -> 'kind' is distinct from '"roof"'::jsonb;

  select coalesce(jsonb_object_agg(s.role, s.n), '{}'::jsonb) into v_program
  from (select r.value ->> 'role' as role, count(*) as n
        from jsonb_array_elements(v_storeys) as l
        cross join lateral jsonb_array_elements(v_out_floors -> (l.value ->> 'template') -> 'rooms') as r
        group by 1) as s;

  select coalesce(sum((r.value -> 'rect' ->> 2)::numeric * (r.value -> 'rect' ->> 3)::numeric), 0) into v_area
  from jsonb_array_elements(v_storeys) as l
  cross join lateral jsonb_array_elements(v_out_floors -> (l.value ->> 'template') -> 'rooms') as r;

  select coalesce(jsonb_agg(jsonb_build_array(p.a, p.b) order by p.a collate "C", p.b collate "C"), '[]'::jsonb)
    into v_adjacency
  from (
    select distinct least(r1.value ->> 'role' collate "C", r2.value ->> 'role' collate "C") as a,
                    greatest(r1.value ->> 'role' collate "C", r2.value ->> 'role' collate "C") as b
    from (select distinct l.value ->> 'template' as t from jsonb_array_elements(v_storeys) as l) as t
    cross join lateral jsonb_array_elements(v_out_floors -> t.t -> 'rooms') with ordinality as r1 (value, ord)
    cross join lateral jsonb_array_elements(v_out_floors -> t.t -> 'rooms') with ordinality as r2 (value, ord)
    where r1.ord < r2.ord and acs_private.acs_ref_contact(r1.value -> 'rect', r2.value -> 'rect')
  ) as p;

  return jsonb_build_object(
    'building_type', v_class[1],
    'typology', v_class[2],
    'levels_count', jsonb_array_length(v_storeys),
    'plot_w', v_site -> 'w',
    'plot_d', v_site -> 'd',
    'gross_area', round(v_area, 1),
    'entrance_side', acs_private.acs_ref_entrance(v_out_floors -> (v_storeys -> 0 ->> 'template') -> 'rooms'),
    'program', v_program,
    'adjacency', v_adjacency,
    'model', v_out);
end;
$$;

revoke all on function acs_private.acs_ref_num(jsonb) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_pos(jsonb) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_int(jsonb, integer, integer) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_rect(jsonb) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_rooms(jsonb) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_key(text) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_openings(jsonb, text, integer) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_stair(jsonb) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_contact(jsonb, jsonb) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_classify(jsonb) from public, anon, authenticated;
revoke all on function acs_private.acs_ref_entrance(jsonb) from public, anon, authenticated;
revoke all on function acs_private.acs_design_reference_of(jsonb) from public, anon, authenticated;

-- ── The member's consent: share, withdraw, status ──────────────────────────
-- Share: the caller's own project, a version approved in the database; the copy is
-- made here from what the database holds. Asking again changes nothing.
create or replace function public.acs_design_reference_share(p_project uuid, p_revision text)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := (select auth.uid());
  v_model jsonb;
  v_rec jsonb;
  v_id bigint;
begin
  if v_uid is null or p_project is null
     or not exists (select 1 from public.acs_projects where id = p_project and owner_id = v_uid) then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  if p_revision is null or char_length(p_revision) not between 1 and 160 then
    raise exception using errcode = 'P0001', message = 'ACS_REFERENCE_NOT_APPROVED';
  end if;
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_project::text || '/' || p_revision, 0));
  if exists (select 1 from acs_private.acs_design_reference_members
             where project_id = p_project and revision_id = p_revision) then
    return '{"shared": true}'::jsonb;
  end if;
  select r.revision_json -> 'model' into v_model
  from public.acs_plan_revisions as r
  join public.acs_plan_approvals as a
    on a.project_id = r.project_id and a.revision_id = r.revision_id and a.model_hash = r.model_hash
  where r.project_id = p_project and r.revision_id = p_revision;
  if not found then
    raise exception using errcode = 'P0001', message = 'ACS_REFERENCE_NOT_APPROVED';
  end if;
  v_rec := acs_private.acs_design_reference_of(v_model);
  if v_rec is null then
    raise exception using errcode = 'P0001', message = 'ACS_REFERENCE_UNUSABLE';
  end if;
  insert into public.acs_design_references
    (source, building_type, typology, levels_count, plot_w, plot_d, gross_area, entrance_side,
     program, adjacency, model)
  values ('member', v_rec ->> 'building_type', v_rec ->> 'typology', (v_rec ->> 'levels_count')::integer,
          (v_rec ->> 'plot_w')::numeric, (v_rec ->> 'plot_d')::numeric, (v_rec ->> 'gross_area')::numeric,
          v_rec ->> 'entrance_side', v_rec -> 'program', v_rec -> 'adjacency', v_rec -> 'model')
  returning id into v_id;
  insert into acs_private.acs_design_reference_members (reference_id, owner_id, project_id, revision_id)
  values (v_id, v_uid, p_project, p_revision);
  return '{"shared": true}'::jsonb;
end;
$$;

-- Withdraw: the caller's own reference of this version is deleted at once.
create or replace function public.acs_design_reference_withdraw(p_project uuid, p_revision text)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_uid uuid := (select auth.uid());
begin
  if v_uid is null then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  delete from public.acs_design_references
  where id in (select m.reference_id from acs_private.acs_design_reference_members as m
               where m.project_id = p_project and m.revision_id = p_revision and m.owner_id = v_uid);
  return '{"shared": false}'::jsonb;
end;
$$;

-- Status: whether the caller shared this version, and whether the project is the
-- caller's own (only its owner is offered the box).
create or replace function public.acs_design_reference_status(p_project uuid, p_revision text)
returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_uid uuid := (select auth.uid());
begin
  if v_uid is null then
    raise exception using errcode = 'P0001', message = 'ACS_PROJECT_ACCESS_DENIED';
  end if;
  return jsonb_build_object(
    'shared', exists (select 1 from acs_private.acs_design_reference_members as m
                      where m.project_id = p_project and m.revision_id = p_revision and m.owner_id = v_uid),
    'owner', exists (select 1 from public.acs_projects as p where p.id = p_project and p.owner_id = v_uid));
end;
$$;

revoke all on function public.acs_design_reference_share(uuid, text) from public, anon;
revoke all on function public.acs_design_reference_withdraw(uuid, text) from public, anon;
revoke all on function public.acs_design_reference_status(uuid, text) from public, anon;
grant execute on function public.acs_design_reference_share(uuid, text) to authenticated;
grant execute on function public.acs_design_reference_withdraw(uuid, text) to authenticated;
grant execute on function public.acs_design_reference_status(uuid, text) to authenticated;

-- How many references there are of each source (the owner's page). It counts what
-- the caller may read anyway, as the caller: nothing about any one design.
create or replace function public.acs_design_reference_counts()
returns jsonb
language sql
stable
security invoker
set search_path = ''
as $$
  select jsonb_build_object(
    'example', count(*) filter (where r.source = 'example'),
    'member', count(*) filter (where r.source = 'member'))
  from public.acs_design_references r;
$$;

revoke all on function public.acs_design_reference_counts() from public, anon;
grant execute on function public.acs_design_reference_counts() to authenticated;
