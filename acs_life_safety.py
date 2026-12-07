"""Basic life-safety checks on an ACS building (standard library only).

Audit 2026-11-29 (ENG-01/02): the designer's sandbox had no exit check, and
sample designs that «passed every ACS check» had one stair at four storeys,
two stairs 10.8 m apart on a 38.8 m floor diagonal, and a 148 m2 showroom with
one door. These checks catch those defects. They are a floor, not a code review:
an accredited engineer still checks every design against SBC 201/801.

Rules (IBC 2015 as adopted by SBC 201; values in metres):
- Exits per storey (1006.3.2): a residential storey above the third (the fourth
  storey above grade and higher), and any non-residential storey above grade
  with more than 49 occupants (business 9.3 m2 per person gross), needs two
  stairs. Basements and roofs are not counted as storeys above grade.
- Exit separation (1007.1.1): two stairs' doors at least 1/3 of the storey's
  diagonal apart (sprinklered building assumed; 1/2 without sprinklers).
- Stair fit: the stair room holds a U-stair for the floor height (risers at
  most 196 mm residential / 178 mm other, treads at least 254 / 279 mm, flights
  at least 0.914 / 1.118 m wide, one intermediate landing).
- Room exits (1006.2.1): a non-residential room with more than 49 occupants
  (assembly or retail roles at 2.79 m2 per person net) needs two doors.

check(building) -> list of {"code", "level", "room", "blocking", "ar"}; stair rooms are
measured clear of their walls (the model's wall_t), and a stated flight the room
cannot hold is a non-blocking STAIR_FLIGHT_FITTED.
"""
from __future__ import annotations

import math
import re

STAIR_ROLES = ("stairs", "stair")
NOT_OCCUPIED = ("stairs", "stair", "elevator", "lift", "shaft", "roof_deck", "void", "duct")
CROWD_ROLES = ("showroom", "shop", "retail", "hall", "assembly", "majlis_hall", "waiting", "prayer",
               "mosque", "classroom", "restaurant", "cafe", "auditorium", "multipurpose")
# Whole words of the building type (review 2026-12-01 #4): «warehouse» contains
# «house», so a warehouse was checked against the dwelling stair limits.
RESIDENTIAL = frozenset({"residential", "residence", "residences", "villa", "villas", "apartment", "apartments",
                         "flat", "flats", "house", "houses", "townhouse", "townhouses", "home", "homes",
                         "dwelling", "dwellings", "سكني", "سكنية", "فيلا", "شقة", "شقق", "عمارة", "منزل", "بيت"})
SPRINKLER_FRACTION = 1.0 / 3.0


def _rect(room):
    r = room.get("rect") if isinstance(room, dict) else None
    if isinstance(r, (list, tuple)) and len(r) == 4 and all(isinstance(v, (int, float)) for v in r):
        return [float(v) for v in r]
    return None


def _door_points(room):
    """The centre of each of the room's doors on its wall. A door's ``offset`` is
    its centre, measured from the edge's west or north end: the schema's rule, as
    the compiler (opening_u), the sheets (acs_plan_drafting._opening_u),
    acs_validate (offset ± width/2 inside the wall), the typology packs' door spans
    and the page's renderer read it. Round 5 (2026-12-07): this read it as the
    door's start, half a door off."""
    rect = _rect(room)
    if rect is None:
        return []
    x, z, w, d = rect
    out = []
    for door in room.get("doors") or []:
        if not isinstance(door, dict):
            continue
        c = door.get("offset")
        c = float(c) if isinstance(c, (int, float)) and math.isfinite(c) else 0.0
        p = {"N": (x + c, z), "S": (x + c, z + d), "W": (x, z + c), "E": (x + w, z + c)}.get(door.get("edge"))
        if p:
            out.append(p)
    if not out:      # a stair room without a declared door: its centre stands in
        out.append((x + w / 2, z + d / 2))
    return out


EXIT_TO = ("corridor", "lobby", "stair", "hall", "entrance", "foyer", "circulation", "outside")


def _exit_doors(room, roles):
    """Doors that lead out (outside, a corridor, lobby or stair), not into a
    store room or a WC: a showroom's three doors were one exit (audit ENG-02)."""
    count = 0
    for door in room.get("doors") or []:
        if not isinstance(door, dict) or door.get("kind") == "window":
            continue
        target = str(door.get("to") or "")
        if not target and isinstance(door.get("pair"), str):
            target = roles.get(door["pair"].split("/", 1)[0], "")
        else:
            target = roles.get(target, target)
        if any(k in target for k in EXIT_TO):
            count += 1
    return count


def _residential(building):
    kind = str(((building.get("meta") or {}).get("type")) or building.get("type") or "").lower()
    return any(word in RESIDENTIAL for word in re.findall(r"[^\W\d_]+", kind))


def _storeys(building):
    """Occupied storeys above grade, in order, with their rooms."""
    floors = building.get("floors") or {}
    out = []
    for level in building.get("levels") or []:
        if not isinstance(level, dict) or level.get("kind") in ("roof", "basement"):
            continue
        index = level.get("index")
        if not isinstance(index, int) or index < 0:
            continue
        rooms = (floors.get(level.get("template")) or {}).get("rooms") or []
        out.append((index, level.get("id") or level.get("template"), [r for r in rooms if _rect(r)]))
    return sorted(out, key=lambda s: s[0])


STAIR_GAP = 0.1          # the well between the two flights of a U stair


def _wall_t(building):
    t = building.get("wall_t") if isinstance(building, dict) else None
    return float(t) if isinstance(t, (int, float)) and 0 < t < 1 else 0.2


def _stair_fits(rect, floor_height, residential, wall_t=0.2):
    """A code-minimum U stair in the room's clear rectangle: the room's rect runs
    on wall centrelines, so half a wall comes off each side (review 2026-12-01
    #6: the centreline width less 0.1 was measured, a wall too generous)."""
    rmax, tmin, wmin = (0.196, 0.254, 0.914) if residential else (0.178, 0.279, 1.118)
    length, width = max(rect[2], rect[3]) - wall_t, min(rect[2], rect[3]) - wall_t
    risers = math.ceil(floor_height / rmax)
    flight = (width - STAIR_GAP) / 2
    treads = math.ceil((risers - 1) / 2)
    # The code-minimum stair: two flights of at least wmin, and a half landing as
    # deep as a flight of that width (a wider room need not widen its flights).
    return flight >= wmin - 1e-6 and length >= treads * tmin + wmin - 1e-6


def _stated_flight(room):
    stair = room.get("stair") if isinstance(room.get("stair"), dict) else {}
    for key in ("flight_w", "flight_width_m", "flight_width"):
        value = stair.get(key)
        if isinstance(value, (int, float)) and math.isfinite(value) and value > 0:
            return float(value)
    return None


def check(building, sprinklered=True):
    if not isinstance(building, dict):
        return []
    residential = _residential(building)
    floor_height = float(building.get("floor_height") or 3.2)
    wall_t = _wall_t(building)
    fraction = SPRINKLER_FRACTION if sprinklered else 0.5
    findings = []

    def add(code, level, room, blocking, ar):
        findings.append({"code": code, "level": level, "room": room, "blocking": blocking, "ar": ar})

    for index, level_id, rooms in _storeys(building):
        stairs = [r for r in rooms if r.get("role") in STAIR_ROLES]
        occupied = [r for r in rooms if r.get("role") not in NOT_OCCUPIED]
        area = sum(_rect(r)[2] * _rect(r)[3] for r in occupied)
        above_grade = index >= 1
        if above_grade:
            if residential:
                need = 2 if index >= 3 else 1          # the 4th storey above grade and higher
                why = "دور سكني فوق الثالث"
            else:
                need = 2 if area / 9.3 > 49 else 1
                why = "دور يتجاوز ٤٩ شخصًا (%.0f م² ÷ ٩٫٣)" % area
            if len(stairs) < need:
                add("EXIT_COUNT", level_id, None, True,
                    "%s يحتاج مخرجين (درجين منفصلين) وفيه %d فقط." % (why, len(stairs)))
        if len(stairs) >= 2:
            xs = [p for r in occupied for p in (_rect(r)[0], _rect(r)[0] + _rect(r)[2])]
            zs = [p for r in occupied for p in (_rect(r)[1], _rect(r)[1] + _rect(r)[3])]
            if xs and zs:
                diagonal = math.hypot(max(xs) - min(xs), max(zs) - min(zs))
                best = max(min(math.dist(a, b) for a in _door_points(s1) for b in _door_points(s2))
                           for i, s1 in enumerate(stairs) for s2 in stairs[i + 1:])
                if best < fraction * diagonal - 1e-6:
                    add("EXIT_SEPARATION", level_id, None, True,
                        "الدرجان متقاربان: %.1f م بين بابيهما، والمطلوب %.1f م على الأقل (ثلث قطر الدور %.1f م، بافتراض مرشات)."
                        % (best, fraction * diagonal, diagonal))
        for stair in stairs:
            if not _stair_fits(_rect(stair), floor_height, residential, wall_t):
                add("STAIR_FIT", level_id, stair.get("id"), True,
                    "غرفة الدرج %s (%.1f×%.1f م، صافيها %.2f×%.2f م) لا تتسع لدرج بقلبتين لارتفاع دور %.2f م."
                    % (stair.get("id"), _rect(stair)[2], _rect(stair)[3], _rect(stair)[2] - wall_t,
                       _rect(stair)[3] - wall_t, floor_height))
            # A stated flight the room cannot hold is drawn narrower (the drawings'
            # "fitted" flight): said, never silent.
            flight = _stated_flight(stair)
            clear = min(_rect(stair)[2], _rect(stair)[3]) - wall_t
            if flight is not None and 2 * flight > clear + 1e-6:   # as the drawings fit it (acs_plan_drafting)
                add("STAIR_FLIGHT_FITTED", level_id, stair.get("id"), False,
                    "قلبتا الدرج في %s بعرض %.2f م لكل قلبة لا تتسعان في عرض الغرفة الصافي %.2f م، فتُرسم القلبة "
                    "بعرض %.2f م. وسّع غرفة الدرج أو صحّح عرض القلبة."
                    % (stair.get("id"), flight, clear, max(0.0, clear / 2)))
        if not residential:
            roles = {r.get("id"): str(r.get("role") or "") for r in rooms}
            for room in occupied:
                role = str(room.get("role") or "")
                if not any(k in role for k in CROWD_ROLES):
                    continue
                people = _rect(room)[2] * _rect(room)[3] / 2.79
                if people > 49 and _exit_doors(room, roles) < 2:
                    add("ROOM_EXITS", level_id, room.get("id"), True,
                        "%s تتسع لنحو %d شخصًا وتحتاج بابين، وفيها باب واحد." % (room.get("id"), int(people)))
    return findings


def apartment_parking(units):
    """Stalls MOMAH requires for apartments (اشتراطات المباني السكنية 2024): 1.5 per flat."""
    return math.ceil(1.5 * max(0, int(units)))


def summary_ar(findings):
    return ["تنبيه سلامة: " + f["ar"] for f in findings if f.get("blocking")]


def stair_advisories(building):
    """The stair findings as review notes (never blocking there): a stair room
    that cannot hold a code-minimum U stair in its clear rectangle, and a stated
    flight drawn narrower to fit (review 2026-12-01 #6)."""
    try:
        found = check(building)
    except Exception:
        return []
    templates = {(l.get("id") or l.get("template")): l.get("template")
                 for l in building.get("levels") or [] if isinstance(l, dict)}
    out, seen = [], set()
    for f in found:
        template = templates.get(f["level"])
        if f["code"] not in ("STAIR_FIT", "STAIR_FLIGHT_FITTED") or (f["code"], f["room"]) in seen:
            continue
        seen.add((f["code"], f["room"]))   # one stair core on several storeys: once
        item = {"code": f["code"], "severity": "advisory", "message": "تنبيه درج: " + f["ar"]}
        if isinstance(template, str) and isinstance(f.get("room"), str):
            item["room_ref"] = [template, f["room"]]
        out.append(item)
    return out[:16]
