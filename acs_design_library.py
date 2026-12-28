# -*- coding: utf-8 -*-
"""Reference designs ACS learns from (owner 2026-12-10, option «أ»).

The library holds two kinds of reference, both in ``public.acs_design_references``
(supabase/migrations/20261211120000_acs_design_references.sql):

* ``example``: ACS's own ready examples (``public.acs_ready_examples``), written by the
  owner with SQL that ``tools/seed_design_references.py`` prints;
* ``member``: a version a member approved and agreed, by ticking a box, to share. The
  database copies it from the member's own approved version (``acs_design_reference_share``)
  and keeps only the geometry and the room programme: no project name, brief, notes,
  place, file names or account.

``sanitize`` is the reference copy that SQL function makes, written again in Python: the
Postgres test proves the two give the same document for the same plan. Every row read
back is sanitized again, and offered only when it passes the same checks as any plan
(``acs_validate`` and the plan review); a row that fails is skipped.

Retrieval is plain arithmetic over stored numbers (``nearest``): no embeddings, no paid
call. Generation reads the library only while ``ACS_DESIGN_REFERENCES`` is "1"; at "0"
(the default) nothing is read and every prompt is byte for byte what it was.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from decimal import ROUND_HALF_UP, Decimal

from acs_core_align import STOREY_SUFFIX

# Room names are not kept: each room is named by its role, in ACS's own Arabic words. The
# migration holds the same map.
from acs_site_features import street_sides
from acs_storey_names import ROLE_LABELS, UNNAMED

SWITCH = "ACS_DESIGN_REFERENCES"
TABLE = "/rest/v1/acs_design_references"
RPC = "/rest/v1/rpc/"
SHARE_RPC = "acs_design_reference_share"
WITHDRAW_RPC = "acs_design_reference_withdraw"
STATUS_RPC = "acs_design_reference_status"
COUNTS_RPC = "acs_design_reference_counts"

SIDES = ("N", "E", "S", "W")
SLUG = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
TOKEN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,23}$")
LIMIT = 10000             # |number| kept in a reference, metres
MAX_INDEX = 200           # storeys
WALL_WORDS = ("all", "full", "none", "line", "low", "rail", "partial")
CONTACT_TOL = Decimal("0.05")     # acs_validate.GEOM_TOL
SHARED_EDGE = Decimal("0.6")      # acs_validate.SHARED_EDGE_MIN

# Words a plan's own type may carry for a programme of acs_programs.json.
TYPE_ALIASES = {"house": "villa", "home": "villa", "flat": "apartment", "flats": "apartment",
                "apartments": "apartment", "villas": "villa", "warehouses": "warehouse"}


def enabled() -> bool:
    """True only when the switch is exactly "1" (render.yaml declares "0")."""
    return os.environ.get(SWITCH, "0").strip() == "1"


# ── numbers ─────────────────────────────────────────────────────────────────
def _num(v):
    """A finite JSON number within LIMIT, else None. A boolean is not a number."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v if abs(v) <= LIMIT else None


def _pos(v):
    v = _num(v)
    return v if v is not None and v > 0 else None


def _dec(v) -> Decimal:
    """The decimal a JSON number writes (Postgres numeric reads the same digits)."""
    return Decimal(repr(v)) if isinstance(v, float) else Decimal(v)


def _round1(v: Decimal):
    q = v.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return int(q) if q == q.to_integral_value() else float(q)


def _ascii_lower(text: str) -> str:
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in text)


def _key(room_id: str) -> str:
    """One key for a room drawn on several storeys (acs_core_align, ASCII only)."""
    low = re.sub(r"[^a-z0-9_]", "_", _ascii_lower(room_id))
    for suffix in STOREY_SUFFIX:
        if low.endswith(suffix):
            return low[:-len(suffix)]
    return low


# ── programme of a plan ─────────────────────────────────────────────────────
def _programs():
    import acs_programs
    return {pid: p["categories"] if isinstance(p.get("categories"), str) and SLUG.fullmatch(p["categories"]) else "other"
            for pid, p in acs_programs.PROGRAMS.items()}


def classify(meta) -> tuple[str, str | None]:
    """(building type, typology) of a plan from its meta: the typology is a programme id
    of acs_programs.json, the building type its category (residential, industrial...)."""
    programs = _programs()
    words = []
    if isinstance(meta, dict):
        for field in ("typology", "type"):
            value = meta.get(field)
            if isinstance(value, str):
                words += [w for w in re.split(r"[^a-z]+", _ascii_lower(value)) if w]
        if not any(isinstance(meta.get(f), str) for f in ("typology", "type")):
            return programs["residential"], "residential"   # acs_validate.building_type's default
    else:
        return programs["residential"], "residential"
    found = []
    for word in words:
        pid = TYPE_ALIASES.get(word, word)
        if pid not in programs and pid.endswith("s") and pid[:-1] in programs:
            pid = pid[:-1]
        if pid in programs:
            found.append(pid)
    specific = [p for p in found if p != "residential"]
    if specific:
        return programs[specific[0]], specific[0]
    if found:
        return programs["residential"], "residential"
    return "other", None


# ── the sanitized copy ──────────────────────────────────────────────────────
def _rect(v):
    if not isinstance(v, list) or len(v) != 4:
        return None
    nums = [_num(x) for x in v]
    if any(x is None for x in nums) or nums[2] <= 0 or nums[3] <= 0:
        return None
    return nums


def _valid_room(r) -> bool:
    return (isinstance(r, dict) and isinstance(r.get("id"), str) and 0 < len(r["id"]) <= 160
            and _rect(r.get("rect")) is not None)


def _rooms_of(floors, template):
    floor = floors.get(template) if isinstance(template, str) else None
    rooms = floor.get("rooms") if isinstance(floor, dict) else None
    return [r for r in rooms if _valid_room(r)] if isinstance(rooms, list) else []


def _size(x, a, b):
    v = _pos(x.get(a))
    return v if v is not None else _pos(x.get(b))


def _openings(items, prefix, counter, kind):
    out = []
    for x in items if isinstance(items, list) else []:
        if not isinstance(x, dict):
            continue
        if kind == "dock":
            if _num(x.get("x")) is None or _num(x.get("z")) is None or _pos(x.get("width")) is None:
                continue
            counter[prefix] += 1
            o = {"id": prefix + str(counter[prefix]), "x": x["x"], "z": x["z"], "width": x["width"]}
            if x.get("edge") in SIDES:
                o["edge"] = x["edge"]
            count = _num(x.get("count"))
            if count is not None and count == int(count) and 1 <= count <= 100:
                o["count"] = int(count)
            out.append(o)
            continue
        width, height = _size(x, "width", "w"), _size(x, "height", "h")
        if x.get("edge") not in SIDES or _num(x.get("offset")) is None or width is None or height is None:
            continue
        counter[prefix] += 1
        o = {"id": prefix + str(counter[prefix]), "edge": x["edge"], "offset": x["offset"],
             "width": width, "height": height}
        if kind == "door":
            for field in ("kind", "material"):
                if isinstance(x.get(field), str) and TOKEN.fullmatch(x[field]):
                    o[field] = x[field]
            for field in ("main", "entrance"):
                if isinstance(x.get(field), bool):
                    o[field] = x[field]
        else:
            sill = _num(x.get("sill"))
            if sill is not None and sill >= 0:
                o["sill"] = sill
        out.append(o)
    return out


STAIR_SIZES = ("risers", "riser_m", "tread_m", "tread", "flight_w", "flight_width_m", "flight_width",
               "landing_m", "mid_landing_m")
STAIR_INDEXES = ("target_level_index", "source_level_index")
STAIR_SIDES = ("first_flight", "start", "floor_landing_end")
RUN = re.compile(r"^[NESW]-[NESW]$")


def _stair(spec):
    """The stair a stair room states (acs_plan_drafting._room_stair reads it): its sizes,
    the storeys it joins and the sides it starts from. Nothing else."""
    if not isinstance(spec, dict):
        return {}
    out = {}
    for field in STAIR_SIZES:
        if _pos(spec.get(field)) is not None:
            out[field] = spec[field]
    for field in STAIR_INDEXES:
        v = _num(spec.get(field))
        if v is not None and v == int(v) and 0 <= v <= MAX_INDEX:
            out[field] = int(v)
    for field in STAIR_SIDES:
        if spec.get(field) in SIDES:
            out[field] = spec[field]
    if isinstance(spec.get("type"), str) and TOKEN.fullmatch(spec["type"]):
        out["type"] = spec["type"]
    if isinstance(spec.get("run"), str) and RUN.fullmatch(spec["run"]):
        out["run"] = spec["run"]
    if spec.get("to") == "roof":
        out["to"] = "roof"
    if isinstance(spec.get("reaches_roof"), bool):
        out["reaches_roof"] = spec["reaches_roof"]
    return out


def _contact(a, b) -> bool:
    """Two rects share a wall at least SHARED_EDGE long (acs_validate._shared_edge)."""
    ax, az, aw, ad = (_dec(v) for v in a)
    bx, bz, bw, bd = (_dec(v) for v in b)
    if abs(ax + aw - bx) <= CONTACT_TOL or abs(bx + bw - ax) <= CONTACT_TOL:
        return min(az + ad, bz + bd) - max(az, bz) >= SHARED_EDGE
    if abs(az + ad - bz) <= CONTACT_TOL or abs(bz + bd - az) <= CONTACT_TOL:
        return min(ax + aw, bx + bw) - max(ax, bx) >= SHARED_EDGE
    return False


def sanitize(model):
    """The reference record of a plan, or None when it holds no usable plan.

    Kept: the plot's width and depth and street sides, the storey heights, each storey's
    rooms by role (renamed by role, numbered afresh), their rects, walls, doors, windows
    and loading doors. Everything else is dropped: names, the brief, notes, place,
    north, setbacks, site features, points and every free text."""
    if not isinstance(model, dict):
        return None
    site = model.get("site")
    if not isinstance(site, dict):
        return None
    w, d = _pos(site.get("w")), _pos(site.get("d"))
    floors, levels = model.get("floors"), model.get("levels")
    if w is None or d is None or not isinstance(floors, dict) or not isinstance(levels, list):
        return None
    building_type, typology = classify(model.get("meta"))

    candidates = []
    for pos, lv in enumerate(levels):
        if not isinstance(lv, dict):
            continue
        index = _num(lv.get("index"))
        if index is None or index != int(index) or not 0 <= index <= MAX_INDEX:
            continue
        if not _rooms_of(floors, lv.get("template")):
            continue
        candidates.append((int(index), pos, lv))
    candidates.sort(key=lambda c: (c[0], c[1]))
    kept, seen = [], set()
    for index, _, lv in candidates:
        if index not in seen:
            seen.add(index)
            kept.append((index, lv))
    if not kept or all(lv.get("kind") == "roof" for _, lv in kept):
        return None

    names = {}
    for _, lv in kept:
        names.setdefault(lv["template"], "t" + str(len(names) + 1))

    ids, units, cores, counter = {}, {}, {}, {"n": 0, "d": 0, "w": 0, "k": 0}
    out_floors = {}
    for original, name in names.items():
        rooms, used = [], set()
        for r in _rooms_of(floors, original):
            role = r.get("role") if isinstance(r.get("role"), str) and SLUG.fullmatch(r["role"]) else "room"
            key = _key(r["id"])
            if key not in ids:
                counter["n"] += 1
                ids[key] = role + "_" + str(counter["n"])
            rid = ids[key]
            if rid in used:
                counter["n"] += 1
                rid = role + "_" + str(counter["n"])
            used.add(rid)
            room = {"id": rid, "role": role, "name": ROLE_LABELS.get(role, UNNAMED), "rect": _rect(r["rect"])}
            if isinstance(r.get("unit_id"), str) and r["unit_id"]:
                room["unit_id"] = units.setdefault(r["unit_id"], "u" + str(len(units) + 1))
            if isinstance(r.get("core_id"), str) and r["core_id"]:
                room["core_id"] = cores.setdefault(r["core_id"], "c" + str(len(cores) + 1))
            walls = r.get("walls")
            if isinstance(walls, str) and walls in WALL_WORDS:
                room["walls"] = walls
            elif isinstance(walls, list):
                room["walls"] = [e for i, e in enumerate(walls) if e in SIDES and e not in walls[:i]]
            wall_h = _pos(r.get("wall_h"))
            if wall_h is not None and wall_h <= 100:
                room["wall_h"] = wall_h
            room["doors"] = _openings(r.get("doors"), "d", counter, "door")
            room["windows"] = _openings(r.get("windows"), "w", counter, "window")
            docks = _openings(r.get("docks"), "k", counter, "dock")
            if docks:
                room["docks"] = docks
            stair = _stair(r.get("stair"))
            if stair:
                room["stair"] = stair
            rooms.append(room)
        out_floors[name] = {"rooms": rooms}

    out_levels = []
    for index, lv in kept:
        level = {"id": "L" + str(index), "index": index, "template": names[lv["template"]]}
        if lv.get("kind") == "roof":
            level["kind"] = "roof"
        if _num(lv.get("elevation")) is not None:
            level["elevation"] = lv["elevation"]
        out_levels.append(level)

    meta = {"type": typology or building_type}
    raw_meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    units_n = _num(raw_meta.get("units"))
    if units_n is not None and units_n == int(units_n) and 1 <= units_n <= 1000:
        meta["units"] = int(units_n)
    streets = street_sides(site)
    out = {"meta": meta, "site": {"w": w, "d": d, "streets": streets}}
    for field, top in (("floor_height", 20), ("wall_h", 100), ("wall_t", 2)):
        v = _pos(model.get(field))
        if v is not None and v <= top:
            out[field] = v
    out["levels"] = out_levels
    out["floors"] = out_floors

    # The numbers retrieval compares (nearest) and the summary a prompt quotes.
    storeys = [lv for lv in out_levels if lv.get("kind") != "roof"]
    program, area, pairs = {}, Decimal(0), set()
    for lv in storeys:
        for room in out_floors[lv["template"]]["rooms"]:
            program[room["role"]] = program.get(room["role"], 0) + 1
            area += _dec(room["rect"][2]) * _dec(room["rect"][3])
    for name in sorted({lv["template"] for lv in storeys}, key=lambda t: int(t[1:])):
        rooms = out_floors[name]["rooms"]
        for i, a in enumerate(rooms):
            for b in rooms[i + 1:]:
                if _contact(a["rect"], b["rect"]):
                    pairs.add(tuple(sorted((a["role"], b["role"]))))
    return {"building_type": building_type, "typology": typology, "levels_count": len(storeys),
            "plot_w": w, "plot_d": d, "gross_area": _round1(area),
            "entrance_side": _entrance(out_floors[storeys[0]["template"]]["rooms"]),
            "program": program, "adjacency": [list(p) for p in sorted(pairs)], "model": out}


def _entrance(rooms):
    """The side the ground storey's entrance door faces (the plan's top is north): a door
    marked main, else an outside door of the entrance, else of the lobby. None if none."""
    x0 = min(_dec(r["rect"][0]) for r in rooms)
    z0 = min(_dec(r["rect"][1]) for r in rooms)
    x1 = max(_dec(r["rect"][0]) + _dec(r["rect"][2]) for r in rooms)
    z1 = max(_dec(r["rect"][1]) + _dec(r["rect"][3]) for r in rooms)

    def outside(r, edge):
        x, z, w, d = (_dec(v) for v in r["rect"])
        return abs({"N": z - z0, "S": z + d - z1, "W": x - x0, "E": x + w - x1}[edge]) <= CONTACT_TOL

    for r in rooms:
        for door in r["doors"]:
            if door.get("main") is True or door.get("entrance") is True:
                return door["edge"]
    for role in ("entrance", "lobby"):
        for r in rooms:
            if r["role"] == role:
                for door in r["doors"]:
                    if outside(r, door["edge"]):
                        return door["edge"]
    return None


# ── the checks a reference passes before it is offered ─────────────────────
NEUTRAL_BRIEF = {"villa": "فيلا", "apartment": "عمارة سكنية", "warehouse": "مستودع"}
_CHECKED: dict[str, bool] = {}


def passes_checks(model) -> bool:
    """The same checks as any plan: acs_validate finds nothing and the plan review lets
    it be approved. The review needs a confirmed programme, so the reference's own plot
    width stands in for it; the brief is a neutral word for its type."""
    try:
        digest = hashlib.sha256(json.dumps(model, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    except (TypeError, ValueError):
        return False
    if digest in _CHECKED:
        return _CHECKED[digest]
    ok = False
    try:
        import acs_validate as V
        from acs_plan_bridge import existing_geometry_verifier
        from acs_plan_review import PlanWorkspace
        issues, _ = V.validate_building(json.loads(json.dumps(model)))
        if not issues:
            typ = (model.get("meta") or {}).get("type")
            brief = NEUTRAL_BRIEF.get(typ, "مبنى")
            row = {"id": "reference_site_width", "metric": "site_width_m", "source": "inferred",
                   "confirmed": True, "expected": model["site"]["w"]}
            ws = PlanWorkspace(existing_geometry_verifier)
            rev = ws.propose(json.loads(json.dumps(model)), brief=brief, requirements=[row],
                             expected_head=None, note="فحص مرجع")
            # Nothing at all wrong with it: a difference its reader would be asked about is no reference.
            report = ws.review(rev.id)
            ok = report.get("can_approve") is True and not report.get("issues")
    except Exception:
        ok = False
    if len(_CHECKED) > 512:
        _CHECKED.clear()
    _CHECKED[digest] = ok
    return ok


# ── what a request asks for ─────────────────────────────────────────────────
def _family_of(role):
    from acs_brief_check import FAMILIES
    for family, (roles, _, _) in FAMILIES.items():
        if role in roles:
            return family
    return None


def program_of(brief, requirements=None) -> dict:
    """What the request states, read without any provider: its programme (acs_programs),
    and from its confirmed rows (or the brief's own words) the storeys, plot, area,
    rooms by family and entrance side. Unstated values stay None."""
    import acs_programs
    text = brief if isinstance(brief, str) else ""
    typology = acs_programs.detect_type(text)
    programs = _programs()
    want = {"building_type": programs.get(typology, "other"), "typology": typology, "levels": None,
            "plot_w": None, "plot_d": None, "area": None, "entrance_side": None, "families": {}}
    rows = [r for r in requirements if isinstance(r, dict) and r.get("confirmed") is True] \
        if isinstance(requirements, list) else []
    try:
        from acs_brief_check import extract
        rows = rows + [r for r in extract(text) if isinstance(r, dict)]
    except Exception:
        pass
    for r in rows:
        metric, value = r.get("metric"), r.get("expected")
        if metric == "level_count" and _pos(value) and want["levels"] is None:
            want["levels"] = int(value)
        elif metric == "site_width_m" and _pos(value) and want["plot_w"] is None:
            want["plot_w"] = float(value)
        elif metric == "site_depth_m" and _pos(value) and want["plot_d"] is None:
            want["plot_d"] = float(value)
        elif metric == "stated_plot_m" and isinstance(r.get("sides"), list) and len(r["sides"]) == 2 \
                and all(_pos(s) for s in r["sides"]) and want["plot_w"] is None:
            want["plot_w"], want["plot_d"] = float(r["sides"][0]), float(r["sides"][1])
        elif metric == "building_target_area_m2" and _pos(value) and want["area"] is None:
            want["area"] = float(value)
        elif metric == "stated_entrance_side" and value in SIDES and r.get("role") in (None, "main") \
                and want["entrance_side"] is None:
            want["entrance_side"] = value
        elif metric in ("room_count", "stated_room_count") and _pos(value):
            family = r.get("family") or _family_of(r.get("role"))
            if family and family not in want["families"]:
                want["families"][family] = int(value)
    return want


def _families(program):
    out = {}
    for role, n in (program or {}).items():
        family = _family_of(role)
        if family:
            out[family] = out.get(family, 0) + int(n)
    return out


def score(ref, want) -> float:
    """How far a reference is from the request: plain numbers, lower is nearer."""
    s = 0.0
    if want.get("typology") and ref.get("typology") and ref["typology"] != want["typology"]:
        s += 2.0
    if want.get("levels") and ref.get("levels_count"):
        s += abs(int(ref["levels_count"]) - int(want["levels"]))
    w, d, rw, rd = want.get("plot_w"), want.get("plot_d"), _pos(ref.get("plot_w")), _pos(ref.get("plot_d"))
    if w and d and rw and rd:
        s += 2.0 * abs(math.log((rw * rd) / (w * d))) + abs(math.log((rw / rd) / (w / d)))
    if want.get("area") and _pos(ref.get("gross_area")):
        s += 2.0 * abs(math.log(ref["gross_area"] / want["area"]))
    have = _families(ref.get("program"))
    for family, n in (want.get("families") or {}).items():
        s += 0.5 * abs(have.get(family, 0) - n)
    if want.get("entrance_side") and ref.get("entrance_side") != want["entrance_side"]:
        s += 1.0
    return round(s, 6)


def nearest(references, want, k):
    """The k references nearest the request, of its building type only. Ties go to
    ACS's own examples, then to the older row: the same rows give the same answer."""
    rows = [r for r in references or [] if isinstance(r, dict)
            and r.get("building_type") == want.get("building_type")]
    rows.sort(key=lambda r: (score(r, want), 0 if r.get("source") == "example" else 1,
                             r.get("id") if isinstance(r.get("id"), int) else 10 ** 12))
    return rows[:max(0, int(k))]


# ── the library in the store (the member's own token; RLS decides) ─────────
SUMMARY = "id,source,building_type,typology,levels_count,plot_w,plot_d,gross_area,entrance_side,program"
TRIED = 32                # the nearest rows checked at most, so a start never waits on the whole library


def may_suggest(command):
    """An example is optional. Other sources and pending decisions must stand alone."""
    if any(command.get(k) for k in ("program", "plot", "doubts", "source_id", "plan_source",
                                     "plan_sources", "resume_job_id", "expected_head", "answers")):
        return False
    import acs_programs
    brief = command.get("brief")
    if not isinstance(brief, str) or not brief.strip():
        return False
    reading = acs_programs.read_type(brief)
    return bool(reading.get("confident") and
                (not command.get("building_type") or command["building_type"] == reading["type"]))


# A narrow allow-list for the *unmeasured remainder*, never a vocabulary required
# of the customer. Custom, mixed, uncertain or contradictory requests still go to
# the same generator, verbatim, without library context.
_FILLER = frozenset("اريد ابغي ابي احتاج صمم لي تصميم علي ارض مساحتها بمساحه متر امتار م من مع و a on with and of plot m".split())
_KIND_WORDS = {"villa": {"فيلا", "فله", "فلا", "villa"},
               "warehouse": {"مستودع", "مخزن", "warehouse"}}
_FORM_FIELDS = {"site_width_m": "plot_w", "site_depth_m": "plot_d", "level_count": "levels_count",
                "building_target_area_m2": "gross_area"}


def _constraints(brief, requirements, want):
    import acs_brief_check as B
    if not may_suggest({"brief": brief}) or want["typology"] not in _KIND_WORDS:
        return None
    # Do not silently strip comparisons, questions or user rejection marks.
    if re.search(r"[^\w\s،,٫.×:]", B.plain(brief)):
        return None
    rows = B.extract(brief)
    if not any(r.get("metric") in {"stated_plot_m", "level_count", "stated_room_count",
                                    "stated_dock_count", "stated_plot_area_m2"} for r in rows):
        return None
    if B.left_unread(brief, rows):
        return None
    tail = list(brief)
    for row in rows:
        span = row["source_span"]
        start, end = span["start"], span["end"]
        if not (0 <= start < end <= len(brief)):
            return None
        tail[start:end] = " " * (end - start)
    words = re.findall(r"\w+", B.plain("".join(tail)).lower())
    if sum(w in {"مجلس", "ومجلس"} for w in words) > 1:
        return None
    extra = set(words) - _FILLER - _KIND_WORDS[want["typology"]]
    if extra - {"مجلس", "ومجلس"}:
        return None
    # Check both sources, even when the form would suppress a conflicting text row.
    form = requirements or []
    if not isinstance(form, list) or any(not isinstance(r, dict) or r.get("confirmed") is not True for r in form):
        return None
    for r in rows + form:
        metric = r.get("metric")
        if metric not in _FORM_FIELDS and metric not in B.METRICS and metric != "room_count":
            return None
        if metric in {"stated_none", "stated_unsupported"}:
            return None
    return rows, form, bool(extra)


def _compatible(record, want, constraints, brief):
    import acs_brief_check as B
    if record["typology"] != want["typology"] or record["building_type"] != want["building_type"]:
        return False
    rows, form, majlis = constraints
    families = _families(record["program"])
    if majlis and not families.get("majlis"):
        return False
    for r in rows + form:
        metric, n = r["metric"], r.get("expected")
        if metric in _FORM_FIELDS:
            if not _pos(n) or record.get(_FORM_FIELDS[metric]) != n:
                return False
        elif metric == "stated_plot_m":
            if r.get("sides") != [record["plot_w"], record["plot_d"]]:
                return False
        elif metric == "stated_plot_area_m2":
            if not _pos(n) or not math.isclose(record["plot_w"] * record["plot_d"], n, rel_tol=0, abs_tol=1e-6):
                return False
        elif metric in {"room_count", "stated_room_count"}:
            family = r.get("family") or _family_of(r.get("role"))
            if not family or not _pos(n) or families.get(family) != n:
                return False
    if any(B.check(record["model"], rows, brief)):
        return False
    stated = [r for r in form if r["metric"] in B.METRICS]
    return not stated or not any(B.check(record["model"], stated, brief, absent=False))


def pick(store, brief, requirements=None, k=1):
    """The k nearest references that pass the checks, each {id, record}. Never raises:
    a library that cannot be read gives no references and generation goes on as before."""
    try:
        want = program_of(brief, requirements)
        constraints = _constraints(brief, requirements, want)
        if constraints is None:
            return []
        bt = want["building_type"]
        if not SLUG.fullmatch(bt or ""):
            return []
        rows = store._request("GET", TABLE + "?select=" + SUMMARY + "&building_type=eq." + bt
                              + "&order=id.asc&limit=500")
        if not isinstance(rows, list):
            return []
        ranked = nearest(rows, want, TRIED)
        out = []
        for start in range(0, len(ranked), 8):
            batch = [r["id"] for r in ranked[start:start + 8] if isinstance(r.get("id"), int)]
            if not batch:
                continue
            full = store._request("GET", TABLE + "?select=id,model&id=in.(" + ",".join(map(str, batch)) + ")")
            models = {r.get("id"): r.get("model") for r in full or [] if isinstance(r, dict)}
            for rid in batch:
                record = sanitize(models.get(rid))
                if record is not None and _compatible(record, want, constraints, brief) and passes_checks(record["model"]):
                    out.append({"id": rid, "record": record})
                    if len(out) >= k:
                        return out
        return out
    except Exception:
        return []


def _level_lines(record, arabic):
    model = record["model"]
    lines = []
    for lv in model["levels"]:
        rooms = model["floors"][lv["template"]]["rooms"]
        head = ("السطح" if arabic else "Roof") if lv.get("kind") == "roof" else \
            (("الدور " + str(lv["index"])) if arabic else ("Storey " + str(lv["index"])))
        parts = []
        for r in rooms[:40]:
            x, z, w, d = r["rect"]
            label = r["name"] if arabic else r["role"]
            parts.append("%s %s×%s @(%s,%s)" % (label, _short(w), _short(d), _short(x), _short(z)))
        lines.append(head + ": " + "؛ ".join(parts) if arabic else head + ": " + "; ".join(parts))
    return lines


def _short(v):
    v = round(float(v), 2)
    return str(int(v)) if v == int(v) else str(v)


SIDE_AR = {"N": "الشمال", "E": "الشرق", "S": "الجنوب", "W": "الغرب"}


def quick_block(reference) -> str:
    """The one reference the quick generator's layout request carries, in Arabic."""
    record = reference["record"]
    head = ("مثال مرجعي من مكتبة ACS للنِّسب والتجاور فقط، لا تنسخه: أرض %s × %s م، %s أدوار"
            % (_short(record["plot_w"]), _short(record["plot_d"]), record["levels_count"]))
    if record.get("entrance_side"):
        head += "، المدخل من " + SIDE_AR[record["entrance_side"]]
    closing = "مقاسات المستخدم وغرفه المذكورة في الطلب هي الحاكمة دائماً على هذا المثال."
    body = "\n".join([head + "."] + _level_lines(record, True))
    return body[:6000 - len(closing) - 1] + "\n" + closing


def designer_block(references) -> str:
    """The references the designer's task carries (its task is written in English)."""
    if not references:
        return ""
    lines = ["Reference designs from the ACS library: examples of proportions and adjacency only. "
             "Do not copy them. The owner's stated sizes and rooms always win over these examples."]
    for n, reference in enumerate(references, 1):
        record = reference["record"]
        head = "Reference %d: %s, plot %s x %s m, %s storeys" % (
            n, record.get("typology") or record["building_type"], _short(record["plot_w"]),
            _short(record["plot_d"]), record["levels_count"])
        if record.get("entrance_side"):
            head += ", entrance on " + record["entrance_side"]
        lines.append(head + ". Rooms as role w×d @(x,z) in metres, plan top is north:")
        lines += ["  " + line for line in _level_lines(record, False)]
    return "\n".join(lines)[:9000]


# ── consent: share, withdraw and status of one approved version ────────────
def _call(store, name, project_id, revision_id):
    result = store._request("POST", RPC + name, {"p_project": project_id, "p_revision": revision_id})
    if not isinstance(result, dict) or not isinstance(result.get("shared"), bool):
        from acs_plan_review import PlanError
        raise PlanError("STORE_UNAVAILABLE", "تعذّر الوصول إلى مكتبة المراجع.")
    return {"shared": result["shared"]}


def share(store, project_id, revision_id):
    return _call(store, SHARE_RPC, project_id, revision_id)


def withdraw(store, project_id, revision_id):
    return _call(store, WITHDRAW_RPC, project_id, revision_id)


def status(store, project_id, revision_id):
    """{available, owner, shared}: available is False while the library is not installed;
    owner says the project is the caller's own (only its owner may share it)."""
    from acs_plan_review import PlanError
    try:
        result = store._request("POST", RPC + STATUS_RPC, {"p_project": project_id, "p_revision": revision_id})
    except PlanError as exc:
        if exc.code == "REFERENCE_LIBRARY_MISSING":
            return {"available": False, "owner": False, "shared": False}
        raise
    if not isinstance(result, dict) or not isinstance(result.get("shared"), bool):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر الوصول إلى مكتبة المراجع.")
    return {"available": True, "owner": result.get("owner") is True, "shared": result["shared"]}


def counts(store):
    """{example, member}: how many references of each source, for the owner's page.
    None when the library is not installed or the answer is not two counts."""
    try:
        result = store._rpc(COUNTS_RPC, {})
    except Exception:                  # not installed, refused or unreachable: the page says nothing
        return None
    if not isinstance(result, dict):
        return None
    out = {}
    for source in ("example", "member"):
        value = result.get(source)
        if type(value) is not int or value < 0:
            return None
        out[source] = value
    return out
