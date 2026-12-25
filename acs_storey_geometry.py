"""Three rules every drawing and model of a building reads from here, so that no
two of its files disagree (whole-product audit, 25 Dec 2026):

* how each door opens: ``door_swings`` decides, once for a storey, the side its
  leaf opens to, its hinge, one leaf or two, and why;
* how high things stand: ``slab_thickness``, ``wall_top``, ``roof_level`` and
  ``parapet_height``;
* where a floor plate is open: ``plate_holes``.

The readers are the designer's drawing kit (acs_designer_draw: PDF, DXF, model,
sections, facades), the approved sheets (acs_plan_drafting), the approved 3D
(acs_compiler), the IFC (acs_plan_ifc_elements) and the roof (acs_roof). The kit
runs in the designer's sandbox beside this file, so it imports only modules that
are mounted there (acs_agent_designer.CHECK_FILES) and the standard library.

Metres; x east, z south; edges N (low z), S, W (low x), E.
"""
from __future__ import annotations

import math
import re

from acs_drafting_standards import DOUBLE_LEAF_MIN_WIDTH_M
from acs_geometry_contract import EDGES, OPEN_PASSAGE_MIN_WIDTH_M, open_air, open_passage, wall_edges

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
    "corridor", "hall", "hallway", "lobby", "entrance", "entry", "foyer", "stairs", "stair",
    "elevator", "lift", "porch", "circulation", "passage", "landing", "vestibule",
})
PRIVATE_ROLES = frozenset({
    "bedroom", "bathroom", "wc", "toilet", "closet", "wardrobe", "dressing", "laundry",
    "storage", "store", "pantry", "maid", "driver", "ensuite",
})
STAIR_ROLES = frozenset({"stairs", "stair"})
LIFT_ROLES = frozenset({"elevator", "lift"})
EXIT_NAME = re.compile(r"طوارئ|طوارىء|emergency|fire\s*exit|escape", re.I)
EXIT_KINDS = frozenset({"exit", "emergency_exit", "fire_exit"})
# The kinds of door drawn without a hinged leaf (architect's audit 2026-12-23: a
# factory's 5.0 m roller door was drawn as two 2.5 m hinged leaves). What the record's
# kind or type says is read in full; its name only for words of the leaf itself, since
# «باب الكراج» may be the hinged door that leads to the garage.
ROLLER_KIND = re.compile(r"garage|overhead|roller|rolling|shutter|sectional|dock|high_speed|كراج|جراج|قراج|شتر|رول")
ROLLER_NAME = re.compile(r"roller|rolling|shutter|sectional|overhead|(?<!\w)(?:ال)?(?:رول|شتر)")
SLIDING_WORDS = re.compile(r"slid|pocket|(?<!\w)(?:ال)?(?:منزلق|سحاب|جرار)")
STATED_INWARD = ("in", "inside", "inward")
SWEEP_TOL_M = 0.02            # two door sweeps that meet by less only touch


def is_emergency_exit(door) -> bool:
    """A door named as an emergency exit, or of an exit kind."""
    if not isinstance(door, dict):
        return False
    name = door.get("name")
    return (isinstance(name, str) and bool(EXIT_NAME.search(name))) \
        or str(door.get("kind") or "").strip().lower() in EXIT_KINDS


def leaf_style(door, width=None, industrial=False, rooms=()) -> str:
    """"roller", "sliding", "single" or "double": the leaf a door record has. A lift's
    door slides, and an industrial door too wide to swing rolls up."""
    kind = " ".join(door[k] for k in ("kind", "type") if isinstance(door.get(k), str)).lower()
    name = " ".join(door[k] for k in ("name", "label") if isinstance(door.get(k), str)).lower()
    width = (_width(door) or 0.0) if width is None else float(width)
    wide = industrial and width > OPEN_PASSAGE_MIN_WIDTH_M + 1e-9 and door.get("material") != "glass"
    if ROLLER_KIND.search(kind) or ROLLER_NAME.search(name) or wide:
        return "roller"
    if SLIDING_WORDS.search(kind + " " + name) or any(_role(r) in LIFT_ROLES for r in rooms):
        return "sliding"
    leaves = door.get("leaves")
    if (width >= DOUBLE_LEAF_MIN_WIDTH_M - 1e-9 or door.get("pair") or (_num(leaves) and leaves >= 2)
            or "double" in kind + " " + name):
        return "double"
    return "single"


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


def exit_outward(rooms: list, axis: str, fixed: float, a: float, b: float, door) -> int | None:
    """The side (+1 or -1 across the wall) an emergency exit to the outside opens to,
    outward; None for any other door. An outside door has an indoor room on one side only."""
    if not is_emergency_exit(door):
        return None
    indoor = [side for side, room in rooms_beside(rooms, axis, fixed, a, b).items() if not open_air(room)]
    return -indoor[0] if len(indoor) == 1 else None


def _width(door) -> float | None:
    """A door record's stated width (``w`` in an older record), or None."""
    value = next((door[k] for k in ("width", "w") if door.get(k) is not None), None)
    return float(value) if _num(value) and value > 0 else None


def _rank(room: dict, industrial: bool) -> int:
    """How much a door belongs in a room: outdoors -1, a way through 0, a room 1, a private room 2."""
    try:
        enclosed = bool(wall_edges(room, industrial))
    except ValueError:
        enclosed = True
    if not enclosed or open_air(room):
        return -1
    role = _role(room)
    if role in CIRCULATION_ROLES:
        return 0
    return 2 if role in PRIVATE_ROLES or "bath" in role or "wc" in role else 1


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


def door_swings(rooms: list, industrial: bool = False, wall_t: float = 0.15) -> list:
    """Every door of one storey and how it opens, decided once: a list of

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
        sides = rooms_beside(rooms, axis, fixed, a, b) or {INTO[records[0][2]["edge"]]: records[0][0]}
        ranked = sorted(sides.items(), key=lambda kv: (-_rank(kv[1], industrial), kv[1]["rect"][2] * kv[1]["rect"][3],
                                                       str(kv[1].get("id"))))
        doors = [door for _, _, door in records]
        # An opening without a leaf (acs_geometry_contract.open_passage): the wall gap only.
        styles = [leaf_style(door, width, industrial, sides.values()) for door in doors]
        style = "opening" if all(open_passage(door, industrial) for door in doors) else next(
            (s for wanted in ("roller", "sliding", "double") for s in styles if s == wanted), "single")
        stated = _stated_side(records, sides)
        outward = next((v for v in (exit_outward(rooms, axis, fixed, a, b, door) for door in doors) if v is not None), None)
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
                if (_rank(other, industrial) > 0 and _role(other) not in STAIR_ROLES and lo <= a + TOL and b <= hi + TOL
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
