"""P2: the other measures of acs_brief_check (sizes over repeated storeys, land, setbacks, parking, docks, height, flats,
elements, ruled-out things, the storey cap, the entrance)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tiny import *


def head(t):
    print("\n== " + t)


head("TWO SIZE ROWS ON ONE REPEATED TEMPLATE (used holds (template, id), not the storey)")
rep = plan([GROUND, FIRST, SECOND], {"g": [r("h", "بهو", "hall")], "u": beds(1, 5, 4)})
used = set()
for lv in (1, 2):
    state, message = B._measured(rep, size("bedroom", 5, 4, 1, level=lv), used, "")[:2]
    print(state, "· bedroom 5x4 at level", lv, "· drawn on both ·", message[:120])

head("LAND")
p = plan([GROUND], {"g": beds(1)}, site=(20, 30))
say("20x30 asked 30x20 (either order passes: along the street is not held)", p, row("stated_plot_m", [30, 20], sides=[30, 20]))
say("20x30 asked 20x31", p, row("stated_plot_m", [20, 31], sides=[20, 31]))
say("area 600 exact", p, row("stated_plot_area_m2", 600))
say("area 610 exact", p, row("stated_plot_area_m2", 610))
say("area min 500", p, row("stated_plot_area_m2", 500, bound="min"))
say("area max 500", p, row("stated_plot_area_m2", 500, bound="max"))
say("area about 625", p, row("stated_plot_area_m2", 625, bound="about"))
say("area about 1000", p, row("stated_plot_area_m2", 1000, bound="about"))

head("SETBACK (min; the building drawn at 3,3 on 20x30; clear 4 + 0.2)")
for side, v in (("W", 3), ("W", 4), ("N", 3), ("all", 3), ("front", 3), ("sides", 3)):
    say("side %s %s m, no street known" % (side, v), p, row("stated_setback_m", v, side=side, label="الارتداد", shown="%s م" % v))
ps = plan([GROUND], {"g": beds(1)}, site=(20, 30)); ps["site"]["street_sides"] = ["S"]
say("front 5 m, street S in the plan", ps, row("stated_setback_m", 5, side="front", label="الارتداد", shown="5 م"))
pb = plan([BASEMENT, GROUND], {"b": beds(3), "g": beds(1)}, site=(20, 30))
say("E 10 m: G keeps 12.8, the wider basement keeps 4.4 · the basement counts", pb, row("stated_setback_m", 10, side="E", label="الارتداد", shown="10 م"))

head("PARKING")
stall = lambda i, x: {"kind": "parking", "id": "p%d" % i, "name": "موقف", "rect": [x, 24, 2.5, 5.5], "stalls": [{"x": x, "z": 24, "w": 2.5, "d": 5.5}]}
pk = plan([GROUND], {"g": beds(1)}, site=(30, 30))
pk["site"]["features"] = [{"kind": "parking", "id": "park", "name": "مواقف", "rect": [1, 24, 10, 5.5], "stalls": [[1 + 2.5 * i, 24, 2.5, 5.5] for i in range(4)]}]
from acs_site_features import car_stalls
print("   car_stalls:", car_stalls(pk))
for n in (3, 4, 5):
    say("4 stalls drawn, asked %d" % n, pk, row("stated_parking_count", n))
say("asked 3, bound max: 4 drawn · bound is not read", pk, row("stated_parking_count", 3, bound="max"))

head("DOCKS (exact; the whole building; no side)")
dk = plan([GROUND], {"g": [r("h", "صالة التخزين", "storage_hall", 20, 20, docks=[{"id": "d1", "edge": "S", "count": 2}, {"id": "d2", "edge": "N", "count": 1}])]}, kind="warehouse", site=(60, 60))
say("3 asked", dk, row("stated_dock_count", 3))
say("2 asked", dk, row("stated_dock_count", 2))
say("FACT 3 on the S side (side='S' is not read) · WANT mismatch", dk, row("stated_dock_count", 3, side="S"))
say("min 2 (bound is not read) · WANT ok", dk, row("stated_dock_count", 2, bound="min"))
import acs_plan_review as R
print("   scorecard dock_count_by_edge:", R.measure_plan(dk)["metrics"].get("dock_count_by_edge"))

head("CLEAR HEIGHT")
hh = plan([GROUND, FIRST], {"g": beds(1, wall_h=3.0), "u": beds(1, wall_h=4.5)})
say("4 m clear asked; G walls 3.0, L1 4.5 (the highest wall answers)", hh, row("stated_clear_height_m", 4.0, shown="4 م"))
say("4 m clear asked for G (level=0 is not read) · WANT mismatch", hh, row("stated_clear_height_m", 4.0, level=0, shown="4 م"))
say("2.8 m asked: can never be «ok»", hh, row("stated_clear_height_m", 2.8, shown="2.8 م"))
say("5 m asked", hh, row("stated_clear_height_m", 5.0, shown="5 م"))
print("   a floor-to-floor height in the model: floor_height keys:", [k for k in hh if "height" in k], "(levels carry elevation / height in saved plans)")

head("FLATS PER STOREY stated_units_per_level")
f = plan([GROUND, FIRST, SECOND], {"g": [r("lob", "بهو", "lobby")], "u": flat(1) + flat(2)}, kind="apartment", site=(60, 30), at=(1, 1))
say("G has none, L1 and L2 have 2 · 2 in each · the storey with none is passed over", f, row("stated_units_per_level", 2))
say("same · 3 in each", f, row("stated_units_per_level", 3))
say("FACT 2 on storey 1 (level=1 is not read)", f, row("stated_units_per_level", 2, level=1))
f2 = plan([GROUND, FIRST], {"g": flat(1), "u": flat(1) + flat(2)}, kind="apartment", site=(60, 30), at=(1, 1))
say("G 1, L1 2 · FACT 2 on storey 1 (level=1 is not read) · WANT ok", f2, row("stated_units_per_level", 2, level=1))
say("G 1, L1 2 · min 1 (bound is not read) · WANT ok", f2, row("stated_units_per_level", 1, bound="min"))

head("ELEMENTS stated_space_present")
e = plan([GROUND, FIRST], {"g": [r("m", "مجلس الرجال", "majlis"), r("mr", "غرفة الخادمة", "maid_room"), r("lift", "مصعد", "elevator", 2, 2)], "u": beds(1)})
for k, label in (("elevator", "المصعد"), ("maid_room", "غرفة الخادمة"), ("driver_room", "غرفة السائق"), ("majlis_men", "مجلس رجال"), ("majlis_women", "مجلس نساء"),
                 ("pool", "المسبح"), ("garden", "حديقة"), ("courtyard", "حوش"), ("balcony", "بلكونة"), ("guard_room", "غرفة الحارس"), ("roof_terrace", "سطح"), ("store", "مستودع"), ("stair_extra", "درج إضافي"), ("mosque", "مسجد")):
    say("%s asked" % k, e, row("stated_space_present", 1, key=k, label=label))
say("FACT 2 lifts (expected 2 is not counted): one drawn · WANT mismatch", e, row("stated_space_present", 2, key="elevator", label="المصعد"))
say("FACT a lift at storey 1 (level=1 is not read)", e, row("stated_space_present", 1, key="elevator", level=1, label="المصعد"))
say("a women's majlis later (when=reserved)", e, row("stated_space_present", 1, key="gym", when="reserved", label="نادي رياضي"))

head("RULED OUT stated_space_absent, stated_level_max")
b = plan([BASEMENT, GROUND, FIRST, ANNEX], {"b": beds(1), "g": beds(1), "u": beds(1), "r": beds(1)})
for k in ("basement", "annex", "mezzanine", "elevator", "pool"):
    say("no %s" % k, b, row("stated_space_absent", 0, key=k, evidence="بدون " + k))
say("no garden (key unknown)", b, row("stated_space_absent", 0, key="garden"))
print("   storeys_drawn:", B.storeys_drawn(b))
say("at most 2 storeys (basement and annex not counted)", b, row("stated_level_max", 2, evidence="بدون دور ثالث"))
say("at most 1", b, row("stated_level_max", 1, evidence="بدون دور ثان"))

head("ENTRANCE")
en = plan([GROUND], {"g": [r("hall", "المدخل", "entrance")]})
en["floors"]["g"]["rooms"][0]["doors"] = [{"id": "d", "edge": "S", "offset": 2, "width": 1.2, "height": 2.1}]
say("door S, asked S", en, row("stated_entrance_side", "S", role="main"))
say("door S, asked N", en, row("stated_entrance_side", "N", role="main"))

head("SAID AND NOT MEASURED")
for m in ("stated_capacity", "stated_other_area_m2", "stated_pool_size_m", "stated_unknown"):
    say(m, e, row(m, 300, sides=[4, 8], of="building", label="مسطح البناء", shown="300 م²"))
