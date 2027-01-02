"""Building elements of an approved plan, for its IFC4 file (live QA 2026-11-29, E-4).

The approved IFC4 carried spaces only: no wall, door, window, slab or stair, no
area quantity, and a manifest whose ``losses`` was an empty list. QA found it on
an approved warehouse and clinic. This module derives those elements from the
same drafting layer that draws the PDF/SVG/DXF sheets (:mod:`acs_plan_drafting`),
so the IFC and the sheets show one building:

* IfcWall for every wall the sheets draw (declared room walls and the building
  envelope around open-plan zones), at the model's wall thickness, from each
  room's own floor (split levels) to its stated wall height; Pset_WallCommon
  says whether it is external.
* IfcDoor / IfcWindow (dock doors included) at their stated widths, heights and
  sills, each in an IfcOpeningElement that voids its host wall. An opening
  without a leaf (acs_geometry_contract.open_passage) is that IfcOpeningElement
  alone, with no IfcDoor filling it. How a door opens (OperationType) is what the
  sheets draw (acs_storey_geometry.door_swings). ACS_OpeningSource links the
  tag to the declaring room on this storey, the actual host and, where known,
  the sheet's swing decision. It does not infer adjacency from a shared wall.
* A room's bays and chamfers (room shapes, stage 3): each straight facet, and
  each chord of an arc, its own IfcWall on its own axis, placed and turned to it
  (acs_room_shape.wall_runs, the 3D's geometry); the host walls stop at a bay's
  mouth and a chamfer's legs. Their doors and windows are cut in the facet wall
  they stand in. A chamfer's solid corner is an IfcWall infill to the outer faces.
* IfcSlab per level and per split floor: the approved 3D's level plate (the
  union of the level's rooms, 0.15 m), opened where a stair arrives; a bay's
  floor is in it and a chamfer's cut-off corner is not (unless solid).
* Every roof level the approved 3D draws (night audit 2026-12-23: the building was
  open to the sky): its plate as an IfcSlab .ROOF. (same thickness, outset, holes
  and height) and its parapets as IfcWall .PARAPET., in the storey the roof covers;
  a roof is never a storey. An enclosed room on a roof level is exported as any
  other room's walls, doors and windows are. Layers, slope, drainage and structure
  are not modelled and stay in ``losses``.
* IfcStair for each stair the sheets draw, built tread by tread from the same
  figures (stated where the model states them).
* IfcRamp and IfcStair for the ramps and steps the site states outside the
  building (launch test 2026-12-02, C-2: the clinic's ramp and entrance steps
  were missing from its IFC), on the ground storey from the natural ground up to
  the floor or landing they reach, as the approved 3D and the sheets draw them.
* IfcSite contains the approved perimeter's separate IfcWall segments, with
  full-height gaps, and the measured parking paint (IfcBuildingElementProxy).
  No gate leaf, parking capacity or unmeasured perimeter is inferred.
  ACS_PathFootprints records named rectangular paths in ACS plan coordinates.
  It describes source footprints only, without paving solids or route lengths.
* Qto_SpaceBaseQuantities on every IfcSpace: net floor area between wall faces
  (the sheets' figure) and gross area to the wall centre lines (the room
  rectangle, or its outline when it has bays or chamfers), its height and perimeter; ACS_SpaceSize gives its clear size
  between the wall faces («5.55 × 5.30», owner decision 2026-12-01).

Whatever is still not exported is listed in ``losses`` (never an empty list).
Nothing here writes to the model, calls a provider or claims structural or
regulatory approval. Standard library only.
"""
from __future__ import annotations

import math
import re

import acs_plan_drafting as DR
import acs_room_shape as RS
import acs_storey_geometry as SG
import acs_storey_names as NAMES
from acs_geometry_contract import SPLIT_LEVEL_KEY, level_elevation, open_air, open_passage, stair_room, wall_edges

SCHEMA = "acs.plan-ifc-elements/1.0"
DOOR_LEAF_M = 0.05            # acs_compiler's door leaf
WINDOW_PANE_M = 0.04          # acs_compiler's glazing
OPENING_EXTRA_M = 0.02        # an opening cuts slightly deeper than its wall
LANDING_M = 0.15
TOL = DR.TOL
WALL_TYPE = {"cut": "STANDARD", "low": "PARAPET", "glazed": "USERDEFINED"}
CATEGORY_RANK = {"low": 0, "glazed": 1, "cut": 2}
NOT_EXPORTED_COLLECTIONS = ("furniture", "points", "racks", "lanes", "stations")


def _q(value: float) -> float:
    out = round(float(value), 6)
    return 0.0 if out == 0 else out


def _num(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _loss(kind, severity, entity_id, message):
    return {"entity_id": entity_id, "type": kind, "severity": severity, "message": message}


def _door_operation(o: dict, x: float, y: float, rot: float, width: float) -> tuple[str, float, float, float]:
    """(IfcDoorTypeOperationEnum, x, y, rot): the way the approved sheets open this door
    (acs_storey_geometry). IFC4: a panel swings towards the door's positive y-axis, left
    and right as seen along it, so a door that opens the other way is placed from its
    other jamb, turned half round."""
    if o.get("style") == "roller":
        return "ROLLINGUP", x, y, rot
    if o.get("style") == "sliding":
        return "DOUBLE_DOOR_SLIDING", x, y, rot
    leaves = o.get("leaves")
    if not leaves:
        return "NOTDEFINED", x, y, rot
    turn = math.radians(rot)
    along = (math.cos(turn), math.sin(turn))
    hinge, tip = ((p[0], -p[1]) for p in (leaves[0]["hinge"], leaves[0]["open"]))
    at = (hinge[0] - x) * along[0] + (hinge[1] - y) * along[1]
    if (tip[0] - hinge[0]) * -along[1] + (tip[1] - hinge[1]) * along[0] < 0:
        x, y, rot, at = _q(x + along[0] * width), _q(y + along[1] * width), rot + 180.0, width - at
    if len(leaves) == 2:
        return "DOUBLE_DOOR_SINGLE_SWING", x, y, rot
    return "SINGLE_SWING_LEFT" if at < width / 2 else "SINGLE_SWING_RIGHT", x, y, rot


# ---------------------------------------------------------------------------
# Walls: the drafting pieces merged per wall line, with heights
# ---------------------------------------------------------------------------
def _walls(pieces: list, rooms: list, t: float) -> list[dict]:
    lines = {}
    for p in pieces:
        if p["u1"] - p["u0"] > TOL:
            lines.setdefault((p["axis"], p["fixed"]), []).append(p)
    segments = []
    for (axis, fixed), group in sorted(lines.items()):
        cuts = sorted({v for p in group for v in (p["u0"], p["u1"])})
        cells = []
        for a, b in zip(cuts, cuts[1:]):
            if b - a <= TOL:
                continue
            cover = [p for p in group if p["u0"] <= a + TOL and p["u1"] >= b - TOL]
            if not cover:
                continue
            lead = max(cover, key=lambda p: (p["top"], CATEGORY_RANK[p["category"]]))
            key = (_q(min(p["base"] for p in cover)), _q(max(p["top"] for p in cover)), lead["category"],
                   any(p["basis"] == "ENVELOPE_OF_OPEN_PLAN" for p in cover))
            names = {p["room"] for p in cover if p["room"]}
            if cells and cells[-1]["key"] == key and abs(cells[-1]["u1"] - a) <= TOL:
                cells[-1]["u1"] = b
                cells[-1]["rooms"] |= names
            else:
                cells.append({"axis": axis, "fixed": fixed, "u0": a, "u1": b, "key": key, "rooms": set(names)})
        segments.extend(cells)
    out = []
    for seg in segments:
        ends = []
        for end in (seg["u0"], seg["u1"]):
            meets = any(o["axis"] != seg["axis"] and abs(o["fixed"] - end) <= TOL
                        and o["u0"] - TOL <= seg["fixed"] <= o["u1"] + TOL for o in segments)
            ends.append(t / 2 if meets else 0.0)
        base, top, category, envelope = seg["key"]
        sides = _sides(rooms, seg["axis"], seg["fixed"], (seg["u0"] + seg["u1"]) / 2)
        out.append({"axis": seg["axis"], "fixed": _q(seg["fixed"]), "u0": _q(seg["u0"] - ends[0]),
                    "u1": _q(seg["u1"] + ends[1]), "span": [_q(seg["u0"]), _q(seg["u1"])],
                    "base": base, "height": _q(top - base), "category": category,
                    "external": envelope or len(sides) < 2, "rooms": sorted(seg["rooms"]),
                    "basis": "ENVELOPE_OF_OPEN_PLAN" if envelope else "DECLARED_ROOM_WALL"})
    return out


def _shape_walls(model: dict, rooms: list, t: float, offsets: dict, heights: dict) -> tuple[list, list, list]:
    """(walls, openings, joints) of the level's bays and chamfers.

    ``walls``: one per facet run of acs_room_shape.wall_runs (an arc's chords each),
    its axis from ``p0`` at ``angle_deg`` (canonical: x towards +z), ``length``
    including the run's joint extensions, and each solid corner's infill
    (``points``). ``openings``: each facet door or window cut on its run, with the
    facet wall it voids. ``joints``: (x, z, ext) where a host wall's piece meets a
    feature, for the host walls to go on past (the 3D's own joint)."""
    industrial = str((model.get("meta") or {}).get("type", "residential")).lower() in DR.INDUSTRIAL_TYPES
    walls, openings, joints = [], [], []
    inside = [r for r in rooms if not open_air(r)]
    for room in rooms:
        if not RS.has_shape(room):
            continue
        mode = room.get("walls")
        if mode in ("none", "line") or (not isinstance(mode, list) and not wall_edges(room, industrial)):
            continue
        height = heights.get(id(room), SG.room_height(room, SG.clear_height(model)))
        built = {"low": 1.10, "rail": 1.10, "half": 1.80}.get(mode, height) if isinstance(mode, str) else height
        base = offsets.get(room.get("id"), 0.0)
        category = DR._wall_category(room, SG.clear_height(model))
        runs = RS.wall_runs(room, t)
        feature_runs = {}
        for run in runs:
            if run["kind"] != "edge":
                feature_runs.setdefault((run["kind"], run["feature"]), []).append(run)
        for run in runs:
            if run["kind"] == "edge":
                for end, ext in ((run["p0"], run["ext0"]), (run["p1"], run["ext1"])):
                    if ext > 0:
                        joints.append((end[0], end[1], ext))
                continue
            (x0, z0), (x1, z1), length = run["p0"], run["p1"], run["length"]
            dx, dz = (x1 - x0) / length, (z1 - z0) / length
            tag = ("bay_%d_facet_%d_piece_%d" % (run["feature"], run["facet"], run["piece"]) if run["kind"] == "bay"
                   else "chamfer_%d" % run["feature"])
            wall = {"axis": None, "p0": [_q(x0 - dx * run["ext0"]), _q(z0 - dz * run["ext0"])],
                    "angle_deg": math.degrees(math.atan2(dz, dx)), "length": _q(length + run["ext0"] + run["ext1"]),
                    "base": _q(base), "height": _q(built), "category": category, "external": True,
                    "rooms": [str(room.get("id"))], "basis": "DECLARED_ROOM_FEATURE",
                    "feature": run["id"], "tag": tag}
            walls.append(wall)
            feature = RS._items(room, "bays" if run["kind"] == "bay" else "chamfers")[run["feature"]]
            for cut in run["cuts"]:
                item = RS._items(feature, cut["key"])[cut["index"]]
                group = "door" if cut["key"] == "doors" else "window"
                kind = "passage" if group == "door" and open_passage(item, industrial) else group
                sill = 0.0 if group == "door" else (float(item["sill"]) if DR._num(item.get("sill")) else None)
                h = float(item["height"]) if DR._num(item.get("height")) else None
                # The void runs on through the joint into the next chord's wall; the
                # window or door itself stops at the chord's end (its stated width).
                u0, a, b = cut["u0"] + run["ext0"], max(cut["u0"], 0.0) + run["ext0"], min(cut["u1"], length) + run["ext0"]
                openings.append({"kind": kind, "wall": wall, "p0": [_q(wall["p0"][0] + dx * u0), _q(wall["p0"][1] + dz * u0)],
                                 "panel_p0": [_q(wall["p0"][0] + dx * a), _q(wall["p0"][1] + dz * a)],
                                 "panel_width": _q(b - a), "pieces": len(feature_runs[(run["kind"], run["feature"])]),
                                 "angle_deg": wall["angle_deg"], "width": _q(cut["u1"] - cut["u0"]),
                                 "height": None if h is None else _q(h),
                                 "base": None if sill is None else _q(base + sill), "tag": item.get("id"),
                                 "glass": item.get("material") == "glass", "rooms": [str(room.get("id"))],
                                 "feature": run["id"], "piece": tag})
                if group == "door":
                    ends = [[x0 + dx * u, z0 + dz * u] for u in (max(cut["u0"], 0.0), min(cut["u1"], length))]
                    x, z, w, d = room["rect"]
                    away = ((ends[0][0] + ends[1][0]) / 2 - x - w / 2, (ends[0][1] + ends[1][1]) / 2 - z - d / 2)
                    out = 1 if -dz * away[0] + dx * away[1] > 0 else -1
                    openings[-1].update(style=SG.leaf_style(item, cut["u1"] - cut["u0"], industrial),
                                        leaves=SG.feature_leaves(ends, (-dz * out, dx * out), item, cut["u1"] - cut["u0"], industrial))
        solid = RS.solid_corners(room, [o for o in inside if o is not room])
        for fill in RS.corner_infills(room, t, solid):
            walls.append({"axis": None, "points": [[_q(x), _q(z)] for x, z in fill["points"]], "base": _q(base),
                          "height": _q(built), "category": category, "external": True,
                          "rooms": [str(room.get("id"))], "basis": "CHAMFER_SOLID_CORNER", "feature": fill["id"],
                          "tag": "solid_" + fill["corner"]})
    return walls, openings, joints


def _meet_joints(walls: list, joints: list) -> None:
    """A host wall whose end stands where it meets a bay or a chamfer goes on past
    the joint as the 3D's does (acs_room_shape.wall_runs), so the corner closes."""
    for wall in walls:
        for k, key in ((0, "u0"), (1, "u1")):
            end = wall["span"][k]
            if abs(wall[key] - end) > TOL:
                continue                              # already meets a wall across
            x, z = (end, wall["fixed"]) if wall["axis"] == "x" else (wall["fixed"], end)
            ext = next((e for jx, jz, e in joints if abs(jx - x) <= TOL and abs(jz - z) <= TOL), 0.0)
            if ext:
                wall[key] = _q(end - ext if k == 0 else end + ext)


def _shape_plates(rooms: list, outset: float) -> tuple[list, list]:
    """(holes, polygons) a slab takes from its rooms' bays and chamfers, as the
    approved 3D's plate (acs_compiler._shape_plates)."""
    holes, polygons = [], []
    inside = [r for r in rooms if not open_air(r)]
    for room in rooms:
        if not RS.has_shape(room):
            continue
        cut = set(RS.CORNERS) - RS.solid_corners(room, [o for o in inside if o is not room])
        pieces = RS.plate_pieces(room, outset, cut)
        holes += [(h[0], h[1], h[0] + h[2], h[1] + h[3]) for h in pieces["holes"]]
        polygons += [p["points"] for p in pieces["bays"] + pieces["corners"]]
    return holes, polygons


def _bay_caps(below: list, rooms: list, outset: float) -> list:
    """Bays of the storey below whose room this level covers behind the mouth but
    not over the bay: this level's slab goes over them (acs_compiler._bay_caps)."""
    caps = []
    for room in below:
        if not RS.has_shape(room):
            continue
        for bay in RS.plate_pieces(room, outset)["bays"]:
            if any(RS.covers(r, *bay["inside"]) for r in rooms) and not any(RS.covers(r, *bay["outside"]) for r in rooms):
                caps.append(bay["points"])
    return caps


def _sides(rooms: list, axis: str, fixed: float, mid: float) -> set:
    """Which sides (+1 larger coordinate, -1 smaller) of a wall line hold an indoor room."""
    sides = set()
    for room in rooms:
        if DR.open_air(room):
            continue
        x, z, w, d = room["rect"]
        lo, hi, s0, s1 = (z, z + d, x, x + w) if axis == "x" else (x, x + w, z, z + d)
        if not s0 - TOL <= mid <= s1 + TOL:
            continue
        if abs(lo - fixed) <= TOL:
            sides.add(1)
        elif abs(hi - fixed) <= TOL:
            sides.add(-1)
        elif lo < fixed < hi:
            sides.update((1, -1))
    return sides


def _host(walls: list, axis: str, fixed: float, mid: float, bottom: float, top: float):
    """The wall an opening stands in: on its line and, of two one above the other, at its height."""
    found = [k for k, wall in enumerate(walls)
             if wall["axis"] == axis and abs(wall["fixed"] - fixed) <= TOL
             and wall["span"][0] - TOL <= mid <= wall["span"][1] + TOL]
    level = [k for k in found if walls[k]["base"] < top - TOL and walls[k]["base"] + walls[k]["height"] > bottom + TOL]
    # No wall at its height: the ground one as before, never a wall that starts above the opening.
    return next(iter(level or [k for k in found if walls[k]["base"] < top - TOL]), None)


# ---------------------------------------------------------------------------
# Slabs: the approved 3D's plate, per floor level, opened where a stair arrives
# ---------------------------------------------------------------------------
def _signed_area(loop: list) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1])) / 2.0


def _inside(point, loop) -> bool:
    x, z = point
    hit = False
    for (x1, z1), (x2, z2) in zip(loop, loop[1:] + loop[:1]):
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
            hit = not hit
    return hit


def _profiles(rects: list, holes: list) -> list:
    """[(outer loop, [hole loops])] of the union of ``rects`` minus ``holes``."""
    xs, zs, cells = DR._grid(rects, holes)
    loops = DR._loops(xs, zs, cells)
    if not loops:
        return []
    main = max(loops, key=lambda lp: abs(_signed_area(lp)))
    sign = 1 if _signed_area(main) > 0 else -1
    outers = [lp for lp in loops if _signed_area(lp) * sign > 0]
    inners = [lp for lp in loops if _signed_area(lp) * sign < 0]
    out = []
    for outer in outers:
        mine = [h for h in inners if _inside(_probe(h), outer)]
        out.append((outer, mine))
    return out


def _probe(loop):
    """The midpoint of a hole's first edge: it lies inside the outer loop that holds the hole."""
    (x1, z1), (x2, z2) = loop[0], loop[1]
    return ((x1 + x2) / 2, (z1 + z2) / 2)


# ---------------------------------------------------------------------------
# Stairs: tread boxes from the figures the sheets draw
# ---------------------------------------------------------------------------
def _frame_world(frame: dict):
    x0, z0, x1, z1 = frame["clear"]
    along_x, end = frame["along_x"], frame["end"]

    def world(u, v):
        if along_x:
            return (x0 + u, z0 + v) if end == "W" else (x1 - u, z1 - v)
        return (x0 + v, z0 + u) if end == "N" else (x1 - v, z1 - u)
    return world


def stair_void(frame: dict) -> tuple:
    """The slab opening over a stair room's flights and half landing (not its floor
    landing), (x0, z0, x1, z1); the approved 3D opens its level plate the same way."""
    world = _frame_world(frame)
    (ax, az), (bx, bz) = world(min(frame["a0"], frame["b0"]), 0.0), world(frame["length"], frame["span"])
    return (_q(min(ax, bx)), _q(min(az, bz)), _q(max(ax, bx)), _q(max(az, bz)))


def _uv_box(world, u0, u1, v0, v1, y0, y1) -> dict:
    (ax, az), (bx, bz) = world(u0, v0), world(u1, v1)
    return {"cx": _q((ax + bx) / 2), "cz": _q((az + bz) / 2), "sx": _q(abs(bx - ax)), "sz": _q(abs(bz - az)),
            "y0": _q(y0), "h": _q(y1 - y0), "rot": 0.0}


def room_stair_boxes(stair: dict, base: float) -> list:
    """A stair room's U stair as boxes (the sheets' figures), metres above its
    level: flight A, the half landing, flight B. The approved 3D builds the same."""
    f = stair["frame"]
    world = _frame_world(f)
    fw, r, tread = stair["flight_width_m"], stair["rise_m"] / stair["risers_total"], stair["tread_m"]
    n1 = f["t1"] + 1
    boxes = []
    for k in range(1, f["t1"] + 1):           # flight A, up from this floor
        boxes.append(_uv_box(world, f["a0"] + (k - 1) * tread, f["a0"] + k * tread, 0.0, fw,
                             base + (k - 1) * r, base + k * r))
    top = base + n1 * r                         # the half landing
    boxes.append(_uv_box(world, f["landing"], f["length"], 0.0, f["span"], top - LANDING_M, top))
    for j in range(1, f["t2"] + 1):           # flight B, back to the floor above
        boxes.append(_uv_box(world, f["landing"] - j * tread, f["landing"] - (j - 1) * tread,
                             f["span"] - fw, f["span"], top + (j - 1) * r, top + j * r))
    return boxes


def _object_stair_boxes(stair: dict, base: float) -> list:
    """acs_compiler's straight-run stair: n steps of rise h/n over run d/n."""
    b = stair["box"]
    n, d, w = b["n"], b["d"], b["w"]
    rise, run = b["h"] / n, d / n
    rot = math.radians(b["rot"])
    co, sn = math.cos(rot), math.sin(rot)
    cx, cz = b["center"]
    boxes = []
    for i in range(n):
        local = -d / 2 + run * (i + 0.5)
        boxes.append({"cx": _q(cx - local * sn), "cz": _q(cz + local * co), "sx": _q(w), "sz": _q(run),
                      "y0": _q(base + b["y"] + rise * i), "h": _q(rise), "rot": _q(b["rot"])})
    return boxes


def _contract_stair_boxes(model: dict, level: dict, stair: dict, base: float) -> list:
    """The U-stair contract's own components (acs_stairs), as the approved 3D builds them."""
    import acs_stairs
    floor = model["floors"][level["template"]]
    room = next((r for r in floor["rooms"] if r.get("id") == stair["room_id"]), None)
    obj = next((o for o in (room or {}).get("objects") or []
                if isinstance(o, dict) and o.get("id") == stair["object_id"]), None)
    if obj is None:
        return []
    geometry = acs_stairs.resolve_stair_geometry(obj)
    turns = int(obj["rot"] / 90) % 4
    ox, oz = room["rect"][0] + obj["x"], room["rect"][1] + obj["z"]
    boxes = []
    for part in geometry["components"]:
        a, y, b = part["center"]
        sa, sy, sb = part["size"]
        ta, tb = ((a, b), (-b, a), (-a, -b), (b, -a))[turns]
        sx, sz = (sa, sb) if turns % 2 == 0 else (sb, sa)
        boxes.append({"cx": _q(ox + ta), "cz": _q(oz + tb), "sx": _q(sx), "sz": _q(sz),
                      "y0": _q(base + y - sy / 2), "h": _q(sy), "rot": 0.0})
    return boxes


# ---------------------------------------------------------------------------
# One approved revision
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Roof levels: the approved 3D's plate and parapets, in the storey they cover
# ---------------------------------------------------------------------------
def _roof_storey(model: dict, level: dict, rooms: list, fh: float):
    """Index of the storey a roof level covers: the highest one below it with a room
    under one of its decks. A low roof beside a taller block stands above the floor of
    storeys it does not cover; the hall under it is on the storey this returns."""
    at = level_elevation(level, fh)
    storeys = sorted(((level_elevation(l, fh), l["index"], l["template"]) for l in model["levels"]
                      if l.get("kind") != "roof"), key=lambda row: row[:2])
    below = [row for row in storeys if row[0] < at - TOL]
    for _, index, template in reversed(below):
        for room in (model["floors"].get(template) or {}).get("rooms") or []:
            x, z, w, d = room["rect"]
            if any(min(x + w, r["rect"][0] + r["rect"][2]) - max(x, r["rect"][0]) > TOL
                   and min(z + d, r["rect"][1] + r["rect"][3]) - max(z, r["rect"][1]) > TOL for r in rooms):
                return index
    return (below[-1] if below else storeys[0])[1]


def opening_stairs(rooms: list, stairs: list, industrial: bool) -> list:
    """The stair rooms' stairs that open a level's plate, in the approved 3D too
    (acs_compiler.level_plan_parity): those that arrive at a level which draws more than its
    rooms' own walls. A stair that only reaches the plain deck of the automatic roof opens
    nothing there."""
    beyond = any(stair_room(r) or SPLIT_LEVEL_KEY in r
                 or (not isinstance(r.get("walls"), list) and not wall_edges(r, industrial) and not open_air(r))
                 for r in rooms)
    return [s for s in stairs if beyond and s.get("basis") == "STAIR_ROOM" and s["role"] in ("down", "both")]


def collect(model: dict, projections: dict, building_id: str = "bld_0") -> dict:
    """Every element of every level. ``projections`` maps an occupied level's index to
    its provenance-bound projection (acs_plan_projection.project); a roof level needs
    none, it holds no space."""
    t = float(model["wall_t"]) if _num(model.get("wall_t")) and model["wall_t"] > 0 else 0.15
    fh = model.get("floor_height") if _num(model.get("floor_height")) else 3.2
    slab_t, outset = SG.slab_thickness(model)[0], SG.plate_outset(model)
    default_h = model.get("wall_h") if _num(model.get("wall_h")) else 3.0
    out = {"schema": SCHEMA, "levels": [], "space_quantities": {}, "space_floors": {}, "space_roles": {}, "losses": [],
           "wall_thickness_m": _q(t)}
    losses = out["losses"]
    # The openings the approved 3D cuts in a level's plate, from where it reads them: the
    # stairs and lifts the plan states, the lift shafts and the courts (acs_arch). Until 25 Dec
    # 2026 only a roof read them, and an occupied floor covered its light wells.
    import acs_arch
    voids, built = {}, True
    try:
        for void in acs_arch.compile_architecture(model, building_id, None, 0)["voids"]:
            voids.setdefault(void["level_index"], []).append(tuple(void["rect"]))
    except ValueError:
        built = False                        # no approved 3D can be built, so it draws no roof
        for level in model["levels"]:
            voids[level["index"]] = [rect for _, rect in SG.lift_shafts(model).get(id(level), [])]
        if any(level.get("kind") == "roof" for level in model["levels"]):
            losses.append(_loss("UNSUPPORTED_ENTITY", "WARNING", None,
                                "the roof plate and parapets are not exported: the approved 3D's roof openings "
                                "cannot be derived from this plan"))
    split_levels = []
    # The storey directly below each level (by elevation): its bays that this level
    # covers behind the mouth take this level's slab over them, as in the 3D.
    below_of = {}
    if any(RS.has_shape(r) for f in (model.get("floors") or {}).values() if isinstance(f, dict)
           for r in (f.get("rooms") or []) if isinstance(r, dict)):
        low = None
        for _, k in sorted((level_elevation(l, fh), k) for k, l in enumerate(model["levels"])):
            level = model["levels"][k]
            if low is not None:
                below_of[level["index"]] = [
                    r for r in (model["floors"].get(low["template"]) or {}).get("rooms") or [] if isinstance(r, dict)]
            if level.get("kind") != "roof":   # a lower roof is no storey
                low = level
    for level in model["levels"]:
        roof = level.get("kind") == "roof"
        index = level["index"]
        lid = "%s.flr_%s" % (building_id, index)
        rooms = [r for r in model["floors"][level["template"]]["rooms"] if isinstance(r, dict)]
        if roof and (not rooms or not built):
            continue
        p = {"primitives": [], "source_map": []} if roof else projections[index]
        draft = DR.level_drafting(model, index, p["primitives"], p["source_map"])
        el = draft["elements"]
        offsets = el["floor_offsets"]
        if offsets:
            split_levels.append(index)
        by_id = {r.get("id"): r for r in rooms}
        walls = _walls(el["wall_pieces"], rooms, t)
        shape_walls, shape_openings, joints = _shape_walls(model, rooms, t, offsets, SG.wall_heights(model, level))
        if joints:
            _meet_joints(walls, joints)
        # An open hall's wall above the lower rooms beside it is a wall of its own.
        walls += shape_walls + _walls(el["upper_walls"], rooms, t)
        for k, wall in enumerate(walls):
            wall["id"] = "%s.wall_%d" % (lid, k + 1)
            if (roof and wall["category"] != "glazed" and wall["rooms"]
                    and all(open_air(by_id.get(r) or {}) for r in wall["rooms"])):
                wall.update(id="%s.parapet_%d" % (lid, k + 1), parapet=True, basis="APPROVED_3D_ROOF_PARAPET")
        openings, unhosted = [], []
        numbers = {}
        for group, drawn in (("door", draft["doors"]), ("window", draft["windows"]), ("dock", draft["docks"])):
            extras = el["openings"][group + "s"]
            for o, extra in zip(drawn, extras):
                # An opening without a leaf (owner journey J3-3) is a void in its wall, no IfcDoor.
                kind = "passage" if extra.get("passage") else group
                numbers[kind] = numbers.get(kind, 0) + 1
                oid = "%s.%s_%d" % (lid, kind, numbers[kind])
                if extra["height"] is None or (kind == "window" and extra["sill"] is None):
                    losses.append(_loss("PROPERTY_LOSS", "WARNING", oid,
                                        "%s %s has no stated height or sill; it is not exported" % (kind, extra["id"])))
                    continue
                base = offsets.get(extra["room"], 0.0) + (extra["sill"] or 0.0)
                host = _host(walls, o["axis"], o["fixed"], (o["a"] + o["b"]) / 2, base, base + extra["height"])
                if host is None:
                    unhosted.append(oid)
                openings.append({"id": oid, "kind": kind, "axis": o["axis"], "fixed": o["fixed"], "a": o["a"],
                                 "b": o["b"], "width": o["width"], "height": _q(extra["height"]), "base": _q(base),
                                 "host": None if host is None else walls[host]["id"],
                                 "thickness": t if host is not None else 0.0, "tag": extra["id"],
                                 "glass": bool(extra.get("glass")), "rooms": o.get("rooms") or [extra["room"]],
                                 "source_room": extra["room"]})
                if o.get("swing_basis"):
                    openings[-1].update(swing_basis=o["swing_basis"], swing_room=o.get("swing_room"))
                if extra.get("same_door"):
                    openings[-1]["same_door"] = True
                if group != "window":
                    openings[-1].update(style=o["kind"] if group == "door" else "roller", leaves=o.get("leaves") or [])
        split = set()
        for o in shape_openings:
            kind = o["kind"]
            numbers[kind] = numbers.get(kind, 0) + 1
            oid = "%s.%s_%d" % (lid, kind, numbers[kind])
            if o["height"] is None or o["base"] is None:
                losses.append(_loss("PROPERTY_LOSS", "WARNING", oid,
                                    "%s %s on feature %s has no stated height or sill; it is not exported"
                                    % (kind, o["tag"], o["feature"])))
                continue
            if o["tag"] not in split and o["pieces"] > 1 and sum(1 for p in shape_openings if p["tag"] == o["tag"]) > 1:
                split.add(o["tag"])
                losses.append(_loss("GEOMETRY_LOSS", "INFO", oid,
                                    "%s %s on the curved bay %s is exported as one flat %s per chord of the arc"
                                    % (kind, o["tag"], o["feature"], kind)))
            openings.append({"id": oid, "kind": kind, "axis": None, "p0": o["p0"], "angle_deg": o["angle_deg"],
                             "panel_p0": o["panel_p0"], "panel_width": o["panel_width"],
                             "width": o["width"], "height": o["height"], "base": o["base"],
                             "host": o["wall"]["id"], "thickness": t, "tag": o["tag"], "glass": o["glass"],
                             "rooms": o["rooms"], "source_room": o["rooms"][0],
                             "style": o.get("style"), "leaves": o.get("leaves")})
        if unhosted:
            # Doors on the edge of an open-plan zone: the model states no wall there.
            losses.append(_loss("GEOMETRY_LOSS", "WARNING", lid,
                                "%d door(s)/window(s) on level %s stand where the model states no wall; they are "
                                "exported without a host wall or opening: %s" % (
                                    len(unhosted), index, ", ".join(unhosted[:12]) + (" …" if len(unhosted) > 12 else ""))))
        # Slabs: one per floor level of the level's rooms (split levels apart). Where the plate
        # lies and is open is acs_storey_geometry's, as in the 3D and the designer's drawings.
        opened = opening_stairs(rooms, draft["stairs"], DR.SITE.is_industrial(model))
        stair_rects = [stair_void(s["frame"]) for s in opened]
        plate, holes = SG.plate(model, level, voids.get(index, [])
                                + [(x0, z0, x1 - x0, z1 - z0) for x0, z0, x1, z1 in stair_rects])
        holes = [(x, z, x + w, z + d) for x, z, w, d in holes]
        if roof:
            closed = sorted({str(s["room_id"]) for s in draft["stairs"] if s.get("arrival") == "roof"
                             and not any(s is o for o in opened)})
            if closed:
                losses.append(_loss("GEOMETRY_LOSS", "WARNING", lid,
                                    "stair(s) %s reach this roof; the approved 3D's plate has no opening over them, "
                                    "so the exported roof slab has none either" % ", ".join(closed)))
        groups = {}
        for room, rect in plate:
            offset = offsets.get(room.get("id"), 0.0)
            groups.setdefault(offset, []).append((room, tuple(room["rect"]) if offset else rect))
        slabs = []
        for offset in sorted(groups):
            on_it = [room for room, _ in groups[offset]]
            rects = [(x, z, x + w, z + d) for _, (x, z, w, d) in groups[offset]]
            shape_holes, shape_polygons = _shape_plates(on_it, 0.0 if offset else outset)
            if offset == 0 and below_of.get(index):
                shape_polygons += _bay_caps(below_of[index], [room for room, _ in plate], outset)
            profiles = _profiles(rects, holes + shape_holes) + [(poly, []) for poly in shape_polygons]
            if profiles:
                slabs.append({"id": "%s.%s%s" % (lid, "roof" if roof else "slab", "" if offset == 0 else "_%+.2f" % offset),
                              "top": _q(offset), "thickness": _q(slab_t), "profiles": profiles,
                              "rooms": sorted(str(r.get("id")) for r in on_it)})
        # Stairs: each connection once, on the floor it rises from.
        stairs = []
        for k, s in enumerate(draft["stairs"]):
            base = offsets.get(s["room_id"], 0.0)
            sid = "%s.stair_%d" % (lid, k + 1)
            if s.get("basis") == "STAIR_ROOM":
                if s["role"] not in ("up", "both"):
                    if s["role"] == "none":
                        losses.append(_loss("UNSUPPORTED_ENTITY", "WARNING", sid,
                                            "stair room %s connects to no other floor; no IfcStair" % s["room_id"]))
                    continue
                boxes = room_stair_boxes(s, base)
                kind = "HALF_TURN_STAIR"
                basis = "STATED_BY_THE_MODEL" if not (s["drafting_defaults"] or s["fitted"]) else "DRAFTING_STANDARDS"
                if basis != "STATED_BY_THE_MODEL":
                    losses.append(_loss("PROPERTY_LOSS", "WARNING", sid,
                                        "stair room %s: %s not stated in the model; flights use drafting standards"
                                        % (s["room_id"], ", ".join(s["drafting_defaults"] + s["fitted"]))))
                risers, treads = s["risers_total"], s["frame"]["t1"] + s["frame"]["t2"]
            elif s.get("basis") == "STAIR_OBJECT":
                boxes = _object_stair_boxes(s, base)
                kind, basis = "STRAIGHT_RUN_STAIR", "APPROVED_3D_STRAIGHT_RUN"
                risers, treads = s["box"]["n"], s["box"]["n"]
            else:
                if s["role"] != "up" or not s.get("own"):
                    continue
                boxes = _contract_stair_boxes(model, level, s, base)
                kind, basis = "HALF_TURN_STAIR", "U_STAIR_CONTRACT"
                risers, treads = 2 * s["risers_per_flight"], 2 * (s["risers_per_flight"] - 1)
            if boxes:
                stairs.append({"id": sid, "room": s["room_id"], "object": s.get("object_id"), "type": kind,
                               "basis": basis, "boxes": boxes, "risers": risers, "treads": treads,
                               "riser_m": _q(s["riser_m"]), "tread_m": _q(s["tread_m"])})
        # Area quantities, from the sheets' own figures.
        for tag in draft["tags"]:
            room_id = next((pr["source"]["room_id"] for pr in p["primitives"] if pr["source_id"] == tag["source_id"]), None)
            room = by_id.get(room_id) or {}
            height = room.get("wall_h", room.get("height", default_h))
            sid = "%s.flr_%s.%s.%s" % (building_id, index, level["template"], room_id)
            out["space_roles"][sid] = str(room.get("role") or "")
            out["space_quantities"][sid] = {
                "NetFloorArea": tag["net_area_m2"], "GrossFloorArea": tag["axis_area_m2"],
                "Height": _q(height) if _num(height) else None,
                "GrossPerimeter": _q(2 * (tag["rect"][2] + tag["rect"][3])),
                # Owner 2026-12-01: the room's size is its clear size between wall faces.
                "ClearWidth": tag["clear_w_m"], "ClearDepth": tag["clear_d_m"]}
            if RS.has_shape(room) and RS.footprint(room):
                # A room with bays or chamfers: gross area and perimeter of its outline.
                loop = RS.footprint(room)
                out["space_quantities"][sid]["GrossFloorArea"] = _q(abs(RS._signed_area(loop)))
                out["space_quantities"][sid]["GrossPerimeter"] = _q(sum(
                    math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(loop, loop[1:] + loop[:1])))
            if room_id in offsets:
                out["space_floors"][(index, str(room_id))] = offsets[room_id]
        for row in draft["skipped"]:
            if roof and row.get("room_id") not in by_id:
                continue                     # a stair of the storey below, listed there
            if row.get("reason", "").startswith("ROOM_FLOOR_LEVEL"):
                losses.append(_loss("PROPERTY_LOSS", "WARNING", "%s.%s" % (lid, row["room_id"]),
                                    "room %s states a floor_level that cannot be used (%s); it stands at its level"
                                    % (row["room_id"], row["reason"])))
            elif row.get("reason", "").startswith("STAIR"):
                losses.append(_loss("UNSUPPORTED_ENTITY", "WARNING", "%s.%s" % (lid, row["room_id"]),
                                    "stair in %s is not drawn or exported (%s)" % (row["room_id"], row["reason"])))
            elif row.get("reason", "").startswith("DOCK"):
                losses.append(_loss("UNSUPPORTED_ENTITY", "WARNING", "%s.%s" % (lid, row["room_id"]),
                                    "dock %s in %s states no wall, place or width and is not drawn or exported"
                                    % (row["object_id"], row["room_id"])))
        out["levels"].append({"index": index, "id": lid, "walls": walls, "openings": openings, "slabs": slabs,
                              "stairs": stairs, "columns": _columns(rooms, lid, offsets, SG.clear_height(model), model.get("meta") or {}, losses)})
        if roof:
            out["levels"][-1].update(kind="roof", storey=_roof_storey(model, level, rooms, fh),
                                     source="system_default" if level.get("auto") is True else "declared")
    out["site_access"] = site_access(model)
    plot = out["site_geometry"] = site_geometry(model.get("site"), DR.SITE.is_industrial(model))
    _summary_losses(model, out, split_levels)
    out["counts"] = {
        "walls": sum(len(lv["walls"]) for lv in out["levels"]) + len(plot["walls"]),
        "doors": sum(1 for lv in out["levels"] for o in lv["openings"] if o["kind"] in ("door", "dock")),
        "windows": sum(1 for lv in out["levels"] for o in lv["openings"] if o["kind"] == "window"),
        "passages": sum(1 for lv in out["levels"] for o in lv["openings"]
                        if o["kind"] == "passage" and not o.get("same_door")),
        "openings": sum(1 for lv in out["levels"] for o in lv["openings"] if o["host"]),
        "slabs": sum(len(lv["slabs"]) for lv in out["levels"]),
        "stairs": sum(len(lv["stairs"]) for lv in out["levels"])
        + sum(1 for a in out["site_access"] if a["kind"] == "steps"),
        "columns": sum(len(lv["columns"]) for lv in out["levels"]),
        "space_quantity_sets": len(out["space_quantities"]),
    }
    roofs = [lv for lv in out["levels"] if lv.get("kind") == "roof"]
    if roofs:                # only a plan with a roof level reports them
        out["counts"]["roof_slabs"] = sum(len(lv["slabs"]) for lv in roofs)
        out["counts"]["parapets"] = sum(1 for lv in roofs for w in lv["walls"] if w.get("parapet"))
    if out["site_access"]:   # only a plan whose site states them reports them
        out["counts"]["ramps"] = sum(1 for a in out["site_access"] if a["kind"] == "ramp")
    if plot["walls"] or plot["paint"]:
        out["counts"].update(boundary_wall_segments=len(plot["walls"]), gate_gaps=len(plot["gaps"]),
                             parking_stall_markings=len(plot["paint"]))
    if out["counts"]["columns"]:
        losses.append(_loss("PROPERTY_LOSS", "INFO", None,
                            "%d column(s) are exported as IfcColumn at the model's concept positions and section; "
                            "no structural sizing, grid or foundation is implied" % out["counts"]["columns"]))
    return out


def _is_column(o):
    from acs_object_library import obj_kind
    return isinstance(o, dict) and obj_kind(o) == "column"


def _columns(rooms, lid, offsets, default_h, meta, losses=None):
    """Concept column geometry shared with the drawing kit (including repeated objects)."""
    from acs_designer_draw import room_columns
    out = []
    for room in rooms:
        if not (isinstance(room.get("rect"), list) and len(room["rect"]) == 4
                and all(_num(v) for v in room["rect"])):
            continue
        height = room.get("wall_h") if _num(room.get("wall_h")) and room["wall_h"] > 0 else default_h
        measured = set()
        for item, (x, z, w, d), base, h in room_columns(meta, room, height):
            measured.add(id(item))
            out.append({"id": "%s.column_%d" % (lid, len(out) + 1), "room": str(room.get("id")),
                        "object": item.get("id"), "cx": _q(x + w / 2), "cz": _q(z + d / 2),
                        "w": _q(w), "d": _q(d), "h": _q(h),
                        "base": _q(offsets.get(room.get("id"), 0.0) + base)})
        if losses is not None:
            for key in ("objects", "furniture"):
                for item in room.get(key) if isinstance(room.get(key), list) else []:
                    if _is_column(item) and id(item) not in measured:
                        losses.append(_loss("GEOMETRY_LOSS", "WARNING", "%s.%s" % (lid, room.get("id")),
                                            "Column %s has no measurable footprint in the drawing kit and was not exported."
                                            % item.get("id", "")))
    return out


def site_access(model: dict) -> list:
    """The ramps and steps of the site, as the approved 3D builds them
    (acs_compiler.build_site_access): from the natural ground (site_ground_top) to
    their stated high end, climbing the stated way. A ramp or steps without a
    stated direction has no way up to export; it stays drawn on the sheets."""
    import acs_site_features as SITE
    site = model.get("site")
    ground = SITE.ground_top(site if isinstance(site, dict) else {})
    out = []
    for f in SITE.site_plan(site):
        if f["kind"] not in SITE.ACCESS_KINDS or f.get("direction") is None:
            continue
        high = max(f["to_m"] if f.get("to_m") is not None else 0.0, ground)
        low = max(f["from_m"] if f.get("from_m") is not None else ground, ground)
        if high - low < 1e-6:
            continue
        row = {"id": "bld_0.site.%s" % f["id"], "kind": f["kind"], "name": f["name"] or DR.SITE_WORDS[f["kind"]],
               "source_id": f["source_id"], "rect": [_q(v) for v in f["rect"]], "direction": f["direction"],
               "ground": _q(ground), "low": _q(low), "high": _q(high)}
        if f["kind"] == "steps":
            n = f.get("risers") or max(1, int(round((high - low) / SITE.STEP_RISER_DEFAULT_M)))
            length = f["rect"][3] if f["direction"] in ("N", "S") else f["rect"][2]
            row.update({"risers": n, "riser_m": _q((high - low) / n), "tread_m": _q(length / n)})
        else:
            row["slope"] = f.get("slope")
        out.append(row)
    return out


def _path_footprints(site):
    """A complete schedule of explicit path rectangles or none. Never cut
    an id, infer a path from its name, or silently drop part of a walk.
    40 rows of six plus two notes stay within the 256-property limit.
    """
    if not isinstance(site, dict) or any(site.get(k) for k in ("paths", "polygon", "slope")):
        return []
    features = site.get("features")
    if not isinstance(features, list) or not 0 < len(features) <= 200:
        return []
    size = (site.get("w"), site.get("d"))
    if not all(type(v) in (int, float) and 0 < v <= 1e6 for v in size):
        return []
    rows, ids = [], set()
    for item in features:
        if not isinstance(item, dict):
            return []
        key, name = item.get("id"), item.get("name")
        if isinstance(key, str):
            if key in ids:
                return []
            ids.add(key)
        if item.get("kind") not in ("path", "walkway", "footpath", "walk", "paved_path"):
            continue
        rect = item.get("rect")
        if (len(rows) >= 40 or item.get("shape") not in (None, "rect", "rectangle")
                or any(item.get(k) for k in ("points", "polygon", "rotation", "angle", "slope", "elev", "elevation"))
                or not all(isinstance(v, str) and 0 < len(v) <= 128 and v.strip() == v and v.isprintable()
                           for v in (key, name))
                or not isinstance(rect, list) or len(rect) != 4
                or not all(type(v) in (int, float) and 0 <= v <= 1e6 for v in rect)
                or min(rect[2:]) <= 1e-5 or any(rect[i] + rect[i+2] > size[i] + 1e-9 for i in (0, 1))):
            return []
        rows.append((key, name, tuple(rect)))
    return rows


def site_geometry(site, industrial=False) -> dict:
    """One explicit, unambiguous site layout, using the approved 3D's datum.

    access_layout deliberately ignores legacy heights without a wall decision.
    Reject incomplete sets, including the valid-looking subset of an overlapping
    parking layout. Avoid degenerate solids below IFC's context precision.
    """
    import acs_site_features as SITE
    layout = SITE.access_layout(site)
    paths = _path_footprints(site)
    problems = list(layout.get("problems", []))
    empty = {"walls": [], "gaps": [], "paint": [], "problems": problems}
    if not layout:
        if isinstance(site, dict) and (site.get("boundary_wall") is True or
                                      (site.get("boundary_wall") is False and SITE.parking(site))):
            problems.append("PLOT_SIZE_MISSING")
        # A plan whose wall was never decided still carries the stalls it measures.
        layout = {"walls": [], "height_m": None, "gates": [], "stalls": SITE.drawn_stalls(site)}
        if problems or not (layout["stalls"] or paths):
            return empty
    if problems:
        return empty
    walls = layout["walls"]
    ground = SITE.ground_top(site)
    plan = SITE.site_plan(site, industrial) if layout["stalls"] else []
    paint = [SITE.stall_paint(stall, ground, plan) for stall in layout["stalls"]]
    if ((walls and layout["height_m"] <= 1e-5)
            or any(min(wall["rect"][2:]) <= 1e-5 for wall in walls)
            or any(min(w, d) <= 1e-5 for _, strips in paint for _, _, w, d in strips)):
        problems.append("BELOW_IFC_PRECISION")
        return empty
    result = {"walls": walls, "height_m": layout["height_m"], "ground": ground,
              "gaps": layout["gates"] if walls else [], "paint": paint, "problems": []}
    if paths:
        result["paths"] = paths
    return result


def _summary_losses(model: dict, out: dict, split_levels: list) -> None:
    """What the IFC does not carry, stated once each (never an empty list)."""
    losses = out["losses"]
    roofs = [lv for lv in out["levels"] if lv.get("kind") == "roof"]
    slab_t, basis = SG.slab_thickness(model)
    if basis != "STATED":
        losses.append(_loss("PROPERTY_LOSS", "INFO", None,
                            "slab thickness is not stated in the canonical model; slabs are drawn %.2f m thick (%s), "
                            "top at each floor%s" % (slab_t, "what the storey height leaves over the walls"
                                                     if basis == "STOREY_LESS_WALL" else "a drafting default",
                                                     " and roof level" if roofs else "")))
    losses.append(_loss("PROPERTY_LOSS", "INFO", None,
                        "materials, wall layers and fire ratings are not stated in the model and are not exported; "
                        "each door's operation (swing side and hand) is the one the approved sheets draw"))
    columns = any(_is_column(o) for level in model.get("levels") or []
                  for room in (model["floors"].get(level.get("template")) or {}).get("rooms") or []
                  if isinstance(room, dict) for o in room.get("objects") or [])
    losses.append(_loss("UNSUPPORTED_ENTITY", "INFO", None,
                        "roof construction%s, structural grid, %sfoundations and MEP are not modelled "
                        "and are not exported" % (" (layers, slope, drainage, waterproofing and structure; each roof "
                                                  "is the approved 3D's flat plate and parapet only)" if roofs else "",
                                                  "" if columns else "columns, ")))
    if split_levels:
        losses.append(_loss("GEOMETRY_LOSS", "WARNING", None,
                            "split levels on level(s) %s: each room's floor and walls stand at its stated "
                            "floor_level; the platform edge or ramp between floors is not modelled"
                            % ", ".join(str(i) for i in split_levels)))
    counts = {c: 0 for c in NOT_EXPORTED_COLLECTIONS}
    other_objects = 0
    for level in model.get("levels") or []:
        floor = model["floors"].get(level.get("template")) or {}
        for room in floor.get("rooms") or []:
            for c in NOT_EXPORTED_COLLECTIONS:
                counts[c] += len(room.get(c) or []) if isinstance(room.get(c), list) else 0
            other_objects += sum(1 for o in room.get("objects") or []
                                 if isinstance(o, dict) and o.get("kind") != "stairs"
                                 and not DR._plain_stair_object(o) and not _is_column(o))
    names = {"furniture": "furniture", "points": "electrical and lighting points", "racks": "racks",
             "lanes": "lanes and conveyors", "stations": "work stations"}
    for c in NOT_EXPORTED_COLLECTIONS:
        if counts[c]:
            losses.append(_loss("UNSUPPORTED_ENTITY", "WARNING", None,
                                "%d %s (per level they appear on) are not exported to IFC" % (counts[c], names[c])))
    if other_objects:
        losses.append(_loss("UNSUPPORTED_ENTITY", "WARNING", None,
                            "%d room objects other than stairs are not exported to IFC" % other_objects))
    losses.extend(site_losses(model.get("site"), out["site_geometry"], DR.SITE.is_industrial(model)))


# Review 2026-11-30 (#11): only site.features was checked, so a site written as garden /
# paths / gates (the designer's form) left the IFC without a word. The site is read
# in all four forms (acs_site_features) and each kind is one loss with its count,
# in English for the manifest and in Arabic for the owner.
SITE_LOSS_NAMES = {
    "pool": ("pool", "pools", ("مسبح واحد", "مسبحان", "مسابح", "مسبحًا")),
    "green": ("garden or planted area", "gardens or planted areas",
              ("مساحة خضراء واحدة", "مساحتان خضراوان", "مساحات خضراء", "مساحة خضراء")),
    "deck": ("deck", "decks", ("سطح خارجي واحد", "سطحان خارجيان", "أسطح خارجية", "سطحًا خارجيًا")),
    "paving": ("paved path or area", "paved paths or areas",
               ("ممر أو رصف واحد", "ممران أو رصفان", "ممرات أو أرصفة", "ممرًا أو رصفًا")),
    "gate": ("gate", "gates", ("بوابة واحدة", "بوابتان", "بوابات", "بوابة")),
    "area": ("named area", "named areas", ("منطقة واحدة مسمّاة", "منطقتان مسمّاتان", "مناطق مسمّاة", "منطقة مسمّاة")),
}


def _counted_ar(n, forms):
    one, two, few, many = forms
    if n == 1:
        return one
    if n == 2:
        return two
    return "%d %s" % (n, few if 3 <= n <= 10 else many)


def site_losses(site, plot=None, industrial=False) -> list:
    """Disclose excluded site items, partial representations and assumptions."""
    from acs_site_features import site_features, BOUNDARY_T_M
    if plot is None:
        plot = site_geometry(site, industrial)
    counts = {}
    for item in site_features(site, industrial):
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    out = []
    if plot["problems"]:
        loss = _loss("GEOMETRY_LOSS", "WARNING", None,
                     "Site wall, gate gaps and parking markings omitted. Check the site measurements.")
        loss.update(kind="site_access", count=len(plot["problems"]), problem_codes=plot["problems"],
                    message_ar="لم يُصدّر السور أو فتحات البوابات أو خطوط المواقف. راجع قياسات الموقع.")
        out.append(loss)
    if plot["walls"]:
        loss = _loss("PROPERTY_LOSS", "INFO", None,
                     "Site wall thickness (%.2f m inside the plot) is an assumed drawing dimension." % BOUNDARY_T_M)
        loss["message_ar"] = "سُمك السور مفترض في الرسم بمقدار %.2f م داخل حدود الأرض." % BOUNDARY_T_M
        out.append(loss)
    if plot["paint"]:
        loss = _loss("PROPERTY_LOSS", "INFO", None,
                     "Only measured stall markings are exported. Paint thickness is illustrative. "
                     "Parking surfaces, vehicles and canopies are omitted.")
        loss["message_ar"] = "يُظهر الملف خطوط المواقف المحددة بالقياس بسُمك توضيحي، دون الرصف والسيارات والمظلات."
        out.append(loss)
    for kind, (single, plural, forms) in SITE_LOSS_NAMES.items():
        n = counts.get(kind)
        if not n:
            continue
        loss = _loss("UNSUPPORTED_ENTITY", "WARNING", None,
                     "%d site %s %s not exported to IFC (the plan sheets show the site)"
                     % (n, single if n == 1 else plural, "is" if n == 1 else "are"))
        loss["kind"] = "site_" + kind
        loss["count"] = n
        loss["message_ar"] = "لا يحمل ملف IFC من عناصر الموقع: %s. الموقع مرسوم في المخططات." % _counted_ar(n, forms)
        if kind == "gate" and plot["gaps"]:
            loss["message"] = "The site wall shows %d measured gate %s. Gate leaves and hardware are omitted." % (
                n, "opening" if n == 1 else "openings")
            loss["message_ar"] = "يُظهر السور فتحات البوابات بعروضها المحددة دون الضلف والمفصلات."
        if kind == "paving" and plot.get("paths"):
            loss["message"] = ("Paving solids are omitted. ACS_PathFootprints lists %d path rectangles on IfcSite. "
                               "No route connectivity or clear width is implied." % len(plot["paths"]))
            loss["message_ar"] = ("لم تُصدّر مجسّمات الرصف. يحمل الموقع بيانات %d مستطيلًا للممرات، "
                                  "ولا يُستنتج منها اتصال المسار أو عرضه الصافي." % len(plot["paths"]))
        out.append(loss)
    return out


# ---------------------------------------------------------------------------
# STEP writing (acs_bim.serialise_ifc extension)
# ---------------------------------------------------------------------------
def long_name(space: dict, role: str = "", storey: str = "") -> str:
    """«اسم الفراغ – الدور»: a space's readable name, never its plan id (a space
    named only by its id reads as its use), with the name of its ``storey``."""
    from acs_residential_access import ROLE_AR
    name = str(space.get("name") or "").strip()
    if not name or name == space.get("number") or re.fullmatch(r"[A-Za-z0-9_.:-]+", name):
        name = ROLE_AR.get(role) or NAMES.role_label(role) or "فراغ"
    return (name + " – " + storey)[:120]


class Writer:
    """Prepares the exchange's split-level spaces and writes the elements."""

    def __init__(self, elements: dict):
        self.elements = elements
        self.written = {}

    def prepare(self, exchange: dict) -> None:
        floors = self.elements["space_floors"]
        # A roof level is no storey: it stands this high above the floor of the one it covers.
        self.elevations = {lv["index"]: lv["elevation"]
                           for lv in (exchange.get("levels") or []) + (exchange.get("roof_levels") or [])}
        self.room_ids = {}
        self.space_ids = {}
        for space in exchange.get("spaces") or []:
            # A repeated template has one room id but distinct IfcSpaces per level.
            self.space_ids[space["level_index"], space["number"]] = space["canonical_id"]
            offset = floors.get((space["level_index"], space["number"]))
            if offset:
                space["base_offset"] = offset
                space["floor_elevation"] = space["elevation"] + offset
        # Owner journey 2026-11-30: IfcSpace.LongName held the plan's ids
        # («level_0_closet_1») beside the Arabic Name. LongName is the space's
        # readable name with its floor; its plan id stays in ACS_SpaceSource.
        # A storey is named here as the sheets and the report name it, never «Level 1».
        levels = exchange.get("levels") or []
        storeys = {lv["index"]: NAMES.storey_name(lv, levels) for lv in levels}
        for lv in levels:
            lv["name"] = storeys[lv["index"]]
        for space in (exchange.get("spaces") or []) + (exchange.get("roof_references") or []):
            self.room_ids[space["canonical_id"]] = space["number"]
            role = self.elements.get("space_roles", {}).get(space["canonical_id"]) or (
                "roof_deck" if space.get("level_kind") == "roof" else "")
            space["number"] = long_name(space, role, "السطح" if space.get("level_kind") == "roof"
                                        else storeys[space["level_index"]])

    def write(self, f, refs: dict) -> None:
        import acs_bim as B
        guid, owner, ctx = refs["guid"], refs["owner"], refs["context"]
        counts = {"IFCWALL": 0, "IFCDOOR": 0, "IFCWINDOW": 0, "IFCOPENINGELEMENT": 0, "IFCSLAB": 0, "IFCSTAIR": 0,
                  "IFCCOLUMN": 0, "IFCELEMENTQUANTITY": 0}
        if self.elements.get("site_access"):
            counts["IFCRAMP"] = 0
        s = B.step_string

        def body(*solids):
            shp = f.add("IFCSHAPEREPRESENTATION", "%s,'Body','SweptSolid',(%s)" % (ctx, ",".join(solids)))
            return f.add("IFCPRODUCTDEFINITIONSHAPE", "$,$,(%s)" % shp)

        def box(x_dim, y_dim, depth, at_x=0.0, at_y=0.0, base=0.0, rot=0.0, centred=False):
            position = f.axis2(0.0, 0.0) if centred else f.axis2(x_dim / 2.0, 0.0)
            prof = f.add("IFCRECTANGLEPROFILEDEF", ".AREA.,$,%s,%s,%s" % (position, f.real(x_dim), f.real(y_dim)))
            return f.add("IFCEXTRUDEDAREASOLID", "%s,%s,%s,%s" % (
                prof, f.axis(at_x, at_y, base, rot), f.direction(0.0, 0.0, 1.0), f.real(depth)))

        def pset(cid, name, owner_refs, props):
            values = [f.add("IFCPROPERTYSINGLEVALUE", "%s,$,%s,$" % (s(k), v)) for k, v in props]
            ps = f.add("IFCPROPERTYSET", "'%s',%s,%s,$,(%s)" % (guid(cid + ":" + name), owner, s(name), ",".join(values)))
            f.add("IFCRELDEFINESBYPROPERTIES", "'%s',%s,$,$,(%s),%s" % (
                guid(cid + ":" + name + ":link"), owner, ",".join(owner_refs), ps))

        def label(text):
            return "IFCLABEL(%s)" % s(text)

        def opening_source(level, opening, ref):
            # SourceRoomId owns the exported Tag. Two rooms can record one door,
            # and a leaf may swing into a room that did not list it at all.
            props = []

            def identifier(name, value):
                props.append((name, "IFCIDENTIFIER(%s)" % s(value)))

            identifier("CanonicalLevelId", level["id"])
            if opening["host"]:
                identifier("HostWallGlobalId", guid(opening["host"]))
            if len(opening["rooms"]) > 1:
                props.append(("CanonicalRooms", "IFCTEXT(%s)" % s(", ".join(opening["rooms"]))))
            if opening.get("swing_basis"):
                props.append(("SwingBasis", label(opening["swing_basis"])))
            for prefix, rid in (("Source", opening.get("source_room")), ("Swing", opening.get("swing_room"))):
                if rid is None:
                    continue
                identifier(prefix + "RoomId", rid)
                cid = self.space_ids.get((level["index"], str(rid)))
                # Roof zones are IfcSpatialZone, not IfcSpace. Never borrow the
                # room on the storey below just because it has the same id.
                if cid in refs["spaces"]:
                    identifier(prefix + "SpaceGlobalId", guid(cid))
            pset(opening["id"], "ACS_OpeningSource", [ref], props)

        def start(axis, fixed, u):
            """Storey-local IFC point and angle of a wall line's low end."""
            if axis == "x":
                return u, B._ifc_y(fixed), 0.0
            return fixed, B._ifc_y(u), B._ifc_rot(90.0)

        for level in self.elements["levels"]:
            roof = level.get("kind") == "roof"
            storey = level["storey"] if roof else level["index"]
            parent = refs["storey_placements"].get(storey)
            if roof:
                parent = f.placement(parent, 0.0, 0.0, _q(self.elevations[level["index"]] - self.elevations[storey]))
            contained = refs["contained"].setdefault(storey, [])
            wall_refs = {}
            for wall in level["walls"]:
                if wall.get("points"):
                    # A chamfer's solid corner: its plan polygon, extruded.
                    pl = f.placement(parent, 0.0, 0.0, wall["base"])
                    solid = f.add("IFCEXTRUDEDAREASOLID", "%s,%s,%s,%s" % (
                        f.add("IFCARBITRARYCLOSEDPROFILEDEF", ".AREA.,$,%s" % self._polyline(f, wall["points"])),
                        f.axis(0.0, 0.0, 0.0), f.direction(0.0, 0.0, 1.0), f.real(wall["height"])))
                else:
                    if wall.get("angle_deg") is not None:
                        # A bay's facet (or an arc's chord) or a chamfer: its own axis, turned.
                        x, y, rot = wall["p0"][0], B._ifc_y(wall["p0"][1]), B._ifc_rot(wall["angle_deg"])
                        length = wall["length"]
                    else:
                        x, y, rot = start(wall["axis"], wall["fixed"], wall["u0"])
                        length = wall["u1"] - wall["u0"]
                    pl = f.placement(parent, x, y, wall["base"], rot)
                    solid = box(length, float(self._t(wall)), wall["height"])
                kind = "PARAPET" if wall.get("parapet") else WALL_TYPE[wall["category"]]
                ref = f.add("IFCWALL", "'%s',%s,%s,%s,%s,%s,%s,$,.%s." % (
                    guid(wall["id"]), owner, s(wall["id"]), s(", ".join(wall["rooms"]) or None),
                    s("GLAZED_PARTITION") if kind == "USERDEFINED" else "$", pl, body(solid), kind))
                wall_refs[wall["id"]] = ref
                contained.append(ref)
                counts["IFCWALL"] += 1
                pset(wall["id"], "Pset_WallCommon", [ref], [("IsExternal", "IFCBOOLEAN(%s)" % (
                    ".T." if wall["external"] else ".F."))])
                source = [("Basis", label(wall["basis"])),
                          ("CanonicalRooms", "IFCTEXT(%s)" % s(", ".join(wall["rooms"])))]
                if wall.get("tag"):
                    # A bay's facet or chord, a chamfer, or a chamfer's solid corner: which one.
                    source.append(("FeaturePiece", label(wall["tag"])))
                    if wall.get("feature") is not None:
                        source.append(("FeatureId", "IFCIDENTIFIER(%s)" % s(str(wall["feature"]))))
                if roof:
                    source += self._roof_source(level, label)
                pset(wall["id"], "ACS_ElementSource", [ref], source)
            for o in level["openings"]:
                if o.get("angle_deg") is not None:
                    x, y, rot = o["p0"][0], B._ifc_y(o["p0"][1]), B._ifc_rot(o["angle_deg"])
                    width = o["width"]
                else:
                    x, y, rot = start(o["axis"], o["fixed"], o["a"])
                    width = o["b"] - o["a"]
                if o["kind"] == "passage":
                    # An open passage: the void in its wall and nothing filling it. The wall behind a
                    # door's own, a few centimetres off, is cut the same way.
                    if o["host"]:
                        void = f.add("IFCOPENINGELEMENT", "'%s',%s,%s,%s,$,%s,%s,%s,.OPENING." % (
                            guid(o["id"]), owner, s(o["id"]), s(
                                "opening of a door whose leaf stands in the wall beside it" if o.get("same_door")
                                else "open passage, no door leaf"),
                            f.placement(parent, x, y, o["base"], rot),
                            body(box(width, o["thickness"] + OPENING_EXTRA_M, o["height"])), s(o["tag"])))
                        f.add("IFCRELVOIDSELEMENT", "'%s',%s,$,$,%s,%s" % (
                            guid(o["id"] + ":voids"), owner, wall_refs[o["host"]], void))
                        counts["IFCOPENINGELEMENT"] += 1
                        pset(o["id"], "ACS_ElementSource", [void], [("Basis", label(
                            "DOOR_OPENING_IN_THE_WALL_BEHIND" if o.get("same_door") else "OPEN_PASSAGE_WITHOUT_LEAF"))])
                        opening_source(level, o, void)
                    continue
                if o["host"]:
                    void = f.add("IFCOPENINGELEMENT", "'%s',%s,%s,$,$,%s,%s,$,.OPENING." % (
                        guid(o["id"] + ":void"), owner, s(o["id"] + ":void"), f.placement(parent, x, y, o["base"], rot),
                        body(box(width, o["thickness"] + OPENING_EXTRA_M, o["height"]))))
                    f.add("IFCRELVOIDSELEMENT", "'%s',%s,$,$,%s,%s" % (
                        guid(o["id"] + ":voids"), owner, wall_refs[o["host"]], void))
                    counts["IFCOPENINGELEMENT"] += 1
                pane = WINDOW_PANE_M if o["kind"] == "window" else DOOR_LEAF_M
                if o.get("panel_p0"):
                    # On a facet: the window or door stops where its chord ends (the void runs on).
                    x, y, width = o["panel_p0"][0], B._ifc_y(o["panel_p0"][1]), o["panel_width"]
                operation = "NOTDEFINED"
                if o["kind"] != "window":
                    operation, x, y, rot = _door_operation(o, x, y, rot, width)
                shape = body(box(width, pane, o["height"]))
                pl = f.placement(parent, x, y, o["base"], rot)
                if o["kind"] == "window":
                    ref = f.add("IFCWINDOW", "'%s',%s,%s,$,$,%s,%s,%s,%s,%s,.WINDOW.,.NOTDEFINED.,$" % (
                        guid(o["id"]), owner, s(o["id"]), pl, shape, s(o["tag"]), f.real(o["height"]), f.real(width)))
                    counts["IFCWINDOW"] += 1
                else:
                    ref = f.add("IFCDOOR", "'%s',%s,%s,$,%s,%s,%s,%s,%s,%s,.DOOR.,.%s.,$" % (
                        guid(o["id"]), owner, s(o["id"]), s("OVERHEAD_DOCK_DOOR") if o["kind"] == "dock" else "$",
                        pl, shape, s(o["tag"]), f.real(o["height"]), f.real(width), operation))
                    counts["IFCDOOR"] += 1
                if o["host"]:
                    f.add("IFCRELFILLSELEMENT", "'%s',%s,$,$,%s,%s" % (guid(o["id"] + ":fills"), owner, void, ref))
                opening_source(level, o, ref)
                contained.append(ref)
            for slab in level["slabs"]:
                solids = []
                for outer, holes in slab["profiles"]:
                    curve = self._polyline(f, outer)
                    if holes:
                        prof = f.add("IFCARBITRARYPROFILEDEFWITHVOIDS", ".AREA.,$,%s,(%s)" % (
                            curve, ",".join(self._polyline(f, h) for h in holes)))
                    else:
                        prof = f.add("IFCARBITRARYCLOSEDPROFILEDEF", ".AREA.,$,%s" % curve)
                    solids.append(f.add("IFCEXTRUDEDAREASOLID", "%s,%s,%s,%s" % (
                        prof, f.axis(0.0, 0.0, slab["top"] - slab["thickness"]), f.direction(0.0, 0.0, 1.0),
                        f.real(slab["thickness"]))))
                ref = f.add("IFCSLAB", "'%s',%s,%s,$,$,%s,%s,$,.%s." % (
                    guid(slab["id"]), owner, s(slab["id"]), f.placement(parent, 0.0, 0.0, 0.0), body(*solids),
                    "ROOF" if roof else "FLOOR"))
                contained.append(ref)
                counts["IFCSLAB"] += 1
                pset(slab["id"], "ACS_ElementSource", [ref], [
                    ("Basis", label("APPROVED_3D_ROOF_PLATE" if roof else "APPROVED_3D_LEVEL_PLATE")),
                    ("ThicknessStated", "IFCBOOLEAN(.F.)")] + (self._roof_source(level, label) if roof else []))
            for stair in level["stairs"]:
                solids = [box(b["sx"], b["sz"], b["h"], b["cx"], B._ifc_y(b["cz"]), b["y0"], B._ifc_rot(b["rot"]),
                              centred=True) for b in stair["boxes"]]
                ref = f.add("IFCSTAIR", "'%s',%s,%s,%s,$,%s,%s,$,.%s." % (
                    guid(stair["id"]), owner, s(stair["id"]), s(stair["room"]), f.placement(parent, 0.0, 0.0, 0.0),
                    body(*solids), stair["type"]))
                contained.append(ref)
                counts["IFCSTAIR"] += 1
                pset(stair["id"], "Pset_StairCommon", [ref], [
                    ("NumberOfRiser", "IFCCOUNTMEASURE(%s)" % f.real(stair["risers"])),
                    ("NumberOfTreads", "IFCCOUNTMEASURE(%s)" % f.real(stair["treads"])),
                    ("RiserHeight", "IFCPOSITIVELENGTHMEASURE(%s)" % f.real(stair["riser_m"])),
                    ("TreadLength", "IFCPOSITIVELENGTHMEASURE(%s)" % f.real(stair["tread_m"]))])
                pset(stair["id"], "ACS_ElementSource", [ref], [("Basis", label(stair["basis"]))])
            for column in level.get("columns") or []:
                solid = box(column["w"], column["d"], column["h"], column["cx"], B._ifc_y(column["cz"]), column["base"],
                            centred=True)
                ref = f.add("IFCCOLUMN", "'%s',%s,%s,%s,$,%s,%s,$,.COLUMN." % (
                    guid(column["id"]), owner, s(column["id"]), s(column["room"]), f.placement(parent, 0.0, 0.0, 0.0),
                    body(solid)))
                contained.append(ref)
                counts["IFCCOLUMN"] += 1
                pset(column["id"], "ACS_ElementSource", [ref], [("Basis", label("MODEL_COLUMN_OBJECT_CONCEPT_POSITION"))])
        self._site_access(f, refs, counts, body, box, pset, label)
        self._site_geometry(f, refs, counts, body, box, pset, label)
        for cid, ref in sorted(refs["spaces"].items()):
            if cid in getattr(self, "room_ids", {}):
                pset(cid, "ACS_SpaceSource", [ref], [("RoomId", "IFCIDENTIFIER(%s)" % s(self.room_ids[cid]))])
            q = self.elements["space_quantities"].get(cid)
            if not q:
                continue
            rows = [f.add("IFCQUANTITYAREA", "'NetFloorArea',$,$,%s,$" % f.real(q["NetFloorArea"])),
                    f.add("IFCQUANTITYAREA", "'GrossFloorArea',$,$,%s,$" % f.real(q["GrossFloorArea"])),
                    f.add("IFCQUANTITYLENGTH", "'GrossPerimeter',$,$,%s,$" % f.real(q["GrossPerimeter"]))]
            if q["Height"] is not None:
                rows.append(f.add("IFCQUANTITYLENGTH", "'Height',$,$,%s,$" % f.real(q["Height"])))
            if "ClearWidth" in q:
                import acs_room_dimensions as RD
                pset(cid, "ACS_SpaceSize", [ref], [
                    ("SizeBasis", label("clear: between the finished inside faces of the walls")),
                    ("ClearSize", label(RD.size_label(q["ClearWidth"], q["ClearDepth"]))),
                    ("ClearWidth", "IFCLENGTHMEASURE(%s)" % f.real(q["ClearWidth"])),
                    ("ClearDepth", "IFCLENGTHMEASURE(%s)" % f.real(q["ClearDepth"]))])
            qset = f.add("IFCELEMENTQUANTITY", "'%s',%s,'Qto_SpaceBaseQuantities',$,%s,(%s)" % (
                guid(cid + ":qto"), owner,
                s("ACS: net between wall faces; gross to wall centre lines (room rectangle)"), ",".join(rows)))
            f.add("IFCRELDEFINESBYPROPERTIES", "'%s',%s,$,$,(%s),%s" % (guid(cid + ":qto:link"), owner, ref, qset))
            counts["IFCELEMENTQUANTITY"] += 1
        self.written = counts

    def _site_geometry(self, f, refs, counts, body, box, pset, label) -> None:
        """Site-local measured products, independent of any storey's elevation.

        The gate is negative space between wall ends. No door, filling or void
        is attached to either neighbouring segment. The site's gap schedule
        uses plan edges and positive offsets from the west or north end.
        """
        import acs_bim as B
        from acs_site_features import STALL_PAINT_H_M
        plot = self.elements.get("site_geometry")
        if plot and plot.get("paths"):
            props = [("Frame", label("ACS metres from NW corner. X east, Z south, W along X, D along Z. IFC Y = -Z.")),
                     ("Scope", label("Plan footprints only. No solids, usable route length or clearance."))]
            for i, (path_id, name, rect) in enumerate(plot["paths"], 1):
                prefix = "Path%02d" % i
                props.append((prefix + "SourceId", "IFCIDENTIFIER(%s)" % B.step_string(path_id)))
                props.append((prefix + "Name", label(name)))
                props.extend((prefix + key, "IFCLENGTHMEASURE(%s)" % f.real(v)) for key, v in zip("XZWD", rect))
            pset("site", "ACS_PathFootprints", [refs["site"]], props)
        if not plot or not (plot["walls"] or plot["paint"]):
            return
        guid, owner, s = refs["guid"], refs["owner"], B.step_string
        parent = refs["site_placement"]
        contained = []
        for i, wall in enumerate(plot["walls"]):
            x, z, w, d = wall["rect"]
            cid = "site:wall:%d" % i
            pl = f.placement(parent, x + w / 2, B._ifc_y(z + d / 2), plot["ground"])
            solid = box(w, d, plot["height_m"], centred=True)
            name = "سور الأرض %s %d" % (RS.EDGE_AR[wall["edge"]], i + 1)
            ref = f.add("IFCWALL", "'%s',%s,%s,$,'BOUNDARY_WALL',%s,%s,%s,.USERDEFINED." % (
                guid(cid), owner, s(name), pl, body(solid), s("wall_%d" % i)))
            contained.append(ref)
            counts["IFCWALL"] += 1
            pset(cid, "Pset_WallCommon", [ref], [("IsExternal", "IFCBOOLEAN(.T.)")])
            pset(cid, "ACS_ElementSource", [ref], [("Basis", label("SITE_BOUNDARY_ASSUMED_THICKNESS")),
                                                  ("PlanEdge", label(wall["edge"]))])
        if plot["gaps"]:
            props = []
            for i, gap in enumerate(plot["gaps"], 1):
                key = "Gap%02d" % i
                props.extend([(key + "PlanEdge", label(gap["edge"])),
                              (key + "Use", label(gap["use"])),
                              (key + "Centre", "IFCLENGTHMEASURE(%s)" % f.real(gap["x"])),
                              (key + "Width", "IFCLENGTHMEASURE(%s)" % f.real(gap["width"]))])
                # Retain the plan's label even when use is unknown (e.g. a
                # truck entrance). The 60-unit site text limit can bisect a
                # surrogate pair, which must not produce invalid STEP text.
                for attr, suffix in (("id", "SourceId"), ("name", "Name")):
                    value = gap[attr].encode("utf-8", "replace").decode("utf-8")
                    if value:
                        props.append((key + suffix, label(value)))
            pset("site", "ACS_BoundaryOpenings", [refs["site"]], props)
        for i, (base, strips) in enumerate(plot["paint"]):
            cid = "site:stall:%d" % i
            x, z = strips[0][:2]
            pl = f.placement(parent, x, B._ifc_y(z), base)
            solids = [box(w, d, STALL_PAINT_H_M, u - x + w / 2, B._ifc_y(v - z + d / 2), centred=True)
                      for u, v, w, d in strips]
            ref = f.add("IFCBUILDINGELEMENTPROXY", "'%s',%s,%s,$,'PARKING_STALL_MARKING',%s,%s,%s,.USERDEFINED." % (
                guid(cid), owner, s("خطوط موقف %d" % (i + 1)), pl, body(*solids), s("stall_%d" % i)))
            contained.append(ref)
            counts["IFCBUILDINGELEMENTPROXY"] = counts.get("IFCBUILDINGELEMENTPROXY", 0) + 1
            pset(cid, "ACS_ElementSource", [ref], [("Basis", label("MEASURED_STALL_ILLUSTRATIVE_PAINT"))])
        f.add("IFCRELCONTAINEDINSPATIALSTRUCTURE", "'%s',%s,$,$,(%s),%s" % (
            guid("contain:site"), owner, ",".join(contained), refs["site"]))

    def _site_access(self, f, refs, counts, body, box, pset, label) -> None:
        """The site's ramps (IfcRamp) and steps (IfcStair) on the ground storey."""
        import acs_bim as B
        rows = self.elements.get("site_access") or []
        if not rows:
            return
        placements = refs["storey_placements"]
        index = 0 if 0 in placements else min(placements)
        # Their heights are the site's own, so a ground floor above 0 is not added to them again.
        parent = f.placement(placements[index], 0.0, 0.0, _q(0.0 - self.elevations[index])) \
            if self.elevations[index] else placements[index]
        contained = refs["contained"].setdefault(index, [])
        guid, owner, s = refs["guid"], refs["owner"], B.step_string
        climb = {"E": (1.0, 0.0), "W": (-1.0, 0.0), "S": (0.0, 1.0), "N": (0.0, -1.0)}
        for row in rows:
            x, z, w, d = row["rect"]
            dx, dz = climb[row["direction"]]
            along_z = row["direction"] in ("N", "S")
            length, width = (d, w) if along_z else (w, d)
            if row["kind"] == "steps":
                n, step = row["risers"], length / row["risers"]
                solids = []
                for k in range(n):
                    top = row["low"] + (row["high"] - row["low"]) * (k + 1) / n
                    start = k * step if (dx > 0 or dz > 0) else length - (k + 1) * step
                    cx, cz = (x + w / 2, z + start + step / 2) if along_z else (x + start + step / 2, z + d / 2)
                    ex, ez = (w, step) if along_z else (step, d)
                    solids.append(box(ex, ez, top - row["ground"], cx, B._ifc_y(cz), row["ground"], centred=True))
                ref = f.add("IFCSTAIR", "'%s',%s,%s,%s,$,%s,%s,$,.STRAIGHT_RUN_STAIR." % (
                    guid(row["id"]), owner, s(row["name"]), s(row["source_id"]),
                    f.placement(parent, 0.0, 0.0, 0.0), body(*solids)))
                counts["IFCSTAIR"] += 1
                pset(row["id"], "Pset_StairCommon", [ref], [
                    ("NumberOfRiser", "IFCCOUNTMEASURE(%s)" % f.real(n)),
                    ("NumberOfTreads", "IFCCOUNTMEASURE(%s)" % f.real(n)),
                    ("RiserHeight", "IFCPOSITIVELENGTHMEASURE(%s)" % f.real(row["riser_m"])),
                    ("TreadLength", "IFCPOSITIVELENGTHMEASURE(%s)" % f.real(row["tread_m"]))])
            else:
                # A wedge: the side profile (along the climb, up) swept across the width.
                X = (dx, -dz, 0.0)                    # the climb, in IFC axes (Y is north)
                A = (X[1], -X[0], 0.0)                # X x up: the sweep across the width
                cx, cy = x + w / 2, B._ifc_y(z + d / 2)
                ox = cx - X[0] * length / 2 - A[0] * width / 2
                oy = cy - X[1] * length / 2 - A[1] * width / 2
                g, lo, hi = row["ground"], row["low"], row["high"]
                points = [f.point(0.0, g), f.point(length, g), f.point(length, hi), f.point(0.0, lo)]
                if hi - g < 1e-9 or lo - g < 1e-9:
                    points = [p for p, keep in zip(points, (True, True, hi - g >= 1e-9, lo - g >= 1e-9)) if keep]
                curve = f.add("IFCPOLYLINE", "(%s)" % ",".join(points + points[:1]))
                prof = f.add("IFCARBITRARYCLOSEDPROFILEDEF", ".AREA.,$,%s" % curve)
                position = f.add("IFCAXIS2PLACEMENT3D", "%s,%s,%s" % (
                    f.point(B._q(ox), B._q(oy), 0.0), f.direction(B._q(A[0]), B._q(A[1]), 0.0),
                    f.direction(B._q(X[0]), B._q(X[1]), 0.0)))
                solid = f.add("IFCEXTRUDEDAREASOLID", "%s,%s,%s,%s" % (
                    prof, position, f.direction(0.0, 0.0, 1.0), f.real(width)))
                ref = f.add("IFCRAMP", "'%s',%s,%s,%s,$,%s,%s,$,.STRAIGHT_RUN_RAMP." % (
                    guid(row["id"]), owner, s(row["name"]), s(row["source_id"]),
                    f.placement(parent, 0.0, 0.0, 0.0), body(solid)))
                counts["IFCRAMP"] += 1
                if row.get("slope"):
                    pset(row["id"], "ACS_RampSlope", [ref], [("Slope", label(row["slope"]))])
            contained.append(ref)
            pset(row["id"], "ACS_ElementSource", [ref], [
                ("Basis", label("SITE_FEATURE")), ("SiteFeatureId", "IFCIDENTIFIER(%s)" % s(row["source_id"])),
                ("FromLevel", "IFCLENGTHMEASURE(%s)" % f.real(row["low"])),
                ("ToLevel", "IFCLENGTHMEASURE(%s)" % f.real(row["high"]))])

    @staticmethod
    def _roof_source(level, label) -> list:
        """The roof level an element stands on, and whether the plan states that roof or
        it is the flat roof every building without one is given (acs_roof)."""
        import acs_bim as B
        return [("CanonicalLevelId", "IFCIDENTIFIER(%s)" % B.step_string(level["id"])),
                ("RoofSource", label(level["source"]))]

    def _t(self, wall):
        return self.elements.get("wall_thickness_m", 0.2)

    @staticmethod
    def _polyline(f, loop):
        import acs_bim as B
        points = [f.point(x, B._ifc_y(z)) for x, z in loop]
        return f.add("IFCPOLYLINE", "(%s)" % ",".join(points + points[:1]))
