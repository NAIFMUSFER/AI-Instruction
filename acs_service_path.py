"""Ground-level service connections between separate buildings.

A service corridor in one building can have an exterior door onto a paved
serving strip to the other. This is never proof of an internal door, a shared
wall or a universally accessible route. Work in finished wall faces.
"""
from copy import deepcopy
import re

from acs_site_features import _rect, plot_size
from acs_geometry_contract import open_air
from acs_plot_rules import wall_half

EPS = .001
_PATH = {"path", "walkway", "footpath", "paving", "walk", "paved_path"}
_SERVICE = re.compile(r"خدم|توريد|تقديم|تموين|service|serving|supply", re.I)
_FIXED = re.compile(r"داخلي|من\s+الداخل|داخل\s+المبني|مغطي|مسقوف|مباشر|دون الخروج|بدون الخروج|inside|indoor|covered|direct", re.I)
_SIZE = re.compile(r"(?:ممر|رصف|مسار|path|paving|walkway)[^،,\n.]{0,45}(?:عرض|مقاس|ثابت|محدد|width|fixed|\d)", re.I)


def _collision(a, b):
    return all(min(a[i]+a[i+2], b[i]+b[i+2]) - max(a[i], b[i]) > EPS for i in (0, 1))


def _frozen(item):
    return any(item.get(k) for k in ("locked", "fixed", "approved", "pinned", "imported", "user_placed",
                                     "position_locked", "locked_rooms", "constraints", "locked_items"))


def _paths(model, rooms, brief, repair):
    from acs_brief_check import plain
    # Never infer a link across levels or an unspecified second circulation area.
    site = model.get("site") or {}
    features = site.get("features")
    if not isinstance(features, list) or not 0 < len(features) <= 200 or not plot_size(site):
        return
    if any(site.get(k) for k in ("objects", "obstacles", "walls", "barriers", "ramps")):
        return
    text = plain(brief)
    if any(_FIXED.search(c) and re.search("ممر (?:ال)?خدمه|وصله (?:ال)?خدمه|service", c)
           for c in re.split(r"[،,؛.\n]", text)):
        return
    if repair and (_SIZE.search(text) or any(_frozen(x) for x in (model, model.get("meta") or {}, site))):
        return
    levels = [v for v in model["levels"] if v.get("kind") != "roof"]
    if len(levels) != 1 or levels[0].get("index") != 0:
        return
    floor = model["floors"][levels[0]["template"]]
    occupied = []
    if repair and (_frozen(floor) or _frozen(levels[0]) or any(_frozen(r) for r in rooms)):
        return
    for room in floor["rooms"]:
        x, z, w, d = room["rect"]
        h = 0 if open_air(room) else wall_half(model, room)
        if room.get("bays") or room.get("chamfers"):
            return
        occupied.append([x-h, z-h, w+2*h, d+2*h])
    choices = []
    for n, entry in enumerate(features):
        rect = _rect(entry.get("rect"))
        if not rect:
            if entry.get("kind") == "gate":
                continue
            return
        if entry.get("kind") in _PATH:
            if _SERVICE.search(str(entry.get("name") or "")):
                choices.append((n, entry, rect))
        else:
            occupied.append(rect)
    if len(choices) > 16:
        return
    ends = []
    for room in rooms:
        ports = []
        for door in room.get("doors") or []:
            side = door["edge"]
            axis = 1 if side in ("N", "S") else 0
            cross = 1 - axis
            sign = 1 if side in ("E", "S") else -1
            r = room["rect"]
            centre = r[cross] + door["offset"]
            surface = r[axis] + (r[axis+2] if sign > 0 else 0) + sign * wall_half(model, room)
            for n, item, rect in choices:
                if (min(rect[2:]) < .60 or centre < rect[cross]-EPS or centre > rect[cross]+rect[cross+2]+EPS):
                    continue
                gap = sign * (rect[axis] + (rect[axis+2] if sign < 0 else 0) - surface)
                # A centreline-to-face rounding gap only. Do not bridge open ground.
                if -EPS <= gap <= (min(.12, wall_half(model, room)) + EPS if repair else EPS):
                    if repair and (_frozen(item) or any(k in item for k in
                            ("width", "length", "span", "size", "x", "z", "w", "d", "height", "elevation", "slope"))):
                        continue
                    ports.append((n, axis, sign, max(0., gap), centre, door["width"]))
        if not ports or len(ports) > 8:
            return
        ends.append(ports)
    for a in ends[0]:
        for b in ends[1]:
            if a[1] != b[1] or a[2] != -b[2]:
                continue
            rects = {n: list(features[n]["rect"]) for n in (a[0], b[0])}
            for n in rects:
                for _, axis, sign, gap, _, _ in (a, b):
                    if gap > EPS:
                        if sign > 0:
                            rects[n][axis] = round(rects[n][axis]-gap, 6)
                        rects[n][axis+2] = round(rects[n][axis+2]+gap, 6)
            # Two strips may form a single rectangle only. No inference from
            # point contacts, a narrow neck, occupied paving or a barrier.
            x, y = rects[a[0]], rects[b[0]]
            if a[0] != b[0]:
                i, j = a[1], 1-a[1]
                if (abs(x[i]-y[i]) > EPS or abs(x[i+2]-y[i+2]) > EPS
                        or min(abs(x[j]+x[j+2]-y[j]), abs(y[j]+y[j+2]-x[j])) > EPS):
                    continue
            cross = 1-a[1]
            low = min(r[cross] for r in rects.values())
            high = max(r[cross]+r[cross+2] for r in rects.values())
            if any(c-w/2 < low-EPS or c+w/2 > high+EPS for *_, c, w in (a, b)):
                continue
            size = plot_size(site)
            if any(min(r[0], r[1], size[0]-r[0]-r[2], size[1]-r[1]-r[3]) < -EPS or
                   any(_collision(r, obstacle) for obstacle in occupied) for r in rects.values()):
                continue
            yield rects


def connected(model, rooms, brief):
    return next(_paths(model, rooms, brief, False), None) is not None


def join_thresholds(model, brief):
    """Extend only existing service paving, never doors, rooms, decks or walls."""
    from acs_spatial_intent import evaluate, extract
    from acs_brief_judge import indexed_rooms
    from acs_self_heal import stamp
    links = {r["key"] for r in extract(brief) if r["kind"] == "connection"
             and not r["deny"] and "service" in (r["a"], r["b"])}
    if not links:
        return model
    for item in evaluate(model, brief):
        if not (item["key"] in links and item["status"] == "unmet" and len(item["rooms"]) == 2):
            continue
        refs = indexed_rooms(model)
        rooms = [refs[r][1] for r in item["rooms"]]
        plan = next(_paths(model, rooms, brief, True), None)
        if not plan:
            continue
        candidate, notes = deepcopy(model), []
        for n, rect in plan.items():
            feature = candidate["site"]["features"][n]
            old = feature["rect"]
            if old == rect:
                continue
            feature["rect"] = rect
            notes.append(dict(step="paving", kind="shifted", rule="اتصال رصف الخدمة بالعتبة", status="applied",
                              before=old, after=rect, room=feature["name"],
                              text="وصل رصف %s حتى وجه الجدار دون تحريك فتحات المبنى." % feature["name"]))
        if notes and any(r["key"] == item["key"] and r["status"] == "met" for r in evaluate(candidate, brief)):
            model = stamp(candidate, notes)
    return model


def _pool_face(fences, gate, water):
    """Require a closed rectangular fence with the gate in its only opening."""
    from acs_gate_normalize import _joins
    if not _joins(gate, fences) or any(_collision(gate, f) for f in fences):
        return
    sides = {(i, s): [] for i in (0, 1) for s in (-1, 1)}
    for rect in fences + [gate]:
        axis = int(rect[2] > rect[3])
        if rect[axis] + rect[axis+2] < water[axis]:
            sign = -1
        elif rect[axis] > water[axis] + water[axis+2]:
            sign = 1
        else:
            return
        sides[axis, sign].append(rect)
    if not all(sides.values()):
        return
    inner = {(i, s): rows[0][i] + (rows[0][i+2] if s < 0 else 0) for (i, s), rows in sides.items()}
    for (i, s), rows in sides.items():
        j = 1-i
        end = inner[j, -1]
        for r in sorted(rows, key=lambda rect: rect[j]):
            face = r[i] + (r[i+2] if s < 0 else 0)
            if abs(face-inner[i, s]) > EPS or r[j] > end+EPS:
                return
            end = max(end, r[j]+r[j+2])
        if end < inner[j, 1]-EPS:
            return
        if gate in rows:
            side = i, s
    return side


def join_pool_access(model, brief):
    """Fill a short dry-side gap only. No change to a barrier or its opening."""
    try:
        return _join_pool_access(model, brief)
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, ArithmeticError):
        return model  # never infer a route from malformed data


def _join_pool_access(model, brief):
    from acs_brief_check import plain
    from acs_self_heal import stamp
    from acs_spatial_intent import _NEG, _OPTION
    text = plain(brief) if isinstance(brief, str) and len(brief) <= 64000 else ""
    if "مسبح" not in text or _SIZE.search(text):
        return model
    request = False
    for c in re.split(r"[،,؛.\n]", text):
        if not re.search(r"ممر|ممشي|مسار|رصف|رصيف|بوابه", c):
            continue
        if re.search(r"عرض|مقاس|ثابت|محدد|\d", c):
            return model
        if re.search(r"مسبح|(?:جميع|كل|كافه) (?:ال)?مناطق", c):
            if _NEG.search(c) or _OPTION.search(c):
                return model
            if not re.search(r"خدم|سيار|شحن|توريد", c):
                request |= bool(re.search(r"ممر|ممشي|مسار|رصف|رصيف", c))
    site, meta = model.get("site") or {}, model.get("meta") or {}
    features = site.get("features")
    if (not request or not isinstance(features, list) or not 0 < len(features) < 200
            or not plot_size(site) or meta.get("acs_plan_source")
            or any(site.get(k) for k in ("objects", "obstacles", "walls", "barriers", "ramps",
                                         "paths", "gardens", "pools", "gates"))
            or any(_frozen(x) for x in (model, meta, site, *features))
            or any(not _rect(f.get("rect")) or f.get("id") == "walk_connector" for f in features)):
        return model
    gates = [f for f in features if f.get("kind") == "pool_door"]
    water = [f["rect"] for f in features if f.get("kind") == "pool"]
    fences = [f["rect"] for f in features if f.get("kind") in ("fence", "pool_fence")]
    if len(gates) != 1 or len(water) != 1:
        return model
    size = plot_size(site)
    if any(min(r[0], r[1], size[0]-r[0]-r[2], size[1]-r[1]-r[3]) < -EPS
           for r in (f["rect"] for f in features)):
        return model
    gate = gates[0]["rect"]
    side = _pool_face(fences, gate, water[0])
    if not side:
        return model
    axis, sign = side
    cross = 1-axis
    if len(model["levels"]) > 32:
        return model
    levels = [v for v in model["levels"] if v.get("kind") != "roof"]
    if len(levels) != 1 or levels[0].get("index") != 0:
        return model
    floor = model["floors"][levels[0]["template"]]
    if _frozen(levels[0]) or _frozen(floor) or len(floor["rooms"]) > 256:
        return model
    occupied = [f["rect"] for f in features]
    for room in floor["rooms"]:
        if _frozen(room) or room.get("bays") or room.get("chamfers") or not _rect(room.get("rect")):
            return model
        x, z, w, d = room["rect"]
        h = 0 if open_air(room) else wall_half(model, room)
        occupied.append([x-h, z-h, w+2*h, d+2*h])
    face = gate[axis] + (gate[axis+2] if sign > 0 else 0)
    for item in features:
        if item.get("kind") not in _PATH - {"paving"} or re.search(
                r"خدم|سيار|شحن|توريد|service|vehicle|truck|drive", str(item.get("name", "")), re.I):
            continue
        path = item["rect"]
        edge = path[axis] + (path[axis+2] if sign < 0 else 0)
        gap = round(sign*(edge-face), 6)
        if (not EPS < gap <= .5 or path[cross] > gate[cross]+EPS
                or path[cross]+path[cross+2] < gate[cross]+gate[cross+2]-EPS):
            continue
        if any(k in f for f in (item, gates[0]) for k in (
                "width", "width_m", "length", "span", "size", "x", "z", "w", "d", "height", "elevation", "slope")):
            return model
        if any(v.get("feature_id") in (item.get("id"), gates[0].get("id")) for v in meta.get("outdoor_sizes", [])):
            return model
        rect = list(gate)
        rect[axis], rect[axis+2] = round(min(face, edge), 6), gap
        # Keep a full gate-width approach clear on the path as well.
        approach = list(rect)
        approach[axis], approach[axis+2] = path[axis], path[axis+2]
        if any(_collision(rect, obstacle) or _collision(approach, obstacle)
               for obstacle in occupied if obstacle is not path):
            return model
        copy = deepcopy(model)
        copy["site"]["features"].append(dict(id="walk_connector", kind="path", name="وصلة ممر المشاة", rect=rect))
        return stamp(copy, [dict(step="paving", kind="added", rule="وصل رصف المشاة خارج الحاجز",
                                 status="applied", before=None, after=rect, room="وصلة ممر المشاة",
                                 text="إكمال رصف المشاة حتى وجه البوابة الخارجي مع إبقاء الحاجز والفتحة كما هما.")])
    return model
