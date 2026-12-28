"""Room sizes: clear internal dimensions by default (owner decision 2026-12-01).

The owner, 2026-12-01: «Please use clear internal dimensions by default
throughout ACS. If I specify a kitchen as 5.75 × 5.50 m, I expect those exact
dimensions between the finished inside faces of the walls. Use wall centrelines
only when explicitly requested, and label them clearly. If the requested clear
size cannot fit within the building footprint, show me the proposed size and
ask for approval before reducing it.»

Before this, a written size meant different things in different flows: his
villa (9a8c6ede, approved V1) took «مطبخ 5.75 × 5.50» as wall centrelines
(clear 5.55 × 5.30), other flows added 0.20 m, and the sheets wrote the
centreline size (engineering review 2026-11-30, systemic issue 5). One
convention, here, for all of ACS:

* A size the owner states is CLEAR, between the finished inside faces of the
  walls, unless he says it is measured on the wall centrelines («محوري», «من محور
  الجدار», «من منتصف الجدار», centreline, axis): :func:`says_centreline`,
  :func:`basis_of`, :func:`size_basis` (acs_brief_check reads the brief's sizes
  with them).
* The canonical model keeps each room as its wall-centreline rectangle
  (``rect``) and builds every wall centred on its edges. :func:`clear_room_size`
  / :func:`clear_sizes` measure the clear size between the faces ACS draws: an
  edge is walled as the sheets wall it (acs_plan_drafting: declared walls, an
  open plan's outline, at least half the edge covered), and each wall takes its
  thickness from the model (:func:`thicknesses`: the room's ``wall_t``, else
  meta.exterior_wall_t / meta.interior_wall_t, else ``wall_t``); an open edge
  is not reduced; finishes are not modelled, so the drawn face is the finished
  face. :func:`centreline_size`, :func:`rect_for_clear` and :func:`stated_rect`
  (quick generation's planner, free size fit and fallback) turn a stated clear
  size into the rectangle the geometry needs. The sheets (PDF/SVG/DXF), the
  IFC, the page, the designer's report facts (acs_report_facts, a standard-
  library twin held to this by a test) and the brief check all measure here.
* Labels: :func:`size_label` gives «5.75 × 5.50» for a clear size and
  «محوري 5.75 × 5.50» for a centreline one.
* The owner's stated sizes are acs_brief_check's requested rows (metric
  stated_room_size_m, each with its basis), held to ±0.05 m by its review. Here:
  which rooms each row names (:func:`size_targets`), the ACS Designer's
  proposed sizes put on those rows as «مقاس مقترح» (:func:`proposals`), which
  approval waits on until the owner accepts or edits; and :func:`enlarge`, a new
  version grown to the stated clear sizes where they fit, offered for a version
  that does not keep them (stored versions are never changed).
* Bays and chamfers (acs_room_shape) do not change a room's clear size: it is
  the rectangle's, between the faces of its walls, as if the bay's mouth and the
  chamfer's legs were walled (nominal coverage in :func:`floor_walls`). Their
  own clear sizes and areas are told beside it: :func:`shape_label`,
  :func:`area_label`.

Deterministic, no provider call, no I/O.
"""
from __future__ import annotations

import bisect
import copy
from contextlib import contextmanager
from contextvars import ContextVar
import functools
import json
import math
import re

import acs_room_shape as RS
from acs_geometry_contract import core_room

CLEAR = "clear"
CENTRELINE = "centreline"
BASES = (CLEAR, CENTRELINE)
TOLERANCE_M = 0.05          # a stated size is kept when every side is within this (the owner's ±0.05 m)
EDGES = ("N", "S", "E", "W")
MAX_ROWS = 256
DEFAULT_WALL_T = 0.15       # the drafting's own fallback when a model states no thickness

# ── the convention: clear unless the owner says centreline ─────────────────────
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")
_FOLD = str.maketrans("أإآٱىة", "اااايه")
_MARKS = re.compile(r"[ً-ٰٟـ]")
# Explicit centreline wording, matched on folded text (no marks, ا/ي/ه folded).
_CENTRE = re.compile(
    r"محوري|محوريه|محوريا|محاور\s+(?:ال)?جدر|محور\s+(?:ال)?جدا?ر|من\s+(?:ال)?محور|علي\s+(?:ال)?محاور|"
    r"منتصف\s+(?:ال)?جدا?ر|من\s+(?:ال)?منتصف|وسط\s+(?:ال)?جدا?ر|"
    r"cent(?:re|er)[\s-]?lines?|\baxis\b|\baxes\b|\baxial\b|\bc/c\b|cent(?:re|er)\s+to\s+cent(?:re|er)")
# The word between stays in the clause: «غير صافية. من محور الجدار» says centrelines
# (acs_brief_check.IN_CLAUSE; room-dimensions.mjs NEGATION mirrors it).
_NEGATION = re.compile(r"(?<!\w)و?(?:ليس|ليست|غير|لا|بدل|بدلا\s+من|not|non|instead\s+of)[^\S\n]+(?:[^\s.،,؛;:!؟?]+[^\S\n]+)?$")
_SIZES_WORD = re.compile(r"مقاس|ابعاد|مساح|sizes?|dimensions?|measurements?")


def plain(text):
    """Text without vowel marks or tatweel, in Western digits («٥٫٧٥» -> 5.75)."""
    return _MARKS.sub("", text).translate(_DIGITS) if isinstance(text, str) else ""


def fold(text):
    """:func:`plain` text compared as written: one alef, ي/ى and ه/ة alike. Folding
    keeps every position of :func:`plain`, so a match in one is a place in the other."""
    return plain(text).translate(_FOLD).lower()


def _centre_said(text):
    """True when ``text`` (folded) names centreline measurement, not negated."""
    for found in _CENTRE.finditer(text):
        if not _NEGATION.search(text[max(0, found.start() - 24):found.start()]):
            return True
    return False


def says_centreline(text):
    """True when ``text`` says its sizes are measured on the wall centrelines."""
    return _centre_said(fold(text))


def basis_of(text):
    """CENTRELINE when the text says its sizes are on the wall centrelines, else CLEAR."""
    return CENTRELINE if _centre_said(fold(text)) else CLEAR


# A centreline instruction for one room must not change another room on the
# same line. Decimal punctuation stays inside its clause.
_CLAUSE_END = re.compile(r"[\n؛;!?؟]|(?<!\d)[.،,]|[.،,](?!\d)|\s+(?=و\s*(?:ال)?(?:مطبخ|مجلس|غرف|صاله|حمام|مقلط|مكتب|ممر|مخزن|دوره)"
                         r"|and\s+(?:the\s+)?(?:kitchen|bedroom|bathroom|office|hall|living|dining))")
_CLEAR_WORD = re.compile(r"(?<!\S)(?:ال)?صاف(?:ي[ها]?|ه)?(?!\w)|\bclear\b")
_BASIS_EXCEPTION = re.compile(r"(?:^|\s)(?:باستثناء|ما\s*عدا|عدا|الا|except(?:\s+for)?)\s+")


@functools.lru_cache(maxsize=4)
def declared_basis(text):
    """A statement about all dimensions, separate from individual size requests."""
    for clause in (part for segment in _CLAUSE_END.split(fold(text)) for part in _BASIS_EXCEPTION.split(segment)):
        if _SIZES_WORD.search(clause) and not re.search(r"\d", clause) and _centre_said(clause):
            return CENTRELINE
    return CLEAR


def size_basis(text, start=None, end=None):
    """The basis at a marks-free position. Local wording overrides the general convention."""
    if start is None:
        return basis_of(text)
    folded, starts, ends = _clause_cuts(text)
    after = bisect.bisect_left(starts, start)
    left = ends[after - 1] if after else 0
    right = starts[after] if after < len(starts) else len(folded)
    parts = _BASIS_EXCEPTION.split(folded[left:start])
    clause = parts[-1] + _BASIS_EXCEPTION.split(folded[start:right], 1)[0]
    if _centre_said(clause):
        return CENTRELINE
    if _CENTRE.search(clause):
        return CLEAR
    for found in _CLEAR_WORD.finditer(clause):
        if not _NEGATION.search(clause[max(0, found.start() - 24):found.start()]):
            return CLEAR
    return CLEAR if len(parts) > 1 else declared_basis(folded)


@functools.lru_cache(maxsize=4)
def _clause_cuts(text):
    """(folded text, starts of its clause ends, their ends), worked out once a text: a room
    programme asks the basis of each of its sizes, and folding the whole of it again for every
    one took 14 seconds of a 20,000-character description (audit 25-12)."""
    folded = fold(text)
    cuts = [cut.span() for cut in _CLAUSE_END.finditer(folded)]
    return folded, [a for a, _ in cuts], [b for _, b in cuts]


def fmt(value):
    """Metres to two decimals («5.50»), as the sheets write lengths."""
    return "%.2f" % (float(value) + 0.0)


def size_label(w, d, basis=CLEAR):
    """«5.75 × 5.50» for a clear size; «محوري 5.75 × 5.50» for a centreline one."""
    text = "%s × %s" % (fmt(w), fmt(d))
    return ("محوري " + text) if basis == CENTRELINE else text


def said_label(w, d, basis=CLEAR):
    """The size with its basis in words: «5.75 × 5.50 صافيًا» / «محوري 5.75 × 5.50»."""
    return size_label(w, d, basis) if basis == CENTRELINE else size_label(w, d) + " صافيًا"


# ── the math ───────────────────────────────────────────────────────────────────
def _num(value):
    return type(value) in (int, float) and math.isfinite(value)


def _thickness(*values):
    return next((float(v) for v in values if _num(v) and 0 < v < 2), None)


def thicknesses(model, thickness=None, room=None):
    """{"exterior", "interior", "finish"} in metres, as the model states them: a
    room's own ``wall_t``, else meta.exterior_wall_t / meta.interior_wall_t, else
    the model's ``wall_t`` (every ACS model states that one; the drawings, the IFC
    and the 3D build every wall at it). Finishes are not modelled: the drawn face
    is the finished face. A caller that knows more overrides with ``thickness``."""
    model = model if isinstance(model, dict) else {}
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    own = room.get("wall_t") if isinstance(room, dict) else None
    base = _thickness(model.get("wall_t")) or DEFAULT_WALL_T
    out = {"exterior": _thickness(own, meta.get("exterior_wall_t")) or base,
           "interior": _thickness(own, meta.get("interior_wall_t")) or base, "finish": 0.0}
    for key, value in (thickness or {}).items():
        if key in out and _num(value) and value >= 0:
            out[key] = float(value)
    return out


def _face(kind, t):
    """Distance from a wall's centreline to its finished inside face."""
    if kind is None:
        return 0.0
    return t[kind] / 2.0 + t["finish"]


def clear_from_rect(w, d, walls, thickness):
    """(clear w, clear d) of a w × d centreline rectangle. ``walls`` maps each
    edge to "exterior", "interior" or None (open); ``thickness`` as
    :func:`thicknesses` (a number is one thickness for every wall)."""
    t = thickness if isinstance(thickness, dict) else {"exterior": float(thickness),
                                                       "interior": float(thickness), "finish": 0.0}
    cw = w - _face(walls.get("W"), t) - _face(walls.get("E"), t)
    cd = d - _face(walls.get("N"), t) - _face(walls.get("S"), t)
    return max(0.0, cw), max(0.0, cd)


def centreline_size(clear_w, clear_d, walls=None, thickness=0.2):
    """The centreline rectangle's (w, d) for a clear size: the inverse of
    :func:`clear_from_rect`. ``walls`` defaults to a room walled on all four
    sides by interior walls."""
    walls = walls if walls is not None else {e: "interior" for e in EDGES}
    t = thickness if isinstance(thickness, dict) else {"exterior": float(thickness),
                                                       "interior": float(thickness), "finish": 0.0}
    return (clear_w + _face(walls.get("W"), t) + _face(walls.get("E"), t),
            clear_d + _face(walls.get("N"), t) + _face(walls.get("S"), t))


def rect_for_clear(x, z, clear_w, clear_d, model=None, walls=None, thickness=None):
    """[x, z, w, d]: the centreline rectangle whose clear size is clear_w × clear_d,
    its north-west corner kept at (x, z)."""
    w, d = centreline_size(clear_w, clear_d, walls, thicknesses(model, thickness))
    return [round(x, 6), round(z, 6), round(w, 6), round(d, 6)]


def stated_rect(w, d, basis=CLEAR, thickness=0.2):
    """(w, d) of the centreline rectangle ACS plans for a size stated in ``basis``:
    a clear size plus one wall thickness each way (a room walled all round,
    :func:`centreline_size`), or the size itself when it was said centreline.
    Quick generation plans its rooms with it (acs_floor_program)."""
    if basis == CENTRELINE:
        return float(w), float(d)
    return centreline_size(float(w), float(d), None, thickness)


def _templates(model):
    """[(template, level)] of the model's floors, each template once (its first level)."""
    seen, out = set(), []
    for level in model.get("levels") or []:
        template = level.get("template") if isinstance(level, dict) else None
        if isinstance(template, str) and template not in seen and template in (model.get("floors") or {}):
            seen.add(template)
            out.append((template, level))
    return out


_wall_pass = ContextVar("acs_room_wall_pass", default=None)


@contextmanager
def read_only_wall_pass():
    """Share wall classifications within one small plan's read-only review.

    The verifier, review sheet and clear-size list each work with detached
    JSON models. No measurements survive this request or reach a later edit.
    """
    token = _wall_pass.set({})
    try:
        yield
    finally:
        _wall_pass.reset(token)


def floor_walls(model, template, level=None):
    kept = _wall_pass.get()
    if kept is None:
        return _classify_walls(model, template, level)
    # Compare complete inputs, including level kind and wall defaults. Avoid
    # object-id keys (different consumers get different decoded snapshots).
    try:
        key = json.dumps([template, level, model], ensure_ascii=False, allow_nan=False,
                         separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError):
        return _classify_walls(model, template, level)
    if key in kept:
        return {room: dict(edges) for room, edges in kept[key].items()}
    walls = _classify_walls(model, template, level)
    if len(kept) < 8 and len(key) <= 65536:
        kept[key] = {room: dict(edges) for room, edges in walls.items()}
    return walls


def _classify_walls(model, template, level=None):
    """{room id: {edge: "exterior" | "interior" | None}} of one floor template,
    walled as the sheets wall it (acs_plan_drafting: declared walls, the
    envelope of an open plan, an edge at least half covered is walled)."""
    import acs_plan_drafting as DRAFT
    rooms = [r for r in (model.get("floors") or {}).get(template, {}).get("rooms") or []
             if isinstance(r, dict) and isinstance(r.get("rect"), list) and len(r["rect"]) == 4]
    level = level if isinstance(level, dict) else {"template": template}
    snap = DRAFT._Snap()
    pieces = DRAFT._wall_pieces(model, rooms, snap)
    by_line = {}
    for run in DRAFT._merge_runs(pieces + DRAFT._envelope_pieces(model, level, rooms, pieces, snap)):
        by_line.setdefault((run[1], round(run[2], 3)), []).append(run)
    # Nominal coverage: a bay's mouth and a chamfer's legs on a declared wall count as
    # walled, so a feature never changes the room's clear size (a bay wider than half
    # its edge would otherwise leave the edge "open" and the room larger).
    if any(RS.has_shape(room) for room in rooms):
        from acs_geometry_contract import INDUSTRIAL_TYPES, wall_edges
        meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
        industrial = str(meta.get("type", "residential")).lower() in INDUSTRIAL_TYPES
        for room in rooms:
            if not RS.has_shape(room):
                continue
            for edge in wall_edges(room, industrial):
                axis, fixed, u0, _ = DRAFT._edge_line(edge, room["rect"])
                fixed = snap(DRAFT._fixed_dim(axis), fixed)
                for lo, hi in RS.feature_spans(room, edge):
                    by_line.setdefault((axis, round(fixed, 3)), []).append(
                        ("feature", axis, fixed, u0 + lo, u0 + hi))
    lines = {}
    for room in rooms:
        for edge in EDGES:
            axis, fixed, u0, u1 = DRAFT._edge_line(edge, room["rect"])
            lines.setdefault((axis, round(fixed, 3)), []).append((id(room), u0, u1))
    out = {}
    for room in rooms:
        walls = {}
        for edge in EDGES:
            axis, fixed, u0, u1 = DRAFT._edge_line(edge, room["rect"])
            fixed = snap(DRAFT._fixed_dim(axis), fixed)
            if DRAFT._coverage_fraction(by_line.get((axis, round(fixed, 3)), ()), axis, fixed, u0, u1) < 0.5:
                walls[edge] = None
                continue
            shared = any(other != id(room) and min(a1, u1) - max(a0, u0) > 0.01
                         for other, a0, a1 in lines.get((axis, round(fixed, 3)), ()))
            walls[edge] = "interior" if shared else "exterior"
        out.setdefault(room.get("id"), walls)
    return out


def clear_sizes(model, thickness=None):
    """{(template, room id): (clear w, clear d)} for every room of every floor."""
    out = {}
    for template, level in _templates(model):
        try:
            walls = floor_walls(model, template, level)
        except Exception:                    # malformed walls: the review refuses them; no size here
            continue
        for room in model["floors"][template].get("rooms") or []:
            if isinstance(room, dict) and room.get("id") in walls and (template, room["id"]) not in out:
                out[(template, room["id"])] = clear_from_rect(float(room["rect"][2]), float(room["rect"][3]),
                                                              walls[room["id"]], thicknesses(model, thickness, room))
    return out


def clear_room_size(room, model, rooms=None, thickness=None, *, _walls_by_template=None):
    """(clear w, clear d) of one room of ``model``: between the finished inside
    faces of its walls, from the model's wall thicknesses, walled as the sheets
    wall it. ``rooms``: the room's floor when the caller has it (else the
    template holding the room; a room in none is measured by its own walls).
    A read-only pass over one model can supply an initially empty dictionary
    for the shared wall classifications. Never retain it across edits."""
    floors = model.get("floors") if isinstance(model.get("floors"), dict) else {}
    template = next((name for name, floor in floors.items() if isinstance(floor, dict)
                     and isinstance(floor.get("rooms"), list) and (rooms is None or floor["rooms"] is rooms)
                     and any(r is room for r in floor["rooms"])), None)
    if template is None:
        template = next((name for name, floor in floors.items() if isinstance(floor, dict) and any(
            isinstance(r, dict) and r.get("id") == room.get("id") for r in floor.get("rooms") or [])), None)
    if template is not None:
        if _walls_by_template is not None and template in _walls_by_template:
            floor_map = _walls_by_template[template]
        else:
            level = next((lv for t, lv in _templates(model) if t == template), {"template": template})
            floor_map = floor_walls(model, template, level)
            if _walls_by_template is not None:
                _walls_by_template[template] = floor_map
        walls = floor_map.get(room.get("id"))
    else:
        walls = None
    if walls is None:
        from acs_geometry_contract import INDUSTRIAL_TYPES, wall_edges
        meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
        own = wall_edges(room, str(meta.get("type", "residential")).lower() in INDUSTRIAL_TYPES)
        walls = {e: "exterior" if e in own else None for e in EDGES}
    return clear_from_rect(float(room["rect"][2]), float(room["rect"][3]), walls, thicknesses(model, thickness, room))


def noted_sizes(model):
    """``of(template, room) -> (w, d, clear?)`` for the notes of a review: a room between
    the finished faces of its walls, as the plan, its PDF and the owner state it (launch
    QA round 2, P-101: a note said «أقصر أضلاعه 2 م» of a room drawn 3.35 × 1.80). Where
    the walls cannot be measured: its centreline sides and False, and the note names
    them «على محاور الجدران»."""
    try:
        sizes = clear_sizes(model)
    except Exception:
        sizes = {}

    def of(template, room):
        w, d = float(room["rect"][2]), float(room["rect"][3])
        got = sizes.get((template, room.get("id")))
        if got and all(math.isfinite(v) and v > 0 for v in got) and got[0] <= w + 1e-6 and got[1] <= d + 1e-6:
            return got[0], got[1], True
        return w, d, False
    return of


def matches(stated, built, tol=TOLERANCE_M):
    """True when a built (w, d) keeps a stated one within ``tol`` on every side, either way round."""
    a, b = stated
    w, d = built
    return (abs(a - w) <= tol + 1e-9 and abs(b - d) <= tol + 1e-9) or \
           (abs(a - d) <= tol + 1e-9 and abs(b - w) <= tol + 1e-9)


def oriented(stated, built):
    """``built`` in the order of ``stated`` (an owner writes width or depth first)."""
    a, b = stated
    w, d = built
    return (w, d) if abs(a - w) + abs(b - d) <= abs(a - d) + abs(b - w) + 1e-9 else (d, w)


# ── the owner's stated sizes (acs_brief_check's requested rows) ───────────────
# The brief's stated room sizes are requested rows (metric stated_room_size_m,
# acs_brief_check.extract, each with its basis); the review holds the design to
# them within ±0.05 m (acs_brief_check.check). Here: which rooms each row names,
# the designer's proposed sizes put on those rows, and a version grown to them.
SIZE_METRIC = "stated_room_size_m"


def size_rows(requirements, brief):
    """The stated room-size rows a version is held to (acs_brief_check.rows_for)."""
    import acs_brief_check as BC
    return [r for r in BC.rows_for(requirements if isinstance(requirements, list) else [], brief or "")
            if isinstance(r, dict) and r.get("metric") == SIZE_METRIC and isinstance(r.get("sides"), list)
            and len(r["sides"]) == 2 and all(_num(v) and v > 0 for v in r["sides"])]


def size_targets(model, rows):
    """[(row, [(template, room)])]: the rooms each stated size names, as the review
    pairs them (the master bedroom first; rooms of the size first, then the nearest)."""
    import acs_brief_check as BC
    used, out = set(), []
    ordered = sorted(rows, key=lambda r: (0 if r.get("master") else 1, rows.index(r)))
    for row in ordered:
        family, master = row.get("family"), row.get("master") is True
        named = BC.named_room(row)
        if family not in BC.FAMILIES and named is None:
            continue
        level = row.get("level") if type(row.get("level")) is int else None
        basis = row.get("basis") if row.get("basis") in BASES else CLEAR
        found = [(t, r) for t, r in BC._rooms(model, level) if (t, r.get("id")) not in used
                 and (r.get("id") == named if named is not None else BC.in_family(r, family, master))]
        want = row["sides"][0] * row["sides"][1]

        def rank(item, basis=basis, row=row, want=want):
            built = BC._size(item[1], model, basis)
            other = family == "bedroom" and not master and BC.in_family(item[1], "bedroom", True)
            return (0 if BC.keeps(built, row) else 1, other, abs(built[0] * built[1] - want))
        count = row.get("count") if type(row.get("count")) is int and row["count"] > 0 else 1
        chosen = sorted(found, key=rank)[:count]
        used.update((t, r.get("id")) for t, r in chosen)
        out.append((row, chosen))
    return out


def rooms_of(model, row, rows=()):
    """The rooms of one stated size, beside the sizes of ``rows`` (size_targets): the master's own
    room is not counted again among «4 غرف نوم»."""
    sized = [r for r in rows if isinstance(r, dict) and r is not row and r.get("id") != row.get("id")
             and r.get("metric") == row.get("metric") and isinstance(r.get("sides"), list) and len(r["sides"]) == 2]
    return next((rooms for r, rooms in size_targets(model, sized + [row]) if r is row), [])


def built_size(model, row, rooms):
    """The size the rooms of a row have, in its basis, when they all have one
    size (within ±0.05 m), oriented as stated; else None."""
    import acs_brief_check as BC
    basis = row.get("basis") if row.get("basis") in BASES else CLEAR
    sizes = [BC._size(r, model, basis) for _, r in rooms]
    if not sizes or any(not BC._pair_match(s, sizes[0]) for s in sizes):
        return None
    w, d = oriented(row["sides"], sizes[0])
    return [round(w, 2), round(d, 2)]


def distinct_sizes(sizes, stated):
    """The sizes a list of rooms' (w, d) holds, smallest first and rounded to the
    centimetre: [[w, d], …]. The first is oriented as ``stated``, the others as the
    first, so they read alike. Rooms within ±0.05 m of a size listed share it, so
    every room keeps one of them."""
    import acs_brief_check as BC
    found = []
    for size in sorted(sizes, key=lambda s: (round(s[0] * s[1], 4), min(s), max(s))):
        if any(BC._pair_match(size, have) for have in found):
            continue
        w, d = oriented(found[0] if found else stated, size)
        found.append([round(w, 2), round(d, 2)])
    return found


def built_sizes(model, row, rooms, limit=6):
    """Each size the rooms of a row have, in its basis (distinct_sizes): the flats of
    a floor are seldom one size (a kitchen 3.5 × 2.8, its neighbour's 3.56 × 2.8).
    None for no rooms, or more than ``limit`` sizes."""
    import acs_brief_check as BC
    basis = row.get("basis") if row.get("basis") in BASES else CLEAR
    found = distinct_sizes([BC._size(r, model, basis) for _, r in rooms], row["sides"])
    return found if 0 < len(found) <= limit else None


def proposals(building, rows):
    """Put the sizes the ACS Designer proposes (building.json meta.room_sizes: a
    stated size it could not fit, the largest clear size that fits, and why) on
    the stated rows they answer, as «مقاس مقترح». The rows stay the owner's; the
    review blocks approval until he accepts each one or the room is edited.

    Launch QA 2026-12-02 (P-4): an owner who uploads his drawing writes «نفس
    المقاسات المكتوبة على المخطط»; his sizes are on the drawing, not in the brief,
    so no row answered the designer's two proposals (kitchen 5.75 -> 4.50, store
    4.00 -> 2.75) and they were dropped: the review showed the smaller kitchen as
    plain and approval did not wait. A proposal no stated row answers becomes a
    row of its own (:func:`drawn_row`): the size written on the owner's drawing,
    held against that one room, with the proposal for his yes."""
    meta = building.get("meta") if isinstance(building, dict) and isinstance(building.get("meta"), dict) else {}
    listed = meta.pop("room_sizes", None)
    if not isinstance(listed, list):
        return rows
    sized = [r for r in rows if isinstance(r, dict) and r.get("metric") == SIZE_METRIC]
    paired = {id(row): rooms for row, rooms in size_targets(building, sized)}
    added = []
    for item in listed[:MAX_ROWS]:
        if not isinstance(item, dict):
            continue
        proposed = item.get("proposed")
        stated = item.get("stated") if isinstance(item.get("stated"), list) else None
        answered = False
        if isinstance(proposed, list) and len(proposed) == 2 and all(_num(v) and 0.3 <= v <= 60 for v in proposed):
            for row in sized:
                ids = {r.get("id") for _, r in paired.get(id(row), ())}
                if item.get("room_id") in ids or (stated and len(stated) == 2 and all(_num(v) for v in stated)
                                                  and matches(row["sides"], stated)):
                    row["proposed"] = [round(float(v), 2) for v in oriented(row["sides"], proposed)]
                    reason = item.get("reason") if isinstance(item.get("reason"), str) else ""
                    row["proposed_reason"] = re.sub(r"\s+", " ", reason).strip()[:240] or None
                    answered = True
                    break
        if not answered:
            row = drawn_row(building, item, [r.get("id") for r in rows if isinstance(r, dict)] + [r["id"] for r in added])
            if row is not None:
                added.append(row)
    if added:
        import acs_brief_check as BC
        rows[:] = [r for r in rows if not (isinstance(r, dict) and r.get("metric") == BC.NONE_STATED)] + added
    return rows


# A stated size a generated plan does not keep (owner launch test 2026-12-02, A-1): the
# reasons acs_floor_program gives a confirmed floor program's sizes, in the same words.
SMALLER = 'لم يتسع الدور لهذا المقاس الصافي دون تصغير غرف أخرى؛ هذا أكبر ما اتسع له في المخطط المولّد'
LARGER = 'رُسمت الغرفة أكبر من مقاسك ولم يتسع تصغيرها دون تغيير غرف أخرى'


def generated_proposals(model, requirements, brief=""):
    """``requirements`` with each stated room size the generated ``model`` does not keep
    carrying the size it has as «مقاس مقترح» (``proposed``, ``proposed_reason``): the
    owner's row stays his, and the review blocks approval until he accepts it
    (accept_design_value) or the room is edited. Nothing moves; no provider call."""
    _, rows, _ = enlarge(model, requirements, brief, grow=False)
    found = {r.get("id"): r for r in rows if isinstance(r.get("proposed"), list)}
    out = []
    for row in requirements:
        sized = found.get(row.get("id")) if isinstance(row, dict) and row.get("metric") == SIZE_METRIC else None
        if sized is None:
            out.append(row)
            continue
        proposed = sized["proposed"]
        smaller = proposed[0] * proposed[1] < row["sides"][0] * row["sides"][1]
        new = dict(row, proposed=proposed, proposed_reason=SMALLER if smaller else LARGER)
        new.pop("proposed_also", None)
        if sized.get("proposed_also"):           # its rooms have several sizes (enlarge)
            new["proposed_also"] = sized["proposed_also"]
        out.append(new)
    return out


def size_findings(model, requirements, brief="", thickness=None):
    """Layout findings for each room a stated size names that is not at it (±0.05 m):
    PROGRAM_ROOM_SIZE_OFF with the rectangle to draw (``target_m``, the stated clear size
    plus the wall), as a confirmed floor program's sizes are (acs_floor_program), so the
    free fit and the layout repair bring the room to it. One per drawn room."""
    import acs_brief_check as BC
    rows = size_rows(requirements, brief)
    if not rows:
        return []
    wall = thicknesses(model, thickness)["interior"]
    out, seen = [], set()
    for row, rooms in size_targets(model, rows):
        basis = row.get("basis") if row.get("basis") in BASES else CLEAR
        tw, td = stated_rect(row["sides"][0], row["sides"][1], basis, wall)
        for template, room in rooms:
            key = (template, room.get("id"))
            if key in seen:
                continue
            seen.add(key)
            if BC.keeps(BC._size(room, model, basis), row):
                continue
            out.append({"code": "PROGRAM_ROOM_SIZE_OFF", "room_ref": [template, room.get("id")],
                        "target_m": [round(tw, 2), round(td, 2)], "target_m2": round(tw * td, 2),
                        "area_m2": round(float(room["rect"][2]) * float(room["rect"][3]), 2)})
    return out[:64]


DRAWN_SOURCE = "designer:drawing"   # a size the designer read off the owner's own drawing


def size_misses(model, requirements, brief=""):
    """{row id: metres}: how far the rooms each stated size names are from it, both sides together; 0.0
    within the review's tolerance."""
    import acs_brief_check as BC
    out = {}
    for row, rooms in size_targets(model, size_rows(requirements, brief)):
        basis = row.get("basis") if row.get("basis") in BASES else CLEAR
        out[row.get("id")] = 0.0
        for size in (BC._size(room, model, basis) for _, room in rooms):
            if not BC.keeps(size, row):
                out[row.get("id")] += sum(abs(a - b) for a, b in zip(row["sides"], oriented(row["sides"], size)))
    return out


def drawn_row(building, item, taken=()):
    """The size row of one meta.room_sizes entry whose proposal no stated row
    answers, or None. The size is the one written on the owner's drawing
    (``stated``, clear unless the entry says centreline), held against the one
    room the entry names (``room_id``); a side the drawing leaves unwritten
    (null) is the side the room has, so only the written side is compared. The
    row is the designer's reading of the owner's drawing (source «inferred»,
    confirmed, evidence in ACS's own words), and it carries the proposal: the
    review blocks approval until the owner accepts it (accept_design_value) or
    the room is edited. None when the entry proposes nothing, names no room of
    the building, or the room keeps the written size."""
    import acs_brief_check as BC
    stated, proposed = item.get("stated"), item.get("proposed")
    pairs = (isinstance(stated, list) and len(stated) == 2 and isinstance(proposed, list) and len(proposed) == 2)
    if not pairs or not any(_num(v) for v in stated) or not any(_num(v) for v in proposed):
        return None
    if any(v is not None and not (_num(v) and 0.3 <= v <= 60) for v in list(stated) + list(proposed)):
        return None
    rid = item.get("room_id")
    found = next(((t, r) for t, r in BC._rooms(building) if isinstance(rid, str) and r.get("id") == rid), None)
    if found is None:
        return None
    template, room = found
    basis = item.get("basis") if item.get("basis") in BASES else CLEAR
    built = BC._size(room, building, basis)
    sides = [round(float(v), 2) if _num(v) else round(built[i], 2) for i, v in enumerate(stated)]
    offer = [round(float(v), 2) if _num(v) else round(built[i], 2) for i, v in enumerate(proposed)]
    if matches(sides, offer) or matches(sides, built):
        return None
    family = next((f for f in BC.FAMILIES if BC.in_family(room, f)), None)
    name = BC._name(room).strip()[:40]
    label = "مقاس " + (BC.FAMILIES[family][2] if family and family != "bedroom" else "«%s»" % name)
    words = BC.BASIS_AR[basis]
    if all(_num(v) for v in stated):
        shown = BC._pair(*sides) + " " + words
        written = "%s × %s" % (fmt(stated[0]), fmt(stated[1]))
    else:
        axis = "العرض" if _num(stated[0]) else "العمق"
        value = stated[0] if _num(stated[0]) else stated[1]
        shown = "%s %s م %s" % (axis, BC._f(value), words)
        written = fmt(value)
    n, base = 1, "drawn-room-size-m"
    new = base
    while new in taken:
        n += 1
        new = "%s-%d" % (base, n)
    reason = item.get("reason") if isinstance(item.get("reason"), str) else ""
    row = {"id": new, "metric": SIZE_METRIC, "source": "inferred", "source_id": DRAWN_SOURCE, "confirmed": True,
           "evidence": "مكتوب على مخططك: %s %s" % (name, written), "expected": round(sides[0] * sides[1], 2),
           "label": label, "shown": shown, "room_id": rid, "family": family, "sides": sides, "count": 1,
           "basis": basis, "proposed": offer,
           "proposed_reason": re.sub(r"\s+", " ", reason).strip()[:240] or None}
    return {k: v for k, v in row.items() if v is not None}


def shape_label(room, model, thickness=None):
    """A room's bays and chamfers in plain Arabic, at their clear sizes (the exterior
    wall's thickness): «بروز خماسي الأضلاع 3.00 × 1.20 على الجدار الشمالي، شطف 1.50
    في الزاوية الشمالية الغربية». "" for a rectangle."""
    if not RS.has_shape(room):
        return ""
    return RS.shape_words(room, thicknesses(model, thickness, room)["exterior"])


def area_parts(room, model, clear=None, thickness=None):
    """acs_room_shape.area_parts at clear sizes: the clear rectangle (``clear``, the
    room's (clear w, clear d) when the caller has it), what each bay adds and each
    chamfer takes away. None for a rectangle."""
    if not RS.has_shape(room):
        return None
    w, d = clear if clear is not None else clear_room_size(room, model, thickness=thickness)
    return RS.area_parts(room, thicknesses(model, thickness, room)["exterior"], w * d)


def area_label(room, model, clear=None, thickness=None):
    """«38.50 م² + بروز 2.95 م² − شطف 2.20 م² = 39.25 م²», or "" for a rectangle."""
    parts = area_parts(room, model, clear, thickness)
    return RS.area_words(parts) if parts else ""


def complete_view(model, sizes):
    """clear_sizes may skip a failed floor. Keep that result retryable."""
    clear = sizes.get("clear") if isinstance(sizes, dict) else None
    return isinstance(clear, dict) and all(
        "%s/%s" % (template, room.get("id")) in clear
        for template, _ in _templates(model)
        for room in model["floors"][template].get("rooms") or []
        if isinstance(room, dict))


def view(model):
    """The page's room sizes: {"clear": {"template/room": [w, d, net area]}}; with a
    room that has bays or chamfers, also {"shape": {"template/room": {"words", "area",
    "total"}}} (the clear rectangle stays in "clear")."""
    sizes = clear_sizes(model)
    out = {"clear": {"%s/%s" % key: [round(w, 3), round(d, 3), round(w * d, 3)]
                     for key, (w, d) in sizes.items()}}
    if RS.features_present(model):
        shapes = {}
        for (template, rid), size in sizes.items():
            room = next((r for r in model["floors"][template].get("rooms") or []
                         if isinstance(r, dict) and r.get("id") == rid), None)
            if room is not None and RS.has_shape(room):
                parts = area_parts(room, model, size)
                shapes["%s/%s" % (template, rid)] = {"words": shape_label(room, model),
                                                     "area": RS.area_words(parts),
                                                     "total": round(parts["total"], 3)}
        out["shape"] = shapes
    return out


# ── a new version at the stated clear sizes (no provider call) ────────────────
STRETCH_MAX_COORDS = 600
STRETCH_STEPS = (1.0, 0.75, 0.5, 0.25)


def _envelope(model):
    """(x0, z0, x1, z1) the room rects may occupy: the plot rules' land less its
    setbacks, else the plot less its stated setbacks, inset by half the exterior
    wall so that the wall's outer face keeps the setback (live QA 2026-12-10, H1)."""
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    rules = meta.get("acs_plot_rules")
    h = thicknesses(model)["exterior"] / 2.0
    if isinstance(rules, dict) and isinstance(rules.get("envelope"), list):
        import acs_plot_rules as P
        env = P.face_envelope(rules)
        if isinstance(env, list) and len(env) == 4 and all(_num(v) for v in env):
            return env[0] + h, env[1] + h, env[0] + env[2] - h, env[1] + env[3] - h
    site = model.get("site") if isinstance(model.get("site"), dict) else {}
    sb = site.get("setbacks_m")
    if _num(site.get("w")) and _num(site.get("d")) and isinstance(sb, dict) and \
            all(_num(sb.get(k)) and sb[k] >= 0 for k in ("N", "E", "S", "W")):
        return sb["W"] + h, sb["N"] + h, site["w"] - sb["E"] - h, site["d"] - sb["S"] - h
    return None


def _solve(coords, fixed, total):
    """Shifts P_k of sorted coordinates with every gap growing or kept
    (P_k <= P_k+1), each fixed span [a, b] growing by exactly g
    (P_b - P_a = g), and the whole by at most ``total``: difference
    constraints, solved by Bellman-Ford. None when infeasible."""
    n = len(coords)
    edges = [(k + 1, k, 0.0) for k in range(n - 1)]          # P_k - P_k+1 <= 0
    for a, b, g in fixed:
        edges += [(a, b, g), (b, a, -g)]                       # P_b - P_a <= g, P_a - P_b <= -g
    edges.append((0, n - 1, total))                            # P_n-1 - P_0 <= total
    dist = [0.0] * n
    for _ in range(n + 1):
        changed = False
        for u, v, w in edges:
            if dist[u] + w < dist[v] - 1e-9:
                dist[v] = dist[u] + w
                changed = True
        if not changed:
            return [d - dist[0] for d in dist]
    return None                                                # still shortening: a negative cycle


def _mapping(coords, shifts, offset):
    def f(value):
        if value <= coords[0]:
            return value + shifts[0] + offset
        if value >= coords[-1]:
            return value + shifts[-1] + offset
        for k in range(len(coords) - 1):
            a, b = coords[k], coords[k + 1]
            if a <= value <= b:
                if b - a <= 1e-12:
                    return a + shifts[k] + offset
                share = (value - a) / (b - a)
                return a + shifts[k] + offset + share * (b + shifts[k + 1] - a - shifts[k])
        return value + offset
    return f


def _axis_plan(model, rows_by_ref, axis, env, fixed_refs):
    """(f, step) for one axis: the coordinate map that grows each stated room to
    its stated clear size (or ``step`` of the way), or (None, 0)."""
    lo, size = (0, 2) if axis == "x" else (1, 3)
    rooms = [(t, r) for t, lv in _templates(model) for r in model["floors"][t].get("rooms") or []
             if isinstance(r, dict) and isinstance(r.get("rect"), list)]
    values = sorted({round(float(r["rect"][lo]), 6) for _, r in rooms} |
                    {round(float(r["rect"][lo]) + float(r["rect"][size]), 6) for _, r in rooms})
    if len(values) < 2 or len(values) > STRETCH_MAX_COORDS:
        return None, 0.0
    index = {v: k for k, v in enumerate(values)}
    room_lo = min(values)
    room_hi = max(values)
    total = max(0.0, (env[2 if axis == "x" else 3] - room_hi) + (room_lo - env[0 if axis == "x" else 1])) \
        if env else 0.0
    for step in STRETCH_STEPS:
        fixed, seen = [], set()
        for template, room in rooms:
            a = index[round(float(room["rect"][lo]), 6)]
            b = index[round(float(room["rect"][lo]) + float(room["rect"][size]), 6)]
            key = (template, room["id"])
            if key in rows_by_ref:
                grow = rows_by_ref[key][axis] * step
            elif key in fixed_refs:
                grow = 0.0
            else:
                continue
            if (a, b, round(grow, 6)) not in seen:
                seen.add((a, b, round(grow, 6)))
                fixed.append((a, b, grow))
        shifts = _solve(values, fixed, total)
        if shifts is not None:
            # Grown past the far limit: the whole moves back, never past the near one (total).
            end = values[-1] + shifts[-1]
            limit = env[2 if axis == "x" else 3] if env else values[-1]
            offset = min(0.0, max(limit, values[-1]) - end)
            return _mapping(values, shifts, offset), step
    return None, 0.0


def enlarge(model, requirements, brief="", grow=True):
    """A copy of ``model`` grown to the room sizes the owner stated, where they
    fit: (model, rows, notes). ``rows`` are his stated room-size rows (the
    version's, or for a design imported before they were kept, read from its
    brief), each still short carrying the size it now has as «مقاس مقترح»
    (``proposed``) for his approval.

    Each stated room grows to its stated size (clear unless he said centreline);
    rooms with no stated size may grow but never shrink; stairs, lifts and every
    room already at its size keep their size; the building stays inside its plot
    rules (or the plot less its setbacks, else its own outline). An axis that
    cannot take the full growth takes 3/4, 1/2 or 1/4 of it, else none.
    ``grow=False``: nothing moves, every size not kept is proposed as built."""
    import acs_brief_check as BC
    out = copy.deepcopy(model)
    rows = [{k: v for k, v in r.items() if k not in ("proposed", "proposed_reason", "proposed_also")}
            for r in size_rows(requirements, brief)]
    growth, fixed_refs = {}, set()
    for row, rooms in size_targets(out, rows):
        basis = row.get("basis") if row.get("basis") in BASES else CLEAR
        for template, room in rooms:
            have = BC._size(room, out, basis)
            if BC.keeps(have, row):
                fixed_refs.add((template, room["id"]))
                continue
            a, b = row["sides"]
            want = (a, b) if abs(a - have[0]) + abs(b - have[1]) <= abs(a - have[1]) + abs(b - have[0]) + 1e-9 else (b, a)
            growth[(template, room["id"])] = {"x": max(0.0, want[0] - have[0]), "z": max(0.0, want[1] - have[1])}
    for template, level in _templates(out):
        for room in out["floors"][template].get("rooms") or []:
            if isinstance(room, dict) and (core_room(room) or room.get("core_id")):
                fixed_refs.add((template, room.get("id")))
    env = _envelope(out)
    notes, maps = [], {}
    for axis in ("x", "z"):
        wanted = any(g[axis] > 1e-6 for g in growth.values())
        f, step = _axis_plan(out, growth, axis, env, fixed_refs) if grow and wanted else (None, 0.0)
        maps[axis] = f
        word = "العروض" if axis == "x" else "الأعماق"
        if f is None and wanted:
            notes.append("لم يتسع المبنى داخل حدوده المسموحة لزيادة %s المطلوبة، فبقيت كما هي واقترحناها لاعتمادك." % word)
        elif f is not None and step < 1.0:
            notes.append("اتسع المبنى لـ%d٪ فقط من الزيادة المطلوبة في %s؛ الباقي مقاس مقترح لاعتمادك."
                         % (round(step * 100), word))
    if maps["x"] or maps["z"]:
        cut = _apply(out, maps["x"] or (lambda v: v), maps["z"] or (lambda v: v))
        if cut:
            notes.append("قصّر حدّ الأرض ما حول المبنى بعد تكبيره: %s؛ راجعها." % "، ".join("«%s»" % n for n in cut[:8]))
        notes.append("كبرت الغرف ذات المقاسات المطلوبة إلى مقاسها الصافي بين أوجه الجدران حيث اتسع المبنى، "
                     "وتحركت الغرف الأخرى معها دون أن تصغر.")
    for row, rooms in size_targets(out, rows):
        basis = row.get("basis") if row.get("basis") in BASES else CLEAR
        if rooms and all(BC.keeps(BC._size(r, out, basis), row) for _, r in rooms):
            continue
        have, also = built_size(out, row, rooms), []
        if have is None:        # its rooms differ (the flats of a floor): every size they have
            several = built_sizes(out, row, rooms)
            if several:
                have, also = several[0], several[1:]
        if have is not None:
            row["proposed"] = have
            if also:
                row["proposed_also"] = also
            row["proposed_reason"] = "لا يتسع المبنى داخل حدوده المسموحة لأكثر من ذلك دون تصغير غرف أخرى"
    return out, rows, notes


def _apply(model, fx, fz):
    """Every room, opening and site item moved by the coordinate maps; the names
    of the site items the plot edge cut shorter."""
    cut = []
    for template, floor in (model.get("floors") or {}).items():
        for room in floor.get("rooms") or []:
            if not isinstance(room, dict) or not isinstance(room.get("rect"), list):
                continue
            x, z, w, d = (float(v) for v in room["rect"])
            nx0, nx1, nz0, nz1 = fx(x), fx(x + w), fz(z), fz(z + d)
            for key in ("doors", "windows", "docks"):
                for item in room.get(key) or []:
                    if not isinstance(item, dict) or not _num(item.get("offset")):
                        continue
                    if item.get("edge") in ("N", "S"):
                        item["offset"] = round(fx(x + item["offset"]) - nx0, 4)
                    elif item.get("edge") in ("E", "W"):
                        item["offset"] = round(fz(z + item["offset"]) - nz0, 4)
            room["rect"] = [round(nx0, 4), round(nz0, 4), round(nx1 - nx0, 4), round(nz1 - nz0, 4)]
    site = model.get("site") if isinstance(model.get("site"), dict) else None
    if site is None or not (_num(site.get("w")) and _num(site.get("d"))):
        return cut
    # A site item stays where it is unless the grown ground floor now covers it;
    # then it moves with the building, cut at the plot edge.
    ground = next((t for t, lv in _templates(model) if lv.get("index") == 0 and lv.get("kind") != "roof"), None)
    built = [r["rect"] for r in (model["floors"].get(ground) or {}).get("rooms") or []
             if isinstance(r, dict) and isinstance(r.get("rect"), list)] if ground else []

    def covered(rect):
        return any(min(rect[0] + rect[2], b[0] + b[2]) - max(rect[0], b[0]) > 0.01 and
                   min(rect[1] + rect[3], b[1] + b[3]) - max(rect[1], b[1]) > 0.01 for b in built)
    for key in ("features", "garden", "paths"):
        for item in site.get(key) or []:
            rect = item.get("rect") if isinstance(item, dict) else None
            if not (isinstance(rect, list) and len(rect) == 4 and all(_num(v) for v in rect)) or not covered(rect):
                continue
            x0 = min(max(fx(rect[0]), 0.0), site["w"])
            x1 = min(max(fx(rect[0] + rect[2]), 0.0), site["w"])
            z0 = min(max(fz(rect[1]), 0.0), site["d"])
            z1 = min(max(fz(rect[1] + rect[3]), 0.0), site["d"])
            if x1 - x0 > 0.05 and z1 - z0 > 0.05:
                moved = [round(x0, 4), round(z0, 4), round(x1 - x0, 4), round(z1 - z0, 4)]
                if moved[2] < rect[2] - 0.01 or moved[3] < rect[3] - 0.01:
                    cut.append(str(item.get("name") or item.get("id") or key)[:40])
                item["rect"] = moved
    return cut
