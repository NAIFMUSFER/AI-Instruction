"""Three rules every drawing and model of a building reads from here, so that no
two of its files disagree (whole-product audit, 25 Dec 2026):

* how each door opens: ``door_swings`` decides, once for a storey, the side its
  leaf opens to, its hinge, one leaf or two, and why;
* how high things stand: ``slab_thickness``, ``deck_rise`` (a roof over a room),
  ``wall_heights`` (up to the slab over them, never short of it) and
  ``parapet_height``;
* where a floor or roof plate lies and is open: ``plate`` (with ``plated``,
  ``court_floors``, ``court_pools`` and ``standing_through``), ``lift_shafts`` and ``open_to_sky``.

The readers are the designer's drawing kit (acs_designer_draw: PDF, DXF, model,
sections, facades), the approved sheets (acs_plan_drafting), the approved 3D
(acs_compiler), the IFC (acs_plan_ifc_elements) and the roof (acs_roof, with its
twin public/app/core/roof.mjs). The page's draft 3D reads the twin of the heights
and the plates, public/app/core/storey-geometry.mjs. The kit runs in the designer's
sandbox beside this file, so it imports only modules that are mounted there
(acs_agent_designer.CHECK_FILES) and the standard library.

Metres; x east, z south; edges N (low z), S, W (low x), E.
"""
from __future__ import annotations

import math
import re

from acs_drafting_standards import DOUBLE_LEAF_MIN_WIDTH_M
import acs_site_features as SITE
from acs_geometry_contract import (CAR_DOOR, EDGES, OPEN_PASSAGE_MIN_WIDTH_M, below_ground, core_room, court, level_elevation, lift_room,
                                   open_air, open_passage, role_words, room_floor_offset, stair_room, wall_edges)
from acs_storey_names import street_index

INTO = {"N": 1, "W": 1, "S": -1, "E": -1}   # from a wall line into the room whose edge it is, along +z or +x
TOL = 0.0025  # the local author rounds coincident offsets to a millimetre


def _num(value) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except (OverflowError, ValueError):
        return False


def _q(value: float) -> float:
    out = round(float(value), 6)
    return 0.0 if out == 0 else out


def _role(room) -> str:
    return str((room or {}).get("role") or "").strip().lower()


def _rect(room):
    rect = room.get("rect") if isinstance(room, dict) else None
    ok = isinstance(rect, (list, tuple)) and len(rect) == 4 and all(_num(v) for v in rect) and rect[2] > 0 and rect[3] > 0
    return tuple(float(v) for v in rect) if ok else None


# ---------------------------------------------------------------------------
# How a door opens
# ---------------------------------------------------------------------------
# In order: the side the plan states (``swing_into``); an emergency exit to the
# outside opens outward, the way people leave (good practice; architect's audit
# 2026-12-23: 16 of 16 were drawn opening inward); any other door opens into the
# room it serves, never into a corridor, a stair or a space open to the air. The
# hinge is the jamb nearer the room's corner, so the open leaf stands against the
# wall. A door 1.40 m wide or more has two leaves.
CIRCULATION_ROLES = frozenset({
    "corridor", "hall", "hallway", "lobby", "entrance", "entry", "foyer", "porch", "circulation", "passage",
    "landing", "vestibule",
})
PRIVATE_ROLES = frozenset({
    "bedroom", "bathroom", "wc", "toilet", "closet", "wardrobe", "dressing", "laundry",
    "storage", "store", "pantry", "maid", "driver", "ensuite",
})
EXIT_NAME = re.compile(r"طوارئ|طوارىء|emergency|fire\s*exit|escape", re.I)
EXIT_KINDS = frozenset({"exit", "emergency_exit", "fire_exit"})
# The kinds of door drawn without a hinged leaf (architect's audit 2026-12-23: a
# factory's 5.0 m roller door was drawn as two 2.5 m hinged leaves). What the record's
# kind or type says is read in full; its name only for words of the leaf itself, since
# «باب الكراج» may be the hinged door that leads to the garage.
ROLLER_KIND = re.compile(CAR_DOOR + r"|sectional|dock|high_speed|شتر|رول")
ROLLER_NAME = re.compile(r"roller|rolling|shutter|sectional|overhead|(?<!\w)(?:ال)?(?:رول|شتر)")
SLIDING_WORDS = re.compile(r"slid|pocket|(?<!\w)(?:ال)?(?:منزلق|سحاب|جرار)")
STATED_INWARD = ("in", "inside", "inward")
# On both records of a door whose two rooms have their walls a few centimetres apart, in the
# drawing copy alone (acs_residential_access.one_doorway): the other record. One of the two keeps
# the leaf, and the one that says ``leaf`` False is the cut in the wall behind it.
SAME_DOOR = "acs_same_door"
SWEEP_TOL_M = 0.02            # two door sweeps that meet by less only touch


def is_emergency_exit(door) -> bool:
    """A door named as an emergency exit, or of an exit kind."""
    if not isinstance(door, dict):
        return False
    name = door.get("name")
    return (isinstance(name, str) and bool(EXIT_NAME.search(name))) \
        or str(door.get("kind") or "").strip().lower() in EXIT_KINDS


def leaf_style(door, width=None, industrial=False, rooms=()) -> str:
    """"roller", "sliding", "single" or "double": the leaf a door record states; where it
    states none, a lift's door slides and an industrial door too wide to swing rolls up. (Asked
    in this order: a cold store's sliding door of 3.5 m was drawn as a roller, 25 Dec 2026.)"""
    kind = " ".join(door[k] for k in ("kind", "type") if isinstance(door.get(k), str)).lower()
    name = " ".join(door[k] for k in ("name", "label") if isinstance(door.get(k), str)).lower()
    said, leaves = kind + " " + name, door.get("leaves")
    width = (_width(door) or 0.0) if width is None else float(width)
    two = bool(door.get("pair") or (_num(leaves) and leaves >= 2) or "double" in said)
    if ROLLER_KIND.search(kind) or ROLLER_NAME.search(name):
        return "roller"
    if SLIDING_WORDS.search(said) or ("hinge" not in said and any(lift_room(r) for r in rooms)):
        return "sliding"
    swings = two or "hinge" in said or is_emergency_exit(door)
    if industrial and width > OPEN_PASSAGE_MIN_WIDTH_M + 1e-9 and door.get("material") != "glass" and not swings:
        return "roller"
    return "double" if two or width >= DOUBLE_LEAF_MIN_WIDTH_M - 1e-9 else "single"


def rooms_beside(rooms: list, axis: str, fixed: float, a: float, b: float) -> dict:
    """{+1: room, -1: room}: the rooms on the + side (larger z or x) and the - side of a
    wall line around [a, b]."""
    sides = {}
    mid = (a + b) / 2
    for room in rooms:
        rect = _rect(room)
        if rect is None:
            continue
        x, z, w, d = rect
        lo_fixed, hi_fixed, s0, s1 = (z, z + d, x, x + w) if axis == "x" else (x, x + w, z, z + d)
        if not s0 - TOL <= mid <= s1 + TOL:
            continue
        if abs(lo_fixed - fixed) <= TOL and 1 not in sides:
            sides[1] = room
        elif abs(hi_fixed - fixed) <= TOL and -1 not in sides:
            sides[-1] = room
    return sides


def _sides(rooms: list, axis: str, fixed: float, a: float, b: float, doors: list) -> dict:
    """rooms_beside, with the room behind a wall a few centimetres off (``SAME_DOOR``)."""
    sides = rooms_beside(rooms, axis, fixed, a, b)
    for door in doors:
        if isinstance(door, dict) and door.get(SAME_DOOR) and -INTO[door["edge"]] not in sides:
            behind = next((r for r in rooms if isinstance(r, dict) and r.get("id") == door[SAME_DOOR]["room_id"]), None)
            if behind is not None:
                sides[-INTO[door["edge"]]] = behind
    return sides


def cut_behind(door) -> bool:
    """The record of a door that is only its cut in the wall behind the one its leaf stands in."""
    return isinstance(door, dict) and bool(door.get(SAME_DOOR)) and door.get("leaf") is False


def exit_outward(rooms: list, axis: str, fixed: float, a: float, b: float, door, level_index=None) -> int | None:
    """The side (+1 or -1 across the wall) an emergency exit to the outside opens to,
    outward; None for any other door. An outside door has an indoor room on one side only."""
    if not is_emergency_exit(door):
        return None
    indoor = [side for side, room in _sides(rooms, axis, fixed, a, b, [door]).items() if not _yard(level_index, room)]
    return -indoor[0] if len(indoor) == 1 else None


def _yard(level_index, room: dict) -> bool:
    """An open-air room of a storey; a basement's car park is indoors (``_hall``)."""
    return open_air(room) and not _hall(level_index, room)


def _hall(level_index, room: dict) -> bool:
    """A basement's car park. Its ramp counts in the built area too (acs_geometry_contract.
    below_ground), but it comes up into the open: people and cars leave by it."""
    return below_ground(room, level_index) and "ramp" not in role_words(room)[1]


def _width(door) -> float | None:
    """A door record's stated width (``w`` in an older record), or None."""
    value = next((door[k] for k in ("width", "w") if door.get(k) is not None), None)
    return float(value) if _num(value) and value > 0 else None


def _rank(room: dict, industrial: bool, level_index=None) -> int:
    """How much a door belongs in a room: outdoors -1, a way through 0, a room 1 (a basement's
    parking hall is one), a private room 2."""
    try:
        enclosed = bool(wall_edges(room, industrial)) or _hall(level_index, room)
    except ValueError:
        enclosed = True
    if not enclosed or _yard(level_index, room):
        return -1
    role = _role(room)
    if role in CIRCULATION_ROLES or core_room(room):
        return 0
    return 2 if role in PRIVATE_ROLES or "bath" in role or "wc" in role else 1


def state_default_side(door: dict, room_id: str) -> bool:
    """Record a checked interior swing choice without overwriting a stated direction."""
    if "swing_into" in door or is_emergency_exit(door) or not isinstance(room_id, str) or not room_id.strip():
        return False
    door["swing_into"] = room_id
    return True


def _stated_side(records: list, sides: dict) -> int | None:
    """The side the plan states a door opens to (``swing_into``: a room's id, "in" or
    "out" of the room that lists it), or None when no record states one."""
    for room, _, door in records:
        said = door.get("swing_into")
        if not isinstance(said, str) or not said.strip():
            continue
        for side, other in sides.items():
            if other is not room and other.get("id") == said:
                return side
        own = INTO[door["edge"]]
        return own if said == room.get("id") or said.strip().lower() in STATED_INWARD else -own
    return None


def leaf_lines(swing: dict, thickness: float) -> list:
    """The leaves of a hinged door as drawn: [{hinge, closed, open, radius}], plan points
    [x, z] on the wall's face the door opens from (``thickness`` 0 at an opening no wall
    holds); none for any other opening."""
    axis, face = swing["axis"], swing["fixed"] + swing["side"] * thickness / 2

    def point(u, v):
        return [_q(u), _q(v)] if axis == "x" else [_q(v), _q(u)]

    return [{"hinge": point(hinge, face), "closed": point(latch, face),
             "open": point(hinge, face + swing["side"] * abs(latch - hinge)), "radius": _q(abs(latch - hinge))}
            for hinge, latch in swing["leaves"]]


def _sweep(leaf: dict) -> list:
    """The quarter disc a leaf sweeps, as a convex polygon."""
    (hx, hz), (ox, oz), (cx, cz) = leaf["hinge"], leaf["open"], leaf["closed"]
    turns = [math.pi / 2 * i / 8 for i in range(9)]
    return [(hx, hz)] + [(hx + (ox - hx) * math.cos(v) + (cx - hx) * math.sin(v),
                          hz + (oz - hz) * math.cos(v) + (cz - hz) * math.sin(v)) for v in turns]


def _sweeps_meet(one: list, other: list) -> bool:
    """True when two convex polygons overlap by more than SWEEP_TOL_M in every direction."""
    for poly in (one, other):
        for (x0, z0), (x1, z1) in zip(poly, poly[1:] + poly[:1]):
            nx, nz = z1 - z0, x0 - x1
            size = math.hypot(nx, nz)
            if size < 1e-9:
                continue
            p, q = ([(x * nx + z * nz) / size for x, z in points] for points in (one, other))
            if min(max(p), max(q)) - max(min(p), min(q)) <= SWEEP_TOL_M:
                return False
    return True


def _free_crossing_leaves(swings: list, turns: list, thickness: float) -> None:
    """Two doors of one room whose leaves cross (architect's audit 2026-12-23: the two
    doors of a pantry): one of them is hinged on its other jamb, else opens into the
    room across its wall, when that crosses no other leaf. An emergency exit keeps
    opening outward, a stated side is kept, and no door is turned into a corridor or an
    open space. Two records of one opening (the same wall, over each other) are left."""
    def middle(door):
        along = (door["a"] + door["b"]) / 2
        return (along, door["fixed"]) if door["axis"] == "x" else (door["fixed"], along)

    middles = [middle(door) for door in swings]
    drawn = [leaf_lines(door, thickness) for door in swings]

    def near(p, q):
        """A leaf reaches at most its door's width past the opening's end."""
        reach = 1.5 * (swings[p]["b"] - swings[p]["a"] + swings[q]["b"] - swings[q]["a"]) + 0.5
        return abs(middles[p][0] - middles[q][0]) <= reach and abs(middles[p][1] - middles[q][1]) <= reach

    def same_opening(p, q):
        return p["axis"] == q["axis"] and abs(p["fixed"] - q["fixed"]) <= TOL and min(p["b"], q["b"]) - max(p["a"], q["a"]) > TOL

    def meets(index, leaves):
        mine = [_sweep(leaf) for leaf in leaves]
        return [k for k, door in enumerate(swings) if k != index and near(k, index) and not same_opening(door, swings[index])
                and any(_sweeps_meet(m, _sweep(leaf)) for m in mine for leaf in drawn[k])]

    for first in range(len(swings)):
        for second in meets(first, drawn[first]) if drawn[first] else []:
            if second < first or swings[first]["into"] != swings[second]["into"]:
                continue
            for k, option in [(k, option) for step in (0, 1) for k in (second, first) for option in turns[k][step]]:
                leaves = leaf_lines(dict(swings[k], **option), thickness)
                if not meets(k, leaves):
                    swings[k].update(option)
                    drawn[k] = leaves
                    break


def twin_side(door: dict, room: dict, other: dict) -> None:
    """``door`` is about to be written on ``room`` too, copied from ``other``'s: «in» and «out» are
    said of the room that lists a door, so the copy names the room they mean (``_stated_side``)."""
    said = door.get("swing_into")
    if isinstance(said, str) and said.strip() and said not in (room.get("id"), other.get("id")):
        door["swing_into"] = (other if said.strip().lower() in STATED_INWARD else room).get("id")


# What a door's record says of its own place or of the room behind it, never of its leaf.
_PLACE = ("id", "edge", "offset", "width", "w", "to", "pair", "acs_door_pair")


def one_leaf(ends: list, walled: list, industrial: bool = False, level_index=None) -> list:
    """[(room, index, record)] of a door whose two rooms have their walls a few centimetres apart:
    its leaf stands in one of the two, the wall of the room it opens into, and the other record is
    its cut in the wall behind (``cut_behind``). ``ends``: its two (room, index, record), the first
    room by id first, and what the two say of the leaf is read in that order; ``walled``: whether
    each room has a wall on that side."""
    (one, _, _), (two, _, _) = ends
    if not all(isinstance(r.get("id"), str) for r in (one, two)) or one["id"] == two["id"]:
        return ends
    said = {}
    for (room, _, door), (other, _, _) in (ends, ends[::-1]):
        door = dict(door)
        twin_side(door, other, room)                 # «in» and «out» name their room
        said = {**{k: v for k, v in door.items() if k not in _PLACE and v is not None}, **said}
    heights = [door["height"] for _, _, door in ends if _num(door.get("height"))]
    if heights:
        said["height"] = max(heights)
    whole = []
    for (room, k, door), (other, n, twin) in (ends, ends[::-1]):
        across = {"room_id": other["id"], "opening_index": n, "edge": twin["edge"]}
        if "id" in twin:
            across["opening_id"] = twin["id"]
        both = {k: said[k] for k in ("height", "swing_into") if k in said}
        whole.append((room, k, {**said, **door, **both, SAME_DOOR: across}))
    if walled[0] != walled[1]:                       # an open side has no wall for it to stand in
        leaf = walled.index(True)
    else:
        swings = door_swings([dict(one, doors=[whole[0][2]]), dict(two, doors=[])], industrial, level_index=level_index)
        leaf = int(any(swing["into"] == two["id"] for swing in swings))
    room, k, door = whole[1 - leaf]
    own = {f: v for f, v in door.items() if f in ends[1 - leaf][2] or f in ("height", SAME_DOOR)}
    whole[1 - leaf] = (room, k, dict(own, leaf=False))
    return whole


def door_swings(rooms: list, industrial: bool = False, wall_t: float = 0.15, level_index=None) -> list:
    """Every door of one storey (``level_index``: below ground its parking hall is a room) and how
    it opens, decided once: a list of

        {"axis", "fixed", "a", "b", "width",     the opening on its wall line
         "records": [(room, index, door)],       the records of it: one or both rooms list it
         "style": "opening" | "roller" | "sliding" | "single" | "double",
         "side": 1 | -1,                         across the wall, to larger z or x or to smaller
         "into": room id or None,                the room it opens into (None: outside)
         "leaves": [(hinge, latch)],             along the wall; one, two, or none (no hinged leaf)
         "basis": "STATED" | "EXIT_OUTWARD" | "DRAFTING_DEFAULT" | None,
         "outward": 1 | -1 | None}               an emergency exit's side, whoever stated it

    Doors on a bay's or a chamfer's own wall are ``feature_leaves``'s."""
    rows = []
    for room in rooms:
        rect = _rect(room)
        if rect is None:
            continue
        x, z, w, d = rect
        for index, door in enumerate(room.get("doors") if isinstance(room.get("doors"), list) else []):
            if (not isinstance(door, dict) or door.get("edge") not in EDGES or not _num(door.get("offset"))
                    or _width(door) is None):
                continue
            axis = "x" if door["edge"] in ("N", "S") else "z"
            fixed = {"N": z, "S": z + d, "W": x, "E": x + w}[door["edge"]]
            rows.append((axis, fixed, _q((x if axis == "x" else z) + door["offset"]), str(room.get("id")), index, room, door))
    rows.sort(key=lambda row: row[:5])
    groups = []
    for axis, fixed, centre, _, index, room, door in rows:
        width = _width(door)
        same = next((g for g in reversed(groups) if g["axis"] == axis and abs(g["fixed"] - fixed) <= TOL
                     and abs(g["centre"] - centre) <= TOL and abs(g["width"] - width) <= TOL), None)
        if same:
            same["records"].append((room, index, door))
        else:
            groups.append({"axis": axis, "fixed": fixed, "centre": centre, "width": width, "records": [(room, index, door)]})
    swings, turns = [], []
    for group in groups:
        axis, fixed, width, records = group["axis"], group["fixed"], group["width"], group["records"]
        a, b = _q(group["centre"] - width / 2), _q(group["centre"] + width / 2)
        sides = _sides(rooms, axis, fixed, a, b, [row[2] for row in records]) or {INTO[records[0][2]["edge"]]: records[0][0]}
        ranked = sorted(sides.items(), key=lambda kv: (-_rank(kv[1], industrial, level_index), kv[1]["rect"][2] * kv[1]["rect"][3],
                                                       str(kv[1].get("id"))))
        doors = [door for _, _, door in records]
        # An opening without a leaf (acs_geometry_contract.open_passage): the wall gap only.
        styles = [leaf_style(door, width, industrial, sides.values()) for door in doors]
        style = "opening" if all(open_passage(door, industrial) for door in doors) else next(
            (s for wanted in ("roller", "sliding", "double") for s in styles if s == wanted), "single")
        stated = _stated_side(records, sides)
        outward = next((v for v in (exit_outward(rooms, axis, fixed, a, b, door, level_index) for door in doors) if v is not None), None)
        side = stated if stated is not None else outward if outward is not None else ranked[0][0]
        room = sides.get(side) if stated is not None or outward is None else None

        def leaves(host, low=None, a=a, b=b, axis=axis, style=style):
            if style == "double":
                return [(a, _q((a + b) / 2)), (b, _q((a + b) / 2))]
            if low is None:
                x, z, w, d = (float(v) for v in (host or records[0][0])["rect"])
                lo, hi = (x, x + w) if axis == "x" else (z, z + d)
                low = (a - lo) <= (hi - b)
            return [(a, b) if low else (b, a)]

        hinged = style in ("single", "double")
        swing = {"axis": axis, "fixed": fixed, "a": a, "b": b, "width": width, "records": records, "style": style,
                 "side": side, "into": (room or {}).get("id"),
                 "leaves": leaves(room or ranked[0][1]) if hinged else [], "outward": outward,
                 "basis": None if not hinged else "STATED" if stated is not None
                 else "EXIT_OUTWARD" if outward is not None else "DRAFTING_DEFAULT"}
        # The other ways it may open when its leaf crosses another's: its other jamb,
        # then the room across the wall, when that is a room doors open into.
        turn = [[], []]
        if hinged and swing["basis"] != "EXIT_OUTWARD":
            if style == "single":
                turn[0].append({"leaves": [swing["leaves"][0][::-1]]})
            for across, other in ranked[1:] if stated is None else []:
                x, z, w, d = (float(v) for v in other["rect"])
                lo, hi, deep = (x, x + w, d) if axis == "x" else (z, z + d, w)
                if (_rank(other, industrial, level_index) > 0 and not stair_room(other) and lo <= a + TOL and b <= hi + TOL
                        and deep - wall_t >= max(abs(h - c) for h, c in swing["leaves"])):
                    low = swing["leaves"][0][0] == a
                    turn[1] += [{"leaves": leaves(other, one), "side": across, "into": other.get("id")}
                                for one in ((low, not low) if style == "single" else (True,))]
        swings.append(swing)
        turns.append(turn)
    _free_crossing_leaves(swings, turns, wall_t)
    return swings


def swing_note(stated: bool) -> str:
    """What a sheet says of the doors it draws: the plan seldom states how they open."""
    return ("الأبواب التي ذُكر اتجاهها في المخطط كما ذُكر، وما عداها وجهة المفصلات افتراض رسم" if stated
            else "اتجاه فتح الأبواب وجهة المفصلات افتراض رسم")


def swing_of(swings: list) -> dict:
    """{(id(room), index in room["doors"]): swing}: a door record's own decision."""
    return {(id(room), index): swing for swing in swings for room, index, _ in swing["records"]}


def feature_leaves(inner, normal, door, width, industrial=False) -> list:
    """The leaf or leaves of a door on a bay's or a chamfer's own wall, as ``leaf_lines``:
    ``inner`` its ends on the inside face (two points or more, [x, z, ...]), ``normal`` the
    way out. Hinged at the facet's start; into the room unless the plan states "out" or it
    is an emergency exit; none for a roller, a sliding door or an open passage."""
    if open_passage(door, industrial):
        return []
    style = leaf_style(door, width, industrial)
    (hx, hz), (lx, lz) = (float(v) for v in inner[0][:2]), (float(v) for v in inner[-1][:2])
    chord = math.hypot(lx - hx, lz - hz)
    if style not in ("single", "double") or chord <= TOL:
        return []
    said = door.get("swing_into")
    out = said.strip().lower() in ("out", "outside", "outward") if isinstance(said, str) and said.strip() else is_emergency_exit(door)
    px, pz = -(lz - hz) / chord, (lx - hx) / chord
    if (px * normal[0] + pz * normal[1] > 0) != out:
        px, pz = -px, -pz
    ends = [((hx, hz), (lx, lz), chord)]
    if style == "double":
        middle = ((hx + lx) / 2, (hz + lz) / 2)
        ends = [((hx, hz), middle, chord / 2), ((lx, lz), middle, chord / 2)]
    return [{"hinge": [_q(ax), _q(az)], "closed": [_q(cx), _q(cz)], "open": [_q(ax + px * r), _q(az + pz * r)], "radius": _q(r)}
            for (ax, az), (cx, cz), r in ends]


# ---------------------------------------------------------------------------
# How high things stand
# ---------------------------------------------------------------------------
# A plan states a storey height (floor_height, floor to floor) and a wall height
# (wall_h, the clear height); seldom a slab. The slab hangs below its floor, and what
# lies between the wall's height and the floor above is
# * the slab itself, where that is as thick as a slab is drawn (0.15 to 0.35 m), or
# * a reserve for the structure, the ducts and the ceiling, where it is more (a
#   warehouse of 10.00 m clear in a storey of 11.20 m): the floor or roof above stays
#   where the storey height puts it and the walls go on up to it. ``wall_h`` stays the
#   room's clear height (its ceiling, its IfcSpace).
# Until 25 Dec 2026 the sheets put that roof on the walls, at +10.20, and the approved
# files hung it at +11.20 over an open band; everywhere else the slab was 0.15 m thick
# 0.20 m above the walls, a 5 cm slit round every storey.
SLAB_M = 0.15                 # where the plan states no slab and no height for one
SLAB_MAX_M = 0.35             # more than this between a wall and the floor above is a reserve
PARAPET_M = 0.9               # where the plan states no parapet_h
LOWER_ROOM_M = 1.5            # this far below its storey's highest walls a room is a low one of its own
COUNTER_M = 2.1               # lower than this it is a counter or a low partition, not a room
WALL_CLEAR_M, SLAB_OVER_WALL_M = 3.0, 0.2       # acs_compiler's heights where the plan states none
_EPS = 1e-6


def _positive(value) -> float | None:
    return float(value) if _num(value) and value > 0 else None


def room_height(room: dict, clear: float) -> float:
    """The wall height a room states, or the building's."""
    value = room.get("wall_h")
    return float(value) if _num(value) and value >= 0 else clear


def clear_height(model: dict) -> float:
    """The plan's wall height: the clear height of a room that states none of its own."""
    return _positive(model.get("wall_h")) or WALL_CLEAR_M


def storey_height(model: dict) -> float:
    return _positive(model.get("floor_height")) or clear_height(model) + SLAB_OVER_WALL_M


def slab_thickness(model: dict) -> tuple[float, str]:
    """(metres, basis) of every floor and roof plate: "STATED" (slab_t), "STOREY_LESS_WALL"
    (what the storey height leaves over the walls) or "DRAFTING_DEFAULT"."""
    stated = _positive(model.get("slab_t"))
    if stated and stated <= 1:
        return stated, "STATED"
    left = round(storey_height(model) - clear_height(model), 6)
    if SLAB_M - _EPS <= left <= SLAB_MAX_M + _EPS:
        return left, "STOREY_LESS_WALL"
    return SLAB_M, "DRAFTING_DEFAULT"


def parapet_height(model: dict) -> float:
    """The parapet round a roof the plan does not draw."""
    stated = model.get("parapet_h")
    return float(stated) if _num(stated) and 0 <= stated <= 2 else PARAPET_M


def deck_rise(height: float, clear: float, storey: float, slab: float) -> float:
    """How far above its floor a room's roof lies (the top of its slab): where the storey
    height puts the floor above, when the room's walls end at that slab or are as high as the
    building's under a reserve; on its own walls when they are higher, or when the room
    states a lower height of its own (a guard house beside a hall)."""
    short = storey - slab - height
    return storey if short >= -_EPS and (short <= SLAB_MAX_M + _EPS or height >= clear - _EPS) else height + slab


def _reaches(height: float, under: float, highest: float) -> bool:
    """True when walls ``height`` high go on up to the slab over them, whose underside is
    ``under``: they end just below it, or they are a room's walls and not a box or a counter
    on the floor of a much higher hall. (acs_roof roofs a room apart from its storey when it
    ends LOWER_ROOM_M below the storey's highest walls.)"""
    short = under - height
    return short >= -_EPS and (short <= SLAB_MAX_M + _EPS or height >= COUNTER_M - _EPS and (
        short < LOWER_ROOM_M - _EPS or height > highest - LOWER_ROOM_M + _EPS))


def _storeys(model: dict) -> list:
    """[(elevation, level, rooms with a rectangle)] in height order."""
    storey, rows = storey_height(model), []
    for level in model.get("levels") or []:
        floor = (model.get("floors") or {}).get(level.get("template")) if isinstance(level, dict) else None
        if not isinstance(floor, dict):
            continue
        try:
            at = level_elevation(level, storey)
        except (KeyError, TypeError, ValueError):
            continue
        rows.append((at, level, [r for r in floor.get("rooms") or [] if _rect(r)]))
    return sorted(rows, key=lambda row: row[0])


def _share(a, b, margin=0.05) -> bool:
    """Two rectangles lie over each other by more than a wall's rounding."""
    return (min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > margin
            and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > margin)


def wall_heights(model: dict, level: dict) -> dict:
    """{id(room): metres}: how high the room's full-height walls stand above its own floor.
    Its stated height, or on up to the underside of the next floor or roof that lies over it
    (``_reaches``): no band is left open between a wall and the slab above, and no wall
    stands into the slab. What of a basement lies under the yard is closed level with the
    floor above it. A roof's parapets and the walls of an open yard are as stated."""
    clear, slab = clear_height(model), slab_thickness(model)[0]
    rows = _storeys(model)
    own = next((row for row in rows if row[1] is level), None)
    if own is None:
        return {}
    at, _, rooms = own
    over = [row for row in rows if row[0] > at + 0.5]
    floor = next((row[1] for row in over if row[1].get("kind") != "roof"), None)
    floor_at = next((e for e, l, _ in over if l is floor), math.inf)
    yard, storey_top = floor_at if (level.get("index") or 0) < 0 and floor is not None else None, \
        max(floor_at, at + storey_height(model))
    # A court is under the edge its own walls stand on, one storey up (``_court_walls``).
    over = [(e, [rect for _, rect in plated(model, l)], [_rect(r) for r in those if l is floor and court(r)])
            for e, l, those in over if l is floor or l.get("kind") == "roof"]
    outside = {id(r) for r in rooms if _yard(level.get("index"), r)}
    highest = max((room_height(r, clear) for r in rooms if id(r) not in outside), default=clear)
    out = {}
    for room in rooms:
        height = room_height(room, clear)
        out[id(room)] = height
        if level.get("kind") == "roof" or (id(room) in outside and not court(room)):
            continue
        rect, base = _rect(room), room_floor_offset(room, at, storey_height(model))[0]
        for elevation, rects, courts in over + ([] if yard is None else [(yard, [rect], [])]):
            under = elevation - slab - at - base
            if under + slab < height - _EPS or not any(_share(rect, other) for other in rects + (courts if court(room) else [])):
                continue                         # the room passes it, or is not under it
            # Past its own storey a room reaches a roof only from just below it: a room the next
            # storey leaves uncovered does not climb to the building's.
            if under < height or _reaches(height, under, highest if elevation <= storey_top + _EPS else math.inf):
                out[id(room)] = _q(max(under, 0.1))
            break
    return out


def reserve_ceiling(model: dict, level: dict) -> float | None:
    """The clear height of a storey whose walls go on past it to a slab well above (a reserve
    for the structure and the ducts), or None: the page hangs the ceiling a person sees there."""
    heights, clear = wall_heights(model, level), clear_height(model)
    rooms = [r for row in _storeys(model) if row[1] is level for r in row[2]]
    ceiling = max((room_height(r, clear) for r in rooms), default=clear)
    return ceiling if level.get("kind") != "roof" and max(heights.values(), default=0) > ceiling + SLAB_MAX_M + _EPS else None


# ---------------------------------------------------------------------------
# Where a floor plate lies and is open
# ---------------------------------------------------------------------------
POOL_FLOOR_M = 0.15                          # a pool's own floor slab, under its stated depth
# Outdoor roles with a cover over them, or inside a building: a roof lies over these.
COVERED_WORDS = frozenset({"covered", "porch", "veranda", "verandah", "carport", "canopy", "shade",
                           "pergola", "void", "atrium", "mezzanine"})


def open_to_sky(room: dict) -> bool:
    """A terrace, a balcony, a yard, a parking bay, a court or a light well: no roof lies over it."""
    return court(room) or (open_air(room) and not role_words(room)[1] & COVERED_WORDS)


def sky_over(level: dict, room: dict) -> bool:
    """``open_to_sky`` for a room of a storey: a basement's car park is indoors."""
    return open_to_sky(room) and not _hall(level.get("index"), room)


def over_a_storey(model: dict, level: dict, rect) -> bool:
    """True for a part of a level that has a room of the storey below under it."""
    return any(_share(rect, _rect(r)) for r in _under(model, level)[2])


def _rooms(model: dict, level: dict) -> list:
    """A level's rooms that have a rectangle."""
    return [r for r in ((model.get("floors") or {}).get(level.get("template")) or {}).get("rooms") or [] if _rect(r)]


def stands_on_ground(model: dict, level: dict) -> bool:
    """True for the storey that stands on the ground, the lowest that is no basement (index 0 or
    more), and for the basements in it: a basement under a part of a building does not lift its
    ground floor off the ground."""
    street = street_index([l for l in model.get("levels") or [] if isinstance(l, dict) and l.get("kind") != "roof"])
    index = level.get("index")
    return level.get("kind") != "roof" and (type(index) is not int or index <= max(street, 0))


def _under(model: dict, level: dict) -> tuple:
    """(elevation, level, rooms) of the storey directly under a level; no rooms where there is none."""
    rows = _storeys(model)
    at = next((row[0] for row in rows if row[1] is level), None)
    return next((row for row in reversed(rows) if at is not None and row[0] < at - 0.5 and row[1].get("kind") != "roof"), (0.0, {}, []))


def court_floors(model: dict, level: dict) -> dict:
    """{id(room): ([rect], [rect])}: of each court and light well of a level, the parts it has a
    floor on and the parts open to what is under them. Decided by what lies under it, never by the
    building's lowest storey (a court on the ground lost its floor when a basement stood beside
    it, check of 25 Dec 2026): on the ground it is open over a court or a light well of the
    basement and closed over everything else; on an upper storey it is closed over a room, whose
    roof it is, and open over a court, a yard or the air."""
    rooms = [r for r in _rooms(model, level) if court(r)]
    if not rooms or level.get("kind") == "roof":
        return {id(r): ([], [_rect(r)]) for r in rooms}
    at, below, under = _under(model, level)
    ground, out = stands_on_ground(model, level), {}
    sky = {id(r) for r in under if sky_over(below, r)}
    if ground:
        under = [_rect(r) for r in under if id(r) in sky]
    elif under:                                  # a hall that rises through this storey has its roof higher up
        here = level_elevation(level, storey_height(model))
        under = [_rect(r) for r in under if id(r) not in sky and not _passes(model, at, r, here)]
    for room in rooms:
        x, z, w, d = rect = _rect(room)
        parts = [(max(x, a), max(z, b), _q(min(x + w, a + c) - max(x, a)), _q(min(z + d, b + e) - max(z, b)))
                 for a, b, c, e in under if _share(rect, (a, b, c, e))]
        # Two storeys whose lines are a wall's rounding apart leave no strip between them.
        rest = [part for part in _rect_less(rect, parts) if min(part[2:]) > 0.05] if parts else [rect]
        out[id(room)] = (rest, parts) if ground else (parts, rest)
    return out


def plated(model: dict, level: dict) -> list:
    """[(room, (x, z, w, d))]: the rooms, or the parts of them, that a level's plate lies under.
    A court or a light well is open to the sky (round 5, 2026-12-07) down to its own floor
    (``court_floors``)."""
    courts = court_floors(model, level)
    return [(r, rect) for r in _rooms(model, level) for rect in (courts[id(r)][0] if id(r) in courts else [_rect(r)])]


def _side(rect, edge: str) -> tuple:
    """One side of a rectangle, as a rectangle without a depth."""
    x, z, w, d = rect
    return {"N": (x, z, w, 0), "S": (x, z + d, w, 0), "W": (x, z, 0, d), "E": (x + w, z, 0, d)}[edge]


def _court_walls(model: dict, level: dict, plates: list) -> list:
    """[(room, (x, z, w, d))]: the slab's edge under the walls of a court where it is open to what
    is under it and no room beside it (``plates``) carries one: a light well on the outside of a
    building stood on air, a band open between its storeys."""
    half, covers, out, courts = plate_outset(model), list(plates), [], court_floors(model, level)
    for room in (r for r in _rooms(model, level) if id(r) in courts):
        for rect in courts[id(room)][1]:
            for edge in wall_edges(room, SITE.is_industrial(model)):
                x, z, w, d = _side(rect, edge)
                if abs((z if d == 0 else x) - _side(_rect(room), edge)[1 if d == 0 else 0]) > TOL:
                    continue                     # its floor goes on past this side
                parts = _rect_less((x - half, z - half, w + 2 * half, d + 2 * half), covers)
                covers += parts
                out += [(room, part) for part in parts]
    return out


def plate_outset(model: dict) -> float:
    """How far a plate reaches past the wall lines its rooms are measured on: to the outer
    faces of the walls that stand on it and under it."""
    return (_positive(model.get("wall_t")) or 0.15) / 2


def plate(model: dict, level: dict, voids=()) -> tuple[list, list]:
    """([(room, rect)], [hole]) of a level's floor or roof plate, each (x, z, w, d): the rooms it
    lies under out to their walls' outer faces (a yard on the ground ends at its own line), less
    ``voids`` (the stairs, the lifts and the shafts, acs_arch or the kit's own), a site pool
    in a court on the ground, and what stands through it (``standing_through``)."""
    ground, half, rects = stands_on_ground(model, level), plate_outset(model), []
    for room, (x, z, w, d) in plated(model, level):
        out = 0.0 if ground and _yard(level.get("index"), room) and not over_a_storey(model, level, (x, z, w, d)) else half
        rects.append((room, (x - out, z - out, w + 2 * out, d + 2 * out)))
    if level.get("kind") != "roof":
        rects += _court_walls(model, level, [rect for _, rect in rects])
    pools = court_pools(model, level, _rooms(model, level)) if ground else []
    return rects, [tuple(v) for v in voids] + pools + standing_through(model, level)


def court_pools(model: dict, level: dict, rooms: list) -> list:
    """The part of each site pool that lies in a court on the ground: its plate stays
    open over the water, as the site's ground does. Plans study G-22: a court [10,10,9,7] was
    floored over the pool [12,12,5,3] the sheets draw. Only the court opens, not a room; a
    plate below the pool's own floor does not cover it."""
    site = model.get("site")
    at, ground, out = level_elevation(level, storey_height(model)), None, []
    for pool in (f for f in SITE.site_plan(site) if f["kind"] == "pool"):
        ground = SITE.ground_top(site) if ground is None else ground
        if at <= ground - pool["depth"] - POOL_FLOOR_M:
            continue
        x, z, w, d = pool["rect"]
        for cx, cz, cw, cd in (_rect(r) for r in rooms if court(r)):
            a, b, c, e = max(x, cx), max(z, cz), min(x + w, cx + cw), min(z + d, cz + cd)
            if c > a + _EPS and e > b + _EPS:
                out.append((a, b, c - a, e - b))
    return out


def lift_shafts(model: dict, rooms_of=None) -> dict:
    """{id(level): [(room, (x, z, w, d))]}: a lift room that stands on the footprint of a lift
    room on the storey directly below opens its floor over the shaft's clear size, so no plate
    caps the shaft; the roof still covers its top (final audit 524, A-1). The plate runs on
    under the shaft's walls. ``rooms_of(level)`` leaves out the rooms whose lift is opened
    another way (acs_arch: a lift object)."""
    from acs_core_align import same_place      # a lift the review passed as one shaft is opened as one
    half = plate_outset(model)
    floors = model.get("floors") or {}
    rooms_of = rooms_of or (lambda level: (floors.get(level.get("template")) or {}).get("rooms") or [])
    order = sorted((l for l in model.get("levels") or [] if isinstance(l, dict) and type(l.get("index")) is int),
                   key=lambda l: l["index"])
    lifts = {id(l): [(r, _rect(r)) for r in rooms_of(l) if _rect(r) and lift_room(r)] for l in order}
    out = {}
    for lower, level in zip(order, order[1:]):
        for room, rect in lifts[id(level)]:
            if any(same_place(rect, low) for _, low in lifts[id(lower)]):
                x, z, w, d = rect
                inside = (x + half, z + half, w - 2 * half, d - 2 * half) if min(w, d) > 2 * half else rect
                out.setdefault(id(level), []).append((room, tuple(round(v, 6) for v in inside)))
    return out


def standing_through(model: dict, level: dict) -> list:
    """[(x, z, w, d)]: where this level's plate stops short of its walls' outer faces. A higher
    room of a storey below passes it (a hall beside a mezzanine or a low roof): the plate ends
    in that room's wall and does not reach its other face; the parts this level does cover are
    left out. And a low roof beside a storey at its own height ends at that storey's plate."""
    half = plate_outset(model)
    rows = _storeys(model)
    own = next((row for row in rows if row[1] is level), None)
    if own is None:
        return []
    at, here, out = own[0], [rect for _, rect in plated(model, level)], []
    for elevation, other, those in rows:
        if other.get("kind") == "roof" or other is level:
            continue
        if level.get("kind") == "roof" and abs(elevation - at) < 0.3:
            out += [(x - half, z - half, w + 2 * half, d + 2 * half) for _, (x, z, w, d) in plated(model, other)]
        for room in those if elevation < at - 0.3 else ():
            if _passes(model, elevation, room, at):
                out += _rect_less(_rect(room), here)
    return out


def _passes(model: dict, elevation: float, room: dict, at: float) -> bool:
    """True for a room, on a floor at ``elevation``, that rises past a plate at ``at``."""
    return not open_air(room) and elevation + room_height(room, clear_height(model)) > at + 0.3


def _rect_less(rect, covers) -> list:
    """The parts of a rectangle that no ``covers`` rectangle lies over."""
    parts = [rect]
    for x, z, w, d in covers:
        left = []
        for px, pz, pw, pd in parts:
            a, b = max(px, x), min(px + pw, x + w)
            c, e = max(pz, z), min(pz + pd, z + d)
            if b - a <= _EPS or e - c <= _EPS:
                left.append((px, pz, pw, pd))
                continue
            left += [part for part in ((px, pz, pw, c - pz), (px, e, pw, pz + pd - e), (px, c, a - px, e - c),
                                       (b, c, px + pw - b, e - c)) if part[2] > _EPS and part[3] > _EPS]
        parts = left
    return [tuple(round(v, 6) for v in part) for part in parts]
