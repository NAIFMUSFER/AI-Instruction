"""Tiny plans and rows for the proofs. A plan is a list of storeys; each storey is a template with rooms in a row.
A size is clear: the rectangle is the size plus one wall (0.2 m)."""
import copy
import acs_brief_check as B

T = 0.2


def r(rid, name, role, w=4.0, d=4.0, **extra):
    """A room of w x d CLEAR; its place is given by plan()."""
    return dict({"id": rid, "name": name, "role": role, "_clear": (w, d), "walls": ["N", "S", "E", "W"], "doors": [], "windows": []}, **extra)


def plan(storeys, floors, site=(30, 30), at=(3, 3), kind="villa", meta=None, **top):
    """storeys: [(id, name, template, kind or None)] in the order drawn from the lowest index up."""
    out = {}
    for t, rooms in floors.items():
        x, z, made = at[0], at[1], []
        for one in rooms:
            one = copy.deepcopy(one)
            w, d = one.pop("_clear")
            one.setdefault("rect", [round(x, 3), z, round(w + T, 3), round(d + T, 3)])
            x += w + T
            made.append(one)
        out[t] = {"rooms": made}
    levels = [dict({"id": i, "name": n, "template": t, "index": k}, **({"kind": kd} if kd else {})) for k, (i, n, t, kd) in enumerate(storeys)]
    return dict({"meta": dict({"name": kind, "type": kind}, **(meta or {})), "site": {"w": site[0], "d": site[1]},
                 "wall_t": T, "wall_h": 3.2, "levels": levels, "floors": out}, **top)


GROUND, FIRST, SECOND, THIRD = ("G", "الدور الأرضي", "g", None), ("L1", "الدور الأول", "u", None), ("L2", "الدور الثاني", "u", None), ("L3", "الدور الثالث", "u", None)
BASEMENT = ("B1", "القبو", "b", "basement")
ANNEX = ("R", "ملحق السطح", "r", "roof_annex")
MEZZ = ("M", "الميزانين", "m", "mezzanine")


def beds(n, w=4.0, d=4.0, **extra):
    return [r("bed%d" % i, "غرفة نوم %d" % (i + 1), "bedroom", w, d, **extra) for i in range(n)]


def flat(k, bedrooms=2, baths=1, role="bathroom"):
    u = "apartment_%d" % k
    return ([r("f%d_bed%d" % (k, i), "غرفة نوم %d" % (i + 1), "bedroom", unit_id=u) for i in range(bedrooms)]
            + [r("f%d_bath%d" % (k, i), "حمام", role, 2, 2, unit_id=u) for i in range(baths)]
            + [r("f%d_liv" % k, "صالة", "living", unit_id=u), r("f%d_kit" % k, "مطبخ", "kitchen", 3, 3, unit_id=u)])


def row(metric, expected, **kw):
    base = {"id": kw.pop("id", metric), "metric": metric, "source": "requested", "source_id": kw.pop("source_id", "brief:text"),
            "confirmed": True, "evidence": kw.pop("evidence", "نص"), "expected": expected,
            "label": kw.pop("label", metric), "shown": kw.pop("shown", str(expected))}
    return dict(base, **kw)


def say(title, model, one, brief="نص"):
    state, message, value, *told = B._measured(model, one, set(), brief)
    print("%-9s %-70s value=%s%s" % (state, title, value, "" if state == "ok" else "\n            " + message[:210]))
    return state


def count(family, n, **kw):
    return row("stated_room_count", n, family=family, label=B._PLURAL.get(family, family), **kw)


def size(family, w, d, n=1, **kw):
    return row("stated_room_size_m", [w, d], sides=[w, d], family=family, count=n, basis="clear", label="مقاس " + family,
               shown="%s × %s م صافيًا" % (w, d), **kw)
