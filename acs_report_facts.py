"""What the ACS Designer's report.md may say: the facts of the final building.json.

Live QA 2026-11-29 (E-6): a warehouse's report.md disagreed with the building.json
and PDF it was delivered with. It said one stair where the drawings have
«الدرج (أ)» and «الدرج (ب)», listed rooms that do not exist, gave room depths of
4.60 m (drawn 4.90) and a 1.8 m corridor (drawn 1.5). The report had been
written from an earlier iteration and the session reached its cost limit before
the grader saw the last one. This module keeps the two in step:

  facts(building)            rooms per floor with their sizes, the stair and
                             lift counts and the corridor widths, read from
                             building.json alone.
  facts_markdown(building)   the same as the Arabic section report.md carries,
                             generated from the final building.json.
  stair_figures(building)    the stair ACS draws in each stair room: its risers,
                             their height and the tread, by the arithmetic of
                             the sheets (acs_plan_drafting._room_stair).
  mismatches(report, building)  each statement of report.md that contradicts
                             building.json: a room it names that does not exist
                             (or not on the floor it is listed under), a stair
                             or lift count, a room's size or area (that room's,
                             on that floor), a
                             corridor width or a room depth that is not drawn,
                             or a stair's risers that ACS does not draw.
                             Conservative: a statement it cannot tie to the
                             building (a code minimum, a rack aisle, a group of
                             rooms) is not judged.
  check(outputs_dir)         the designer's check (one entry of checks.json):
                             the mismatches, and report.md or a drawing older
                             than building.json.
  checks_summary(raw)        checks.json as delivered, kept short for the review.
  checks_markdown(summary)   the «الفحوص» section ACS puts at the top of the
                             report: per check, fixed words on what it looks at
                             and what it does not verify, and every finding left
                             open (audit ENG-08).

ACS runs mismatches() itself when it imports a design and says what it found at
the top of the report and in the workspace. It reads what is outdoors, a storey's
name, the parking and the stair and lift roles from the modules the sheets read
them from, all beside this file in the designer's sandbox.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acs_geometry_contract as GC  # noqa: E402  (beside this file: the sandbox mounts them)
from acs_core_align import core_ids, joined  # noqa: E402
from acs_residential_access import stair_as_drawn  # noqa: E402
from acs_site_features import car_stalls, stalls_said  # noqa: E402
from acs_storey_names import number_from_street, storey_name, street_index  # noqa: E402

CORRIDOR_ROLES = frozenset({"corridor", "hallway", "passage"})
SIZE_TOLERANCE_M = 0.06
AREA_TOLERANCE = (0.5, 0.03)            # m², share of the area: the larger applies
MAX_MISMATCHES = 30


# ── building.json ────────────────────────────────────────────────────────────
def _number(value):
    return value if type(value) in (int, float) and value == value and abs(value) != float("inf") else None


def _rooms(floor):
    rooms = floor.get("rooms") if isinstance(floor, dict) else None
    return [r for r in rooms if isinstance(r, dict)] if isinstance(rooms, list) else []


def _size(room):
    rect = room.get("rect")
    if isinstance(rect, list) and len(rect) == 4 and all(_number(v) is not None for v in rect):
        return float(rect[2]), float(rect[3])
    return None


def _role(room):
    return str(room.get("role") or "").strip().lower()


# Owner decision 2026-12-01: a room's size is its clear size between the inside
# faces of its walls (acs_room_dimensions, which the sheets use). This copy keeps
# the module to what the designer's sandbox mounts, with the sheets'
# rules (acs_geometry_contract.wall_edges, acs_plan_drafting._envelope_pieces):
# each wall centred on its room edge at wall_t; an open plan's outline is walled;
# an edge is walled when walls stand over at least half of it. A parity test
# holds it to acs_room_dimensions.clear_sizes.
EDGES = GC.EDGES
INDUSTRIAL = GC.INDUSTRIAL_TYPES
TOL = 0.0025


def _outside(edge, fixed, rect):
    """The span of ``rect`` along a room edge when it covers that edge's outside."""
    ox, oz, ow, od = rect
    lo, hi, o0, o1 = (oz, oz + od, ox, ox + ow) if edge in ("N", "S") else (ox, ox + ow, oz, oz + od)
    if edge in ("S", "E"):
        covers = lo <= fixed + TOL and hi > fixed + TOL
    else:
        covers = lo < fixed - TOL and hi >= fixed - TOL
    return (o0, o1) if covers else None


def _subtract(u0, u1, blocks):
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


def _wall_edges(room, industrial):
    value = room.get("walls")
    if isinstance(value, list):           # a list no plan check has read yet: its good edges
        return tuple(e for e in value if e in EDGES)
    return GC.wall_edges(room, industrial)


def _line(edge, rect):
    x, z, w, d = rect
    return {"N": ("x", z, x, x + w), "S": ("x", z + d, x, x + w),
            "W": ("z", x, z, z + d), "E": ("z", x + w, z, z + d)}[edge]


def _has_features(room):
    """acs_room_shape.has_shape: bays or chamfers stated (anything but absent, null or [])."""
    return any(room.get(key) is not None and room.get(key) != [] for key in ("bays", "chamfers"))


def _wall_t(building):
    wall_t = _number(building.get("wall_t"))
    return float(wall_t) if wall_t and wall_t > 0 else 0.15


def _industrial(building):
    meta = building.get("meta") if isinstance(building.get("meta"), dict) else {}
    return str(meta.get("type", "residential")).lower() in INDUSTRIAL


def walled_edges(building, rooms):
    """{id(room): [its edges with a wall over at least half of them]} for one floor.

    Nominal: each declared wall covers its whole edge, so a bay's mouth or a
    chamfer's legs do not change the clear size (acs_room_dimensions.floor_walls
    counts them as walled for the same reason)."""
    industrial = _industrial(building)
    walls = {}
    sized = [r for r in rooms if _size(r)]
    for room in sized:
        for edge in _wall_edges(room, industrial):
            axis, fixed, u0, u1 = _line(edge, room["rect"])
            walls.setdefault((axis, round(fixed, 3)), []).append((u0, u1))
    inside = [r for r in sized if not GC.open_air(r)]
    for room in inside:                   # the outline of an open plan is a wall
        if isinstance(room.get("walls"), list):
            continue
        for edge in EDGES:
            axis, fixed, u0, u1 = _line(edge, room["rect"])
            blocks = [span for other in inside if other is not room
                      for span in [_outside(edge, fixed, other["rect"])]
                      if span is not None and span[1] > u0 + TOL and span[0] < u1 - TOL]
            walls.setdefault((axis, round(fixed, 3)), []).extend(_subtract(u0, u1, blocks))
    out = {}
    for room in sized:
        out[id(room)] = []
        for edge in EDGES:
            axis, fixed, u0, u1 = _line(edge, room["rect"])
            covered, cursor = 0.0, u0
            for a, b in sorted(walls.get((axis, round(fixed, 3)), ())):
                a = max(a, cursor)
                if min(b, u1) > a:
                    covered += min(b, u1) - a
                    cursor = min(b, u1)
            if u1 > u0 and covered / (u1 - u0) >= 0.5:
                out[id(room)].append(edge)
    return out


def clear_sizes(building, rooms):
    """{id(room): (clear w, clear d)} for the rooms of one floor: half a wall off each walled edge."""
    half, out = _wall_t(building) / 2, {}
    walled = walled_edges(building, rooms)
    for room in rooms:
        if id(room) in walled:
            w, d = _size(room)
            on = {e: half if e in walled[id(room)] else 0.0 for e in EDGES}
            out[id(room)] = (max(0.0, w - on["W"] - on["E"]), max(0.0, d - on["N"] - on["S"]))
    return out


def room_area(building, room, size):
    """(net area in m², acs_room_shape's parts or None): the clear rectangle ``size``, with
    what the room's bays add and its cut corners take away."""
    w, d = size
    if _has_features(room):
        import acs_room_shape as RS     # only for a room with bays or chamfers
        parts = RS.area_parts(room, RS.wall_t_of(building, room), w * d)
        if parts is not None:
            return parts["total"], parts
    return w * d, None


def storeys(building):
    """[(level, template, rooms)] for every occupied level, lowest first."""
    floors = building.get("floors") if isinstance(building.get("floors"), dict) else {}
    listed = [l for l in building.get("levels") or [] if isinstance(l, dict) and l.get("kind") != "roof"]
    if not listed:
        listed = [{"id": key, "name": key, "template": key} for key in floors]
    out = []
    for level in sorted(listed, key=lambda l: _number(l.get("index")) if _number(l.get("index")) is not None else 0):
        template = level.get("template") if level.get("template") in floors else level.get("id")
        if template in floors:
            out.append((level, template, _rooms(floors[template])))
    return out


def levels(building):
    """[(level name, template, rooms)] for every occupied level, lowest first."""
    found = storeys(building)
    listed = [level for level, _, _ in found]
    return [(storey_name(level, listed) or template, template, rooms) for level, template, rooms in found]


def _core_count(building, kind):
    """How many stairs, or lifts, the building has: one core is one on every storey (acs_core_align)."""
    cores, seen = core_ids(building), set()
    floors = building.get("floors") if isinstance(building.get("floors"), dict) else {}
    for template, floor in floors.items():
        for room in _rooms(floor):
            if kind(room):
                seen.add(cores.get((template, room.get("id"))) or id(room))
    return len(seen)


def facts(building):
    """{"levels": [{"name", "template", "rooms": [{"name", "role", "w", "d", "area",
    "axis_w", "axis_d", "axis_area"}]}], "stairs", "lifts", "corridor_widths",
    "dimensions", "aisles"} from building.json. w × d and area are clear, between
    the wall faces; axis_* the room's rectangle on the wall centrelines. A room
    with bays or chamfers (acs_room_shape) also has "shape" (its features in
    words, clear sizes), "area_words" and "area_total": the clear rectangle, what
    the bays add and the chamfers take away."""
    if not isinstance(building, dict):
        building = {}
    out_levels, corridors, dimensions, aisles = [], set(), set(), set()
    axis_corridors = set()
    for name, template, rooms in levels(building):
        listed = []
        clear = clear_sizes(building, rooms)
        for room in rooms:
            size = _size(room)
            aw, ad = size if size else (None, None)
            w, d = clear[id(room)] if size else (None, None)
            listed.append({"name": str(room.get("name") or room.get("id") or ""), "role": _role(room),
                           "w": round(w, 3) if size else None, "d": round(d, 3) if size else None,
                           "area": round(w * d, 2) if size else None,
                           "axis_w": aw, "axis_d": ad, "axis_area": round(aw * ad, 2) if size else None})
            total, parts = room_area(building, room, (w, d)) if size else (None, None)
            if parts is not None:
                import acs_room_shape as RS
                listed[-1].update({"shape": RS.shape_words(room, RS.wall_t_of(building, room)),
                                   "area_words": RS.area_words(parts), "area_total": round(total, 2)})
            if size:
                dimensions.update((round(w, 2), round(d, 2), round(aw, 2), round(ad, 2)))
                if _role(room) in CORRIDOR_ROLES:
                    corridors.add(round(min(w, d), 2))
                    axis_corridors.add(round(min(aw, ad), 2))
            for rack in room.get("racks") or []:
                if isinstance(rack, dict) and _number(rack.get("aisle")):
                    aisles.add(round(float(rack["aisle"]), 2))
            for lane in room.get("lanes") or []:
                if isinstance(lane, dict) and _number(lane.get("w")) and _number(lane.get("d")):
                    aisles.add(round(min(float(lane["w"]), float(lane["d"])), 2))
        out_levels.append({"name": name, "template": template, "rooms": listed})
    return {"levels": out_levels, "stairs": _core_count(building, GC.stair_room),
            "lifts": _core_count(building, GC.lift_room), "corridor_widths": sorted(corridors),
            "corridor_axis_widths": sorted(axis_corridors),
            "dimensions": sorted(dimensions), "aisles": sorted(aisles),
            "stair_figures": stair_figures(building)}


# ── the stair ACS draws ──────────────────────────────────────────────────────
# Round 5 (2026-12-07): a report said «الدرج 18 قائمة بارتفاع 0.178 م» where ACS's
# sheets draw 19 risers of 0.168 m from the same building.json, which states no
# risers. The facts carry the stair the sheets draw, by the same arithmetic as
# acs_plan_drafting._room_stair (a U stair in the room's clear rectangle: the
# room's stated risers and tread, else acs_drafting_standards.comfortable_stair,
# else the code limits when the comfortable flight does not fit), for the rise
# acs_plan_drafting.stair_room_links finds. A parity test holds the two together.
STAIR_COMFORT_RISER_M = {"dwelling": 0.17, "general": 0.178}      # STAIR_COMFORT riser_max_m
STAIR_CODE_M = {"dwelling": (0.196, 0.254), "general": (0.178, 0.279)}   # STAIR riser_max_m, tread_min_m
STAIR_TREAD_M = (0.28, 0.30)
TWO_R_PLUS_T_M = 0.62
STAIR_WELL_M = 0.1
DOOR_OVERLAP_M = 0.05                                                  # acs_life_safety
STAIR_MIN_TREAD_M = 0.12
STAIR_FLOOR_LANDING_M = 0.85                                          # acs_plan_drafting.STAIR_ROOM_FLOOR_LANDING_M
STAIR_WIDTH_M = {"dwelling": 0.914, "general": 1.118}                 # STAIR width_min_m
STAIR_COMFORT_WIDTH_M = {"dwelling": 1.0, "general": 1.2}             # STAIR_COMFORT flight_width_m
SHARED_STAIR_WIDTH_M = 1.2                                            # MAIN_STAIR_WIDTH_MIN_M shared
APARTMENT_TYPE_WORDS = frozenset({"apartment", "apartments", "flat", "flats", "شقة", "شقق", "عمارة", "عمائر"})
RESIDENTIAL_TYPE_WORDS = frozenset({
    "residential", "residence", "residences", "villa", "villas", "apartment", "apartments", "flat", "flats",
    "house", "houses", "townhouse", "townhouses", "home", "homes", "dwelling", "dwellings",
    "سكني", "سكنية", "فيلا", "شقة", "شقق", "عمارة", "منزل", "بيت"})


def _stair_kind(building):
    meta = building.get("meta") if isinstance(building.get("meta"), dict) else {}
    words = re.findall(r"[^\W\d_]+", str(meta.get("type", "residential") or "").lower())
    return "dwelling" if any(word in RESIDENTIAL_TYPE_WORDS for word in words) else "general"


def _floor_height(building):
    fh = _number(building.get("floor_height"))
    return float(fh) if fh is not None else 3.2


def _elevations(building, fh):
    out = []
    for level in building.get("levels") or []:
        if not isinstance(level, dict):
            continue
        value = level.get("elevation")
        if value is None:
            index = level.get("index")
            value = index * fh if type(index) in (int, float) else None
        if _number(value) is None:
            continue
        out.append((float(value), level))
    return sorted(out, key=lambda row: (row[0], row[1].get("index", 0) if type(row[1].get("index")) in (int, float) else 0))


def _floor_offset(room, elevation, fh):
    """A room's stated finished floor (``floor_level``) above its level, as the sheets apply it."""
    value = room.get("floor_level")
    if "floor_level" not in room or _number(value) is None:
        return 0.0
    offset = round(float(value) - float(elevation), 6) + 0.0
    return 0.0 if offset != 0.0 and abs(offset) >= fh - 1e-9 else offset


def _stair_rise(building, level, room, rows, fh):
    mates = joined(building, level.get("template"), room)
    rows = [(e, lv) for e, lv in rows if lv is level or lv.get("kind") != "roof" or lv.get("template") in mates]
    position = next((i for i, (_, lv) in enumerate(rows) if lv is level), None)
    if position is None:
        return fh
    here = rows[position][0] + _floor_offset(room, rows[position][0], fh)
    for step in (1, -1):                        # the floor above, else the one below
        k = position + step
        if 0 <= k < len(rows):
            elevation, other = rows[k]
            mate = mates.get(other.get("template"))
            if mate is not None:
                return round(abs(elevation + _floor_offset(mate, elevation, fh) - here), 6) or fh
    return fh


def _stated_value(stair, *keys):
    for key in keys:
        value = _number(stair.get(key))
        if value is not None and value > 0:
            return float(value)
    return None


def _shared_stair(building, room):
    """acs_stairs.serves_several_dwellings: the common stair of several dwellings, by the plan alone."""
    if _stair_kind(building) != "dwelling" or (isinstance(room.get("unit_id"), str) and room["unit_id"]):
        return False
    used = {lv.get("template") for lv in building.get("levels") or [] if isinstance(lv, dict) and lv.get("kind") != "roof"}
    floors = building.get("floors") if isinstance(building.get("floors"), dict) else {}
    units = {r["unit_id"] for template, floor in floors.items() if template in used for r in _rooms(floor)
             if isinstance(r.get("unit_id"), str) and r["unit_id"]}
    meta = building.get("meta") if isinstance(building.get("meta"), dict) else {}
    words = set(re.findall(r"[^\W\d_]+", str(meta.get("type", "residential") or "").lower()))
    return len(units) > 1 or bool(words & APARTMENT_TYPE_WORDS)


def _comfort_steps(rise, kind):
    risers = max(2, int(math.ceil(rise / STAIR_COMFORT_RISER_M[kind] - 1e-9)))
    tread = math.floor((TWO_R_PLUS_T_M - 2 * rise / risers) * 200 + 0.5) / 200
    return risers, max(min(STAIR_TREAD_M[1], max(STAIR_TREAD_M[0], tread)), STAIR_CODE_M[kind][1])


def _door_reaches(room, size):
    """acs_plan_drafting._door_reaches, for walls of one thickness at both ends of the room."""
    rect = room.get("rect")
    if not _size(room):
        return ()
    along_x = size[0] >= size[1]
    if abs(size[0] - size[1]) <= TOL:
        return ()
    ends, whole, clear = (("W", "E"), rect[2], size[0]) if along_x else (("N", "S"), rect[3], size[1])
    doors = [d for d in room.get("doors") or [] if isinstance(d, dict) and d.get("edge") in EDGES
             and _number(d.get("offset")) is not None]
    stair = room.get("stair") if isinstance(room.get("stair"), dict) else {}
    end = stair.get("floor_landing_end")
    if end not in ends:
        end = ends[0]
        if doors:
            first = doors[0]
            end = first["edge"] if first["edge"] in ends else ends[0] if first["offset"] <= whole / 2 else ends[1]
    inset, out = (whole - clear) / 2, []
    for door in doors:
        width = _number(door.get("width", door.get("w")))
        if door["edge"] in ends or not width or width <= 0:
            continue
        offset = door["offset"] if end == ends[0] else whole - door["offset"]
        out.append(offset + width / 2 - inset - DOOR_OVERLAP_M)
    return tuple(out)


def _drawn_stair(room, size, rise, kind, shared=False):
    """(risers, tread) of the U stair the sheets draw in a room of clear ``size``, or None:
    acs_plan_drafting.stair_steps and fit_room_stair, the first steps that leave flights
    and landings of the width wanted, else those that leave the widest; a stated flight
    keeps the comfortable steps when they leave its floor landing."""
    stair = room.get("stair") if isinstance(room.get("stair"), dict) else {}
    length, span = max(size), min(size)
    if span < 0.6 or length < 1.2:
        return None
    flight = _stated_value(stair, "flight_w", "flight_width_m", "flight_width")
    stated = stair.get("risers") if type(stair.get("risers")) is int and 2 <= stair["risers"] <= 80 else None
    stated_tread = _stated_value(stair, "tread_m", "tread")
    steps = [_comfort_steps(rise, kind)]
    if shared and kind != "general":
        steps.append(_comfort_steps(rise, "general"))
    steps.append((max(2, int(math.ceil(rise / STAIR_CODE_M[kind][0] - 1e-9))), STAIR_CODE_M[kind][1]))
    steps = [(stated or r, stated_tread or t) for r, t in steps]

    def run(profile):
        return (((profile[0] + 1) // 2) - 1) * profile[1]

    if flight is not None:
        flight = span / 2 if 2 * flight > span + TOL else flight
        landing = length - min(flight, length * 0.4)
        risers, tread = steps[0] if run(steps[0]) <= landing - STAIR_FLOOR_LANDING_M + TOL else steps[-1]
    else:
        widest = (span - STAIR_WELL_M) / 2
        wanted = min(SHARED_STAIR_WIDTH_M if shared else STAIR_COMFORT_WIDTH_M[kind], widest)
        least, doors, best = STAIR_WIDTH_M[kind], _door_reaches(room, size), None
        for profile in steps:
            for reach in (0.0, *sorted(doors)):
                share = min((length - run(profile)) / 2, length * 0.4, length - run(profile) - reach)
                if reach and share < least - TOL / 2:
                    break
                width = widest if widest <= share + TOL / 2 else math.floor(share * 100 + 1e-6) / 100
                width = min(widest, max(width, least))
                mid = min(width, length * 0.4)
                entry = length - mid - run(profile)
                smallest = min(width, mid, entry)
                enough = smallest >= wanted - TOL
                kept = sum(1 for d in doors if d <= entry + TOL) if enough else 0
                rank = (smallest >= least - TOL, kept, enough)
                if best is None or rank > best[0] or (rank == best[0] and not enough and smallest > best[1] + TOL):
                    best = (rank, smallest, profile, length - mid)
            if best[0] == (True, len(doors), True):
                break
        _, _, (risers, tread), landing = best
    treads = (risers + 1) // 2 - 1
    if treads * tread > landing + TOL and treads:
        tread = landing / treads
    return None if tread < STAIR_MIN_TREAD_M else (risers, tread)


def drawn_risers(building, room, rise, size=None):
    """The risers ACS's sheets draw in stair room ``room`` climbing ``rise`` m: the
    room's stated count, else the comfortable count (rounded up, so no riser is
    taller than 0.17 m in a dwelling, 0.178 m elsewhere), else the code count when
    the comfortable flights do not fit. ``size`` is its clear (w, d); without it, the
    room's own walls. A room too small for a U stair gets the comfortable count.
    Round 5 (2026-12-07): acs_designer_draw counted round(rise / 0.17), so a 3.3 m
    storey had 19 risers of 0.174 m there and 20 of 0.165 m on ACS's sheets."""
    kind = _stair_kind(building) if isinstance(building, dict) else "dwelling"
    if size is None and isinstance(building, dict):
        size = clear_sizes(building, [room]).get(id(room))
    shared = isinstance(building, dict) and _shared_stair(building, room)
    drawn = _drawn_stair(stair_as_drawn(building, room), size, rise, kind, shared) if size else None
    if drawn:
        return drawn[0]
    stair = room.get("stair") if isinstance(room.get("stair"), dict) else {}
    if type(stair.get("risers")) is int and 2 <= stair["risers"] <= 80:
        return stair["risers"]
    return max(2, int(math.ceil(rise / STAIR_COMFORT_RISER_M[kind] - 1e-9)))


def stair_figures(building):
    """[{"risers", "riser_m", "tread_m", "rise_m", "levels": [level names], "rooms": [ids]}]:
    each stair the sheets draw in a stair room, one entry per figure, lowest level first."""
    if not isinstance(building, dict):
        return []
    floors = building.get("floors") if isinstance(building.get("floors"), dict) else {}
    fh, kind = _floor_height(building), _stair_kind(building)
    rows = _elevations(building, fh)
    out = {}
    for _, level in rows:
        rooms = _rooms(floors.get(level.get("template")))
        clear = clear_sizes(building, rooms)
        for room in rooms:
            if not GC.stair_room(room) or id(room) not in clear:
                continue
            if any(isinstance(o, dict) and str(o.get("kind") or "").lower() in ("stairs", "stair")
                   for o in room.get("objects") or []):
                continue          # a stair object of its own is drawn instead
            rise = _stair_rise(building, level, room, rows, fh)
            drawn = _drawn_stair(stair_as_drawn(building, room), clear[id(room)], rise, kind, _shared_stair(building, room))
            if drawn is None:
                continue
            risers, tread = drawn
            key = (risers, round(rise / risers, 4), round(tread, 4), round(rise, 3))
            entry = out.setdefault(key, {"risers": risers, "riser_m": round(rise / risers, 4),
                                         "tread_m": round(tread, 4), "rise_m": round(rise, 3),
                                         "levels": [], "rooms": []})
            name = storey_name(level, [row[1] for row in rows])
            if name not in entry["levels"]:
                entry["levels"].append(name)
            if room.get("id") not in entry["rooms"]:
                entry["rooms"].append(room.get("id"))
    return list(out.values())


def _risers_ar(count):
    return "%d %s" % (count, "قائمتان" if count == 2 else "قوائم" if 3 <= count <= 10 else "قائمة")


def _cm(value):
    return ("%.1f" % (value * 100)).rstrip("0").rstrip(".")


def _m(value):
    return "%.2f" % value


# ── the building in one table ────────────────────────────────────────────────
# Live 2026-12-25: a customer asked for the area of each flat and one table of the land,
# the built area and the flats; the report had only a list of rooms for each storey.
KITCHEN_ROLES = frozenset({"kitchen", "main_kitchen", "kitchenette", "open_kitchen"})


def built_area(building, level, rooms):
    """A storey's area to the outer faces of its walls, m²: the sheets' rule and measure
    (acs_geometry_contract.built_rooms), so what stands open to the air is left out and a
    car park below ground or under the building is not."""
    index, above = level.get("index"), GC.rooms_above(building, level)
    sized = [r for r in rooms if _size(r)]
    built = GC.built_rooms(sized, index, above, _industrial(building))
    t = _wall_t(building)
    area = GC.outer_area(built, walled_edges(building, sized), t / 2)
    for room in built:
        if _has_features(room):
            import acs_room_shape as RS     # only for a room with bays or chamfers
            area += RS.outer_change(room, t, [r for r in sized if r is not room and not GC.open_air(r)])
    return area


def covered_parking(building, level, rooms):
    """The net area of the car spaces inside a storey (below ground, or under the building), m²."""
    index, above = level.get("index"), GC.rooms_above(building, level)
    clear = clear_sizes(building, rooms)
    return sum(room_area(building, r, clear[id(r)])[0] for r in rooms if id(r) in clear and GC.open_air(r)
               and GC.role_words(r)[1] & GC.CAR_WORDS and GC.has_floor(r, index, above))


def flats(building):
    """[(level name, [net area of each flat])]: rooms that share a unit_id and hold a
    bedroom and a kitchen, their net areas added."""
    out = []
    for name, _, rooms in levels(building):
        clear, units = clear_sizes(building, rooms), {}
        for room in rooms:
            if isinstance(room.get("unit_id"), str) and room["unit_id"] and _size(room) and not GC.open_air(room):
                units.setdefault(room["unit_id"], []).append(room)
        areas = [sum(room_area(building, r, clear[id(r)])[0] for r in own) for own in units.values()
                 if any(_role(r) in KITCHEN_ROLES for r in own) and any("bedroom" in _role(r) for r in own)]
        if areas:
            out.append((name, areas))
    return out


def summary_rows(building):
    """[(what, value)] of the summary table: land, built areas, flats and parking."""
    site = building.get("site") if isinstance(building.get("site"), dict) else {}
    w, d = _number(site.get("w")), _number(site.get("d"))
    land = float(w) * float(d) if w and d and w > 0 and d > 0 else None
    rows = [("مساحة الأرض", "%s م² (%s × %s م)" % (_m(land), _m(w), _m(d)))] if land else []
    total, counted = 0.0, 0
    found = storeys(building)
    ground = street_index([level for level, _, _ in found])
    for (level, _, rooms), (name, _, _) in zip(found, levels(building)):
        area, name = round(built_area(building, level, rooms), 2), name.replace("|", "/")     # the rows add up as printed
        if area <= 0:
            continue
        total, counted = total + area, counted + 1
        rows.append(("المساحة المبنية في " + name, _m(area) + " م²" + (
            "، أي %.0f%% من الأرض" % (100 * area / land) if land and level.get("index", 0) == ground else "")))
        cars = covered_parking(building, level, rooms)
        if cars:
            rows.append(("منها مواقف السيارات وممراتها في " + name, _m(cars) + " م² صافية"))
    if counted > 1:
        rows.append(("المساحة المبنية في كل الأدوار", _m(total) + " م²"))
    units = flats(building)
    count = sum(len(areas) for _, areas in units)
    if count > 1:
        rows.append(("عدد الشقق", str(count)))
        rows += [("المساحة الصافية لكل شقة في %s" % name.replace("|", "/"),
                  "، ".join("%s م²" % _m(a) for a in areas)) for name, areas in units]
    for where, indoors in (("على الأرض", False), ("داخل المبنى", True)):
        said = stalls_said(car_stalls(building, indoors))
        if said:
            rows.append(("المواقف " + where, said))
    return rows


def facts_markdown(building):
    """The facts section of report.md, in Arabic, from the final building.json."""
    found = facts(building)
    # The heading names the file in words only (round 5, 2026-12-07): the page reads
    # «building.json» as «ملف المبنى», and the heading read «من ملف المبنى النهائي ملف المبنى».
    lines = ["## حقائق التصميم (من ملف المبنى النهائي)", "",
             "عدد الأدوار: %d · عدد الأدراج: %d · عدد المصاعد: %d"
             % (len(found["levels"]), found["stairs"], found["lifts"])]
    if found["corridor_widths"]:
        lines.append("عرض الممرات الصافي: " + "، ".join(_m(w) + " م" for w in found["corridor_widths"]))
    figures = found["stair_figures"]
    if figures:
        lines.append("الدرج كما ترسمه ACS: " + "؛ و".join(
            "%s بارتفاع %s سم ونائمة %s سم لارتفاع %s م%s"
            % (_risers_ar(f["risers"]), _cm(f["riser_m"]), _cm(f["tread_m"]), _m(f["rise_m"]),
               " (%s)" % " و".join(f["levels"]) if len(figures) > 1 else "") for f in figures) + ".")
    lines.append("الأبعاد والمساحات صافية بين الأوجه الداخلية للجدران.")
    rows = summary_rows(building) if isinstance(building, dict) else []
    if rows:
        lines += ["", "### ملخص المساحات", "", "| البند | القيمة |", "|---|---|"]
        lines += ["| %s | %s |" % row for row in rows]
        lines += ["", "المساحة المبنية محسوبة إلى الوجه الخارجي للجدران، بلا الفراغات المكشوفة."]
    drawn = {}
    for level in found["levels"]:
        lines += ["", "### " + level["name"], ""]
        if level["template"] in drawn:
            lines.append("مثل %s." % drawn[level["template"]])
            continue
        drawn[level["template"]] = level["name"]
        lines += ["| الفراغ | الأبعاد الصافية (م) | المساحة الصافية (م²) |", "|---|---|---|"]
        total = 0.0
        for room in level["rooms"]:
            name = room["name"].replace("|", "/")
            if room["area"] is None:
                lines.append("| %s | - | - |" % name)
                continue
            if "area_total" in room:         # bays and chamfers, told beside the rectangle
                total += room["area_total"]
                lines.append("| %s | %s × %s؛ %s | %s |" % (name, _m(room["w"]), _m(room["d"]),
                                                          room["shape"].replace("|", "/"), room["area_words"]))
                continue
            total += room["area"]
            lines.append("| %s | %s × %s | %s |" % (name, _m(room["w"]), _m(room["d"]), _m(room["area"])))
        lines.append("| المجموع | | %s |" % _m(total))
    return "\n".join(lines) + "\n"


# ── reading the report ───────────────────────────────────────────────────────
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
_MARKS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")   # vowel marks, tatweel
_AR = "\u0621-\u064a\u0671-\u06d3"          # Arabic letters, not Arabic punctuation
_NUM = r"(\d+(?:\.\d+)?)"
_METRES = r"\s*(?:م|متر|متر\s*ا|m)(?![%s\d²])" % _AR


def plain(text):
    """Text compared as written: digits, letter variants and vowel marks unified."""
    text = unicodedata.normalize("NFKC", str(text)).translate(_DIGITS)
    text = _MARKS.sub("", text)
    text = re.sub("[أإآٱ]", "ا", text).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    return text.lower()


def _name(text):
    return " ".join(re.sub(r"[^\w\s]|_", " ", plain(text)).split())


GENERIC = frozenset({"غرفه", "غرف", "منطقه", "مناطق", "فراغ", "فراغات", "ركن", "قسم", "مساحه", "مساحات",
                     "و", "في", "من", "مع", "الي", "رقم", "عدد", "room", "area", "space", "zone"})
# A row naming one of these words is about the plot, a floor or a total, not a room.
NOT_ROOMS = frozenset({"ارض", "قطعه", "موقع", "ارتداد", "ارتدادات", "تغطيه", "بناء", "مبني", "مبنيه", "اجمالي",
                       "اجماليه", "صافي", "صافيه", "كلي", "كليه", "مسطح", "مسطحات", "دور", "ادوار", "طابق",
                       "طوابق", "مجموع", "جمله", "total", "subtotal", "sum", "floor", "level", "site", "plot"})
_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال")
_SUFFIXES = ("ات", "يه", "ين", "ون", "ه", "ي")


def _bare(token):
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 2:
            return token[len(prefix):]
    return token


def _stem(token):
    token = _bare(token)
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            return token[:-len(suffix)]
    return token


def tokens(text):
    out = set()
    for token in _name(text).split():
        stem = _stem(token)
        if token in GENERIC or stem in GENERIC or token.isdigit() or len(stem) < 2:
            continue
        out.add(stem)
    return out


def _base(text):
    """A room name without its own numbering: «الدرج (أ)» -> «الدرج»."""
    words = _name(text).split()
    while words and (words[-1].isdigit() or len(words[-1]) == 1):
        words.pop()
    return " ".join(words)


def _cells(row):
    return [c.strip() for c in row.strip().strip("|").split("|")]


_HEADING = re.compile(r"^\s*(#{1,6})\s+(.*?)[\s#]*$")
_BOLD_LINE = re.compile(r"^\s*\*\*(.+?)\*\*\s*[:：]?\s*$")


def _tables(text):
    """(rows, headings) of each table: the headings open above it, nearest first
    («### الأرضي», or a line in bold alone), so a row is read on its own floor."""
    block, open_headings = [], []
    for line in text.splitlines() + [""]:
        if line.strip().startswith("|"):
            block.append(line.strip())
            continue
        if len(block) >= 2:
            yield block, [title for _, title in reversed(open_headings)]
        block = []
        heading, bold = _HEADING.match(line), _BOLD_LINE.match(line)
        if heading or bold:
            depth, title = (len(heading.group(1)), heading.group(2)) if heading else (7, bold.group(1))
            open_headings = [(d, t) for d, t in open_headings if d < depth] + [(depth, title)]


def _find(header, words):
    for i, cell in enumerate(header):
        cell = _name(cell)
        if any(w in cell for w in words):
            return i
    return None


_PAIR = re.compile(_NUM + r"\s*(?:م|m)?\s*[×xX\*]\s*" + _NUM)


def _first_number(cell):
    found = re.search(r"(?<![\d.])" + _NUM + r"(?![\d.])", plain(cell))
    return float(found.group(1)) if found else None


def _room_rows(report):
    """(name, {"dims": (a, b) | None, "area": a | None}, [floor texts]) of every row of
    a room table; the floor texts are the row's floor cell, else the headings above."""
    for block, headings in _tables(report):
        header = _cells(block[0])
        rows = block[2:] if re.fullmatch(r"[\s|:\-]+", block[1]) else block[1:]
        name_col = _find(header, ("فراغ", "غرفه", "غرف", "اسم", "بيان", "room", "space", "الاستخدام"))
        floor_col = _find(header, ("دور", "طابق", "مستوي", "level", "floor"))
        area_col = _find(header, ("مساح", "area", "م2", "m2"))
        dims_col = _find(header, ("ابعاد", "مقاس", "dimension", "size"))
        width_col = _find(header, ("عرض", "width"))
        depth_col = _find(header, ("عمق", "طول", "depth", "length"))
        if name_col is None or (area_col, dims_col, width_col, depth_col) == (None, None, None, None):
            continue
        for row in rows:
            cells = _cells(row)
            if len(cells) <= name_col or not _name(cells[name_col]):
                continue
            values = {"area": None, "dims": None}
            if area_col is not None and area_col < len(cells) and area_col != name_col:
                values["area"] = _first_number(cells[area_col])
            pair = None
            for i in ([dims_col] if dims_col is not None else []) + list(range(len(cells))):
                if i is not None and i < len(cells) and i != name_col:
                    found = _PAIR.search(plain(cells[i]))
                    if found:
                        pair = (float(found.group(1)), float(found.group(2)))
                        break
            if pair is None and width_col is not None and depth_col is not None \
                    and max(width_col, depth_col) < len(cells):
                w, d = _first_number(cells[width_col]), _first_number(cells[depth_col])
                pair = (w, d) if w and d else None
            values["dims"] = pair
            floor = [cells[floor_col]] if floor_col not in (None, name_col) and floor_col < len(cells) \
                and _name(cells[floor_col]) else headings
            yield cells[name_col], values, floor


_REQUIREMENT = ("ادني", "لا يقل", "لا تقل", "يجب", "يلزم", "مطلوب", "يشترط", "اشتراط", "الكود",
                "على الاقل", "علي الاقل", "كحد", "متطلب", "minimum", "at least")


_CLAUSE = re.compile(r"[\n؛;،,]|\.(?=\s|$)")


def _clause(text, start, end):
    """The clause holding text[start:end]: a statement is judged in its own clause."""
    begin = max([m.end() for m in _CLAUSE.finditer(text, 0, start)] or [0])
    after = _CLAUSE.search(text, end)
    return text[begin:after.start() if after else len(text)]


def _requirement(text, start, end):
    # «الحديقة» can be part of a room name. Only «الحد» as a word
    # (or its dual/plural) states a limit.
    clause = _clause(text, start, end)
    return bool(re.search(r"الحد(?:ود|ين|ان)?\b", clause)) or any(w in clause for w in _REQUIREMENT)


# A stair limit the report quotes («لا يزيد ارتفاع القائمة عن 19.6 سم») is not the stair drawn.
_STAIR_LIMIT = ("لا يزيد", "لا تزيد", "لا يتجاوز", "لا تتجاوز", "اقصي", "حد اقصي", "يسمح", "مسموح")
RISER_TOLERANCE_M = 0.0025              # a riser said to the millimetre or the centimetre


_WORD_NUMBERS = {"واحد": 1, "وحيد": 1, "اثنان": 2, "اثنين": 2, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4,
                 "خمس": 5, "خمسه": 5}


def _counts(text, singular, dual, plural, zero=None):
    """Counts the report states for one kind of core: [(count, start, end)]."""
    one, two, many = "|".join(singular), "|".join(dual), "|".join(plural)
    patterns = (
        (r"(?<![%s])(?:ال)?(?:%s)\s+(?:ال)?(واحد|وحيد)(?![%s])" % (_AR, one, _AR), None),
        (r"(?<![%s])(?:ال)?(?:%s)(?![%s])" % (_AR, two, _AR), 2),
        (r"(?<![\d.])(\d{1,2})\s*(?:%s|%s)(?![%s])" % (one, many, _AR), None),
        (r"(?:ال)?(?:%s)\s*[:=]?\s*(\d{1,2})(?![\d.])" % many, None),
        (r"(?<![%s])(ثلاث|ثلاثه|اربع|اربعه|خمس|خمسه)\s+(?:ال)?(?:%s)(?![%s])" % (_AR, many, _AR), None),
    ) + (((zero, 0),) if zero else ())
    found = []
    for pattern, fixed in patterns:
        for match in re.finditer(pattern, text):
            if _requirement(text, match.start(), match.end()):
                continue
            value = fixed if fixed is not None else match.group(1)
            value = _WORD_NUMBERS.get(value, value) if isinstance(value, str) and not value.isdigit() else int(value)
            found.append((value, match.start(), match.end()))
    return found


# After a count of stairs or lifts: whom or what they serve, so it counts those only.
_OF_ONE_USE = re.compile(r"\s+(?:لل|(?:ال)?(?:نزلاء|ضيوف|ركاب|خدمه|سيارات|بضايع|موظفين|طواري|هروب)(?![%s]))" % _AR)

# Word stems that tie a depth to rooms, and those that tie it to something else.
_ROOM_WORDS = frozenset({"غرف", "مكتب", "مكاتب", "فراغ"})
_NOT_A_ROOM = frozenset({"رف", "رفوف", "ارتداد", "ارتدادات", "مسبح", "حوض", "اساس", "اساسات", "قاعد", "ترب",
                         "حفر", "رصيف", "ارصف", "سقف", "بلاط", "جدار", "جدر", "باب", "ابواب", "نافذ", "نوافذ",
                         "شباك", "خزان", "درج", "شوك", "رافع", "تحميل", "مشا"})


def _stems(text):
    return {_stem(t) for t in _name(text).split()}


def _near(values, stated):
    return min(values, key=lambda v: abs(v - stated)) if values else None


# Words that only say a text is about a floor: «الدور الأرضي» and «الأرضي» name one level.
_FLOOR_WORDS = frozenset({"دور", "طابق", "مستوي", "level", "floor"})


def _floor_words(text):
    return frozenset(w for w in (_bare(t) for t in _name(text).split()) if w not in _FLOOR_WORDS)


def _levels_named(texts, levels):
    """The levels named by the nearest of ``texts`` that names one, [] when none does.
    A level is named by its own words («الأول» in «الدور الأول»); a level named by a
    number alone only by that number alone («1», not «الشقة 1»)."""
    for text in texts:
        said, named = _floor_words(text), []
        for level in levels:
            words = _floor_words(level["name"])
            if words and (words == said or (not all(w.isdigit() for w in words) and words <= said)):
                named.append((len(words), level))
        if named:
            most = max(n for n, _ in named)
            return [level for n, level in named if n == most]
    return []


def mismatches(report, building):
    """Each statement of ``report`` (report.md text) that building.json does not
    bear out: [{"kind", "stated", "actual", "room"}], at most MAX_MISMATCHES."""
    if not isinstance(report, str) or not isinstance(building, dict):
        return []
    found = facts(building)
    rooms = [r for level in found["levels"] for r in level["rooms"]]
    level_of = {id(r): level["name"] for level in found["levels"] for r in level["rooms"]}

    def called(room):
        """A room as the owner finds it: with its floor when another floor has that name."""
        floors = {level_of[id(r)] for r in rooms if _name(r["name"]) == _name(room["name"])}
        return "%s (%s)" % (room["name"], level_of[id(room)]) if len(floors) > 1 else room["name"]
    known = [r["name"] for r in rooms] + [l["name"] for l in found["levels"]]
    site = building.get("site") if isinstance(building.get("site"), dict) else {}
    for feature in site.get("features") or []:
        if isinstance(feature, dict):
            known += [str(feature.get(k)) for k in ("name", "kind", "type") if feature.get(k)]
    known_tokens = [(_name(n), tokens(n)) for n in known]
    out, flagged = [], set()

    def add(item):
        key = (item["kind"], str(item.get("room")), str(item.get("stated")))
        if key not in flagged and len(out) < MAX_MISMATCHES:
            flagged.add(key)
            out.append(item)

    for name, values, floor in _room_rows(report):
        norm, mine = _name(name), tokens(name)
        if not mine or {_bare(t) for t in norm.split()} & NOT_ROOMS:
            continue
        if not any(norm == n or (len(norm) > 2 and norm in n) or (len(n) > 2 and n in norm) or (mine & t)
                   for n, t in known_tokens):
            add({"kind": "unknown_room", "stated": name.strip(), "actual": None, "room": name.strip()})
            continue
        same = [r for r in rooms if r["area"] is not None and _base(r["name"]) == _base(name)]
        if not same:
            continue
        # Review 86: a row is its own floor's room, and «غرفة نوم 2» is not «غرفة نوم 1».
        # The kitchens of two floors, or two numbered bedrooms, swapped in the report
        # each matched the other's size and passed.
        named = _levels_named(floor, found["levels"])
        if named:
            here = [r for level in named for r in level["rooms"] if any(r is s for s in same)]
            if not here:
                add({"kind": "room_floor", "stated": "، ".join(l["name"] for l in named),
                     "actual": "، ".join(l["name"] for l in found["levels"]
                                        if any(r is s for r in l["rooms"] for s in same)),
                     "room": name.strip()})
                continue
            same = here
        same = [r for r in same if _name(r["name"]) == norm] or same
        pair = values["dims"]
        # A size is clear, or a centreline one where the report says so: either is the building's.
        if pair and not any(abs(pair[0] - a) <= SIZE_TOLERANCE_M and abs(pair[1] - b) <= SIZE_TOLERANCE_M
                            for r in same for a, b in ((r["w"], r["d"]), (r["d"], r["w"]),
                                                       (r["axis_w"], r["axis_d"]), (r["axis_d"], r["axis_w"]))):
            near = min(same, key=lambda r: min(abs(pair[0] - r["w"]) + abs(pair[1] - r["d"]),
                                               abs(pair[0] - r["d"]) + abs(pair[1] - r["w"])))
            add({"kind": "room_size", "stated": "%s × %s" % (_m(pair[0]), _m(pair[1])),
                 "actual": "%s × %s" % (_m(near["w"]), _m(near["d"])), "room": called(near)})
            continue
        area = values["area"]
        if area and not any(abs(area - a) <= max(AREA_TOLERANCE[0], AREA_TOLERANCE[1] * a)
                            for r in same for a in (r["area"], r["axis_area"]) + (
                                (r["area_total"],) if "area_total" in r else ())):
            near = min(same, key=lambda r: abs(area - r["area"]))
            add({"kind": "room_area", "stated": _m(area), "actual": _m(near["area"]), "room": called(near)})

    text = plain(report).replace("|", " ")
    for kind, actual, words in (
            ("stair_count", found["stairs"], (("درج", "سلم"), ("درجان", "درجين", "سلمان", "سلمين"),
                                              ("ادراج", "سلالم"), None)),
            ("lift_count", found["lifts"], (("مصعد",), ("مصعدان", "مصعدين"), ("مصاعد",),
                                            r"(?:لا يوجد|بدون|دون|بلا)\s+(?:ال)?مصعد(?![%s])" % _AR))):
        for value, start, end in _counts(text, *words):
            # «مصعدان للنزلاء» of four lifts counts the guests' lifts, not all of them.
            if value != actual and not (0 < value < actual and _OF_ONE_USE.match(text, end)):
                add({"kind": kind, "stated": value, "actual": actual, "room": None})
                break
    figures = found["stair_figures"]
    if figures:
        # The stair's risers: their count and height as the sheets draw them (round 5);
        # plain() reads «قائمة» as «قايمه».
        for kind, pattern, actual in (
                ("stair_risers", r"(?<![\d.])(\d{1,2})\s*(?:قايمه|قايمات|قوايم)(?![%s])" % _AR,
                 sorted({f["risers"] for f in figures})),
                ("stair_riser", r"(?:قايمه|قوايم|قايمات)[^\n.؛;|]{0,24}?(?:بارتفاع|ارتفاعها|ارتفاعه|ارتفاع)\s*[:=]?\s*"
                 + _NUM + r"\s*(سم|م)(?![%s\d²])" % _AR, sorted({f["riser_m"] for f in figures})),
                ("stair_riser", r"ارتفاع\s+(?:ال)?(?:قايمه|قوايم)(?:\s+(?:ال)?درج)?\s*[:=]?\s*" + _NUM
                 + r"\s*(سم|م)(?![%s\d²])" % _AR, sorted({f["riser_m"] for f in figures}))):
            for match in re.finditer(pattern, text):
                if _requirement(text, match.start(), match.end()) or any(
                        w in _clause(text, match.start(), match.end()) for w in _STAIR_LIMIT):
                    continue
                if kind == "stair_risers":
                    stated = int(match.group(1))
                    if stated not in actual:
                        add({"kind": kind, "stated": stated, "actual": "، ".join(map(str, actual)), "room": None})
                    continue
                stated = float(match.group(1)) / (100 if match.group(2) == "سم" else 1)
                if all(abs(stated - r) > RISER_TOLERANCE_M for r in actual):
                    add({"kind": kind, "stated": _cm(stated), "actual": "، ".join(_cm(r) for r in actual),
                         "room": None})
    if found["corridor_widths"]:
        allowed = found["corridor_widths"] + found["corridor_axis_widths"] + found["aisles"]
        for pattern in (r"(?:ال)?(?:ممرات|ممر)((?:\s+[^\s\d]+){0,3}?)\s+(?:بعرض|عرضه|عرضها|عرض)\s*[:=]?\s*" + _NUM
                        + _METRES,
                        r"عرض\s+(?:ال)?(?:ممرات|ممر)((?:\s+[^\s\d]+){0,3}?)\s*[:=]?\s*" + _NUM + _METRES):
            for match in re.finditer(pattern, text):
                if _requirement(text, match.start(), match.end()) or _stems(match.group(1)) & _NOT_A_ROOM:
                    continue
                stated = float(match.group(2))
                if all(abs(stated - w) > SIZE_TOLERANCE_M for w in allowed):
                    add({"kind": "corridor_width", "stated": _m(stated),
                         "actual": "، ".join(_m(w) for w in found["corridor_widths"]), "room": None})
    names = set().union(*(tokens(r["name"]) for r in rooms)) if rooms else set()
    for match in re.finditer(r"(?:بعمق|عمقها|عمقه|عمق)\s*[:=]?\s*" + _NUM + _METRES, text):
        clause = _clause(text, match.start(), match.end())
        before = clause[:max(0, clause.find(match.group(0)))]
        if _requirement(text, match.start(), match.end()) or _stems(before) & _NOT_A_ROOM:
            continue
        # A room may be named «الصالة المطلة على الحديقة». The shared noun
        # is not evidence that a depth stated for the garden is a room size.
        # Keep checking explicit rooms in the same clause, including ones
        # described by the garden they face.
        if not (_stems(before) & _ROOM_WORDS) and re.search(
                r"(?:^|\s)(?:ال)?(?:حديقه|فناء|حوش)(?: (?:ال)?(?:خلفي|امامي|جانبي)ه?)?$",
                _name(before)):
            continue
        if not (_stems(before) & _ROOM_WORDS or tokens(before) & names):
            continue
        stated = float(match.group(1))
        if found["dimensions"] and all(abs(stated - v) > SIZE_TOLERANCE_M for v in found["dimensions"]):
            add({"kind": "depth", "stated": _m(stated), "actual": _m(_near(found["dimensions"], stated)),
                 "room": None})
    return out


def describe(item):
    """One mismatch as the owner reads it, in Arabic."""
    kind, stated, actual, room = item["kind"], item.get("stated"), item.get("actual"), item.get("room")
    if kind == "unknown_room":
        return "يذكر التقرير «%s»، ولا يوجد فراغ بهذا الاسم في التصميم المحفوظ." % room
    if kind == "stair_count":
        return "عدد الأدراج في التقرير %s، وفي التصميم المحفوظ %s." % (stated, actual)
    if kind == "lift_count":
        return "عدد المصاعد في التقرير %s، وفي التصميم المحفوظ %s." % (stated, actual)
    if kind == "room_size":
        return "أبعاد «%s» في التقرير %s م، وفي التصميم المحفوظ %s م." % (room, stated, actual)
    if kind == "room_area":
        return "مساحة «%s» في التقرير %s م²، وفي التصميم المحفوظ %s م²." % (room, stated, actual)
    if kind == "room_floor":
        return "يذكر التقرير «%s» في «%s»، وهذا الفراغ في التصميم المحفوظ في «%s»." % (room, stated, actual)
    if kind == "corridor_width":
        return "عرض الممر في التقرير %s م، وعرض الممرات في التصميم المحفوظ %s م." % (stated, actual)
    if kind == "stair_risers":
        return "عدد قوائم الدرج في التقرير %s، وفي التصميم المحفوظ %s." % (stated, actual)
    if kind == "stair_riser":
        return "ارتفاع قائمة الدرج في التقرير %s سم، وفي التصميم المحفوظ %s سم." % (stated, actual)
    if kind == "depth":
        return "يذكر التقرير عمقًا قدره %s م لا يوجد في التصميم المحفوظ (أقرب بُعد مرسوم %s م)." % (stated, actual)
    return "في التقرير ما لا يطابق التصميم المحفوظ."


# ── the designer's check (one entry of checks.json) ──────────────────────────
DELIVERABLES = ("report.md", "plans.pdf", "plans.dxf", "model.glb")


MINISTRY_AR = "وزارة البلديات والإسكان"
MINISTRY_ABBREVIATION = re.compile(r"(?<![A-Za-z])MoMAH(?![A-Za-z])", re.IGNORECASE)


def read_building(path):
    """building.json, its storeys numbered and named as the sheets and the plan ACS keeps name them."""
    with open(path, encoding="utf-8") as handle:
        building = json.load(handle)
    number_from_street(building)
    return building


def check(outputs="/mnt/session/outputs"):
    """{"module", "function", "blocking", "advisory"}: report.md against the
    final building.json, and every deliverable drawn after its last change."""
    blocking = []
    building_path = os.path.join(outputs, "building.json")
    try:
        building = read_building(building_path)
    except (OSError, ValueError) as exc:
        return {"module": "acs_report_facts", "function": "check", "advisory": [],
                "blocking": ["building.json cannot be read (%s)" % type(exc).__name__]}
    try:
        with open(os.path.join(outputs, "report.md"), encoding="utf-8") as handle:
            report = handle.read()
    except OSError:
        report = None
        blocking.append("report.md is missing")
    if report is not None:
        blocking += [describe(m) for m in mismatches(report, building)]
        if "حقائق التصميم" not in report:
            blocking.append("report.md lacks the facts section: paste the output of "
                            "`python3 acs_report_facts.py --markdown building.json` unchanged")
        # Live 2026-12-07: the owner's report cited «MOMAH 2024 §4-2-4 (6)».
        if MINISTRY_ABBREVIATION.search(report):
            blocking.append("report.md names the ministry «MOMAH»: the owner reads Arabic, write "
                            "«" + MINISTRY_AR + "»")
    changed = os.path.getmtime(building_path)
    renders = os.path.join(outputs, "renders")
    later = [n for n in DELIVERABLES if os.path.exists(os.path.join(outputs, n))]
    later += ["renders/" + n for n in sorted(os.listdir(renders)) if n.lower().endswith(".png")] \
        if os.path.isdir(renders) else []
    for name in later:
        if os.path.getmtime(os.path.join(outputs, name)) < changed:
            blocking.append("%s is older than the last change of building.json: draw or write it again from "
                            "the final building.json" % name)
    return {"module": "acs_report_facts", "function": "check", "blocking": blocking, "advisory": []}


# ── «الفحوص»: written by ACS from checks.json (audit ENG-08) ──────────────────
# The designer wrote the checks part of its report in its own words, and could
# explain a zoning advisory away in the assumptions. ACS writes this section from
# checks.json as delivered: per check, fixed words on what it looks at and what
# it does not verify, then every finding it left as an open item. Each entry:
# (name, what it looks at, what it does not verify).
CHECK_SCOPE = {
    "acs_validate": ("هندسة المخطط", "تداخل الفراغات، والأبواب والنوافذ، وتطابق الأدوار فوق بعضها",
                     "أي اشتراط نظامي أو كود بناء"),
    "acs_life_safety": ("المخارج والأدراج", "عدد الأدراج في كل دور وتباعدها، وتسع غرفة الدرج لدرج بارتفاع "
                        "الدور، وأبواب القاعات المزدحمة", "متطلبات الحماية من الحريق كاملةً؛ يراجعها مهندس معتمد"),
    "acs_plan_integrity": ("المساحات غير المغطاة", "مساحات داخل المبنى لا يغطيها أي فراغ",
                           "الإنشاء أو الاشتراطات"),
    "acs_dwelling_zoning": ("توزيع المسكن", "قرب المجلس ودورة مياه الضيوف من المدخل، وطريق الضيوف إلى المجلس "
                            "والمقلط، وخصوصية غرف العائلة", "مساحات الغرف أو الاشتراطات"),
    "acs_plot_rules": ("حدود الأرض", "الارتدادات ونسبة التغطية والمواقف حسب بيانات الأرض المذكورة "
                       "أو الافتراضات المعلنة، وبعض قواعد التخطيط الأساسية", "اشتراطات أمانة منطقتك لهذه الأرض؛ راجعها معها"),
    "acs_residential_access": ("الوصول داخل المساكن", "الوصول من مدخل كل مسكن إلى فراغاته عبر الأبواب",
                               "الوصول من الشارع أو عروض الهروب أو وصول ذوي الإعاقة"),
    "acs_drawing_text": ("الكتابة العربية في الرسومات", "اتصال الحروف العربية واتجاهها في ملف المخططات "
                         "PDF والصور", "صحة الرسم نفسه"),
    "acs_report_facts": ("التقرير والملفات", "مطابقة التقرير للتصميم المحفوظ، ورسم كل ملف بعد آخر تعديل",
                         "التصميم نفسه"),
    "acs_designer_draw": ("اكتمال الرسم", "رسم كل باب ونافذة على جداره، ووجود الصور الخارجية والواجهات", "صحة التصميم نفسه"),
    "warehouse_planning": ("تخطيط المستودع", "أبعاد الأرصفة وساحة الشاحنات والممرات حسب إرشادات التخطيط المنشورة",
                           "الاشتراطات أو منظومة الحريق"),
}
GUIDANCE_SCOPE = ("إرشادات نوع المبنى", "ما توصي به الإرشادات المهنية لهذا النوع من المباني",
                  "أي اشتراط نظامي")
UNKNOWN_SCOPE = ("لا يعرّفه ACS", "", "")
CHECKS_LISTED = 30
OPEN_ITEMS = 40                 # findings kept, all checks together
ITEM_CHARS = 240


def _scope(module):
    key = re.split(r"[./:]", (module or "").strip().lower().rsplit("/", 1)[-1].replace(".py", ""))[0]
    if key in CHECK_SCOPE:
        return CHECK_SCOPE[key]
    # A building-type pack is named here as the designer's checks.json writes it; this
    # module imports no pack. The same packs also run in ACS's own review of every
    # revision, on every path (acs_type_review, the review's scope "type_rules", B7).
    if key.split("_")[:2] == ["acs", "typology"] or key == "acs_healthcare_program":
        return GUIDANCE_SCOPE
    return UNKNOWN_SCOPE


def _finding(item):
    """A finding's words, whatever form the designer wrote it in."""
    if isinstance(item, dict):
        item = next((item[k] for k in ("ar", "message", "text", "note")
                     if isinstance(item.get(k), str) and item[k].strip()), "")
    text = " ".join(str(item).split()) if isinstance(item, (str, int, float)) else ""
    prefix = "room names not found as written in plans.pdf:"
    if text.startswith(prefix) and text[len(prefix):].strip():
        text = "لم تظهر الأسماء التالية كاملة كما كُتبت في المخطط. راجع دليل الفراغات. " + text[len(prefix):].strip()
    return text if len(text) <= ITEM_CHARS else text[:ITEM_CHARS - 1] + "…"


def checks_summary(raw):
    """checks.json (bytes, or None when not delivered) as the review keeps it:
    {"present": False} | {"present": True, "unread": True} |
    {"present": True, "checks": [{"module", "blocking", "advisory", "open",
    "other"}], "skipped"}. "open" holds the Arabic words of the blocking findings
    then the advisories, OPEN_ITEMS in all; "other" counts those written in
    another language and those over the bound."""
    if raw is None:
        return {"present": False}
    try:
        data = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
    except (ValueError, TypeError):
        return {"present": True, "unread": True}
    entries = data.get("checks") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        return {"present": True, "unread": True}
    room, out = OPEN_ITEMS, []
    for entry in entries[:CHECKS_LISTED]:
        if not isinstance(entry, dict):
            continue
        lists = [entry.get(k) if isinstance(entry.get(k), list) else ([entry[k]] if entry.get(k) else [])
                 for k in ("blocking", "advisory")]
        # What was read in his words is asked about once before the approval; it does not stop it.
        asked = [f for f in lists[0] if isinstance(f, dict) and isinstance(f.get("ask"), dict)]
        if asked:
            from acs_brief_check import ask_line
            lists = [[f for f in lists[0] if f not in asked], [ask_line(f["ask"]) or f for f in asked] + lists[1]]
        words = [("blocking" if i == 0 else "advisory", _finding(f)) for i, group in enumerate(lists) for f in group]
        arabic = [(kind, w) for kind, w in words if re.search("[%s]" % _AR, w)][:room]
        room -= len(arabic)
        out.append({"module": str(entry.get("module") or "")[:60], "blocking": len(lists[0]),
                    "advisory": len(lists[1]), "open": [[kind, w] for kind, w in arabic],
                    "other": len(words) - len(arabic)})
    return {"present": True, "checks": out, "skipped": max(0, len(entries) - CHECKS_LISTED)}


def _notes(n):
    if n == 1:
        return "ملاحظة واحدة"
    if n == 2:
        return "ملاحظتان"
    return ("%d ملاحظات" if 3 <= n <= 10 else "%d ملاحظة") % n


NOT_DONE_TITLE = "ما لم ينفّذه ACS من طلبك بعد"


def not_done_markdown(items):
    """report.md's section on what ACS did not do from the owner's request, each in his
    own words with what was drawn instead (B6): [{"label", "shown"}] as
    acs_brief_check.not_done gives it; "" when there is none."""
    rows = [i for i in items or () if isinstance(i, dict) and str(i.get("label") or "").strip()
            and str(i.get("shown") or "").strip()]
    if not rows:
        return ""
    # FB-06 (D1-12): a size or an area no row read (acs_brief_check.unread_items) is listed too.
    unread = any(i.get("unread") is True for i in rows)
    judged = any(i.get("judged") is True for i in rows)     # missing, as the AI read it (acs_brief_judge)
    lines = ["## " + NOT_DONE_TITLE, "",
             ("ذكرتَ في وصفك ما ينقص التصميم أو لا يرسمه ACS بعد. راجع البنود التالية وحالة الاعتماد في مشروعك قبل المتابعة." if judged else
              "ذكرتَ في وصفك ما لا يرسمه ACS بعد أو ما لم نقرأه آليًا. راجع البنود التالية وحالة الاعتماد في مشروعك قبل المتابعة."
              if unread else "ذكرتَ في وصفك ما لا يرسمه ACS بعد. راجع البنود التالية وحالة الاعتماد في مشروعك قبل المتابعة."), ""]
    lines += ["- «%s»: %s" % (str(i["label"]).strip(), str(i["shown"]).strip()) for i in rows]
    return "\n".join(lines + [""])


def checks_markdown(summary):
    """The «الفحوص» section ACS puts at the top of the report (Arabic markdown)."""
    if not isinstance(summary, dict):
        return ""
    unverified = "، ولا يعتمد ACS ما يذكره التقرير عنها."
    checks = summary.get("checks") if isinstance(summary.get("checks"), list) else None
    if not summary.get("present"):
        return "\n".join(["## الفحوص", "", "لم يسلّم المصمم ملف الفحوص (checks.json)، فلا يُعرف "
                          "أي الفحوص أجرى المصمم ولا نتائجها" + unverified, ""])
    if summary.get("unread") or checks is None:
        return "\n".join(["## الفحوص", "", "تعذّر على ACS قراءة ملف الفحوص (checks.json)، فلا يُعرف "
                          "منه أي الفحوص أجرى المصمم ولا نتائجها" + unverified, ""])
    if not checks:
        return "\n".join(["## الفحوص", "", "ملف الفحوص (checks.json) لا يذكر أي فحص" + unverified, ""])
    lines = ["## الفحوص", "",
             "كتب ACS هذا القسم من ملف الفحوص (checks.json) الذي سلّمه المصمم، لا من كلام التقرير. "
             "هذه الفحوص لا تشمل الإنشاء ولا الأعمال الكهربائية والميكانيكية ولا موافقة البلدية، "
             "ولا تعني مطابقة كود البناء.", ""]
    opened, other = [], 0
    for c in checks:
        scope = _scope(c.get("module"))
        blocking, advisory = int(c.get("blocking") or 0), int(c.get("advisory") or 0)
        result = "بلا ملاحظات" if not blocking and not advisory else " و".join(
            ([_notes(blocking) + " تمنع الاعتماد ولم تُحل"] if blocking else []) +
            ([_notes(advisory) + " للمراجعة"] if advisory else []))
        if scope is UNKNOWN_SCOPE:
            lines.append("- **فحص لا يعرّفه ACS**: لا يُعرف ما ينظر فيه وما لا يتحقق منه. النتيجة: %s." % result)
        else:
            lines.append("- **فحص %s**: ينظر في %s، ولا يتحقق من %s. النتيجة: %s." % (scope + (result,)))
        opened += [(kind, words, scope[0]) for kind, words in c.get("open") or []]
        other += int(c.get("other") or 0)
    if summary.get("skipped"):
        lines.append("- وفي الملف فحوص أخرى لم تُعرض هنا (%d)." % summary["skipped"])
    if opened or other:
        lines += ["", "### بنود مفتوحة", ""]
        lines += ["- فحص %s%s: %s" % (name, " (يمنع الاعتماد ولم يُحل)" if kind == "blocking" else "", words)
                  for kind, words, name in opened]
        if other:
            lines.append("- ملاحظات أخرى (%d) لم تُعرض هنا لأنها مكتوبة بغير العربية أو تزيد على هذه القائمة، "
                         "وهي في ملف الفحوص." % other)
    return "\n".join(lines + [""])


def type_scope_markdown(scope):
    """«ما لم نفحصه لهذا النوع» as a report section (plan B1): the review's
    "type_scope" (acs_plan_review, from acs_type_scopes.json) with its one line
    naming the building type, then every row the review did not check, in the
    words the review page shows, and the review's access line (readiness D1-18,
    FB-09). "" when there is neither."""
    if not isinstance(scope, dict):
        return ""
    rows = [r for r in scope.get("rows") or [] if isinstance(r, dict) and r.get("status") == "NOT_CHECKED"
            and isinstance(r.get("label_ar"), str) and r["label_ar"].strip()]
    title = scope.get("title_ar")
    access = scope.get("access_ar").strip() if isinstance(scope.get("access_ar"), str) else ""
    if not (rows or access) or not isinstance(title, str) or not title.strip():
        return ""
    lines = ["## " + title.strip(), ""]
    if isinstance(scope.get("no_type_checks_ar"), str) and scope["no_type_checks_ar"].strip():
        lines += [scope["no_type_checks_ar"].strip() + ".", ""]     # D1-17
    if rows and isinstance(scope.get("line_ar"), str) and scope["line_ar"].strip():
        lines += [scope["line_ar"].strip(), ""]
    for r in rows:
        status = r.get("status_ar") if isinstance(r.get("status_ar"), str) else ""
        lines.append("- " + r["label_ar"].strip() + (" — " + status if status else ""))
    if access:
        lines += ([""] if rows else []) + [access + "."]
    return "\n".join(lines + [""])


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--markdown"]:
        sys.stdout.write(facts_markdown(read_building(args[1] if len(args) > 1 else "/mnt/session/outputs/building.json")))
        sys.exit(0)
    result = check(args[0] if args else "/mnt/session/outputs")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    sys.exit(1 if result["blocking"] else 0)
