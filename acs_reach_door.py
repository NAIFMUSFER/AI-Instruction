"""A bedroom entered only through its bathroom gets a door from the hall (paid run, 2026-12-23).

Live: a designer villa's master bedroom had two doors, one to its dressing room and one
to its bathroom, and only the bathroom opened onto the family hall. The way to bed was
through the bathroom. The dressing room shares three metres of wall with that same hall.

``open_door`` closes the gap with no provider call and moves no wall. For each room the
review says is reached only through a bathroom (acs_residential_access, ``via_wet``):

- the room itself, or else the dressing room it opens into, gets a door onto a hall or
  living space that is reached and shares enough wall with it;
- the door stands clear of the corners, of every other opening and of the furniture on
  both sides, as near the bathroom's old hall door as it can;
- a bedroom's bathroom then loses its hall door, so it is private again, unless another
  bedroom of the storey would be left without a bathroom, or guests use it.

A room that is locked, has a bay or a cut corner, or belongs to another home is left as
it is. A change is kept only when the room is then reached and no other room is newly
cut off; the model given is never changed.

``close_fall_door`` is the other way round: a door of an upper storey that opens onto a fall
(acs_plot_rules.fall_findings) is taken away when the room keeps another door.
"""
from __future__ import annotations

import copy

import acs_residential_access as access
import acs_room_shape as shape
import acs_villa_program as V
from acs_door_junction import _clear

DOOR_W = 0.9
DOOR_H = 2.1
JAMB_M = 0.05       # wall kept beside the leaf, from the finished face of the cross wall
STEP_M = 0.05
HALLS = ('corridor', 'hallway', 'passage', 'hall', 'lobby', 'landing', 'entrance', 'living', 'family_living',
         'living_room', 'family')
GUEST_WORDS = ('ضيوف', 'ضيف', 'guest', 'مجلس', 'majlis')
BEDS = frozenset(V.BED_ROLES | V.SERVICE_ROLES | {'guest_bedroom', 'guest_room'})


def _role(room):
    return str(room.get('role') or '').lower()


def _cut_off(model):
    """{(template, room id): the bathroom it is entered through} and every finding's room."""
    found = access.issues_as_drawn(model)
    return ({tuple(i['room_ref']): i.get('through') for i in found if i.get('via_wet')},
            {tuple(i['room_ref']) for i in found})


def _pairs(a, b):
    """The door pairs of ``a`` and ``b`` in their shared wall: [(door of a or None, door of b or None)]."""
    out = []
    for side, back in access.OPPOSITE.items():
        line, _, _ = access.edge(a, side)
        other, _, _ = access.edge(b, back)
        if not access.one_wall(line, other):
            continue
        mine = [(d, access._door_span(a, side, d)) for d in a.get('doors') or [] if d.get('edge') == side]
        theirs = [(d, access._door_span(b, back, d)) for d in b.get('doors') or [] if d.get('edge') == back]
        _, lo, hi = access.edge(b, back)
        _, la, ha = access.edge(a, side)
        for d, span in mine:
            twin = next((e for e, s in theirs if span and s and min(s[1], span[1]) - max(s[0], span[0]) > access.EPS), None)
            if span and min(hi, span[1]) - max(lo, span[0]) > access.EPS:
                out.append((d, twin))
        for e, span in theirs:
            if span and min(ha, span[1]) - max(la, span[0]) > access.EPS and not any(t is e for _, t in out):
                out.append((None, e))
    return out


def _new_id(room, base):
    taken = {i.get('id') for key in ('doors', 'windows', 'objects', 'points') for i in room.get(key) or []
             if isinstance(i, dict)}
    n = 1
    while base + str(n) in taken:
        n += 1
    return base + str(n)


def _place(model, host, hall, near):
    """(side, centre) for a door between ``host`` and ``hall`` nearest ``near``, or None."""
    margin = max(shape.wall_t_of(model, r) for r in (host, hall)) / 2 + JAMB_M
    radius = DOOR_W / 2
    best = None
    for side, low, high in access.door_run(host, hall):
        back = access.OPPOSITE[side]
        if not access.wall(host, side) or not access.wall(hall, back):
            continue
        line = access.edge(host, side)[0]
        first, last = low + radius + margin, high - radius - margin
        for n in range(int(max(0.0, last - first) / STEP_M + 1e-6) + 1 if last >= first - access.EPS else 0):
            centre = first + n * STEP_M
            if not (_clear(host, side, None, centre, radius, margin) and _clear(hall, back, None, centre, radius, margin)):
                continue
            point = (centre, line) if side in ('N', 'S') else (line, centre)
            far = abs(point[0] - near[0]) + abs(point[1] - near[1])
            if best is None or far < best[0] - access.EPS:
                best = (far, side, centre)
    return best and best[1:]


def _add(host, hall, side, centre):
    back = access.OPPOSITE[side]
    pair = access._one_centre(access.edge(host, side)[1], round(centre - access.edge(host, side)[1], 6),
                              access.edge(hall, back)[1])
    if pair is None:
        return False
    for room, edge, offset in ((host, side, pair[0]), (hall, back, pair[1])):
        room.setdefault('doors', []).append({'id': _new_id(room, 'd_reach_'), 'edge': edge, 'offset': offset,
                                             'width': DOOR_W, 'height': DOOR_H, 'material': 'wood'})
    return True


def _hosts(room, rooms):
    """The room itself, then the dressing rooms it opens into."""
    return [room] + [r for r in rooms if r is not room and _role(r) in V.DRESSING_ROLES and access._shared_drawn(room, r)]


def _name(room, fallback):
    name = room.get('name')
    return name.strip()[:60] if isinstance(name, str) and name.strip() else fallback


def _close_hall_door(template, room, bath, rooms, unserved):
    """Take the bathroom's doors onto anything but the suite away; False when it must keep them."""
    if _role(room) not in V.BED_ROLES or any(w in str(bath.get('name') or '') for w in GUEST_WORDS):
        return False
    suite = {id(r) for r in _hosts(room, rooms)}
    if not any(access._shared_drawn(bath, r) for r in rooms if id(r) in suite):
        return False
    gone = [(other, mine, theirs) for other in rooms if other is not bath and id(other) not in suite
            for mine, theirs in _pairs(bath, other)]
    if not gone or any(_role(other) in BEDS for other, _, _ in gone):
        return False
    kept = [(r, list(r['doors'])) for r in {id(r): r for r in [bath] + [g[0] for g in gone]}.values() if r.get('doors')]
    for other, mine, theirs in gone:
        bath['doors'] = [d for d in bath.get('doors') or [] if d is not mine]
        other['doors'] = [d for d in other.get('doors') or [] if d is not theirs]
    if unserved():
        for r, doors in kept:
            r['doors'] = doors
        return False
    return True


def open_door(model, requirements=None, brief='', *, locked=(), disclose=False):
    """(model, notes): the free door for every bedroom or living space entered through a bathroom."""
    waiting, before = _cut_off(model)
    current, notes = model, []
    for (template, rid), bath_id in sorted(waiting.items()):
        done = None
        for closing in (True, False):
            for host_no in range(8):
                candidate = copy.deepcopy(current)
                rooms = [r for r in (candidate['floors'][template].get('rooms') or []) if isinstance(r, dict)]
                by_id = {r.get('id'): r for r in rooms}
                room, bath = by_id.get(rid), by_id.get(bath_id)
                if room is None or bath is None:
                    break
                hosts = _hosts(room, rooms)
                if host_no >= len(hosts):
                    break
                host = hosts[host_no]
                if shape.has_shape(host) or (template, host.get('id')) in locked:
                    continue
                near = _hall_door_point(bath, rooms) or (host['rect'][0] + host['rect'][2] / 2,
                                                         host['rect'][1] + host['rect'][3] / 2)
                halls = sorted((r for r in rooms if _role(r) in HALLS and r is not host and not shape.has_shape(r)
                                and access.enclosed(r) and r.get('unit_id') == host.get('unit_id')
                                and (template, r.get('id')) not in locked and (template, r.get('id')) not in before),
                               key=lambda r: HALLS.index(_role(r)))
                for hall in halls:
                    spot = _place(candidate, host, hall, near)
                    if spot is None or not _add(host, hall, *spot):
                        continue
                    beds = [r for r in rooms if _role(r) in V.BED_ROLES]
                    baths = [r for r in rooms if _role(r) in V.BATH_ROLES]
                    closed = (closing and (template, bath_id) not in locked
                              and _close_hall_door(template, room, bath, rooms,
                                                   lambda: V.unserved_bedrooms(beds, baths, rooms)))
                    if closing and not closed:
                        break
                    left, after = _cut_off(candidate)
                    if (template, rid) not in after and after <= before:
                        done = (candidate, host, hall, room, bath, closed)
                    break
                if done:
                    break
            if done:
                break
        if not done:
            continue
        current, host, hall, room, bath, closed = done
        before = _cut_off(current)[1]
        notes.append('فُتح باب من «' + _name(hall, 'البهو') + '» إلى «' + _name(host, 'الغرفة') + '»'
                     + (' ليُدخل إلى «' + _name(room, 'الغرفة') + '» منه' if host is not room else '')
                     + ' بدل المرور بـ«' + _name(bath, 'الحمام') + '»'
                     + ('، وصار الحمام خاصًّا بها' if closed else '') + '.')
    return (current, notes) if notes else (model, [])


def close_fall_door(model, requirements=None, brief='', *, locked=(), disclose=False):
    """(model, notes): without its upper doors onto a fall, where no room is cut off by it."""
    from acs_plot_rules import drop_fall_doors, lost_way_in
    candidate = copy.deepcopy(model)
    told = lambda: {i.get('message') or i.get('code') for i in
                    access.issues_as_drawn(candidate) + access.detail_issues(candidate)}
    gone = drop_fall_doors(candidate, told, locked, brief=brief)
    if not gone:
        return model, []
    names = dict.fromkeys(_name(r, 'الغرفة') for _, r in gone)
    asked = lost_way_in(candidate, brief, gone)
    return candidate, ['أُزيل من «' + n + '» باب في دور علوي كان يفتح على الفراغ، ولها بابها الآخر.' + asked for n in names]


def _hall_door_point(bath, rooms):
    """Where the bathroom's door onto the hall stands, on the plan."""
    for other in rooms:
        if other is bath or _role(other) not in HALLS:
            continue
        for mine, theirs in _pairs(bath, other):
            room, door = (bath, mine) if mine else (other, theirs)
            span = access._door_span(room, door['edge'], door)
            line = access.edge(room, door['edge'])[0]
            centre = sum(span) / 2
            return (centre, line) if door['edge'] in ('N', 'S') else (line, centre)
    return None
