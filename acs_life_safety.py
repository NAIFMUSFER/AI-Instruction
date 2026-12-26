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
  stairs. Basements and roofs are not counted as storeys above grade. One
  dwelling (a villa or house: one flat at most on each storey) may keep one
  stair (1006.3.2 item 4, R-3).
- Exit separation (1007.1.1): two stairs' doors at least 1/3 of the storey's
  diagonal apart (sprinklered building assumed; 1/2 without sprinklers).
- Stair fit: the stair room holds a U-stair for the floor height (risers at
  most 196 mm residential / 178 mm other, treads at least 254 / 279 mm, flights
  at least 0.914 / 1.118 m wide, one intermediate landing).
- Room exits (1006.2.1): a non-residential room with more than 49 occupants
  (assembly or retail roles at 2.79 m2 per person net) needs two doors.
- Dead ends (1020.4, readiness FB-10): a common corridor's run beyond its last
  way out, on a storey above the ground that needs two exits, longer than
  6.1 m (dead_ends; advisory: the limit depends on sprinklers and use).

RULES says where each exit rule's value comes from and whether it may block
(blocks(code): cited or verified; readiness FB-10, D1-21); note_ar(code) is the
sentence a finding of it ends with in the review.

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
These three take their verdict and closing sentence from RULES, as the exit rules do.
"""
from __future__ import annotations

import math
import re

from acs_geometry_contract import OUTSIDE_FACE_ROLES, core_room, lift_room, stair_room
from acs_api_errors import people
from acs_storey_names import floor_name, floors_text, said_name, street_index

NOT_OCCUPIED = ("shaft", "roof_deck", "void", "duct")          # beside the stairs and the lifts
CROWD_ROLES = ("showroom", "shop", "retail", "hall", "assembly", "majlis_hall", "waiting", "prayer",
               "mosque", "classroom", "restaurant", "cafe", "auditorium", "multipurpose")


# A store's or a factory's own: its «assembly» and «production_hall» are where its people work.
CROWD_AT_WORK = tuple(w for w in CROWD_ROLES if w not in ("hall", "assembly"))


def gathers(role, industrial=False):
    """A room people gather in (CROWD_ROLES, within the role's words). «workshop» holds
    «shop» and is a place of work, not a shop (audit of 25 Dec 2026); a shop's store
    («shop_storage») holds goods, and its few people are the shop's. ``industrial``: the
    room stands in a store or a factory, whose assembly line is no assembly hall."""
    role = str(role or "").lower().replace("workshop", "")
    return "storage" not in role and any(word in role for word in (CROWD_AT_WORK if industrial else CROWD_ROLES))


# Whole words of the building type (review 2026-12-01 #4): «warehouse» contains
# «house», so a warehouse was checked against the dwelling stair limits.
RESIDENTIAL = frozenset({"residential", "residence", "residences", "villa", "villas", "apartment", "apartments",
                         "flat", "flats", "house", "houses", "townhouse", "townhouses", "home", "homes",
                         "dwelling", "dwellings", "سكني", "سكنية", "فيلا", "شقة", "شقق", "عمارة", "منزل", "بيت"})
SPRINKLER_FRACTION = 1.0 / 3.0
RESIDENTIAL_TWO_STAIRS_FROM = 3     # storey index: the fourth storey above grade and higher
PERSON_M2 = 9.3                     # business, gross (IBC 2015 Table 1004.1.2)
SINGLE_EXIT_MAX = 49                # people a storey may have with one exit (Table 1006.3.2)
CROWD_PERSON_M2 = 2.79              # a room people gather in (gathers): the count ROOM_EXITS holds


# ── where each exit rule's value comes from (readiness FB-10, D1-21) ─────────
# The GM's decision (2026-12): a rule whose value the repository cites to a
# clause may block approval; a value a licensed engineer has not yet compared
# with the Saudi text (D1-21: none yet) is still checked, and where it is not
# cited, or depends on what the plan does not state, its finding is advisory.
# Each row: what the check holds ("value"), the clause the repository cites
# ("source": the IBC 2015, the base code of SBC 201-2018) or, for a value it
# does not cite, the clause it is meant for ("intended_source"); "cited";
# "verified" (by a licensed engineer against the Saudi text); "held", why
# a cited value still does not block; and "fact" for a rule with no value to
# confirm (a drawn stair whose flights do not meet cannot be walked). blocks(code)
# is verified, a fact, or cited and not held: setting "verified" to True is the
# one change that makes an advisory rule block. note_ar(code) is the sentence a finding ends with: for
# a blocking rule, that its value comes from the international code the Saudi
# code is built on and is not yet matched with the Saudi text; for an advisory
# one, that it is ACS's planning note, never that the Saudi code requires it.
# warehouse_planning, acs_type_review and stair_review read this table; the
# review's tests hold the type rule file (acs_type_review.json) to it. The
# stair and lift rows (readiness FB-12, FB-13) take their values from
# acs_drafting_standards (MAIN_STAIR_WIDTH_MIN_M, LIFT_DOOR_INTO_STAIR).
RULES = {
    "EXIT_COUNT": {
        "value": "two separate stairs on every storey of flats from the fourth above grade (one villa or "
                 "house excepted), and on any other storey of more than 49 people at 9.3 m2 gross each; a "
                 "stair to every storey above the ground (unambiguous: a storey no stair reaches has no exit)",
        "source": "IBC 2015 1006.3.1, 1006.3.2 (item 4: R-3) and Table 1006.3.2 (as adopted by SBC 201-2018)",
        "cited": True, "verified": False},
    "EXIT_SEPARATION": {
        "value": "the two stairs' doors at least 1/3 of the storey's diagonal apart (sprinklers assumed; "
                 "1/2 without them: the lenient value, so it never asks more than the clause)",
        "source": "IBC 2015 1007.1.1 and its exception 2 (as adopted by SBC 201-2018)",
        "cited": True, "verified": False},
    "EGRESS_DEAD_END": {
        "value": "6.1 m of a common corridor beyond its last way out, on a storey above the ground that needs "
                 "two exits",
        "source": "IBC 2015 1020.4 (20 ft; 50 ft in a sprinklered building of most uses)",
        "cited": True, "verified": False,
        "held": "the limit depends on sprinklers and the building's use, which a plan does not state"},
    "WAREHOUSE_EGRESS_DISTANCE": {
        "value": "76 m walked to the nearest personnel exit; 122 m in a building of one storey whose walls "
                 "are at least 7.3 m high (between the two: told). Sprinklers assumed in both.",
        "source": "IBC 2015 Table 1017.2 (S-1, sprinklered: 250 ft) and 1017.2.2 (400 ft)",
        "cited": True, "verified": False},
    "WAREHOUSE_EXITS_SHORT": {
        "value": "people at 46.5 m2 gross in storage and 9.3 m2 in offices and production halls; one exit up to "
                 "49 people, two up to 500, three up to 1000, four above. A shortage found only by counting "
                 "production halls (their figure is still to be confirmed) or rooms read under another word is told",
        "source": "IBC 2015 Table 1004.1.2 and Table 1006.3.1 (Table 1006.3.2(2) may allow fewer people on "
                  "one exit for storage: for the engineer, D1-21)",
        "cited": True, "verified": False},
    "WAREHOUSE_NO_PERSONNEL_EXIT": {
        "value": "a personnel door from the ground storey to the outside; a dock or vehicle door is not one",
        "source": "IBC 2015 1006.3 (every storey has an exit) and 1010.1.2 (egress doors are side-hinged)",
        "cited": True, "verified": False},
    "WAREHOUSE_HALL_NO_EXIT": {
        "value": "the hall has a personnel exit on its own outside wall",
        "intended_source": "none: IBC 2015 1016.2 lets the way out pass through an accessory room; the walk "
                           "is WAREHOUSE_EGRESS_DISTANCE",
        "cited": False, "verified": False},
    "STAIR_MAIN_WIDTH": {
        "value": "clear width of the main stair and its landings: 0.9 m in one dwelling, 1.2 m for a stair "
                 "several dwellings share; every landing at least the flight's width",
        "source": "MoMAH residential building requirements, July 2024, clause 12-1-5 (2) (SBC 1101 for one "
                  "dwelling, SBC 201 for flats)",
        "cited": True, "verified": False,
        "held": "read from ACS's extraction of the requirements, not the official file"},
    "STAIR_FLIGHT_DISCONTINUOUS": {
        "value": "the floor landing of one stair at the same end on the storeys it joins, so the flight that "
                 "leaves one storey arrives on the next one's floor landing",
        "intended_source": "none: a drawing fact with no value to confirm (the stair cannot be walked)",
        "cited": False, "verified": False, "fact": True},
    "LIFT_OPENS_INTO_STAIR": {
        "value": "no lift door into the stair room of a stair several dwellings share, or of a building that "
                 "is not a dwelling",
        "source": "IBC 2015 1023.4 (openings of an interior exit stairway)",
        "intended_source": "SBC 201 section 1023 (acs_sources.json SBC201-TOC-1023)",
        "cited": True, "verified": False,
        "held": "ACS holds the Saudi section 1023 as a locator only, without its text"},
}
CITED_AR = ("القاعدة وقيمتها من كود البناء الدولي الذي بُني عليه كود البناء السعودي، "
            "ولم يراجعها مكتب هندسي مرخّص بعد على النص السعودي.")
PLANNING_AR = "ملاحظة تخطيطية من ACS تنتظر مراجعتها على كود البناء السعودي، وليست بندًا فيه."


def blocks(code):
    """True when the rule ``code`` may block approval (RULES)."""
    row = RULES.get(code) or {}
    return bool(row.get("verified") or row.get("fact") or (row.get("cited") and not row.get("held")))


def note_ar(code):
    """The sentence a finding of ``code`` ends with ("" for a rule outside RULES,
    verified, or a fact with no value to confirm)."""
    row = RULES.get(code)
    if row is None or row.get("verified") or row.get("fact"):
        return ""
    return CITED_AR if blocks(code) else PLANNING_AR


def _ended(message, code):
    """``message`` with the sentence note_ar(code) after it, when there is one."""
    note = note_ar(code)
    return message + " " + note if note else message


def _people_on(building, rooms):
    """(people on one storey, how they are counted): its rooms at PERSON_M2 each. A store's or a factory's
    are warehouse_planning's count, the goods and the work apart."""
    import warehouse_planning as WP
    if WP.is_warehouse(building):
        return WP.occupant_load(rooms), "شخص لكل %g م² في التخزين، ولكل %g م² في المكاتب والإنتاج" % (
            WP.STORAGE_M2_PER_PERSON, WP.OFFICE_M2_PER_PERSON)
    return sum(_rect(r)[2] * _rect(r)[3] for r in rooms) / PERSON_M2, "شخص لكل %g م²" % PERSON_M2


def exits_needed(index, people, residential, single=False):
    """Exits (stairs) one storey needs: two on a storey of flats from the fourth
    above grade, and on any other storey of more than 49 people; else one. One
    dwelling (``single``: a villa or house) may have one exit on every storey
    (IBC 2015 1006.3.2 item 4, R-3)."""
    if single:
        return 1
    if residential:
        return 2 if index >= RESIDENTIAL_TWO_STAIRS_FROM else 1
    return 2 if people > SINGLE_EXIT_MAX else 1


def second_stair_needed(level_count):
    """True when a building of flats of ``level_count`` storeys (the ground counted)
    needs a second stair on its upper storeys (EXIT_COUNT): the quick generator
    plans one and the designer is asked for one."""
    return type(level_count) is int and level_count > RESIDENTIAL_TWO_STAIRS_FROM


def short_of_stairs(building, residential, single=False, storeys=None):
    """{storey above the street: (stairs drawn, stairs needed)} of the storeys above grade with
    fewer stairs than exits_needed asks: what check blocks as EXIT_COUNT, and what the quick
    generator asks its layout repair for. ``storeys``: _storeys, when at hand."""
    out = {}
    for index, _, rooms in _storeys(building) if storeys is None else storeys:
        count, _ = _people_on(building, [r for r in rooms if _occupied(r)])
        drawn, need = sum(1 for r in rooms if stair_room(r)), exits_needed(index, count, residential, single)
        if index >= 1 and drawn < need:
            out[index] = (drawn, need)
    return out


# The quick generator's planner prompt and the plan's stated assumption for that second stair.
SECOND_STAIR_PROMPT = ("درج ثانٍ منفصل role=stairs وcore_id=stairs_core_2 بالمستطيل نفسه في كل الأدوار من الأرضي إلى "
                       "الأعلى، بمقاس الدرج الأول، في الطرف المقابل من الدور: بين بابي الدرجين ثلث قطر الدور على الأقل، "
                       "ويصل إليه الممر المشترك أو بسطة الدرج من كل شقة دون المرور بشقة أخرى، ويفتح في الأرضي على الخارج "
                       "أو على بهو المدخل، ويبقى المصعد، إن كان في المبنى، بجوار الدرج الأول. عمارة الشقق من أربعة أدوار فأكثر "
                       "(شاملة الأرضي) تحتاج مخرجين في كل دور من الرابع.")
SECOND_STAIR_NOTE = ("درج ثانٍ منفصل للهروب في كل الأدوار: عمارة الشقق من أربعة أدوار فأكثر (شاملة الأرضي) تحتاج درجين "
                     "منفصلين متباعدين، وهي قاعدة من كود البناء الدولي الذي بُني عليه كود البناء السعودي، لم يراجعها مكتب "
                     "هندسي مرخّص بعد على النص السعودي.")
SINGLE_DWELLING_WORDS = frozenset({"villa", "house", "home", "townhouse", "duplex", "فيلا", "منزل", "بيت", "دوبلكس"})
_MANY_DWELLING_WORDS = frozenset({"guest", "apartment", "apartments", "flat", "flats", "residential", "residences",
                                  "عمارة", "شقة", "شقق", "سكنية"})


def _single_dwelling(building):
    """One dwelling: its type names a villa or a house, and no storey holds two flats."""
    kind = str(((building.get("meta") or {}).get("type")) or building.get("type") or "").lower()
    words = set(re.findall(r"[^\W\d_]+", kind))
    if not words & SINGLE_DWELLING_WORDS or words & _MANY_DWELLING_WORDS:
        return False
    return all(len({r.get("unit_id") for r in rooms if r.get("unit_id")}) <= 1 for _, _, rooms in _storeys(building))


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


EXIT_TO = ("corridor", "lobby", "stair", "hall", "entrance", "foyer", "circulation")


def _behind(room, door, rooms):
    """The room on the other side of ``door`` (a door the plan gives no "to" or
    "pair", as ACS's own plans draw them), or None when no room of the storey is
    there. B7 (2026-12-10): a mosque hall with doors on its north and
    west facades was told «فيها باب واحد»; those doors were read as leading nowhere."""
    rect = _rect(room)
    c = door.get("offset")
    c = float(c) if isinstance(c, (int, float)) and math.isfinite(c) else 0.0
    if rect is None:
        return None
    x, z, w, d = rect
    step = 0.05
    p = {"N": (x + c, z - step), "S": (x + c, z + d + step), "W": (x - step, z + c),
         "E": (x + w + step, z + c)}.get(door.get("edge"))
    if p is None:
        return None
    for other in rooms:
        r = _rect(other)
        if other is not room and r and r[0] - 1e-6 <= p[0] <= r[0] + r[2] + 1e-6 \
                and r[1] - 1e-6 <= p[1] <= r[1] + r[3] + 1e-6:
            return other
    return None


def shut_space(space, rooms, hall=None):
    """Why nobody leaves by a space outside that a door opens into, as the sheets draw it: "closed", a
    wall on every side and no opening in it but the doors of the rooms beside it (of ``hall`` alone,
    where given: by another room's door people may go on); "gate", a wall on every side and a gate a
    person passes, under a roof (an open yard with a gate is a way out). None where neither is sure:
    the space is then not named."""
    from acs_geometry_contract import open_air
    from acs_residential_access import OPPOSITE, PORCH_ROLES, _entered, _walked_into, exterior_runs, open_side
    outside = lambda room: open_air(room) or str(room.get("role") or "").strip().lower() in PORCH_ROLES
    indoor = [r for r in rooms if r is not space and not outside(r)]
    if any(open_side(space, side) and exterior_runs(space, indoor, side, True) for side in OPPOSITE):
        return None
    if _entered(space, rooms, _walked_into(rooms)):
        return "gate"
    for door in space.get("doors") or []:
        if isinstance(door, dict) and door.get("kind") != "window":
            beyond = _behind(space, door, rooms)
            if beyond is None or outside(beyond) or hall is not None and beyond is not hall:
                return None
    return "closed"


def _exit_doors(room, roles, rooms, ways_out):
    """(doors that lead out (outside, a corridor, lobby or stair), doors nobody
    leaves by, the canopies, porches and yards doors open into that have no way
    out). A door into a store room or a WC is none: a showroom's three doors were
    one exit (audit ENG-02).
    ``ways_out``: the storey's doors to the outside (acs_residential_access.
    exit_doors), those of a bay or a cut corner among them; a door for cars or one
    too narrow for a person leads nobody out, whatever is behind it."""
    from acs_geometry_contract import open_air
    from acs_residential_access import PASSAGE_MIN_M, PORCH_ROLES, vehicle_door
    outside = {id(door) for _, door in ways_out}
    count, shut, closed = sum(owner is room for owner, _ in ways_out), 0, []
    for door in room.get("doors") or []:
        if not isinstance(door, dict) or door.get("kind") == "window" or id(door) in outside:
            continue
        width = door.get("width", door.get("w"))
        if vehicle_door(door) or isinstance(width, (int, float)) and width < PASSAGE_MIN_M - 1e-6:
            shut += 1
            continue
        target = str(door.get("to") or "")
        if not target and isinstance(door.get("pair"), str):
            target = roles.get(door["pair"].split("/", 1)[0], "")
        elif not target and "to" not in door and rooms:
            target = str((_behind(room, door, rooms) or {}).get("role") or "")
        else:
            target = roles.get(target, target)
        if any(k in target for k in EXIT_TO):
            count += 1
            continue
        beyond = _behind(room, door, rooms)
        if beyond and (open_air(beyond) or str(beyond.get("role") or "").strip().lower() in PORCH_ROLES):
            closed.append(beyond)
    return count, shut, closed


def _residential(building):
    kind = str(((building.get("meta") or {}).get("type")) or building.get("type") or "").lower()
    return any(word in RESIDENTIAL for word in re.findall(r"[^\W\d_]+", kind))


def _storeys(building, under=False):
    """[(index, level, rooms)] of the occupied storeys above grade, in order: ``index`` counts from the
    one entered from the street (acs_residential_access.street_storey), so that a plan numbered from its
    basement up has no storey more than it has. A note names the storey by its ``level``. ``under``: with
    the storeys under the street, whose ``index`` is negative."""
    from acs_residential_access import street_storey
    floors = building.get("floors") or {}
    out = []
    levels = [level for level in building.get("levels") or []
              if isinstance(level, dict) and level.get("kind") != "roof" and isinstance(level.get("index"), int)]
    street = street_storey(building) or 0
    for level in levels:
        index = level["index"] - street
        if not under and (level.get("kind") == "basement" or index < 0):
            continue
        rooms = (floors.get(level.get("template")) or {}).get("rooms") or []
        out.append((index, level, [r for r in rooms if _rect(r)]))
    return sorted(out, key=lambda s: s[0])


def _level_id(level):
    return level.get("id") or level.get("template")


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


def _as_drawn(building):
    """The plan with every door in both of the rooms it joins (acs_residential_access.as_drawn):
    an exit or a passage is the same whichever of its two rooms the door is written in."""
    try:
        from acs_residential_access import as_drawn
        return as_drawn(building)
    except Exception:             # a plan the geometry check refuses is read as it is written
        return building


def _stopping_stairs(building, storeys):
    """[(stair room, the storey it starts from, the storeys it serves)]: the stairs above the street
    storey that do not go down to it, on ``storeys`` (_storeys, in order). One that stands over another
    stair, or starts on a storey with its own door outside, does."""
    from acs_core_align import cores
    from acs_residential_access import exit_doors
    runs = {}
    for row in cores(building):
        if row["kind"] == "stairs":
            runs.setdefault(row["core"], []).extend((at, r) for at, (_, _, rooms) in enumerate(storeys)
                                                    for r in rooms if r is row["room"])
    out = []
    for run in filter(None, runs.values()):
        at, room = min(run, key=lambda r: r[0])
        if storeys[at][0] <= 0 or not at or exit_doors(storeys[at][2], street=False):
            continue
        x, z, w, d = _rect(room)
        if not any(stair_room(o) and _rect(o)[0] < x + w and x < _rect(o)[0] + _rect(o)[2]
                   and _rect(o)[1] < z + d and z < _rect(o)[1] + _rect(o)[3] for o in storeys[at - 1][2]):
            out.append((room, at, sorted({a for a, _ in run})))
    return out


def check(building, sprinklered=True):
    if not isinstance(building, dict):
        return []
    building = _as_drawn(building)
    residential = _residential(building)
    single = residential and _single_dwelling(building)
    floor_height = float(building.get("floor_height") or 3.2)
    wall_t = _wall_t(building)
    fraction = SPRINKLER_FRACTION if sprinklered else 0.5
    findings, told = [], {}
    storeys = _storeys(building)
    from acs_residential_access import exit_doors, street_storey
    street = floor_name(street_storey(building) or 0, building)

    def add(code, level, room, blocking, ar):
        findings.append({"code": code, "level": level, "room": room, "blocking": blocking, "ar": ar})

    short = short_of_stairs(building, residential, single, storeys)

    def tell(code, room, blocking, ar, **more):
        """One note for a fault several storeys share, naming them all where it says [floors]."""
        if (code, room, ar) not in told:
            add(code, level_id, room, blocking, ar)
            findings[-1].update(more)
            told[code, room, ar] = (findings[-1], [])
        told[code, room, ar][1].append(level["index"])

    # The count from the street decides how many stairs a storey needs, and nothing else: a hall of more than
    # 49 people with one door passed once its storey was said to be under the street (26 Dec 2026). A crowded
    # room is measured on every storey, and the stairs on every one but a basement (street_index).
    lowest = street_index([l for l in building.get("levels") or [] if isinstance(l, dict) and l.get("kind") != "roof"])
    for index, level, rooms in _storeys(building, under=True):
        level_id = _level_id(level)
        stairs = [r for r in rooms if stair_room(r)] if level["index"] >= lowest else []
        occupied = [r for r in rooms if _occupied(r)]
        if index in short:
            _, need = short[index]
            count, how = _people_on(building, occupied)
            why = ("الدور السكني الذي تحته ثلاثة أدوار أو أكثر يحتاج درجين منفصلين" if residential else
                   "دور بمساحة %.0f م² يُحسب فيه %s (%s)، وما زاد على 49 شخصًا يحتاج درجين منفصلين"
                   % (sum(_rect(r)[2] * _rect(r)[3] for r in occupied), people(math.ceil(count - 1e-6)), how))   # part of a person is a person
            # B7: a storey that needs one stair is not «above the third».
            tell("EXIT_COUNT", None, blocks("EXIT_COUNT"),
                 "[floors] %s. %s. أضف %s إلى %s ويصل إلى الخارج."
                 % ("بدرج واحد فقط" if stairs else "بلا درج", why,
                    "درجًا ثانيًا بعيدًا عن الأول، ينزل" if stairs else "درجين متباعدين، ينزل كل منهما", street)
                 if need == 2 else
                 "[floors] بلا درج، وكل دور فوق %s يحتاج درجًا واحدًا على الأقل. أضف درجًا ينزل إلى %s." % (street, street),
                 **({} if need == 2 else {"stairless": []}))      # the storeys with no stair at all, which the review tells once
        if len(stairs) >= 2:
            xs = [p for r in occupied for p in (_rect(r)[0], _rect(r)[0] + _rect(r)[2])]
            zs = [p for r in occupied for p in (_rect(r)[1], _rect(r)[1] + _rect(r)[3])]
            if xs and zs:
                diagonal = math.hypot(max(xs) - min(xs), max(zs) - min(zs))
                best = max(min(math.dist(a, b) for a in _door_points(s1) for b in _door_points(s2))
                           for i, s1 in enumerate(stairs) for s2 in stairs[i + 1:])
                if best < fraction * diagonal - 1e-6:
                    tell("EXIT_SEPARATION", None, blocks("EXIT_SEPARATION"),
                         "[floors]: الدرجان متقاربان، %.1f م بين بابيهما، والمطلوب %.1f م على الأقل (ثلث قطر الدور %.1f م، "
                         "بافتراض مرشات). أبعد أحد الدرجين، أو انقل بابه إلى الطرف الأبعد." % (best, fraction * diagonal, diagonal))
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
            from acs_geometry_contract import INDUSTRIAL_TYPES
            industrial = str((building.get("meta") or {}).get("type") or "").strip().lower() in INDUSTRIAL_TYPES
            roles = {r.get("id"): str(r.get("role") or "") for r in rooms}
            ways_out = drawn = None
            for room in occupied:
                role = str(room.get("role") or "")
                if not gathers(role, industrial):
                    continue
                if _rect(room)[2] * _rect(room)[3] / CROWD_PERSON_M2 <= SINGLE_EXIT_MAX:
                    continue
                if ways_out is None:
                    # A portico or an arcade whose walls are «none» has the building's outline round it on
                    # the sheets: a hall whose only two doors open into one was approved (26 Dec 2026).
                    from warehouse_planning import _outlined
                    drawn = [_outlined(r) for r in rooms]
                    ways_out = exit_doors(drawn, industrial, index <= 0)
                out, shut, closed = _exit_doors(room, roles, drawn, ways_out)
                if out < 2:
                    # The storey's note says how many people are counted on it; a second count of the
                    # same hall, by another table, read as an error (26 Dec 2026).
                    # A door drawn under a canopy with a wall on every side: the customer sees two doors
                    # on the plan, so the message names the space and says why one is not counted. On the
                    # street storey alone: no door of an upper storey leads outside.
                    why = [(r, shut_space(r, drawn, room)) for r in closed] if index == 0 else []
                    names, gated = (" و".join(dict.fromkeys("«%s»" % said_name(r) for r, how in why if how == kind))
                                    for kind in ("closed", "gate"))
                    tell("ROOM_EXITS", room.get("id"), True,
                         "«%s» في [floors] قاعة تتسع لأكثر من %d شخصًا وتحتاج بابين إلى الخارج أو إلى ممر، %s%s%s%s. %s%s%s."
                         % (said_name(room), SINGLE_EXIT_MAX,
                            "وفيها باب واحد منهما" if out == 1 else "ولا يؤدي أي من أبوابها إلى الخارج أو إلى ممر",
                            "، ولا يُحسب باب يفتح على %s لأن المساحة هناك مرسومة مغلقة من كل الجهات بلا فتحة يخرج منها أحد"
                            % names if names else "",
                            "، ولا يُحسب باب يفتح على %s لأن المساحة هناك تُعدّ مسقوفة وحولها جدران، فلا تُحسب بوابتها مخرجًا للقاعة"
                            % gated if gated else "",
                            "، ولا يُحسب باب السيارات ولا فتحة أضيق من نصف متر" if shut else "",
                            "افتح جانبًا من %s على الخارج، أو " % names if names and out + sum(h == "closed" for _, h in why) >= 2 else "",
                            "أضف بابًا ثانيًا بعيدًا عن الأول" if out == 1 else "أضف بابين متباعدين",
                            " على جدار خارجي للقاعة" if gated else ""))
    for note, on in told.values():
        note["ar"] = note["ar"].replace("[floors]", floors_text(on, building))
        if "stairless" in note:
            note["stairless"] = on
    stops = _stopping_stairs(building, storeys) if not single else ()
    for room, at, serves in stops:
        # Told where the stairs that do go down are fewer than two (of a home's storey, than it needs).
        if any(sum(stair_room(r) for r in storeys[s][2]) - sum(s in other for _, _, other in stops)
               < (exits_needed(storeys[s][0], 0, True) if residential else 2) for s in serves):
            add("EXIT_STAIR_STOPS", _level_id(storeys[at][1]), room.get("id"), False,
                "الدرج «%s» يبدأ من %s ولا ينزل إلى %s، فلا يخرج به أحد من المبنى ولا يُعد مخرج هروب. مدّه إلى %s وافتحه "
                "على الخارج أو على ممر يصل إلى باب خارجي، أو أضف درجًا آخر يصل إليه."
                % (said_name(room), floor_name(storeys[at][1]["index"], building), street, street))
    return findings + dead_ends(building, residential)


# ── dead-end corridors (readiness FB-10, D1-64) ──────────────────────────────
# A dead end is the part of a common corridor from which a person can walk one
# way only (IBC 2015 1020.4): beyond the last stair or onward passage it opens
# onto. The limit applies where a storey needs two exits; a storey with one exit
# has one way out everywhere, which EXIT_COUNT judges. It ran in two places: the
# typology packs (computed and never shown: it fired on a flat's own corridor,
# plan B7) and the plot rules (apartments with plot rules only). This one runs
# on every building type, on the storeys above the ground, whose exits are the
# stairs (on the ground storey the ways out are its outside doors, which a plan
# does not always tell from a window wall). It measures corridors outside the
# flats only: a dwelling whose flats are not marked (unit_id), or a single
# house, has none it can tell apart. Advisory (RULES "held"): the limit depends
# on sprinklers and the building's use.
DEAD_END_LIMIT_M = 6.1             # 20 ft (IBC 2015 1020.4), the value without sprinklers
DEAD_END_ROLES = ("corridor", "lobby", "landing", "hallway", "circulation")
WAY_ROLES = frozenset({"corridor", "lobby", "landing", "hallway", "circulation", "entrance", "foyer", "reception",
                       "residential_lobby", "women_entrance", "shoe_area"})


_OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}
_EPS = 1e-4
_SHARED_EDGE_MIN_M = 0.6           # a wall, not a corner touch (acs_validate.SHARED_EDGE_MIN)


def _occupied(room):
    """A room people stay in, counted in a storey's load: no stair, lift, shaft or roof deck."""
    return not core_room(room) and _role_of(room) not in NOT_OCCUPIED


def _role_of(room):
    return str(room.get("role") or "").strip().lower()


def _side(rect, side):
    """(line, lo, hi) of one side of a rect: N/S lines are z values, E/W lines x values."""
    x, z, w, d = rect
    return {"N": (z, x, x + w), "S": (z + d, x, x + w), "W": (x, z, z + d), "E": (x + w, z, z + d)}[side]


def _walled(room):
    walls = room.get("walls")
    if (isinstance(walls, str) and walls.lower() in ("none", "line")) or (isinstance(walls, list) and not walls):
        return False
    return _role_of(room) not in OUTSIDE_FACE_ROLES


def _side_doors(room, rect, side):
    _, origin, _ = _side(rect, side)
    out = []
    for door in room.get("doors") or []:
        if not isinstance(door, dict) or door.get("edge") != side:
            continue
        off, width = door.get("offset"), door.get("width")
        if all(isinstance(v, (int, float)) and math.isfinite(v) for v in (off, width)) and width > 0:
            out.append((origin + off - width / 2.0, origin + off + width / 2.0))
    return out


def _passages(rooms):
    """Passages between the rooms of one storey, {i: {j: plan point}}: a door on
    the wall two rooms share, an open (wall-less) side, or, in a plan with no
    doors yet, a shared wall of at least 0.6 m (as the typology packs' shared
    geometry reads it; this module keeps to the standard library)."""
    doors = any(isinstance(r.get("doors"), list) and r["doors"] for r in rooms)
    rects = [_rect(r) for r in rooms]
    links = {i: {} for i in range(len(rooms))}
    for i, a in enumerate(rooms):
        for j in range(i + 1, len(rooms)):
            b, ra, rb = rooms[j], rects[i], rects[j]
            if ra is None or rb is None:
                continue
            for side, other in _OPPOSITE.items():
                line, lo, hi = _side(ra, side)
                line2, lo2, hi2 = _side(rb, other)
                low, high = max(lo, lo2), min(hi, hi2)
                if abs(line - line2) > _EPS or high - low < (_EPS if doors else _SHARED_EDGE_MIN_M - _EPS):
                    continue
                along = None
                if not doors or not _walled(a) or not _walled(b):
                    along = (low + high) / 2.0
                else:
                    for p, q in _side_doors(a, ra, side) + _side_doors(b, rb, other):
                        if min(q, high) - max(p, low) > _EPS:
                            along = (max(p, low) + min(q, high)) / 2.0
                            break
                if along is not None:
                    point = (along, line) if side in ("N", "S") else (line, along)
                    links[i][j] = links[j][i] = point
                    break
    return links


def _dead_end_storeys(building, residential=None):
    """(residential, [(index, level, rooms)]) of the storeys the dead-end measure looks at."""
    residential = _residential(building) if residential is None else residential
    single = residential and _single_dwelling(building)
    storeys = _storeys(building)
    if residential and not any(r.get("unit_id") for _, _, rooms in storeys for r in rooms):
        return residential, []
    out = []
    for index, level, rooms in storeys:
        occupied = [r for r in rooms if _occupied(r)]
        if index >= 1 and exits_needed(index, _people_on(building, occupied)[0], residential, single) >= 2:
            out.append((index, level, rooms))
    return residential, out


def dead_ends_measured(building, residential=None):
    """True when dead_ends looked at a common corridor of this building: a storey
    above the ground that needs two exits has one (a review row reads checked then)."""
    if not isinstance(building, dict):
        return False
    _, storeys = _dead_end_storeys(building, residential)
    return any(not r.get("unit_id") and _role_of(r) in DEAD_END_ROLES for _, _, rooms in storeys for r in rooms)


def dead_ends(building, residential=None):
    """EGRESS_DEAD_END findings (advisory while RULES holds it): a common corridor
    whose run beyond its last way out (a stair, or a passage that leads on to
    another) is longer than DEAD_END_LIMIT_M and than 2.5 times its width, with
    rooms opening onto that run, on a storey above the ground that needs two
    exits. Once per corridor, named with the first storey it is on."""
    if not isinstance(building, dict):
        return []
    building = _as_drawn(building)
    out, seen = [], set()
    for _, level, rooms in _dead_end_storeys(building, residential)[1]:
        links = _passages(rooms)

        def leads_on(j, i):
            other = rooms[j]
            if other.get("unit_id"):
                return False
            return any(k != i and (stair_room(rooms[k]) or
                                   (_role_of(rooms[k]) in WAY_ROLES and not rooms[k].get("unit_id")))
                       for k in links[j])

        for i, room in enumerate(rooms):
            rect = _rect(room)
            if rect is None or room.get("unit_id") or _role_of(room) not in DEAD_END_ROLES:
                continue
            x, z, w, d = rect
            length, width = max(w, d), min(w, d)
            key = (room.get("id"), tuple(rect))
            if length < 2.5 * width - 1e-6 or key in seen:
                continue
            axis = 0 if w >= d else 1
            ways, doors = [], []
            for j, point in links[i].items():
                role = _role_of(rooms[j])
                if stair_room(rooms[j]) or (role in WAY_ROLES and leads_on(j, i)):
                    ways.append(point[axis])
                elif _occupied(rooms[j]):
                    doors.append(point[axis])
            if not ways:
                continue          # no way out at all: the review's reach and exit checks say it
            start, end = (x, x + w) if axis == 0 else (z, z + d)
            run, served = 0.0, False
            for edge, way in ((start, min(ways)), (end, max(ways))):
                gap = abs(way - edge)
                if gap > run and any(min(edge, way) - 1e-6 <= p <= max(edge, way) + 1e-6 for p in doors):
                    run, served = gap, True
            if not served or run <= DEAD_END_LIMIT_M + 1e-6 or run < 2.5 * width - 1e-6:
                continue
            seen.add(key)
            name = said_name(room)
            storey = floor_name(level["index"], building)
            out.append({"code": "EGRESS_DEAD_END", "level": _level_id(level), "room": room.get("id"),
                        "blocking": blocks("EGRESS_DEAD_END"),
                        "ar": "«%s» في %s ممر مسدود الطرف: يمتد نحو %.1f م بعد آخر مخرج منه (درج أو ممر يؤدي إلى "
                              "غيره) وتفتح عليه أبواب، والحد %.1f م في دور يلزمه مخرجان. اجعله يصل بين "
                              "مخرجين أو قصّره." % (name, storey, run, DEAD_END_LIMIT_M)})
    return out


def apartment_parking(units):
    """Stalls MOMAH requires for apartments (اشتراطات المباني السكنية 2024): 1.5 per flat."""
    return math.ceil(1.5 * max(0, int(units)))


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


def shut_stairs(building):
    """The stair rooms that nobody on their storey can walk into while another stair serves it
    (26 December 2026): the storey counts them as its second way out, and the review said nothing.
    Told, never blocking. A storey no stair opens onto, and a stair shut at the street, are
    findings of the access check already (acs_residential_access.issues)."""
    try:
        from acs_residential_access import shared
        building = _as_drawn(building)
        storeys = [l for l in building["levels"] if l.get("kind") != "roof"]
        street, out, seen = street_index(storeys), [], set()
        for level in storeys:
            template = level.get("template")
            rooms = _storey_rooms(building, level)
            stairs = [r for r in rooms if stair_room(r)]
            if level.get("index") == street or template in seen or len(stairs) < 2:
                continue
            seen.add(template)
            shut = [s for s in stairs if not any(shared(s, r, True) for r in rooms if r is not s)]
            if len(shut) == len(stairs):
                continue
            out += [{"code": "STAIR_SHUT", "severity": "advisory", "room_ref": [template, s.get("id")],
                     "message": "تنبيه درج: %s لا باب له على هذا الدور، فلا يصل إليه أحد من فراغاته ولا يصلح "
                                "مخرجًا ثانيًا له. أضف بابًا بينه وبين الممر أو الفراغ المجاور."
                                % _room_words(s, level, building)} for s in shut]
        return out[:16]
    except Exception:
        return []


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

def _m(value):
    return "%.2f م" % value


def _room_words(room, level, building):
    name = said_name(room)
    where = ("«%s»" % name) if re.search(r"درج|سلم", name) else ("غرفة الدرج «%s»" % name)
    return "%s في %s" % (where, floor_name(level.get("index"), building))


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
        if frame.get("turned"):          # an explicit stair climbs on the other side along x
            side = "v1" if side == "v0" else "v0"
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
            "message": "%s (صافيها %.2f×%.2f م) %s: %s. %s"
                       % (words, length, span,
                          "لا تتسع لدرج بقلبتين وبسطة دور بالمقاسات التي تفحصها مراجعتنا" if needs else
                          "درجها المرسوم أصغر من المقاسات التي تفحصها مراجعتنا", "، و".join(short), advice)}


def _two(value, limit):
    """A size and its limit in words, to the millimetre where the centimetre hides the difference."""
    pair = (_m(value), _m(limit))
    return pair if pair[0] != pair[1] else ("%.3f م" % value, "%.3f م" % limit)


def _short_parts(item, rmax, tmin, wmin):
    """What the stair drawn in a stair room falls short of, in Arabic: its risers, treads,
    flight width, half landing and floor landing against the values this review checks."""
    fw, tread, riser = item["flight_width_m"], item["tread_m"], item["riser_m"]
    a0, mid = item["frame"]["a0"], item["frame"]["mid"]
    short = []
    if riser > rmax + 1e-4:
        short.append("ارتفاع الدرجة %.1f سم والحد الأقصى %.1f سم" % (riser * 100, rmax * 100))
    if tread < tmin - 1e-4:
        short.append("عمق الدرجة %s والحد الأدنى %s" % _two(tread, tmin))
    if fw < wmin - 1e-4:
        short.append("عرض القلبة %s والحد الأدنى %s" % _two(fw, wmin))
    if mid < min(fw, HALF_LANDING_CAP_M) - 1e-3:
        short.append("بسطة منتصف الدرج %s وتحتاج %s" % (_m(mid), _m(min(fw, HALF_LANDING_CAP_M))))
    if a0 < FLOOR_LANDING_MIN_M - DRAFT_TOL_M:
        short.append("بسطة الدور عند أول الدرج %s والحد الأدنى %s" % (_m(max(a0, 0.0)), _m(FLOOR_LANDING_MIN_M)))
    return short


def _up(value):
    """A least size to the centimetre, never under what the check holds: 4.304 -> 4.31, 0.914 -> 0.92."""
    return math.ceil(value * 100 - 1e-6) / 100


def stair_size(height, served=None):
    """(clear length, clear width, flight, floor landing, tread, riser) of the two-flight stair room
    the review passes at a storey ``height``. ``served`` None: the code minimum of a home. "villa" or
    "shared": the main stair of one home, or of several, with the width the review notes on top
    (MAIN_STAIR_WIDTH_MIN_M: each landing at least the flight). "general": a building of another use."""
    import acs_drafting_standards as STD
    code = STD.STAIR["general" if served == "general" else "dwelling"]
    rmax, tmin = code["riser_max_m"]["value"], code["tread_min_m"]["value"]
    flight, landing = code["width_min_m"]["value"], FLOOR_LANDING_MIN_M
    if served in STD.MAIN_STAIR_WIDTH_MIN_M:
        flight = landing = _up(max(flight, STD.MAIN_STAIR_WIDTH_MIN_M[served]["value"]))
    length, _ = _needed({}, set(), None, height, 0.0, rmax, tmin, flight, flight)
    return length + landing - FLOOR_LANDING_MIN_M, 2 * flight + STAIR_GAP, flight, landing, tmin, rmax


def stair_room_text(heights=(3.2, 3.6, 4.0), served=None, width_min=0.0):
    """One prompt line: the clear size a two-flight stair room needs (N9, live 2026-12-09:
    a villa's 3.80 m stair room left a 0.16 m floor landing at a 3.6 m storey height and
    the review refused the paid draft). The sizes stair_review asks, for the stair ``served``
    names (stair_size), each rounded up: 4.30 m was told for the 4.304 m a 4.0 m storey needs.
    ``width_min``: the width another check of the same building holds, when it is the larger."""
    rows = [(h, stair_size(h, served)) for h in heights]
    _, width, flight, landing, tread, riser = rows[0][1]
    return ("Stair room (role stairs, two flights of %.2f m and a half landing): clear width at least %.2f m and "
            "clear length at least %s (a %.2f m floor landing at the door, %.3f m treads, risers up to %.3f m); "
            "add the wall thickness to the rectangle." % (
                _up(flight), _up(max(width, width_min)),
                ", ".join("%.2f m for a %.1f m storey height" % (_up(row[0]), h) for h, row in rows), landing, tread, riser))


def _door_onto(side, u0, u1, role, frame):
    """What a door of the stair room opens onto when that is not floor: the
    flight rising from this floor (flight A, on its own side past its first
    riser), the flight descending from it (flight B, past its last riser), or
    the half landing at the far end (a storey height away from this floor: under
    it, headroom about 1.5 m; over it, the stair well), or the open well over the
    lower storey's flight A where no flight rises from this one (the top storey).
    None for a door onto the floor landing, or onto floor under a flight high overhead."""
    up, down = role in ("up", "both"), role in ("down", "both")
    a0, b0, landing, length = frame["a0"], frame["b0"], frame["landing"], frame["length"]

    def past(start):
        return u1 > start + DOOR_OVERLAP_M + 1e-6 and u0 < length - DOOR_OVERLAP_M

    if side == "far":
        return "بسطة منتصف الدرج"
    if side == "v0" and up and past(a0) or side == "v1" and down and past(b0):
        return "درجات القلبة" if u0 < landing - DOOR_OVERLAP_M else "بسطة منتصف الدرج"
    if side == "v0" and down and a0 - 1e-6 <= u0 < landing - DOOR_OVERLAP_M:
        return "فراغ الدرج فوق الدور الذي تحته"      # nothing of the doorway is on the floor landing
    if side in ("v0", "v1") and past(landing):
        return "بسطة منتصف الدرج"
    return None


# ── FB-12: the main stair's width and landings, and one stair through the storeys ──
SINGLE_TYPE_WORDS = frozenset({"villa", "villas", "house", "townhouse", "home", "dwelling", "فيلا", "منزل", "بيت"})
ENDS_AR = {"W": "الغربي", "E": "الشرقي", "N": "الشمالي", "S": "الجنوبي"}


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
    from acs_stairs import serves_several_dwellings
    if serves_several_dwellings(building, room):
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


def _main_width(level, room, item, served, words):
    """The STAIR_MAIN_WIDTH finding of one drawn stair, or None: its flight, floor
    landing and half landing against MAIN_STAIR_WIDTH_MIN_M, each landing at least
    the drawn flight. A note while its row in RULES does not block (unverified,
    D1-21); a blocking finding once it does."""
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
    blocking = blocks("STAIR_MAIN_WIDTH")
    what = "الدرج المشترك" if served == "shared" else "درج المسكن"
    who = "درج يخدم أكثر من مسكن" if served == "shared" else "درج يخدم مسكنًا واحدًا"
    message = ("%s (%s): %s. %s لعرض %s وبسطاته %s، ولا تقل كل بسطة عن عرض القلبة (%s)."
               % (words, who, "، و".join(short),
                  "الحد الأدنى" if blocking else "القيمة التخطيطية", what, _m(need), _m(fw)))
    return {"code": "STAIR_MAIN_WIDTH", "severity": "error" if blocking else "advisory",
            "room_ref": [level.get("template"), room.get("id")], "served": served,
            "need_m": need, "verified": RULES["STAIR_MAIN_WIDTH"]["verified"] is True,
            "message": _ended(message, "STAIR_MAIN_WIDTH")}


def _discontinuous(drawn, cores, building):
    """STAIR_FLIGHT_DISCONTINUOUS findings (FB-12, D1-30): two storeys one stair joins
    (acs_plan_drafting.stair_room_links) whose floor landings ACS draws at different
    ends of the stair room, or with the flights turned, so the flight that leaves one
    storey does not arrive on the other's floor landing. The finding names the
    storey whose end the core's other storeys do not share (the upper one on a tie),
    the one a door move mends (acs_residential_generation._stair_landing_moves). ``cores``:
    acs_core_align.core_ids of the building."""
    from collections import Counter
    runs = {}
    for level, room, item, _ in drawn:
        if item is None or not isinstance(room, dict) or item.get("role") == "none":
            continue
        ref = (level.get("template"), room.get("id"))
        runs.setdefault(cores.get(ref) or ref, []).append((level, room, item))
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
            lower, upper = (floor_name(row[0].get("index"), building) for row in (low, high))
            out.append({"code": "STAIR_FLIGHT_DISCONTINUOUS",
                        "severity": "error" if blocks("STAIR_FLIGHT_DISCONTINUOUS") else "advisory", "room_ref": ref,
                        "storeys": [low[0].get("index"), high[0].get("index")],
                        "message": "الدرج لا يتصل بين %s و%s: بسطة الدور في «%s» عند طرفها %s في %s وعند طرفها %s في %s، "
                                   "فلا تصل القلبة الصاعدة إلى بسطة الدور التي فوقها. اجعل باب غرفة الدرج في الدورين "
                                   "عند الطرف نفسه لتتصل القلبات."
                                   % (lower, upper, name,
                                      ENDS_AR.get(low[2]["frame"]["end"], ""), lower,
                                      ENDS_AR.get(high[2]["frame"]["end"], ""), upper)})
    return out


# ── FB-13: a lift that opens into the stair room ──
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
    return next((o for o in rooms if o is not room and lift_room(o)
                 and _across(rect, at[0], at[1], o)), None)


def _lifts_into(rooms, room):
    """The lift rooms with a door into the stair room ``room``: a door of the stair room
    onto a lift, or a lift's door onto the stair room (drawn on either side)."""
    found = [lift_behind(rooms, room, door) for door in room.get("doors") or [] if isinstance(door, dict)]
    for lift in rooms:
        if lift is room or not lift_room(lift):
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


def _lift_finding(level, room, lifts, served, words):
    """LIFT_OPENS_INTO_STAIR (FB-13, D1-29): a lift door into the stair room of a stair
    several dwellings share, or of a building that is not a dwelling. A note while its
    row in RULES does not block (unverified, D1-21); it blocks once it does."""
    blocking = blocks("LIFT_OPENS_INTO_STAIR")
    names = "، و".join("«%s»" % str(l.get("name") or l.get("id")).strip()[:40] for l in lifts)
    who = "والدرج يخدم أكثر من مسكن" if served == "shared" else "والدرج مخرج مبنى غير سكني"
    message = ("باب المصعد %s يفتح داخل %s، %s. %s: يفتح المصعد على بهو الدور أو الممر المشترك، لا داخل "
               "غرفة الدرج، فيبقى الدرج طريق خروج لا ممرًا إلى المصعد."
               % (names, words, who, "المطلوب" if blocking else "القيمة التخطيطية"))
    return {"code": "LIFT_OPENS_INTO_STAIR", "severity": "error" if blocking else "advisory",
            "room_ref": [level.get("template"), room.get("id")], "served": served or "not_dwelling",
            "lift_refs": [[level.get("template"), l.get("id")] for l in lifts],
            "verified": RULES["LIFT_OPENS_INTO_STAIR"]["verified"] is True,
            "message": _ended(message, "LIFT_OPENS_INTO_STAIR")}


def stair_review(building, transcription=False, notes_too=True):
    """(blocking issues, advisory notes) for the review: the stair drawn in each
    stair room against the code minimum (risers, treads, flight width, half
    landing), its floor landing, and the doors onto it; then the room notes of
    stair_advisories for what is not already a blocking finding. No note changes what
    blocks: a search that reads only the blocking issues leaves them out (``notes_too``)."""
    import acs_drafting_standards as STD
    try:
        from acs_plan_drafting import drawn_room_stairs
        drawn = drawn_room_stairs(building)
    except Exception:
        return [], stair_advisories(building) + shut_stairs(building) if notes_too else []
    from acs_core_align import core_ids
    cores = core_ids(building)
    kind = "dwelling" if STD.residential_type((building.get("meta") or {}).get("type", "residential")) else "general"
    code = STD.STAIR[kind]
    rmax, tmin = code["riser_max_m"]["value"], code["tread_min_m"]["value"]
    # The smallest legal flight: 0.914 m (36 in) in a dwelling and for fewer than 50
    # occupants elsewhere; 1.118 m beyond that is the room note STAIR_FIT tells.
    wmin = code.get("width_min_small_m", code["width_min_m"])["value"]
    wdraw = code["width_min_m"]["value"]      # the narrowest flight the drafting draws (_room_stair)
    blocking, sized, doors, valued, wide, unjoined, told_only = [], set(), set(), [], set(), [], set()
    for level, room, item, reason in drawn:
        if not isinstance(room, dict):
            continue
        ref = [level.get("template"), room.get("id")]
        core = cores.get(tuple(ref)) or tuple(ref)   # one core on several storeys: once
        words = _room_words(room, level, building)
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
            # single-storey plan's stair to a roof it does not draw). It is measured
            # as any other stair and told, never blocking (architect's audit
            # 2026-12-23: a villa's roof stair with a 0.09 m floor landing passed
            # in silence).
            short = _short_parts(item, rmax, tmin, wmin)
            if short and core not in sized:
                sized.add(core)
                need_len, need_span = _needed(room, set(item.get("stated") or []), item, item["rise_m"],
                                              item["frame"]["span"], rmax, tmin, wmin, wdraw)
                found = _short_finding(ref, words, item["frame"]["length"], item["frame"]["span"], need_len,
                                       need_span, short)
                unjoined.append(dict(found, severity="advisory", message="تنبيه درج: " + found["message"]))
            continue
        frame = item["frame"]
        if item.get("basis") == "STAIR_CONTRACT" and (item.get("default") or _later_rule()):
            told_only.add(tuple(ref))
        served = stair_served(building, room)
        if served and core not in wide:
            found = _main_width(level, room, item, served, words)
            if found:
                wide.add(core)
                valued.append(found)
        storey = _storey_rooms(building, level)
        lifts = _lifts_into(storey, room)
        if lifts and served != "villa":
            valued.append(_lift_finding(level, room, lifts, served, words))
        length, span = frame["length"], frame["span"]
        if core not in sized:
            short = _short_parts(item, rmax, tmin, wmin)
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
    blocking += _discontinuous(drawn, cores, building)
    # The room notes of a core already found short are that finding's words.
    skip = [[lv.get("template"), r.get("id")] for lv, r, _, _ in drawn
            if isinstance(r, dict) and (cores.get((lv.get("template"), r.get("id"))) or (lv.get("template"), r.get("id"))) in sized]
    notes = unjoined + (stair_advisories(building, skip=skip) + shut_stairs(building) if notes_too else [])
    later = _later_rule()
    if told_only:
        # The explicit stairs are measured since 2026-12-23. A stair ACS wrote itself is
        # never under these limits today, but one of its first defaults (0.90 m flights,
        # 0.25 m treads) stands in saved plans, and the owner cannot redraw it: it is told,
        # as is any on a version he approved before the rule.
        moved = [i for i in blocking if i["code"] in ("STAIR_ROOM_SHORT", "STAIR_DOOR_ON_FLIGHT")
                 and tuple(i["room_ref"]) in told_only]
        blocking = [i for i in blocking if all(i is not m for m in moved)]
        notes = [dict(i, severity="advisory", message="تنبيه درج: " + i["message"]) for i in moved] + notes
    # A main stair width or a lift door the rule verifies blocks; on the owner's drawing
    # and on a version he approved it is told. Unverified, each is a planning note.
    blocking += [w for w in valued if w["severity"] == "error" and not (transcription or later)]
    notes += [dict(w, severity="advisory") for w in valued if w["severity"] != "error" or transcription or later]
    told = ("STAIR_DOOR_ON_FLIGHT", "STAIR_FLIGHT_DISCONTINUOUS") if transcription else \
        ("STAIR_DOOR_ON_FLIGHT", "STAIR_FLIGHT_DISCONTINUOUS") if later else ()
    if told:
        # ACS draws the stair in a room read from the owner's file; which way his
        # stair runs is his drawing's, so a door onto ACS's flights, or floor landings
        # at opposite ends, are told there. A version the owner approved never turns
        # failing for the continuity rule FB-12 added, nor for a door that the stair drawn
        # since 2026-12-23 puts on the flights: both are told there too.
        moved = [i for i in blocking if i["code"] in told]
        blocking = [i for i in blocking if i["code"] not in told]
        notes = [dict(i, severity="advisory", message="تنبيه درج: " + i["message"]) for i in moved] + notes
    return blocking[:16], notes
