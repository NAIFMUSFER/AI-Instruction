"""The ACS Designer's drawings and 3D model, drawn from building.json.

Owner 2026-12-04: «حاول تشوف حل لسرعة البناء: كان من ربع ساعة إلى نص ساعة وأكثر».
In every one of 27 live designs the designer wrote its own drawing program from
nothing: 48 to 196 KB of Python a session, two thirds of it the plan sheets,
the DXF, the model and the views. That writing is most of a design's time and
cost, and it made every design's drawings look different. This module is that
program, written once and tested: the designer designs building.json, runs the
checks, then runs

    python3 /mnt/session/uploads/acs_checks/acs_designer_draw.py /mnt/session/outputs

and looks at what was drawn. One building.json gives:

  plans.pdf              A3 sheets: the site plan, one plan a floor, two sections, the four façades
  plans.dxf              one block a floor, on the layers the rubric names
  model.glb              nodes L0, L1 ... (B1 for a basement), ROOF and SITE, and
                         the named cameras the page offers the owner
  renders/site_plan.png, plan_<floor>.png, section_1.png, section_2.png,
  renders/elevation_N.png, elevation_E.png, elevation_S.png, elevation_W.png,
  renders/view_1.png .. view_3.png (two outside, one with the roof off)

Everything is read from building.json the way ACS reads it: walls centred on
the room edges at wall_t (acs_geometry_contract.wall_edges), an opening's offset
measured to its centre, a door record that is an open passage drawn without a
leaf, and each room labelled with its clear size (acs_report_facts.clear_sizes).

Options (all optional): --section z=12.5 cuts along the line z = 12.5 (seen from
the south), --section x=8 along x = 8 (seen from the west); two at most.
--camera <room id> names a room for an inside camera (three at most).

Standard library at import; numpy, matplotlib and ezdxf load when a drawing is
made. No other package is needed.
"""
from __future__ import annotations

import json
import math
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acs_geometry_contract as GC  # noqa: E402  (beside this file: the sandbox mounts them)
import acs_object_library as LIB  # noqa: E402
import acs_report_facts as RF  # noqa: E402
import acs_residential_access as ACCESS  # noqa: E402
import acs_roof as ROOF  # noqa: E402
import acs_storey_geometry as SG  # noqa: E402
from acs_core_align import core_kind, joined  # noqa: E402
from acs_geometry_contract import parapet_spans  # noqa: E402
from acs_site_features import access_layout, car_stalls, drawn_stalls, ground_level, site_features, stalls_said, street_sides, street_width, surface_kind, is_site_fixture, measured_site_form, OUTLINE  # noqa: E402
from acs_storey_names import number_from_street, storey_name, street_index  # noqa: E402

VERSION = 2
OUTPUTS = "/mnt/session/outputs"
STAMP_AR = "تصميم مبدئي للدراسة - ليس للتنفيذ أو الترخيص؛ يلزم اعتماده من مكتب هندسي مرخّص"
# The stamp's English line stays as the smaller line under the Arabic one: the designer's
# prompt (acs_agent_designer.STAMP_EN) promises it on every sheet and DXF block.
STAMP_EN = "CONCEPT DESIGN - NOT FOR CONSTRUCTION OR PERMIT"
# The title strip's first line, in Arabic as on the approved sheets (round 5: it read
# «ACS · AI Construction Studio»); only the brand keeps its letters.
BRAND = "ACS Cube"
BRAND_AR = BRAND + " · استوديو البناء"
# The two overall dimensions of a floor run from the outer face of its walls, on the
# PDF sheet and in the DXF block alike (review 94: the DXF gave the wall lines).
OUTER_DIMS_NOTE = "البعدان الخارجيان من الوجه الخارجي للجدران."
EDGES = ("N", "S", "E", "W")
TOL = 0.0025
SCALES = (50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000, 1250, 1500, 2000, 2500, 5000, 10000)
PAGE_MM = (420.0, 297.0)                     # A3 landscape
FRAME_MM = (20.0, 10.0, 410.0, 287.0)        # the sheet frame: left, bottom, right, top
STRIP_MM = 80.0                              # the title strip inside the frame, on the right
PNG_WIDTH_PX = 2000
GUARD_H = 1.1                                # a wall that only open-air rooms stand against
SECTION_LETTERS = ("أ", "ب")
PLAN_NORTH_DEG = {"up": 0, "right": 90, "down": 180, "left": 270}
MAIN_ROLES = ("majlis", "living", "family", "hall", "salon", "reception", "lobby", "dining", "open_office",
              "prayer", "meeting", "classroom", "waiting", "showroom", "sales", "storage", "warehouse", "kitchen",
              "office", "bedroom", "entrance", "corridor")
WET_ROLES = ("bath", "wc", "toilet", "wash", "laundry", "ablution", "shower", "kitchen", "pantry")
WALK_ROLES = ("corridor", "hall", "lobby", "entrance", "passage", "stair", "elevator", "lift", "circulation")
SITE_STYLE = {      # kind -> (fill, material in the model, height above the yard)
    "paving": ("#e4e1d9", "paving", 0.02), "path": ("#e4e1d9", "paving", 0.02), "walkway": ("#e4e1d9", "paving", 0.02),
    "porch": ("#e4e1d9", "paving", 0.02), "yard": ("#ece7da", "paving", 0.02), "courtyard": ("#ece7da", "paving", 0.02),
    "parking": ("#d2d2d2", "asphalt", 0.02), "parking_aisle": ("#c6c6c6", "asphalt", 0.02),
    "truck_lane": ("#c6c6c6", "asphalt", 0.02), "waiting_bay": ("#d2d2d2", "asphalt", 0.02),
    "green": ("#cfe3bf", "grass", 0.03), "garden": ("#cfe3bf", "grass", 0.03), "planter": ("#cfe3bf", "grass", 0.25),
    # The displayed water face clears its deck. This isn't an excavation
    # depth. Match pool_deck as timber before matching pool as water.
    "deck": ("#e3cfae", "deck", 0.05), "pool": ("#a9d6ee", "water", 0.06), "ramp": ("#dcdcdc", "paving", 0.04),
    "steps": ("#dcdcdc", "paving", 0.04), "tank": ("#d9e2ea", "paving", 0.02), "canopy": ("#eeeeee", "canopy", 0.0),
    "guard_house": ("#d9d2c5", "wall_ext", 0.0), "service": ("#d9d2c5", "wall_ext", 0.0),
    "expansion_reserve": ("#f3efe4", None, 0.0), "assembly_point": ("#dff0d8", None, 0.0),
    "crossing": ("#f5f5f5", None, 0.0),
}
COLORS = {          # the model's materials: name -> (r, g, b, a); the page reads the names
    "wall_ext": (0.93, 0.90, 0.84, 1.0), "wall_int": (0.95, 0.94, 0.91, 1.0), "slab": (0.72, 0.72, 0.70, 1.0),
    "roof": (0.80, 0.78, 0.74, 1.0), "parapet": (0.90, 0.87, 0.80, 1.0), "glass": (0.55, 0.75, 0.90, 0.4),
    "column": (0.72, 0.71, 0.68, 1.0), "door": (0.55, 0.38, 0.22, 1.0), "stair": (0.66, 0.66, 0.64, 1.0), "furn": (0.62, 0.60, 0.58, 1.0),
    "rack": (0.20, 0.38, 0.62, 1.0), "ground": (0.86, 0.80, 0.68, 1.0), "paving": (0.80, 0.79, 0.75, 1.0),
    "asphalt": (0.36, 0.36, 0.38, 1.0), "grass": (0.52, 0.70, 0.38, 1.0), "water": (0.25, 0.60, 0.85, 0.85),
    "deck": (0.78, 0.66, 0.50, 1.0), "boundary": (0.84, 0.80, 0.72, 1.0), "canopy": (0.86, 0.86, 0.88, 1.0),
    "roller": (0.70, 0.72, 0.74, 1.0),
    "clear_glass": (0.43, 0.78, 0.86, 0.24),
}


# Presentation-only opt-in. Explicit small enums avoid turning a free-form room
# caption (or a requested but omitted finish) into an engineering material.
FACADE_APPEARANCE_KEY = "acs_facade_appearance"
FACADE_PRIMARY = {
    "stone_light": ((0.90, 0.87, 0.81, 1.0), "حجر فاتح"),
    "stone_beige": ((0.839, 0.780, 0.671, 1.0), "حجر بيج"),
    "plaster_white": ((0.95, 0.94, 0.92, 1.0), "لياسة بيضاء"),
    "panel_gray": ((0.49, 0.50, 0.52, 1.0), "ألواح رمادية"),
}
FACADE_GLASS = {
    "clear": ((0.66, 0.82, 0.88, 0.30), "#b3dbe6", "زجاج شفاف"),
    "tinted": ((0.26, 0.40, 0.51, 0.66), "#527184", "زجاج مظلل"),
}


def facade_appearance(meta):
    """A validated opt-in appearance declaration, never inferred from the brief/name."""
    raw = meta.get(FACADE_APPEARANCE_KEY) if isinstance(meta, dict) else None
    if not isinstance(raw, dict):
        return {}
    return {key: raw[key] for key, values in (("primary", FACADE_PRIMARY), ("glass", FACADE_GLASS))
            if isinstance(raw.get(key), str) and raw[key] in values}


class DrawingError(Exception):
    """building.json cannot be drawn; the message says what is missing."""


# ── numbers and rectangles ───────────────────────────────────────────────────
def _f(value, default=None):
    if type(value) in (int, float) and value == value and abs(value) != float("inf"):
        return float(value)
    return default


def _rect(item):
    """(x, z, w, d) of a record with a usable rect, else None."""
    value = item.get("rect") if isinstance(item, dict) else None
    if isinstance(value, (list, tuple)) and len(value) == 4:
        r = [_f(v) for v in value]
        if None not in r and r[2] > TOL and r[3] > TOL:
            return tuple(r)
    return None


def _shape(room):
    """acs_room_shape for a room with bays or chamfers, else None: a rectangular
    building imports nothing more (the module sits beside this file in the sandbox,
    acs_agent_designer.CHECK_FILES)."""
    if not (isinstance(room, dict) and RF._has_features(room)):
        return None
    import acs_room_shape as RS
    return RS if RS.has_shape(room) else None


def _merge(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + TOL:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out if b - a > TOL]


def _cut(a, b, holes):
    """(a, b) less the holes."""
    return RF._subtract(a, b, [(max(a, h0), min(b, h1)) for h0, h1 in holes if h1 > a + TOL and h0 < b - TOL])


def _sharing(spans):
    """For each span (u0, u1) along a wall, the indexes of the spans it shares a
    stretch with, itself among them, directly or through another (in order)."""
    parent = list(range(len(spans)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for i, (a, b) in enumerate(spans):
        for j in range(i):
            if min(b, spans[j][1]) - max(a, spans[j][0]) > TOL:
                parent[root(i)] = root(j)
    groups = {}
    for i in range(len(spans)):
        groups.setdefault(root(i), []).append(i)
    return [groups[root(i)] for i in range(len(spans))]


def _stacked_pieces(group, height):
    """The wall pieces (u0, u1, y0, y1) around openings ((u0, u1), (sill, head))
    that share a stretch of wall (a window over another, a fanlight over a door):
    under, between and over each one's own sill and head, never across another
    (review 90). acs_compiler.wall_solids cuts the exported model alike."""
    eps = 1e-6
    stops = sorted({v for (u0, u1), _ in group for v in (u0, u1)})
    runs = []
    for p, q in zip(stops, stops[1:]):
        if q - p <= eps:
            continue
        pieces, y = [], 0.0
        for lo, hi in sorted(h for (u0, u1), h in group if u0 <= p + eps and u1 >= q - eps):
            if lo > y:
                pieces.append((y, lo))
            y = max(y, hi)
        if y < height:
            pieces.append((y, height))
        if runs and runs[-1][2] == pieces and abs(runs[-1][1] - p) <= eps:
            runs[-1][1] = q
        else:
            runs.append([p, q, pieces])
    return [(p, q, y0, y1) for p, q, pieces in runs for y0, y1 in pieces]


def _text(value, limit=60):
    return " ".join(str(value or "").split())[:limit]


def _m(value):
    return "%.2f" % value


# ── rectilinear regions (every room is a rectangle) ──────────────────────────
def _boxed(rects):
    """(x, z, w, d) rectangles as (x0, z0, x1, z1)."""
    return [(x, z, x + w, z + d) for x, z, w, d in rects]


class Region:
    """A union of rectangles less other rectangles, on the grid of their own
    coordinates: its boxes for the model and its outlines for the drawings."""

    def __init__(self, rects, holes=()):
        import numpy as np
        rects = [r for r in rects if r[2] - r[0] > TOL and r[3] - r[1] > TOL]
        holes = [r for r in holes if r[2] - r[0] > TOL and r[3] - r[1] > TOL]
        xs = sorted({round(v, 4) for r in rects + holes for v in (r[0], r[2])})
        zs = sorted({round(v, 4) for r in rects + holes for v in (r[1], r[3])})
        self.xs, self.zs = xs, zs
        ix, iz = {v: i for i, v in enumerate(xs)}, {v: i for i, v in enumerate(zs)}
        self.mask = np.zeros((max(0, len(zs) - 1), max(0, len(xs) - 1)), dtype=bool)
        for group, value in ((rects, True), (holes, False)):
            for x0, z0, x1, z1 in group:
                self.mask[iz[round(z0, 4)]:iz[round(z1, 4)], ix[round(x0, 4)]:ix[round(x1, 4)]] = value

    def __bool__(self):
        return bool(self.mask.size and self.mask.any())

    def boxes(self):
        """[(x0, z0, x1, z1)] that tile the region, merged along x then along z."""
        runs, out = {}, []
        for j in range(self.mask.shape[0]):
            row, i, here = self.mask[j], 0, {}
            n = len(row)
            while i < n:
                if not row[i]:
                    i += 1
                    continue
                k = i
                while k < n and row[k]:
                    k += 1
                here[(i, k)] = runs.pop((i, k), j)          # the row this run began on
                i = k
            for (i, k), start in runs.items():               # runs that ended above this row
                out.append((self.xs[i], self.zs[start], self.xs[k], self.zs[j]))
            runs = here
        for (i, k), start in runs.items():
            out.append((self.xs[i], self.zs[start], self.xs[k], self.zs[self.mask.shape[0]]))
        return out

    def edges(self):
        """Boundary edges [((x0, z0), (x1, z1), outward)] with outward one of N, S, E, W."""
        import numpy as np
        if not self:
            return []
        p = np.pad(self.mask, 1)
        out = []
        for j, i in np.argwhere(p[1:-1, 1:-1] & ~p[:-2, 1:-1]):
            out.append(((self.xs[i], self.zs[j]), (self.xs[i + 1], self.zs[j]), "N"))
        for j, i in np.argwhere(p[1:-1, 1:-1] & ~p[2:, 1:-1]):
            out.append(((self.xs[i + 1], self.zs[j + 1]), (self.xs[i], self.zs[j + 1]), "S"))
        for j, i in np.argwhere(p[1:-1, 1:-1] & ~p[1:-1, :-2]):
            out.append(((self.xs[i], self.zs[j + 1]), (self.xs[i], self.zs[j]), "W"))
        for j, i in np.argwhere(p[1:-1, 1:-1] & ~p[1:-1, 2:]):
            out.append(((self.xs[i + 1], self.zs[j]), (self.xs[i + 1], self.zs[j + 1]), "E"))
        return out

    def loops(self):
        """Closed outlines [[(x, z), ...]], corners only; holes come as loops of their own."""
        nexts = {}
        for a, b, _ in self.edges():
            nexts.setdefault(a, []).append(b)
        loops = []
        while nexts:
            start = next(iter(nexts))
            loop, here, came = [start], start, None
            while True:
                options = nexts.get(here)
                if not options:
                    break
                if len(options) > 1 and came is not None:      # two outlines touch at a corner: turn
                    turn = lambda q: (came[0] * (q[1] - here[1]) - came[1] * (q[0] - here[0]))  # noqa: E731
                    options.sort(key=turn)
                step = options.pop(0)
                if not options:
                    del nexts[here]
                came = (step[0] - here[0], step[1] - here[1])
                here = step
                if here == start:
                    break
                loop.append(here)
            corners = []
            for k, point in enumerate(loop):
                before, after = loop[k - 1], loop[(k + 1) % len(loop)]
                cross = (point[0] - before[0]) * (after[1] - point[1]) - (point[1] - before[1]) * (after[0] - point[0])
                if abs(cross) > 1e-9:
                    corners.append(point)
            if len(corners) >= 4:
                loops.append(corners)
        return loops


# ── the building as it is drawn ──────────────────────────────────────────────
class Floor:
    """One storey: its walls, openings and outlines. ``tops``: how high each room's walls stand
    (acs_storey_geometry.wall_heights, by id)."""

    def __init__(self, design, rooms, index=0, tops=None):
        self.d = design
        self.index = index
        self.rooms = rooms
        self.tops = tops or {}
        self.open_air = {id(r) for r in self.rooms if GC.open_air(r) and not GC.below_ground(r, index)}
        self.inside = [r for r in self.rooms if id(r) not in self.open_air]
        self.clear = RF.clear_sizes(design.b, self.rooms)
        self._walls()
        self._openings()
        self._features()

    def room_at(self, x, z):
        hit = None
        for r in self.rooms:
            rx, rz, rw, rd = r["rect"]
            if rx < x < rx + rw and rz < z < rz + rd:
                if id(r) not in self.open_air:
                    return r
                hit = hit or r
        return hit

    def _walls(self):
        d, lines = self.d, {}

        def add(axis, fixed, a, b):
            if b - a > TOL:
                lines.setdefault((axis, round(fixed, 3)), []).append((a, b))

        for r in self.rooms:
            RS = _shape(r)
            for edge in RF._wall_edges(r, d.industrial):
                if RS is None:
                    add(*RF._line(edge, r["rect"]))
                    continue
                axis, fixed, a, _ = RF._line(edge, r["rect"])   # a bay's mouth and a chamfer's legs stay open
                for s0, s1 in RS.edge_spans(r, edge):
                    add(axis, fixed, a + s0, a + s1)
        for r in self.inside:                 # the outline of an open plan is a wall (acs_report_facts)
            if isinstance(r.get("walls"), list):
                continue
            RS = _shape(r)
            for edge in EDGES:
                axis, fixed, a, b = RF._line(edge, r["rect"])
                blocks = [span for o in self.inside if o is not r
                          for span in [RF._outside(edge, fixed, o["rect"])]
                          if span is not None and span[1] > a + TOL and span[0] < b - TOL]
                if RS is not None:
                    blocks += [(a + s0, a + s1) for s0, s1 in RS.feature_spans(r, edge)]
                for u0, u1 in RF._subtract(a, b, blocks):
                    add(axis, fixed, u0, u1)
        self.lines = {key: _merge(spans) for key, spans in lines.items()}
        pieces = []
        for (axis, fixed), spans in self.lines.items():
            marks = set()
            for r in self.rooms:
                x, z, w, dd = r["rect"]
                along, across = ((x, x + w), (z, z + dd)) if axis == "x" else ((z, z + dd), (x, x + w))
                if across[0] - TOL <= fixed <= across[1] + TOL:
                    marks.update(along)
            for a, b in spans:
                stops = sorted({a, b, *[m for m in marks if a + TOL < m < b - TOL]})
                for u0, u1 in zip(stops, stops[1:]):
                    mid = (u0 + u1) / 2
                    sides = [self.room_at(mid, fixed + s) if axis == "x" else self.room_at(fixed + s, mid)
                             for s in (-0.01, 0.01)]
                    solid = [r for r in sides if r is not None and id(r) not in self.open_air]
                    # A court or a light well is inside the building: its own walls are walls, not a guard.
                    height = max((self.wall_top(r) for r in sides if r is not None and (
                        id(r) not in self.open_air or GC.court(r))), default=None)
                    piece = {"axis": axis, "fixed": fixed, "a": u0, "b": u1, "h": height, "ext": len(solid) < 2}
                    last = pieces[-1] if pieces else None
                    if (last and last["axis"] == axis and last["fixed"] == fixed and abs(last["b"] - u0) < TOL
                            and last["h"] == height and last["ext"] == piece["ext"]):
                        last["b"] = u1
                    else:
                        pieces.append(piece)
        self.walls = pieces

    def wall_top(self, room):
        return self.tops.get(id(room), self.d.room_h(room))

    def on_wall(self, axis, fixed, a, b):
        return any(s0 - TOL <= a and b <= s1 + TOL for s0, s1 in self.lines.get((axis, round(fixed, 3)), ()))

    def _openings(self):
        d, out = self.d, []
        swings = SG.swing_of(SG.door_swings(self.rooms, d.industrial, d.t, self.index))     # how each door opens
        self.skipped = []                         # (room id, opening id, why): told to whoever runs the kit
        for r in self.rooms:
            for key in ("doors", "windows", "docks"):
                for i, o in enumerate(dock_doors(r) if key == "docks" else r.get(key) if isinstance(r.get(key), list) else []):
                    if not isinstance(o, dict):
                        continue
                    offset, width = _f(o.get("offset")), _f(o.get("width"), _f(o.get("w")))
                    if o.get("edge") not in EDGES or offset is None or not width or width <= 0:
                        self.skipped.append((_text(r.get("id")), _text(o.get("id")), "no edge, offset or width"))
                        continue
                    axis, fixed, a0, _ = RF._line(o["edge"], r["rect"])
                    centre, window = a0 + offset, key == "windows"
                    sill = max(0.0, _f(o.get("sill"), 0.9)) if window else 0.0
                    height = _f(o.get("height"))
                    head = sill + (height if height and height > 0 else (1.4 if window else 2.1))
                    # Listed on both rooms: one opening. One above another on the same wall
                    # (a high window over a low one, their heights apart) is two (review 93).
                    listed = next((p for p in out if p["axis"] == axis and abs(p["fixed"] - fixed) < 0.01
                                   and abs(p["c"] - centre) < 0.11 and (p["kind"] == "window") == window
                                   and min(p["head"], head) - max(p["sill"], sill) > TOL), None)
                    if listed is not None:
                        if not SG.cut_behind(listed["item"]) or SG.cut_behind(o):
                            continue
                        out.remove(listed)            # the door itself, not its cut in the wall behind
                    a, b = centre - width / 2, centre + width / 2
                    if not self.on_wall(axis, fixed, a, b):
                        self.skipped.append((_text(r.get("id")), _text(o.get("id")), "no wall under its whole width"))
                        continue                      # no wall stands there: nothing to cut
                    swing = swings.get((id(r), i)) if key == "doors" else None
                    style = "window" if window else swing["style"] if swing else SG.leaf_style(o, width, d.industrial)
                    kind = style if style in ("window", "opening") else "door"
                    out.append({"axis": axis, "fixed": round(fixed, 3), "a": a, "b": b, "c": centre, "w": width,
                                "kind": kind, "sill": sill, "head": head, "room": r, "edge": o["edge"], "item": o,
                                "swing": swing, "style": style})
        self.openings = out

    def _features(self):
        """Each bay's and chamfer's wall (acs_room_shape.wall_bands at the kit's wall
        thickness): its band loops (arcs as bulges), the corner a chamfer leaves solid
        (acs_room_shape.solid_corners) and its doors and windows."""
        self.features = []
        for r in self.rooms:
            RS = _shape(r)
            if RS is None:
                continue
            solid = RS.solid_corners(r, [o for o in self.inside if o is not r])
            for band in RS.wall_bands(r, self.d.t, solid):
                feature = next((f for key in RS.FEATURE_KEYS for f in RS._items(r, key) if f.get("id") == band["id"]), {})
                self.features.append({"room": r, "band": band, "item": feature, "low": id(r) in self.open_air})

    def holes(self, axis, fixed):
        return [(o["a"], o["b"]) for o in self.openings if o["axis"] == axis and abs(o["fixed"] - fixed) < 0.01]

    def wall_rects(self, cut=True, low=None):
        """Plan rectangles (x0, z0, x1, z1) of the walls, the openings left open.
        low=True gives only the walls that open-air rooms alone stand against, low=False the others."""
        t, out = self.d.t, []
        for w in self.walls:
            if low is not None and (w["h"] is None) != low:
                continue
            a, b = w["a"] - t / 2, w["b"] + t / 2
            for u0, u1 in (_cut(a, b, self.holes(w["axis"], w["fixed"])) if cut else [(a, b)]):
                out.append((u0, w["fixed"] - t / 2, u1, w["fixed"] + t / 2) if w["axis"] == "x"
                           else (w["fixed"] - t / 2, u0, w["fixed"] + t / 2, u1))
        return out

    def footprint(self, grow=None, rooms=None):
        grow = self.d.t / 2 if grow is None else grow
        return [(r["rect"][0] - grow, r["rect"][1] - grow, r["rect"][0] + r["rect"][2] + grow,
                 r["rect"][1] + r["rect"][3] + grow) for r in (self.inside if rooms is None else rooms)]

    def bounds(self):
        rects = self.footprint(0.0, self.rooms)
        if not rects:
            return None
        # A bay stands out of its room's rectangle: the floor reaches its outer side.
        rects += [tuple(RS.bounds(r)) for r in self.rooms for RS in [_shape(r)] if RS is not None]
        return (min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects))


class Design:
    """building.json, read once for every drawing."""

    def __init__(self, building):
        if not isinstance(building, dict) or not isinstance(building.get("floors"), dict):
            raise DrawingError("building.json has no floors")
        number_from_street(building)                    # named as the plan ACS keeps of it
        self.b = b = building
        self.meta = b.get("meta") if isinstance(b.get("meta"), dict) else {}
        self.appearance = facade_appearance(self.meta)
        self.industrial = str(self.meta.get("type", "residential")).lower() in RF.INDUSTRIAL
        t = _f(b.get("wall_t"))
        self.t = t if t and t > 0 else 0.15
        # The heights, slabs and roofs are the approved files' own (acs_storey_geometry, acs_roof).
        self.fh, self.wh = SG.storey_height(b), SG.clear_height(b)
        self.slab, self.slab_basis = SG.slab_thickness(b)
        floors = b["floors"]
        listed = [l for l in b.get("levels") or [] if isinstance(l, dict)]
        roofs = [l for l in listed if l.get("kind") == "roof"]
        listed = [l for l in listed if l.get("kind") != "roof"]
        if not listed:
            listed = [{"id": key, "index": i, "template": key} for i, key in enumerate(floors)]
        self.levels, drawn = [], {}
        for position, level in enumerate(sorted(listed, key=lambda l: _f(l.get("index"), 0.0))):
            template = level.get("template") if level.get("template") in floors else level.get("id")
            rooms = floors.get(template, {}).get("rooms") if isinstance(floors.get(template), dict) else None
            rooms = [r for r in rooms if _rect(r)] if isinstance(rooms, list) else []
            if not rooms:
                continue
            index = int(round(_f(level.get("index"), float(position))))
            elevation = _f(level.get("elevation"), index * self.fh)
            name = _text(storey_name(dict(level, index=index), listed))
            node = "L%d" % index if index >= 0 else "B%d" % -index
            if any(l["node"] == node for l in self.levels):
                continue
            self.levels.append({"id": str(level.get("id") or template), "index": index, "name": name,
                                "template": template, "elev": elevation, "elevation": elevation, "node": node})
            drawn[template] = rooms
        if not self.levels:
            raise DrawingError("building.json has no room with a rect to draw")
        self._raise(drawn, roofs)
        site = b.get("site") if isinstance(b.get("site"), dict) else {}
        self.site = site
        boxes = [self.floor(l).bounds() for l in self.levels]
        self.box = (min(v[0] for v in boxes), min(v[1] for v in boxes), max(v[2] for v in boxes), max(v[3] for v in boxes))
        w, dd = _f(site.get("w")), _f(site.get("d"))
        self.plot = (0.0, 0.0, w, dd) if w and dd and w > 0 and dd > 0 else None
        self.features = [f for f in site.get("features") or [] if isinstance(f, dict)]
        # Earlier edits saved gardens, paths and gates alongside "features".
        # Preserve the original records for other consumers of building.json.
        self.access = None
        self.stalls = drawn_stalls(site)
        if any(site.get(key) for key in ("garden", "paths", "gates")):
            self.features += site_features({key: site.get(key) for key in ("garden", "paths")}, self.industrial)
            self.features += [dict(g, kind="gate") for g in site.get("gates") or [] if isinstance(g, dict)]
        if self.plot and (site.get("boundary_wall") is False or
                          (site.get("boundary_wall") is True and site.get("boundary_wall_h") is not None)):
            # The checker, compiler and approval sheets already use this
            # contract. The drawing kit must make the exact same openings.
            self.access = access_layout(site)
            self.features = [dict(f, kind=f.get("kind") or f.get("role") or f.get("type"))
                             for f in self.features if f.get("kind") != "boundary_wall"]
        self.name = _text(self.meta.get("name") or self.meta.get("title") or self.meta.get("project") or "مشروع " + BRAND, 70)
        self.ground = min(0.0, min(l["elev"] for l in self.levels if l["index"] >= 0) if any(
            l["index"] >= 0 for l in self.levels) else 0.0) - 0.15
        # The yard the site states lower (a raised loading dock, a floor reached by steps).
        if self.site.get("ground_level_m") is not None:
            self.ground = min(self.ground, ground_level(self.site) or 0.0)

    def _raise(self, drawn, roofs):
        """``built``: the storeys as they are drawn, with the roof the plan states or, where it
        states none, the one ACS's approved files give it (acs_roof). ``levels`` are its storeys
        and ``roofs`` its roofs, lowest first."""
        b, floors = self.b, {}
        for template, rooms in drawn.items():        # a wall height that is no height is the building's
            floors[template] = {"rooms": [r if r.get("wall_h") is None or (_f(r["wall_h"]) or 0) > 0
                                          else {k: v for k, v in r.items() if k != "wall_h"} for r in rooms]}
        stated = []
        for level in roofs:
            rooms = (b["floors"].get(level.get("template")) or {}).get("rooms")
            rooms = [r for r in rooms if _rect(r)] if isinstance(rooms, list) else []
            if rooms and level.get("template") not in floors:
                floors[level["template"]] = {"rooms": rooms}
                stated.append(dict(level, elevation=_f(level.get("elevation"), (_f(level.get("index")) or 0.0) * self.fh)))
        self.built = ROOF.with_default_roof(ACCESS.one_doorway(dict(
            b, floors=floors, levels=self.levels + stated, floor_height=self.fh, wall_h=self.wh, wall_t=self.t,
            site=b.get("site") if isinstance(b.get("site"), dict) else {})))[0]
        self.levels = [l for l in self.built["levels"] if l.get("kind") != "roof"]
        self.roofs = sorted((l for l in self.built["levels"] if l.get("kind") == "roof"), key=lambda l: l["elevation"])
        self._floors = {l["node"]: Floor(self, self.built["floors"][l["template"]]["rooms"], index=l["index"],
                                         tops=SG.wall_heights(self.built, l)) for l in self.levels}
        self.parapet = max((top for roof in self.roofs[-1:] for *_, top in self.roof_walls(roof)), default=0.0)

    def floor(self, level):
        return self._floors[next(l["node"] for l in self.levels if l["template"] == level["template"]
                                 and l["index"] == level.get("index", l["index"]))]

    def _slab(self, level):
        """([(room, rect)], [opening]) of a storey's or a roof's slab, each (x, z, w, d): open over
        the stairs that climb to it and the lifts that pass it (acs_storey_geometry.plate)."""
        lower = [l for l in self.levels if l["elev"] < level["elevation"]]
        voids = []
        for _, layout in self.stairs(lower[-1]) if lower and level.get("kind") != "roof" else []:
            voids += [(v0, u0, v1 - v0, u1 - u0) if layout["along"] == "z" else (u0, v0, u1 - u0, v1 - v0)
                      for u0, u1, v0, v1 in stair_openings(layout)]
        voids += [rect for _, rect in SG.lift_shafts(self.built).get(id(level), [])]
        return SG.plate(self.built, level, voids)

    def plate(self, level):
        """The slab of a storey or a roof. A yard on the ground is paved with the site; over a
        basement it has its slab."""
        rects, holes = self._slab(level)
        if level.get("kind") != "roof" and level["index"] == 0:
            rects = [(r, rect) for r, rect in rects if id(r) not in self.floor(level).open_air or SG.over_a_storey(self.built, level, rect)]
        return Region(_boxed(rect for _, rect in rects), _boxed(holes))

    def yard_slab(self, level):
        """What closes the part of a basement that lies under the yard, level with the storey over
        it: the basement's rooms out to their walls, less that storey's slab and its openings."""
        rects, holes = self._slab(self.above(level))
        half, floor = SG.plate_outset(self.built), self.floor(level)
        under = [(x - half, z - half, w + 2 * half, dd + 2 * half) for r in floor.rooms if not SG.sky_over(level, r)
                 for x, z, w, dd in (r["rect"],)]
        return Region(_boxed(under), _boxed([rect for _, rect in rects] + holes))

    def roof_walls(self, level):
        """[(axis, fixed, a, b, height)]: the parapets of a roof, and the walls of a room on it."""
        lines = {}
        for r in self.built["floors"][level["template"]]["rooms"]:
            for edge in RF._wall_edges(r, self.industrial):
                axis, fixed, a, b = RF._line(edge, r["rect"])
                lines.setdefault((axis, round(fixed, 3), self.room_h(r)), []).append((a, b))
            for edge, start, end in parapet_spans(r):
                axis, fixed, a, _ = RF._line(edge, r["rect"])
                lines.setdefault((axis, round(fixed, 3), self.room_h(r)), []).append((a + start, a + end))
        return [(axis, fixed, a, b, height) for (axis, fixed, height), spans in sorted(lines.items())
                for a, b in _merge(spans)]

    def roof_name(self, level):
        """«السطح», or whose roof a lower one is: the highest storey under it."""
        if level is self.roofs[-1]:
            return "السطح"
        decks = [r["rect"] for r in self.built["floors"][level["template"]]["rooms"]]
        under = [l for l in self.levels if l["elev"] < level["elevation"] - 0.3
                 and any(_overlap(deck, r["rect"]) > 0 for deck in decks for r in self.floor(l).inside)]
        return "سطح " + under[-1]["name"] if under else "السطح"

    def room_h(self, room):
        h = _f(room.get("wall_h"))
        return h if h and h > 0 else self.wh

    def wall_h(self, wall, level):
        """A wall piece's height: its rooms', or a guard where only open-air rooms stand."""
        if wall["h"] is not None:
            return wall["h"]
        return min(GUARD_H, self.wh) if level["index"] > 0 else 0.0

    def above(self, level):
        later = [l for l in self.levels if l["index"] > level["index"]]
        return min(later, key=lambda l: l["index"]) if later else None

    def rise(self, level):
        upper = self.above(level)
        return upper["elev"] - level["elev"] if upper and upper["elev"] > level["elev"] + 0.5 else self.fh

    def top(self):
        """The level of the building's highest roof, metres."""
        return max([l["elevation"] for l in self.roofs] or [self.levels[-1]["elev"] + self.fh])

    def north_deg(self):
        """Degrees clockwise from the top of the plan to north (acs_geometry_contract.plan_north_deg)."""
        source = self.meta.get("acs_plan_source")
        north = source.get("north") if isinstance(source, dict) else None
        if north == "arrow":
            north = self.meta.get("north_read")
        return PLAN_NORTH_DEG.get(north, 0) if isinstance(north, str) else 0

    def street_level(self):
        """The storey at the street (acs_storey_names.street_index)."""
        at = street_index(self.levels)
        return next(level for level in self.levels if level["index"] == at)

    def streets(self):
        """The plot sides a street runs along, as stated: ["N", ...]."""
        return street_sides(self.site)

    def street_width(self, edge):
        """The stated width of the street on one side, or None."""
        return street_width(self.site, edge)

    def setbacks(self):
        value = self.site.get("setbacks_m") if isinstance(self.site.get("setbacks_m"), dict) else self.site.get("setbacks")
        return {e: _f(value.get(e)) for e in EDGES if _f(value.get(e))} if isinstance(value, dict) else {}

    # ── stairs ──
    def stairs(self, level):
        """The stair rooms of a level that climb to the next (acs_core_align.joined), with their layout."""
        upper = self.above(level)
        if upper is None:
            return []
        out = []
        for r in self.floor(level).rooms:
            if not GC.stair_room(r):
                continue
            if upper["template"] in joined(self.b, level["template"], r):
                rise = self.rise(level)
                own = ACCESS.stair_as_drawn(self.built, r)        # its door may be written in the hall
                risers = RF.drawn_risers(self.b, own, rise, self.floor(level).clear.get(id(r)))
                out.append((r, stair_layout(self, own, rise, risers)))
        return out

    def main_entrance(self):
        """(level, opening, outward (dx, dz)) of the main entrance door, on the storey the review says people
        come into (acs_residential_access.entered_index), or None."""
        level = ACCESS.street_level(self.levels, self.b)
        floor, best = self.floor(level), None
        for o in floor.openings:
            if o["kind"] == "window" or o["item"].get("dock"):
                continue                          # goods come in by a dock, not people
            mid = o["c"]
            sides = [floor.room_at(mid, o["fixed"] + s) if o["axis"] == "x" else floor.room_at(o["fixed"] + s, mid)
                     for s in (-0.3, 0.3)]
            inside = [s is not None and id(s) not in floor.open_air for s in sides]
            if inside[0] == inside[1]:
                continue                          # between two rooms, or between two yards
            outward = -1.0 if inside[1] else 1.0
            room = sides[1] if inside[1] else sides[0]
            role = RF._role(room)
            score = (2.0 if o["item"].get("main") else 0.0) + (1.5 if role in ("entrance", "lobby", "reception", "foyer")
                                                               else 0.0) + min(o["w"], 3.0) / 10
            if best is None or score > best[0]:
                best = (score, o, (0.0, outward) if o["axis"] == "x" else (outward, 0.0))
        return (level, best[1], best[2]) if best else None


def _overlap(a, b):
    """The share of rect a that rect b covers."""
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    d = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0.0, w) * max(0.0, d) / (a[2] * a[3]) if w > 0 and d > 0 else 0.0


def stair_layout(design, room, rise, risers=None):
    """A stair that fits its room's clear rectangle: two flights and a landing
    where the room is wide enough for them, else one straight flight, of the
    risers ACS's sheets draw (acs_report_facts.drawn_risers, unless ``risers``).

    {"along": "x"|"z", "flights": [{"v0", "v1", "steps": [(u0, u1, top)]}],
     "landing": (u0, u1, top) or None, "risers", "up": (u from, u to, v)}
    u runs along the flights, v across them; heights are above the floor."""
    x, z, w, d = room["rect"]
    t = design.t
    cx0, cx1, cz0, cz1 = x + t / 2, x + w - t / 2, z + t / 2, z + d - t / 2
    stated = room.get("stair") if isinstance(room.get("stair"), dict) else {}
    run = str(stated.get("run") or "").upper()
    along = "z" if (cz1 - cz0) >= (cx1 - cx0) else "x"
    if run and set(run) & set("EW") and not set(run) & set("NS"):
        along = "x"
    elif run and set(run) & set("NS") and not set(run) & set("EW"):
        along = "z"
    (u0, u1), (v0, v1) = ((cz0, cz1), (cx0, cx1)) if along == "z" else ((cx0, cx1), (cz0, cz1))
    length, breadth = u1 - u0, v1 - v0
    # Round 5 (2026-12-07): counted round(rise / 0.17) here, so a 3.3 m storey had
    # 19 risers of 0.174 m on these sheets and 20 of 0.165 m on ACS's.
    if risers is None:
        risers = RF.drawn_risers(design.b, room, rise)
    each = rise / risers
    # The flights start at the end the stair's door is on.
    start_low = True
    for door in room.get("doors") if isinstance(room.get("doors"), list) else []:
        if not isinstance(door, dict) or door.get("edge") not in EDGES:
            continue
        low, high = ("N", "S") if along == "z" else ("W", "E")
        if door["edge"] in (low, high):
            start_low = door["edge"] == low
        else:
            offset = _f(door.get("offset"), length / 2)
            start_low = offset <= (z + d / 2 - z if along == "z" else x + w / 2 - x)
        break
    sign = 1.0 if start_low else -1.0
    near, far = (u0, u1) if start_low else (u1, u0)
    tread = _f(stated.get("tread"), _f(stated.get("tread_m"), 0.28))
    tread = tread if 0.2 <= tread <= 0.4 else 0.28
    if breadth >= 1.7 and length >= 2.2:
        width = _f(stated.get("flight_w"), _f(stated.get("flight_width"), 0.0)) or breadth / 2
        width = max(0.6, min(width, breadth / 2))
        first = (risers + 1) // 2
        second = risers - first
        landing = _f(stated.get("landing_d"), _f(stated.get("landing"), 0.0)) or width
        landing = max(0.8, min(landing, length - 1.0))
        room_for = length - landing
        tread = min(tread, room_for / max(1, first - 1)) if first > 1 else tread
        edge = far - sign * landing                               # where the landing begins
        begin = edge - sign * (first - 1) * tread
        one = [(begin + sign * i * tread, begin + sign * (i + 1) * tread, (i + 1) * each) for i in range(first - 1)]
        two = [(edge - sign * i * tread, edge - sign * (i + 1) * tread, (first + i + 1) * each) for i in range(second - 1)]
        return {"along": along, "risers": risers, "each": each,
                "flights": [{"v0": v0, "v1": v0 + width, "steps": one, "from": 0.0},
                            {"v0": v1 - width, "v1": v1, "steps": two, "from": first * each}],
                "landing": (min(edge, far), max(edge, far), first * each),
                "up": (begin, edge, v0 + width / 2), "room": (u0, u1, v0, v1)}
    tread = min(tread, length / max(1, risers - 1))
    begin = near + sign * max(0.0, (length - (risers - 1) * tread)) / 2
    steps = [(begin + sign * i * tread, begin + sign * (i + 1) * tread, (i + 1) * each) for i in range(risers - 1)]
    return {"along": along, "risers": risers, "each": each, "flights": [{"v0": v0, "v1": v1, "steps": steps, "from": 0.0}],
            "landing": None, "up": (begin, begin + sign * (risers - 1) * tread, (v0 + v1) / 2), "room": (u0, u1, v0, v1)}


def stair_openings(layout):
    """The openings a stair needs in the slab of the storey it climbs to, as
    (u0, u1, v0, v1): over each flight, over its landing and over the well between
    two flights. The slab beyond the last tread stays: the floor the stair arrives
    on (owner 2026-12-10, his tour: «ما اقدر ادخل الدور الاول مافيه مسار»; the whole
    stair room was open, 1.26 m below the top tread). ACS's approved 3D opens its
    plate over the flights and the half landing too (acs_plan_ifc_elements.stair_void)."""
    boxes, spans = [], []
    for flight in layout["flights"]:
        ends = [u for u0, u1, _ in flight["steps"] for u in (u0, u1)]
        if ends:
            boxes.append((min(ends), max(ends), flight["v0"], flight["v1"]))
            spans += ends
    if layout["landing"]:
        u0, u1, _ = layout["landing"]
        boxes.append((u0, u1, layout["room"][2], layout["room"][3]))
    flights = layout["flights"]
    if len(flights) == 2 and spans and flights[1]["v0"] - flights[0]["v1"] > 1e-6:
        boxes.append((min(spans), max(spans), flights[0]["v1"], flights[1]["v0"]))
    return boxes or [layout["room"]]


def plan_point(layout, u, v):
    """(x, z) of a stair's (u, v)."""
    return (v, u) if layout["along"] == "z" else (u, v)


def section_cuts(design, stated=()):
    """Up to two cuts [{"line": "x"|"z", "at": m, "letter"}]: "z" cuts along the
    line z = at (the sheet's horizontal is x, seen from the south), "x" along
    x = at (horizontal is z, seen from the west). The first passes through the
    stair, along its flights; the second crosses it through the largest room."""
    cuts = [{"line": line, "at": at} for line, at in stated if line in ("x", "z") and _f(at) is not None][:2]
    explicit = len(cuts)
    ground = design.street_level()
    floor = design.floor(ground)
    if not cuts:
        stairs = [s for level in design.levels for s in design.stairs(level)]
        if stairs:
            room, layout = stairs[0]
            flight = layout["flights"][0]
            cuts.append({"line": "x" if layout["along"] == "z" else "z", "at": (flight["v0"] + flight["v1"]) / 2})
    if len(cuts) < 2:
        rooms = sorted(floor.inside or floor.rooms, key=lambda r: -r["rect"][2] * r["rect"][3])
        big = next((r for r in rooms if not GC.stair_room(r)), rooms[0])
        x, z, w, d = big["rect"]
        want = ("z" if cuts[0]["line"] == "x" else "x") if cuts else (
            "z" if design.box[2] - design.box[0] >= design.box[3] - design.box[1] else "x")
        cuts.append({"line": want, "at": z + d / 2 if want == "z" else x + w / 2})
        if len(cuts) < 2:
            other = "x" if want == "z" else "z"
            cuts.append({"line": other, "at": x + w / 2 if other == "x" else z + d / 2})
    # Keep a requested cut and the primary stair cut. For an automatic second
    # cut, prefer a line that actually crosses conceptual support columns.
    # A section otherwise can make a covered terrace appear to float.
    columns = [box for level in design.levels for box in floor_columns(design, level)]
    if explicit < 2 and columns:
        cut = cuts[-1]
        across = 1 if cut["line"] == "z" else 0
        axis = "x" if cut["line"] == "z" else "z"
        edges = {fixed for level in design.levels for a, fixed in design.floor(level).lines if a == axis}
        spans = [(box[across], box[across] + box[across + 2]) for box in columns]
        def hits(value):
            return sum(a + TOL < value < b - TOL for a, b in spans)
        centres = [(a + b) / 2 for a, b in spans]
        candidates = [c for c in centres if all(abs(c - e) > design.t / 2 + 0.05 for e in edges)]
        if candidates and not hits(cut["at"]):
            cut["at"] = max(candidates, key=lambda c: (hits(c), -abs(c - cut["at"])))
    for cut, letter in zip(cuts, SECTION_LETTERS):
        cut["letter"] = letter
        axis = "x" if cut["line"] == "z" else "z"       # wall lines that run beside the cut
        taken = sorted({fixed for level in design.levels for (a, fixed) in design.floor(level).lines if a == axis})
        for shift in (0.0, 0.3, -0.3, 0.6, -0.6, 0.9, -0.9):
            if all(abs(cut["at"] + shift - fixed) > design.t / 2 + 0.05 for fixed in taken):
                cut["at"] = round(cut["at"] + shift, 3)
                break
    return cuts


# ── sheets (page millimetres) ────────────────────────────────────────────────
INK, GREY, LIGHT, BLUE, RED, POCHE = "#1c1c1c", "#6f6f6f", "#b5b5b5", "#2a6f97", "#a01818", "#3a3a3a"
DASH, DOTDASH = (0, (4, 3)), (0, (9, 2.5, 1.5, 2.5))
FILLS = {"walk": "#f5f2ea", "wet": "#e6f0f5", "air": "#edf4e3", "core": "#ebebeb", "room": "#ffffff", "zone": "#fbfaf6"}
_WIDTHS = {}


def _pt(cap_mm):
    """The font size, in points, of text whose capitals are cap_mm high."""
    return cap_mm / 0.72 / 0.3528


def _lw(mm):
    return mm / 0.3528


def text_width(text, cap, bold=False):
    """The drawn width of ``text`` in millimetres at a capital height."""
    if not text or not text.strip():
        return 0.0
    if (text, bold) not in _WIDTHS:
        import acs_drawing_text
        from matplotlib.font_manager import FontProperties
        from matplotlib.textpath import TextPath
        try:
            font = FontProperties(family=acs_drawing_text.FONT_FAMILY, weight="bold" if bold else "normal")
            box = TextPath((0, 0), acs_drawing_text.ar(text), size=100, prop=font).get_extents()
            _WIDTHS[(text, bold)] = max(0.0, box.width) / 100.0
        except Exception:                       # a glyph the font lacks: a safe estimate
            _WIDTHS[(text, bold)] = 0.66 * len(text)
    return _WIDTHS[(text, bold)] * _pt(cap) * 0.3528


def wrap(text, cap, width, bold=False):
    lines = []
    for word in text.split():
        if lines and text_width(lines[-1] + " " + word, cap, bold) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines


def level_text(value):
    return "±0.00" if abs(value) < 0.005 else "%+.2f" % value


class Sheet:
    """One A3 sheet. Everything is drawn in page millimetres; P() places a model point."""

    def __init__(self, design, title, number, north=True):
        import acs_drawing_text
        acs_drawing_text.install()
        from matplotlib.figure import Figure
        self.d, self.title, self.number, self.north = design, title, number, north
        self.fig = Figure(figsize=(PAGE_MM[0] / 25.4, PAGE_MM[1] / 25.4))
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, PAGE_MM[0])
        self.ax.set_ylim(0, PAGE_MM[1])
        self.ax.axis("off")
        self.area = (FRAME_MM[0] + 4, FRAME_MM[1] + 4, FRAME_MM[2] - STRIP_MM - 4, FRAME_MM[3] - 4)
        self.scale, self.k, self.ox, self.oy, self.sy = None, 1.0, 0.0, 0.0, 1.0
        self.key, self.notes = [], []

    def fit(self, box, pad=(4, 4, 4, 4), plan=True):
        """Choose the scale for the model box (u0, v0, u1, v1) and centre it in
        the drawing area less ``pad`` millimetres (left, bottom, right, top)."""
        ax0, ay0, ax1, ay1 = self.area
        w, h = box[2] - box[0], box[3] - box[1]
        room_w, room_h = ax1 - ax0 - pad[0] - pad[2], ay1 - ay0 - pad[1] - pad[3]
        self.scale = next((s for s in SCALES if w * 1000 / s <= room_w and h * 1000 / s <= room_h), SCALES[-1])
        self.k = 1000.0 / self.scale
        self.ox = ax0 + pad[0] + (room_w - w * self.k) / 2 - box[0] * self.k
        if plan:                                  # z grows down the page: north is up
            self.oy, self.sy = ay0 + pad[1] + (room_h - h * self.k) / 2 + box[3] * self.k, -1.0
        else:                                     # a section: heights grow up
            self.oy, self.sy = ay0 + pad[1] + (room_h - h * self.k) / 2 - box[1] * self.k, 1.0

    def P(self, u, v):
        return (self.ox + u * self.k, self.oy + self.sy * v * self.k)

    def line(self, points, lw=0.25, color=INK, ls="-", z=3):
        xs, ys = zip(*points)
        self.ax.plot(xs, ys, color=color, lw=_lw(lw), ls=ls, zorder=z, solid_capstyle="butt",
                     solid_joinstyle="miter", dash_capstyle="butt")

    def poly(self, points, fill="none", edge=INK, lw=0.18, z=2, hatch=None, ls="-"):
        from matplotlib.patches import Polygon
        self.ax.add_patch(Polygon(list(points), closed=True, facecolor=fill, edgecolor=edge, lw=_lw(lw), zorder=z,
                                  hatch=hatch, ls=ls, joinstyle="miter"))

    def box(self, u0, v0, u1, v1, **style):
        self.poly([self.P(u0, v0), self.P(u1, v0), self.P(u1, v1), self.P(u0, v1)], **style)

    def loops(self, loops, fill, edge=None, lw=0.18, z=4):
        from matplotlib.patches import PathPatch
        from matplotlib.path import Path
        verts, codes = [], []
        for loop in loops:
            verts += list(loop) + [loop[0]]
            codes += [Path.MOVETO] + [Path.LINETO] * (len(loop) - 1) + [Path.CLOSEPOLY]
        if verts:
            self.ax.add_patch(PathPatch(Path(verts, codes), facecolor=fill, edgecolor=edge or fill, lw=_lw(lw),
                                        zorder=z, joinstyle="miter"))

    def text(self, x, y, value, cap=2.5, ha="center", va="center", color=INK, rot=0, bold=False, z=7, back=False):
        self.ax.text(x, y, value, fontsize=_pt(cap), ha=ha, va=va, color=color, rotation=rot, zorder=z,
                     fontweight="bold" if bold else "normal",
                     bbox={"boxstyle": "square,pad=0.12", "fc": "white", "ec": "none", "alpha": 0.86} if back else None)

    def arrow(self, start, end, lw=0.2, color=INK, z=5):
        self.ax.annotate("", xy=end, xytext=start, zorder=z,
                         arrowprops={"arrowstyle": "-|>", "lw": _lw(lw), "color": color, "shrinkA": 0, "shrinkB": 0,
                                     "mutation_scale": 7})

    def dimension(self, p0, p1, offset, value, cap=2.0):
        """A dimension between two page points, its line ``offset`` mm to the left of p0 -> p1."""
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        n = math.hypot(dx, dy)
        if n < 1e-6:
            return
        ux, uy = dx / n, dy / n
        nx, ny = -uy, ux
        side = 1.0 if offset >= 0 else -1.0
        a, b = (p0[0] + nx * offset, p0[1] + ny * offset), (p1[0] + nx * offset, p1[1] + ny * offset)
        self.line([a, b], lw=0.13, z=6)
        for p, q in ((p0, a), (p1, b)):
            self.line([(p[0] + nx * side * 1.2, p[1] + ny * side * 1.2), (q[0] + nx * side * 1.4, q[1] + ny * side * 1.4)],
                      lw=0.13, z=6)
            self.line([(q[0] - (ux + nx) * 0.9, q[1] - (uy + ny) * 0.9), (q[0] + (ux + nx) * 0.9, q[1] + (uy + ny) * 0.9)],
                      lw=0.35, z=6)
        angle = math.degrees(math.atan2(dy, dx))
        angle = angle - 180 if angle > 90 else angle + 180 if angle <= -90 else angle
        up = 1.0 if (ny > 1e-6 or (abs(ny) <= 1e-6 and nx < 0)) else -1.0      # above the line, or to its left
        mid = ((a[0] + b[0]) / 2 + nx * up * 1.9, (a[1] + b[1]) / 2 + ny * up * 1.9)
        # on a white ground: a section line or an outline under the number breaks there
        self.text(mid[0], mid[1], value, cap=cap, rot=angle, z=7, back=True)

    def chain(self, points, offset, labels, cap=2.0):
        """A string of dimensions along page points on one straight line: the line ``offset``
        mm to the left of first -> last, a tick and an extension line at every point, and
        labels[i] written between points i and i + 1 where it fits."""
        p0, p1 = points[0], points[-1]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        n = math.hypot(dx, dy)
        if n < 1e-6:
            return
        ux, uy = dx / n, dy / n
        nx, ny = -uy, ux
        side = 1.0 if offset >= 0 else -1.0
        shift = lambda p: (p[0] + nx * offset, p[1] + ny * offset)  # noqa: E731
        self.line([shift(p0), shift(p1)], lw=0.13, z=6)
        for p in points:
            q = shift(p)
            self.line([(p[0] + nx * side * 1.2, p[1] + ny * side * 1.2), (q[0] + nx * side * 1.4, q[1] + ny * side * 1.4)],
                      lw=0.13, z=6)
            self.line([(q[0] - (ux + nx) * 0.9, q[1] - (uy + ny) * 0.9), (q[0] + (ux + nx) * 0.9, q[1] + (uy + ny) * 0.9)],
                      lw=0.35, z=6)
        angle = math.degrees(math.atan2(dy, dx))
        angle = angle - 180 if angle > 90 else angle + 180 if angle <= -90 else angle
        up = 1.0 if (ny > 1e-6 or (abs(ny) <= 1e-6 and nx < 0)) else -1.0
        for i, value in sorted(labels.items()):
            a, b = shift(points[i]), shift(points[i + 1])
            room = math.hypot(b[0] - a[0], b[1] - a[1]) - 1.0
            for size in (cap, 1.6):
                if text_width(value, size) <= room:
                    lift = 1.9 if size >= cap else 1.6
                    self.text((a[0] + b[0]) / 2 + nx * up * lift, (a[1] + b[1]) / 2 + ny * up * lift, value, cap=size,
                              rot=angle, z=7, back=True)
                    break

    def finish(self):
        """The frame and the title strip: project, sheet, scale, north, scale bar, key and stamp."""
        d = self.d
        x0, y0, x1, y1 = FRAME_MM
        sx = x1 - STRIP_MM
        left, right, cx, wide = sx + 3.5, x1 - 3.5, sx + STRIP_MM / 2, STRIP_MM - 8
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], lw=0.5, z=9)
        self.line([(sx, y0), (sx, y1)], lw=0.35, z=9)
        rule = lambda at: self.line([(sx, at), (x1, at)], lw=0.18, z=9)  # noqa: E731
        y = y1 - 5.5
        self.text(cx, y, BRAND_AR, cap=1.9, color=GREY)
        y -= 6.5
        for line in wrap(d.name, 2.7, wide, True)[:3]:
            self.text(cx, y, line, cap=2.7, bold=True)
            y -= 5.0
        rule(y + 1.2)
        y -= 4.6
        for line in wrap(self.title, 3.3, wide, True)[:2]:
            self.text(cx, y, line, cap=3.3, bold=True)
            y -= 6.0
        self.text(right, y, "المقياس 1:%d" % self.scale if self.scale else "بلا مقياس", cap=2.2, ha="right")
        self.text(left, y, "لوحة " + self.number, cap=2.2, ha="left")
        y -= 3.6
        rule(y)
        if self.scale:
            if self.north:
                centre, radius, turn = (left + 9.5, y - 13.0), 7.5, math.radians(d.north_deg())
                dx, dy = math.sin(turn), math.cos(turn)
                from matplotlib.patches import Circle
                self.ax.add_patch(Circle(centre, radius, facecolor="none", edgecolor=INK, lw=_lw(0.25), zorder=9))
                tip = (centre[0] + dx * radius, centre[1] + dy * radius)
                foot = (centre[0] - dx * radius * 0.55, centre[1] - dy * radius * 0.55)
                self.poly([tip, (foot[0] - dy * radius * 0.45, foot[1] + dx * radius * 0.45),
                           (centre[0] - dx * radius * 0.2, centre[1] - dy * radius * 0.2),
                           (foot[0] + dy * radius * 0.45, foot[1] - dx * radius * 0.45)], fill=INK, lw=0.13, z=9)
                self.text(centre[0] + dx * (radius + 3.0), centre[1] + dy * (radius + 3.0), "ش", cap=2.6, bold=True)
            room = right - (left + 26.0 if self.north else left) - 4.0
            length = max((v for v in (0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000) if v * self.k <= room), default=0.5)
            bx, by, parts = right - length * self.k, y - 14.5, 4 if str(length)[0] == "2" else 5
            for i in range(parts):
                u0, u1 = bx + length * self.k * i / parts, bx + length * self.k * (i + 1) / parts
                self.poly([(u0, by), (u1, by), (u1, by + 1.6), (u0, by + 1.6)], fill=INK if i % 2 == 0 else "white",
                          lw=0.18, z=9)
            self.text(bx, by - 2.6, "0", cap=1.8)
            self.text(right, by - 2.6, ("%g م" % length), cap=1.8, ha="right")
            self.text((bx + right) / 2, by + 5.0, "مقياس الرسم", cap=1.8, color=GREY)
            y -= 27.0
            rule(y)
        y -= 4.2
        for note in self.notes:
            for line in wrap(note, 1.8, wide):
                self.text(right, y, line, cap=1.8, ha="right", color=GREY)
                y -= 3.5
            y -= 0.8
        stamp_top = y0 + 27.0
        if self.key:
            rule(y + 1.0)
            y -= 4.2
            self.text(cx, y, "الفراغات المرقّمة على المخطط", cap=2.0, bold=True)
            y -= 4.6
            self._room_key(left, right, y, stamp_top)
        rule(stamp_top)
        y = stamp_top - 5.0
        for line in wrap(STAMP_AR, 2.25, wide, True):
            self.text(cx, y, line, cap=2.25, bold=True, color=RED)
            y -= 4.6
        self.text(cx, y0 + 3.4, STAMP_EN, cap=1.55, color=RED)

    def _room_key(self, left, right, y, bottom):
        """Keep each room name in reading order. A cropped suffix can be the
        only difference between two rooms and is missing from the PDF check."""
        width, height = right - left, y - bottom - 3.0
        # Reserve the measured width of both values *before* wrapping names.
        # Prefer large type; compact rows only if the title strip needs it.
        for cap in (2.1, 1.9, 1.7, 1.5, 1.35):
            step = cap * 1.9
            num = max(6.0, text_width(str(len(self.key)), cap, True) + 2.0)
            area = max(12.0, max(text_width(r[3], cap) for r in self.key) + 2.0)
            size = max(15.0, max(text_width(r[2], cap) for r in self.key) + 2.0)
            factor = min(1.0, (width - num - 12.0) / (area + size))
            if factor < 1.0 and cap > 1.35:
                continue
            room = width - num - factor * (area + size)
            rows = [wrap(r[1], cap, room) or [""] for r in self.key]
            if sum(map(len, rows)) * step <= height:
                break
        # Extra leading differentiates a wrapped name from the next entry.
        space = max(0.0, min(1.5, (height - sum(map(len, rows)) * step) / len(rows)))
        for i, ((number, _, clear, net), lines) in enumerate(zip(self.key, rows)):
            if y - len(lines) * step < bottom + 3.0 - 1e-6:
                self.text((left + right) / 2, y, "و%d فراغًا آخر في التقرير" % (len(rows) - i), cap=cap, color=GREY)
                break
            self.text(right, y, str(number), cap=cap, ha="right", bold=True, color=RED)
            for j, label in enumerate(lines):
                # A single unbroken token may not wrap at a word boundary.
                fit = min(cap, cap * room / max(0.1, text_width(label, cap)))
                self.text(right - num, y - j * step, label, cap=fit, ha="right")
            self.text(left + area * factor, y, clear, cap=cap * factor, ha="left")
            self.text(left, y, net, cap=cap * factor, ha="left")
            y -= len(lines) * step + space

    def png(self, path):
        self.fig.savefig(path, dpi=PNG_WIDTH_PX / (PAGE_MM[0] / 25.4))


def _room_surface(room):
    """A measured wall-free pool or deck. A room name may mention a different space."""
    if room.get("walls") not in ("none", []) or room.get("bays") or room.get("chamfers"):
        return None
    role = str(room.get("role") or "").strip().lower().replace("-", "_").replace(" ", "_")
    return {"pool": "pool", "swimming_pool": "pool", "deck": "deck",
            "pool_deck": "deck"}.get(role)


def room_fill(floor, room, at_grade=True):
    role = RF._role(room)
    surface = _room_surface(room)
    if surface and at_grade:
        return SITE_STYLE[surface][0]
    if id(room) in floor.open_air:
        return FILLS["air"]
    if core_kind(room):              # by whole words: «production» holds «duct» and is no shaft
        return FILLS["core"]
    if any(word in role for word in WET_ROLES):
        return FILLS["wet"]
    if any(word in role for word in WALK_ROLES):
        return FILLS["walk"]
    return FILLS["zone"] if not RF._wall_edges(room, floor.d.industrial) else FILLS["room"]


def room_name(room):
    return _text(room.get("name") or room.get("role") or room.get("id") or "فراغ", 48)


def _label_fits(lines, caps, width, height):
    """True when a label's lines fit a box; its first line is bold when it has more than one."""
    bold = [len(lines) > 1 and (i == 0 or (i == 1 and caps[1] == caps[0])) for i in range(len(lines))]
    return (max(text_width(line, cap, b) for line, cap, b in zip(lines, caps, bold)) <= width
            and sum(cap * 1.75 for cap in caps) <= height)


def free_boxes(box, obstacles, least=0.35):
    """The largest rectangles (x0, z0, x1, z1) of ``box`` that no obstacle covers,
    widest first; none narrower than ``least`` metres."""
    out = [box]
    for o in obstacles:
        pieces = []
        for r in out:
            if o[0] >= r[2] - TOL or o[2] <= r[0] + TOL or o[1] >= r[3] - TOL or o[3] <= r[1] + TOL:
                pieces.append(r)
                continue
            for piece in ((r[0], r[1], o[0], r[3]), (o[2], r[1], r[2], r[3]), (r[0], r[1], r[2], o[1]),
                          (r[0], o[3], r[2], r[3])):
                if piece[2] - piece[0] >= least and piece[3] - piece[1] >= least:
                    pieces.append(piece)
        out = [r for i, r in enumerate(pieces)
               if not any(j != i and s[0] <= r[0] + TOL and s[1] <= r[1] + TOL and s[2] >= r[2] - TOL
                          and s[3] >= r[3] - TOL and (s != r or j < i) for j, s in enumerate(pieces))]
    return sorted(out, key=lambda r: -(r[2] - r[0]) * (r[3] - r[1]))


def swing_boxes(floor):
    """Plan rectangles (x0, z0, x1, z1) that the leaves of the floor's hinged doors sweep."""
    t, out = floor.d.t, []
    for o in floor.openings:
        for hinge, along, radius, into in door_leaves(o):
            u0, u1 = sorted((hinge, hinge + along * radius))
            w0, w1 = sorted((o["fixed"] + into * t / 2, o["fixed"] + into * (t / 2 + radius)))
            out.append((u0, w0, u1, w1) if o["axis"] == "x" else (w0, u0, w1, u1))
    return out


def net_area(floor, room):
    """A room's net area: its clear rectangle, with what its bays add and its
    chamfers take away (acs_room_shape.area_parts at the exterior wall)."""
    clear_w, clear_d = floor.clear[id(room)]
    RS = _shape(room)
    parts = RS.area_parts(room, RS.wall_t_of(floor.d.b, room), clear_w * clear_d) if RS else None
    return parts["total"] if parts else clear_w * clear_d


def label_room(sheet, floor, room, short=False, swings=()):
    """A room's name, clear size and net area inside it, as large as fits; a
    number and a row of the sheet's key where nothing readable fits. The label
    stands inside the room's clear size and, where it can, clear of the door
    swings; where it cannot, it is written on a white ground over them."""
    x, z, w, d = room["rect"]
    clear_w, clear_d = floor.clear[id(room)]
    # The DXF's shortened identifier must not truncate a PDF room label.
    name = _text(room.get("name"), 120) or room_name(room)
    size, area = "%s × %s" % (_m(clear_w), _m(clear_d)), "%.1f م²" % net_area(floor, room)
    inset_w, inset_d = max(0.0, (w - clear_w) / 2), max(0.0, (d - clear_d) / 2)
    full = (x + inset_w, z + inset_d, x + w - inset_w, z + d - inset_d)
    blocked = [b for b in swings if b[0] < full[2] - TOL and b[2] > full[0] + TOL and b[1] < full[3] - TOL
               and b[3] > full[1] + TOL]
    free = free_boxes(full, blocked) if blocked else [full]
    words = name.split()
    halves = [" ".join(words[:(len(words) + 1) // 2]), " ".join(words[(len(words) + 1) // 2:])] if len(words) > 1 else None
    back = GC.stair_room(room) or bool(room.get("racks") or room.get("furniture"))

    def place(lines, caps, turned, box, ground):
        centre = sheet.P((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        total = sum(cap * 1.75 for cap in caps)
        at = total / 2
        for i, (line, cap) in enumerate(zip(lines, caps)):
            at -= cap * 1.75 / 2
            point = (centre[0] - at, centre[1]) if turned else (centre[0], centre[1] + at)
            named = len(lines) > 1 and (i == 0 or (i == 1 and caps[1] == caps[0]))
            sheet.text(point[0], point[1], line, cap=cap, rot=90 if turned else 0, bold=named,
                       color=INK if named or len(lines) == 1 else GREY, back=ground)
            at -= cap * 1.75 / 2

    def options(cap):
        sub = max(1.05, cap * 0.8)
        out = [([name], [cap])] if short else [([name, size, area], [cap, sub, sub])]
        if halves and not short:
            out.append((halves + [size, area], [cap, cap, sub, sub]))
        if cap <= 1.4 and not short:
            out += [([name, area], [cap, sub]), ([name], [cap])]
        if halves and short:
            out.append((halves, [cap, cap]))
        return out

    tries = [(free, back)] + ([([full], True)] if blocked else [])
    # Prefer a clear part of the room to masking a table or seat with its name.
    # Bound the rectangle search for dense layouts and keep the door-only fallback.
    obstacles = [(a, b, a + w, b + depth) for key in ("furniture", "objects", "stations", "racks")
                 for _, (a, b, w, depth) in item_boxes(floor, room, key)]
    if obstacles and len(obstacles) + len(blocked) <= 48:
        tries.insert(0, (free_boxes(full, blocked + obstacles), False))
    for caps_tried in ((2.6, 2.3, 2.0, 1.8, 1.6), (1.4, 1.25, 1.1)):   # readable sizes first, wherever they fit
        for boxes, ground in tries:
            for cap in caps_tried:
                for lines, caps in options(cap):
                    for box in boxes:
                        page_w, page_d = (box[2] - box[0]) * sheet.k - 1.0, (box[3] - box[1]) * sheet.k - 1.0
                        if _label_fits(lines, caps, page_w, page_d):
                            return place(lines, caps, False, box, ground)
                        if _label_fits(lines, caps, page_d, page_w):
                            return place(lines, caps, True, box, ground)
    centre = sheet.P((full[0] + full[2]) / 2, (full[1] + full[3]) / 2)
    page_w, page_d = (full[2] - full[0]) * sheet.k, (full[3] - full[1]) * sheet.k
    number = len(sheet.key) + 1
    sheet.key.append((number, name, size, area))
    cap = next((c for c in (2.25, 1.9, 1.5) if page_d >= 2.1 * c
                and page_w >= text_width(str(number), c, True) + 1.5), 1.1)
    sheet.text(centre[0], centre[1], str(number), cap=cap, bold=True, color=RED, back=bool(blocked or obstacles))


def door_into(o):
    """+1 or -1: the side of the wall line a door's leaf swings to (acs_storey_geometry.door_swings)."""
    return o["swing"]["side"] if o.get("swing") else SG.INTO[o["edge"]]


def door_leaves(o):
    """A hinged door's leaves as (hinge, along, radius, into); none for any other opening."""
    return [(hinge, 1.0 if latch > hinge else -1.0, abs(latch - hinge), door_into(o))
            for hinge, latch in (o.get("swing") or {}).get("leaves", ())]


def opening_symbol(sheet, o):
    """A door's leaf and swing, a window's glass line, an open passage's threshold."""
    t = sheet.d.t
    a, b = o["a"], o["b"]

    def at(u, off):
        return sheet.P(u, o["fixed"] + off) if o["axis"] == "x" else sheet.P(o["fixed"] + off, u)

    if o["kind"] == "window":
        sheet.poly([at(a, -t / 2), at(b, -t / 2), at(b, t / 2), at(a, t / 2)], fill="white", lw=0.13, z=5)
        sheet.line([at(a, 0), at(b, 0)], lw=0.3, color=BLUE, z=5)
        return
    if o["kind"] == "opening":
        for off in () if SG.cut_behind(o["item"]) else (-t / 2, t / 2):
            sheet.line([at(a, off), at(b, off)], lw=0.13, color=GREY, ls=(0, (2, 2)), z=5)
        return
    into = door_into(o)
    if o["style"] == "roller":
        sheet.line([at(a, 0), at(b, 0)], lw=0.3, ls=(0, (3, 1.5)), z=5)
        for u in (a, b):
            sheet.line([at(u, -t / 2), at(u, t / 2)], lw=0.18, z=5)
        return
    if o["style"] == "sliding":
        sheet.line([at(a, into * (t / 2 + 0.06)), at(b, into * (t / 2 + 0.06))], lw=0.35, z=5)
        sheet.line([at(a, 0), at(b, 0)], lw=0.13, color=GREY, z=5)
        return
    for hinge, along, radius, into in door_leaves(o):
        sheet.line([at(hinge, into * t / 2), at(hinge, into * (t / 2 + radius))], lw=0.3, z=5)
        sheet.line([at(hinge + along * radius * math.sin(i * math.pi / 24),
                       into * (t / 2 + radius * math.cos(i * math.pi / 24))) for i in range(13)],
                   lw=0.13, color=GREY, z=5)


# ── bays and chamfers (acs_room_shape) ───────────────────────────────────────
def feature_leaves(floor, f, gap):
    """A hinged door of a bay or a chamfer: [(hinge, open, closed, radius)] in plan
    metres (acs_storey_geometry.feature_leaves); none for any other opening."""
    door = _items_at(f["item"], gap["key"], gap["index"])
    leaves = SG.feature_leaves(gap["inner"], gap["normal"], door, gap["width"], floor.d.industrial) if gap["key"] == "doors" else []
    return [(leaf["hinge"], leaf["open"], leaf["closed"], leaf["radius"]) for leaf in leaves]


def _items_at(feature, key, index):
    rows = [o for o in feature.get(key) or [] if isinstance(o, dict)] if isinstance(feature, dict) else []
    return rows[index] if 0 <= index < len(rows) else {}


def _swing_points(hinge, start, end, radius, n=12):
    a0 = math.atan2(start[1] - hinge[1], start[0] - hinge[0])
    a1 = math.atan2(end[1] - hinge[1], end[0] - hinge[0])
    turn = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    return [(hinge[0] + radius * math.cos(a0 + turn * i / n), hinge[1] + radius * math.sin(a0 + turn * i / n))
            for i in range(n + 1)]


def feature_symbols(sheet, floor):
    """Each bay's and chamfer's wall as the plan cuts it (arcs as fine chords), the
    corner a chamfer leaves solid, and their doors, windows and open passages."""
    if not floor.features:
        return
    import acs_room_shape as RS
    P = sheet.P
    for f in floor.features:
        band = f["band"]
        fill, edge = ("white", INK) if f["low"] else (POCHE, POCHE)
        for loop in band["loops"] + ([[list(p) + [0.0] for p in band["solid"]]] if band["solid"] else []):
            sheet.poly([P(*p) for p in RS.path_points(loop)], fill=fill, edge=edge, lw=0.18, z=4)
        for gap in band["openings"]:
            if gap["key"] == "windows":
                face = RS.path_points(gap["inner"], False) + RS.path_points(gap["outer"], False)[::-1]
                sheet.poly([P(*p) for p in face], fill="white", lw=0.13, z=5)
                sheet.line([P(*p) for p in RS.path_points(gap["centre"], False)], lw=0.3, color=BLUE, z=5)
                continue
            leaves = feature_leaves(floor, f, gap)
            if not leaves:
                for face in (gap["inner"], gap["outer"]):
                    sheet.line([P(*p) for p in RS.path_points(face, False)], lw=0.13, color=GREY, ls=(0, (2, 2)), z=5)
                continue
            for hinge, opened, closed, radius in leaves:
                sheet.line([P(*hinge), P(*opened)], lw=0.3, z=5)
                sheet.line([P(*p) for p in _swing_points(hinge, opened, closed, radius)], lw=0.13, color=GREY, z=5)


def feature_words(floor):
    """[(room, lines, anchor, into, gap)]: each bay's and chamfer's clear sizes in
    plain Arabic, written from the middle of its mouth or facet on the room's inner
    face, into the room, beyond its door's swing."""
    out = []
    if not floor.features:
        return out
    import acs_room_shape as RS
    t = floor.d.t
    for f in floor.features:
        room, band = f["room"], f["band"]
        ext = RS.wall_t_of(floor.d.b, room)
        shape = RS.shape_of(room, ext) or {"bays": [], "chamfers": []}
        size = next((b for b in shape[band["kind"] + "s"] if b["id"] == band["id"]), None)
        if size is None:
            continue
        rect = room["rect"]
        if band["kind"] == "bay":
            frame = RS._frame(rect, band["edge"])
            geom = RS._bay_local(f["item"]) or {}
            if size["kind"] == "semicircle":
                lines = ["وتر %s × عمق %s" % (_m(size["clear_width"]), _m(size["clear_depth"])),
                         "نق داخلي %s" % _m(geom.get("R", 0.0) - ext / 2)]
            else:
                lines = ["بروز %s × %s" % (_m(size["clear_width"]), _m(size["clear_depth"]))]
            at, out_dir = RS._world(frame, float(f["item"]["offset"]), -t / 2), frame[2]
        else:
            lines = ["شطف %s" % _m(size["clear_size"])]
            start, end, out_dir = RS._chamfer_facet(rect, band["corner"], size["size"])
            at = ((start[0] + end[0]) / 2 - out_dir[0] * t / 2, (start[1] + end[1]) / 2 - out_dir[1] * t / 2)
        swing = max([0.0] + [leaf[3] for gap in band["openings"] for leaf in feature_leaves(floor, f, gap)])
        out.append((room, lines, at, (-out_dir[0], -out_dir[1]), swing + 0.25))
    return out


def feature_labels(sheet, floor, cap=1.6):
    """feature_words on the sheet, on a white ground; their boxes (plan metres), so
    the rooms' own labels keep clear of them."""
    boxes = []
    for room, lines, (ax, az), (dx, dz), gap in feature_words(floor):
        half_w = max(text_width(line, cap) for line in lines) / 2 / sheet.k
        half_h = len(lines) * cap * 1.75 / 2 / sheet.k
        reach = gap + abs(dx) * half_w + abs(dz) * half_h
        cx, cz = ax + dx * reach, az + dz * reach
        for i, line in enumerate(lines):
            x, y = sheet.P(cx, cz)
            sheet.text(x, y - (i - (len(lines) - 1) / 2) * cap * 1.75, line, cap=cap, color=GREY, back=True)
        boxes.append((cx - half_w, cz - half_h, cx + half_w, cz + half_h))
    return boxes


def stair_symbol(sheet, layout, word):
    """A stair's treads, landing and the way up (or down from the floor above)."""
    at = lambda u, v: sheet.P(*plan_point(layout, u, v))  # noqa: E731
    for flight in layout["flights"]:
        marks = [step[0] for step in flight["steps"]] + ([flight["steps"][-1][1]] if flight["steps"] else [])
        for u in marks:
            sheet.line([at(u, flight["v0"]), at(u, flight["v1"])], lw=0.13, color=GREY, z=3)
    if len(layout["flights"]) == 2 and layout["flights"][0]["steps"]:
        one, two = layout["flights"]
        u0, u1 = one["steps"][0][0], layout["landing"][0] if abs(layout["landing"][0] - one["steps"][0][0]) > abs(
            layout["landing"][1] - one["steps"][0][0]) else layout["landing"][1]
        edge = layout["landing"][0] if abs(layout["landing"][0] - one["steps"][-1][1]) < TOL else layout["landing"][1]
        if two["v0"] - one["v1"] > 0.03:
            sheet.poly([at(u0, one["v1"]), at(edge, one["v1"]), at(edge, two["v0"]), at(u0, two["v0"])],
                       fill="white", lw=0.13, z=3)
        else:
            sheet.line([at(u0, one["v1"]), at(edge, one["v1"])], lw=0.3, z=3)
        del u1
    start, end, v = layout["up"]
    if word:
        sheet.arrow(at(start, v), at(end, v), lw=0.2, color=INK if word == "صعود" else GREY, z=5)
        tail = at(start, v)
        sheet.text(tail[0], tail[1], word, cap=1.5, color=INK, back=True, z=6)


def stair_words(design, level, floor):
    """{id(room): (layout, word)}: each stair room of the storey with the flights the
    plans draw in it, «صعود» where its stair climbs from this storey, else «نزول» where
    the stair of the storey below arrives (the top storey). The PDF and the DXF draw
    the same (live 2026-12-07: the DXF's top storey had no stair at all)."""
    out = {id(room): (layout, "صعود") for room, layout in design.stairs(level)}
    lower = [l for l in design.levels if l["index"] < level["index"]]
    if lower:
        under = max(lower, key=lambda l: l["index"])
        for room, layout in design.stairs(under):
            mate = joined(design.b, under["template"], room).get(level["template"])
            for r in floor.rooms:
                if mate and r.get("id") == mate.get("id") and id(r) not in out:
                    out[id(r)] = (layout, "نزول")
    return out


def item_boxes(floor, room, key):
    """Yield each item's world footprint, as used by the plans and the GLB.

    Kit input may have absolute rects. ACS imports convert these to room-local
    coordinates. Furniture and objects in the saved revision are centre based,
    while racks, lanes and workstation runs start at their north-west corner.
    """
    yield from room_item_boxes(floor.d.meta, room, key)


def room_item_boxes(meta, room, key):
    """The same footprint iterator for a stored room without constructing sheets."""
    rx, rz, rw, rd = room["rect"]
    for item in room.get(key) if isinstance(room.get(key), list) else []:
        if not isinstance(item, dict):
            continue
        if "rect" in item:
            rect = _rect(item)
            if rect:
                yield item, rect
            continue
        if key == "docks" or item.get("form") or item.get("stair_provenance"):
            continue
        x, z, w, d = (_f(item.get(k)) for k in ("x", "z", "w", "d"))
        if None in (x, z, w, d) or min(w, d) <= TOL:
            continue
        rot = _f(item.get("rot", 0))
        if rot is None or rot % 90:
            continue   # a diagonal object has no axis-aligned footprint
        if key in ("furniture", "objects") and meta.get("acs_item_anchor") == "centre":
            if rot % 180:
                w, d = d, w
            x, z = x - w / 2, z - d / 2
        elif rot:
            continue
        pitch = _f(item.get("pitch"), 0) if key in ("stations", "objects") else 0     # a row of them, as the 3D builds it
        count = int(_f(item.get("count"), 1)) if pitch > 0 else 1
        for i in range(max(1, min(count, 60))):
            a, b = (x, z + i * pitch) if item.get("dir") == "z" else (x + i * pitch, z)
            if a < -TOL or b < -TOL or a + w > rw + TOL or b + d > rd + TOL:
                continue
            yield item, (rx + a, rz + b, w, d)


def room_columns(meta, room, default_h):
    """Measured column boxes (item, footprint, base above finished floor, height).

    The drawing kit and the IFC writer use one physical column footprint, including
    rectangular records, rotations and repeated objects. A column is not furniture:
    keep the declared height (do not apply the furniture clearance clamp).
    """
    for key in ("objects", "furniture"):
        for item, rect in room_item_boxes(meta, room, key):
            if LIB.obj_kind(item) != "column":
                continue
            height = _f(item.get("h"), _f(item.get("height"), _f(item.get("height_m"))))
            yield item, rect, max(0.0, _f(item.get("y"), 0.0)), height if height and height > 0 else default_h


def floor_columns(design, level):
    """The model's conceptual columns in absolute coordinates (x, z, w, d, y, h)."""
    for room in design.floor(level).rooms:
        offset, _ = GC.room_floor_offset(room, level["elev"], design.fh)
        for item, rect, base, height in room_columns(design.meta, room, design.room_h(room)):
            yield (*rect, level["elev"] + offset + base, height)


def dock_doors(room):
    """The doors of a room's docks list, one for each door the 3D builds
    (acs_compiler.dock_openings): a loading door stated only there had no opening on the
    sheets. One that is also in the room's doors is drawn once."""
    out = []
    for dock in room.get("docks") if isinstance(room.get("docks"), list) else []:
        if not isinstance(dock, dict) or _f(dock.get("offset")) is None:
            continue
        width, count = _f(dock.get("width"), 3.0), dock.get("count", 1)
        pitch = _f(dock.get("pitch"), width + 1.8)
        for i in range(max(1, min(count, 24)) if type(count) is int else 1):
            out.append({"id": dock.get("id"), "edge": dock.get("edge", "N"), "offset": dock["offset"] + pitch * i,
                        "width": width, "height": _f(dock.get("height"), 4.0), "kind": "overhead", "dock": True})
    return out


def crosses_swing(rect, opening, thickness):
    """Positive area inside a drawn quarter-disc, not just its bounding square."""
    x, z, w, depth = rect
    a, b, c, e = (x, x + w, z, z + depth) if opening["axis"] == "x" else (z, z + depth, x, x + w)
    for hinge, along, radius, into in door_leaves(opening):
        jamb = opening["fixed"] + into * thickness / 2
        u0, u1 = sorted(((a - hinge) * along, (b - hinge) * along))
        v0, v1 = sorted(((c - jamb) * into, (e - jamb) * into))
        if u1 > TOL and v1 > TOL and math.hypot(max(0, u0), max(0, v0)) < radius - TOL:
            return True
    return False


# A door's leaf passes over what lies flat on the floor. The library's coverings (a rug, a prayer
# row, a parking bay's lines) are 2 cm high and the lowest piece it stands on a floor is a shower
# tray of 10 cm: 5 cm parts the two.
LIES_FLAT_M = 0.05


# A design names its stair in many ways, whole or in parts: «spiral_stair», «stair_flight»,
# «stair_landing», «درج حلزوني», «بسطة الدرج». The last word of an English name says the thing and the
# first of an Arabic one, so a cabinet under the stair and a chest of drawers («أدراج») are none.
_STAIR_PART = re.compile(r"(?:^|[ _-])(?:stairs?(?:case|well|way)?s?|(?:stairs?|stair(?:case|well|way)s?)[ _-](?:\w+[ _-])?"
                         r"(?:flight|landing|step|tread|riser|rail|railing|core|void|opening)s?|hand ?rails?|banisters?|balustrades?)(?:[ _-]?\d+)?$"
                         r"|^(?:ال)?(?:درج|درجات|سلم|سلالم|درابزين|(?:بسطه|بسطة|قلبه|قلبة) (?:ال)?(?:درج|سلم|سلالم))(?![ء-ي])", re.A)


def of_a_stair(item):
    """Whether a piece is the stair itself or a part of it, whose landing and doors ACS checks apart."""
    return LIB.obj_kind(item) == "stairs" or bool(_STAIR_PART.search(str(item.get("kind") or item.get("name") or "").strip().lower()))


def in_leaf_path(item, opening):
    """Whether a piece stands where a door's leaf passes: not one that lies flat, not one that
    begins above the door's head, and not the stair or a part of it."""
    if of_a_stair(item):
        return False
    kind = LIB.obj_kind(item)
    height = _f(item.get("h"))
    if height is None or height <= 0:
        height = LIB.OBJ_LIB[kind][2] if kind in LIB.OBJ_LIB else None
    return not (height is not None and height <= LIES_FLAT_M) and (_f(item.get("y")) or 0) < opening["head"]


def other_jamb(opening):
    """The same door hung on its other jamb, or None for a door of two leaves. No plan states a
    jamb: acs_storey_geometry.door_swings chooses the one nearer the room's corner."""
    leaves = (opening.get("swing") or {}).get("leaves", ())
    return dict(opening, swing=dict(opening["swing"], leaves=[leaves[0][::-1]])) if len(leaves) == 1 else None


def door_way(rects, opening, thickness):
    """How wide a door still opens, in metres, when its leaves stop at the first of ``rects``.
    A leaf of length R stopped at an angle leaves R x sin(angle) to the other jamb, the shortest
    way past it; two leaves leave the wider of one leaf's way and the gap between their ends."""
    ways, gap = [], 0.0
    for hinge, along, radius, into in door_leaves(opening):
        jamb, stop = opening["fixed"] + into * thickness / 2, math.pi / 2
        for x, z, w, depth in rects:
            a, b, c, e = (x, x + w, z, z + depth) if opening["axis"] == "x" else (z, z + depth, x, x + w)
            u0, u1 = sorted(((a - hinge) * along, (b - hinge) * along))
            v0, v1 = sorted(((c - jamb) * into, (e - jamb) * into))
            near = max(0.0, v0)
            if u1 > TOL and v1 > TOL and math.hypot(max(0.0, u0), near) < radius - TOL:
                stop = min(stop, math.atan2(near, min(u1, math.sqrt(radius ** 2 - near ** 2))))
        ways.append(radius * math.sin(stop))
        gap += radius * (1 - math.cos(stop))
    return max(ways + ([gap] if len(ways) > 1 else []), default=0.0)


def nested_items(sheet, floor):
    """Racks, lanes, stations, furniture and objects: light outlines under the labels."""
    collisions = 0
    doors = [o for o in floor.openings if door_leaves(o)]
    for room in floor.rooms:
        for key, fill, edge, ls in (("lanes", "none", LIGHT, DASH), ("racks", "#dfe8f1", GREY, "-"),
                                    ("stations", "#f1ece1", GREY, "-"), ("furniture", "#e6efec", GREY, "-"),
                                    ("objects", "#f3f3f3", GREY, "-"), ("docks", "#eeeeee", GREY, "-")):
            for item, r in item_boxes(floor, room, key):
                warning = key in ("furniture", "objects", "racks", "stations") and any(
                    in_leaf_path(item, o) and crosses_swing(r, o, floor.d.t) for o in doors)
                if warning:
                    collisions += 1
                column = key in ("objects", "furniture") and LIB.obj_kind(item) == "column"
                sheet.box(r[0], r[1], r[0] + r[2], r[1] + r[3], fill=POCHE if column else fill,
                          edge=RED if warning else POCHE if column else edge,
                          lw=0.35 if warning else 0.13, z=4 if column else 2, ls=ls)
    if collisions:
        sheet.notes.append("تنبيه للحركة. عدد العناصر المحددة بالأحمر داخل مسار فتح باب وفق الرسم %d. "
                           "راجع موضعها واتجاه الفتح." % collisions)


def section_marks(sheet, cuts, box, reach=(8.0, 8.0, 8.0, 8.0)):
    """Where each section is cut and which way it is seen, on a plan. ``reach`` is
    how far (mm) its ends stand out west, south, east and north: beyond the
    dimension strings where the plan has them."""
    west, south, east, north = reach
    for cut in cuts:
        if cut["line"] == "z":
            (ax, y), (bx, _) = sheet.P(box[0], cut["at"]), sheet.P(box[2], cut["at"])
            ends, stubs, look = [(ax - west, y), (bx + east, y)], [(ax - 1.5, y), (bx + 1.5, y)], (0.0, 1.0)
        else:
            (x, ay), (_, by) = sheet.P(cut["at"], box[1]), sheet.P(cut["at"], box[3])
            ends, stubs, look = [(x, ay + north), (x, by - south)], [(x, ay + 1.5), (x, by - 1.5)], (1.0, 0.0)
        for end, stub in zip(ends, stubs):          # the line stops at the building: it crosses no label
            sheet.line([end, stub], lw=0.35, color=RED, ls=DOTDASH, z=6)
        for px, py in ends:
            tip = (px + look[0] * 3.4, py + look[1] * 3.4)
            sheet.poly([tip, (px - look[1] * 1.5, py + look[0] * 1.5), (px + look[1] * 1.5, py - look[0] * 1.5)],
                       fill=RED, edge=RED, lw=0.13, z=6)
            sheet.text(px - look[0] * 2.8, py - look[1] * 2.8, cut["letter"], cap=2.3, bold=True, color=RED)


def chain_spans(floor, side):
    """The walled rooms seen first from the south ("S") or the west ("W") side of a
    floor, in order along that side, as (room, a, b): each room's whole span only
    (a room partly hidden behind another is left out of the string)."""
    rooms = [r for r in floor.inside if RF._wall_edges(r, floor.d.industrial)]
    if side == "S":
        span, near = (lambda r: (r["rect"][0], r["rect"][0] + r["rect"][2])), (lambda r: r["rect"][1] + r["rect"][3])
    else:
        span, near = (lambda r: (r["rect"][1], r["rect"][1] + r["rect"][3])), (lambda r: -r["rect"][0])
    marks = sorted({round(v, 4) for r in rooms for v in span(r)})
    seen = []
    for a, b in zip(marks, marks[1:]):
        mid = (a + b) / 2
        over = [r for r in rooms if span(r)[0] < mid < span(r)[1]]
        front = max(over, key=near) if over else None
        if seen and seen[-1][0] is front:
            seen[-1][2] = b
        else:
            seen.append([front, a, b])
    return [(r, a, b) for r, a, b in seen
            if r is not None and abs(a - span(r)[0]) < TOL * 10 and abs(b - span(r)[1]) < TOL * 10]


def beyond(sheet, floor, side):
    """Page millimetres from a floor's south or west face to the whole
    building's: the dimensions of a floor smaller than the one below are drawn
    out past that floor's dashed outline, where every plan of the set has them."""
    own, whole = floor.bounds(), floor.d.box
    gap = whole[3] - own[3] if side == "S" else own[0] - whole[0]
    return max(0.0, gap) * sheet.k


def dimension_chain(sheet, floor, side, offset=-4.5):
    """The clear size of every room along the south or the west face, the walls
    between them unlabelled: it adds up to the overall dimension beside it."""
    t, own = floor.d.t, floor.bounds()
    spans = chain_spans(floor, side)
    if len(spans) < 2:
        return False
    lo, hi = (own[0], own[2]) if side == "S" else (own[1], own[3])
    marks, labels = [lo - t / 2], {}
    for room, a, b in spans:
        clear = floor.clear[id(room)][0 if side == "S" else 1]
        inset = max(0.0, (b - a - clear) / 2)
        f0, f1 = a + inset, b - inset
        if f0 < marks[-1] - TOL or f1 <= f0 + TOL:
            continue
        if f0 > marks[-1] + TOL:
            marks.append(f0)
        labels[len(marks) - 1] = _m(clear)
        marks.append(f1)
    if hi + t / 2 > marks[-1] + TOL:
        marks.append(hi + t / 2)
    if side == "S":
        points = [sheet.P(u, own[3] + t / 2) for u in marks]
    else:
        points = [sheet.P(own[0] - t / 2, v) for v in marks]
    sheet.chain(points, offset - beyond(sheet, floor, side), labels)
    return True


def plan_sheet(design, level, cuts, number):
    d, floor, t = design, design.floor(level), design.t
    sheet = Sheet(d, "مخطط " + level["name"], number)
    box = (d.box[0] - t / 2, d.box[1] - t / 2, d.box[2] + t / 2, d.box[3] + t / 2)
    sheet.fit(box, pad=(17, 17, 13, 13))
    P = sheet.P
    lower = [l for l in d.levels if l["index"] < level["index"]]
    if lower:                                    # the floor below, where this one does not cover it
        under = max(lower, key=lambda l: l["index"])
        for loop in Region(d.floor(under).footprint()).loops():
            sheet.poly([P(*p) for p in loop], edge=LIGHT, lw=0.18, ls=DASH, z=1)
    for r in floor.rooms:
        x, z, w, dd = r["rect"]
        open_zone = not RF._wall_edges(r, d.industrial)
        style = {"fill": room_fill(floor, r, level["index"] == 0 and level.get("kind") != "roof"),
                 "edge": LIGHT if open_zone else "none", "lw": 0.13, "z": 1,
                 "ls": DASH if open_zone else "-"}
        RS = _shape(r)
        if RS is not None:                       # its own outline: the bays out, the chamfers off
            sheet.poly([P(*p) for p in RS.footprint(r)], **style)
        else:
            sheet.box(x, z, x + w, z + dd, **style)
    nested_items(sheet, floor)
    low = Region(floor.wall_rects(low=True))
    if low:
        sheet.loops([[P(*p) for p in loop] for loop in low.loops()], fill="white", edge=INK, lw=0.18, z=4)
    sheet.loops([[P(*p) for p in loop] for loop in Region(floor.wall_rects(low=False)).loops()], fill=POCHE, z=4)
    for o in floor.openings:
        opening_symbol(sheet, o)
    feature_symbols(sheet, floor)
    marked = stair_words(d, level, floor)
    for r in floor.rooms:
        role = RF._role(r)
        if id(r) in marked:
            stair_symbol(sheet, *marked[id(r)])
        elif GC.lift_room(r):
            x, z, w, dd = r["rect"]
            a, b, c, e = P(x + t / 2, z + t / 2), P(x + w - t / 2, z + dd - t / 2), P(x + w - t / 2, z + t / 2), P(
                x + t / 2, z + dd - t / 2)
            sheet.line([a, b], lw=0.13, color=GREY, z=3)
            sheet.line([c, e], lw=0.13, color=GREY, z=3)
    swings = swing_boxes(floor) + feature_labels(sheet, floor)
    for r in sorted(floor.rooms, key=lambda r: -r["rect"][2] * r["rect"][3]):
        label_room(sheet, floor, r, short=core_kind(r) in ("stairs", "lift"), swings=swings)
    own = floor.bounds()
    left, bottom = P(own[0] - t / 2, own[3] + t / 2), P(own[2] + t / 2, own[3] + t / 2)
    top = P(own[0] - t / 2, own[1] - t / 2)
    sheet.dimension(left, bottom, -9.0 - beyond(sheet, floor, "S"), _m(own[2] - own[0] + t))
    sheet.dimension(top, left, -9.0 - beyond(sheet, floor, "W"), _m(own[3] - own[1] + t))
    chained = [dimension_chain(sheet, floor, side) for side in ("S", "W")]
    section_marks(sheet, cuts, box, reach=(14.5, 14.5, 8.0, 8.0))   # out beyond both dimension lines
    sheet.notes += ["الأبعاد بالمتر. مقاس كل فراغ صافٍ بين الأوجه الداخلية لجدرانه، ومساحته صافية.",
                    OUTER_DIMS_NOTE]
    if floor.features:
        sheet.notes.append("الفراغ ذو البروز أو الشطف: مقاسه لمستطيله الصافي، ومساحته تشمل البروز وتُنقص الشطف، "
                           "ومقاس كل بروز وشطف صافٍ مكتوب عنده.")
    if any(chained):
        sheet.notes.append("سلسلة الأبعاد بجانبهما: المقاس الصافي لكل فراغ على ذلك الوجه، وبين الفراغات "
                           "سماكة الجدار (%s م) بلا رقم." % _m(t))
    sheet.finish()
    return sheet


def _feature_shape(feature):
    """("rect", (x, z, w, d)) | ("poly", [(x, z)]) | ("line", [(x, z)]) | None for a site feature."""
    r = _rect(feature)
    if r:
        # A circle is supplied as its square bounding box. Feed the same
        # outline to the sheet, model and DXF without inventing a radius
        # for ambiguous non-square boxes or modifying the owner's data.
        x, z, w, d = r
        if feature.get("shape") == "circle" and abs(w-d) < TOL and min(w, d) > TOL:
            radius = min(w, d) / 2
            return "poly", [(x + w/2 + radius * math.cos(i * math.tau/48),
                             z + d/2 + radius * math.sin(i * math.tau/48)) for i in range(48)]
        return "rect", r
    for key in ("poly", "line"):
        value = feature.get(key)
        if isinstance(value, list) and len(value) >= 2:
            points = [(_f(p[0]), _f(p[1])) for p in value if isinstance(p, (list, tuple)) and len(p) >= 2]
            if len(points) >= (3 if key == "poly" else 2) and all(None not in p for p in points):
                return key, points
    return None


def _feature_kind(feature):
    return str(feature.get("kind") or feature.get("type") or feature.get("use") or feature.get("role") or "").strip().lower()


def _feature_style(feature, industrial=False):
    """A site feature's SITE_STYLE: by its own word, else by what every output reads it as
    (acs_site_features), so a pool named by its role is water here as in the approved 3D and
    the loading yard of a factory (``industrial``) is paved, not a lawn."""
    kind = _feature_kind(feature)
    # A compound type ("pool_chair", "garden_lamp") names an accessory.
    # Show its plan outline, never a second basin, road, lawn or guessed solid.
    measured = measured_site_form(feature)
    if measured:
        if measured.get("clear_glass"):
            return ("#8abac6", "clear_glass", measured["height_m"])
        fill, material = {"leaf": ("#a26029", "door"), "canopy": ("#eeeeee", "canopy")}.get(
            measured["site_form"], ("#625951", "boundary"))
        return (fill, material, measured["height_m"])
    if is_site_fixture(feature, industrial):
        return ("none", None, 0.0)
    word = next((word for word in SITE_STYLE if word in kind), None) or surface_kind(feature, industrial)
    return SITE_STYLE.get(word, ("#efece4", "paving", 0.02) if word == OUTLINE else SITE_STYLE["paving"])


def _boundary_gate(feature):
    return "gate" in _feature_kind(feature) and not is_site_fixture(feature)


def _gate_edge(feature, plot):
    edge = str(feature.get("edge") or "").upper()[:1]
    if edge in EDGES:
        return edge
    rect = _rect(feature)
    if plot is None or not rect:
        return None
    x, z, w, d = rect
    for side, distance in zip("NSWE", (z-plot[1], z+d-plot[3], x-plot[0], x+w-plot[2])):
        if abs(distance) <= .35:
            return side
    return None


def _gate_span(feature, plot):
    """((x0, z0), (x1, z1)) of a gate stated by its plot edge, or None."""
    edge = _gate_edge(feature, plot)
    if plot is None or not edge or edge not in EDGES:
        return None
    span = feature.get("span")
    if isinstance(span, list) and len(span) == 2 and None not in (_f(span[0]), _f(span[1])):
        a, b = sorted((float(span[0]), float(span[1])))
    else:
        width = _f(feature.get("width"), _f(feature.get("width_m")))
        centre = next((_f(feature.get(k)) for k in ("x", "z", "offset", "center", "centre")
                       if _f(feature.get(k)) is not None), None)
        if not width or centre is None:
            rect = _rect(feature)
            if not rect:
                return None
            x, z, w, d = rect
            a, b = (x, x+w) if edge in ("N", "S") else (z, z+d)
        else:
            a, b = centre - width / 2, centre + width / 2
    x0, z0, x1, z1 = plot
    return {"N": ((a, z0), (b, z0)), "S": ((a, z1), (b, z1)), "W": ((x0, a), (x0, b)), "E": ((x1, a), (x1, b))}[edge]


def _site_openings(design):
    """Gate segments on the plot edge, in metres, for the site sheet and DXF."""
    for feature in design.access["gates"] if design.access else design.features:
        if design.access or _boundary_gate(feature):
            segment = _gate_span(feature, design.plot)
            if segment:
                yield segment


def site_sheet(design, number):
    """The plot, its streets and setbacks, what stands on it and the building."""
    d, t = design, design.t
    sheet = Sheet(d, "مخطط الموقع العام", number)
    plot = d.plot or (d.box[0] - 4.0, d.box[1] - 4.0, d.box[2] + 4.0, d.box[3] + 4.0)
    streets = d.streets()
    band = min(8.0, max(3.0, 0.12 * max(plot[2] - plot[0], plot[3] - plot[1])))
    adjacent = d.site.get("neighbors") if d.plot else None
    lots = [e for e in EDGES if isinstance(adjacent, dict) and adjacent.get(e) == "أرض مجاورة" and e not in streets]
    grow = {e: band if e in streets or e in lots else 0.0 for e in EDGES}
    sheet.fit((plot[0] - grow["W"], plot[1] - grow["N"], plot[2] + grow["E"], plot[3] + grow["S"]), pad=(18, 18, 12, 12))
    P = sheet.P
    for edge in list(streets) + lots:
        x0, z0, x1, z1 = {"N": (plot[0], plot[1] - band, plot[2], plot[1]), "S": (plot[0], plot[3], plot[2], plot[3] + band),
                          "W": (plot[0] - band, plot[1], plot[0], plot[3]), "E": (plot[2], plot[1], plot[2] + band, plot[3])}[edge]
        centre = P((x0 + x1) / 2, (z0 + z1) / 2)
        if edge in lots:
            sheet.text(*centre, "أرض مجاورة", cap=2.3, color=GREY, rot=90 if edge in ("W", "E") else 0)
            continue
        sheet.box(x0, z0, x1, z1, fill="#e3e3e3", edge="none", z=1)
        width = d.street_width(edge)   # each street its own width (owner 2026-12-08)
        sheet.text(centre[0], centre[1], "شارع" + (" عرض %g م" % width if width else ""), cap=2.3, color=GREY,
                   rot=90 if edge in ("W", "E") else 0)
    if d.plot:
        sheet.box(*plot, fill="#f7f4ec", edge="none", z=1)
    drawn = []
    for feature in d.features:
        shape = _feature_shape(feature)
        if shape:
            area = shape[1][2] * shape[1][3] if shape[0] == "rect" else 1e9 if shape[0] == "poly" else 0.0
            drawn.append((-area, len(drawn), feature, shape))
    for _, _, feature, (form, value) in sorted(drawn, key=lambda item: item[:2]):
        if form == "line":
            sheet.line([P(*p) for p in value], lw=0.3, color=GREY, ls=DASH, z=3)
            continue
        points = value if form == "poly" else [(value[0], value[1]), (value[0] + value[2], value[1]),
                                               (value[0] + value[2], value[1] + value[3]), (value[0], value[1] + value[3])]
        sheet.poly([P(*p) for p in points], fill=_feature_style(feature, d.industrial)[0], edge=GREY, lw=0.13, z=2)
        stalls = feature.get("stall_rects") if isinstance(feature.get("stall_rects"), list) else feature.get("stalls")
        for stall in stalls if isinstance(stalls, list) else []:
            r = _rect(stall) if isinstance(stall, dict) else _rect({"rect": stall})
            if r:
                sheet.box(r[0], r[1], r[0] + r[2], r[1] + r[3], edge=GREY, lw=0.13, z=3)
    ground = d.street_level()
    floor = d.floor(ground)
    outline = Region(floor.footprint())
    sheet.loops([[P(*p) for p in loop] for loop in outline.loops()], fill="#cfc8ba", edge=INK, lw=0.5, z=4)
    for level in d.levels:
        if level is not ground and level["index"] > 0:
            for loop in Region(d.floor(level).footprint()).loops():
                sheet.poly([P(*p) for p in loop], edge=INK, lw=0.18, ls=DASH, z=5)
    own = floor.bounds()
    centre = P((own[0] + own[2]) / 2, (own[1] + own[3]) / 2)
    floors = len([l for l in d.levels if l["index"] >= 0])
    sheet.text(centre[0], centre[1] + 2.2, "المبنى", cap=2.8, bold=True, back=True)
    sheet.text(centre[0], centre[1] - 2.6, "%d %s · %s × %s م" % (floors, "دور" if floors == 1 else "أدوار",
                                                                 _m(own[2] - own[0] + t), _m(own[3] - own[1] + t)),
               cap=1.9, back=True)
    for _, _, feature, (form, value) in sorted(drawn, key=lambda item: item[:2]):
        name = _text(feature.get("name"), 40)
        if not name or form == "line":
            continue
        if form == "rect":
            cx, cz, w, dd = value[0] + value[2] / 2, value[1] + value[3] / 2, value[2], value[3]
            inner = [s[1] for _, _, other, s in drawn if other is not feature and s[0] == "rect"
                     and s[1][2] * s[1][3] < w * dd and s[1][0] < cx < s[1][0] + s[1][2] and s[1][1] < cz < s[1][1] + s[1][3]]
            if inner:                             # another feature lies over the middle: name the widest free band
                ix0, iz0 = min(i[0] for i in inner), min(i[1] for i in inner)
                ix1, iz1 = max(i[0] + i[2] for i in inner), max(i[1] + i[3] for i in inner)
                bands = [(iz0 - value[1], value[0], value[1], w, iz0 - value[1]),
                         (value[1] + dd - iz1, value[0], iz1, w, value[1] + dd - iz1),
                         (ix0 - value[0], value[0], value[1], ix0 - value[0], dd),
                         (value[0] + w - ix1, ix1, value[1], value[0] + w - ix1, dd)]
                _, bx, bz, w, dd = max(bands, key=lambda band: band[0])
                if w <= 0 or dd <= 0:
                    continue
                cx, cz = bx + w / 2, bz + dd / 2
        else:
            xs, zs = [p[0] for p in value], [p[1] for p in value]
            cx, cz, w, dd = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2, max(xs) - min(xs), max(zs) - min(zs)
        if any(rx - t < cx < rx + rw + t and rz - t < cz < rz + rd + t for rx, rz, rw, rd in
               (r["rect"] for r in floor.inside)):
            continue                              # under the building
        for cap in (2.0, 1.7, 1.4, 1.2):
            lines = wrap(name, cap, max(w * sheet.k - 1.0, 1.0))
            turned = wrap(name, cap, max(dd * sheet.k - 1.0, 1.0))
            if max(text_width(l, cap) for l in lines) <= w * sheet.k - 1.0 and len(lines) * cap * 1.8 <= dd * sheet.k - 0.6:
                at = P(cx, cz)
                for i, line in enumerate(lines):
                    sheet.text(at[0], at[1] + ((len(lines) - 1) / 2 - i) * cap * 1.8, line, cap=cap, color="#3c3c3c",
                               back=bool(feature.get("stalls") or feature.get("stall_rects")))
                break
            if max(text_width(l, cap) for l in turned) <= dd * sheet.k - 1.0 and len(turned) * cap * 1.8 <= w * sheet.k - 0.6:
                at = P(cx, cz)
                for i, line in enumerate(turned):
                    sheet.text(at[0] + (i - (len(turned) - 1) / 2) * cap * 1.8, at[1], line, cap=cap, color="#3c3c3c", rot=90)
                break
    if d.plot:
        sheet.poly([P(plot[0], plot[1]), P(plot[2], plot[1]), P(plot[2], plot[3]), P(plot[0], plot[3])],
                   edge=INK, lw=0.5, ls=DOTDASH, z=6)
        backs = d.setbacks()
        if backs:
            inner = (plot[0] + backs.get("W", 0.0), plot[1] + backs.get("N", 0.0), plot[2] - backs.get("E", 0.0),
                     plot[3] - backs.get("S", 0.0))
            if inner[2] > inner[0] and inner[3] > inner[1]:
                sheet.poly([P(inner[0], inner[1]), P(inner[2], inner[1]), P(inner[2], inner[3]), P(inner[0], inner[3])],
                           edge=RED, lw=0.18, ls=DASH, z=6)
                sheet.notes.append("الخط الأحمر المتقطع حد الارتدادات: " + "، ".join(
                    "%s %s" % ({"N": "شمال", "S": "جنوب", "E": "شرق", "W": "غرب"}[e], _m(v)) for e, v in backs.items()) + " م.")
        sheet.dimension(P(plot[0], plot[3] + grow["S"]), P(plot[2], plot[3] + grow["S"]), -8.0, _m(plot[2] - plot[0]))
        sheet.dimension(P(plot[0] - grow["W"], plot[1]), P(plot[0] - grow["W"], plot[3]), -8.0, _m(plot[3] - plot[1]))
        for x, z, w, depth in d.stalls:
            sheet.box(x, z, x + w, z + depth, edge=GREY, lw=.24, z=5)
        if d.access:
            for wall in d.access["walls"]:
                x, z, w, depth = wall["rect"]
                sheet.box(x, z, x + w, z + depth, fill=INK, edge="none", z=6)
            if d.access["walls"]:
                sheet.notes.append("ارتفاع السور %s م. الفتحات الحمراء المتقطعة مواضع البوابات." %
                                   _m(d.access["height_m"]))
            elif d.site.get("boundary_wall") is True:
                sheet.notes.append("لم يُرسم السور. راجع ارتفاعه ومواضع البوابات وعروضها.")
            if 0 < len(d.access["gates"]) <= 10:
                sides = {"N": "شمال", "S": "جنوب", "W": "غرب", "E": "شرق"}
                for i, g in enumerate(d.access["gates"], 1):
                    origin = "الغرب" if g["edge"] in ("N", "S") else "الشمال"
                    sheet.notes.append("%02d  %s · %s · عرض %s م. المركز على بعد %s م من %s." % (
                        i, _text(g.get("name"), 23) or "بوابة", sides[g["edge"]], _m(g["width"]),
                        _m(g["x"]), origin))
        for span in _site_openings(d):
            sheet.line([P(*span[0]), P(*span[1])], lw=1.0, color="white", z=7)
            sheet.line([P(*span[0]), P(*span[1])], lw=0.35, color=RED, ls=(0, (1.5, 1)), z=7)
    entrance = d.main_entrance()
    if entrance:
        _, o, out = entrance
        door = (o["c"], o["fixed"]) if o["axis"] == "x" else (o["fixed"], o["c"])
        tip, tail = P(door[0] + out[0] * (t / 2 + 0.2), door[1] + out[1] * (t / 2 + 0.2)), P(
            door[0] + out[0] * (t / 2 + 0.2) + out[0] * 5.0 / sheet.k, door[1] + out[1] * (t / 2 + 0.2) + out[1] * 5.0 / sheet.k)
        sheet.arrow(tail, tip, lw=0.35, color=RED, z=8)
        sheet.text(tail[0] + out[0] * 1.0, tail[1] - out[1] * 2.2 + (2.2 if out[1] == 0 else 0.0), "المدخل", cap=1.8,
                   color=RED, bold=True, back=True)
    if any(is_site_fixture(f, d.industrial) and not measured_site_form(f) for _, _, f, _ in drawn):
        sheet.notes.append("تظهر حدود بعض التجهيزات على المخطط فقط. لا تظهر هذه التجهيزات في مجسّم المصمّم.")
    parked = stalls_said(car_stalls({"site": d.site}))
    if parked:
        sheet.notes.append("المواقف على الأرض: " + parked + ".")
    sheet.notes += ["الأبعاد بالمتر. الخط المنقّط حد الأرض، والخطوط المتقطعة داخل المبنى حدود الأدوار العليا."]
    sheet.finish()
    return sheet


def level_marks(sheet, marks, left, right):
    """The heights [(metres, name)] marked at ``left`` and the rise between them
    dimensioned at ``right`` (page millimetres), on a section or a façade. Two heights too
    close for their words (a mezzanine 5 cm over the hall's roof) are written one over the other."""
    P, seen = sheet.P, {}
    for height, name in sorted(marks):
        seen.setdefault(round(height, 2), name)
    heights = sorted(seen)
    near = lambda i, j: 0 <= j < len(heights) and abs(P(0, heights[i])[1] - P(0, heights[j])[1]) < 5.5
    for i, height in enumerate(heights):
        y, words = P(0, height)[1], level_text(height)
        sheet.line([(left - 1.0, y), (left + 4.0, y)], lw=0.18, z=6)
        sheet.poly([(left + 1.5, y), (left + 0.3, y + 1.8), (left + 2.7, y + 1.8)], fill=INK, lw=0.13, z=6)
        if near(i, i - 1) or near(i, i + 1):
            line = y - 1.9 if near(i, i + 1) and not near(i, i - 1) else y + 1.6
            sheet.text(left - 2.0, line, words, cap=1.9, ha="right", bold=True)
            sheet.text(left - 4.0 - text_width(words, 1.9) * 1.15, line, seen[height], cap=1.5, ha="right", color=GREY)
            continue
        sheet.text(left - 2.0, y + 1.6, words, cap=1.9, ha="right", bold=True)
        sheet.text(left - 2.0, y - 1.7, seen[height], cap=1.5, ha="right", color=GREY)
    for low, high in zip(heights, heights[1:]):
        if high - low > 0.3:
            sheet.dimension((right, P(0, low)[1]), (right, P(0, high)[1]), -4.0, _m(high - low), cap=1.8)


def height_notes(d):
    """What the section draws and the plan does not state is said to be an assumption."""
    slab = {"STATED": "سماكة البلاطة %s من ملف المبنى.",
            "STOREY_LESS_WALL": "سماكة البلاطة %s افتراض: ما يبقى من ارتفاع الدور فوق الجدار.",
            "DRAFTING_DEFAULT": "سماكة البلاطة %s افتراض للرسم."}[d.slab_basis] % _m(d.slab)
    notes = [slab]
    if d.parapet and not any(l.get("kind") == "roof" for l in d.b.get("levels") or [] if isinstance(l, dict)) \
            and d.b.get("parapet_h") is None:
        notes.append("ارتفاع الدروة %s افتراض." % _m(d.parapet))
    if any(d.floor(l).wall_top(r) > d.room_h(r) + SG.SLAB_MAX_M for l in d.levels for r in d.floor(l).inside):
        notes.append("تصل الجدران إلى البلاطة فوق الارتفاع الصافي للفراغ.")
    return notes


def section_sheet(design, cut, number):
    """A building section along the cut, from building.json: ground, slabs, roof,
    cut walls with their openings, the stair, level marks and the spaces cut."""
    d, t = design, design.t
    along_x = cut["line"] == "z"                 # the sheet's horizontal is x when the cut runs along z = at
    at = cut["at"]
    sheet = Sheet(d, "مقطع %s-%s" % (cut["letter"], cut["letter"]), number, north=False)
    lo, hi = (d.box[0], d.box[2]) if along_x else (d.box[1], d.box[3])
    base = min(d.ground, min(l["elev"] for l in d.levels) - d.slab)
    top = d.top() + d.parapet
    sheet.fit((lo - 3.0, base - 1.2, hi + 3.0, top + 1.0), pad=(28, 8, 20, 8), plan=False)
    P = sheet.P

    def cut_rooms(floor):
        out = []
        for r in floor.rooms:
            x, z, w, dd = r["rect"]
            (a, b), (c0, c1) = ((x, x + w), (z, z + dd)) if along_x else ((z, z + dd), (x, x + w))
            if c0 + TOL < at < c1 - TOL:
                out.append((a, b, r))
        return sorted(out, key=lambda item: item[0])

    def cut_plate(region):
        """[(a, b)]: the slab where the cut passes through it, its openings left open."""
        return _merge([(x0, x1) if along_x else (z0, z1) for x0, z0, x1, z1 in region.boxes()
                       if (z0 < at < z1 if along_x else x0 < at < x1)])

    sheet.box(lo - 3.0, base - 1.2, hi + 3.0, d.ground, fill="#f1ede3", edge="none", z=1)
    sheet.line([P(lo - 3.0, d.ground), P(hi + 3.0, d.ground)], lw=0.5, z=2)
    marks = []
    for level in d.levels:
        floor, elev = d.floor(level), level["elev"]
        rooms = cut_rooms(floor)
        upper = d.above(level)
        plate = cut_plate(d.plate(level))
        if plate or rooms:
            marks.append((elev, level["name"]))
        for a, b in plate:
            sheet.box(a, elev - d.slab, b, elev, fill="#9a9a9a", edge=INK, lw=0.18, z=3)
            if level is d.levels[0] and elev - d.slab > d.ground + TOL:      # the base a raised floor stands on
                sheet.box(a, d.ground, b, elev - d.slab, fill="#d8d4c8", edge=INK, lw=0.18, z=3)
        # When a cut crosses a supported ground terrace, show its paving (the
        # same surface the GLB builds from the yard to the finished floor).
        # Otherwise an elevated column base appears to float above the ground.
        if level["index"] == 0 and elev - d.ground > 0.01:
            for a, b, room in rooms:
                if id(room) in floor.open_air and any(room_columns(d.meta, room, d.room_h(room))):
                    sheet.box(a, d.ground, b, elev - 0.01, fill="#d8d4c8", edge=INK, lw=0.13, z=3)
        # Unlike furniture, columns are building elements, including under terraces.
        # Show only actual intersections; the four façades show the columns in projection.
        for x, z, width, depth, y, height in floor_columns(d, level):
            a, b, c0, c1 = (x, x + width, z, z + depth) if along_x else (z, z + depth, x, x + width)
            if c0 - TOL <= at <= c1 + TOL:
                sheet.box(a, y, b, y + height, fill=POCHE, edge=POCHE, lw=0.18, z=4)
        axis = "z" if along_x else "x"
        for w in floor.walls:
            height = d.wall_h(w, level)
            if w["axis"] != axis or not (w["a"] - t / 2 <= at <= w["b"] + t / 2) or height <= 0:
                continue
            gaps = [(elev + o["sill"], elev + o["head"], o) for o in floor.openings
                    if o["axis"] == axis and abs(o["fixed"] - w["fixed"]) < 0.01 and o["a"] < at < o["b"]]
            for v0, v1 in _cut(elev, elev + height, [(g[0], g[1]) for g in gaps]):
                sheet.box(w["fixed"] - t / 2, v0, w["fixed"] + t / 2, v1, fill=POCHE, edge=POCHE, lw=0.13, z=4)
            for v0, v1, o in gaps:
                v1 = min(v1, elev + height)
                colour = BLUE if o["kind"] == "window" else GREY
                for u in ((w["fixed"],) if o["kind"] == "window" else (w["fixed"] - t / 2, w["fixed"] + t / 2)):
                    sheet.line([P(u, v0), P(u, v1)], lw=0.25 if o["kind"] == "window" else 0.13, color=colour, z=4)
        for a, b, r in rooms:
            if id(r) in floor.open_air:
                continue
            name, room_w = room_name(r), (b - a) * sheet.k - 1.2
            for cap in (2.3, 2.0, 1.7, 1.4, 1.2):
                lines = wrap(name, cap, max(room_w, 1.0))
                if max(text_width(l, cap) for l in lines) <= room_w and len(lines) <= 3:
                    mid = P((a + b) / 2, elev + min(d.room_h(r), d.rise(level)) / 2)
                    for i, line in enumerate(lines):
                        sheet.text(mid[0], mid[1] + ((len(lines) - 1) / 2 - i) * cap * 1.8, line, cap=cap, color="#3c3c3c")
                    break
        if level["index"] < 0 and upper:             # what of a basement lies under the yard has its slab too
            for a, b in cut_plate(d.yard_slab(level)):
                sheet.box(a, upper["elev"] - d.slab, b, upper["elev"], fill="#9a9a9a", edge=INK, lw=0.18, z=3)
        for room, layout in d.stairs(level):
            x, z, w, dd = room["rect"]
            c0, c1 = (z, z + dd) if along_x else (x, x + w)
            if not c0 < at < c1:
                continue
            if (layout["along"] == "x") == along_x:      # the flights run along the sheet: their profile
                for flight in layout["flights"]:
                    points, here = [], flight["from"]
                    for u0, u1, height in flight["steps"]:
                        points += [P(u0, elev + here), P(u0, elev + height), P(u1, elev + height)]
                        here = height
                    cut_here = flight["v0"] <= at <= flight["v1"]
                    if points:
                        sheet.line(points, lw=0.35 if cut_here else 0.18, color=INK if cut_here else GREY, z=5)
                if layout["landing"]:
                    u0, u1, height = layout["landing"]
                    sheet.box(u0, elev + height - 0.15, u1, elev + height, fill="#bdbdbd", edge=INK, lw=0.18, z=5)
            else:                                        # seen end on: each tread a line
                for flight in layout["flights"]:
                    for _, _, height in flight["steps"]:
                        sheet.line([P(flight["v0"], elev + height), P(flight["v1"], elev + height)], lw=0.13, color=GREY, z=5)
                if layout["landing"]:
                    height = layout["landing"][2]
                    sheet.line([P(layout["room"][2], elev + height), P(layout["room"][3], elev + height)], lw=0.3, z=5)
    for roof in d.roofs:
        at_roof, spans = roof["elevation"], cut_plate(d.plate(roof))
        for a, b in spans:
            sheet.box(a, at_roof - d.slab, b, at_roof, fill="#9a9a9a", edge=INK, lw=0.18, z=3)
        for w_axis, fixed, a, b, height in d.roof_walls(roof):
            if w_axis == ("z" if along_x else "x") and a - t / 2 <= at <= b + t / 2:
                sheet.box(fixed - t / 2, at_roof, fixed + t / 2, at_roof + height, fill=POCHE, edge=POCHE, lw=0.13, z=4)
        if spans:
            marks.append((at_roof, d.roof_name(roof)))
    level_marks(sheet, marks, P(lo - 3.0, 0)[0] - 3.0, P(hi + 3.0, 0)[0] + 5.0)
    yard = P(lo - 1.2, d.ground)
    sheet.text(yard[0], yard[1] - 2.6, "منسوب الفناء", cap=1.5, color=GREY, ha="right")
    sheet.text(yard[0] + 1.0, yard[1] - 2.6, level_text(d.ground), cap=1.5, color=GREY, ha="left")
    sheet.notes += ["المناسيب والارتفاعات بالمتر من ملف المبنى: ارتفاع الدور %s، ارتفاع الجدار %s." % (_m(d.fh), _m(d.wh)),
                    *height_notes(d),
                    "المقطع %s-%s %s." % (cut["letter"], cut["letter"],
                                           ("على الخط z = %s منظورًا من الجنوب" if along_x else "على الخط x = %s منظورًا من الغرب") % _m(at))]
    sheet.finish()
    return sheet


# ── the four façades ─────────────────────────────────────────────────────────
# Live 2026-12-25: a customer asked for the four façades of six flats, and the set had
# plans and sections only. Each is drawn from the same boxes as the model, seen square on.
FACADE_FILL = {"glass": "#a9cbe0", "door": "#8f6f4d", "roller": "#b9bdc2", "stair": "#c9c7c2"}
FACADE_WALL = (0.945, 0.925, 0.875)
FACADE_PARTS = {"wall_ext": "wall", "wall_int": "wall", "slab": "wall", "roof": "wall", "parapet": "wall",
                "glass": "glass", "stair": "stair", "column": "wall"}
FACADE_NAMES = {"N": "الواجهة الشمالية", "E": "الواجهة الشرقية", "S": "الواجهة الجنوبية", "W": "الواجهة الغربية"}


def true_side(design, edge):
    """The compass side a plan edge faces, on a plan whose north is not up."""
    around = ("N", "E", "S", "W")
    return around[(around.index(edge) - design.north_deg() // 90) % 4]


def facade_faces(design, model, edge):
    """What stands in one façade, as (nearness, part, u0, v0, u1, v1): u runs to the right as the
    viewer sees it, v is the height. The yard, the fence and the furniture are left out."""
    d, out = design, []
    flip = -1.0 if edge in ("N", "E") else 1.0                   # east is on the left from the north
    towards = -1.0 if edge in ("N", "W") else 1.0
    level_line = edge in ("N", "S")

    def put(near, part, a, b, v0, v1):
        u0, u1 = sorted((flip * a, flip * b))
        if v1 - max(v0, d.ground) > TOL and u1 - u0 > TOL:
            out.append((round(near, 3), part, u0, max(v0, d.ground), u1, v1))

    for node, material, x0, y0, z0, x1, y1, z1 in model.boxes:
        part = ("facade_wall" if material == "facade_wall" else
                "facade_glass" if material == "facade_glass" else FACADE_PARTS.get(material))
        if node == "SITE" or part is None:
            continue
        a, b, c0, c1 = (x0, x1, z0, z1) if level_line else (z0, z1, x0, x1)
        put(max(towards * c0, towards * c1), part, a, b, y0, y1)
    for level in d.levels:
        floor, elev = d.floor(level), level["elev"]
        for o in floor.openings:                                 # a façade shows its doors closed
            if o["kind"] == "door" and (o["axis"] == "x") == level_line:
                put(towards * o["fixed"], "roller" if o["style"] == "roller" else "door", o["a"], o["b"], elev, elev + o["head"])
        for f in floor.features:                                 # a bay: its wall, seen flat
            points = [p for loop in f["band"]["loops"] for p in loop]
            along, across = (0, 1) if level_line else (1, 0)
            height = GUARD_H if f["low"] else floor.wall_top(f["room"])
            put(max(towards * p[across] for p in points), "wall", min(p[along] for p in points),
                max(p[along] for p in points), elev, elev + height)
    return out


def facade_sheet(design, model, edge, number):
    """One façade seen square on: walls, windows, doors and parapets, the nearer over the
    farther, with the storeys' heights and the building's width. None for a building with
    no wall, slab or roof to see (an open car park)."""
    d = design
    faces = facade_faces(d, model, edge)
    if not faces:
        return None
    side = true_side(d, edge)
    street = edge in d.streets()
    sheet = Sheet(d, FACADE_NAMES[side] + (" (على الشارع)" if street else ""), number, north=False)
    lo, hi = min(f[2] for f in faces), max(f[4] for f in faces)
    top = max(f[5] for f in faces)
    sheet.fit((lo - 3.0, d.ground - 1.2, hi + 3.0, top + 1.0), pad=(28, 14, 20, 8), plan=False)
    P = sheet.P
    sheet.box(lo - 3.0, d.ground - 0.5, hi + 3.0, d.ground, fill="#f1ede3", edge="none", z=1)
    planes = {}
    for near, part, *rect in faces:
        planes.setdefault((near, part), []).append(rect)
    front = max(near for near, _ in planes)
    for order, ((near, part), rects) in enumerate(sorted(planes.items(), key=lambda item: item[0][0])):
        region = Region(rects)
        if not region:
            continue
        behind = min(1.0, max(0.0, front - near - 0.3) / 12.0)   # a wall farther back is a little darker
        is_wall = part in ("wall", "facade_wall")
        color = FACADE_PRIMARY[d.appearance["primary"]][0][:3] if part == "facade_wall" else FACADE_WALL
        fill = (FACADE_GLASS[d.appearance["glass"]][1] if part == "facade_glass" else
                FACADE_FILL.get(part) or tuple(c * (1.0 - 0.16 * behind) for c in color))
        sheet.loops([[P(u, v) for u, v in loop] for loop in region.loops()], fill, edge=INK if is_wall else GREY,
                    lw=0.3 if is_wall and behind == 0.0 else 0.16, z=2 + 2.5 * order / len(planes))
        if part == "roller":
            for u0, v0, u1, v1 in rects:
                for k in range(1, int((v1 - v0) / 0.4) + 1):
                    if v0 + 0.4 * k < v1 - TOL:
                        sheet.line([P(u0, v0 + 0.4 * k), P(u1, v0 + 0.4 * k)], lw=0.1, color=GREY, z=2 + 2.5 * (order + 0.5) / len(planes))
    sheet.line([P(lo - 3.0, d.ground), P(hi + 3.0, d.ground)], lw=0.6, z=5)
    marks = [(level["elev"], level["name"]) for level in d.levels if level["elev"] >= d.ground]
    marks += [(d.ground, "منسوب الفناء"), (top, "أعلى الدروة" if top - d.top() > 0.3 else "السطح"), (min(top, d.top()), "السطح")]
    level_marks(sheet, [(h, name) for h, name in marks if name != "منسوب الفناء" or all(
        abs(h - other) > 0.3 for other, _ in marks if other != h)], P(lo - 3.0, 0)[0] - 3.0, P(hi + 3.0, 0)[0] + 5.0)
    sheet.dimension(P(lo, d.ground), P(hi, d.ground), -8.0, _m(hi - lo))
    sheet.notes += ["المناسيب والعرض بالمتر من ملف المبنى، والعرض من الوجه الخارجي للجدران.",
                    "تظهر الأبواب مغلقة. السور والمواقف والحديقة غير مرسومة هنا، وتجدها في مخطط الموقع.",
                    "مواد الواجهة وألوانها غير محددة، ويختارها المالك مع مكتبه الهندسي."]
    if d.appearance:
        shown = {part for _, part, *_ in faces}
        labels = []
        if "facade_wall" in shown:
            labels.append(FACADE_PRIMARY[d.appearance["primary"]][1])
        if "facade_glass" in shown:
            labels.append(FACADE_GLASS[d.appearance["glass"]][2])
        if labels:
            sheet.notes[-1] = ("مظهر عرضي معلن: " + "، ".join(labels) +
                               ". ألوان تقريبية فقط؛ لا مواصفات توريد أو خواص فنية أو بصرية معتمدة.")
    sheet.finish()
    return sheet


# The schedule uses the openings the plan actually draws, not a count of JSON
# records (the same door may have been declared from its two adjacent rooms).
OPENING_ROWS_PER_SHEET = 29


def opening_schedule(design):
    """Rows of nominal model widths, heights and sills, with default assumptions marked."""
    out = []
    for level in design.levels:
        floor = design.floor(level)
        def record(room, item, kind, width, height, sill, x, z, feature=""):
            assumed_h = _f(item.get("height")) is None or _f(item.get("height")) <= 0
            assumed_s = kind == "window" and _f(item.get("sill")) is None
            out.append({"level": level["name"], "room": room_name(room), "room_id": _text(room.get("id")),
                        "id": _text(item.get("id")) or "—", "kind": kind, "feature": feature, "x": x, "z": z,
                        "width": width, "height": height, "sill": sill, "assumed_height": assumed_h,
                        "assumed_sill": assumed_s})
        for opening in floor.openings:
            x, z = ((opening["c"], opening["fixed"]) if opening["axis"] == "x"
                    else (opening["fixed"], opening["c"]))
            record(opening["room"], opening["item"], opening["kind"], opening["w"],
                   opening["head"] - opening["sill"], opening["sill"], x, z)
        for feature in floor.features:
            for gap in feature["band"]["openings"]:
                item = _items_at(feature["item"], gap["key"], gap["index"])
                window = gap["key"] == "windows"
                kind = "window" if window else "opening" if GC.open_passage(item, design.industrial) else "door"
                sill = max(0.0, _f(item.get("sill"), 0.9)) if window else 0.0
                h = _f(item.get("height"))
                h = h if h and h > 0 else (1.4 if window else 2.1)
                first, last = gap["centre"][0], gap["centre"][-1]
                record(feature["room"], item, kind, gap["width"], h, sill,
                       (first[0] + last[0]) / 2, (first[1] + last[1]) / 2,
                       _text(feature["band"].get("id")))
    return out


def opening_schedule_sheet(design, rows, page, total):
    """A3 table, laid out right-to-left; dimensions are metres, not a fabrication schedule."""
    sheet = Sheet(design, "جدول الأبواب والنوافذ", "A-4%02d" % page, north=False)
    left, bottom, right, top = sheet.area
    sheet.text(right - 3, top - 5, "جدول الفتحات — الصفحة %d من %d" % (page, total), cap=3.3, ha="right", bold=True)
    cols = [("الدور", 43), ("الفراغ / المعرف", 68), ("الفتحة / النوع", 54),
            ("الموقع X / Z", 47), ("العرض", 24), ("الارتفاع", 24), ("الجلسة", 24)]
    edges, x = [right - 3], right - 3
    for _, w in cols:
        x -= w
        edges.append(x)
    y = top - 13
    row_h = 8.5
    sheet.box(edges[-1], y - row_h, edges[0], y, fill="#eeeeee", edge=INK, lw=0.15)
    for i, (title, _) in enumerate(cols):
        sheet.text((edges[i] + edges[i + 1]) / 2, y - row_h / 2, title, cap=1.9, bold=True)
    names = {"door": "باب", "window": "نافذة", "opening": "فتحة مرور"}
    for n, r in enumerate(rows):
        y -= row_h
        sheet.box(edges[-1], y - row_h, edges[0], y, fill="white" if n % 2 else "#f6f6f6", lw=0.10)
        cells = [r["level"], r["room"] + " / " + r["room_id"],
                 r["id"] + " / " + names[r["kind"]] + ((" / " + r["feature"]) if r["feature"] else ""),
                 _m(r["x"]) + " / " + _m(r["z"]),
                 _m(r["width"]), _m(r["height"]) + (" *" if r["assumed_height"] else ""),
                 _m(r["sill"]) + (" *" if r["assumed_sill"] else "")]
        for i, value in enumerate(cells):
            cx = (edges[i] + edges[i + 1]) / 2
            lines = wrap(value, 1.75, cols[i][1] - 4)
            cap = 1.75
            if len(lines) > 2:
                cap = 1.4
                lines = wrap(value, cap, cols[i][1] - 4)
            for j, line in enumerate(lines[:3]):
                sheet.text(cx, y - row_h / 2 + ((len(lines[:3]) - 1) / 2 - j) * cap * 1.65, line, cap=cap)
    for x in edges:
        sheet.line([(x, top - 13), (x, y - row_h)], lw=0.12, z=4)
    sheet.notes += ["كل الأبعاد بالمتر. الموقع مركز الفتحة في إحداثيات المخطط X / Z.",
                    "أبعاد اسمية في التصميم المبدئي، وليست قياس فتحة صافية بعد تركيب الإطار.",
                    "* قيمة افتراضية للرسم عند غياب المقاس من الملف. الجلسة صفر للأبواب.",
                    "تُراجع المقاسات والتفاصيل مع المكتب الهندسي قبل التنفيذ."]
    sheet.finish()
    return sheet


def draw_sheets(design, outputs, cuts, model):
    """plans.pdf and the plan, site, section and façade PNGs. Returns the sheets' names."""
    from matplotlib.backends.backend_pdf import PdfPages
    renders = os.path.join(outputs, "renders")
    os.makedirs(renders, exist_ok=True)
    made = [("site_plan", site_sheet(design, "A-100"))]
    for i, level in enumerate(design.levels):
        made.append(("plan_" + level["node"], plan_sheet(design, level, cuts, "A-1%02d" % (i + 1))))
    for i, cut in enumerate(cuts):
        made.append(("section_%d" % (i + 1), section_sheet(design, cut, "A-2%02d" % (i + 1))))
    for i, edge in enumerate(sorted(EDGES, key=lambda e: "NESW".index(true_side(design, e)))):
        sheet = facade_sheet(design, model, edge, "A-3%02d" % (i + 1))
        if sheet:
            made.append(("elevation_" + true_side(design, edge), sheet))
    schedule = opening_schedule(design)
    pages = math.ceil(len(schedule) / OPENING_ROWS_PER_SHEET)
    for i in range(pages):
        rows = schedule[i * OPENING_ROWS_PER_SHEET:(i + 1) * OPENING_ROWS_PER_SHEET]
        made.append(("opening_schedule_%d" % (i + 1), opening_schedule_sheet(design, rows, i + 1, pages)))
    with PdfPages(os.path.join(outputs, "plans.pdf"), metadata={"Title": design.name, "Creator": BRAND}) as pdf:
        for name, sheet in made:
            pdf.savefig(sheet.fig)
            sheet.png(os.path.join(renders, name + ".png"))
            sheet.fig.clear()
    return [name for name, _ in made]


# ── the model: boxes in metres (x east, y up, z south) ───────────────────────
OUTWARD = {"N": (0.0, -1.0), "S": (0.0, 1.0), "W": (-1.0, 0.0), "E": (1.0, 0.0)}
ITEMS = (("racks", "rack", None), ("stations", "furn", 0.9), ("furniture", "furn", 0.75), ("objects", "furn", 0.9))
FOV_DEG = 48.0


class Model:
    """The building as boxes and flat polygons, by node and material, and its cameras."""

    def __init__(self):
        self.colors = {}         # optional declared presentation-only palette
        self.boxes = []          # (node, material, x0, y0, z0, x1, y1, z1)
        self.tops = []           # (node, material, [(x, z)], y): a flat polygon seen from above (a ramp's: a y each)
        self.cameras = []        # (name, (x, y, z) eye, (x, y, z) target)

    def color(self, material):
        return self.colors.get(material, COLORS.get(material, COLORS["furn"]))

    def box(self, node, material, x0, y0, z0, x1, y1, z1):
        if x1 - x0 > 1e-4 and y1 - y0 > 1e-4 and z1 - z0 > 1e-4:
            self.boxes.append((node, material, x0, y0, z0, x1, y1, z1))


def _leaf(model, node, o, elev, t):
    """A door's leaf: open at a right angle to the side the sheets draw it (door_leaves),
    a roller's drum at the head, a sliding panel beside the opening."""
    side = door_into(o)
    top = elev + max(0.5, o["head"] - 0.03)

    def put(u0, u1, w0, w1, y0, y1, material="door"):
        """A box from u0 to u1 along the wall and w0 to w1 across it, from its centre line to the side it opens to."""
        c0, c1 = sorted((o["fixed"] + side * w0, o["fixed"] + side * w1))
        if o["axis"] == "x":
            model.box(node, material, u0, y0, c0, u1, y1, c1)
        else:
            model.box(node, material, c0, y0, u0, c1, y1, u1)

    if o["style"] == "roller":
        put(o["a"], o["b"], -t / 2 - 0.05, t / 2 + 0.05, max(elev + 0.5, top - 0.35), top + 0.03, "roller")
    elif o["style"] == "sliding":
        put(o["a"] - o["w"] / 2, o["a"] + 0.05, t / 2 + 0.02, t / 2 + 0.07, elev, top)
    for hinge, along, radius, _ in door_leaves(o):
        put(*sorted((hinge, hinge + along * 0.045)), t / 2, t / 2 + radius, elev, top)


def build_model(design, camera_rooms=()):
    """Every part of building.json as a box: slabs open over the stairs and the lifts, walls
    up to the slab over them with the openings cut, glass, door leaves, stairs, roofs with
    parapets, what stands in the rooms, and the site."""
    d, t, model = design, design.t, Model()
    if "primary" in d.appearance:
        model.colors["facade_wall"] = FACADE_PRIMARY[d.appearance["primary"]][0]
    if "glass" in d.appearance:
        model.colors["facade_glass"] = FACADE_GLASS[d.appearance["glass"]][0]
    for level in d.levels:
        floor, node, elev = d.floor(level), level["node"], level["elev"]
        for x0, z0, x1, z1 in d.plate(level).boxes():
            model.box(node, "slab", x0, elev - d.slab, z0, x1, elev, z1)
            if level is d.levels[0] and elev - d.slab > d.ground + TOL:      # its base, down to the yard
                model.box(node, "slab", x0, d.ground, z0, x1, elev - d.slab, z1)
        if level["index"] == 0 and elev - d.ground > 0.01:
            for r in floor.rooms:                     # a terrace or court on the ground: its paving
                if id(r) in floor.open_air:
                    x, z, w, dd = r["rect"]
                    surface = _room_surface(r)
                    material = SITE_STYLE[surface][1] if surface and not (
                        r.get("floor_color") or r.get("floor_finish") or r.get("floor_material")) else "paving"
                    model.box(node, material, x, d.ground, z, x + w, elev - 0.01, z + dd)
        for w in floor.walls:
            height = d.wall_h(w, level)
            if height <= 0:
                continue
            material = ("facade_wall" if "primary" in d.appearance else "wall_ext") if w["ext"] else "wall_int"
            a, b = w["a"] - t / 2, w["b"] + t / 2
            holes = [o for o in floor.openings if o["axis"] == w["axis"] and abs(o["fixed"] - w["fixed"]) < 0.01
                     and o["a"] < w["b"] + TOL and o["b"] > w["a"] - TOL]

            def put(u0, u1, y0, y1, material=material, thick=t, w=w):
                if w["axis"] == "x":
                    model.box(node, material, u0, y0, w["fixed"] - thick / 2, u1, y1, w["fixed"] + thick / 2)
                else:
                    model.box(node, material, w["fixed"] - thick / 2, y0, u0, w["fixed"] + thick / 2, y1, u1)

            for u0, u1 in _cut(a, b, [(o["a"], o["b"]) for o in holes]):
                put(u0, u1, elev, elev + height)
            spans = [(max(a, o["a"]), min(b, o["b"])) for o in holes]
            sharing, done = _sharing(spans), set()
            for k, o in enumerate(holes):
                u0, u1 = spans[k]
                sill, head = min(o["sill"], height), min(o["head"], height)
                if len(sharing[k]) == 1:
                    put(u0, u1, elev, elev + sill)
                    put(u0, u1, elev + head, elev + height)
                elif sharing[k][0] not in done:   # one over another: cut together, each by its own sill and head
                    done.add(sharing[k][0])
                    group = [(spans[j], (min(holes[j]["sill"], height), min(holes[j]["head"], height)))
                             for j in sharing[k]]
                    for p, q, y0, y1 in _stacked_pieces(group, height):
                        put(p, q, elev + y0, elev + y1)
                if o["kind"] == "window":
                    glass = "facade_glass" if w["ext"] and "glass" in d.appearance else "glass"
                    put(u0, u1, elev + sill, elev + head, glass, 0.04)
                elif o["kind"] == "door" and o["a"] >= w["a"] - TOL and o["a"] < w["b"]:
                    _leaf(model, node, o, elev, t)
        for room, layout in d.stairs(level):
            for flight in layout["flights"]:
                for u0, u1, top in flight["steps"]:
                    lo, hi = min(u0, u1), max(u0, u1)
                    base = max(0.0, top - max(2 * layout["each"], 0.32))
                    if layout["along"] == "z":
                        model.box(node, "stair", flight["v0"], elev + base, lo, flight["v1"], elev + top, hi)
                    else:
                        model.box(node, "stair", lo, elev + base, flight["v0"], hi, elev + top, flight["v1"])
            if layout["landing"]:
                u0, u1, top = layout["landing"]
                v0, v1 = layout["room"][2], layout["room"][3]
                if layout["along"] == "z":
                    model.box(node, "stair", v0, elev + top - 0.15, u0, v1, elev + top, u1)
                else:
                    model.box(node, "stair", u0, elev + top - 0.15, v0, u1, elev + top, v1)
        for x, z, width, depth, base, height in floor_columns(d, level):
            model.box(node, "column", x, base, z, x + width, base + height, z + depth)
        for r in floor.rooms:
            for key, material, usual in ITEMS:
                for item, rect in item_boxes(floor, r, key):
                    if key in ("objects", "furniture") and LIB.obj_kind(item) == "column":
                        continue
                    h = _f(item.get("h"), _f(item.get("height"), _f(item.get("height_m"))))
                    if not h or h <= 0:
                        h = usual or max(1.5, min(d.room_h(r) - 1.0, 9.0))
                    h = max(0.1, min(h, d.room_h(r) - 0.05))
                    x, z, w, depth = rect
                    y = elev + max(0, _f(item.get("y"), 0))
                    if y >= elev + d.room_h(r):
                        continue
                    if (item.get("kind") in ("table", "dining_table", "desk", "chair")
                            and min(w, depth) > 0.25 and h > 0.2):
                        # Keep the specified footprint and a clear space below the top.
                        leg = min(0.065, w / 8, depth / 8)
                        model.box(node, material, x, y + h - leg, z, x + w, y + h, z + depth)
                        for a in (x, x + w - leg):
                            for b in (z, z + depth - leg):
                                model.box(node, material, a, y, b, a + leg, y + h - leg, b + leg)
                    else:
                        model.box(node, material, x, y, z, x + w, y + h, z + depth)
    for roof in d.roofs:
        at = roof["elevation"]
        for x0, z0, x1, z1 in d.plate(roof).boxes():
            model.box("ROOF", "roof", x0, at - d.slab, z0, x1, at, z1)
        for axis, fixed, a, b, height in d.roof_walls(roof):
            (x0, x1), (z0, z1) = ((a - t / 2, b + t / 2), (fixed - t / 2, fixed + t / 2)) if axis == "x" else (
                (fixed - t / 2, fixed + t / 2), (a - t / 2, b + t / 2))
            model.box("ROOF", "parapet", x0, at, z0, x1, at + height, z1)
    _site_model(d, model)
    _cameras(d, model, camera_rooms)
    return model


def _level_approach(d, shaped):
    """A declared level walk straight from a measured gate to the main door.

    The yard is drawn below the slab and successive surface markers get a
    small height offset. Neither is a surveyed level. Replace the two markers
    by one flush surface only when the plan describes that whole route.
    """
    if not d.access or d.access["problems"] or not d.access["walls"]:
        return None
    def level_walk(f):
        if _feature_kind(f) not in ("path", "walkway", "paving"):
            return False
        if "step_free" in f:
            return f["step_free"] is True
        name = str(f.get("name", ""))
        if re.search(r"غير|منحدر|درجتين|\b(?:not|ramp|slope|stairs)\b", name, re.I):
            return False
        return re.search(r"(?:^|\s)(?:ال)?مستو(?:ي|ية)\b|دون درجات|بدون درجات|"
                         r"\bstep[ -]free\b|\blevel (?:walk|path)", name, re.I)

    walks = {id(f): f for _, _, f, (form, _) in shaped if form == "rect" and level_walk(f)}
    entry = d.main_entrance() if walks else None
    if not entry:
        return None
    level, door, outward = entry
    if level["index"] != 0 or level["elev"] != 0 or door["sill"] != 0 or d.ground < -0.15 - TOL:
        return None                 # over a lower yard the way in climbs
    edge = door["edge"]
    if OUTWARD[edge] != outward:
        return None
    along_x = edge in ("N", "S")
    limit = d.plot[3] if along_x else d.plot[2]
    face = door["fixed"] + (outward[1] if along_x else outward[0]) * d.t / 2
    thickness = d.access["thickness_m"]

    def strip(start, width, a, b):
        # a and b are measured inward from the plot edge.
        if edge in ("S", "E"):
            a, b = limit - b, limit - a
        return (start, a, width, b - a) if along_x else (a, start, b - a, width)

    def matches(f, expected):
        return (not any(k in f for k in ("elevation", "elevation_m", "slope", "rise", "height_m", "y"))
                and all(abs(a - b) <= TOL for a, b in zip(_rect(f), expected)))

    depth = limit - face if edge in ("S", "E") else face
    if not thickness < depth <= limit:
        return None
    for gate in d.access["gates"]:
        if gate["edge"] != edge or gate["use"] != "pedestrian":
            continue
        width = gate["width"]
        start = gate["x"] - width / 2
        if door["a"] < start - TOL or door["b"] > start + width + TOL:
            continue
        path = strip(start, width, thickness, depth)
        if not any(matches(f, path) for f in walks.values()):
            continue
        gate_rect = strip(start, width, 0, thickness)
        route = strip(start, width, 0, depth)
        replaced = set()
        for _, _, feature, (form, value) in shaped:
            if form != "rect":
                return None
            if ((id(feature) in walks and matches(feature, path)) or
                    (_boundary_gate(feature) and matches(feature, gate_rect))):
                replaced.add(id(feature))
            elif _overlap(route, value) > 1e-8:
                return None  # crossing another feature needs individual grading
        for x0, z0, x1, z1 in d.floor(level).footprint():
            if _overlap(route, (x0, z0, x1 - x0, z1 - z0)) > 1e-8:
                return None
        return route, replaced
    return None


def _climb(d, feature):
    """(low, high, way up, treads; None for a ramp) of a ramp, steps or a landing over a yard the site states
    lower than the usual 0.15 m, or None: those keep their flat surface."""
    if d.ground >= -0.15 - TOL:
        return None
    from acs_site_features import survey
    entry = next(iter(survey({"w": d.site.get("w"), "d": d.site.get("d"), "features": [feature],
                              "ground_level_m": d.ground})[0]), {})
    if entry.get("kind") in ("ramp", "steps"):
        low, high, way = entry.get("from_m"), entry.get("to_m"), entry.get("direction")
        if low is None or high is None or way is None or high - low < TOL:
            return None
        return max(low, d.ground), high, way, max(1, entry.get("risers") or 1) if entry["kind"] == "steps" else None
    level = entry.get("level_m")
    return (d.ground, level, "E", 1) if level is not None and level > d.ground + 0.05 else None


def _surface_layers(markers, climbs):
    """Display heights for overlapping flat markers, never a change of grade.
    Touching or remote surfaces share a plane. Bound the separation of even
    a dense stack to 4 mm, below the next distinct finish in SITE_STYLE."""
    planes, layers, deepest = {}, {}, {}
    lawns, grass = [], SITE_STYLE["garden"][2]
    for i, ((form, value), material, height, feature) in enumerate(markers):
        if form == "rect" and (material in ("canopy", "wall_ext") or id(feature) in climbs):
            continue
        box = value
        if form == "poly":  # Conservative bounds for arbitrary polygons and circles.
            xs, zs = zip(*value)
            box = (min(xs), min(zs), max(xs) - min(xs), max(zs) - min(zs))
        # Inset paths and parking must still show on a broad lawn. Keep
        # measured grades, pool water, decks and raised planters separate.
        if height == grass and material == "grass":
            lawns.append(box)
        elif (height < grass and material in ("asphalt", "paving")
              and any(_overlap(box, lawn) > 1e-9 for lawn in lawns)):
            height = grass
        same = planes.setdefault(height, [])
        layer = 1 + max((level for other, level in same if _overlap(box, other) > 1e-9), default=-1)
        same.append((box, layer))
        deepest[height] = max(deepest.get(height, 0), layer)
        layers[i] = (height, layer)
    return {i: h + layer * min(0.002, 0.004 / max(1, deepest[h])) for i, (h, layer) in layers.items()}


def _site_model(d, model):
    plot = d.plot or (d.box[0] - 4.0, d.box[1] - 4.0, d.box[2] + 4.0, d.box[3] + 4.0)
    y = d.ground
    model.box("SITE", "ground", plot[0], y - 0.3, plot[1], plot[2], y, plot[3])
    for edge in d.streets():
        band = max(4.0, min(d.street_width(edge) or 10.0, 30.0))
        x0, z0, x1, z1 = {"N": (plot[0] - band, plot[1] - band, plot[2] + band, plot[1]),
                          "S": (plot[0] - band, plot[3], plot[2] + band, plot[3] + band),
                          "W": (plot[0] - band, plot[1], plot[0], plot[3]),
                          "E": (plot[2], plot[1], plot[2] + band, plot[3])}[edge]
        model.box("SITE", "asphalt", x0, y - 0.3, z0, x1, y - 0.04, z1)
    shaped = []
    for feature in d.features:
        shape = _feature_shape(feature)
        if shape and shape[0] == "rect" and measured_site_form(feature):
            x, z, w, depth = shape[1]
            _, material, height = _feature_style(feature, d.industrial)
            if d.plot and min(x, z, d.plot[2]-x-w, d.plot[3]-z-depth) >= -.01:
                # A canopy's height measures its top. Its panel is schematic.
                base = max(0, height - .15) if material == "canopy" else 0
                model.box("SITE", material, x, y+base, z, x+w, y+height, z+depth)
            continue
        # A plan-only accessory must not alter the height of a real surface.
        if shape and shape[0] != "line" and not is_site_fixture(feature, d.industrial):
            area = shape[1][2] * shape[1][3] if shape[0] == "rect" else 1e9
            shaped.append((-area, len(shaped), feature, shape))
    climbs = {id(f): climb for _, _, f, _ in shaped if (climb := _climb(d, f))}
    approach = _level_approach(d, shaped)
    if approach:
        (x, z, width, depth), replaced = approach
        model.box("SITE", "paving", x, y, z, x + width, 0.0, z + depth)
    markers = []
    for _, _, feature, shape in sorted(shaped, key=lambda item: item[:2]):
        if approach and id(feature) in replaced:
            continue
        _, material, height = _feature_style(feature, d.industrial)
        if material is not None:
            markers.append((shape, material, max(0.02, height), feature))
    heights = _surface_layers(markers, climbs)
    for i, ((form, value), material, height, feature) in enumerate(markers):
        top = y + heights.get(i, height)
        if form == "poly":
            model.tops.append(("SITE", material, [(float(px), float(pz)) for px, pz in value], top))
            continue
        x, z, w, dd = value
        if material == "canopy":
            model.box("SITE", "canopy", x, y + 2.6, z, x + w, y + 2.75, z + dd)
            for px, pz in ((x, z), (x + w - 0.12, z), (x, z + dd - 0.12), (x + w - 0.12, z + dd - 0.12)):
                model.box("SITE", "canopy", px, y, pz, px + 0.12, y + 2.6, pz + 0.12)
        elif material == "wall_ext":
            model.box("SITE", "wall_ext", x, y, z, x + w, y + 2.8, z + dd)
        elif climbs.get(id(feature)):
            low, high, way, risers = climbs[id(feature)]
            along_x, lift = way in ("E", "W"), 1
            if risers is None:                            # a ramp: one slope over a core that stays under it
                risers, lift = max(1, int(math.ceil((high - low) / 0.05))), 0
                corners = [(x, z), (x, z + dd), (x + w, z + dd), (x + w, z)]
                upper = {"E": (2, 3), "W": (0, 1), "S": (1, 2), "N": (3, 0)}[way]
                model.tops.append(("SITE", material, corners, [high if k in upper else low for k in range(4)]))
            run = (w if along_x else dd) / risers
            for step in range(risers):                    # each tread stands on the yard
                at = step if way in ("E", "S") else risers - 1 - step
                box = (x + at * run, z, x + (at + 1) * run, z + dd) if along_x else (
                    x, z + at * run, x + w, z + (at + 1) * run)
                model.box("SITE", material, box[0], y, box[1], box[2],
                          low + (high - low) * (step + lift) / risers, box[3])
        else:
            model.box("SITE", material, x, y, z, x + w, top, z + dd)
    if d.access:
        for wall in d.access["walls"]:
            x, z, w, depth = wall["rect"]
            model.box("SITE", "boundary", x, y, z, x + w, y + d.access["height_m"], z + depth)
        return
    high = _f(d.site.get("boundary_wall_h"), 2.4 if d.site.get("boundary_wall") is True else None)
    if d.plot and d.site.get('boundary_wall') is not False and high and 0 < high <= 6:
        gates = {}
        for feature in d.features:
            span = _gate_span(feature, plot) if _boundary_gate(feature) else None
            if span:
                edge = _gate_edge(feature, plot)
                gates.setdefault(edge, []).append((min(span[0][0], span[1][0]), max(span[0][0], span[1][0]))
                                                  if edge in ("N", "S") else (min(span[0][1], span[1][1]), max(span[0][1], span[1][1])))
        for edge in EDGES:
            lo, hi = (plot[0], plot[2]) if edge in ("N", "S") else (plot[1], plot[3])
            for a, b in _cut(lo, hi, gates.get(edge, [])):
                if edge == "N":
                    model.box("SITE", "boundary", a, y, plot[1], b, y + high, plot[1] + 0.2)
                elif edge == "S":
                    model.box("SITE", "boundary", a, y, plot[3] - 0.2, b, y + high, plot[3])
                elif edge == "W":
                    model.box("SITE", "boundary", plot[0], y, a, plot[0] + 0.2, y + high, b)
                else:
                    model.box("SITE", "boundary", plot[2] - 0.2, y, a, plot[2], y + high, b)


def _frame(d):
    """What the outside views look at: (centre x, centre z, radius, height, outward of the entrance, sideways)."""
    cx, cz = (d.box[0] + d.box[2]) / 2, (d.box[1] + d.box[3]) / 2
    height = d.top() + d.parapet - d.ground
    radius = math.hypot(d.box[2] - d.box[0], d.box[3] - d.box[1]) / 2 + 0.35 * height
    entrance = d.main_entrance()
    if entrance:
        out = entrance[2]
    else:
        out = OUTWARD[(d.streets() or ["S"])[0]]
    return cx, cz, radius, height, out, (-out[1], out[0])


def _orbit(d, turn_deg, lift_deg, margin=1.12, radius=None):
    """An eye that sees the whole building: turned from the entrance side, lifted above the ground."""
    cx, cz, own, height, out, _ = _frame(d)
    radius = radius or own
    turn, lift = math.radians(turn_deg), math.radians(lift_deg)
    hx = out[0] * math.cos(turn) - out[1] * math.sin(turn)
    hz = out[0] * math.sin(turn) + out[1] * math.cos(turn)
    far = margin * radius / math.sin(math.radians(FOV_DEG) / 2)
    target = (cx, d.ground + 0.4 * height, cz)
    return ((cx + hx * far * math.cos(lift), target[1] + far * math.sin(lift), cz + hz * far * math.cos(lift)), target)


def _cameras(d, model, camera_rooms=()):
    """The cameras the page offers: above, the entrance, inside the main rooms, a street corner."""
    cx, cz, radius, height, out, side = _frame(d)
    model.cameras.append(("CAM_01_من أعلى", *_orbit(d, 25, 52)))
    entrance = d.main_entrance()
    eye_y = d.ground + 1.6
    if entrance:
        _, o, _ = entrance
        door = (o["c"], o["fixed"]) if o["axis"] == "x" else (o["fixed"], o["c"])
        back = max(6.0, min(1.3 * height + 4.0, 28.0))
        if d.plot:                                # stay on the plot or its street
            edge = {(0.0, -1.0): door[1] - d.plot[1], (0.0, 1.0): d.plot[3] - door[1],
                    (-1.0, 0.0): door[0] - d.plot[0], (1.0, 0.0): d.plot[2] - door[0]}.get((float(out[0]), float(out[1])))
            if edge is not None and edge > 3.0:
                back = min(back, edge + 6.0)
        eye = (door[0] + out[0] * back + side[0] * back * 0.2, eye_y, door[1] + out[1] * back + side[1] * back * 0.2)
        model.cameras.append(("CAM_02_المدخل", eye, (door[0], d.ground + min(0.45 * height, 3.0), door[1])))
    else:
        model.cameras.append(("CAM_02_المدخل", *_orbit(d, 0, 8)))
    ground = d.street_level()
    floor = d.floor(ground)
    wanted = [r for rid in camera_rooms for r in floor.inside if str(r.get("id")) == str(rid)]
    if not wanted:
        main = [r for r in floor.inside if any(word in RF._role(r) for word in MAIN_ROLES)]
        wanted = sorted(main or floor.inside, key=lambda r: -r["rect"][2] * r["rect"][3])[:2]
    number = 3
    for r in wanted[:3]:
        x, z, w, dd = r["rect"]
        inset = min(0.7, w / 4, dd / 4) + t_half(d)
        eye = (x + inset, ground["elev"] + 1.6, z + dd - inset)
        model.cameras.append(("CAM_%02d_%s" % (number, room_name(r)), eye, (x + w - inset, ground["elev"] + 1.2, z + inset)))
        number += 1
    model.cameras.append(("CAM_%02d_من الخارج" % number, *_orbit(d, 205, 16)))


def t_half(d):
    return d.t / 2


# ── model.glb ────────────────────────────────────────────────────────────────
_FACES = (       # a face's normal, then its corners counter-clockwise from outside: low 0 or high 1 on x, y, z
    ((1, 0, 0), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))),
    ((-1, 0, 0), ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0))),
    ((0, 1, 0), ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0))),
    ((0, -1, 0), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))),
    ((0, 0, 1), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))),
    ((0, 0, -1), ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0))),
)


def _quads(boxes):
    """The faces of boxes [(x0, y0, z0, x1, y1, z1)]: corners (n, 6, 4, 3) and the six normals."""
    import numpy as np
    corners = np.asarray(boxes, dtype=np.float64).reshape(-1, 2, 3)
    pick = np.array([face for _, face in _FACES])
    return corners[:, pick, np.arange(3)], np.array([normal for normal, _ in _FACES], dtype=np.float64)


def _heights(points, y):
    """One height for each corner of a polygon seen from above."""
    return list(y) if isinstance(y, (list, tuple)) else [y] * len(points)


def _triangles(points):
    """Index triples that fill a simple polygon [(x, z)] (ear clipping)."""
    n = len(points)
    area = sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1] for i in range(n))
    order = list(range(n)) if area > 0 else list(range(n))[::-1]
    out = []

    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    for _ in range(n * n + 8):
        if len(order) <= 3:
            break
        for i in range(len(order)):
            ia, ib, ic = order[i - 1], order[i], order[(i + 1) % len(order)]
            a, b, c = points[ia], points[ib], points[ic]
            if turn(a, b, c) <= 1e-12:
                continue
            if any(turn(a, b, points[k]) >= 0 and turn(b, c, points[k]) >= 0 and turn(c, a, points[k]) >= 0
                   for k in order if k not in (ia, ib, ic)):
                continue
            out.append((ia, ib, ic))
            del order[i]
            break
        else:
            break
    if len(order) == 3:
        out.append(tuple(order))
    return out


def _camera_matrix(eye, target):
    """A glTF node matrix (column-major) that looks from eye to target, y up."""
    f = [target[i] - eye[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in f)) or 1.0
    f = [v / n for v in f]
    r = [f[1] * 0 - f[2] * 1, f[2] * 0 - f[0] * 0, f[0] * 1 - f[1] * 0]      # f × (0, 1, 0)
    n = math.sqrt(sum(v * v for v in r))
    r = [v / n for v in r] if n > 1e-9 else [1.0, 0.0, 0.0]
    u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]]
    return [r[0], r[1], r[2], 0.0, u[0], u[1], u[2], 0.0, -f[0], -f[1], -f[2], 0.0, eye[0], eye[1], eye[2], 1.0]


def write_glb(design, model, path):
    """model.glb: a node for every storey (L0, L1 ..., B1), ROOF and SITE, each
    with one mesh a material named <node>_<material>, and the named cameras."""
    import numpy as np
    groups = {}
    for node, material, *box in model.boxes:
        groups.setdefault((node, material), ([], []))[0].append(box)
    for node, material, points, y in model.tops:
        groups.setdefault((node, material), ([], []))[1].append((points, y))
    binary, views, accessors = bytearray(), [], []

    def accessor(array, kind, target):
        data = array.tobytes()
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data), "target": target})
        binary.extend(data)
        binary.extend(b"\0" * (-len(binary) % 4))
        entry = {"bufferView": len(views) - 1, "componentType": 5126 if array.dtype == np.float32 else 5125,
                 "count": int(array.shape[0]), "type": kind}
        if kind == "VEC3" and target == 34962 and array.dtype == np.float32:
            entry["min"], entry["max"] = [float(v) for v in array.min(axis=0)], [float(v) for v in array.max(axis=0)]
        accessors.append(entry)
        return len(accessors) - 1

    order = [l["node"] for l in d_levels(design)] + ["ROOF", "SITE"]
    materials, meshes, nodes, roots = [], [], [], []
    for parent in order:
        children = []
        for (node, material), (boxes, tops) in sorted(groups.items(), key=lambda item: item[0][1]):
            if node != parent:
                continue
            positions, normals, indices, count = [], [], [], 0
            if boxes:
                quads, face_normals = _quads(boxes)
                positions.append(quads.reshape(-1, 3))
                normals.append(np.broadcast_to(face_normals[None, :, None, :], quads.shape).reshape(-1, 3))
                base = np.arange(quads.shape[0] * 6, dtype=np.int64)[:, None] * 4
                indices.append((base + np.array([0, 1, 2, 0, 2, 3])).reshape(-1))
                count = quads.shape[0] * 24
            for points, y in tops:
                positions.append(np.array([(px, h, pz) for (px, pz), h in zip(points, _heights(points, y))], dtype=np.float64))
                normals.append(np.tile(np.array([0.0, 1.0, 0.0]), (len(points), 1)))
                for a, b, c in _triangles(points):
                    (ax, az), (bx, bz), (px, pz) = points[a], points[b], points[c]
                    up = (bz - az) * (px - ax) - (bx - ax) * (pz - az)
                    indices.append(np.array([a, b, c] if up > 0 else [a, c, b], dtype=np.int64) + count)
                count += len(points)
            if not indices:
                continue
            if material not in materials:
                materials.append(material)
            name = "%s_%s" % (node, material)
            meshes.append({"name": name, "primitives": [{
                "attributes": {"POSITION": accessor(np.concatenate(positions).astype(np.float32), "VEC3", 34962),
                               "NORMAL": accessor(np.concatenate(normals).astype(np.float32), "VEC3", 34962)},
                "indices": accessor(np.concatenate(indices).astype(np.uint32), "SCALAR", 34963),
                "material": materials.index(material), "mode": 4}]})
            nodes.append({"name": name, "mesh": len(meshes) - 1})
            children.append(len(nodes) - 1)
        if children:
            nodes.append({"name": parent, "children": children})
            roots.append(len(nodes) - 1)
    cameras = []
    for name, eye, target in model.cameras:
        cameras.append({"name": name, "type": "perspective",
                        "perspective": {"yfov": math.radians(FOV_DEG), "aspectRatio": 1.5, "znear": 0.05, "zfar": 3000.0}})
        nodes.append({"name": name, "camera": len(cameras) - 1, "matrix": _camera_matrix(eye, target)})
        roots.append(len(nodes) - 1)
    doc = {"asset": {"version": "2.0", "generator": "ACS Designer drawing kit %d" % VERSION},
           "scene": 0, "scenes": [{"name": design.name, "nodes": roots}], "nodes": nodes, "meshes": meshes,
           "materials": [{"name": m, "doubleSided": True,
                          "pbrMetallicRoughness": {"baseColorFactor": list(model.color(m)),
                                                   "metallicFactor": 0.0, "roughnessFactor": 0.85},
                          **({"alphaMode": "BLEND"} if model.color(m)[3] < 1 else {})} for m in materials],
           "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(binary)}]}
    if cameras:
        doc["cameras"] = cameras
    if design.appearance:
        for material in doc["materials"]:
            spec = {"facade_wall": "primary", "facade_glass": "glass"}.get(material["name"])
            if spec in design.appearance:
                material["extras"] = {"acs_visual_only": True, "acs_facade_appearance": design.appearance[spec]}
    text = json.dumps(doc, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as handle:
        handle.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(text) + 8 + len(binary)))
        handle.write(struct.pack("<II", len(text), 0x4E4F534A))
        handle.write(text)
        handle.write(struct.pack("<II", len(binary), 0x004E4942))
        handle.write(bytes(binary))
    return {"nodes": [nodes[i]["name"] for i in roots if "camera" not in nodes[i]],
            "cameras": [c["name"] for c in cameras], "boxes": len(model.boxes)}


def d_levels(design):
    return sorted(design.levels, key=lambda l: l["index"])


# ── plans.dxf ────────────────────────────────────────────────────────────────
DXF_LAYERS = (("A-WALL", 7), ("A-DOOR", 30), ("A-GLAZ", 5), ("A-STAIR", 8), ("A-AREA-IDEN", 3),
              ("A-ANNO-DIMS", 2), ("A-ANNO-TEXT", 1), ("A-SITE", 94))
ITEM_LAYERS = {"A-FURN": 8, "A-EQPM": 5, "A-COLS": 7}
DXF_GAP_M = 6.0            # between two floors' blocks on the drawing


def feature_dxf(block, floor, text):
    """A floor's bays and chamfers in its DXF block: each wall band as a closed
    polyline with its arcs as bulges (y north, so each bulge turns the other way),
    a solid corner, the doors' leaves and swings, the windows' three lines, and each
    feature's clear sizes."""
    if not floor.features:
        return
    def poly(points, layer, closed=True):
        block.add_lwpolyline([(p[0], -p[1], -(p[2] if len(p) > 2 else 0.0)) for p in points], format="xyb",
                             close=closed, dxfattribs={"layer": layer})
    for f in floor.features:
        band = f["band"]
        for loop in band["loops"]:
            poly(loop, "A-WALL")
        if band["solid"]:
            poly(band["solid"], "A-WALL")
        for gap in band["openings"]:
            if gap["key"] == "windows":
                for face in (gap["inner"], gap["centre"], gap["outer"]):
                    poly(face, "A-GLAZ", closed=False)
                continue
            for end in (0, -1):                                   # the jambs
                block.add_line((gap["inner"][end][0], -gap["inner"][end][1]), (gap["outer"][end][0], -gap["outer"][end][1]),
                               dxfattribs={"layer": "A-DOOR"})
            for hinge, opened, closed, radius in feature_leaves(floor, f, gap):
                block.add_line((hinge[0], -hinge[1]), (opened[0], -opened[1]), dxfattribs={"layer": "A-DOOR"})
                a0 = math.degrees(math.atan2(-(opened[1] - hinge[1]), opened[0] - hinge[0]))
                a1 = math.degrees(math.atan2(-(closed[1] - hinge[1]), closed[0] - hinge[0]))
                start, end = (a0, a1) if (a1 - a0) % 360 <= 180 else (a1, a0)
                block.add_arc((hinge[0], -hinge[1]), radius, start, end, dxfattribs={"layer": "A-DOOR"})
    for room, lines, (ax, az), (dx, dz), gap in feature_words(floor):
        high = 0.2
        half_w, half_h = max(len(line) for line in lines) * high * 0.3, len(lines) * high * 0.75
        reach = gap + abs(dx) * half_w + abs(dz) * half_h
        for i, line in enumerate(lines):
            text(block, line, ax + dx * reach, az + dz * reach + (i - (len(lines) - 1) / 2) * high * 1.5, high,
                 "A-ANNO-DIMS")


def write_dxf(design, path):
    """plans.dxf (R2018, metres): one block a floor, laid side by side from west
    to east, and the site as its own block. In a block x runs east and y north,
    so a point (x, z) of building.json is drawn at (x, -z).
    Returns the blocks' names in the order they are laid."""
    import ezdxf
    d, t = design, design.t
    doc = ezdxf.new("R2018", setup=True)
    doc.units = 6                                           # metres
    doc.header["$MEASUREMENT"] = 1
    for name, colour in DXF_LAYERS:
        doc.layers.add(name, color=colour)
    if "ACS_AR" not in doc.styles:
        doc.styles.add("ACS_AR", font="arial.ttf")
    space = doc.modelspace()

    def text(block, value, x, z, height, layer, align="MIDDLE_CENTER"):
        from ezdxf.enums import TextEntityAlignment
        entity = block.add_text(str(value), dxfattribs={"layer": layer, "height": height, "style": "ACS_AR"})
        entity.set_placement((x, -z), align=getattr(TextEntityAlignment, align))

    def loop(block, x0, z0, x1, z1, layer):
        block.add_lwpolyline([(x0, -z0), (x1, -z0), (x1, -z1), (x0, -z1)], close=True, dxfattribs={"layer": layer})

    def dim(block, a, b, z, label, vertical=False):
        """A dimension as lines and text: read the same in every viewer."""
        p0, p1 = ((z, -a), (z, -b)) if vertical else ((a, -z), (b, -z))
        block.add_line(p0, p1, dxfattribs={"layer": "A-ANNO-DIMS"})
        for p in (p0, p1):
            tick = ((p[0] - 0.15, p[1]), (p[0] + 0.15, p[1])) if vertical else ((p[0], p[1] - 0.15), (p[0], p[1] + 0.15))
            block.add_line(*tick, dxfattribs={"layer": "A-ANNO-DIMS"})
        mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
        entity = block.add_text(label, dxfattribs={"layer": "A-ANNO-DIMS", "height": 0.25, "style": "ACS_AR",
                                                   "rotation": 90 if vertical else 0})
        from ezdxf.enums import TextEntityAlignment
        entity.set_placement((mid[0] - 0.2, mid[1]) if vertical else (mid[0], mid[1] + 0.2),
                             align=TextEntityAlignment.BOTTOM_CENTER)

    def stamp(block, x, z, title):
        text(block, title, x, z, 0.45, "A-ANNO-TEXT", "TOP_LEFT")
        text(block, STAMP_AR, x, z + 0.9, 0.28, "A-ANNO-TEXT", "TOP_LEFT")
        text(block, STAMP_EN, x, z + 1.5, 0.24, "A-ANNO-TEXT", "TOP_LEFT")

    names, cursor = [], 0.0
    box = d.plot or d.box
    width = (box[2] - box[0]) + DXF_GAP_M

    site = doc.blocks.new("SITE")
    if d.plot:
        loop(site, *d.plot, "A-SITE")
        backs = d.setbacks()
        if backs:
            loop(site, d.plot[0] + backs.get("W", 0.0), d.plot[1] + backs.get("N", 0.0),
                 d.plot[2] - backs.get("E", 0.0), d.plot[3] - backs.get("S", 0.0), "A-SITE")
        dim(site, d.plot[0], d.plot[2], d.plot[3] + 1.2, _m(d.plot[2] - d.plot[0]) + " م")
        dim(site, d.plot[1], d.plot[3], d.plot[0] - 1.2, _m(d.plot[3] - d.plot[1]) + " م", vertical=True)
    ground = d.street_level()
    for x0, z0, x1, z1 in d.floor(ground).footprint():
        loop(site, x0, z0, x1, z1, "A-WALL")
    for feature in d.features:
        shape = _feature_shape(feature)
        if not shape:
            continue
        kind, value = shape
        points = ([(value[0], value[1]), (value[0] + value[2], value[1]), (value[0] + value[2], value[1] + value[3]),
                   (value[0], value[1] + value[3])] if kind == "rect" else list(value))
        site.add_lwpolyline([(x, -z) for x, z in points], close=kind != "line", dxfattribs={"layer": "A-SITE"})
        label = _text(feature.get("name") or feature.get("label") or "", 40)
        if label and kind != "line":
            text(site, label, sum(q[0] for q in points) / len(points), sum(q[1] for q in points) / len(points), 0.3, "A-SITE")
    for layer, rects, colour in (("A-SITE-WALL", [w["rect"] for w in d.access["walls"]] if d.access else [], 7),
                                 ("A-SITE-PARKING", d.stalls, 8)):
        if rects:
            doc.layers.add(layer, color=colour)
            for x, z, w, depth in rects:
                loop(site, x, z, x + w, z + depth, layer)
    if d.access:
        if d.access["gates"]:
            doc.layers.add("A-SITE-GATE", color=1)
            for (x0, z0), (x1, z1) in _site_openings(d):
                site.add_line((x0, -z0), (x1, -z1), dxfattribs={"layer": "A-SITE-GATE"})
    stamp(site, box[0], box[3] + 2.4, "الموقع العام - " + d.name)
    space.add_blockref("SITE", (cursor, 0.0))
    names.append("SITE")
    cursor += width

    for level in d.levels:
        floor, name = d.floor(level), "FLOOR_" + level["node"]
        block = doc.blocks.new(name)
        for x0, z0, x1, z1 in floor.wall_rects():
            loop(block, x0, z0, x1, z1, "A-WALL")
        feature_dxf(block, floor, text)
        for room in floor.rooms:
            for key, _, _ in ITEMS:
                for item, (x, z, w, depth) in item_boxes(floor, room, key):
                    layer = ("A-COLS" if key in ("objects", "furniture") and LIB.obj_kind(item) == "column"
                             else "A-EQPM" if key in ("racks", "stations") else "A-FURN")
                    # Empty layers change every later DXF handle, even on an unfurnished plan.
                    if layer not in doc.layers:
                        doc.layers.add(layer, color=ITEM_LAYERS[layer])
                    loop(block, x, z, x + w, z + depth, layer)
        for o in floor.openings:
            along_x = o["axis"] == "x"
            a, b, f = o["a"], o["b"], o["fixed"]
            if o["kind"] == "window":
                for off in (-t / 2, 0.0, t / 2):
                    p0, p1 = ((a, -(f + off)), (b, -(f + off))) if along_x else ((f + off, -a), (f + off, -b))
                    block.add_line(p0, p1, dxfattribs={"layer": "A-GLAZ"})
                continue
            for u in (a, b):                                  # the jambs
                p0, p1 = ((u, -(f - t / 2)), (u, -(f + t / 2))) if along_x else ((f - t / 2, -u), (f + t / 2, -u))
                block.add_line(p0, p1, dxfattribs={"layer": "A-DOOR"})
            if o["kind"] != "door":
                continue                                      # an open passage: its jambs and no leaf
            for hinge, turn, reach, into in door_leaves(o):    # from the wall's face, as on the sheets
                f0 = f + into * t / 2
                hx, hz = (hinge, f0) if along_x else (f0, hinge)
                tip = (hx, hz + into * reach) if along_x else (hx + into * reach, hz)
                block.add_line((hx, -hz), (tip[0], -tip[1]), dxfattribs={"layer": "A-DOOR"})
                closed = (hx + turn * reach, hz) if along_x else (hx, hz + turn * reach)
                start = math.degrees(math.atan2(-(tip[1] - hz), tip[0] - hx))
                end = math.degrees(math.atan2(-(closed[1] - hz), closed[0] - hx))
                sweep = (end - start) % 360
                block.add_arc((hx, -hz), reach, start if sweep <= 180 else end, end if sweep <= 180 else start,
                              dxfattribs={"layer": "A-DOOR"})
            if o["style"] in ("roller", "sliding"):           # its line in the opening
                p0, p1 = ((a, -f), (b, -f)) if along_x else ((f, -a), (f, -b))
                block.add_line(p0, p1, dxfattribs={"layer": "A-DOOR", "linetype": "DASHED"})
        for layout, word in stair_words(d, level, floor).values():
            for flight in layout["flights"]:
                for u0, u1, _ in flight["steps"]:
                    p, q = plan_point(layout, u0, flight["v0"]), plan_point(layout, u0, flight["v1"])
                    block.add_line((p[0], -p[1]), (q[0], -q[1]), dxfattribs={"layer": "A-STAIR"})
                last = flight["steps"][-1] if flight["steps"] else None
                if last:
                    p, q = plan_point(layout, last[1], flight["v0"]), plan_point(layout, last[1], flight["v1"])
                    block.add_line((p[0], -p[1]), (q[0], -q[1]), dxfattribs={"layer": "A-STAIR"})
            u0, u1, v = layout["up"]
            p, q = plan_point(layout, u0, v), plan_point(layout, u1, v)
            block.add_line((p[0], -p[1]), (q[0], -q[1]), dxfattribs={"layer": "A-STAIR"})
            text(block, word, p[0], p[1], 0.22, "A-STAIR")
        for room in floor.rooms:
            x, z, w, dd = room["rect"]
            clear_w, clear_d = floor.clear[id(room)]
            high = max(0.14, min(0.3, w / 9, dd / 5))
            text(block, room_name(room), x + w / 2, z + dd / 2 - high * 0.9, high, "A-AREA-IDEN")
            text(block, "%.1f م²" % net_area(floor, room), x + w / 2, z + dd / 2 + high * 0.7, high * 0.8, "A-AREA-IDEN")
            text(block, "%s × %s" % (_m(clear_w), _m(clear_d)), x + w / 2, z + dd / 2 + high * 2.1, high * 0.75, "A-ANNO-DIMS")
        bounds = floor.bounds()
        outer = (bounds[0] - t / 2, bounds[1] - t / 2, bounds[2] + t / 2, bounds[3] + t / 2)   # as plan_sheet
        dim(block, outer[0], outer[2], bounds[3] + 1.4, _m(outer[2] - outer[0]) + " م")
        dim(block, outer[1], outer[3], bounds[0] - 1.4, _m(outer[3] - outer[1]) + " م", vertical=True)
        text(block, OUTER_DIMS_NOTE, (outer[0] + outer[2]) / 2, bounds[3] + 1.75, 0.22, "A-ANNO-DIMS", "TOP_CENTER")
        stamp(block, bounds[0], bounds[3] + 2.6, level["name"] + " - " + d.name + " - منسوب " + level_text(level["elev"]))
        space.add_blockref(name, (cursor, 0.0))
        names.append(name)
        cursor += width
    doc.saveas(path)
    return names


# ── views: the model seen from its cameras ───────────────────────────────────
VIEW_PX = (1600, 1000)
VIEW_SAMPLES = 2                       # each pixel is the mean of 2 × 2 samples
VIEW_LIGHT = (0.45, 0.80, 0.40)        # from the south-east, above
VIEW_SKY = ((0.86, 0.91, 0.96), (0.98, 0.98, 0.97))     # top of the picture, horizon
VIEW_NEAR_M = 0.3


def _clip_near(points, near):
    """A polygon in camera space (x right, y up, z ahead) cut at z = near."""
    out = []
    for i, p in enumerate(points):
        q = points[(i + 1) % len(points)]
        if p[2] >= near:
            out.append(p)
        if (p[2] >= near) != (q[2] >= near):
            k = (near - p[2]) / (q[2] - p[2])
            out.append((p[0] + k * (q[0] - p[0]), p[1] + k * (q[1] - p[1]), near))
    return out


def render_view(model, eye, target, path, hide=(), title=None, fov_deg=FOV_DEG):
    """One PNG of the model from eye to target: every face hidden or seen by its
    depth at each sample (no sorting), shaded by the sun, edges drawn in ink. Pieces
    of one wall that lie in one plane are one face: no line where they meet.
    ``hide`` names the nodes left out (the roof, for the cut-away view)."""
    import numpy as np
    W, H = VIEW_PX[0] * VIEW_SAMPLES, VIEW_PX[1] * VIEW_SAMPLES
    eye = np.asarray(eye, dtype=np.float64)
    f = np.asarray(target, dtype=np.float64) - eye
    f /= np.linalg.norm(f) or 1.0
    r = np.cross(f, (0.0, 1.0, 0.0))
    r = r / np.linalg.norm(r) if np.linalg.norm(r) > 1e-9 else np.array((1.0, 0.0, 0.0))
    u = np.cross(r, f)
    basis = np.stack((r, u, f))                                 # world -> camera
    scale = (W / 2) / math.tan(math.radians(fov_deg) / 2)
    light = np.asarray(VIEW_LIGHT) / np.linalg.norm(VIEW_LIGHT)

    faces, planes = [], {}                                      # (camera-space corners, colour, id)
    panels = []
    shown = [b for b in model.boxes if b[0] not in hide]
    if shown:
        quads, normals = _quads([b[2:] for b in shown])
        centres = quads.mean(axis=2)                            # (n, 6, 3)
        facing = np.einsum("nfk,fk->nf", eye - centres, normals) > 0
        shade = 0.52 + 0.48 * np.clip(normals @ light, 0.0, 1.0) + 0.06 * np.clip(-(normals @ light), 0.0, 1.0)
        for i, b in enumerate(shown):
            # An inner wall's end lies in the outer wall's face: one surface there.
            material = "wall_ext" if b[1] == "wall_int" else b[1]
            colour = np.asarray(model.colors.get(material, COLORS.get(material, COLORS.get("wall", (0.8, 0.8, 0.8, 1.0))))[:3])
            for j in range(6):
                if facing[i, j]:
                    plane = (j, material, round(float(quads[i, j, 0] @ normals[j]), 3))
                    if material == "clear_glass":
                        panels.append(((quads[i, j] - eye) @ basis.T, None, None))
                    else:
                        faces.append(((quads[i, j] - eye) @ basis.T, colour * min(1.0, shade[j]),
                                      planes.setdefault(plane, len(planes) + 1)))
    up = 0.52 + 0.48 * max(0.0, float(light[1]))
    for node, material, points, y in model.tops:
        heights = _heights(points, y)
        if node in hide or eye[1] <= min(heights) or len(points) < 3:
            continue
        colour = np.asarray(model.colors.get(material, COLORS.get(material, (0.8, 0.8, 0.8, 1.0)))[:3]) * min(1.0, up)
        ident = planes.setdefault(("top", len(planes)), len(planes) + 1)
        for ia, ib, ic in _triangles(points):
            corners = np.array([(points[k][0], heights[k], points[k][1]) for k in (ia, ib, ic)], dtype=np.float64)
            faces.append(((corners - eye) @ basis.T, colour, ident))

    depth = np.zeros((H, W), dtype=np.float64)                   # 1 / distance ahead: larger is nearer
    ids = np.zeros((H, W), dtype=np.int32)
    rows = np.linspace(0.0, 1.0, H)[:, None, None]
    # Single precision: this runs beside the web service, in a process with little memory.
    image = np.repeat((np.asarray(VIEW_SKY[0]) * (1 - rows) + np.asarray(VIEW_SKY[1]) * rows).astype(np.float32), W, axis=1)
    # Test clear panels against the completed opaque depth buffer. One mask
    # keeps both faces of a corner from tinting an object twice. Leave the
    # object ids intact so outlines remain visible through the panels.
    glazing = np.zeros((H, W), dtype=bool) if panels else None
    faces.extend(panels)
    for corners, colour, ident in faces:
        poly = _clip_near([tuple(p) for p in corners], VIEW_NEAR_M) if corners[:, 2].min() < VIEW_NEAR_M else corners
        if len(poly) < 3:
            continue
        poly = np.asarray(poly)
        sx = W / 2 + scale * poly[:, 0] / poly[:, 2]
        sy = H / 2 - scale * poly[:, 1] / poly[:, 2]
        x0, x1 = max(0, int(math.floor(sx.min()))), min(W, int(math.ceil(sx.max())) + 1)
        y0, y1 = max(0, int(math.floor(sy.min()))), min(H, int(math.ceil(sy.max())) + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        area = sum(sx[i] * sy[(i + 1) % len(poly)] - sx[(i + 1) % len(poly)] * sy[i] for i in range(len(poly)))
        if abs(area) < 1e-9:
            continue
        gx = np.arange(x0, x1, dtype=np.float64)[None, :] + 0.5
        gy = np.arange(y0, y1, dtype=np.float64)[:, None] + 0.5
        inside = np.ones((y1 - y0, x1 - x0), dtype=bool)
        sign = 1.0 if area > 0 else -1.0
        for i in range(len(poly)):
            j = (i + 1) % len(poly)
            inside &= sign * ((sx[j] - sx[i]) * (gy - sy[i]) - (sy[j] - sy[i]) * (gx - sx[i])) >= -1e-9
        if not inside.any():
            continue
        # 1/z is a plane over the picture: solve it from three corners that span it.
        system = np.column_stack((sx[:3], sy[:3], np.ones(3)))
        if abs(np.linalg.det(system)) < 1e-9:
            system = np.column_stack((sx[-3:], sy[-3:], np.ones(3)))
            if abs(np.linalg.det(system)) < 1e-9:
                continue
            plane = np.linalg.solve(system, 1.0 / poly[-3:, 2])
        else:
            plane = np.linalg.solve(system, 1.0 / poly[:3, 2])
        inv = plane[0] * gx + plane[1] * gy + plane[2]
        zone = depth[y0:y1, x0:x1]
        win = inside & (inv > zone * (1 + 1e-7) + 1e-12)
        if not win.any():
            continue
        if ident is None:
            glazing[y0:y1, x0:x1] |= win
            continue
        zone[win] = inv[win]
        ids[y0:y1, x0:x1][win] = ident
        image[y0:y1, x0:x1][win] = colour

    # Ink where one face ends and another begins, or the distance jumps.
    edge = np.zeros((H, W), dtype=bool)
    far = np.where(depth > 0, 1.0 / np.maximum(depth, 1e-12), 0.0)
    for axis in (0, 1):
        a, b = (ids[1:, :], ids[:-1, :]) if axis == 0 else (ids[:, 1:], ids[:, :-1])
        da, db = (far[1:, :], far[:-1, :]) if axis == 0 else (far[:, 1:], far[:, :-1])
        jump = (a != b) & ((a == 0) | (b == 0) | (np.abs(da - db) > 0.02 * np.minimum(np.where(da > 0, da, db), np.where(db > 0, db, da)) + 0.02))
        crease = (a != b) & (a != 0) & (b != 0)
        line = jump | crease
        if axis == 0:
            edge[1:, :] |= line
        else:
            edge[:, 1:] |= line
    if glazing is not None:
        edge[1:, :] |= glazing[1:, :] != glazing[:-1, :]
        edge[:, 1:] |= glazing[:, 1:] != glazing[:, :-1]
        tint = np.asarray(COLORS["clear_glass"], dtype=np.float32)
        # Keep temporary allocations small for close-up views.
        for y in range(0, H, 64):
            mask = glazing[y:y+64]
            strip = image[y:y+64]
            strip[mask] = strip[mask] * (1 - tint[3]) + tint[:3] * tint[3]
    image[edge] = image[edge] * 0.35 + np.array((0.16, 0.16, 0.18)) * 0.65
    covered = float((ids > 0).mean() if glazing is None else ((ids > 0) | glazing).mean())
    small = image.reshape(VIEW_PX[1], VIEW_SAMPLES, VIEW_PX[0], VIEW_SAMPLES, 3).mean(axis=(1, 3))
    small = (np.clip(small, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    del image, edge, depth, ids, far, a, b, da, db, jump, crease, line

    import acs_drawing_text
    acs_drawing_text.install()
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(VIEW_PX[0] / 100, VIEW_PX[1] / 100), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.imshow(small, interpolation="nearest", aspect="auto")
    ax.set_axis_off()
    if title:
        fig.text(0.985, 0.965, title, ha="right", va="top", fontsize=17, color="#1e2a2a", fontweight="bold",
                 bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "edgecolor": "#c9c5b8", "alpha": 0.92})
    fig.savefig(path, dpi=100)
    fig.clear()
    return {"faces": len(faces), "covered": covered}


def render_views(design, model, renders):
    """renders/view_1.png (from the entrance side), view_2.png (from the far
    corner) and view_3.png (from above with the roof off, and the storeys above
    the ground left out so its rooms are seen). Returns what each shows."""
    d, street = design, design.street_level()
    upper = {l["node"] for l in d.levels if l["index"] > street["index"]}
    below = {l["node"] for l in d.levels if l["index"] < street["index"]}
    # The land is a thin plate here: what stands under it would hang below the plot
    # (audit 2026-12-25), so a basement is shown from the yard up, as on the façades.
    model, whole = Model(), model
    for node, material, x0, y0, z0, x1, y1, z1 in whole.boxes:
        model.box(node, material, x0, max(y0, d.ground) if node in below else y0, z0, x1, y1, z1)
    model.tops = [top for top in whole.tops if top[0] not in below or max(_heights(top[2], top[3])) > d.ground]
    shots = (("view_1", "منظر من جهة المدخل", _orbit(d, 28, 17, margin=1.3), ()),
             ("view_2", "منظر من الجهة المقابلة", _orbit(d, 208, 20, margin=1.3), ()),
             ("view_3", "منظر علوي والسقف مرفوع - " + street["name"],
              _orbit(d, 25, 58, margin=1.22), {"ROOF"} | upper))
    out = []
    for name, title, (eye, target), hide in shots:
        info = render_view(model, eye, target, os.path.join(renders, name + ".png"), hide=hide, title=title)
        out.append({"file": "renders/" + name + ".png", "shows": title, **info})
    return out


# ── everything, from one building.json ───────────────────────────────────────
def draw(outputs=OUTPUTS, sections=(), cameras=(), views=True):
    """Draw every file from <outputs>/building.json. Returns what was made and
    what to look at; raises DrawingError with the reason when it cannot.
    ``views=False`` leaves the outside views to a process of their own (acs_openai_draw.views)."""
    source = os.path.join(outputs, "building.json")
    try:
        with open(source, encoding="utf-8") as handle:
            building = json.load(handle)
    except (OSError, ValueError) as exc:
        raise DrawingError("building.json cannot be read: %s" % exc)
    if not isinstance(building, dict):
        raise DrawingError("building.json is not an object")
    design = Design(building)
    cuts = section_cuts(design, sections)
    renders = os.path.join(outputs, "renders")
    os.makedirs(renders, exist_ok=True)
    model = build_model(design, cameras)
    sheets = draw_sheets(design, outputs, cuts, model)
    blocks = write_dxf(design, os.path.join(outputs, "plans.dxf"))
    glb = write_glb(design, model, os.path.join(outputs, "model.glb"))
    views = render_views(design, model, renders) if views else []
    skipped = [{"level": level["name"], "room": room, "opening": opening, "why": why}
               for level in design.levels for room, opening, why in design.floor(level).skipped]
    return {"version": VERSION,
            "files": ["plans.pdf", "plans.dxf", "model.glb"] + ["renders/%s.png" % name for name in sheets]
                     + [v["file"] for v in views],
            "sheets": sheets, "dxf_blocks": blocks, "model": glb, "views": views,
            "sections": [{"line": c["line"], "at": c["at"]} for c in cuts],
            "openings_not_drawn": skipped}


def main(argv=None):
    """python3 acs_designer_draw.py [outputs] [--section z=12.5] [--section x=8] [--camera <room id>]"""
    args = list(sys.argv[1:] if argv is None else argv)
    outputs, sections, cameras = OUTPUTS, [], []
    while args:
        arg = args.pop(0)
        if arg in ("--section", "--camera"):
            if not args:
                print("ERROR: %s needs a value" % arg)
                return 2
            value = args.pop(0)
            if arg == "--camera":
                cameras.append(value)
                continue
            line, _, at = value.partition("=")
            try:
                at = _f(float(at))
            except ValueError:
                at = None
            if line not in ("x", "z") or at is None:
                print("ERROR: --section takes x=<metres> or z=<metres>")
                return 2
            sections.append((line, at))
        elif arg in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            outputs = arg
    try:
        result = draw(outputs, sections[:2], cameras[:3])
    except DrawingError as exc:
        print("ERROR: " + str(exc))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if result["openings_not_drawn"]:
        print("NOTE: %d opening(s) could not be drawn; each is listed above with the reason. "
              "Correct building.json and run again." % len(result["openings_not_drawn"]))
    print("Drawn. Open the PNGs under renders/ and look at each before you finish.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
