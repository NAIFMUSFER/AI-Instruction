-- Keep classification of newly shared references in step with acs_programs.json.
-- The original reference migration is part of the reviewed migration history.
-- Only the program map changes. Existing references and consent stay untouched.
create or replace function acs_private.acs_ref_classify(p_meta jsonb)
returns text[]
language plpgsql
immutable
set search_path = ''
as $$
declare
  c_programs constant jsonb := '{"apartment": "residential", "auto_showroom": "retail", "auto_workshop": "industrial", "bank_branch": "workplace", "clinic": "healthcare", "cold_store": "industrial", "commercial": "retail", "event_hall": "hospitality", "factory": "industrial", "government": "workplace", "hospital": "healthcare", "hotel": "hospitality", "industrial": "industrial", "istiraha": "hospitality", "library": "education", "logistics": "industrial", "mixed_use": "mixed", "mosque": "worship", "office": "workplace", "parking": "parking", "residential": "residential", "resort": "hospitality", "restaurant": "hospitality", "retail": "retail", "school": "education", "university": "education", "villa": "residential", "warehouse": "industrial"}';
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

revoke all on function acs_private.acs_ref_classify(jsonb) from public, anon, authenticated;
