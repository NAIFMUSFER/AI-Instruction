"""P3: the counts acs_plan_review._program holds a plan to (level_count, flats, rooms in each flat or storey, the building,
the land's two sides). A row of these never goes through acs_brief_check._measured."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tiny import *
import acs_plan_review as R

TEXT = "نص يقول ما يريده صاحبه"


def head(t):
    print("\n== " + t)


def go(title, model, metric, expected, text=TEXT, **kw):
    one = row(metric, expected, evidence=text.split()[0], **kw)
    found = R._program(model, text, [one])
    if not found:
        return print("ok        " + title)
    for f in found:
        print("%-9s %s\n            %s | %s" % ("asked" if "ask" in f else "HOLDS", title, f["code"], f.get("message", "")[:170]))
        if f.get("ask"):
            print("            ask: fahimna=%s · drawn=%s" % (f["ask"]["understood"], f["ask"]["drawn"]))


head("STOREYS level_count (SCHEMA: value = storeys above the street with the ground; a basement or annex is NOT counted)")
two = plan([GROUND, FIRST], {"g": beds(1), "u": beds(1)})
for n in (1, 2, 3):
    go("G+L1 · %d" % n, two, "level_count", n)
bas = plan([BASEMENT, GROUND, FIRST], {"b": beds(1), "g": beds(1), "u": beds(1)})
go("basement + G + L1 · 2 (as SCHEMA counts)", bas, "level_count", 2)
go("basement + G + L1 · 3 («three storeys» met by a basement) · WANT mismatch", bas, "level_count", 3)
an = plan([GROUND, FIRST, ANNEX], {"g": beds(1), "u": beds(1), "r": beds(1)})
go("G + L1 + annex · 2, the text names no annex", an, "level_count", 2)
go("G + L1 + annex · 2, the text names one", an, "level_count", 2, text="فيلا دورين وملحق علوي")
go("G + L1 + annex · 3 («three storeys» met by an annex) · WANT mismatch", an, "level_count", 3)
go("G+L1 · min 2 on level_count (bound is not read) with 2 drawn", two, "level_count", 2, bound="min")
go("G+L1 · min 1 · WANT ok", two, "level_count", 1, bound="min")
three = plan([GROUND, FIRST, SECOND], {"g": beds(1), "u": beds(1)})
go("G+L1+L2 · min 2 · WANT ok", three, "level_count", 2, bound="min")

head("FLATS unit_count, unit_count_per_level")
f = plan([GROUND, FIRST, SECOND], {"g": [r("lob", "بهو", "lobby")], "u": flat(1) + flat(2)}, kind="apartment", site=(60, 30), at=(1, 1))
go("G a lobby, 2 + 2 flats · building 4", f, "unit_count", 4)
go("the same · building 5", f, "unit_count", 5)
go("the same · building, min 3 (bound not read) · WANT ok", f, "unit_count", 3, bound="min")
go("the same · 2 in each storey · the ground is a lobby · WANT ok", f, "unit_count_per_level", 2)
full = plan([GROUND, FIRST], {"g": flat(1) + flat(2), "u": flat(1) + flat(2)}, kind="apartment", site=(60, 30), at=(1, 1))
go("2 on every storey · 2 in each storey", full, "unit_count_per_level", 2)

head("ROOMS IN EACH FLAT room_count_per_unit")
go("2 bedrooms in each flat · bedroom 2", full, "room_count_per_unit", 2, role="bedroom")
go("the same · bedroom 3", full, "room_count_per_unit", 3, role="bedroom")
go("the same · bedroom min 1 (bound not read) · WANT ok", full, "room_count_per_unit", 1, role="bedroom", bound="min")
mix = plan([GROUND], {"g": flat(1, 2) + flat(2, 3)}, kind="apartment", site=(80, 30), at=(1, 1))
go("flats of 2 and 3 bedrooms · bedroom 2 · WANT mismatch", mix, "room_count_per_unit", 2, role="bedroom")
wcs = plan([GROUND], {"g": flat(1, 2, 2, "wc") + flat(2, 2, 2, "wc")}, kind="apartment", site=(80, 30), at=(1, 1))
go("bathrooms drawn role 'wc', asked role 'bathroom' 2 (exact role, no family) · WANT ok", wcs, "room_count_per_unit", 2, role="bathroom")
ms = plan([GROUND], {"g": [dict(x, role="master_bedroom") if x["id"].endswith("bed0") else x for x in flat(1) + flat(2)]}, kind="apartment", site=(80, 30), at=(1, 1))
go("one of the 2 bedrooms is a master · bedroom 2 (exact role) · WANT ok", ms, "room_count_per_unit", 2, role="bedroom")
one = plan([GROUND, FIRST], {"g": beds(2), "u": beds(3)})
go("no unit_id in the plan · bedroom 2", one, "room_count_per_unit", 2, role="bedroom")

head("ROOMS ON ONE STOREY room_count_by_level, room_count")
bb = plan([BASEMENT, GROUND, FIRST], {"b": beds(1), "g": beds(2), "u": beds(3)})
for lv, n in ((0, 2), (1, 3), (-1, 1)):
    go("basement 1, G 2, L1 3 · bedroom %d at level %d" % (n, lv), bb, "room_count_by_level", n, role="bedroom", level=lv)
go("room_count bedroom 6 in the building", bb, "room_count", 6, role="bedroom")
go("room_count bedroom 3 of template u", bb, "room_count", 3, role="bedroom", template="u")

head("THE BUILDING building_width_m, building_depth_m, building_target_area_m2")
sq = plan([GROUND, FIRST], {"g": [r("a", "صالة", "living", 11.8, 14.8)], "u": [r("a", "صالة", "living", 11.8, 14.8)]}, site=(20, 25), at=(4, 5))
go("rect 12x15 on a 20x25 land, no plot rules in the plan · building_width 12", sq, "building_width_m", 12.0)
sr = plan([GROUND], {"g": [r("a", "صالة", "living", 11.8, 14.8)]}, site=(20, 25), at=(4, 5), meta={"acs_plot_rules": {"building_footprint": [4, 5, 12, 15]}})
go("the same with plot rules · 12", sr, "building_width_m", 12.0)
go("the same with plot rules · 16 (a maximum: a building 4 m narrower passes) · WANT mismatch", sr, "building_width_m", 16.0)
go("the same with plot rules · 10", sr, "building_width_m", 10.0)
go("two storeys of 180 m2 · FACT footprint 180 put as building_target_area · WANT ok", sq, "building_target_area_m2", 180.0)
go("the same · 360 (the sum of the storeys)", sq, "building_target_area_m2", 360.0)

head("THE LAND'S SIDES site_width_m, site_depth_m (along the street)")
for street in (None, "S", "E"):
    ld = plan([GROUND], {"g": beds(1)}, site=(20, 30))
    if street:
        ld["site"]["street_sides"] = [street]
    go("20x30 · street %s · width 20" % street, ld, "site_width_m", 20.0)
    go("20x30 · street %s · width 30" % street, ld, "site_width_m", 30.0)

head("ROLE AREAS min_space_area_by_role_m2 / max (the SUM of the role, on the wall lines)")
ka = plan([GROUND, FIRST], {"g": [r("k", "مطبخ", "kitchen", 4, 5)], "u": [r("k", "مطبخ", "kitchen", 2, 3)]})
go("kitchens 20 and 6 clear · min 20", ka, "min_space_area_by_role_m2", 20.0, role="kitchen")
go("the same · min 30 (the sum on the lines is 21.84 + 7.04)", ka, "min_space_area_by_role_m2", 30.0, role="kitchen")
go("the same · max 21 for one kitchen · WANT ok", ka, "max_space_area_by_role_m2", 21.0, role="kitchen")

head("DOCKS BY SIDE min_dock_count, dock_count with edge")
dk = plan([GROUND], {"g": [r("h", "صالة التخزين", "storage_hall", 20, 20, docks=[{"id": "d1", "edge": "S", "count": 2}, {"id": "d2", "edge": "N", "count": 1}])]}, kind="warehouse", site=(60, 60))
go("2 on S, 1 on N · dock_count 2 edge S", dk, "dock_count", 2, edge="S")
go("the same · dock_count 3 edge S", dk, "dock_count", 3, edge="S")
go("the same · min 1 edge N", dk, "min_dock_count", 1, edge="N")
off = plan([GROUND], {"g": [r("h", "ورشة", "workshop", 20, 20, docks=[{"id": "d1", "edge": "S", "count": 2}])]}, kind="factory", site=(60, 60))
go("a factory with 2 docks on S · dock_count 2 edge S · WANT ok", off, "dock_count", 2, edge="S")

head("A ROW OF brief:read TODAY")
go("level_count 3, two drawn, source brief:read · WANT asked", two, "level_count", 3, source_id="brief:read")
go("the same, source brief:text", two, "level_count", 3)
go("the same, source brief:confirmed", two, "level_count", 3, source_id="brief:confirmed")
