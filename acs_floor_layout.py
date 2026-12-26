"""Deterministic fallback for a confirmed per-floor program (after the provider failed).

Used only when the layout or openings stage could not finish for a confirmed
apartment program (acs_floor_program). Each floor is laid out from its own
program; floors with the same program share a template, and no floor ever
copies another floor's program. When a floor cannot be fitted, or a fitted
building fails a check, the job fails with an error code that names the floor
(acs_floor_program.FLOOR_NOT_FITTED + index) instead of saving identical or
wrong floors.

The layout is a disclosed concept, in a local frame whose north is the street
and whose west holds the core:

* the core block in front: stairs, the landing (the building lobby on the
  ground floor, with its door on the street) and the lift behind it;
* the flat's foyer beside the landing, then a corridor running to the back;
* a service column under the core (kitchen, wet rooms, stores) and a main
  column across the corridor (majlis and living rooms in front, bedrooms at
  the back), one room per row, each with a door on the corridor; an en-suite
  bathroom, a dressing room or a pantry sits beside its host room and opens
  only into it.

A stated room size is clear, between the wall faces, unless the brief said
centreline (owner 2026-12-01): each sized room is planned as its wall-centreline
rectangle, the clear size plus one wall thickness each way. When a column
cannot hold its stated sizes even with rows moved to the other column, the
sized rows share the shortfall down to their least depth (the largest sizes
that fit) and the saved plan proposes those sizes to the owner
(acs_floor_program.size_proposals) instead of failing or reducing them silently.

The layout is held to what the plan review holds before it is given (2026-12-25:
134 of 160 flat programs on a 13 x 14 m block came back as drafts our own review
refused): an en-suite bathroom or a dining room beside its host takes the host's
outside wall, so such a row stands at an end of its column, where the host keeps
the front or the back wall for its window; the guests' dining room opens onto the
majlis; a room keeps its minimum size. _ways lists the arrangements, _held counts
what the review would hold. It draws one stair: four storeys of flats and more need
two (acs_life_safety.second_stair_needed) and are left to the paid layout.

Every dimension below is an editable planning assumption, not a regulation.
"""
from __future__ import annotations

import copy
import math
import re
from contextvars import ContextVar
from functools import lru_cache
from itertools import combinations

from acs_life_safety import second_stair_needed
from acs_plan_review import PlanError, _geometry, _program
from acs_residential_access import HABITABLE_WIDTH, OPPOSITE, WINDOW_REQUIRED, edge, exterior_runs, min_area, min_width
import acs_floor_program as F

CORRIDOR_W = 1.2
CORE_W = F.STAIR_W + F.LIFT_W            # stairs + landing/lift column
MIN_HABITABLE = 2.7                       # assumption: shortest side of a room people live in
MIN_SERVICE = 1.5                         # assumption: shortest side of a bathroom or store
# B13: a room is planned at least at its minimum clear width and area by use
# (acs_room_minimums.json, «اشتراطات المباني السكنية، البند 4-1-5»), which the review
# reads (acs_residential_access): _least_side and _area_depth raise the two floors
# above to them. A size the owner stated is his and is drawn as stated. A floor that
# cannot hold every room so is laid out at the review's minimums alone (ALONE), then on
# the two floors above alone, as before (_best_width), and the review holds the rooms
# below their minimum for the owner.
ALONE = 'alone'
_MINIMUMS_HELD = ContextVar('acs_floor_layout_minimums_held', default=True)
HABITABLE = {'bedroom', 'living', 'majlis', 'dining', 'office', 'maid_room', 'driver_room', 'kitchen'}
DEFAULT_M2 = {'bedroom': 12.0, 'majlis': 16.0, 'living': 18.0, 'dining': 10.0, 'office': 9.0, 'kitchen': 10.0,
              'bathroom': 4.5, 'laundry': 4.0, 'pantry': 2.5, 'storage': 3.0, 'dressing': 4.0, 'maid_room': 8.0,
              'driver_room': 8.0, 'terrace': 10.0, 'balcony': 5.0, 'other': 6.0}
MAIN = ('terrace', 'balcony', 'majlis', 'living', 'dining', 'office', 'bedroom')
SERVICE = ('kitchen', 'laundry', 'storage', 'bathroom', 'maid_room', 'driver_room', 'other')
OPEN_ROLES = {'terrace', 'balcony'}
WINDOW_RUN_M = 1.4                        # outside wall a 1.2 m window and its frame take
_FAMILY_DINING = re.compile(r'عائل|[أا]سر[ةه]|خاص|family|private', re.I)   # the review reads it as no guests' room
EPS = 1e-6


class _NotFitted(Exception):
    pass


def _r2(value):
    return round(value + 0.0, 2)


def _rooms_of(level):
    """Expanded program rooms of a single-flat floor, in program order."""
    out = []
    for room in F.unit_rooms(level['units'][0]):
        for k in range(room['count']):
            out.append({'role': room['role'], 'name': room['name'] + (' ' + str(k + 1) if room['count'] > 1 else ''),
                        'target': (room['width_m'], room['depth_m']) if room['width_m'] is not None else None,
                        'basis': room.get('basis', 'clear'), 'approx': room['approx'], 'ensuite': room['ensuite'],
                        'deps': []})
    return out


def _rows(rooms, dining='living', guest_wc=True):
    """Host rows with their dependents (en-suite bath, dressing, pantry). ``dining``: the room
    the dining room stands beside and opens into ('living', 'majlis') or 'own', a row of its own;
    ``guest_wc``: the guests' WC opens from the majlis, else from the corridor."""
    hosts, free = [], list(rooms)
    for i, room in enumerate(rooms):
        if room['role'] == 'bedroom' and room['ensuite']:
            bath = next((r for r in rooms[i + 1:] + rooms[:i] if r['role'] == 'bathroom' and r in free), None)
            if bath is not None:
                free.remove(bath)
                room['deps'].append(bath)
            dressing = next((r for r in rooms[i + 1:] if r['role'] == 'dressing' and r in free), None)
            if dressing is not None:
                free.remove(dressing)
                room['deps'].append(dressing)
    # A pantry opens from its kitchen, a dining room from the living room and
    # a guest WC from the majlis: each sits beside its host and opens into it.
    pairs = [('kitchen', 'pantry', None)] + ([(dining, 'dining', None)] if dining != 'own' else [])
    pairs[1:1] = [('majlis', 'bathroom', ('ضيوف', 'مجلس'))] if guest_wc else []
    for host_role, dep_role, word in pairs:
        host = next((r for r in free if r['role'] == host_role and (not r['deps'] or dep_role == 'dining')), None)
        dep = next((r for r in free if r['role'] == dep_role and (word is None or any(w in r['name'] for w in word))), None)
        if host is not None and dep is not None:
            free.remove(dep)
            host['deps'].append(dep)
    for room in free:
        if room['role'] in ('entrance', 'corridor'):
            continue
        if room['role'] in ('pantry', 'dressing'):
            room['role_slot'] = 'service'
        hosts.append(room)
    return hosts


def _area(room):
    return room['target'][0] * room['target'][1] if room['target'] else DEFAULT_M2.get(room['role'], 6.0)


def _clear(room):
    return bool(room['target']) and room.get('basis', 'clear') != 'centreline'


def _rect_depth(room, width):
    """The rectangle's depth across ``width`` that gives a room its area: a stated
    clear area between the wall faces (one wall thickness off each side), else
    its stated centreline or default area on the rectangle."""
    if _clear(room):
        return _area(room) / max(width - F.WALL_T, EPS) + F.WALL_T
    return _area(room) / width


@lru_cache(maxsize=512)
def _minimums(role, name):
    """(minimum clear width, minimum clear area) of a room, None where its use has none."""
    room = {'role': role, 'name': name}
    return min_width(room), min_area(room)


def _least_side(room):
    """A room's least side on its wall centrelines: the planning floor of its kind,
    raised to its minimum clear width (acs_room_minimums.json) plus a wall."""
    floor = MIN_HABITABLE if room['role'] in HABITABLE else MIN_SERVICE
    held = _MINIMUMS_HELD.get()
    need = _minimums(room['role'], room['name'])[0] if held else None
    if need is None:
        return floor
    return need + F.WALL_T if held == ALONE else max(floor, need + F.WALL_T)


def _area_depth(room, width):
    """The centreline depth across ``width`` that gives a room its minimum clear
    area (acs_room_minimums.json), or 0.0 when its use has none."""
    least = _minimums(room['role'], room['name'])[1] if _MINIMUMS_HELD.get() else None
    return 0.0 if least is None else least / max(width - F.WALL_T, EPS) + F.WALL_T


def _dep_width(dep):
    if not dep['target']:
        return max(1.8, _least_side(dep))
    width = F.rect_target(dep['target'][0], dep['target'][1], dep.get('basis', 'clear'))[0]
    return min(max(width, 1.2), 3.6)


def _dep_depth(dep):
    width = _dep_width(dep)
    own = _rect_depth(dep, width) if dep['target'] else _area_depth(dep, width)
    return max(own, _least_side(dep))


def _row_depth(room, width, stated=True):
    """(depth, dependent strip width) of a host row across a column of ``width``.

    Dependents share one strip on the outer side, stacked along the row.
    ``stated=False``: the least depth, without the room's own stated size."""
    dep_w = max([_dep_width(dep) for dep in room['deps']] or [0.0])
    host_w = width - dep_w
    minimum = _least_side(room)
    if host_w < minimum - EPS:
        raise _NotFitted()
    own = _rect_depth(room, host_w) if stated or not room['target'] else 0.0
    # An unsized room, and a sized one shrunk to fit, keep their minimum clear area.
    least = 0.0 if stated and room['target'] else _area_depth(room, host_w)
    depth = max(own, minimum, least, sum(_dep_depth(dep) for dep in room['deps']))
    return depth, dep_w


def _pack(rows, width, depth, shrink=False):
    """Place rows down a column; leftover depth goes to rows without a target size first.

    ``shrink``: when the stated sizes overflow the column, the sized rows share
    the shortfall down to their least depth (the largest sizes that fit; the
    owner is asked to approve them, acs_floor_program.size_proposals)."""
    if not rows:
        return []
    sized = [(room,) + _row_depth(room, width) for room in rows]
    used = sum(d for _, d, _ in sized)
    if used > depth + EPS:
        if not shrink:
            raise _NotFitted()
        give = [max(0.0, d - _row_depth(room, width, stated=False)[0]) if room['target'] else 0.0
                for room, d, _ in sized]
        short = used - depth
        if sum(give) < short - EPS:
            raise _NotFitted()
        sized = [(room, d - g * short / sum(give), w) for (room, d, w), g in zip(sized, give)]
        used = depth
    slack = depth - used
    flexible = [i for i, (room, _, _) in enumerate(sized) if not room['target']] or \
               [i for i, (room, _, _) in enumerate(sized) if room['approx']] or list(range(len(sized)))
    weights = sum(sized[i][1] for i in flexible)
    out = []
    for i, (room, d, dep_w) in enumerate(sized):
        out.append((room, d + (slack * d / weights if i in flexible else 0.0), dep_w))
    return out


USUAL = ('living', True, (), None, None)


def _columns(level, way=USUAL):
    """(main rows, service rows) of a floor's program in the arrangement ``way``
    (dining, guest_wc, moved, first, last): the bedroom rows ``moved`` (places in the main
    column's usual order) stand under the core, and the rows ``first`` and ``last`` of those
    left stand at the front and at the back of the main column."""
    dining, guest_wc, moved, first, last = way
    program_rooms = _rooms_of(level)
    own = lambda role: next((r for r in program_rooms if r['role'] == role), None)
    entrance, corridor = own('entrance'), own('corridor')
    hosts = _rows([r for r in program_rooms if r is not entrance and r is not corridor], dining, guest_wc)
    main = [r for r in hosts if r['role'] in MAIN and r.get('role_slot') != 'service']
    # A dining room of its own stands by the majlis it serves.
    main.sort(key=lambda r: MAIN.index('majlis' if dining == 'own' and r['role'] == 'dining' else r['role']))
    service = [r for r in hosts if r not in main]
    service.sort(key=lambda r: SERVICE.index(r['role']) if r['role'] in SERVICE else len(SERVICE))
    service += [main[i] for i in moved]
    left = [r for i, r in enumerate(main) if i not in moved]
    ends = [left[i] for i in (first, last) if i is not None]
    middle = [r for r in left if not any(r is e for e in ends)]
    main = ([left[first]] if first is not None else []) + middle + ([left[last]] if last is not None else [])
    return main, service, entrance, corridor


def _ways(level):
    """The columns of every arrangement to try for one floor, the usual one first, each kind once."""
    names = [r for r in _rooms_of(level) if r['role'] == 'dining']
    guests = any(r['role'] == 'majlis' for r in _rooms_of(level)) and any(not _FAMILY_DINING.search(r['name']) for r in names)
    kind = lambda r: (r['role'], r['target'], r['ensuite'], tuple((d['role'], d['target']) for d in r['deps']))
    out = []
    for dining in ('living', 'majlis', 'own') if guests else ('living',):
        for guest_wc in (True, False):
            main = _columns(level, (dining, guest_wc, (), None, None))[0]
            beds, seen = [i for i, r in enumerate(main) if r['role'] == 'bedroom'], set()
            for moved in [m for n in range(min(3, len(beds)) + 1) for m in combinations(beds, n)]:
                left = [r for i, r in enumerate(main) if i not in moved]
                ends = [None] + [i for i, r in enumerate(left) if r['deps']]
                for first in ends:
                    for last in ends:
                        if first is not None and first == last:
                            continue
                        mark = (sorted(map(repr, (kind(main[i]) for i in moved))),
                                repr(None if first is None else kind(left[first])), repr(None if last is None else kind(left[last])))
                        if repr(mark) not in seen:
                            seen.add(repr(mark))
                            out.append((dining, guest_wc, moved, first, last))
    # The fewest changes to the usual arrangement first.
    usual = lambda w: (len(w[2]) + sum(e is not None for e in w[3:]) + (w[0] != ('majlis' if guests else 'living')) + (not w[1]))
    return [_columns(level, way) for way in sorted(out, key=usual)]


def _floor(level, frame, kind, left_w=CORE_W, shrink=False, columns=None):
    """Rooms of one floor in the local frame, or raise _NotFitted.

    ``left_w`` is the service column's width (at least the core's): the foyer
    widens to reach the corridor beside it. ``shrink``: see _pack. ``columns``: _columns."""
    lw, ld, stairs, lift = frame['lw'], frame['ld'], frame['stairs'], frame['lift']
    if lw < left_w + CORRIDOR_W + MIN_HABITABLE - EPS or ld < F.STAIR_D + MIN_SERVICE - EPS:
        raise _NotFitted()
    rooms, links = [], []

    def add(role, name, rect, **extra):
        room = {'role': role, 'name': name, 'rect': list(rect), 'walls': ['N', 'S', 'E', 'W'],
                'doors': [], 'windows': [], 'points': [], **extra}
        rooms.append(room)
        return room
    core_d = F.STAIR_D if (stairs or lift) else F.LOBBY_D
    hub = add('entrance' if kind != 'upper' else 'lobby', 'بهو مدخل العمارة' if kind != 'upper' else 'بسطة الدرج',
              [F.STAIR_W, 0, F.LIFT_W, F.LOBBY_D if lift else core_d], slot='hub')
    if stairs:
        links.append((hub, add('stairs', 'الدرج', [0, 0, F.STAIR_W, F.STAIR_D], core_id='stairs_core', slot='stairs')))
    if lift:
        links.append((hub, add('elevator', 'المصعد', [F.STAIR_W, F.LOBBY_D, F.LIFT_W, F.LIFT_D], core_id='elevator_core',
                               slot='elevator')))
    if kind == 'parking':
        park = add('parking', 'مواقف تحت المبنى', [CORE_W, 0, lw - CORE_W, ld], slot='parking')
        park['walls'] = 'none'
        links.append((hub, park))
        # The ground under the core's column too: the kitchens and bathrooms of the floors above stand on it.
        add('parking', 'مواقف تحت المبنى', [0, core_d, CORE_W, ld - core_d], slot='parking_2')['walls'] = 'none'
        return rooms, links
    main, service, entrance, corridor_room = columns or _columns(level)
    main, service = list(main), list(service)
    # A service column wider than the core starts below the core, so the floor
    # beside the lift and under the foyer belonged to no room (a 1.6 x 2.2 m
    # pocket the review now reports, acs_plan_integrity): the foyer then reaches
    # down to the service column and the corridor starts below it.
    foyer_d = core_d if left_w > CORE_W + EPS else F.LOBBY_D
    foyer = add('entrance', entrance['name'] if entrance else 'مدخل الشقة',
                [CORE_W, 0, left_w - CORE_W + CORRIDOR_W, foyer_d], unit=True, slot='foyer')
    corridor = add('corridor', corridor_room['name'] if corridor_room else 'ممر الشقة',
                   [left_w, foyer_d, CORRIDOR_W, ld - foyer_d], unit=True, slot='corridor')
    links += [(hub, foyer), (foyer, corridor)]
    right_w = lw - left_w - CORRIDOR_W
    right_d, left_d = ld, ld - core_d
    # Overflow moves the last rows of a full column to the other one.
    for _ in range(len(main) + len(service) + 1):
        try:
            service.sort(key=lambda r: r['role'] == 'bedroom' and bool(r['deps']))     # its window is in the back wall
            right, left = _pack(main, right_w, right_d, shrink), _pack(service, left_w, left_d, shrink)
            break
        except _NotFitted:
            need = lambda rows, w: sum(_row_depth(r, w)[0] for r in rows)
            if main and need(main, right_w) > right_d + EPS and need(service + main[-1:], left_w) <= left_d + EPS:
                service.append(main.pop())
            elif service and need(service, left_w) > left_d + EPS and need(main + service[-1:], right_w) <= right_d + EPS:
                main.append(service.pop())
            else:
                raise
    else:
        raise _NotFitted()
    for column, x0, width, z0, corridor_side in ((right, left_w + CORRIDOR_W, right_w, 0.0, 'W'),
                                                 (left, 0.0, left_w, core_d, 'E')):
        z = z0
        for room, depth, dep_w in column:
            host_x = x0 if corridor_side == 'W' else x0 + dep_w
            host = add(room['role'], room['name'], [host_x, z, width - dep_w, depth], unit=True, program=room)
            if room['role'] in OPEN_ROLES:
                host['walls'] = 'none'
            # The corridor when the row runs along it for a door's width, else the foyer.
            links.append((corridor if z + depth - max(z, foyer_d) >= 1.1 else foyer, host))
            dz = z
            for n, dep in enumerate(room['deps']):
                # The last dependent takes what is left of the row's depth.
                dd = z + depth - dz if n == len(room['deps']) - 1 and not dep['target'] else _dep_depth(dep)
                if dd < _least_side(dep) - EPS or dz + dd > z + depth + EPS:
                    raise _NotFitted()
                dx = x0 + width - dep_w if corridor_side == 'W' else x0
                links.append((host, add(dep['role'], dep['name'], [dx, dz, dep_w, dd], unit=True, program=dep)))
                dz += dd
            z += depth
    # The guests' dining room opens onto the majlis, and one beside it onto the living room too.
    at = lambda role: next((r for r in rooms if r['role'] == role and r.get('program') is not None), None)
    dining, majlis, living = at('dining'), at('majlis'), at('living')
    if dining is not None and majlis is not None and not _FAMILY_DINING.search(dining['name']):
        for other in (majlis, living):
            if other is not None and not any({id(a), id(b)} == {id(dining), id(other)} for a, b in links) \
                    and _contact(dining, other) >= DOOR_RUN_M:
                links.append((other, dining))
    return rooms, links


DOOR_RUN_M = 1.1     # shared wall a 0.9 m door needs


def _contact(a, b):
    """Metres of wall two rooms share (their edges on one line)."""
    best = 0.0
    for side, other in OPPOSITE.items():
        line, lo, hi = edge(a, side)
        line2, lo2, hi2 = edge(b, other)
        if abs(line - line2) < 1e-4:
            best = max(best, min(hi, hi2) - max(lo, lo2))
    return best


def _window_run(room, rooms, side):
    """(lo, hi) of the longest free stretch of a side with room for a window, or None."""
    lo, hi = max(exterior_runs(room, rooms, side), key=lambda r: r[1] - r[0], default=(0.0, 0.0))
    return (lo, hi) if hi - lo >= WINDOW_RUN_M - EPS else None


def _held(rooms, links, frame, closed):
    """How many rooms of a floor the plan review would hold for the owner: a room it asks a
    window of with no free outside wall (``closed``: sides that may have none), a room people
    live in below its minimum clear size that he did not size himself, and a guests' dining
    room not entered from the majlis."""
    placed = [dict(r, rect=_to_land(r['rect'], frame)) for r in rooms]
    count = 0
    for room in placed:
        role, source = room['role'], room.get('program')
        if role in WINDOW_REQUIRED and not any(_window_run(room, placed, s) for s in OPPOSITE if s not in closed):
            count += 1
        if role in HABITABLE_WIDTH and not (source or {}).get('target'):
            w, d = room['rect'][2] - F.WALL_T, room['rect'][3] - F.WALL_T
            side, area = _minimums(role, room['name'])
            count += min(w, d) < (side or 0.0) - EPS or round(w * d, 2) < (area or 0.0) - EPS
    dining = next((r for r in rooms if r['role'] == 'dining' and not _FAMILY_DINING.search(r['name'])), None)
    if dining is not None and any(r['role'] == 'majlis' for r in rooms):
        count += not any({a['role'], b['role']} == {'majlis', 'dining'} for a, b in links)
    return count


def _penalty(level, rooms):
    """(rooms off the size the owner stated beyond its tolerance, how far a candidate floor's
    sizes are beyond their advisory tolerance plus a small cost for long thin living rooms,
    sides beyond 2 : 1)."""
    if not level['units']:
        return 0, 0.0
    total, wrong = 0.0, 0
    for room in rooms:
        if room['role'] in HABITABLE and room.get('program') is not None:
            w, d = room['rect'][2], room['rect'][3]
            total += 0.05 * max(0.0, max(w, d) / max(min(w, d), EPS) - 2.0)
    for target, room in F.size_matches(level, [r for r in rooms if r.get('program') is not None]):
        soft, hard = F.TOLERANCE[bool(target['approx'])]
        off = abs(F._deviation(target, room))
        total += max(0.0, off - soft)
        wrong += off > hard + 1e-9
    return wrong, total


def _widths(frame):
    """Service-column widths to try, in 0.2 m steps from the core's width."""
    out, width = [], CORE_W
    while width <= frame['lw'] - CORRIDOR_W - MIN_HABITABLE + EPS:
        out.append(round(width, 2))
        width += 0.2
    return out


def _best_width(floors, frame, closed=()):
    """One service-column width for every floor (wet rooms and walls stack), the
    one whose rooms come closest to their target sizes, with every room at its
    minimum size where the floors hold them (B13), else at the review's minimums
    alone, else on the planning floors alone: the first of the three with no room the
    review would hold (_held), else the one with the fewest. Returns (width,
    {index: (rooms, links)}) or (None, index of the first floor that fits no width)."""
    best = failed = None
    for held in (True, ALONE, False):
        token = _MINIMUMS_HELD.set(held)
        try:
            count, width, laid = _widest(floors, frame, closed)
        finally:
            _MINIMUMS_HELD.reset(token)
        if width is None:
            failed = laid
        elif best is None or count < best[0]:
            best = (count, width, laid)
        if best is not None and not best[0]:
            break
    return best[1:] if best is not None else (None, failed)


def _widest(floors, frame, closed=()):
    """(rooms held back: _held and the stated sizes missed, width, {index: (rooms, links)}) of the best service-column
    width, each floor in the first of its arrangements (_ways) that leaves none held, else in
    the one that leaves the fewest; (None, None, index) where a floor fits no width."""
    best, fits = None, {i: False for i, _, _ in floors}
    ways = {i: _ways(level) if kind != 'parking' else [None] for i, level, kind in floors}
    sized = {i: any(r['target'] for r in _rooms_of(level)) if kind != 'parking' else False for i, level, kind in floors}
    for width in _widths(frame):
        laid, score, count = {}, 0.0, 0
        for i, level, kind in floors:
            found = None
            # Stated sizes that do not fit: the largest that do, proposed to the owner.
            for shrink in (False, True) if sized[i] else (False,):
                for columns in ways[i]:
                    try:
                        rooms, links = _floor(level, frame, kind, width, shrink, columns)
                    except _NotFitted:
                        continue
                    held = _held(rooms, links, frame, closed) if kind != 'parking' else 0
                    if found is None or held < found[0]:
                        found = (held, rooms, links)
                    if not held:
                        break
                if found is not None:
                    break
            if found is None:
                laid = None
                continue
            fits[i] = True
            if laid is not None:
                laid[i] = found[1:]
                wrong, off = _penalty(level, found[1])
                score += off
                count += found[0] + wrong
        if laid is not None and (best is None or (count, score) < (best[0], best[1] - 1e-9)):
            best = (count, score, width, laid)
    if best is None:
        return None, None, next((i for i, ok in fits.items() if not ok), floors[0][0])
    return best[0], best[2], best[3]


def _to_land(rect, frame):
    """Local frame (street north, core west) to land coordinates, edges rounded
    to the centimetre so that rooms that touch still touch."""
    x, z, w, d = _land(rect, frame)
    x0, z0, x1, z1 = _r2(x), _r2(z), _r2(x + w), _r2(z + d)
    return [x0, z0, _r2(x1 - x0), _r2(z1 - z0)]


def _land(rect, frame):
    x, z, w, d = rect
    ex, ez, ew, ed = frame['envelope']
    if frame['flip']:
        x = frame['lw'] - x - w
    front = frame['front']
    if front == 'N':
        return [ex + x, ez + z, w, d]
    if front == 'S':
        return [ex + ew - x - w, ez + ed - z - d, w, d]
    if front == 'W':
        return [ex + z, ez + ed - x - w, d, w]
    return [ex + ew - z - d, ez + x, d, w]  # E


def _frame(program, envelope, front, lift, stairs, flip):
    ex, ez, ew, ed = envelope
    lw, ld = (ew, ed) if front in ('N', 'S') else (ed, ew)
    return {'envelope': envelope, 'front': front, 'lw': lw, 'ld': ld, 'lift': lift, 'stairs': stairs, 'flip': flip}


def _best_flip(program, envelope, front, lift, stairs):
    """Put the core on the side the brief states (no statement: the local west)."""
    position = program['core'].get('position') or ''
    best = None
    for flip in (False, True):
        frame = _frame(program, envelope, front, lift, stairs, flip)
        x, z, w, d = _to_land([0, 0, F.STAIR_W, F.STAIR_D], frame)
        cx, cz = x + w / 2, z + d / 2
        ex, ez, ew, ed = envelope
        score = 0.0
        if 'W' in position: score += cx - ex
        if 'E' in position: score += ex + ew - cx
        if 'N' in position: score += cz - ez
        if 'S' in position: score += ez + ed - cz
        if best is None or score < best[0] - EPS:
            best = (score, frame)
    return best[1]


STAIR_DOOR_JAMB_M = 0.1   # the stair door's jamb off the stair room's end wall


def _doors(a, b, outside=None):
    for side, other in OPPOSITE.items():
        line, lo, hi = edge(a, side)
        line2, lo2, hi2 = edge(b, other)
        low, high = max(lo, lo2), min(hi, hi2)
        if abs(line - line2) < 1e-4 and high - low >= 1.1:
            centre = (low + high) / 2
            stair = (lo, hi) if a.get('role') == 'stairs' else (lo2, hi2) if b.get('role') == 'stairs' else None
            if stair is not None:
                # FE-1 (2026-12-08): the door of the stair room opens onto the floor
                # landing at one end of the room, not mid-way along its long side,
                # where the drawn U stair has its flights (acs_plan_drafting._room_stair;
                # the review blocks a door onto them, acs_life_safety.stair_review).
                # The 2.6 x 5 m stair room's comfortable stair leaves a 1.08 m landing.
                reach = F.WALL_T / 2 + STAIR_DOOR_JAMB_M + 0.45
                if low - stair[0] <= stair[1] - high:
                    centre = max(low + 0.45, stair[0] + reach)
                else:
                    centre = min(high - 0.45, stair[1] - reach)
            a['doors'].append({'id': a['id'] + '_door_' + str(len(a['doors'])), 'edge': side,
                               'offset': round(centre - lo, 4), 'width': 0.9, 'height': 2.1, 'material': 'wood'})
            if b.get('walls') != 'none':
                b['doors'].append({'id': b['id'] + '_door_' + str(len(b['doors'])), 'edge': other,
                                   'offset': round(centre - lo2, 4), 'width': 0.9, 'height': 2.1, 'material': 'wood'})
            return True
    return False


def _finish(rooms, links, rules, ground, front):
    """Doors, the street door of the ground lobby, windows and one light per room."""
    for a, b in links:
        if not _doors(a, b) and a.get('walls') != 'none' and b.get('walls') != 'none':
            raise _NotFitted()
    if ground:
        hub = next(r for r in rooms if r.get('slot') == 'hub')
        _, lo, hi = edge(hub, front)
        hub['doors'].append({'id': hub['id'] + '_door_street', 'edge': front, 'offset': round((hi - lo) / 2, 4),
                             'width': 1.2, 'height': 2.1, 'material': 'wood'})
    closed = _closed(rules)
    for room in rooms:
        x, z, w, d = room['rect']
        room['points'] = [{'id': room['id'] + '_light', 'type': 'light', 'x': round(w / 2, 4), 'z': round(d / 2, 4)}]
        if room['role'] in {'corridor', 'entrance', 'lobby', 'stairs', 'elevator', 'parking', 'pantry', 'storage'} \
                or room.get('walls') == 'none':
            continue
        for side in ('N', 'S', 'E', 'W'):
            run = _window_run(room, rooms, side) if side not in closed else None
            if run is None:
                continue
            _, lo, _ = edge(room, side)
            bath = room['role'] in ('bathroom', 'laundry')
            room['windows'].append({'id': room['id'] + '_window', 'edge': side, 'offset': round(sum(run) / 2 - lo, 4),
                                    'width': 0.6 if bath else 1.2, 'height': 0.6 if bath else 1.2,
                                    'sill': 1.5 if bath else 0.9})
            break


def _closed(rules):
    """The sides no window opens on: the building stands on that neighbour's line."""
    return {s for s, m in rules['setbacks_m'].items() if m <= EPS and s not in rules['streets']} if rules else set()


def _frame_inputs(program, requirements, rules, want=None):
    """(envelope, front, site). ``want``: the side the owner states for the main entrance
    (GM decision 07), the front when it is a street side or no street is known."""
    if rules is not None:
        front = want if want in rules['streets'] else rules['streets'][0]
        return list(rules['envelope']), front, {'w': rules['land']['w'], 'd': rules['land']['d']}
    found = F._envelope(program, requirements, None)
    if found is None:
        return None
    site, envelope, _ = found
    streets = program['site']['street_sides']
    return envelope, (want if want in streets else streets[0]) if streets else (want or 'N'), site


def _fail(index, why):
    return PlanError(F.FLOOR_NOT_FITTED + str(index),
                     'تعذّر على التوزيع البديل ترتيب ' + F.floor_name(index) + ' ببرنامجه داخل كتلة المبنى: ' + why)


def propose(program, brief, requirements, rules=None):
    """A checked fallback building for a confirmed per-floor program.

    Raises PlanError FLOOR_NOT_FITTED + index naming the first floor that
    could not be fitted or that fails a check; never returns identical floors
    for different programs. A side the owner states for the main entrance (GM
    decision 07) is the front where the floors fit facing it; where they do not,
    they face the street as before and the review says so. None for a building that needs a
    second stair: this layout draws one."""
    from acs_brief_check import stated_side
    if second_stair_needed(len(program['levels'])):
        return None
    inputs = _frame_inputs(program, requirements, rules)
    turned = _frame_inputs(program, requirements, rules, stated_side(requirements, brief))
    if inputs is not None and turned is not None and turned[1] != inputs[1]:
        try:
            return _laid(copy.deepcopy(program), brief, copy.deepcopy(requirements), rules, turned)
        except PlanError:
            pass
    return _laid(program, brief, requirements, rules, inputs)


def _laid(program, brief, requirements, rules, inputs):
    levels = program['levels']
    if inputs is None:
        raise _fail(0, 'أبعاد الأرض أو المبنى غير معروفة.')
    envelope, front, site = inputs
    stairs, lift = len(levels) > 1, F.elevator(program, brief)
    frame = _best_flip(program, envelope, front, lift, stairs)
    pilotis = rules is not None and rules['parking']['placement'] == 'pilotis'
    floors, templates, keys, todo = {}, [], {}, []
    for i, level in enumerate(levels):
        key = F.signature(level) + ('|ground' if i == 0 else '')
        if key in keys:
            templates.append(keys[key])
            continue
        template = 'level_' + str(i)
        keys[key] = template
        templates.append(template)
        parking = i == 0 and not level['units'] and (level['use'] == 'parking' or pilotis)
        if not parking and len(level['units']) != 1:
            raise _fail(i, 'التوزيع البديل يرتب شقة واحدة في الدور، وفي هذا الدور ' + str(len(level['units'])) + ' شقق.')
        todo.append((i, level, 'parking' if parking else 'ground' if i == 0 else 'upper'))
    width, laid = _best_width(todo, frame, _closed(rules))
    if width is None:
        raise _fail(laid, 'لا تتسع الغرف بمقاساتها الدنيا أو المستهدفة في ' + _dims(envelope) + '.')
    for i, level, kind in todo:
        template = templates[i]
        rooms, links = laid[i]
        seen = {}
        for room in rooms:
            slot = room.get('slot')
            name = slot or room['role']
            seen[name] = seen.get(name, 0) + 1
            room['id'] = template + '_' + name + ('' if slot else '_' + str(seen[name]))
            if room.pop('unit', False):
                room['unit_id'] = 'apartment_1'
            room.pop('program', None)
            room['rect'] = _to_land(room['rect'], frame)
        try:
            _finish(rooms, links, rules, kind != 'upper', front)
        except _NotFitted:
            raise _fail(i, 'تعذّر وصل كل الغرف بأبواب في ' + _dims(envelope) + '.') from None
        for room in rooms:
            room.pop('slot', None)
        floors[template] = {'rooms': rooms}
    side = min((min(r['rect'][2:]) for f in floors.values() for r in f['rooms'] if r['role'] in HABITABLE), default=MIN_HABITABLE)
    building = {'site': dict(site), 'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': 0.2,
                'levels': [{'id': 'L' + str(i), 'index': i, 'template': t} for i, t in enumerate(templates)],
                'floors': floors,
                'meta': {'assumptions': [
                    'توزيع بديل حتمي بعد تعذّر مقترح الذكاء الاصطناعي: لكل دور برنامجه المؤكد؛ النواة (الدرج والبسطة '
                    'والمصعد) في الموضع نفسه بكل الأدوار، ومدخل الشقة بجوار البسطة ثم ممر إلى الخلف.',
                    'عمود الخدمات (المطبخ والحمامات والغسيل) تحت النواة في الموضع نفسه بكل الأدوار، والغرف الرئيسية '
                    'في العمود المقابل؛ عرض الممر 1.2 م وأقل ضلع لغرفة سكنية ' + F._fmt(side) + ' م على محاور الجدران '
                    'افتراضات تصميمية قابلة للتعديل.',
                    'لا يتضمن هذا التوزيع إثبات الإنشاء أو الإخلاء أو الحريق أو كفاية الإضاءة والتهوية.'],
                    'acs_layout_method': 'floor_program_fallback_v1'}}
    if rules is not None:
        import acs_plot_rules as P
        P.stamp(building, rules)
    _check(building, program, brief, requirements, rules, templates)
    return building


def _dims(envelope):
    return 'كتلة ' + F._fmt(envelope[2]) + ' × ' + F._fmt(envelope[3]) + ' م'


def _check(building, program, brief, requirements, rules, templates):
    """Fail closed with the first floor a check names."""
    from acs_residential_access import detail_issues
    from acs_residential_generation import check_rooms
    first = {}
    for i, t in enumerate(templates):
        first.setdefault(t, i)

    def floor_of(finding):
        ref = finding.get('room_ref') if isinstance(finding, dict) else None
        template = ref[0] if isinstance(ref, list) and ref else None
        if template is None and isinstance(finding, dict):
            text = str(finding.get('message') or '')
            template = next((t for t in first if '[' + t + '/' in text or '[' + t + ']' in text), None)
        return first.get(template, 0)
    try:
        check_rooms(building)
    except PlanError:
        raise _fail(0, 'لم تتطابق النواة بين الأدوار.') from None
    geometry, _ = _geometry(building)
    if geometry:
        raise _fail(floor_of(geometry[0]), 'تداخلت الفراغات أو خرجت عن الأرض.')
    access = detail_issues(building)
    if access:
        hanging = 'معلّق' in str(access[0].get('message'))
        raise _fail(floor_of(access[0]), 'جزء من غرفه لا يقع فوق بناء في الدور الأسفل.' if hanging
                    else 'لم تكتمل الأبواب أو مسار الدخول إلى كل الغرف.')
    if rules is not None:
        import acs_plot_rules as P
        blocking, _ = P.check(building, rules)
        if blocking:
            raise _fail(floor_of(blocking[0]), 'خالف التوزيع اشتراطات الأرض (' + str(blocking[0].get('code')) + ').')
    counts = [r for r in requirements if isinstance(r, dict) and r.get('metric') in (
        'level_count', 'unit_count', 'unit_count_per_level', 'room_count', 'room_count_per_unit') + F.PER_LEVEL_METRICS]
    mismatched = _program(building, brief, counts) if counts else []
    if mismatched:
        rid = mismatched[0].get('requirement_id')
        row = next((r for r in counts if r.get('id') == rid), {})
        raise _fail(row.get('level') if type(row.get('level')) is int else 0, 'لم يطابق عدد الغرف المتطلبات المؤكدة.')
    # A stated size the layout could not keep is proposed to the owner on his row, not failed (owner 2026-12-01).
    blocking, _ = F.check(building, program, requirements + F.size_proposals(building, program, requirements))
    if blocking:
        raise _fail(floor_of(blocking[0]), 'لم تقترب مقاسات الغرف من المقاسات المستهدفة ضمن المسموح.')
