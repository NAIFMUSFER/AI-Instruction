"""Room shapes from the owner's words (room shapes stage 4, 2026-12-12).

Owner 2026-12-12: «وش الحل مع الشكل المنحني او المايل»؛ and earlier «هل أغيّر بنية
المشروع حتى تُرسم الجدران المنحنية والمائلة فعلًا؟ — نعم». Stages 1–3 (#434, #444,
#467) draw a room's semicircular and angled bays and its cut corners in 2D, 3D and
IFC (acs_room_shape); nothing put them in a plan from a description or a written
edit, so «مجلس بواجهة نصف دائرية» was still drawn with straight walls.

acs_brief_check reads each such shape as a row in the owner's words and says what
ACS draws of it ("drawn": shape_drawn). After a plan is drawn, on every path (the
quick generator, the AI designer, a written edit), this module draws it, with no
provider request:

- "curve": a semicircular bay on an outside wall of the room it names;
- "window": a three-sided bay with one window on its front;
- "chamfer": a cut corner where two outside walls of the room meet, else a
  three-sided bay (its two angled walls).

Every size is ACS's assumption, said so in the plan's assumptions with its clear
size. A shape is kept only where it fits: on an outside wall clear of the room's
doors, inside the plot, clear of every other room of its storey, valid for
acs_room_shape.check_room, and only when the full review blocks on nothing more
than it did without it (acs_plan_voids does the same for its own changes). A shape
that fits nowhere is not drawn: the review says so in the owner's words
(acs_brief_check.drawn_note) and the plan stays as it was.
"""

import copy
import math
import re

import acs_room_shape as RS

# What one generation may draw: a few shapes, each tried in a bounded number of places
# (each try runs the full review once, about 0.03 s on a two-storey villa).
MAX_DRAWN = 4
MAX_TRIES = 8
# The sizes ACS assumes, clear between the finished inside faces (owner rule).
CURVE_CLEAR = (3.0, 1.8)          # widest, narrowest mouth of a curved bay
CURVE_DEPTH_RATIO = 1.0 / 3.0     # depth / clear width («نصف دائري»: one half)
WINDOW_CLEAR = (2.4, 1.6)
WINDOW_DEPTH = 0.6
WINDOW_ANGLE = 45.0
CHAMFER_CLEAR = (1.2, 0.6)        # the cut corner's clear leg, at most a quarter of the room's short side
DOOR_GAP = 0.15                   # wall kept between a door and a bay's mouth
STEP = 0.05
BAY_WINDOW = {"height": 1.4, "sill": 0.9}
EPS = 1e-6
# Rooms a shape is never drawn in: circulation, wet and service rooms, cores, outdoor
# spaces. A shape the owner names for one of them is said not drawn (drawn_note).
NOT_HOSTS = frozenset({
    "stairs", "stair", "staircase", "lift", "elevator", "corridor", "hallway", "passage", "lobby_core",
    "bathroom", "toilet", "wc", "ensuite", "toilet_male", "toilet_female", "toilet_accessible",
    "public_toilet", "accessible_toilet", "shaft", "duct", "riser", "store", "storage", "storeroom",
    "store_room", "laundry", "garage", "parking", "carport", "plant", "electrical", "mechanical", "pump",
    "tank", "light_well", "court", "courtyard", "void", "terrace", "balcony", "yard", "garden",
    "roof_deck", "sahn", "pantry"})


def _num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _fmt(value):
    return ("%.2f" % value).rstrip("0").rstrip(".") if abs(value - round(value)) > 1e-9 else "%d" % round(value)


def _snap(value):
    return round(round(value / STEP) * STEP, 4)


def _rect(room):
    rect = room.get("rect") if isinstance(room, dict) else None
    if isinstance(rect, list) and len(rect) == 4 and all(_num(v) for v in rect) and rect[2] > 0 and rect[3] > 0:
        return [float(v) for v in rect]
    return None


def _role(room):
    return str(room.get("role") or "").strip().lower()


def _name(room):
    name = room.get("name")
    return name.strip() if isinstance(name, str) and name.strip() else str(room.get("id"))


# An outdoor space or a room with no wall is open air: it covers no wall of the room
# beside it (the same reading as the review's shared geometry, which runs in the
# designer's sandbox and is not imported by server modules).
OUTDOOR_ROLES = frozenset({"courtyard", "terrace", "balcony", "parking", "yard", "garden", "playground",
                           "roof_deck", "sahn"})
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}
RUN_EPS = 1e-4


def _enclosed(room):
    walls = room.get("walls")
    if isinstance(walls, str) and walls.lower() in ("none", "line"):
        return False
    if isinstance(walls, list) and not walls:
        return False
    return _role(room) not in OUTDOOR_ROLES


def _edge(rect, side):
    """(line, lo, hi) of one side of [x, z, w, d]: N/S lines are z values, E/W x values."""
    x, z, w, d = rect
    if side in ("N", "S"):
        return (z if side == "N" else z + d), x, x + w
    return (x if side == "W" else x + w), z, z + d


def _exterior_runs(room, rooms, side):
    """[(lo, hi)] along one side of the room that no enclosed indoor room touches."""
    line, lo, hi = _edge(_rect(room), side)
    covered = []
    for other in rooms:
        rect = _rect(other)
        if other is room or rect is None or not _enclosed(other):
            continue
        line2, lo2, hi2 = _edge(rect, OPPOSITE[side])
        if abs(line - line2) <= RUN_EPS and min(hi, hi2) - max(lo, lo2) > RUN_EPS:
            covered.append((max(lo, lo2), min(hi, hi2)))
    runs, cursor = [], lo
    for a, b in sorted(covered):
        if a - cursor > RUN_EPS:
            runs.append((cursor, a))
        cursor = max(cursor, b)
    if hi - cursor > RUN_EPS:
        runs.append((cursor, hi))
    return runs


def _host(room):
    return (_rect(room) is not None and _enclosed(room) and _role(room) not in NOT_HOSTS
            and not room.get("polygon") and len(RS._items(room, "bays")) < RS.MAX_BAYS)


def _floor_rooms(model, template):
    floor = (model.get("floors") or {}).get(template)
    rooms = floor.get("rooms") if isinstance(floor, dict) else None
    return [r for r in rooms if isinstance(r, dict)] if isinstance(rooms, list) else []


def _street_sides(model):
    site = model.get("site") if isinstance(model.get("site"), dict) else {}
    streets = site.get("streets")
    return [s for s in streets if s in RS.EDGES] if isinstance(streets, list) else []


def _blocking(model, brief, requirements):
    """The review's blocking notes by code (acs_plan_voids._blocking), or None."""
    from acs_plan_voids import _blocking as blocking
    return blocking(model, brief, requirements)


def _notes(model, brief, requirements):
    """Every note of the owner's review, blocking and «للعلم» alike, by code and wording
    (its numbers aside, so a room's new area alone is not a new note), or None.
    A shape is kept only where it adds none: live 2026-12-12, «اجعل المجلس دائري» on
    the ready villa drew a bay into the front strip the plot keeps for parking, and
    the review said it only «للعلم» («فراغات خارج المساحة القابلة للبناء»). The wording
    counts because one note can list several rooms (a second room outside the
    buildable area changes the list, not the number of notes)."""
    import re
    from collections import Counter
    from acs_plan_bridge import existing_geometry_verifier
    from acs_plan_review import PlanWorkspace
    try:
        ws = PlanWorkspace(existing_geometry_verifier)
        rev = ws.propose(model, brief=brief if isinstance(brief, str) and brief.strip() else "مخطط",
                         requirements=requirements if isinstance(requirements, list) else [],
                         expected_head=None, note="فحص الشكل")
        review = ws.review(rev.id)
    except Exception:
        return None
    from acs_brief_check import SHAPE_CODE

    def said(item):
        # The request's own shape note changes its words once the shape is drawn.
        code = str(item.get("code"))
        return (code, "" if code == SHAPE_CODE else re.sub(r"\d+(?:[.,٫]\d+)?", "#", str(item.get("message") or "")))
    return Counter(said(i) for key in ("issues", "advisories") for i in review.get(key) or [] if isinstance(i, dict))


def _keeps_setbacks(before, after, need):
    """True when ``after`` keeps every stated setback in ``need`` ({side: metres}) open:
    a bay never narrows a side's strip below what the brief states, nor at all where
    the plan already falls short of it (the review counts one note per side, so a
    deeper shortfall would not read as worse)."""
    if not need:
        return True
    import acs_brief_check as BC
    was, now = BC.setbacks(before), BC.setbacks(after)
    if was is None or now is None:
        return True
    return all(now[side] + BC.LENGTH_TOL >= min(was[side], metres) for side, metres in need.items())


def _no_worse(before, after):
    return after is not None and all(n <= before[code] for code, n in after.items())


def _subtract(runs, cuts):
    out = []
    for a, b in runs:
        pieces = [(a, b)]
        for c, d in cuts:
            nxt = []
            for p, q in pieces:
                if d <= p + EPS or c >= q - EPS:
                    nxt.append((p, q))
                    continue
                if c - p > EPS:
                    nxt.append((p, c))
                if q - d > EPS:
                    nxt.append((d, q))
            pieces = nxt
        out += pieces
    return [(a, b) for a, b in out if b - a > EPS]


def _free(room, rooms, edge, t):
    """[(lo, hi)] offsets of an outside stretch of ``edge`` a bay's mouth may take: off
    the other rooms of the storey, a wall from each end and from the chamfer legs,
    clear of the room's doors and of any bay already there."""
    rect = _rect(room)
    start = rect[0] if edge in ("N", "S") else rect[1]
    runs = [(a - start, b - start) for a, b in _exterior_runs(room, rooms, edge)]
    lo, hi, length = RS.legs(room, edge, rect)
    runs = _subtract(runs, [(-1.0, lo + t), (hi - t, length + 1.0)])
    cuts = []
    for door in RS._items(room, "doors"):
        if door.get("edge") == edge and _num(door.get("offset")):
            w = door.get("width") if _num(door.get("width")) else 0.9
            cuts.append((door["offset"] - w / 2.0 - DOOR_GAP, door["offset"] + w / 2.0 + DOOR_GAP))
    for bay in RS._items(room, "bays"):
        geom = RS._bay_local(bay)
        if geom is not None and bay.get("edge") == edge:
            cuts.append((geom["a"] - t, geom["b"] + t))
    return sorted(_subtract(runs, cuts), key=lambda r: r[0] - r[1])


def _unique(room, stem):
    taken = {i.get("id") for key in ("bays", "chamfers", "doors", "windows") for i in RS._items(room, key)}
    for bay in RS._items(room, "bays"):
        taken |= {o.get("id") for key in ("doors", "windows") for o in RS._items(bay, key)}
    n, fid = 1, "%s_%s" % (room.get("id"), stem)
    while fid in taken:
        n += 1
        fid = "%s_%s%d" % (room.get("id"), stem, n)
    return fid


def _bay_size(drawn, run, t, half):
    """(clear width, clear depth, {"width", "depth"} on centrelines) of the widest bay
    of its kind whose mouth fits a stretch ``run`` long, or None."""
    widest, narrowest = CURVE_CLEAR if drawn == "curve" else WINDOW_CLEAR
    clear = widest
    while clear >= narrowest - EPS:
        depth = WINDOW_DEPTH if drawn != "curve" else round(clear * (0.5 if half else CURVE_DEPTH_RATIO), 2)
        kind = "semicircle" if drawn == "curve" else "polygon3"
        size = RS.bay_for_clear(kind, clear, depth, t, WINDOW_ANGLE if kind == "polygon3" else None)
        if size and size["width"] <= run + EPS:
            return clear, depth, size
        clear = round(clear - 0.1, 2)
    return None


def _bay_tries(room, rooms, t, drawn, half, sides, window):
    """[(room with one bay added, edge, clear width, clear depth)], the street side and
    the longest stretch first. ``window``: the bay gets a window on its front even
    when no window of the room moves into it."""
    out = []
    for edge in RS.walled_edges(room):
        for lo, hi in _free(room, rooms, edge, t)[:2]:
            fit = _bay_size(drawn, hi - lo, t, half)
            if fit is None:
                continue
            clear, depth, size = fit
            mid = _snap((lo + hi) / 2.0)
            width = size["width"]
            if mid - width / 2.0 < lo - EPS:
                mid = _snap(lo + width / 2.0 + STEP / 2.0)
            if mid + width / 2.0 > hi + EPS:
                mid = round(lo + width / 2.0, 4)
            out.append((0 if edge in sides else 1, -(hi - lo), edge, mid, clear, depth, size))
    out.sort(key=lambda r: (r[0], r[1]))
    built = []
    for _, _, edge, mid, clear, depth, size in out:
        cand = copy.deepcopy(room)
        kind = "semicircle" if drawn == "curve" else "polygon3"
        bay = {"id": _unique(cand, "bay"), "edge": edge, "kind": kind, "offset": mid,
               "width": round(size["width"], 3), "depth": round(size["depth"], 3)}
        if kind == "polygon3":
            bay["angle_deg"] = WINDOW_ANGLE
        a, b = mid - bay["width"] / 2.0, mid + bay["width"] / 2.0
        moved = [w for w in RS._items(cand, "windows") if w.get("edge") == edge and _num(w.get("offset"))
                 and min(b, w["offset"] + (w.get("width") or 0) / 2.0) - max(a, w["offset"] - (w.get("width") or 0) / 2.0) > -0.05]
        if moved:
            cand["windows"] = [w for w in cand["windows"] if w not in moved]
        geom = RS._bay_local(bay)
        if geom is None:
            continue
        facet = 0 if kind == "semicircle" else 1
        length = geom["facets"][facet]["length"]
        if window or moved or not RS._items(cand, "windows"):
            first = moved[0] if moved else {}
            wide = max([w.get("width") for w in moved if _num(w.get("width"))] or [1.2])
            width = round(max(0.6, min(wide, length - 0.3, 1.8)), 2)
            if width <= length - 0.1:
                bay["windows"] = [{"id": _unique(cand, "bay_window"), "facet": facet, "offset": round(length / 2.0, 3),
                                   "width": width,
                                   "height": first.get("height") if _num(first.get("height")) else BAY_WINDOW["height"],
                                   "sill": first.get("sill") if _num(first.get("sill")) else BAY_WINDOW["sill"]}]
        cand["bays"] = RS._items(cand, "bays") + [bay]
        built.append((cand, edge, clear, depth))
    return built


def _chamfer_tries(room, rooms, t):
    rect = _rect(room)
    x, z, w, d = rect
    clear = min(CHAMFER_CLEAR[0], 0.25 * min(w, d))
    if clear < CHAMFER_CLEAR[1] - EPS:
        return []
    size = round(RS.chamfer_for_clear(clear, t), 3)
    reach = size + t
    out = []
    have = {c.get("corner") for c in RS._items(room, "chamfers")}
    walled = set(RS.walled_edges(room))
    for corner in RS.CORNERS:
        if corner in have:
            continue
        sides = (corner[0], corner[1])          # NW -> N and W
        if not all(s in walled for s in sides):
            continue
        ok = True
        for side in sides:
            start = x if side in ("N", "S") else z
            length = w if side in ("N", "S") else d
            at_start = corner in (RS._START[side],)
            want = (0.0, reach) if at_start else (length - reach, length)
            runs = [(a - start, b - start) for a, b in _exterior_runs(room, rooms, side)]
            if not any(a <= want[0] + EPS and b >= want[1] - EPS for a, b in runs):
                ok = False
            for key in ("doors", "windows"):
                for op in RS._items(room, key):
                    if op.get("edge") != side or not _num(op.get("offset")):
                        continue
                    ow = op.get("width") if _num(op.get("width")) else 0.9
                    if op["offset"] + ow / 2.0 > want[0] - 0.05 and op["offset"] - ow / 2.0 < want[1] + 0.05:
                        ok = False
            for bay in RS._items(room, "bays"):
                geom = RS._bay_local(bay)
                if geom is not None and bay.get("edge") == side and geom["b"] > want[0] - t and geom["a"] < want[1] + t:
                    ok = False
        if not ok:
            continue
        cand = copy.deepcopy(room)
        cand["chamfers"] = RS._items(cand, "chamfers") + [
            {"id": _unique(cand, "chamfer"), "corner": corner, "size": size, "residual": "outside"}]
        out.append((cand, corner, clear))
    return out


# Site surfaces a wall may stand on: planting. A parking stall, a path, a pool or a
# deck is never built over (live 2026-12-12: a curved bay took 0.9 m of a stall).
_SOFT = frozenset({"green", "garden", "grass", "lawn", "plant", "planting", "planted", "trees", "landscape"})


def _overlap(a, b):
    """Area shared by two boxes [x0, z0, x1, z1]."""
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def _hard_surfaces(site):
    """[x0, z0, x1, z1] of the site's paved, parking and water surfaces."""
    out = []
    for key in ("features", "garden", "pools", "pool", "paths", "parking", "decks"):
        items = site.get(key)
        for item in items if isinstance(items, list) else [items] if isinstance(items, dict) else []:
            rect = item.get("rect") if isinstance(item, dict) else None
            kind = str(item.get("kind") or "").strip().lower() if isinstance(item, dict) else ""
            if kind in _SOFT or not (isinstance(rect, list) and len(rect) == 4 and all(_num(v) for v in rect)):
                continue
            out.append([rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3]])
    return out


def _on_ground(model, templates):
    """True when one of ``templates`` is drawn on the storey that stands on the site (the
    lowest storey at or above ground); an upper storey's bay may overhang a path."""
    levels = [l for l in model.get("levels") or [] if isinstance(l, dict) and _num(l.get("index"))]
    above = [l for l in levels if l["index"] >= 0]
    if not above:
        return True
    low = min(l["index"] for l in above)
    return any(l.get("template") in templates for l in above if l["index"] == low)


def _site_ok(model, room, was=None, ground=True):
    """The shaped ``room`` stays on the plot and, on the ``ground`` storey, off every
    parking stall, path, pool and deck its rectangle (``was``, the room before) did not
    already touch."""
    site = model.get("site") if isinstance(model.get("site"), dict) else {}
    box = RS.bounds(room)
    if box is None:
        return False
    sw, sd = site.get("w"), site.get("d")
    if _num(sw) and _num(sd):
        if box[0] < -EPS or box[1] < -EPS or box[2] > sw + EPS or box[3] > sd + EPS:     # [x0, z0, x1, z1]
            return False
    if not ground:
        return True
    before = RS.bounds(was) if isinstance(was, dict) else None
    return not any(_overlap(box, hard) > EPS and (before is None or _overlap(before, hard) <= EPS)
                   for hard in _hard_surfaces(site))


def _clear_of_rooms(room, rooms):
    return all(other is room or other.get("id") == room.get("id") or not _rect(other)
               or RS.bay_overlap(room, other, RS.OPENING_TOL_M) <= 0 for other in rooms)


def _templates_with(model, template, room_id):
    """The templates drawn from one layout that hold the same room (a stair variant)."""
    from acs_plan_voids import _groups
    members = _groups(model).get(template, [template])
    rect = None
    for r in _floor_rooms(model, template):
        if r.get("id") == room_id:
            rect = _rect(r)
    out = []
    for t in members:
        for r in _floor_rooms(model, t):
            if r.get("id") == room_id and _rect(r) == rect:
                out.append(t)
    return out or [template]


def _put(model, templates, room_id, new_room):
    out = copy.deepcopy(model)
    for t in templates:
        rooms = _floor_rooms(out, t)
        for r in rooms:
            if r.get("id") == room_id:
                r.clear()
                r.update(copy.deepcopy(new_room))
    return out


def _storey(model, template):
    from acs_storey_names import floors_text
    idx = sorted(lv["index"] for lv in model.get("levels") or [] if isinstance(lv, dict)
                 and lv.get("template") == template and type(lv.get("index")) is int and lv.get("kind") != "roof")
    try:
        return floors_text(idx) or ""
    except Exception:
        return ""


def _note(row, model, template, room, drawn, where, clear, depth=None):
    words = str(row.get("label") or "").strip()
    storey = _storey(model, template)
    place = "«%s»%s" % (_name(room), (" في " + storey) if storey else "")
    if drawn == "chamfer" and depth is None:
        what = "شُطفت زاويته %s بضلع صافٍ %s م" % (RS.CORNER_AR.get(where, ""), _fmt(clear))
    elif drawn == "chamfer":
        what = "بُني على جداره %s بروز بجدارين مائلين عرضه الصافي %s م وعمقه %s م" % (
            RS.EDGE_AR.get(where, ""), _fmt(clear), _fmt(depth))
    elif drawn == "window":
        what = "بُني على جداره %s شباك بارز ثلاثي الأضلاع عرضه الصافي %s م وعمقه %s م" % (
            RS.EDGE_AR.get(where, ""), _fmt(clear), _fmt(depth))
    else:
        what = "بُني على جداره %s بروز نصف دائري عرضه الصافي %s م وعمقه %s م" % (
            RS.EDGE_AR.get(where, ""), _fmt(clear), _fmt(depth))
    return ("رُسم ما طلبتَه «%s» في %s: %s. المقاس افترضه ACS لأنك لم تذكره، ويمكنك تعديله بالكتابة."
            % (words, place, what))


def _hosts(model, row, brief, sides):
    import acs_brief_check as BC
    family, _ = BC.shape_room(row, brief)
    hosts = [(t, r) for t, r in BC.shape_hosts(model, row, brief) if _host(r)]
    lowest = {}
    for lv in model.get("levels") or []:
        if isinstance(lv, dict) and type(lv.get("index")) is int:
            lowest[lv.get("template")] = min(lowest.get(lv.get("template"), 99), lv["index"])

    def street(room):
        return 0 if any(s in RS.walled_edges(room) for s in sides) else 1
    if family is None:
        # The building's face: its main rooms on the lowest storey, the street side first.
        main = [(t, r) for t, r in hosts if lowest.get(t, 99) == min(lowest.values() or [0])
                and _role(r) in ("majlis", "living", "family", "family_living", "living_room", "dining", "reception",
                                 "guest_room", "office", "lobby", "hall", "entrance")]
        hosts = main or hosts
    return sorted(hosts, key=lambda tr: (lowest.get(tr[0], 99), street(tr[1]), -_rect(tr[1])[2] * _rect(tr[1])[3]))


def apply_shapes(model, rows, text="", *, brief=None, requirements=None, locked=(), disclose=True):
    """(model, notes): ``model`` with the shapes of the drawn ``rows`` (acs_brief_check
    rows whose "drawn" says what ACS draws; ``text`` is the text their source_span
    points into) drawn where they fit, and one owner note per shape drawn. ``brief``
    and ``requirements`` are what the review holds the plan to (default ``text`` and
    ``rows``). A room in ``locked`` ((template, room id), the owner's locked rooms)
    is never changed. The model given is never changed; with nothing drawn it is
    returned as it is, with no notes. ``disclose`` writes the notes in meta.assumptions."""
    import acs_brief_check as BC
    if not isinstance(model, dict) or not isinstance(model.get("floors"), dict):
        return model, []
    todo = [r for r in rows or [] if BC.shape_drawn_of(r)][:MAX_DRAWN]
    if not todo:
        return model, []
    brief = text if brief is None else brief
    requirements = list(rows or []) if requirements is None else requirements
    base = _notes(model, brief, requirements)
    if base is None:
        return model, []
    sides = _street_sides(model)
    need = BC.stated_setbacks(model, brief, requirements)
    locked = {tuple(ref) for ref in locked or () if isinstance(ref, (list, tuple)) and len(ref) == 2}
    current, notes = model, []
    for row in todo:
        if BC.shape_placed(current, row, text):
            continue
        drawn = row["drawn"]
        half = bool(re.search(r"نصف|semi", BC.plain(str(row.get("label") or ""))))
        tries = 0
        for template, room in _hosts(current, row, text, sides):
            if tries >= MAX_TRIES:
                break
            members = _templates_with(current, template, room.get("id"))
            if any((t_, room.get("id")) in locked for t_ in members):
                continue
            rooms = _floor_rooms(current, template)
            t = RS.wall_t_of(current, room)
            ground = _on_ground(current, members)
            if drawn == "chamfer":
                # A cut corner where two outside walls meet, else a bay with two angled walls.
                options = [(c, where, clear, None) for c, where, clear in _chamfer_tries(room, rooms, t)]
                options += _bay_tries(room, rooms, t, "window", False, sides, window=False)
            else:
                options = _bay_tries(room, rooms, t, drawn, half, sides, window=drawn == "window")
            done = False
            for cand_room, where, clear, depth in options:
                if tries >= MAX_TRIES:
                    break
                if RS.check_room(cand_room, t) or not _site_ok(current, cand_room, room, ground) \
                        or not _clear_of_rooms(cand_room, rooms):
                    continue
                candidate = _put(current, members, room.get("id"), cand_room)
                if not _keeps_setbacks(current, candidate, need):
                    continue
                tries += 1
                after = _notes(candidate, brief, requirements)
                if _no_worse(base, after):
                    current, base = candidate, after
                    notes.append(_note(row, current, template, cand_room, drawn, where, clear, depth))
                    done = True
                    break
            if done:
                break
    if not notes:
        return model, []
    if disclose:
        meta = current.setdefault("meta", {})
        if isinstance(meta, dict) and isinstance(meta.setdefault("assumptions", []), list):
            meta["assumptions"].extend(notes)
    return current, notes
