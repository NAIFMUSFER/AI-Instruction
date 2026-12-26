# -*- coding: utf-8 -*-
"""Canonical flat-roof level with parapets.

A roof is model data, not a rendering effect. This module appends one explicit
roof level to a canonical building model so that every derived output (3D, IFC,
plans, quantities) reads the same roof from the same revision:

  * the level carries ``kind: "roof"`` and ``auto: true``; ``acs_arch`` already
    reports such a level as a ROOF, ``occupied_floor: False``, source
    ``system_default`` — it is never counted as a storey or as floor area;
  * its rooms mirror the rectangles of the top occupied level, so an L-shaped
    building gets an L-shaped roof and no roof covers an open recess;
  * every roof room uses the existing per-room ``wall_h`` to raise a parapet on
    its exterior edges only. No new geometry code is involved: both compilers
    (Python and browser) already build per-room wall heights.

Nothing here is a structural, drainage, waterproofing or code-compliance design.
The function is pure and deterministic and refuses to run twice.
"""
import copy
import hashlib
import math

import acs_storey_geometry as SG
from acs_geometry_contract import LEDGE_M, LEVEL_JOIN_M as ROOF_JOIN_M, court, open_air

EDGES = ("N", "S", "W", "E")
ROOF_ROOM_PREFIX = "roof_"
_EPS = 1e-6
# Launch round 4 (L3-16): «إطلاق2-مستودع» listed three roof storeys, two of them 5 cm apart
# (+7.15 m over its cold room's walls, +7.20 m over the office). Roof heights less than
# ROOF_JOIN_M (acs_geometry_contract) apart are one roof surface with a small step, so one
# roof storey.
# A room of the top storey has a roof of its own where its walls end this far below the highest.
ROOF_STEP_M = 1.5
LOW_ROOM_M = 2.1
# An uncovered strip narrower than this is the wall's own thickness, not a roof.
ROOF_PIECE_M = 0.15
# One narrower than LEDGE_M on its own is a ledge along the wall of the storey above: a slab
# with no parapet, which would stand in front of that storey's windows.


def is_roof_level(level):
    """Only an explicit canonical kind declares an unoccupied roof deck."""
    return isinstance(level, dict) and level.get("kind") == "roof"


def has_roof_level(model):
    return any(is_roof_level(l) for l in (model.get("levels") or []))


def _rect(room):
    r = (room or {}).get("rect")
    if not isinstance(r, (list, tuple)) or len(r) != 4:
        return None
    try:
        x, z, w, d = (float(v) for v in r)
    except (TypeError, ValueError):
        return None
    return (x, z, w, d) if (all(math.isfinite(v) for v in (x,z,w,d)) and w > 0 and d > 0) else None


def _edge_span(edge, rect):
    """(axis, fixed coordinate, start, end) of one edge, matching the compiler:
    N is the low-z side, S the high-z side, W low-x, E high-x."""
    x, z, w, d = rect
    if edge == "N":
        return ("x", z, x, x + w)
    if edge == "S":
        return ("x", z + d, x, x + w)
    if edge == "W":
        return ("z", x, z, z + d)
    return ("z", x + w, z, z + d)


def _open_spans(edge, rect, others):
    """Open stretches of an edge as (start, end) offsets from its start: where no other deck
    lies beyond it. Decks less than ROOF_JOIN_M apart are one roof (an engineer's audit,
    25 Dec 2026: a warehouse's zones stand 1 to 11 cm apart, and low walls ran down the middle
    of its roof), and an edge inside a larger deck has roof on both sides.

    A courtyard opening or a re-entrant corner leaves an open stretch with a drop; it gets
    the facade parapet as a span, so the deck is never cut into slivers.
    Twin of ``openSpans`` in public/app/core/roof.mjs.
    """
    _, fixed, a0, a1 = _edge_span(edge, rect)
    along, across, out = (0, 1, 1) if edge == "S" else (0, 1, -1) if edge == "N" else (1, 0, 1) if edge == "E" else (1, 0, -1)
    cover = []
    for other in others:
        near, far = sorted((out * (other[across] - fixed), out * (other[across] + other[across + 2] - fixed)))
        b0, b1 = other[along], other[along] + other[along + 2]
        if near < ROOF_JOIN_M - _EPS and far > _EPS and min(a1, b1) - max(a0, b0) > _EPS:
            cover.append((max(a0, b0), min(a1, b1)))
    cover.sort()
    spans, at = [], a0
    for c0, c1 in cover:
        if c0 - at > (_EPS if at == a0 else ROOF_JOIN_M - _EPS):   # the end of a joint between two decks is no opening
            spans.append((round(at - a0, 6), round(c0 - a0, 6)))
        at = max(at, c1)
    if a1 - at > _EPS:
        spans.append((round(at - a0, 6), round(a1 - a0, 6)))
    return spans


def _shared_length(edge, rect, others):
    """Length of this edge that has another deck beyond it."""
    _, _, a0, a1 = _edge_span(edge, rect)
    return a1 - a0 - sum(end - start for start, end in _open_spans(edge, rect, others))


def _one_deck(rooms):
    """The rooms whose deck adds roof: one that lies in a larger one's, out to a wall's own
    thickness (ROOF_PIECE_M), is roofed by it (a warehouse's zones inside its shell)."""
    def within(a, b):
        t = ROOF_PIECE_M + _EPS
        return a[0] >= b[0] - t and a[1] >= b[1] - t and a[0] + a[2] <= b[0] + b[2] + t and a[1] + a[3] <= b[1] + b[3] + t
    return [row for i, row in enumerate(rooms)
            if not any(j != i and within(row[1], rc) and (j < i or not within(rc, row[1])) for j, (_, rc) in enumerate(rooms))]


def _positive_height(value):
    if value is None:
        raise ValueError("ROOF_HEIGHT_NOT_SPECIFIED")
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and value > 0
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("ROOF_HEIGHT_INVALID")
    return float(value)


def _level_index(level):
    index = level.get("index")
    if index is None:
        raise ValueError("ROOF_LEVEL_ELEVATION_NOT_SPECIFIED")
    if type(index) is not int:
        raise ValueError("ROOF_LEVEL_ELEVATION_INVALID")
    return index


def _elevation(level, floor_height):
    index = _level_index(level)
    try:
        value = level["elevation"] if "elevation" in level else index * floor_height
        if value is None:
            raise ValueError("ROOF_LEVEL_ELEVATION_NOT_SPECIFIED")
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("ROOF_LEVEL_ELEVATION_INVALID")
        return float(value)
    except OverflowError:
        raise ValueError("ROOF_LEVEL_ELEVATION_INVALID") from None


def add_flat_roof_level(model, parapet_h=None):
    """Return ``(new_model, report)``; the input model is not modified. The heights are
    acs_storey_geometry's, and so is the parapet where the caller names none.

    Raises ValueError with a stable code when a roof cannot be added honestly.
    """
    if parapet_h is None:
        parapet_h = SG.parapet_height(model) if isinstance(model, dict) else 0.0
    try:
        parapet_h = float(parapet_h)
    except (TypeError, ValueError):
        raise ValueError("ROOF_PARAPET_HEIGHT_INVALID")
    if not (0.0 <= parapet_h <= 2.0):
        raise ValueError("ROOF_PARAPET_HEIGHT_INVALID")
    if not isinstance(model, dict):
        raise ValueError("ROOF_MODEL_INVALID")
    if has_roof_level(model):
        raise ValueError("ROOF_LEVEL_EXISTS")
    out = copy.deepcopy(model)
    levels = out.get("levels") or []
    floors = out.get("floors") or {}
    occupied = [l for l in levels if isinstance(l, dict) and l.get("template") in floors]
    if not occupied:
        raise ValueError("ROOF_NO_OCCUPIED_LEVEL")
    wall_h = _positive_height(out.get("wall_h"))
    floor_height = _positive_height(out.get("floor_height"))
    if any(not math.isfinite(_elevation(l, floor_height)) for l in occupied):
        raise ValueError("ROOF_LEVEL_ELEVATION_INVALID")
    # A court, a light well, a terrace, a balcony or a parking bay is open to the sky (an
    # engineer's audit, 25 Dec 2026: a customer's upstairs terrace had a roof over it); the
    # decks around it carry the parapet on their edges over it. The main roof is the highest
    # storey's that has a room to cover: a storey that is one roof terrace gets none.
    placed = {id(l): [(r, _rect(r)) for r in (floors[l["template"]].get("rooms") or [])] for l in occupied}
    indoor = [l for l in occupied if any(rc is not None and not SG.open_to_sky(r) for r, rc in placed[id(l)])]
    if not indoor:
        raise ValueError("ROOF_TOP_LEVEL_HAS_NO_ROOMS")
    top = max(indoor, key=lambda l: (_elevation(l, floor_height),
                                     _level_index(l), str(l.get("template", ""))))
    roof_index = max(_level_index(l) for l in levels if isinstance(l, dict)) + 1
    over = [rc for l in occupied if _elevation(l, floor_height) > _elevation(top, floor_height) + _EPS
            for _, rc in placed[id(l)] if rc is not None]
    top_rooms = [(r, piece) for r, rc in placed[id(top)] if rc is not None and not SG.open_to_sky(r)
                 for piece in _open_pieces(rc, over)]
    if not top_rooms:
        raise ValueError("ROOF_TOP_LEVEL_HAS_NO_ROOMS")
    slab = SG.slab_thickness(out)[0]

    top_wall = max(_positive_height(r.get("wall_h", wall_h)) for r, _ in top_rooms)
    low = _well_below(top_rooms, wall_h, top_wall)
    top_rooms = [(r, rc) for r, rc in top_rooms if id(r) not in low]
    # The roof slab hangs below its level's elevation, exactly like every floor slab.
    rise = SG.deck_rise(top_wall, wall_h, floor_height, slab)
    roof_elevation = round(_elevation(top, floor_height) + rise, 6)

    template = "roof"
    n = 2
    while template in floors:
        template = "roof_%d" % n
        n += 1
    # Launch test 2026-12-02 (W-4): only the top storey was roofed, so the warehouse's
    # 11.8 m hall on the ground floor, beside its two-storey office, had no roof in the
    # approved model, glTF, IFC or PDF. A room of a lower storey that no room above
    # covers gets its own deck on its own walls, one roof level per height (heights less
    # than ROOF_JOIN_M apart are one roof level: launch round 4, L3-16). Roof levels are
    # numbered in the order of their heights, after every storey. A guard house or a
    # one-storey wing beside a taller block has its roof under the top storey's floor too:
    # the storeys rise with their index and so do the roofs, each among themselves
    # (acs_arch); until 2026-12-23 such a room stood open to the sky.
    lower = _uncovered(occupied, floors, top, wall_h, floor_height, slab)
    # A one-storey warehouse: its guard house and its offices stood under the 10 m hall's
    # roof, metres above their own walls. They are roofed at their own height too.
    for room, rc in low.values():
        lower.setdefault(round(_elevation(top, floor_height) + _positive_height(room.get("wall_h", wall_h)) + slab, 6),
                         []).append((room, rc))
    # Heights less than ROOF_JOIN_M apart are one roof level, at the highest of them
    # (_roof_groups): the main roof takes a lower room's deck a few centimetres from it.
    groups = _roof_groups(roof_elevation, lower)
    main_at = next(i for i, group in enumerate(groups) if group[2])
    roof_elevation = groups[main_at][0]
    deck_rooms = _one_deck(top_rooms + groups[main_at][1])
    rects = [rc for _, rc in deck_rooms]
    used = set()
    standing = lambda at: _standing(occupied, floors, at, wall_h, floor_height)
    roof_rooms, gaps, parapet_m = _decks(deck_rooms, parapet_h, used, standing(roof_elevation))
    roof_index = roof_index + main_at
    floors[template] = {"rooms": roof_rooms}
    roof_levels = [{"index": roof_index, "template": template,
                    "kind": "roof", "auto": True, "name": "السطح",
                    "elevation": roof_elevation}]
    extra = []
    for position, (elevation, rows, main) in enumerate(groups):
        if main:
            continue
        n = 2
        while "roof_%d" % n in floors:
            n += 1
        name = "roof_%d" % n
        index, rows = roof_index - main_at + position, _one_deck(rows)
        decks, more_gaps, more_m = _decks(rows, parapet_h, used, standing(elevation))
        floors[name] = {"rooms": decks}
        roof_levels.append({"index": index, "template": name, "kind": "roof", "auto": True,
                            "name": "السطح", "elevation": elevation})
        gaps.extend(more_gaps)
        extra.append({"level_index": index, "template": name, "elevation_m": elevation,
                      "deck_area_m2": round(sum(rc[2] * rc[3] for _, rc in rows), 6),
                      "parapet_length_m": round(more_m if parapet_h > 0 else 0.0, 6)})
    levels.extend(sorted(roof_levels, key=lambda l: l["index"]))
    out["levels"], out["floors"] = levels, floors
    report = {
        "schema": "acs.roof/1", "form": "flat", "source": "system_default",
        "level_index": roof_index, "template": template,
        "elevation_m": roof_elevation, "parapet_height_m": parapet_h,
        "parapet_length_m": round(parapet_m if parapet_h > 0 else 0.0, 6),
        "deck_area_m2": round(sum(rc[2] * rc[3] for rc in rects), 6),
        "parapet_gaps": gaps, "occupied_floor": False,
        "not_verified": ["structure", "drainage", "waterproofing", "roof access", "code compliance"],
    }
    if extra:   # only a building with a lower roof reports it
        report["lower_roofs"] = extra
    return out, report


def _overlaps(a, b):
    """Whether two rectangles share interior area (a shared edge is not cover)."""
    return min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > _EPS and \
        min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > _EPS


def _under_taller(room, rc, rooms, wall_h):
    """True for a room that stands within a taller one of its own storey (an office box on
    the hall's floor): the hall's roof is over it."""
    height = _positive_height(room.get("wall_h", wall_h))
    return any(other is not room and orc is not None and _overlaps(rc, orc)
               and _positive_height(other.get("wall_h", wall_h)) > height + ROOF_JOIN_M for other, orc in rooms)


def _well_below(rooms, wall_h, top_wall):
    """{id: (room, rect)}: the top storey's indoor rooms whose walls end far below its highest
    ones. A few decimetres are a lower ceiling under the one roof, and walls under a door's
    height are a rail or a counter."""
    out = {}
    for room, rc in rooms:
        height = _positive_height(room.get("wall_h", wall_h))
        if SG.COUNTER_M <= height <= top_wall - SG.LOWER_ROOM_M + _EPS and not open_air(room) \
                and not _under_taller(room, rc, rooms, wall_h):
            out[id(room)] = (room, rc)
    return out


def _uncovered(occupied, floors, top, wall_h, floor_height, slab):
    """{roof elevation: [(room, rect)]}: the rooms of the storeys below the top one, or the
    parts of them, that no room of any higher storey covers, at the height of their own roof
    (acs_storey_geometry.deck_rise: the next storey's floor, or on their own walls)."""
    rows = []
    for level in occupied:
        rows.append((level, _elevation(level, floor_height),
                     [(r, _rect(r)) for r in (floors[level["template"]].get("rooms") or []) if isinstance(r, dict)]))
    rows.sort(key=lambda row: (row[1], _level_index(row[0]), str(row[0].get("template", ""))))
    out = {}
    top_elevation = _elevation(top, floor_height)
    for level, elevation, rooms in rows:
        if level is top or elevation >= top_elevation - _EPS:
            continue
        above = [rc for other, e, others in rows if e > elevation + _EPS for _, rc in others if rc is not None]
        storey = min([floor_height] + [e - elevation for _, e, _ in rows if e > elevation + _EPS])
        for room, rc in rooms:
            if rc is None or court(room) or _under_taller(room, rc, rooms, wall_h):
                continue
            pieces = _open_pieces(rc, above)
            if not pieces or (pieces[0] is not rc and open_air(room)):
                continue
            room_top = _positive_height(room.get("wall_h", wall_h))
            # A hall that rises past the next storey's floor is as high as the building's own
            # storey, with the reserve over its clear height.
            at = round(elevation + SG.deck_rise(room_top, wall_h, floor_height if room_top > storey else storey, slab), 6)
            # Under the top storey's floor: an indoor room above ground only. A terrace, a
            # pool or a parking bay is open to the sky, and over a basement is the yard.
            if at <= top_elevation + _EPS and (open_air(room) or elevation < -_EPS or _level_index(level) < 0):
                continue
            out.setdefault(at, []).extend((room, piece) for piece in pieces)
    return out


def _line(value):
    """A cut's place without its float noise, never moved: a wall that stands between two
    micrometres (a plan fitted to its area) stays where it is, or the piece would reach over
    the room beside it and the review refuse the plan for ACS's own roof."""
    near = round(value, 6)
    return near if abs(near - value) < 1e-9 else value


def _open_pieces(rc, above):
    """The rectangles of ``rc`` that no room above covers: the room itself when none does.
    Until 2026-12-23 a room under the corner of an upper one stood open to the sky whole. Cut
    along the storey above in rows and in columns, and the better cut kept: less of the room
    lost to strips under ROOF_PIECE_M, then fewer pieces."""
    x0, z0, x1, z1 = rc[0], rc[1], rc[0] + rc[2], rc[1] + rc[3]
    cover = [(max(x0, o[0]), max(z0, o[1]), min(x1, o[0] + o[2]), min(z1, o[1] + o[3]))
             for o in above if _overlaps(rc, o)]
    if not cover:
        return [rc]
    xs = sorted({_line(v) for v in [x0, x1] + [v for c in cover for v in (c[0], c[2])]})
    zs = sorted({_line(v) for v in [z0, z1] + [v for c in cover for v in (c[1], c[3])]})

    def covered(x, z):
        return any(c[0] < x < c[2] and c[1] < z < c[3] for c in cover)

    best = None
    for swap in (False, True):
        us, vs = (zs, xs) if swap else (xs, zs)
        strips = []
        for j in range(len(vs) - 1):
            v, i = (vs[j] + vs[j + 1]) / 2.0, 0
            while i < len(us) - 1:
                start = i
                while i < len(us) - 1 and not covered(*((v, (us[i] + us[i + 1]) / 2.0) if swap
                                                        else ((us[i] + us[i + 1]) / 2.0, v))):
                    i += 1
                if i == start:
                    i += 1
                    continue
                same = next((s for s in strips if s[0] == start and s[1] == i and s[3] == j), None)
                if same:
                    same[3] = j + 1
                else:
                    strips.append([start, i, j, j + 1])
        kept, lost = [], 0.0
        for a, b, c, d in strips:
            u, v, w, h = us[a], vs[c], _line(us[b] - us[a]), _line(vs[d] - vs[c])
            if min(w, h) < ROOF_PIECE_M - _EPS:
                lost += w * h
            else:
                kept.append([v, u, h, w] if swap else [u, v, w, h])
        key = (round(lost, 6), len(kept))
        if best is None or key < best[0]:
            best = (key, kept)
    return best[1]


def _roof_groups(roof_elevation, lower):
    """[(elevation, [(room, rect)], holds the main roof)] in height order: the main roof's
    height and the lower rooms' deck heights (``lower``), joined where two are less than
    ROOF_JOIN_M apart (a run of small steps is one roof), each at the highest of its
    heights, so no wall it covers rises through it; a lower room's walls may stop under
    it, as the top storey's walls stop under a roof that follows the storey height."""
    groups = []
    for height in sorted(set(lower) | {roof_elevation}):
        if groups and height - groups[-1][-1] < ROOF_JOIN_M - _EPS:
            groups[-1].append(height)
        else:
            groups.append([height])
    return [(round(max(group), 6), [row for height in group for row in lower.get(height, [])],
             roof_elevation in group) for group in groups]


def _standing(occupied, floors, at, wall_h, floor_height):
    """Rectangles of the indoor rooms whose walls pass a low roof at height ``at``: the storey
    beside it, a hall. Its edge along one of them carries no parapet: that wall stands there,
    with the windows and doors that look onto the roof."""
    out = []
    for level in occupied:
        base = _elevation(level, floor_height)
        for room in floors[level["template"]].get("rooms") or []:
            rc = _rect(room) if isinstance(room, dict) else None
            if rc is None or open_air(room) or base > at + ROOF_JOIN_M:
                continue
            if base + _positive_height(room.get("wall_h", wall_h)) > at + ROOF_JOIN_M:
                out.append(rc)
    return out


def _decks(rooms, parapet_h, used, standing=()):
    """Roof deck rooms over ``rooms`` [(room, rect)], parapets on their open edges
    (``standing``: the taller rooms beside a low roof, _standing)."""
    rects = [rc for _, rc in rooms]
    wide = [rc for rc in rects if min(rc[2], rc[3]) >= LEDGE_M - _EPS]
    roof_rooms, gaps, parapet_m = [], [], 0.0
    for room, rc in rooms:
        others = [o for o in rects if o is not rc] + list(standing)
        walls, room_gaps, spans = [], [], []
        ledge = min(rc[2], rc[3]) < LEDGE_M - _EPS and \
            not any(_shared_length(edge, rc, wide) > _EPS for edge in EDGES)
        for edge in () if ledge else EDGES:
            _, _, a0, a1 = _edge_span(edge, rc)
            length = a1 - a0
            shared = _shared_length(edge, rc, others)
            if shared <= _EPS:
                walls.append(edge)
                parapet_m += length
            elif shared < length - _EPS:
                # A whole-edge parapet would cross the neighbouring roof deck, so
                # only the open stretches carry it, as spans of this edge. An open
                # deck (no parapet) still discloses the stretch as a gap.
                if parapet_h > 0:
                    for start, end in _open_spans(edge, rc, others):
                        spans.append({"edge": edge, "start_m": start, "end_m": end})
                        parapet_m += end - start
                else:
                    gaps.append({"room_id": room.get("id"), "edge": edge,
                                 "open_length_m": round(length - shared, 6)})
        base = ROOF_ROOM_PREFIX + str(room.get("id") or "deck")
        if len(base) > 160:
            suffix = hashlib.sha256(base.encode("utf-8")).hexdigest()[:20]
            base = base[:139] + "_" + suffix
        rid, k = base, 2
        while rid in used:
            suffix = "_%d" % k
            rid = base[:160-len(suffix)] + suffix
            k += 1
        used.add(rid)
        roof_rooms.append({
            "id": rid, "name": "سطح", "role": "roof_deck", "auto": True,
            "rect": [rc[0], rc[1], rc[2], rc[3]],
            "walls": walls if parapet_h > 0 and not ledge else "none",
            "wall_h": parapet_h if parapet_h > 0 else None,
            "doors": [], "windows": [], "points": [],
            # Geometry-dependent disclosure belongs inside floors: locks freeze
            # level/meta context, but edits to unlocked rooms may change gaps.
            "roof_provenance": {"source": "system_default",
                                "source_room_id": room.get("id"),
                                "parapet_gaps": room_gaps if parapet_h > 0 else []},
        })
        if parapet_h <= 0:
            roof_rooms[-1].pop("wall_h")
        elif spans:
            roof_rooms[-1]["parapet_spans"] = spans
    return roof_rooms, gaps, parapet_m


# ---------------------------------------------------------------------------
# Generation and editing journey
# ---------------------------------------------------------------------------
def _auto_roof_levels(model):
    return [l for l in ((model or {}).get("levels") or [])
            if isinstance(l, dict) and l.get("kind") == "roof" and l.get("auto") is True]


def _parapet_of(model):
    for level in _auto_roof_levels(model):
        for r in (((model.get("floors") or {}).get(level.get("template")) or {}).get("rooms") or []):
            if isinstance(r, dict) and r.get("wall_h") is not None:
                try:
                    return float(r["wall_h"])
                except (TypeError, ValueError):
                    break
            if isinstance(r, dict) and r.get("walls") == "none":
                return 0.0
    return SG.parapet_height(model)


def _disclosure(parapet_h):
    # Deliberately constant across edits: room locks freeze everything outside
    # ``floors`` (levels and meta included), so this record must not carry figures
    # that move when an unlocked room on the top storey is edited.
    return {"schema": "acs.roof/1", "source": "system_default", "form": "flat",
            "parapet_height_m": float(parapet_h), "occupied_floor": False}


def with_default_roof(model, parapet_h=None):
    """Every generated building gets the same disclosed default: a flat roof with
    a parapet. Returns ``(model, report, reason)``.

    The roof is recorded in ``meta.acs_roof`` as a system default, so the review
    can show it as an assumption. A model that already declares a roof, or one a
    roof cannot honestly be added to, is returned unchanged with the reason.
    """
    if not isinstance(model, dict):
        return model, None, "ROOF_MODEL_INVALID"
    if has_roof_level(model):
        return model, None, "ROOF_LEVEL_EXISTS"
    try:
        out, report = add_flat_roof_level(model, parapet_h)
    except ValueError as exc:
        return model, None, str(exc)
    meta = out.get("meta") if isinstance(out.get("meta"), dict) else {}
    meta = dict(meta)
    meta["acs_roof"] = _disclosure(report["parapet_height_m"])
    out["meta"] = meta
    return out, report, None


def carry_auto_roof(before_model, candidate):
    """After an edit, keep the automatic roof in step with the top storey.

    Only a roof that the previous revision held as ``auto`` is rebuilt. If the
    previous revision had no automatic roof (never added, or removed by the
    user), the candidate is returned untouched: an edit never re-adds a roof the
    user took away, and never touches a roof the user authored.
    """
    if roof_removed_by_user(before_model) and isinstance(candidate, dict):
        if has_roof_level(candidate):
            raise ValueError("ROOF_PREFERENCE_CONFLICT")
        return mark_roof_removed(candidate)
    previous = _auto_roof_levels(before_model)
    if not previous or not isinstance(candidate, dict):
        return candidate
    height = _parapet_of(before_model)
    # The candidate may hold more automatic roofs than the plan before it: an edit in steps
    # carries the roof after each one, and a lower roof can appear in the first of them.
    templates = {l.get("template") for l in previous + _auto_roof_levels(candidate)}
    out = copy.deepcopy(candidate)
    out["levels"] = [l for l in (out.get("levels") or [])
                     if not (is_roof_level(l) and l.get("auto") is True)]
    floors = out.get("floors") if isinstance(out.get("floors"), dict) else {}
    still_used = {l.get("template") for l in out["levels"] if isinstance(l, dict)}
    for template in templates - still_used:
        floors.pop(template, None)
    out["floors"] = floors
    meta = dict(out.get("meta")) if isinstance(out.get("meta"), dict) else {}
    meta.pop("acs_roof", None)
    if not has_roof_level(out):
        try:
            out, report = add_flat_roof_level(out, height)
            meta["acs_roof"] = _disclosure(height)
        except ValueError as exc:
            meta["acs_roof"] = {"schema": "acs.roof/1", "source": "system_default",
                                "omitted": str(exc)}
    if meta or isinstance(candidate.get("meta"), dict):
        out["meta"] = meta
    return out


def is_auto_roof_template(model, template):
    return any(l.get("template") == template for l in _auto_roof_levels(model))


def roof_removed_by_user(model):
    meta = (model or {}).get("meta")
    return isinstance(meta, dict) and isinstance(meta.get("acs_roof"), dict) \
        and meta["acs_roof"].get("removed_by_user") is True


def mark_roof_removed(model):
    """Record the owner's choice so later generations do not add the roof back."""
    out = copy.deepcopy(model)
    meta = dict(out.get("meta")) if isinstance(out.get("meta"), dict) else {}
    meta["acs_roof"] = {"schema": "acs.roof/1", "source": "user", "removed_by_user": True}
    out["meta"] = meta
    return out


def remove_auto_roof(model):
    """Return a copy without the automatic roof, marked as removed by the user.
    Raises ValueError("ROOF_NOT_AUTOMATIC") when there is no automatic roof."""
    previous = _auto_roof_levels(model)
    if not previous:
        raise ValueError("ROOF_NOT_AUTOMATIC")
    templates = {l.get("template") for l in previous}
    out = copy.deepcopy(model)
    out["levels"] = [l for l in out.get("levels") or []
                     if not (is_roof_level(l) and l.get("auto") is True)]
    still_used = {l.get("template") for l in out["levels"] if isinstance(l, dict)}
    for template in templates - still_used:
        out.get("floors", {}).pop(template, None)
    return mark_roof_removed(out)


def restore_default_roof(model, parapet_h=None):
    """Add the default roof back after a removal. Raises ValueError with a code."""
    if has_roof_level(model):
        raise ValueError("ROOF_LEVEL_EXISTS")
    base = copy.deepcopy(model)
    if isinstance(base.get("meta"), dict):
        base["meta"] = {k: v for k, v in base["meta"].items() if k != "acs_roof"}
    out, report, reason = with_default_roof(base, parapet_h)
    if reason:
        raise ValueError(reason)
    return out


def roof_disclosure(model, level):
    """Revision-derived roof caveats; never mutable context outside floors."""
    if not is_roof_level(level):
        return None
    rooms = ((model.get("floors") or {}).get(level.get("template")) or {}).get("rooms") or []
    gaps, complete = [], bool(rooms)
    for room in rooms:
        provenance = room.get("roof_provenance") if isinstance(room, dict) else None
        if not isinstance(provenance, dict) or provenance.get("source") != "system_default":
            complete = False
            continue
        declared = provenance.get("parapet_gaps")
        if not isinstance(declared, list):
            complete = False
            continue
        for gap in declared:
            length = gap.get("open_length_m") if isinstance(gap, dict) else None
            if (not isinstance(gap, dict) or gap.get("edge") not in EDGES
                    or type(length) not in (int, float) or not math.isfinite(length) or length <= 0):
                complete = False
                continue
            gaps.append({"room_id": room.get("id"),
                         "source_room_id": provenance.get("source_room_id"),
                         "edge": gap["edge"], "open_length_m": length})
    return {"source": "system_default" if level.get("auto") is True else "declared",
            "parapet_gaps": gaps,
            "gap_coverage": "DECLARED_AUTO_ROOF_EDGES" if complete else "NOT_VERIFIED",
            "not_verified": ["structure", "drainage", "waterproofing", "roof access", "code compliance"]}
