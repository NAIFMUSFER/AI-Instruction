"""P8: the smallest measures for what no row or no measure serves today, written over the product's own helpers
(no second word list), and tried on the plans where today's answer is false. A sketch for the contract, not product code.
  counts(model, row): {storey or flat: number drawn} for row["scope"]; judge(): bound exact | min | max | about."""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tiny import *
import acs_brief_check as B
import acs_site_features as SITE

# SCHEMA role -> (family of acs_brief_check, which of its rooms). A role with no family is counted by its own role.
EXACT = {"master_bedroom": ("bedroom", True), "clinic_room": ("exam_room", None), "meeting": ("meeting_room", None),
         "guest_room": ("hotel_room", None)}
WC = {"wc", "toilet", "guest_wc", "guest_toilet", "powder", "powder_room", "restroom"}


def is_role(room, role):
    if role == "wc":
        return B._role(room) in WC
    if role == "bathroom":
        return B.in_family(room, "bathroom") and B._role(room) not in WC
    if role in B._MAJLIS_NAMED:
        return B.in_family(room, "majlis") and bool(re.search(B._MAJLIS_NAMED[role]["design"], B.plain(B._name(room))))
    family, master = EXACT.get(role, (role, None))
    if family in B.FAMILIES:
        return B.in_family(room, family, bool(master))
    return B._role(room) == role


import re


def storeys(model):
    """[(level, name, kind)]: B._levels_of's numbers, and the kind of each (None for an ordinary storey)."""
    by = {}
    for n, t in B._levels_of(model):
        by[n] = t
    rows, i = [], 0
    levels = [l for l in model["levels"] if isinstance(l, dict) and l.get("kind") != "roof"]
    below = [l for l in levels if B.storey_kind(model, l) == "basement"]
    ordered = sorted(levels, key=lambda l: (l not in below, l.get("index")))
    for k, l in enumerate(ordered):
        rows.append((k - len(below), l.get("name"), B.storey_kind(model, l)))
    return rows


def counts(model, row):
    role, scope = row["role"], row.get("scope", "building")
    if scope == "building":
        return {"المبنى": sum(is_role(r, role) for _, r in B._rooms(model))}
    if scope == "flat":
        out = {}
        for n, name, kind in storeys(model):
            for _, r in B._rooms(model, n):
                if isinstance(r.get("unit_id"), str) and r["unit_id"]:
                    out.setdefault("%s/%s" % (name, r["unit_id"]), 0)
                    out["%s/%s" % (name, r["unit_id"])] += is_role(r, role)
        return out
    want = {"floor": lambda n, k: k is None, "basement": lambda n, k: k == "basement", "annex": lambda n, k: k == "roof_annex"}.get(
        scope, lambda n, k: k is None and n == int(scope.split(":")[1]) if scope.startswith("storey:") else False)
    each = {name: sum(is_role(r, role) for _, r in B._rooms(model, n)) for n, name, kind in storeys(model) if want(n, kind)}
    return {scope: sum(each.values())} if scope in ("basement", "annex") else each


def judge(found, row):
    want, bound = row["value"], row.get("bound", "exact")
    if not found:
        return "unmeasured: nothing of that scope is marked in the plan"
    off = {k: n for k, n in found.items() if (n != want if bound in ("exact", "about") else n < want if bound == "min" else n > want)}
    return "ok" if not off else ("note" if bound == "about" else "MISMATCH") + " %s" % off


def show(title, model, **row):
    print("%-62s %s" % (title, judge(counts(model, row), row)))


def one(title, found, want, bound="exact"):
    print("%-62s %s" % (title, judge({"": found} if found is not None else {}, {"value": want, "bound": bound}).replace("{'': ", "{")))


print("== rooms")
three = plan([GROUND, FIRST, SECOND], {"g": beds(3), "u": beds(3)})
show("3 in each storey, 3 storeys of 3", three, role="bedroom", scope="floor", value=3)
show("4 in each storey", three, role="bedroom", scope="floor", value=4)
show("at most 8, 9 drawn", three, role="bedroom", value=8, bound="max")
show("at most 10, 9 drawn", three, role="bedroom", value=10, bound="max")
show("about 8, 9 drawn", three, role="bedroom", value=8, bound="about")
show("storey:2 has 3 (repeated template)", three, role="bedroom", scope="storey:2", value=3)
base = plan([BASEMENT, GROUND, FIRST, ANNEX], {"b": beds(2), "g": beds(1), "u": beds(3), "r": beds(1)})
show("basement 2", base, role="bedroom", scope="basement", value=2)
show("annex 1", base, role="bedroom", scope="annex", value=1)
show("each storey 1: basement and annex left out", base, role="bedroom", scope="floor", value=1)
two = plan([("B2", "القبو الثاني", "b", "basement"), BASEMENT, GROUND], {"b": beds(2), "g": beds(1)})
show("basement 4 over two basements", two, role="bedroom", scope="basement", value=4)
flats = plan([GROUND, FIRST, SECOND], {"g": [r("lob", "بهو", "lobby")], "u": flat(1, 2, 1) + flat(2, 2, 1, "wc")}, kind="apartments")
show("each flat 2 bedrooms", flats, role="bedroom", scope="flat", value=2)
show("each flat 1 bathroom: flat 2 has a wc", flats, role="bathroom", scope="flat", value=1)
show("each flat 3 bedrooms", flats, role="bedroom", scope="flat", value=3)
show("no unit marked", three, role="bedroom", scope="flat", value=3)
mix = plan([GROUND], {"g": [r("a", "مجلس رجال", "majlis"), r("b", "مجلس نساء", "majlis"), r("c", "حمام", "bathroom"), r("d", "حمام", "bathroom"),
                            r("e", "دورة مياه", "wc"), r("f", "مختبر", "lab"), r("g", "غرفة نوم رئيسية", "master_bedroom"), r("h", "غرفة نوم", "bedroom")]})
for role, n in (("majlis_men", 1), ("majlis_women", 1), ("majlis", 2), ("bathroom", 2), ("wc", 1), ("lab", 1), ("master_bedroom", 1), ("bedroom", 2)):
    show("%s %d" % (role, n), mix, role=role, value=n)

print("\n== storeys, basement, annex")
drawn = len(B.storeys_drawn(base))
one("storeys 2 (basement and annex not counted)", drawn, 2)
one("storeys 3: level_count passes it today", drawn, 3)
one("storeys at least 2", drawn, 2, "min")
one("basements 1", len(B.ruled_storeys(base, ["basement"])), 1)
one("basements 2", len(B.ruled_storeys(base, ["basement"])), 2)
one("annex asked, one drawn", len(B.ruled_storeys(base, ["annex"])), 1, "min")
one("basement asked, none drawn", len(B.ruled_storeys(three, ["basement"])), 1, "min")

print("\n== flats")


def flats_on(model, scope):
    per = {name: len({r["unit_id"] for _, r in B._rooms(model, n) if isinstance(r.get("unit_id"), str) and r["unit_id"]}) for n, name, k in storeys(model)}
    if scope == "building":
        return {"المبنى": sum(per.values())}
    if scope == "floor":
        return {k: v for k, v in per.items() if v}
    n = int(scope.split(":")[1])
    return {name: per[name] for m, name, k in storeys(model) if m == n and k is None}


for scope, n, bound in (("floor", 2, "exact"), ("floor", 3, "max"), ("building", 4, "exact"), ("building", 5, "min"), ("storey:0", 0, "exact"), ("storey:1", 2, "exact"), ("storey:1", 3, "exact")):
    print("%-62s %s" % ("flats %s %s %d" % (scope, bound, n), judge(flats_on(flats, scope), {"value": n, "bound": bound})))

print("\n== parking for each flat")
flats["site"]["features"] = [{"kind": "parking", "name": "مواقف", "rect": [1, 24, 10, 5.5]}]
usable, n = SITE.car_stalls(flats)["usable"], flats_on(flats, "building")["المبنى"]
print("%d stalls, %d flats" % (usable, n))
one("1 for each flat = at least 4", usable, 1 * n, "min")
one("2 for each flat = at least 8", usable, 2 * n, "min")

print("\n== docks by side")
dock = plan([GROUND], {"g": [r("h", "صالة", "warehouse", 20, 10, docks=[{"id": "d1", "edge": "S", "count": 2}, {"id": "d2", "edge": "N", "count": 1}])]}, kind="warehouse")
by = {}
for d, room, k in B._dock_groups(dock):
    by[B._compass(dock, d.get("edge"))] = by.get(B._compass(dock, d.get("edge")), 0) + k
one("3 on the south, 2 drawn there and 1 on the north", by.get("S", 0), 3)
one("2 on the south", by.get("S", 0), 2)

print("\n== the building's own size, the street, the floor height")
x0, z0, x1, z1 = B.footprint(three)
h = 0.1
print("footprint to the outer faces %.2f x %.2f = %.1f m2 (storeys with their basement: a wider basement widens it)" % (x1 - x0 + 2 * h, z1 - z0 + 2 * h, (x1 - x0 + 2 * h) * (z1 - z0 + 2 * h)))
site = {"w": 30, "d": 30, "street_sides": ["S", "E"], "street_widths_m": {"S": 15}}
print("street sides", SITE.street_sides(site), "width S", SITE.street_width(site, "S"), "width E", SITE.street_width(site, "E"))
import acs_stairs as ST
high = plan([GROUND, FIRST, SECOND], {"g": beds(1), "u": beds(1)}, floor_height=3.2)
high["levels"][1]["elevation"], high["levels"][2]["elevation"] = 4.5, 7.7
ups = [ST._elevation(l, high) for l in high["levels"]]
print("floor to floor", [round(b - a, 2) for a, b in zip(ups, ups[1:])], "(the last storey has none above it: its height is not known)")
