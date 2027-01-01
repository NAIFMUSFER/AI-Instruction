"""Deterministic warehouse planning: dock layout, truck-court placement and cited review notes.

No provider call, no randomness. The planner (acs_warehouse_generation) decides
the zones and, per dock zone, which wall gets how many dock doors; this module
turns that intent into exact dock geometry and measures the zone plan against
published planning dimensions.

The numbers below are typical planning dimensions from industry guidance and
the IBC (SBC 201 is derived from it), each tied to a SOURCES entry. They become
disclosed assumptions and non-blocking review notes, never code-compliance
results, approvals or repair errors. docs/research/warehouse_planning.md holds
the research behind every value.
"""
from __future__ import annotations

import copy
import math
import re
from decimal import ROUND_HALF_UP, Decimal

from acs_api_errors import people
from acs_brief_check import _TEEN_COUNT, _teen
from acs_core_align import core_kind
from acs_geometry_contract import every_word, role_words
from acs_residential_access import VEHICLE_DOOR_MIN_W, exit_doors, vehicle_door  # noqa: F401 (the width re-exported)
from acs_storey_names import said_name

# Dock doors and their spacing (metres).
DOCK_DOOR_W = 3.0           # 9-10 ft wide openings (2.74-3.05 m)        [dock]
DOCK_DOOR_H = 3.0           # 10 ft high openings (3.05 m)                [dock]
DOCK_PITCH = 4.0            # door centres, 12-14 ft (3.66-4.27 m)        [dock]
DOCK_PITCH_MIN = 3.66       # 12 ft minimum centres                       [dock]
MAX_DOCKS_PER_GROUP = 24    # canonical dock-group count limit (scorecard/handoff); a longer row is several groups
MAX_DOCKS = 200             # the most docks a brief or a planner's wall is read with
# Planning depths (metres).
STAGING_DEPTH_MIN = 16.0    # floor-drop one 53 ft / 13.6 m trailer load  [staging]
TRUCK_COURT_MIN = 35.0      # 2 x 16.5 m articulated truck + 2 m          [apron]
# QA 2026-12-08 (FE-3): the court follows the trucks the brief names (trucks()):
# two truck lengths and a 2 m margin, 35 m for an articulated truck (the default,
# also when the brief names none) and 26 m when it names only rigid lorries.
ARTICULATED_TRUCK_M = 16.5  # tractor and semi-trailer, the GCC/EU length limit [apron]
RIGID_TRUCK_M = 12.0        # rigid lorry, the EU length limit (96/53/EC)      [apron]
COURT_MARGIN_M = 2.0        # the ATA rule's 5-15 ft beyond two truck lengths  [apron]
CLEAR_HEIGHT_MIN = 6.0      # below it, about three pallet levels at most [height]
EGRESS_TRAVEL_M = 76.0      # S-1 sprinklered exit access travel, 250 ft  [egress]
EGRESS_TRAVEL_ONE_STOREY_M = 122.0  # 400 ft: one storey, >= 7.3 m high, sprinklered
SPRINKLER_CLEARANCE = 0.46  # 18 in below deflectors; ESFR needs 36 in    [sprinkler]
ESFR_CLEARANCE = 0.91       # 36 in below ESFR deflectors, when the brief names ESFR [sprinkler]
PALLET_AISLE_MIN = 2.4      # reach truck lower bound, 96 in              [aisle]
# Audit ENG-05 (2026-12-10): the rack aisle follows the truck the brief names. These
# are the lower ends of the usual right-angle stacking aisles; with no truck named
# the reach truck's bound above stays, the narrowest a free-steering truck works in.
VNA_AISLE_MIN = 1.6         # turret / VNA truck lower bound, about 5.5 ft [aisle]
COUNTERBALANCE_AISLE_MIN = 3.4  # counterbalanced forklift lower bound, 11 ft [aisle]

# Said to the customer after his note, so in Arabic and in metres; the English titles, their
# figures in feet and the links are in docs/research/warehouse_planning.md.
SOURCES = {
    'dock': 'أدلة تخطيط أرصفة التحميل لدى صانعي معداتها: عرض الباب 2.7 إلى 3 م، وبين مراكز الأبواب 3.66 إلى 4.27 م',
    'staging': 'أدلة تخطيط أرصفة التحميل لدى صانعي معداتها: 16.2 إلى 17.4 م لإنزال حمولة مقطورة كاملة على الأرض',
    'apron': 'قاعدة قطاع النقل البري الأمريكي: ضعف طول أطول شاحنة وهامش 1.5 إلى 4.5 م',
    'height': 'العرف السائد في مباني المستودعات: ارتفاع صافٍ من 8.5 إلى 12.2 م',
    'egress': 'الكود الدولي للمباني (IBC)، الجدول 1017.2 والبند 1017.2.2، وهو أصل كود البناء السعودي 201',
    'sprinkler': 'المعيار الأمريكي لرشاشات الحريق (NFPA 13): 0.46 م فوق المخزون، و0.91 م لرشاشات الاستجابة السريعة المبكرة',
    'aisle': 'دليل السلامة المهنية الأمريكي للرافعات الصناعية، وأدلة عرض الممرات لدى صانعي الرافعات',
}
# The one Saudi rule ACS cites for the truck court (docs/research/warehouse_planning.md):
# a blocking finding names it in Arabic; the court's depth (the apron rule above) is
# a planning value and is said without a foreign citation.
LOADING_INSIDE_PLOT_AR = ('اشتراطات المستودعات والمخازن لوزارة البلديات والإسكان (1446 هـ): '
                          'مواقع التحميل والتنزيل داخل حدود الأرض دون إعاقة دخول الشاحنات وخروجها')

DOCK_ROLES = frozenset({'receiving', 'shipping', 'crossdock', 'dock', 'dispatch',
                        'inbound', 'outbound', 'loading'})
_INBOUND = frozenset({'receiving', 'inbound'})
_OUTBOUND = frozenset({'shipping', 'dispatch', 'outbound'})
_INDUSTRIAL = frozenset({'warehouse', 'industrial', 'factory', 'logistics', 'مستودع'})
EDGES = ('N', 'E', 'S', 'W')
SIDE_AR = {'N': 'الشمالية', 'S': 'الجنوبية', 'E': 'الشرقية', 'W': 'الغربية'}
PIECE_M = 0.05              # two rooms overlapping by less than this only touch
SLOT_M = 0.9                # a strip between two rooms narrower than a person's way: a gap in the drawing
SMALL_BUILDING = 0.1        # a building apart, below this share of the main one: a gatehouse, a pump room
FORKLIFT_ROOM_M = 5.0       # least side of a hall whose size the plan may change freely
MIN_RUN = 0.5               # shorter exterior stretches are wall corners, not frontage
MAX_ADVISORIES = 16
_EGRESS_MAX_ROOMS = 200
_EGRESS_MAX_SAMPLES = 2500


def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def _rect(room):
    rect = room.get('rect') if isinstance(room, dict) else None
    if (isinstance(rect, list) and len(rect) == 4 and all(_num(v) for v in rect)
            and rect[2] > 0 and rect[3] > 0):
        return [float(v) for v in rect]
    return None


def _fmt(v):
    return ('%.1f' % v).rstrip('0').rstrip('.')


def is_warehouse(model):
    """True when the plan's stated type is an industrial one, read from its label as
    acs_programs reads a type (FB-38, D1-13): a program id of the industrial domain
    (a cold store is checked as a warehouse) or a label that names one («مستودع
    تبريد», "Cold storage"), not only the raw words of _INDUSTRIAL. A car workshop
    keeps the general exit checks it had (acs_type_review): its vehicle doors are not
    loading docks."""
    meta = model.get('meta') if isinstance(model, dict) else None
    raw = str((meta or {}).get('type') or (meta or {}).get('building_type') or '').strip().lower()
    if raw in _INDUSTRIAL:
        return True
    return bool(raw) and _industrial_label(raw)


def _for_storage(model):
    """True for an industrial building that stores goods: a workshop or a factory is not
    measured by the pallets its walls would hold, unless its plan racks some."""
    meta = model.get('meta') if isinstance(model.get('meta'), dict) else {}
    raw = str(meta.get('type') or meta.get('building_type') or '').strip().lower()
    return _program(raw).get('id') != 'factory' or any(
        room.get('racks') for t in model.get('floors') or {} for room in _rooms(model, t))


def _program(raw):
    import acs_programs as P
    return P.PROGRAMS.get(raw if raw in P.PROGRAMS else P.read_type(raw)["type"]) or {}


def _industrial_label(raw):
    return _program(raw).get("domain") == "industrial"


def _said_type(model):
    """The building as a finding names it, without its article: a factory held to these
    rules is never told of «المستودع»."""
    meta = model.get('meta') if isinstance(model.get('meta'), dict) else {}
    raw = str(meta.get('type') or meta.get('building_type') or '').strip().lower()
    return {'factory': 'مصنع', 'industrial': 'مبنى صناعي'}.get(raw if raw == 'industrial' else _program(raw).get('id'), 'مستودع')


def _the(word):
    return ' '.join('ال' + part for part in word.split())


def _role(room):
    return str(room.get('role') or '').strip().lower()


_OFFICE_STORE_AR = r'(?:ال)?(?:ارشيف|ملفات|سجلات|وثائق|خادم|خوادم|سيرفر)'
_OFFICE_STORE_EN = r'(?:archives?|files?|records|documents?|servers?)'
_OFFICE_STORE = re.compile(
    r'(?:غرفه )?' + _OFFICE_STORE_AR + r'(?: و ?' + _OFFICE_STORE_AR + r')?'
    r'|(?:office )?' + _OFFICE_STORE_EN + r'(?: (?:and|&) ' + _OFFICE_STORE_EN + r')?(?: room)?')


def storage_spaces(model, rooms):
    """([(height, room)] of the spaces that hold the warehouse's goods, [(height, room)] of its other
    stores), by stated wall height, the building's own where a space states none.

    The goods stand where racks are drawn, where the docks load, and in the largest store. A packing
    store or a spare-parts room beside them is lower by its use and says nothing of the hall: a hall of
    11 m was refused for a maintenance store of 4.5 m. A file or server room, which can carry the
    generic "storage" role, is the largest store only where nothing else stores.
    """
    default, spaces = model.get('wall_h'), []
    for room in rooms:
        if not room.get('racks') and _role(room) not in (
                'storage', 'warehouse', 'cold', 'cold_storage', 'cold_store', 'cold_room', 'freezer'):
            continue
        h = room.get('wall_h') if _num(room.get('wall_h')) else default
        if _num(h) and h > 0:
            spaces.append((h, room))
    goods = [s for s in spaces if not (_role(s[1]) == 'storage' and _OFFICE_STORE.fullmatch(_name(s[1])))] or spaces
    largest = max((_rect(room)[2] * _rect(room)[3] for _, room in goods if _rect(room)), default=0)
    held = [s for s in spaces if s[1].get('racks') or s[1].get('docks')
            or s in goods and _rect(s[1]) and _rect(s[1])[2] * _rect(s[1])[3] >= largest - 1e-6]
    return held or goods, [s for s in spaces if s not in (held or goods)]


def storage_wall_heights(model, rooms):
    """Stated wall heights bounding the goods' spaces (storage_spaces), not verified headroom. A
    stated envelope is an additional upper bound."""
    return [room['wall_h'] for room in rooms if room.get('id') == 'envelope'
            and _num(room.get('wall_h')) and room['wall_h'] > 0] + [h for h, _ in storage_spaces(model, rooms)[0]]


def space_name(room):
    """« «قاعة التخزين»», or "" for a space without a name."""
    name = str(room.get('name') or '').strip()
    return ' «%s»' % name[:60] if name else ''


def measured(model):
    """True when check() measures this plan: a warehouse with a ground floor and a site."""
    return isinstance(model, dict) and is_warehouse(model) and ground_template(model) is not None \
        and _site(model) is not None


def ground_template(model):
    """Template of the storey entered from the street, or None."""
    from acs_residential_access import street_level
    levels = [lv for lv in model.get('levels') or []
              if isinstance(lv, dict) and lv.get('kind') != 'roof' and type(lv.get('index')) is int
              and isinstance(lv.get('template'), str) and lv['template'] in (model.get('floors') or {})]
    return (street_level(levels) or {}).get('template')


def _rooms(model, template):
    floor = (model.get('floors') or {}).get(template)
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    return [r for r in rooms if _rect(r)] if isinstance(rooms, list) else []


def _drawn(model, template):
    """The storey's rooms, its yards with the walls and the gates the sheets draw
    (acs_residential_access.yards_drawn), for every reading of who comes in and goes out. A
    portico that lists no walls has the building's outline round it there (_outlined)."""
    from acs_residential_access import yards_drawn
    return [_outlined(r) for r in yards_drawn(model, template, _rooms(model, template))]


def _outlined(room):
    """A portico, an arcade, a colonnade or a forecourt that lists no walls, with a wall on every
    side: the sheets do not know these roles as open air (acs_geometry_contract.open_air), so they
    draw the building's outline round one (acs_plan_drafting._envelope_pieces). Nobody walks out
    of it and no truck drives in, whatever its role says. Any other room as it is."""
    if _outside_space(room) and not _open_air_room(room) and not isinstance(room.get('walls'), list):
        return dict(room, walls=list(EDGES))
    return room


def _outside_space(room):
    """A space whose role says it is outside: the contract's open air, or a porch by any of its
    names (acs_residential_access.PORCH_ROLES). One list for who drives in and who walks out;
    whether such a space is open is what the sheets draw."""
    from acs_residential_access import PORCH_ROLES
    return _open_air_room(room) or _role(room) in PORCH_ROLES


def exterior_runs(room, others, edge):
    """Stretches of one edge with room for a person outside it (acs_residential_access.exterior_runs:
    a slit between two rooms is no frontage).

    Returned as (lo, hi) offsets from the edge's low end (x for N/S, z for E/W),
    the same measure a dock or door ``offset`` uses.
    """
    import acs_residential_access as RA
    start = RA.edge(room, edge)[1]
    runs = RA.exterior_runs(room, [o for o in others if o is room or _rect(o) is not None], edge, True)
    return [(round(a - start, 6), round(b - start, 6)) for a, b in runs if b - a >= MIN_RUN - 1e-9]


def _trucks_under(room):
    """A space the trucks stand in at the docks: a designated open loading apron, or a canopy with no
    wall. Ordinary open-plan rooms, pedestrian paths, enclosed yards, porticos and rooms merely named
    "yard" still occupy the frontage."""
    return (_role(room) in ('truck_court', 'loading_yard', 'loading_apron') and room.get('walls') == 'none'
            or 'canopy' in role_words(room)[1] and not _walls(room))


def _longest_run(room, others, edge):
    # Only dock layout/review uses this helper.
    neighbours = [other for other in others if not (isinstance(other, dict) and _trucks_under(other))]
    runs = exterior_runs(room, neighbours, edge)
    return max(runs, key=lambda r: (r[1] - r[0], -r[0])) if runs else None


def court_depth(room, edge, site):
    """Open site depth outward from one edge of a room to the plot boundary."""
    x, z, w, d = _rect(room)
    return {'N': z, 'S': site['d'] - (z + d), 'W': x, 'E': site['w'] - (x + w)}[edge]


def _site(model):
    site = model.get('site')
    if isinstance(site, dict) and _num(site.get('w')) and _num(site.get('d')) and site['w'] > 0 and site['d'] > 0:
        return {'w': float(site['w']), 'd': float(site['d'])}
    return None


def _confirmed(requirements, metric):
    values = [r.get('expected') for r in requirements or []
              if isinstance(r, dict) and r.get('metric') == metric and r.get('edge') is None and r.get('role') is None]
    return values[0] if len(values) == 1 and _num(values[0]) else None


def site_is_building(requirements):
    """A confirmed building width/depth makes the model's site the building itself."""
    return any(isinstance(r, dict) and r.get('metric') in ('building_width_m', 'building_depth_m')
               for r in requirements or [])


def dock_target(requirements):
    """(count, exact): the confirmed dock total, or (None, False) when unstated.

    Edge-scoped dock rows stay with the planner: totals are not rebalanced then.
    """
    if any(isinstance(r, dict) and r.get('metric') in ('dock_count', 'min_dock_count') and r.get('edge') is not None
           for r in requirements or []):
        return None, False
    exact, minimum = _confirmed(requirements, 'dock_count'), _confirmed(requirements, 'min_dock_count')
    if type(exact) is int and exact >= 0:
        return exact, True
    if type(minimum) is int and minimum > 0:
        return minimum, False
    return None, False


# --------------------------------------------------------------- docks ----
def stash_dock_intents(building):
    """Take the planner's ``docks: [{edge, count}]`` and ``truck_doors: [{edge, width}]`` intents
    off the rooms.

    Room geometry is fitted and repaired position-only before docks exist; the
    intents come back as exact dock groups and doors in ``layout_docks``.
    """
    out = copy.deepcopy(building)
    intents = []
    for template, floor in (out.get('floors') or {}).items():
        for room in floor.get('rooms') or [] if isinstance(floor, dict) else []:
            if not isinstance(room, dict):
                continue
            docks, doors = room.pop('docks', None), room.pop('truck_doors', None)
            if not isinstance(room.get('id'), str):
                continue
            at = {'template': template, 'room': room['id']}
            for item in docks if isinstance(docks, list) else []:
                if (isinstance(item, dict) and item.get('edge') in EDGES and type(item.get('count')) is int
                        and 1 <= item['count'] <= MAX_DOCKS):
                    intents.append(dict(at, edge=item['edge'], count=item['count']))
            for item in doors if isinstance(doors, list) else []:
                if isinstance(item, dict) and item.get('edge') in EDGES:
                    width = item.get('width')
                    intents.append(dict(at, edge=item['edge'], truck_door=float(width) if _num(width) and width > 0 else None))
    return out, intents


def _capacity(length):
    return int(math.floor(length / DOCK_PITCH_MIN + 1e-9))


def _group(run, n):
    """Pitch and first-door offset for n doors centred in one exterior run."""
    length = run[1] - run[0]
    pitch = DOCK_PITCH if n * DOCK_PITCH <= length + 1e-9 else math.floor(length / n * 100) / 100
    first = run[0] + (length - n * pitch) / 2 + pitch / 2
    return round(pitch, 2), round(first, 3)


def _best_edge(room, others, site):
    """The room's longest exterior edge; ties go to the deeper truck court."""
    best = None
    for edge in EDGES:
        run = _longest_run(room, others, edge)
        if run is None:
            continue
        key = (round(run[1] - run[0], 3), round(court_depth(room, edge, site), 3) if site else 0.0)
        if best is None or key > best[0]:
            best = (key, edge, run)
    return (best[1], best[2]) if best else (None, None)


def _allocate(total, slots):
    """Split ``total`` doors over slots [(key, capacity, group)] deterministically.

    Inbound and outbound zones share the doors half and half; inside a group the
    split follows frontage capacity. Capacity is never exceeded.
    """
    groups = {}
    for key, cap, group in slots:
        groups.setdefault(group, []).append((key, cap))
    order = sorted(groups)
    share, left = {}, total
    for i, group in enumerate(order):
        want = left if i == len(order) - 1 else int(math.ceil(left / (len(order) - i)))
        caps = sum(c for _, c in groups[group])
        share[group] = min(want, caps)
        left -= share[group]
    out = {}
    for group in order:
        n, members = share[group], groups[group]
        caps = sum(c for _, c in members) or 1
        assigned = {k: min(c, int(math.floor(n * c / caps))) for k, c in members}
        rest = n - sum(assigned.values())
        for k, c in sorted(members, key=lambda m: (-m[1], m[0])):
            take = min(rest, c - assigned[k])
            assigned[k] += take
            rest -= take
        out.update(assigned)
    # Anything a full group could not hold goes to any slot with room left.
    rest = total - sum(out.values())
    for key, cap, _ in slots:
        take = min(rest, cap - out[key])
        out[key] += take
        rest -= take
    return out


TRUCK_DOOR_W = 3.7          # an on-grade truck door, 12 ft wide                 [dock]
TRUCK_DOOR_H = 4.5          # and high enough for a 4 m high truck, a planning value


def _door_height(height, room, building):
    """``height``, or nine tenths of a wall lower than that needs."""
    own = room.get('wall_h') if _num(room.get('wall_h')) else building.get('wall_h')
    return min(height, round(own * 0.9, 2)) if _num(own) and own > 0 else height


def _truck_door(room, rooms, site, edge, width, street, only=EDGES):
    """(side, (lo, hi)): the outside stretch of ``room``'s wall a truck door ``width`` wide goes
    on, on ``edge`` when that side takes it; else where a truck has its own length to stand in,
    then towards the street. None where no outside wall on the sides ``only`` is free for it."""
    best = None
    for side in only:
        for lo, hi in _outside_runs(room, rooms, side):
            free = max((b - a for a, b in _free(lo, hi, _taken(room, side), 1.0)), default=0.0)
            if free < width + 0.2 - 1e-9:
                continue
            deep = court_depth(room, side, site) if site else 0.0
            key = (side == edge, deep >= ARTICULATED_TRUCK_M, side == street, round(free, 3), -EDGES.index(side))
            if best is None or key > best[0]:
                best = (key, side, (lo, hi))
    return best and best[1:]


def _wanted_doors(said):
    """One row for each door the customer's words ask for: {'width', 'height', 'sides'}."""
    rows = []
    for one in said or []:
        each = len(one['sides']) == one['many']      # «بابان، واحد من الشمال وواحد من الشرق»: one on each
        rows += [dict(one, sides=one['sides'][i:i + 1] if each else one['sides']) for i in range(one['many'])]
    return rows


def _truck_doors(out, rooms, site, intents, brief, notes, needed):
    """The doors a truck drives in by: those the customer's own words ask for, at the side, width,
    height and number they give, in the room the planner chose; those the planner read in the
    brief beside them; or one where the building would have no way in for a truck at all
    (``needed``, audit 2026-12-25, generator3#4). A door the brief refuses is not drawn, the
    planner's either. What no wall takes as said is drawn the nearest way, and he is told."""
    words = truck_door_said(brief)
    if words is False:
        return 0
    street = street_side(brief)
    by_id = {r.get('id'): r for r in rooms if isinstance(r.get('id'), str)}
    inside = [r for r in by_id.values() if not _open_air_room(r) and _role(r) not in _NOT_A_ROOM]
    # A truck drives into a hall, not into an office: on the side asked for only where a hall has a free wall
    # there, else on another side, and he is told. The planner's own room too, unless it can only be a hall's.
    fit = {id(r): _truck_hall(r) for r in inside}
    halls = [r for r in inside if fit[id(r)] == 2]
    takes = lambda room: not halls or fit.get(id(room), 0) > 0
    inside = halls or [r for r in inside if fit[id(r)]] or inside
    inside.sort(key=lambda r: (min(_rect(r)[2:]) < FORKLIFT_ROOM_M, _role(r) not in DOCK_ROLES, len(_walls(r)) == 4,
                               -_rect(r)[2] * _rect(r)[3]))
    left = [(by_id[i['room']], i['edge'], i['truck_door']) for i in intents if i['room'] in by_id]
    named, asked = bool(left), []
    for want in _wanted_doors(words):
        sides = want['sides']
        mine = next((d for d in left if not sides or d[1] in sides), left[0] if left else None)
        if mine:
            left.remove(mine)
        first = [mine[0]] if mine and takes(mine[0]) else []
        asked.append((first + [r for r in inside if r is not (mine and mine[0])] if sides or not first else first,
                      mine and mine[1], want['width'] or mine and mine[2], want['height'],
                      sides or ([mine[1]] if mine and not first else ())))
    if not words or not all(one['exact'] for one in words):
        asked += [([room], edge, width, None, ()) if takes(room) else (inside, edge, width, None, [edge])
                  for room, edge, width in left]
    if not asked and needed:
        asked = [(inside, None, None, None, ())]
    drawn, placed = [], {}
    for choices, edge, wide, high, sides in asked:
        door, wide = None, max(wide or TRUCK_DOOR_W, VEHICLE_DOOR_MIN_W)
        for only, w, room in [(only, w, room) for only in ([sides] if sides else []) + [EDGES]
                              for w in sorted({wide, min(wide, TRUCK_DOOR_W)}, reverse=True) for room in choices]:
            found = _truck_door(room, rooms, site, edge, w, street, only)
            height = _door_height(high or TRUCK_DOOR_H, room, out)
            if not isinstance(room.get('doors'), list):
                room['doors'] = []
            door = found and _door_on(room, found[0], found[1][0], found[1][1], w, {
                'height': height, 'kind': 'roller', 'name': 'باب شاحنات', 'to': 'outside', 'material': 'metal'}, 1.0)
            if door:
                break
        drawn.append(door and (door['width'], height, found[0]))
        if not door:
            if not words and choices:
                notes.append('تنبيه: لا يتسع أي جدار خارجي من «%s» لباب شاحنات بعرض %s م، فلم يُرسم.' % (
                    said_name(choices[0]), _fmt(wide)))
            continue
        door['id'] = '%s_truck_%d' % (room['id'], sum(1 for d in room['doors'] if vehicle_door(d, industrial=True)))
        where = 'باب شاحنات %s × %s م في «%s» على الواجهة %s' % (_fmt(w), _fmt(height), said_name(room), SIDE_AR[found[0]])
        placed[where] = placed.get(where, 0) + 1
    for where, n in placed.items():
        notes.append('افتراض: %s%s%s؛ قيم تخطيطية قابلة للتعديل.' % (
            where, ' (العدد %d)' % n if n > 1 else '',
            '' if named or words else '، لأن المستودع بلا أرصفة تحميل ولا بد أن تدخله شاحنة'))
    at, bare = 0, {side for side in EDGES if not any(_outside_runs(r, rooms, side) for r in halls)} if halls else set()
    for one in words or []:
        _truck_doors_told(one, _wanted_doors([one]), drawn[at:at + one['many']], notes, bare)
        at += one['many']
    return sum(1 for d in drawn if d)


def _truck_doors_told(one, wanted, drawn, notes, bare=()):
    """The note of the doors of one statement of the customer's drawn otherwise than he said: a
    width, a height, a side, or a door missing. ``drawn``: [(width, height, side) or None];
    ``bare``: the sides no hall stands on, where a wider wall would not help."""
    got = [d for d in drawn if d]
    pairs = [(w, d) for w, d in zip(wanted, drawn) if d]
    low = any(w['height'] and abs(w['height'] - d[1]) > 0.05 for w, d in pairs)
    away = [w['sides'] for w, d in pairs if w['sides'] and d[2] not in w['sides']]
    none = list(dict.fromkeys(SIDE_AR[side] for sides in away if set(sides) <= set(bare) for side in sides))
    off = len(got) < len(wanted) or any(w['width'] and abs(w['width'] - d[0]) > 0.05 for w, d in pairs) \
        or any(not set(sides) <= set(bare) for sides in away)
    if not low and not off and not none:
        return
    what = 'ولم يُرسم لأن الجدران الخارجية لا تتسع له بجانب ما عليها من أبواب' if not got else 'والمرسوم ' + ' و'.join(
        'باب بعرض %s م%s%s' % (_fmt(w), ' وارتفاع %s م' % _fmt(h) if one['height'] else '',
                               ' على الواجهة %s' % SIDE_AR[side] if one['sides'] else '') for w, h, side in got)
    here, on = ('الواجهة ', 'عليها') if len(none) < 2 else ('الواجهتين ', 'عليهما') if len(none) == 2 else ('الواجهات ', 'عليها')
    here += ' و'.join(none)
    notes.append('تنبيه: طلبت «%s»، %s%s. %s أو عدّل الطلب.' % (
        one['said'], what, '، لأن %s لا تقع %s صالة تدخلها شاحنة' % (here, on) if none else '',
        ' و'.join(['وسّع الواجهة'] * off + ['اطلب صالة على ' + here] * bool(none) + ['ارفع جدار الدور'] * low)))


def layout_docks(building, requirements, intents, brief=None):
    """Place dock groups on dock zones' exterior walls, and the doors trucks drive in by
    (_truck_doors), deterministic and free.

    Returns (building, notes). The planner's per-zone intents decide which wall
    and how many doors; a confirmed dock total is then met exactly (or reached
    for a minimum) on the frontage the zones offer. Doors that do not fit are
    reported, never squeezed below 12 ft centres.
    """
    out = copy.deepcopy(building)
    template = ground_template(out)
    site = _site(out)
    if template is None or site is None:
        return out, []
    target, exact = dock_target(requirements)
    if sum(1 for lv in out.get('levels') or [] if isinstance(lv, dict) and lv.get('template') == template
           and lv.get('kind') != 'roof') != 1:
        # Docks on a template shared by several storeys would repeat on every one.
        return out, (['تنبيه: الدور الأرضي يشارك قالبه أدوارًا أخرى، فلم تُرتَّب أبواب الأرصفة تلقائيًا؛ '
                      'أضفها للدور الأرضي وحده.'] if intents or target else [])
    rooms = _rooms(out, template)
    by_id = {r.get('id'): r for r in rooms if isinstance(r.get('id'), str)}
    wanted, lorries = {}, [i for i in intents if 'truck_door' in i and i['template'] == template]
    for item in (i for i in intents if 'count' in i):
        room = by_id.get(item['room']) if item['template'] == template else None
        if room is None:
            continue
        edge = item['edge'] if _longest_run(room, rooms, item['edge']) else _best_edge(room, rooms, site)[0]
        if edge is not None:
            wanted[(room['id'], edge)] = wanted.get((room['id'], edge), 0) + item['count']
    named = list(by_id.values())
    zones = [r for r in named if _role(r) in DOCK_ROLES] or [r for r in named if _role(r) == 'staging']
    slots = []
    for room in zones:
        edges = [e for (rid, e) in wanted if rid == room['id']] or [_best_edge(room, rooms, site)[0]]
        for edge in edges:
            run = _longest_run(room, rooms, edge) if edge else None
            if run:
                group = 0 if _role(room) in _INBOUND else 1 if _role(room) in _OUTBOUND else 2
                slots.append(((room['id'], edge), _capacity(run[1] - run[0]), group))
    for key in wanted:  # a planner intent on a non-dock zone keeps its own slot
        if key not in {s[0] for s in slots}:
            run = _longest_run(by_id[key[0]], rooms, key[1])
            slots.append((key, _capacity(run[1] - run[0]), 2))
    caps = {k: c for k, c, _ in slots}
    counts = {k: min(n, caps.get(k, 0)) for k, n in wanted.items()}
    planned, have = sum(wanted.values()), sum(counts.values())
    if target is not None and (have != target if exact else have < target):
        # The planner's counts are already held to each face's capacity: a count over
        # the target can fall short of it once clamped (8 asked on an 8 m face holds
        # 2), and the rest is then placed on the frontage left, never squeezed in.
        if not wanted:
            counts = _allocate(target, slots)
        elif have < target:
            rest = target - have
            for key, cap, _ in sorted(slots, key=lambda s: (s[0] not in wanted, s[2], s[0])):
                take = min(rest, cap - counts.get(key, 0))
                if take > 0:
                    counts[key] = counts.get(key, 0) + take
                    rest -= take
        elif have > target:
            extra = have - target
            for key in sorted(counts, key=lambda k: (-counts[k], k)):
                take = min(extra, counts[key])
                counts[key] -= take
                extra -= take
    placed, notes = 0, []
    for (rid, edge), n in sorted(counts.items(), key=lambda kv: (list(by_id).index(kv[0][0]), EDGES.index(kv[0][1]))):
        if n <= 0:
            continue
        room = by_id[rid]
        existing = room.setdefault('docks', [])
        if not isinstance(existing, list) or any(isinstance(d, dict) and d.get('edge') == edge for d in existing):
            continue  # authored dock data on this wall is never replaced
        run = _longest_run(room, rooms, edge)
        pitch, first = _group(run, n)
        height = _door_height(DOCK_DOOR_H, room, out)
        for k, done in enumerate(range(0, n, MAX_DOCKS_PER_GROUP)):     # one even row, 24 doors to a group
            existing.append({
                'id': 'dock-' + edge.lower() + ('-%d' % (k + 1) if k else ''), 'edge': edge,
                'offset': round(first + done * pitch, 3), 'width': DOCK_DOOR_W, 'height': height,
                'count': min(MAX_DOCKS_PER_GROUP, n - done), 'pitch': pitch})
        placed += n
        name = room.get('name') or rid
        notes.append('افتراض: أبواب أرصفة «%s» على الواجهة %s عددها %d، مقاس الباب %s × %s م وتباعد المراكز %s م '
                     '(الشائع 2.7–3.0 م عرضًا و3.7–4.3 م بين المراكز)؛ قيم تخطيطية قابلة للتعديل.'
                     % (name, SIDE_AR[edge], n, _fmt(DOCK_DOOR_W), _fmt(height), _fmt(pitch)))
    if target is not None and (placed != target if exact else placed < target):
        notes.append('تنبيه: عدد الأرصفة المؤكد %d، ووضع النظام منها %d على الواجهات الخارجية لمناطق الأرصفة '
                     'بتباعد مراكز 3.66 م على الأقل. وسّع واجهة الأرصفة أو عدّل العدد.' % (target, placed))
    _truck_doors(out, rooms, site, lorries, brief, notes,
                 not dock_doors(out) and not target and not any(r.get('docks') for r in rooms) and is_warehouse(out))
    if placed or notes:
        out.setdefault('meta', {}).setdefault('acs_stage_diagnostics', []).append(
            {'code': 'WAREHOUSE_DOCKS_LAID_OUT', 'placed': placed, 'requested': target,
             'planner_intents': planned, 'source': 'system_default'})
    return out, notes


# ------------------------------------------------- trucks and setbacks ----
# QA 2026-12-08 (FE-3): a quick-generated warehouse on a 40 x 60 m plot filled the
# plot (82 % coverage) with its four dock doors on the plot line facing the 30 m
# street: no truck court, and the review only said so «للعلم», in part English,
# citing a US rule. The court now follows the trucks the brief names, the stated
# setbacks are kept where the building fits between them, the building is moved
# for the deepest court the plot allows, and a court shallower than one truck
# (the truck stands outside the plot at the dock) blocks approval on the land the
# brief states, in plain Arabic (blocking_findings).
_ARTICULATED_WORDS = re.compile(r'تريل|مقطور|مفصلي|نقل ثقيل|شاحن\S* ثقيل|trailer|semi|articulated|tractor')
_RIGID_WORDS = re.compile(r'دينا|لوري|بيك ?اب|ونيت|شاحن\S* (?:صغير|خفيف|متوسط)|rigid|lorry|box truck|pickup|\bvan\b')


def trucks(brief):
    """The design truck the brief names: {'kind', 'length', 'court', 'name'}.

    An articulated truck (tractor and semi-trailer) when the brief names one or
    names no kind (the longest truck that reaches a warehouse dock); a rigid lorry
    when it names only rigid ones (دينا، لوري، شاحنات صغيرة). The court in front
    of a dock wall is two truck lengths and COURT_MARGIN_M."""
    text = _folded(brief)[0] if isinstance(brief, str) else ''
    rigid = bool(_RIGID_WORDS.search(text)) and not _ARTICULATED_WORDS.search(text)
    length = RIGID_TRUCK_M if rigid else ARTICULATED_TRUCK_M
    return {'kind': 'rigid' if rigid else 'articulated', 'length': length,
            'court': round(2 * length + COURT_MARGIN_M, 2),
            'name': 'شاحنة صلبة (لوري) بطول %s م' % _fmt(length) if rigid
            else 'شاحنة مفصلية (تريلا) بطول %s م' % _fmt(length)}


# Audit ENG-05: the handling truck and the sprinkler system a brief names (folded text).
# Arabic words are matched only beside a truck word: «موازنة» alone is also a budget.
_VNA_WORDS = re.compile(r'\bvna\b|turret|very narrow aisle|رافع(?:ه|ات)? برجي|ممرات? ضيق(?:ه)? جدا')
_REACH_WORDS = re.compile(r'reach[ -]?(?:truck|forklift)s?|ريتش')
_COUNTERBALANCE_WORDS = re.compile(r'counter ?balance|كاونتر ?بالانس|رافع(?:ه|ات)?(?: شوكي(?:ه|ات)?)? موازن')
_FORKLIFT_WORDS = re.compile(r'forklift|فورك ?لفت|رافع(?:ه|ات) شوكي')
_ESFR_WORDS = re.compile(r'\besfr\b|الاستجابه السريعه المبكره|الاخماد المبكر')


def rack_truck(brief):
    """The truck that works the pallet rack aisles, as the brief names it:
    {'kind', 'aisle', 'name', 'stated'}. The narrowest truck named serves the rack
    aisles (a VNA, then a reach truck, then a counterbalanced forklift); a forklift
    named with no kind is taken as a counterbalanced one and said so; with none
    named, the reach truck's bound."""
    text = _folded(brief)[0] if isinstance(brief, str) else ''
    if _VNA_WORDS.search(text):
        return {'kind': 'vna', 'aisle': VNA_AISLE_MIN, 'name': 'رافعات الممرات الضيقة جدًا (VNA) المذكورة في الوصف',
                'stated': True}
    if _REACH_WORDS.search(text):
        return {'kind': 'reach', 'aisle': PALLET_AISLE_MIN, 'name': 'رافعات الريتش المذكورة في الوصف', 'stated': True}
    if _COUNTERBALANCE_WORDS.search(text):
        return {'kind': 'counterbalance', 'aisle': COUNTERBALANCE_AISLE_MIN,
                'name': 'الرافعات الشوكية الموازنة المذكورة في الوصف', 'stated': True}
    if _FORKLIFT_WORDS.search(text):
        return {'kind': 'forklift', 'aisle': COUNTERBALANCE_AISLE_MIN,
                'name': 'الرافعة الشوكية المذكورة في الوصف (عددناها موازنة عادية لأن نوعها لم يُذكر)', 'stated': True}
    return {'kind': 'reach', 'aisle': PALLET_AISLE_MIN, 'name': 'رافعة ريتش', 'stated': False}


def esfr(brief):
    """True when the brief names ESFR sprinklers (they need 0.91 m above storage)."""
    text = _folded(brief)[0] if isinstance(brief, str) else ''
    return bool(_ESFR_WORDS.search(text))


_STREET_SIDES = (('شمال', 'N'), ('جنوب', 'S'), ('شرق', 'E'), ('غرب', 'W'))


def street_side(brief):
    """The side (N/E/S/W) of the street the brief names, or None (acs_brief_check._street's words)."""
    text = _folded(brief)[0] if isinstance(brief, str) else ''
    for word, side in _STREET_SIDES:
        if re.search(r'شارع[^.\n]{0,40}?(?:من\s+)?(?:جهه\s+)?(?:ال)?' + word, text):
            return side
    return None


_OPPOSITE = {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}


def _every(building):
    """[(template, room)] of every storey the building has, its roof apart."""
    used = dict.fromkeys(lv.get('template') for lv in building.get('levels') or []
                         if isinstance(lv, dict) and lv.get('kind') != 'roof')
    return [(t, r) for t in used if isinstance(t, str) for r in _rooms(building, t)]


def _apart(a, b):
    """The open strip between two rects: 0 where they touch, less where one stands on the other."""
    x = max(a[0], b[0]) - min(a[0] + a[2], b[0] + b[2])
    z = max(a[1], b[1]) - min(a[1] + a[3], b[1] + b[3])
    return max(x, z)


def _buildings(building):
    """The rooms of a plan as the buildings they stand in, the largest first: rooms no person
    could walk between are one building, and so are the storeys over it."""
    every, out = _every(building), []
    for template, room in every:
        rect = _rect(room)
        near = [g for g in out if any(
            _apart(rect, _rect(r)) < (SLOT_M - 1e-6 if t == template else -PIECE_M) for t, r in g)]
        out = [g for g in out if not any(g is n for n in near)] + [sum(near, []) + [(template, room)]]
    size = lambda g: sum(_rect(r)[2] * _rect(r)[3] for _, r in g)
    return [[r for _, r in g] for g in sorted(out, key=lambda g: -size(g))]


def _main(building):
    """The rooms of the warehouse itself: its largest building, any other that is not small beside
    it (SMALL_BUILDING), and what stands free in a court it stands round: a garden or a car park there
    is fitted and moved with the halls. A gatehouse at the street is no part of it."""
    size, found = (lambda g: sum(_rect(r)[2] * _rect(r)[3] for r in g)), _buildings(building)
    main = [g for g in found if size(g) >= SMALL_BUILDING * size(found[0])]
    out, storey = [r for g in main for r in g], {id(r): t for t, r in _every(building)}
    for group in found:
        walls = [_rect(r) for r in out if storey[id(r)] == storey[id(group[0])] and not _open_air_room(r)]
        if walls and not any(group is g for g in main):
            box = [min(r[a] for r in walls) for a in (0, 1)] + [max(r[a] + r[a + 2] for r in walls) for a in (0, 1)]
            out += group if not any(_land_reaches(_rect(r), box, walls) for r in group) else []
    return out


def footprint_of(building, rooms):
    """(x0, z0, x1, z1) of the indoor rooms among ``rooms``, on their lines, or None."""
    boxes = [_rect(r) for r in rooms if not _open_air_room(r)]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes))


def overlaid(building):
    """How many pairs of rooms of one storey stand on each other."""
    out = 0
    for template in building.get('floors') or {}:
        rects = [_rect(r) for r in _rooms(building, template)]
        out += sum(_apart(a, b) < -PIECE_M for i, a in enumerate(rects) for b in rects[i + 1:])
    return out


def clear_apart(building):
    """No room of the plan stands on another."""
    return not overlaid(building)


def metres_by_side(sides):
    """«5 م من كل الجهات», «الشمالية 6 م والشرقية 3 م»."""
    if len(sides) == len(EDGES) and max(sides.values()) - min(sides.values()) < 0.05:
        return '%s م من كل الجهات' % _fmt(sum(sides.values()) / len(sides))
    return ' و'.join('%s %s م' % (SIDE_AR[e], _fmt(sides[e])) for e in EDGES if e in sides)


def drawn_margins(building, brief, setbacks):
    """{edge: metres to the wall's outer face} of the land the planner left free round the
    warehouse, where the brief asks for a setback nobody could read ({} where one was read, or
    none is asked for): what stands for his words until they are."""
    from acs_brief_check import _Reader
    from acs_plot_rules import wall_half
    site, box, said = _site(building), footprint_of(building, _main(building)), _Reader(brief if isinstance(brief, str) else '')
    if setbacks or site is None or box is None or not any(
            not said.negated(m.start(), m.end()) for m in re.finditer('ارتداد', said.low)):
        return {}
    half = wall_half(building)
    left = {'W': box[0], 'N': box[1], 'E': site['w'] - box[2], 'S': site['d'] - box[3]}
    return {e: max(0.0, left[e] - half) for e in EDGES}


def margins_note(building, brief, setbacks):
    """[] or the one note of a setback the brief asks for and nobody read: what stands there now,
    the sides with nothing left named too."""
    left = drawn_margins(building, brief, setbacks)
    if not left:
        return []
    free = {e: v for e, v in left.items() if v >= 0.05}
    none = ' و'.join(SIDE_AR[e] for e in EDGES if e not in free)
    now = metres_by_side(free) if not none else (
        ('%s، ولا شيء من الجهة %s' if free else '%sلا شيء من الجهة %s') % (metres_by_side(free), none))
    return ['تنبيه: ذكر الوصف ارتدادًا لم يتضح مقداره أو جهته، فلم نتحقق منه. المتروك الآن حول المبنى: %s. إن كان المطلوب '
            'غير ذلك فاكتبه بصيغة مثل «الارتداد 5 م من كل الجهات».' % now]


# What the planner drew as a room and is the ground itself: the trucks' yard, the cars' places, a path,
# a ramp, a terrace. A canopy, a porch or a portico is built (_ROOFED_WORDS), and stays a room.
_GROUND_WORDS = frozenset({'yard', 'court', 'apron', 'parking', 'driveway', 'plaza', 'path', 'walkway', 'garden', 'lawn',
                           'playground', 'outdoor', 'outside', 'external', 'exterior', 'setback', 'open_air', 'truck_court',
                           'loading_yard', 'site', 'street', 'sidewalk', 'courtyard', 'forecourt', 'terrace', 'patio', 'deck', 'ramp'})
_ROOFED_WORDS = frozenset({'canopy', 'porch', 'portico', 'arcade', 'colonnade', 'loggia', 'riwaq', 'veranda', 'verandah',
                           'shade', 'pergola'})
GROUND_LEAST_M = 1.0        # a strip of ground narrower than this is not drawn
ROOF_STEP_M = 0.5           # what is cut of a canopy or a portico is cut to whole steps of this
ROOF_FINE_STEP_M = 0.1      # and to these where he confirmed its least area: half a metre may be what it is short of
ROOF_REACH_M = 1.6          # a canopy drawn this far off a dock wall is still that wall's


def _land_reaches(rect, box, halls):
    """Whether the open land round ``box`` (the building's outline) reaches ``rect`` without crossing one of
    ``halls``: it stands in a notch of the building, not in a court the building stands round."""
    lines = [sorted({box[a] - 1, box[a + 2] + 1, rect[a], rect[a] + rect[a + 2], *(v for r in halls for v in (r[a], r[a] + r[a + 2]))})
             for a in (0, 1)]
    middle = lambda cell: [(lines[a][cell[a]] + lines[a][cell[a] + 1]) / 2 for a in (0, 1)]
    holds = lambda r, cell: all(r[a] < v < r[a] + r[a + 2] for a, v in enumerate(middle(cell)))
    free = {(i, j) for i in range(len(lines[0]) - 1) for j in range(len(lines[1]) - 1)
            if min(lines[0][i + 1] - lines[0][i], lines[1][j + 1] - lines[1][j]) > 1e-6 and not any(holds(r, (i, j)) for r in halls)}
    todo = [cell for cell in free if not all(box[a] < v < box[a + 2] for a, v in enumerate(middle(cell)))]
    seen = set(todo)
    while todo:
        i, j = todo.pop()
        more = {(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)} & free - seen
        seen |= more
        todo += more
    return any(holds(rect, cell) for cell in seen)


def ground_apart(building, requirements):
    """(building, aside): ``building`` without the spaces outside it (_outside_space) the planner drew
    as rooms: a truck court, a car park, a ramp, a canopy, a portico. Left among the rooms, one was
    resized with the halls, was pulled against the dock wall over the step it was drawn away from it,
    stood before the docks and was pushed off the land with them, and the order failed. They come
    back once the building stands (ground_back). ``aside``: [{'room', 'box' (the building's outline
    then), 'size' ([w, d], None where no land is left for it), 'step' (what is cut of it is cut to whole
    steps of this), 'built' (it comes back as a room: a roof stands over it, or a confirmed
    requirement counts its role)}]. A court the building stands
    round is part of its plan, and so is the yard between two halls that stand apart; the notch an
    office leaves beside the docks is open land."""
    template, site = ground_template(building), _site(building)
    if template is None or site is None or site_is_building(requirements) or 1 != sum(
            1 for lv in building.get('levels') or [] if isinstance(lv, dict) and lv.get('template') == template):
        return building, []
    counted = {str(q['role']).strip().lower() for q in requirements or [] if isinstance(q, dict) and q.get('role')}
    outside = [r for r in _rooms(building, template) if _outside_space(r) and isinstance(r.get('id'), str)
               and not role_words(r)[1] & {'void', 'atrium', 'mezzanine'}]      # an opening over a hall is inside

    def without(some):
        out = copy.deepcopy(building)
        out['floors'][template]['rooms'] = [r for r in out['floors'][template]['rooms']
                                            if not isinstance(r, dict) or all(r.get('id') != g['id'] for g in some)]
        return out
    out = without(outside)
    box = footprint_of(out, _main(out)) if outside else None
    if box is None:
        return building, []
    halls, blocks = [_rect(r) for r in _rooms(out, template)], _buildings(out)

    def within(g):
        x, z, w, d = _rect(g)
        return (min(x - box[0], z - box[1], box[2] - x - w, box[3] - z - d) >= -PIECE_M
                and all(_apart(_rect(g), r) >= -PIECE_M for r in halls)
                and (1 < sum(any(_apart(_rect(g), _rect(r)) < SLOT_M - 1e-6 for r in block) for block in blocks)
                     or not _land_reaches(_rect(g), box, halls)))
    stays = []                      # of two drawn on each other there, one has the place
    for g in sorted(outside, key=lambda g: _role(g) not in counted):
        if within(g) and all(_apart(_rect(g), _rect(o)) >= -PIECE_M for o in stays):
            stays.append(g)
    outside = [g for g in outside if all(g is not o for o in stays)]
    least = {str(q.get('role') or '').strip().lower() for q in requirements or [] if isinstance(q, dict)
             and q.get('metric') == 'min_space_area_by_role_m2'}
    return without(outside), [
        {'room': copy.deepcopy(g), 'box': box, 'size': list(_rect(g)[2:]), 'step': ROOF_FINE_STEP_M if _role(g) in least else ROOF_STEP_M,
         'built': _role(g) in counted or not (role_words(g)[1] | {_role(g)}) & _GROUND_WORDS or bool(role_words(g)[1] & _ROOFED_WORDS)}
        for g in outside]


def built_area(aside):
    """m2 of the spaces of ``aside`` (ground_apart) that come back as rooms: the review counts them in
    the building's area, so the halls are fitted to the rest of the stated one (fit_to_land)."""
    return math.fsum(item['size'][0] * item['size'][1] for item in aside if item['built'] and item['size'])


def indoor_needs(requirements, aside):
    """``requirements`` without the least area of a role that stands ``aside`` (ground_apart): it is no
    part of the area the halls are fitted to."""
    roles = {_role(item['room']) for item in aside}
    return [q for q in requirements or [] if not (isinstance(q, dict) and q.get('metric') == 'min_space_area_by_role_m2'
                                                  and str(q.get('role') or '').strip().lower() in roles)]


def _beside(rect, was, now):
    """``rect`` moved with the side of the building it stands at: from the outline ``was`` to ``now``."""
    out = list(rect)
    for axis in (0, 1):
        lo, hi = rect[axis], rect[axis] + rect[axis + 2]
        first, last = now[axis] - was[axis], now[axis + 2] - was[axis + 2]
        if hi <= was[axis] + PIECE_M or lo < was[axis + 2] - PIECE_M and abs(lo - was[axis]) <= abs(hi - was[axis + 2]):
            last = first
        out[axis] = lo + last
    return out


def _clear_part(rect, land, taken):
    """The largest part of ``rect`` on ``land`` (x0, z0, x1, z1) that stands on none of ``taken``, or None."""
    x, z, w, d = rect
    parts = [(max(x, land[0]), max(z, land[1]), min(x + w, land[2]), min(z + d, land[3]))]
    for a, b, c, e in taken:
        parts = [part for x0, z0, x1, z1 in parts for part in (
            [(x0, z0, x1, z1)] if min(x1, a + c) - max(x0, a) <= 1e-6 or min(z1, b + e) - max(z0, b) <= 1e-6 else
            [(x0, z0, a, z1), (a + c, z0, x1, z1), (x0, z0, x1, b), (x0, b + e, x1, z1)])]
        parts = [p for p in parts if min(p[2] - p[0], p[3] - p[1]) > 1e-6]
    if not parts or min(parts[0][2] - parts[0][0], parts[0][3] - parts[0][1]) <= 1e-6:
        return None
    x0, z0, x1, z1 = max(parts, key=lambda p: (p[2] - p[0]) * (p[3] - p[1]))
    return [x0, z0, x1 - x0, z1 - z0]


def _whole_place(rect, land, taken, apart):
    """The place nearest ``rect`` on ``land`` that holds it whole, as drawn or turned, on none of
    ``taken`` and out of ``apart``; or None."""
    near, blocks = [], list(taken) + list(apart)
    for turned, (w, d) in enumerate(((rect[2], rect[3]), (rect[3], rect[2]))):
        for x in {land[0], land[2] - w} | {v for a, _, c, _ in blocks for v in (a - w, a, a + c - w, a + c)}:
            for z in {land[1], land[3] - d} | {v for _, b, _, e in blocks for v in (b - d, b, b + e - d, b + e)}:
                if min(x - land[0], z - land[1], land[2] - x - w, land[3] - z - d) >= -1e-6 and all(
                        _apart([x, z, w, d], other) >= -1e-6 for other in blocks):
                    far = abs(x + w / 2 - rect[0] - rect[2] / 2) + abs(z + d / 2 - rect[1] - rect[3] / 2)
                    near.append((round(far, 6), turned, x, z, w, d))
    return list(min(near)[2:]) if near else None


def _before_trucks(rooms, court, truck, whole=True):
    """The land the trucks stand on, before each dock wall (``court`` deep) and each truck's door; not
    ``whole``: before the dock doors alone, whatever else is on their wall."""
    faces = [(r, d['edge'], court, d['offset'], (d['count'] - 1) * (d.get('pitch') or 0.0), DOCK_PITCH_MIN)
             for r in rooms for d in r.get('docks') or [] if isinstance(d, dict) and d.get('edge') in EDGES]
    faces += [(r, door['edge'], truck, door['offset'], 0.0, max(DOCK_PITCH_MIN, door.get('width') or 0.0))
              for r, door in outside_vehicle_doors(rooms)]
    out = []
    for room, edge, deep, first, along, wide in faces:
        x, z, w, d = _rect(room)
        if not whole:
            first, along = first - wide / 2, along + wide
            x, w, z, d = (x + first, along, z, d) if edge in 'NS' else (x, w, z + first, along)
        out.append({'N': [x, z - deep, w, deep], 'S': [x, z + d, w, deep],
                    'W': [x - deep, z, deep, d], 'E': [x + w, z, deep, d]}[edge])
    return out


def stands_before(roof, hall, edge, reach=SLOT_M):
    """Whether ``roof`` is drawn before the wall ``edge`` of ``hall``, at it or within ``reach`` of it."""
    axis = 0 if edge in 'NS' else 1                                 # along the wall
    gap = {'N': hall[1] - roof[1] - roof[3], 'S': roof[1] - hall[1] - hall[3],
           'W': hall[0] - roof[0] - roof[2], 'E': roof[0] - hall[0] - hall[2]}[edge]
    return -SLOT_M <= gap <= reach + 1e-6 and min(roof[axis] + roof[axis + 2], hall[axis] + hall[axis + 2]) - max(roof[axis], hall[axis]) >= GROUND_LEAST_M


def doors_under(rooms, roofs):
    """How many dock doors of ``rooms`` stand whole under one of ``roofs``."""
    under = 0
    for r in rooms:
        for d in r.get('docks') or []:
            if not (isinstance(d, dict) and d.get('edge') in EDGES and type(d.get('count')) is int):
                continue
            axis, half = int(d['edge'] in 'WE'), (d.get('width') or DOCK_PITCH_MIN) / 2.0
            over = [_rect(roof) for roof in roofs if stands_before(_rect(roof), _rect(r), d['edge'], ROOF_REACH_M)]
            for n in range(d['count']):
                at = _rect(r)[axis] + d['offset'] + n * (d.get('pitch') or 0.0)
                under += any(o[axis] <= at - half + 1e-6 and at + half <= o[axis] + o[axis + 2] + 1e-6 for o in over)
    return under


def _over_doors(rooms, rect, axis, low, long, size):
    """Where a roof ``size`` long, drawn at ``rect``, begins in the ``long`` that is free from ``low``: over the
    most whole dock doors of the wall it stands before, then over the most of them, then nearest their middle; the
    middle of where it was drawn, where it stands before none."""
    doors = [(_rect(r)[axis] + d['offset'] + n * (d.get('pitch') or 0.0), (d.get('width') or DOCK_PITCH_MIN) / 2.0)
             for r in rooms for d in r.get('docks') or [] if isinstance(d, dict) and d.get('edge') in ('NS', 'WE')[axis]
             and stands_before(rect, _rect(r), d['edge'], ROOF_REACH_M) for n in range(d['count'])]
    doors = sorted((at, half) for at, half in doors if low <= at <= low + long)
    middle = (doors[0][0] + doors[-1][0]) / 2.0 if doors else rect[axis] + rect[axis + 2] / 2.0

    def worth(begin):
        over = [max(0.0, min(at + half, begin + size) - max(at - half, begin)) / (2 * half) for at, half in doors]
        return sum(part > 1 - 1e-6 for part in over), round(sum(over), 6), -abs(begin + size / 2.0 - middle)
    centres = [middle] + [(a[0] + b[0]) / 2.0 for i, a in enumerate(doors) for b in doors[i:]]
    return max((min(max(c - size / 2.0, low), low + long - size) for c in centres), key=worth)


def _roof_place(item, now, land, taken, rooms=()):
    """(where a canopy or a portico of ``ground_apart`` was drawn, by the building's outline ``now``: at the
    same wall, as far from it and no further past its ends; the part of it that stands there, no larger
    than its 'size', on ``land`` and on none of ``taken``, or None). What has to be cut is cut to whole
    steps, so that the halls fitted to the rest of the stated area do not chase it; made shorter for the stated
    area ('why', roofs_within), it stands over the dock doors of ``rooms``."""
    drawn, was = _rect(item['room']), item['box']
    rect, side = _beside(drawn, was, now), [0, 0]
    for axis in (0, 1):
        lo, hi = drawn[axis], drawn[axis] + drawn[axis + 2]
        side[axis] = -1 if hi <= was[axis] + SLOT_M else 1 if lo >= was[axis + 2] - SLOT_M else 0
    for axis in (0, 1):
        if side[axis] and not side[1 - axis]:       # drawn over the wall by less than a step: at the wall
            over = rect[axis] + rect[axis + 2] - now[axis] if side[axis] < 0 else now[axis + 2] - rect[axis]
            rect[axis] += side[axis] * max(0.0, over)
        elif not side[axis]:
            least = max(rect[axis], now[axis] - max(0.0, was[axis] - drawn[axis]))
            most = min(rect[axis] + rect[axis + 2], now[axis + 2] + max(0.0, drawn[axis] + drawn[axis + 2] - was[axis + 2]))
            rect[axis], rect[axis + 2] = least, most - least
    part = _clear_part(rect, land, taken) if min(rect[2:]) > 0 else None
    wall = next((d['edge'] for r in rooms for d in r.get('docks') or [] if isinstance(d, dict) and d.get('edge') in EDGES
                 and stands_before(rect, _rect(r), d['edge'])), '')
    for axis in (0, 1) if part else ():
        size = part[axis + 2]
        if size < drawn[axis + 2] - 1e-6:
            size = math.floor(size / item['step'] + 1e-6) * item['step']
        size, long = min(size, item['size'][axis]), part[axis + 2]
        if item.get('why') and size < long - 1e-6 and item['why'][1][axis] < drawn[axis + 2] - 1e-6:
            part[axis], part[axis + 2] = _over_doors(rooms, rect, axis, part[axis], long, size), size
            continue
        if wall and wall in ('WE', 'NS')[axis]:                         # what is cut goes on the side away from the wall
            low = wall in 'ES'
        elif part[axis] + long <= now[axis] + 1e-6:
            low = False
        else:
            low = part[axis] >= now[axis + 2] - 1e-6 or part[axis] - rect[axis] <= rect[axis] + rect[axis + 2] - part[axis] - long
        part[axis], part[axis + 2] = part[axis] + (0.0 if low else long - size), size
    return rect, part if part and min(part[2:]) >= min(GROUND_LEAST_M, *drawn[2:]) - 1e-6 else None


def ground_back(building, aside, setbacks=None, court=TRUCK_COURT_MIN, area=None):
    """(building, notes): the spaces outside of ``aside`` (ground_apart) once the building stands. What a
    roof covers comes back first, as a room (_roof_place): on the land and, where the review measures
    it, between the stated ``setbacks``, clear of every room and of the trucks' way to their doors; its
    'size' then says what it kept, for the halls to be fitted again. The open ground is drawn in the
    site, at the wall it was drawn at.
    A car park whose place is no longer free goes whole, as drawn or turned, to the nearest free
    land that is not before the trucks' doors (the ``court``, or a truck's length where the land
    leaves no more). The others, and a car park no land holds, are cut to the land that is free,
    and the customer is told: a space outside never makes the plan fail. ``area``: the stated one, which
    the halls took when they were fitted again beside a roof cut before."""
    template, site = ground_template(building), _site(building)
    if template is None or site is None:
        return building, []
    from acs_brief_check import footprint
    from acs_plot_rules import wall_half
    import acs_residential_access as RA
    out, half = copy.deepcopy(building), wall_half(building)
    floor, plot = out['floors'][template], (0.0, 0.0, site['w'], site['d'])
    keep = {e: v + half for e, v in (setbacks or {}).items() if e in EDGES and _num(v) and v > 0}
    inside = (keep.get('W', 0.0), keep.get('N', 0.0), site['w'] - keep.get('E', 0.0), site['d'] - keep.get('S', 0.0))
    ground = [lv for lv in out['levels'] if isinstance(lv, dict) and lv.get('template') == template][:1]
    now, truck = footprint_of(out, _main(out)), (court - COURT_MARGIN_M) / 2.0
    rooms = _rooms(out, template)
    busy, lanes = [_rect(r) for r in rooms], _before_trucks(rooms, truck, truck, False)
    cut, gone, held, kept, moved, opened, off_lanes, less = [], [], [], [], [], [], False, {}

    def told(room, rect, part, least=PIECE_M, taken=False, why=None):
        """Whether ``room`` is drawn; what was cut of ``rect``, or that it is not there, is told. ``taken``: the
        land holds it, and something else has its place. ``why``: (the reason it was made shorter before it was
        placed, the size it had then); the land may have cut it more, and the size told is the one drawn."""
        if part is None:
            (held if taken else gone).append('«%s»' % said_name(room))
        elif max(abs(a - b) for a, b in zip(part[2:], rect[2:])) >= least:
            by_area = [why and w < d - 1e-6 and p > w - 1e-6 for p, d, w in zip(part[2:], _rect(room)[2:], why[1] if why else (0, 0))]
            by_land = any(not area and d - p >= least - 1e-6 for area, p, d in zip(by_area, part[2:], rect[2:]))
            (less.setdefault((why[0], by_land), []) if any(by_area) else cut).append(
                '«%s» إلى %s × %s م' % (said_name(room), _fmt(part[2]), _fmt(part[3])))
        return part is not None

    def shut(room, others):
        """Whether nobody comes into ``room``, from outside or from the building."""
        return not (room.get('doors') or room['id'] in RA.ways_in(others + [room]) or any(RA._drawn_link(room, o) for o in others))
    for item in aside:
        room = copy.deepcopy(item['room'])
        if not item['built']:
            continue
        land = inside if footprint(dict(out, levels=ground, floors={template: {'rooms': [room]}})) else plot
        rect, part = _roof_place(item, now or item['box'], land, busy, rooms) if item['size'] else (None, None)
        crossed = part is not None and any(_apart(rect, lane) < -1e-6 for lane in lanes)
        over = crossed and 'canopy' in role_words(room)[1]              # the trucks stand under it
        others = busy
        if crossed and not over and not _trucks_under(room):
            part, off_lanes, others = _roof_place(item, now or item['box'], land, busy + lanes, rooms)[1], True, busy + lanes
        if part is not None and any(item.get('front', ())) and not item.get('why'):
            # Cut before to the front the halls had then, not to the land; fitted again, they stand longer.
            whole = _rect(room)[2:]
            free = _roof_place(dict(item, size=whole), now or item['box'], land, others, rooms)[1] or part
            sizes = [size if front and f - p >= ROOF_STEP_M - 1e-6 else w
                     for size, front, f, p, w in zip(item['size'], item['front'], free[2:], part[2:], whole)]
            if sizes != whole:
                item['why'] = ('لأن بقية الغرف تأخذ مساحة المبنى المطلوبة (%s م²)' % _fmt(area), sizes)
                part = _roof_place(item, now or item['box'], land, others, rooms)[1]        # over the dock doors
        if part is not None and _open_air_room(room) and _walls(room) and (over or shut(dict(room, rect=part), floor['rooms'])):
            room['walls'] = 'none'                      # its walls would keep the trucks, or everybody, out
            opened.append(room)
        if part is None and item['size']:               # its place is the trucks' way, or another roof's
            item['taken'] = _roof_place(item, now or item['box'], land, busy[:len(rooms)])[1] is not None
        if part and area:                               # the sides on which the land took nothing from it
            item['front'] = [r - p < ROOF_STEP_M - 1e-6 and p < w - 1e-6 for r, p, w in zip(rect[2:], part[2:], _rect(room)[2:])]
        item['size'] = part and part[2:]
        if told(room, rect, part, ROOF_STEP_M, item.get('taken'), item.get('why')):
            room['rect'] = part
            floor['rooms'].append(room)
            busy.append(part)
    rooms = _rooms(out, template)
    for room in rooms:
        if _open_air_room(room) and room.get('walls') is None and not _walls(room):
            room['walls'] = 'none'                      # as the sheets draw it
        elif (_open_air_room(room) and role_words(room)[1] & _ROOFED_WORDS and _walls(room) and all(room['id'] != i['room']['id'] for i in aside)
              and shut(room, [r for r in rooms if r is not room])):
            room['walls'] = 'none'                      # a roof between two halls, closed to both
            opened.append(room)

    def no_longer_free(item):
        room, rect = item
        part = _clear_part(rect, plot, busy) if 'parking' in role_words(room)[1] else rect
        return part is None or max(abs(a - b) for a, b in zip(part, rect)) >= PIECE_M
    # The car parks that have to move come last, on what the others leave.
    for room, rect in sorted(((i['room'], _beside(_rect(i['room']), i['box'], now or i['box'])) for i in aside if not i['built']),
                             key=no_longer_free):
        if 'parking' in role_words(room)[1] and no_longer_free((room, rect)):
            place = next(filter(None, (_whole_place(rect, plot, busy, _before_trucks(rooms, deep, truck))
                                       for deep in (court, truck))), None)
            if place:
                rect = place
                moved.append(room)
        part = _clear_part(rect, plot, busy)
        if part is not None and min(part[2:]) < min(GROUND_LEAST_M, *rect[2:]) - 1e-6:
            part = None
        if not told(room, rect, part):
            continue
        busy.append(part)
        kept.append(room)
        if not isinstance(out['site'].get('features'), list):
            out['site']['features'] = []
        out['site']['features'].append({
            'id': room['id'], 'name': room.get('name') or 'ساحة', 'role': room.get('role'),
            'rect': [round(v, 3) for v in part],
            'kind': 'garden' if role_words(room)[1] & {'garden', 'lawn'} else 'paving'})
    names = lambda some: ' و'.join(dict.fromkeys('«%s»' % said_name(r) for r in some))
    walled = [r for r in kept if _walls(r)]
    notes = []
    if kept:
        notes.append('افتراض: %s أرض مفتوحة خارج المبنى، فرُسمت ضمن عناصر الموقع ولم تُحسب من مساحة المبنى.%s' % (
            names(kept), ' ولم تُرسم جدران حول %s؛ اطلبها إن أردتها مسوّرة.' % names(walled) if walled else ''))
    if opened:
        notes.append('افتراض: رُسمت %s مفتوحة من كل الجهات بلا جدران، ليمر تحتها الناس والشاحنات؛ اطلب جدرانها إن أردتها.' % names(opened))
    if moved:
        notes.append('نُقلت %s بمقاسها نفسه إلى أقرب أرض خالية تتسع لها، لأن مكانها الأول لم يعد خاليًا كله بعد وضع المبنى.' % names(moved))
    for (why, by_land), some in less.items():
        notes.append('تنبيه: صُغّرت %s، %s%s. زد مساحة المبنى إن أردت غير ذلك.' % (
            ' و'.join(some), why, '، ولتبقى في الأرض الخالية حول المبنى' if by_land else ''))
    if cut:
        notes.append('قُصّت %s، لتبقى في الأرض الخالية حول المبنى%s.' % (
            ' و'.join(cut), ' ولا تقف في طريق الشاحنات إلى أبوابها' if off_lanes else ''))
    if held:
        notes.append('تنبيه: لم تُرسم %s، لأن مكانها أمام أبواب الشاحنات أو تشغله مظلة أخرى. اطلبها عند جدار آخر إن كنت '
                     'تحتاجها.' % ' و'.join(dict.fromkeys(held)))
    if gone:
        notes.append('تنبيه: لم يبق في الأرض مكان لـ%s بعد وضع المبنى، فلم تُرسم. وسّع الأرض أو صغّر المبنى إن كنت '
                     'تحتاجها.' % ' ولـ'.join(dict.fromkeys(gone)))
    return out, notes


def _on_land(rooms, axis, box, half, size):
    """(least, most) shift along ``axis`` that keeps ``rooms`` on the land: their lines, and
    their walls' outer faces unless those stood over its edge by the wall alone."""
    low = -min(_rect(r)[axis] for r in rooms)
    high = size - max(_rect(r)[axis] + _rect(r)[axis + 2] for r in rooms)
    if box:
        least, most = half - box[axis], size - half - box[axis + 2]
        a, b = max(low, least if low > 0 else min(0.0, least)), min(high, most if high < 0 else max(0.0, most))
        if a <= b:
            low, high = a, b
    return low, high


def _placed(building, every, faces, setbacks, margins, site, truck):
    """Where the building stands on its land: {'moves': [(room, [x, z])], 'shift', 'court_short',
    'kept'}. One shift for the warehouse with all its storeys (place_for_truck_court); ``faces``:
    [(room, edge, metres of land kept before it)], ``truck`` of them for one truck. The ``small`` buildings beside it move only to
    stand on the land, between the stated setbacks and clear of it."""
    from acs_plot_rules import wall_half
    half, main = wall_half(building), _main(building)
    moving = [r for r in every if any(r is m for m in main)]
    small = [g for g in _buildings(building) if not any(g[0] is m for m in main)]
    sides = (('W', 'E', site['w']), ('N', 'S', site['d']))
    box, shift, short, kept = footprint_of(building, moving), [0.0, 0.0], False, True
    for axis, (lo_edge, hi_edge, size) in enumerate(sides):
        lo_faces = [_rect(r)[axis] - deep for r, e, deep in faces if e == lo_edge]
        hi_faces = [_rect(r)[axis] + _rect(r)[axis + 2] + deep for r, e, deep in faces if e == hi_edge]
        lo_trucks = [(_rect(r)[axis], min(deep, truck)) for r, e, deep in faces if e == lo_edge]
        hi_trucks = [(_rect(r)[axis] + _rect(r)[axis + 2], min(deep, truck)) for r, e, deep in faces if e == hi_edge]
        low, high = _on_land(moving, axis, box, half, size)
        if low > high + 1e-9:
            short, kept = True, False            # larger than the land: left as it is
            continue
        # The stated setbacks, to the walls' outer faces as the review measures them; and what
        # the planner left for a setback nobody read, where the building still has room for it.
        fronts = {e for _, e, _ in faces}
        left = {e: v for e, v in margins.items() if e not in fronts and v >= 0.05}
        least = dict.fromkeys(left, min(left.values(), default=0.0))
        room_for = []
        for line in ({**left, **setbacks}, {**least, **setbacks}, setbacks) if box else ():
            a = max(low, line[lo_edge] + half - box[axis]) if lo_edge in line else low
            b = min(high, size - line[hi_edge] - half - box[axis + 2]) if hi_edge in line else high
            if a <= b + 1e-6:
                a, b = min(a, b), max(a, b)
                # One truck's length before every dock wall comes before a setback nobody read.
                stands = max([a] + [deep - at for at, deep in lo_trucks]) <= min([b] + [size - at - deep for at, deep in hi_trucks]) + 1e-6
                room_for.append((not stands, len(room_for), a, b))
        if room_for:
            low, high = min(room_for)[2:]
        else:
            kept = kept and not (box and (lo_edge in setbacks or hi_edge in setbacks))
        want_low = -min(lo_faces) if lo_faces else -math.inf
        want_high = size - max(hi_faces) if hi_faces else math.inf
        if max(low, want_low) <= min(high, want_high) + 1e-6:
            s = min(max(0.0, max(low, want_low)), min(high, want_high))
        else:
            short = True
            if lo_faces and hi_faces:            # the deepest court for the shallower side
                s = (want_low + want_high) / 2.0
            else:
                s = high if lo_faces else low
            s = min(max(s, low), high)
        shift[axis] = round(s, 7) + 0.0
    moves = [(r, shift) for r in moving]
    at = lambda room, by: [_rect(room)[0] + by[0], _rect(room)[1] + by[1], *_rect(room)[2:]]
    for group in small:
        own, tries = footprint_of(building, group), []
        for axis, (lo_edge, hi_edge, size) in enumerate(sides):
            low, high = _on_land(group, axis, own, half, size)
            a = max(low, setbacks[lo_edge] + half - own[axis]) if own and lo_edge in setbacks else low
            b = min(high, size - setbacks[hi_edge] - half - own[axis + 2]) if own and hi_edge in setbacks else high
            if a <= b:                                          # and between the stated setbacks
                low, high = a, b
            fits = low <= high
            tries.append([round(min(max(v, low), high), 7) if fits else 0.0 for v in (0.0, shift[axis], low, high)])
        clear = lambda by: min(_apart(at(r, by), at(m, shift)) for r in group for m in moving)
        ways = [[tries[0][0], tries[1][0]], [tries[0][1], tries[1][1]]] + [[x, z] for x in tries[0] for z in tries[1]]
        by = next((w for w in ways if clear(w) >= SLOT_M - 1e-6), ways[0])
        moves += [(r, by) for r in group]
    return {'moves': moves, 'shift': shift, 'court_short': short, 'kept': kept}


def place_for_truck_court(building, requirements, setbacks=None, court=TRUCK_COURT_MIN, margins=None, resized=None):
    """Shift every room (all levels, one offset per axis) so the building keeps the
    stated ``setbacks`` and each dock wall the deepest truck court the plot allows.

    Only when the site is the plot (no confirmed building size); sizes never change.
    Per axis the building stays on the plot, and between the stated setbacks when it
    fits there, to the outer faces of its walls. Within that range one shift gives every
    dock wall the full ``court`` (and a truck's door on grade a truck's length) when it
    can, and otherwise the deepest court for the shallowest dock wall (the
    review then reports what is short). An axis that needs nothing is left as it is.
    ``margins`` (drawn_margins): what the planner left for a setback nobody read, kept where
    there is room. ``resized``: why the rooms were given new sizes before this
    (warehouse_soft_area_fit.fit_to_land), said in the one note with where the building stands.
    """
    out = copy.deepcopy(building)
    template, site = ground_template(out), _site(out)
    if template is None or site is None or site_is_building(requirements):
        return out, _resized_note(out, resized or [], [])
    court = float(court) if _num(court) and court > 0 else TRUCK_COURT_MIN
    setbacks = {s: float(v) for s, v in (setbacks or {}).items() if s in EDGES and _num(v) and v > 0}
    rooms, every = _rooms(out, template), [r for _, r in _every(out)]
    if not every:
        return out, []
    docks = [(room, d['edge']) for room in rooms for d in room.get('docks') or []
             if isinstance(d, dict) and d.get('edge') in EDGES]
    faces = [(room, edge, court) for room, edge in docks]
    faces += [(room, door['edge'], min(court, ARTICULATED_TRUCK_M)) for room, door in outside_vehicle_doors(rooms)]
    way = _placed(out, every, faces, setbacks, margins or {}, site, (court - COURT_MARGIN_M) / 2.0)
    shift, short = way['shift'], way['court_short']
    alone = [r for r, by in way['moves'] if by is not shift and any(by)]
    if not any(shift) and not alone and not resized:
        return out, []
    for room, by in way['moves']:
        for axis in (0, 1):
            if by[axis]:
                room['rect'][axis] = round(room['rect'][axis] + by[axis], 9)
    words = (('شرقًا', 'غربًا'), ('جنوبًا', 'شمالًا'))
    moves = ['%s م %s' % (_fmt(abs(by)), words[axis][by < 0]) for axis, by in enumerate(shift) if abs(by) >= 0.05]
    why = []
    if setbacks and way['kept']:
        why.append('تبقى الارتدادات المذكورة في الوصف (%s)' % metres_by_side(setbacks))
    if docks and not short:
        why.append('تبقى أمام كل واجهة أرصفة ساحة شاحنات بعمق %s م على الأقل داخل الأرض (ضعف طول الشاحنة وهامش 2 م)'
                   % _fmt(court))
    elif docks:
        why.append('تكون ساحة الشاحنات أمام الأرصفة أعمق ما تسمح به الأرض، وهي أقل من %s م المطلوبة' % _fmt(court))
    if resized:
        notes = _resized_note(out, resized, why)
    elif moves:
        notes = ['نُقل المبنى بكل أدواره %s دون تغيير أبعاد الفراغات، لكي %s.' % (
            ' و'.join(moves), ' ولكي '.join(why or ['يبقى داخل حدود الأرض']))]
    else:
        notes = []
    if alone:
        notes.append('نُقل المبنى الصغير المنفصل (%s) دون تغيير مقاساته، لكي يبقى داخل حدود الأرض%s.' % (
            '، '.join(dict.fromkeys('«%s»' % said_name(r) for r in alone)), ' والارتدادات المذكورة' if setbacks else ''))
    out.setdefault('meta', {}).setdefault('acs_stage_diagnostics', []).append(
        {'code': 'WAREHOUSE_TRUCK_COURT_PLACEMENT', 'shift_m': [round(v, 3) + 0.0 for v in shift], 'court_min_m': court,
         'setbacks_m': setbacks, 'court_short': short})
    return out, notes


def _loose_rooms(building):
    """The roofed rooms of the street storey that no wall joins to the largest part of it; a guard's
    room, and what stands with it, is a building of its own at the street."""
    parts = []
    for room in [r for r in _rooms(building, ground_template(building)) if not _open_air_room(r)]:
        rect = _rect(room)
        near = [g for g in parts if any(max(a, b) <= PIECE_M and min(a, b) < -PIECE_M for a, b in (
            (max(rect[0], o[0]) - min(rect[0] + rect[2], o[0] + o[2]), max(rect[1], o[1]) - min(rect[1] + rect[3], o[1] + o[3]))
            for o in map(_rect, g)))]
        parts = [g for g in parts if not any(g is n for n in near)] + [sum(near, []) + [room]]
    parts.sort(key=lambda g: -sum(_rect(r)[2] * _rect(r)[3] for r in g))
    return [r for g in parts[1:] if not any(_is_guard(r) for r in g) for r in g]


def _resized_note(building, resized, why):
    """[] or the note of a building whose rooms were all given new sizes together. It is said to be
    one connected building only where its rooms meet."""
    if not resized:
        return []
    loose = ' و'.join(dict.fromkeys('«%s»' % said_name(r) for r in _loose_rooms(building)))
    return ['ضُبطت مقاسات فراغات المبنى معًا%s، لكي %s.%s مقاسات الدرج والمصعد ودورات المياه وغرفة الحارس لا تتغير إلا ما '
            'يلزم؛ راجع المقاسات.' % ('' if loose else ' وبقي مبنى واحدًا متصلًا', ' ولكي '.join(list(resized) + why),
                                      ' وبين %s وبقية المبنى فراغ مكشوف؛ قرّبها إن أردت مبنى واحدًا متصلًا.' % loose if loose else '')]


# ------------------------------------------------------------ openings ----
# QA 2026-12-08 (FE-4): the quick-generated warehouse had no door at all but its
# four dock doors: no personnel exit from its 1,500 m2 hall, and its office, prayer
# room, WCs and guard room had no door or window. The planner is told to emit no
# doors or windows (PLANNING_SYSTEM) and nothing placed them; the review's topology
# stayed NOT_VERIFIED with no word to the owner. place_openings fills them
# deterministically and free; blocking_findings names what a plan still lacks.
ROOM_DOOR_W, ROOM_DOOR_H = 0.9, 2.1       # an office or WC door (acs_floor_layout's)
EXIT_DOOR_W = 1.0                          # a 1.0 m leaf leaves >= 0.81 m clear (IBC 1010.1.1)
WINDOW = (1.2, 1.2, 0.9)                   # width, height, sill of a room's window
WC_WINDOW = (0.6, 0.6, 1.6)                # a WC's high window
DOOR_RUN_MIN = 1.1                         # wall a 0.9 m door needs, with 0.1 m each side
_PASS_ROLES = frozenset({'corridor', 'lobby', 'entrance', 'circulation', 'foyer', 'reception', 'hall'})
_OUTSIDE_FIRST = re.compile(r'guard|security|gatehouse|حارس|حراس|(?<!ا)بواب|الامن\b')   # a guard room opens to the gate («أبواب» is no doorman)
_ENTRY_ROLES = ('lobby', 'entrance', 'reception', 'foyer', 'corridor', 'office', 'admin', 'staff')
_NO_WINDOW = frozenset({'storage', 'cold', 'cold_storage', 'freezer', 'electrical', 'plant', 'pump', 'server',
                        'it', 'charging', 'stairs', 'stair', 'elevator', 'lift', 'corridor', 'circulation',
                        'shaft', 'duct', 'void'})
_WC = re.compile(r'bath|toilet|wc\b|restroom|ablution|wudu|دوره مياه|دورات مياه|حمام|مرحاض|مغاسل|وضوء')
_NOT_A_ROOM = frozenset({'roof_deck', 'void', 'shaft', 'duct'})


def _walls(room):
    from acs_residential_access import industrial_wall
    return {side for side in EDGES if industrial_wall(room, side)}


def _open_air_room(room):
    from acs_geometry_contract import open_air
    return open_air(room)


def _edge_line(rect, side):
    x, z, w, d = rect
    return {'N': (z, x, x + w), 'S': (z + d, x, x + w), 'W': (x, z, z + d), 'E': (x + w, z, z + d)}[side]


def _shared(a, b):
    """[(side of a, lo, hi)] stretches (absolute u) of a's edges that b lies across."""
    out = []
    for side in EDGES:
        line, lo, hi = _edge_line(_rect(a), side)
        line2, lo2, hi2 = _edge_line(_rect(b), _OPPOSITE[side])
        if abs(line - line2) <= 1e-4 and min(hi, hi2) - max(lo, lo2) > 1e-4:
            out.append((side, max(lo, lo2), min(hi, hi2)))
    return out


def _words(room):
    return _folded('%s %s %s' % (room.get('role') or '', room.get('name') or '', room.get('id') or ''))[0]


# How the name of a store, a workshop or a factory begins. What follows says what is kept or made there:
# «ورشة البوابات» is no doorman's room and «مخزن المغاسل» no washroom (26 Dec 2026).
_HEAD = r'^(?:(?:ال)?(?:منطقه|قسم|مبني|غرفه|مساحه|ركن) )?(?:ال)?'
_WORKS_NAME = re.compile(_HEAD + r'(?:مخزن|مخازن|مستودع|تخزين|ورش|مصنع|هنقر|هنجر|عنبر|معرض'
                                 r'|صاله (?:ال)?(?:انتاج|تصنيع|تجميع|تركيب|تعبئه|تغليف|تخزين|عرض|بوابات))|workshop|hangar')
_TRUCK_WAY = re.compile(r'^(?:(?:ال)?(?:منطقه|قسم) )?(?:ال)?(?:ممر|طريق|مسار|بوابه) .*(?:تحميل|تنزيل|رافع|شاحن|شحن|استلام)|loading|forklift')


def _name(room):
    return _folded(str(room.get('name') or ''))[0].strip()


def _goods_hall(room):
    """A room whose role says goods or work: a store, a dock, a workshop, not the office of one."""
    from acs_plan_integrity import VEHICLE_ROLES
    words = role_words(room)[1]
    return _role(room) in VEHICLE_ROLES - _PASS_ROLES or bool(
        words & (_PRODUCTION_WORDS | {'storage', 'store', 'warehouse'}) and not words & {'office', 'manager'})


def _called(room, words):
    """True for a role that ends in one of ``words``: a warehouse_guard and a storage_wc, not a security_store."""
    role = [w for w in re.split(r'[\s_-]+', _folded(str(room.get('role') or ''))[0]) if w not in ('room', 'area', 'block')]
    return bool(role and words.search(role[-1]))


def _named(room, words):
    """True for a name (or id) with one of ``words``, where the role is not one of goods or work and the name
    does not begin as a store's or a workshop's."""
    return bool(words.search(_words(room))) and not _goods_hall(room) and not _WORKS_NAME.search(_name(room))


def _is_wc(room):
    return _called(room, _WC) or _named(room, _WC)


def _is_guard(room):
    """The trucks' own way or gate, drawn as a passage, and the repair of gates are nobody's room; the guard's
    room beside that gate is his."""
    return _called(room, _OUTSIDE_FIRST) or _named(room, _OUTSIDE_FIRST) and not (
        _role(room) in _PASS_ROLES and _TRUCK_WAY.search(_name(room)) or re.match('(?:ال)?صيانه (?:ال)?بوابات', _name(room)))


def _taken(room, side):
    """(lo, hi) offsets of the openings and dock doors already on one edge of a room."""
    spans = []
    for kind in ('doors', 'windows'):
        for o in room.get(kind) or []:
            if isinstance(o, dict) and o.get('edge') == side and _num(o.get('offset')) and _num(o.get('width')):
                spans.append((o['offset'] - o['width'] / 2, o['offset'] + o['width'] / 2))
    for d in room.get('docks') or []:
        if isinstance(d, dict) and d.get('edge') == side and _num(d.get('offset')) and _num(d.get('width')):
            pitch = d.get('pitch') if _num(d.get('pitch')) else 0.0
            n = d['count'] if type(d.get('count')) is int and d['count'] > 0 else 1
            spans.append((d['offset'] - d['width'] / 2, d['offset'] + pitch * (n - 1) + d['width'] / 2))
    return spans


def _free(lo, hi, spans, gap):
    """Free (lo, hi) parts of [lo, hi] at least ``gap`` from every span."""
    out, cursor = [], lo
    for a, b in sorted(spans):
        if a - gap > cursor:
            out.append((cursor, min(hi, a - gap)))
        cursor = max(cursor, b + gap)
    if cursor < hi:
        out.append((cursor, hi))
    return [(a, b) for a, b in out if b - a > 1e-6]


def _put(room, kind, side, centre, size, extra):
    """Write one opening at ``centre`` (an offset along the edge) on a room."""
    width, height = size[0], size[1]
    record = {'id': '%s_%s_%d' % (room['id'], 'door' if kind == 'doors' else 'window', len(room[kind]) + 1),
              'edge': side, 'offset': round(centre, 4), 'width': width, 'height': height}
    if kind == 'windows':
        record['sill'] = size[2]
    else:
        record['material'] = 'wood'
    record.update(extra)
    room[kind].append(record)
    return record


def _door_on(room, side, lo, hi, width, extra, gap=0.3, margin=0.2, toward=0):
    """A door of ``width`` in the longest free part of [lo, hi] (offsets) of one edge, clear of
    the openings already there and with ``margin`` of wall to spare; None when none fits. It
    stands in the middle, or up to 0.05 m from the end ``toward`` (-1 the low one, 1 the high)."""
    parts = [(a, b) for a, b in _free(lo, hi, _taken(room, side), gap) if b - a >= width + margin - 1e-9]
    if not parts:
        return None
    a, b = max(parts, key=lambda p: (round(p[1] - p[0], 3), -p[0]))
    at = width / 2 + min(0.05, max(0.0, b - a - width))
    centre = a + at if toward < 0 else b - at if toward > 0 else (a + b) / 2
    return _put(room, 'doors', side, centre, (width, ROOM_DOOR_H if width < 1.5 else 2.4), extra)


def _outside_runs(room, rooms, side):
    """Offsets (lo, hi) of one edge with no indoor room across it."""
    others = [o for o in rooms if o is not room and not _open_air_room(o)]
    return exterior_runs(room, others + [room], side)


def _way_out_runs(room, rooms, side):
    """``_outside_runs`` without what looks at another indoor room across a slot nobody walks
    through (SLOT_M): a door out drawn there leads nowhere, and the review refuses it."""
    line, lo, _ = _edge_line(_rect(room), side)
    sign, slots = 1 if side in ('S', 'E') else -1, []
    for other in rooms:
        if other is not room and not _open_air_room(other):
            line2, lo2, hi2 = _edge_line(_rect(other), _OPPOSITE[side])
            if -1e-4 <= sign * (line2 - line) < SLOT_M - 1e-6:
                slots.append((lo2 - lo, hi2 - lo))
    return [part for a, b in _outside_runs(room, rooms, side) for part in _free(a, b, slots, 0.0)]


def _forklift_room(room):
    """A hall a forklift works in, by its role and size alone: no office, no passage, no washroom,
    no stair, and at least FORKLIFT_ROOM_M each way."""
    role, rect = _role(room), _rect(room)
    return (rect is not None and min(rect[2:]) >= FORKLIFT_ROOM_M and not core_kind(room) and role not in _PASS_ROLES
            and role not in _ADMIN_ROLES and role not in _OFFICE_ROLES and not _is_wc(room)
            and not _is_guard(room))


# Rooms of people and of the building's plant: no truck drives into one, whatever its size.
_NO_TRUCK = frozenset({'electrical', 'electric', 'transformer', 'generator', 'substation', 'mechanical', 'plant', 'pump',
                       'tank', 'server', 'data', 'service', 'utility', 'mosque', 'canteen', 'cafeteria', 'dining',
                       'kitchen', 'pantry', 'locker', 'lockers', 'changing', 'rest', 'lounge', 'aid', 'clinic',
                       'training', 'office', 'manager', 'driver', 'laboratory', 'lab'})
_NO_TRUCK_ROLES = every_word({'prayer_room', 'waiting_room', 'break_room', 'control_room'})
_HALL_NAME = re.compile(r'(?<!\w)(?:ال)?(?:ورش|هنقر|هنجر|عنبر|صاله(?! ?(?:ال)?(?:استقبال|انتظار|مدخل|دخول|مراجع|عملاء|زوار|موظف'
                        r'|عمال|طعام|اجتماع|جلوس)))')


def _truck_hall(room):
    """2 for a hall a truck may drive into, 0 for a room of people or of plant, 1 where the planner's word
    leaves it open: a corridor or a maintenance room that its name does not call a workshop, a hall or a
    loading way, and a hall narrower than the door itself."""
    role, words = role_words(room)
    if core_kind(room) or _is_wc(room) or _is_guard(room):
        return 0
    if not _goods_hall(room):
        if role in _NO_TRUCK_ROLES | _OFFICE_ROLES | _ADMIN_ROLES - {'maintenance'} or words & _NO_TRUCK:
            return 0
        if role in _PASS_ROLES | {'maintenance'} and not any(
                names.search(_name(room)) for names in (_WORKS_NAME, _HALL_NAME, _TRUCK_WAY)):
            return 1
    return 2 if min(_rect(room)[2:]) >= TRUCK_DOOR_W else 1


# ------------------------------------------ a stair's landing end ----
# A stair of two flights has its floor landing at one short end of its room, the same end on
# every storey. The doors were chosen a storey at a time: a corridor met the stair at its front
# upstairs while the ground door opened at its back, into the store behind it, and a corridor
# that met the stair in the middle of its long side opened onto the steps. Every such building
# was refused (2026-12-26). One end is chosen for all the storeys now, every door of the stair
# stands on its floor landing, and a corridor that stops short of it is carried to it.
LOBBY_W = 1.5             # the strip carried to a landing: 1.2 m clear between 0.3 m walls
LOBBY_LEAVES_M = 2.7      # the least side a room keeps after giving that strip, wall to wall
LOBBY_NAME = 'ردهة الدرج'


def _storey_order(building):
    """The template of each occupied storey, lowest first (one drawn on several is there for each)."""
    rows = [lv for lv in building.get('levels') or [] if isinstance(lv, dict) and lv.get('kind') != 'roof'
            and lv.get('template') in (building.get('floors') or {})]
    return [lv['template'] for lv in sorted(rows, key=lambda lv: lv['index'] if _num(lv.get('index')) else 0)]


def _landing_runs(building, stair, end, place):
    """{side: (lo, hi, toward)}: the parts of a stair room's walls (offsets) where a whole door
    opens onto the floor landing at its short end ``end``, and the end of each a door stands at
    (_door_on). ``place``: 'bottom', 'middle' or 'top' of the storeys the stair joins: no flight
    goes down from the lowest and none goes up from the highest, so one long side of each is
    free further along (acs_life_safety._door_onto measures the same)."""
    import acs_drafting_standards as STD
    import acs_life_safety as LS
    from acs_plot_rules import wall_half
    code, half = STD.STAIR['general'], wall_half(building, stair)
    rect, rise = _rect(stair), building.get('floor_height')
    along = 0 if end in ('W', 'E') else 1
    length, span = rect[2 + along] - 2 * half, rect[3 - along] - 2 * half
    need = LS._needed(stair, set(), None, float(rise) if _num(rise) and rise > 0 else 3.2, span,
                      code['riser_max_m']['value'], code['tread_min_m']['value'],
                      code.get('width_min_small_m', code['width_min_m'])['value'], code['width_min_m']['value'])[0]
    deep = LS.FLOOR_LANDING_MIN_M + max(0.0, length - need) + LS.DOOR_OVERLAP_M      # the landing with legal flights
    low = end in ('W', 'N')
    first, second = {'W': 'NS', 'E': 'SN', 'N': 'WE', 'S': 'EW'}[end]     # the flight up is on the first
    out = {end: (half, half + span, 0)}
    for side in (first, second):
        reach = deep
        if place == 'bottom' and side == second:
            reach = max(deep, 0.6 * length)
        elif place == 'top' and side == first:
            reach = max(deep, min(0.6 * length, LS.FLOOR_LANDING_MIN_M - 0.1 + ROOM_DOOR_W))
        reach = min(reach, length)
        out[side] = (half, half + reach, -1) if low else (half + length - reach, half + length, 1)
    return out


def _landing_ways(rooms, stair, runs):
    """[(room, side, lo, hi, toward)]: what lies across each part of ``runs`` a door fits in
    (offsets on the stair's walls), a passage first, then the open floor, then a walled room."""
    out = []
    for other in rooms:
        if other is stair or _open_air_room(other) or _role(other) in _NOT_A_ROOM or core_kind(other) or _is_wc(other):
            continue
        for side, lo, hi in _shared(stair, other):
            if side not in runs:
                continue
            start = _edge_line(_rect(stair), side)[1]
            a, b, toward = runs[side]
            line, lo2, hi2 = _edge_line(_rect(other), _OPPOSITE[side])
            edge = 0.1 if _walls(other) else 0.0         # the jamb stands clear of the room's own corner
            a, b = max(a, lo - start, lo2 + edge - start), min(b, hi - start, hi2 - edge - start)
            if b - a >= ROOM_DOOR_W - 1e-9:
                good = 4 if _role(other) in _PASS_ROLES else 3 if len(_walls(other)) < 4 else 1
                out.append((good, other, side, a, b, toward))
    return sorted(out, key=lambda w: (-w[0], round(w[3] - w[4], 3), EDGES.index(w[2]), str(w[1].get('id'))))


def _landing_outside(building, rooms, stair, runs):
    """[(side, lo, hi, toward)] parts of ``runs`` with land of the plot before them to step out on."""
    site, out = _site(building), []
    for side, (a, b, toward) in runs.items():
        x, z, w, d = _rect(stair)
        before = None if site is None else {'N': z, 'W': x, 'S': site['d'] - z - d, 'E': site['w'] - x - w}[side]
        if before is not None and before < SLOT_M:
            continue
        for lo, hi in _way_out_runs(stair, rooms, side):
            if min(b, hi) - max(a, lo) >= ROOM_DOOR_W - 1e-9:
                out.append((side, max(a, lo), min(b, hi), toward))
    return out


def _lobby(rooms, stair, runs, least):
    """(room, its new rect, the strip's rect): the strip LOBBY_W wide along the stair's long side
    that a room between the landing and a passage gives, so the passage reaches the landing; None
    when no room can. ``least``: {role: m2} the customer asked for: such a room keeps them."""
    best = None
    for good, room, side, a, b, _ in _landing_ways(rooms, stair, runs):
        rect = _rect(room)
        across = 0 if side in ('W', 'E') else 1
        if good != 1 or rect[2 + across] - LOBBY_W < LOBBY_LEAVES_M or side not in runs or runs[side][2] == 0:
            continue
        rest, strip = list(rect), list(rect)
        strip[2 + across], rest[2 + across] = LOBBY_W, rect[2 + across] - LOBBY_W
        if side in ('E', 'S'):
            rest[across] = rect[across] + LOBBY_W
        else:
            strip[across] = rect[across] + rect[2 + across] - LOBBY_W
        area = sum(_rect(r)[2] * _rect(r)[3] for r in rooms if _role(r) == _role(room)) - strip[2] * strip[3]
        if _role(room) in least and area < least[_role(room)] - 1e-6:
            continue
        beside = {'rect': strip}
        meets = [r for r in rooms if r is not room and r is not stair and (_role(r) in _PASS_ROLES or len(_walls(r)) < 4)
                 and not _open_air_room(r) and any(hi - lo >= DOOR_RUN_MIN - 1e-9 for _, lo, hi in _shared(beside, r))]
        if meets:
            key = (strip[2] * strip[3], str(room.get('id')))
            if best is None or key < best[0]:
                best = (key, room, rest, strip)
    return best and best[1:]


def _stair_landings(building, requirements, notes):
    """{id(stair room): its landing runs}, one end for every storey of each stair. The end where the
    worst storey is entered best is taken: from a passage, the open floor, a strip carried to it
    or the land outside, and last another room. The strip is drawn here (_lobby), and told. A
    stair with a door or a landing end already written keeps its end; one no end of which has
    a way in on every storey keeps the doors its storeys give it, and the review says it."""
    from acs_core_align import cores
    from acs_plan_drafting import _entry_end
    order, out = _storey_order(building), {}
    if len(order) < 2:
        return out
    least = {}
    for row in requirements or []:
        if isinstance(row, dict) and row.get('metric') == 'min_space_area_by_role_m2' and _num(row.get('expected')):
            least[_folded(str(row.get('role') or ''))[0]] = row['expected']
    shafts = {}
    for row in cores(building):
        if row['kind'] == 'stairs' and row['template'] in order and isinstance(row['room'].get('id'), str):
            shafts.setdefault(row['core'], {}).setdefault(row['template'], row['room'])
    ground = ground_template(building)
    for storeys in shafts.values():
        run = [t for t in order if t in storeys]
        if len(run) < 2:
            continue
        w, d = _rect(storeys[run[0]])[2:]
        ends = 'WENS' if abs(w - d) <= 0.0025 else 'WE' if w > d else 'NS'
        fixed = {_entry_end(r, max(w, d) == w, r.get('stair') or {}) for r in storeys.values()
                 if r.get('doors') or (r.get('stair') or {}).get('floor_landing_end') in EDGES}
        best = None
        for end in ends:
            if fixed and end not in fixed:
                continue
            plan, score = {}, []
            for template in dict.fromkeys(run):
                place = 'middle' if run.count(template) > 1 else 'bottom' if template == run[0] else \
                    'top' if template == run[-1] else 'middle'
                stair, rooms = storeys[template], [r for r in _rooms(building, template) if isinstance(r.get('id'), str)]
                runs = _landing_runs(building, stair, end, place)
                ways = _landing_ways(rooms, stair, runs)
                good, strip = ways[0][0] if ways else 0, None
                if good < 2 and template == ground and _landing_outside(building, rooms, stair, runs):
                    good = 2
                elif good < 2:
                    strip = _lobby(rooms, stair, runs, least)
                    good = 2 if strip else good
                score.append(good)
                plan[template] = (stair, runs, strip)
            key = (min(score), sum(score))
            if best is None or key > best[0]:
                best = (key, plan)
        if best is None or not best[0][0]:
            continue
        for template, (stair, runs, strip) in best[1].items():
            out[id(stair)] = runs
            if strip:
                room, rest, rect = strip
                ids = {r.get('id') for r in _rooms(building, template)}
                name = next(n for n in ['stair_lobby'] + ['stair_lobby_%d' % n for n in range(2, 99)] if n not in ids)
                room['rect'] = rest
                building['floors'][template]['rooms'].append(
                    {'id': name, 'role': 'corridor', 'name': LOBBY_NAME, 'walls': 'full', 'rect': rect})
                _one_line(_rooms(building, template))
                notes.append('أُضيفت «%s» بعرض %s م من «%s» في %s، ليصل الممر إلى بسطة الدرج لا إلى درجاته؛ راجع مقاس '
                             'الغرفة.' % (LOBBY_NAME, _fmt(LOBBY_W), said_name(room), _storey_said(building, template)))
    return out


def _storey_said(building, template):
    """The storeys a template draws, as the notes call them."""
    from acs_storey_names import floors_text
    return floors_text(sorted(lv['index'] for lv in building.get('levels') or [] if isinstance(lv, dict)
                              and lv.get('template') == template and type(lv.get('index')) is int)) or 'هذا الدور'


def _pockets(rooms, walls, met):
    """[[room]]: the groups of open zones that are not the open floor of their storey, zones with no
    wall between them being one group. The open floor is the group with the largest zone among
    those ``met`` holds for (the stair arrives in them; None: any), and any with a door or a dock."""
    left = [r for r in rooms if len(walls[id(r)]) < 4 and not _open_air_room(r) and _role(r) not in _NOT_A_ROOM]
    groups = []
    while left:
        group = [left.pop(0)]
        for one in group:
            for other in [r for r in left if any(
                    hi - lo >= SLOT_M and side not in walls[id(one)] and _OPPOSITE[side] not in walls[id(r)]
                    for side, lo, hi in _shared(one, r))]:
                left.remove(other)
                group.append(other)
        groups.append(group)
    size = lambda group: max(_rect(r)[2] * _rect(r)[3] for r in group)
    floor = max([g for g in groups if met is None or any(met(r) for r in g)], key=size, default=None)
    return [g for g in groups if g is not floor and not any(r.get('doors') or r.get('docks') for r in g)]


def _template_openings(rooms, ground, notes, landings=None, outside_of=None):
    """Doors and windows for one storey's rooms (in place); returns the rooms given doors.
    ``landings``: {id(stair room): where its doors may stand} (_stair_landings); ``outside_of``:
    (stair room, runs) -> where its landing has land outside (_landing_outside)."""
    landings = landings or {}
    walls = {id(r): _walls(r) for r in rooms}
    # Walled rooms (an office, a WC, a guard room); those walled on every side need a door.
    walled = [r for r in rooms if walls[id(r)] and _role(r) not in _NOT_A_ROOM and not _open_air_room(r)]
    enclosed = [r for r in walled if len(walls[id(r)]) == 4]
    # A truck door leads from the yard: the hall it is in still needs a door for people.
    todo = [r for r in enclosed if all(vehicle_door(d, industrial=True) for d in r.get('doors') or [])]
    if not todo and all(isinstance(r.get('doors'), list) and isinstance(r.get('windows'), list) for r in rooms):
        return []
    for r in rooms:
        for kind in ('doors', 'windows'):
            if not isinstance(r.get(kind), list):
                r[kind] = []
    shut = {id(r) for r in enclosed}
    # The open floor, rooms open on a side, and rooms that already have a door are reached; a
    # storey above the ground is reached by its stair (its lift where it has none).
    reached = {id(r) for r in rooms if not any(r is t for t in todo)}
    arrivals = [] if ground else ([r for r in todo if core_kind(r) == 'stairs']
                                  or [r for r in todo if core_kind(r) == 'lift'])
    reached |= {id(r) for r in arrivals}
    opened = []

    def between(room, other):
        """[(side of room, lo, hi, margin, toward)] where a door between the two may stand: a stair's
        floor landing alone where one of them is a stair with its end chosen."""
        for stair, across in ((room, other), (other, room)):
            if id(stair) in landings:
                rows = []
                for _, _, side, a, b, toward in _landing_ways([across], stair, landings[id(stair)]):
                    start = _edge_line(_rect(stair), side)[1]
                    rows.append((side if stair is room else _OPPOSITE[side], start + a, start + b, 0.0, toward))
                return rows
        return [(side, lo, hi, 0.2, 0) for side, lo, hi in _shared(room, other)]

    # An open zone shut in by walled rooms (a corridor open on its sides between two offices and
    # the stair) is not the open floor: it needs a way in of its own, as a walled room does.
    pockets = [] if not ground and not arrivals else _pockets(
        rooms, walls, None if ground else lambda r: any(between(a, r) for a in arrivals))
    for part in pockets:
        for r in part:
            reached.discard(id(r))
            walls[id(r)] = set(EDGES)

    def into(other):
        """How good a way in ``other`` is: the open floor, a passage, a stair, another room."""
        if id(other) not in reached or id(other) in shut and (_is_wc(other) or (
                core_kind(other) == 'lift' and not any(other is r for r in arrivals))):
            return None
        return (3 if id(other) not in shut else 2 if _role(other) in _PASS_ROLES
                else 1 if core_kind(other) else 0)

    def link(room, least):
        """A door from ``room`` into the best room beside it that is reached already and at least
        ``least`` good a way in (into)."""
        best = None
        for other in rooms:
            way = into(other) if other is not room else None
            if way is None or way < least:
                continue
            for side, lo, hi, margin, toward in between(room, other):
                if side not in walls[id(room)] or hi - lo < ROOM_DOOR_W + margin - 1e-9:
                    continue
                key = (way, round(hi - lo, 3), -EDGES.index(side), [-v for v in _rect(other)], other['id'])
                if best is None or key > best[0]:
                    best = (key, other, side, lo, hi, margin, toward)
        if best is None:
            return False
        _, other, side, lo, hi, margin, toward = best
        origin = _edge_line(_rect(room), side)[1]
        if _door_on(room, side, lo - origin, hi - origin, ROOM_DOOR_W, {'to': other.get('id')}, margin=margin,
                    toward=toward) is None:
            return False
        entered.append(other)
        return True

    def outside(room, width=ROOM_DOOR_W, extra=None):
        if id(room) in landings:
            return any(_door_on(room, side, lo, hi, width, dict({'to': 'outside'}, **(extra or {})), margin=0.0, toward=toward)
                       for side, lo, hi, toward in (outside_of(room, landings[id(room)]) if outside_of else ()))
        for side in sorted(walls[id(room)], key=EDGES.index):
            for lo, hi in sorted(_way_out_runs(room, rooms, side), key=lambda r: r[0] - r[1]):
                if _door_on(room, side, lo, hi, width, dict({'to': 'outside'}, **(extra or {}))):
                    return True
        return False

    # The doors follow the plan, not the order its rooms are listed in: every room opens into the
    # open floor or a passage beside it; then a passage into the stair; then a room with no
    # passage beside it into the stair, the largest first; and last a room into another room.
    pending, entered = sorted(todo + [r for part in pockets for r in part], key=lambda r: (*_rect(r)[:2], r['id'])), []
    size = lambda r: -_rect(r)[2] * _rect(r)[3]

    def step():
        if ground:
            for room in pending:
                if _is_guard(room) and outside(room):
                    return room
        for some, least in ((pending, 2), ([r for r in pending if _role(r) in _PASS_ROLES], 1),
                            (sorted(pending, key=size), 1), (pending, 0)):
            for room in some:
                if not (any(room is r for r in arrivals) and least < 2) and link(room, least):
                    return room
        # A room no reached room touches opens to the outside (a gatehouse, a block on the
        # plot's edge); the rooms behind it then open into it.
        return next((r for r in pending if ground and outside(r)), None)

    while pending:
        room = step()
        if room is None:
            break
        mates = next((part for part in pockets if any(room is r for r in part)), [room])
        reached |= {id(r) for r in mates}
        opened.append(room)
        # A stair a room upstairs opened into has its door.
        pending = [r for r in pending if all(r is not m for m in mates) and not (
            any(r is a for a in arrivals) and any(r is e for e in entered))]
    pending = [r for r in pending if not any(r is e for e in entered)]
    if ground:
        # People from upstairs do not leave through a store or an office alone: a stair whose
        # landing opens into neither a passage nor the open floor gets its own door out.
        for stair in [r for r in opened if id(r) in landings]:
            if not any(way[0] > 1 for way in _landing_ways(rooms, stair, landings[id(stair)])) \
                    and not any(d.get('to') == 'outside' for d in stair['doors']):
                outside(stair)
        # One personnel entrance into the office block, where it has an outside wall.
        block = [r for r in walled + [r for part in pockets for r in part] if _role(r) in _ENTRY_ROLES and id(r) in reached
                 and not _is_guard(r) and not _is_wc(r)]
        has_door = any(any(r is b for b in block) for r, _ in personnel_exits_of(rooms))
        for role in _ENTRY_ROLES:
            if has_door:
                break
            for room in [r for r in block if _role(r) == role]:
                if outside(room, 1.0, {'name': 'مدخل الإدارة'}):
                    has_door = True
                    break
    for room in pending:
        notes.append('تنبيه: «%s» لا يجاور فراغًا موصولًا ولا جدارًا خارجيًا يتسع لباب، فلم يُرسم له باب؛ '
                     'أضفه يدويًا.' % said_name(room))
    # Windows: one on an outside wall of each room that has one, a high one for a WC; none into a
    # canopy drawn with walls, which the review reads as a room.
    from acs_validate import _enclosed, _is_outdoor
    roofed = [r for r in rooms if _open_air_room(r) and _enclosed(r) and not _is_outdoor(r.get('id'), r)]
    for room in walled:
        if room.get('windows') or _role(room) in _NO_WINDOW:
            continue
        size = WC_WINDOW if _is_wc(room) else WINDOW
        done = False
        for side in sorted(walls[id(room)], key=lambda s: (any(isinstance(d, dict) and d.get('edge') == s
                                                                   for d in room['doors']), EDGES.index(s))):
            start = _edge_line(_rect(room), side)[1]
            taken = _taken(room, side) + [(a - start, b - start) for o in roofed for e, a, b in _shared(room, o) if e == side]
            for lo, hi in sorted(_outside_runs(room, rooms, side), key=lambda r: r[0] - r[1]):
                parts = [(a, b) for a, b in _free(lo, hi, taken, 0.3) if b - a >= size[0] + 0.4 - 1e-9]
                if parts:
                    a, b = max(parts, key=lambda p: p[1] - p[0])
                    _put(room, 'windows', side, (a + b) / 2, size, {})
                    done = True
                    break
            if done:
                break
    return opened


def _one_line(rooms):
    """Two rooms against one wall end on the same number: 76.691 + 2.085 fell a bit beside
    78.776, so a corridor's door was not written on the stair behind it (mirror_shared_doors),
    and nothing slid it off the steps. Changes the rooms' lengths in place, by under a micron."""
    for axis in (0, 1):
        starts = sorted({_rect(r)[axis] for r in rooms})
        for room in rooms:
            rect = room['rect']
            line = min(starts, key=lambda v: abs(v - rect[axis] - rect[axis + 2]))
            if 0 < abs(line - rect[axis] - rect[axis + 2]) <= 1e-6:
                length = line - rect[axis]
                for _ in range(4):
                    if rect[axis] + length != line:
                        length = math.nextafter(length, math.inf if rect[axis] + length < line else 0.0)
                rect[axis + 2] = length


def place_openings(building, requirements=None):
    """Doors, exits and windows for a generated warehouse (deterministic, free).

    Rooms that already list their doors keep them. On every occupied storey each
    walled room gets a 0.9 x 2.1 m door into the open floor or a passage it touches
    (on upper storeys, reached from the stair), else to the outside; a guard room opens to
    the outside; the office block gets one outside entrance. The largest open zone
    (the hall) gets two 1.0 x 2.1 m personnel exits on outside walls clear of the
    dock doors (one where only one fits), and more where its people or the walk to
    an exit need them (_place_exits, readiness FB-10); a building whose hall cannot
    hold one gets it on another open zone. Walled rooms with an outside wall get a window
    (a high 0.6 m one for a WC), and every room lists its doors and windows, so the
    review measures every room's access (acs_residential_access.issues_as_drawn).
    A door into a walled neighbour is written on both rooms (mirror_shared_doors). A stair of
    several storeys is entered at one end on all of them (_stair_landings); ``requirements`` are
    the customer's, whose stated areas a strip carried to its landing never takes from.
    Returns (building, notes)."""
    out = copy.deepcopy(building)
    if not is_warehouse(out):
        return out, []
    ground = ground_template(out)
    if ground is None:
        return out, []
    notes, opened = [], []
    occupied = _storey_order(out)
    for template in dict.fromkeys(occupied):
        _one_line([r for r in _rooms(out, template) if isinstance(r.get('id'), str)])
    landings = _stair_landings(out, requirements, notes)
    for template in dict.fromkeys(occupied):
        rooms = [r for r in _rooms(out, template) if isinstance(r.get('id'), str)]
        opened += _template_openings(rooms, template == ground, notes, landings,
                                     lambda stair, runs: _landing_outside(out, rooms, stair, runs))
    rooms = [r for r in _rooms(out, ground) if isinstance(r.get('id'), str)]
    exits = _place_exits(rooms)
    if not opened and not exits:
        return out, notes
    from acs_residential_access import mirror_shared_doors
    from acs_residential_generation import _stair_landing_doors
    mirror_shared_doors(out, exact=True)
    for template in dict.fromkeys(occupied):     # the same door seen from the room it opens into
        for room in _rooms(out, template):
            for door in room.get('doors') or []:
                if isinstance(door, dict) and door.get('to') == room.get('id'):
                    del door['to']
    _stair_landing_doors(out, None, None)        # a door in the middle of a stair's wall opens onto its steps
    if opened:
        notes.append('افتراض: أبواب الغرف المغلقة (%s) 0.9 × 2.1 م إلى الصالة أو الممر أو إلى الخارج، ونوافذها على '
                     'الجدران الخارجية؛ قيم تخطيطية قابلة للتعديل.'
                     % '، '.join('«%s»' % said_name(r) for r in opened[:8]))
    if exits:
        notes.append('افتراض: %s للأفراد بعرض %s م من «%s» إلى الخارج، بعيدًا عن أبواب الأرصفة، بعدد يتبع مساحة '
                     'الصالة ومسافة الهروب؛ عددها ومواقعها وعروضها تحددها دراسة الإخلاء والدفاع المدني.'
                     % (exits_words(len(exits)), _fmt(EXIT_DOOR_W),
                        '» و«'.join(dict.fromkeys(str(room.get('name') or room.get('id')) for room, _ in exits))))
    out.setdefault('meta', {}).setdefault('acs_stage_diagnostics', []).append(
        {'code': 'WAREHOUSE_OPENINGS_PLACED', 'rooms': len(opened), 'exits': len(exits), 'source': 'system_default'})
    return out, notes


# Readiness FB-10 (D1-32): the exits follow the hall's people and the walk to them.
# The floor's people at IBC 2015 Table 1004.1.2's gross areas (storage 500 sq ft,
# offices 100 sq ft) need one exit up to 49 people, two up to 500, three up to
# 1000 and four above (Table 1006.3.1); generation adds exits, as far apart as the
# hall's outside walls allow, until every point is within EGRESS_TRAVEL_M of one.
STORAGE_M2_PER_PERSON = 46.5
OFFICE_M2_PER_PERSON = 9.3
# Audit of 25 Dec 2026: a production hall was counted as a store, so 1,200 m² of people at work
# asked for one exit, and an open office or a room called «meeting_room» was too. The industrial
# figure of the same table (100 sq ft) is the engineer's to confirm.
PRODUCTION_M2_PER_PERSON = 9.3
_STATED_OFFICE_ROLES = frozenset({'office', 'admin', 'meeting', 'reception', 'it'})
_OFFICE_ROLES = every_word(_STATED_OFFICE_ROLES | {'open_office', 'staff_room'})
_PRODUCTION_WORDS = frozenset({'production', 'manufacturing', 'assembly', 'workshop'})
EXIT_SPACING_MIN = 10.0          # metres between two exits generation places
MAX_HALL_EXITS = 8


def exits_words(n):
    """«مخرج»، «مخرجان»، «3 مخارج»: a count of exits in Arabic."""
    return 'مخرج' if n == 1 else 'مخرجان' if n == 2 else '%d مخارج' % n if n <= 10 else '%d مخرجًا' % n


def works_in(room):
    """'office', 'production' or None (storage and open floor): what a room's people are counted by."""
    if _role(room) in _OFFICE_ROLES:
        return 'office'
    words = role_words(room)[1]
    return 'production' if words & _PRODUCTION_WORDS and not words & {'storage', 'store', 'warehouse'} else None


def occupant_load(rooms, stated_only=False):
    """People on one storey: storage and open floor at STORAGE_M2_PER_PERSON gross, offices at
    OFFICE_M2_PER_PERSON and production halls at PRODUCTION_M2_PER_PERSON. ``stated_only``
    counts offices by the first words alone and production as storage, as the review did until
    25 Dec 2026: an exit missing only by the fuller count is told, not blocked."""
    people = 0.0
    for room in rooms:
        rect = _rect(room)
        if rect is None or _open_air_room(room) or _role(room) in _NOT_A_ROOM:
            continue
        use = ('office' if _role(room) in _STATED_OFFICE_ROLES else None) if stated_only else works_in(room)
        people += rect[2] * rect[3] / {'office': OFFICE_M2_PER_PERSON, 'production': PRODUCTION_M2_PER_PERSON}.get(
            use, STORAGE_M2_PER_PERSON)
    return int(math.ceil(people - 1e-9))


def exits_required(load):
    """Exits a storey of ``load`` people needs (IBC 2015 Table 1006.3.1; one up to 49)."""
    if load <= 0:
        return 0
    return 1 if load <= 49 else 2 if load <= 500 else 3 if load <= 1000 else 4


def _exit_point(room, door):
    x, z, w, d = _rect(room)
    u = float(door.get('offset') or 0.0)
    return {'N': (x + u, z), 'S': (x + u, z + d), 'W': (x, z + u), 'E': (x + w, z + u)}[door['edge']]


def _far_from(rooms, points):
    """Largest sampled straight-line distance from a floor point to the nearest of
    ``points``: a lower bound of the walk to them."""
    area = sum(_rect(r)[2] * _rect(r)[3] for r in rooms)
    step = max(1.0, math.sqrt(area / _EGRESS_MAX_SAMPLES))
    best = 0.0
    for room in rooms:
        x, z, w, d = _rect(room)
        nx, nz = max(1, int(w / step)), max(1, int(d / step))
        for i in range(nx):
            for j in range(nz):
                px, pz = x + (i + 0.5) * w / nx, z + (j + 0.5) * d / nz
                best = max(best, min(math.hypot(px - a, pz - b) for a, b in points))
    return best


def _walk_ok(rooms):
    """Every point of the storey within EGRESS_TRAVEL_M of a personnel exit: a floor
    whose diagonal is shorter needs no walk measured; else a straight line first,
    then the walk (exit_travel)."""
    floor, exits = _floor_and_exits(rooms)
    if not floor or not exits:
        return not floor
    x0, z0 = min(_rect(r)[0] for r in floor), min(_rect(r)[1] for r in floor)
    x1 = max(_rect(r)[0] + _rect(r)[2] for r in floor)
    z1 = max(_rect(r)[1] + _rect(r)[3] for r in floor)
    if math.hypot(x1 - x0, z1 - z0) <= EGRESS_TRAVEL_M and not any(_open_air_room(r) for r in rooms if _rect(r)):
        return True                             # round a court the walk is longer than the straight line
    if _far_from(floor, [_exit_point(room, door) for room, door in exits]) > EGRESS_TRAVEL_M / 1.05:
        return False
    travel = exit_travel(rooms)
    return travel is None or travel[0] <= EGRESS_TRAVEL_M


def _place_exits(rooms):
    """Personnel exits on the largest open zone's outside walls, clear of its dock
    doors; [(room, door)] placed. A hall with none gets two as before: the first away
    from the dock walls, the second as far from it as the walls allow (one where only
    one fits). Then, readiness FB-10, more until the storey has the exits its people
    need (exits_required) and every point is within EGRESS_TRAVEL_M of one, each as
    far from the others as the walls allow, at least EXIT_SPACING_MIN apart and at
    most MAX_HALL_EXITS on the hall; what the hall's walls cannot serve goes to the next
    open zone's, then to those of a closed receiving or shipping hall, and the review says
    the rest."""
    if not rooms:
        return []
    zones = sorted([r for r in rooms if not _walls(r) and not _open_air_room(r)] or
                   [r for r in rooms if not _open_air_room(r)],
                   key=lambda r: (-_rect(r)[2] * _rect(r)[3], str(r.get('id'))))
    if not zones:
        return []
    closed = sorted([r for r in rooms if _role(r) in DOCK_ROLES and not _open_air_room(r) and all(r is not z for z in zones)],
                    key=lambda r: (-_rect(r)[2] * _rect(r)[3], str(r.get('id'))))
    need = exits_required(occupant_load(rooms))
    hall_has = any(room is zones[0] for room, _ in personnel_exits_of(rooms))
    if hall_has and len(personnel_exits_of(rooms)) >= need and _walk_ok(rooms):
        return []
    every, drop = [], lambda room, door: room.update(doors=[dr for dr in room['doors'] if dr is not door])
    for zone in zones + closed:
        if not isinstance(zone.get('doors'), list):
            zone['doors'] = []
        spots, enough = [], len(personnel_exits_of(rooms)) >= need
        for side in EDGES:
            for lo, hi in _way_out_runs(zone, rooms, side):
                for a, b in _free(lo, hi, _taken(zone, side), 2.0):
                    if b - a >= EXIT_DOOR_W + 2.0 - 1e-9:     # 1 m of wall each side
                        spots.append((side, a + 1.0 + EXIT_DOOR_W / 2, b - 1.0 - EXIT_DOOR_W / 2))
        if not spots:
            continue
        x, z, w, d = _rect(zone)
        def point(side, u):
            return {'N': (x + u, z), 'S': (x + u, z + d), 'W': (x, z + u), 'E': (x + w, z + u)}[side]
        def leads_out(side, u):
            """Whether people leave by a door there: a court or a canopy with a wall all round is no way out."""
            if not any(_open_air_room(r) for r in rooms if _rect(r)):
                return True
            doors, had = zone['doors'], len(personnel_exits_of(rooms))
            zone['doors'] = doors + [{'id': 'try', 'kind': 'exit', 'edge': side, 'offset': u, 'width': EXIT_DOOR_W, 'height': ROOM_DOOR_H,
                                      'to': 'outside'}]
            counted = len(personnel_exits_of(rooms)) > had
            zone['doors'] = doors
            return counted
        # The walls the trucks stand at (any dock on the storey): exits face away from them.
        docked = {dk.get('edge') for r in rooms for dk in r.get('docks') or [] if isinstance(dk, dict)}
        picks = []
        if not hall_has:
            # The first exit away from the dock walls (their opposite wall first), mid-run.
            by = sorted(spots, key=lambda s: (s[0] in docked, _OPPOSITE[s[0]] not in docked, -(s[2] - s[1]), EDGES.index(s[0])))
            picks = next(([spot] for spot in ((side, (a + b) / 2) for side, a, b in by) if leads_out(*spot)), [])
        if picks:
            # The second as far from the first as the walls allow (a run's end or middle),
            # on a wall without docks where one serves.
            p0, more = point(*picks[0]), []
            for side, a, b in spots:
                for u in (a, (a + b) / 2, b):
                    q = point(side, u)
                    key = (side not in docked, round(math.hypot(q[0] - p0[0], q[1] - p0[1]), 6))
                    if key[1] >= EXIT_SPACING_MIN:
                        more.append((key, side, u))
            picks += next(([spot[1:]] for spot in sorted(more, key=lambda m: m[0], reverse=True) if leads_out(*spot[1:])), [])
        placed = []
        number = sum(1 for dr in zone['doors'] if isinstance(dr, dict) and dr.get('kind') == 'exit')

        def put(side, u):
            nonlocal number
            number += 1
            placed.append((zone, _put(zone, 'doors', side, u, (EXIT_DOOR_W, ROOM_DOOR_H),
                                      {'id': '%s_exit_%d' % (zone['id'], number), 'kind': 'exit',
                                       'name': 'مخرج أفراد', 'to': 'outside', 'material': 'wood'})))
        for side, u in picks:
            put(side, u)
        candidates = [(side, a + (b - a) * k / n) for side, a, b in spots
                      for n in (max(1, int((b - a) // 2.5)),) for k in range(n + 1)]
        while sum(1 for dr in zone['doors'] if isinstance(dr, dict) and dr.get('kind') == 'exit') < MAX_HALL_EXITS:
            exits = personnel_exits_of(rooms)
            if len(exits) >= need and _walk_ok(rooms):
                break
            taken = [_exit_point(room, door) for room, door in exits]
            best = None
            for side, u in candidates:
                q = point(side, u)
                gap = min((math.hypot(q[0] - a, q[1] - b) for a, b in taken), default=float('inf'))
                key = (round(gap, 3), side not in docked)
                if gap >= EXIT_SPACING_MIN and (best is None or key > best[0]):
                    best = (key, side, u)
            if best is None:
                break
            put(best[1], best[2])
            if len(personnel_exits_of(rooms)) == len(exits):
                # It opens into a yard or under a canopy with a wall all round: nobody leaves by it.
                zone['doors'].remove(placed.pop()[1])
                candidates.remove(best[1:])
                number -= 1
        done = _walk_ok(rooms)
        if enough and not done and (every or any(zone is r for r in closed)):   # the walk stays too long with them too
            for _, door in placed:
                drop(zone, door)
            placed = []
        idle, every = every[2:], every + placed
        if done and len(personnel_exits_of(rooms)) >= need:
            for room, door in idle[::-1] if placed else ():         # what the first hall got for nothing
                kept = room['doors']
                drop(room, door)
                if len(personnel_exits_of(rooms)) >= need and _walk_ok(rooms):
                    every = [(r, d) for r, d in every if d is not door]
                else:
                    room['doors'] = kept
            break
        hall_has = True
    return every


def outside_vehicle_doors(rooms, outside=None):
    """[(room, door)]: the doors of one storey a truck enters the building by: open whole onto the
    outside (acs_residential_access.outside_doors) and made for cars or goods (vehicle_door).
    ``outside``: id() of the spaces that are the outside too, _walked_into when not given."""
    import acs_residential_access as RA
    rooms = [r for r in rooms if _rect(r) is not None]
    outside = RA._walked_into(rooms) if outside is None else outside
    return [(room, door) for room in rooms for door in RA.outside_doors(room, rooms, outside)
            if _num(door.get('offset')) and vehicle_door(door, industrial=True)]


def personnel_exits_of(rooms):
    """[(room, door)]: the doors of one storey's rooms a person leaves the building by
    (acs_residential_access.exit_doors, the one rule for every building). ``rooms`` is the whole
    storey, its yards too: a yard or a car park entered from outside is the open ground itself,
    and one with a wall all round and no gate stands before the door. Left out of the list, it
    was read as the street, and the warehouse was approved (26 Dec 2026)."""
    import acs_residential_access as RA
    rooms = [r for r in rooms if _rect(r) is not None]
    outside = RA._walked_into(rooms)
    return exit_doors([r for r in rooms if not _open_air_room(r) or not RA._entered(r, rooms, outside)], industrial=True)


def _floor_and_exits(rooms):
    """(floor, exits) of one storey: the rooms a person walks through to leave it, its yards left
    out, and the doors of those rooms that they leave by (personnel_exits_of)."""
    floor = [r for r in rooms if _rect(r) and not _open_air_room(r) and _role(r) not in _NOT_A_ROOM]
    return floor, [(room, door) for room, door in personnel_exits_of(rooms) if any(room is r for r in floor)]


def _shut_yards_told(rooms, exits):
    """(their names, the gate to open, the space) of the spaces outside with a wall all round that hold
    back a door people would leave by (acs_residential_access.shut_yards, and a canopy, a portico or a
    car park under a roof), as the sheets draw them (acs_life_safety.shut_space): one with no gate, and
    one whose gate is no exit of the hall. None where neither is sure."""
    from acs_life_safety import shut_space
    from acs_residential_access import EDGE_AR, shut_yards
    yards, every = shut_yards([r for r in rooms if _rect(r) is not None]), [r for r in rooms if _rect(r) is not None]
    found = [(yard, side, how) for yard, side, how in [(y, side, 'closed') for y, side in yards]
             + [(r, None, shut_space(r, every)) for r in every if _outside_space(r) and all(r is not y for y, _ in yards)]
             if len(personnel_exits_of([r for r in rooms if r is not yard])) > len(exits)]
    names = lambda some: ' و'.join('«%s»' % said_name(y) for y, _, _ in some[:4])
    closed, gated = ([f for f in found if f[2] == how] for how in ('closed', 'gate'))
    if not closed and not gated:
        return None
    yard, side = next((f for f in closed if f[1]), (closed or gated)[0])[:2]
    said = ([('مساحة مغلقة' if len(closed) == 1 else 'مساحات مغلقة') + ' بلا بوابة: ' + names(closed)] if closed else []) + (
        ['مساحة تُعدّ مسقوفة وحولها جدران، فلا تُحسب بوابتها مخرجًا للصالة: ' + names(gated)] if gated else [])
    return ('، أو على '.join(said), 'افتح بوابة في جدار «%s» %s الخارجي، أو ' % (said_name(yard), EDGE_AR[side]) if side else '', yard)


def disclose(building, notes):
    """Append Arabic planning notes to meta.assumptions (the review's assumptions card)."""
    if not notes:
        return building
    meta = building.setdefault('meta', {})
    if not isinstance(meta.get('assumptions'), list):
        meta['assumptions'] = []
    for text in notes:
        if text not in meta['assumptions']:
            meta['assumptions'].append(text)
    return building


# --------------------------------------------------------------- review ----
def _segments(rooms):
    """Exterior wall segments of one floor as ((x1, z1), (x2, z2))."""
    segs = []
    for room in rooms:
        x, z, w, d = _rect(room)
        for edge in EDGES:
            for a, b in exterior_runs(room, rooms, edge):
                if edge == 'N':
                    segs.append(((x + a, z), (x + b, z)))
                elif edge == 'S':
                    segs.append(((x + a, z + d), (x + b, z + d)))
                elif edge == 'W':
                    segs.append(((x, z + a), (x, z + b)))
                else:
                    segs.append(((x + w, z + a), (x + w, z + b)))
    return segs


def _point_segment(px, pz, seg):
    (ax, az), (bx, bz) = seg
    dx, dz = bx - ax, bz - az
    length = dx * dx + dz * dz
    t = 0.0 if length <= 0 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / length))
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))


def farthest_from_exterior(rooms):
    """Largest sampled straight-line distance from a floor point to an exterior wall.

    Exit travel is never shorter than this, so it is a lower bound of the travel
    distance any perimeter exit can give. None when the floor is too large to sample.
    """
    if not rooms or len(rooms) > _EGRESS_MAX_ROOMS:
        return None
    segs = _segments(rooms)
    if not segs:
        return None
    area = sum(_rect(r)[2] * _rect(r)[3] for r in rooms)
    step = max(1.0, math.sqrt(area / _EGRESS_MAX_SAMPLES))
    best = 0.0
    for room in rooms:
        x, z, w, d = _rect(room)
        nx, nz = max(1, int(w / step)), max(1, int(d / step))
        for i in range(nx):
            for j in range(nz):
                px, pz = x + (i + 0.5) * w / nx, z + (j + 0.5) * d / nz
                best = max(best, min(_point_segment(px, pz, s) for s in segs))
    return best


# Audit ENG-05 (2026-12-10): exit access travel is measured along the path a person
# walks (IBC 1017.3), not as a straight line to the nearest outside wall. The ground
# floor is cut into cells of about a metre; a person moves within a room in any of
# sixteen directions (a path at most 3 % longer than a straight line), and from one
# room to the next only where their shared edge is open (no wall on either side) or
# a door spans it. Racks and stations are not obstacles here, so the travel is still
# a lower bound of the walk among them.
_TRAVEL_MAX_CELLS = 16000
_STEPS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1),
          (1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)]


def _door_spans(room, side):
    """Absolute (lo, hi) spans of a room's doors on one edge."""
    x, z, w, d = _rect(room)
    base = x if side in ('N', 'S') else z
    out = []
    for door in room.get('doors') or []:
        if isinstance(door, dict) and door.get('edge') == side and _num(door.get('offset')):
            width = door.get('width', door.get('w'))
            half = (float(width) if _num(width) and width > 0 else 0.9) / 2
            out.append((base + door['offset'] - half, base + door['offset'] + half))
    return out


def exit_travel(rooms):
    """(metres, exits) of the longest walk from a ground-floor point to the nearest
    personnel exit (personnel_exits_of), or None when the floor has no such exit or
    is too large or too broken to measure."""
    rooms, exits = _floor_and_exits(rooms)
    if not rooms or not exits or len(rooms) > _EGRESS_MAX_ROOMS:
        return None
    x0 = min(_rect(r)[0] for r in rooms)
    z0 = min(_rect(r)[1] for r in rooms)
    x1 = max(_rect(r)[0] + _rect(r)[2] for r in rooms)
    z1 = max(_rect(r)[1] + _rect(r)[3] for r in rooms)
    area = sum(_rect(r)[2] * _rect(r)[3] for r in rooms)
    step = max(0.75, math.sqrt(area / _TRAVEL_MAX_CELLS))
    nx, nz = int(math.ceil((x1 - x0) / step)), int(math.ceil((z1 - z0) / step))
    if nx * nz > 4 * _TRAVEL_MAX_CELLS:
        return None
    owner = {}
    for k, room in enumerate(rooms):
        x, z, w, d = _rect(room)
        for i in range(max(0, int((x - x0) / step)), min(nx, int(math.ceil((x + w - x0) / step)) + 1)):
            cx = x0 + (i + 0.5) * step
            if not x < cx < x + w:
                continue
            for j in range(max(0, int((z - z0) / step)), min(nz, int(math.ceil((z + d - z0) / step)) + 1)):
                cz = z0 + (j + 0.5) * step
                if z < cz < z + d:
                    owner.setdefault((i, j), k)
    if not owner:
        return None
    walls = [_walls(r) for r in rooms]
    spans = {}

    def doors(k, side):
        if (k, side) not in spans:
            spans[(k, side)] = _door_spans(rooms[k], side)
        return spans[(k, side)]

    def crossing(a, b, cell, di, dj):
        """A move from cell (room a) to its neighbour (room b): through an open edge or a door."""
        side = {(1, 0): 'E', (-1, 0): 'W', (0, 1): 'S', (0, -1): 'N'}[(di, dj)]
        line, _, _ = _edge_line(_rect(rooms[a]), side)
        line2, lo2, hi2 = _edge_line(_rect(rooms[b]), _OPPOSITE[side])
        if abs(line - line2) > 1e-3:
            return False
        i, j = cell
        u = (z0 + (j + 0.5) * step) if side in ('E', 'W') else (x0 + (i + 0.5) * step)
        lo, hi = u - step / 2, u + step / 2
        if side not in walls[a] and _OPPOSITE[side] not in walls[b]:
            return True
        return any(p < hi and q > lo for p, q in doors(a, side) + doors(b, _OPPOSITE[side]))

    import heapq
    dist, heap = {}, []
    for room, door in exits:
        k = rooms.index(room)
        x, z, w, d = _rect(room)
        side = door['edge']
        width = door.get('width', door.get('w'))
        half = (float(width) if _num(width) and width > 0 else 0.9) / 2
        u0 = (x if side in ('N', 'S') else z) + door['offset']
        px, pz = {'N': (u0, z), 'S': (u0, z + d), 'W': (x, u0), 'E': (x + w, u0)}[side]
        for (i, j), owner_k in owner.items():
            if owner_k != k:
                continue
            cx, cz = x0 + (i + 0.5) * step, z0 + (j + 0.5) * step
            near = abs(cz - pz) if side in ('N', 'S') else abs(cx - px)
            along = cx if side in ('N', 'S') else cz
            if near <= step and u0 - half - step / 2 < along < u0 + half + step / 2:
                start = math.hypot(cx - px, cz - pz)
                if start < dist.get((i, j), float('inf')):
                    dist[(i, j)] = start
                    heapq.heappush(heap, (start, i, j))
    if not heap:
        return None
    while heap:
        here, i, j = heapq.heappop(heap)
        if here > dist.get((i, j), float('inf')) + 1e-9:
            continue
        a = owner[(i, j)]
        for di, dj in _STEPS:
            nb = (i + di, j + dj)
            b = owner.get(nb)
            if b is None:
                continue
            if b != a:
                if abs(di) + abs(dj) != 1 or not crossing(a, b, (i, j), di, dj):
                    continue
            elif abs(di) == 2 or abs(dj) == 2:
                mid = owner.get((i + (di // 2 if abs(di) == 2 else 0), j + (dj // 2 if abs(dj) == 2 else 0)))
                if mid != a:
                    continue
            cost = here + step * math.hypot(di, dj)
            if cost < dist.get(nb, float('inf')) - 1e-9:
                dist[nb] = cost
                heapq.heappush(heap, (cost, nb[0], nb[1]))
    return max(dist.values()), exits


# ----------------------------------------------- the handling route ----
# Review 06: the handling zones in order (inbound docks, inspection, storage,
# picking and dispatch, outbound docks; those the plan has) must be reached by
# one forklift route: two consecutive stages share an open edge at least the
# lane width long, or a forklift lane reaches both. The narrowest clear width is
# measured between what bounds each forklift lane: half a wall, racks, stations,
# conveyors. Twin of whHandlingRoute in public/app/core/viewer.js; measured only
# on the local layout (meta.acs_warehouse), whose zones carry their lanes.
LOCAL_WAREHOUSE_SCHEMA = 'acs.local-warehouse/2'
FORKLIFT_LANE_DEFAULT = 3.4    # the local layout's forklift lane when the brief states no aisle [aisle]
_ROUTE_EPS = 0.02
_ADMIN_ROLES = frozenset({'office', 'admin', 'it', 'staff', 'maintenance', 'meeting'})
# Station footprints (w, d, pitch) of acs_compiler.STA_DEF / viewer.js STA_DEF.
_STATION_DIMS = {'pack': (1.8, 0.9, 2.6), 'inspect': (1.6, 0.9, 2.4), 'label': (1.2, 0.8, 1.8),
                 'qa': (1.4, 0.9, 2.2), 'sort': (2.2, 1.0, 3.0), 'void': (1.2, 1.0, 2.0),
                 'desk': (1.5, 0.75, 2.0), 'charger': (0.7, 0.5, 1.2), 'locker': (0.9, 0.5, 0.95),
                 'wrap': (1.6, 1.6, 3.0)}
_MAX_STATIONS = 60


def _q(v):
    """JS ``+(+v).toFixed(3)`` (viewer.js whQ): the exact binary value, ties away from zero."""
    return float(Decimal(v).quantize(Decimal('0.001'), rounding=ROUND_HALF_UP))


def _fmt3(v):
    return ('%.3f' % v).rstrip('0').rstrip('.')


def _or(v, default):
    """JS ``+v||default`` for the numbers a model holds."""
    return float(v) if _num(v) and v != 0 else default


def route_stage(room):
    """Place of a zone on the handling route (0 to 4), or -1 when it is not on it."""
    role = str(room.get('role') or '').strip().lower()
    docks = room.get('docks')
    if isinstance(docks, list) and docks:
        return 0 if role in ('receiving', 'inbound') else 4 if role in ('shipping', 'dispatch', 'outbound') else -1
    if role == 'qc':
        return -1 if room.get('id') == 'returns' else 1
    if role in ('storage', 'shelf', 'bin'):
        return 2
    if role in ('picking', 'wave', 'zone_pick', 'dispatch'):
        return 3
    return -1


def _open_edge(room, edge):
    walls = room.get('walls')
    if walls is None:
        role = room.get('role')
        walls = 'none' if role and not (isinstance(role, str) and role in _ADMIN_ROLES) else 'full'
    return walls in ('none', 'line') or (isinstance(walls, list) and edge not in walls)


def _contact(a, b):
    e = _ROUTE_EPS
    ox = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    oz = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if abs(a[0] + a[2] - b[0]) < e and oz > e:
        return oz, 'E', 'W'
    if abs(b[0] + b[2] - a[0]) < e and oz > e:
        return oz, 'W', 'E'
    if abs(a[1] + a[3] - b[1]) < e and ox > e:
        return ox, 'S', 'N'
    if abs(b[1] + b[3] - a[1]) < e and ox > e:
        return ox, 'N', 'S'
    return 0, None, None


def _overlaps(a, b):
    return (min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > _ROUTE_EPS
            and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > _ROUTE_EPS)


def handling_route(rooms, lane_m=None, wall_t=None):
    """The forklift route through one floor's rooms: connected, narrowest clear width, breaks."""
    L = _or(lane_m, FORKLIFT_LANE_DEFAULT)
    t = _or(wall_t, 0.0)
    e = _ROUTE_EPS
    rooms = [r for r in rooms if isinstance(r, dict) and isinstance(r.get('rect'), list) and len(r['rect']) == 4
             and all(_num(v) for v in r['rect'])] if isinstance(rooms, list) else []

    def items(room, key):
        value = room.get(key)
        return [o for o in value if isinstance(o, dict)] if isinstance(value, list) else []

    def at(room, o, w, d, o0=0.0):
        return [room['rect'][0] + _or(o.get('x'), o0), room['rect'][1] + _or(o.get('z'), o0), w, d]

    lanes, blocks = [], []
    for r in rooms:
        for o in items(r, 'lanes'):
            kind = o.get('kind') or 'forklift'
            rect = at(r, o, _or(o.get('w'), 2.5), _or(o.get('d'), 2.5))
            if kind == 'forklift':
                lanes.append({'room': r.get('id'), 'rect': rect, 'dir': 'z' if o.get('dir') == 'z' else 'x'})
            elif kind == 'conveyor':
                blocks.append({'rect': rect})
        for o in items(r, 'racks'):
            blocks.append({'rect': at(r, o, _or(o.get('w'), 0.0), _or(o.get('d'), 0.0))})
        for s in items(r, 'stations'):
            kind = s.get('kind')
            kw, kd, kp = _STATION_DIMS.get(kind if isinstance(kind, str) else '') or _STATION_DIMS['pack']
            w, d, p = _or(s.get('w'), kw), _or(s.get('d'), kd), _or(s.get('pitch'), kp)
            n = max(1, min(_MAX_STATIONS, math.floor(_or(s.get('count'), 1))))
            blocks.append({'rect': at(r, s, w, p * (n - 1) + d, 0.6) if s.get('dir') == 'z'
                           else at(r, s, p * (n - 1) + w, d, 0.6)})
        # A wall along a lane narrows it by half its thickness; a wall across its end is its end.
        if t > 0:
            x, z, w, d = r['rect']
            for edge in EDGES:
                if _open_edge(r, edge):
                    continue
                band = {'N': [x, z - t / 2, w, t], 'S': [x, z + d - t / 2, w, t],
                        'W': [x - t / 2, z, t, d], 'E': [x + w - t / 2, z, t, d]}[edge]
                blocks.append({'wall': 'x' if edge in ('N', 'S') else 'z', 'rect': band})

    def clear(lane):
        x, z, w, d = lane['rect']
        across_z = lane['dir'] == 'x'
        segs = [[z, z + d] if across_z else [x, x + w]]
        for block in blocks:
            b, wall = block['rect'], block.get('wall')
            if (wall and wall != lane['dir']) or not _overlaps(lane['rect'], b):
                continue
            c0, c1 = (b[1], b[1] + b[3]) if across_z else (b[0], b[0] + b[2])
            out = []
            for s0, s1 in segs:
                if c1 <= s0 or c0 >= s1:
                    out.append([s0, s1])
                    continue
                if c0 > s0:
                    out.append([s0, c0])
                if c1 < s1:
                    out.append([c1, s1])
            segs = out
        return max([s1 - s0 for s0, s1 in segs] + [0])

    def side(rect):
        return min(rect[2], rect[3])

    zones = [r for r in rooms if route_stage(r) >= 0]

    def reach(lane, zone):
        if _overlaps(lane['rect'], zone['rect']):
            return True
        c, _, ez = _contact(lane['rect'], zone['rect'])
        return c >= side(lane['rect']) - e and _open_edge(zone, ez)

    comp = list(range(len(lanes)))

    def find(i):
        while comp[i] != i:
            comp[i] = comp[comp[i]]
            i = comp[i]
        return i
    for i in range(len(lanes)):
        for j in range(i + 1, len(lanes)):
            a, b = lanes[i]['rect'], lanes[j]['rect']
            if _overlaps(a, b) or _contact(a, b)[0] >= min(side(a), side(b)) - e:
                comp[find(i)] = find(j)
    widths = [clear(lane) for lane in lanes]
    groups = {}
    for i, lane in enumerate(lanes):
        g = groups.setdefault(find(i), {'lanes': [], 'zones': set()})
        g['lanes'].append(i)
        for z in zones:
            if reach(lane, z):
                g['zones'].add(z.get('id'))

    def link(a, b):
        best = None
        c, ea, eb = _contact(a['rect'], b['rect'])
        if c >= L - e and _open_edge(a, ea) and _open_edge(b, eb):
            best = {'from': a.get('id'), 'to': b.get('id'), 'via': 'edge', 'width_m': _q(c)}
        if best is None:
            for g in groups.values():
                if a.get('id') in g['zones'] and b.get('id') in g['zones']:
                    w = _q(min(widths[i] for i in g['lanes']))
                    if best is None or w > best['width_m']:
                        best = {'from': a.get('id'), 'to': b.get('id'), 'via': 'lane', 'width_m': w, 'lanes': g['lanes']}
        return best

    stages = [s for s in ([z for z in zones if route_stage(z) == k] for k in range(5)) if s]
    links, breaks, used = [], [], set()
    for i in range(len(stages) - 1):
        best = None
        for a in stages[i]:
            for b in stages[i + 1]:
                k = link(a, b)
                if k and (best is None or k['width_m'] > best['width_m']):
                    best = k
        if best:
            used.update(best.pop('lanes', []))
            links.append(best)
        else:
            links.append(None)
            breaks.append({'from': [z.get('id') for z in stages[i]], 'to': [z.get('id') for z in stages[i + 1]]})
    zc = list(range(len(zones)))

    def zf(i):
        while zc[i] != i:
            zc[i] = zc[zc[i]]
            i = zc[i]
        return i
    for i in range(len(zones)):
        for j in range(i + 1, len(zones)):
            if link(zones[i], zones[j]):
                zc[zf(i)] = zf(j)
    root = zf(next(i for i, z in enumerate(zones) if z is stages[0][0])) if zones else -1
    unreached = [z.get('id') for i, z in enumerate(zones) if zf(i) != root]
    in_zone = {z.get('id') for z in zones}
    ws = [k['width_m'] for k in links if k] + [widths[i] if lane['room'] in in_zone or i in used else math.inf
                                              for i, lane in enumerate(lanes)]
    narrow = min(ws) if ws else math.inf
    return {'connected': not breaks and not unreached, 'lane_m': _q(L),
            'min_clear_m': _q(narrow) if math.isfinite(narrow) else None,
            'stages': [[z.get('id') for z in s] for s in stages], 'links': links, 'breaks': breaks,
            'unreached': unreached}


def local_layout(model):
    """meta.acs_warehouse of a layout made from the brief by the local generator, or None.

    The example warehouse (``sample``) is a fixed demonstration, not a layout of a brief.
    """
    meta = model.get('meta') if isinstance(model, dict) else None
    local = meta.get('acs_warehouse') if isinstance(meta, dict) else None
    if isinstance(local, dict) and local.get('schema') == LOCAL_WAREHOUSE_SCHEMA and not local.get('sample'):
        return local
    return None


def forklift_lane(local):
    """(width, stated) of the layout's forklift lanes: the brief's aisle, else 3.4 m."""
    if _num(local.get('forklift_lane_m')) and local['forklift_lane_m'] > 0:
        return float(local['forklift_lane_m']), local.get('forklift_lane_source') == 'brief'
    if local.get('rack_aisle_source') == 'brief' and _num(local.get('rack_aisle_m')) and local['rack_aisle_m'] > 0:
        return float(local['rack_aisle_m']), True
    return FORKLIFT_LANE_DEFAULT, False


def route_notes(model):
    """Review notes on the handling route of a local layout: a break, a zone off the
    route, and a route narrower than the aisle the brief states."""
    local = local_layout(model)
    template = ground_template(model) if local else None
    if template is None:
        return []
    floor = (model.get('floors') or {}).get(template)
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    lane, stated = forklift_lane(local)
    route = handling_route(rooms, lane, model.get('wall_t'))
    named = {r.get('id'): said_name(r) for r in rooms or [] if isinstance(r, dict)}

    def names(ids):
        return '» أو «'.join(str(named.get(i) or i) for i in ids)
    notes = []
    for b in route['breaks']:
        notes.append(_note('WAREHOUSE_HANDLING_ROUTE_BROKEN',
                           'مسار الرافعات منقطع بين «%s» و«%s»: لا حافة مشتركة بعرض الممر (%s م) ولا ممر رافعات يصل بينهما.'
                           % (names(b['from']), names(b['to']), _fmt3(lane)), 'aisle', [template, b['to'][0]]))
    if not route['breaks'] and route['unreached']:
        notes.append(_note('WAREHOUSE_HANDLING_ROUTE_BROKEN',
                           '«%s» خارج مسار الرافعات المتصل من الاستلام إلى الشحن.' % names(route['unreached']),
                           'aisle', [template, route['unreached'][0]]))
    if stated and route['min_clear_m'] is not None and route['min_clear_m'] < lane - 1e-3:
        notes.append(_note('WAREHOUSE_HANDLING_ROUTE_NARROW',
                           'أضيق عرض صافٍ في مسار الرافعات %s م، أقل من الممر المطلوب %s م.'
                           % (_fmt3(route['min_clear_m']), _fmt3(lane)), 'aisle'))
    return notes


def _note(code, message, source, room_ref=None):
    """An advisory note; ``source`` None: a planning value said without a citation."""
    item = {'code': code, 'severity': 'advisory',
            'message': message + (' المرجع: ' + SOURCES[source] + '.' if source else ''), 'source': source}
    if room_ref is not None:
        item['room_ref'] = room_ref
    return item


def _setbacks_stated(brief, requirements):
    """The brief or its rows state a setback (acs_brief_check measures it then)."""
    return (isinstance(brief, str) and 'ارتداد' in _folded(brief)[0]) or any(
        isinstance(r, dict) and r.get('metric') == 'stated_setback_m' for r in requirements or [])


def _on_plot_line(model, rooms, site):
    """The plot edges the ground storey's indoor rooms touch (0 m from the plot line)."""
    boxes = [_rect(r) for r in rooms if not _open_air_room(r)]
    if not boxes:
        return []
    gaps = {'W': min(b[0] for b in boxes), 'N': min(b[1] for b in boxes),
            'E': site['w'] - max(b[0] + b[2] for b in boxes), 'S': site['d'] - max(b[1] + b[3] for b in boxes)}
    return [e for e in EDGES if gaps[e] < 0.05]


_MEASURED = {}


def egress_measure(rooms):
    """(travel, far) of one ground storey: exit_travel (the walk to the nearest
    personnel exit, or None) and, with no walk measured, farthest_from_exterior
    (its straight-line lower bound, or None). The review asks it twice for one plan
    (check, blocking_findings); the last answer is kept."""
    import json
    key = json.dumps(rooms, sort_keys=True, default=str)
    if key not in _MEASURED:
        travel = exit_travel(rooms)
        _MEASURED.clear()
        _MEASURED[key] = (travel, None if travel is not None else farthest_from_exterior(rooms))
    return _MEASURED[key]


def check(model, requirements=None, brief=None, topics=None):
    """Cited, non-blocking warehouse planning notes for one revision.

    ``topics``, a set when given, receives the review topics this call measured
    (readiness D1-16, FB-09): 'warehouse_docks' on every measured plan (with
    blocking_findings, the loading doors and the truck court), 'warehouse_egress' when
    an escape walk or its straight-line bound was measured, and 'warehouse_racks' only
    when a rack aisle drawn with its width or a local layout's handling route was. The
    clear height under the structure is never measured (only the wall height is).

    Measures only canonical geometry: dock frontage and spacing, staging depth,
    truck court (for the trucks ``brief`` names), clear height, rack aisles (for
    the truck ``brief`` names), sprinkler clearance
    (0.91 m when ``brief`` names ESFR) and, on a local layout, the
    handling route; and a building on its plot line where the brief states no
    setback. It never claims compliance and never blocks approval: a court shorter
    than one truck is blocking_findings' (WAREHOUSE_TRUCKS_OUTSIDE_PLOT), and so
    are the exits and the walk to them (readiness FB-10: _egress_findings), which
    this measures only for ``topics``.
    """
    if not measured(model):
        return []
    template, site = ground_template(model), _site(model)
    rooms = _rooms(model, template)
    notes = []
    plot = not site_is_building(requirements)
    truck = trucks(brief)
    frontage = 0
    for room in rooms:
        rid = room.get('id')
        ref = [template, rid]
        name = room.get('name') or rid
        docks = [d for d in room.get('docks') or [] if isinstance(d, dict) and d.get('edge') in EDGES]
        if not docks:
            if _role(room) in DOCK_ROLES:
                best, run = _best_edge(room, rooms, site)
                frontage += _capacity(run[1] - run[0]) if run else 0
                if best is None:
                    notes.append(_note('WAREHOUSE_DOCK_ZONE_INTERIOR',
                                       '«%s» منطقة أرصفة بلا أي ضلع على واجهة خارجية؛ أبواب الأرصفة تحتاج جدارًا خارجيًا.'
                                       % name, 'dock', ref))
            continue
        for edge in sorted({d['edge'] for d in docks}):
            run = _longest_run(room, rooms, edge)
            frontage += _capacity(run[1] - run[0]) if run else 0
            if run is None:
                notes.append(_note('WAREHOUSE_DOCK_ON_INTERIOR_WALL',
                                   'أرصفة «%s» على الواجهة %s، وهي جدار يلاصق فراغًا آخر لا واجهة خارجية. انقل الأرصفة إلى جدار يفتح على ساحة الشاحنات وتحقق من مسار الدخول والخروج.'
                                   % (name, SIDE_AR[edge]), 'dock', ref))
                continue
            depth = _rect(room)[3] if edge in ('N', 'S') else _rect(room)[2]
            if depth + 1e-6 < STAGING_DEPTH_MIN:
                notes.append(_note('WAREHOUSE_STAGING_SHALLOW',
                                   'عمق «%s» خلف الواجهة %s هو %s م، أقل من %s م اللازمة لتفريغ حمولة شاحنة كاملة على الأرض.'
                                   % (name, SIDE_AR[edge], _fmt(depth), _fmt(STAGING_DEPTH_MIN)), 'staging', ref))
            court = court_depth(room, edge, site)
            # QA 2026-12-08 (FE-3): plain Arabic, no foreign citation (the depth is a
            # planning value); shorter than one truck it blocks (blocking_findings).
            if plot and truck['length'] - 1e-6 <= court < truck['court'] - 1e-6:
                notes.append(_note('WAREHOUSE_TRUCK_COURT_SHALLOW',
                                   'ساحة الشاحنات أمام الواجهة %s لـ«%s» عمقها %s م داخل الأرض. تقف %s عند الرصيف '
                                   'داخل الأرض، لكن دورانها ورجوعها إلى الرصيف يحتاجان نحو %s م (ضعف طول الشاحنة '
                                   'وهامش 2 م)، وقد تمتد المناورة خارج الأرض. راجع مسار الدوران والرجوع مع مختص قبل اعتماد التشغيل.'
                                   % (SIDE_AR[edge], name, _fmt(court), truck['name'], _fmt(truck['court'])), None, ref))
        for d in docks:
            if type(d.get('count')) is int and d['count'] > 1 and _num(d.get('pitch')) and d['pitch'] + 1e-6 < DOCK_PITCH_MIN:
                notes.append(_note('WAREHOUSE_DOCK_SPACING_TIGHT',
                                   'تباعد مراكز أبواب أرصفة «%s» %s م، أقل من 3.66 م التي تسع شاحنة بمراياها.'
                                   % (name, _fmt(d['pitch'])), 'dock', ref))
    target, _ = dock_target(requirements)
    if target and frontage < target:
        notes.append(_note('WAREHOUSE_DOCK_FRONTAGE_SHORT',
                           'الواجهات الخارجية لمناطق الأرصفة تسع %d بابًا بتباعد 3.66 م، والعدد المؤكد %d.' % (frontage, target),
                           'dock'))
    # Only a revision's own brief says whether setbacks were stated (no brief: not known).
    touching = (_on_plot_line(model, rooms, site) if plot and isinstance(brief, str)
                and not _setbacks_stated(brief, requirements) else [])
    if touching:
        notes.append(_note('WAREHOUSE_SETBACKS_NOT_STATED',
                           'المبنى ملاصق لحد الأرض %s، ولم يذكر الوصف ارتدادات. تحدد الأمانة أو البلدية ارتدادات '
                           'المبنى من الشارع والجوانب والخلف؛ اذكرها في الوصف ليتقيد بها التصميم وتقيسها المراجعة.'
                           % ('من كل الجهات' if len(touching) == 4 else 'من الجهة ' + ' و'.join(SIDE_AR[e] for e in touching)),
                           None))
    wall_h = model.get('wall_h')
    storage_h = min(storage_wall_heights(model, rooms), default=wall_h)
    if _num(storage_h) and 0 < storage_h < CLEAR_HEIGHT_MIN and _for_storage(model):
        where = next((space_name(r) for h, r in storage_spaces(model, rooms)[0] if h == storage_h), '')
        notes.append(_note('WAREHOUSE_CLEAR_HEIGHT_LOW',
                           'ارتفاع %s %s م أقل من %s م؛ يتسع لنحو ثلاثة مستويات بالتات على الأكثر. أكّد الارتفاع الصافي المطلوب.'
                           % ('جدار' + where if where else 'الجدار', _fmt(storage_h), _fmt(CLEAR_HEIGHT_MIN)), 'height'))
    # Readiness FB-10: the walk to an exit is blocking_findings' (_egress_findings) now.
    travel, far = egress_measure(_drawn(model, template))
    if topics is not None:
        topics.add('warehouse_docks')
        if travel is not None or far is not None:
            topics.add('warehouse_egress')
        if local_layout(model) is not None or any(
                isinstance(rack, dict) and str(rack.get('kind') or 'pallet') == 'pallet' and _num(rack.get('aisle'))
                and rack['aisle'] > 0 for t in (model.get('floors') or {}) for room in _rooms(model, t)
                for rack in room.get('racks') or []):
            topics.add('warehouse_racks')
    truck_in_aisles, sprinklers_esfr = rack_truck(brief), esfr(brief)
    clearance = ESFR_CLEARANCE if sprinklers_esfr else SPRINKLER_CLEARANCE
    for t in (model.get('floors') or {}):
        for room in _rooms(model, t):
            own_h = room.get('wall_h') if _num(room.get('wall_h')) else wall_h
            for rack in room.get('racks') or []:
                if not isinstance(rack, dict):
                    continue
                name = said_name(room)
                aisle = rack.get('aisle')
                least = truck_in_aisles['aisle']
                if str(rack.get('kind') or 'pallet') == 'pallet' and _num(aisle) and 0 < aisle < least - 1e-6:
                    if truck_in_aisles['stated']:
                        text = ('ممر رفوف البالتات في «%s» بعرض %s م، أضيق من أقل ممر تعمل فيه %s (%s م).'
                                % (name, _fmt(aisle), truck_in_aisles['name'], _fmt(least)))
                    else:
                        text = ('ممر رفوف البالتات في «%s» بعرض %s م، أضيق من أقل ممر لرافعة ريتش (2.4 م)؛ يحتاج رافعات '
                                'الممرات الضيقة جدًا (VNA). اذكر نوع الرافعة في الوصف لتقاس الممرات عليها.' % (name, _fmt(aisle)))
                    notes.append(_note('WAREHOUSE_RACK_AISLE_NARROW', text, 'aisle', [t, room.get('id')]))
                if _num(rack.get('h')) and _num(own_h) and rack['h'] > own_h - clearance + 1e-6:
                    if sprinklers_esfr:
                        text = ('قمة رفوف «%s» (%s م) تترك أقل من 0.91 م تحت سقف ارتفاعه %s م، وهي المسافة التي تحتاجها '
                                'رشاشات الاستجابة السريعة المبكرة (ESFR) المذكورة في الوصف.' % (name, _fmt(rack['h']), _fmt(own_h)))
                    else:
                        text = ('قمة رفوف «%s» (%s م) تترك أقل من 0.46 م تحت سقف ارتفاعه %s م؛ ورشاشات الاستجابة السريعة المبكرة (ESFR) تحتاج 0.91 م.'
                                % (name, _fmt(rack['h']), _fmt(own_h)))
                    notes.append(_note('WAREHOUSE_RACK_SPRINKLER_CLEARANCE', text, 'sprinkler', [t, room.get('id')]))
    # Review 06: a broken or narrowed handling route is told, never left silent; it keeps
    # its place when the other notes fill the list.
    route = route_notes(model)[:MAX_ADVISORIES]
    return notes[:MAX_ADVISORIES - len(route)] + route


# --------------------------------------------- docks the plan must have ----
# Review 2026-12-01 #3: the owner's warehouse «بيتي» stated four docks; the
# import removed all four and the review, whose notes above never block, let
# the warehouse be approved with no loading door at all. These findings block:
# a warehouse with no loading door, and one with fewer dock doors than its brief
# states or than the delivered design held (meta.acs_import_docks, written by
# acs_agent_designer.fill_3d_defaults when a dock's wall could not be read).
DOCKS_IMPORT_KEY = 'acs_import_docks'


# ------------------------------------------ the docks a brief states ----
# One reader of the docks a brief states, by use: the review's brief row
# (acs_brief_check, stated_dock_count) and blocking_findings below both read
# with it. The owner's AI-designer warehouse (2026-12-06) said «ورصيفان للاستلام
# ورصيفان للشحن», four docks; the review read 2 (its numbers were alike, so one
# was kept) and this module took the largest number, so «3 أرصفة استلام و2 أرصفة
# شحن» was 3, not 5.
#   receiving: استلام، وارد، تفريغ، inbound, receiving
#   shipping:  شحن، صادر، إرسال، outbound, shipping, dispatch
#   no use:    «تحميل وتفريغ» / «تحميل/تفريغ» said together, or no use word
#   «تحميل» (loading) alone is any loading dock, except where the brief also gives a
#   receiving count of its own and no shipping count («٣ أرصفة استلام و٢ أرصفة
#   تحميل»): there it is the shipping side. A receiving count inside a loading total
#   («٤ أرصفة تحميل منها ٢ للاستلام») is part of that total, not a count of its own.
# public/app/core/brief-program.mjs (dockSide) and public/app/core/viewer.js
# (warehouseBriefFacts) read these words the same way (tests/remediation/
# fixtures/brief_check/dock_words.json holds the cases all three read).
# Counts are read as digits, number words, the dual («رصيفان/رصيفين/رصيفَي»، and
# «رصيفا تفريغ» before the noun it names; «رصيفًا للشحن» is one),
# «رصيف … واحد», «رصيف استلام» (one), «X أرصفة للاستلام» and «للاستلام رصيفان».
# Counts of different uses are summed; a use said twice is one statement (its
# larger number). A count with no use beside counts by use is the owner's own
# total: equal to their sum it is the same fact; otherwise his words disagree
# (``agrees`` False), which the review tells him and does not block on.
# «رصيف المشاة» is a pavement, and «بدون رصيف شحن» asks for nothing.
# Standard library only: this module is uploaded to the designer's sandbox
# (acs_agent_designer.CHECK_FILES).
DOCK_USES = ('receiving', 'shipping')
_AR_NUMBERS = {'واحد': 1, 'واحده': 1, 'اثنان': 2, 'اثنين': 2, 'اثنتان': 2, 'اثنتين': 2, 'ثلاث': 3, 'ثلاثه': 3,
               'اربع': 4, 'اربعه': 4, 'خمس': 5, 'خمسه': 5, 'ست': 6, 'سته': 6, 'سبع': 7, 'سبعه': 7, 'ثمان': 8,
               'ثماني': 8, 'ثمانيه': 8, 'تسع': 9, 'تسعه': 9, 'عشر': 10, 'عشره': 10}
_EN_NUMBERS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8,
               'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12}
_AR_WORD = '|'.join(sorted(_AR_NUMBERS, key=len, reverse=True))
_COUNT_WORD = _TEEN_COUNT + '|' + _AR_WORD       # «خمسة عشر رصيفًا» is fifteen, not ten
_NUMBER = r'(?P<n>\d{1,3}(?![\d.,])|(?:ال)?(?:%s)(?![\w]))' % _COUNT_WORD
_USE_WORDS = (('receiving', r'استلام|وارد|تفريغ'),
              ('shipping', r'شحن(?:ات)?|صادر|ارسال'),
              ('loading', r'تحميل'))           # read by brief_docks: shipping or no use
_ANY_USE = '|'.join(p for _, p in _USE_WORDS)
_USE = r'(?P<use>%s)(?![\w])' % _ANY_USE
_EN_USES = {'receiving': 'receiving', 'inbound': 'receiving', 'shipping': 'shipping', 'outbound': 'shipping',
            'dispatch': 'shipping', 'loading': 'loading'}
_DOCK_NOUN = re.compile(r'(?<![\w.])(?P<pre>[وبف]?)(?P<al>ال|لل)?(?P<noun>ارصفه|رصيف(?:ان|ين|ي|ا)?|'
                        r'ابواب\s+(?:ال)?تحميل|باب\s+(?:ال)?تحميل)(?![\w])')
_NOT_WALKWAY = re.compile(r'\s+(?:لل|ال|ل)?مشا')     # «رصيف المشاة» is a pavement, not a dock
_COUNT_BEFORE = re.compile(r'(?<![\w.])(?P<and>[وب]?)' + _NUMBER + r'\s+(?:من\s+)?$')
_COUNT_AFTER = re.compile(r'(?:\s+(?:لل|ل|ال)?(?P<muse>%s)(?![\w]))?\s+' % _ANY_USE
                          + r'(?P<n>%s(?![\w])(?!\s*(?:م(?![\w])|متر))|(?:ال)?(?:%s)(?![\w])|\d{1,3}(?![\d.,])' % (_TEEN_COUNT, _AR_WORD)
                          + r'(?!\s*(?:م(?![\w])|متر|m(?![\w])|%|×|x(?![\w])|\*)))')
_USE_AFTER = re.compile(r'\s+(?:لل|ل|ال)?' + _USE)
_INDEFINITE_USE = re.compile(r'\s+(?:لل|ل)?' + _USE)
_CONSTRUCT_USE = re.compile(r'\s+(?:ال)?' + _USE)
_BOTH_USES = re.compile(r'\s*(?:و|او|/)\s*(?:لل|ل|ال)?' + _USE)
_USE_BEFORE = re.compile(r'(?:^|[\s،,:(])و?(?P<word>(?:لل|ل|ال)?' + _USE + r')\s*[:：]?\s*$')
_EACH = re.compile(r'(?:^|\s)(?:كل|لكل|اي)\s+$')
_MORE = re.compile(r'(?:\s*[،,]?\s*(?:منها|منهم)\s+(?:و\s*)?|\s*[،,]?\s*و\s*)' + _NUMBER + r'\s+(?:لل|ل)' + _USE)
_NEGATED = re.compile(r'(?:^|\s)(?:بدون|بلا|دون|لا|ليس|ليست|غير|ما\s+فيه|ما\s+نبي|مانبي|without|no)'
                      r'\s+(?:\S+\s+){0,1}$')
_EN_DOCKS = re.compile(r'(?<![\w.])(?P<n>\d{1,3}|%s)\s+(?:(?P<use>%s)\s+)?(?:truck\s+|loading\s+)?docks?(?:\s+doors?)?'
                       r'(?:\s+for\s+(?P<use2>%s))?(?![\w])'
                       % ('|'.join(_EN_NUMBERS), '|'.join(_EN_USES), '|'.join(_EN_USES)))
_FOLD = {ord(c): str(i) for i, c in enumerate('٠١٢٣٤٥٦٧٨٩')}
_FOLD.update({ord(c): str(i) for i, c in enumerate('۰۱۲۳۴۵۶۷۸۹')})
_FOLD.update({ord('أ'): 'ا', ord('إ'): 'ا', ord('آ'): 'ا', ord('ٱ'): 'ا', ord('ة'): 'ه', ord('ى'): 'ي',
              ord('٫'): '.', ord('٬'): ','})
_MARK = re.compile('[ً-ْٰـ]')


def _folded(text):
    """(text with plain Arabic letters, ASCII digits and lower case, the original index of each character)."""
    out, where = [], []
    for i, ch in enumerate(text):
        if _MARK.match(ch):
            continue
        ch = ch.translate(_FOLD)
        low = ch.lower()
        out.append(low if len(low) == 1 else ch)
        where.append(i)
    return ''.join(out), where


def _count(word):
    word = word.strip()
    word = word[2:] if word.startswith('ال') and word[2:] in _AR_NUMBERS else word
    return int(word) if word.isdigit() else _AR_NUMBERS.get(word, _EN_NUMBERS.get(word)) or _teen(word[2:] if word.startswith('ال') else word)


# ------------------------------------------- the brief's door for trucks ----
# «باب شاحنات أرضي بعرض 5 م»، «بابان للشاحنات»: a door a truck drives in by; the doors of a dock
# are brief_docks'. What is said of it stands in its own clause (_door_said) or just before it
# («من الشرق باب شاحنات»). Until the brief's reader keeps a row for it, this is what tells the
# customer that his door was drawn otherwise than he said.
_DOOR_N = r'(?P<%s>\d+(?:\.\d+)?|(?:' + _AR_WORD + r')(?!\w))'
_DOOR_UNIT = r'\s*(?:(?P<%s>سم)|(?:م|متر|مترا|امتار)(?![\w²2])(?P<%s>\s+ونصف)?)'
_TRUCK_DOOR_SAID = re.compile(
    r'(?<!\w)[وب]?(?P<door>(?:ال)?(?:ابوابا?|باب(?P<two>ان|ين)?ا?)(?!\w)'
    r'(?P<in>(?:\s+(?!عن\s|\S*(?:رصيف|ارصف|تحميل|باب|ابواب))[^\s،,؛:]+){0,4}?)\s+(?:لل|ال|ل)?شاحن\w*)')
_DOOR_SIZES = (
    re.compile(_DOOR_N % 'w' + r'\s*(?:م|متر|مترا|امتار)?\s*(?:[×xX*]|في)\s*' + _DOOR_N % 'h' + r'(?:%s)?' % (_DOOR_UNIT % ('cm', 'half'))),
    re.compile(r'عرض\w*(?:\s+الباب)?\s*[:=]?\s*' + _DOOR_N % 'w' + r'(?:%s)?' % (_DOOR_UNIT % ('cm', 'half'))),
    re.compile(_DOOR_N % 'w' + _DOOR_UNIT % ('cm', 'half') + r'\s+عرض'),
    re.compile(r'(?:ارتفاع|علو)\w*(?:\s+الباب)?\s*[:=]?\s*' + _DOOR_N % 'h' + r'(?:%s)?' % (_DOOR_UNIT % ('cm', 'half'))),
    re.compile(_DOOR_N % 'h' + _DOOR_UNIT % ('cm', 'half') + r'\s+(?:ارتفاع|علو)'))
_DOOR_PLAIN = re.compile(r'(?<![\d.×xX*])(?<!بعد )(?<!مسافه )' + _DOOR_N % 'w' + _DOOR_UNIT % ('cm', 'half') + r'(?!\s+(?:عن|من)\s)')
# The clause ends with the sentence, at a new item («ومكتب»، «، غرفة حارس») or at a room's or the
# yard's name; a «و» or a comma that goes on with the door's own size or side does not end it.
_DOOR_ON = (r'(?:(?:(?:ب|وب|و)?(?:ال)?(?:عرض|ارتفاع|علو|مقاس|قياس|ابعاد)|(?:من|علي|في|جهه|ناحيه)\s+(?:ال)?(?:جهه|واجهه|ناحيه|شارع|شمال|جنوب|'
            r'شرق|غرب|خلف|امام|جانب)|يكون|يفتح|يطل)|(?:ال)?(?:واحد|ثاني|اخر|نصف)(?!\w)|ل?كل\s+(?:باب|منها|واحد)|\s*\d+(?:\.\d+)?\s*(?:م|متر)(?!\w))')
_DOOR_ENDS = re.compile(r'[\n؛]|\.(?!\d)|\s*[،,](?!\s*و?\s*%s)|\sو(?!%s|اجه|احد|اسع|سط)' % (_DOOR_ON, _DOOR_ON)
                        + r'|\s(?:ل|لل|في\s+|ب|بال)?(?:ال)?(?:غرف|صال|مكتب|مكاتب|رصيف|ارصف|ارض(?!ي)|ساح|موقف|مواقف|سور|مبني|ممر|رف|رفوف)\w*')
_DOOR_AT = re.compile(r'\s(?:علي|من|في|نحو|لل|ل)\s*(?:جهه\s+)?(?:ال)?(?P<street>شارع)|(?:ال(?=امام|خلف|جانب)|(?=(?:امام|خلف|جانب)ي))'
                      r'(?:(?P<front>امام)|(?P<back>خلف)|(?P<beside>جانب))(?:ي|يه)?(?!\w)')
STREET_WIDTH_MIN = 10.0     # «على شارع شمالي عرض 20 م»: a width this large after «شارع» is the street's


def _door_said(t, start, end, inner):
    """({'w', 'h', 'sides'}, where it ends): what the folded text ``t`` says of the truck door
    whose words stand at [start, end); ``inner``: the words between «باب» and «شاحنات» («باب
    بعرض 5 م للشاحنات»)."""
    from acs_brief_check import _AT_SIDE, _SIDE_KEY
    metres = lambda n, m: ((float(n) if n[0].isdigit() else _AR_NUMBERS[n]) + (0.5 if m.group('half') else 0)) / (100 if m.group('cm') else 1)
    out, last, stop = {}, end, _DOOR_ENDS.search(t, end)
    tail = t[end:stop.start() if stop else len(t)]
    for text, base in ((tail, end), (inner, None)):
        street = text.find('شارع')
        for pattern in _DOOR_SIZES + (_DOOR_PLAIN,):
            m = None if pattern is _DOOR_PLAIN and out else pattern.search(text)
            got = {k: metres(m.group(k), m) for k in 'wh' if k in pattern.groupindex} if m else {}
            if not got or 0 <= street < m.start() and got.get('w', 0) >= STREET_WIDTH_MIN:
                continue
            for k, v in got.items():
                out.setdefault(k, v)
            last = max(last, base + m.end()) if base is not None else last
    named = list(re.finditer(_AT_SIDE + r'|\s(?:ال)?(?P<face>شمال|شرق|جنوب|غرب)(?:ي|يه)(?!\w)', tail))
    before = re.search(_AT_SIDE + r'(?:\s+(?:يوجد|فيه|نريد|اريد|نبي|ابي|ابغي|نبغي))?\s*:?\s*$', t[max(0, start - 40):start])
    if named:
        out['sides'], last = tuple(dict.fromkeys(_SIDE_KEY[m.group('side') or m.group('face')] for m in named)), max(last, end + named[-1].end())
    elif before:
        out['sides'] = (_SIDE_KEY[before.group('side')],)
    else:
        way, front = _DOOR_AT.search(tail), street_side(t)
        if way and front:
            out['sides'] = (_OPPOSITE[front],) if way.group('back') else ('E', 'W') if way.group('beside') and front in 'NS' else \
                ('N', 'S') if way.group('beside') else (front,)
            last = max(last, end + way.end())
    return out, last


def truck_door_said(brief):
    """[{'said', 'width', 'height', 'sides', 'many', 'exact'}]: each door for trucks ``brief`` asks
    for, in his words, with the clear size in metres, the façades and the number it gives (None
    and () where it gives none; ``exact``: the number is said), False where it asks for none
    («بدون باب شاحنات»), None where it says nothing of one."""
    from acs_brief_check import _Reader
    said, refused, out = _Reader(brief if isinstance(brief, str) else ''), False, []
    t = said.low
    for m in _TRUCK_DOOR_SAID.finditer(t):
        got, end = _door_said(t, m.start(), m.end(), m.group('in'))
        if said.negated(m.start('door'), m.end('door')):
            refused = refused or not got.get('sides')       # «بدون باب شاحنات من الشمال» refuses that side alone
            continue
        count = _COUNT_BEFORE.search(t, max(0, m.start() - 24), m.start())
        n = count and _count(count.group('n')) or (2 if m.group('two') else 1)
        one = {'said': said.original(count.start('n') if count else m.start('door'), end).strip(), 'width': got.get('w'),
               'height': got.get('h'), 'sides': got.get('sides') or (), 'many': max(1, min(n, 4)),
               'exact': bool(count or m.group('two') or re.match(r'\s+واحد(?!\w)', t[m.end():]))}
        first = out[-1] if out else None
        other = first and not t.startswith('ال', m.start('door')) and (
            re.match(r'\s+(?:اخر|ثاني)', t[m.end():]) or any(one[k] and first[k] and one[k] != first[k] for k in ('width', 'sides')))
        if first is None or other:
            out.append(one)
            continue
        # «وفيه باب شاحنات. باب الشاحنات من الشرق»: the same door, and more said of it.
        more = [k for k in ('width', 'height', 'sides') if one[k] and not first[k]]
        if more:
            first['said'] = '%s» و«%s' % (first['said'], one['said']) if any(first[k] for k in ('width', 'height', 'sides')) or first['exact'] \
                else one['said']
            first.update({k: one[k] for k in more})
    return out or (False if refused else None)


def _use_of(word):
    return next((use for use, pattern in _USE_WORDS if re.fullmatch(pattern, word)), None)


HEAD = 'head'                     # a mention that is a dock noun's own count


def _dock_mentions(t):
    """[(start, end, count, use, of)] in the folded text ``t``: one per dock noun
    with a count (``of`` HEAD), then the «و2 للشحن» or «منها 2 للاستلام» that
    follow it (``of`` the use of the count they follow). ``use`` is 'receiving',
    'shipping', 'loading' («تحميل» alone) or None."""
    found, taken = [], []

    def free(a, b):
        return all(b <= x or a >= y for x, y in taken)

    for m in _DOCK_NOUN.finditer(t):
        noun = re.sub(r'\s+', ' ', m.group('noun'))
        start = m.start('al') if m.group('al') else m.start('noun')
        end = m.end()
        if _NOT_WALKWAY.match(t, end):
            continue
        joined = bool(m.group('pre'))          # «ورصيفان»: a new item of a list, not the end of a phrase
        n = word = None
        if noun in ('رصيفان', 'رصيفين', 'رصيفي') or (noun == 'رصيفا' and _CONSTRUCT_USE.match(t, end)):
            n = 2                     # «رصيفا تفريغ»، «رصيفا الاستلام»: the dual before the noun it names
        else:
            before = None if joined else _COUNT_BEFORE.search(t, max(0, start - 24), start)
            after = _COUNT_AFTER.match(t, end)
            if before and free(before.start('n'), before.end('n')):
                n, start, joined = _count(before.group('n')), before.start('n'), bool(before.group('and'))
            elif after and free(after.start('n'), after.end('n')):
                n, end, word = _count(after.group('n')), after.end('n'), after.group('muse')
            elif noun in ('رصيف', 'رصيفا') and not m.group('al') and not _EACH.search(t, max(0, start - 8), start):
                one = _INDEFINITE_USE.match(t, end)          # «رصيف استلام», «رصيفًا للشحن»: one
                if one:
                    n, word, end = 1, one.group('use'), one.end()
        if n is None or not 1 <= n <= 200:
            continue
        if word is None:
            here = _USE_AFTER.match(t, end)
            if here:
                word, end = here.group('use'), here.end()
        if noun == 'رصيفي' and word is None:
            continue                  # «رصيفَي» is a dual only before the word it names
        said = None
        if word is not None:
            use = _use_of(word)
        else:
            said = None if joined else _USE_BEFORE.search(t, max(0, start - 24), start)
            use = _use_of(said.group('use')) if said else None
            if use is not None:
                start = said.start('word')          # «للاستلام رصيفان»: the use is said first
            elif 'تحميل' in noun:
                use = 'loading'                     # «4 أبواب تحميل»
        both = _BOTH_USES.match(t, end) if use is not None and said is None else None
        if both and _use_of(both.group('use')) != use:
            use, end = None, both.end()   # «للتحميل والتفريغ»، «تحميل/تفريغ»، «للاستلام والشحن»: either use
        if _NEGATED.search(t, max(0, start - 24), start):
            continue
        taken.append((start, end))
        found.append((start, end, n, use, HEAD))
        more = _MORE.match(t, end)
        while more and _use_of(more.group('use')) in DOCK_USES and _count(more.group('n')):
            found.append((more.start('n'), more.end(), _count(more.group('n')), _use_of(more.group('use')), use))
            taken.append((more.start('n'), more.end()))
            more = _MORE.match(t, more.end())
    for m in _EN_DOCKS.finditer(t):
        n = _count(m.group('n'))
        if n and 1 <= n <= MAX_DOCKS and free(m.start(), m.end()) and not _NEGATED.search(t, max(0, m.start() - 24), m.start()):
            found.append((m.start(), m.end(), n, _EN_USES[m.group('use') or m.group('use2') or 'loading'], HEAD))
    return sorted(found, key=lambda f: f[:3])


def _loading_use(mentions):
    """What «تحميل» alone names in these mentions: 'shipping' where a receiving
    count of its own is given and no shipping count, else None (any dock)."""
    apart = any(use == 'receiving' and (of == HEAD or of in DOCK_USES) for _, _, _, use, of in mentions)
    shipping = any(use == 'shipping' for _, _, _, use, _ in mentions)
    return 'shipping' if apart and not shipping else None


def brief_docks(brief):
    """The docks ``brief`` states, or None: {'total', 'by_use': {use: count},
    'stated_total', 'agrees', 'least', 'span': (start, end)}.

    ``total`` is the sum of the counts by use; with none by use, the count
    stated without one. When that count and the sum disagree, ``total`` is the
    count the owner stated as his total, ``agrees`` is False and ``least`` the
    smaller of the two. ``span`` is where in ``brief`` the counts are said."""
    if not isinstance(brief, str) or not brief.strip():
        return None
    t, where = _folded(brief)
    mentions = _dock_mentions(t)
    if not mentions:
        return None
    loading = _loading_use(mentions)
    by_use, said = {}, None
    for _, _, n, use, _ in mentions:
        use = loading if use == 'loading' else use
        if use is None:
            said = max(said or 0, n)
        else:
            by_use[use] = max(by_use.get(use, 0), n)
    by_use = {use: by_use[use] for use in DOCK_USES if use in by_use}
    uses = sum(by_use.values())
    agrees = not by_use or said is None or said == uses
    total = uses if by_use and agrees else said
    first, last = mentions[0], max(mentions, key=lambda m: m[1])
    span = (where[first[0]], where[last[1] - 1] + 1)
    if span[1] - span[0] > 200:
        span = (where[first[0]], where[first[1] - 1] + 1)
    return {'total': total, 'by_use': by_use, 'stated_total': said, 'agrees': agrees,
            'least': total if agrees else min(said, uses), 'span': span}


def brief_dock_count(brief):
    """The number of loading docks the brief states («أربعة أرصفة»، «رصيفَي تحميل»،
    «4 loading docks»), or None. Counts by use are summed: «رصيفان للاستلام
    ورصيفان للشحن» is 4 (brief_docks)."""
    found = brief_docks(brief)
    return found['total'] if found else None


_RECEIVING_ROLES = _INBOUND | {'inbound_docks', 'unloading', 'fast_unload'}
_SHIPPING_ROLES = _OUTBOUND | {'outbound_docks'}
_ROOM_RECEIVING = re.compile(r'استلام|وارد|تفريغ|receiv|inbound')
_ROOM_SHIPPING = re.compile(r'شحن(?!\s+(?:ال)?(?:بطاري|رافع))|صادر|ارسال|shipping|outbound|dispatch')
_ROOM_LOADING = re.compile(r'تحميل|(?<!un)loading')
_ROOM_BOTH = re.compile(r'تحميل\s*(?:و|او|/)\s*(?:لل|ل|ال)?تفريغ|تفريغ\s*(?:و|او|/)\s*(?:لل|ل|ال)?تحميل')


def dock_use(group, room):
    """'receiving', 'shipping', 'loading' or None for one dock group: its own
    ``use``, else its room's role, else its room's name when that names one use
    only. 'loading' is a room named for loading («أرصفة التحميل») and no other use:
    docks_by_use reads it as the brief reader reads «تحميل» (brief_docks)."""
    own = str(group.get('use') or '').strip().lower() if isinstance(group, dict) else ''
    if own:
        return 'receiving' if own in _RECEIVING_ROLES else 'shipping' if own in _SHIPPING_ROLES else None
    role = _role(room) if isinstance(room, dict) else ''
    if role in _RECEIVING_ROLES:
        return 'receiving'
    if role in _SHIPPING_ROLES:
        return 'shipping'
    if role in DOCK_ROLES:
        return None               # a shared dock zone: either use
    name = _ROOM_BOTH.sub(' ', _folded(str(room.get('name') or '') if isinstance(room, dict) else '')[0])
    receiving, shipping = bool(_ROOM_RECEIVING.search(name)), bool(_ROOM_SHIPPING.search(name))
    if receiving == shipping:
        return 'loading' if not receiving and _ROOM_LOADING.search(name) else None
    return 'receiving' if receiving else 'shipping'


def dock_doors(model):
    """Dock doors on the ground floor (each group's count)."""
    template = ground_template(model)
    if template is None:
        return 0
    total = 0
    for room in _rooms(model, template):
        for d in room.get('docks') or []:
            if isinstance(d, dict):   # where it stands is the handoff's check, not a missing door
                total += d['count'] if type(d.get('count')) is int and 1 <= d['count'] <= MAX_DOCKS_PER_GROUP else 1
    return total


def _way_for_trucks(a, b):
    """How a truck passes between two spaces of one storey that share a wall: 'door', a door or a
    gate stands in it (``a`` and ``b`` with their vehicle doors alone); 'side', neither has a wall
    there for a truck's width; or None."""
    import acs_residential_access as RA
    found = None
    for side, other in _OPPOSITE.items():
        (line, lo, hi), (line2, lo2, hi2) = RA.edge(a, side), RA.edge(b, other)
        low, high = max(lo, lo2), min(hi, hi2)
        if not RA.one_wall(line, line2) or high - low < SLOT_M - 1e-6:
            continue
        if any(min(q, high) - max(p, low) > 1e-6 for p, q in RA.portals(a, side) + RA.portals(b, other)):
            return 'door'
        if high - low >= VEHICLE_DOOR_MIN_W - 1e-6 and not RA.walled_from(a, side, b) and not RA.walled_from(b, other, a):
            found = 'side'
    return found


def _driven_into(rooms):
    """id() of the rooms of a storey a truck drives into, from the open air or from another of them:
    over a side left open for a truck's width (VEHICLE_DOOR_MIN_W), or by a door or a gate for
    vehicles. ``rooms`` with their vehicle doors alone. What a person walks into, by any gate of
    0.6 m, is acs_residential_access._walked_into."""
    import acs_residential_access as RA
    out = set()

    def reached(room):
        if RA.outside_doors(room, rooms, out) or any(id(o) in out and _way_for_trucks(room, o) for o in rooms if o is not room):
            return True
        for side, facing in _OPPOSITE.items():
            if RA.open_side(room, side):
                held = [o for o in rooms if id(o) not in out or RA.walled_from(o, facing, room)]
                if any(b - a >= VEHICLE_DOOR_MIN_W - 1e-6 for a, b in RA.exterior_runs(room, held, side, True)):
                    return True
        return False

    while more := {id(r) for r in rooms if id(r) not in out and reached(r)}:
        out |= more
    return out


def vehicle_doors(model):
    """Ground-floor ways a truck drives into the building by: the truck doors of its rooms onto the
    outside (outside_vehicle_doors) or onto an open space people walk into; or, with none, the truck
    doors written in such a space, or in a room with an open front, on the wall of another room, and a
    room's side left open to a yard a truck drives into (_driven_into). A yard entered by a person's
    gate lets no truck in: with one left open to its hall, a warehouse no truck can enter was approved
    (26 Dec 2026). A truck door in a room's own wall behind such a gate, or behind a portico drawn
    closed (_outlined), counts as it always did: nobody measured what stands before it."""
    import acs_residential_access as RA
    template = ground_template(model)
    stated = _rooms(model, template) if template else []
    storey = RA.yards_drawn(model, template, stated) if template else []
    outside = RA._walked_into(storey)
    while gated := {id(r) for r, _ in outside_vehicle_doors(storey, outside) if _outside_space(r)} - outside:
        outside |= gated
    count = sum(not _outside_space(room) for room, _ in outside_vehicle_doors(storey, outside))
    if count:
        return count
    trucks = [dict(_outlined(r), doors=[d for d in r.get('doors') or []
                                        if isinstance(d, dict) and vehicle_door(d, industrial=True)]) for r in storey]
    driven = _driven_into(trucks)
    # A hall that lists no walls is open to the rooms beside it, and the sheets draw its outline on the yard's side.
    halls = [(t, t if isinstance(r.get('walls'), list) else dict(t, walls=list(EDGES)))
             for r, t in zip(stated, trucks) if not _outside_space(r)]
    count = 0
    for room, truck in zip(storey, trucks):
        in_yard = _outside_space(room) and id(truck) in driven
        if id(truck) in driven or id(room) in outside and _outlined(room) is room:
            ways = [_way_for_trucks(truck, hall) for own, hall in halls if own is not truck]
            count += sum(way == 'door' or way == 'side' and in_yard for way in ways)
    return count


def docks_not_fitting(model):
    """Ground-floor dock walls whose doors overlap one another or run past the
    wall's ends: [(room, edge, doors on that wall, wall length)]. Only dock groups
    that state their offset and width (and pitch, for more than one door) are
    measured; the compiler's defaults are not guessed here."""
    template = ground_template(model)
    out = []
    for room in _rooms(model, template) if template else []:
        spans = {}
        for d in room.get('docks') if isinstance(room.get('docks'), list) else []:
            if not (isinstance(d, dict) and d.get('edge') in EDGES and type(d.get('count')) is int
                    and 1 <= d['count'] <= MAX_DOCKS_PER_GROUP and _num(d.get('offset'))
                    and _num(d.get('width')) and d['width'] > 0):
                continue
            pitch = d.get('pitch')
            if d['count'] > 1 and not (_num(pitch) and pitch > 0):
                continue
            for i in range(d['count']):
                centre = d['offset'] + (pitch * i if i else 0.0)
                spans.setdefault(d['edge'], []).append((centre - d['width'] / 2, centre + d['width'] / 2))
        _, _, width, depth = _rect(room)
        for edge in EDGES:
            doors = sorted(spans.get(edge) or [])
            length = width if edge in ('N', 'S') else depth
            if doors and (doors[0][0] < -1e-6 or max(b for _, b in doors) > length + 1e-6
                          or any(b[0] < a[1] - 1e-6 for a, b in zip(doors, doors[1:]))):
                out.append((room, edge, len(doors), length))
    return out


def blocking_findings(model, brief=None, requirements=None, transcription=False):
    """Review issues that block a warehouse's approval: no loading door at all,
    fewer dock doors than its brief states or the delivered design held, or dock
    doors their wall cannot hold (overlapping, or past its ends: review G09); on
    land whose two sides are stated, a truck court shorter than one truck, so the
    truck stands outside the plot at the dock (QA 2026-12-08, FE-3); a walled room
    with no door where the review cannot trace access itself (FE-4); and its exits
    (readiness FB-10, _egress_findings): none at all, fewer than its people need,
    or a point farther than the limit from one. A plan traced from the owner's own
    drawing that states no docks, and its doors, are only told; its exits are held
    to the same rules as any plan."""
    if not isinstance(model, dict) or not is_warehouse(model) or ground_template(model) is None:
        return []
    return (_dock_findings(model, brief, requirements, transcription)
            + _court_findings(model, brief, requirements, transcription)
            + _egress_findings(model)
            + _access_findings(model, transcription))


def _plot_stated(requirements):
    """Both sides of the land are stated rows (the brief or the plot form), so the
    model's site is the owner's land and what lies beyond it is not his."""
    return all(_confirmed(requirements, m) is not None for m in ('site_width_m', 'site_depth_m'))


def _court_findings(model, brief, requirements, transcription):
    """WAREHOUSE_TRUCKS_OUTSIDE_PLOT: a dock wall whose court inside the plot is
    shorter than the brief's truck (trucks), one finding for the plan. It blocks on
    stated land (_plot_stated); where only the model's own site bounds the plan,
    the land beyond it is not known and the same words are told."""
    template, site = ground_template(model), _site(model)
    if site is None or site_is_building(requirements):
        return []
    truck, street = trucks(brief), street_side(brief)
    try:
        from acs_geometry_contract import plan_north_deg
        turned = bool(plan_north_deg(model))
    except Exception:       # a model the contract cannot read: no street is named
        turned = True
    short, seen = [], set()
    for room in _rooms(model, template):
        for d in room.get('docks') or []:
            if not isinstance(d, dict) or d.get('edge') not in EDGES or (id(room), d['edge']) in seen:
                continue
            seen.add((id(room), d['edge']))
            court = court_depth(room, d['edge'], site)
            if court < truck['length'] - 1e-6:
                short.append('أمام أرصفة «%s» على الواجهة %s%s %s' % (
                    said_name(room), SIDE_AR[d['edge']],
                    ' (على الشارع)' if street == d['edge'] and not turned else '',
                    'لا تبقى أي مسافة داخل الأرض' if court < 0.05 else 'تبقى %s م فقط داخل الأرض' % _fmt(court)))
    if not short:
        return []
    blocking = not transcription and _plot_stated(requirements)
    return [{'code': 'WAREHOUSE_TRUCKS_OUTSIDE_PLOT', 'severity': 'error' if blocking else 'advisory',
             'topic': 'dock',
             'message': '%s، وطول %s، فتقف الشاحنة عند الرصيف خارج حدود الأرض. المطلوب أن يكون التحميل '
                        'والتنزيل داخل الأرض دون إعاقة دخول الشاحنات وخروجها، وساحة مناورتها نحو %s م. '
                        'أبعِد المبنى عن واجهة الأرصفة أو انقل الأرصفة إلى واجهة أمامها ساحة كافية، أو صغّر المبنى. '
                        'المرجع: %s.'
                        % ('؛ '.join(short[:6]), truck['name'], _fmt(truck['court']), LOADING_INSIDE_PLOT_AR)}]


def _openings_listed(model):
    """Every room on every storey states its doors and windows (or is wall-less):
    the review then traces each room's access as drawn (acs_plan_bridge's
    openings_explicit), and a missing door is its finding, not this module's."""
    for template in model.get('floors') or {}:
        for room in _rooms(model, template):
            if room.get('walls') == 'none':
                continue
            if not isinstance(room.get('doors'), list) or not isinstance(room.get('windows'), list):
                return False
            for o in room['doors'] + room['windows']:
                w, h = (o.get('width', o.get('w')), o.get('height', o.get('h'))) if isinstance(o, dict) else (None, None)
                if not (_num(w) and w > 0 and _num(h) and h > 0 and o.get('edge') in EDGES and _num(o.get('offset'))):
                    return False
    return True


def _travel_limit(model):
    """(blocking limit, where it comes from in Arabic): 122 m for a building of one
    storey whose walls are at least 7.3 m high (IBC 2015 1017.2.2), else 76 m."""
    storeys = [lv for lv in model.get('levels') or [] if isinstance(lv, dict) and lv.get('kind') != 'roof']
    wall_h, own = model.get('wall_h'), 'ل' + _said_type(model)
    if len(storeys) == 1 and _num(wall_h) and wall_h >= 7.3 - 1e-6:
        return EGRESS_TRAVEL_ONE_STOREY_M, own + ' من دور واحد لا يقل ارتفاعه عن 7.3 م ومرشوش بالرشاشات كاملًا'
    return EGRESS_TRAVEL_M, own + ' مرشوش بالرشاشات'


def _egress_findings(model):
    """The warehouse's exits (readiness FB-10, D1-32), held to acs_life_safety.RULES
    on every path, a plan read from the owner's file included:
    WAREHOUSE_NO_PERSONNEL_EXIT, no door a person leaves the ground storey by (dock
    and truck doors are not exits); WAREHOUSE_EXITS_SHORT, fewer personnel exits
    than the storey's people need (occupant_load, exits_required);
    WAREHOUSE_EGRESS_DISTANCE, the walk to the nearest exit (exit_travel), or with
    none measured its straight-line lower bound, longer than the limit: 76 m, or
    122 m on one storey at least 7.3 m high, where the walk between the two is
    told; and WAREHOUSE_HALL_NO_EXIT, told: the largest open zone left only through
    another room. Each ends with where its rule comes from (acs_life_safety.note_ar)."""
    import acs_life_safety as LS

    def finding(code, message, severity=None, room_ref=None):
        if severity is None:
            severity = 'error' if LS.blocks(code) else 'advisory'
        item = {'code': code, 'severity': severity, 'topic': 'egress',
                'message': message + ' ' + LS.note_ar(code) if LS.note_ar(code) else message}
        if room_ref is not None:
            item['room_ref'] = room_ref
        return item

    template = ground_template(model)
    every = _drawn(model, template)
    rooms = [r for r in every if not _open_air_room(r)]
    if not rooms:
        return []
    out = []
    own = _said_type(model)
    exits = personnel_exits_of(every)
    shut = _shut_yards_told(every, exits)
    if not exits and shut:
        out.append(finding('WAREHOUSE_NO_PERSONNEL_EXIT',
                           'لا يوجد في %s باب للأفراد يُخرج منه إلى الخارج: أبواب الأفراد في الدور الأرضي تفتح على %s. '
                           '%sأضف بابًا للأفراد على جدار خارجي للصالة.' % (_the(own), shut[0], shut[1]),
                           room_ref=[template, shut[2].get('id')]))
    elif not exits:
        out.append(finding('WAREHOUSE_NO_PERSONNEL_EXIT',
                           'لا يوجد في %s باب للأفراد يُخرج منه إلى الخارج؛ أبواب الأرصفة والشاحنات لا تُعدّ '
                           'مخرجًا للأفراد. أضف بابًا للأفراد على جدار خارجي للصالة (ويُفضّل مخرجان متباعدان)، '
                           'وبابًا لمدخل الإدارة.' % _the(own)))
    load = occupant_load(rooms)
    need = exits_required(load)
    if exits and len(exits) < need:
        told = len(exits) >= exits_required(occupant_load(rooms, stated_only=True))
        production = any(works_in(r) == 'production' for r in rooms)
        out.append(finding('WAREHOUSE_EXITS_SHORT',
                           'في الدور الأرضي ل%s %s للأفراد، ويتسع لنحو %s (46.5 م² للشخص في التخزين '
                           'و9.3 م² في المكاتب%s)، فيلزمه %s على الأقل. أضف مخارج للأفراد على الجدران الخارجية '
                           'للصالة متباعدة بعضها عن بعض.%s%s'
                           % (_the(own)[1:], exits_words(len(exits)), people(load), ' وصالات الإنتاج' if production else '', exits_words(need),
                              ' ولا يُعدّ مخرجًا باب يفتح على %s؛ %sأضف مخرجًا آخر.' % shut[:2] if shut else '',
                              ' هذا العدد تقدير يراجعه المهندس، فلا يمنع الاعتماد.' if told else ''),
                           severity='advisory' if told else None))
    limit, where = _travel_limit(model)
    travel, far = egress_measure(every)
    if travel is not None and travel[0] > EGRESS_TRAVEL_M:
        walked = ('أبعد نقطة في الدور الأرضي تمشي نحو %s م إلى أقرب مخرج أفراد (%s)، داخل الغرف وعبر أبوابها'
                  % (_fmt(travel[0]), 'مخرج واحد' if len(travel[1]) == 1 else exits_words(len(travel[1]))))
        if travel[0] > limit:
            out.append(finding('WAREHOUSE_EGRESS_DISTANCE',
                               '%s، والحد %s م %s. أضف مخرجًا للأفراد أقرب إلى تلك المنطقة أو قسّم الكتلة.'
                               % (walked, _fmt(limit), where)))
        else:
            out.append(finding('WAREHOUSE_EGRESS_DISTANCE',
                               '%s، أطول من %s م ل%s مرشوش، ويُقبل حتى %s م %s. أكّد الرشاشات الكاملة في الوصف '
                               'أو أضف مخرجًا أقرب.' % (walked, _fmt(EGRESS_TRAVEL_M), own, _fmt(limit), where),
                               severity='advisory'))
    if far is not None and far > EGRESS_TRAVEL_M:
        line = ('أبعد نقطة في الدور الأرضي تبعد %s م في خط مستقيم عن أقرب جدار خارجي، فلا يقصر مسار الهروب منها إلى '
                'أي مخرج على المحيط عن ذلك' % _fmt(far))
        if far > limit:
            out.append(finding('WAREHOUSE_EGRESS_DISTANCE',
                               '%s، والحد %s م %s. يلزم مخرج داخلي محمي أو تقسيم الكتلة.' % (line, _fmt(limit), where)))
        else:
            out.append(finding('WAREHOUSE_EGRESS_DISTANCE',
                               '%s، وهو أطول من %s م ل%s مرشوش، ويُقبل حتى %s م %s. أكّد الرشاشات الكاملة في الوصف أو قسّم '
                               'الكتلة.' % (line, _fmt(EGRESS_TRAVEL_M), own, _fmt(limit), where), severity='advisory'))
    zones = sorted([r for r in rooms if not _walls(r)], key=lambda r: -_rect(r)[2] * _rect(r)[3])
    if exits and zones and not any(room is zones[0] for room, _ in exits) and any(
            _outside_runs(zones[0], rooms, side) for side in EDGES):
        out.append(finding('WAREHOUSE_HALL_NO_EXIT',
                           'لا يُخرج من «%s» إلى الخارج إلا عبر غرفة أخرى؛ يجوز ذلك عبر غرفة ملحقة بها، والأفضل '
                           'مخرج للأفراد على جداره الخارجي.' % (zones[0].get('name') or zones[0].get('id')),
                           room_ref=[template, zones[0].get('id')]))
    return out


def _access_findings(model, transcription):
    """WAREHOUSE_ROOM_NO_DOOR (blocking: a room walled on every side with no door,
    while the review cannot trace access; its topology is then NOT_VERIFIED, which
    already holds approval, and this says why). The exits are _egress_findings'."""
    severity = 'advisory' if transcription else 'error'
    out = []
    if not _openings_listed(model):
        shut = []
        for level in model.get('levels') or []:
            t = level.get('template') if isinstance(level, dict) and level.get('kind') != 'roof' else None
            for room in _rooms(model, t) if t else []:
                if (len(_walls(room)) == 4 and not room.get('doors') and _role(room) not in _NOT_A_ROOM
                        and not _open_air_room(room) and not any(room is r for _, r in shut)):
                    shut.append((t, room))
        for t, room in shut[:12]:
            out.append({'code': 'WAREHOUSE_ROOM_NO_DOOR', 'severity': severity, 'topic': 'access',
                        'room_ref': [t, room.get('id')],
                        'message': '«%s» غرفة مغلقة الجدران من كل جهة ولا باب لها، فلا يُدخل إليها. أضف لها بابًا إلى '
                                   'الصالة أو الممر أو إلى الخارج قبل الاعتماد.' % said_name(room)})
    return out


def _dock_findings(model, brief, requirements, transcription):
    """The dock doors' findings (blocking_findings)."""
    crowded, own = docks_not_fitting(model), _said_type(model)
    fit = [{'code': 'WAREHOUSE_DOCKS_DO_NOT_FIT', 'severity': 'error', 'topic': 'dock',
            'message': '%s. لا يُعتمد %s بأبواب أرصفة متداخلة: قلّل عددها أو وسّع الواجهة قبل الاعتماد.'
                       % ('؛ '.join('أبواب أرصفة «%s» على الواجهة %s (عددها %d) لا يتسع لها جدار طوله %s م، '
                                   'فتتداخل أو تخرج عن طرفيه' % (said_name(room), SIDE_AR[edge],
                                                                  n, _fmt(length))
                                   for room, edge, n, length in crowded[:8]), own)}] if crowded else []
    doors = dock_doors(model)
    meta = model.get('meta') if isinstance(model.get('meta'), dict) else {}
    record = meta.get(DOCKS_IMPORT_KEY) if isinstance(meta.get(DOCKS_IMPORT_KEY), dict) else {}
    delivered = record.get('delivered_doors') if type(record.get('delivered_doors')) is int else None
    unplaced = [u.get('label') for u in record.get('unplaced') or [] if isinstance(u, dict) and isinstance(u.get('label'), str)]
    # Measured dock rows (acs_plan_review._program) speak for the brief when present.
    rows = any(isinstance(r, dict) and str(r.get('metric') or '').endswith(('dock_count', 'dock_count_by_zone_role'))
               for r in requirements or [])
    # The brief's docks summed by use (brief_docks); where his total and his counts by use
    # disagree, the smaller of the two: fewer doors than either is short of what he asked.
    from acs_brief_check import read_by_ai
    reading = None if rows or read_by_ai(requirements) else brief_docks(brief)
    stated = reading['least'] if reading else None
    expected = max([n for n in (stated, delivered) if n] or [0]) or None
    target = 1 if rows else None
    lost = (' في التصميم المسلَّم أبواب تحميل لم يُحدَّد جدارها فلم تُرسم: %s.' % '، '.join(unplaced[:8])) if unplaced else ''
    said = ('، والمذكور في الوصف %d' % stated) if stated else ''
    if doors == 0 and (expected or not vehicle_doors(model)):
        # Blocking where docks are stated, or the plan has a receiving or shipping
        # zone for them; a store with neither (and no truck door) is told, in words
        # that do not say its approval is refused.
        zones = any(_role(r) in DOCK_ROLES for r in _rooms(model, ground_template(model)))
        if not expected and truck_door_said(brief) is False:     # «بدون باب شاحنات»: as he asked
            return [{'code': 'WAREHOUSE_NO_LOADING_DOORS', 'severity': 'advisory', 'topic': 'dock',
                     'message': 'لا باب شاحنات ولا رصيف في المستودع، كما طلبت في الوصف؛ فتُنقل البضائع باليد من أبواب الأفراد.'}]
        advisory = not expected and (transcription or not zones)
        return [{'code': 'WAREHOUSE_NO_LOADING_DOORS', 'severity': 'advisory' if advisory else 'error', 'topic': 'dock',
                 'message': 'لا يوجد في %s أي باب تحميل (رصيف أو باب شاحنات)%s.%s ' % (_the(own), said, lost)
                            + ('إن كانت الشاحنات تحمّل منه أو تفرّغ فيه فأضف بابًا على واجهة خارجية تصل إليها. هذه ملاحظة لا '
                               'تمنع الاعتماد.' if advisory else
                               'لا يُعتمد %s بلا أبواب تحميل: أضفها على الواجهة الخارجية لمنطقة الاستلام أو الشحن.' % own)}]
    if expected and doors < expected and target is None:
        # A number read in his sentences is asked about; the doors the delivered design counts hold.
        asked = {}
        if not (delivered and doors < delivered):
            from acs_brief_check import ask, counted
            asked = {'ask': ask(counted(expected, 'dock'), str(doors), tick='أقبل %d بدل %d' % (doors, expected))}
        return [{'code': 'WAREHOUSE_DOCKS_FEWER_THAN_STATED', 'severity': 'error', 'topic': 'dock', **asked,
                 'message': 'في المخطط %d من أبواب التحميل، والمطلوب %d%s.%s أضف الأبواب الناقصة قبل الاعتماد.'
                            % (doors, expected, ' كما في الوصف' if stated == expected else ' كما في التصميم المسلَّم', lost)}] + fit
    return fit

