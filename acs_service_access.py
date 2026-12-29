"""Finish short, explicitly requested service links in new ground-level site sketches.

Routes start at the actual perimeter service gate. No routing through other
paving, across occupied land or up a change of level. Contacts are measured
in plan only. The cutoffs here are geometric heuristics, not clearance rules.
"""
from copy import deepcopy
import math
import re

from acs_brief_check import plain
from acs_geometry_contract import INDUSTRIAL_TYPES, open_air
from acs_layout_repair import _protected
from acs_plot_rules import wall_half
from acs_self_heal import stamp
from acs_service_path import EPS, _PATH, _SERVICE, _SIZE, _collision
from acs_site_features import _gate_measure, _rect, plot_size

_ROUTE = re.compile(r"(?:ممر|مسار|رصف|طريق|بوابه)\s+(?:ال)?خدم(?:ه|ات)|service[ -](?:access|path|gate|walk|route)")
_WASTE = re.compile(r"حاوي|نفايا|قمامه|\b(?:bins?|waste|refuse|garbage)\b")
_STOP = re.compile(r"\b(?:و?لا|بلا|بدون|دون|الغ|الغي|احذف|شيل|استبعد|تجاهل|منع|ممنوع|ثابت|no|not|without|omit|remove|cancel|fixed|keep)\b")
_SHARED = re.compile(r"سيار|مواقف|عائل|مشاه|ضيوف|drive|car\b|vehicle|parking|family|pedestrian|guest")
_MIN = .75
_ROLES = {"storage", "mechanical", "electrical", "laundry", "utility", "kitchen", "service"}


def _request(brief):
    if not isinstance(brief, str) or len(brief) > 64000:
        return False, False
    text = plain(brief)
    if not _ROUTE.search(text) or _SIZE.search(text):
        return False, False
    # A later cancellation anywhere in the brief wins. Only the part before
    # the request is relevant for phrases like "without crossing the patio".
    waste = any(_ROUTE.search(c) and _WASTE.search(c) for c in re.split(r"[؛;.!؟\n]", text))
    for clause in re.split(r"[،,؛;.!؟\n]", text):
        route, bins = _ROUTE.search(clause), _WASTE.search(clause)
        if not (route or bins):
            continue
        if (_STOP.search(clause[:max(m.end() for m in (route, bins) if m)])
                or re.search(r"ثابت|ملغي|الغاء|لا تغير|محظور|locked|fixed|cancelled|removed", clause)):
            return False, False
    return True, waste


def _touch(a, b):
    cross = [min(a[i]+a[i+2], b[i]+b[i+2])-max(a[i], b[i]) for i in (0, 1)]
    return min(cross) >= -EPS and max(cross) >= _MIN-EPS


def _clear(rect, size, occupied):
    return (all(rect[i] >= -EPS and rect[i]+rect[i+2] <= size[i]+EPS for i in (0, 1))
            and not any(_collision(rect, x) for x in occupied))


def _real_gate(feature, size):
    edge, centre, width = _gate_measure(feature, size)
    r = feature["rect"]
    if edge not in ("N", "S", "W", "E") or centre is None or width is None:
        return False
    i = int(edge in ("N", "S"))
    j = 1-i
    return (abs(r[i] - (size[i]-r[i+2] if edge in ("S", "E") else 0)) <= EPS
            and abs(r[j]+r[j+2]/2-centre) <= EPS and abs(width-r[j+2]) <= EPS
            and r[i+2] <= .5 and width >= _MIN)


def _network(features, size, occupied):
    gates, walks = [], []
    for k, f in enumerate(features):
        name = plain(f.get("name") or "")
        r = f["rect"]
        if f["kind"] == "gate" and _SERVICE.search(name) and not _SHARED.search(name):
            if _real_gate(f, size) and _clear(r, size, occupied):
                gates.append(r)
        elif (f["kind"] in _PATH and min(r[2:]) >= _MIN-EPS
              and (_SERVICE.search(name) or re.search("صيانه|maintenance", name))
              and not _SHARED.search(name) and _clear(r, size, occupied)):
            walks.append(k)
    if len(gates) != 1 or not 0 < len(walks) <= 32:
        return []
    reached = [gates[0]]
    connected = []
    for face in reached:
        for k in walks:
            if k not in connected and _touch(face, features[k]["rect"]):
                connected.append(k)
                reached.append(features[k]["rect"])
    return connected


def _link(i, lo, hi, start, width):
    coords = [0.] * 4
    coords[i], coords[i+2] = lo, hi-lo
    coords[1-i], coords[3-i] = start, width
    return [round(v, 6) for v in coords]


def _door_links(model, rooms, paths):
    for room in rooms:
        if room.get("role") not in _ROLES or open_air(room):
            continue
        r, half = room["rect"], wall_half(model, room)
        for door in room.get("doors") or []:
            if door["edge"] not in ("N", "S", "E", "W"):
                continue
            axis = int(door["edge"] in ("N", "S"))
            j = 1-axis
            positive = door["edge"] in ("S", "E")
            face = r[axis] + (r[axis+2]+half if positive else -half)
            offset, w = door["offset"], door["width"]
            if not (all(type(n) in (int, float) and math.isfinite(n) for n in (offset, w))
                    and _MIN <= w <= 3 and w/2 <= offset <= r[j+2]-w/2):
                continue
            start = r[j] + offset - w/2
            for p in paths:
                if start < p[j]-EPS or start+w > p[j]+p[j+2]+EPS:
                    continue
                lo, hi = (face, p[axis]) if positive else (p[axis]+p[axis+2], face)
                if EPS < hi-lo <= min(.12, half)+EPS:
                    yield _link(axis, lo, hi, start, w), "عتبة خدمة " + room.get("name", "")


def _bin_link(bin_box, paths, size, occupied):
    """A straight apron, optionally with a single short return at the route end."""
    choices = []
    for p in paths:
        for i in (0, 1):
            j = 1-i
            if bin_box[j+2] < .60:
                continue
            lo, hi = sorted((bin_box, p), key=lambda v: v[i])
            a, b = lo[i]+lo[i+2], hi[i]
            width = min(1.2, max(1., bin_box[j+2]))
            if b-a < -EPS or b-a > 1.5:
                continue
            k = bin_box[j] + (bin_box[j+2]-width)/2
            if b-a <= EPS and min(bin_box[j]+bin_box[j+2],p[j]+p[j+2])-max(bin_box[j],p[j]) >= .6-EPS:
                return ()
            if b-a <= EPS:
                continue
            # Align with the bin centre. Fill a bend across the full
            # route width when the target lies beyond the path end.
            if 0 < p[j]-k < _MIN:
                k = p[j]-_MIN
            elif 0 < k+width-p[j]-p[j+2] < _MIN:
                k = p[j]+p[j+2]+_MIN-width
            if min(bin_box[j]+bin_box[j+2], k+width)-max(k, bin_box[j]) < .60-EPS:
                continue
            strips = [_link(i, a, b, k, width)]
            if min(k+width, p[j]+p[j+2])-max(k, p[j]) < _MIN-EPS:
                low, high = (k, p[j]) if k < p[j] else (p[j]+p[j+2], k+width)
                if not EPS < high-low <= 1.2 or p[i+2] > 2.5:
                    continue
                strips.append(_link(j, low, high, p[i], p[i+2]))
            if (all(_clear(s, size, occupied) for s in strips) and _touch(strips[-1], p)
                    and (len(strips) == 1 or _touch(*strips))):
                choices.append((sum(r[2]*r[3] for r in strips), strips))
    return min(choices)[1] if choices else ()


def _repair(model, brief):
    requested, waste = _request(brief)
    if not requested:
        return model
    site, meta = model.get("site") or {}, model.get("meta") or {}
    fs = site.get("features")
    size = plot_size(site)
    if (not size or not isinstance(fs, list) or not 1 <= len(fs) < 200
            or meta.get("acs_plan_source") or meta.get("type") in INDUSTRIAL_TYPES
            or any(site.get(k) for k in ("objects", "obstacles", "walls", "barriers", "ramps",
                                         "paths", "gardens", "pools", "gates", "parking", "slope"))
            or len(model["levels"]) > 8 or (meta.get("acs_roof") or {}).get("occupied_floor")):
        return model
    levels = [v for v in model["levels"] if v.get("kind") != "roof" or v.get("occupied_floor")]
    if len(levels) != 1 or levels[0].get("index") != 0 or levels[0].get("split_level"):
        return model
    floor = model["floors"][levels[0]["template"]]
    rooms = floor["rooms"]
    if (len(rooms) > 128 or sum(len(r.get("doors") or []) for r in rooms) > 256
            or any(_protected(o) for o in (model, site, meta, levels[0], floor, *rooms, *fs))):
        return model
    walls, obstructions = [], []
    for r in rooms:
        if (not _rect(r.get("rect")) or r.get("bays") or r.get("chamfers")
                or any(_protected(d) for d in r.get("doors") or [])):
            return model
        x, z, w, d = r["rect"]
        h = 0 if open_air(r) else wall_half(model, r)
        walls.append([x-h, z-h, w+h*2, d+h*2])
    for f in fs:
        rect = _rect(f.get("rect"))
        if (not rect or not _clear(rect, size, ()) or (f.get("shape") not in (None, "rect", "rectangle")
                    and (f["kind"] in _PATH | {"gate", "bin", "bins", "waste"} or f.get("shape") != "circle"))
                or any(f.get(k) for k in ("angle", "rotation", "slope", "elevation", "elevation_m", "base_y"))):
            return model
        name = plain(f.get("name") or "")
        if f["kind"] not in _PATH | {"gate"} or _SHARED.search(name):
            obstructions.append(rect)
    network = _network(fs, size, walls+obstructions)
    if not network:
        return model
    routes = [fs[k]["rect"] for k in network]
    occupied = walls + [f["rect"] for f in fs]
    bins = [f for f in fs if f["kind"] in {"bin", "bins", "waste"}]
    extra = []
    for r, name in _door_links(model, rooms, routes):
        if _clear(r, size, occupied):
            extra.append((r, name))
            occupied.append(r)
    if waste and len(bins) == 1:
        for r in _bin_link(bins[0]["rect"], routes, size, occupied):
            extra.append((r, "وصلة خدمة الحاويات"))
    if not extra or len(extra) > 12 or len(extra)+len(fs) > 200:
        return model
    ids = {f.get("id") for f in fs}
    result, notes = deepcopy(model), []
    for i, (r, name) in enumerate(extra, 1):
        key = "service_link_" + str(i)
        if key in ids:
            return model
        result["site"]["features"].append(dict(id=key, kind="path", name=name, rect=r))
        notes.append(dict(step="paving", status="applied", kind="added", rule="اتصال مسار الخدمة",
                          room=name, before=None, after=r,
                          text="أضيف رصف عند %s دون تحريك الأبواب أو التجهيزات." % name))
    return stamp(result, notes)


def repair(model, brief):
    """Inconsistent geometry or missing evidence must not trigger a change."""
    try:
        return _repair(model, brief)
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, ArithmeticError):
        return model
