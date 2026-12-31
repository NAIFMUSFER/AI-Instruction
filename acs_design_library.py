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
call. Quick generation reads the library only while ``ACS_DESIGN_REFERENCES`` is "1"; at "0"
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

# ACS-owned demonstration briefs explicitly set in Riyadh. See
# public/app/ui/brief-review.mjs (briefStarters) and tools/seed_design_references.py.
# The ready warehouse has no stated city. The separate anonymised references
# table does not retain location, so even its enabled switch is not evidence.
_RIYADH_READY = {"villa": ("poolvilla", 25, 30), "apartment": ("apartments", 20, 25)}
_PART_ROLES = {
    "kitchen": r"مطبخا?|مطابخ|kitchens?",
    "majlis": r"مجلسا?|مجالس|majlis",
    "dining": r"(?:غرفه|صاله)\s+(?:ال)?طعام|مقلط|dining\s+room",
    "living": r"صاله(?:\s+(?:عائليه|معيشه))?|living\s+room",
    "bedroom": r"غرفه?\s+(?:ال)?نوم|bedrooms?",
    "bathroom": r"حمامات|حمام|دوره\s+(?:ال)?مياه|bathroom",
    "laundry": r"(?:غرفه\s+)?غسيل|laundry(?:\s+room)?",
    "storage": r"مخزن|غرفه\s+(?:ال)?تخزين|storeroom",
    "office": r"مكتب|office",
}
_PART_WORD = re.compile(r"(?<!\w)[وف]?(?:ب|لل|ل)?(?:ال)?(?:" +
                        "|".join("(?P<%s>%s)" % pair for pair in _PART_ROLES.items()) + r")(?!\w)")
_PART_TOUCH = re.compile(r"(?:بجوار|بجانب|جنب|مجاور(?:ه)?|ملاصق(?:ه)?|يلاصق|تلاصق|next to|adjacent to)")
# In a door relation, «بين» links two rooms. It does not qualify either
# room's clear dimensions as a range. Keep all other uses ambiguous.
_PART_DOOR_BETWEEN = re.compile(r"(?<!\w)[وف]?(?:ال)?باب(?:\s+مباشر)?\s+بين(?=\s+[^\W\d_])")
_PART_VILLA_START = re.compile(
    r"^\s*(?:(?:اريد|ابي|ابغي|احتاج|صمم|تصميم|لي)\s+)*(?:فيلا|فله)\s+سكنيه(?!\w)")
_PART_AMBIGUOUS = re.compile(
    r"[<>≤≥؟?❌]|(?<!\w)و?(?:بدل|بدلا|غير|دون|الا|ليس|ليست|فقط ان|او|اذا|ان امكن|اختياري|"
    r"مستقبلا?|لاحقا?|محوري|محاور|اقل|اكبر|اصغر|اكثر|بين|ممنوع|no|without|not|or|instead)(?!\w)")
_PART_RETRACT = re.compile(
    r"(?<!\w)و?(?:ملغي(?:ه)?|الغ(?:ي|اء)?(?:ها?)?|استغن(?:ي|يت|ينا)?|استغناء|تراجع(?:ت|نا)?|"
    r"احذف|حذف|اشطب|شيل|وهمي(?:ه)?|مجسم|remove|cancel)(?!\w)")
_PART_CONTINUATION = re.compile(
    r"^(?:[وف]?(?:ال)?(?:عرضه?|طوله?|عمقه?|مساح[هت]|مقاس|ابعاد|قياس|حده|حدها)|[<>≤≥؟?❌]|"
    r"\d+(?:[.]\d+)?\s*(?:[x×*]|في|م\b|م²))")
_PART_EDIT = re.compile(
    r"(?<!\w)و?(?:عدل|تعديل|عدلي|غيرلي|استبدل|حدث|نسختي|المخطط السابق|المخطط الحالي|"
    r"مخططي|المشروع الحالي|النسخه السابقه|النسخه الحاليه|edit|modify|revise|replace)(?!\w)")
_PART_FLATS = re.compile(r"(?<!\w)[وف]?[بل]?(?:ال)?(?:شقق|شقتين|شقتان|شقه|apartments?|flats?)(?!\w)")
_PART_INTRO = re.compile(
    r"^(?:(?:اريد|ابي|ابغي|احتاج|صمم|لي|فيلا|فله|عماره|بنايه|مبني|سكنيه?|مع|فيها|وفيها|"
    r"الشقه|الاماميه|الخلفيه|غرفه|a|villa|with|an|apartment|and|the)\s+)*$")


_PART_TAKE_BACK = re.compile(
    r"(?<!\w)[وف]?(?:(?:لا|لم\s+(?:اعد|نعد))\s*(?:اريد|احتاج|نريد|نحتاج)(?:\s+الي)?|"
    r"ما\s*(?:ابي|ابغي|احتاج|نبي|نبغي)|بدون|احذف|شيل|الغ(?:ي)?)"
    r"(?:ه|ها|هم|هما|هن)(?!\w)|^(?:بلاش|استغن(?:ي)?)\s+(?:من|عن)(?:ه|ها|هم|هما|هن)(?!\w)")
_PART_LIMIT = re.compile(
    r"(?<!\w)[وف]?(?:[بل]?(?:ال)?(?:عرض|عمق|طول|مساحه|مساحت|ابعاد|مقاس|قياس|سعه|سعت)(?:ه|ها)?|"
    r"بحد|بشرط|اقصي|ادني|اختياريه?|ان امكن|مستقبلا?|لاحقا?|(?:لا|الا)\s+[يت](?:زيد|قل|تجاوز))(?!\w)")
# These can supply descriptive evidence only. No room size, wall or layout is inferred.
_SITE_LABEL = re.compile(
    r"(?<!\w)[وف]?[بل]?(?:ال)?(?:(?P<yard>حوش|فناء خارجي)|(?P<roof>سطح)|"
    r"(?P<ground_floor>(?:دور|طابق) (?:ال)?ارضي)|(?P<first_floor>(?:دور|طابق) (?:ال)?اول)|"
    r"(?P<second_floor>(?:دور|طابق) (?:ال)?ثاني))(?!\w)")


_PART_SCOPED = re.compile(
    r"(?<!\w)(?:ال)?(?:شقه|وحده)\s+(?:ال)?(?:اماميه|خلفيه|شرقيه|غربيه|اولي|ثانيه|ثالثه|رقم|\d+)(?!\w)")
_PART_LIST = re.compile(
    r"^(?:(?:اريد|ابي|ابغي|احتاج|صمم|لي)\s+)*(?:فيلا|فله|عماره(?: سكنيه)?|مبني سكني)"
    r"\s+(?:في\s+|ب)\w+(?:\s+\w+){0,2}$")


def _listed_roles(clause, names):
    """A bare item in a longer list establishes only a label, never a size or location."""
    if (not names or _PART_SCOPED.search(clause) or re.search(
            r"\d|(?<!\w)(?:صفر|احتمال|محتمل|مثال|نموذج|صوره|صور|فكره|خيار|ربما)(?!\w)", clause)):
        return set()
    result = set()
    for name in names:
        left = clause[:name.start()]
        right = clause[name.end():].strip()
        if right and not re.match(r"^(?:و|مع\s|and\s)", right):
            continue
        if (name.group().startswith("و") or _PART_INTRO.fullmatch(left)
                or _PART_LIST.fullmatch(left.strip()) and _comparison_scope(left, ())):
            result.add(name.lastgroup)
    return result


def _parts_requested(brief, form, rows, *, labels=None):
    """Only explicit facts reach the retrieval stage. Unread words go to the designer unchanged."""
    import acs_brief_check as B
    excluded, plain_roles, sized, links = set(), set(), {}, []
    negative = re.compile(r"(?<!\w)(?:" + B.NEGATION + "|" + B.NOT_NEEDED + r")(?!\w)")
    not_needed = re.compile(r"^(?:" + B.NOT_NEEDED + r")(?!\w)")
    previous = set()
    for clause in re.split(r"[،,؛;\n!]|\.(?!\d)", B.plain(brief).lower()):
        clause = clause.strip(" :ـ-")
        has_door = _PART_DOOR_BETWEEN.search(clause)
        if has_door:
            clause = _PART_DOOR_BETWEEN.sub(lambda m: m.group().removesuffix("بين"), clause)
        if _PART_TAKE_BACK.search(clause) or not_needed.search(clause):
            excluded.update(previous)
        names = list(_PART_WORD.finditer(clause))
        site = list(_SITE_LABEL.finditer(clause)) if labels is not None else []
        if site and not names:
            previous = {m.lastgroup for m in site}
            if negative.search(clause) or _PART_RETRACT.search(clause) or _PART_AMBIGUOUS.search(clause):
                excluded.update(previous)
            elif len(site) == 1 and _PART_INTRO.fullmatch(clause[:site[0].start()]) and site[0].end() == len(clause):
                labels.update(previous)
            continue
        if not names:
            # A detached qualification such as «مطبخ، عرضه لا يزيد على ٣ م»
            # still governs the preceding room. A bare optional size cannot win.
            # «إذا سمحت المساحة» at the end of an unrelated item is not
            # an area constraint on the room in the previous bullet.
            limits = re.sub(r"اذا\s+سمحت\s+المساحه$", "", clause) if clause.startswith(("* ", "• ")) else clause
            if _PART_CONTINUATION.match(clause) or _PART_RETRACT.search(clause) or _PART_LIMIT.search(limits):
                # A comma may also split an exact, already measured request
                # («مطبخ، بمقاس ٤×٤»). Require the same two explicit numbers.
                confirmed = set()
                if clause.startswith("بمقاس") and not negative.search(clause) and not _PART_AMBIGUOUS.search(clause):
                    sides = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", clause)]
                    confirmed = {r.get("family") for r in rows if r.get("metric") == "stated_room_size_m"
                                 and r.get("sides") == sides and "بمقاس" in B.plain(r.get("evidence", ""))}
                excluded.update(previous - confirmed)
            if clause:
                previous = set()
            continue
        roles = previous = {m.lastgroup for m in names}
        if (_PART_RETRACT.search(clause) or re.search(r"\d\s*(?:م(?:تر)?\s*)?الي\s*\d", clause)
                or re.search(r"(?<!\w)(?:او|or)(?!\w)", clause)):
            excluded.update(roles)
            continue
        if negative.search(clause) or _PART_AMBIGUOUS.search(clause):
            reader = B._Reader(clause)
            for name in names:
                if (reader.negated(name.start(), name.end()) or (len(roles) == 1 and negative.search(clause[:name.start()]))
                        or re.search(r"[<>≤≥؟?❌]|\d", clause)
                        or _PART_AMBIGUOUS.search(clause[:name.start()])):
                    excluded.add(name.lastgroup)
            continue
        if _PART_SCOPED.search(clause):
            excluded.update(roles)
            continue
        if has_door:
            # Let the measured-size pass consider explicitly sized rooms.
            # A link alone cannot introduce an optional room or label.
            continue
        if labels is not None:
            labels.update(_listed_roles(clause, names))
        if (labels is not None and len(names) == 1 and _PART_INTRO.fullmatch(clause[:names[0].start()])
                and re.fullmatch(r"(?:كبير|واسع|مستقل|مفتوح|مغلق|داخلي|عائلي|صغير)ه?", clause[names[0].end():].strip())):
            labels.update(roles)
        # Only a bare request or a conjunction of simple room names can
        # invite optional dimensions. Do not infer them from a description.
        if (_PART_INTRO.fullmatch(clause[:names[0].start()]) and names[-1].end() == len(clause)
                and all((clause[a.end():b.start()].strip() in ("مع", "and") or
                         not clause[a.end():b.start()].strip() and b.group().startswith("و"))
                        for a, b in zip(names, names[1:]))):
            plain_roles.update(roles)
        if len(names) == 2:
            a, b = names
            if (a.lastgroup != b.lastgroup and _PART_TOUCH.fullmatch(clause[a.end():b.start()].strip())
                    and not clause[b.end():].strip() and _PART_INTRO.fullmatch(clause[:a.start()])):
                links.append((a.lastgroup, b.lastgroup))
    for r in rows + form:
        metric = r.get("metric")
        role = r.get("family") or r.get("key") or r.get("role")
        if role not in _PART_ROLES:
            continue
        if metric in ("stated_space_absent", "stated_none", "stated_room_area_m2") or r.get("confirmed") is False:
            excluded.add(role)
        if metric != "stated_room_size_m":
            continue
        sides = r.get("sides")
        if (not isinstance(sides, list) or len(sides) != 2 or not all(_pos(v) for v in sides)
                or r.get("basis", "clear") != "clear" or r.get("level") is not None
                or r.get("unit_id") is not None):
            excluded.add(role)
            continue
        if r.get("title"):
            word = re.sub(r"\s+(?:ال)?تقريبيه?$", "", B.plain(r["title"]).strip().lower())
            if role == "majlis" and re.fullmatch(r"(?:ال)?مجلس\s+(?:ال)?(?:ضيوف|رجال|نساء)", word):
                word = "مجلس"
            title = _PART_WORD.fullmatch(word)
            if not title or title.lastgroup != role:
                excluded.add(role)
                continue
        if role in sized and sized[role] != sides:
            excluded.add(role)
        sized[role] = sides
    links = [(a, b) for a, b in links if not {a, b} & excluded]
    candidates = (plain_roles | set(sized)) - excluded
    if labels is not None:
        labels.update(candidates)
        labels.update(name for link in links for name in link)
        labels.difference_update(excluded)
    return candidates, sized, links


def _parts_share_wall(a, b):
    """Positive common wall span, in this very unit and level. A door is not inferred."""
    if a.get("unit_id") != b.get("unit_id"):
        return False
    x, z, w, d = a["rect"]
    u, v, p, q = b["rect"]
    axes = ((x + w - u, "E", "W"), (u + p - x, "W", "E"),
            (z + d - v, "S", "N"), (v + q - z, "N", "S"))

    def has_wall(room, side):
        walls = room.get("walls", "all")
        return walls in ("all", "full") or isinstance(walls, list) and side in walls

    return _contact(a["rect"], b["rect"]) and any(
        abs(gap) < 1e-6 and has_wall(a, s) and has_wall(b, t) for gap, s, t in axes)


def _ready_parts(store, kind, roles, sized, pairs):
    import acs_brief_check as B
    import acs_ready_examples as READY
    eid, w, d = _RIYADH_READY[kind]
    result = store._request("GET", READY.TABLE + "?select=id,model&id=eq." + eid + "&limit=1")
    if not isinstance(result, list) or len(result) != 1 or result[0].get("id") != eid:
        return []
    model = result[0]["model"]
    if (not isinstance(model.get("meta"), dict) or not model["meta"].get("type")
            or classify(model["meta"])[1] not in (kind, "residential")
            or [_pos(model["site"][k]) for k in ("w", "d")] != [w, d]
            or not 0 < (_pos(model.get("wall_t")) or 0) < 1):
        return []
    allowed = roles | {name for pair in pairs for name in pair}
    parts, seen, templates = [], set(), set()
    for level in model["levels"][:MAX_INDEX]:
        template = level["template"]
        if template in templates or level.get("kind") == "roof":
            continue
        templates.add(template)
        matches = {}
        for room in _rooms_of(model["floors"], template)[:256]:
            role = room.get("role")
            if role not in allowed or room.get("walls") in ("none", []) or room.get("shape") or room.get("bays"):
                continue
            x, y, rw, rd = room["rect"]
            if min(x, y) < 0 or x + rw > w or y + rd > d:
                continue
            clear = list(B.clear_room_size(room, model))
            if not all(_pos(v) for v in clear) or (role in sized and clear != sized[role]):
                continue
            matches.setdefault(role, []).append(room)
            if role in roles and role not in seen:
                part = {"role": role, "clear_m": clear}
                if role not in sized:
                    part["optional"] = True
                parts.append(part)
                seen.add(role)
        for a, b in pairs:
            if (a, b) not in seen and any(_parts_share_wall(first, second)
                    for first in matches.get(a, ()) for second in matches.get(b, ())):
                parts.append({"role": a, "shared_wall_with": b})
                seen.add((a, b))
        if len(parts) >= 8:
            break
    return parts[:8]


def _catalog_parts(catalog, roles, sized, pairs):
    """Only the server can pass a reviewed catalogue, never the request body."""
    if not isinstance(catalog, (list, tuple)):
        return []
    found = {}
    for row in catalog[:50000]:
        if not isinstance(row, dict):
            continue
        role, side, peer = row.get("role"), row.get("clear_m"), row.get("shared_wall_with")
        if not isinstance(role, str) or role not in _PART_ROLES:
            continue
        if (role in roles and isinstance(side, list) and len(side) == 2
                and all(_pos(v) and 0.6 <= v <= 50 for v in side)
                and (role not in sized or sized[role] == side)):
            part = {"role": role, "clear_m": list(side)}
            if role not in sized:
                part["optional"] = True
            found.setdefault(role, part)
        if isinstance(peer, str) and role not in sized and peer not in sized:
            for pair in ((role, peer), (peer, role)):
                if pair in pairs:
                    found.setdefault(pair, {"role": pair[0], "shared_wall_with": pair[1]})
    return list(found.values())


def _part_request(command):
    """Validate once, before reading either source. Never seed an edit or a recovery."""
    import acs_brief_check as B
    import acs_programs
    if (not isinstance(command, dict) or command.get("action") not in (None, "design")
            or any(command.get(k) for k in ("source_id", "source_read", "source_mode", "plan_source",
                   "plan_sources", "expected_head", "resume_job_id", "revision_id", "reference_revision_id",
                   "reread", "doubts"))):
        return None
    brief, form = command.get("brief"), command.get("requirements")
    if form is None:
        form = []
    if (not isinstance(brief, str) or not 0 < len(brief) <= 60000 or not isinstance(form, list)
            or any(not isinstance(r, dict) or r.get("confirmed") is not True for r in form)):
        return None
    clean = B.plain(brief)
    if _PART_EDIT.search(clean):
        return None
    reading = acs_programs.read_type(brief)
    if not reading.get("confident"):
        return None
    kind = reading["type"]
    rows = B.extract(brief)
    reader = B._Reader(clean)
    flats = list(_PART_FLATS.finditer(clean))
    # The scorer can prefer generic residential to the explicit opening
    # phrase «فيلا سكنية». Scope the comparison, not the user's building type.
    if kind == "residential" and _PART_VILLA_START.match(clean) and not any(r.get("metric") in (
            "stated_units_per_level", "unit_count_per_level", "unit_count") for r in rows):
        kind = "villa"
    if flats and (kind == "villa" or all(reader.negated(m.start(), m.end()) for m in flats)):
        return None
    if kind == "residential" and (flats or any(r.get("metric") in (
            "stated_units_per_level", "unit_count_per_level", "unit_count") for r in rows)):
        kind = "apartment"
    if kind not in (*_RIYADH_READY, "istiraha") or command.get("building_type") not in (None, "", "residential", kind):
        return None
    labels = set()
    roles, sized, pairs = _parts_requested(brief, form, rows, labels=labels)
    if kind == "istiraha":
        # No retreat floor plan in the ready catalogue. Only look up a single
        # component with exactly the requested clear dimensions. Never borrow
        # a villa's assumptions, label counts, room graph or building type.
        roles = roles.intersection(sized)
        if not roles:
            return None
        pairs, labels = [], roles
    plots = [r["sides"] for r in rows + form if r.get("metric") == "stated_plot_m"]
    return dict(text=clean, kind=kind, roles=roles, sized=sized, pairs=pairs, plots=plots, labels=labels)


def _measured_parts(store, request, catalog=(), *, allow_defaults=True):
    if not request:
        return []
    roles, sized, pairs = request["roles"], request["sized"], request["pairs"]
    if not allow_defaults:
        roles = roles.intersection(sized)
    if not roles and not pairs:
        return []
    parts = _catalog_parts(catalog, roles, sized, pairs)
    if len(parts) < len(roles) + len(pairs):
        try:
            source_kind = "villa" if request["kind"] == "istiraha" else request["kind"]
            parts.extend(_ready_parts(store, source_kind, roles, sized, pairs))
        except Exception:
            pass  # A failed example read cannot invalidate local matches.
    dedup = {}
    for part in parts:
        if "clear_m" in part and any(any(v >= bound for v, bound in zip(part["clear_m"], plot))
                                     for plot in request["plots"]):
            continue
        dedup.setdefault((part["role"], part.get("shared_wall_with")), part)
    return sorted(dedup.values(), key=lambda p: bool(p.get("optional")))[:8]


def matched_parts(store, command, *, catalog=()):
    """Use a trusted Saudi catalogue and at most one ACS-owned Riyadh example.

    A missing or malformed example is a normal miss. Never return a building,
    owner text, source identifiers, room IDs, coordinates or unmatched defaults.
    """
    try:
        request = _part_request(command)
        if not request:
            return []
        city = _comparison_scope(request["text"], ())
        if city is None:
            return []
        return _measured_parts(store, request, catalog, allow_defaults=city in ("", "الرياض"))
    except Exception:
        return []


# Recognise even cities whose source PDFs yielded no usable labels. An alias
# never changes the catalogue's city or combines distinct cities' observations.
_CITY_ALIASES = {
    "أبها": ("abha",), "أبو عريش": ("ابوعريش", "abu arish"), "الأحساء": ("الاحسا", "al ahsa", "ahsa"),
    "الباحة": ("al baha",), "الجبيلة": ("al jubailah",), "الخبر": ("khobar", "al khobar"),
    "الخرج": ("kharj", "al kharj"), "الدمام": ("dammam",), "الرياض": ("riyadh",),
    "الطائف": ("taif",), "الظهران": ("dhahran",), "المبرز": ("al mubarraz",),
    "المدينة المنورة": ("المدينة", "medina", "madinah"), "الهفوف": ("hofuf",),
    "بريدة": ("buraidah", "buraydah"), "تبوك": ("tabuk",), "جازان": ("جيزان", "jazan", "jizan"),
    "جدة": ("jeddah", "jiddah"), "خميس مشيط": ("khamis mushait",), "سكاكا": ("sakaka",),
    "صبيا": ("sabya",), "صفوى": ("safwa",), "مدينة الجبيل الصناعية": ("الجبيل الصناعية", "jubail industrial city"),
    "مكة المكرمة": ("مكة", "mecca", "makkah"), "ينبع": ("yanbu",),
}


# A national comparison is for briefs without a location. Do not treat a
# location missing from the index as if the owner had not specified one.
_OTHER_PLACES = re.compile(
    r"(?<!\w)[وف]?[بل]?(?:حائل|نجران|عرعر|رفحاء|العلا|القصيم|حفر\s+الباطن|عنيزه|الرس|الزلفي|"
    r"بلجرشي|القطيف|راس\s+تنوره|بقيق|القريات|البكيريه|شروره|وادي\s+الدواسر|الدرعيه|"
    r"الجبيل(?!\s+الصناعيه)|ha['’]?il|najran|arar|alula|al\s+ula|qassim|qatif)(?!\w)")
_UNRESOLVED_PLACE = re.compile(
    r"(?<!\w)(?:[وف]?[بل]?(?:ال)?(?:مدينه|محافظه|بلده|قريه|حي)|الموقع|city|location)"
    r"(?:\s*[:=：]\s*|\s+)\w+|"
    r"(?<!\w)(?:(?:فيلا|فله|منزل|بيت|عماره|مبني|سكني|سكنيه|الارض|ارض)\s+في\s+"
    r"(?!(?:كل|الدور|الطابق|السطح|الارضي|وسط|منتصف|مقدمه|مؤخره|واجهه|الجهه|الركن)(?!\w))"
    r"|(?:villa|house|plot|building)\s+in\s+)[^\W\d_]+")


def _comparison_scope(text, places):
    """Empty means national. None means ambiguous, negated or explicitly unavailable."""
    import acs_brief_check as B
    if _OTHER_PLACES.search(text):
        return None
    mentioned = set()
    reader = B._Reader(text)
    for city in set(places).union(_CITY_ALIASES):
        for name in (city, *_CITY_ALIASES.get(city, ())):
            plain = B.plain(name)
            token = r"\s+".join(map(re.escape, plain.split()))
            # Riyadh can occur in بالرياض، والرياض، وبالرياض، للرياض، وللرياض.
            if plain.startswith("ال"):
                token = r"(?:ب?" + token + r"|لل" + token[2:] + r")"
            else:
                token = r"[بل]?" + token
            for match in re.finditer(r"(?<!\w)[وف]?" + token + r"(?!\w)", text):
                if name == "المدينة" and re.search(r"(?:وسط|اطراف|حدود|ضواحي|مركز|خارج|داخل)\s+$", text[:match.start()]):
                    return None
                if reader.negated(match.start(), match.end()):
                    return None
                mentioned.add(city)
    if len(mentioned) > 1:
        return None
    if mentioned:
        return next(iter(mentioned))
    if _UNRESOLVED_PLACE.search(text):
        return None
    return ""


def _saudi_comparisons(groups, city, roles):
    """Compare only explicit labels. Never infer measurements or co-location."""
    from collections import Counter
    hits = Counter()
    for place, count, labels in groups:
        if (not city or place == city) and type(count) is int and count > 0:
            overlap = tuple(sorted(roles.intersection(labels)))
            if overlap:
                hits[overlap] += count
    # A kitchen also counts when it co-occurs with a requested majlis. Apply
    # the threshold to the same distinct PDF groups used for the reported total.
    candidates = set(hits) | {(role,) for role in roles}
    totals = {s: sum(n for tags, n in hits.items() if set(s).issubset(tags)) for s in candidates}
    best = max((s for s, count in totals.items() if count >= 3),
               key=lambda s: (len(s), totals[s], s), default=None)
    if not best:
        return None
    return {"scope": city or "Saudi Arabia", "labels": list(best),
            "mentions_in_pdfs": totals[best]}


def design_context(store, command):
    """One bounded lookup before the initial design request, shared by both providers."""
    import json
    from pathlib import Path
    try:
        request = _part_request(command)
        if not request or not request["labels"]:
            return None
        context = {}
        data = {}
        try:
            data = json.loads(Path(__file__).with_name("acs_saudi_context.json").read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("scope") != "sa-house-descriptions-v1":
                data = {}
        except (OSError, ValueError):
            pass
        city = _comparison_scope(request["text"], data.get("cities") or ())
        if city is None:
            return None
        if data and request["kind"] == "villa":
            try:
                match = _saudi_comparisons(data["groups"], city, request["labels"])
            except (KeyError, TypeError, ValueError):
                match = None
            if match:
                context["label_comparison"] = match
        parts = _measured_parts(store, request, allow_defaults=city in ("", "الرياض"))
        if parts:
            context["riyadh_components"] = parts
        if not context:
            return None
        return ("\nSaudi comparison data. Reuse only matching components in their requested scope. "
                "clear_m is inside the walls. optional means an assumption only. A shared wall is not a door. "
                "Label mentions are descriptive comparisons only, never a source of layout, scale, dimensions, "
                "adjacency, legal requirements or permission to add rooms. Design everything else from the brief. "
                "Solve circulation and openings together in one model. Never change an owner constraint to fit a component.\n"
                + json.dumps(context, ensure_ascii=False, separators=(',', ':')))
    except Exception:
        return None
