#!/usr/bin/env python3
"""Print the SQL that files ACS's ready examples in the library of reference designs.

The general manager runs the printed SQL himself, in the database's SQL editor
(20261211120000_acs_design_references.sql): the server and the pages never write
example rows. This script only prints; it connects to nothing.

The copy is made in the database by acs_private.acs_design_reference_of from the
example's own model in public.acs_ready_examples, the same cleaned copy as a member's
reference. An example with no usable plan is left out, and the last query names it.
Running the SQL again updates the rows; it never adds a second one.

    python3 tools/seed_design_references.py                      # the three ready examples
    python3 tools/seed_design_references.py apartments foodstore
"""
from __future__ import annotations

import re
import sys

# The owner's ready examples (2026-12-09): the building of flats, the villa with a
# pool and the food warehouse.
DEFAULT_IDS = ("apartments", "poolvilla", "foodstore")
SLUG = re.compile(r"[a-z][a-z0-9_]{0,39}")

COLUMNS = ("building_type", "typology", "levels_count", "plot_w", "plot_d", "gross_area",
           "entrance_side", "program", "adjacency", "model")


def sql(ids) -> str:
    bad = [i for i in ids if not SLUG.fullmatch(i)]
    if bad or not ids:
        raise SystemExit("example ids are lower-case slugs: %s" % ", ".join(bad or ["(none)"]))
    listed = ", ".join("'%s'" % i for i in ids)
    updates = ",\n  ".join("%s = excluded.%s" % (c, c) for c in COLUMNS)
    return f"""-- ACS reference designs: ACS's ready examples ({", ".join(ids)}).
-- Run by the general manager in the SQL editor; safe to run again.
insert into public.acs_design_references
  (source, example_id, building_type, typology, levels_count, plot_w, plot_d, gross_area,
   entrance_side, program, adjacency, model)
select 'example', e.id, s.r ->> 'building_type', s.r ->> 'typology', (s.r ->> 'levels_count')::integer,
       (s.r ->> 'plot_w')::numeric, (s.r ->> 'plot_d')::numeric, (s.r ->> 'gross_area')::numeric,
       s.r ->> 'entrance_side', s.r -> 'program', s.r -> 'adjacency', s.r -> 'model'
from public.acs_ready_examples as e
cross join lateral (select acs_private.acs_design_reference_of(e.model) as r) as s
where e.id in ({listed}) and s.r is not null
on conflict (example_id) do update set
  {updates};
-- The examples left out: no usable plan in their model.
select e.id as left_out from public.acs_ready_examples as e
where e.id in ({listed}) and acs_private.acs_design_reference_of(e.model) is null;
"""


if __name__ == "__main__":
    sys.stdout.write(sql(tuple(sys.argv[1:]) or DEFAULT_IDS))
