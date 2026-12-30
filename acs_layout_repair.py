"""Small, reversible furniture adjustments for newly generated ACS models.

The drawing kit determines the real hinges, shared walls, centre anchors and
rotated footprints. Work on a separate copy: Design also normalises storeys.
Only x/z of loose, identified items and, for a free single bed, its
unspecified orientation may change. Report unresolved intersections
(including fixed services) for redesign, without inferring a change to a door.
Distances here are drafting heuristics in metres, not accessibility checks.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from itertools import combinations
import math
import re

import acs_designer_draw as draw
from acs_object_library import OBJ_MAT, obj_kind
from acs_room_shape import has_shape

_LAYERS = ("objects", "furniture", "racks", "stations", "lanes")
_LOOSE = {
    "bed": r"سرير|أسر[ةه]|اسر[ةه]|\bbeds?\b|crib",
    "bed_single": r"سرير|أسر[ةه]|اسر[ةه]|\bbeds?\b|crib",
    "wardrobe": r"خزان(ة|ه|ات)|خزائن|دولاب|دواليب|wardrobe|closet",
    "chair": r"كرسي|كراسي|مقاعد|chair|seating",
    "armchair": r"كرسي|كراسي|مقاعد|chair|seating",
    "sofa": r"كنب|أريك|اريك|جلس[ةه]|sofa|couch",
    "bench": r"مقعد|مقاعد|دك[ةه]|bench",
}
_PLACEMENT = re.compile(
    r"شمال|جنوب|شرق|غرب|يمين|يسار|بجانب|بجوار|ملاصق|مقابل|محاذ|جدار|حائط|تحت|عند|خلف|أمام|امام"
    r"|زاوي|ركن|وسط|منتصف|قرب|يبعد|ثابت|ثبت|مكان|موضع|موقع|لا تحر|لا تغي|لا تنقل|احتفظ|أبق|ابق|كما ه|دون تغيير"
    r"|على بعد|بمساف|إحداث|احداث|ممنوع|لا تعد|صفوف|صفين|على رأس|على راس|[xz]\s*=|coordinates|rows|head of"
    r"|لا تدو|لا تلف|اتجاه|أفقي|افقي|عمودي|بالطول|بالعرض|موازي|متواز|رأس السرير|راس السرير"
    r"|\b(rotate|turn|aligned|parallel|orientation|horizontal|vertical|headboard)\b"
    r"|\b(north|south|east|west|right|left|by|behind|against|beside|near|next to|under|between|at|along|"
    r"facing|opposite|corner|wall|center|centre|position|fixed|keep|lock|preserve|move|built.in)\b",
    re.I,
)
_LOCKS = ("locked", "fixed", "is_locked", "pinned", "approved", "preserved", "existing",
          "locked_items", "locked_rooms", "position_locked", "locked_position", "constraints",
          "locks", "semantic_lock_manifest", "lock_position", "preserve", "is_fixed", "fixed_placement",
          "built_in", "mounted", "attached_to", "group_id", "imported", "approved_at",
          "user_placed", "user_defined", "anchors", "anchor", "fixed_position")
_GAP = 0.035
# What a person walks through: 30 cm to each side of his line (_blocks_line).
WALK_M = 0.60
# Select the nearest feasible translation, breaking ties deterministically.
_STEPS = sorted(((i / 40, j / 40) for i in range(-40, 41) for j in range(-40, 41)
                 if 0 < i*i + j*j <= 1600 and (not i or not j or i % 4 == j % 4 == 0)),
                key=lambda d: (math.hypot(*d), abs(d[1]), d))


def _protected(record):
    return any(record.get(key) for key in _LOCKS) or record.get("movable") is False or (
        record.get("status") in ("approved", "locked", "imported", "existing"))


def _kind(item):
    """Objects specify kind, furniture can instead have type. Never infer it from a label."""
    value = item.get("kind") or item.get("type")
    return value.strip().lower() if isinstance(value, str) else None


def _movable(item, brief):
    kind = _kind(item)
    if kind not in _LOOSE or not item.get("id") or _protected(item) or "rect" in item:
        return False
    if item.get("count", 1) != 1 or item.get("y", 0) != 0:
        return False
    # A requested quantity or size alone is not an instruction about position.
    words = _LOOSE[kind] + r"|أثاث|اثاث|furniture"
    brief = re.sub(r"[ـً-ٰٟ]", "", brief)
    return not any(re.search(words, phrase, re.I) and _PLACEMENT.search(phrase)
                   for phrase in re.split(r"[\n.؛;!?؟]", brief))


def _footprints(floor, room):
    """Return footprints indexed back to their raw entries, and completeness."""
    boxes, complete = [], True
    for key in _LAYERS:
        items = room.get(key, [])
        if not isinstance(items, list):
            complete = False
            continue
        indexes = {id(item): i for i, item in enumerate(items)}
        seen = set()
        for item, box in draw.item_boxes(floor, room, key):
            index = indexes[id(item)]
            seen.add(index)
            boxes.append(((key, index), item, box))
        if len(seen) != len(items) or any(item.get("count", 1) != 1 for item in items if isinstance(item, dict)):
            complete = False
    return boxes, complete


def _stays(key, item):
    """Whether a piece stays where it is drawn: one the owner locked, a sanitary piece on its
    pipes, the building's own concrete, a bolted rack or a work station."""
    return key in ("racks", "stations") or _protected(item) or OBJ_MAT.get(obj_kind(item)) in ("sanitary", "concrete_m")


def _door_state(door, boxes, t):
    """What the pieces of a room do to one door as drawn: {"way": metres it still opens, "blocks":
    no person passes, or a piece that stays stops it, "turn": hung on its other jamb it opens}."""
    def hung(opening):
        met = [(key, item, box) for (key, _), item, box in boxes if key != "lanes"
               and draw.in_leaf_path(item, opening) and draw.crosses_swing(box, opening, t)]
        way = draw.door_way([box for *_, box in met], opening, t)
        return way, way >= WALK_M - 1e-9 and not any(_stays(key, item) for key, item, _ in met)

    way, passes = hung(door)
    other = None if passes else draw.other_jamb(door)
    turn = other is not None and hung(other)[1]
    return dict(way=math.floor(way * 100 + 1e-6) / 100, blocks=not passes and not turn, turn=turn)


def _scan(building):
    design = draw.Design(deepcopy(building))
    for level in design.levels:
        floor = design.floor(level)
        leaves = [o for o in floor.openings if draw.door_leaves(o)]
        for room in floor.rooms:
            boxes, complete = _footprints(floor, room)
            hits, states = [], {}
            for (key, index), item, box in boxes:
                if key == "lanes":
                    continue
                for n, door in enumerate(leaves):
                    if draw.in_leaf_path(item, door) and draw.crosses_swing(box, door, design.t):
                        if n not in states:
                            beside = draw.SG.rooms_beside(floor.rooms, door["axis"], door["fixed"], door["a"], door["b"])
                            states[n] = dict(_door_state(door, boxes, design.t), way_to=next(
                                (r.get("id") for r in beside.values() if r is not room), None))
                        hits.append(dict(template=level["template"], level=level["index"], room=room.get("id"),
                                         collection=key, index=index, item=item.get("id"), kind=_kind(item),
                                         door_room=door["room"].get("id"), door=door["item"].get("id"),
                                         stays=_stays(key, item), **states[n]))
            if hits:
                yield level["template"], floor, room, boxes, complete, hits


def analyze_layout(building):
    """One record for each footprint/hinged doorway intersection as drawn, with what it does to
    the door (_door_state): ``blocks`` when no person passes or a piece that stays stops it."""
    return [hit for *_, hits in _scan(building) for hit in hits]


def _overlap(a, b, gap=0):
    x, z, w, d = a
    u, v, p, q = b
    return x + w + gap > u and u + p + gap > x and z + d + gap > v and v + q + gap > z


def _approach(opening, t, item):
    # Also keep the opposite side of every door, sliding panel and passage free.
    if opening["kind"] == "window":
        if draw._f(item.get("h"), math.inf) <= (opening.get("sill") or 0):
            return None
        depth = .20
    else:
        depth = .65
    half = depth + t / 2
    a, b, fixed = opening["a"], opening["b"], opening["fixed"]
    if opening["axis"] == "x":
        return a, fixed - half, b - a, 2 * half
    return fixed - half, a, 2 * half, b - a


def _blocks_line(box, line):
    """Clip a centre line against the footprint plus a 30 cm walking margin."""
    lo, hi = 0., 1.
    for i, (a, b) in enumerate(zip(*line)):
        left, right = box[i] - WALK_M / 2, box[i] + box[i + 2] + WALK_M / 2
        if abs(b - a) < 1e-9:
            if not left <= a <= right:
                return False
        else:
            start, end = sorted(((left - a) / (b - a), (right - a) / (b - a)))
            lo, hi = max(lo, start), min(hi, end)
            if hi < lo:
                return False
    return True


def _clear_routes(room, openings, obstacles):
    """Keep formerly clear straight walks between this room's entry points."""
    x, z, w, d = room["rect"]
    points = []
    for o in openings:
        if o["kind"] == "window":
            continue
        a, b = (o["c"], o["fixed"]) if o["axis"] == "x" else (o["fixed"], o["c"])
        if x - draw.TOL <= a <= x + w + draw.TOL and z - draw.TOL <= b <= z + d + draw.TOL:
            points.append((a, b))
    return [line for line in combinations(points, 2) if not any(_blocks_line(b, line) for b in obstacles)]


def _fits(box, item, room, floor, obstacles, openings, routes):
    x, z, w, d = box
    rx, rz, rw, rd = room["rect"]
    if min(x - rx, z - rz, rx + rw - x - w, rz + rd - z - d) < floor.d.t / 2 + .01:
        return False
    if any(_overlap(box, other, _GAP) for other in obstacles):
        return False
    if any(_blocks_line(box, line) for line in routes):
        return False
    padded = (x - _GAP, z - _GAP, w + 2*_GAP, d + 2*_GAP)
    for o in openings:
        zone = _approach(o, floor.d.t, item)
        if zone and (_overlap(padded, zone) or draw.crosses_swing(padded, o, floor.d.t)):
            return False
    return True


def _seat_rows(boxes, room, floor, openings, routes, brief):
    """Try two balanced rows for one rectangular table and matching loose chairs."""
    tables = [box for _, item, box in boxes if _kind(item) in ("dining", "dining_table")]
    chairs = [(k, b) for k, i, b in boxes if _kind(i) == "chair"]
    if len(tables) != 1 or not 4 <= len(chairs) <= 20 or len(chairs) % 2:
        return {}
    if any(_kind(i) == "chair" and (not _movable(i, brief) or i.get("rot") or
           k[0] not in ("objects", "furniture") or b[2:] != chairs[0][1][2:]) for k, i, b in boxes):
        return {}
    _, _, tw, td = tables[0]
    size, depth = chairs[0][1][2:]
    if size != depth or tw == td:
        return {}
    # Work in the table's local short/long axes, then transform back.
    short, long = (0, 1) if tw < td else (1, 0)
    start, origin, length = tables[0][short], tables[0][long], max(tw, td)
    n = len(chairs) // 2
    if length / n < size + .075:
        return {}
    by_side = sorted(chairs, key=lambda c: (c[1][short], c[1][long]))
    obstacles = [box for _, i, box in boxes if _kind(i) != "chair"]
    if any(not _overlap(box, tables[0], .45) or any(_overlap(box, b) for b in obstacles)
           for _, box in chairs):
        return {}  # Do not gather other chairs or detach an overlapping fixture.
    proposal = {}
    for side, group in enumerate((by_side[:n], by_side[n:])):
        a = start - size - .15 if not side else start + min(tw, td) + .15
        for j, (key, old) in enumerate(sorted(group, key=lambda c: c[1][long])):
            b = origin + (j + .5) * length / n - size / 2
            box = (a, b, size, size) if short == 0 else (b, a, size, size)
            if math.dist(old[:2], box[:2]) > 1.5 or not _fits(
                    box, room[key[0]][key[1]], room, floor, obstacles, openings, routes):
                return {}
            obstacles.append(box)
            proposal[key] = box
    return proposal


def _translations(kind, box, room, thickness):
    if kind != "wardrobe":
        yield from _STEPS
        return
    # A wardrobe can slide along its back wall or close a small rear gap.
    x, z, w, d = box
    rx, rz, rw, rd = room["rect"]
    margin = thickness / 2 + .012
    gaps = (z - rz, rz + rd - z - d) if w >= d else (x - rx, rx + rw - x - w)
    if min(gaps) > margin + .15:
        return
    if min(gaps) > margin:
        delta = margin - gaps[0] if gaps[0] <= gaps[1] else gaps[1] - margin
        yield (0., delta) if w >= d else (delta, 0.)
    for dx, dz in _STEPS:
        if (dz if w >= d else dx) == 0:
            yield dx, dz


def _separation(a, b):
    return math.hypot(*(max(0., a[i] - b[i] - b[i+2], b[i] - a[i] - a[i+2]) for i in (0, 1)))


def _bed_alternative(key, item, boxes, positions, room, floor, others, openings, routes, straight):
    """A short translation can trap a second sleeper behind the first bed.

    Only try a quarter turn for an isolated loose single next to one other
    bed. Leave rows, explicit orientations and nearby furniture groups alone.
    Prefer translating without turning. Check the rotated footprint at the
    new centre against exactly the same constraints as the straight move.
    """
    if (_kind(item) != "bed_single" or len(boxes) > 24 or any(field in item for field in
            ("rot", "angle", "rotation", "orientation", "rotation_locked", "locked_rotation",
             "orientation_locked", "locked_orientation", "direction", "facing", "headboard"))):
        return None
    old = positions[key]
    beds = [positions[k] for k, i, _ in boxes if k != key and _kind(i) in ("bed", "bed_single")]
    if len(beds) != 1 or any(_separation(old, b) < .18 for b in others):
        return None
    # Two 30 cm half-widths, capped at the clearance the draft actually had.
    target = min(.60, _separation(old, beds[0]))
    if straight and _separation(straight, beds[0]) >= target - 1e-6:
        return None
    x, z, w, d = old
    if abs(w - d) < .01:
        return None
    for turn in (False, True):
        if not turn and straight is None:
            continue
        a, b = (d, w) if turn else (w, d)
        for dx, dz in ((0., 0.), *_STEPS):
            box = (x + dx + (w-a)/2, z + dz + (d-b)/2, a, b)
            if _separation(box, beds[0]) + 1e-6 < max(.45, target):
                continue
            if _fits(box, item, room, floor, others, openings, routes):
                return box, turn
    return None


def _bed_row(key, item, boxes, positions, room, floor, openings, routes, brief, changed):
    """Keep the space between aligned beds when the end bed must move.

    Translate the whole free row by the same short distance only where that
    preserves the clearances better than moving just one bed. No rotation.
    """
    if _kind(item) != "bed_single" or len(boxes) > 24:
        return {}
    old, new = positions[key], changed[key]
    axis = 0 if old[2] < old[3] else 1
    cross = 1 - axis
    delta = new[axis] - old[axis]
    if not 0 < abs(delta) <= .5 or new[cross] != old[cross]:
        return {}
    row = {k: obj for k, obj, _ in boxes if _kind(obj) == "bed_single"
           and positions[k][2:] == old[2:] and abs(positions[k][cross] - old[cross]) <= .01}
    if not 3 <= len(row) <= 8 or any(
            k[0] not in ("objects", "furniture") or (k != key and k in changed)
            or not _movable(obj, brief) for k, obj in row.items()):
        return {}
    order = sorted(row, key=lambda k: positions[k][axis])
    if key not in (order[0], order[-1]):
        return {}
    gaps = [_separation(positions[a], positions[b]) for a, b in zip(order, order[1:])]
    if min(gaps) < .18 or max(gaps) > 1.2 or max(gaps) - min(gaps) > .05:
        return {}
    if min(_separation(new, positions[k]) for k in row if k != key) >= min(gaps) - 1e-6:
        return {}
    obstacles = [b for k, b in positions.items() if k not in row]
    result = {}
    for k, obj in row.items():
        if any(_separation(positions[k], b) < .18 for b in obstacles):
            return {}  # Do not break up furniture groups.
        box = list(positions[k])
        box[axis] += delta
        if not _fits(box, obj, room, floor, obstacles, openings, routes):
            return {}
        result[k] = tuple(box)
    return result


def _propose(boxes, room, floor, hits, brief, turns):
    positions = {key: box for key, _, box in boxes}
    changed = {}
    openings = [o for o in floor.openings if _overlap(room["rect"], _approach(o, floor.d.t, {}), .05)]
    if len(openings) > 24:
        return {}
    routes = _clear_routes(room, openings, positions.values())
    for hit in hits:
        key = hit["collection"], hit["index"]
        item = room[key[0]][key[1]]
        if key in changed or key[0] not in ("objects", "furniture") or not _movable(item, brief):
            continue
        others = [b for k, b in positions.items() if k != key]
        x, z, w, d = positions[key]
        if any(_overlap(positions[key], b) for b in others):
            continue  # Do not detach composite furniture.
        if _kind(item) == "chair" and any(_kind(i) in ("dining", "dining_table") for _, i, _ in boxes):
            current = [(k, i, positions[k]) for k, i, _ in boxes]
            seats = _seat_rows(current, room, floor, openings, routes, brief)
            changed.update(seats)
            positions.update(seats)
            continue
        # Keep a task chair close to its desk or side table.
        paired = [positions[k] for k, i, _ in boxes if _kind(item) in ("chair", "armchair")
                  and _kind(i) in ("desk", "table") and _overlap(positions[key], positions[k], .45)]
        for dx, dz in _translations(_kind(item), positions[key], room, floor.d.t):
            box = (x + dx, z + dz, w, d)
            if all(_overlap(box, b, .45) for b in paired) and _fits(box, item, room, floor, others, openings, routes):
                changed[key] = box
                break
        alternative = _bed_alternative(key, item, boxes, positions, room, floor, others, openings,
                                       routes, changed.get(key))
        if alternative:
            changed[key], turn = alternative
            if turn:
                turns.add(key)
        if key in changed:
            shifted = _bed_row(key, item, boxes, positions, room, floor, openings, routes, brief, changed)
            changed.update(shifted)
            positions.update(shifted or {key: changed[key]})
    return changed


def repair_generated_layout(building, brief="", *, is_new=False, locked=()):
    """Opt-in for fresh normalized drafts only. Return an independent model and audit."""
    output = deepcopy(building)
    moves, skipped = [], []
    scans = list(_scan(building))
    before = [hit for *_, hits in scans for hit in hits]
    meta = building.get("meta") or {}
    levels = [level for level in building.get("levels") or [] if isinstance(level, dict)]
    repeats = Counter(level.get("template") or level.get("id") for level in levels)
    protected = {tuple(pair) for pair in locked or () if isinstance(pair, (tuple, list)) and len(pair) == 2}
    frozen = {level.get("template") or level.get("id") for level in levels if _protected(level)}
    if is_new is not True or _protected(building) or _protected(meta):
        skipped.append("not_new_or_locked")
    elif meta.get("acs_item_anchor") != "centre":
        skipped.append("unknown_anchor")
    else:
        for template, floor, room, boxes, complete, hits in scans:
            target = output["floors"][template]
            rid = room.get("id")
            source = [r for r in target["rooms"] if isinstance(r, dict) and r.get("id") == rid]
            if (not rid or len(source) != 1 or _protected(room) or _protected(target) or (template, rid) in protected
                    or repeats[template] > 1 or template in frozen):
                skipped.append("protected_or_shared")
                continue
            if (not complete or floor.skipped or has_shape(room) or id(room) in floor.open_air
                    or floor.d.industrial or room.get("docks") or len(boxes) > 100
                    or any(_overlap(room["rect"], other["rect"], -draw.TOL) for other in floor.rooms if other is not room)
                    or any(isinstance(p, dict) and p.get("type") == "column" for p in room.get("points") or [])):
                skipped.append("unsupported_geometry")
                continue
            turns = set()
            proposal = _propose(boxes, room, floor, hits, brief or "", turns)
            for (key, index), (x, z, w, d) in proposal.items():
                item = source[0][key][index]
                old = [item["x"], item["z"]]
                new = [round(x + w/2 - room["rect"][0], 6), round(z + d/2 - room["rect"][1], 6)]
                turned = (key, index) in turns
                if old != new or turned:
                    moves.append(dict(template=template, level=floor.index, room=rid, collection=key, index=index,
                                      item=item["id"], kind=_kind(item), before=old, after=new))
                    if turned:
                        item["rot"] = 90
                        moves[-1].update(rotation_before=0, rotation_after=90)
                    item["x"], item["z"] = new
    remaining = analyze_layout(output) if moves else before
    if moves and (len(remaining) >= len(before) or any(hit not in before for hit in remaining)):
        output, moves, remaining = deepcopy(building), [], before
        skipped.append("no_improvement")
    return dict(building=output, before=len(before), after=len(remaining), moves=moves,
                remaining=remaining, skipped=sorted(set(skipped)))
