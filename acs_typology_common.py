"""Shared geometry, findings and table rules for the typology instruction packs.

The packs (acs_typology_office, _retail, _school, _mosque, _hotel) give the
planner professional rules for building types ACS does not generate yet. This
module holds what they share: room geometry on the canonical Building JSON
(rect = [x, z, w, d], x east, z south, z=0 the north facade), storey handling,
door-aware connectivity, an egress approximation, occupant loads, plumbing
fixture counts and the table-driven room checks.

The designer's sandbox runs the packs on its building; ACS's own review runs them
through acs_type_review inside measured_clear(), where every minimum size and width
is held between the finished inside faces of the walls (the owner's rule: a room
of 5.75 × 5.50 m is that between its walls), not on the wall centrelines. Every number is a planning
reference with a cited source (SOURCES), never a compliance verdict: a finding
says the layout misses a stated reference, not that a code is met when it is
silent. Severity follows the evidence: 'error' for a defining program or
geometry failure, 'advisory' for practice and for code limits whose inputs
(sprinklers, the real occupancy) the plan does not state.
"""
import contextlib
import contextvars
import math
from collections import defaultdict

import acs_geometry_contract as GC
from acs_geometry_contract import OUTSIDE_FACE_ROLES, core_room, lift_room, people_lift, stair_room
from acs_api_errors import people
from acs_life_safety import SINGLE_EXIT_MAX
from acs_residential_access import ENTRANCE_ROLES, lived_in
from acs_room_shape import has_feature_door
from acs_storey_names import floor_name, floors_text, street_index

EPS = 1e-4
SHARED_EDGE_MIN_M = 0.6        # same as acs_validate.SHARED_EDGE_MIN: a wall, not a corner touch
FT = 0.3048                    # metres per foot
SQFT = FT * FT                 # square metres per square foot
EDGES = ('N', 'S', 'E', 'W')
OPPOSITE = {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}
SEVERITIES = ('error', 'advisory')
BASES = ('program', 'code', 'saudi_guide', 'practice')
MAX_FINDINGS = 128

# Roles every pack shares. Outdoor spaces are exterior for daylight and doors.
CIRCULATION_ROLES = frozenset({'corridor', 'lobby', 'entrance', 'reception', 'women_entrance', 'shoe_area',
                               'residential_lobby'})     # beside the stairs and lifts (core_room)
TOILET_ROLES = frozenset({'toilet', 'toilet_male', 'toilet_female', 'toilet_accessible',
                          'toilet_students', 'toilet_staff', 'bathroom'})

# Sources cited by the tables. Each pack adds its own; keys are stable.
SOURCES = {
    'IBC2015_T1004.1.2': {
        'title': 'IBC 2015 Table 1004.1.2 Maximum floor area allowances per occupant '
                 '(base code of SBC 201-2018)',
        'url': 'https://codes.iccsafe.org/content/IBC2015/chapter-10-means-of-egress'},
    'IBC2021_T1004.5': {
        'title': 'IBC 2021 Table 1004.5 (business 150 gross, mercantile 60 gross)',
        'url': 'https://codes.iccsafe.org/content/IBC2021P2/chapter-10-means-of-egress'},
    'IBC2015_1005.3': {
        'title': 'IBC 2015 1005.3.1/1005.3.2 egress capacity 7.6 / 5.1 mm per occupant',
        'url': 'https://codes.iccsafe.org/content/IBC2015/chapter-10-means-of-egress'},
    'IBC2015_T1006.3.1': {
        'title': 'IBC 2015 Table 1006.3.1 exits per storey (2 / 3 / 4) and Table 1006.3.2(2) single exits',
        'url': 'https://codes.iccsafe.org/content/IBC2015/chapter-10-means-of-egress'},
    'IBC2015_1007.1.1': {
        'title': 'IBC 2015 1007.1.1 exit separation: 1/2 of the diagonal, 1/3 sprinklered',
        'url': 'https://codes.iccsafe.org/content/IBC2015/chapter-10-means-of-egress'},
    'IBC2015_1011.2': {
        'title': 'IBC 2015 1011.2 stair width 1118 mm (914 mm below 50 occupants)',
        'url': 'https://codes.iccsafe.org/content/IBC2015/chapter-10-means-of-egress'},
    'IBC2015_T1017.2': {
        'title': 'IBC 2015 Table 1017.2 exit access travel distance',
        'url': 'https://codes.iccsafe.org/content/IBC2015/chapter-10-means-of-egress'},
    'IBC2015_T1020.2': {
        'title': 'IBC 2015 Table 1020.2 minimum corridor width; 1020.4 dead ends',
        'url': 'https://codes.iccsafe.org/content/IBC2015/chapter-10-means-of-egress'},
    'IPC2015_T403.1': {
        'title': 'IPC 2015 Table 403.1 minimum plumbing fixtures; 403.2 separate facilities; '
                 '403.3.3 within one storey and 152 m (base of SBC 701)',
        'url': 'https://codes.iccsafe.org/content/IPC2015/chapter-4-fixtures-faucets-and-fixture-fittings'},
    'SBC201_BASE': {
        'title': 'SBC 201-2018 is adapted from IBC 2015 (ICC; Japan MLIT summary)',
        'url': 'https://www.mlit.go.jp/common/001404290.pdf'},
    'ACS_STAIRS': {
        'title': 'ACS U-stair geometry (acs_stairs.resolve_stair_geometry): width = 2 flights + gap',
        'url': 'acs_stairs.py'},
}


# ── geometry ────────────────────────────────────────────────────────────────
def num(value):
    return type(value) in (int, float) and math.isfinite(value)


def valid_rect(room):
    rect = room.get('rect') if isinstance(room, dict) else None
    return (isinstance(rect, list) and len(rect) == 4 and all(num(v) for v in rect)
            and rect[2] > 0 and rect[3] > 0)


def role(room):
    """The room's role; every spelling of a stair or a people's lift reads as the packs' own word."""
    value = room.get('role') if isinstance(room, dict) else None
    value = value.strip().lower() if isinstance(value, str) else ''
    if value and stair_room(room):
        return 'stairs'
    if value and people_lift(room):
        return 'service_elevator' if 'service' in value else 'elevator'
    return value


def circulation(room):
    """A room people pass through: a corridor, a lobby, a stair or a lift."""
    return core_room(room) or role(room) in CIRCULATION_ROLES


def area(room):
    """The rectangle's area on the wall centrelines (occupant loads are counted on it)."""
    return room['rect'][2] * room['rect'][3]


# {id(room): (clear w, clear d)} while measured_clear() is open, else None.
_CLEAR = contextvars.ContextVar('acs_typology_clear', default=None)


def noted_sizes(building):
    """acs_room_dimensions.noted_sizes, the size a note gives a room: ``of(template, room)`` -> (w, d, clear?).
    The designer's sandbox has no such module (it needs the drawing one): there the room is measured as
    acs_residential_access.clear_size measures it, so the packs' own checks run and say what the review says."""
    try:
        import acs_room_dimensions as RD
    except ImportError:
        from acs_residential_access import clear_size
        return lambda template, room: clear_size(building, room)
    return RD.noted_sizes(building if isinstance(building, dict) else {})


@contextlib.contextmanager
def measured_clear(building):
    """Inside this block every minimum size and width (min_side, net_area, the
    table's sizes) is the room's between the finished inside faces of its walls
    (acs_room_dimensions.clear_sizes), as the owner and the plan state a room. A
    room whose walls cannot be measured keeps its centreline sides."""
    of, held = noted_sizes(building), {}
    for template, floor in ((building.get('floors') or {}) if isinstance(building, dict) else {}).items():
        for room in (floor.get('rooms') if isinstance(floor, dict) else None) or []:
            w, d, clear = of(template, room) if isinstance(room, dict) and valid_rect(room) else (0, 0, False)
            if clear:
                held[id(room)] = (float(w), float(d))
    token = _CLEAR.set(held)
    try:
        yield
    finally:
        _CLEAR.reset(token)


def measuring_clear():
    return _CLEAR.get() is not None


def sides(room):
    """(w, d) a minimum is held to: clear inside measured_clear(), else the centreline rect."""
    held = _CLEAR.get()
    got = held.get(id(room)) if held else None
    return got if got else (room['rect'][2], room['rect'][3])


def net_area(room):
    w, d = sides(room)
    return w * d


def min_side(room):
    return min(sides(room))


def centre(room):
    x, z, w, d = room['rect']
    return (x + w / 2.0, z + d / 2.0)


def edge(room, side):
    """(line, lo, hi) of one side: N/S lines are z values, E/W lines x values."""
    x, z, w, d = room['rect']
    if side == 'N':
        return z, x, x + w
    if side == 'S':
        return z + d, x, x + w
    if side == 'W':
        return x, z, z + d
    return x + w, z, z + d


def enclosed(room):
    walls = room.get('walls')
    if isinstance(walls, str) and walls.lower() in ('none', 'line'):
        return False
    if isinstance(walls, list) and not walls:
        return False
    return role(room) not in OUTSIDE_FACE_ROLES


def contact(a, b):
    """Touching sides of a: [(side, lo, hi)] where b lies directly across."""
    out = []
    for side, other in OPPOSITE.items():
        line, lo, hi = edge(a, side)
        line2, lo2, hi2 = edge(b, other)
        low, high = max(lo, lo2), min(hi, hi2)
        if abs(line - line2) <= EPS and high - low > EPS:
            out.append((side, low, high))
    return out


def shared_length(a, b):
    return sum(hi - lo for _, lo, hi in contact(a, b))


def point_on(room, side, along):
    """Plan point on one side of a room at a coordinate along that side."""
    line = edge(room, side)[0]
    return (along, line) if side in ('N', 'S') else (line, along)


def door_spans(room, side):
    """Global (lo, hi) spans of the room's doors on one side."""
    _, origin, _ = edge(room, side)
    out = []
    for door in room.get('doors') or []:
        if not isinstance(door, dict) or door.get('edge') != side:
            continue
        off, width = door.get('offset'), door.get('width')
        if num(off) and num(width) and width > 0:
            out.append((origin + off - width / 2.0, origin + off + width / 2.0))
    return out


def has_doors(rooms):
    return any(isinstance(r.get('doors'), list) and r['doors'] or has_feature_door(r) for r in rooms)


def portal(a, b, doors):
    """A plan point where one can pass from a to b, or None.

    Without door data (a layout before openings) a shared wall of at least
    SHARED_EDGE_MIN_M is a potential passage. With door data a door on either
    side must lie on the shared segment; an open (wall-less) side passes."""
    for side, lo, hi in contact(a, b):
        if hi - lo < (EPS if doors else SHARED_EDGE_MIN_M - EPS):
            continue
        if not doors or not enclosed(a) or not enclosed(b):
            return point_on(a, side, (lo + hi) / 2.0)
        spans = door_spans(a, side) + door_spans(b, OPPOSITE[side])
        for p, q in spans:
            if min(q, hi) - max(p, lo) > EPS:
                return point_on(a, side, (max(p, lo) + min(q, hi)) / 2.0)
    return None


def exterior_runs(room, rooms, side):
    """Spans of one side not covered by an enclosed indoor neighbour."""
    line, lo, hi = edge(room, side)
    covered = []
    for other in rooms:
        if other is room:
            continue
        line2, lo2, hi2 = edge(other, OPPOSITE[side])
        if abs(line - line2) <= EPS and min(hi, hi2) - max(lo, lo2) > EPS and enclosed(other):
            covered.append((max(lo, lo2), min(hi, hi2)))
    runs, cursor = [], lo
    for a, b in sorted(covered):
        if a - cursor > EPS:
            runs.append((cursor, a))
        cursor = max(cursor, b)
    if hi - cursor > EPS:
        runs.append((cursor, hi))
    return runs


def exterior_length(room, rooms, sides=EDGES):
    return sum(b - a for side in sides for a, b in exterior_runs(room, rooms, side))


def longest_exterior_run(room, rooms, sides=EDGES):
    return max([b - a for side in sides for a, b in exterior_runs(room, rooms, side)] or [0.0])


def exterior_sides(room, rooms, min_run=1.0):
    return [s for s in EDGES if any(b - a >= min_run - EPS for a, b in exterior_runs(room, rooms, s))]


def daylight_depth(room, rooms, min_run=1.0):
    """Room depth behind its best window wall, or None without an exterior side.

    The depth is measured square to an exterior side with a run of at least
    ``min_run``; opposite exterior sides halve it (daylight from both). A
    planning approximation of the distance from a workplace to a window."""
    sides = exterior_sides(room, rooms, min_run)
    if not sides:
        return None
    w, d = room['rect'][2], room['rect'][3]
    depths = []
    for s in sides:
        depth = d if s in ('N', 'S') else w
        if OPPOSITE[s] in sides:
            depth /= 2.0
        depths.append(depth)
    return min(depths)


def exterior_door(room, rooms):
    """Whether one of the room's doors leads outside (acs_residential_access.outside_doors)."""
    from acs_residential_access import outside_doors
    return bool(outside_doors(room, rooms))


# ── storeys ─────────────────────────────────────────────────────────────────
def is_service_roof(building, level):
    from acs_brief_check import is_service_roof as service_only
    return service_only(building, level)


def occupied_levels(building):
    levels = building.get('levels') if isinstance(building, dict) else None
    out = [l for l in levels or [] if isinstance(l, dict) and l.get('kind') != 'roof'
           and isinstance(l.get('template'), str)]
    return sorted(out, key=lambda l: l['index'] if type(l.get('index')) is int else 0)


def storeys(building):
    """[(template, first level index, instance count)] from the ground up."""
    first, count = {}, defaultdict(int)
    for level in occupied_levels(building):
        t = level['template']
        first.setdefault(t, level['index'] if type(level.get('index')) is int else 0)
        count[t] += 1
    return [(t, first[t], count[t]) for t in first]


def ground_template(building):
    """The layout of the storey entered from the street, or None: never a basement's."""
    from acs_residential_access import street_level
    return (street_level(occupied_levels(building), building) or {}).get('template')


def template_indices(building):
    """{template: [every occupied level index that uses it]}."""
    out = defaultdict(list)
    for level in occupied_levels(building):
        out[level['template']].append(level['index'] if type(level.get('index')) is int else 0)
    return out


def rooms_of(building, template):
    floor = (building.get('floors') or {}).get(template)
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    return [r for r in rooms or [] if isinstance(r, dict) and valid_rect(r)]


def renamed(room, word):
    """``room`` under another role word, a copy that keeps its measured clear size."""
    if word == role(room):
        return room
    out, held = dict(room, role=word), _CLEAR.get()
    if held is not None and id(room) in held:
        held[id(out)] = held[id(room)]
    return out


_OWN_WORDS = contextvars.ContextVar('acs_typology_own_words', default=False)


@contextlib.contextmanager
def own_words():
    """Inside this block a pack knows a room by its plan's own word alone, as every pack did
    until 25 Dec 2026: what a review holds a plan to for its other words is told, not blocked
    (acs_type_review)."""
    token = _OWN_WORDS.set(True)
    try:
        yield
    finally:
        _OWN_WORDS.reset(token)


def other_words(building, known, loads):
    """True when a pack that knows ``known`` reads some room under another word than its own, or
    counts its people under one (``loads``): only then can own_words() change what the pack says."""
    return any(known and GC.read_role(role(r), known) != role(r)
               or loads and role(r) not in loads and any(w in loads for w in COUNTED_WITH.get(role(r), ()))
               for f in (building.get('floors') or {}).values() if isinstance(f, dict)
               for r in f.get('rooms') or [] if isinstance(r, dict))


def read_roles(building, known, flats=True):
    """``building`` with each room under the word this pack's tables know it by
    (acs_geometry_contract.read_role); the saved plan keeps its own word. ``flats`` False
    leaves the rooms of a flat (``unit_id``) as they are: a pack of another use does not
    count a family's prayer corner as a public one."""
    if _OWN_WORDS.get():
        return building
    floors = {t: dict(f, rooms=[renamed(r, GC.read_role(role(r), known))
                                if isinstance(r, dict) and (flats or not r.get('unit_id')) else r
                                for r in f['rooms']])
              if isinstance(f, dict) and isinstance(f.get('rooms'), list) else f
              for t, f in (building.get('floors') or {}).items()}
    return dict(building, floors=floors)


def label(template, room):
    name = room.get('name') if isinstance(room.get('name'), str) and room['name'].strip() else room.get('id')
    return '[' + str(template) + '/' + str(room.get('id')) + '] «' + str(name).strip()[:60] + '» '


def fmt(value):
    return ('%.2f' % value).rstrip('0').rstrip('.')


def finding(code, severity, message, basis, source=None, template=None, room=None, fix=None, **data):
    if severity not in SEVERITIES or basis not in BASES:
        raise ValueError('invalid finding severity or basis')
    out = {'code': code, 'severity': severity, 'basis': basis, 'message': message}
    if source:
        out['source'] = source
    if template is not None and room is not None:
        out['room_ref'] = [template, room.get('id')]
    if fix:
        out['fix'] = fix
    out.update(data)
    return out


def split(findings):
    """(blocking, advisory), each bounded."""
    blocking = [f for f in findings if f['severity'] == 'error'][:MAX_FINDINGS]
    advisory = [f for f in findings if f['severity'] == 'advisory'][:MAX_FINDINGS]
    return blocking, advisory


# ── connectivity ────────────────────────────────────────────────────────────
def graph(rooms):
    """Passages between rooms of one storey: {i: {j: plan point}}."""
    doors = has_doors(rooms)
    links = defaultdict(dict)
    for i, a in enumerate(rooms):
        for j in range(i + 1, len(rooms)):
            p = portal(a, rooms[j], doors)
            if p is not None:
                links[i][j] = p
                links[j][i] = p
    return links


def reachable(start, allowed, links):
    seen = {i for i in start if i in allowed}
    stack = list(seen)
    while stack:
        for j in links[stack.pop()]:
            if j in allowed and j not in seen:
                seen.add(j)
                stack.append(j)
    return seen


def linked_roles(index, rooms, links):
    return {role(rooms[j]) for j in links[index]}


# ── occupant load and egress ────────────────────────────────────────────────
# A room a pack's loads do not list is counted as the listed use its people sit in: an open
# office of a school or a hotel as its offices, a school's meeting room as its waiting room, a
# dining room as its canteen or restaurant. Without it such a room was shared out as support
# space and its people were not counted.
COUNTED_WITH = {'open_office': ('office',), 'staff_room': ('office',), 'dining': ('canteen', 'restaurant'),
                'meeting_room': ('waiting_room', 'lesson_hall')}


def occupant_load(rooms, loads):
    """Occupants of one storey from {role: (m2 per occupant, 'net'|'gross')}.

    Net factors apply to the room's own area. Gross factors apply to the room
    plus the storey's support area (circulation, toilets, cores, service rooms
    without a factor) shared in proportion: conservative, never below net."""
    net = gross = 0.0
    gross_area = support = 0.0
    gross_parts = []
    for room in rooms:
        if not enclosed(room) and role(room) in OUTSIDE_FACE_ROLES:
            continue
        also = () if _OWN_WORDS.get() else COUNTED_WITH.get(role(room), ())
        factor = next((loads[word] for word in (role(room), *also) if word in loads), None)
        if factor is None:
            support += area(room)
        elif factor[1] == 'net':
            net += area(room) / factor[0]
        else:
            gross_area += area(room)
            gross_parts.append((area(room), factor[0]))
    for a, f in gross_parts:
        gross += (a + support * a / gross_area) / f
    return int(math.ceil(net + gross - 1e-9))


def required_exits(load, storey_index, single_exit_max):
    """IBC 2015 Table 1006.3.1 and Table 1006.3.2(2), by storey position."""
    if load <= 0:
        return 0
    allowance = single_exit_max.get(min(storey_index, 2), 0)
    if load <= allowance:
        return 1
    return 2 if load <= 500 else 3 if load <= 1000 else 4


def exits(rooms, at_ground, ground_roles=ENTRANCE_ROLES):
    """[(index of the room, plan point)] of what can count as an exit on this storey.

    Off the ground storey: each stairs room (an exit stair). On the ground storey:
    each door a person leaves the building by (acs_residential_access.exit_doors),
    or before doors exist a room of ``ground_roles`` (entrances, lobbies; shops for
    retail) or a stair that can discharge outside, with an exterior wall run of at
    least one metre."""
    if at_ground and has_doors(rooms):
        from acs_residential_access import exit_doors
        at = {id(room): i for i, room in enumerate(rooms)}
        return [(at[id(room)], door.get('point') or point_on(room, door['edge'], edge(room, door['edge'])[1] + door['offset']))
                for room, door in exit_doors(rooms)]
    return [(i, centre(room)) for i, room in enumerate(rooms)
            if stair_room(room) and not at_ground
            or at_ground and (role(room) in ground_roles or stair_room(room))
            and longest_exterior_run(room, rooms) >= 1.0 - EPS]


def separate_exits(found, gap):
    """How many of the ``exits`` are separate: one for each room that has any, and one more for each
    further door of the same room at least ``gap`` metres from those counted (26 Dec 2026: a 20 x 15 m
    showroom with two street doors 12 m apart could not be approved, its doors counted as one)."""
    total, by_room = 0, defaultdict(list)
    for i, point in found:
        by_room[i].append(point)
    for points in by_room.values():
        first = max(points, key=lambda p: max(math.dist(p, q) for q in points))
        kept = [first]
        for p in sorted(points, key=lambda p: -math.dist(p, first)):
            if all(math.dist(p, q) >= gap - EPS for q in kept):
                kept.append(p)
        total += len(kept)
    return total


def travel_distances(rooms, exit_ids):
    """Approximate exit-access travel per room: {index: metres}.

    Nodes are passage points; travel inside a rectangle is straight (it is
    convex). A room's distance is its farthest corner to the best passage plus
    that passage's distance to an exit room. Travel inside the exit room itself
    (a lobby to its street door, a shop to its own door) counts as 0, which
    favours large lobbies. A planning approximation, not a code measurement."""
    links = graph(rooms)
    nodes = {}
    for i in links:
        for j, p in links[i].items():
            nodes.setdefault((min(i, j), max(i, j)), p)
    dist = {key: 0.0 if (key[0] in exit_ids or key[1] in exit_ids) else math.inf for key in nodes}
    by_room = defaultdict(list)
    for key in nodes:
        by_room[key[0]].append(key)
        by_room[key[1]].append(key)
    changed = True
    rounds = 0
    while changed and rounds < len(nodes) + 2:
        changed, rounds = False, rounds + 1
        for i, keys in by_room.items():
            if i in exit_ids:
                continue
            for a in keys:
                for b in keys:
                    if a is b or dist[b] == math.inf:
                        continue
                    pa, pb = nodes[a], nodes[b]
                    value = dist[b] + math.hypot(pa[0] - pb[0], pa[1] - pb[1])
                    if value < dist[a] - 1e-9:
                        dist[a], changed = value, True
    out = {}
    for i, room in enumerate(rooms):
        if i in exit_ids:
            out[i] = 0.0
            continue
        x, z, w, d = room['rect']
        corners = ((x, z), (x + w, z), (x, z + d), (x + w, z + d))
        out[i] = max(min((math.hypot(c[0] - nodes[k][0], c[1] - nodes[k][1]) + dist[k]
                          for k in by_room.get(i, ()) if dist[k] < math.inf), default=math.inf)
                     for c in corners)
    return out


def storey_diagonal(rooms):
    xs = [r['rect'][0] for r in rooms] + [r['rect'][0] + r['rect'][2] for r in rooms]
    zs = [r['rect'][1] for r in rooms] + [r['rect'][1] + r['rect'][3] for r in rooms]
    return math.hypot(max(xs) - min(xs), max(zs) - min(zs)) if rooms else 0.0


def _exits_due(limits, rooms, load, at):
    """The exits a storey of ``load`` people needs, ``at`` storeys above the street's."""
    return (limits['exits'](rooms, load, at) if 'exits' in limits
            else required_exits(load, at, limits['single_exit']))


def _why_words(building, limits, rooms, load, need, short, street):
    """Why the ``short`` storeys need more exits than so few people do (26 Dec 2026: «15 شخصًا», two
    stairs, and no word of the height that asks for them), or '' where their number says it."""
    def due(count, at):
        return _exits_due(limits, rooms, count, at)

    at = min(short) - street
    if at < 0:
        return ('السبب موضع الدور: كل قبو تحت القبو الأول يحتاج درجين منفصلين ولو قلّ من فيه. '
                if max(short) - street < -1 else '')
    if load > SINGLE_EXIT_MAX and due(load, 0) >= need:
        return ''
    if at and due(1, at) >= need > due(1, 0):
        first = next(i for i in range(1, at + 1) if due(1, i) >= need)
        return ('السبب ارتفاع الدور: كل دور من ' + floor_name(first + street, building)
                + ' فما فوق يحتاج درجين منفصلين ولو قلّ من فيه. ')
    enough = next((n for n in range(load - 1, 0, -1) if due(n, at) < need), 0)
    if enough:
        return (('درج واحد يكفي ' if at else 'مخرج واحد يكفي ') + floor_name(at + street, building) + ' حتى '
                + people(enough) + ' فقط. ')
    return limits['why'](rooms) if 'why' in limits else ''


def _exit_short_words(building, short, why, at_ground, load, need, provided, rooms, apart):
    """Name the storeys, say what separate_exits() counted on each, why it is short, and what to do."""
    lead = (floors_text(short, building) + '، الإشغال التقديري ' + people(load) + (' في كل دور' if len(short) > 1 else '')
            + '. الحد الأدنى للمخارج في هذا الفحص ' + str(need) + '. ' + why)
    if not at_ground:
        return lead + 'عدد أدراج الهروب المرصودة ' + str(provided) + '. راجع مسارات الخروج ووفّر أدراج هروب مستقلة ومتباعدة.'
    if not has_doors(rooms):
        return (lead + 'عدد الفراغات المرشّحة للخروج ' + str(provided)
                + '. حدّد مخارج المشاة على الواجهات واربطها بمسارات مستقلة.')
    uncounted = ' لا يُحسب باب السيارات ولا فتحة أضيق من نصف متر'
    if not provided:
        return lead + 'لم يرصد الفحص بابًا خارجيًا يخرج منه الناس.' + uncounted + '. افتح أبوابًا للأشخاص على الواجهات.'
    counted = 'رصد الفحص مخرجًا واحدًا إلى الخارج.' if provided == 1 else 'عدد المخارج المنفصلة إلى الخارج ' + str(provided) + '.'
    return (lead + counted + uncounted + '، والأبواب التي بينها أقل من ' + fmt(apart) + ' م في فراغ واحد تُحسب مخرجًا '
            + 'واحدًا. أضف بابًا خارجيًا للأشخاص بعيدًا عن غيره.')


def _basement_words(storey, load, provided, limit):
    """The basement under the street storey with one stair and few people: told, not blocked."""
    return (storey + '، الإشغال التقديري ' + people(load) + ' وفيه درج واحد يصعد منه الناس. نفترض أن درجًا واحدًا يكفي '
            'قبوًا لا يزيد من فيه على ' + people(limit) + '، حتى يؤكد مهندس مرخّص هذا الحد. والدرج الثاني المستقل أسلم.')


# The stair flight: 0.3 in a person (IBC 2015 1005.3.1), at least 44 in, or 36 in up to 49 people (1011.2).
FLIGHT_PER_PERSON_M = 0.0076


def flight_width(load):
    """The least flight width for a storey of ``load`` people, before their number is shared out."""
    return 1.118 if load >= 50 else 0.914


def stair_room_width(load, stairs=1, per_person=FLIGHT_PER_PERSON_M):
    """The clear width of each of the ``stairs`` rooms of a storey: two flights and the gap between them."""
    return 2 * max(flight_width(load), load * per_person / stairs) + 0.1


def _travel_findings(template, rooms, found, limit, sev):
    """The room farthest from the ``found`` exits, or one that no way joins to them."""
    far = travel_distances(rooms, {i for i, _ in found})
    distance, i = max(((d, i) for i, d in far.items() if not circulation(rooms[i])), default=(0.0, None))
    if i is None or distance <= limit + EPS:
        return []
    room = rooms[i]
    if distance == math.inf:
        return [finding('EGRESS_NO_PATH', 'error', label(template, room)
                + 'لا يتصل هذا الفراغ بمخرج عبر جدران مشتركة أو أبواب. اربطه بممر يؤدي إلى مخرج.',
                'program', fix='connect the room to circulation that leads to an exit',
                template=template, room=room)]
    return [finding('EGRESS_TRAVEL_TOO_LONG', sev, label(template, room)
            + 'مسافة الوصول التقريبية إلى أقرب مخرج ' + fmt(distance) + ' م تتجاوز ' + fmt(limit)
            + ' م. أضف مخرجًا أو قرّب الدرج.', 'code', 'IBC2015_T1017.2',
            fix='travel ' + fmt(distance) + ' m > ' + fmt(limit) + ' m: add or move an exit',
            template=template, room=room, travel_m=round(distance, 1), limit_m=limit)]


def egress_findings(building, loads, limits, options=None):
    """Exits per storey, exit separation, travel distance, corridor and stair widths.

    ``limits``: {'travel_m': (unsprinklered, sprinklered), 'single_exit': {storey: max load},
    'corridor_m': callable(load) -> min width, optional 'ground_exit_roles' and
    'exits': callable(rooms, load, storeys above the street's) -> required exits and 'why':
    callable(rooms) -> why, where that rule counts something other than people}. ``options['sprinklered']``
    is True, False or None (unknown). Unknown sprinklers use the sprinklered limits as
    advisories: the stricter unsprinklered limits apply until the system is designed."""
    options = options or {}
    sprinklered = options.get('sprinklered')
    sev = 'advisory' if sprinklered is None else 'error'
    use_spr = sprinklered is not False
    out = []
    from acs_residential_access import street_storey, yards_drawn
    street_at = street_storey(building)
    # Storeys are counted from the street's, whatever the plan numbers it.
    street = street_at or 0
    ground = ground_template(building) if street_at is not None else None
    ground_roles = limits.get('ground_exit_roles', ENTRANCE_ROLES)
    for template, indices in template_indices(building).items():
        rooms = yards_drawn(building, template, rooms_of(building, template))
        if not rooms:
            continue
        load = occupant_load(rooms, loads)
        # What two exits must be apart: a share of the storey's diagonal.
        apart = storey_diagonal(rooms) / (3.0 if use_spr else 2.0)
        # Each storey is judged where it stands: one drawing may serve the street storey, left by its
        # doors, and the storeys over it, left by their stairs; and a fourth storey that asks for two
        # stairs is named, not the first one drawn like it (26 Dec 2026).
        on_street = [street] if template == ground and street in indices else []
        for at_ground, on in ((True, on_street), (False, sorted(set(indices) - set(on_street)))):
            if not on:
                continue
            due = {i: _exits_due(limits, rooms, load, i - street) for i in on}
            found = exits(rooms, at_ground, ground_roles)
            provided = separate_exits(found, apart)
            # The basement under the street storey may keep the one stair its few people walk up
            # (26 Dec 2026: an office store for 4 people could not be approved): told as an assumption.
            limit = limits['single_exit'].get(0, 0)
            told = [i for i in on if i - street == -1 and provided and load <= limit]
            for assumed, storeys_of in ((True, told), (False, [i for i in on if i not in told])):
                short = [i for i in storeys_of if provided < due[i]]
                if not short:
                    continue
                need = max(due[i] for i in short)
                out.append(finding('EGRESS_EXITS_SHORT', 'advisory' if assumed else 'error',
                    _basement_words(floors_text(short, building), load, provided, limit) if assumed else
                    _exit_short_words(building, short, _why_words(building, limits, rooms, load, need, short, street),
                                      at_ground, load, need, provided, rooms, apart),
                    'code', 'IBC2015_T1006.3.1', fix='add independent exits: ' + str(need) + ' needed for load '
                    + str(load), template=template, storey=storeys_of[0], storeys=short,
                    occupant_load=load, required=need, provided=provided))
            two = [i for i in on if due[i] >= 2]
            if two and provided >= 2:
                gap = max(math.dist(a, b) for _, a in found for _, b in found)
                if gap < apart - EPS:
                    out.append(finding('EGRESS_EXITS_TOO_CLOSE', sev,
                        floors_text(two, building) + ': المسافة بين المخرجين ' + fmt(gap) + ' م أقل من '
                        + ('ثلث' if use_spr else 'نصف') + ' قطر الدور (' + fmt(apart) + ' م). باعد بين الدرجين أو المخرجين.',
                        'code', 'IBC2015_1007.1.1', fix='move exits apart: >= ' + fmt(apart) + ' m',
                        template=template, storey=on[0], separation_m=round(gap, 2), minimum_m=round(apart, 2)))
            if found:
                out += _travel_findings(template, rooms, found, limits['travel_m'][1 if use_spr else 0], sev)
        width = limits['corridor_m'](load)
        for room in rooms:
            if role(room) == 'corridor' and min_side(room) < width - EPS:
                out.append(finding('EGRESS_CORRIDOR_NARROW', 'error', label(template, room)
                    + 'عرض الممر ' + fmt(min_side(room)) + ' م أقل من ' + fmt(width) + ' م لحمل الدور.',
                    'code', 'IBC2015_T1020.2', fix='widen corridor to >= ' + fmt(width) + ' m',
                    template=template, room=room, width_m=round(min_side(room), 2), minimum_m=width))
        stairs = [r for r in rooms if stair_room(r)]
        if stairs and len(storeys(building)) > 1:
            per_occ = (0.0051 if options.get('voice_alarm') and sprinklered else FLIGHT_PER_PERSON_M)
            needed = stair_room_width(load, len(stairs), per_occ)
            flight = (needed - 0.1) / 2
            for room in stairs:
                if min_side(room) < needed - EPS:
                    out.append(finding('EGRESS_STAIR_NARROW', 'error', label(template, room)
                        + 'عرض بيت الدرج ' + fmt(min_side(room)) + ' م لا يسع قلبتين بعرض ' + fmt(flight)
                        + ' م لكل منهما (المطلوب ' + fmt(needed) + ' م).', 'code', 'IBC2015_1011.2',
                        fix='stair room min side >= ' + fmt(needed) + ' m (two flights of ' + fmt(flight) + ' m)',
                        template=template, room=room, width_m=round(min_side(room), 2), minimum_m=round(needed, 2)))
    return out


def dead_end_findings(building, sprinklered=None):
    """Corridors that join circulation at one end only, longer than the limit."""
    limit = 15.24 if sprinklered else 6.096
    out = []
    for template, index, _ in storeys(building):
        rooms = rooms_of(building, template)
        links = graph(rooms)
        for i, room in enumerate(rooms):
            if role(room) != 'corridor':
                continue
            circ = [j for j in links[i] if circulation(rooms[j])]
            length = max(room['rect'][2], room['rect'][3])
            if len(circ) <= 1 and length > limit + EPS and length >= 2.5 * min_side(room) - EPS:
                out.append(finding('EGRESS_DEAD_END', 'advisory', label(template, room)
                    + 'ممر مسدود الطرف بطول ' + fmt(length) + ' م يتجاوز ' + fmt(limit)
                    + ' م. اجعله يصل بين مخرجين أو قصّره.', 'code', 'IBC2015_T1020.2',
                    fix='dead-end corridor ' + fmt(length) + ' m > ' + fmt(limit) + ' m',
                    template=template, room=room, length_m=round(length, 1), limit_m=limit))
    return out


# ── plumbing fixtures ───────────────────────────────────────────────────────
WC_AREA_M2 = 2.5     # one WC cubicle (1.0 x 1.5 m) with its share of lavatory and circulation
MIN_WC_ROOM_M2 = 1.5


def tiered(count, tiers):
    """Fixtures for ``count`` people from [(up_to, per)] tiers; per of the last tier is open."""
    if count <= 0:
        return 0
    total, done = 0.0, 0
    for up_to, per in tiers:
        top = count if up_to is None else min(count, up_to)
        if top > done:
            total += (top - done) / float(per)
            done = top
        if up_to is None or count <= up_to:
            break
    return int(math.ceil(total - 1e-9))


def wc_capacity(room):
    """WCs a toilet room holds: explicit toilet objects, else its area at WC_AREA_M2."""
    objects = [o for o in room.get('objects') or [] if isinstance(o, dict)
               and str(o.get('kind', '')).lower() in ('toilet', 'wc', 'urinal')]
    if objects:
        return sum(int(o['count']) if type(o.get('count')) is int and o['count'] > 0 else 1 for o in objects)
    if area(room) < MIN_WC_ROOM_M2 - EPS:
        return 0
    return max(1, int(area(room) // WC_AREA_M2))


def toilet_sex(room):
    r = role(room)
    if r.endswith('_male') or r.endswith('_men'):
        return 'male'
    if r.endswith('_female') or r.endswith('_women'):
        return 'female'
    return 'any'


def fixture_findings(building, groups, male_share, source, roles=TOILET_ROLES, separate_above=15, served=None):
    """Required WCs per sex against the toilet rooms' capacity, and storey access.

    ``groups``: [(occupant load, WC tiers male, WC tiers female)], one per use
    (mercantile and business in a mixed building add up). ``male_share`` is the
    share of male occupants (0.5 by IPC 403.1.1; a single-sex school or a men's
    prayer hall states its own share). ``served``: the roles whose storey needs
    toilets within one storey (default: every occupied room)."""
    out = []
    # A flat's own toilet, or a guest room's, serves nobody else.
    homes = lived_in(r for t, _, _ in storeys(building) for r in rooms_of(building, t))
    rooms = [(t, i, r) for t, i, _ in storeys(building) for r in rooms_of(building, t)
             if role(r) in roles and r.get('unit_id') not in homes]
    instances = {t: n for t, _, n in storeys(building)}
    cap = defaultdict(int)
    for t, _, r in rooms:
        cap[toilet_sex(r)] += wc_capacity(r) * instances[t]
    total_load = need_m = need_f = 0
    for load, tiers_m, tiers_f in groups:
        males = int(math.ceil(load * male_share - 1e-9))
        females = max(0, load - males)
        total_load += load
        need_m += tiered(males, tiers_m)
        need_f += tiered(females, tiers_f)
    have_m, have_f, have_any = cap['male'], cap['female'], cap['any']
    short = max(0, need_m - have_m) + max(0, need_f - have_f)
    if short > have_any:
        out.append(finding('FIXTURES_WC_SHORT', 'error', 'دورات المياه تسع نحو ' + str(have_m + have_f + have_any)
            + ' مرحاضًا والمطلوب ' + str(need_m) + ' للرجال و' + str(need_f) + ' للنساء لحمل إشغال '
            + people(total_load) + '. وسّع دورات المياه أو أضف غيرها.', 'code', source,
            fix='WCs needed male ' + str(need_m) + ' female ' + str(need_f) + '; rooms hold about '
            + str(have_m + have_f + have_any), required_male=need_m, required_female=need_f,
            provided_male=have_m, provided_female=have_f, provided_any=have_any, occupant_load=total_load))
    if total_load > separate_above and need_m and need_f and (not have_m or not have_f):
        out.append(finding('FIXTURES_NOT_SEPARATED', 'error', 'يلزم فصل دورات المياه للرجال والنساء عند حمل إشغال '
            + people(total_load) + '. خصّص دورة مياه للرجال وأخرى للنساء.', 'code', 'IPC2015_T403.1',
            fix='separate male and female toilet rooms (role toilet_male / toilet_female)'))
    indices = template_indices(building)
    toilet_storeys = {i for t in {t for t, _, _ in rooms} for i in indices[t]}
    for t, i, _ in storeys(building):
        occupied = [r for r in rooms_of(building, t) if (role(r) in served if served is not None else
                    not circulation(r) and role(r) not in TOILET_ROLES | OUTSIDE_FACE_ROLES)]
        if occupied and toilet_storeys and any(not ({k - 1, k, k + 1} & toilet_storeys) for k in indices[t]):
            out.append(finding('FIXTURES_TOO_FAR', 'error', floor_name(i, building) + ' بلا دورات مياه فيه أو في دور ملاصق.'
                + ' أضف دورة مياه في هذا الدور.', 'code', 'IPC2015_T403.1', fix='add toilets on this storey',
                template=t, storey=i))
    if not rooms and total_load > 0:
        out.append(finding('FIXTURES_NONE', 'error', 'لا توجد أي دورة مياه في المبنى وحمل الإشغال ' + people(total_load)
            + '.', 'code', source, fix='add male and female toilets', occupant_load=total_load))
    return out


# ── table-driven room checks ────────────────────────────────────────────────
RULE_KEYS = {'ar', 'min_area_m2', 'min_width_m', 'max_area_m2', 'adjacent_to', 'not_adjacent_to',
             'exterior', 'load', 'source', 'severity', 'basis'}
REQUIRED_RULE_KEYS = {'ar', 'min_area_m2', 'min_width_m', 'adjacent_to', 'exterior', 'source', 'severity', 'basis'}


def table_errors(table, sources):
    """Integrity problems of a room table (empty when sound)."""
    problems = []
    for key, rule in table.items():
        if not isinstance(key, str) or key != key.strip().lower() or not key:
            problems.append(str(key) + ': role must be a lower-case identifier')
        if set(rule) - RULE_KEYS or REQUIRED_RULE_KEYS - set(rule):
            problems.append(key + ': unknown keys ' + str(sorted(set(rule) - RULE_KEYS))
                            + ', missing keys ' + str(sorted(REQUIRED_RULE_KEYS - set(rule))))
            continue
        if not isinstance(rule['ar'], str) or not rule['ar'].strip():
            problems.append(key + ': Arabic name missing')
        for k in ('min_area_m2', 'min_width_m'):
            if not num(rule[k]) or rule[k] < 0:
                problems.append(key + ': ' + k + ' must be a number >= 0')
        if 'max_area_m2' in rule and not (num(rule['max_area_m2']) and rule['max_area_m2'] > rule['min_area_m2']):
            problems.append(key + ': max area must exceed min area')
        for k in ('adjacent_to', 'not_adjacent_to'):
            value = rule.get(k, ())
            if not isinstance(value, tuple) or any(not isinstance(v, str) for v in value):
                problems.append(key + ': ' + k + ' must be a tuple of roles')
        if set(rule['adjacent_to']) & set(rule.get('not_adjacent_to', ())):
            problems.append(key + ': a role is both required and forbidden as neighbour')
        if rule['exterior'] not in ('required', 'preferred', None):
            problems.append(key + ': exterior must be required, preferred or None')
        if 'load' in rule:
            load = rule['load']
            if not (isinstance(load, tuple) and len(load) == 2 and num(load[0]) and load[0] > 0
                    and load[1] in ('net', 'gross')):
                problems.append(key + ': load must be (m2 per occupant, net|gross)')
        if rule['severity'] not in SEVERITIES or rule['basis'] not in BASES:
            problems.append(key + ': severity or basis unknown')
        src = rule['source']
        if not isinstance(src, tuple) or not src or any(s not in sources for s in src):
            problems.append(key + ': unknown source ' + str(src))
    return problems


def table_findings(building, table, known_neighbours=frozenset()):
    """Size, width, access and daylight of every room whose role the table lists."""
    out = []
    noted = noted_sizes(building)
    for template, index, _ in storeys(building):
        rooms = rooms_of(building, template)
        links = graph(rooms)
        doors = has_doors(rooms)
        for i, room in enumerate(rooms):
            rule = table.get(role(room))
            if rule is None:
                continue
            sev, basis, src = rule['severity'], rule['basis'], rule['source'][0]
            a = net_area(room)
            # A note states the room as the plan does: between its walls' faces (P-101).
            cw, cd, clear = noted(template, room)
            net, side = (' الصافية ', ' الصافي ') if clear else (' على محاور الجدران ', ' على محاور الجدران ')
            if a < rule['min_area_m2'] - EPS:
                out.append(finding('ROOM_TOO_SMALL', sev, label(template, room) + rule['ar'] + ' مساحتها' + net
                    + fmt(cw * cd) + ' م² وأقل حد تخطيطي ' + fmt(rule['min_area_m2']) + ' م².', basis, src,
                    template=template, room=room, fix=role(room) + ' area ' + fmt(a) + ' < '
                    + fmt(rule['min_area_m2']) + ' m2', area_m2=round(a, 2), minimum_m2=rule['min_area_m2']))
            if min_side(room) < rule['min_width_m'] - EPS:
                out.append(finding('ROOM_TOO_NARROW', sev, label(template, room) + rule['ar'] + ' عرضها' + side
                    + fmt(min(cw, cd)) + ' م وأقل حد ' + fmt(rule['min_width_m']) + ' م.', basis, src,
                    template=template, room=room, fix=role(room) + ' width ' + fmt(min_side(room)) + ' < '
                    + fmt(rule['min_width_m']) + ' m', width_m=round(min_side(room), 2),
                    minimum_m=rule['min_width_m']))
            # Too large is told of the room between its walls: 30.96 m² on the wall centrelines
            # is 28.7 m² to stand in, and no more than the 30 m² allowed.
            if 'max_area_m2' in rule and a > rule['max_area_m2'] + EPS and cw * cd > rule['max_area_m2'] + EPS:
                out.append(finding('ROOM_TOO_LARGE', 'advisory', label(template, room) + rule['ar'] + ' مساحتها' + net
                    + fmt(cw * cd) + ' م² وتتجاوز ' + fmt(rule['max_area_m2']) + ' م²؛ قسّمها أو صغّرها.', basis, src,
                    template=template, room=room, fix='split or shrink ' + role(room), area_m2=round(a, 2)))
            wanted = set(rule['adjacent_to'])
            if wanted and not (linked_roles(i, rooms, links) & wanted):
                out.append(finding('ROOM_NOT_CONNECTED', 'error', label(template, room) + rule['ar']
                    + ' لا ' + ('يفتح بباب' if doors else 'يلاصق') + ' أيًّا من: ' + '، '.join(
                        table[r]['ar'] if r in table else r for r in sorted(wanted)) + '.', 'program', src,
                    template=template, room=room, fix=role(room) + ' must ' + ('open to' if doors else 'share a wall with')
                    + ' one of ' + ', '.join(sorted(wanted))))
            # A forbidden neighbour is about a door between them: sharing a wall is fine.
            for j in links[i] if doors else ():
                other = rooms[j]
                if role(other) in rule.get('not_adjacent_to', ()):
                    out.append(finding('ROOM_FORBIDDEN_NEIGHBOUR', 'error', label(template, room) + rule['ar']
                        + ' يفتح على ' + str(other.get('name') or other.get('id')) + '، والفصل بينهما مطلوب.',
                        basis, src, template=template, room=room, fix=role(room) + ' must not open to ' + role(other),
                        neighbour=other.get('id')))
            if rule['exterior'] and longest_exterior_run(room, rooms) < 1.0 - EPS:
                out.append(finding('ROOM_NO_EXTERIOR_WALL', 'error' if rule['exterior'] == 'required' else 'advisory',
                    label(template, room) + rule['ar'] + ' بلا جدار خارجي لنافذة وإضاءة طبيعية. انقلها إلى الواجهة.',
                    basis, src, template=template, room=room, fix='move ' + role(room) + ' onto an exterior wall'))
    return out


def required_role_findings(building, required, table):
    """{role: minimum count} over all occupied storey instances."""
    counts = defaultdict(int)
    for template, _, n in storeys(building):
        for room in rooms_of(building, template):
            counts[role(room)] += n
    out = []
    for r, minimum in required.items():
        if counts[r] < minimum:
            name = table[r]['ar'] if r in table else r
            out.append(finding('PROGRAM_ROLE_MISSING', 'error', 'البرنامج يحتاج ' + str(minimum) + ' من «' + name
                + '» (role=' + r + ') والموجود ' + str(counts[r]) + '.', 'program',
                table[r]['source'][0] if r in table else None, fix='add ' + str(minimum - counts[r]) + ' x ' + r,
                role=r, required=minimum, provided=counts[r]))
    return out


def core_findings(building):
    """Every storey of a multi-storey building has stairs, and cores stand over one another
    (acs_core_align: the same stairs, lifts and places as the review's). A basement only cars
    and plant use, entered by its own ramp, may have none."""
    from acs_core_align import cores as core_rows, same_place
    from acs_residential_access import driven_in
    out = []
    levels = storeys(building)
    if sum(n for _, _, n in levels) < 2:     # storeys, not templates: one may repeat (review 85)
        return out
    found, ground, street = core_rows(building), None, street_index(occupied_levels(building))
    for template, index, _ in levels:
        cores = {(row['kind'], row['core']): row['room'] for row in found
                 if row['template'] == template and row['kind'] != 'shaft'
                 and (people_lift(row['room']) or not lift_room(row['room']))}      # a car lift may end in the basement
        if not any(kind == 'stairs' for kind, _ in cores):
            if index < street and driven_in(rooms_of(building, template)):
                continue
            out.append(finding('CORE_STAIRS_MISSING', 'error', floor_name(index, building) + ' بلا درج. لكل دور درج role=stairs '
                'بالمستطيل نفسه وcore_id نفسه في كل الأدوار.', 'program', fix='add the stairs core on this storey',
                template=template, storey=index))
            continue
        if ground is None:
            ground = (template, cores)
            continue
        for key, room in ground[1].items():
            other = cores.get(key)
            if other is not None and not same_place(other['rect'], room['rect']):
                out.append(finding('CORE_MISALIGNED', 'error', label(template, other) + 'النواة الرأسية «' + str(key[1])
                    + '» لا تطابق مستطيلها في الدور الأرضي ' + str(room['rect']) + '.', 'program',
                    fix='copy core rect ' + str(room['rect']) + ' with core_id ' + str(key[1]),
                    template=template, room=other))
            elif other is None:
                out.append(finding('CORE_MISSING_ON_STOREY', 'error', floor_name(index, building) + ': النواة «' + str(key[1])
                    + '» الموجودة في الأرضي غير موجودة هنا.', 'program',
                    fix='add core ' + str(key[1]) + ' rect ' + str(room['rect']), template=template, storey=index))
    return out


def instruction_sizes(**texts):
    """{name: character count}: the stated size of each instruction text."""
    return {k: len(v) for k, v in texts.items()}
