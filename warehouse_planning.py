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

# Dock doors and their spacing (metres).
DOCK_DOOR_W = 3.0           # 9-10 ft wide openings (2.74-3.05 m)        [dock]
DOCK_DOOR_H = 3.0           # 10 ft high openings (3.05 m)                [dock]
DOCK_PITCH = 4.0            # door centres, 12-14 ft (3.66-4.27 m)        [dock]
DOCK_PITCH_MIN = 3.66       # 12 ft minimum centres                       [dock]
# A door forklifts drive through: the low end of the dock opening the planner is
# given (2.7-3.0 m, acs_understand KNOWLEDGE_WAREHOUSE). Narrower is a
# pedestrian door. acs_plan_integrity blocks an edit that narrows a vehicle
# door below it.                                                         [dock]
VEHICLE_DOOR_MIN_W = 2.7
MAX_DOCKS_PER_GROUP = 24    # canonical dock-group count limit (scorecard/handoff)
# Planning depths (metres).
STAGING_DEPTH_MIN = 16.0    # floor-drop one 53 ft / 13.6 m trailer load  [staging]
TRUCK_COURT_MIN = 35.0      # 2 x 16.5 m articulated truck + 1.5 m        [apron]
CLEAR_HEIGHT_MIN = 6.0      # below it, about three pallet levels at most [height]
EGRESS_TRAVEL_M = 76.0      # S-1 sprinklered exit access travel, 250 ft  [egress]
EGRESS_TRAVEL_ONE_STOREY_M = 122.0  # 400 ft: one storey, >= 7.3 m high, sprinklered
SPRINKLER_CLEARANCE = 0.46  # 18 in below deflectors; ESFR needs 36 in    [sprinkler]
PALLET_AISLE_MIN = 2.4      # reach truck lower bound, 96 in              [aisle]

SOURCES = {
    'dock': 'Blue Giant / Rite-Hite dock planning guides: 9-10 ft doors, 12-14 ft centres',
    'staging': 'Rite-Hite dock design: 53-57 ft to floor-drop a trailer load; 60 ft speed bays',
    'apron': 'American Trucking Associations rule via Rite-Hite: approach = 2 x longest truck + 5-15 ft',
    'height': 'Industrial market practice: 28-40 ft (8.5-12.2 m) clear heights',
    'egress': 'IBC 2015/2018 Table 1017.2 and 1017.2.2 (SBC 201 is derived from the IBC)',
    'sprinkler': 'NFPA 13: 18 in (0.46 m) clearance to storage; 36 in (0.91 m) for ESFR',
    'aisle': 'OSHA powered industrial trucks eTool; Toyota aisle-width guide',
}

DOCK_ROLES = frozenset({'receiving', 'shipping', 'crossdock', 'dock', 'dispatch',
                        'inbound', 'outbound', 'loading'})
_INBOUND = frozenset({'receiving', 'inbound'})
_OUTBOUND = frozenset({'shipping', 'dispatch', 'outbound'})
_INDUSTRIAL = frozenset({'warehouse', 'industrial', 'factory', 'logistics', 'مستودع'})
EDGES = ('N', 'E', 'S', 'W')
SIDE_AR = {'N': 'الشمالية', 'S': 'الجنوبية', 'E': 'الشرقية', 'W': 'الغربية'}
PROBE = 0.05                # metres outside an edge to look for a neighbouring room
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
    meta = model.get('meta') if isinstance(model, dict) else None
    raw = str((meta or {}).get('type') or (meta or {}).get('building_type') or '').strip().lower()
    return raw in _INDUSTRIAL


def _role(room):
    return str(room.get('role') or '').strip().lower()


def ground_template(model):
    """Template of the lowest occupied level, or None."""
    levels = [lv for lv in model.get('levels') or []
              if isinstance(lv, dict) and lv.get('kind') != 'roof' and type(lv.get('index')) is int
              and isinstance(lv.get('template'), str) and lv['template'] in (model.get('floors') or {})]
    return min(levels, key=lambda lv: lv['index'])['template'] if levels else None


def _rooms(model, template):
    floor = (model.get('floors') or {}).get(template)
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    return [r for r in rooms if _rect(r)] if isinstance(rooms, list) else []


def exterior_runs(room, others, edge):
    """Stretches of one edge with no neighbouring room just outside it.

    Returned as (lo, hi) offsets from the edge's low end (x for N/S, z for E/W),
    the same measure a dock or door ``offset`` uses.
    """
    x, z, w, d = _rect(room)
    if edge in ('N', 'S'):
        probe, span, lo0 = (z - PROBE if edge == 'N' else z + d + PROBE), w, x
    else:
        probe, span, lo0 = (x - PROBE if edge == 'W' else x + w + PROBE), d, z
    covered = []
    for other in others:
        if other is room:
            continue
        o = _rect(other)
        if o is None:
            continue
        ox, oz, ow, od = o
        if edge in ('N', 'S'):
            if oz < probe < oz + od:
                covered.append((ox - lo0, ox + ow - lo0))
        elif ox < probe < ox + ow:
            covered.append((oz - lo0, oz + od - lo0))
    runs, cursor = [], 0.0
    for a, b in sorted(covered):
        if a > cursor:
            runs.append((cursor, min(a, span)))
        cursor = max(cursor, b)
        if cursor >= span:
            break
    if cursor < span:
        runs.append((cursor, span))
    return [(round(a, 6), round(b, 6)) for a, b in runs if b - a >= MIN_RUN]


def _longest_run(room, others, edge):
    runs = exterior_runs(room, others, edge)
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
    """Take the planner's ``docks: [{edge, count}]`` intents off the rooms.

    Room geometry is fitted and repaired position-only before docks exist; the
    intents come back as exact dock groups in ``layout_docks``.
    """
    out = copy.deepcopy(building)
    intents = []
    for template, floor in (out.get('floors') or {}).items():
        for room in floor.get('rooms') or [] if isinstance(floor, dict) else []:
            if not isinstance(room, dict) or 'docks' not in room:
                continue
            for item in room.pop('docks') or []:
                if (isinstance(item, dict) and item.get('edge') in EDGES and type(item.get('count')) is int
                        and 1 <= item['count'] <= MAX_DOCKS_PER_GROUP and isinstance(room.get('id'), str)):
                    intents.append({'template': template, 'room': room['id'], 'edge': item['edge'],
                                    'count': item['count']})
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


def layout_docks(building, requirements, intents):
    """Place dock groups on dock zones' exterior walls (deterministic, free).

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
    wanted = {}
    for item in intents:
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
                slots.append(((room['id'], edge), min(MAX_DOCKS_PER_GROUP, _capacity(run[1] - run[0])), group))
    for key in wanted:  # a planner intent on a non-dock zone keeps its own slot
        if key not in {s[0] for s in slots}:
            run = _longest_run(by_id[key[0]], rooms, key[1])
            slots.append((key, min(MAX_DOCKS_PER_GROUP, _capacity(run[1] - run[0])), 2))
    caps = {k: c for k, c, _ in slots}
    counts = {k: min(n, caps.get(k, 0)) for k, n in wanted.items()}
    planned = sum(wanted.values())
    if target is not None and (planned != target if exact else planned < target):
        # The planner's counts are already held to each face's capacity: a count over
        # the target can fall short of it once clamped (8 asked on an 8 m face holds
        # 2), and the rest is then placed on the frontage left, never squeezed in.
        have = sum(counts.values())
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
    wall_h = out.get('wall_h')
    for (rid, edge), n in sorted(counts.items(), key=lambda kv: (list(by_id).index(kv[0][0]), EDGES.index(kv[0][1]))):
        if n <= 0:
            continue
        room = by_id[rid]
        existing = room.setdefault('docks', [])
        if not isinstance(existing, list) or any(isinstance(d, dict) and d.get('edge') == edge for d in existing):
            continue  # authored dock data on this wall is never replaced
        run = _longest_run(room, rooms, edge)
        pitch, first = _group(run, n)
        height = DOCK_DOOR_H
        own_h = room.get('wall_h') if _num(room.get('wall_h')) else wall_h
        if _num(own_h) and own_h > 0:
            height = min(DOCK_DOOR_H, round(own_h * 0.9, 2))
        existing.append({
            'id': 'dock-' + edge.lower(), 'edge': edge, 'offset': first, 'width': DOCK_DOOR_W,
            'height': height, 'count': n, 'pitch': pitch})
        placed += n
        name = room.get('name') or rid
        notes.append('افتراض: أبواب أرصفة «%s» على الواجهة %s عددها %d، مقاس الباب %s × %s م وتباعد المراكز %s م '
                     '(الشائع 2.7–3.0 م عرضًا و3.7–4.3 م بين المراكز)؛ قيم تخطيطية قابلة للتعديل.'
                     % (name, SIDE_AR[edge], n, _fmt(DOCK_DOOR_W), _fmt(height), _fmt(pitch)))
    if target is not None and (placed != target if exact else placed < target):
        notes.append('تنبيه: عدد الأرصفة المؤكد %d، ووضع النظام منها %d على الواجهات الخارجية لمناطق الأرصفة '
                     'بتباعد مراكز 3.66 م على الأقل. وسّع واجهة الأرصفة أو عدّل العدد.' % (target, placed))
    if placed or notes:
        out.setdefault('meta', {}).setdefault('acs_stage_diagnostics', []).append(
            {'code': 'WAREHOUSE_DOCKS_LAID_OUT', 'placed': placed, 'requested': target,
             'planner_intents': planned, 'source': 'system_default'})
    return out, notes


def place_for_truck_court(building, requirements):
    """Shift every room (all levels, one offset) so dock walls keep a truck court.

    Only when the site is the plot (no confirmed building size), only along an
    axis whose dock walls lack the court, and only when one shift satisfies every
    dock wall on that axis while all rooms stay inside the site. Sizes never change.
    """
    out = copy.deepcopy(building)
    template, site = ground_template(out), _site(out)
    if template is None or site is None or site_is_building(requirements):
        return out, []
    rooms = _rooms(out, template)
    faces = [(room, d['edge']) for room in rooms for d in room.get('docks') or []
             if isinstance(d, dict) and d.get('edge') in EDGES]
    every = [r for t in (out.get('floors') or {}) for r in _rooms(out, t)]
    if not faces or not every:
        return out, []
    shift, notes = [0.0, 0.0], []
    for axis, (lo_edge, hi_edge, size) in enumerate((('W', 'E', site['w']), ('N', 'S', site['d']))):
        lo_faces = [_rect(r)[axis] for r, e in faces if e == lo_edge]
        hi_faces = [_rect(r)[axis] + _rect(r)[axis + 2] for r, e in faces if e == hi_edge]
        if not lo_faces and not hi_faces:
            continue
        low = -min(_rect(r)[axis] for r in every)
        high = size - max(_rect(r)[axis] + _rect(r)[axis + 2] for r in every)
        if lo_faces:
            low = max(low, TRUCK_COURT_MIN - min(lo_faces))
        if hi_faces:
            high = min(high, size - TRUCK_COURT_MIN - max(hi_faces))
        if low > high + 1e-9 or (low <= 1e-9 and high >= -1e-9):
            continue  # infeasible (reported by the review) or already satisfied
        shift[axis] = round(min(max(0.0, low), high), 3)
    if shift == [0.0, 0.0]:
        return out, []
    for floor in (out.get('floors') or {}).values():
        for room in floor.get('rooms') or []:
            if _rect(room):
                room['rect'][0] = round(room['rect'][0] + shift[0], 4)
                room['rect'][1] = round(room['rect'][1] + shift[1], 4)
    moves = []
    if shift[0]:
        moves.append('%s م %s' % (_fmt(abs(shift[0])), 'شرقًا' if shift[0] > 0 else 'غربًا'))
    if shift[1]:
        moves.append('%s م %s' % (_fmt(abs(shift[1])), 'جنوبًا' if shift[1] > 0 else 'شمالًا'))
    notes.append('نُقل المبنى بكل أدواره %s دون تغيير أبعاد الفراغات، لتبقى أمام كل واجهة أرصفة ساحة شاحنات '
                 'بعمق %s م على الأقل داخل الأرض (ضعف طول شاحنة مفصلية 16.5 م).'
                 % (' و'.join(moves), _fmt(TRUCK_COURT_MIN)))
    out.setdefault('meta', {}).setdefault('acs_stage_diagnostics', []).append(
        {'code': 'WAREHOUSE_TRUCK_COURT_PLACEMENT', 'shift_m': shift, 'court_min_m': TRUCK_COURT_MIN})
    return out, notes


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
    named = {r.get('id'): r.get('name') or r.get('id') for r in rooms or [] if isinstance(r, dict)}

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
    item = {'code': code, 'severity': 'advisory', 'message': message + ' المرجع: ' + SOURCES[source] + '.',
            'source': source}
    if room_ref is not None:
        item['room_ref'] = room_ref
    return item


def check(model, requirements=None):
    """Cited, non-blocking warehouse planning notes for one revision.

    Measures only canonical geometry: dock frontage and spacing, staging depth,
    truck court, clear height, a lower bound of egress travel, rack aisles,
    sprinkler clearance and, on a local layout, the handling route. It never
    claims compliance and never blocks approval.
    """
    if not isinstance(model, dict) or not is_warehouse(model):
        return []
    template, site = ground_template(model), _site(model)
    if template is None or site is None:
        return []
    rooms = _rooms(model, template)
    notes = []
    plot = not site_is_building(requirements)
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
                                   'أرصفة «%s» على الواجهة %s، وهي جدار يلاصق فراغًا آخر لا واجهة خارجية.'
                                   % (name, SIDE_AR[edge]), 'dock', ref))
                continue
            depth = _rect(room)[3] if edge in ('N', 'S') else _rect(room)[2]
            if depth + 1e-6 < STAGING_DEPTH_MIN:
                notes.append(_note('WAREHOUSE_STAGING_SHALLOW',
                                   'عمق «%s» خلف الواجهة %s هو %s م، أقل من %s م اللازمة لتفريغ حمولة شاحنة كاملة على الأرض.'
                                   % (name, SIDE_AR[edge], _fmt(depth), _fmt(STAGING_DEPTH_MIN)), 'staging', ref))
            court = court_depth(room, edge, site)
            if plot and court + 1e-6 < TRUCK_COURT_MIN:
                notes.append(_note('WAREHOUSE_TRUCK_COURT_SHALLOW',
                                   'ساحة الشاحنات أمام الواجهة %s لـ«%s» بعمق %s م داخل الأرض، أقل من %s م (ضعف طول شاحنة مفصلية 16.5 م).'
                                   % (SIDE_AR[edge], name, _fmt(max(0.0, court)), _fmt(TRUCK_COURT_MIN)), 'apron', ref))
        for d in docks:
            if type(d.get('count')) is int and d['count'] > 1 and _num(d.get('pitch')) and d['pitch'] + 1e-6 < DOCK_PITCH_MIN:
                notes.append(_note('WAREHOUSE_DOCK_SPACING_TIGHT',
                                   'تباعد مراكز أبواب أرصفة «%s» %s م، أقل من 3.66 م (12 قدمًا) التي تسع شاحنة بمراياها.'
                                   % (name, _fmt(d['pitch'])), 'dock', ref))
    target, _ = dock_target(requirements)
    if target and frontage < target:
        notes.append(_note('WAREHOUSE_DOCK_FRONTAGE_SHORT',
                           'الواجهات الخارجية لمناطق الأرصفة تسع %d بابًا بتباعد 3.66 م، والعدد المؤكد %d.' % (frontage, target),
                           'dock'))
    wall_h = model.get('wall_h')
    if _num(wall_h) and 0 < wall_h < CLEAR_HEIGHT_MIN:
        notes.append(_note('WAREHOUSE_CLEAR_HEIGHT_LOW',
                           'ارتفاع الجدار %s م أقل من %s م؛ يتسع لنحو ثلاثة مستويات بالتات على الأكثر. أكّد الارتفاع الصافي المطلوب.'
                           % (_fmt(wall_h), _fmt(CLEAR_HEIGHT_MIN)), 'height'))
    far = farthest_from_exterior(rooms)
    if far is not None and far > EGRESS_TRAVEL_M:
        notes.append(_note('WAREHOUSE_EGRESS_DISTANCE',
                           'أبعد نقطة في الدور الأرضي تبعد %s م في خط مستقيم عن أقرب جدار خارجي، فمسار الهروب إلى مخرج على المحيط أطول من %s م '
                           '(حد S-1 المرشوش)؛ وحد %s م مشروط بدور واحد وارتفاع ≥ 7.3 م ورشاشات كاملة. عند تطبيق الحد يلزم مخرج داخلي محمي أو تقسيم الكتلة.'
                           % (_fmt(far), _fmt(EGRESS_TRAVEL_M), _fmt(EGRESS_TRAVEL_ONE_STOREY_M)), 'egress'))
    for t in (model.get('floors') or {}):
        for room in _rooms(model, t):
            own_h = room.get('wall_h') if _num(room.get('wall_h')) else wall_h
            for rack in room.get('racks') or []:
                if not isinstance(rack, dict):
                    continue
                name = room.get('name') or room.get('id')
                aisle = rack.get('aisle')
                if str(rack.get('kind') or 'pallet') == 'pallet' and _num(aisle) and 0 < aisle < PALLET_AISLE_MIN:
                    notes.append(_note('WAREHOUSE_RACK_AISLE_NARROW',
                                       'ممر رفوف البالتات في «%s» بعرض %s م، أضيق من أقل ممر لرافعة ريتش (2.4 م)؛ يحتاج رافعات VNA موجّهة.'
                                       % (name, _fmt(aisle)), 'aisle', [t, room.get('id')]))
                if _num(rack.get('h')) and _num(own_h) and rack['h'] > own_h - SPRINKLER_CLEARANCE + 1e-6:
                    notes.append(_note('WAREHOUSE_RACK_SPRINKLER_CLEARANCE',
                                       'قمة رفوف «%s» (%s م) تترك أقل من 0.46 م تحت سقف ارتفاعه %s م؛ رشاشات ESFR تحتاج 0.91 م.'
                                       % (name, _fmt(rack['h']), _fmt(own_h)), 'sprinkler', [t, room.get('id')]))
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
_VEHICLE_DOOR_WORDS = ('roller', 'overhead', 'sectional', 'shutter', 'garage', 'vehicle', 'loading', 'truck',
                       'dock', 'rolling')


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
_NUMBER = r'(?P<n>\d{1,3}(?![\d.,])|(?:ال)?(?:%s)(?![\w]))' % _AR_WORD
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
                          + r'(?P<n>(?:ال)?(?:%s)(?![\w])|\d{1,3}(?![\d.,])' % _AR_WORD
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
    return int(word) if word.isdigit() else _AR_NUMBERS.get(word, _EN_NUMBERS.get(word))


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
        if n and 1 <= n <= 200 and free(m.start(), m.end()) and not _NEGATED.search(t, max(0, m.start() - 24), m.start()):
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


def vehicle_doors(model):
    """Ground-floor doors a truck or forklift drives through (a door at least
    VEHICLE_DOOR_MIN_W wide, or one its kind names: roller, overhead, sectional…)."""
    template = ground_template(model)
    count = 0
    for room in _rooms(model, template) if template else []:
        for door in room.get('doors') or []:
            if not isinstance(door, dict):
                continue
            words = ' '.join(str(door.get(k) or '') for k in ('kind', 'type', 'name')).lower()
            width = door.get('width')
            if (_num(width) and width >= VEHICLE_DOOR_MIN_W - 1e-6) or any(w in words for w in _VEHICLE_DOOR_WORDS):
                count += 1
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
    doors their wall cannot hold (overlapping, or past its ends: review G09). A
    plan traced from the owner's own drawing that states no docks is only told."""
    if not isinstance(model, dict) or not is_warehouse(model) or ground_template(model) is None:
        return []
    crowded = docks_not_fitting(model)
    fit = [{'code': 'WAREHOUSE_DOCKS_DO_NOT_FIT', 'severity': 'error', 'topic': 'dock',
            'message': '%s. لا يُعتمد مستودع بأبواب أرصفة متداخلة: قلّل عددها أو وسّع الواجهة قبل الاعتماد.'
                       % '؛ '.join('أبواب أرصفة «%s» على الواجهة %s (عددها %d) لا يتسع لها جدار طوله %s م، '
                                   'فتتداخل أو تخرج عن طرفيه' % (room.get('name') or room.get('id'), SIDE_AR[edge],
                                                                  n, _fmt(length))
                                   for room, edge, n, length in crowded[:8])}] if crowded else []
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
    reading = None if rows else brief_docks(brief)
    stated = reading['least'] if reading else None
    expected = max([n for n in (stated, delivered) if n] or [0]) or None
    target = 1 if rows else None
    lost = (' في التصميم المسلَّم أبواب تحميل لم يُحدَّد جدارها فلم تُرسم: %s.' % '، '.join(unplaced[:8])) if unplaced else ''
    said = ('، والمذكور في الوصف %d' % stated) if stated else ''
    if doors == 0 and (expected or not vehicle_doors(model)):
        # Blocking where docks are stated, or the plan has a receiving or shipping
        # zone for them; a store with neither (and no truck door) is told.
        zones = any(_role(r) in DOCK_ROLES for r in _rooms(model, ground_template(model)))
        advisory = not expected and (transcription or not zones)
        return [{'code': 'WAREHOUSE_NO_LOADING_DOORS', 'severity': 'advisory' if advisory else 'error', 'topic': 'dock',
                 'message': 'لا يوجد في المستودع أي باب تحميل (رصيف أو باب شاحنات)%s.%s '
                            'لا يُعتمد مستودع بلا أبواب تحميل: أضفها على الواجهة الخارجية لمنطقة الاستلام أو الشحن.'
                            % (said, lost)}]
    if expected and doors < expected and target is None:
        return [{'code': 'WAREHOUSE_DOCKS_FEWER_THAN_STATED', 'severity': 'error', 'topic': 'dock',
                 'message': 'في المخطط %d من أبواب التحميل، والمطلوب %d%s.%s أضف الأبواب الناقصة قبل الاعتماد.'
                            % (doors, expected, ' كما في الوصف' if stated == expected else ' كما في التصميم المسلَّم', lost)}] + fit
    return fit

