"""Small canonical geometry rules shared by derived consumers (metres, X/Z plan)."""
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
# A wide door its source names as a kind of door keeps its leaf (a garage or sliding door).
DOOR_KIND_WORDS = re.compile(r'garage|overhead|roller|rolling|shutter|slid|folding|bifold|pocket|gate|'
                             r'كراج|جراج|قراج|منزلق|سحاب|جرار|شتر|بوابة')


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
    role = str((room or {}).get("role") or "").strip().lower().replace("-", "_").replace(" ", "_")
    return role, set(w for w in role.split("_") if w)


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


# The railing-edged voids among the open-air words: their outline is not the
# envelope, but they stand inside the building.
INDOOR_VOID_WORDS = frozenset({"void", "atrium", "mezzanine"})


def basement_hall(room, level_index):
    """True for the parking hall of a storey below ground: open air at grade, indoors here."""
    return isinstance(level_index, (int, float)) and level_index < 0 and role_words(room)[0] in ("parking", "parking_hall")


def exterior_space(room):
    """True for an open-air room outside the building: a pool, a deck, a terrace,
    a garden, a parking bay. The IFC writes it as an EXTERNAL IfcSpace (AE-2)."""
    return open_air(room) and not (role_words(room)[1] & INDOOR_VOID_WORDS)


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
