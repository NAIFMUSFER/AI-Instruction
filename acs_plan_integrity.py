"""What a plan edit must not break, measured from the plan alone.

Live QA 2026-11-29 (E-5, E-9): a chat edit that deepened a warehouse loading
area cut the cold store back across its whole width, left 28.6 m2 inside the
building that no room covered and narrowed the cold store's forklift door from
3.0 m to 1.4 m; the room-size editor saved a shrunk clinic room with its window
outside the wall, and accepted sizes that left empty gaps. The topology review
stayed PASS. This module finds those defects:

* ``interior_voids``   floor enclosed by rooms that no room, declared courtyard
                       or site feature covers, and that no site surface or
                       open-air room joins to the open plot (not in a warehouse, whose open
                       floor between zones is circulation by convention, see
                       the F-51 note in acs_validate);
* ``edit_findings``    against the parent revision: floor a room gave up that no
                       room took, inside the building (a hole, or a strip whose
                       opening to the outside is narrower than half its depth),
                       and a warehouse vehicle door an edit narrowed below
                       ``warehouse_planning.VEHICLE_DOOR_MIN_W``;
* ``door_gaps``        a door that opens onto a strip between two rooms too
                       narrow to be floor (owner's phone 2026-12-08);
* ``room_edit``        the room-size editor's preflight: an opening the new
                       size would leave outside its wall (a window slides back
                       inside when the wall still holds it, stated in the
                       version note), an overlap, a room outside the site, a
                       bay or chamfer the new size breaks, or a gap is refused
                       with the sizes that work.

No provider call, no network, stdlib only: the ``python -S`` review gate imports
it through acs_plan_review. Owner-facing messages are plain Arabic.
"""
from __future__ import annotations

import bisect
import itertools
import json
import math
from functools import lru_cache

import acs_room_shape as RS
from acs_geometry_contract import stair_room

VOID_MIN_M2 = 1.0         # stated tolerance: a smaller uncovered piece is drawing slack
VOID_MIN_WIDTH_M = 0.5    # (acs_residential_access.PASSAGE_MIN_M) a strip narrower than this is a wall, a chase or drawing slack, not floor
SLOT_DEPTH_RATIO = 2.0    # an empty strip whose opening to the outside is narrower than
                          # half its depth is inside the building, not a facade recess
OPENING_TOL_M = 0.05      # acs_validate's tolerance for an opening at its wall's end
LINEAGE_SHARE = 0.3       # an edit keeps at least this share of its parent's rooms exactly
MAX_CELLS = 400_000       # larger plans are not gridded (the review stays as before)
EPS = 1e-6

VOID_CODE = 'PLAN_INTERIOR_VOID'
GAP_CODE = 'EDIT_LEFT_GAP'
DOOR_CODE = 'EDIT_VEHICLE_DOOR_NARROWED'
REFUSED_CODE = 'ROOM_EDIT_REFUSED'
DOOR_GAP_CODE = 'DOOR_OPENS_ONTO_GAP'

# Warehouse spaces forklifts and pallet trucks drive through. A door that was a
# vehicle door by its width counts whatever its rooms are called.
VEHICLE_ROLES = frozenset({
    'storage', 'cold_storage', 'cold_store', 'cold_room', 'freezer', 'chiller', 'receiving',
    'shipping', 'staging', 'loading', 'dock', 'crossdock', 'dispatch', 'inbound', 'outbound',
    'picking', 'sorting', 'packing', 'returns', 'qc', 'circulation', 'expansion', 'anteroom',
    'ante_room', 'buffer', 'marshalling', 'charging',
})
_SIDE_AR = {'N': 'الشمالي', 'S': 'الجنوبي', 'E': 'الشرقي', 'W': 'الغربي'}
_OUT = {'N': (0.0, -1.0), 'S': (0.0, 1.0), 'W': (-1.0, 0.0), 'E': (1.0, 0.0)}


# ── small helpers ───────────────────────────────────────────────────────────
def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def _rect(value):
    if isinstance(value, list) and len(value) == 4 and all(_num(v) for v in value) and value[2] > 0 and value[3] > 0:
        return tuple(float(v) for v in value)
    return None


def _fmt(v):
    text = ('%.2f' % v).rstrip('0').rstrip('.')
    return '0' if text in ('-0', '') else text


def _name(room):
    name = room.get('name') if isinstance(room, dict) else None
    return name.strip()[:60] if isinstance(name, str) and name.strip() else str((room or {}).get('id'))


def _rooms(model, template):
    floor = (model.get('floors') or {}).get(template)
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    return [r for r in rooms if isinstance(r, dict) and _rect(r.get('rect'))] if isinstance(rooms, list) else []


def _levels(model):
    levels = model.get('levels')
    return [lv for lv in levels if isinstance(lv, dict)] if isinstance(levels, list) else []


def _occupied_templates(model):
    """Templates used by an occupied (not roof) level, in level order, with their indices."""
    out = {}
    for level in sorted(_levels(model), key=lambda lv: lv.get('index') if type(lv.get('index')) is int else 0):
        template = level.get('template')
        if level.get('kind') == 'roof' or not isinstance(template, str) or template not in (model.get('floors') or {}):
            continue
        out.setdefault(template, []).append(level.get('index') if type(level.get('index')) is int else 0)
    return out


def _where(indices, model):
    """« في الدور الأول»: the storey list's own words (launch test round 4, L4-2: «الدور 1»)."""
    from acs_storey_names import floors_text
    return ' في ' + floors_text(indices, model) if indices else ''


def _industrial(model):
    from warehouse_planning import is_warehouse
    return is_warehouse(model)


def _declared_open(model, template=None):
    """Rectangles the model declares as open on purpose on ``template``'s floor: an
    open-to-sky courtyard (meta.acs_apartment.courtyard, as acs_arch reads it), open
    through every storey, and site features (gardens, pools, paths) drawn in plot
    coordinates. Those lie on the ground: a storey above looks onto one only where
    no room of a storey between covers it, and a basement never does (review 63: a
    garden under a roofed ground floor hid a hole upstairs)."""
    out = []
    meta = model.get('meta') if isinstance(model.get('meta'), dict) else {}
    apartment = meta.get('acs_apartment') if isinstance(meta.get('acs_apartment'), dict) else {}
    court = apartment.get('courtyard') if isinstance(apartment.get('courtyard'), dict) else {}
    for key in ('rect_m', 'footprint_void_m'):
        r = court.get(key)
        if isinstance(r, (list, tuple)) and _rect(list(r)):
            out.append(_rect(list(r)))
    site = model.get('site') if isinstance(model.get('site'), dict) else {}
    ground = []
    for key in ('garden', 'paths', 'features'):
        items = site.get(key)
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict) and _rect(item.get('rect')):
                ground.append(_rect(item['rect']))
    return out + (_open_from(model, template, ground) if ground and template is not None else ground)


def _open_from(model, template, ground):
    """The parts of the ground's open surfaces ``template``'s storeys look down onto."""
    storeys = _occupied_templates(model)
    mine = storeys.get(template)
    above = [i for indices in storeys.values() for i in indices if i >= 0]
    if not mine or not above:
        return ground
    bottom, top = min(above), max(mine)
    if top < bottom:
        return []
    cover = []
    for other, indices in storeys.items():
        if other != template and any(bottom <= i < top for i in indices):
            rooms = _rooms(model, other)
            airy = _airy_rooms(rooms)
            cover += [_rect(r['rect']) for k, r in enumerate(rooms) if k not in airy]
    for cut in cover:
        ground = [piece for r in ground for piece in _minus(r, cut)]
        if len(ground) > 256:
            return []
    return ground


def _minus(r, cut):
    """``r`` less ``cut``: up to four rectangles."""
    x0, z0, x1, z1 = r[0], r[1], r[0] + r[2], r[1] + r[3]
    cx0, cz0 = max(x0, cut[0]), max(z0, cut[1])
    cx1, cz1 = min(x1, cut[0] + cut[2]), min(z1, cut[1] + cut[3])
    if cx1 - cx0 <= EPS or cz1 - cz0 <= EPS:
        return [r]
    pieces = [(x0, z0, cx0 - x0, z1 - z0), (cx1, z0, x1 - cx1, z1 - z0),
              (cx0, z0, cx1 - cx0, cz0 - z0), (cx0, cz1, cx1 - cx0, z1 - cz1)]
    return [p for p in pieces if p[2] > EPS and p[3] > EPS]


# ── the cell grid ───────────────────────────────────────────────────────────
def _key(v):
    return round(v, 4)


class _Grid:
    """Cells between every rectangle edge inside a bounding box.

    ``owner[i][j]`` is the index of the first room covering a cell, -2 for a
    declared open area, -1 for nothing."""

    def __init__(self, box, rects):
        x0, z0, w, d = box
        x1, z1 = x0 + w, z0 + d
        xs, zs = {_key(x0), _key(x1)}, {_key(z0), _key(z1)}
        for r in rects:
            for v in (r[0], r[0] + r[2]):
                if x0 < v < x1:
                    xs.add(_key(v))
            for v in (r[1], r[1] + r[3]):
                if z0 < v < z1:
                    zs.add(_key(v))
        self.xs, self.zs = sorted(xs), sorted(zs)
        self.nx, self.nz = len(self.xs) - 1, len(self.zs) - 1
        self.ok = 0 < self.nx * self.nz <= MAX_CELLS

    def span(self, r):
        lo_x, hi_x = max(r[0], self.xs[0]), min(r[0] + r[2], self.xs[-1])
        lo_z, hi_z = max(r[1], self.zs[0]), min(r[1] + r[3], self.zs[-1])
        if hi_x - lo_x <= EPS or hi_z - lo_z <= EPS:
            return None
        return (bisect.bisect_left(self.xs, _key(lo_x) - 1e-9), bisect.bisect_left(self.xs, _key(hi_x) - 1e-9),
                bisect.bisect_left(self.zs, _key(lo_z) - 1e-9), bisect.bisect_left(self.zs, _key(hi_z) - 1e-9))

    def layer(self, rects, fill=None):
        """owner grid: the index of the first rectangle covering each cell (or ``fill``)."""
        grid = [[-1] * self.nz for _ in range(self.nx)]
        for k, r in enumerate(rects):
            s = self.span(r)
            if s is None:
                continue
            value = k if fill is None else fill
            for i in range(s[0], s[1]):
                row = grid[i]
                for j in range(s[2], s[3]):
                    if row[j] == -1:
                        row[j] = value
        return grid

    def components(self, empty):
        """Connected regions of cells where ``empty(i, j)``."""
        seen = [[False] * self.nz for _ in range(self.nx)]
        out = []
        for i in range(self.nx):
            for j in range(self.nz):
                if seen[i][j] or not empty(i, j):
                    continue
                seen[i][j] = True
                stack, cells = [(i, j)], []
                while stack:
                    a, b = stack.pop()
                    cells.append((a, b))
                    for p, q in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                        if 0 <= p < self.nx and 0 <= q < self.nz and not seen[p][q] and empty(p, q):
                            seen[p][q] = True
                            stack.append((p, q))
                out.append(cells)
        return out

    def measure(self, cells):
        xs, zs = self.xs, self.zs
        area = exposure = 0.0
        x_lo = z_lo = math.inf
        x_hi = z_hi = -math.inf
        for i, j in cells:
            dx, dz = xs[i + 1] - xs[i], zs[j + 1] - zs[j]
            area += dx * dz
            if i == 0:
                exposure += dz
            if i == self.nx - 1:
                exposure += dz
            if j == 0:
                exposure += dx
            if j == self.nz - 1:
                exposure += dx
            x_lo, x_hi = min(x_lo, xs[i]), max(x_hi, xs[i + 1])
            z_lo, z_hi = min(z_lo, zs[j]), max(z_hi, zs[j + 1])
        return {'area': area, 'exposure': exposure, 'box': (x_lo, z_lo, x_hi - x_lo, z_hi - z_lo)}

    def neighbours(self, cells, owner):
        found = []
        inside = set(cells)
        for a, b in cells:
            for p, q in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if 0 <= p < self.nx and 0 <= q < self.nz and (p, q) not in inside and owner[p][q] >= 0:
                    if owner[p][q] not in found:
                        found.append(owner[p][q])
        return found


def _box(rects):
    x0 = min(r[0] for r in rects)
    z0 = min(r[1] for r in rects)
    return (x0, z0, max(r[0] + r[2] for r in rects) - x0, max(r[1] + r[3] for r in rects) - z0)


def _airy_rooms(rooms):
    """Indices of the rooms open to the sky (a terrace, a balcony, an open court)."""
    from acs_geometry_contract import open_air
    return {k for k, room in enumerate(rooms) if open_air(room)}


def _touches_open_air(grid, cells, open_, owner, airy):
    """True when an empty region borders a site surface (garden, path, deck,
    paving, pool, a declared courtyard) or an open-air room: it is joined to the
    open plot, so it is outside, not a hole in the building. Live 2026-11-30: the
    owner's villa could not be approved for a 5.67 m² yard pocket between his
    garden, the side path, the garden door step and the dining room, because only
    the rooms' bounding box was taken as the way out."""
    inside = set(cells)
    for a, b in cells:
        for p, q in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
            # An open surface under a room of this storey is no way out (review 63).
            if 0 <= p < grid.nx and 0 <= q < grid.nz and (p, q) not in inside \
                    and ((open_[p][q] == -2 and owner[p][q] == -1) or owner[p][q] in airy):
                return True
    return False


def _inside_building(info):
    """A hole, or an empty strip whose opening to the outside is narrower than half its depth."""
    return info['exposure'] <= EPS or info['area'] >= SLOT_DEPTH_RATIO * info['exposure'] ** 2


def _wide_enough(area, box):
    return area >= VOID_MIN_M2 - EPS and area / max(box[2], box[3], EPS) >= VOID_MIN_WIDTH_M - EPS


def _near(names):
    if not names:
        return ''
    if len(names) == 1:
        return ' بجوار «' + names[0] + '»'
    return ' بين ' + ' و'.join('«' + n + '»' for n in names[:3])


def _region(info):
    return [round(v, 3) for v in info['box']]


def _void_text(info, names):
    x, z, w, d = info['box']
    return ('فراغ داخل المبنى مساحته ' + _fmt(info['area']) + ' م² (نحو ' + _fmt(w) + ' × ' + _fmt(d)
            + ' م) لا تغطيه أي غرفة' + _near(names) + ' (x من ' + _fmt(x) + ' إلى ' + _fmt(x + w)
            + ' م، وz من ' + _fmt(z) + ' إلى ' + _fmt(z + d) + ' م)')


# ── whole-plan check ────────────────────────────────────────────────────────
def interior_voids(model):
    """Floor enclosed by rooms that nothing covers, per occupied template."""
    if not isinstance(model, dict) or _industrial(model):
        return []
    out = []
    for template, indices in _occupied_templates(model).items():
        rooms = _rooms(model, template)
        rects = [_rect(r['rect']) for r in rooms]
        if len(rects) < 3:
            continue
        declared = _declared_open(model, template)
        grid = _Grid(_box(rects), rects + declared)
        if not grid.ok:
            continue
        owner = grid.layer(rects)
        open_ = grid.layer(declared, fill=-2)
        airy = _airy_rooms(rooms)
        for cells in grid.components(lambda i, j: owner[i][j] == -1 and open_[i][j] == -1):
            info = grid.measure(cells)
            if info['exposure'] > EPS or not _wide_enough(info['area'], info['box']):
                continue
            if _touches_open_air(grid, cells, open_, owner, airy):
                continue
            near = [rooms[k] for k in grid.neighbours(cells, owner)]
            names = [_name(r) for r in near]
            ref = near[0] if near else rooms[0]
            out.append({'code': VOID_CODE, 'severity': 'error', 'room_ref': [template, ref.get('id')],
                        'message': '[' + template + '/' + str(ref.get('id')) + '] ' + _void_text(info, names)
                        + _where(indices, model) + '. أعطِ هذه المساحة لغرفة مجاورة، أو اجعلها فراغًا مسمّى '
                        '(ممر أو فناء أو منور) حتى تُرسم وتُحسب.',
                        'area_m2': round(info['area'], 2), 'region_m': _region(info)})
            if len(out) >= 16:
                return out
    return out


# ── against the parent revision ─────────────────────────────────────────────
def _lineage(parent_rooms, rooms):
    """True when ``rooms`` is an edit of ``parent_rooms`` (not a new option):
    some of the parent's rooms stay exactly where they were."""
    before = {r.get('id'): _rect(r['rect']) for r in parent_rooms}
    kept = sum(1 for r in rooms if r.get('id') in before and before[r['id']] == _rect(r['rect']))
    return bool(parent_rooms) and kept >= 1 and kept >= LINEAGE_SHARE * len(parent_rooms)


def _gaps(parent_rooms, rooms, declared):
    """Regions an edit emptied inside the building: [(info, cells, grid, owner, given_up_rooms)]."""
    rects = [_rect(r['rect']) for r in rooms]
    if not rects:
        return []
    by_id = {r.get('id'): _rect(r['rect']) for r in rooms}
    # Area a room gave up: its old rectangle while it still stands, resized or
    # moved in place. A new option redraws rooms; it is not measured here.
    given = [(r, _rect(r['rect'])) for r in parent_rooms
             if r.get('id') in by_id and by_id[r['id']] != _rect(r['rect'])
             and _overlap(by_id[r['id']], _rect(r['rect'])) > EPS]
    if not given:
        return []
    grid = _Grid(_box(rects), rects + declared + [g for _, g in given])
    if not grid.ok:
        return []
    owner = grid.layer(rects)
    open_ = grid.layer(declared, fill=-2)
    freed = grid.layer([g for _, g in given])
    airy = _airy_rooms(rooms)
    out = []
    for cells in grid.components(lambda i, j: owner[i][j] == -1 and open_[i][j] == -1):
        mine = [(i, j) for i, j in cells if freed[i][j] >= 0]
        if not mine or _touches_open_air(grid, cells, open_, owner, airy):
            continue
        part = grid.measure(mine)
        if not _wide_enough(part['area'], part['box']):
            continue
        info = grid.measure(cells)
        if not _inside_building(info):
            continue
        rooms_given = []
        for i, j in mine:
            r = given[freed[i][j]][0]
            if r not in rooms_given:
                rooms_given.append(r)
        out.append((info, cells, grid, owner, rooms_given))
    return out


def _overlap(a, b):
    return max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))


def _width(opening):
    v = opening.get('width', opening.get('w')) if isinstance(opening, dict) else None
    return float(v) if _num(v) and v > 0 else None


def _across(rooms, room, door):
    """The room on the other side of a door, or None (the exterior)."""
    r = _rect(room['rect'])
    off = door.get('offset')
    if r is None or not _num(off) or door.get('edge') not in _OUT:
        return None
    x, z, w, d = r
    point = {'N': (x + off, z), 'S': (x + off, z + d), 'W': (x, z + off), 'E': (x + w, z + off)}[door['edge']]
    dx, dz = _OUT[door['edge']]
    px, pz = point[0] + dx * 0.05, point[1] + dz * 0.05
    for other in rooms:
        if other is room:
            continue
        o = _rect(other['rect'])
        if o and o[0] - EPS <= px <= o[0] + o[2] + EPS and o[1] - EPS <= pz <= o[1] + o[3] + EPS:
            return other
    return None


def _shared_wall(a, b):
    ra, rb = _rect(a['rect']), _rect(b['rect'])
    if not ra or not rb:
        return 0.0
    ax, az, aw, ad = ra
    bx, bz, bw, bd = rb
    if abs(ax + aw - bx) <= 0.05 or abs(bx + bw - ax) <= 0.05:
        return max(0.0, min(az + ad, bz + bd) - max(az, bz))
    if abs(az + ad - bz) <= 0.05 or abs(bz + bd - az) <= 0.05:
        return max(0.0, min(ax + aw, bx + bw) - max(ax, bx))
    return 0.0


def _role(room):
    return str((room or {}).get('role') or '').strip().lower()


def _narrowed_doors(template, where, parent_rooms, rooms):
    from warehouse_planning import VEHICLE_DOOR_MIN_W as MIN
    before = {r.get('id'): r for r in parent_rooms}
    out, seen = [], set()
    for room in rooms:
        old_room = before.get(room.get('id'))
        if old_room is None:
            continue
        old_doors = [d for d in old_room.get('doors') or [] if isinstance(d, dict)]
        for door in room.get('doors') or []:
            if not isinstance(door, dict):
                continue
            new_w = _width(door)
            match = [d for d in old_doors if isinstance(door.get('id'), str) and d.get('id') == door['id']]
            if not match and not isinstance(door.get('id'), str):
                same_edge = [d for d in old_doors if d.get('edge') == door.get('edge')]
                match = same_edge if len(same_edge) == 1 else []
            old_w = _width(match[0]) if match else None
            if new_w is None or old_w is None or new_w >= old_w - 0.01 or new_w >= MIN - 0.01:
                continue
            other = _across(rooms, room, door)
            vehicle = old_w >= MIN - 0.01 or (_role(room) in VEHICLE_ROLES and _role(other) in VEHICLE_ROLES)
            if not vehicle:
                continue
            pair = tuple(sorted([str(room.get('id')), str((other or {}).get('id'))]))
            if pair in seen:
                continue
            seen.add(pair)
            between = ('بين «' + _name(room) + '» و«' + _name(other) + '»') if other else ('الخارجي في «' + _name(room) + '»')
            text = ('[' + template + '/' + str(room.get('id')) + '] الباب ' + between + ' ضاق في هذا التعديل من '
                    + _fmt(old_w) + ' م إلى ' + _fmt(new_w) + ' م' + where + '، وهو ممر للرافعات؛ أقل عرض '
                    'لباب تمر منه الرافعات في هذا المستودع ' + _fmt(MIN) + ' م. أعِد عرضه إلى ' + _fmt(MIN) + ' م على الأقل')
            wall = _shared_wall(room, other) if other else None
            if wall is not None and wall < MIN - 0.01:
                text += ('؛ الجدار المشترك بينهما الآن ' + _fmt(wall) + ' م فقط فلا يتسع له، فأطِله أو انقل الباب '
                         'إلى جدار أطول')
            out.append({'code': DOOR_CODE, 'severity': 'error', 'room_ref': [template, room.get('id')],
                        'message': text + '.', 'old_width_m': old_w, 'new_width_m': new_w, 'min_width_m': MIN})
    return out


def edit_findings(parent, model):
    """What ``model`` broke as an edit of ``parent``: emptied floor inside the
    building and warehouse vehicle doors narrowed below the minimum."""
    if not isinstance(parent, dict) or not isinstance(model, dict):
        return []
    industrial = _industrial(model)
    out = []
    for template, indices in _occupied_templates(model).items():
        parent_rooms, rooms = _rooms(parent, template), _rooms(model, template)
        if not _lineage(parent_rooms, rooms):
            continue
        declared = _declared_open(model, template)
        for info, cells, grid, owner, given in _gaps(parent_rooms, rooms, declared):
            names = [_name(rooms[k]) for k in grid.neighbours(cells, owner)]
            gave = '، '.join('«' + _name(r) + '»' for r in given[:3])
            ref = given[0]
            out.append({'code': GAP_CODE, 'severity': 'error', 'room_ref': [template, ref.get('id')],
                        'message': '[' + template + '/' + str(ref.get('id')) + '] ترك هذا التعديل ' + _void_text(info, names)
                        + _where(indices, model) + ': صغُر ' + gave + ' ولم تأخذ مساحته غرفة أخرى. أعِد هذه المساحة إلى '
                        + gave + ' أو أعطها لغرفة مجاورة، أو اجعلها فراغًا مسمّى (ممر أو فناء) إن كان هذا مقصودًا.',
                        'area_m2': round(info['area'], 2), 'region_m': _region(info)})
        if industrial:
            out += _narrowed_doors(template, _where(indices, model), parent_rooms, rooms)
        if len(out) >= 16:
            break
    return out[:16]


def _door_gap(rooms, room, door, declared):
    """(room beyond, gap in metres) when ``door`` opens onto a strip too narrow to
    be floor (``VOID_MIN_WIDTH_M``) between its room and another, else None. Two walls
    nearer than acs_residential_access.WALL_GAP_M are one wall. A door that reaches a room,
    a site surface or nothing within that width (the outside) is not this."""
    from acs_residential_access import WALL_GAP_M
    r = _rect(room['rect'])
    off = door.get('offset')
    if r is None or not _num(off) or door.get('edge') not in _OUT or _across(rooms, room, door) is not None:
        return None
    x, z, w, d = r
    px, pz = {'N': (x + off, z), 'S': (x + off, z + d), 'W': (x, z + off), 'E': (x + w, z + off)}[door['edge']]
    dx, dz = _OUT[door['edge']]
    if any(o[0] - EPS <= px + dx * 0.05 <= o[0] + o[2] + EPS and o[1] - EPS <= pz + dz * 0.05 <= o[1] + o[3] + EPS
           for o in declared):
        return None
    best = None
    for other in rooms:
        o = _rect(other['rect']) if other is not room else None
        if o is None:
            continue
        if dz:      # a door in a north or south wall looks along z
            if not o[0] + EPS < px < o[0] + o[2] - EPS:
                continue
            gap = o[1] - pz if dz > 0 else pz - (o[1] + o[3])
        else:
            if not o[1] + EPS < pz < o[1] + o[3] - EPS:
                continue
            gap = o[0] - px if dx > 0 else px - (o[0] + o[2])
        if WALL_GAP_M - EPS <= gap < VOID_MIN_WIDTH_M - EPS and (best is None or gap < best[1]):
            best = (other, gap)
    return best


def _over_nothing(model, indices, room, door):
    """The storeys of ``indices`` above the street's with no roof under the strip before ``door``."""
    from acs_plot_rules import _roofs_under, _stands_on
    from acs_residential_access import street_index
    street = street_index(_levels(model))
    return [i for i in indices if i > street and not _stands_on(_roofs_under(model, i), room, door)]


_PASSAGE_ROLES = frozenset({'corridor', 'hall', 'hallway', 'lobby', 'entrance', 'entry', 'foyer', 'landing',
                            'circulation', 'passage'})      # beside the stairs


def door_gaps(model):
    """Doors that open onto a strip between two rooms too narrow to be floor.

    Owner's phone 2026-12-08 («k»): a chat edit shrank the master bedroom 0.30 m
    short of the corridor; both halves of their door stayed on the old line, so
    the bedroom opened onto a 0.30 m gap and no path reached it. The access
    review said only that the room was cut off. A void narrower than
    ``VOID_MIN_WIDTH_M`` is drawing slack, but not where a door opens onto it."""
    if not isinstance(model, dict) or _industrial(model):
        return []
    out = []
    for template, indices in _occupied_templates(model).items():
        rooms = _rooms(model, template)
        declared = _declared_open(model, template)
        airy = _airy_rooms(rooms)
        seen = set()
        # The room behind the door is named first, the passage it should open onto second.
        order = sorted(range(len(rooms)), key=lambda k: stair_room(rooms[k]) or _role(rooms[k]) in _PASSAGE_ROLES)
        for k in order:
            room = rooms[k]
            for door in room.get('doors') or []:
                if not isinstance(door, dict):
                    continue
                found = _door_gap(rooms, room, door, declared)
                if found is None:
                    continue
                other, gap = found
                outside = [r for i, r in enumerate(rooms) if i in airy and (r is room or r is other)]
                # On the ground he steps across it to the garden, and upstairs over the roof below.
                where = indices if not outside else _over_nothing(model, indices, room, door)
                if len(outside) == 2 or not where:
                    continue
                x, z, w, d = _rect(room['rect'])
                along = x + door['offset'] if door['edge'] in ('N', 'S') else z + door['offset']
                key = (tuple(sorted([id(room), id(other)])), door['edge'] in ('N', 'S'), round(along, 1))
                if key in seen:
                    continue
                seen.add(key)
                out.append({'code': DOOR_GAP_CODE, 'severity': 'error', 'room_ref': [template, room.get('id')],
                            'message': '[' + template + '/' + str(room.get('id')) + '] باب «' + _name(room)
                            + '» في جداره ' + _SIDE_AR[door['edge']] + ' يفتح على فجوة عرضها ' + _fmt(gap)
                            + ' م بينها وبين «' + _name(other) + '»' + _where(where, model) + '، فلا يُدخل منه إلى «'
                            + _name(other) + '». ألصق الغرفتين بجدار واحد، أو انقل الباب إلى جدار يلاصق غرفة '
                            'أو الخارج.', 'gap_m': round(gap, 3)})
                if len(out) >= 16:
                    return out
    return out


@lru_cache(maxsize=64)
def _review(model_json, parent_json):
    model = json.loads(model_json)
    parent = json.loads(parent_json) if parent_json is not None else None
    found = edit_findings(parent, model) if parent is not None else []
    # A hole the edit itself left is reported once, as the edit's gap.
    gaps = {tuple(f['region_m']) for f in found if f['code'] == GAP_CODE}
    voids = [v for v in interior_voids(model) if tuple(v['region_m']) not in gaps]
    return json.dumps(voids + found + door_gaps(model), ensure_ascii=False)


def review_findings(model_json, parent_json=None):
    """Blocking integrity findings of one revision (JSON text in, fresh list out).

    Keyed by the exact canonical texts, so the ~20 reviews of one workspace view
    grid each revision once. A parent that cannot be measured takes only the comparison
    with it away; a revision that cannot be measured itself raises, and the review says
    the check did not finish (it used to come back as «nothing found»)."""
    try:
        return json.loads(_review(model_json, parent_json))
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
        if parent_json is None:
            raise
    return json.loads(_review(model_json, None))


# ── the room-size editor ────────────────────────────────────────────────────
def _outside_wall(o, rect):
    ow = _width(o) or 0.9
    span = rect[2] if o['edge'] in ('N', 'S') else rect[3]
    return o['offset'] - ow / 2 < -OPENING_TOL_M or o['offset'] + ow / 2 > span + OPENING_TOL_M


def _fit_openings(room, old, rect):
    """(windows to slide back inside their wall, openings that cannot stay).

    Offsets are measured from the room origin along the edge, so a resized room
    keeps each opening's offset. Only an opening that fitted its wall before the
    edit and not after it is this edit's doing."""
    slide, stuck = [], []
    for kind in ('doors', 'windows'):
        for o in room.get(kind) or []:
            if not isinstance(o, dict) or o.get('edge') not in _OUT or not _num(o.get('offset')):
                continue
            if _outside_wall(o, old) or not _outside_wall(o, rect):
                continue
            ow = _width(o) or 0.9
            span = rect[2] if o['edge'] in ('N', 'S') else rect[3]
            if kind == 'windows' and ow <= span + EPS:
                slide.append((o, max(ow / 2, min(o['offset'], span - ow / 2))))
            else:
                stuck.append((kind, o, ow, span))
    return slide, stuck


def _clashes(room, slide):
    """True when a slid window would overlap another opening on its wall."""
    for o, offset in slide:
        ow = _width(o) or 0.9
        for kind in ('doors', 'windows'):
            for other in room.get(kind) or []:
                if (other is o or not isinstance(other, dict) or other.get('edge') != o.get('edge')
                        or not _num(other.get('offset'))):
                    continue
                at = next((n for p, n in slide if p is other), other['offset'])
                w2 = _width(other) or 0.9
                if min(offset + ow / 2, at + w2 / 2) - max(offset - ow / 2, at - w2 / 2) > EPS:
                    return True
    return False


def _problems(model, template, room, rect):
    """Why ``rect`` cannot be saved for ``room`` (Arabic clauses), and the windows to slide."""
    old = _rect(room['rect'])
    problems = []
    slide, stuck = _fit_openings(room, old, rect)
    for kind, o, ow, span in stuck:
        side = 'العرض' if o['edge'] in ('N', 'S') else 'العمق'
        what = 'الباب' if kind == 'doors' else 'النافذة'
        problems.append('يُخرج ' + what + ' عن جداره ' + _SIDE_AR[o['edge']] + ': ' + what + ' يمتد إلى '
                        + _fmt(o['offset'] + ow / 2) + ' م من بداية الجدار و' + side + ' الجديد ' + _fmt(span) + ' م')
    if slide and _clashes(room, slide):
        problems.append('لا يتسع الجدار الجديد لنافذته دون أن تتراكب مع فتحة أخرى عليه')
    others = [r for r in _rooms(model, template) if r is not room]
    hit = [r for r in others if _overlap(rect, _rect(r['rect'])) > _overlap(old, _rect(r['rect'])) + 1e-4]
    if hit:
        problems.append('يتداخل مع ' + '، '.join('«' + _name(r) + '»' for r in hit[:3]))
    site = model.get('site') if isinstance(model.get('site'), dict) else {}
    W, D = site.get('w'), site.get('d')

    def outside(r):
        return r[0] < -0.01 or r[1] < -0.01 or r[0] + r[2] > W + 0.01 or r[1] + r[3] > D + 0.01
    if _num(W) and _num(D) and outside(rect) and not outside(old):
        problems.append('يخرج عن حدود الأرض (' + _fmt(W) + ' × ' + _fmt(D) + ' م)')
    if RS.has_shape(room):
        problems += _feature_problems(model, room, rect, others, W, D, slide)
    return problems, slide


def _feature_problems(model, room, rect, others, W, D, slide=()):
    """Why the room's bays and chamfers cannot go with it to ``rect`` (Arabic clauses).

    They keep their offsets from the room's corner, as its openings do; only what
    the new size breaks is told: a feature that no longer fits its wall (a window
    slid back inside its wall into a bay's mouth included), a bay that comes to
    overlap a neighbour, or one that comes to leave the site."""
    moved = dict(room, rect=[float(v) for v in rect])
    slid = {id(o): offset for o, offset in slide}
    for kind in ('doors', 'windows'):
        if slid and isinstance(room.get(kind), list):
            moved[kind] = [dict(o, offset=round(slid[id(o)], 4)) if id(o) in slid else o for o in room[kind]]
    t = RS.wall_t_of(model, room)
    before = {(f['code'], f['feature']) for f in RS.check_room(room, t)}
    found = [f['message'].rstrip('.') for f in RS.check_room(moved, t) if (f['code'], f['feature']) not in before]
    out = ['لا يبقى البروز أو الشطف صالحًا: ' + '؛ '.join(found[:2])] if found else []
    hit = [r for r in others if RS.bay_overlap(moved, r) > RS.bay_overlap(room, r) + 1e-4]
    if hit:
        out.append('يتداخل بروزها مع ' + '، '.join('«' + _name(r) + '»' for r in hit[:3]))
    if _num(W) and _num(D):
        def outside(box):
            return box is not None and (box[0] < -0.01 or box[1] < -0.01 or box[2] > W + 0.01 or box[3] > D + 0.01)
        if outside(RS.bounds(moved)) and not outside(RS.bounds(room)):
            out.append('يخرج بروزها عن حدود الأرض (' + _fmt(W) + ' × ' + _fmt(D) + ' م)')
    return out


def _gap_after(model, template, room, rect):
    """(region, neighbour names) of the floor the new size would leave empty, or None."""
    rooms = _rooms(model, template)
    child = [dict(r, rect=list(rect)) if r is room else r for r in rooms]
    found = _gaps(rooms, child, _declared_open(model, template))
    if not found:
        return None
    info, cells, grid, owner, _ = found[0]
    names = [_name(child[k]) for k in grid.neighbours(cells, owner) if child[k].get('id') != room.get('id')]
    return info, names


def _candidates(old, new, model, template, room):
    """Rectangles near the requested one: some moved sides back where they were
    (closest area first), the request clipped against its neighbours and the
    site, and the size before the edit."""
    x0, z0, w0, d0 = old
    x1, z1, w1, d1 = new
    sides = {'W': (x0, x1), 'E': (x0 + w0, x1 + w1), 'N': (z0, z1), 'S': (z0 + d0, z1 + d1)}
    moved = [s for s, (a, b) in sides.items() if abs(a - b) > EPS]
    out = []
    for n in range(1, len(moved)):
        for combo in itertools.combinations(moved, n):
            west = x0 if 'W' in combo else x1
            east = x0 + w0 if 'E' in combo else x1 + w1
            north = z0 if 'N' in combo else z1
            south = z0 + d0 if 'S' in combo else z1 + d1
            if east - west > EPS and south - north > EPS:
                out.append((west, north, east - west, south - north))
    out.sort(key=lambda r: abs(r[2] * r[3] - w1 * d1))
    others = [_rect(r['rect']) for r in _rooms(model, template) if r is not room]
    site = model.get('site') if isinstance(model.get('site'), dict) else {}
    for axis in (2, 3):
        start, limit = new[axis - 2], new[axis]
        for o in others:
            if o[axis - 2] >= start - EPS and _overlap(new, o) > 1e-4:
                limit = min(limit, o[axis - 2] - start)
        bound = site.get('w' if axis == 2 else 'd')
        if _num(bound):
            limit = min(limit, bound - start)
        if 0.5 < limit < new[axis] - EPS:
            clipped = list(new)
            clipped[axis] = math.floor(limit * 100 + 1e-6) / 100
            out.append(tuple(clipped))
    out.append(tuple(old))
    seen, unique = set(), []
    for r in out:
        k = tuple(round(v, 2) for v in r)
        if k not in seen:
            seen.add(k)
            unique.append(tuple(float(v) for v in k))
    return unique


def _clear_label(model, room, rect):
    """«2.40 × 4.30 م صافيًا»: the clear size between the wall faces ``room`` would have at
    ``rect`` (acs_room_dimensions). Owner launch test 2026-12-02 (A-9/C-5): the refusal said
    «مقاسات تعمل 2.6 × 4.5» on the wall centrelines while the editor's fields are clear."""
    import acs_room_dimensions as RD
    saved = room['rect']
    try:
        room['rect'] = [float(v) for v in rect]
        w, d = RD.clear_room_size(room, model)
    except Exception:          # malformed walls: measured as walled all round
        w, d = RD.clear_from_rect(float(rect[2]), float(rect[3]), {e: 'interior' for e in RD.EDGES},
                                  RD.thicknesses(model))
    finally:
        room['rect'] = saved
    return RD.size_label(w, d) + ' م صافيًا'


def room_edit(model, template, room_id, rect):
    """Preflight one room-size edit on a detached ``model``; return the note for
    the version, or raise PlanError(REFUSED_CODE) naming the sizes that work.

    On success the room's rect is set in ``model``. A window the new size leaves
    outside its wall slides back inside (stated in the returned note) when the
    wall still holds it and nothing else on that wall is in the way; a door that
    would leave its wall, an overlap, leaving the site or an empty gap inside
    the building refuses the edit, with nothing saved."""
    from acs_plan_review import PlanError
    room = next((r for r in _rooms(model, template) if r.get('id') == room_id), None)
    if room is None:   # a room without a usable rectangle: nothing to measure it against
        floor = (model.get('floors') or {}).get(template) or {}
        for r in floor.get('rooms') or []:
            if isinstance(r, dict) and r.get('id') == room_id:
                r['rect'] = list(rect)
        return ''
    old, new = _rect(room['rect']), _rect(list(rect))
    problems, slide = _problems(model, template, room, new)
    gap = None if problems else _gap_after(model, template, room, new)
    if problems or gap:
        reasons = list(problems)
        if gap:
            info, names = gap
            _, _, w, d = info['box']
            reasons.append('يترك فراغًا داخل المبنى مساحته ' + _fmt(info['area']) + ' م² (نحو ' + _fmt(w) + ' × '
                           + _fmt(d) + ' م)' + _near(names) + ' لا تغطيه أي غرفة')
        working = []
        for cand in _candidates(old, new, model, template, room):
            if _problems(model, template, room, cand)[0] or _gap_after(model, template, room, cand):
                continue
            label = _clear_label(model, room, cand) + (' (المقاس السابق)' if cand == old else '')
            if label not in working:
                working.append(label)
            if len(working) >= 3:
                break
        message = ('لم يُحفظ التعديل ونسختك كما هي: المقاس الجديد لـ«' + _name(room) + '» '
                   + _clear_label(model, room, new) + ' ' + '، و'.join(reasons) + '.')
        if working:
            message += ' مقاسات تعمل في هذا الموضع: ' + '، أو '.join(working) + '.'
        if gap and gap[1]:
            message += ' وإن أردت هذا المقاس فكبّر «' + gap[1][0] + '» أولًا ليأخذ المساحة التي تتركها.'
        error = PlanError(REFUSED_CODE, message)
        error.working_sizes = working
        raise error
    room['rect'] = list(rect)
    notes = []
    for o, offset in slide:
        o['offset'] = round(offset, 4)
        notes.append('نُقلت نافذة الجدار ' + _SIDE_AR[o['edge']] + ' إلى داخل الجدار بعد تغيير المقاس')
    # The owner set the rectangle of a room whose drawn shape was not one
    # (acs_plan_read_repair.SHAPE_KEY): his rectangle is the room now.
    if room.pop('acs_read_shape', None) is not None:
        notes.append('اعتمد المالك هذا المستطيل لـ«' + _name(room) + '» بدل شكلها غير المستطيل في المخطط الأصلي')
    return '؛ '.join(notes)
