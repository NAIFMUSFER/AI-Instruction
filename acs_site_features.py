"""What the plot holds outside the building: pools, gardens, decks, paving, gates.

Owner 2026-11-29: «أضف مسبح» saved a pool in the villa's site. The ground-floor
plan in the page drew it, but the approved 3D model and the PDF/SVG/DXF sheets
did not. This is the one Python reading of the site, the twin of siteFeatures()
in public/app/ui/connected-workspace.mjs, kept rule for rule so the page, the
3D compiler (acs_compiler) and the drawing sheets (acs_plan_drafting) agree.

Designers write site.garden / paths / gates, or site.features ({id, name, role,
rect: [x, z, w, d], depth}). A rect is in plot metres, x west to east and z north
to south, like a room rect. Read only: nothing here changes the model. Stdlib
only, so the ``python -S`` export gates keep working.
"""
from __future__ import annotations

import math
import re

_GATE = re.compile(r"gate|بوابة")
_DECK = re.compile(r"deck|terrace|سطح|تراس")   # «سطح المسبح» is the deck, not the pool
_POOL = re.compile(r"pool|مسبح")
_PAVING = re.compile(r"path|paving|walk|ممر|park|موقف")
# A paved surface that is a car parking bay (owner journey J3-9: the sheets drew the
# two bays as plain paving). Read from the same words, for the sheets' «موقف» label.
_PARKING = re.compile(r"park|garage|carport|موقف|مواقف|كراج|جراج")
PARKING_BAY_KEYS = ("bays", "stalls", "spaces", "count")   # a stated number of bays in one surface

SURFACE_KINDS = ("pool", "green", "deck", "paving")
POOL_DEPTH_DEFAULT_M = 1.5       # when the site gives no usable depth_m / depth
POOL_DEPTH_RANGE_M = (0.3, 5.0)  # a stated depth outside this is not used
GATE_WIDTH_DEFAULT_M = 1.0       # as the page draws a gate without a width


def _js_finite(v) -> bool:
    """Number.isFinite: a real number, never a bool or a numeric string."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _js_truthy(v) -> bool:
    if v is None or v is False:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v == v and v != 0
    if isinstance(v, str):
        return v != ""
    return True   # true, and any object or array, even empty


def _js_text(v) -> str:
    """typeof v==='string' ? v.slice(0,60) : '' (60 UTF-16 units, as the page counts)."""
    if not isinstance(v, str):
        return ""
    units = v.encode("utf-16-le", "surrogatepass")
    return units[:120].decode("utf-16-le", "surrogatepass") if len(units) > 120 else v


def _rect(r):
    if (isinstance(r, list) and len(r) == 4 and all(_js_finite(v) for v in r)
            and r[2] > 0 and r[3] > 0):
        return r
    return None


def _kind(item: dict, fallback: str) -> str:
    tag = " ".join(v for v in (item.get("kind"), item.get("role"), item.get("id"), item.get("name"))
                   if isinstance(v, str)).lower()
    if _GATE.search(tag) and _js_truthy(item.get("edge")):
        return "gate"
    if _DECK.search(tag):
        return "deck"
    if _POOL.search(tag):
        return "pool"
    if _PAVING.search(tag):
        return "paving"
    return fallback


def _gate(item) -> dict:
    gate = {"kind": "gate", "name": _js_text(item.get("name")) if isinstance(item, dict) else ""}
    if isinstance(item, dict):
        for key in ("edge", "x", "width"):
            if key in item:
                gate[key] = item[key]
    return gate


def _items(site) -> list:
    """[(record, source item)] in the page's order; record is what siteFeatures returns."""
    out = []
    if not isinstance(site, dict):
        return out

    def listed(key):
        value = site.get(key)
        return value if isinstance(value, list) else []

    for f in listed("garden"):
        if isinstance(f, dict) and _rect(f.get("rect")):
            out.append(({"kind": _kind(f, "green"), "name": _js_text(f.get("name")), "rect": list(f["rect"])}, f))
    for f in listed("paths"):
        if isinstance(f, dict) and _rect(f.get("rect")):
            out.append(({"kind": "paving", "name": "", "rect": list(f["rect"])}, f))
    for f in listed("features"):
        if not isinstance(f, dict):
            continue
        kind = _kind(f, "green")
        if kind == "gate" or (not _js_truthy(f.get("rect")) and _js_truthy(f.get("edge"))):
            out.append((_gate(f), f))
        elif _rect(f.get("rect")):
            out.append(({"kind": kind, "name": _js_text(f.get("name")), "rect": list(f["rect"])}, f))
    for g in listed("gates"):
        if isinstance(g, (dict, list)):
            out.append((_gate(g), g))
    return out


def site_features(site) -> list:
    """Python twin of siteFeatures(site) in public/app/ui/connected-workspace.mjs.

    Kinds are pool / green / deck / paving / gate. The deck test comes before the
    pool test, so «سطح المسبح» (the pool deck) is a deck, not a second pool.
    Malformed items (a bad rect, a non-object) are skipped; nothing is invented.
    """
    return [record for record, _ in _items(site)]


def plot_size(site):
    """(w, d) of the plot in metres, or None when the site gives no usable size."""
    try:
        w = float(site.get("w") or 0.0)
        d = float(site.get("d") or 0.0)
    except (AttributeError, TypeError, ValueError):
        return None
    return (w, d) if (w > 0 and d > 0 and math.isfinite(w) and math.isfinite(d)) else None


def survey(site, ids=False):
    """One pass over the site: (surfaces to draw, gates to draw, items not drawn).

    ``ids``: each gate also carries ``source_id`` (its own id, as text), for a
    consumer that names what it draws (the 3D); the sheets' gates stay as they are."""
    items = _items(site)
    size = plot_size(site)
    if size is None:
        return [], [], [{"kind": record["kind"], "id": _js_text(source.get("id")) if isinstance(source, dict) else "",
                         "name": record["name"], "reason": "NO_PLOT_SIZE"} for record, source in items]
    w, d = size
    plan, gates, not_drawn, used = [], [], [], set()
    for index, (record, source) in enumerate(items):
        kind = record["kind"]
        raw = source.get("id") if isinstance(source, dict) else None
        if kind == "gate":
            edge, at, width = record.get("edge"), record.get("x"), record.get("width")
            if edge not in ("N", "S", "E", "W") or not _js_finite(at):
                not_drawn.append({"kind": kind, "id": _js_text(raw), "name": record["name"], "reason": "GATE_NOT_PLACED"})
                continue
            width = float(width) if _js_finite(width) and width > 0 else GATE_WIDTH_DEFAULT_M
            span = w if edge in ("N", "S") else d
            u0, u1 = max(0.0, at - width / 2.0), min(span, at + width / 2.0)
            if u1 - u0 <= 1e-6:
                not_drawn.append({"kind": kind, "id": _js_text(raw), "name": record["name"], "reason": "OUTSIDE_PLOT"})
                continue
            a, b = {"N": ([u0, 0.0], [u1, 0.0]), "S": ([u0, d], [u1, d]),
                    "W": ([0.0, u0], [0.0, u1]), "E": ([w, u0], [w, u1])}[edge]
            gates.append({"name": record["name"], "edge": edge, "a": a, "b": b, "width": round(u1 - u0, 6)})
            if ids:
                gates[-1]["source_id"] = _js_text(raw)
            continue
        if kind not in SURFACE_KINDS:
            continue
        x, z, rw, rd = (float(v) for v in record["rect"])
        if not (x >= -0.01 and z >= -0.01 and x + rw <= w + 0.01 and z + rd <= d + 0.01):
            not_drawn.append({"kind": kind, "id": _js_text(raw), "name": record["name"], "reason": "OUTSIDE_PLOT"})
            continue
        node_id = re.sub(r"[^\w.-]", "_", raw)[:60] if isinstance(raw, str) else ""
        if not node_id:
            node_id = "%s_%d" % (kind, index)
        if node_id in used:
            node_id = "%s_%d" % (node_id, index)
        used.add(node_id)
        entry = {"kind": kind, "id": node_id, "source_id": _js_text(raw), "name": record["name"],
                 "rect": [x, z, rw, rd]}
        if kind == "paving" and isinstance(source, dict) and _PARKING.search(" ".join(
                v for v in (source.get("kind"), source.get("role"), source.get("id"), source.get("name"))
                if isinstance(v, str)).lower()):
            entry["parking"] = True
            bays = next((source[k] for k in PARKING_BAY_KEYS if type(source.get(k)) is int), None)
            if bays is not None and 2 <= bays <= 200:
                entry["bays"] = bays
        if kind == "pool":
            entry["depth"] = POOL_DEPTH_DEFAULT_M
            for key in ("depth_m", "depth"):
                value = source.get(key)
                if _js_finite(value) and POOL_DEPTH_RANGE_M[0] <= value <= POOL_DEPTH_RANGE_M[1]:
                    entry["depth"] = float(value)
                    break
        plan.append(entry)
    return plan, gates, not_drawn


def site_plan(site) -> list:
    """The site surfaces to draw: pools, greens, decks and paving that lie on the plot.

    Same reading and the same on-plot test as the ground-floor plan in the page
    (drawSiteFeatures). Gates are lines on the boundary, see :func:`site_gates`.
    Each entry: kind, id (safe inside a node name), source_id, name,
    rect [x, z, w, d], and for a pool its depth (depth_m, else depth, else the
    stated default when neither is a sane number).
    """
    return survey(site)[0]


def site_gates(site) -> list:
    """Gates on the plot line: [{name, edge, a: [x, z], b: [x, z], width}].

    As the page draws them: a gate sits on edge N/S/E/W of the plot, centred at x
    (metres along that edge) with its width (1 m when none is given). A gate with
    no edge, or whose position is not a number, is not drawn; one that runs past
    a corner is cut at the corner.
    """
    return survey(site)[1]


# ── car parking on the site (launch QA 2026-12-02, V-1) ───────────────────────
# The villa «إطلاق-فيلا» drew «موقف مظلل لسيارتين» as a site feature (kind paving,
# a canopy and two stalls [x, z, w, d] of 3.0 x 5.4): the review said no parking
# was drawn and blocked approval for good (it read stalls as objects only), and
# the plan drew an unlabelled grey box. One reading, for the review
# (acs_brief_check) and the page (siteParking() in connected-workspace.mjs, its
# twin rule for rule): every item of any list in the site whose words say car
# parking, and its stalls, or the number of bays it states.
PARKING_WORDS = re.compile(r"park|carport|garage|stall|موقف|مواقف|كراج|جراج")
NOT_CAR_WORDS = re.compile(r"شاحن|truck|lorry|رافع|forklift|charg|شحن|انتظار|aisle|drive|lane")
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ـ": None})


def _words(item: dict, key: str) -> str:
    """The item's own words and its list's name, lower case, one alef."""
    parts = [item.get(k) for k in ("kind", "type", "role", "name", "id")] + [key]
    return " ".join(v for v in parts if isinstance(v, str)).lower().translate(_FOLD)


def _stall_rect(stall):
    """A stall as [x, z, w, d], written as that list or as an object with a rect."""
    return _rect(stall.get("rect")) if isinstance(stall, dict) else _rect(stall)


def parking(site) -> list:
    """[{name, rect, stalls: [[x, z, w, d], ...], bays}] for each car parking
    surface on the site: an item of any list of ``site`` (features, garden,
    paths, parking ...) whose kind, type, role, name, id or list name says car
    parking (not trucks, forklifts or charging), with a usable rect. ``stalls``
    are the stalls drawn in it (a list item [x, z, w, d], or {rect}); ``bays``
    the number of bays it states (bays, stalls, spaces or count), else None."""
    out = []
    if not isinstance(site, dict):
        return out
    for key, value in site.items():
        if not isinstance(value, list) or not isinstance(key, str):
            continue
        for item in value:
            if not isinstance(item, dict):
                continue
            tag = _words(item, key)
            if not PARKING_WORDS.search(tag) or NOT_CAR_WORDS.search(tag):
                continue
            rect = _rect(item.get("rect"))
            listed = item.get("stalls") if isinstance(item.get("stalls"), list) else []
            stalls = [list(r) for r in (_stall_rect(s) for s in listed) if r]
            if rect is None and not stalls:
                continue
            bays = next((int(item[k]) for k in PARKING_BAY_KEYS if _js_finite(item.get(k)) and item[k] > 0
                         and float(item[k]).is_integer()), None)      # Number.isInteger(v) && v > 0
            out.append({"name": _js_text(item.get("name")), "rect": list(rect) if rect else None,
                        "stalls": stalls, "bays": bays})
    return out


def site_not_drawn(site) -> list:
    """Site items the reader found but cannot place: [{kind, id, name, reason}].

    OUTSIDE_PLOT (a surface or gate off the plot), GATE_NOT_PLACED (no N/S/E/W
    edge or no numeric position) or NO_PLOT_SIZE. Drawings disclose these rather
    than dropping them silently.
    """
    return survey(site)[2]
