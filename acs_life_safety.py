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

stair_review(building, transcription) -> (blocking, notes) for the plan review: the
stair ACS draws in each stair room (acs_plan_drafting) below the code minimum or
without a floor landing (STAIR_ROOM_SHORT), or with a door onto its flights
(STAIR_DOOR_ON_FLIGHT), blocks; the room notes above stay notes (FE-1, 2026-12-08).
A stair whose floor landing is at opposite ends on two storeys it joins cannot be
walked from one to the other and blocks too (STAIR_FLIGHT_DISCONTINUOUS, FB-12).
The main stair's width and landings against the values of the residential
requirements (0.9 m for one dwelling, 1.2 m for a stair several dwellings share,
every landing at least the stair width) are a planning note while those values
await confirmation against the Saudi text (STAIR_MAIN_WIDTH, FB-12).
A lift door into the stair room of a stair several dwellings share, or of a building
that is not a dwelling, is a planning note on the same terms (LIFT_OPENS_INTO_STAIR,
FB-13); a lift door onto the flights is the door finding above, naming the lift.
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


def _behind(room, door, rooms):
    """The role of the room on the other side of ``door`` (a door the plan gives
    no "to" or "pair", as ACS's own plans draw them), or "outside" when no room of
    the storey is there. B7 (2026-12-10): a mosque hall with doors on its north and
    west facades was told «فيها باب واحد»; those doors were read as leading nowhere."""
    rect = _rect(room)
    c = door.get("offset")
    c = float(c) if isinstance(c, (int, float)) and math.isfinite(c) else 0.0
    if rect is None:
        return ""
    x, z, w, d = rect
    step = 0.05
    p = {"N": (x + c, z - step), "S": (x + c, z + d + step), "W": (x - step, z + c),
         "E": (x + w + step, z + c)}.get(door.get("edge"))
    if p is None:
        return ""
    for other in rooms:
        r = _rect(other)
        if other is not room and r and r[0] - 1e-6 <= p[0] <= r[0] + r[2] + 1e-6 \
                and r[1] - 1e-6 <= p[1] <= r[1] + r[3] + 1e-6:
            return str(other.get("role") or "")
    return "outside"


def _exit_doors(room, roles, rooms=()):
    """Doors that lead out (outside, a corridor, lobby or stair), not into a
    store room or a WC: a showroom's three doors were one exit (audit ENG-02)."""
    count = 0
    for door in room.get("doors") or []:
        if not isinstance(door, dict) or door.get("kind") == "window":
            continue
        target = str(door.get("to") or "")
        if not target and isinstance(door.get("pair"), str):
            target = roles.get(door["pair"].split("/", 1)[0], "")
        elif not target and "to" not in door and rooms:
            target = _behind(room, door, rooms)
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
                why = "دور يتجاوز 49 شخصًا (%.0f م² ÷ 9.3)" % area
            if len(stairs) < need:
                # B7: a storey that needs one stair is not «above the third».
                add("EXIT_COUNT", level_id, None, True,
                    "%s يحتاج مخرجين (درجين منفصلين) وفيه %d فقط." % (why, len(stairs)) if need == 2 else
                    "دور فوق الأرضي بلا درج يصل إليه، ويحتاج درجًا واحدًا على الأقل.")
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
                out = _exit_doors(room, roles, rooms)
                if people > 49 and out < 2:
                    add("ROOM_EXITS", level_id, room.get("id"), True,
                        "«%s» تتسع لنحو %d شخصًا وتحتاج بابين إلى الخارج أو إلى ممر، %s."
                        % (room.get("name") or room.get("id"), int(people),
                           "وفيها باب واحد منهما" if out == 1 else "ولا يؤدي أي من أبوابها إلى الخارج أو إلى ممر"))
    return findings


def apartment_parking(units):
    """Stalls MOMAH requires for apartments (اشتراطات المباني السكنية 2024): 1.5 per flat."""
    return math.ceil(1.5 * max(0, int(units)))


def summary_ar(findings):
    return ["تنبيه سلامة: " + f["ar"] for f in findings if f.get("blocking")]


def stair_advisories(building, skip=()):
    """The stair findings as review notes (never blocking there): a stair room
    that cannot hold a code-minimum U stair in its clear rectangle, and a stated
    flight drawn narrower to fit (review 2026-12-01 #6). ``skip``: [template, room]
    references a blocking stair finding already names (stair_review)."""
    try:
        found = check(building)
    except Exception:
        return []
    templates = {(l.get("id") or l.get("template")): l.get("template")
                 for l in building.get("levels") or [] if isinstance(l, dict)}
    skipped = {tuple(ref) for ref in skip}
    out, seen = [], set()
    for f in found:
        template = templates.get(f["level"])
        if f["code"] not in ("STAIR_FIT", "STAIR_FLIGHT_FITTED") or (f["code"], f["room"]) in seen:
            continue
        if (template, f.get("room")) in skipped:
            continue
        seen.add((f["code"], f["room"]))   # one stair core on several storeys: once
        item = {"code": f["code"], "severity": "advisory", "message": "تنبيه درج: " + f["ar"]}
        if isinstance(template, str) and isinstance(f.get("room"), str):
            item["room_ref"] = [template, f["room"]]
        out.append(item)
    return out[:16]


# ── the stair the sheets draw, against the code (FE-1, 2026-12-08) ──────────
# A stair room holds the U stair ACS draws in it (acs_plan_drafting._room_stair):
# the room's stated flight, risers and tread, or the drafting standards, fitted
# into the clear rectangle by narrowing the flights and shortening the treads.
# QA 2026-12-08 found two approved apartments whose drawn stair was not a legal
# exit: flights and half landing filled a 3.40 m room, leaving a 0.01 m floor
# landing with the door opening onto the treads; and a 1.80 x 2.80 m room drawn
# with 0.85 m flights and 0.244 m treads. Both were review notes («لا تمنع
# الاعتماد»). A stair is the storey's exit, as the exit count and separation
# above are: a drawn stair below the code minimum, with no floor landing, or
# with a door onto its flights blocks approval like an opening collision or a
# missing way in. A flight narrowed to fit but still at or above the minimum
# stays a note (STAIR_FLIGHT_FITTED). On a plan read from the owner's file the
# room is his and its size blocks too (a way in blocks there as well); the door
# finding is a note there, since which way his stair runs is his drawing's.
# FB-12 (D1-62): 0.85 m is ACS's own drawing floor, not a clause: the drafting keeps
# it (acs_stairs.CODE_MIN_ENTRY_M) and it blocks only a landing the cited rules refuse
# anyway, since a legal flight is at least 0.914 m wide and IBC 1011.6 asks a landing
# as deep as its flight. The clause the readiness finding cites (a landing at least
# the stair width, 0.9 m in a villa and 1.2 m in an apartment building) is
# STAIR_MAIN_WIDTH below, a planning note until its values are confirmed (D1-21).
FLOOR_LANDING_MIN_M = 0.85      # acs_stairs.CODE_MIN_ENTRY_M: ACS's own code-minimum stair keeps it
HALF_LANDING_CAP_M = 1.219      # IBC 1011.6: a landing need not be deeper than 48 in
DRAFT_TOL_M = 0.0025            # acs_plan_drafting.TOL: the drafting fits to the same tolerance
STOREY_NAMES = ("الدور الأرضي", "الدور الأول", "الدور الثاني", "الدور الثالث", "الدور الرابع", "الدور الخامس",
                "الدور السادس", "الدور السابع", "الدور الثامن", "الدور التاسع", "الدور العاشر")


def _m(value):
    return "%.2f م" % value


def _room_words(room, level):
    name = str(room.get("name") or room.get("id") or "").strip()
    where = ("«%s»" % name) if re.search(r"درج|سلم", name) else ("غرفة الدرج «%s»" % name)
    index = level.get("index")
    storey = level.get("name") if isinstance(level.get("name"), str) and re.search(r"[؀-ۿ]", level["name"]) \
        else (STOREY_NAMES[index] if isinstance(index, int) and 0 <= index < len(STOREY_NAMES)
              else "الدور %s" % (index,))
    return "%s في %s" % (where, storey)


def _door_spans(room, frame):
    """Each door of the room in the stair's frame: (side, u0, u1). side is 'v0'
    or 'v1' (the long sides: flight A's and flight B's), 'far' (the end wall the
    half landing is on) or 'entry' (the end wall of the floor landing)."""
    return [tuple(rest) for _, *rest in _door_frames(room, frame)]


def _door_frames(room, frame):
    """_door_spans with each door first: (door, side, u0, u1)."""
    x, z, w, d = (float(v) for v in room["rect"])
    cx0, cz0, cx1, cz1 = frame["clear"]
    along_x, end = frame["along_x"], frame["end"]
    out = []
    for door in room.get("doors") or []:
        if not isinstance(door, dict) or door.get("edge") not in ("N", "S", "E", "W"):
            continue
        c, width = door.get("offset"), door.get("width", door.get("w"))
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (c, width)) or width <= 0:
            continue
        edge = door["edge"]
        lo, hi = ((x + c - width / 2, x + c + width / 2) if edge in ("N", "S")
                  else (z + c - width / 2, z + c + width / 2))
        if along_x:
            if edge in ("W", "E"):
                out.append((door, "entry" if edge == end else "far", 0.0, 0.0))
                continue
            u0, u1 = (lo - cx0, hi - cx0) if end == "W" else (cx1 - hi, cx1 - lo)
            side = ("v0" if edge == "N" else "v1") if end == "W" else ("v0" if edge == "S" else "v1")
        else:
            if edge in ("N", "S"):
                out.append((door, "entry" if edge == end else "far", 0.0, 0.0))
                continue
            u0, u1 = (lo - cz0, hi - cz0) if end == "N" else (cz1 - hi, cz1 - lo)
            side = ("v0" if edge == "W" else "v1") if end == "N" else ("v0" if edge == "E" else "v1")
        out.append((door, side, u0, u1))
    return out


DOOR_OVERLAP_M = 0.05


def _needed(room, stated, item, rise, span, rmax, tmin, wmin, wdraw):
    """(clear length, clear width) the room needs for the stair ACS draws in it
    (acs_plan_drafting._room_stair) to keep the code minimum and its floor
    landing: the owner's stated risers, tread and flight where they are legal,
    else the code limits. An unstated flight is drawn as narrow as the code width
    ``wdraw`` when that leaves the floor landing; the half landing is drawn as
    deep as a flight, at most 0.4 of the room's length."""
    stair = room.get("stair") if isinstance(room.get("stair"), dict) else {}
    risers = item["risers_total"] if (item and "risers" in stated and item["riser_m"] <= rmax + 1e-4) \
        else max(2, math.ceil(rise / rmax - 1e-9))
    tread = tmin
    if "tread_m" in stated:
        for key in ("tread_m", "tread"):
            if isinstance(stair.get(key), (int, float)) and stair[key] > 0:
                tread = max(float(stair[key]), tmin)
                break
    run = ((risers + 1) // 2 - 1) * tread
    flight = _stated_flight(room) if "flight_width_m" in stated else None
    if flight is None:
        need_span = max(span, 2 * wmin + STAIR_GAP)
        return max(FLOOR_LANDING_MIN_M + run + wdraw, wdraw / 0.4), need_span
    flight = max(flight, wmin)
    need = FLOOR_LANDING_MIN_M + run + flight
    if 0.4 * need < flight:
        need = max((FLOOR_LANDING_MIN_M + run) / 0.6, min(flight, HALF_LANDING_CAP_M) / 0.4)
    return need, max(span, 2 * flight)


def _short_finding(ref, words, length, span, need_len, need_span, short):
    needs = []
    if need_len > length + 1e-3:
        needs.append("طولها %s بدل %s (%s أخرى)" % (_m(need_len), _m(length), _m(need_len - length)))
    if need_span > span + 1e-3:
        needs.append("عرضها %s بدل %s (%s أخرى)" % (_m(need_span), _m(span), _m(need_span - span)))
    advice = ("تحتاج الغرفة صافيًا " + "، و".join(needs) + "؛ وسّع غرفة الدرج أو غيّر مقاسات الدرج في حدود المقاسات التي تفحصها مراجعتنا."
              if needs else "غيّر مقاسات الدرج في حدود المقاسات التي تفحصها مراجعتنا.")
    # clear_m and need_m: the layout stage lengthens the room by their difference for free
    # (acs_residential_generation, N9).
    return {"code": "STAIR_ROOM_SHORT", "severity": "error", "room_ref": ref,
            "clear_m": [round(length, 3), round(span, 3)], "need_m": [round(need_len, 3), round(need_span, 3)],
            "message": "%s (صافيها %.2f×%.2f م) لا تتسع لدرج بقلبتين وبسطة دور بالمقاسات التي تفحصها مراجعتنا: %s. %s"
                       % (words, length, span, "، و".join(short), advice)}


def stair_room_text(heights=(3.2, 3.6, 4.0)):
    """One prompt line: the clear size a two-flight stair room needs (N9, live 2026-12-09:
    a villa's 3.80 m stair room left a 0.16 m floor landing at a 3.6 m storey height and
    the review refused the paid draft). The sizes stair_review asks, for a dwelling."""
    import acs_drafting_standards as STD
    code = STD.STAIR["dwelling"]
    rmax, tmin = code["riser_max_m"]["value"], code["tread_min_m"]["value"]
    wmin = code.get("width_min_small_m", code["width_min_m"])["value"]
    wdraw = code["width_min_m"]["value"]
    lengths = [(h, _needed({}, set(), None, h, 0.0, rmax, tmin, wmin, wdraw)) for h in heights]
    width = lengths[0][1][1]
    return ("Stair room (role stairs, two flights and a half landing): clear width at least %.2f m and "
            "clear length at least %s (a 0.85 m floor landing at the door, %.3f m treads, risers up to %.3f m); "
            "add the wall thickness to the rectangle." % (
                width, ", ".join("%.2f m for a %.1f m storey height" % (need[0], h) for h, need in lengths),
                tmin, rmax))


def _door_onto(side, u0, u1, role, frame):
    """What a door of the stair room opens onto when that is not floor: the
    flight rising from this floor (flight A, on its own side past its first
    riser), the flight descending from it (flight B, past its last riser), or
    the half landing at the far end (a storey height away from this floor: under
    it, headroom about 1.5 m; over it, the stair well). None for a door onto the
    floor landing, or onto floor under a flight high overhead."""
    up, down = role in ("up", "both"), role in ("down", "both")
    a0, b0, landing, length = frame["a0"], frame["b0"], frame["landing"], frame["length"]

    def past(start):
        return u1 > start + DOOR_OVERLAP_M and u0 < length - DOOR_OVERLAP_M

    if side == "far":
        return "بسطة منتصف الدرج"
    if side == "v0" and up and past(a0) or side == "v1" and down and past(b0):
        return "درجات القلبة" if u0 < landing - DOOR_OVERLAP_M else "بسطة منتصف الدرج"
    if side in ("v0", "v1") and past(landing):
        return "بسطة منتصف الدرج"
    return None


# ── FB-12: the main stair's width and landings, and one stair through the storeys ──
# A building type that names flats: its common stair serves several dwellings.
APARTMENT_TYPE_WORDS = frozenset({"apartment", "apartments", "flat", "flats", "شقة", "شقق", "عمارة", "عمائر"})
SINGLE_TYPE_WORDS = frozenset({"villa", "villas", "house", "townhouse", "home", "dwelling", "فيلا", "منزل", "بيت"})
ENDS_AR = {"W": "الغربي", "E": "الشرقي", "N": "الشمالي", "S": "الجنوبي"}
# The words that say a value awaits confirmation (FB-14's style): never that the code asks it.
PLANNING_NOTE = "ملاحظة تخطيطية من ACS تنتظر التحقق منها في نص كود البناء السعودي، وليست بندًا مؤكدًا فيه."


def _unit_ids(building):
    occupied = {lv.get("template") for lv in building.get("levels") or []
                if isinstance(lv, dict) and lv.get("kind") != "roof"}
    found = set()
    for template, floor in (building.get("floors") or {}).items():
        if template in occupied and isinstance(floor, dict):
            found |= {r["unit_id"] for r in floor.get("rooms") or []
                      if isinstance(r, dict) and isinstance(r.get("unit_id"), str) and r["unit_id"]}
    return found


def stair_served(building, room):
    """"shared" when the stair room serves more than one dwelling, "villa" when it
    serves one, None when the building is not a dwelling: a stair room inside a unit
    serves that unit; a common stair room of a building with several units, of a
    type that names flats, or of a revision whose brief tells flats or a villa with
    flats (acs_residential_access.dwelling_kind, read only where the review knows the
    brief) serves several; anything else one."""
    import acs_drafting_standards as STD
    kind = (building.get("meta") or {}).get("type", "residential")
    if not STD.residential_type(kind):
        return None
    if isinstance(room.get("unit_id"), str) and room["unit_id"]:
        return "villa"
    ids = _unit_ids(building)
    if len(ids) > 1:
        return "shared"
    words = set(re.findall(r"[^\W\d_]+", str(kind).lower()))
    if words & APARTMENT_TYPE_WORDS:
        return "shared"
    try:
        import acs_residential_access as RA
        if RA.brief_known():
            said = RA.dwelling_kind(building)
            if said == RA.NON_DWELLING:
                return None
            return "shared" if said in (RA.APARTMENTS, RA.VILLA_WITH_UNITS) else "villa"
    except Exception:
        pass
    return "villa"


def _later_rule():
    """True when the review is of a version the owner approved: a newer rule is told there."""
    try:
        import acs_residential_access as RA
        return RA.reviewing_approved()
    except Exception:
        return False


def _main_width(level, room, item, served):
    """The STAIR_MAIN_WIDTH finding of one drawn stair, or None: its flight, floor
    landing and half landing against MAIN_STAIR_WIDTH_MIN_M, each landing at least
    the drawn flight. A note while the rule is unverified (D1-21); a blocking finding
    once it is verified."""
    import acs_drafting_standards as STD
    rule = STD.MAIN_STAIR_WIDTH_MIN_M[served]
    need = float(rule["value"])
    frame = item["frame"]
    fw, a0, mid = item["flight_width_m"], frame["a0"], frame["mid"]
    landing = max(need, fw)
    short = []
    if fw < need - 1e-3:
        short.append("عرض القلبة %s" % _m(fw))
    if a0 < landing - DRAFT_TOL_M:
        short.append("بسطة الدور عند أول الدرج %s" % _m(max(a0, 0.0)))
    if mid < landing - 1e-3:
        short.append("بسطة منتصف الدرج %s" % _m(mid))
    if not short:
        return None
    verified = rule.get("verified") is True
    what = "الدرج المشترك" if served == "shared" else "درج المسكن"
    who = "درج يخدم أكثر من مسكن" if served == "shared" else "درج يخدم مسكنًا واحدًا"
    message = ("%s (%s): %s. %s لعرض %s وبسطاته %s، ولا تقل كل بسطة عن عرض القلبة (%s)."
               % (_room_words(room, level), who, "، و".join(short),
                  "الحد الأدنى" if verified else "القيمة التخطيطية", what, _m(need), _m(fw)))
    return {"code": "STAIR_MAIN_WIDTH", "severity": "error" if verified else "advisory",
            "room_ref": [level.get("template"), room.get("id")], "served": served,
            "need_m": need, "verified": verified,
            "message": message if verified else message + " " + PLANNING_NOTE}


def _storey_words(level):
    index = level.get("index")
    if isinstance(level.get("name"), str) and re.search(r"[؀-ۿ]", level["name"]):
        return level["name"]
    return STOREY_NAMES[index] if isinstance(index, int) and 0 <= index < len(STOREY_NAMES) else "الدور %s" % (index,)


def _discontinuous(drawn):
    """STAIR_FLIGHT_DISCONTINUOUS findings (FB-12, D1-30): two storeys one stair joins
    (acs_plan_drafting.stair_room_links) whose floor landings ACS draws at different
    ends of the stair room, or with the flights turned, so the flight that leaves one
    storey does not arrive on the other's floor landing. The finding names the
    storey whose end the core's other storeys do not share (the upper one on a tie),
    the one a door move mends (acs_residential_generation._stair_landing_moves)."""
    from collections import Counter
    runs = {}
    for level, room, item, _ in drawn:
        if item is None or not isinstance(room, dict) or item.get("role") == "none":
            continue
        core = room.get("core_id") or tuple(_rect(room) or ())
        runs.setdefault(core, []).append((level, room, item))
    out, seen = [], set()
    for entries in runs.values():
        way = lambda it: (bool(it["frame"]["along_x"]), it["frame"]["end"])
        count = Counter(way(item) for _, _, item in entries)
        by_index = {lv.get("index"): (lv, room, item) for lv, room, item in entries}
        for low in entries:
            above = (low[2].get("connects") or {}).get("above")
            high = by_index.get(above)
            if high is None or high is low or way(low[2]) == way(high[2]):
                continue
            odd = low if count[way(low[2])] < count[way(high[2])] else high
            ref = [odd[0].get("template"), odd[1].get("id")]
            if tuple(ref) in seen:
                continue
            seen.add(tuple(ref))
            name = str(odd[1].get("name") or odd[1].get("id") or "").strip()
            out.append({"code": "STAIR_FLIGHT_DISCONTINUOUS", "severity": "error", "room_ref": ref,
                        "storeys": [low[0].get("index"), high[0].get("index")],
                        "message": "الدرج لا يتصل بين %s و%s: بسطة الدور في «%s» عند طرفها %s في %s وعند طرفها %s في %s، "
                                   "فلا تصل القلبة الصاعدة إلى بسطة الدور التي فوقها. اجعل باب غرفة الدرج في الدورين "
                                   "عند الطرف نفسه لتتصل القلبات."
                                   % (_storey_words(low[0]), _storey_words(high[0]), name,
                                      ENDS_AR.get(low[2]["frame"]["end"], ""), _storey_words(low[0]),
                                      ENDS_AR.get(high[2]["frame"]["end"], ""), _storey_words(high[0]))})
    return out


# ── FB-13: a lift that opens into the stair room ──
LIFT_ROLES = ("elevator", "lift")
_WALL_TOL = 1e-3


def _storey_rooms(building, level):
    floor = (building.get("floors") or {}).get(level.get("template"))
    rooms = floor.get("rooms") if isinstance(floor, dict) else None
    return [r for r in rooms or [] if isinstance(r, dict) and _rect(r)]


def _across(rect, edge, at, other):
    """True when ``other`` lies across the wall ``edge`` of ``rect`` at the point ``at``
    (plan coordinate along that wall)."""
    x, z, w, d = rect
    ox, oz, ow, od = _rect(other)
    if edge in ("N", "S"):
        line, theirs = (z, oz + od) if edge == "N" else (z + d, oz)
        return abs(line - theirs) <= _WALL_TOL and ox - _WALL_TOL <= at <= ox + ow + _WALL_TOL
    line, theirs = (x, ox + ow) if edge == "W" else (x + w, ox)
    return abs(line - theirs) <= _WALL_TOL and oz - _WALL_TOL <= at <= oz + od + _WALL_TOL


def _door_at(rect, door):
    """(edge, plan coordinate of the door's centre along its wall) or None."""
    edge, c = door.get("edge"), door.get("offset")
    if edge not in ("N", "S", "E", "W") or not isinstance(c, (int, float)) or not math.isfinite(c):
        return None
    return edge, (rect[0] if edge in ("N", "S") else rect[1]) + float(c)


def lift_behind(rooms, room, door):
    """The lift room across one of the stair room's doors, or None."""
    rect, at = _rect(room), _door_at(_rect(room) or [0, 0, 0, 0], door) if isinstance(door, dict) else None
    if rect is None or at is None:
        return None
    return next((o for o in rooms if o is not room and str(o.get("role") or "").lower() in LIFT_ROLES
                 and _across(rect, at[0], at[1], o)), None)


def _lifts_into(rooms, room):
    """The lift rooms with a door into the stair room ``room``: a door of the stair room
    onto a lift, or a lift's door onto the stair room (drawn on either side)."""
    found = [lift_behind(rooms, room, door) for door in room.get("doors") or [] if isinstance(door, dict)]
    for lift in rooms:
        if lift is room or str(lift.get("role") or "").lower() not in LIFT_ROLES:
            continue
        for door in lift.get("doors") or []:
            at = _door_at(_rect(lift), door) if isinstance(door, dict) else None
            if at and _across(_rect(lift), at[0], at[1], room):
                found.append(lift)
    out = []
    for lift in found:
        if lift is not None and all(lift is not seen for seen in out):
            out.append(lift)
    return out


def _lift_finding(level, room, lifts, served):
    """LIFT_OPENS_INTO_STAIR (FB-13, D1-29): a lift door into the stair room of a stair
    several dwellings share, or of a building that is not a dwelling. A note while the
    rule (acs_drafting_standards.LIFT_DOOR_INTO_STAIR) is unverified; it blocks once
    verified."""
    import acs_drafting_standards as STD
    verified = STD.LIFT_DOOR_INTO_STAIR.get("verified") is True
    names = "، و".join("«%s»" % str(l.get("name") or l.get("id")).strip()[:40] for l in lifts)
    who = "والدرج يخدم أكثر من مسكن" if served == "shared" else "والدرج مخرج مبنى غير سكني"
    message = ("باب المصعد %s يفتح داخل %s، %s. %s: يفتح المصعد على بهو الدور أو الممر المشترك، لا داخل "
               "غرفة الدرج، فيبقى الدرج طريق خروج لا ممرًا إلى المصعد."
               % (names, _room_words(room, level), who, "المطلوب" if verified else "القيمة التخطيطية"))
    return {"code": "LIFT_OPENS_INTO_STAIR", "severity": "error" if verified else "advisory",
            "room_ref": [level.get("template"), room.get("id")], "served": served or "not_dwelling",
            "lift_refs": [[level.get("template"), l.get("id")] for l in lifts], "verified": verified,
            "message": message if verified else message + " " + PLANNING_NOTE}


def stair_review(building, transcription=False):
    """(blocking issues, advisory notes) for the review: the stair drawn in each
    stair room against the code minimum (risers, treads, flight width, half
    landing), its floor landing, and the doors onto it; then the room notes of
    stair_advisories for what is not already a blocking finding."""
    import acs_drafting_standards as STD
    try:
        from acs_plan_drafting import drawn_room_stairs
        drawn = drawn_room_stairs(building)
    except Exception:
        return [], stair_advisories(building)
    kind = "dwelling" if STD.residential_type((building.get("meta") or {}).get("type", "residential")) else "general"
    code = STD.STAIR[kind]
    rmax, tmin = code["riser_max_m"]["value"], code["tread_min_m"]["value"]
    # The smallest legal flight: 0.914 m (36 in) in a dwelling and for fewer than 50
    # occupants elsewhere; 1.118 m beyond that is the room note STAIR_FIT tells.
    wmin = code.get("width_min_small_m", code["width_min_m"])["value"]
    wdraw = code["width_min_m"]["value"]      # the narrowest flight the drafting draws (_room_stair)
    blocking, sized, doors, valued, wide = [], set(), set(), [], set()
    for level, room, item, reason in drawn:
        if not isinstance(room, dict):
            continue
        ref = [level.get("template"), room.get("id")]
        core = room.get("core_id") or tuple(_rect(room) or ref)   # one core on several storeys: once
        words = _room_words(room, level)
        if item is None:
            if core not in sized:
                sized.add(core)
                rect = _rect(room) or [0, 0, 0, 0]
                wall = _wall_t(building)
                length, span = max(rect[2], rect[3]) - wall, min(rect[2], rect[3]) - wall
                rise = float(building.get("floor_height") or 3.2)
                need_len, need_span = _needed(room, set(), None, rise, span, rmax, tmin, wmin, wdraw)
                blocking.append(_short_finding(ref, words, length, span, need_len, need_span,
                                               ["لا يُرسم فيها درج بقلبتين أصلًا"]))
            continue
        if item["role"] == "none":
            # No other storey of the model continues this stair room: the stair is
            # drawn at the storey height but joins nothing the model holds (a
            # single-storey plan's stair to a roof it does not draw). Its room
            # notes (STAIR_FIT) stay notes.
            continue
        frame = item["frame"]
        served = stair_served(building, room)
        if served and core not in wide:
            found = _main_width(level, room, item, served)
            if found:
                wide.add(core)
                valued.append(found)
        storey = _storey_rooms(building, level)
        lifts = _lifts_into(storey, room)
        if lifts and served != "villa":
            valued.append(_lift_finding(level, room, lifts, served))
        fw, tread, riser = item["flight_width_m"], item["tread_m"], item["riser_m"]
        a0, mid, length, span = frame["a0"], frame["mid"], frame["length"], frame["span"]
        if core not in sized:
            short = []
            if riser > rmax + 1e-4:
                short.append("ارتفاع الدرجة %.1f سم والحد الأقصى %.1f سم" % (riser * 100, rmax * 100))
            if tread < tmin - 1e-4:
                short.append("عمق الدرجة %s والحد الأدنى %s" % (_m(tread), _m(tmin)))
            if fw < wmin - 1e-4:
                short.append("عرض القلبة %s والحد الأدنى %s" % (_m(fw), _m(wmin)))
            if mid < min(fw, HALF_LANDING_CAP_M) - 1e-3:
                short.append("بسطة منتصف الدرج %s وتحتاج %s" % (_m(mid), _m(min(fw, HALF_LANDING_CAP_M))))
            if a0 < FLOOR_LANDING_MIN_M - DRAFT_TOL_M:
                short.append("بسطة الدور عند أول الدرج %s والحد الأدنى %s" % (_m(max(a0, 0.0)), _m(FLOOR_LANDING_MIN_M)))
            if short:
                sized.add(core)
                need_len, need_span = _needed(room, set(item.get("stated") or []), item, item["rise_m"], span,
                                              rmax, tmin, wmin, wdraw)
                blocking.append(_short_finding(ref, words, length, span, need_len, need_span, short))
        key = tuple(ref)
        if key in doors:
            continue
        for door, side, u0, u1 in _door_frames(room, frame):
            onto = _door_onto(side, u0, u1, item["role"], frame)
            if onto:
                doors.add(key)
                lift = lift_behind(storey, room, door)
                found = {"code": "STAIR_DOOR_ON_FLIGHT", "severity": "error", "room_ref": ref,
                         "message": "باب %s يفتح على %s لا على بسطة الدور؛ انقل الباب إلى جهة بسطة الدور عند أول الدرج."
                         % (words, onto)}
                if lift is not None:
                    # The door is the lift's (FB-13, D1-29): the rider steps out onto the stair.
                    found["lift_ref"] = [level.get("template"), lift.get("id")]
                    found["message"] = ("باب المصعد «%s» يفتح داخل %s على %s لا على بسطة الدور؛ افتح المصعد على "
                                        "بهو الدور أو الممر المشترك، أو انقل بابه إلى جهة بسطة الدور عند أول الدرج."
                                        % (str(lift.get("name") or lift.get("id")).strip()[:40], words, onto))
                blocking.append(found)
                break
    blocking += _discontinuous(drawn)
    # The room notes of a core already found short are that finding's words.
    skip = [[lv.get("template"), r.get("id")] for lv, r, _, _ in drawn
            if isinstance(r, dict) and (r.get("core_id") or tuple(_rect(r) or ())) in sized]
    notes = stair_advisories(building, skip=skip)
    later = _later_rule()
    # A main stair width or a lift door the rule verifies blocks; on the owner's drawing
    # and on a version he approved it is told. Unverified, each is a planning note.
    blocking += [w for w in valued if w["severity"] == "error" and not (transcription or later)]
    notes += [dict(w, severity="advisory") for w in valued if w["severity"] != "error" or transcription or later]
    told = ("STAIR_DOOR_ON_FLIGHT", "STAIR_FLIGHT_DISCONTINUOUS") if transcription else \
        ("STAIR_FLIGHT_DISCONTINUOUS",) if later else ()
    if told:
        # ACS draws the stair in a room read from the owner's file; which way his
        # stair runs is his drawing's, so a door onto ACS's flights, or floor landings
        # at opposite ends, are told there. A version the owner approved never turns
        # failing for the continuity rule FB-12 added: it is told there too.
        moved = [i for i in blocking if i["code"] in told]
        blocking = [i for i in blocking if i["code"] not in told]
        notes = [dict(i, severity="advisory", message="تنبيه درج: " + i["message"]) for i in moved] + notes
    return blocking[:16], notes
