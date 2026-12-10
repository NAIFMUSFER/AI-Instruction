# -*- coding: utf-8 -*-
"""Room shapes beyond the rectangle: bays and chamfers on a room's ``rect``.

A room keeps its ``rect`` [x, z, w, d] on the wall centrelines. Two optional
lists change its outline:

``bays``      a projection out of an exterior edge:
              {"id", "edge", "offset", "width", "depth", "kind", "angle_deg"?,
               "doors"?, "windows"?}
``chamfers``  a 45° cut across a corner:
              {"id", "corner", "size", "residual"?, "doors"?, "windows"?}

A room without them (absent, null or an empty list) is exactly its rectangle:
:func:`has_shape` is False and every caller keeps its rectangle path, so the
outputs of such a plan do not change by one byte (tests/remediation/
test_shape_byte_identity.py).

Conventions (acs_bim): N runs (x, z) -> (x + w, z), S at z + d, W at x, E at
x + w. An offset along N/S runs from the west end, along W/E from the north
end, as for a room's openings.

Bay
  ``width``   the mouth, on the host edge's centreline; ``offset`` its centre.
  ``depth``   from the host centreline to the centreline of the outermost facet.
  ``kind``    "semicircle": one arc through the mouth's ends whose sagitta is
              ``depth`` (at most width / 2; width / 2 is a half circle).
              "polygon3": side, front parallel to the host, side; the sides at
              ``angle_deg`` to the host (45 when not stated, a stated
              assumption); front = width - 2 * depth / tan(angle) > 0.
              "polygon5": five chords of one arc through the mouth's ends at
              equal angles; the middle chord, parallel to the host, at ``depth``
              (so depth <= cos 18° * width / 2).
  Facets are numbered from the mouth's end nearer the edge's start. A bay's
  door or window names its ``facet`` and an ``offset`` from that facet's start
  (along the arc for a semicircle).
Chamfer
  ``size``      the leg along both edges from the rect's corner, on centrelines.
  facet 0       runs from the leg's end on the N/S edge to the leg's end on the
                W/E edge; its openings are on it.
  ``residual``  the triangle cut off: "outside" (open air) or "solid" (infill);
                a door on a solid chamfer leads nowhere and is refused.

Clear sizes (owner decision 2026-12-01: a stated size is clear, between the
finished inside faces of the walls):
  bay      clear width at the host's inside face, between the side facets'
           inside faces; clear depth from the host's inside face to the outer
           facet's inside face, which equals ``depth`` (both faces move t / 2).
           :func:`bay_for_clear` turns a stated clear size into centrelines.
  chamfer  the clear leg on the inside faces: size = clear + t * (1 - 1/√2)
           (:func:`chamfer_for_clear`).

Standard library only: the ACS Designer's sandbox mounts it with acs_validate
(acs_agent_designer.CHECK_FILES). Its twin for the page is
public/app/core/room-shape.mjs (tests/remediation/test_room_shape_parity.mjs).
"""
from __future__ import annotations

import math

EDGES = ("N", "S", "E", "W")
CORNERS = ("NW", "NE", "SE", "SW")
BAY_KINDS = ("semicircle", "polygon3", "polygon5")
RESIDUALS = ("outside", "solid")
FEATURE_KEYS = ("bays", "chamfers")
OPENING_KEYS = ("doors", "windows")
MAX_BAYS = 4
MAX_CHAMFERS = 4
MAX_ARC_PIECES = 64
CHORD_ERROR_M = 0.01           # an arc drawn as chords strays at most 1 cm
DEFAULT_ANGLE_DEG = 45.0       # polygon3 without a stated angle (an assumption, said so)
DEFAULT_WALL_T = 0.15          # acs_room_dimensions.DEFAULT_WALL_T: a model stating no thickness
OPENING_TOL_M = 0.05           # acs_validate.GEOM_TOL: an opening within its wall
MAX_ID_CHARS = 160
EPS = 1e-9
_SQRT2 = math.sqrt(2.0)

KIND_AR = {"semicircle": "نصف دائري", "polygon3": "ثلاثي الأضلاع", "polygon5": "خماسي الأضلاع"}
EDGE_AR = {"N": "الشمالي", "S": "الجنوبي", "E": "الشرقي", "W": "الغربي"}
CORNER_AR = {"NW": "الشمالية الغربية", "NE": "الشمالية الشرقية",
             "SE": "الجنوبية الشرقية", "SW": "الجنوبية الغربية"}

# The corner at the start (offset 0) and at the end of each edge.
_START = {"N": "NW", "S": "SW", "W": "NW", "E": "NE"}
_END = {"N": "NE", "S": "SE", "W": "SW", "E": "SE"}


def _num(value):
    return type(value) in (int, float) and math.isfinite(value)


def _index(value):
    """A whole number (1 or 1.0, as JSON may write it) as an int, else None."""
    return int(value) if _num(value) and value == int(value) else None


def _present(value):
    return value is not None and value != []


def fmt(value):
    """Metres to two decimals, as the sheets write them («1.20»)."""
    return "%.2f" % (float(value) + 0.0)


def has_shape(room):
    """True when the room states bays or chamfers (anything but absent, null or [])."""
    return isinstance(room, dict) and any(_present(room.get(key)) for key in FEATURE_KEYS)


def features_present(model):
    """True when any room of any floor of ``model`` has a shape."""
    floors = model.get("floors") if isinstance(model, dict) else None
    if not isinstance(floors, dict):
        return False
    return any(has_shape(room) for floor in floors.values()
               for room in (floor.get("rooms") if isinstance(floor, dict) and isinstance(floor.get("rooms"), list)
                            else []))


def _rect(room):
    rc = room.get("rect") if isinstance(room, dict) else None
    if not isinstance(rc, list) or len(rc) != 4 or not all(_num(v) for v in rc) or rc[2] <= 0 or rc[3] <= 0:
        return None
    return [float(v) for v in rc]


def _items(room, key):
    value = room.get(key) if isinstance(room, dict) else None
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def wall_t_of(model, room=None):
    """The exterior wall thickness a room's features take (acs_room_dimensions.thicknesses):
    the room's own ``wall_t``, else meta.exterior_wall_t, else the model's ``wall_t``."""
    def ok(v):
        return _num(v) and 0 < v < 2
    model = model if isinstance(model, dict) else {}
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    for value in ((room or {}).get("wall_t") if isinstance(room, dict) else None,
                  meta.get("exterior_wall_t"), model.get("wall_t")):
        if ok(value):
            return float(value)
    return DEFAULT_WALL_T


def walled_edges(room):
    """The edges a room declares walls on (acs_geometry_contract.wall_edges without
    its industrial rule, which a caller that knows the building applies itself)."""
    value = room.get("walls") if isinstance(room, dict) else None
    if isinstance(value, list):
        return tuple(e for e in EDGES if e in value)
    if value in ("none", "line"):
        return ()
    return EDGES


# ── edges, corners and the features' own geometry ───────────────────────────
def _frame(rect, edge):
    """(origin, along, outward, length) of a rect edge: a point at offset u and
    distance v outside is origin + u * along + v * outward."""
    x, z, w, d = rect
    if edge == "N":
        return (x, z), (1.0, 0.0), (0.0, -1.0), w
    if edge == "S":
        return (x, z + d), (1.0, 0.0), (0.0, 1.0), w
    if edge == "W":
        return (x, z), (0.0, 1.0), (-1.0, 0.0), d
    return (x + w, z), (0.0, 1.0), (1.0, 0.0), d


def _world(frame, u, v):
    (ox, oz), (ax, az), (nx, nz), _ = frame
    return [ox + u * ax + v * nx, oz + u * az + v * nz]


def _chamfer_sizes(room):
    """{corner: size} of the room's well-formed chamfers (the first per corner)."""
    out = {}
    for ch in _items(room, "chamfers"):
        corner, size = ch.get("corner"), ch.get("size")
        if corner in CORNERS and _num(size) and size > 0 and corner not in out:
            out[corner] = float(size)
    return out


def legs(room, edge, rect=None):
    """(lo, hi, length): the part of a rect edge between its chamfer legs, as offsets."""
    rect = rect or _rect(room)
    sizes = _chamfer_sizes(room)
    length = rect[2] if edge in ("N", "S") else rect[3]
    return sizes.get(_START[edge], 0.0), length - sizes.get(_END[edge], 0.0), length


def _polygon5_alpha(c, h):
    """Half the arc's angle for five equal chords whose middle one is ``h`` out."""
    lo, hi = 0.0, math.pi / 2.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if c * (math.cos(mid / 5.0) - math.cos(mid)) / math.sin(mid) < h:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _arc_pieces(radius, angle):
    """Chords for an arc of ``angle`` radians: each strays at most CHORD_ERROR_M."""
    if radius <= CHORD_ERROR_M / 2.0:
        return 2
    step = 2.0 * math.acos(1.0 - CHORD_ERROR_M / radius)
    return max(2, int(math.ceil(angle / step - 1e-9)))


def _bay_problem(bay):
    """Why a bay has no geometry (a code), or None. Sizes only, not its place."""
    if bay.get("edge") not in EDGES:
        return "BAY_EDGE_INVALID"
    if bay.get("kind") not in BAY_KINDS:
        return "BAY_KIND_INVALID"
    if not all(_num(bay.get(k)) for k in ("offset", "width", "depth")) or bay["width"] <= 0 or bay["depth"] <= 0:
        return "BAY_SIZE_INVALID"
    kind, width, depth = bay["kind"], float(bay["width"]), float(bay["depth"])
    if "angle_deg" in bay and bay.get("angle_deg") is not None:
        angle = bay["angle_deg"]
        if kind != "polygon3":
            return "BAY_ANGLE_NOT_POLYGON3"
        if not _num(angle) or not 0 < angle <= 90:
            return "BAY_ANGLE_INVALID"
    if kind == "polygon3":
        if width - 2.0 * depth / math.tan(math.radians(_angle(bay))) <= EPS:
            return "BAY_FRONT_NOT_POSITIVE"
    elif kind == "semicircle":
        if depth > width / 2.0 + EPS:
            return "BAY_TOO_DEEP"
        radius = (width * width / 4.0 + depth * depth) / (2.0 * depth)
        if _arc_pieces(radius, 4.0 * math.atan(depth / (width / 2.0))) > MAX_ARC_PIECES:
            return "BAY_ARC_TOO_LARGE"
    elif depth > math.cos(math.pi / 10.0) * width / 2.0 - EPS:
        return "BAY_TOO_DEEP"
    return None


def _angle(bay):
    angle = bay.get("angle_deg")
    return float(angle) if _num(angle) else DEFAULT_ANGLE_DEG


def _bay_local(bay):
    """A well-formed bay in its edge's frame (u along the edge, v outward), or None.

    {"a", "b", "m", "h", "kind", "points": [(u, v)] from the mouth's start to its
    end, "facets": [{"p0", "p1", "length", "arc"}], and for an arc "vc", "R", "alpha"
    (centre (m, vc), half-angle from the v axis)}."""
    if not isinstance(bay, dict) or _bay_problem(bay) is not None:
        return None
    kind = bay["kind"]
    m, width, h = float(bay["offset"]), float(bay["width"]), float(bay["depth"])
    c = width / 2.0
    a, b = m - c, m + c
    out = {"a": a, "b": b, "m": m, "h": h, "kind": kind}
    if kind == "polygon3":
        s = h / math.tan(math.radians(_angle(bay)))
        points = [(a, 0.0), (a + s, h), (b - s, h), (b, 0.0)]
    elif kind == "polygon5":
        alpha = _polygon5_alpha(c, h)
        radius = c / math.sin(alpha)
        vc = -radius * math.cos(alpha)
        points = [(a, 0.0)]
        for k in range(1, 5):
            theta = -alpha + k * (2.0 * alpha / 5.0)
            points.append((m + radius * math.sin(theta), vc + radius * math.cos(theta)))
        points.append((b, 0.0))
        out.update(vc=vc, R=radius, alpha=alpha)
    else:
        radius = (c * c + h * h) / (2.0 * h)
        alpha = math.atan2(c, radius - h)
        out.update(vc=h - radius, R=radius, alpha=alpha)
        out["points"] = [(a, 0.0), (b, 0.0)]
        out["facets"] = [{"p0": (a, 0.0), "p1": (b, 0.0), "length": 2.0 * alpha * radius, "arc": True}]
        return out
    out["points"] = points
    out["facets"] = [{"p0": points[i], "p1": points[i + 1], "arc": False,
                      "length": math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])}
                     for i in range(len(points) - 1)]
    return out


def _arc_local(geom, n=None):
    """Points of a semicircle bay's arc, from the mouth's start to its end."""
    alpha, radius = geom["alpha"], geom["R"]
    n = n or min(MAX_ARC_PIECES, _arc_pieces(radius, 2.0 * alpha))
    pts = [(geom["a"], 0.0)]
    for k in range(1, n):
        theta = -alpha + k * (2.0 * alpha / n)
        pts.append((geom["m"] + radius * math.sin(theta), geom["vc"] + radius * math.cos(theta)))
    pts.append((geom["b"], 0.0))
    return pts


def _facet_point(geom, facet, s):
    """(point (u, v), outward normal (nu, nv)) at ``s`` along a facet, in the edge frame."""
    if facet["arc"]:
        theta = -geom["alpha"] + s / geom["R"]
        return ((geom["m"] + geom["R"] * math.sin(theta), geom["vc"] + geom["R"] * math.cos(theta)),
                (math.sin(theta), math.cos(theta)))
    (u0, v0), (u1, v1) = facet["p0"], facet["p1"]
    du, dv = u1 - u0, v1 - v0
    k = s / facet["length"] if facet["length"] > 0 else 0.0
    return (u0 + du * k, v0 + dv * k), (-dv / facet["length"], du / facet["length"])


def _chamfer_facet(rect, corner, size):
    """(start, end, outward normal) of a chamfer's facet, in plan coordinates."""
    x, z, w, d = rect
    r = 1.0 / _SQRT2
    if corner == "NW":
        return [x + size, z], [x, z + size], (-r, -r)
    if corner == "NE":
        return [x + w - size, z], [x + w, z + size], (r, -r)
    if corner == "SE":
        return [x + w - size, z + d], [x + w, z + d - size], (r, r)
    return [x + size, z + d], [x, z + d - size], (-r, r)


def _good_bays(room, rect):
    """[(bay, frame, local geometry)] of the room's bays that have a geometry."""
    out = []
    for bay in _items(room, "bays"):
        geom = _bay_local(bay)
        if geom is not None:
            out.append((bay, _frame(rect, bay["edge"]), geom))
    return out


def feature_spans(room, edge):
    """[(lo, hi)] offsets of a rect edge taken by chamfer legs and bay mouths, in order."""
    rect = _rect(room)
    if rect is None or not has_shape(room):
        return []
    lo, hi, length = legs(room, edge, rect)
    spans = []
    if lo > 0:
        spans.append((0.0, lo))
    spans += [(g["a"], g["b"]) for bay, _, g in _good_bays(room, rect) if bay["edge"] == edge]
    if hi < length:
        spans.append((hi, length))
    return sorted(spans)


def edge_spans(room, edge):
    """[(lo, hi)] offsets of a rect edge the room still walls: the edge less its
    chamfer legs and bay mouths. A room without a shape keeps the whole edge."""
    rect = _rect(room)
    if rect is None:
        return []
    length = rect[2] if edge in ("N", "S") else rect[3]
    if not has_shape(room):
        return [(0.0, length)]
    lo, hi, _ = legs(room, edge, rect)
    out, cursor = [], lo
    for a, b in sorted((g["a"], g["b"]) for bay, _, g in _good_bays(room, rect) if bay["edge"] == edge):
        if a - cursor > EPS:
            out.append((cursor, min(a, hi)))
        cursor = max(cursor, b)
    if hi - cursor > EPS:
        out.append((cursor, hi))
    return out


# ── the outline ──────────────────────────────────────────────────────────────
def _outline(room, walled, expand):
    """Segments of the outline, counterclockwise in (x, z); ``expand`` draws an arc
    as its chords (CHORD_ERROR_M) instead of one segment with a bulge."""
    rect = _rect(room)
    if rect is None:
        return None
    walled = set(walled_edges(room) if walled is None else walled)
    shaped = has_shape(room)
    sizes = _chamfer_sizes(room) if shaped else {}
    bays = _good_bays(room, rect) if shaped else []
    out = []

    def piece(frame, edge, u0, u1):
        if abs(u1 - u0) > EPS:
            out.append({"a": _world(frame, u0, 0.0), "b": _world(frame, u1, 0.0), "bulge": 0.0,
                        "wall": edge in walled, "kind": "edge", "edge": edge, "id": None, "facet": None})

    def facets(bay, frame, geom, forward):
        order = range(len(geom["facets"])) if forward else range(len(geom["facets"]) - 1, -1, -1)
        for i in order:
            f = geom["facets"][i]
            if f["arc"] and expand:
                local = _arc_local(geom)
                chords = [(local[k], local[k + 1], 0.0) for k in range(len(local) - 1)]
            else:
                bulge = geom["h"] / ((geom["b"] - geom["a"]) / 2.0) if f["arc"] else 0.0
                chords = [(f["p0"], f["p1"], bulge)]
            if not forward:
                chords = [(p1, p0, bulge) for p0, p1, bulge in reversed(chords)]
            for p0, p1, bulge in chords:
                out.append({"a": _world(frame, p0[0], p0[1]), "b": _world(frame, p1[0], p1[1]), "bulge": bulge,
                            "wall": True, "kind": "bay", "edge": bay["edge"], "id": bay.get("id"), "facet": i})

    def corner(name, forward):
        if name not in sizes:
            return
        start, end, _ = _chamfer_facet(rect, name, sizes[name])
        ch = next(c for c in _items(room, "chamfers") if c.get("corner") == name)
        out.append({"a": start if forward else end, "b": end if forward else start, "bulge": 0.0, "wall": True,
                    "kind": "chamfer", "edge": None, "id": ch.get("id"), "facet": 0})

    for edge, forward, after, after_forward in (("N", True, "NE", True), ("E", True, "SE", False),
                                                ("S", False, "SW", True), ("W", False, "NW", False)):
        frame = _frame(rect, edge)
        lo, hi, _ = legs(room, edge, rect)
        mine = sorted((g["a"], n) for n, (bay, _, g) in enumerate(bays) if bay["edge"] == edge)
        if forward:
            cursor = lo
            for _, n in mine:
                bay, _, geom = bays[n]
                piece(frame, edge, cursor, geom["a"])
                facets(bay, frame, geom, True)
                cursor = geom["b"]
            piece(frame, edge, cursor, hi)
        else:
            cursor = hi
            for _, n in reversed(mine):
                bay, _, geom = bays[n]
                piece(frame, edge, cursor, geom["b"])
                facets(bay, frame, geom, False)
                cursor = geom["a"]
            piece(frame, edge, cursor, lo)
        corner(after, after_forward)
    return out


def boundary(room, walled=None):
    """The room's outline as segments, counterclockwise in (x, z):
    [{"a": [x, z], "b": [x, z], "bulge", "wall", "kind": "edge" | "bay" | "chamfer",
      "edge", "id", "facet"}]. ``bulge`` is tan(angle / 4) of an arc (positive bulges
    out of the room), 0 for a straight piece. ``wall``: the room walls this piece
    (its declared edges, ``walled`` when given; every feature facet is walled).
    None for a room without a usable rect."""
    return _outline(room, walled, False)


def footprint(room):
    """The room's outline as one closed polygon [[x, z], ...], counterclockwise in
    (x, z), arcs as chords (CHORD_ERROR_M). None without a usable rect."""
    segs = _outline(room, None, True)
    return None if segs is None else [list(seg["a"]) for seg in segs]


def _bay_world(rect, bay, geom):
    frame = _frame(rect, bay["edge"])
    local = _arc_local(geom) if geom["kind"] == "semicircle" else geom["points"]
    return [_world(frame, u, v) for u, v in local]


def _signed_area(points):
    s = 0.0
    for i in range(len(points)):
        x0, z0 = points[i]
        x1, z1 = points[(i + 1) % len(points)]
        s += x0 * z1 - x1 * z0
    return s / 2.0


def _ccw(points):
    return points if _signed_area(points) >= 0 else list(reversed(points))


def _core(room, rect):
    """The rect less its chamfered corners: one convex polygon, counterclockwise."""
    x, z, w, d = rect
    s = _chamfer_sizes(room) if has_shape(room) else {}
    nw, ne, se, sw = (s.get(c, 0.0) for c in CORNERS)
    pts = [[x + nw, z], [x + w - ne, z], [x + w, z + ne], [x + w, z + d - se],
           [x + w - se, z + d], [x + sw, z + d], [x, z + d - sw], [x, z + nw]]
    out = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) > EPS or abs(p[1] - out[-1][1]) > EPS:
            out.append(p)
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) <= EPS and abs(out[0][1] - out[-1][1]) <= EPS:
        out.pop()
    return out


def bounds(room):
    """[x0, z0, x1, z1]: the rect with every bay's mouth × depth box. None without a rect."""
    rect = _rect(room)
    if rect is None:
        return None
    x, z, w, d = rect
    box = [x, z, x + w, z + d]
    for bay, frame, geom in (_good_bays(room, rect) if has_shape(room) else []):
        for u, v in ((geom["a"], 0.0), (geom["b"], geom["h"])):
            px, pz = _world(frame, u, v)
            box = [min(box[0], px), min(box[1], pz), max(box[2], px), max(box[3], pz)]
    return box


# ── areas and clear sizes ────────────────────────────────────────────────────
def _line_meet(n1, c1, n2, c2):
    det = n1[0] * n2[1] - n1[1] * n2[0]
    if abs(det) < 1e-12:
        return None
    return ((c1 * n2[1] - c2 * n1[1]) / det, (n1[0] * c2 - n2[0] * c1) / det)


def _bay_clear(geom, t):
    """(clear width, clear depth, clear area) of a bay with walls ``t`` thick."""
    h = geom["h"]
    if geom["kind"] == "semicircle":
        radius, inner = geom["R"], geom["R"] - t / 2.0
        if inner <= 0:
            return 0.0, 0.0, 0.0
        delta = radius - h - t / 2.0
        half = math.sqrt(max(0.0, inner * inner - delta * delta))
        area = inner * inner * math.acos(max(-1.0, min(1.0, delta / inner))) - delta * half
        return 2.0 * half, h, max(0.0, area)
    lines = []
    for f in geom["facets"]:
        (u0, v0), (u1, v1) = f["p0"], f["p1"]
        n = ((v1 - v0) / f["length"], -(u1 - u0) / f["length"])     # into the bay
        lines.append((n, n[0] * u0 + n[1] * v0 + t / 2.0))
    base = ((0.0, 1.0), -t / 2.0)                                   # the host's inside face
    pts = [_line_meet(base[0], base[1], lines[0][0], lines[0][1])]
    for i in range(1, len(lines)):
        pts.append(_line_meet(lines[i - 1][0], lines[i - 1][1], lines[i][0], lines[i][1]))
    pts.append(_line_meet(lines[-1][0], lines[-1][1], base[0], base[1]))
    if any(p is None for p in pts):
        return 0.0, 0.0, 0.0
    for i, f in enumerate(geom["facets"]):          # a wall too thick for the bay turns a facet over
        (u0, v0), (u1, v1) = f["p0"], f["p1"]
        if (pts[i + 1][0] - pts[i][0]) * (u1 - u0) + (pts[i + 1][1] - pts[i][1]) * (v1 - v0) <= 0:
            return 0.0, 0.0, 0.0
    width = pts[-1][0] - pts[0][0]
    depth = max(p[1] for p in pts) + t / 2.0
    if width <= 0:
        return 0.0, 0.0, 0.0
    return width, depth, max(0.0, abs(_signed_area(pts)))


def _bay_area(geom):
    """The bay's area outside the host's centreline, on centrelines."""
    if geom["kind"] == "semicircle":
        radius, alpha = geom["R"], geom["alpha"]
        return radius * radius * (2.0 * alpha - math.sin(2.0 * alpha)) / 2.0
    return abs(_signed_area(geom["points"]))


def chamfer_clear(size, t):
    """The clear leg on the inside faces of a chamfer of centreline ``size``."""
    return size - t * (1.0 - 1.0 / _SQRT2)


def chamfer_for_clear(clear, t):
    """The centreline size of a chamfer whose clear leg is ``clear`` (walls ``t``)."""
    return clear + t * (1.0 - 1.0 / _SQRT2)


def bay_for_clear(kind, clear_w, clear_d, t, angle_deg=None):
    """{"width", "depth"} on centrelines of a bay stated clear_w × clear_d (walls
    ``t``), or None when no bay of that kind has that clear size."""
    if kind not in BAY_KINDS or not all(_num(v) and v > 0 for v in (clear_w, clear_d)) or not _num(t) or t < 0:
        return None
    if kind == "polygon3":
        angle = float(angle_deg) if _num(angle_deg) else DEFAULT_ANGLE_DEG
        return {"width": clear_w + t * math.tan(math.radians(angle) / 2.0), "depth": float(clear_d)}
    if kind == "semicircle":
        return {"width": 2.0 * math.sqrt((clear_w / 2.0) ** 2 + clear_d * t), "depth": float(clear_d)}
    lo = max(clear_w, 2.0 * clear_d / math.cos(math.pi / 10.0) + 1e-6)
    hi = lo + 10.0 * t + 1.0

    def clear_at(width):
        geom = _bay_local({"edge": "N", "kind": "polygon5", "offset": width / 2.0, "width": width, "depth": clear_d})
        return _bay_clear(geom, t)[0] if geom else -1.0
    if clear_at(lo) > clear_w + 1e-9 or clear_at(hi) < clear_w:
        return None
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if clear_at(mid) < clear_w:
            lo = mid
        else:
            hi = mid
    return {"width": (lo + hi) / 2.0, "depth": float(clear_d)}


def area_parts(room, t=0.0, rect_area=None):
    """{"rect", "bays": [{"id", "area"}], "chamfers": [{"id", "area"}], "bay_area",
    "chamfer_area", "total"}: the rect's area (``rect_area`` when the caller has its
    clear area), what each bay adds and each chamfer takes away. With ``t`` > 0 the
    feature areas are clear (between the inside faces), else on centrelines."""
    rect = _rect(room)
    if rect is None:
        return None
    base = float(rect_area) if _num(rect_area) else rect[2] * rect[3]
    bays, chamfers = [], []
    if has_shape(room):
        for bay, _, geom in _good_bays(room, rect):
            bays.append({"id": bay.get("id"), "area": _bay_clear(geom, t)[2] if t > 0 else _bay_area(geom)})
        sizes = _chamfer_sizes(room)
        for ch in _items(room, "chamfers"):
            corner = ch.get("corner")
            if corner in sizes and sizes[corner] == ch.get("size"):
                leg = max(0.0, chamfer_clear(sizes[corner], t)) if t > 0 else sizes[corner]
                chamfers.append({"id": ch.get("id"), "area": leg * leg / 2.0})
    bay_area = chamfer_area = 0.0
    for b in bays:                       # summed in order, as the page's twin sums them
        bay_area += b["area"]
    for c in chamfers:
        chamfer_area += c["area"]
    return {"rect": base, "bays": bays, "chamfers": chamfers, "bay_area": bay_area,
            "chamfer_area": chamfer_area, "total": base + bay_area - chamfer_area}


def area_words(parts):
    """«38.50 م² + بروز 2.95 م² − شطف 2.20 م² = 39.25 م²» (only the parts there are)."""
    text = fmt(parts["rect"]) + " م²"
    if parts["bays"]:
        text += " + بروز " + fmt(parts["bay_area"]) + " م²"
    if parts["chamfers"]:
        text += " − شطف " + fmt(parts["chamfer_area"]) + " م²"
    return text + " = " + fmt(parts["total"]) + " م²"


def shape_of(room, t=0.0):
    """The shape a room has, for matching a stated one: {"bays": [{"id", "edge", "kind",
    "offset", "width", "depth", "angle_deg", "clear_width", "clear_depth"}],
    "chamfers": [{"id", "corner", "size", "clear_size", "residual"}]}, or None."""
    rect = _rect(room)
    if rect is None or not has_shape(room):
        return None
    bays = []
    for bay, _, geom in _good_bays(room, rect):
        cw, cd, _ = _bay_clear(geom, t)
        bays.append({"id": bay.get("id"), "edge": bay["edge"], "kind": geom["kind"], "offset": geom["m"],
                     "width": geom["b"] - geom["a"], "depth": geom["h"],
                     "angle_deg": _angle(bay) if geom["kind"] == "polygon3" else None,
                     "clear_width": cw, "clear_depth": cd})
    sizes = _chamfer_sizes(room)
    chamfers = [{"id": ch.get("id"), "corner": ch["corner"], "size": sizes[ch["corner"]],
                 "clear_size": chamfer_clear(sizes[ch["corner"]], t),
                 "residual": ch.get("residual") if ch.get("residual") in RESIDUALS else None}
                for ch in _items(room, "chamfers")
                if ch.get("corner") in sizes and sizes[ch["corner"]] == ch.get("size")]
    return {"bays": bays, "chamfers": chamfers}


def shape_words(room, t=0.0):
    """The room's features in plain Arabic, clear sizes: «بروز خماسي الأضلاع 3.00 × 1.20
    على الجدار الشمالي، شطف 1.50 في الزاوية الشمالية الغربية». "" without a shape."""
    shape = shape_of(room, t)
    if not shape:
        return ""
    words = ["بروز %s %s × %s على الجدار %s" % (KIND_AR[b["kind"]], fmt(b["clear_width"]), fmt(b["clear_depth"]),
                                                EDGE_AR[b["edge"]]) for b in shape["bays"]]
    words += ["شطف %s في الزاوية %s" % (fmt(c["clear_size"]), CORNER_AR[c["corner"]]) for c in shape["chamfers"]]
    return "، ".join(words)


# ── openings on features ─────────────────────────────────────────────────────
def feature_openings(room):
    """Every door and window of the room's bays and chamfers that has a place:
    [{"feature": id, "feature_kind": "bay" | "chamfer", "edge", "corner", "kind":
    "doors" | "windows", "index", "facet", "offset", "width", "facet_length",
    "point": [x, z], "normal": [nx, nz]}]: the opening's centre on the facet's
    centreline and the facet's outward normal there."""
    rect = _rect(room)
    if rect is None or not has_shape(room):
        return []
    out = []
    for bay, frame, geom in _good_bays(room, rect):
        for key in OPENING_KEYS:
            for i, op in enumerate(_items(bay, key)):
                facet, offset = _index(op.get("facet")), op.get("offset")
                if facet is None or not 0 <= facet < len(geom["facets"]) or not _num(offset):
                    continue
                f = geom["facets"][facet]
                (u, v), (nu, nv) = _facet_point(geom, f, float(offset))
                (_, _), (ax, az), (nx, nz), _ = frame
                out.append({"feature": bay.get("id"), "feature_kind": "bay", "edge": bay["edge"], "corner": None,
                            "kind": key, "index": i, "facet": facet, "offset": float(offset),
                            "width": float(op["width"]) if _num(op.get("width")) else None,
                            "facet_length": f["length"], "point": _world(frame, u, v),
                            "normal": [nu * ax + nv * nx, nu * az + nv * nz]})
    sizes = _chamfer_sizes(room)
    for ch in _items(room, "chamfers"):
        corner = ch.get("corner")
        if corner not in sizes or sizes[corner] != ch.get("size"):
            continue
        start, end, normal = _chamfer_facet(rect, corner, sizes[corner])
        length = sizes[corner] * _SQRT2
        for key in OPENING_KEYS:
            for i, op in enumerate(_items(ch, key)):
                offset = op.get("offset")
                if op.get("facet", 0) != 0 or not _num(offset):
                    continue
                k = float(offset) / length
                out.append({"feature": ch.get("id"), "feature_kind": "chamfer", "edge": None, "corner": corner,
                            "kind": key, "index": i, "facet": 0, "offset": float(offset),
                            "width": float(op["width"]) if _num(op.get("width")) else None,
                            "facet_length": length,
                            "point": [start[0] + (end[0] - start[0]) * k, start[1] + (end[1] - start[1]) * k],
                            "normal": [normal[0], normal[1]]})
    return out


def has_feature_door(room):
    """True when a bay or chamfer of the room has a door."""
    return has_shape(room) and any(_items(f, "doors") for key in FEATURE_KEYS for f in _items(room, key))


# ── the check ────────────────────────────────────────────────────────────────
def _issue(code, feature, message):
    return {"code": code, "feature": feature, "message": message}


def _name(feature, word, n):
    fid = feature.get("id") if isinstance(feature, dict) else None
    return "%s «%s»" % (word, fid) if isinstance(fid, str) and fid else "%s رقم %d" % (word, n + 1)


_BAY_WORDS = {
    "BAY_EDGE_INVALID": "جداره غير معروف — اكتب edge: N أو S أو E أو W",
    "BAY_KIND_INVALID": "نوعه غير معروف — kind: semicircle (نصف دائري) أو polygon3 (ثلاثي) أو polygon5 (خماسي)",
    "BAY_SIZE_INVALID": "offset وwidth وdepth أعداد حقيقية، والعرض والعمق موجبان",
    "BAY_ANGLE_NOT_POLYGON3": "الزاوية angle_deg للبروز الثلاثي (polygon3) وحده",
    "BAY_ANGLE_INVALID": "الزاوية angle_deg عدد أكبر من 0 وحتى 90 درجة",
    "BAY_FRONT_NOT_POSITIVE": "ضلعه الأمامي لا يبقى له طول: العرض أقل من ضعف العمق مقسومًا على ظل الزاوية",
    "BAY_TOO_DEEP": "أعمق من أن يمر به قوس عبر طرفي فتحته",
    "BAY_ARC_TOO_LARGE": "قوسه أكبر من أن يُرسم بـ64 وترًا بخطأ لا يتجاوز 1 سم",
}


def check_room(room, wall_t=None):
    """Arabic findings on the room's bays and chamfers: [{"code", "feature", "message"}].

    Sizes and kinds, unique ids, at most MAX_BAYS bays and MAX_CHAMFERS chamfers; each
    bay's mouth on its edge between the chamfer legs and at least one wall thickness
    from the edge's ends (the side wall needs its own thickness: geometry, not a
    rule), bays on one edge apart by a wall thickness; a chamfer's legs within its
    edges; a room opening on a host edge outside the mouths and between the legs; a
    feature's opening within its facet; no door on a solid chamfer. A room without a
    shape, or without a usable rect (the rect check reports that), has none."""
    rect = _rect(room)
    if rect is None or not has_shape(room):
        return []
    t = float(wall_t) if _num(wall_t) and wall_t > 0 else DEFAULT_WALL_T
    out, ids = [], set()
    for key, word, cap in (("bays", "البروز", MAX_BAYS), ("chamfers", "الشطف", MAX_CHAMFERS)):
        value = room.get(key)
        if not _present(value):
            continue
        if not isinstance(value, list):
            out.append(_issue("FEATURES_NOT_LIST", None, "%s يُكتب قائمة (%s: [...])." % (word, key)))
            continue
        if len(value) > cap:
            out.append(_issue("TOO_MANY_FEATURES", None, "أكثر من %d في الغرفة (%s: %d) — الحد %d."
                              % (cap, key, len(value), cap)))
        for n, item in enumerate(value):
            if not isinstance(item, dict):
                out.append(_issue("FEATURE_NOT_OBJECT", None, "%s رقم %d ليس كائنًا." % (word, n + 1)))
                continue
            fid = item.get("id")
            if not isinstance(fid, str) or not fid.strip() or len(fid) > MAX_ID_CHARS:
                out.append(_issue("FEATURE_ID_INVALID", None, "%s رقم %d بلا معرّف id صالح." % (word, n + 1)))
            elif fid in ids:
                out.append(_issue("FEATURE_ID_DUPLICATE", fid, "المعرّف «%s» مكرّر في الغرفة." % fid))
            else:
                ids.add(fid)
    sizes = _chamfer_sizes(room)
    seen = set()
    for n, ch in enumerate(_items(room, "chamfers")):
        label, fid = _name(ch, "الشطف", n), ch.get("id")
        corner, size = ch.get("corner"), ch.get("size")
        if corner not in CORNERS:
            out.append(_issue("CHAMFER_CORNER_INVALID", fid, "%s: زاويته غير معروفة — corner: NW أو NE أو SE أو SW." % label))
            continue
        if corner in seen:
            out.append(_issue("CHAMFER_CORNER_DUPLICATE", fid, "%s: للزاوية %s شطف آخر." % (label, CORNER_AR[corner])))
            continue
        seen.add(corner)
        if not _num(size) or size <= 0:
            out.append(_issue("CHAMFER_SIZE_INVALID", fid, "%s: size عدد موجب." % label))
            continue
        if ch.get("residual") is not None and ch.get("residual") not in RESIDUALS:
            out.append(_issue("CHAMFER_RESIDUAL_INVALID", fid, "%s: residual إما outside (خارج المبنى) أو solid (ردم)." % label))
        if ch.get("residual") == "solid" and _items(ch, "doors"):
            out.append(_issue("DOOR_ON_SOLID_CHAMFER", fid, "%s: باب على شطف مردوم لا يؤدي إلى أي مكان." % label))
        if chamfer_clear(float(size), t) <= 0:
            out.append(_issue("CHAMFER_TOO_SMALL", fid, "%s: %s م أقصر من أن يبقى له وجه داخلي بجدار سماكته %s م."
                              % (label, fmt(size), fmt(t))))
    for edge in EDGES:
        lo, hi, length = legs(room, edge, rect)
        if lo + (length - hi) > length + EPS:
            out.append(_issue("CHAMFER_TOO_LARGE", None, "الشطفان على الجدار %s (%s م و%s م) أطول من الجدار (%s م)."
                              % (EDGE_AR[edge], fmt(lo), fmt(length - hi), fmt(length))))
    mouths = {e: [] for e in EDGES}
    for n, bay in enumerate(_items(room, "bays")):
        label, fid = _name(bay, "البروز", n), bay.get("id")
        problem = _bay_problem(bay)
        if problem is not None:
            out.append(_issue(problem, fid, "%s: %s." % (label, _BAY_WORDS[problem])))
            continue
        geom = _bay_local(bay)
        edge = bay["edge"]
        lo, hi, length = legs(room, edge, rect)
        if geom["a"] < lo + t - EPS or geom["b"] > hi - t + EPS:
            out.append(_issue("BAY_OUTSIDE_EDGE", fid,
                              "%s: فتحته من %s إلى %s م على الجدار %s، وتتسع بين %s و%s م (طول الجدار %s م، "
                              "ويبقى سمك جدار %s م عند كل طرف)." % (label, fmt(geom["a"]), fmt(geom["b"]), EDGE_AR[edge],
                                                                   fmt(lo + t), fmt(hi - t), fmt(length), fmt(t))))
        for other_fid, a, b in mouths[edge]:
            if geom["a"] < b + t - EPS and a < geom["b"] + t - EPS:
                out.append(_issue("BAYS_OVERLAP", fid, "%s يتداخل مع البروز «%s» على الجدار %s أو يلاصقه دون جدار بينهما."
                                  % (label, other_fid, EDGE_AR[edge])))
        mouths[edge].append((fid, geom["a"], geom["b"]))
        for key in OPENING_KEYS:
            out += _opening_issues(bay, key, label, [f["length"] for f in geom["facets"]])
    for n, ch in enumerate(_items(room, "chamfers")):
        corner = ch.get("corner")
        if corner in sizes and sizes[corner] == ch.get("size"):
            for key in OPENING_KEYS:
                out += _opening_issues(ch, key, _name(ch, "الشطف", n), [sizes[corner] * _SQRT2])
    for key in OPENING_KEYS:
        for op in _items(room, key):
            if op.get("edge") not in EDGES or not _num(op.get("offset")):
                continue
            width = op.get("width", 0.9)
            if not _num(width) or width <= 0:
                continue
            edge, a, b = op["edge"], op["offset"] - width / 2.0, op["offset"] + width / 2.0
            word, runs, lies = ("باب", "يمتد", "يقع") if key == "doors" else ("نافذة", "تمتد", "تقع")
            lo, hi, length = legs(room, edge, rect)
            if (lo > 0 and a < lo - OPENING_TOL_M) or (hi < length and b > hi + OPENING_TOL_M):
                out.append(_issue("OPENING_ON_CHAMFER_LEG", op.get("id"),
                                  "%s على الجدار %s %s على ساق الشطف (من %s إلى %s م، والجدار بين %s و%s م)."
                                  % (word, EDGE_AR[edge], runs, fmt(a), fmt(b), fmt(lo), fmt(hi))))
            for fid, ma, mb in mouths[edge]:
                if min(b, mb) - max(a, ma) > OPENING_TOL_M:
                    out.append(_issue("OPENING_IN_BAY_MOUTH", op.get("id"),
                                      "%s على الجدار %s %s في فتحة البروز «%s» (من %s إلى %s م) — "
                                      "الفتحات في البروز تُكتب على أضلاعه." % (word, EDGE_AR[edge], lies, fid, fmt(ma),
                                                                            fmt(mb))))
    return out


def _opening_issues(feature, key, label, lengths):
    out = []
    value = feature.get(key)
    if value is None:
        return out
    if not isinstance(value, list):
        return [_issue("FEATURE_OPENING_INVALID", feature.get("id"), "%s: %s يُكتب قائمة." % (label, key))]
    word, valid = ("باب", "صالح") if key == "doors" else ("نافذة", "صالحة")
    for i, op in enumerate(value):
        facet = _index(op.get("facet", 0)) if isinstance(op, dict) else None
        if (not isinstance(op, dict) or facet is None or not 0 <= facet < len(lengths)
                or not _num(op.get("offset")) or not _num(op.get("width")) or op["width"] <= 0
                or any(k in op and (not _num(op[k]) or op[k] < 0 or (k == "height" and op[k] == 0))
                       for k in ("height", "sill"))):
            out.append(_issue("FEATURE_OPENING_INVALID", feature.get("id"),
                              "%s: %s رقم %d غير %s — facet رقم ضلع من 0 إلى %d، وoffset وwidth أعداد والعرض موجب."
                              % (label, word, i + 1, valid, len(lengths) - 1)))
            continue
        a, b = op["offset"] - op["width"] / 2.0, op["offset"] + op["width"] / 2.0
        if a < -OPENING_TOL_M or b > lengths[facet] + OPENING_TOL_M:
            out.append(_issue("FEATURE_OPENING_OUTSIDE_FACET", feature.get("id"),
                              "%s: %s على الضلع %d خارج حدوده (من %s إلى %s م، وطول الضلع %s م)."
                              % (label, word, facet, fmt(a), fmt(b), fmt(lengths[facet]))))
    return out


# ── overlap between rooms ────────────────────────────────────────────────────
def _pieces(room):
    """(core polygon, [bay polygons]): convex pieces of the room, counterclockwise."""
    rect = _rect(room)
    if rect is None:
        return None, []
    bays = [_ccw(_bay_world(rect, bay, geom)) for bay, _, geom in _good_bays(room, rect)] if has_shape(room) else []
    return _ccw(_core(room, rect)), bays


def _clip(subject, clip):
    """Sutherland–Hodgman: ``subject`` inside the convex counterclockwise ``clip``."""
    out = subject
    for i in range(len(clip)):
        if not out:
            break
        ax, az = clip[i]
        bx, bz = clip[(i + 1) % len(clip)]
        ex, ez = bx - ax, bz - az
        src, out = out, []
        for j in range(len(src)):
            p, q = src[j], src[(j + 1) % len(src)]
            sp = ex * (p[1] - az) - ez * (p[0] - ax)
            sq = ex * (q[1] - az) - ez * (q[0] - ax)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                k = sp / (sp - sq)
                out.append([p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k])
    return out


def _min_width(poly):
    """The narrowest width of a convex polygon (0 when it is flat)."""
    if len(poly) < 3:
        return 0.0
    best = None
    for i in range(len(poly)):
        ax, az = poly[i]
        bx, bz = poly[(i + 1) % len(poly)]
        length = math.hypot(bx - ax, bz - az)
        if length < 1e-12:
            continue
        far = max(abs((bx - ax) * (p[1] - az) - (bz - az) * (p[0] - ax)) / length for p in poly)
        best = far if best is None else min(best, far)
    return best or 0.0


def overlap_area(room_a, room_b):
    """The area two rooms' outlines share (bays and chamfers included)."""
    core_a, bays_a = _pieces(room_a)
    core_b, bays_b = _pieces(room_b)
    if core_a is None or core_b is None:
        return 0.0
    total = 0.0
    for p in [core_a] + bays_a:
        for q in [core_b] + bays_b:
            shared = _clip(p, q)
            if len(shared) >= 3:
                total += abs(_signed_area(shared))
    return total


def bay_overlap(room_a, room_b, tol=OPENING_TOL_M):
    """The area a bay of either room shares with the other room, counting only
    overlaps deeper than ``tol`` across (as acs_validate's rect overlap): 0 when none."""
    core_a, bays_a = _pieces(room_a)
    core_b, bays_b = _pieces(room_b)
    if core_a is None or core_b is None or not (bays_a or bays_b):
        return 0.0
    total = 0.0
    pairs = [(p, q) for p in bays_a for q in [core_b] + bays_b] + [(p, core_a) for p in bays_b]
    for p, q in pairs:
        shared = _clip(p, q)
        if len(shared) >= 3 and _min_width(shared) > tol:
            total += abs(_signed_area(shared))
    return total
