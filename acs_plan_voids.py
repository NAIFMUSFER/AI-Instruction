"""Floor a plan leaves inside the building, closed for free (launch test round 4, L4-1).

V1 of the round-4 apartment building (tests/remediation/fixtures/launch/
r4_apartments_v1.layout) was saved with six blocking notes «فراغ داخل المبنى مساحته 4.8 م²
… لا تغطيه أي غرفة»: the free fit had grown each kitchen to the owner's 3.5 × 3 m and
left a 1.5 × 3.2 m pocket between it, the flat's corridor and its first bathroom, on
every storey. Nothing closed it, so the owner could not approve his draft.

Each rectangular interior void (acs_plan_integrity.interior_voids) is now closed,
with no provider call:

1. joined to a neighbour whose size the owner did not state, when the two make one
   rectangle: the flat's corridor or hall first, then its entrance, lobby, living or
   dining room. A room whose size he stated (acs_room_dimensions.size_rows), a room of
   a confirmed floor program other than its circulation, and a locked room never change;
2. otherwise made a small store, «مخزن المطبخ» beside a kitchen and else «مخزن» (with
   its flat in a storey of several flats), with one door from the kitchen, or from the
   corridor or hall, and no window. Its neighbours keep their sizes.

A void that a neighbour's window or door opens onto (live 2026-12-07: the 2 x 3.8 m light
well both flats' kitchens and en-suites took their only windows from) is never made a
store, and is joined to a neighbour only when no window opens onto it: either would
close those openings. It is named «منور» instead, a court open to the sky
(role "courtyard", acs_geometry_contract.court), and no room changes size.

A void that is not a rectangle (readiness D1-27, FB-13: the owner's failed apartment
kept a 3.96 m² L-shaped pocket beside its lift the free repair left alone) is cut into
rectangles along the rooms' edges, by rows or by columns, and every piece is closed as
above in one change: joined to a neighbour that makes one rectangle with it, else a
store. The cut with the fewest stores is tried first. A window or door that opens onto
such a void leaves it to the owner.

A change is kept only when the plan's review then has fewer voids and no other
blocking note it did not have (the same review the owner reads). Storeys drawn from
one layout (a stair variant of a typical floor) change together. Generation calls it
before the plan is saved (acs_workspace_service.generate_plan_candidate); a saved
draft gets it from the review's free «حوّل الفراغات إلى مخازن» (close_voids_version).
"""
from __future__ import annotations

import copy
import math
from collections import Counter

import acs_room_shape as RS
from acs_flat_names import flat_name, flat_numbers

VOID_CODE = 'PLAN_INTERIOR_VOID'
STORE_ROLE = 'storage'
STORE_NAME = 'مخزن'
COURT_ROLE = 'courtyard'
COURT_NAME = 'منور'
KITCHEN_STORE_NAME = 'مخزن المطبخ'
DOOR_W = 0.8
DOOR_H = 2.1
CORNER = 0.1          # wall kept between a new door and the end of its wall
CLEAR = 0.1           # wall kept between a new door and another opening
SNAP = 2e-3           # the finding's region is rounded to the millimetre
EPS = 1e-6
MAX_STEPS = 32
OPPOSITE = {'N': 'S', 'S': 'N', 'W': 'E', 'E': 'W'}
# Neighbours a void may join, best first (circulation, then the flat's day rooms).
JOIN_ROLES = ('corridor', 'hall', 'entrance', 'foyer', 'lobby', 'living', 'family_living', 'dining')
# Rooms a store may open from, best first.
HOST_ROLES = ('kitchen', 'corridor', 'hall', 'entrance', 'foyer', 'lobby', 'living', 'family_living', 'dining')
CIRCULATION = ('corridor', 'hall', 'entrance', 'foyer', 'lobby')
# A room's contents placed at x, z from its north-west corner (acs_compiler.build_room).
PLACED = ('furniture', 'objects', 'points')
# Contents sized or laid out from the room's own box or edges: a room holding them is not moved.
LAID_OUT = ('racks', 'lanes', 'stations', 'docks')


def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def _rect(room):
    r = room.get('rect') if isinstance(room, dict) else None
    if isinstance(r, list) and len(r) == 4 and all(_num(v) for v in r) and r[2] > 0 and r[3] > 0:
        return [float(v) for v in r]
    return None


def _fmt(v):
    text = ('%.2f' % v).rstrip('0').rstrip('.')
    return '0' if text in ('-0', '') else text


def _name(room):
    name = room.get('name')
    return name.strip()[:60] if isinstance(name, str) and name.strip() else str(room.get('id'))


def _rooms(model, template):
    floor = (model.get('floors') or {}).get(template)
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    return rooms if isinstance(rooms, list) else []


def _levels(model):
    return [lv for lv in model.get('levels') or [] if isinstance(lv, dict)]


def _groups(model):
    """{template: [templates drawn from one layout]}: a stair variant changes with its source."""
    group = {}
    for level in _levels(model):
        source, template = level.get('stair_source_template'), level.get('template')
        if isinstance(source, str) and isinstance(template, str):
            members = group.setdefault(source, [source])
            if template not in members:
                members.append(template)
            group[template] = members
    return group


def _storeys(model, templates):
    return sorted(lv['index'] for lv in _levels(model) if lv.get('template') in templates
                  and lv.get('kind') != 'roof' and type(lv.get('index')) is int)


def _confirmed(model, requirements, brief):
    """(template, room id) of every room whose size the owner stated or a confirmed
    floor program fixes: their rectangles never change here."""
    import acs_brief_check as BC
    import acs_room_dimensions as RD
    out = set()
    try:
        rows = RD.size_rows(requirements, brief)
        for _, rooms in RD.size_targets(model, rows):
            out.update((t, r.get('id')) for t, r in rooms)
    except Exception:
        rows = []
    program = isinstance(model.get('meta'), dict) and model['meta'].get('acs_brief_program') is not None
    for template, floor in (model.get('floors') or {}).items():
        for room in floor.get('rooms') or [] if isinstance(floor, dict) else []:
            if not isinstance(room, dict):
                continue
            if program and room.get('role') not in CIRCULATION:
                out.add((template, room.get('id')))
            for row in rows:
                family = row.get('family')
                if BC.named_room(row) == room.get('id') or (
                        family in BC.FAMILIES and BC.in_family(room, family, row.get('master') is True)):
                    out.add((template, room.get('id')))
    return out


def _blocking(model, brief, requirements):
    """The review's blocking notes by code (acs_plan_review, the owner's review), or None."""
    from acs_plan_bridge import existing_geometry_verifier
    from acs_plan_review import PlanWorkspace
    try:
        ws = PlanWorkspace(existing_geometry_verifier)
        rev = ws.propose(model, brief=brief if isinstance(brief, str) and brief.strip() else 'مخطط',
                         requirements=requirements if isinstance(requirements, list) else [],
                         expected_head=None, note='فحص الفراغات')
        review = ws.review(rev.id)
    except Exception:
        return None
    return Counter(str(i.get('code')) for i in review.get('issues') or [] if isinstance(i, dict))


def _better(before, after):
    if after is None or after[VOID_CODE] >= before[VOID_CODE]:
        return False
    return all(n <= before[code] for code, n in after.items() if code != VOID_CODE)


def _voids(model):
    """[(template, box)] of rectangular interior voids, snapped to the rooms' edges."""
    from acs_plan_integrity import interior_voids
    out = []
    for item in interior_voids(model):
        ref, box = item.get('room_ref'), item.get('region_m')
        if not (isinstance(ref, list) and ref and isinstance(box, list) and len(box) == 4):
            continue
        rects = [r for r in (_rect(room) for room in _rooms(model, ref[0])) if r]
        xs = [v for r in rects for v in (r[0], r[0] + r[2])]
        zs = [v for r in rects for v in (r[1], r[1] + r[3])]

        def snap(value, values):
            best = min(values, key=lambda v: abs(v - value), default=value)
            return best if abs(best - value) <= SNAP else value
        x0, x1 = snap(box[0], xs), snap(box[0] + box[2], xs)
        z0, z1 = snap(box[1], zs), snap(box[1] + box[3], zs)
        if x1 - x0 <= EPS or z1 - z0 <= EPS:
            continue
        if abs((x1 - x0) * (z1 - z0) - float(item.get('area_m2') or 0)) > 0.02:
            continue        # not a rectangle: _shaped_voids
        out.append((ref[0], (x0, z0, x1 - x0, z1 - z0)))
    return out


def _shaped_voids(model):
    """[(template, bounding box, [cuts])] of the interior voids that are not rectangles:
    each cut is a list of rectangles that together cover the void exactly (by rows, then
    by columns, along the rooms' edges). A void whose uncovered floor inside its box
    does not add up to its area (another opening in the box) is left out."""
    from acs_plan_integrity import interior_voids
    out = []
    for item in interior_voids(model):
        ref, box = item.get('room_ref'), item.get('region_m')
        if not (isinstance(ref, list) and ref and isinstance(box, list) and len(box) == 4):
            continue
        area = float(item.get('area_m2') or 0)
        if abs(box[2] * box[3] - area) <= 0.02:
            continue                                # a rectangle: _voids
        rects = [r for r in (_rect(room) for room in _rooms(model, ref[0])) if r]
        x0, z0, x1, z1 = box[0], box[1], box[0] + box[2], box[1] + box[3]

        def lines(lo, hi, values):
            near = sorted({round(v, 6) for v in values if lo - SNAP <= v <= hi + SNAP})
            return [v for k, v in enumerate(near) if k == 0 or v - near[k - 1] > SNAP]
        xs = lines(x0, x1, [v for r in rects for v in (r[0], r[0] + r[2])])
        zs = lines(z0, z1, [v for r in rects for v in (r[1], r[1] + r[3])])
        if len(xs) < 2 or len(zs) < 2 or len(xs) * len(zs) > 400:
            continue
        cells = set()
        for i in range(len(xs) - 1):
            for j in range(len(zs) - 1):
                cx, cz = (xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
                if not any(r[0] < cx < r[0] + r[2] and r[1] < cz < r[1] + r[3] for r in rects):
                    cells.add((i, j))
        covered = sum((xs[i + 1] - xs[i]) * (zs[j + 1] - zs[j]) for i, j in cells)
        if not cells or abs(covered - area) > 0.02:
            continue
        cuts = []
        for rows in (True, False):
            cut = _strips(xs, zs, cells, rows)
            if cut and cut not in cuts:
                cuts.append(cut)
        out.append((ref[0], (xs[0], zs[0], round(xs[-1] - xs[0], 6), round(zs[-1] - zs[0], 6)), cuts))
    return out


def _strips(xs, zs, cells, rows):
    """The cells as rectangles: runs along x in each row merged down the rows (``rows``),
    or runs along z in each column merged across the columns."""
    a, b = (len(xs) - 1, len(zs) - 1) if rows else (len(zs) - 1, len(xs) - 1)
    cell = (lambda u, v: (u, v) in cells) if rows else (lambda u, v: (v, u) in cells)
    runs = []                                       # (u0, u1, v) half-open runs along u
    for v in range(b):
        u = 0
        while u < a:
            if not cell(u, v):
                u += 1
                continue
            start = u
            while u < a and cell(u, v):
                u += 1
            runs.append((start, u, v))
    open_, done = {}, []
    for u0, u1, v in runs:
        key = (u0, u1)
        if key in open_ and open_[key][1] == v:
            open_[key] = (open_[key][0], v + 1)
        else:
            if key in open_:
                done.append((u0, u1) + open_[key])
            open_[key] = (v, v + 1)
    done += [(u0, u1) + span for (u0, u1), span in open_.items()]
    boxes = []
    for u0, u1, v0, v1 in sorted(done, key=lambda t: (t[2], t[0])):
        x0, x1, z0, z1 = (xs[u0], xs[u1], zs[v0], zs[v1]) if rows else (xs[v0], xs[v1], zs[u0], zs[u1])
        boxes.append((x0, z0, round(x1 - x0, 6), round(z1 - z0, 6)))
    return sorted(boxes)


def _contact(rect, box):
    """(side of the void the room is on, lo, hi of the wall they share) or None."""
    x, z, w, d = rect
    bx, bz, bw, bd = box
    for side, line, other, axis in (('W', x + w, bx, 'z'), ('E', x, bx + bw, 'z'),
                                    ('N', z + d, bz, 'x'), ('S', z, bz + bd, 'x')):
        if abs(line - other) > EPS:
            continue
        lo, hi = (max(z, bz), min(z + d, bz + bd)) if axis == 'z' else (max(x, bx), min(x + w, bx + bw))
        if hi - lo > EPS:
            return side, lo, hi
    return None


def _movable(room, axis):
    """Every item placed from the room's corner (acs_compiler.build_room) has its
    own ``axis`` coordinate, and nothing is laid out from the room's own box."""
    if any(room.get(key) for key in LAID_OUT):
        return False
    for key in PLACED:
        items = room.get(key)
        if items is None:
            continue
        if not isinstance(items, list) or not all(isinstance(i, dict) and _num(i.get(axis)) for i in items):
            return False                            # an item centred by default would move
    return True


def _join(room, side, box, wall_t=RS.DEFAULT_WALL_T):
    """``room`` grown over the void on its ``side``, or None when the two are not one rectangle
    (or a bay or chamfer of the room cannot go with it: ``wall_t``, the thickness it takes)."""
    x, z, w, d = _rect(room)
    bx, bz, bw, bd = box
    if side in ('W', 'E') and (abs(z - bz) > EPS or abs(d - bd) > EPS):
        return None
    if side in ('N', 'S') and (abs(x - bx) > EPS or abs(w - bw) > EPS):
        return None
    shift = None
    if side == 'W':                                 # the room is west of the void: it grows east
        rect, drop = [x, z, w + bw, d], 'E'
    elif side == 'E':
        rect, drop, shift = [bx, z, w + bw, d], 'W', (('N', 'S'), bw)
    elif side == 'N':
        rect, drop = [x, z, w, d + bd], 'S'
    else:
        rect, drop, shift = [x, bz, w, d + bd], 'N', (('W', 'E'), bd)
    axis = 'x' if side == 'E' else 'z'
    if shift and not _movable(room, axis):
        return None                                 # contents drawn from its corner would move
    if RS.has_shape(room) and not _features_join(room, drop, wall_t):
        return None                                 # a bay or chamfer on the wall that goes
    grown = copy.deepcopy(room)
    grown['rect'] = [round(v, 6) for v in rect]
    if shift and RS.has_shape(room):
        # A bay on a side along the growth is measured from the corner that moved back.
        for bay in grown.get('bays') or []:
            if bay.get('edge') in shift[0]:
                bay['offset'] = round(bay['offset'] + shift[1], 6)
    if RS.has_shape(room) and RS.check_room(grown, wall_t):
        return None                                 # (a sound feature stays sound on a longer wall)
    if shift:
        # The corner moves back by the void's size: what is placed from it moves
        # forward as much, so it stays where it was drawn (review 64).
        for key in PLACED:
            for item in grown.get(key) or []:
                item[axis] = round(item[axis] + shift[1], 6)
    for key in ('doors', 'windows'):
        if not isinstance(room.get(key), list):
            continue
        kept = []
        for op in grown[key]:
            if isinstance(op, dict) and op.get('edge') == drop:
                continue                            # it opened onto the void, now inside the room
            if isinstance(op, dict) and shift and op.get('edge') in shift[0] and _num(op.get('offset')):
                op['offset'] = round(op['offset'] + shift[1], 6)
            kept.append(op)
        grown[key] = kept
    return grown


def _features_join(room, drop, wall_t):
    """True when the room's bays and chamfers are sound and none is on the wall
    ``drop`` that a join removes (a chamfer at either of its corners included)."""
    if RS.check_room(room, wall_t):
        return False
    if any(bay.get('edge') == drop for bay in room.get('bays') or []):
        return False
    return not any(drop in ch.get('corner') for ch in room.get('chamfers') or [])


def _bay_in(model_rooms, box):
    """True when a bay of one of ``model_rooms`` reaches into ``box`` (a void)."""
    void = {'rect': [float(v) for v in box]}
    return any(RS.has_shape(r) and RS.bay_overlap(r, void, EPS) > 0 for r in model_rooms if isinstance(r, dict))


def _taken(room, edge, keys=('doors', 'windows'), features=False):
    """(lo, hi) of the openings drawn on one edge of a room, in plan coordinates;
    with ``features``, also its bays' mouths and chamfers' legs there."""
    x, z, _, _ = _rect(room)
    origin = x if edge in ('N', 'S') else z
    out = [(origin + lo, origin + hi) for lo, hi in RS.feature_spans(room, edge)] \
        if features and RS.has_shape(room) else []
    for key in keys:
        for op in room.get(key) or []:
            if isinstance(op, dict) and op.get('edge') == edge and _num(op.get('offset')):
                width = op.get('width', op.get('w', 0.9))
                width = float(width) if _num(width) and width > 0 else 0.9
                out.append((origin + op['offset'] - width / 2, origin + op['offset'] + width / 2))
    return out


def _centre(host, edge, lo, hi):
    """A centre on the shared wall [lo, hi] for a new door clear of the host's openings there."""
    first, last = lo + CORNER + DOOR_W / 2, hi - CORNER - DOOR_W / 2
    if last < first - EPS:
        return None
    taken = _taken(host, edge, features=True)
    mid = (lo + hi) / 2
    tries = [mid] + [mid + sign * 0.05 * k for k in range(1, 200) for sign in (1, -1)]
    for c in tries:
        if first - EPS <= c <= last + EPS and all(
                c + DOOR_W / 2 + CLEAR <= a + EPS or c - DOOR_W / 2 - CLEAR >= b - EPS for a, b in taken):
            return round(c, 6)
    return None


def _ids(model):
    return {op.get('id') for floor in (model.get('floors') or {}).values() if isinstance(floor, dict)
            for room in floor.get('rooms') or [] if isinstance(room, dict)
            for key in ('doors', 'windows') for op in room.get(key) or [] if isinstance(op, dict)}


def _unique(base, used):
    out, n = base, 2
    while out in used:
        out, n = base + '_' + str(n), n + 1
    used.add(out)
    return out


def _door(door_id, edge, offset):
    return {'id': door_id, 'edge': edge, 'width': DOOR_W, 'height': DOOR_H, 'offset': round(offset, 6),
            'material': 'wood'}


def _apply_join(model, members, room_id, side, box):
    for template in members:
        rooms = _rooms(model, template)
        k = next((i for i, r in enumerate(rooms) if isinstance(r, dict) and r.get('id') == room_id), None)
        grown = _join(rooms[k], side, box, RS.wall_t_of(model, rooms[k])) \
            if k is not None and _rect(rooms[k]) else None
        if grown is None or _bay_in(rooms, box):
            return False
        rooms[k] = grown
    return True


def _apply_store(model, members, host_id, side, lo, hi, box, store_id, name):
    used = _ids(model)
    edge = OPPOSITE[side]                           # the host's wall toward the store
    for template in members:
        rooms = _rooms(model, template)
        host = next((r for r in rooms if isinstance(r, dict) and r.get('id') == host_id), None)
        if host is None or any(isinstance(r, dict) and r.get('id') == store_id for r in rooms):
            return False
        if _bay_in(rooms, box):
            return False                            # a bay reaches into the void: it is not empty floor
        centre = _centre(host, edge, lo, hi)
        if centre is None:
            return False
        hx, hz, _, _ = _rect(host)
        bx, bz, _, _ = box
        along_host, along_store = (hx, bx) if edge in ('N', 'S') else (hz, bz)
        host.setdefault('doors', []).append(_door(_unique('d_' + host_id + '_to_store', used), edge,
                                                  centre - along_host))
        store = {'id': store_id, 'name': name, 'role': STORE_ROLE}
        if isinstance(host.get('unit_id'), str) and host['unit_id'].strip():
            store['unit_id'] = host['unit_id']
        store.update({'rect': [round(v, 6) for v in box], 'walls': 'all',
                      'doors': [_door(_unique('d_' + store_id, used), side, centre - along_store)], 'windows': []})
        rooms.append(store)
    return True


def _remap(model, members):
    """Stair variants keep their source's room list (acs_stairs.template_scope_aliases)."""
    for level in _levels(model):
        record = level.get('stair_template_instance')
        if level.get('template') in members and isinstance(record, dict):
            source = level.get('stair_source_template')
            record['room_mapping'] = [{'id': r.get('id'), 'role': r.get('role')}
                                      for r in _rooms(model, source) if isinstance(r, dict)]
    from acs_stairs import template_scope_aliases
    try:
        template_scope_aliases(model)
    except ValueError:
        return False
    return True


def _near(model, template, box):
    """[(room, (side, lo, hi))] of the rooms that share a wall with the void."""
    out = []
    for room in _rooms(model, template):
        rect = _rect(room)
        contact = _contact(rect, box) if rect else None
        if contact:
            out.append((room, contact))
    return out


def _opening_onto(room, contact, key):
    """True when one of the room's ``key`` ('doors' or 'windows') opens onto the void."""
    side, lo, hi = contact
    return any(a < hi - EPS and b > lo + EPS for a, b in _taken(room, OPPOSITE[side], (key,)))


def opened_by(model, template, box):
    """{'windows': [room], 'doors': [room]}: the neighbours whose windows or doors open
    onto the void ``box`` of ``template``."""
    near = _near(model, template, box)
    return {key: [room for room, c in near if _opening_onto(room, c, key)] for key in ('windows', 'doors')}


def _candidates(model, template, box, confirmed, locked):
    """[(kind, room, side, lo, hi)] for one void: joins first, then stores, best first.
    A void a window or door opens onto is never a store; one a window opens onto is
    never joined (either would close the opening): it becomes a court («منور»)."""
    near = _near(model, template, box)
    opened = opened_by(model, template, box)
    joins = sorted(((room, c) for room, c in near if room.get('role') in JOIN_ROLES
                    and (template, room.get('id')) not in confirmed and (template, room.get('id')) not in locked),
                   key=lambda item: JOIN_ROLES.index(item[0].get('role')))
    if opened['windows'] or opened['doors']:
        court = [('court', (opened['windows'] or opened['doors'])[0], None, None, None)]
        return ([] if opened['windows'] else [('join', room) + c for room, c in joins]) + court
    hosts = sorted(((room, c) for room, c in near if room.get('role') in HOST_ROLES
                    and (template, room.get('id')) not in locked),
                   key=lambda item: HOST_ROLES.index(item[0].get('role')))
    return [('join', room) + c for room, c in joins] + [('store', room) + c for room, c in hosts]


def _apply_court(model, members, box, court_id):
    """The void named «منور», open to the sky, on every storey drawn from its layout."""
    for template in members:
        rooms = _rooms(model, template)
        if any(isinstance(r, dict) and r.get('id') == court_id for r in rooms):
            return False
        rooms.append({'id': court_id, 'name': COURT_NAME, 'role': COURT_ROLE,
                      'rect': [round(v, 6) for v in box], 'doors': [], 'windows': []})
    return True


def _opened_names(model, template, box):
    """«المطبخ» و«حمام الغرفة الرئيسية»: the rooms whose windows (else doors) open onto
    the void, each name once."""
    opened = opened_by(model, template, box)
    names = []
    for room in opened['windows'] or opened['doors']:
        if _name(room) not in names:
            names.append(_name(room))
    return ' و'.join('«' + n + '»' for n in names[:4])


def close_voids(model, requirements=None, brief='', *, locked=(), disclose=True):
    """(model, notes): ``model`` with its interior voids joined to a neighbour or
    made stores (one that is not a rectangle piece by piece, _close_shaped), and one
    owner note per change. The model given is
    never changed; with nothing to close it is returned as it is, with no notes.
    ``disclose`` writes the notes in meta.assumptions too (a new generation)."""
    if not isinstance(model, dict) or not isinstance(model.get('floors'), dict):
        return model, []
    try:
        if not _voids(model) and not _shaped_voids(model):
            return model, []
    except Exception:
        return model, []
    requirements = requirements if isinstance(requirements, list) else []
    locked = {tuple(ref) for ref in locked or () if isinstance(ref, (list, tuple)) and len(ref) == 2}
    base = _blocking(model, brief, requirements)
    if base is None:
        return model, []
    confirmed = _confirmed(model, requirements, brief)
    groups = _groups(model)
    current, notes, tried = model, [], set()
    for _ in range(MAX_STEPS):
        pending = [(t, b) for t, b in _voids(current) if (t, tuple(round(v, 4) for v in b)) not in tried]
        if not pending:
            break
        template, box = pending[0]
        tried.add((template, tuple(round(v, 4) for v in box)))
        members = groups.get(template, [template])
        for kind, room, side, lo, hi in _candidates(current, template, box, confirmed, locked):
            if kind != 'court' and any((t, room.get('id')) in locked for t in members):
                continue
            candidate = copy.deepcopy(current)
            if kind == 'court':
                opened = opened_by(current, template, box)
                taken = {r.get('id') for t in members for r in _rooms(candidate, t) if isinstance(r, dict)}
                done = _apply_court(candidate, members, box, _unique(template + '_light_well', set(taken)))
                note = ('سُمّي فراغ داخلي ' + _fmt(box[2]) + ' × ' + _fmt(box[3]) + ' م في '
                        + _floors(candidate, members) + ' «' + COURT_NAME + '» مفتوحًا للسماء، لأن '
                        + ('نوافذ ' if opened['windows'] else 'أبواب ') + _opened_names(current, template, box)
                        + (' تطل عليه؛ فلم يُجعل مخزنًا ولم يُضم إلى غرفة حتى لا تُسد.' if opened['windows']
                           else ' تفتح عليه؛ فلم يُجعل مخزنًا حتى لا تُسد.')
                        + ' لم يتغير مقاس أي غرفة.')
            elif kind == 'join':
                done = _apply_join(candidate, members, room.get('id'), side, box)
                grown = next((r for r in _rooms(candidate, template) if r.get('id') == room.get('id')), None)
                note = ('ضُمّ فراغ داخلي ' + _fmt(box[2]) + ' × ' + _fmt(box[3]) + ' م لم تغطّه أي غرفة في '
                        + _floors(candidate, members) + ' إلى «' + _name(room) + '»'
                        + (' فصار ' + _fmt(_rect(grown)[2]) + ' × ' + _fmt(_rect(grown)[3]) + ' م' if grown else '')
                        + '؛ لم يتغير مقاس غرفة ذكرتَ مقاسها.')
            else:
                rooms = _rooms(candidate, template)
                taken = {r.get('id') for t in members for r in _rooms(candidate, t) if isinstance(r, dict)}
                store_id = _unique(str(room.get('id')) + '_store', set(taken))
                name = KITCHEN_STORE_NAME if room.get('role') == 'kitchen' else STORE_NAME
                numbers = flat_numbers(rooms)
                if room.get('unit_id') in numbers:
                    name = flat_name(name, numbers[room['unit_id']])
                done = _apply_store(candidate, members, room.get('id'), side, lo, hi, box, store_id, name)
                note = ('أُضيف «' + name + '» ' + _fmt(box[2]) + ' × ' + _fmt(box[3]) + ' م في '
                        + _floors(candidate, members) + ' مكان فراغ داخلي لم تغطّه أي غرفة، وبابه من «'
                        + _name(room) + '»؛ لم يتغير مقاس أي غرفة.')
            if not done or (len(members) > 1 and not _remap(candidate, members)):
                continue
            after = _blocking(candidate, brief, requirements)
            if _better(base, after):
                current, base = candidate, after
                notes.append(note)
                break
    current, base = _close_shaped(current, base, brief, requirements, confirmed, locked, groups, notes)
    if not notes:
        return model, []
    if disclose:
        meta = current.setdefault('meta', {})
        if isinstance(meta, dict) and isinstance(meta.setdefault('assumptions', []), list):
            meta['assumptions'].extend(notes)
    return current, notes


def _place_cut(model, template, members, cut, confirmed, locked):
    """(candidate, parts) with every piece of one cut of a void closed, each joined to a
    neighbour where one makes a rectangle with it, else made a store; or None when a
    piece has neither. ``parts``: (kind, room, piece, store name or None)."""
    candidate, parts = copy.deepcopy(model), []
    for piece in cut:
        for kind, room, side, lo, hi in _candidates(candidate, template, piece, confirmed, locked):
            if kind == 'court' or any((t, room.get('id')) in locked for t in members):
                continue
            trial, name = copy.deepcopy(candidate), None
            if kind == 'join':
                done = _apply_join(trial, members, room.get('id'), side, piece)
            else:
                rooms = _rooms(trial, template)
                taken = {r.get('id') for t in members for r in _rooms(trial, t) if isinstance(r, dict)}
                name = KITCHEN_STORE_NAME if room.get('role') == 'kitchen' else STORE_NAME
                numbers = flat_numbers(rooms)
                if room.get('unit_id') in numbers:
                    name = flat_name(name, numbers[room['unit_id']])
                done = _apply_store(trial, members, room.get('id'), side, lo, hi, piece,
                                    _unique(str(room.get('id')) + '_store', set(taken)), name)
            if done:
                candidate = trial
                parts.append((kind, room, piece, name))
                break
        else:
            return None
    return candidate, parts


def _shaped_note(model, template, members, parts):
    """The owner's words for a void that was not a rectangle, closed piece by piece."""
    area = sum(piece[2] * piece[3] for _, _, piece, _ in parts)
    said = []
    for kind, room, piece, name in parts:
        size = _fmt(piece[2]) + ' × ' + _fmt(piece[3]) + ' م'
        if kind == 'join':
            grown = next((r for r in _rooms(model, template) if r.get('id') == room.get('id')), None)
            said.append(size + ' ضُمّ إلى «' + _name(room) + '»'
                        + (' فصار ' + _fmt(_rect(grown)[2]) + ' × ' + _fmt(_rect(grown)[3]) + ' م' if grown else ''))
        else:
            said.append(size + ' صار «' + name + '» بابه من «' + _name(room) + '»')
    return ('فراغ داخلي غير مستطيل مساحته ' + _fmt(area) + ' م² لم تغطّه أي غرفة في ' + _floors(model, members)
            + ' قُسّم على حواف الغرف: ' + '، و'.join(said) + '؛ لم يتغير مقاس غرفة ذكرتَ مقاسها.')


def _close_shaped(current, base, brief, requirements, confirmed, locked, groups, notes):
    """close_voids' second pass: the voids that are not rectangles (FB-13, D1-27), each
    closed in one change, the cut with the fewest stores first. Appends to ``notes``;
    returns (model, blocking counts) after the changes kept."""
    tried = set()
    for _ in range(MAX_STEPS):
        try:
            pending = [v for v in _shaped_voids(current) if (v[0], tuple(round(x, 4) for x in v[1])) not in tried]
        except Exception:
            break
        if not pending:
            break
        template, box, cuts = pending[0]
        tried.add((template, tuple(round(x, 4) for x in box)))
        members = groups.get(template, [template])
        if any(o['windows'] or o['doors'] for cut in cuts for o in (opened_by(current, template, p) for p in cut)):
            continue                                # an opening onto it: left to the owner
        plans = [p for p in (_place_cut(current, template, members, cut, confirmed, locked) for cut in cuts) if p]
        plans.sort(key=lambda plan: (sum(kind == 'store' for kind, *_ in plan[1]), len(plan[1])))
        for candidate, parts in plans:
            if len(members) > 1 and not _remap(candidate, members):
                continue
            after = _blocking(candidate, brief, requirements)
            if _better(base, after):
                current, base = candidate, after
                notes.append(_shaped_note(candidate, template, members, parts))
                break
    return current, base


def _floors(model, members):
    from acs_storey_names import floors_text
    return floors_text(_storeys(model, members), model) or 'المخطط'
