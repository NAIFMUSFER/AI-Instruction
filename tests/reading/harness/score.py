# -*- coding: utf-8 -*-
"""ONE scorer, ONE definition: the server's reader today against the labels.

    python3 score.py texts.jsonl ... [--rows]            counts by kind; --rows prints every wrong, left-out and extra row (--right: the right ones too)
    python3 score.py --unseen .../texts/unseen.jsonl     counts only: no word, id or row of those texts is ever printed

THE DEFINITION
What is scored: every fact of ``facts`` as the writer labelled it (no amendment of build.py), once each. A fact of
the kind «unclear» is not scored. The building's type is one more fact of every text.
What the server reads, from the text alone (nothing typed on the page, no AI):
  acs_agent_designer.requirements_for({}, (), text) and acs_brief_check.rows_for of those rows (storeys, land, rooms,
  sizes, areas, setbacks, parking, docks, heights, flats, things asked for and ruled out, the main entrance);
  acs_brief_check.setback_words (the land rules' setbacks); acs_plot_rules.brief_streets (streets and their widths);
  acs_programs.read_type (the type; an unsure reading asks him, so it is no reading).
RIGHT     a reading says of the same thing the same value, side or state, for the same owner. A count read with no
          owner is said of the whole building (that is how the review compares it): it is right for a fact of one
          storey, one flat or «every storey» only when the labels add up to that very number in the building, and
          for facts that split one number of his («مجلسين رجال ونساء») when they add up to it.
          Every part of the fact must be read: «4 lifts» read as «a lift», or a street read without the width he
          gave, is LEFT OUT (in part), not right. A house read as «residential», ACS's word for any dwelling, is right.
WRONG     a reading about this very thing says otherwise: another number, size, side, state (asked for / ruled out)
          or owner. A bound («at least») read as an exact number is wrong too; an exact number read as a bound is
          true of it, so it is left out in part.
LEFT OUT  no reading says anything of it. Those of which ACS tells him «we did not read this» (unread_items, a
          thing it cannot draw, a count it does not check) are counted again under «told».
EXTRA     a reading that answers no fact: «not asked» when it rests on words the label marks as not a request;
          else «no label» (a false reading, or a fact the label leaves out: --rows prints each to be read by hand).
          A reading on the words of an «unclear» fact is counted as «unclear» and is no fault.
Each reading is about the fact whose quoted words its own words touch; one that touches none is held against the
facts of its kind and thing. The per cents are of the facts scored. The indented lines split the
rooms and elements by what he asked: a number of them, one (or named without a number), or none of it.
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from roles import FORM, ROOMS, SITE   # noqa: E402

TYPES = {"villa": "villa residential", "duplex": "villa residential", "townhouse": "villa residential", "farm_house": "villa istiraha residential", "rest_house": "istiraha",
         "apartment_building": "apartment residential", "two_flat_floor": "apartment villa residential", "compound": "villa apartment residential",
         "furnished_flats": "apartment hotel residential", "villa_flats": "villa apartment residential", "hotel": "hotel", "resort": "resort hotel istiraha", "warehouse": "warehouse", "cold_store": "cold_store warehouse",
         "factory": "factory", "workshop": "auto_workshop factory", "office": "office", "shop": "retail", "mall": "retail commercial", "restaurant": "restaurant", "cafe": "restaurant",
         "school": "school", "nursery": "school", "mosque": "mosque", "clinic": "clinic hospital", "wedding_hall": "event_hall", "petrol_station": "petrol_station fuel_station retail",
         "event_hall": "event_hall", "house": "villa residential", "farm": "villa istiraha residential", "chalet": "istiraha villa residential resort", "camp": "istiraha resort",
         "townhouses": "villa residential", "villas": "villa residential", "apartments": "apartment residential", "building": "apartment residential mixed_use commercial",
         "mixed": "mixed_use apartment commercial retail", "mixed_use": "mixed_use apartment commercial retail", "gym": "retail commercial", "salon": "retail commercial",
         "showroom": "auto_showroom retail commercial", "car_showroom": "auto_showroom", "bakery": "restaurant retail factory", "supermarket": "retail commercial", "pharmacy": "retail clinic",
         "medical_center": "clinic hospital", "hospital": "hospital clinic", "polyclinic": "clinic hospital", "kindergarten": "school", "institute": "school university", "university": "university",
         "logistics_center": "logistics warehouse", "distribution_center": "logistics warehouse", "car_wash": "auto_workshop retail", "bank": "bank_branch", "government_office": "government office",
         "co_working": "office", "coworking": "office", "majlis": "istiraha residential", "labor_housing": "residential apartment hotel", "staff_housing": "residential apartment hotel",
         "worker_housing": "residential apartment hotel"}


def kinds_of(word):
    """The ACS types that are right for a label's type word, or None when this scorer does not know the word."""
    import acs_programs as P
    return set(TYPES[word].split()) if word in TYPES else {word} if word in P.PROGRAMS else None
# the words of ACS's rows about a thing -> the role words of the labels
KEYS = {"elevator": {"lift", "service_lift"}, "tank": {"water_tank", "ground_tank"}, "prayer": {"prayer", "mosque", "women_prayer"}, "server": {"server_room"}, "electrical": {"electrical_room"},
        "pumps": {"pump_room"}, "basin_room": {"washbasin_area"}, "coffee_pantry": {"coffee_corner", "pantry"}, "outdoor_kitchen": {"outdoor_kitchen", "kitchen"}, "fire_pit": {"fire_pit", "mashab"}, "pool": {"pool", "private_pool", "kids_pool"}, "dining": {"dining"}, "gym": {"gym", "exercise_hall"},
        "double_height": {"double_height"}, "escalator": {"escalator"}, "waterfall": {"waterfall"}, "dome": {"dome"}, "majlis_men": {"majlis_men"}, "majlis_women": {"majlis_women"},
        "lab": {"lab"}, "laundry": {"laundry"}}
FOLD = str.maketrans({"٫": ".", **{c: str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}})
EDGES = {"front": {"front"}, "back": {"back"}, "sides": {"sides"}, "all": {"front", "back", "sides"}, "N": {"N"}, "S": {"S"}, "E": {"E"}, "W": {"W"}}


def spans(text, quote):
    return [(m.start(), m.end()) for m in re.finditer(re.escape(quote), text)] if quote else []


def readings(text):
    """[{kind, ... , at: [(start, end)]}] of everything the server reads."""
    import acs_agent_designer as AD
    import acs_brief_check as BC
    import acs_plot_rules as PR
    import acs_programs as P
    rows = AD.requirements_for({}, (), text)
    ids = {r.get("id") for r in rows}
    rows = rows + [r for r in BC.rows_for(rows, text) if r.get("id") not in ids]
    out = []
    def add(kind, r, **more):
        s = r.get("source_span") or {}
        at = [(s["start"], s["end"])] if type(s.get("start")) is int else spans(text, r.get("evidence") or "")
        out.append(dict(more, kind=kind, at=at, words=r.get("evidence") or "", metric=r.get("metric"), used=False))
    for r in rows:
        m, v = r.get("metric"), r.get("expected")
        if m == "level_count":
            add("storeys", r, value=v)
        elif m == "stated_level_max":
            add("storeys", r, value=v, most=True)
        elif m == "stated_plot_m":
            add("plot", r, sides=r["sides"], area=v)
        elif m in ("stated_plot_area_m2", "stated_other_area_m2"):
            add("building" if r.get("of") else "plot", r, sides=None, area=v)
        elif m == "stated_setback_m":
            add("setback", r, side=r["side"], value=v)
        elif m == "stated_entrance_side":
            add("entrance", r, side=v, role=r.get("role"))
        elif m == "stated_units_per_level":
            add("flats", r, value=v)
        elif m == "stated_parking_count":
            add("parking", r, value=v)
        elif m == "stated_dock_count":
            add("docks", r, value=v)
        elif m == "stated_clear_height_m":
            add("height", r, value=v)
        elif m == "stated_room_count":
            add("rooms", r, family=r.get("family"), names=r.get("words"), level=r.get("level"), value=v, bound=r.get("bound") or "exact")
        elif m in ("stated_room_size_m", "stated_pool_size_m"):
            add("room_size", r, family=r.get("family") or "pool", master=bool(r.get("master")), level=r.get("level"), sides=r["sides"], count=r.get("count") or 1)
        elif m == "stated_room_area_m2":
            add("room_area", r, value=v)
        elif m == "stated_space_present":
            add("thing", r, key=r.get("key"), state="asked")
        elif m == "stated_space_absent":
            add("thing", r, key=r.get("key"), state="ruled_out")
        elif m in ("stated_unsupported", "stated_shape", "stated_capacity"):
            add("told", r, key=v)
        elif m != "stated_none":
            add("told", r, key=m)
    for a, b, side, value in BC.setback_words(BC.plain(text)):
        if not any(o["kind"] == "setback" and o["side"] == side and o["value"] == value for o in out):
            low, where = BC.normal(text)
            out.append({"kind": "setback", "side": side, "value": value, "words": "", "metric": "setback_words", "used": False,
                        "at": [(where[a], where[min(b, len(where)) - 1] + 1)] if len(BC.plain(text)) == len(where) and a < len(where) else []})
    streets, widths, loose = PR.brief_streets(text)
    for s in streets:
        out.append({"kind": "street", "side": s, "width": widths.get(s), "at": [], "words": "", "metric": "brief_streets", "used": False})
    if loose:
        out.append({"kind": "street", "side": None, "width": loose, "at": [], "words": "", "metric": "brief_streets", "used": False})
    seen = P.read_type(text)
    if seen.get("confident"):
        out.append({"kind": "type", "value": seen.get("type"), "at": [], "words": "", "metric": "read_type", "used": False})
    unread = [i.get("label") or "" for i in BC.unread_items(text, rows)]
    return out, [s for w in unread for s in spans(text, w)]


def touch(a, b):
    return any(x < d and c < y for x, y in a for c, d in b)


def families(role):
    """The words ACS may use for a label's role."""
    import acs_brief_check as BC
    acs = ROOMS[role][0] if role in ROOMS else role
    out = {k for k, (roles, _, _) in BC.FAMILIES.items() if acs in roles or role in roles}
    return out | {role} | {k for k, rs in KEYS.items() if role in rs}


def known(f):
    """False for a room or element whose role word this scorer does not know; None for the other kinds."""
    role = f.get("role")
    return None if f["kind"] not in ("rooms", "element", "room_size", "room_area") else role in ROOMS or role in SITE or role in FORM or len(families(role)) > 1


def limits(f):
    """(value, bound) of a labelled number."""
    if f.get("value") is not None:
        return f["value"], f.get("bound") or "exact"
    return (f["min"], "min") if f.get("min") is not None else (f["max"], "max") if f.get("max") is not None else (None, "exact")


def in_building(f, facts):
    """How many of this room the labels put in the whole building, or None when they do not say."""
    kin = [g for g in facts if g["kind"] == "rooms" and families(g["role"]) & families(f["role"]) and g["role"] != "room"]
    storeys = next((g["value"] for g in facts if g["kind"] == "storeys"), None)
    flats = sum((g["value"] or 0) * ((storeys or 0) if g["scope"] == "floor" else 1) for g in facts if g["kind"] == "flats" and g.get("value")) or None
    total = 0
    for g in kin:
        n, s = limits(g)[0], g.get("scope")
        times = storeys if s == "floor" else flats if s == "flat" and not g.get("flat") else 1
        if n is None or times is None:
            return None
        total += n * times
    return total


def close(a, b):
    return abs(float(a) - float(b)) < 0.011


def judge(f, facts, got, text):
    """('right' | 'wrong' | 'left', the readings that decided, why)."""
    k, at = f["kind"], spans(text, f.get("quote") or "")
    pool = lambda kind, same=lambda r: True: [r for r in got if r["kind"] == kind and same(r)]
    near = lambda rs: [r for r in rs if touch(r["at"], at)]
    def number(rs, ok):
        here = near(rs)
        good = [r for r in (here or rs) if ok(r)]
        if good:
            return "right", good[:1], ""
        return ("wrong", here[:1], "another value or owner") if here else ("left", [], "")
    if k == "type":
        rs = pool("type")
        return ("left", [], "asks him") if not rs else ("right", rs, "") if rs[0]["value"] in f["value"] else ("wrong", rs, "type %s" % rs[0]["value"])
    if k == "storeys":
        rs = pool("storeys")
        exact = [r for r in rs if not r.get("most")]
        good = [r for r in rs if r["value"] == f["value"]]
        return ("right", good, "") if good and len(good) >= len(exact) else ("wrong", exact, "read %s" % [r["value"] for r in exact]) if exact else ("left", rs, "")
    if k in ("basement", "annex"):
        rs = pool("thing", lambda r: r["key"] == k)
        good = [r for r in rs if r["state"] == f["state"]]
        return ("right", good, "") if good and not (f.get("value") or 1) > 1 else ("left", good, "its number") if good else ("wrong", rs, "read as %s" % rs[0]["state"]) if rs else ("left", [], "")
    if k in ("plot", "building"):
        def ok(r):
            if f.get("w") and f.get("d"):
                return bool(r["sides"]) and all(close(a, b) for a, b in zip(sorted(r["sides"]), sorted((f["w"], f["d"]))))
            want = f.get("area") or limits(f)[0]
            return want is not None and abs(r["area"] - want) < 0.5 + 0.001 * want
        verdict = number(pool(k), ok)
        if verdict[0] == "left":                # his building read as the land, or his land as the building
            other = [r for r in near(pool("building" if k == "plot" else "plot")) if ok(r)]
            if other and not any(g is not f and g["kind"] in ("plot", "building") and touch(spans(text, g["quote"]), other[0]["at"]) for g in facts):
                return "wrong", other, "read as the %s" % other[0]["kind"]
        rs = pool(k)
        if verdict[0] == "left" and rs and k == "plot":
            return "wrong", rs[:1], "another size of land"
        return verdict
    if k == "street":
        rs = pool("street")
        side, width = f.get("side"), f.get("width")
        if side and side not in [r["side"] for r in rs]:
            sided = [r for r in rs if r["side"] and r["side"] not in [g.get("side") for g in facts if g["kind"] == "street"]]
            return ("wrong", sided, "another side") if sided else ("left", [r for r in rs if width and r["width"] == width], "its side")
        mine = [r for r in rs if r["side"] == side] or rs
        if width:
            if not mine or mine[0]["width"] is None:
                return "left", mine[:1], "its width"
            return ("right", mine[:1], "") if close(mine[0]["width"], width) else ("wrong", mine[:1], "width %s" % mine[0]["width"])
        return ("right", mine[:1], "") if mine else ("left", [], "")
    if k == "entrance":
        rs = pool("entrance")
        return ("right", rs[:1], "") if any(r["side"] == f["side"] for r in rs) else ("wrong", near(rs), "side %s" % rs[0]["side"]) if near(rs) else ("left", [], "")
    if k == "setback":
        need, rs = EDGES.get(f["side"], {f["side"]}), pool("setback")
        said = {e: r for r in rs for e in EDGES.get(r["side"], {r["side"]})}
        have = [said[e] for e in need if e in said]
        if not have:
            return ("wrong", near(rs), "said of another side") if near(rs) and not any(g is not f and g["kind"] == "setback" and near(rs)[0]["side"] == g["side"] for g in facts) else ("left", [], "")
        if any(not close(r["value"], f["value"]) for r in have):
            return "wrong", have, "read %s" % have[0]["value"]
        return ("right", have, "") if len(have) == len(need) else ("left", have, "a side of it")
    if k in ("rooms", "element"):
        fam = families(f["role"])
        if not known(f):
            fam |= {r.get("key") or r.get("family") for r in near(pool("thing") + pool("rooms"))}
        n, bound = limits(f)
        things = pool("thing", lambda r: r["key"] in fam)
        if k == "element":
            here = near(things) or things
            if f["state"] == "ruled_out" or n is None or n <= 1:
                good = [r for r in here if r["state"] == f["state"]]
                if good:
                    return "right", good, ""
                counted = [r for r in pool("rooms", lambda r: r["family"] in fam) if f["state"] == "asked" and r["value"] == 1]
                return ("wrong", here, "read as %s" % here[0]["state"]) if near(things) else ("right", counted, "") if counted else ("left", [], "")
        rs = pool("rooms", lambda r: r["family"] in fam or r["names"] and touch(r["at"], at))
        if n == 0:
            absent = [r for r in things if r["state"] == "ruled_out"]
            return ("right", absent, "") if absent else ("wrong", near(things) + near(rs), "read as asked for") if near(things) + near(rs) else ("left", [], "")
        def ok(r):
            if r["value"] != n or (bound == "min") != (r["bound"] == "min") or r["bound"] == "about" and bound != "about":
                return False
            s = f.get("scope") or "building"
            if r["level"] is not None:
                return s.startswith("storey:") and str(r["level"]).lstrip("L") == s.split(":")[1] or s in ("basement", "annex") and str(r["level"]) == s
            return s == "building" or in_building(f, facts) == n
        verdict = number(rs, ok)
        if verdict[0] == "wrong":
            r = verdict[1][0]
            parts = [g for g in facts if g["kind"] == "rooms" and families(g["role"]) & fam and touch(spans(text, g["quote"]), r["at"]) and g.get("scope") == f.get("scope")]
            if len(parts) > 1 and all(limits(g)[1] == "exact" and limits(g)[0] for g in parts) and sum(limits(g)[0] for g in parts) == r["value"] and (f.get("scope") or "building") == "building":
                return "right", [r], ""
            if r["bound"] == "min" and bound == "exact" and ok(dict(r, bound="exact")):
                return "left", [r], "read as «at least»"
        if verdict[0] == "left" and near(things):
            good = [r for r in near(things) if r["state"] == "asked"]
            return ("wrong", near(things), "read as ruled out") if not good else ("right", good, "") if n in (None, 1) and bound != "max" else ("left", good, "its number")
        return verdict
    if k == "flats":
        rs = pool("flats")
        if f.get("scope") == "floor" and any(r["value"] == limits(f)[0] for r in rs):
            odd = [g for g in facts if g["kind"] == "flats" and str(g.get("scope")).startswith("storey:") and g.get("value") != f.get("value")]
            return ("wrong", rs, "said of every storey, one storey has its own number") if odd else ("right", rs, "")
        homes = pool("rooms", lambda r: r["family"] == "chalet" and touch(r["at"], at))
        if homes and homes[0]["value"] == limits(f)[0]:
            return "right", homes, ""
        return ("wrong", near(rs), "another number or owner") if near(rs) else ("left", [], "")
    if k == "parking":
        def ok(r):
            homes = next((g.get("value") for g in facts if g["kind"] == "flats"), None)
            return r["value"] == limits(f)[0] and (f.get("scope") != "flat" or homes == 1)
        return number(pool("parking"), ok)
    if k == "docks":
        verdict = number(pool("docks"), lambda r: r["value"] == limits(f)[0])
        return ("left", verdict[1], "its side") if verdict[0] == "right" and f.get("side") else verdict
    if k == "height":
        verdict = number(pool("height"), lambda r: f.get("what") == "clear" and close(r["value"], f["value"]))
        return verdict
    if k == "room_size":
        fam = families(f["role"])
        def ok(r):
            if not (f.get("w") and f.get("d")):
                return False
            if f["role"] != "room" and r["family"] not in fam or (f["role"] == "master_bedroom") != r["master"] and r["family"] == "bedroom":
                return False
            return all(close(a, b) for a, b in zip(sorted(r["sides"]), sorted((f["w"], f["d"]))))
        rs = pool("room_size")
        here = near(rs)
        good = [r for r in here if ok(r)]
        if good and good[0]["count"] < (f.get("count") or 1):
            return "left", good, "how many rooms of it"
        return ("right", good, "") if good else ("wrong", here, "read as %s %s" % (here[0]["family"], here[0]["sides"])) if here else ("left", [], "")
    if k == "room_area":
        return number(near(pool("room_area")), lambda r: close(r["value"], limits(f)[0] or -1))
    return "left", [], "a kind the server does not read"


def score(records):
    """{kind: Counter}, extras Counter, [(verdict, kind, id, quote or words, why)]."""
    table, extra, lines = collections.defaultdict(collections.Counter), collections.Counter(), []
    for rec in records:
        text, facts = rec["text"], rec["facts"]
        got, unread = readings(text)
        told = [r for r in got if r["kind"] == "told"]
        clear = [f for f in facts if f["kind"] != "unclear"]
        his = kinds_of(rec["type"])
        extra["type words of the labels this scorer does not know (not scored)"] += his is None
        extra["role words of the labels this scorer does not know (judged by the quoted words alone)"] += sum(known(f) is False for f in clear)
        for f in clear + ([{"kind": "type", "value": his, "quote": ""}] if his else []):
            verdict, by, why = judge(f, clear, got, text)
            for r in by:
                r["used"] = True
            table[f["kind"]][verdict] += 1
            if f["kind"] in ("rooms", "element"):
                n = limits(f)[0]
                table["  %s: %s" % (f["kind"], "ruled out" if f.get("state") == "ruled_out" or n == 0 else "one" if n in (None, 1) else "a number")][verdict] += 1
            at = spans(text, f.get("quote") or "")
            if verdict == "left" and (touch(unread, at) or touch([s for r in told for s in r["at"]], at)):
                table[f["kind"]]["told"] += 1
                why += " (told)"
            if verdict != "right" or "--right" in sys.argv:
                lines.append((verdict, f["kind"], rec["id"], f.get("quote") or rec["type"], "%s %s" % (f.get("role") or "", why), "; ".join("%s «%s»" % (r["metric"], r["words"]) for r in by)))
        quoted = [s for f in clear for s in spans(text, f.get("quote") or "")]
        for r in got:
            if r["used"] or r["kind"] in ("told", "type"):
                continue
            if touch(r["at"], [s for n in rec.get("not_requests") or [] for s in spans(text, n.get("quote") or "")]):
                kind = "not asked"
            elif touch(r["at"], [s for f in facts if f["kind"] == "unclear" for s in spans(text, f.get("quote") or "")]):
                kind = "unclear"
            elif touch(r["at"], quoted):
                kind = "on the words of another fact"
            else:
                kind = "no label"
            extra[kind] += 1
            lines.append(("extra", kind, rec["id"], r["words"], "%s %s" % (r["metric"], {k: v for k, v in r.items() if k in ("value", "side", "sides", "area", "family", "key", "state")}), ""))
    return table, extra, lines


def show(name, table, extra, texts):
    all_ = collections.Counter()
    for k, c in table.items():
        if k[0] != " ":
            all_.update(c)
    print("\n%s: %d texts, %d facts" % (name, texts, sum(all_[v] for v in ("right", "wrong", "left"))))
    print("%-21s %6s %14s %14s %14s %12s" % ("kind", "facts", "right", "wrong", "left out", "(told)"))
    for kind, c in sorted(table.items(), key=lambda x: (x[0][0] == " ", -sum(x[1][v] for v in ("right", "wrong", "left")))) + [("ALL", all_)]:
        n = sum(c[v] for v in ("right", "wrong", "left"))
        print("%-21s %6d %s %s %s %12d" % (kind, n, *["%5d (%4.1f %%)" % (c[v], 100.0 * c[v] / n) for v in ("right", "wrong", "left")], c["told"]))
    print("readings that answer no fact: %s" % ({k: v for k, v in extra.items() if v and "labels" not in k} or "none"))
    for k, v in extra.items():
        if v and "labels" in k:
            print("%s: %d" % (k, v))


def load(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


if __name__ == "__main__":
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--unseen" in sys.argv:
        try:
            records = [r for n in names for r in load(n)]
            table, extra, _ = score(records)
        except Exception as exc:                # the kind of the error alone: its words may hold a text's
            sys.exit("the unseen texts could not be scored: %s" % type(exc).__name__)
        show("unseen (counts only)", table, extra, len(records))
        sys.exit(0)
    whole, more, every, count = collections.defaultdict(collections.Counter), collections.Counter(), [], 0
    for n in names:
        records = load(n)
        table, extra, lines = score(records)
        show(os.path.basename(n), table, extra, len(records))
        for k, c in table.items():
            whole[k].update(c)
        more.update(extra)
        every += lines
        count += len(records)
    if len(names) > 1:
        show("together", whole, more, count)
    if "--rows" in sys.argv:
        for verdict in ("wrong", "extra", "left") + (("right",) if "--right" in sys.argv else ()):
            print("\n%s" % {"right": "RIGHT", "wrong": "WRONG", "extra": "READINGS THAT ANSWER NO FACT", "left": "LEFT OUT"}[verdict])
            for v, kind, i, words, why, by in every:
                if v == verdict:
                    print("  %-10s %-10s «%s» %s%s" % (i, kind, words.replace("\n", " / ")[:110], why, "  <- " + by.replace("\n", " / ")[:160] if by else ""))
