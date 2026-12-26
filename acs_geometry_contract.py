"""Small canonical geometry rules shared by derived consumers (metres, X/Z plan)."""
import functools
import math
import re

EDGES = ('N', 'S', 'E', 'W')
ADMIN_ROLES = ('office', 'admin', 'it', 'staff', 'maintenance', 'meeting')
# meta.type values whose rooms without "walls" default to open zones (wall_edges).
INDUSTRIAL_TYPES = ('warehouse', 'industrial', 'factory', 'logistics')

# The owner's answer «where is north on my drawing» (acs_plan_sources.NORTH), kept
# with a plan read in meta.acs_plan_source.north; «arrow» defers to the read of the
# drawing's own arrow (meta.north_read). Degrees clockwise from the top of the page,
# which is canonical -Z. Review 2026-11-30 (#13): the sheets' arrow and the IFC's
# TrueNorth pointed up whatever the owner said.
PLAN_NORTH_DEG = {'up': 0, 'right': 90, 'down': 180, 'left': 270}


def plan_north_deg(model):
    """Degrees clockwise from the top of the plan (canonical -Z) to the north the
    owner stated for the drawing his plan was read from, or None when he stated
    none (a generated design, «unknown», an arrow that could not be read)."""
    meta = model.get('meta') if isinstance(model, dict) else None
    source = meta.get('acs_plan_source') if isinstance(meta, dict) else None
    north = source.get('north') if isinstance(source, dict) else None
    if north == 'arrow':
        north = meta.get('north_read')
    return PLAN_NORTH_DEG.get(north) if isinstance(north, str) else None


def wall_edges(room, industrial=False):
    value = room.get('walls')
    if isinstance(value, list):
        if any(e not in EDGES for e in value) or len(set(value)) != len(value):
            raise ValueError('Invalid explicit room wall edges')
        return tuple(value)
    if value in ('none', 'line'):
        return ()
    if not value and industrial and room.get('role') and room['role'] not in ADMIN_ROLES:
        return ()
    return EDGES

# Owner journey 2026-11-30 (J3-3): the owner's 4.00 m open passage from the corridor
# into the hall, and two 2.9 m openings, were written as doors (the building schema
# has no other opening) and every output gave them a leaf: a wooden panel in the 3D,
# a 4 m double door on the sheets, a 4.0 x 2.6 m IfcDoor. A door record wider than
# any sensible door, or one its source calls an opening, is an opening in the wall
# without a leaf. One rule for the sheets (acs_plan_drafting), the IFC elements
# (acs_plan_ifc_elements), the approved 3D (acs_compiler) and the page's 3D
# (buildRoom in public/app/core/viewer.js, which keeps an inline twin).
OPEN_PASSAGE_MIN_WIDTH_M = 2.4    # a leaf wider than this (clear) is an opening, not a door
OPEN_PASSAGE_WORDS = re.compile(r'opening|passage|archway|\barch\b|فتحة|فتحه|قوس')
# The words of a door for cars or goods, in one place for the three questions asked of a door: whether it
# has a leaf (here), whether the leaf rolls up (acs_storey_geometry.leaf_style) and whether people leave by
# it (acs_residential_access.vehicle_door).
CAR_DOOR = r'garage|overhead|roller|rolling|shutter|كراج|جراج|قراج'
# A wide door its source names as a kind of door keeps its leaf (a garage or sliding door).
DOOR_KIND_WORDS = re.compile(CAR_DOOR + r'|slid|folding|bifold|pocket|gate|منزلق|سحاب|جرار|شتر|بوابة')
VEHICLE_DOOR_WORDS = re.compile(CAR_DOOR + r'|sectional|vehicle|loading|truck|dock|تحميل|(?<!\w)(?:ال)?(?:شتر|رول)|'
                                r'(?:باب|بوابة|بوابه|مدخل|مخرج|فتحة)\s+(?:(?:دخول|خروج|مرور)\s+)?(?:ال|لل)?(?:سيار|شاحن)')


def open_passage(door, industrial=False):
    """True when a room's door record is an opening without a leaf.

    In order: a record stating ``leaf: false`` is an opening; one whose kind,
    type, name or label names a kind of door (garage, sliding ...) is a door;
    one that names an opening («فتحة», opening, passage, archway) is an opening;
    a glass door is a door; and outside industrial buildings (whose wide doors
    are roller doors) a record wider than OPEN_PASSAGE_MIN_WIDTH_M is an opening.
    """
    if not isinstance(door, dict):
        return False
    if door.get('leaf') is False:
        return True
    words = ' '.join(door[k] for k in ('kind', 'type', 'name', 'label') if isinstance(door.get(k), str)).lower()
    if DOOR_KIND_WORDS.search(words):
        return False
    if OPEN_PASSAGE_WORDS.search(words):
        return True
    if door.get('material') == 'glass' or 'glass' in words:
        return False
    width = door.get('width')
    return (not industrial and type(width) in (int, float) and math.isfinite(width)
            and width > OPEN_PASSAGE_MIN_WIDTH_M + 1e-9)


def parapet_spans(room):
    """Wall spans along part of an edge (a roof parapet over an open stretch).

    Each span is (edge, start, end), offsets in metres from the edge's low end.
    Only a room with explicit wall edges may carry spans; invalid data fails closed.
    Twin of ``_aParapetSpans`` in public/app/core/standards.js.
    """
    value = room.get('parapet_spans')
    if value is None:
        return ()
    if not isinstance(room.get('walls'), list) or not isinstance(value, list):
        raise ValueError('Invalid parapet spans')
    rect = room.get('rect')
    out = []
    for span in value:
        if not isinstance(span, dict) or span.get('edge') not in EDGES or span['edge'] in room['walls']:
            raise ValueError('Invalid parapet spans')
        start, end = span.get('start_m'), span.get('end_m')
        if (type(start) not in (int, float) or type(end) not in (int, float) or
                not math.isfinite(start) or not math.isfinite(end) or not 0 <= start < end):
            raise ValueError('Invalid parapet spans')
        length = rect[2] if span['edge'] in ('N', 'S') else rect[3]
        if end > float(length) + 1e-6:
            raise ValueError('Invalid parapet spans')
        out.append((span['edge'], float(start), float(end)))
    return tuple(out)


def level_elevation(level, floor_height):
    value = level.get('elevation')
    if value is None:
        value = level['index'] * floor_height
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('Level elevation must be a finite metric value')
    return float(value)


# Live QA 2026-11-29 (E-4): a designer warehouse states each room's finished
# floor as ``floor_level`` on the levels' own datum (meta.conventions: "finished
# floor above the truck court"): the ground floor at +0.15 and its cold store and
# staging on the +1.20 dock level. A room's floor may stand at most one storey
# from its level; anything else is not a split level and is not applied.
SPLIT_LEVEL_KEY = 'floor_level'


def room_floor_offset(room, level_elev, floor_height):
    """(offset, problem): a room's stated finished floor above its level, metres.

    ``offset`` is 0.0 when the room states no ``floor_level`` or states the
    level's own elevation. ``problem`` is None, or a code when a value is stated
    but cannot be used (not a finite number, or a storey or more away from the
    level); the caller discloses it and draws the room at its level.
    """
    if not isinstance(room, dict) or SPLIT_LEVEL_KEY not in room:
        return 0.0, None
    value = room.get(SPLIT_LEVEL_KEY)
    if type(value) not in (int, float) or not math.isfinite(value):
        return 0.0, 'ROOM_FLOOR_LEVEL_INVALID'
    offset = round(float(value) - float(level_elev), 6) + 0.0
    reach = float(floor_height) if type(floor_height) in (int, float) and math.isfinite(floor_height) \
        and floor_height > 0 else 0.0
    if abs(offset) >= reach - 1e-9 and offset != 0.0:
        return 0.0, 'ROOM_FLOOR_LEVEL_OUTSIDE_STOREY'
    return offset, None


# Live QA 2026-11-29 (E-4): the building envelope. An open plan has no internal
# walls, but the outline of the building is a wall. These roles are open to the
# air (or are railing-edged voids), so their outline is not part of the envelope.
# One definition for the sheets (acs_plan_drafting), the IFC elements, the
# approved 3D (acs_compiler) and the designer import (acs_agent_designer).
OPEN_AIR_WORDS = frozenset({
    "porch", "terrace", "balcony", "veranda", "verandah", "patio", "deck", "courtyard", "garden",
    "yard", "lawn", "pool", "parking", "carport", "driveway", "ramp", "canopy", "shade", "pergola",
    "roof", "void", "atrium", "mezzanine", "apron", "outdoor", "outside", "external", "exterior",
    "walkway", "path", "plaza", "setback", "playground", "court",
})
OPEN_AIR_EXACT = frozenset({"open_air", "truck_court", "loading_yard", "site", "street", "sidewalk"})
INDOOR_COURT_ROLES = frozenset({"food_court", "court_room", "courtroom", "basketball_court", "sports_court"})


def role_words(room):
    """A room's role as lower-case words (``cold_storage`` -> {"cold", "storage"})."""
    return _role_words(str((room or {}).get("role") or ""))


# A review asks for a room's words once for each of its neighbours: read once for each word, a
# hotel of 1,080 rooms is reviewed in a third of the time (measured 26 Dec 2026).
@functools.lru_cache(maxsize=4096)
def _role_words(text):
    role = text.strip().lower().replace("-", "_").replace(" ", "_")
    return role, frozenset(w for w in role.split("_") if w)


# One room under every word its use goes by (audit of 25 Dec 2026). The designers were asked for
# «meeting» and «prayer_hall» while the review's tables held «meeting_room» and «prayer_room»: an
# office was told it had no prayer room beside the one it had, and its people were not counted.
# The review packs, the store's exit check, the drawings, the instructions sent to the designers
# (acs_design_rules) and the import read this list; a saved plan keeps the word it was given.
SAME_ROOM = (
    ("meeting_room", "meeting", "conference_room", "conference", "boardroom"),
    ("prayer_room", "prayer_hall", "prayer", "musalla"),
    ("guest_room", "hotel_room"),
    ("waiting_room", "waiting", "waiting_area"),
    ("toilet", "wc", "restroom", "washroom", "lavatory"),
)
_SAME_ROOM = {word: group for group in SAME_ROOM for word in group}


def read_role(word, known):
    """The word of ``known`` a room called ``word`` goes by: its own where ``known`` holds it,
    else another word for the same room, else ``word`` itself."""
    if word in known:
        return word
    plain = role_words({"role": word})[0]
    if plain in known:
        return plain
    return next((other for other in _SAME_ROOM.get(plain, ()) if other in known), word)


def every_word(words):
    """``words`` with every other word for the same rooms."""
    return frozenset(w for word in words for w in _SAME_ROOM.get(word, (word,)))


def open_air(room):
    """True for a room whose outline is not part of the building envelope."""
    role, words = role_words(room)
    if role in INDOOR_COURT_ROLES:
        return False
    return role in OPEN_AIR_EXACT or bool(words & OPEN_AIR_WORDS)


# What a stair and a lift are called, for every file that reads a room's role. The last word
# names the thing: «service_elevator», «bed_lift» and «fire_stair» are lifts and a stair,
# «lift_lobby» and «forklift» are not. One reading for the sheets, the IFC, the 3D, the
# report and the review (audit 2026-12-25: a hotel's service lift was drawn as a room, and
# a slab closed its shaft on every storey). The page's twin is in public/app/core/stairs.mjs.
STAIR_WORDS = frozenset({"stairs", "stair", "staircase", "stairwell"})
LIFT_WORDS = frozenset({"elevator", "lift"})


def _core_word(room):
    """The word that names a stair's or a lift's room («fire_stair», «lift_shaft», «stairs_2»)."""
    return _last_word(role_words(room)[0])


@functools.lru_cache(maxsize=4096)
def _last_word(role):
    words = [w for w in role.split("_") if w and not w.isdigit()]
    while len(words) > 1 and words[-1] in ("core", "shaft", "room"):
        words.pop()
    return words[-1] if words else ""


def stair_room(room):
    return _core_word(room) in STAIR_WORDS


def lift_room(room):
    """True for the room of any lift: a passenger's, a bed's, a goods or a car's."""
    return _core_word(room) in LIFT_WORDS


def core_room(room):
    return _core_word(room) in STAIR_WORDS | LIFT_WORDS


def lift_thing(words):
    """True when an element's kind or name says a lift; a forklift is none."""
    return bool(re.search(r"(?<![a-z])(?:elevator|lift)|مصعد", words))


def people_lift(room):
    """A lift people ride. A rule that asks for a lift is not answered by a car's."""
    return lift_room(room) and not role_words(room)[1] & {"car", "vehicle", "truck"}


# A court or light well inside the building («فناء»، «منور»): open to the sky, so no roof
# covers it and no storey above the lowest has a floor in it.
COURT_ROLES = frozenset({"courtyard", "light_well"})
# The railing-edged voids among the open-air words: their outline is not the
# envelope, but they stand inside the building.
INDOOR_VOID_WORDS = frozenset({"void", "atrium", "mezzanine"})
# Among the open-air words, the car's: outside on the land, part of the building below
# ground or under the storey above.
CAR_WORDS = frozenset({"parking", "carport", "driveway", "ramp"})
# And the roofed ones: part of the building where they are recessed into it.
ROOFED_WORDS = frozenset({"porch", "balcony", "veranda", "verandah", "canopy"})
# A room beside one of these has an outside wall there: it takes daylight and a door.
# One list for the building-type checks, the exits and the bays of a written edit.
OUTSIDE_FACE_ROLES = frozenset({"courtyard", "terrace", "balcony", "parking", "yard", "garden", "playground",
                                "roof_deck", "sahn"})


def court(room):
    """True for a court or light well open to the sky inside the building."""
    return role_words(room)[0] in COURT_ROLES


def _plan_rect(room):
    rect = room.get("rect") if isinstance(room, dict) else None
    if (isinstance(rect, (list, tuple)) and len(rect) == 4
            and all(type(v) in (int, float) and math.isfinite(v) for v in rect) and rect[2] > 0 and rect[3] > 0):
        return [float(v) for v in rect]
    return None


def rooms_above(model, level):
    """The rooms of the storey standing on ``level`` (a roof is no storey), [] at the top."""
    index = level.get("index") if isinstance(level, dict) else None
    if type(index) not in (int, float):
        return []
    over = [l for l in model.get("levels") or [] if isinstance(l, dict) and l.get("kind") != "roof"
            and type(l.get("index")) in (int, float) and l["index"] > index]
    floors = model.get("floors") if isinstance(model.get("floors"), dict) else {}
    floor = floors.get(min(over, key=lambda l: l["index"]).get("template")) if over else None
    rooms = floor.get("rooms") if isinstance(floor, dict) else None
    return [r for r in rooms if isinstance(r, dict)] if isinstance(rooms, list) else []


def under_storey(room, above):
    """True when rooms of the storey above stand over at least half of the room."""
    own = _plan_rect(room)
    if own is None:
        return False
    x, z, w, d = own
    over = []
    for other in above:
        r = _plan_rect(other)
        if r is None or open_air(other) or court(other):
            continue
        x0, z0, x1, z1 = max(x, r[0]), max(z, r[1]), min(x + w, r[0] + r[2]), min(z + d, r[1] + r[3])
        if x1 > x0 and z1 > z0:
            over.append((x0, z0, x1 - x0, z1 - z0))
    return sum(r[2] * r[3] for r in rectangle_union(over)) >= w * d / 2


def below_ground(room, level_index):
    """True for a car park or its ramp on a storey below ground: open air at grade, indoors here."""
    return (type(level_index) in (int, float) and level_index < 0 and open_air(room)
            and bool(role_words(room)[1] & CAR_WORDS))


def exterior_space(room, level_index=None, above=()):
    """True for a room outside the building: a pool, a deck, a terrace, a garden, a court
    open to the sky. A car park or its ramp is outside on the open land, and part of the
    building below ground or under the storey above (``above``: rooms_above). One answer
    for the report's areas, the sheets, the designer's drawings and the IFC, which writes
    it as an EXTERNAL IfcSpace (AE-2). Until 25 Dec 2026 the report kept a rule of its own
    and gave flats over their car park 11% of the land where the sheets gave half of it."""
    if court(room):
        return True
    words = role_words(room)[1]
    if not open_air(room) or words & INDOOR_VOID_WORDS:
        return False
    return not (words & CAR_WORDS and (below_ground(room, level_index) or under_storey(room, above)))


def has_floor(room, level_index=None, above=()):
    """True for a room with a floor inside the building: neither outdoors nor a void."""
    return not exterior_space(room, level_index, above) and "void" not in role_words(room)[1]


def built_rooms(rooms, level_index=None, above=(), industrial=False):
    """The rooms a storey's built area counts: every room with a floor inside the building,
    and a porch, a balcony or a car space recessed into it, with a wall of its own or such a
    room against two of its sides or more. A pool or a garden in the angle of a house stays out."""
    inside = [r for r in rooms if _plan_rect(r) and has_floor(r, level_index, above)]
    out = list(inside)
    for room in rooms:
        rect = _plan_rect(room)
        if rect is None or any(r is room for r in inside) or not role_words(room)[1] & (ROOFED_WORDS | CAR_WORDS):
            continue
        x, z, w, d = rect
        walls = room.get("walls")
        own = walls if isinstance(walls, list) else () if walls in ("low", "rail") else wall_edges(room, industrial)
        sides = 0
        for edge, fixed, lo, hi, across, along in (("N", z, x, x + w, 1, 0), ("S", z + d, x, x + w, 1, 0),
                                                   ("W", x, z, z + d, 0, 1), ("E", x + w, z, z + d, 0, 1)):
            met = sum(max(0.0, min(hi, r[along] + r[along + 2]) - max(lo, r[along])) for r in map(_plan_rect, inside)
                      if min(abs(r[across] - fixed), abs(r[across] + r[across + 2] - fixed)) <= 0.0025)
            sides += edge in own or met >= (hi - lo) / 2
        if sides >= 2:
            out.append(room)
    return out


def outer_area(rooms, walled, half):
    """The plan area of ``rooms`` to the outer faces of their walls, m²: each rectangle grown
    by half a wall (``half``) on the edges ``walled[id(room)]`` names, overlaps counted once.
    To the millionth: an area such as 204.665 is then one number on every machine, and is not
    printed 204.66 by one Python and 204.67 by the next (their sums differ in the last bit)."""
    grown = []
    for room in rooms:
        (x, z, w, d), on = _plan_rect(room), {e: half if e in walled.get(id(room), ()) else 0.0 for e in EDGES}
        grown.append([x - on["W"], z - on["N"], w + on["W"] + on["E"], d + on["N"] + on["S"]])
    return round(math.fsum(r[2] * r[3] for r in rectangle_union(grown)), 6)


# A roof shallower than this is a ledge along a wall, not a surface: nobody stands on it
# (roof.mjs keeps the twin LEDGE_M). Two slabs less than LEVEL_JOIN_M apart are one level.
LEDGE_M = 0.6
LEVEL_JOIN_M = 0.3


def rectangle_union(rects):
    """Exact disjoint strips of axis-aligned rectangles; recesses/holes stay empty.

    This describes room coverage, not GFA/NFA or a structural slab specification.
    Coordinate cut count is bounded by the caller's canonical room limit.
    """
    if not rects:
        return []
    xs=sorted({float(v) for r in rects for v in (r[0],r[0]+r[2])})
    strips=[]
    for x0,x1 in zip(xs,xs[1:]):
        intervals=sorted((r[1],r[1]+r[3]) for r in rects if r[0] < x1 and r[0]+r[2] > x0)
        merged=[]
        for lo,hi in intervals:
            if merged and lo <= merged[-1][1]: merged[-1][1]=max(hi,merged[-1][1])
            else: merged.append([lo,hi])
        strips.extend([[x0,z0,x1-x0,z1-z0] for z0,z1 in merged])
    return strips


def occupied_template_instances(model: dict) -> tuple[list[str], list[str]]:
    """Return valid template instances and disclosure warnings.

    Repeated templates are repeated intentionally because measured areas/counts are
    building-instance metrics, not template-library metrics.
    """
    floors = model.get("floors") if isinstance(model.get("floors"), dict) else {}
    levels = model.get("levels")
    warnings: list[str] = []
    if not isinstance(levels, list) or not levels:
        return [], ["LEVELS_NOT_MEASURABLE"]
    templates: list[str] = []
    seen_indices: set[int] = set()
    for level in levels:
        if not isinstance(level, dict) or type(level.get("index")) is not int:
            warnings.append("INVALID_LEVEL_IDENTITY")
            continue
        if level["index"] in seen_indices:
            warnings.append("DUPLICATE_LEVEL_INDEX")
            continue
        seen_indices.add(level["index"])
        if level.get("kind") == "roof":
            # An explicitly declared roof level is a deck, not an occupied storey:
            # it is excluded from every programme measurement (see acs_plan_review).
            continue
        template = level.get("template")
        if not isinstance(template, str) or template not in floors:
            warnings.append("LEVEL_TEMPLATE_NOT_MEASURABLE")
            continue
        templates.append(template)
    return templates, warnings
