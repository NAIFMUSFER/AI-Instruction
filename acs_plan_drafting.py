"""Deterministic 2D drafting layer for ACS plan drawings (SVG, PDF, DXF).

The approved Canonical ACS Model stays the Source of Truth. This module only
draws facts that the canonical model already states and that the 3D compiler
already builds from: room rectangles (wall centre lines), the model wall
thickness, declared wall edges and heights, doors, windows, docks and explicit
stair objects. On top of those facts it applies drafting conventions from
:mod:`acs_drafting_standards`: wall poche cut at the plan plane, door leaves
and swings, window symbols, stair treads with travel arrows, dimension chains,
room tags with net area, a north arrow, a scale bar and a title block.

Two conventions are not stated by the canonical model and are therefore
disclosed as drafting defaults: the side a door swings to and its hinge side.
Nothing here writes to the model, calls a provider or claims construction,
regulatory or structural approval. Stdlib only so ``python -S`` export gates
keep working.

Coordinates: canonical plan metres, X east and Z south (north is -Z), exactly
as the compiler and :func:`acs_plan_projection.project` use them. Renderers
map (x, z) to paper millimetres (SVG/PDF) or to CAD (x, -z) metres (DXF).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timedelta, timezone

from acs_api_errors import ar_count
import acs_drafting_standards as STD
import acs_room_dimensions as RD
import acs_room_shape as RS
import acs_site_features as SITE
from acs_geometry_contract import (INDOOR_COURT_ROLES, INDUSTRIAL_TYPES, OPEN_AIR_EXACT,  # noqa: F401 (re-exported)
                                   OPEN_AIR_WORDS, basement_hall, open_air, open_passage, parapet_spans, plan_north_deg,
                                   wall_edges)
from acs_plan_review import PlanError

SCHEMA = "acs.plan-drafting/1.0"
SCOPE = "CANONICAL_WALLS_OPENINGS_STAIRS_ANNOTATION"
EDGES = ("N", "S", "E", "W")
TOL = 0.0025  # the local author rounds coincident offsets to a millimetre
CIRCULATION_ROLES = frozenset({
    "corridor", "hall", "hallway", "lobby", "entrance", "entry", "foyer", "stairs", "stair",
    "elevator", "lift", "porch", "circulation", "passage", "landing", "vestibule",
})
PRIVATE_ROLES = frozenset({
    "bedroom", "bathroom", "wc", "toilet", "closet", "wardrobe", "dressing", "laundry",
    "storage", "store", "pantry", "maid", "driver", "ensuite",
})
ELEVATOR_ROLES = frozenset({"elevator", "lift"})
DRAFTING_DEFAULTS = ("door_swing_side", "door_hinge_side", "double_leaf_at_or_above_1.4m")
NOT_DRAWN = ("structural_grid", "columns", "MEP", "furniture", "warehouse_racks_lanes_stations")
AR_ORDINALS = ("الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع", "العاشر")


def _q(value: float) -> float:
    out = round(float(value), 6)
    return 0.0 if out == 0 else out


def _num(value) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except (OverflowError, ValueError):
        return False


def fmt_length(metres: float) -> str:
    return "%.*f" % (STD.DIMENSION["decimals"], metres + 0.0)


# Round 5: the sheets write square metres «م²», as the designer's sheets do (they read «m2»).
AREA_UNIT = "م²"


def fmt_area(square_metres: float) -> str:
    return "%.2f %s" % (square_metres + 0.0, AREA_UNIT)


# Round 5: on the sheet a room's area line is set right to left (SVG direction="rtl", the
# PDF likewise), and «S1 · 7.54 م²» was laid out as one left-to-right run «S1 · 7.54» with
# «م²» beside «S1» (it showed «م² S1 · 7.54»). A right-to-left mark before the figure ends
# the room number's run, so the figure and its unit stand together: «S1 · 7.54 م²».
RLM = "\u200f"
BIDI_MARKS = ("\u200e", "\u200f", "\u061c")


def room_area_label(number: str, square_metres: float) -> str:
    """A room's number and net area as the sheet draws them: «S1 · \u200f7.54 م²»."""
    return "%s · %s%s" % (number, RLM, fmt_area(square_metres))


def plain_text(text: str) -> str:
    """``text`` without the direction marks, for a reader that sets no direction (the DXF)."""
    return "".join(ch for ch in str(text) if ch not in BIDI_MARKS)


def _hash(value) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def text_width_mm(text: str, size_mm: float) -> float:
    """Advance estimate for DejaVu-like sans fonts; ``size_mm`` is the lettering (cap) height."""
    total = 0.0
    for ch in str(text):
        code = ord(ch)
        if ch.isdigit():
            total += 0.64
        elif ch in ".,:;|'":
            total += 0.32
        elif ch.isspace():
            total += 0.32
        elif ch in BIDI_MARKS:
            continue  # a direction mark takes no advance
        elif 0x064B <= code <= 0x065F or code == 0x0670:
            continue  # Arabic combining marks take no advance
        elif 0x0600 <= code <= 0x06FF or 0xFB50 <= code <= 0xFEFF:
            total += 0.55
        elif ch.isupper():
            total += 0.68
        else:
            total += 0.58
    return total * STD.font_size_mm(size_mm)


# ---------------------------------------------------------------------------
# Canonical facts
# ---------------------------------------------------------------------------
def _edge_line(edge: str, rect) -> tuple[str, float, float, float]:
    """(axis, fixed, u0, u1): axis 'x' runs along X at Z=fixed; 'z' along Z at X=fixed."""
    x, z, w, d = rect
    return {"N": ("x", z, x, x + w), "S": ("x", z + d, x, x + w),
            "W": ("z", x, z, z + d), "E": ("z", x + w, z, z + d)}[edge]


def _opening_u(edge: str, rect, offset: float) -> float:
    """Same rule as the compiler: offset is measured from the room corner."""
    return (rect[0] if edge in ("N", "S") else rect[1]) + offset


class _Snap:
    """Snap coincident coordinates (author rounding) onto one value per axis."""

    def __init__(self):
        self.values = {"x": [], "z": []}

    def __call__(self, dim: str, value: float) -> float:
        value = _q(value)
        for known in self.values[dim]:
            if abs(known - value) <= TOL:
                return known
        self.values[dim].append(value)
        return value


def _fixed_dim(axis: str) -> str:
    return "z" if axis == "x" else "x"


_AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def level_title_ar(level: dict, index: int, levels: list | None = None) -> str:
    """The sheet's Arabic title. A roof is «مخطط السطح»: «(غير مشغول)» was jargon on the
    owner's sheet (launch round 4). A building roofed at several heights (acs_roof: one
    roof level per height, the warehouse's office and hall) has one sheet per roof,
    numbered lowest first as the levels are: «مخطط السطح ١», «مخطط السطح ٢»."""
    if level.get("kind") == "roof":
        roofs = sorted(v["index"] for v in levels or ()
                       if isinstance(v, dict) and v.get("kind") == "roof" and type(v.get("index")) is int)
        if len(roofs) > 1 and index in roofs:
            return "مخطط السطح " + str(roofs.index(index) + 1).translate(_AR_DIGITS)
        return "مخطط السطح"
    if index == 0:
        return "مخطط الدور الأرضي"
    if 1 <= index <= len(AR_ORDINALS):
        return "مخطط الدور " + AR_ORDINALS[index - 1]
    if index < 0:
        return "مخطط القبو %d" % abs(index)
    return "مخطط الدور %d" % index


# ---------------------------------------------------------------------------
# Walls: merged runs, cell coverage and outline loops
# ---------------------------------------------------------------------------
def _room_height(room: dict, default_h: float) -> float:
    height = room.get("wall_h", default_h)
    return float(height) if _num(height) else default_h


def _wall_pieces(model: dict, rooms: list, snap: _Snap, offsets: dict | None = None) -> list[dict]:
    """Every declared wall piece of the level, before merging.

    ``base``/``top`` are metres above the level (a split-level room's walls start
    at its own floor); only the IFC exporter reads them, the sheets do not.
    """
    industrial = str((model.get("meta") or {}).get("type", "residential")).lower() in INDUSTRIAL_TYPES
    default_h = model.get("wall_h") if _num(model.get("wall_h")) else 3.0
    out = []
    for room in rooms:
        rect = room["rect"]
        try:
            edges = wall_edges(room, industrial)
            spans = parapet_spans(room)
        except ValueError as exc:
            raise PlanError("INVALID_GEOMETRY", "Declared room walls are malformed") from exc
        mode = room.get("walls")
        height = _room_height(room, default_h)
        if mode == "glass":
            category = "glazed"
        elif mode in ("low", "rail"):
            category = "low"
        elif mode == "half":
            category = "cut" if 1.8 >= STD.CUT_PLANE_HEIGHT_M else "low"
        else:
            category = "cut" if height >= STD.CUT_PLANE_HEIGHT_M else "low"
        # The height the 3D compiler builds for this wall mode (acs_compiler.build_room).
        built = {"low": 1.10, "rail": 1.10, "half": 1.80}.get(mode, height) if isinstance(mode, str) else height
        base = (offsets or {}).get(id(room), 0.0)
        if RS.has_shape(room):
            # A bay's mouth and a chamfer's legs are no wall: the edge's pieces between
            # them (acs_room_shape.edge_spans); the features' own walls are drawn apart.
            pieces = [(e, _edge_line(e, rect)[1], _edge_line(e, rect)[2] + s0, _edge_line(e, rect)[2] + s1)
                      for e in edges for s0, s1 in RS.edge_spans(room, e)]
        else:
            pieces = [(e,) + _edge_line(e, rect)[1:] for e in edges]
        for edge, s0, s1 in spans:
            _, fixed, u0, _ = _edge_line(edge, rect)
            pieces.append((edge, fixed, u0 + s0, u0 + s1))
        for edge, fixed, u0, u1 in pieces:
            axis = _edge_line(edge, rect)[0]
            out.append({"category": category, "axis": axis, "fixed": snap(_fixed_dim(axis), fixed),
                        "u0": snap(axis, u0), "u1": snap(axis, u1), "base": base, "top": base + built,
                        "room": room.get("id"), "edge": edge, "basis": "DECLARED_ROOM_WALL"})
    return out


def _wall_runs(model: dict, rooms: list, snap: _Snap) -> list[tuple]:
    return _merge_runs(_wall_pieces(model, rooms, snap))


def _merge_runs(pieces: list[dict]) -> list[tuple]:
    runs = [(p["category"], p["axis"], p["fixed"], p["u0"], p["u1"]) for p in pieces]
    merged = []
    for key in sorted({(c, a, f) for c, a, f, _, _ in runs}):
        spans = sorted((u0, u1) for c, a, f, u0, u1 in runs if (c, a, f) == key and u1 - u0 > TOL)
        current = None
        for u0, u1 in spans:
            if current and u0 <= current[1] + TOL:
                current[1] = max(current[1], u1)
            else:
                if current:
                    merged.append(key + tuple(current))
                current = [u0, u1]
        if current:
            merged.append(key + tuple(current))
    return merged


# ---------------------------------------------------------------------------
# The building envelope (live QA 2026-11-29, E-4)
# ---------------------------------------------------------------------------
# A designer warehouse's rooms state no walls (``walls: "none"``, or the
# industrial default for an operational zone): open-plan zones inside one hall.
# Its sheets then drew no wall at all, and net area equalled axis area. An open
# plan has no internal walls, but the outline of the building is a wall. A room
# open to the air (``open_air``: porch, truck court ...; defined once in
# acs_geometry_contract and shared with the approved 3D and the designer import)
# has no envelope around it; a room that states its wall edges as a list keeps
# exactly the edges it states.
def _outside_covered(edge: str, fixed: float, other_rect) -> tuple | None:
    """The span of ``other_rect`` along a room edge when it covers the outside of
    that edge (a neighbour across the edge, or a room the edge lies within), else None."""
    ox, oz, ow, od = other_rect
    lo, hi, o0, o1 = (oz, oz + od, ox, ox + ow) if edge in ("N", "S") else (ox, ox + ow, oz, oz + od)
    if edge in ("S", "E"):  # the outside is the larger coordinate
        covers = lo <= fixed + TOL and hi > fixed + TOL
    else:
        covers = lo < fixed - TOL and hi >= fixed - TOL
    return (o0, o1) if covers else None


def _subtract(u0: float, u1: float, blocks: list) -> list:
    out, cursor = [], u0
    for b0, b1 in sorted(blocks):
        if b1 <= cursor + TOL:
            continue
        if b0 > cursor + TOL:
            out.append((cursor, min(b0, u1)))
        cursor = max(cursor, b1)
        if cursor >= u1 - TOL:
            break
    if cursor < u1 - TOL:
        out.append((cursor, u1))
    return [(a, b) for a, b in out if b - a > TOL]


# A hall's wall above a lower neighbour: no strip under 35 cm, and the floor between two
# storeys (a slab and what hangs under it) is no opening.
UPPER_WALL_MIN_M = 0.35
STOREY_GAP_M = 1.0


def _envelope_pieces(model: dict, level: dict, rooms: list, pieces: list, snap: _Snap,
                     offsets: dict | None = None) -> list[dict]:
    """Wall pieces on the building outline where no declared wall stands."""
    if level.get("kind") == "roof":
        return []
    default_h = model.get("wall_h") if _num(model.get("wall_h")) else 3.0
    inside = [r for r in rooms if not open_air(r)]
    out = []
    for room in inside:
        if isinstance(room.get("walls"), list):
            continue
        rect = room["rect"]
        height = _room_height(room, default_h)
        category = "cut" if height >= STD.CUT_PLANE_HEIGHT_M else "low"
        base = (offsets or {}).get(id(room), 0.0)
        for edge in EDGES:
            axis, fixed, u0, u1 = _edge_line(edge, rect)
            blocks = []
            for other in inside:
                if other is room:
                    continue
                # An edge is on the outline only where no indoor room lies across
                # it: neither a neighbour sharing it nor a room that contains it
                # (a local warehouse's zones inside its walled "envelope" room).
                span = _outside_covered(edge, fixed, other["rect"])
                if span is not None and span[1] > u0 + TOL and span[0] < u1 - TOL:
                    blocks.append(span)
            # Nor across its own bay's mouth or along a chamfer's legs: the feature walls them.
            blocks += [(u0 + a, u0 + b) for a, b in RS.feature_spans(room, edge)]
            spans = _subtract(u0, u1, blocks)
            if not spans:
                continue
            fixed = snap(_fixed_dim(axis), fixed)
            declared = [(p["u0"], p["u1"]) for p in pieces + out
                        if p["axis"] == axis and abs(p["fixed"] - fixed) <= TOL]
            for a, b in spans:
                for s0, s1 in _subtract(a, b, declared):
                    out.append({"category": category, "axis": axis, "fixed": fixed,
                                "u0": snap(axis, s0), "u1": snap(axis, s1), "base": base, "top": base + height,
                                "room": room.get("id"), "edge": edge, "basis": "ENVELOPE_OF_OPEN_PLAN"})
    return out


def upper_wall_pieces(model: dict, level: dict, rooms: list, offsets: dict | None = None) -> list[dict]:
    """The outside wall of an open-plan hall above the lower rooms that stand along it.

    The outline (_envelope_pieces) gives way to a neighbour across the edge, whose own
    wall stands there. Where that neighbour ends lower (offices, a cold room beside a
    10 m hall) the hall's wall goes on from the neighbour's roof to the hall's top; it
    stood open there until 2026-12-23. No plan cut passes it, so no sheet draws it: the
    3D and the IFC build it. Twin of ``upperWalls`` in public/app/core/room-dimensions.mjs."""
    if level.get("kind") == "roof":
        return []
    from acs_geometry_contract import level_elevation, wall_edges
    industrial = str((model.get("meta") or {}).get("type", "residential")).lower() in INDUSTRIAL_TYPES
    default_h = model.get("wall_h") if _num(model.get("wall_h")) else 3.0
    fh = model.get("floor_height") if _num(model.get("floor_height")) else 3.2
    inside = [r for r in rooms if not open_air(r)]
    halls = [r for r in inside if not isinstance(r.get("walls"), list) and not wall_edges(r, industrial)]
    if not halls:
        return []
    floor_y = level_elevation(level, fh)
    base_of = lambda room: (offsets or {}).get(id(room), 0.0)
    storeys, decks = [], []                      # (rect, bottom, top) and (rect, height), above this level
    for other in model.get("levels") or []:
        if other is level or not isinstance(other, dict) or other.get("index") == level.get("index"):
            continue
        at = level_elevation(other, fh) - floor_y
        for room in ((model.get("floors") or {}).get(other.get("template")) or {}).get("rooms") or []:
            rect = room.get("rect") if isinstance(room, dict) else None
            if not isinstance(rect, list) or len(rect) != 4 or not all(_num(v) for v in rect) or min(rect[2:]) <= 0:
                continue
            if other.get("kind") == "roof":
                decks.append((rect, at))
            elif not open_air(room):
                storeys.append((rect, at, at + _room_height(room, default_h)))
    out = []
    for room in halls:
        low = base_of(room)
        high = low + _room_height(room, default_h)
        for edge in EDGES:
            axis, fixed, u0, u1 = _edge_line(edge, room["rect"])
            def beside(rect):
                span = _outside_covered(edge, fixed, rect)
                if span is None:
                    return None
                span = (max(u0, span[0]), min(u1, span[1]))
                return span if span[1] - span[0] > TOL else None
            near = [(beside(o["rect"]), base_of(o) + _room_height(o, default_h)) for o in inside if o is not room]
            near = [(span, top) for span, top in near if span]
            if not any(top < high - UPPER_WALL_MIN_M for _, top in near):
                continue
            over = [(beside(rect), bottom, top) for rect, bottom, top in storeys if bottom < high and top > low]
            over = sorted(((span, bottom, top) for span, bottom, top in over if span), key=lambda row: row[1:])
            roofs = [(beside(rect), at) for rect, at in decks if low < at < high]
            roofs = [(span, at) for span, at in roofs if span]
            cuts = sorted({_q(v) for span, *_ in near + over + roofs for v in span})
            made = []
            for a, b in zip(cuts, cuts[1:]):
                mid = (a + b) / 2
                if b - a <= TOL:
                    continue
                here = [top for span, top in near if span[0] < mid < span[1]]
                if not here:
                    continue                     # the outline already walls the whole height
                gaps, at = [], max(here)
                for span, bottom, top in over:
                    if span[0] < mid < span[1]:
                        if bottom - at > STOREY_GAP_M:
                            gaps.append((at, bottom))
                        at = max(at, top)
                deck = [h for span, h in roofs if span[0] < mid < span[1] and at - TOL <= h <= at + STOREY_GAP_M]
                at = max(deck, default=at)
                if high - at > UPPER_WALL_MIN_M:
                    gaps.append((at, high))
                for base, top in gaps:
                    base, top = _q(base), _q(top)
                    last = next((p for p in made if (p["base"], p["top"]) == (base, top) and abs(p["u1"] - a) <= TOL), None)
                    if last:
                        last["u1"] = b
                    else:
                        made.append({"category": "cut", "axis": axis, "fixed": fixed, "u0": a, "u1": b, "base": base,
                                     "top": top, "room": room.get("id"), "edge": edge, "basis": "ENVELOPE_OF_OPEN_PLAN"})
            out.extend(made)
    return out


def _rect_of_run(axis: str, fixed: float, u0: float, u1: float, half: float) -> tuple:
    if axis == "x":
        return (u0, fixed - half, u1, fixed + half)
    return (fixed - half, u0, fixed + half, u1)


def _extended_rects(runs: list, half: float, category: str) -> list:
    """Wall rectangles, extended by half a thickness where they meet a perpendicular wall."""
    rects = []
    for cat, axis, fixed, u0, u1 in runs:
        if cat != category:
            continue
        ends = []
        for end in (u0, u1):
            meets = any(other_axis != axis and abs(other_fixed - end) <= TOL
                        and o0 - TOL <= fixed <= o1 + TOL
                        for _, other_axis, other_fixed, o0, o1 in runs)
            ends.append(half if meets else 0.0)
        rects.append(_rect_of_run(axis, fixed, u0 - ends[0], u1 + ends[1], half))
    return rects


def _grid(add: list, sub: list):
    xs = sorted({_q(v) for r in add + sub for v in (r[0], r[2])})
    zs = sorted({_q(v) for r in add + sub for v in (r[1], r[3])})
    xi = {v: i for i, v in enumerate(xs)}
    zi = {v: i for i, v in enumerate(zs)}
    cells = set()
    for rects, keep in ((add, True), (sub, False)):
        for r in rects:
            i0, i1 = xi[_q(r[0])], xi[_q(r[2])]
            j0, j1 = zi[_q(r[1])], zi[_q(r[3])]
            for i in range(i0, i1):
                for j in range(j0, j1):
                    if keep:
                        cells.add((i, j))
                    else:
                        cells.discard((i, j))
    return xs, zs, cells


def _loops(xs, zs, cells) -> list[list[list[float]]]:
    """Closed outlines of a cell set; outer loops clockwise on paper, holes opposite."""
    out: dict = {}

    def add(a, b):
        out.setdefault(a, []).append(b)

    for i, j in sorted(cells):
        if (i, j - 1) not in cells:
            add((i, j), (i + 1, j))
        if (i + 1, j) not in cells:
            add((i + 1, j), (i + 1, j + 1))
        if (i, j + 1) not in cells:
            add((i + 1, j + 1), (i, j + 1))
        if (i - 1, j) not in cells:
            add((i, j + 1), (i, j))
    loops = []
    while out:
        start = min(out)
        loop, current, heading = [start], start, None
        while True:
            options = out[current]
            choice = options[0]
            if heading is not None and len(options) > 1:
                preference = ((-heading[1], heading[0]), heading, (heading[1], -heading[0]))
                for want in preference:
                    hit = [o for o in options if (o[0] - current[0], o[1] - current[1]) == want]
                    if hit:
                        choice = hit[0]
                        break
            options.remove(choice)
            if not options:
                del out[current]
            heading = (choice[0] - current[0], choice[1] - current[1])
            current = choice
            if current == start:
                break
            loop.append(current)
        simple = []
        count = len(loop)
        for k, point in enumerate(loop):
            before, after = loop[k - 1], loop[(k + 1) % count]
            if (point[0] - before[0], point[1] - before[1]) != (after[0] - point[0], after[1] - point[1]):
                simple.append(point)
        loops.append([[xs[i], zs[j]] for i, j in (simple or loop)])
    return loops


def _cells_area(xs, zs, cells) -> float:
    return sum((xs[i + 1] - xs[i]) * (zs[j + 1] - zs[j]) for i, j in cells)


def _cells_bounds(xs, zs, cells):
    if not cells:
        return None
    i0 = min(i for i, _ in cells)
    i1 = max(i for i, _ in cells) + 1
    j0 = min(j for _, j in cells)
    j1 = max(j for _, j in cells) + 1
    return (xs[i0], zs[j0], xs[i1], zs[j1])


def _covered(runs: list, axis: str, fixed: float, u: float) -> bool:
    return any(a == axis and abs(f - fixed) <= TOL and u0 - TOL <= u <= u1 + TOL for _, a, f, u0, u1 in runs)


def _coverage_fraction(runs: list, axis: str, fixed: float, u0: float, u1: float) -> float:
    length = u1 - u0
    if length <= TOL:
        return 0.0
    spans = sorted((max(a0, u0), min(a1, u1)) for _, a, f, a0, a1 in runs
                   if a == axis and abs(f - fixed) <= TOL and a1 > u0 and a0 < u1)
    covered, cursor = 0.0, u0
    for s0, s1 in spans:
        s0 = max(s0, cursor)
        if s1 > s0:
            covered += s1 - s0
            cursor = s1
    return covered / length


def _uncovered_spans(runs: list, openings: list, axis: str, fixed: float, u0: float, u1: float) -> list:
    """Parts of a room edge with neither a wall nor an opening on it."""
    blocks = [(a0, a1) for _, a, f, a0, a1 in runs if a == axis and abs(f - fixed) <= TOL]
    blocks += [(o["a"], o["b"]) for o in openings if o["axis"] == axis and abs(o["fixed"] - fixed) <= TOL]
    out, cursor = [], u0
    for b0, b1 in sorted(blocks):
        if b1 <= cursor:
            continue
        if b0 > cursor + TOL and b0 < u1:
            out.append((cursor, min(b0, u1)))
        cursor = max(cursor, b1)
        if cursor >= u1:
            break
    if cursor < u1 - TOL:
        out.append((cursor, u1))
    return [(a, b) for a, b in out if b - a > TOL]


# ---------------------------------------------------------------------------
# Openings
# ---------------------------------------------------------------------------
def _room_rank(room: dict, industrial: bool) -> int:
    try:
        enclosed = bool(wall_edges(room, industrial))
    except ValueError:
        enclosed = True
    if not enclosed:
        return -1  # a wall-less space (porch) is exterior for swing purposes
    role = str(room.get("role") or "").lower()
    if role in CIRCULATION_ROLES:
        return 0
    if role in PRIVATE_ROLES or "bath" in role or "wc" in role:
        return 2
    return 1


def _adjacent(rooms: list, axis: str, fixed: float, a: float, b: float) -> dict:
    """Rooms on the + side (larger z or x) and - side of a wall line around [a, b]."""
    sides = {}
    mid = (a + b) / 2
    for room in rooms:
        x, z, w, d = room["rect"]
        lo_fixed, hi_fixed, s0, s1 = (z, z + d, x, x + w) if axis == "x" else (x, x + w, z, z + d)
        if not s0 - TOL <= mid <= s1 + TOL:
            continue
        if abs(lo_fixed - fixed) <= TOL and 1 not in sides:
            sides[1] = room
        elif abs(hi_fixed - fixed) <= TOL and -1 not in sides:
            sides[-1] = room
    return sides


def _point(axis: str, u: float, v: float) -> list:
    return [_q(u), _q(v)] if axis == "x" else [_q(v), _q(u)]


# Launch test 2026-12-02 (C-3): the clinic's designer named its outside door
# «مخرج الطوارئ», and the approved plan, PDF, SVG and DXF drew it as a plain door.
# An outside door named as an emergency exit (or of kind exit / emergency_exit /
# fire_exit, the warehouse's escape doors) is labelled «مخرج طوارئ» outside it.
EXIT_LABEL = "مخرج طوارئ"
_EXIT_NAME = re.compile(r"طوارئ|طوارىء|emergency|fire\s*exit|escape", re.I)
EXIT_KINDS = frozenset({"exit", "emergency_exit", "fire_exit"})


def is_emergency_exit(door) -> bool:
    """A door named as an emergency exit, or of an exit kind."""
    if not isinstance(door, dict):
        return False
    name = door.get("name")
    return (isinstance(name, str) and bool(_EXIT_NAME.search(name))) \
        or str(door.get("kind") or "").strip().lower() in EXIT_KINDS


# The kinds of door drawn without a hinged leaf (architect's audit 2026-12-23: a
# factory's 5.0 m roller door was drawn as two 2.5 m hinged leaves). What the record's
# kind or type says is read in full; its name only for words of the leaf itself, since
# «باب الكراج» may be the hinged door that leads to the garage.
ROLLER_KIND = re.compile(r"garage|overhead|roller|rolling|shutter|sectional|dock|high_speed|كراج|جراج|قراج|شتر|رول")
ROLLER_NAME = re.compile(r"roller|rolling|shutter|sectional|overhead|(?<!\w)(?:ال)?(?:رول|شتر)")
SLIDING_WORDS = re.compile(r"slid|pocket|(?<!\w)(?:ال)?(?:منزلق|سحاب|جرار)")
SLIDING_PANEL_M = 0.04        # a sliding panel's thickness as drawn
SLIDING_LAP_M = 0.1           # the two panels overlap by this much in the middle
SWEEP_TOL_M = 0.02            # two door sweeps that meet by less only touch


def leaf_style(door) -> str:
    """"roller", "sliding" or "hinged": how a door record that has a leaf opens."""
    kind = " ".join(door[k] for k in ("kind", "type") if isinstance(door.get(k), str)).lower()
    name = " ".join(door[k] for k in ("name", "label") if isinstance(door.get(k), str)).lower()
    if ROLLER_KIND.search(kind) or ROLLER_NAME.search(name):
        return "roller"
    return "sliding" if SLIDING_WORDS.search(kind + " " + name) else "hinged"


def exit_outward(rooms: list, axis: str, fixed: float, a: float, b: float, door) -> int | None:
    """The side (+1 or -1 across the wall) an emergency exit to the outside opens to,
    outward; None for any other door. An outside door has a room on one side only."""
    if not is_emergency_exit(door):
        return None
    sides = _adjacent(rooms, axis, fixed, a, b)
    return -next(iter(sides)) if len(sides) == 1 else None


def _hinged_leaves(axis: str, a: float, b: float, face: float, sign: int, hinge_low: bool) -> list:
    """The drawn leaf of a hinged door over [a, b], or its two leaves at
    DOUBLE_LEAF_MIN_WIDTH_M and above, open on the ``sign`` side of the wall."""
    width = b - a
    if width >= STD.DOUBLE_LEAF_MIN_WIDTH_M - 1e-9:
        spans = ((a, (a + b) / 2), (b, (a + b) / 2))
    else:
        spans = ((a, b),) if hinge_low else ((b, a),)
    return [{"hinge": _point(axis, hinge, face), "closed": _point(axis, latch, face),
             "open": _point(axis, hinge, face + sign * abs(latch - hinge)), "radius": _q(abs(latch - hinge))}
            for hinge, latch in spans]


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


def _free_crossing_leaves(doors: list, swings: list) -> None:
    """Two doors of one room whose leaves cross (architect's audit 2026-12-23: the two
    doors of a pantry): one of them is hinged on its other jamb, else opens into the
    room across its wall, when that crosses no other leaf. An emergency exit keeps
    opening outward, and no door is turned into a corridor or an open space. Two
    records of one opening (the same wall, over each other) are left as they are."""
    def middle(door):
        along = (door["a"] + door["b"]) / 2
        return (along, door["fixed"]) if door["axis"] == "x" else (door["fixed"], along)

    middles = [middle(door) for door in doors]

    def near(p, q):
        """A leaf reaches at most its door's width past the opening's end."""
        reach = 1.5 * (doors[p]["b"] - doors[p]["a"] + doors[q]["b"] - doors[q]["a"]) + 0.5
        return abs(middles[p][0] - middles[q][0]) <= reach and abs(middles[p][1] - middles[q][1]) <= reach

    def meets(index, leaves):
        mine = [_sweep(leaf) for leaf in leaves]
        return [k for k, door in enumerate(doors) if k != index and near(k, index) and not same_opening(door, doors[index])
                and any(_sweeps_meet(m, _sweep(leaf)) for m in mine for leaf in door["leaves"])]

    def same_opening(p, q):
        return p["axis"] == q["axis"] and p["fixed"] == q["fixed"] and min(p["b"], q["b"]) - max(p["a"], q["a"]) > TOL

    for first in range(len(doors)):
        for second in meets(first, doors[first]["leaves"]) if doors[first]["leaves"] else []:
            if second < first or doors[first]["swing_room"] != doors[second]["swing_room"]:
                continue
            turned = [(k, option) for step in (0, 1) for k in (second, first) for option in swings[k][step]]
            for k, (leaves, room_id) in turned:
                if not meets(k, leaves):
                    doors[k].update(leaves=leaves, swing_room=room_id)
                    break


def _openings(model: dict, rooms: list, runs: list, snap: _Snap, t: float, element_ids: dict, level: dict,
              extras: dict | None = None):
    """Doors, windows and docks as drawn. ``extras`` (optional) receives, in the
    same order, the stated heights and sills the IFC exporter needs."""
    industrial = str((model.get("meta") or {}).get("type", "residential")).lower() in INDUSTRIAL_TYPES
    records = {"doors": [], "windows": []}
    docks = []
    for room in rooms:
        rect = room["rect"]
        for collection in ("doors", "windows"):
            for index, item in enumerate(room.get(collection) or []):
                if (not isinstance(item, dict) or item.get("edge") not in EDGES
                        or not _num(item.get("offset")) or not _num(item.get("width")) or item["width"] <= 0):
                    continue
                axis, fixed, _, _ = _edge_line(item["edge"], rect)
                uc = _q(_opening_u(item["edge"], rect, item["offset"]))
                records[collection].append({
                    "axis": axis, "fixed": snap(_fixed_dim(axis), fixed), "uc": uc, "w": float(item["width"]),
                    "room": room, "index": index, "item": item,
                    "source_id": element_ids.get((room["id"], collection, item.get("id"))),
                })
        for dock in room.get("docks") or []:
            if not isinstance(dock, dict) or dock.get("edge") not in EDGES:
                continue
            if not all(_num(dock.get(k)) for k in ("offset", "width", "pitch")) or type(dock.get("count")) is not int:
                continue
            axis, fixed, _, _ = _edge_line(dock["edge"], rect)
            for i in range(max(1, min(dock["count"], 24))):
                uc = _opening_u(dock["edge"], rect, dock["offset"] + dock["pitch"] * i)
                half = dock["width"] / 2
                docks.append({"kind": "overhead", "axis": axis, "fixed": snap(_fixed_dim(axis), fixed),
                              "a": _q(uc - half), "b": _q(uc + half), "width": _q(dock["width"]),
                              "source_ids": [s for s in [element_ids.get((room["id"], "docks", dock.get("id")))] if s]})
                if extras is not None:
                    extras.setdefault("docks", []).append({
                        "room": room.get("id"), "id": "%s_%d" % (dock.get("id") or "dock", i),
                        "height": float(dock["height"]) if _num(dock.get("height")) else None, "sill": 0.0})

    def grouped(collection):
        rows = sorted(records[collection], key=lambda r: (r["axis"], r["fixed"], r["uc"], r["room"]["id"], r["index"]))
        groups = []
        for row in rows:
            last = groups[-1] if groups else None
            if (last and last["axis"] == row["axis"] and last["fixed"] == row["fixed"]
                    and abs(last["uc"] - row["uc"]) <= TOL and abs(last["w"] - row["w"]) <= TOL):
                last["records"].append(row)
            else:
                groups.append({"axis": row["axis"], "fixed": row["fixed"], "uc": row["uc"],
                               "w": row["w"], "records": [row]})
        return groups

    doors, swings = [], []
    for group in grouped("doors"):
        axis, fixed, uc, width = group["axis"], group["fixed"], group["uc"], group["w"]
        a, b = _q(uc - width / 2), _q(uc + width / 2)
        thick = t if _covered(runs, axis, fixed, uc) else 0.0
        sides = _adjacent(rooms, axis, fixed, a, b)
        hosts = [r["room"] for r in group["records"]]
        if not sides:
            sides = {1: hosts[0]}
        ranked = sorted(sides.items(), key=lambda kv: (-_room_rank(kv[1], industrial),
                                                       kv[1]["rect"][2] * kv[1]["rect"][3], kv[1]["id"]))
        sign, swing_room = ranked[0]
        # An emergency exit to the outside opens outward, the way people leave (good
        # practice; architect's audit 2026-12-23: 16 of 16 were drawn opening inward).
        escape = next((v for v in (exit_outward(rooms, axis, fixed, a, b, r["item"]) for r in group["records"])
                       if v is not None), None)
        if escape is not None:
            sign = escape
        sx, sz, sw, sd = swing_room["rect"]
        span0, span1 = (sx, sx + sw) if axis == "x" else (sz, sz + sd)
        hinge_low = (a - span0) <= (span1 - b)
        # An opening without a leaf (acs_geometry_contract.open_passage): the wall
        # gap and its head, no leaf and no swing (owner journey J3-3).
        passage = all(open_passage(r["item"], industrial) for r in group["records"])
        style = next((v for v in (leaf_style(r["item"]) for r in group["records"]) if v != "hinged"), "hinged")
        hinged = not passage and style == "hinged"
        leaves = _hinged_leaves(axis, a, b, fixed + sign * thick / 2, sign, hinge_low) if hinged else []
        # The other ways it may open when its leaf crosses another's: its other jamb,
        # then the room across the wall, when that is a room doors open into.
        other = [[], []]
        if hinged and escape is None:
            if len(leaves) == 1:
                other[0].append((_hinged_leaves(axis, a, b, fixed + sign * thick / 2, sign, not hinge_low),
                                 swing_room["id"]))
            for side, room in ranked[1:]:
                x, z, w, d = room["rect"]
                u0, u1, deep = (x, x + w, d) if axis == "x" else (z, z + d, w)
                if (_room_rank(room, industrial) > 0 and str(room.get("role") or "").lower() not in STAIR_ROLES
                        and u0 <= a + TOL and b <= u1 + TOL and deep - thick >= max(v["radius"] for v in leaves)):
                    other[1] += [(_hinged_leaves(axis, a, b, fixed + side * thick / 2, side, low), room["id"])
                                 for low in ((hinge_low, not hinge_low) if len(leaves) == 1 else (hinge_low,))]
        swings.append(other)
        if extras is not None:
            heights = [r["item"]["height"] for r in group["records"] if _num(r["item"].get("height"))]
            extras.setdefault("doors", []).append({
                "room": hosts[0].get("id"), "id": group["records"][0]["item"].get("id"),
                "height": max(heights) if heights else None, "sill": 0.0,
                "glass": any(r["item"].get("material") == "glass" for r in group["records"])})
            if passage:
                extras["doors"][-1]["passage"] = True
        doors.append({
            "kind": "opening" if passage else style if not hinged else "double" if len(leaves) == 2 else "single",
            "axis": axis, "fixed": fixed,
            "a": a, "b": b, "width": _q(width), "wall_thickness": _q(thick), "leaves": leaves,
            "swing_room": swing_room["id"] if hinged and escape is None else None,
            "swing_basis": None if not hinged else "DRAFTING_DEFAULT" if escape is None else "EXIT_OUTWARD",
            "glass": any(r["item"].get("material") == "glass" for r in group["records"]),
            "rooms": sorted({r["room"]["id"] for r in group["records"]}),
            "source_ids": sorted({r["source_id"] for r in group["records"] if r["source_id"]}),
        })
        if escape is not None:
            doors[-1]["exit_label"] = EXIT_LABEL
            doors[-1]["outward"] = escape
    _free_crossing_leaves(doors, swings)
    windows = []
    for group in grouped("windows"):
        axis, fixed, uc, width = group["axis"], group["fixed"], group["uc"], group["w"]
        if extras is not None:
            item = group["records"][0]["item"]
            extras.setdefault("windows", []).append({
                "room": group["records"][0]["room"].get("id"), "id": item.get("id"),
                "height": float(item["height"]) if _num(item.get("height")) else None,
                "sill": float(item["sill"]) if _num(item.get("sill")) else None})
        windows.append({
            "axis": axis, "fixed": fixed, "a": _q(uc - width / 2), "b": _q(uc + width / 2),
            "width": _q(width), "wall_thickness": _q(t if _covered(runs, axis, fixed, uc) else 0.0),
            "rooms": sorted({r["room"]["id"] for r in group["records"]}),
            "source_ids": sorted({r["source_id"] for r in group["records"] if r["source_id"]}),
        })
    for dock in docks:
        dock["wall_thickness"] = _q(t if _covered(runs, dock["axis"], dock["fixed"], (dock["a"] + dock["b"]) / 2) else 0.0)
    return doors, windows, docks


# ---------------------------------------------------------------------------
# Stairs and lifts
# ---------------------------------------------------------------------------
def _stairs(model: dict, level: dict, rooms: list, generic: list | None = None,
            objects: dict | None = None) -> tuple[list, list]:
    """Stairs of the explicit U-stair contract. A stair object without a declared
    ``form`` (the 3D's plain straight-run stair) is handed to ``generic``. ``objects``
    (optional) receives (room, object) of each drawn item, by the item's id()."""
    import acs_stairs
    index = level["index"]
    found, skipped, seen = [], [], set()
    sources = [(level["template"], rooms, True)]
    for other in model.get("levels") or []:
        template = other.get("template") if isinstance(other, dict) else None
        if template != level["template"] and isinstance(model["floors"].get(template), dict):
            sources.append((template, model["floors"][template].get("rooms") or [], False))
    for template, source_rooms, own in sources:
        for room in source_rooms:
            for obj in room.get("objects") or []:
                if own and generic is not None and _plain_stair_object(obj):
                    generic.append((room, obj))
                    continue
                if not isinstance(obj, dict) or obj.get("kind") != "stairs":
                    continue
                key = (template, room.get("id"), obj.get("id"))
                if key in seen:
                    continue
                stair = obj.get("stair") if isinstance(obj.get("stair"), dict) else {}
                source_level, target_level = stair.get("source_level_index"), stair.get("target_level_index")
                role = "up" if own and source_level == index else ("down" if target_level == index else None)
                if role is None and not own:
                    continue
                seen.add(key)
                try:
                    acs_stairs.resolve_stair_geometry(obj)
                except ValueError:
                    skipped.append({"room_id": room.get("id"), "object_id": obj.get("id"), "reason": "STAIR_GEOMETRY_NOT_DRAWABLE"})
                    continue
                found.append((room, obj, role or "none", own))
    stairs = []
    footprints = {}
    for room, obj, role, own in found:
        s = obj["stair"]
        fw, gap, tread, entry, mid = (float(s[k]) for k in ("flight_width_m", "gap_m", "tread_m", "entry_landing_m", "mid_landing_m"))
        n = s["risers_per_flight"]
        width, depth = 2 * fw + gap, entry + (n - 1) * tread + mid
        start, run = -depth / 2 + entry, (n - 1) * tread
        rise = (s["target_elevation_m"] - s["source_elevation_m"]) / (2 * n)
        turns = int(obj["rot"] / 90) % 4
        ox, oz = room["rect"][0] + obj["x"], room["rect"][1] + obj["z"]

        def world(a, b, turns=turns, ox=ox, oz=oz):
            ta, tb = ((a, b), (-b, a), (-a, -b), (b, -a))[turns]
            return [_q(ox + ta), _q(oz + tb)]

        x1, x2 = -(fw + gap) / 2, (fw + gap) / 2
        cut = min(n - 1, max(1, int(math.ceil(STD.CUT_PLANE_HEIGHT_M / rise)))) if rise > 0 else n - 1
        solid, overhead = [], []
        for k in range(n):
            zline = start + k * tread
            for side_x0, side_x1, flight in ((-width / 2, -gap / 2, 1), (gap / 2, width / 2, 2)):
                above = flight == 2 or k > cut
                (overhead if (role == "up" and above) else solid).append([world(side_x0, zline), world(side_x1, zline)])
        for xa in (-width / 2, -gap / 2, gap / 2, width / 2):
            lower = [world(xa, start), world(xa, start + min(run, (cut + 0.5) * tread))]
            upper = [world(xa, start + min(run, (cut + 0.5) * tread)), world(xa, start + run)]
            if xa < 0 and role == "up":
                solid.append(lower)
                overhead.append(upper)
            elif role == "up":
                overhead.append([world(xa, start), world(xa, start + run)])
            else:
                solid.append([world(xa, start), world(xa, start + run)])
        landing = [[world(-width / 2, start + run), world(width / 2, start + run)],
                   [world(-width / 2, depth / 2), world(width / 2, depth / 2)],
                   [world(-width / 2, start + run), world(-width / 2, depth / 2)],
                   [world(width / 2, start + run), world(width / 2, depth / 2)]]
        (overhead if role == "up" else solid).extend(landing)
        mid_z = start + run + mid * 0.2
        item = {"object_id": obj.get("id"), "room_id": room.get("id"), "role": role, "own": own,
                # The tag sits in the lower part of the mid-landing; arrows turn in its upper part.
                "landing_center": world(0.0, start + run + mid * 0.62),
                "landing_size": [_q(width), _q(mid * 0.7)] if turns % 2 == 0 else [_q(mid * 0.7), _q(width)],
                "risers_per_flight": n, "tread_m": _q(tread), "riser_m": _q(rise),
                "solid": solid, "overhead": overhead, "break": None, "arrows": []}
        if role == "up":
            zc = start + (cut + 0.5) * tread
            item["break"] = [world(-width / 2 - 0.05, zc + 0.6 * tread), world(-gap / 2 + 0.05, zc - 0.6 * tread)]
        footprints.setdefault(tuple(world(0, 0)), []).append(item)
        item["_path"] = {
            "up_full": [world(x1, start), world(x1, mid_z), world(x2, mid_z), world(x2, start)],
            "up_flight": [world(x1, start), world(x1, start + (cut + 0.5) * tread)],
            "down_full": [world(x2, start), world(x2, mid_z), world(x1, mid_z), world(x1, start)],
            "down_flight": [world(x2, start), world(x2, start + run - 0.1 * tread)],
            "label_up": world(x1, start - entry / 2),
            "label_down": world(x2, start - entry / 2),
        }
        stairs.append(item)
        if objects is not None:
            objects[id(item)] = (room, obj)
    for items in footprints.values():
        roles = {i["role"] for i in items}
        for item in items:
            path = item.pop("_path")
            if item["role"] == "up":
                if "down" in roles:  # stacked core: the flight below the cut is seen solid
                    item["solid"].extend(item["overhead"])
                    item["overhead"] = []
                item["arrows"].append({"kind": "up", "points": path["up_flight" if "down" in roles else "up_full"],
                                       "label": "صعود", "label_at": path["label_up"]})
            elif item["role"] == "down":
                item["arrows"].append({"kind": "down", "points": path["down_flight" if "up" in roles else "down_full"],
                                       "label": "نزول", "label_at": path["label_down"]})
    return stairs, skipped


# ---------------------------------------------------------------------------
# Stair rooms and plain stair objects (live QA 2026-11-29, E-4)
# ---------------------------------------------------------------------------
# A designer building's stairs are stair rooms (role "stairs", the same core_id
# and rectangle on every floor they serve), sometimes with the designer's own
# figures under "stair" (risers, tread, flight width, the floor-landing end);
# every sheet drew none of them. A stair room is drawn on every level it serves
# as a U (dog-leg) stair fitted inside its walls: two flights beside each other,
# the half landing at the far end, treads, the 1.2 m cut with its break line, the
# up/down arrows and labels. Figures the room states are used as stated; any
# other comes from acs_drafting_standards and is disclosed as a drafting default.
# A plain stair object (kind "stairs" without the U-stair contract) is the 3D's
# straight-run stair: drawn as the compiler builds it (h/0.17 steps rounded up).
STAIR_ROLES = frozenset({"stairs", "stair"})
STAIR_ROOM_GAP_M = 0.1       # the well between the flights when the room states none
STAIR_ROOM_MIN_TREAD_M = 0.12
# The floor landing kept at the foot of the stair (acs_stairs.CODE_MIN_ENTRY_M, the
# entry strip of ACS's own code-minimum stair): the comfortable stair is drawn only
# when it leaves this much floor, else the code stair (FE-1, 2026-12-08).
STAIR_ROOM_FLOOR_LANDING_M = 0.85


def _plain_stair_object(obj) -> bool:
    if not isinstance(obj, dict) or "form" in obj or "stair_provenance" in obj:
        return False
    import acs_object_library as L
    return L.obj_kind(obj) == "stairs"


def _residential(model: dict) -> bool:
    # Word by word (review 2026-12-01 #4): «warehouse» contains «house», so a
    # warehouse's stairs were drawn at the dwelling limits (riser 0.190, tread 0.254).
    return STD.residential_type((model.get("meta") or {}).get("type", "residential"))


def _elevations(model: dict) -> list:
    """(elevation, level) for every level, lowest first; levels without one are skipped."""
    from acs_geometry_contract import level_elevation
    fh = model.get("floor_height") if _num(model.get("floor_height")) else 3.2
    out = []
    for lv in model.get("levels") or []:
        try:
            out.append((level_elevation(lv, fh), lv))
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda row: (row[0], row[1].get("index", 0)))


def _same_core(room: dict, other) -> bool:
    if not isinstance(other, dict) or str(other.get("role") or "").lower() not in STAIR_ROLES:
        return False
    if room.get("core_id") and other.get("core_id"):
        return other.get("core_id") == room.get("core_id")
    a, b = room.get("rect"), other.get("rect")
    return (isinstance(b, list) and len(b) == 4 and all(_num(v) for v in b)
            and all(abs(float(p) - float(q)) <= 0.01 for p, q in zip(a, b)))


def stair_room_links(model: dict, level: dict, room: dict) -> dict:
    """The floors a stair room serves from ``level``: the adjacent levels (by
    elevation) whose plan holds the same stair core. Elevations are each room's
    own finished floor (split levels included)."""
    from acs_geometry_contract import room_floor_offset
    fh = model.get("floor_height") if _num(model.get("floor_height")) else 3.2
    # A roof level without this core is passed over: a lower roof (acs_roof, launch
    # test W-4) between two floors of a building never cuts its stairs.
    rows = [(e, lv) for e, lv in _elevations(model)
            if lv is level or lv.get("kind") != "roof"
            or any(_same_core(room, r) for r in (model["floors"].get(lv.get("template")) or {}).get("rooms") or [])]
    position = next((i for i, (_, lv) in enumerate(rows) if lv is level or lv.get("index") == level.get("index")), None)
    out = {"above": None, "below": None}
    if position is None:
        return out
    here = rows[position][0] + room_floor_offset(room, rows[position][0], fh)[0]
    for key, step in (("above", 1), ("below", -1)):
        k = position + step
        if not 0 <= k < len(rows):
            continue
        elevation, other = rows[k]
        floor = model["floors"].get(other.get("template")) or {}
        mate = next((r for r in floor.get("rooms") or [] if _same_core(room, r)), None)
        if mate is not None:
            floor_at = elevation + room_floor_offset(mate, elevation, fh)[0]
            out[key] = {"level_index": other.get("index"), "room_id": mate.get("id"),
                        "rise_m": _q(abs(floor_at - here))}
    out["floor_m"] = _q(here)
    return out


def _stated(stair: dict, *keys):
    for key in keys:
        value = stair.get(key)
        if _num(value) and value > 0:
            return float(value)
    return None


def _entry_end(room: dict, along_x: bool, stair: dict) -> str:
    ends = ("W", "E") if along_x else ("N", "S")
    stated = stair.get("floor_landing_end")
    if stated in ends:
        return stated
    x, z, w, d = room["rect"]
    for door in room.get("doors") or []:
        if not isinstance(door, dict) or door.get("edge") not in EDGES or not _num(door.get("offset")):
            continue
        if door["edge"] in ends:
            return door["edge"]
        # A door on a long side: the end nearer the door is the floor landing.
        length = w if along_x else d
        return ends[0] if door["offset"] <= length / 2 else ends[1]
    return ends[0]


def _shared_stair(model: dict, room: dict) -> bool:
    """A stair room several dwellings share, by the plan's own units and type
    (acs_stairs.serves_several_dwellings: never the brief, so every sheet, export
    and review of one plan draws one stair)."""
    from acs_stairs import serves_several_dwellings
    return serves_several_dwellings(model, room)


def _stair_width_wanted(model: dict, room: dict, kind: str) -> float:
    """The width an unstated flight and its landings are drawn for where the room has it."""
    return float(STD.MAIN_STAIR_WIDTH_MIN_M["shared"]["value"] if _shared_stair(model, room)
                 else STD.STAIR_COMFORT[kind]["flight_width_m"]["value"])


def stair_steps(rise: float, kind: str, shared: bool) -> list:
    """The (risers, tread) an unstated stair may be drawn with, most comfortable first:
    STD.comfortable_stair, then the code limits (the shortest run). A stair several
    dwellings share tries the steps of a common stair (the «general» row) between the
    two, before the steeper ones the code keeps for inside one dwelling."""
    code = STD.STAIR[kind]
    rows = [STD.comfortable_stair(rise, kind)[::2]]
    if shared and kind != "general":
        rows.append(STD.comfortable_stair(rise, "general")[::2])
    rows.append((max(2, int(math.ceil(rise / code["riser_max_m"]["value"] - 1e-9))), code["tread_min_m"]["value"]))
    return rows


def fit_room_stair(length: float, span: float, profiles: list, wanted: float, least: float, doors: tuple = ()) -> tuple:
    """(risers, tread, flight width) of the U stair drawn in a room that states no flight
    width. Architect's audit 2026-12-23: the flights took the room's whole width and the
    floor landing what was left, so a 5.0 x 3.0 m villa stair had 1.45 m flights over a
    0.98 m landing, and the review reported ACS's own drawing (STAIR_MAIN_WIDTH). The
    flight is now at most half of what the steps leave of the room's length, so flight,
    floor landing and half landing are as equal and as wide as the room allows, never
    under the code width ``least``. The first steps that give ``wanted`` (or all the
    room's width) are drawn; when none does, those that leave the widest.

    ``doors``: how far from the stair's foot each door in its side walls reaches. A door
    onto the steps cannot be approved, so among the stairs of the width wanted, one that
    keeps every door on the floor landing comes first, with a narrower half landing where
    that gives the door its floor. The width wanted is never given up for a door: the
    review then says to move the door."""
    widest = (span - STAIR_ROOM_GAP_M) / 2
    best = None
    for risers, tread in profiles:
        run = ((risers + 1) // 2 - 1) * tread
        for reach in (0.0, *sorted(doors)):
            share = min((length - run) / 2, length * 0.4, length - run - reach)
            if reach and share < least - TOL / 2:
                break
            # A width the length limits is drawn to the centimetre below it.
            width = widest if widest <= share + TOL / 2 else math.floor(share * 100 + 1e-6) / 100
            width = min(widest, max(width, least))
            mid = min(width, length * 0.4)
            entry = length - mid - run
            smallest = min(width, mid, entry)
            enough = smallest >= min(wanted, widest) - TOL
            kept = sum(1 for d in doors if d <= entry + TOL) if enough else 0
            rank = (smallest >= least - TOL, kept, enough)
            if best is None or rank > best[0] or (rank == best[0] and not enough and smallest > best[1] + TOL):
                best = (rank, smallest, (risers, tread, width))
        if best[0] == (True, len(doors), True):
            break
    return best[2]


def _door_reaches(room: dict, clear: tuple, along_x: bool, end: str) -> tuple:
    """How far from the stair's foot each door in the room's side walls reaches, less the
    overlap the review allows (acs_life_safety._door_onto)."""
    from acs_life_safety import DOOR_OVERLAP_M, _door_frames
    frame = {"clear": clear, "along_x": along_x, "end": end}
    return tuple(u1 - DOOR_OVERLAP_M for _, side, _, u1 in _door_frames(room, frame) if side in ("v0", "v1"))


def _room_stair(model: dict, level: dict, room: dict, clear: tuple, links: dict) -> tuple[dict | None, str | None]:
    """One U stair fitted in a stair room's clear rectangle, or (None, reason)."""
    stair = room.get("stair") if isinstance(room.get("stair"), dict) else {}
    x0, z0, x1, z1 = clear
    along_x = (x1 - x0) >= (z1 - z0)
    if abs((x1 - x0) - (z1 - z0)) <= TOL:
        # A square room runs its flights away from its door (or the floor landing it
        # states), so the door opens onto the floor landing, not onto the treads (FE-1).
        end = stair.get("floor_landing_end")
        if end not in EDGES:
            end = next((door["edge"] for door in room.get("doors") or [] if isinstance(door, dict)
                        and door.get("edge") in EDGES and _num(door.get("offset"))), None)
        along_x = end not in ("N", "S")
    length, span = (x1 - x0, z1 - z0) if along_x else (z1 - z0, x1 - x0)
    if span < 0.6 or length < 1.2:
        return None, "STAIR_ROOM_TOO_SMALL"
    above, below = links.get("above"), links.get("below")
    role = "both" if above and below else "up" if above else "down" if below else "none"
    fh = model.get("floor_height") if _num(model.get("floor_height")) else 3.2
    rise = (above or below or {}).get("rise_m") or fh
    kind = "dwelling" if _residential(model) else "general"
    defaults = []
    fw = _stated(stair, "flight_w", "flight_width_m", "flight_width")
    fitted = []
    if fw is not None and 2 * fw > span + TOL:
        fw = span / 2
        fitted.append("flight_width_m")
    stated_risers = stair.get("risers") if type(stair.get("risers")) is int and 2 <= stair["risers"] <= 80 else None
    stated_tread = _stated(stair, "tread_m", "tread")
    profiles = [(stated_risers or r, stated_tread or t) for r, t in stair_steps(rise, kind, _shared_stair(model, room))]
    if fw is None:
        defaults.append("flight_width_m")
        risers, tread, fw = fit_room_stair(length, span, profiles, _stair_width_wanted(model, room, kind),
                                           STD.STAIR[kind]["width_min_m"]["value"],
                                           _door_reaches(room, clear, along_x, _entry_end(room, along_x, stair)))
        mid = min(fw, length * 0.4)
    else:
        # A stated flight is drawn as stated: the comfortable steps when they leave the
        # floor landing at the foot of the stair, else the code steps, the shorter run (FE-1).
        mid = min(fw, length * 0.4)
        risers, tread = profiles[0]
        if ((risers + 1) // 2 - 1) * tread > length - mid - STAIR_ROOM_FLOOR_LANDING_M + TOL:
            risers, tread = profiles[-1]
    gap = max(0.0, span - 2 * fw)
    landing = length - mid
    if stated_risers is None:
        defaults.append("risers")
    if stated_tread is None:
        defaults.append("tread_m")
    defaults.sort(key=("risers", "tread_m", "flight_width_m").index)
    n1 = (risers + 1) // 2
    n2 = risers - n1
    t1, t2 = n1 - 1, max(n2 - 1, 0)
    if t1 * tread > landing + TOL:
        tread = landing / t1 if t1 else tread
        fitted.append("tread_m")
    if tread < STAIR_ROOM_MIN_TREAD_M:
        return None, "STAIR_ROOM_TOO_SMALL"
    entry = max(0.0, landing - t1 * tread)
    end = _entry_end(room, along_x, stair)

    def world(u, v):
        if along_x:
            return [_q(x0 + u), _q(z0 + v)] if end == "W" else [_q(x1 - u), _q(z1 - v)]
        return [_q(x0 + v), _q(z0 + u)] if end == "N" else [_q(x1 - v), _q(z1 - u)]

    riser = rise / risers
    cut = min(t1, max(1, int(math.ceil(STD.CUT_PLANE_HEIGHT_M / riser)))) if riser > 0 else t1
    a0 = landing - t1 * tread           # first riser of the flight up from this floor
    b0 = landing - t2 * tread           # first riser of the flight that returns to it
    up = role in ("up", "both")
    u_cut = a0 + (cut + 0.5) * tread
    solid, overhead = [], []

    def put(segment, above_cut):
        (overhead if (above_cut and role == "up") else solid).append(segment)

    for k in range(t1 + 1):              # flight A: v in [0, fw]
        u = a0 + k * tread
        put([world(u, 0.0), world(u, fw)], up and k > cut)
    for k in range(t2 + 1):              # flight B: v in [span - fw, span]
        u = b0 + k * tread
        put([world(u, span - fw), world(u, span)], up)
    for v in (0.0, fw):
        if up and u_cut < landing - TOL:
            put([world(a0, v), world(u_cut, v)], False)
            put([world(u_cut, v), world(landing, v)], True)
        else:
            put([world(a0, v), world(landing, v)], False)
    for v in (span - fw, span):
        put([world(b0, v), world(landing, v)], up)
    put([world(landing, 0.0), world(landing, span)], up)
    va, vb = fw / 2, span - fw / 2
    mid_u = landing + mid * 0.2
    label_u = a0 - entry / 2 if entry > 0.3 else a0 - 0.25
    item = {"object_id": None, "room_id": room.get("id"), "role": role, "own": True,
            "basis": "STAIR_ROOM", "core_id": room.get("core_id"),
            "landing_center": world(landing + mid * 0.62, span / 2),
            "landing_size": [_q(mid * 0.7), _q(span)] if along_x else [_q(span), _q(mid * 0.7)],
            "risers_total": risers, "risers_per_flight": n1, "tread_m": _q(tread), "riser_m": _q(riser),
            "flight_width_m": _q(fw), "rise_m": _q(rise), "floor_landing_end": end,
            "stated": sorted({"risers", "tread_m", "flight_width_m"} - set(defaults)),
            "drafting_defaults": defaults, "fitted": fitted,
            "connects": {k: (links.get(k) or {}).get("level_index") for k in ("above", "below")},
            "solid": solid, "overhead": overhead, "break": None, "arrows": []}
    if up:
        item["break"] = [world(u_cut + 0.6 * tread, -0.05), world(u_cut - 0.6 * tread, fw + 0.05)]
    if role == "up":
        item["arrows"].append({"kind": "up", "points": [world(a0, va), world(mid_u, va), world(mid_u, vb), world(b0, vb)],
                               "label": "صعود", "label_at": world(label_u, va)})
    elif role == "down":
        item["arrows"].append({"kind": "down", "points": [world(b0, vb), world(mid_u, vb), world(mid_u, va), world(a0, va)],
                               "label": "نزول", "label_at": world(label_u, vb)})
    elif role == "both":
        item["arrows"].append({"kind": "up", "points": [world(a0, va), world(u_cut, va)],
                               "label": "صعود", "label_at": world(label_u, va)})
        item["arrows"].append({"kind": "down", "points": [world(b0, vb), world(landing - 0.1 * tread, vb)],
                               "label": "نزول", "label_at": world(label_u, vb)})
    # Local frame for the IFC exporter: flights start at a0/b0 and meet the landing.
    item["frame"] = {"along_x": along_x, "end": end, "clear": [_q(v) for v in clear], "length": _q(length),
                      "span": _q(span), "a0": _q(a0), "b0": _q(b0), "landing": _q(landing), "mid": _q(mid),
                      "t1": t1, "t2": t2, "gap": _q(gap)}
    return item, None


def _object_stair(room: dict, obj: dict, k: int) -> dict | None:
    """The 3D compiler's straight-run stair object, as drawn on the plan."""
    import acs_object_library as L
    dw, dd, dh = L.OBJ_LIB["stairs"][:3]
    w = float(obj.get("w") or dw) if _num(obj.get("w") or dw) else dw
    d = float(obj.get("d") or dd) if _num(obj.get("d") or dd) else dd
    h = float(obj.get("h") or dh) if _num(obj.get("h") or dh) else dh
    rx, rz, rw, rd = (float(v) for v in room["rect"])
    pitch = float(obj.get("pitch") or 1.2) if _num(obj.get("pitch") or 1.2) else 1.2
    along_x = obj.get("dir") != "z"
    ox = float(obj["x"]) if _num(obj.get("x")) else rw / 2
    oz = float(obj["z"]) if _num(obj.get("z")) else rd / 2
    ox += pitch * k if along_x else 0.0
    oz += 0.0 if along_x else pitch * k
    if ox > rw + 2 or oz > rd + 2 or w <= 0 or d <= 0 or h <= 0:
        return None
    rot = math.radians(float(obj.get("rot") or 0.0)) if _num(obj.get("rot") or 0.0) else 0.0
    co, sn = math.cos(rot), math.sin(rot)
    cx, cz = rx + ox, rz + oz

    def world(a, b):
        return [_q(cx + a * co - b * sn), _q(cz + a * sn + b * co)]

    n = int(max(4, math.ceil(h / 0.17 - 1e-9)))      # as the compiler (round 5: rounded up)
    rise, run = h / n, d / n
    cut = min(n - 1, max(1, int(math.ceil(STD.CUT_PLANE_HEIGHT_M / rise)))) if h > STD.CUT_PLANE_HEIGHT_M else n
    b_cut = -d / 2 + (cut + 0.5) * run
    solid, overhead = [], []
    for i in range(n + 1):
        b = -d / 2 + i * run
        (overhead if i > cut else solid).append([world(-w / 2, b), world(w / 2, b)])
    for a in (-w / 2, w / 2):
        if cut < n:
            solid.append([world(a, -d / 2), world(a, b_cut)])
            overhead.append([world(a, b_cut), world(a, d / 2)])
        else:
            solid.append([world(a, -d / 2), world(a, d / 2)])
    item = {"object_id": obj.get("id"), "room_id": room.get("id"), "role": "up", "own": True,
            "basis": "STAIR_OBJECT", "landing_center": world(0.0, d / 2 + 1.0), "landing_size": [_q(w), _q(0.1)],
            "risers_per_flight": n, "tread_m": _q(run), "riser_m": _q(rise), "rise_m": _q(h),
            "solid": solid, "overhead": overhead, "break": None, "arrows": [],
            "box": {"center": [_q(cx), _q(cz)], "w": _q(w), "d": _q(d), "h": _q(h), "rot": _q(math.degrees(rot)),
                     "y": _q(float(obj.get("y") or 0.0)) if _num(obj.get("y") or 0.0) else 0.0, "n": n}}
    end = d / 2 - run / 2 if cut >= n else b_cut
    item["arrows"].append({"kind": "up", "points": [world(0.0, -d / 2 + run / 2), world(0.0, end)],
                           "label": "صعود", "label_at": world(0.0, -d / 2 - 0.3)})
    if cut < n:
        item["break"] = [world(-w / 2 - 0.05, b_cut + 0.6 * run), world(w / 2 + 0.05, b_cut - 0.6 * run)]
    return item


def with_doors_drawn(model: dict, rooms: list) -> list:
    """The storey's rooms for the stairs: a stair room carries the doors written in the
    rooms beside it as well (acs_residential_access.as_drawn, the one reading of a door).
    A stair starts at its door, so one whose door is written in the hall was drawn
    turned the wrong way, and the storeys no longer matched. The other rooms are the
    ones given, and the plan is not changed."""
    if not any(str(r.get("role") or "").lower() in STAIR_ROLES for r in rooms if isinstance(r, dict)):
        return rooms
    from acs_residential_access import as_drawn
    try:
        whole = as_drawn({"meta": model.get("meta"), "levels": [{"index": 0, "template": "one"}],
                          "floors": {"one": {"rooms": rooms}}})["floors"]["one"]["rooms"]
    except Exception:            # a plan the checks refuse is still drawn from what it states
        return rooms
    return [dict(room, doors=twin["doors"]) if isinstance(room, dict) and isinstance(twin.get("doors"), list)
            and str(room.get("role") or "").lower() in STAIR_ROLES else room
            for room, twin in zip(rooms, whole)]


def _more_stairs(model: dict, level: dict, rooms: list, generic: list, clear_of,
                 drawn: list | None = None) -> tuple[list, list]:
    """Plain stair objects of this level, then every stair room without a stair
    object of its own and without a U-stair contract arriving into it (``drawn``)."""
    import acs_object_library as L
    items, skipped = [], []
    for room, obj in generic:
        count = obj.get("count") if type(obj.get("count")) is int else 1
        for k in range(max(1, min(count, 200))):
            item = _object_stair(room, obj, k)
            if item is None:
                if k == 0:
                    skipped.append({"room_id": room.get("id"), "object_id": obj.get("id"),
                                    "reason": "STAIR_GEOMETRY_NOT_DRAWABLE"})
                break
            items.append(item)
    for room in rooms:
        if str(room.get("role") or "").lower() not in STAIR_ROLES:
            continue
        if any(isinstance(o, dict) and (o.get("kind") == "stairs" or L.obj_kind(o) == "stairs")
               for o in room.get("objects") or []):
            continue  # the room's own stair object is drawn instead
        x, z, w, d = room["rect"]
        if any(x < s["landing_center"][0] < x + w and z < s["landing_center"][1] < z + d for s in drawn or []):
            continue  # a U-stair contract from another floor already draws this core
        item, reason = _room_stair(model, level, room, clear_of(room), stair_room_links(model, level, room))
        if item is None:
            skipped.append({"room_id": room.get("id"), "object_id": None, "reason": reason})
        else:
            items.append(item)
    return items, skipped


def _contract_stairs(level: dict, rooms: list, contract: list, objects: dict, clear_of) -> list:
    """[(room, item)]: the explicit U stairs (``_stairs``) of one storey, one entry for each
    of its stair rooms, measured as ``_room_stair`` measures its own: the flight that
    leaves the storey, else the one that arrives on it. Architect's audit 2026-12-23:
    these were left out of ``drawn_room_stairs``, so the review said nothing of the
    1.0 m stair several flats share."""
    out = []
    for room in rooms:
        if str(room.get("role") or "").lower() not in STAIR_ROLES:
            continue
        x, z, w, d = room["rect"]
        here = [s for s in contract if s["role"] in ("up", "down")
                and x < s["landing_center"][0] < x + w and z < s["landing_center"][1] < z + d]
        up = next((s for s in here if s["role"] == "up"), None)
        down = next((s for s in here if s["role"] == "down"), None)
        drawn = up or down
        host, obj = objects.get(id(drawn), (None, None))
        if obj is None:
            continue
        s, turns = obj["stair"], int(obj["rot"] / 90) % 4
        fw, tread, entry, mid = (float(s[k]) for k in ("flight_width_m", "tread_m", "entry_landing_m", "mid_landing_m"))
        x0, z0, x1, z1 = clear = clear_of(room)
        along_x, end = turns % 2 == 1, "NESW"[turns]
        length, span = (x1 - x0, z1 - z0) if along_x else (z1 - z0, x1 - x0)
        # The floor before the first riser: the entry strip, and any floor behind it.
        centre = host["rect"][0] + obj["x"] if along_x else host["rect"][1] + obj["z"]
        near = {"N": centre - z0, "S": z1 - centre, "W": centre - x0, "E": x1 - centre}[end] - obj["d"] / 2
        run = (s["risers_per_flight"] - 1) * tread
        a0 = near + entry
        out.append((room, {
            "object_id": obj.get("id"), "room_id": room.get("id"), "basis": "STAIR_CONTRACT", "own": drawn["own"],
            "role": "both" if up and down else drawn["role"], "core_id": room.get("core_id"),
            "risers_total": 2 * s["risers_per_flight"], "risers_per_flight": s["risers_per_flight"],
            "tread_m": _q(tread), "riser_m": drawn["riser_m"], "flight_width_m": _q(fw),
            "rise_m": _q(s["target_elevation_m"] - s["source_elevation_m"]), "floor_landing_end": end,
            "stated": ["risers"], "drafting_defaults": [], "fitted": [],
            # ACS wrote this stair itself (acs_stairs.with_default_stairs).
            "default": obj["stair_provenance"].get("source") == "system_default"
            if isinstance(obj.get("stair_provenance"), dict) else False,
            "connects": {"above": objects[id(up)][1]["stair"]["target_level_index"] if up else None,
                         "below": objects[id(down)][1]["stair"]["source_level_index"] if down else None},
            # ``turned``: along x the contract turns its flights with the stair, so its
            # flight up is on the other long side from _room_stair's.
            "frame": {"along_x": along_x, "end": end, "clear": [_q(v) for v in clear], "length": _q(length),
                      "span": _q(span), "a0": _q(a0), "b0": _q(a0), "landing": _q(a0 + run), "mid": _q(mid),
                      "t1": s["risers_per_flight"] - 1, "t2": s["risers_per_flight"] - 1, "gap": _q(float(s["gap_m"])),
                      "turned": along_x}}))
    return out


def drawn_room_stairs(model: dict) -> list:
    """The U stair the sheets draw in each stair room (an explicit stair, else the one of
    ``_more_stairs``), storey by storey: (level, room, item or None, reason). The same clear rectangle (half a
    wall off each walled edge), floor links and fitting as ``level_drafting``, so
    the review checks the stair the owner is shown (FE-1, 2026-12-08: a stair
    room whose flights left no floor landing, and whose door opened onto the
    treads, reviewed as PASS). Roof levels are left out: a roof deck's stair head
    is the storey below's stair."""
    out = []
    t = float(model["wall_t"]) if _num(model.get("wall_t")) and model["wall_t"] > 0 else 0.15
    half = t / 2
    from acs_geometry_contract import level_elevation, room_floor_offset
    fh = model.get("floor_height") if _num(model.get("floor_height")) else 3.2
    for level in model.get("levels") or []:
        if not isinstance(level, dict) or level.get("kind") == "roof":
            continue
        floor = model["floors"].get(level.get("template")) or {}
        rooms = [r for r in floor.get("rooms") or [] if isinstance(r, dict)]
        if not any(str(r.get("role") or "").lower() in STAIR_ROLES for r in rooms):
            continue
        rooms = with_doors_drawn(model, rooms)
        snap = _Snap()
        try:
            elevation = level_elevation(level, fh)
        except (KeyError, TypeError, ValueError):
            elevation = 0.0
        offsets = {}
        for room in rooms:
            offset, _ = room_floor_offset(room, elevation, fh)
            if offset:
                offsets[id(room)] = offset
        pieces = _wall_pieces(model, rooms, snap, offsets)
        runs = _merge_runs(pieces + _envelope_pieces(model, level, rooms, pieces, snap, offsets))

        def clear_of(room, runs=runs, snap=snap):
            x, z, w, d = room["rect"]
            present = {}
            for edge in EDGES:
                axis, fixed, u0, u1 = _edge_line(edge, room["rect"])
                present[edge] = _coverage_fraction(runs, axis, snap(_fixed_dim(axis), fixed), u0, u1) >= 0.5
            return (x + half * present["W"], z + half * present["N"],
                    x + w - half * present["E"], z + d - half * present["S"])

        objects = {}
        contract, _ = _stairs(model, level, rooms, [], objects)
        more, skipped = _more_stairs(model, level, rooms, [], clear_of, contract)
        by_id = {r.get("id"): r for r in rooms}
        out += [(level, room, item, None) for room, item in _contract_stairs(level, rooms, contract, objects, clear_of)]
        out += [(level, by_id.get(item["room_id"]), item, None) for item in more]
        out += [(level, by_id.get(s["room_id"]), None, s["reason"]) for s in skipped if s.get("object_id") is None]
    return out


# Owner journey 2026-11-30 (J3-8): the villa's two stairs rise to the roof (their
# flights reach the roof's level) but the roof sheet showed no stair head. A stair
# room of the floor below whose stair reaches this roof, and that the roof holds no
# stair room for, is drawn on the roof sheet where it arrives: the same U stair as
# on its own floor, seen from above, with its «نزول» arrow and label.
STAIR_PART_WORDS = re.compile(r"stair|flight|step|درج|سلم|قلبة")
REACH_TOL_M = 0.05


def _reaches(room: dict, floor_at: float, roof: dict, roof_at: float) -> bool:
    """True when a stair room states its stair reaches the roof: its ``stair`` names
    the roof, or one of its stair parts (a flight) rises to the roof's level."""
    stair = room.get("stair") if isinstance(room.get("stair"), dict) else {}
    if (stair.get("to") == "roof" or stair.get("reaches_roof") is True
            or (type(stair.get("target_level_index")) is int and stair["target_level_index"] == roof.get("index"))):
        return True
    for obj in room.get("objects") or []:
        if not isinstance(obj, dict):
            continue
        words = " ".join(str(obj.get(k)) for k in ("kind", "id", "name") if isinstance(obj.get(k), str)).lower()
        base = obj.get("y") if _num(obj.get("y")) else 0.0
        if STAIR_PART_WORDS.search(words) and _num(obj.get("h")) and obj["h"] > 0 \
                and floor_at + base + obj["h"] >= roof_at - REACH_TOL_M:
            return True
    return False


def _roof_arrivals(model: dict, level: dict, rooms: list, drawn: list, half: float) -> tuple[list, list]:
    """Stairs of the floor below that arrive on this roof (roof levels only)."""
    if level.get("kind") != "roof":
        return [], []
    from acs_geometry_contract import room_floor_offset
    # The floor below is the storey under this roof (another roof in between, a lower
    # roof of acs_roof, is not a floor stairs rise from).
    rows = [(e, lv) for e, lv in _elevations(model) if lv is level or lv.get("kind") != "roof"]
    position = next((i for i, (_, lv) in enumerate(rows) if lv is level or lv.get("index") == level.get("index")), None)
    if not position:
        return [], []
    roof_at = rows[position][0]
    below_at, below = rows[position - 1]
    decks = [r["rect"] for r in rooms if isinstance(r, dict) and isinstance(r.get("rect"), list)
             and len(r["rect"]) == 4 and all(_num(v) for v in r["rect"])]
    fh = model.get("floor_height") if _num(model.get("floor_height")) else 3.2
    industrial = str((model.get("meta") or {}).get("type", "residential")).lower() in INDUSTRIAL_TYPES
    items, skipped = [], []
    for room in with_doors_drawn(model, (model["floors"].get(below.get("template")) or {}).get("rooms") or []):
        if not isinstance(room, dict) or str(room.get("role") or "").lower() not in STAIR_ROLES:
            continue
        rect = room.get("rect")
        if not (isinstance(rect, list) and len(rect) == 4 and all(_num(v) for v in rect)):
            continue
        if any(_same_core(room, other) for other in rooms):
            continue  # the roof's own stair room is drawn as every other floor's
        x, z, w, d = rect
        if decks and not any(min(x + w, a[0] + a[2]) - max(x, a[0]) > TOL and min(z + d, a[1] + a[3]) - max(z, a[1]) > TOL
                             for a in decks):
            continue  # not under this roof's deck
        if any(x < s["landing_center"][0] < x + w and z < s["landing_center"][1] < z + d for s in drawn):
            continue  # already drawn here (a U-stair contract arriving on the roof)
        floor_at = below_at + room_floor_offset(room, below_at, fh)[0]
        if not _reaches(room, floor_at, level, roof_at):
            continue
        try:
            edges = set(wall_edges(room, industrial))
        except ValueError:
            edges = set(EDGES)
        clear = (x + half * ("W" in edges), z + half * ("N" in edges),
                 x + w - half * ("E" in edges), z + d - half * ("S" in edges))
        links = {"above": None, "floor_m": _q(roof_at),
                 "below": {"level_index": below.get("index"), "room_id": room.get("id"), "rise_m": _q(roof_at - floor_at)}}
        item, reason = _room_stair(model, level, room, clear, links)
        if item is None:
            skipped.append({"room_id": room.get("id"), "object_id": None, "reason": reason})
            continue
        item["arrival"] = "roof"
        items.append(item)
    return items, skipped


# ---------------------------------------------------------------------------
# Dimensions
# ---------------------------------------------------------------------------
def _dedupe(points: list) -> list:
    out = []
    for p in sorted(points):
        if not out or p - out[-1] > 0.005:
            out.append(_q(p))
    return out


def _chains(bounds, runs: list, openings: list, t: float, marks: list | None = None) -> list:
    """Dimension chains on the four sides. ``marks`` (side, u, fixed | None) adds
    points to a side's wall chain (_feature_marks): one with ``fixed`` only where
    that line is the side's facade."""
    x0, z0, x1, z1 = bounds
    chains = []
    for side in ("N", "S", "W", "E"):
        along = "x" if side in ("N", "S") else "z"
        lines = [f for _, a, f, _, _ in runs if a == along]
        if not lines:
            continue
        facade = min(lines) if side in ("N", "W") else max(lines)
        lo, hi = (x0, x1) if along == "x" else (z0, z1)
        face = {"N": z0, "S": z1, "W": x0, "E": x1}[side]
        reach = t + TOL
        touching = [f for _, a, f, u0, u1 in runs if a != along
                    and ((u0 <= facade + reach) if side in ("N", "W") else (u1 >= facade - reach))]
        touching += [u for s, u, f in marks or () if s == side and (f is None or abs(f - facade) <= TOL)]
        # A bay standing out past the facade moves the chain's end; the wall's outer face
        # beside it then ends the walls as the chain's end did (no half-wall piece).
        faces = [u for s, u, f in marks or () if s == side and f is None]
        inner = [p for p in touching if lo + 0.75 * t + TOL < p < hi - 0.75 * t - TOL
                 and not any(TOL < abs(p - q) < 0.75 * t + TOL for q in faces)]
        walls = _dedupe([lo, hi] + inner)
        jambs = []
        for o in openings:
            if o["axis"] == along and abs(o["fixed"] - facade) <= TOL:
                jambs += [min(max(o["a"], lo), hi), min(max(o["b"], lo), hi)]
        opening_chain = _dedupe([lo, hi] + jambs + [q for q in faces if lo < q < hi])
        result = []
        if len(opening_chain) > 2 and opening_chain != walls:
            result.append(("openings", opening_chain))
        if len(walls) > 2:
            result.append(("walls", walls))
        result.append(("overall", _dedupe([lo, hi])))
        for rank, (kind, points) in enumerate(result):
            chains.append({"side": side, "kind": kind, "rank": rank, "face": _q(face), "points": points})
    return chains


# ---------------------------------------------------------------------------
# Bays and chamfers (curved and angled rooms, PR2)
# ---------------------------------------------------------------------------
# A room with bays or chamfers (acs_room_shape) keeps its rectangle's walls less
# the bay mouths and chamfer legs (_wall_pieces); each feature's own wall is a
# band ``t`` thick along its facets, mitred where its faces meet and joined to
# the host walls' ends, cut at its doors and windows (acs_room_shape.wall_bands).
# The sheets draw a band as a path ("op": "path", its arcs as arcs). A room
# without a feature adds nothing here: its sheets keep their exact bytes.
def _wall_category(room: dict, default_h: float) -> str:
    """"cut", "low" or "glazed", as _wall_pieces classes the room's walls."""
    mode = room.get("walls")
    if mode == "glass":
        return "glazed"
    if mode in ("low", "rail"):
        return "low"
    if mode == "half":
        return "cut" if 1.8 >= STD.CUT_PLANE_HEIGHT_M else "low"
    return "cut" if _room_height(room, default_h) >= STD.CUT_PLANE_HEIGHT_M else "low"


def _legs_covered(room: dict, corner: str, others: list) -> bool:
    """True when another room lies against either leg of a chamfer at ``corner``: the
    corner is not an outside corner of the building (what it means for the walls is
    acs_room_shape.solid_corners)."""
    size = next((float(c["size"]) for c in RS._items(room, "chamfers") if c.get("corner") == corner
                 and _num(c.get("size"))), 0.0)
    for edge in corner:
        _, fixed, u0, u1 = _edge_line(edge, room["rect"])
        leg = (u0, u0 + size) if edge in ("N", "S") and corner[1] == "W" or edge in ("W", "E") and corner[0] == "N" \
            else (u1 - size, u1)
        for other in others:
            span = _outside_covered(edge, fixed, other["rect"])
            if span is not None and span[1] > leg[0] + TOL and span[0] < leg[1] - TOL:
                return True
    return False


def _feature_walls(model: dict, rooms: list, t: float, element_ids: dict, industrial: bool) -> tuple[list, list]:
    """(walls, openings) of the level's bays and chamfers: each feature's band loops,
    its category, the solid corner a chamfer fills, and its doors and windows."""
    default_h = model.get("wall_h") if _num(model.get("wall_h")) else 3.0
    walls, openings = [], []
    for room in rooms:
        if not RS.has_shape(room):
            continue
        solid = RS.solid_corners(room, [r for r in rooms if r is not room and not open_air(r)])
        category = _wall_category(room, default_h)
        ext = RD.thicknesses(model, room=room)["exterior"]
        shape = RS.shape_of(room, ext) or {"bays": [], "chamfers": []}
        clear = {("bay", b["id"]): b for b in shape["bays"]}
        clear.update({("chamfer", c["id"]): c for c in shape["chamfers"]})
        for band in RS.wall_bands(room, t, solid):
            label = []
            size = clear.get((band["kind"], band["id"]))
            if size and band["kind"] == "bay":
                if size["kind"] == "semicircle":
                    label = ["وتر %s × عمق %s" % (fmt_length(size["clear_width"]), fmt_length(size["clear_depth"])),
                             "نق داخلي %s" % fmt_length(_bay_radius(room, band["id"]) - ext / 2)]
                else:
                    label = ["بروز %s × %s" % (fmt_length(size["clear_width"]), fmt_length(size["clear_depth"]))]
            elif size:
                label = ["شطف %s" % fmt_length(size["clear_size"])]
            walls.append({"room": room.get("id"), "id": band["id"], "kind": band["kind"], "edge": band["edge"],
                          "corner": band["corner"], "category": category, "loops": _q_loops(band["loops"]),
                          "solid": _q_loops([band["solid"]])[0] if band["solid"] else None,
                          "label": label, "outer_area_m2": band["outer_area"]})
            walls[-1]["label_at"], walls[-1]["label_dir"] = _feature_label_at(room, band, t)
            swing = 0.0
            feature = next((f for key in ("bays", "chamfers") for f in RS._items(room, key)
                            if f.get("id") == band["id"]), {})
            for gap in band["openings"]:
                item = RS._items(feature, gap["key"])[gap["index"]]
                record = {"kind": "window" if gap["key"] == "windows" else "door", "room": room.get("id"),
                          "feature": band["id"], "width": _q(gap["width"]), "normal": [_q(v) for v in gap["normal"]],
                          "centre": _q_loops([gap["centre"]])[0], "inner": _q_loops([gap["inner"]])[0],
                          "outer": _q_loops([gap["outer"]])[0], "wall_thickness": _q(t), "leaves": [],
                          "source_ids": [s for s in [element_ids.get((room.get("id"), gap["key"], item.get("id")))] if s]}
                if record["kind"] == "door":
                    if open_passage(item, industrial):
                        record["kind"] = "opening"
                    else:
                        record["leaves"] = _feature_leaves(record)
                        swing = max([swing] + [leaf["radius"] for leaf in record["leaves"]])
                openings.append(record)
            walls[-1]["label_gap"] = _q(swing + 0.25)
    return walls, openings


def _bay_radius(room: dict, bay_id) -> float:
    bay = next((b for b in RS._items(room, "bays") if b.get("id") == bay_id), None)
    geom = RS._bay_local(bay) if bay else None
    return geom["R"] if geom and "R" in geom else 0.0


def _q_loops(loops: list) -> list:
    return [[[_q(v) for v in p] for p in loop] for loop in loops]


def _feature_label_at(room: dict, band: dict, t: float) -> tuple[list, list]:
    """Where a feature's sizes are written from: the middle of its mouth or facet on
    the room's inner face, and the way into the room (the band itself is too thin
    to hold the words, and its windows sit there)."""
    rect = room["rect"]
    if band["kind"] == "bay":
        bay = next((b for b in RS._items(room, "bays") if b.get("id") == band["id"]), None)
        frame = RS._frame(rect, bay["edge"])
        at, out = RS._world(frame, float(bay["offset"]), -t / 2), frame[2]
    else:
        ch = next(c for c in RS._items(room, "chamfers") if c.get("id") == band["id"])
        start, end, out = RS._chamfer_facet(rect, ch["corner"], float(ch["size"]))
        at = ((start[0] + end[0]) / 2 - out[0] * t / 2, (start[1] + end[1]) / 2 - out[1] * t / 2)
    return [_q(at[0]), _q(at[1])], [_q(-out[0]), _q(-out[1])]


def _feature_leaves(record: dict) -> list:
    """A feature door's leaf or leaves (drafting default: into the room, hinged at the
    jamb nearer the facet's start; double at DOUBLE_LEAF_MIN_WIDTH_M and above)."""
    (hx, hz, _), (lx, lz, _) = record["inner"][0], record["inner"][-1]
    chord = math.hypot(lx - hx, lz - hz)
    if chord <= TOL:
        return []
    px, pz = -(lz - hz) / chord, (lx - hx) / chord
    if px * record["normal"][0] + pz * record["normal"][1] > 0:
        px, pz = -px, -pz                                   # into the room, away from the outer face
    if record["width"] >= STD.DOUBLE_LEAF_MIN_WIDTH_M - 1e-9:
        mx, mz = (hx + lx) / 2, (hz + lz) / 2
        r = chord / 2
        return [{"hinge": [_q(ax), _q(az)], "closed": [_q(mx), _q(mz)], "open": [_q(ax + px * r), _q(az + pz * r)],
                 "radius": _q(r)} for ax, az in ((hx, hz), (lx, lz))]
    return [{"hinge": [_q(hx), _q(hz)], "closed": [_q(lx), _q(lz)], "open": [_q(hx + px * chord), _q(hz + pz * chord)],
             "radius": _q(chord)}]


def _chamfer_gross(room: dict, corner: str, size: float, t: float, solid: bool) -> float:
    """What a chamfer at an outside corner changes in the gross area at the outer
    faces, against its rectangle's corner (with no wall around the corner)."""
    half = t / 2
    if solid:
        return (size + half) ** 2 - size ** 2
    legs = max(0.0, size + t - t / math.sqrt(2.0))
    return (size + half) ** 2 - legs * legs / 2 - size ** 2


def _feature_marks(rooms: list, t: float) -> list:
    """(side, u, fixed | None) points for the dimension chains: a bay's mouth ends and
    a chamfer's leg ends on their edge's side (when that edge is on the facade), and
    the host wall's outer face across a bay on the two sides beside it."""
    marks = []
    for room in rooms:
        if not RS.has_shape(room):
            continue
        for edge in EDGES:
            _, fixed, u0, _ = _edge_line(edge, room["rect"])
            for a, b in RS.feature_spans(room, edge):
                marks += [(edge, u0 + a, fixed), (edge, u0 + b, fixed)]
        for bay in RS._items(room, "bays"):
            if RS._bay_local(bay) is None:
                continue
            _, fixed, _, _ = _edge_line(bay["edge"], room["rect"])
            face = fixed + (t / 2 if bay["edge"] in ("S", "E") else -t / 2)
            marks += [(side, face, None) for side in (("W", "E") if bay["edge"] in ("N", "S") else ("N", "S"))]
    return marks


# ---------------------------------------------------------------------------
# Level drafting
# ---------------------------------------------------------------------------
def level_drafting(model: dict, level_index: int, primitives: list, source_map: list) -> dict:
    """Derive the drawing content of one level from the canonical model only."""
    level = next((v for v in model["levels"] if v.get("index") == level_index), None)
    if level is None:
        raise PlanError("LEVEL_NOT_FOUND", "Requested level is absent")
    rooms = [r for r in model["floors"][level["template"]]["rooms"] if isinstance(r, dict)]
    t = float(model["wall_t"]) if _num(model.get("wall_t")) and model["wall_t"] > 0 else 0.15
    half = t / 2
    snap = _Snap()
    # Split levels: each room's own finished floor above the level (E-4).
    from acs_geometry_contract import level_elevation, room_floor_offset
    fh = model.get("floor_height") if _num(model.get("floor_height")) else 3.2
    try:
        elevation = level_elevation(level, fh)
    except (KeyError, TypeError, ValueError):
        elevation = 0.0
    offsets, level_problems = {}, []
    for room in rooms:
        offset, problem = room_floor_offset(room, elevation, fh)
        if offset:
            offsets[id(room)] = offset
        if problem:
            level_problems.append({"room_id": room.get("id"), "object_id": None, "reason": problem})
    pieces = _wall_pieces(model, rooms, snap, offsets)
    envelope = _envelope_pieces(model, level, rooms, pieces, snap, offsets)
    runs = _merge_runs(pieces + envelope)
    industrial = str((model.get("meta") or {}).get("type", "residential")).lower() in INDUSTRIAL_TYPES
    shaped = [r for r in rooms if RS.has_shape(r)]
    # A bay's mouth and a chamfer's legs on a declared wall count as walled (as
    # acs_room_dimensions.floor_walls counts them): a feature never opens its room's edge.
    covered = list(runs)
    for room in shaped:
        for edge in wall_edges(room, industrial):
            axis, fixed, u0, _ = _edge_line(edge, room["rect"])
            covered += [("feature", axis, snap(_fixed_dim(axis), fixed), u0 + a, u0 + b)
                        for a, b in RS.feature_spans(room, edge)]
    element_ids = {}
    for entry in source_map:
        source = entry.get("source") if isinstance(entry, dict) else None
        if (isinstance(source, dict) and source.get("kind") == "element"
                and source.get("level_index") == level_index and source.get("template") == level["template"]):
            element_ids[(source.get("room_id"), source.get("collection"), source.get("element_id"))] = entry["source_id"]
    opening_extras = {}
    doors, windows, docks = _openings(model, rooms, runs, snap, t, element_ids, level, opening_extras)
    feature_walls, feature_openings = _feature_walls(model, rooms, t, element_ids, industrial) if shaped else ([], [])
    opening_rects = []
    for o in doors + windows + docks:
        opening_rects.append(_rect_of_run(o["axis"], o["fixed"], o["a"], o["b"], half))
    cut_rects = _extended_rects(runs, half, "cut")
    low_rects = _extended_rects(runs, half, "low")
    glazed_rects = _extended_rects(runs, half, "glazed")
    xs, zs, cut_cells = _grid(cut_rects, opening_rects)
    walls = {"cut": _loops(xs, zs, cut_cells)}
    lx, lz, low_cells = _grid(low_rects, opening_rects + cut_rects)
    walls["low"] = _loops(lx, lz, low_cells)
    gx, gz, glazed_cells = _grid(glazed_rects, opening_rects + cut_rects + low_rects)
    walls["glazed"] = _loops(gx, gz, glazed_cells)
    walls["glazed_centrelines"] = [
        [_point(a, u0, f), _point(a, u1, f)] for c, a, f, u0, u1 in runs if c == "glazed"]

    # Building bounds: wall faces and every room rectangle on this level.
    boxes = [b for b in (_cells_bounds(xs, zs, cut_cells), _cells_bounds(lx, lz, low_cells),
                         _cells_bounds(gx, gz, glazed_cells)) if b]
    boxes += [(r["rect"][0], r["rect"][1], r["rect"][0] + r["rect"][2], r["rect"][1] + r["rect"][3]) for r in rooms]
    for room in shaped:                  # a bay out to its wall's outer face
        b = RS.bounds(room)
        boxes.append((b[0] - half, b[1] - half, b[2] + half, b[3] + half))
    bounds = [_q(min(b[0] for b in boxes)), _q(min(b[1] for b in boxes)),
              _q(max(b[2] for b in boxes)), _q(max(b[3] for b in boxes))]

    def present_edges(rect):
        out = {}
        for edge in EDGES:
            axis, fixed, u0, u1 = _edge_line(edge, rect)
            out[edge] = _coverage_fraction(covered, axis, snap(_fixed_dim(axis), fixed), u0, u1) >= 0.5
        return out

    generic = []
    stairs, skipped = _stairs(model, level, rooms, generic)

    def clear_of(room):
        x, z, w, d = room["rect"]
        present = present_edges(room["rect"])
        return (x + half * present["W"], z + half * present["N"],
                x + w - half * present["E"], z + d - half * present["S"])

    more, more_skipped = _more_stairs(model, level, with_doors_drawn(model, rooms), generic, clear_of, stairs)
    stairs += more
    arrivals, arrival_skipped = _roof_arrivals(model, level, rooms, stairs, half)
    stairs += arrivals
    skipped += more_skipped + arrival_skipped + level_problems

    def landing_in(rect):
        x, z, w, d = rect
        for stair in stairs:  # own stairs first, then stairs arriving from below
            if stair.get("basis") == "STAIR_OBJECT" or stair.get("arrival") == "roof":
                continue  # a straight-run object has no landing for the room's tag; the roof deck keeps its name
            cx, cz = stair["landing_center"]
            if x < cx < x + w and z < cz < z + d:
                return stair
        return None

    # Room tags, open-edge separation lines and lifts.
    tags, lifts, separations, surface_roles = [], [], {}, []
    by_id = {}
    for room in rooms:
        by_id.setdefault(room.get("id"), room)
    all_openings = doors + windows + docks
    # The unoccupied roof is one deck drawn in pieces (one over each room below):
    # no line between two of its pieces (A4-6 / owner journey 2026-11-30).
    decks = [p["rect_xz_m"] for p in primitives if level.get("kind") == "roof"
             and str((by_id.get(p["source"].get("room_id")) or {}).get("role") or "").lower() in ROOF_DECK_ROLES]

    def on_deck(px, pz):
        return any(x0 + TOL < px < x0 + w0 - TOL and z0 + TOL < pz < z0 + d0 - TOL for x0, z0, w0, d0 in decks)
    try:
        wall_kinds = RD.floor_walls(model, level["template"], level)
    except Exception:                    # the sheets' own walls stand (a malformed wall raised above)
        wall_kinds = {}
    for ordinal, primitive in enumerate(primitives, 1):
        room = by_id.get(primitive["source"].get("room_id"))
        x, z, w, d = primitive["rect_xz_m"]
        present = present_edges((x, z, w, d))
        shape = room is not None and RS.has_shape(room)
        for edge in EDGES:
            axis, fixed, u0, u1 = _edge_line(edge, (x, z, w, d))
            fixed = snap(_fixed_dim(axis), fixed)
            # A chamfer's legs bound no area of the room: no separation line along them
            # (a bay's mouth keeps its dashed line, where the room's rectangle ends).
            legs = []
            if shape:
                lo, hi, length = RS.legs(room, edge)
                legs = [{"axis": axis, "fixed": fixed, "a": u0 + a, "b": u0 + b}
                        for a, b in ((0.0, lo), (hi, length)) if b - a > TOL]
            for s0, s1 in _uncovered_spans(runs, all_openings + legs, axis, fixed, u0, u1):
                a, b = _point(axis, s0, fixed), _point(axis, s1, fixed)
                mid = _point(axis, (s0 + s1) / 2, fixed)
                if decks and all(on_deck(mid[0] + dx, mid[1] + dz) for dx, dz in
                                 (((0.0, -0.05), (0.0, 0.05)) if axis == "x" else ((-0.05, 0.0), (0.05, 0.0)))):
                    continue
                separations[tuple(a + b)] = [a, b]
        # Clear size between the wall faces drawn: one measure for all of ACS
        # (acs_room_dimensions, owner 2026-12-01), each wall's own thickness.
        kinds = (wall_kinds.get((room or {}).get("id")) if room is not None else None) or \
            {e: "interior" if present[e] else None for e in EDGES}
        clear_w, clear_d = RD.clear_from_rect(w, d, kinds, RD.thicknesses(model, room=room))
        net = clear_w * clear_d
        if shape:                        # the clear rectangle, what each bay adds, each chamfer takes
            parts = RD.area_parts(room, model, (clear_w, clear_d))
            net = parts["total"]
        tags.append({
            "ordinal": ordinal, "number": "S%d" % ordinal, "source_id": primitive["source_id"],
            "label": primitive["label"], "rect": [_q(v) for v in (x, z, w, d)],
            "center": [_q(x + w / 2), _q(z + d / 2)],
            "clear_w_m": _q(clear_w), "clear_d_m": _q(clear_d), "net_area_m2": _q(net),
            "axis_area_m2": _q(w * d), "walls_present": [e for e in EDGES if present[e]],
            "role": str((room or {}).get("role") or ""),
        })
        # Some approved villas record the basin and its deck as wall-free
        # spaces. Keep the same space, number, label and area. The site
        # layers add only the tone of this space's actual footprint.
        if room and not shape and room.get("walls") in ("none", []):
            role = tags[-1]["role"].strip().lower().replace("-", "_").replace(" ", "_")
            kind = {"pool": "pool", "swimming_pool": "pool", "deck": "deck", "pool_deck": "deck"}.get(role)
            if kind:
                source = primitive["source_id"]
                surface_roles.append({"room_id": room["id"], "kind": kind, "rect": tags[-1]["rect"],
                                      "name": primitive["label"], "source_id": source, "id": "room-" + source})
        if shape:
            tags[-1]["shape"] = {"words": RD.shape_label(room, model), "area_parts": RS.area_words(parts),
                                 "outline": _q_loops([RS.outline_loop(room)])[0]}
        if room is not None and offsets.get(id(room)):
            # A split-level room states its own finished floor (the +1.20 dock level).
            tags[-1]["floor_level_m"] = _q(elevation + offsets[id(room)])
        landing = landing_in((x, z, w, d))
        if landing is not None:
            tags[-1]["center"] = landing["landing_center"]
            tags[-1]["fit_m"] = landing["landing_size"]
        if room is not None and str(room.get("role") or "").lower() in ELEVATOR_ROLES:
            cx0, cz0 = x + half * present["W"], z + half * present["N"]
            cx1, cz1 = x + w - half * present["E"], z + d - half * present["S"]
            lifts.append([[_q(cx0), _q(cz0)], [_q(cx1), _q(cz1)]])
            lifts.append([[_q(cx0), _q(cz1)], [_q(cx1), _q(cz0)]])

    if decks:
        _merge_roof_tags(tags)
    if runs:
        chain_runs, chain_t = runs, t
    else:  # wall-less zones (open warehouse floors): dimension the zone lines
        chain_runs, chain_t = [], 0.0
        for room in rooms:
            for edge in EDGES:
                axis, fixed, u0, u1 = _edge_line(edge, room["rect"])
                chain_runs.append(("zone", axis, snap(_fixed_dim(axis), fixed), u0, u1))
    chains = _chains(bounds, chain_runs, all_openings, chain_t, _feature_marks(shaped, t) if shaped else None)

    # Inside an envelope every room that is not open to the air is enclosed, even
    # an open-plan zone with no wall of its own. A space open to the air enters the
    # footprint only when recessed into the building (walls on two sides or more, a
    # porch inside the west wall); a pool deck or outdoor seat that only meets the
    # house wall counted 48 m² into a pool villa's footprint (final audit 2026-12-11, AE-1).
    def walled_sides(room):
        return sum(1 for present in present_edges(room["rect"]).values() if present)
    # A basement's parking hall is indoors: it was given as an open space, with the pools.
    def outdoors(room):
        return open_air(room) and not basement_hall(room, level_index)
    enclosed = [r for r in rooms if (walled_sides(r) >= 2 if outdoors(r) else
                                     (walled_sides(r) > 0 or envelope))]
    area_rects = [(r["rect"][0], r["rect"][1], r["rect"][0] + r["rect"][2], r["rect"][1] + r["rect"][3]) for r in enclosed]
    ax, az, area_cells = _grid(area_rects + cut_rects + low_rects + glazed_rects, [])
    gross = _cells_area(ax, az, area_cells) if area_cells and level.get("kind") != "roof" else None
    if gross is not None:                # a bay out to its outer face; a chamfered outside corner
        for wall in feature_walls:
            room = by_id.get(wall["room"])
            if room is None or not any(r is room for r in enclosed):
                continue
            if wall["kind"] == "bay":
                gross += wall["outer_area_m2"]
                continue
            others = [r for r in rooms if r is not room and not open_air(r)]
            size = next(float(c["size"]) for c in RS._items(room, "chamfers") if c.get("id") == wall["id"])
            if not _legs_covered(room, wall["corner"], others):
                gross += _chamfer_gross(room, wall["corner"], size, t, wall["solid"] is not None)
    roof_sheet = level.get("kind") == "roof"
    drafting_defaults = list(DRAFTING_DEFAULTS)
    if envelope:
        drafting_defaults.append("envelope_wall_on_open_plan_outline")
    if any(s.get("basis") == "STAIR_ROOM" and (s["drafting_defaults"] or s["fitted"]) for s in stairs):
        drafting_defaults.append("stair_room_flights_from_drafting_standards")
    if any(s.get("basis") == "STAIR_ROOM" and s["fitted"] for s in stairs):
        # A flight narrowed or a tread shortened to fit its room is said on the sheet.
        drafting_defaults.append("stair_room_flight_fitted")
    geometry = {
        "schema": SCHEMA, "scope": SCOPE, "level_index": level_index, "level_kind": level.get("kind"),
        "template": level["template"], "wall_thickness_m": _q(t), "cut_plane_m": STD.CUT_PLANE_HEIGHT_M,
        "bounds": bounds, "walls": walls, "doors": doors, "windows": windows, "docks": docks,
        "stairs": stairs, "lifts": lifts, "separations": [separations[k] for k in sorted(separations)],
        "tags": tags, "chains": chains,
        # The rooms' net total leaves out the spaces open to the air, which are given
        # apart (a pool counted as a room made the net larger than the footprint). A roof
        # sheet is all roof decks: its total stays the roof's.
        "net_area_total_m2": _q(sum(tag["net_area_m2"] for tag in tags if roof_sheet or not outdoors(tag))),
        "gross_area_outer_faces_m2": None if gross is None else _q(gross),
        "drafting_defaults": drafting_defaults, "not_drawn": list(NOT_DRAWN),
        "skipped": skipped,
    }
    outdoor = [] if roof_sheet else [tag["net_area_m2"] for tag in tags if outdoors(tag)]
    if outdoor:                          # a plan without such spaces keeps its exact content
        geometry["net_area_open_air_m2"] = _q(sum(outdoor))
    if shaped:                           # a plan without bays or chamfers keeps its exact content
        geometry["walls"]["features"] = [{k: v for k, v in wall.items() if k != "outer_area_m2"}
                                         for wall in feature_walls]
        geometry["feature_openings"] = feature_openings
    site, site_skipped = _site(model, level, surface_roles)
    if site is not None:  # a sheet without site features keeps its exact content and hash
        geometry["site"] = site
    skipped.extend(site_skipped)
    plot = SITE.plot_size(model.get("site")) if level.get("index") == 0 and level.get("kind") != "roof" else None
    if plot is not None:  # the ground-floor sheet dimensions the plot (owner journey J3-9)
        geometry["plot"] = {"w": _q(plot[0]), "d": _q(plot[1]), "sides": list(PLOT_DIMENSION_SIDES)}
    geometry["drafting_hash"] = _hash(geometry)
    # Outside the drawing hash: what the IFC exporter builds from the same walls,
    # each piece with its base and top above the level (split levels included).
    geometry["elements"] = {
        "elevation_m": _q(elevation), "wall_pieces": pieces + envelope,
        "floor_offsets": {room.get("id"): _q(offsets[id(room)]) for room in rooms if offsets.get(id(room))},
        "envelope_pieces": len(envelope), "upper_walls": upper_wall_pieces(model, level, rooms, offsets),
        "openings": {k: opening_extras.get(k, []) for k in ("doors", "windows", "docks")},
    }
    return geometry


ROOF_DECK_ROLES = frozenset({"roof_deck"})
# Owner journey 2026-11-30 (J3-9): the 30.10 × 28.48 plot was drawn but never
# dimensioned. The ground-floor sheet gives its width along the top and its depth
# along the left, beyond the building's own chains (the title is under the plan
# and the title block on its right).
PLOT_DIMENSION_SIDES = ("N", "W")


def _merge_roof_tags(tags: list) -> None:
    """The roof deck's pieces as one tag: the largest piece carries the name with
    the whole deck's areas ("merged"), the others are drawn without lettering
    ("merged_into") and leave the area schedule. Each piece keeps its own tag
    (its number, provenance and areas) for the receipts."""
    groups = {}
    for tag in tags:
        if tag["role"].lower() in ROOF_DECK_ROLES:
            groups.setdefault(tag["label"], []).append(tag)
    for pieces in groups.values():
        if len(pieces) < 2:
            continue
        head = max(pieces, key=lambda t: (t["axis_area_m2"], -t["ordinal"]))
        numbers = [t["number"] for t in pieces]
        head["merged"] = {"numbers": numbers, "count": len(pieces),
                          "net_area_m2": _q(sum(t["net_area_m2"] for t in pieces)),
                          "axis_area_m2": _q(sum(t["axis_area_m2"] for t in pieces))}
        for tag in pieces:
            if tag is not head:
                tag["merged_into"] = head["number"]


def schedule_tags(draft: dict) -> list:
    """The area schedule's rows: one per tag, a roof deck drawn in pieces once."""
    rows = []
    for tag in draft["tags"]:
        if "merged_into" in tag:
            continue
        merged = tag.get("merged")
        if merged:
            first, last = merged["numbers"][0], merged["numbers"][-1]
            tag = dict(tag, number="%s–%s" % (first, last), net_area_m2=merged["net_area_m2"],
                       axis_area_m2=merged["axis_area_m2"])
        rows.append(tag)
    return rows


# ---------------------------------------------------------------------------
# The site outside the building (ground-floor sheet only)
# ---------------------------------------------------------------------------
# Owner 2026-11-29: the pool was missing from the downloaded PDF, SVG and DXF.
# acs_site_features reads the site once for the page's plan, the 3D model and
# these sheets: pools, gardens, decks and paving as toned areas, gates as
# markers on the plot line.
SITE_PAINT_ORDER = {"paving": 0, "deck": 1, "green": 2, "pool": 3, "ramp": 4, "steps": 4}   # as the page paints them
SITE_WITHIN_SHARE = 0.9          # nine tenths of a surface inside a larger one: it lies within it


def _site_paint_order(plan: list) -> list:
    """Site surfaces in the order they are painted: what lies within another after
    it (a deck within a garden, a carport on a paved yard), and otherwise by kind,
    then as read. The page's plan paints them the same way (paintOrder in
    plan-labels.mjs). Launch QA round 2, V-102: painted by kind alone, the villa's
    pool deck was under its garden and its carport under the front yard."""
    def area(r):
        return r[2] * r[3]

    def shared(a, b):
        return (max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
                * max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])))

    rects = [f["rect"] for f in plan]
    depth = [sum(1 for j, b in enumerate(rects)
                 if j != i and area(b) > area(a) + 1e-9 and shared(a, b) >= area(a) * SITE_WITHIN_SHARE)
             for i, a in enumerate(rects)]
    return [plan[i] for i in sorted(range(len(plan)),
                                    key=lambda i: (depth[i], SITE_PAINT_ORDER[plan[i]["kind"]], i))]
SITE_LABEL_MIN_AREA_M2 = 1.5                                          # as the page labels them
SITE_WORDS = {"pool": "مسبح", "green": "حديقة", "deck": "سطح خارجي", "paving": "أرضية مرصوفة",
              "ramp": "منحدر", "steps": "درج"}


def _access_label(f) -> str:
    """A ramp's or steps' name as drawn: «منحدر ذوي الإعاقة، ميل 1:12», «درجات المدخل، 3 قوائم».

    A written slope the ramp's drawn run and rise do not give is not printed: the
    measured one is, said to be measured (review 52, acs_site_features._access)."""
    name = f["name"] or SITE_WORDS[f["kind"]]
    if f["kind"] == "ramp" and f.get("slope") and f.get("slope_stated"):
        return "%s، ميل مقاس %s" % (name, f["slope"])
    if f["kind"] == "ramp" and f.get("slope"):
        return "%s، ميل %s" % (name, f["slope"])
    if f["kind"] == "steps" and f.get("risers"):
        n = f["risers"]
        return "%s، %s" % (name, "قائمة واحدة" if n == 1 else "قائمتان" if n == 2 else "%d قوائم" % n
                           if n <= 10 else "%d قائمة" % n)
    return name


def _access_marks(f) -> dict:
    """The way up of a ramp or steps on the plan: an arrow from the low end to the
    high end along its direction, and for steps a line at each tread's edge."""
    x, z, w, d = f["rect"]
    direction = f.get("direction")
    if direction is None:
        return {"arrow": None, "treads": []}
    along_z = direction in ("N", "S")
    length = d if along_z else w
    sign = 1.0 if direction in ("S", "E") else -1.0
    cx, cz = x + w / 2, z + d / 2
    lo = -sign * (length / 2 - min(0.15, length / 6))
    hi = sign * (length / 2 - min(0.15, length / 6))
    arrow = ([_q(cx), _q(cz + lo)], [_q(cx), _q(cz + hi)]) if along_z else ([_q(cx + lo), _q(cz)], [_q(cx + hi), _q(cz)])
    treads = []
    n = f.get("risers") if f["kind"] == "steps" else None
    if n and n > 1:
        for k in range(1, n):
            t = (z if along_z else x) + length * k / n
            treads.append([[_q(x), _q(t)], [_q(x + w), _q(t)]] if along_z else [[_q(t), _q(z)], [_q(t), _q(z + d)]])
    return {"arrow": [list(arrow[0]), list(arrow[1])], "treads": treads}


def _site_label_band(rect, covers) -> list:
    """Where a feature's label goes: its centre, or beside what covers the centre (a
    pool, or a surface painted after this one: the largest of them first). The band
    beside one cover is narrowed again while another still covers its centre."""
    x, z, w, d = rect
    band = (x, z, x + w, z + d)
    covers = sorted(covers, key=lambda p: -(p[2] - p[0]) * (p[3] - p[1]))
    for _ in range(4):
        cx, cz = (band[0] + band[2]) / 2, (band[1] + band[3]) / 2
        hit = next((p for p in covers if p[0] < cx < p[2] and p[1] < cz < p[3]), None)
        if hit is None:
            break
        bands = [(band[0], band[1], band[2], hit[1]), (band[0], hit[3], band[2], band[3]),
                 (band[0], band[1], hit[0], band[3]), (hit[2], band[1], band[2], band[3])]
        bands = [b for b in bands if b[2] - b[0] > 1e-6 and b[3] - b[1] > 1e-6]
        if not bands:
            break
        band = max(bands, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    return list(band)


PARKING_WORD = "موقف"


def parking_words(n: int) -> str:
    """«موقف واحد», «موقفان», «3 مواقف», «12 موقفًا»: a surface that states its number of bays.
    "" for none: the caller then writes no label rather than «0 موقفًا»."""
    return ar_count(n, "موقف واحد", "موقفان", "مواقف", "موقفًا") if n and n > 0 else ""


def _site(model: dict, level: dict, surface_roles=()):
    """(site drawing or None, skipped rows) for one level; only the ground floor shows the site."""
    if level.get("index") != 0 or level.get("kind") == "roof":
        return None, []
    site = model.get("site")
    plan, gates, not_drawn = SITE.survey(site, industrial=SITE.is_industrial(model))
    # Reuse the normal paint order, including holes over basins. A second
    # record of a basin already in the site survey cannot add a second pool.
    for surface in surface_roles:
        x, z, w, d = surface["rect"]
        if any(max(x, a) < min(x + w, a + u) - TOL and max(z, b) < min(z + d, b + v) - TOL
               for item in plan if item["kind"] == surface["kind"]
               for a, b, u, v in [item["rect"]]):
            continue
        plan.append(surface)
    skipped = [{"site_item": row["kind"], "id": row["id"], "name": row["name"], "reason": row["reason"]}
               for row in not_drawn]
    access = SITE.access_layout(site)
    if not plan and not gates and not access.get("stalls"):
        return None, skipped
    plan = _site_paint_order(plan)

    def box(f):
        return (f["rect"][0], f["rect"][1], f["rect"][0] + f["rect"][2], f["rect"][1] + f["rect"][3])

    pools = [box(f) for f in plan if f["kind"] == "pool"]
    features = []
    bays = [f for f in plan if f.get("parking")]
    for index, f in enumerate(plan):
        x, z, w, d = f["rect"]
        own = (x, z, x + w, z + d)
        # A pool is painted last and opens the surfaces it crosses (a deck rings it).
        xs, zs, cells = _grid([own], [] if f["kind"] == "pool" else pools)
        if not cells:
            skipped.append({"site_item": f["kind"], "id": f["source_id"], "name": f["name"],
                            "reason": "COVERED_BY_POOL"})
            continue
        if f["kind"] == "pool":
            label = "%s %s × %s م" % (f["name"] or "مسبح", "%g" % w, "%g" % d)
        elif f["kind"] in SITE.ACCESS_KINDS:
            label = _access_label(f)
        else:
            label = f["name"] if f["kind"] != "paving" else ""
        # The name goes beside a pool, and beside any surface painted over this one.
        over = [box(g) for g in plan[index + 1:] if g["kind"] != "pool"]
        band = _site_label_band(f["rect"], over if f["kind"] == "pool" else pools + over)
        entry = {"kind": f["kind"], "id": f["id"], "source_id": f["source_id"], "name": f["name"],
                 "rect": [_q(v) for v in f["rect"]], "loops": _loops(xs, zs, cells),
                 "area_m2": _q(_cells_area(xs, zs, cells)),
                 "label": label if label and w * d >= SITE_LABEL_MIN_AREA_M2 else "",
                 "label_at": [_q((band[0] + band[2]) / 2), _q((band[1] + band[3]) / 2)],
                 "label_fit_w_m": _q(band[2] - band[0])}
        if "room_id" in f:
            entry["room_id"] = f["room_id"]
            entry["label"] = ""   # the original numbered space already carries its name
        elif f["kind"] == "pool":
            entry["depth_m"] = _q(f["depth"])
        if f["kind"] in SITE.ACCESS_KINDS:
            entry.update({"from_m": f["from_m"], "to_m": f["to_m"], "direction": f["direction"]})
            entry["risers" if f["kind"] == "steps" else "slope"] = f["risers" if f["kind"] == "steps" else "slope"]
            entry.update(_access_marks(f))
            if d > w * 1.5:   # a long narrow ramp along z: its name runs along it
                entry["label_vertical"] = True
                entry["label_fit_h_m"] = _q(band[3] - band[1])
        if f.get("parking"):
            # A parking bay is named «موقف» (numbered when the plot has several);
            # plan_ops fits the name inside the bay, clear of every other lettering.
            entry["parking_label"] = (parking_words(f["bays"]) if f.get("bays") else
                                      "%s %d" % (PARKING_WORD, bays.index(f) + 1) if len(bays) > 1 else PARKING_WORD)
        features.append(entry)
    return {"features": features,
            **({"access": access} if access.get("walls") or access.get("stalls") else {}),
            "gates": [{"name": g["name"], "edge": g["edge"], "a": [_q(v) for v in g["a"]],
                       "b": [_q(v) for v in g["b"]], "width_m": _q(g["width"])} for g in gates]}, skipped


def model_extents(model: dict) -> list:
    """Union of the site and every room (+ half a wall) over all levels: one sheet frame per set."""
    t = float(model["wall_t"]) if _num(model.get("wall_t")) and model["wall_t"] > 0 else 0.15
    boxes = []
    site = model.get("site") if isinstance(model.get("site"), dict) else {}
    if _num(site.get("w")) and _num(site.get("d")) and site["w"] > 0 and site["d"] > 0:
        boxes.append((0.0, 0.0, float(site["w"]), float(site["d"])))
    for level in model.get("levels") or []:
        floor = model.get("floors", {}).get(level.get("template")) if isinstance(level, dict) else None
        for room in (floor or {}).get("rooms") or []:
            rect = room.get("rect") if isinstance(room, dict) else None
            if isinstance(rect, list) and len(rect) == 4 and all(_num(v) for v in rect):
                x, z, w, d = rect
                boxes.append((x - t / 2, z - t / 2, x + w + t / 2, z + d + t / 2))
                if RS.has_shape(room) and RS.bounds(room):         # a bay out to its outer face
                    b = RS.bounds(room)
                    boxes.append((b[0] - t / 2, b[1] - t / 2, b[2] + t / 2, b[3] + t / 2))
    if not boxes:
        raise PlanError("INVALID_GEOMETRY", "Plan has no measurable extent")
    return [_q(min(b[0] for b in boxes)), _q(min(b[1] for b in boxes)),
            _q(max(b[2] for b in boxes)), _q(max(b[3] for b in boxes))]


def sheet_for(model: dict) -> dict:
    extents = model_extents(model)
    chosen = STD.choose_sheet(extents[2] - extents[0], extents[3] - extents[1])
    pw, ph = chosen["paper_mm"]
    frame = STD.SHEET_FRAME_MM
    margin = STD.DIMENSION["margin_mm"]
    k = 1000.0 / chosen["scale"]
    ax0, ax1 = frame["left"] + 4.0, pw - frame["right"] - STD.TITLE_BLOCK_WIDTH_MM - 4.0
    ay0, ay1 = frame["top"] + 4.0, ph - frame["bottom"] - 4.0
    bw = (extents[2] - extents[0]) * k + 2 * margin
    bh = (extents[3] - extents[1]) * k + 2 * margin + 18.0
    ox = ax0 + max(0.0, (ax1 - ax0 - bw) / 2) + margin
    oy = ay0 + max(0.0, (ay1 - ay0 - bh) / 2) + margin
    chosen.update({"extents_m": extents, "mm_per_m": k, "origin_mm": [round(ox, 4), round(oy, 4)],
                   "drawing_area_mm": [ax0, ay0, ax1, ay1]})
    return chosen


class Paper:
    """Model (x, z) metres to sheet millimetres (y down) and back."""

    def __init__(self, sheet: dict):
        self.k = sheet["mm_per_m"]
        self.ex, self.ez = sheet["extents_m"][0], sheet["extents_m"][1]
        self.ox, self.oy = sheet["origin_mm"]
        self.scale = sheet["scale"]
        self.area = sheet.get("drawing_area_mm")   # the plan's part of the sheet (mm)

    def to_paper(self, point) -> tuple[float, float]:
        return (self.ox + (point[0] - self.ex) * self.k, self.oy + (point[1] - self.ez) * self.k)

    def to_model(self, point) -> tuple[float, float]:
        return (self.ex + (point[0] - self.ox) / self.k, self.ez + (point[1] - self.oy) / self.k)

    def m(self, paper_mm: float) -> float:
        return paper_mm / self.k


# ---------------------------------------------------------------------------
# Draw operations
# ---------------------------------------------------------------------------
# Every op has "space": "model" (x, z metres) or "paper" (mm, y down), a layer
# and op-specific fields. Text sizes are always paper millimetres.
def _line(layer, a, b, space="model"):
    return {"op": "line", "layer": layer, "a": list(a), "b": list(b), "space": space}


def _text(layer, text, at, size, anchor="middle", rotate=0.0, space="model", halo=False, role=None):
    op = {"op": "text", "layer": layer, "text": str(text), "at": list(at), "size": size,
          "anchor": anchor, "rotate": rotate, "space": space, "halo": halo}
    if role:
        op["role"] = role
    return op


TAG_GAP_MM = 0.75


def _two_lines(text: str):
    """The name split at the word boundary that balances its two lines, or None."""
    words = str(text).split()
    if len(words) < 2:
        return None
    splits = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    return list(min(splits, key=lambda pair: max(text_width_mm(pair[0], 1.0), text_width_mm(pair[1], 1.0))))


def _tag_room(tag: dict, paper: Paper) -> tuple[float, float]:
    """The room's width and height on paper that its tag may take (mm)."""
    fit_w, fit_h = tag.get("fit_m") or (tag["clear_w_m"], tag["clear_d_m"])
    return fit_w * paper.k - 2.0, fit_h * paper.k - 1.0


def tag_name_fit(tag: dict, paper: Paper) -> tuple[list, float, bool]:
    """(lines, size, by_number): the room's name as it is drawn inside the room.

    Live QA 2026-11-30 (N-8): the small warehouse rooms S6–S11 drew their names,
    areas and sizes over each other, each wider than its room at the smallest
    lettering. The name is drawn as large as fits, down to the minimum lettering,
    on one line or two; when neither fits, the room's number stands in its place
    and the sheet's area schedule («جدول المساحات», which lists every number with
    its name) is its legend. A label never runs past its room's width."""
    sizes = STD.TEXT_HEIGHT_MM
    room_w, room_h = _tag_room(tag, paper)
    top, least = sizes["room_name"], sizes["minimum"]
    for lines in ([tag["label"]], _two_lines(tag["label"])):
        if not lines:
            continue
        widest = max(text_width_mm(line, 1.0) for line in lines)
        tall = 1.45 * len(lines) + TAG_GAP_MM * (len(lines) - 1) / top
        size = min(top, room_w / widest if widest > 0 else top, room_h / tall if room_h > 0 else 0.0)
        if size >= least - 1e-9:
            return lines, size, False
    number = tag["number"]
    size = max(least, min(top, room_w / max(text_width_mm(number, 1.0), 1e-9), room_h / 1.45 if room_h > 0 else least))
    return [number], size, True


def _tag_ops(tag: dict, paper: Paper) -> list:
    """Room name, number/area and size, fitted inside the room on paper: each line
    as large as fits its room, down to the minimum lettering, or left out.

    Owner decision 2026-12-01 (acs_room_dimensions): a room's label gives its
    clear size between the wall faces and its net area («5.75 × 5.50» is a
    kitchen 5.75 m between its finished inside faces), as the page does; a size
    on the wall centrelines is only ever written as such («محوري …»). The area
    schedule keeps both areas under their own headings."""
    sizes = STD.TEXT_HEIGHT_MM
    if "merged_into" in tag:
        return []                      # a piece of the roof deck: the deck is named once
    room_w, room_h = _tag_room(tag, paper)
    names, name_size, by_number = tag_name_fit(tag, paper)
    lines = [(name, name_size, "A-FLOR-IDEN", "name") for name in names]
    area = fmt_area(tag["net_area_m2"]) if by_number else room_area_label(tag["number"], tag["net_area_m2"])
    extra = [(area, sizes["room_area"], "A-AREA-IDEN", "area"),
             (RD.size_label(tag["clear_w_m"], tag["clear_d_m"]), sizes["note"], "A-AREA-IDEN", "size")]
    if tag.get("merged"):              # the whole roof deck: its total area, not one piece's size
        extra = [(room_area_label(schedule_tags({"tags": [tag]})[0]["number"], tag["merged"]["net_area_m2"]),
                  sizes["room_area"], "A-AREA-IDEN", "area")]
    if "floor_level_m" in tag:  # a split-level room: its own finished floor
        extra.insert(1, ("منسوب %+.2f م" % (tag["floor_level_m"] + 0.0), sizes["note"], "A-AREA-IDEN", "level"))
    if "shape" in tag:          # a room with bays or chamfers: how its area adds up (clear)
        extra.append((tag["shape"]["area_parts"], sizes["note"], "A-AREA-IDEN", "area_parts"))
    gap = TAG_GAP_MM
    for text, size, layer, role in extra:
        width = text_width_mm(text, size)
        if width > room_w:
            size = size * room_w / width if room_w > 0 else 0.0
        if size < sizes["minimum"] - 1e-9:
            break                      # a line that cannot fit is left out, with the ones after it
        if sum(1.45 * s for _, s, _, _ in lines) + 1.45 * size + gap * len(lines) > room_h:
            break
        lines.append((text, size, layer, role))
    total = sum(1.45 * s for _, s, _, _ in lines) + gap * (len(lines) - 1)
    cx, cy = paper.to_paper(tag["center"])
    y = cy - total / 2
    ops = []
    for text, size, layer, role in lines:
        y += 1.15 * size  # room for Arabic ascenders above the cap height
        ops.append(_text(layer, text, paper.to_model((cx, y)), round(size, 3), halo=True, role=role))
        if role == "area_parts":
            ops[-1]["optional"] = True   # a lettering a font lacks leaves this line out, not the sheet
        y += 0.3 * size + gap
    return ops


def dim_ops(chain: dict, paper: Paper) -> list:
    """Expand one dimension chain into dimension segment ops (model space)."""
    dim = STD.DIMENSION
    side = chain["side"]
    outward = -1 if side in ("N", "W") else 1
    offset = paper.m(dim["first_offset_mm"] + chain["rank"] * dim["chain_spacing_mm"])
    line = chain["face"] + outward * offset
    ops = []
    points = chain["points"]
    flip = False
    for a, b in zip(points, points[1:]):
        text = fmt_length(b - a)
        short = text_width_mm(text, dim_text_size()) + 1.0 > (b - a) * paper.k
        flip = (not flip) if short else False
        ops.append({"op": "dim", "layer": "A-ANNO-DIMS", "space": "model", "axis": "x" if side in ("N", "S") else "z",
                    "a": _q(a), "b": _q(b), "face": chain["face"], "line": _q(line), "outward": outward,
                    "text": text, "flip": flip, "chain": chain["kind"], "side": side})
    return ops


def dim_text_size() -> float:
    return STD.TEXT_HEIGHT_MM["dimension"]


def expand_dim(op: dict, paper: Paper) -> list:
    """Extension lines, dimension line, ticks and text of one segment (model space)."""
    dim = STD.DIMENSION
    m = paper.m
    axis, a, b, face, line, out = op["axis"], op["a"], op["b"], op["face"], op["line"], op["outward"]

    def pt(u, v):
        return [u, v] if axis == "x" else [v, u]

    ops = []
    for u in (a, b):
        ops.append(_line("A-ANNO-DIMS", pt(u, face + out * m(dim["extension_gap_mm"])),
                         pt(u, line + out * m(dim["extension_beyond_mm"]))))
        h = m(dim["tick_mm"]) / 2 / math.sqrt(2)
        # A tick reads lower-left to upper-right on paper (z grows downward).
        ops.append(_line("A-ANNO-DIMS", pt(u - h, line + h) if axis == "x" else [line - h, u + h],
                         pt(u + h, line - h) if axis == "x" else [line + h, u - h]))
    over = m(dim["line_overrun_mm"])
    ops.append(_line("A-ANNO-DIMS", pt(a - over, line), pt(b + over, line)))
    ops.append(_dim_figure(op, paper))
    return ops


def _dim_figure(op: dict, paper: Paper) -> dict:
    """The figure stays centred between its own extension lines on either side of the chain."""
    size = dim_text_size()
    gap = paper.m(STD.DIMENSION["text_gap_mm"])
    mid = (op["a"] + op["b"]) / 2
    offset = op["line"] + gap + paper.m(size) if op["flip"] else op["line"] - gap
    if op["axis"] == "x":
        return _text("A-ANNO-DIMS", op["text"], [mid, offset], size, halo=True)
    return _text("A-ANNO-DIMS", op["text"], [offset, mid], size, rotate=90.0, halo=True)


def _site_ops(site, paper: Paper, ops: dict, room_texts: tuple = ()) -> None:
    """Site tones, outlines, gate markers and labels; labels may be dropped by a font (optional).

    ``room_texts``: the paper boxes of the rooms' own labels. A surface drawn inside a
    room (a pool in a courtyard) has that room's label at its centre, so its name moves
    to the nearest clear place inside the surface; a name that crosses no room label
    stays exactly where it was."""
    if not site:
        return
    sizes = STD.TEXT_HEIGHT_MM
    for f in site["features"]:
        layer = STD.site_kind_layer(f["kind"])
        meta = {"site_kind": f["kind"], "site_id": f["id"], "site_name": f["name"]}
        ops["site"].append(dict({"op": "fill", "layer": layer, "loops": f["loops"], "space": "model"}, **meta))
        ops["site"].append(dict({"op": "loops", "layer": layer, "loops": f["loops"], "space": "model"}, **meta))
        for a, b in f.get("treads") or []:
            ops["site"].append(dict(_line(layer, a, b), **meta))
        if f.get("arrow"):
            # The way up: a line from the low end with a head at the high end.
            (ax, az), (bx, bz) = f["arrow"]
            length = math.hypot(bx - ax, bz - az)
            if length > 1e-6:
                ux, uz = (bx - ax) / length, (bz - az) / length
                head = min(paper.m(2.0), length / 3)
                ops["site"].append(dict(_line(layer, [ax, az], [bx, bz]), **meta))
                for side in (1.0, -1.0):
                    ops["site"].append(dict(_line(layer, [bx, bz], [bx - head * (ux - side * uz * 0.6),
                                                                    bz - head * (uz + side * ux * 0.6)]), **meta))
        if f["label"]:
            size = sizes["room_area"]
            vertical = bool(f.get("label_vertical"))
            room = (f["label_fit_h_m"] if vertical else f["label_fit_w_m"]) * paper.k - 2.0
            width = text_width_mm(f["label"], size)
            if width > room > 0:
                size = max(sizes["minimum"], size * room / width)
            cx, cy = paper.to_paper(f["label_at"])
            if vertical:
                text = _text("A-SITE-IDEN", f["label"], paper.to_model((cx + size / 2, cy)), round(size, 3),
                             rotate=90.0, halo=True, role="site_" + f["kind"])
            else:
                text = _text("A-SITE-IDEN", f["label"], paper.to_model((cx, cy + size / 2)), round(size, 3),
                             halo=True, role="site_" + f["kind"])
                # Live 2026-12-05 (a courtyard villa): «مسبح 9 × 5.7 م» was written over the
                # courtyard's «S24 · 110.56 m2» (now «م²»), both at the same centre.
                if any(_overlaps(_text_box(text, paper), box) for box in room_texts):
                    x, z, w, d = f["rect"]
                    (ax, ay), (bx, by) = paper.to_paper((x, z)), paper.to_paper((x + w, z + d))
                    inside = (min(ax, bx) + 1.0, min(ay, by) + 1.0, max(ax, bx) - 1.0, max(ay, by) - 1.0)
                    moved = _fit_label(f["label"], f["label_at"], inside, list(room_texts), paper,
                                       layer="A-SITE-IDEN", role="site_" + f["kind"], top=round(size, 3))
                    if moved is not None:
                        text = moved
            text["optional"] = True  # a name the PDF font cannot draw drops its label, never the sheet
            ops["site_texts"].append(text)
    access = site.get("access", {})
    for layer, boxes in (("A-SITE-WALL", [wall["rect"] for wall in access.get("walls", [])]),
                         ("A-SITE-PARK", access.get("stalls", []))):
        for x, z, w, d in boxes:
            corners = [[x, z], [x+w, z], [x+w, z+d], [x, z+d]]
            for a, b in zip(corners, corners[1:]+corners[:1]):
                ops["site"].append(_line(layer, a, b))
    inward = {"N": (0.0, 1.0), "S": (0.0, -1.0), "W": (1.0, 0.0), "E": (-1.0, 0.0)}
    for gate in site["gates"]:
        nx, nz = inward[gate["edge"]]
        tick = paper.m(1.8)
        a, b = gate["a"], gate["b"]
        ops["site"].append(_line("A-SITE-GATE", a, b))
        for end in (a, b):
            ops["site"].append(_line("A-SITE-GATE", end, [end[0] + nx * tick, end[1] + nz * tick]))
        size = sizes["minimum"]
        mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
        cx, cy = paper.to_paper([mid[0] + nx * paper.m(2.5), mid[1] + nz * paper.m(2.5)])
        anchor = {"W": "start", "E": "end"}.get(gate["edge"], "middle")
        baseline = cy + (size if gate["edge"] == "N" else 0.0 if gate["edge"] == "S" else size / 2)
        text = _text("A-SITE-IDEN", gate["name"] or "بوابة", paper.to_model((cx, baseline)), size,
                     anchor=anchor, halo=True, role="site_gate")
        text["optional"] = True
        ops["site_texts"].append(text)


# ---------------------------------------------------------------------------
# Stair direction labels (live QA 2026-11-30, A4-1)
# ---------------------------------------------------------------------------
# The warehouse PDF drew «صعود» across the stair rooms' walls and door swings
# (S6, S11) and, for the short level-change steps (S16), on the next room's
# name, where that name's halo cut it to «معو…». A stair's direction label now
# obeys the room tags' rules: it lies inside its stair room's clear rectangle,
# as large as fits down to the minimum lettering, never over a room's lettering,
# another stair label, the arrow's dot and head or a door's swing; where no
# place is left the arrow alone says the direction.
STAIR_LABEL_INSET_MM = 0.5     # clear of the wall faces
STAIR_LABEL_GAP_MM = 0.3       # clear of other lettering and symbols
STAIR_LABEL_STEP_MM = 0.1      # lettering sizes tried, largest first


def _text_box(op: dict, paper: Paper) -> tuple:
    """A text op's ink box on paper (mm, y down), as _tag_ops sets its lines. A text
    turned 90 degrees (a dimension along z) reads up the sheet, its top to the left."""
    cx, cy = paper.to_paper(op["at"]) if op.get("space", "model") == "model" else op["at"]
    width = text_width_mm(op["text"], op["size"])
    if op.get("rotate"):
        low = {"start": cy - width, "end": cy}.get(op.get("anchor"), cy - width / 2)
        return (cx - 1.15 * op["size"], low, cx + 0.3 * op["size"], low + width)
    left = {"start": cx, "end": cx - width}.get(op.get("anchor"), cx - width / 2)
    return (left, cy - 1.15 * op["size"], left + width, cy + 0.3 * op["size"])


def _overlaps(a: tuple, b: tuple, gap: float = 0.0) -> bool:
    return min(a[2], b[2]) + gap > max(a[0], b[0]) and min(a[3], b[3]) + gap > max(a[1], b[1])


def _stair_room_box(draft: dict, point, paper: Paper) -> tuple | None:
    """The clear rectangle on paper of the smallest room holding ``point``."""
    half = (draft.get("wall_thickness_m") or 0.0) / 2
    best = None
    for tag in draft["tags"]:
        x, z, w, d = tag["rect"]
        if x - TOL <= point[0] <= x + w + TOL and z - TOL <= point[1] <= z + d + TOL and (best is None or w * d < best[0]):
            present = set(tag.get("walls_present") or ())
            clear = (x + half * ("W" in present), z + half * ("N" in present),
                     x + w - half * ("E" in present), z + d - half * ("S" in present))
            best = (w * d, clear)
    if best is None:
        return None
    x0, y0 = paper.to_paper(best[1][:2])
    x1, y1 = paper.to_paper(best[1][2:])
    inset = STAIR_LABEL_INSET_MM
    return (x0 + inset, y0 + inset, x1 - inset, y1 - inset)


def _stair_obstacles(draft: dict, paper: Paper) -> list:
    """Paper boxes a stair label keeps clear of: arrow dots and heads, door swings."""
    boxes = []
    for stair in draft["stairs"]:
        for arrow in stair["arrows"]:
            pts = arrow["points"]
            r = 0.6
            cx, cy = paper.to_paper(pts[0])
            boxes.append((cx - r, cy - r, cx + r, cy + r))
            (ax, ay), (bx, by) = paper.to_paper(pts[-2]), paper.to_paper(pts[-1])
            length = math.hypot(bx - ax, by - ay) or 1.0
            ux, uy = (bx - ax) / length, (by - ay) / length
            head = [(bx, by), (bx - ux * 2.5 - uy * 0.9, by - uy * 2.5 + ux * 0.9),
                    (bx - ux * 2.5 + uy * 0.9, by - uy * 2.5 - ux * 0.9)]
            boxes.append((min(p[0] for p in head), min(p[1] for p in head),
                          max(p[0] for p in head), max(p[1] for p in head)))
    for door in draft["doors"]:
        for leaf in door["leaves"]:
            pts = [paper.to_paper(leaf[k]) for k in ("hinge", "open", "closed")]
            boxes.append((min(p[0] for p in pts), min(p[1] for p in pts),
                          max(p[0] for p in pts), max(p[1] for p in pts)))
    return boxes


def _stair_label(label: str, preferred, room: tuple | None, taken: list, paper: Paper) -> dict | None:
    """The label's text op inside ``room`` nearest ``preferred``, as large as fits
    down to the minimum lettering and clear of ``taken``; None: the arrow alone."""
    return _fit_label(label, preferred, room, taken, paper)


def _fit_label(label: str, preferred, room: tuple | None, taken: list, paper: Paper, *,
               layer: str = "A-FLOR-STRS", role: str = "stair_label", top: float | None = None) -> dict | None:
    """A label inside the paper box ``room``, nearest ``preferred``, as large as fits
    from ``top`` down to the minimum lettering and clear of every box in ``taken``;
    None when no place is left (the stair labels' rules, A4-1)."""
    if room is None or room[2] <= room[0] or room[3] <= room[1]:
        return None
    px, py = paper.to_paper(preferred)
    top, least = top or STD.TEXT_HEIGHT_MM["dimension"], STD.TEXT_HEIGHT_MM["minimum"]
    steps = int(round((top - least) / STAIR_LABEL_STEP_MM))
    for k in range(steps + 1):
        size = round(top - k * STAIR_LABEL_STEP_MM, 3)
        w, h = text_width_mm(label, size), 1.45 * size
        lo_x, hi_x = room[0] + w / 2, room[2] - w / 2
        lo_y, hi_y = room[1] + h / 2, room[3] - h / 2
        if lo_x > hi_x + 1e-9 or lo_y > hi_y + 1e-9:
            continue
        # The box centre sits 0.425 × size above the baseline (1.15 up, 0.3 down).
        want = (min(max(px, lo_x), hi_x), min(max(py - 0.425 * size, lo_y), hi_y))
        nx = max(1, int(math.ceil((hi_x - lo_x) / 0.25)))
        ny = max(1, int(math.ceil((hi_y - lo_y) / 0.25)))
        xs = [lo_x + (hi_x - lo_x) * i / nx for i in range(nx + 1)] if hi_x > lo_x else [lo_x]
        ys = [lo_y + (hi_y - lo_y) * j / ny for j in range(ny + 1)] if hi_y > lo_y else [lo_y]
        spots = sorted(((x, y) for x in xs for y in ys),
                       key=lambda c: (math.hypot(c[0] - want[0], c[1] - want[1]), c[1], c[0]))
        for cx, cy in [want] + spots:
            box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            if not any(_overlaps(box, other, STAIR_LABEL_GAP_MM) for other in taken):
                at = paper.to_model((cx, cy + 0.425 * size))
                return _text(layer, label, [_q(at[0]), _q(at[1])], size, halo=True, role=role)
    return None


def _dim_text_boxes(dims: list, paper: Paper) -> list:
    return [_text_box(_dim_figure(op, paper), paper) for op in dims]


def _separate_dim_figures(dims: list, paper: Paper, fixed: list, access: tuple = ()) -> bool:
    """Stagger crowded figures without shifting, shrinking or dropping a measurement.

    Two neighbouring chains can each fit on their own while a short segment's
    decimal is covered by a figure on the next chain. Try each side of that
    conflict. Flipping one figure may require flipping its neighbour too.
    Commit the smaller successful set together, leaving unrelated labels alone.
    Return True if the sheet still needs a warning about crowded figures.
    """
    if len(dims) < 2 and not access:
        return False
    boxes = _dim_text_boxes(dims, paper)
    other = _dim_text_boxes([dict(d, flip=not d["flip"]) for d in dims], paper)
    # A small paper-space index covers both positions and their white margins.
    # No grid is allocated for empty parts of the sheet.
    nearby = [[] for _ in dims]
    cells, dense = {}, set()
    for i, (a, b) in enumerate(zip(boxes, other)):
        def band(k):
            lo = min(a[k], b[k]) - TAG_GAP_MM
            hi = max(a[k + 2], b[k + 2]) + TAG_GAP_MM
            return range(math.floor(lo / 10), math.floor(hi / 10) + 1)
        seen = set()
        for x in band(0):
            for y in band(1):
                cell = cells.setdefault((x, y), [])
                # Do not build a quadratic graph for hundreds of figures
                # condensed into 10 mm. Neither side can fit that many.
                if len(cell) >= 32:
                    dense.update(cell)
                    dense.add(i)
                    continue
                seen.update(cell)
                cell.append(i)
        for j in sorted(seen):
            nearby[i].append(j)
            nearby[j].append(i)

    def try_flip(start):
        pending, moved = [start], {start}
        while pending:
            i = pending.pop()
            if i in dense or len(moved) > 32:
                return None
            box = other[i]
            area = paper.area
            if area and not (area[0] <= box[0] and area[1] <= box[1] and box[2] <= area[2] and box[3] <= area[3]):
                return None
            if any(_overlaps(box, b, TAG_GAP_MM) for b in fixed):
                return None
            if any(_overlaps(box, b, STAIR_LABEL_GAP_MM) for b in access):
                return None
            for j in nearby[i]:
                if j in moved:
                    if _overlaps(box, other[j], TAG_GAP_MM):
                        return None
                elif _overlaps(box, boxes[j], TAG_GAP_MM):
                    moved.add(j)
                    pending.append(j)
        return moved

    def flip(indices):
        for k in indices:
            dims[k]["flip"] = not dims[k]["flip"]
            boxes[k], other[k] = other[k], boxes[k]

    for i, near in enumerate(nearby):
        # The number of risers and the measured slope belong on the
        # entrance itself. Reserve the label before shifting the figure.
        if any(_overlaps(boxes[i], b, STAIR_LABEL_GAP_MM) for b in access):
            flip(try_flip(i) or ())
        for j in near:
            if i <= j or not _overlaps(boxes[i], boxes[j], TAG_GAP_MM):
                continue
            choices = [s for s in (try_flip(i), try_flip(j)) if s]
            if choices:
                flip(min(choices, key=len))
    return bool(dense) or any(_overlaps(boxes[i], boxes[j]) for i, near in enumerate(nearby)
                              for j in near if j < i)


def _clear_site_dimensions(site, ops: dict, paper: Paper, taken: list) -> None:
    """Keep site names and the crossing dimension figures legible.

    Move only a conflicting name, within the same exposed surface. The
    numbered rooms, gate markers, dimension chains and geometry stay fixed.
    """
    labels = ops["site_texts"]
    if not labels or not ops["dims"]:
        return
    dims = _dim_text_boxes(ops["dims"], paper)
    boxes = [_text_box(t, paper) for t in labels]
    occupied = taken + [_text_box(t, paper) for t in ops["texts"]] + dims
    features = site["features"]
    # _site_ops emits the named features in paint order, then the gates.
    indexed = [(i, f) for i, f in enumerate(features) if f.get("label")]
    for j, box in enumerate(boxes):
        if not any(_overlaps(box, b) for b in dims):
            continue
        avoid = occupied + boxes[:j] + boxes[j + 1:]
        if j < len(indexed):
            i, feature = indexed[j]
            if feature["kind"] not in ("green", "deck", "pool", "ramp", "steps"):
                continue
            x, z, w, d = feature["rect"]
            x0, y0 = paper.to_paper((x, z))
            x1, y1 = paper.to_paper((x + w, z + d))
            for other in features[i + 1:]:
                a, b, u, v = other["rect"]
                avoid.append((*paper.to_paper((a, b)), *paper.to_paper((a + u, b + v))))
        else:
            # A gate name can slide along its own opening only.
            gate = site["gates"][j - len(indexed)]
            (ax, ay), (bx, by) = paper.to_paper(gate["a"]), paper.to_paper(gate["b"])
            if gate["edge"] in ("W", "E"):
                x0, y0, x1, y1 = box[0], min(ay, by), box[2], max(ay, by)
            else:
                x0, y0, x1, y1 = min(ax, bx), box[1], max(ax, bx), box[3]
        cx, cy = paper.to_paper(labels[j]["at"])
        # Bounded paper-space search. No grid proportional to the plot area.
        for step in range(1, 31):
            r = step * .5
            for dx, dy in [(0, -r), (0, r), (-r, 0), (r, 0)]:
                moved = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
                if moved[0] < x0 or moved[1] < y0 or moved[2] > x1 or moved[3] > y1:
                    continue
                if any(_overlaps(moved, b, TAG_GAP_MM) for b in avoid):
                    continue
                labels[j]["at"] = paper.to_model((cx + dx, cy + dy))
                boxes[j] = moved
                break
            else:
                continue
            break


def _plot_dim_ops(draft: dict, paper: Paper) -> list:
    """The plot's width and depth (J3-9), each one chain beyond the building's own
    chains on its side, kept to the plan's part of the sheet."""
    plot, dim = draft.get("plot"), STD.DIMENSION
    if not plot:
        return []
    out = []
    for side in plot["sides"]:
        face = {"N": 0.0, "S": plot["d"], "W": 0.0, "E": plot["w"]}[side]
        outward = -1 if side in ("N", "W") else 1
        # How far beyond the plot line (mm) the building's outermost chain on this side lies.
        reach = [outward * (c["face"] - face) * paper.k + dim["first_offset_mm"] + c["rank"] * dim["chain_spacing_mm"]
                 for c in draft["chains"] if c["side"] == side]
        rank = 0
        if reach:
            need = (max(reach) + dim["chain_spacing_mm"] - dim["first_offset_mm"]) / dim["chain_spacing_mm"]
            rank = max(0, int(math.ceil(need - 1e-9)))
        chain = {"side": side, "kind": "plot", "rank": rank, "face": _q(face),
                 "points": [0.0, plot["w"] if side in ("N", "S") else plot["d"]]}
        ops = dim_ops(chain, paper)
        boxes = _dim_text_boxes(ops, paper)
        for op in ops:
            for part in expand_dim(op, paper):
                if part["op"] == "line":
                    (ax, ay), (bx, by) = paper.to_paper(part["a"]), paper.to_paper(part["b"])
                    boxes.append((min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))
        area = paper.area
        if area and not all(area[0] <= b[0] and area[1] <= b[1] and b[2] <= area[2] and b[3] <= area[3]
                            for b in boxes):
            continue  # no room on the sheet beyond the building's chains: the plot outline alone
        out.extend(ops)
    return out


def _parking_labels(draft: dict, paper: Paper, ops: dict, taken: list) -> None:
    """«موقف» inside each parking bay (J3-9), by the stair labels' fit rules: as
    large as fits, clear of the rooms' and stairs' lettering, the site's names and
    the dimension figures; a bay with no room left keeps its tone alone."""
    site = draft.get("site")
    features = [f for f in (site or {}).get("features") or [] if f.get("parking_label")]
    if not features:
        return
    boxes = list(taken) + [_text_box(t, paper) for t in ops["texts"] + ops["site_texts"]]
    boxes += _dim_text_boxes(ops["dims"], paper)
    inset = STAIR_LABEL_INSET_MM
    for f in features:
        x, z, w, d = f["rect"]
        (x0, y0), (x1, y1) = paper.to_paper((x, z)), paper.to_paper((x + w, z + d))
        text = _fit_label(f["parking_label"], [x + w / 2, z + d / 2], (x0 + inset, y0 + inset, x1 - inset, y1 - inset),
                          boxes, paper, layer="A-SITE-IDEN", role="site_parking", top=STD.TEXT_HEIGHT_MM["room_area"])
        if text is None:
            continue
        text["optional"] = True  # a name the PDF font cannot draw drops its label, never the sheet
        ops["site_texts"].append(text)
        boxes.append(_text_box(text, paper))


def room_description(tag: dict) -> str:
    """What a screen reader reads for one room of the sheet (the SVG's <desc>), in Arabic
    (round 5: it read «S1 · axis rectangle 4 × 4 m (16.00 m2) · clear 3.85 × 3.85 m · net
    area 14.82 m2»): its number, its rectangle on the wall axes and that area, its clear size
    between the wall faces and its net area."""
    text = "%s · مستطيل على محاور الجدران %s × %s م (%s) · المقاس الصافي %s × %s م · المساحة الصافية %s" % (
        tag["number"], "%g" % tag["rect"][2], "%g" % tag["rect"][3], fmt_area(tag["axis_area_m2"]),
        fmt_length(tag["clear_w_m"]), fmt_length(tag["clear_d_m"]), fmt_area(tag["net_area_m2"]))
    if "shape" in tag:          # its bays and chamfers, and how its net area adds up
        text += " · %s · %s" % (tag["shape"]["words"], tag["shape"]["area_parts"])
    return text


def plan_ops(draft: dict, paper: Paper) -> dict:
    """Ordered draw ops for one level. Phases keep fills under lines and text on top.

    ``site`` (tones, outlines and gate markers, painted first, under the building)
    and ``site_texts`` are empty unless the ground-floor sheet draws the site.
    """
    ops = {"areas": [], "fills": [], "lines": [], "symbols": [], "texts": [], "rooms": [], "dims": [],
           "site": [], "site_texts": []}
    room_ops = [{"op": "room", "layer": "A-AREA", "space": "model", "source_id": tag["source_id"],
                 "label": tag["label"], "rect": tag["rect"], "number": tag["number"],
                 "desc": room_description(tag),
                 "texts": _tag_ops(tag, paper)} for tag in draft["tags"]]
    for op, tag in zip(room_ops, draft["tags"]):
        if "shape" in tag:
            op["path"] = tag["shape"]["outline"]
    taken = [_text_box(t, paper) for op in room_ops for t in op["texts"]] + _stair_obstacles(draft, paper)
    _site_ops(draft.get("site"), paper, ops, tuple(_text_box(t, paper) for op in room_ops for t in op["texts"]))
    for a, b in draft["separations"]:
        ops["areas"].append(_line("A-AREA-BNDY", a, b))
    if draft["walls"]["cut"]:
        ops["fills"].append({"op": "fill", "layer": "A-WALL-PATT", "loops": draft["walls"]["cut"], "space": "model"})
        ops["lines"].append({"op": "loops", "layer": "A-WALL", "loops": draft["walls"]["cut"], "space": "model"})
    if draft["walls"]["low"]:
        ops["lines"].append({"op": "loops", "layer": "A-WALL-PRHT", "loops": draft["walls"]["low"], "space": "model"})
    if draft["walls"]["glazed"]:
        ops["lines"].append({"op": "loops", "layer": "A-GLAZ", "loops": draft["walls"]["glazed"], "space": "model"})
    for a, b in draft["walls"]["glazed_centrelines"]:
        ops["lines"].append(_line("A-GLAZ", a, b))
    if draft["walls"].get("features"):
        _feature_ops(draft, paper, ops, taken)
    for window in draft["windows"]:
        axis, f, a, b, t = window["axis"], window["fixed"], window["a"], window["b"], window["wall_thickness"]
        # Sill lines on both wall faces and a double glazing line on the wall axis.
        offsets = (-t / 2, t / 2, -paper.m(0.35), paper.m(0.35)) if t else (-paper.m(0.35), paper.m(0.35))
        for v in offsets:
            ops["lines"].append(dict(_line("A-GLAZ", _point(axis, a, f + v), _point(axis, b, f + v)),
                                     source_ids=window["source_ids"]))
    for door in draft["doors"]:
        if door["kind"] == "opening" and door["wall_thickness"]:
            # An opening without a leaf: its head above the cut, dashed on both wall faces.
            axis, f, a, b, t = door["axis"], door["fixed"], door["a"], door["b"], door["wall_thickness"]
            for v in (-t / 2, t / 2):
                ops["lines"].append(dict(_line("A-FLOR-OVHD", _point(axis, a, f + v), _point(axis, b, f + v)),
                                         source_ids=door["source_ids"]))
        ops["lines"] += [dict(op, source_ids=door["source_ids"]) for op in _leafless_ops(door)]
        for leaf in door["leaves"]:
            ops["lines"].append(dict(_line("A-DOOR", leaf["hinge"], leaf["open"]), source_ids=door["source_ids"]))
            ops["lines"].append({"op": "arc", "layer": "A-DOOR-SWNG", "c": leaf["hinge"], "r": leaf["radius"],
                                 "from": leaf["open"], "to": leaf["closed"], "space": "model",
                                 "source_ids": door["source_ids"]})
    for door in draft["doors"]:
        if door.get("exit_label"):
            ops["texts"].append(_exit_label(door, paper, draft))
    for dock in draft["docks"]:
        axis, f, a, b, t = dock["axis"], dock["fixed"], dock["a"], dock["b"], dock["wall_thickness"]
        for v in ((-t / 2, t / 2) if t else (0.0,)):
            ops["lines"].append(dict(_line("A-FLOR-OVHD", _point(axis, a, f + v), _point(axis, b, f + v)),
                                     source_ids=dock["source_ids"]))
    for stair in draft["stairs"]:
        for a, b in stair["solid"]:
            ops["lines"].append(_line("A-FLOR-STRS", a, b))
        for a, b in stair["overhead"]:
            ops["lines"].append(_line("A-FLOR-OVHD", a, b))
        if stair["break"]:
            ops["lines"].append(_line("A-FLOR-STRS", *stair["break"]))
        for arrow in stair["arrows"]:
            pts = arrow["points"]
            for a, b in zip(pts, pts[1:]):
                ops["lines"].append(_line("A-FLOR-STRS", a, b))
            # Start dot and arrow head (paper-sized, model space).
            ops["symbols"].append({"op": "circle", "layer": "A-FLOR-STRS", "c": pts[0], "r": paper.m(0.6),
                                   "fill": True, "space": "model"})
            (ax, az), (bx, bz) = pts[-2], pts[-1]
            length = math.hypot(bx - ax, bz - az) or 1.0
            ux, uz = (bx - ax) / length, (bz - az) / length
            head, wing = paper.m(2.5), paper.m(0.9)
            ops["symbols"].append({"op": "poly", "layer": "A-FLOR-STRS", "fill": True, "space": "model", "pts": [
                [bx, bz], [bx - ux * head - uz * wing, bz - uz * head + ux * wing],
                [bx - ux * head + uz * wing, bz - uz * head - ux * wing]]})
            text = _stair_label(arrow["label"], arrow["label_at"], _stair_room_box(draft, pts[0], paper), taken, paper)
            if text is not None:  # else the arrow alone says the direction
                taken.append(_text_box(text, paper))
                ops["texts"].append(text)
    for a, b in draft["lifts"]:
        ops["lines"].append(_line("A-FLOR-EVTR", a, b))
    for chain in draft["chains"]:
        ops["dims"].extend(dim_ops(chain, paper))
    ops["dims"].extend(_plot_dim_ops(draft, paper))
    access = tuple(_text_box(t, paper) for t in ops["site_texts"] if t.get("role") in ("site_steps", "site_ramp"))
    if _separate_dim_figures(ops["dims"], paper, taken + [_text_box(t, paper) for t in ops["texts"]], access):
        ops["crowded_dimensions"] = True
    _clear_site_dimensions(draft.get("site"), ops, paper, taken)
    _parking_labels(draft, paper, ops, taken)
    ops["rooms"] = room_ops
    return ops


def _leafless_ops(door: dict) -> list:
    """The symbol of a door that does not swing: a roller door is a dashed line across
    its opening (the curtain above the cut), a sliding door two thin panels that
    overlap in the middle, one behind the other."""
    axis, f, a, b = door["axis"], door["fixed"], door["a"], door["b"]
    if door["kind"] == "roller":
        return [_line("A-FLOR-OVHD", _point(axis, a, f), _point(axis, b, f))]
    if door["kind"] != "sliding":
        return []
    mid, lap = (a + b) / 2, min(SLIDING_LAP_M, (b - a) / 4) / 2
    out = []
    for u0, u1, v0, v1 in ((a, mid + lap, f - SLIDING_PANEL_M, f), (mid - lap, b, f, f + SLIDING_PANEL_M)):
        corners = [_point(axis, u0, v0), _point(axis, u1, v0), _point(axis, u1, v1), _point(axis, u0, v1)]
        out += [_line("A-DOOR", p, q) for p, q in zip(corners, corners[1:] + corners[:1])]
    return out


FEATURE_LAYERS = {"cut": "A-WALL", "low": "A-WALL-PRHT", "glazed": "A-GLAZ"}


def _path(layer, loops, closed=True, **extra):
    return dict({"op": "path", "layer": layer, "loops": loops, "closed": closed, "space": "model"}, **extra)


def _shifted(opening, k):
    """An opening's centre path moved ``k`` of the way to its outer face (-1: its inner
    face). An arc keeps its angle, so its bulge: the faces are concentric."""
    return [[_q(c[0] + (o[0] - c[0]) * k), _q(c[1] + (o[1] - c[1]) * k), c[2]]
            for c, o in zip(opening["centre"], opening["outer"])]


def _fit_block(lines: list, size: float, step: float, preferred, room: tuple | None, taken: list,
               paper: Paper) -> tuple:
    """The model point to centre a block of ``lines`` on: ``preferred`` when its box is
    clear of ``taken``, else the nearest clear place inside the paper box ``room``
    (the stair labels' search, A4-1); ``preferred`` when no place is left."""
    w = max(text_width_mm(text, size) for text in lines)
    h = (len(lines) - 1) * step * paper.k + 1.45 * size
    px, py = paper.to_paper(preferred)
    # A line's box centre sits 0.425 × size above its baseline (1.15 up, 0.3 down).
    py -= 0.425 * size
    spots = [(px, py)]
    if room is not None and room[2] - room[0] >= w and room[3] - room[1] >= h:
        lo_x, hi_x, lo_y, hi_y = room[0] + w / 2, room[2] - w / 2, room[1] + h / 2, room[3] - h / 2
        nx, ny = max(1, int(math.ceil((hi_x - lo_x) / 0.25))), max(1, int(math.ceil((hi_y - lo_y) / 0.25)))
        spots += sorted(((lo_x + (hi_x - lo_x) * i / nx, lo_y + (hi_y - lo_y) * j / ny)
                         for i in range(nx + 1) for j in range(ny + 1)),
                        key=lambda c: (math.hypot(c[0] - px, c[1] - py), c[1], c[0]))
    for cx, cy in spots:
        box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        if not any(_overlaps(box, other, STAIR_LABEL_GAP_MM) for other in taken):
            return paper.to_model((cx, cy + 0.425 * size))
    return preferred


def _feature_ops(draft: dict, paper: Paper, ops: dict, taken: list) -> None:
    """A level's bays and chamfers: each band filled and outlined as a path (arcs as
    arcs), a solid chamfer's corner filled to the outer faces, their doors and
    windows, and each feature's clear sizes written in it."""
    sizes = STD.TEXT_HEIGHT_MM
    for o in draft.get("feature_openings") or []:
        for leaf in o["leaves"]:
            pts = [paper.to_paper(leaf[k]) for k in ("hinge", "open", "closed")]
            taken.append((min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)))
    for wall in draft["walls"]["features"]:
        loops = list(wall["loops"])
        if wall["solid"]:
            loops.append([p + [0.0] for p in wall["solid"]])
        if wall["category"] == "cut":
            ops["fills"].append(_path("A-WALL-PATT", loops, fill=True))
        ops["lines"].append(_path(FEATURE_LAYERS[wall["category"]], wall["loops"]))
        if wall["solid"]:
            corner, a, b = wall["solid"]
            ops["lines"] += [_line("A-WALL", corner, a), _line("A-WALL", corner, b)]
        lines = wall["label"]
        size = sizes["note"]
        step = paper.m(1.45 * size + TAG_GAP_MM)
        if not lines:
            continue
        # The block of lines stands clear of the inner face and any door swing, inside
        # the room and off every room's lettering, as near the feature as fits.
        (ax, az), (dx, dz) = wall["label_at"], wall["label_dir"]
        half_w = paper.m(max(text_width_mm(text, size) for text in lines)) / 2
        reach = wall["label_gap"] + abs(dx) * half_w + abs(dz) * len(lines) * step / 2
        centre = _fit_block(lines, size, step, (ax + dx * reach, az + dz * reach),
                            _stair_room_box(draft, (ax + dx * 0.05, az + dz * 0.05), paper), taken, paper)
        for i, text in enumerate(lines):
            at = [_q(centre[0]), _q(centre[1] + (i - (len(lines) - 1) / 2) * step)]
            ops["texts"].append(_text("A-AREA-IDEN", text, at, size, halo=True, role="feature"))
            taken.append(_text_box(ops["texts"][-1], paper))
    glass = paper.m(0.35)
    for o in draft.get("feature_openings") or []:
        ids = {"source_ids": o["source_ids"]}
        if o["kind"] == "window":
            # Sill lines on both faces and a double glazing line about the centreline.
            half = o["wall_thickness"] / 2 or 1.0
            for k in (-1.0, 1.0, -glass / half, glass / half):
                ops["lines"].append(_path("A-GLAZ", [_shifted(o, k)], closed=False, **ids))
            continue
        if o["kind"] == "opening":
            for face in (o["inner"], o["outer"]):
                ops["lines"].append(_path("A-FLOR-OVHD", [face], closed=False, **ids))
            continue
        for leaf in o["leaves"]:
            ops["lines"].append(dict(_line("A-DOOR", leaf["hinge"], leaf["open"]), **ids))
            ops["lines"].append({"op": "arc", "layer": "A-DOOR-SWNG", "c": leaf["hinge"], "r": leaf["radius"],
                                 "from": leaf["open"], "to": leaf["closed"], "space": "model", **ids})


def _exit_label(door: dict, paper: Paper, draft: dict) -> dict:
    """«مخرج طوارئ» just outside an emergency exit door, along its wall (C-3): beside
    the opening, since its leaf opens outward and the dimensions stand beyond it, before
    a plain length of wall rather than a window; past the leaf when a room or another
    door is in the way on both sides."""
    size = STD.TEXT_HEIGHT_MM["note"]
    axis, f, t, out = door["axis"], door["fixed"], door["wall_thickness"], door["outward"]
    half, gap = paper.m(text_width_mm(door["exit_label"], size)) / 2, t / 2 + paper.m(1.0)

    def free(mid, openings):
        v0, v1 = sorted((f + out * gap, f + out * (gap + paper.m(size))))
        u0, u1 = mid - half, mid + half
        for tag in draft["tags"]:
            x, z, w, d = tag["rect"]
            a, b, c, e = (x, x + w, z, z + d) if axis == "x" else (z, z + d, x, x + w)
            if u0 < b + t / 2 and a - t / 2 < u1 and v0 < e + t / 2 and c - t / 2 < v1:
                return False
        return not any(o is not door and o["axis"] == axis and abs(o["fixed"] - f) <= TOL
                       and o["a"] < u1 and u0 < o["b"] for key in openings for o in draft[key])

    beside = half + paper.m(1.0)
    mid = next((u for openings in (("doors", "docks", "windows"), ("doors", "docks"))
                for u in (door["b"] + beside, door["a"] - beside) if free(u, openings)), None)
    if mid is None:
        mid = (door["a"] + door["b"]) / 2
        gap += max([0.0] + [leaf["radius"] for leaf in door["leaves"]])
    # The baseline: the text stands on it, so it is a text height further out where the
    # text reads towards the wall (south of a wall, and east of one, read upward).
    v = f + out * gap + (paper.m(size) if out > 0 else 0.0)
    return _text("A-ANNO-TEXT", door["exit_label"], _point(axis, mid, v), size, halo=True, role="exit_label",
                 **({} if axis == "x" else {"rotate": 90.0}))


def _north_arrow(cx: float, cy: float, deg: float = 0) -> list:
    """The north arrow at (cx, cy), turned ``deg`` clockwise from the top of the
    sheet (the owner's plan north, geometry_contract.plan_north_deg)."""
    r = 6.0
    turn = math.radians(deg or 0)
    c, s = math.cos(turn), math.sin(turn)

    def at(dx, dy):
        # Clockwise on paper (y down): up (0, -1) turned 90 degrees is right (1, 0).
        return [round(cx + dx * c - dy * s, 6) + 0.0, round(cy + dx * s + dy * c, 6) + 0.0]
    tip, left, right, notch = at(0, -r - 1.5), at(-3.2, 4.0), at(3.2, 4.0), at(0, 1.8)
    if deg:
        # The letter sits beyond the tip, upright, its centre where the original's is.
        mid = at(0, -r - 4.75)
        label = [mid[0], round(mid[1] + 1.75, 6) + 0.0]
    else:
        label = [cx, cy - r - 3.0]
    return [
        {"op": "circle", "layer": "A-ANNO-SYMB", "c": [cx, cy], "r": r, "fill": False, "space": "paper"},
        {"op": "poly", "layer": "A-ANNO-SYMB", "fill": True, "space": "paper", "pts": [tip, left, notch]},
        {"op": "poly", "layer": "A-ANNO-SYMB", "fill": False, "space": "paper", "pts": [tip, right, notch]},
        # «ش» (شمال), as on the designer's sheets and the 3D views' marker (round 5: the owner
        # reads Arabic; the sheet said «N»).
        _text("A-ANNO-SYMB", NORTH_LETTER, tuple(label), 3.5, space="paper"),
    ]


NORTH_LETTER = "ش"
PLAN_NORTH_NOTE_AR = "السهم: شمال المخطط كما رسمه المالك، لا شمال جغرافي مُثبت"


def _scale_bar(x: float, y: float, scale: int) -> list:
    length_m, parts = STD.scale_bar_length_m(scale)
    total = length_m * 1000.0 / scale
    step = total / parts
    ops = []
    for i in range(parts):
        ops.append({"op": "poly", "layer": "A-ANNO-SYMB", "fill": i % 2 == 0, "space": "paper",
                    "pts": [[x + i * step, y], [x + (i + 1) * step, y], [x + (i + 1) * step, y + 1.6], [x + i * step, y + 1.6]]})
    for i in range(parts + 1):
        value = length_m * i / parts
        label = ("%g" % value) + (" م" if i == parts else "")   # «5 م», as the designer's sheets
        ops.append(_text("A-ANNO-SYMB", label, (x + i * step, y + 4.6), 2.0, space="paper"))
    return ops


TITLE_STEP_MM = 0.1      # lettering sizes tried for the project name, largest first
ELLIPSIS = "…"


def title_lines(text: str, room_mm: float, top: float, least: float) -> tuple[list, float]:
    """(lines, size): the project name in the title block, never cut inside a word.

    Owner journey 2026-11-30 (J3-7): the title block cut the name at 60 characters,
    mid-word («…ومقاسات ال»). The name is drawn on one line, else on two lines split
    at a word boundary, as large as fits down to the minimum lettering; only a name
    too long for two lines at the minimum ends with «…» after its last whole word."""
    text = " ".join(str(text).split())
    if not text:
        return [], top
    steps = max(0, int(round((top - least) / TITLE_STEP_MM)))
    for k in range(steps + 1):
        size = round(top - k * TITLE_STEP_MM, 3)
        if text_width_mm(text, size) <= room_mm:
            return [text], size
        pair = _two_lines(text)
        if pair and all(text_width_mm(line, size) <= room_mm for line in pair):
            return pair, size
    lines, words = [], text.split()
    for last in (False, True):
        line = ""
        while words:
            candidate = (line + " " + words[0]).strip()
            if text_width_mm(candidate + ((" " + ELLIPSIS) if last and len(words) > 1 else ""), least) > room_mm:
                break
            line = candidate
            words.pop(0)
        if not line and words:   # one word wider than the block: its letters up to the edge
            word = words.pop(0)
            while word and text_width_mm(word + ELLIPSIS, least) > room_mm:
                word = word[:-1]
            line = word + ELLIPSIS
            words = []
        elif last and words:
            line += " " + ELLIPSIS
        lines.append(line)
        if not words:
            break
    return lines, least


# The title block's second line on a sheet of a draft (review 47).
DRAFT_SHEET_AR = "مخطط معماري مفاهيمي من مسودة لم تُعتمد بعد"


CROWDED_DIMENSIONS_AR = "قد تتداخل أرقام الأبعاد. راجع القياسات رقميًا قبل الطباعة."


def version_line(number, created_at) -> str:
    """«النسخة 3 · 23/12/2026»: the version's number and the day it was saved, in Saudi time.
    A date that cannot be read is left out, never guessed."""
    try:
        when = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
    except ValueError:
        return "النسخة %d" % number
    if when.tzinfo is not None:
        when = when.astimezone(timezone(timedelta(hours=3)))
    return "النسخة %d · %s" % (number, when.strftime("%d/%m/%Y"))


def sheet_ops(draft: dict, sheet: dict, paper: Paper, *, model: dict, page_number: int, page_count: int,
              revision_id: str, model_hash: str, provenance_hash: str, schedule: bool, title_en: str = "",
              approved: bool = True, brief: str = "", crowded_dimensions: bool = False,
              version: str = "") -> list:
    """Border, drawing title, north arrow, scale bar and the right-hand title block (paper mm).

    Every line of it is Arabic (round 5: the owner read «Level 0 floor plan», «Scale 1:100 at
    A2 · 1 unit = 1 m» and «CONCEPT PLAN - NOT FOR CONSTRUCTION…» under the Arabic lines that
    say the same). Only the brand «ACS», the sheet's code «A-101», the paper size, the scale
    ratio and the working hashes keep Latin letters; square metres are «م²». ``title_en`` is
    accepted from older callers and not drawn.

    ``approved`` says whether the sheet is drawn from an approved revision. The approved PDF
    leaves it True; a sheet of a draft passes False and says it is drawn from a draft that is
    not approved yet, never «من النموذج المعتمد» (review 47). ``brief`` is the revision's brief:
    the last line names the building type it and the model give (B1, acs_type_scopes).
    ``version`` is the version's number and date (``version_line``), under the drawing's title:
    a printed sheet said neither, only the working id at its foot."""
    pw, ph = sheet["paper_mm"]
    frame = STD.SHEET_FRAME_MM
    fx0, fy0, fx1, fy1 = frame["left"], frame["top"], pw - frame["right"], ph - frame["bottom"]
    tb0 = fx1 - STD.TITLE_BLOCK_WIDTH_MM
    T = STD.TEXT_HEIGHT_MM
    ops = [{"op": "poly", "layer": "A-ANNO-TTLB", "fill": False, "space": "paper",
            "pts": [[fx0, fy0], [fx1, fy0], [fx1, fy1], [fx0, fy1]], "weight": 0.7},
           _line("A-ANNO-TTLB", (tb0, fy0), (tb0, fy1), space="paper")]
    level = next(v for v in model["levels"] if v.get("index") == draft["level_index"])
    title_ar = level_title_ar(level, draft["level_index"], model["levels"])
    scale_text = "1:%d" % sheet["scale"] if sheet["standard_scale"] else "1:%d (غير قياسي)" % sheet["scale"]
    # Drawing title and scale bar under the plan block.
    ext = sheet["extents_m"]
    left, _ = paper.to_paper((ext[0], ext[1]))
    right, bottom = paper.to_paper((ext[2], ext[3]))
    cx = (left + right) / 2
    ty = bottom + STD.DIMENSION["margin_mm"] + 2.0
    ops.append(_text("A-ANNO-TEXT", title_ar, (cx, ty), T["title"], space="paper"))
    ops.append(_line("A-ANNO-TEXT", (cx - 40.0, ty + 1.6), (cx + 40.0, ty + 1.6), space="paper"))
    ops.append(_text("A-ANNO-TEXT", "المقياس %s" % scale_text, (cx, ty + 6.0), T["dimension"], space="paper"))
    length_m, _ = STD.scale_bar_length_m(sheet["scale"])
    ops += _scale_bar(cx - length_m * 500.0 / sheet["scale"], ty + 9.0, sheet["scale"])

    # Title block, right-aligned for Arabic.
    rx = fx1 - 4.0
    lx = tb0 + 4.0
    y = fy0 + 4.0

    def row(text, size, layer="A-ANNO-TEXT", anchor="end", x=None, room=None):
        nonlocal y
        width = text_width_mm(text, size)
        room = rx - lx if room is None else room
        if width > room:
            size = max(1.4, size * room / width)
        y += size * 1.15
        ops.append(_text(layer, text, (rx if x is None else x, y), round(size, 3), anchor=anchor, space="paper"))
        y += size * 0.6

    def rule():
        nonlocal y
        y += 1.2
        ops.append(_line("A-ANNO-TTLB", (tb0, y), (fx1, y), space="paper"))
        y += 1.6

    row("ACS Cube · استوديو البناء", T["title"])
    row("مخطط معماري مفاهيمي من النموذج المعتمد" if approved else DRAFT_SHEET_AR, T["note"])
    rule()
    project_name = str((model.get("meta") or {}).get("name") or "").strip()
    if project_name:
        row("المشروع", T["note"])
        lines, size = title_lines(project_name, rx - lx, T["subtitle"], T["minimum"])
        for line in lines:
            row(line, size)
            ops[-1]["optional"] = True  # cosmetic: a renderer may drop it if its font cannot draw it
        rule()
    section_top = y
    row("اللوحة", T["note"])
    # Canonical north is -Z, the top of the sheet. A plan read from the owner's
    # drawing points the arrow where he said north is on it: that is plan north
    # as drawn, said beside it; true north is never claimed without a reference.
    north_deg = plan_north_deg(model)
    arrow = _north_arrow(lx + 9.0, section_top + 13.0, north_deg or 0)
    ops += arrow
    beside_arrow = rx - lx - 20.0  # keep the drawing title clear of the north arrow
    row(title_ar, T["title"], room=beside_arrow)
    row("لوحة %d من %d · A-%d" % (page_number, page_count, 100 + page_number), T["dimension"], room=beside_arrow)
    # Reserve the full compass, including on the canonical sheet, where
    # there is no explanatory line to keep the divider below its circle.
    lowest = max([op["at"][1] for op in arrow if op["op"] == "text"]
                 + [p[1] for op in arrow if op["op"] == "poly" for p in op["pts"]]
                 + [op["c"][1] + op["r"] for op in arrow if op["op"] == "circle"])
    y = max(y, lowest + 0.5)
    if north_deg is not None:
        row(PLAN_NORTH_NOTE_AR, T["note"])
    rule()
    if version:
        row(version, T["subtitle"])
    row("المقياس %s على ورق %s" % (scale_text, sheet["paper"]), T["subtitle"])
    row("الأبعاد بالمتر، والمساحات بالمتر المربع (%s)" % AREA_UNIT, T["note"])
    rule()
    if schedule:
        row("جدول المساحات", T["subtitle"])
        # The room labels give the clear size and net area; the schedule says which area is which
        # (owner 2026-12-01: a centreline figure is always named as such).
        row("المساحة الصافية والمساحة المحورية (%s)" % AREA_UNIT, T["note"])
        cols = (rx, rx - 9.0, lx + 34.0, lx + 15.0)
        header_y = y + T["note"]
        for text, x in (("رقم", cols[0]), ("الفراغ", cols[1]), ("الصافية", cols[2]), ("المحورية", cols[3])):
            ops.append(_text("A-ANNO-TEXT", text, (x, header_y), T["note"], anchor="end", space="paper"))
        y = header_y + 1.5
        ops.append(_line("A-ANNO-TTLB", (lx, y), (rx, y), space="paper"))
        rows = schedule_tags(draft)
        reserve = 78.0
        available = max(0.0, fy1 - reserve - y)
        pitch = max(2.8, min(4.2, available / max(1, len(rows) + 2)))
        size = round(min(T["note"], pitch * 0.5), 3)
        shown = rows
        if len(rows) * pitch > available:
            # A room drawn by its number is always listed: this schedule is its legend.
            room = max(0, int(available // pitch) - 1)
            by_number = [t for t in rows if tag_name_fit(t, paper)[2]]
            listed = {id(t) for t in (by_number + [t for t in rows if not any(t is b for b in by_number)])[:room]}
            shown = [t for t in rows if id(t) in listed]
        # The numeric columns are right aligned. A very long Arabic name can
        # still run into the net area at minimum lettering. Use spare rows for
        # whole words, never at the expense of a room number or another space.
        spare = max(0, int(available // pitch) - len(shown) - int(len(shown) < len(rows)))
        name_column = cols[1] - cols[2]
        for tag in shown:
            y += pitch
            name = tag["label"]
            lines = [name]
            while spare:
                longest = max(lines, key=lambda line: text_width_mm(line, 1.5))
                if text_width_mm(longest, 1.5) <= name_column - 2.0:
                    break
                pair = _two_lines(longest)
                if not pair:
                    break
                index = lines.index(longest)
                lines[index:index + 1] = pair
                spare -= 1
            width = max(text_width_mm(line, size) for line in lines)
            room_w = name_column - (4.0 if len(lines) > 1 else 12.0)
            name_size = max(1.5, size * room_w / width) if width > room_w else size
            row_y = y + pitch * (len(lines) - 1) / 2
            # A merged roof deck's «S1–S26» keeps clear of the name column beside it.
            number_size = size
            if text_width_mm(tag["number"], size) > cols[0] - cols[1] - 1.0:
                number_size = max(1.4, size * (cols[0] - cols[1] - 1.0) / text_width_mm(tag["number"], size))
            ops.append(_text("A-ANNO-TEXT", tag["number"], (cols[0], row_y), round(number_size, 3), anchor="end", space="paper"))
            for n, line in enumerate(lines):
                ops.append(_text("A-ANNO-TEXT", line, (cols[1], y + n * pitch), name_size,
                                 anchor="end", space="paper", role="schedule_name"))
            ops.append(_text("A-ANNO-TEXT", fmt_area(tag["net_area_m2"]), (cols[2], row_y), size, anchor="end", space="paper"))
            ops.append(_text("A-ANNO-TEXT", fmt_area(tag["axis_area_m2"]), (cols[3], row_y), size, anchor="end", space="paper"))
            y += pitch * (len(lines) - 1)
        if len(shown) < len(rows):
            y += pitch
            ops.append(_text("A-ANNO-TEXT", "+%d فراغات أخرى في ملف الإيصال" % (len(rows) - len(shown)),
                             (rx, y), size, anchor="end", space="paper"))
        y += 1.5
        ops.append(_line("A-ANNO-TTLB", (lx, y), (rx, y), space="paper"))
        y += 1.0   # the totals' letters stand clear of the line above them
        # Arabic label right, figure left: two runs so bidi never reorders «446.31 م²».
        totals = [("مجموع المساحات الصافية", draft["net_area_total_m2"])]
        if draft.get("net_area_open_air_m2"):
            totals = [("مجموع المساحات الصافية الداخلية", draft["net_area_total_m2"]),
                      ("مساحات مكشوفة (مسبح، سطح، جلسة خارجية)", draft["net_area_open_air_m2"])]
        if draft.get("level_kind") == "roof":
            # A roof's deck is no floor area: it is not summed under the storeys' own words.
            totals[0] = ("مساحة السطح داخل الدروة", totals[0][1])
        if draft["gross_area_outer_faces_m2"] is not None:
            totals.append(("مساحة المسقط حتى الوجه الخارجي للجدران", draft["gross_area_outer_faces_m2"]))
        for label, value in totals:
            row(label, T["note"])
            ops.append(_text("A-ANNO-TEXT", fmt_area(value), (lx, ops[-1]["at"][1]), T["note"], anchor="start", space="paper"))
        rule()
    y = max(y, fy1 - 52.0)
    notes = ["مقاسات الغرف صافية بين أوجه الجدران · المحورية: على محاور الجدران",
             "الجدران الداخلية إلى المحور، والخارجية إلى الوجه الخارجي",
             "اتجاه فتح الأبواب وجهة المفصلات افتراض رسم",
             "بلا شبكة محاور إنشائية أو أعمدة أو تمديدات"]
    # Only a sheet that uses one of these conventions states it (others keep their bytes).
    if crowded_dimensions:
        notes.append(CROWDED_DIMENSIONS_AR)
    if "envelope_wall_on_open_plan_outline" in draft["drafting_defaults"]:
        notes.append("محيط المبنى جدار؛ الفراغات المفتوحة بلا جدران داخلية")
    if "stair_room_flights_from_drafting_standards" in draft["drafting_defaults"]:
        notes.append("الدرج مرسوم داخل غرفته، وما لم يذكره النموذج من قيم الرسم القياسية")
    if "stair_room_flight_fitted" in draft["drafting_defaults"]:
        notes.append("قلبة درج رُسمت أضيق أو بنائمة أقصر لتتسع في غرفته؛ راجع مقاس غرفة الدرج")
    for note in notes:
        row(note, T["minimum"], layer="A-ANNO-NOTE")
    rule()
    # The sheet's working identity (the receipt binds the same values), labelled in Arabic.
    row("معرّف النسخة %s" % revision_id, 1.5, layer="A-ANNO-NOTE")
    row("بصمة النموذج %s…  بصمة المصدر %s…" % (model_hash[:16], provenance_hash[:16]), 1.5, layer="A-ANNO-NOTE")
    row("بصمة الرسم %s…" % draft["drafting_hash"][:16], 1.5, layer="A-ANNO-NOTE")
    rule()
    row(CONCEPT_STAMP_AR, T["note"], layer="A-ANNO-NOTE")
    # B1: the building type the review read this version as (acs_type_scopes, from the
    # model's type or its ``brief``), the last line, so nothing above it moves.
    import acs_type_scopes
    row(acs_type_scopes.stamp(model, brief), T["note"], layer="A-ANNO-NOTE")
    # Readiness D1-18 (FB-09): no review check looks at accessible use for any type yet;
    # every sheet says so under the type line, so nothing above it moves.
    row(acs_type_scopes.access_line(), T["note"], layer="A-ANNO-NOTE")
    return ops


# The concept stamp at the foot of every approved sheet, in Arabic only (round 5: the English
# «CONCEPT PLAN - NOT FOR CONSTRUCTION - COMPLIANCE NOT VERIFIED» under it is gone; the block's
# second line already says «مخطط معماري مفاهيمي»).
CONCEPT_STAMP_AR = "ليست للتنفيذ · الامتثال النظامي والإنشائي غير متحقق"


def summary(draft: dict, sheet: dict) -> dict:
    """Small, receipt-friendly description of a drawn level."""
    out = {
        "schema": SCHEMA, "scope": SCOPE, "drafting_hash": draft["drafting_hash"],
        "paper": sheet["paper"], "scale": sheet["scale"], "standard_scale": sheet["standard_scale"],
        "units": "m", "wall_thickness_m": draft["wall_thickness_m"], "cut_plane_m": draft["cut_plane_m"],
        "counts": {
            "wall_outlines": len(draft["walls"]["cut"]) + len(draft["walls"]["low"]) + len(draft["walls"]["glazed"]),
            "doors": sum(1 for d in draft["doors"] if d["kind"] != "opening"),
            "windows": len(draft["windows"]), "docks": len(draft["docks"]),
            "stairs": len(draft["stairs"]), "dimension_chains": len(draft["chains"]), "room_tags": len(draft["tags"]),
        },
        "net_area_total_m2": draft["net_area_total_m2"],
        "gross_area_outer_faces_m2": draft["gross_area_outer_faces_m2"],
        "area_basis": "net = clear area between wall faces; gross = footprint to outer wall faces (drafting measure, not a permit calculation)",
        "drafting_defaults": draft["drafting_defaults"], "not_drawn": draft["not_drawn"],
        "skipped": draft["skipped"],
    }
    passages = sum(1 for d in draft["doors"] if d["kind"] == "opening")
    if passages:  # only a sheet with an opening without a leaf reports it
        out["counts"]["open_passages"] = passages
    site = draft.get("site")
    if site:  # only a sheet that draws the site reports it
        kinds = [f["kind"] for f in site["features"]]
        out["counts"].update({"site_pools": kinds.count("pool"), "site_gardens": kinds.count("green"),
                              "site_decks": kinds.count("deck"), "site_paving": kinds.count("paving"),
                              "site_gates": len(site["gates"])})
        if "ramp" in kinds or "steps" in kinds:   # only a sheet that draws them reports them
            out["counts"].update({"site_ramps": kinds.count("ramp"), "site_steps": kinds.count("steps")})
        labelled = site["gates"] or any(f["label"] for f in site["features"])
        access = site.get("access", {})
        layers = set()
        if access.get("walls"):
            layers.add("A-SITE-WALL")
            out["counts"]["site_wall_segments"] = len(access["walls"])
            out["site_wall_height_m"] = access["height_m"]
            out["site_assumed_wall_thickness_m"] = access["thickness_m"]
        if access.get("stalls"):
            layers.add("A-SITE-PARK")
            out["counts"]["site_stalls"] = len(access["stalls"])
        out["site_layers"] = sorted({STD.site_kind_layer(k) for k in kinds} | layers
                                    | ({"A-SITE-GATE"} if site["gates"] else set())
                                    | ({"A-SITE-IDEN"} if labelled else set()))
    return out
