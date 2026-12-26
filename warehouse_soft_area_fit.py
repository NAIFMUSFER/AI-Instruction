"""Fit a generated warehouse to its stated area and to its land, as one building.

The planner's rectangles are a proposal: the brief states an area, the land has a length for
trucks and for its setbacks. The rooms were each scaled alone round their own corner, so the
building came back in pieces (audit 2026-12-25). Every line of every storey now stands on one
grid; the lengths between the lines change together, as little as the asked sizes allow, and
rooms that shared a wall share it still. Stairs, lifts, washrooms and a guard's room keep their
size; confirmed role minima remain hard. No regulatory dimension is invented.
"""
from __future__ import annotations
import copy, json, math
from collections import Counter

import warehouse_planning as WP
from acs_core_align import core_kind
from acs_geometry_contract import occupied_template_instances
from acs_plan_review import EPS, PlanError, canonical

ROOF_LEAST_M = 2.0  # a canopy or a porch made shorter than this covers nobody: it is left out
SNAP_M = 0.05       # two lines this close are one line the planner drew twice
OVERLAP_M = 0.3     # two rooms drawn over each other by a wall's thickness share one line
ROOM_CHANGE = 1.25  # an office or a store keeps its size within this factor, besides the asked area's own
HALL_CHANGE = 3.0   # and a hall within this one: the halls take what the land and the area ask for


def _num(v): return type(v) in (int,float) and math.isfinite(v) and v >= 0


def _weighted_rooms(building):
    templates, warnings = occupied_template_instances(building)
    if warnings:
        return []
    counts = Counter(templates)
    return [(template,r,counts[template]) for template,f in building.get('floors',{}).items()
            if counts[template] for r in f.get('rooms',[])]


def _role(room):
    return str(room.get('role') or '').strip().lower()


def _least_rows(requirements):
    return [q for q in requirements or [] if isinstance(q, dict) and q.get('metric') == 'min_space_area_by_role_m2'
            and isinstance(q.get('role'), str) and _num(q.get('expected'))]


def _least_areas(requirements):
    """{role: m2}: the least area the customer confirmed for the rooms of a role."""
    least = {}
    for q in _least_rows(requirements):
        role = q['role'].strip().lower()
        least[role] = max(least.get(role, 0.0), float(q['expected']))
    return least


def _area(items):
    return math.fsum(r['rect'][2] * r['rect'][3] * count for _, r, count in items)


class _Grid:
    """The lines of ``rooms`` [(template, room, count)], every storey on one grid, and the
    lengths between them (``size``: along x, then along z). Lines the planner meant as one are
    one: within SNAP_M, across a slot nobody walks through, and a stair's on its storeys.

    A measure takes the lengths and gives (value, {length: slope}); a rule is (measure, bound,
    sense): 0 equal, 1 at least, -1 at most."""

    def __init__(self, rooms):
        self.rooms, self.rules, self.line, self.at, self.size = rooms, [], [], [], []
        self.changed = False
        for axis in (0, 1):
            self._axis(axis)
        self.first = (0, len(self.at[0]) - 1)

    def _axis(self, axis):
        spans = [(r['rect'][axis], r['rect'][axis] + r['rect'][axis + 2]) for _, r, _ in self.rooms]
        values = sorted({v for span in spans for v in span})
        place = {v: i for i, v in enumerate(values)}
        first = list(range(len(values)))                  # the first value of each value's block
        ends = [(place[a], place[b]) for a, b in spans]

        def join(i, j):
            i, j = min(first[i], first[j]), max(k for k in range(len(values)) if first[k] == first[max(i, j)])
            if not any(i <= a and b <= j for a, b in ends):     # no room is closed with the slot
                for k in range(i, j + 1):
                    first[k] = i
        for _, i, j in sorted(self._pairs(axis, spans, place)):
            join(i, j)
        blocks = {}
        for i, k in enumerate(first):
            blocks.setdefault(k, []).append(values[i])
        lines = [math.fsum(b) / len(b) if b[0] != b[-1] else b[0] for b in blocks.values()]
        index = {k: n for n, k in enumerate(blocks)}
        self.line.append({v: index[first[i]] for i, v in enumerate(values)})
        self.at.append(lines)
        self.size += [b - a for a, b in zip(lines, lines[1:])]
        self.changed = self.changed or any(b[-1] - b[0] > 1e-9 for b in blocks.values())

    def _pairs(self, axis, spans, place):
        """(distance, i, j) of the lines that are one."""
        values = list(place)
        out = [(b - a, place[a], place[b]) for a, b in zip(values, values[1:]) if b - a <= SNAP_M]
        for n, (t, room, _) in enumerate(self.rooms):
            for m, (u, other, _) in enumerate(self.rooms):
                a, b = room['rect'], other['rect']
                along = min(a[1 - axis] + a[3 - axis], b[1 - axis] + b[3 - axis]) - max(a[1 - axis], b[1 - axis])
                if t == u and m != n and along > SNAP_M:
                    gap = spans[m][0] - spans[n][1]
                    # The step a court between two halls is drawn away from one is no slot in the drawing.
                    slot = 1e-9 if WP._outside_space(room) or WP._outside_space(other) else WP.SLOT_M - 1e-6
                    if -OVERLAP_M <= gap < slot:
                        out.append((abs(gap), place[spans[n][1]], place[spans[m][0]]))
                elif t < u and core_kind(room) in ('stairs', 'lift') and core_kind(room) == core_kind(other) and along > 0:
                    for i in (0, 1):
                        if min(spans[n][1], spans[m][1]) > max(spans[n][0], spans[m][0]):
                            gap = abs(spans[n][i] - spans[m][i])
                            if gap < WP.SLOT_M:
                                out.append((gap, place[spans[n][i]], place[spans[m][i]]))
        return out

    def _index(self, axis, value):
        line = self.line[axis]
        return line[value] if value in line else line[min(line, key=lambda v: abs(v - value))]

    def between(self, axis, lo, hi):
        """The lengths (indices in ``size``) between two of the planner's lines."""
        return range(self.first[axis] + self._index(axis, lo), self.first[axis] + self._index(axis, hi))

    def length(self, axis, lo, hi):
        part = self.between(axis, lo, hi)
        return lambda size: (math.fsum(size[k] for k in part), dict.fromkeys(part, 1.0))

    def area(self, items):
        sides = [(self.between(0, r['rect'][0], r['rect'][0] + r['rect'][2]),
                  self.between(1, r['rect'][1], r['rect'][1] + r['rect'][3]), count) for _, r, count in items]

        def measure(size):
            parts, slope = [], {}
            for wide, deep, count in sides:
                w, d = math.fsum(size[k] for k in wide), math.fsum(size[k] for k in deep)
                parts.append(w * d * count)
                for ks, by in ((wide, d * count), (deep, w * count)):
                    for k in ks:
                        slope[k] = slope.get(k, 0.0) + by
            return math.fsum(parts), slope
        return measure

    def rule(self, measure, bound, sense):
        self.rules.append((measure, bound, sense))

    def missed(self, size):
        """The largest share by which a rule is missed at ``size``."""
        worst = 0.0
        for measure, bound, sense in self.rules:
            miss = measure(size)[0] / bound - 1.0 if bound > 0 else math.inf
            worst = max(worst, abs(miss) if not sense else -sense * miss)
        return worst

    def solve(self, halves=3):
        """The lengths nearest to the drawn ones that hold every rule, or None: the least change
        for the rules as they slope here, again from there until none is missed."""
        drawn, share = self.size, [0.0] * len(self.size)
        if any(bound <= 0 for _, bound, _ in self.rules):
            return None
        now = list(drawn)
        for _ in range(60):
            rows = []
            for measure, bound, sense in self.rules:
                value, slope = measure(now)
                row = {k: by * drawn[k] / bound for k, by in slope.items()}
                rows.append((row, value / bound - 1.0, sense, math.fsum(by * share[k] for k, by in row.items())))
            for half in range(halves + 1):               # a rule too far to reach in one step: part of the way
                step = _least_change([
                    ({k: -by for k, by in row.items()} if sense < 0 else row,
                     (sense or 1) * (here - miss * (0.5 ** half if not sense or sense * miss < 0 else 1.0)), not sense)
                    for row, miss, sense, here in rows], len(drawn))
                if step is not None:
                    break
            if step is None or min(step) <= -0.95:
                return None
            moved, share = max(abs(a - b) for a, b in zip(step, share)), step
            now = [size * (1.0 + by) for size, by in zip(drawn, share)]
            if moved <= 1e-3 and self.missed(now) <= 1e-12:
                return now
        return now if self.missed(now) <= 1e-9 else None

    def moved(self, size):
        """(axis, value) -> where the grid's new lengths put one of the planner's coordinates."""
        lines = []
        for axis in (0, 1):
            at, part = [self.at[axis][0]], size[self.first[axis]:self.first[axis] + len(self.at[axis]) - 1]
            for by in part:
                at.append(at[-1] + by)
            lines.append(at)

        def move(axis, value):
            line, old, new = self.line[axis], self.at[axis], lines[axis]
            if value in line:
                return new[line[value]]
            k = min(max(sum(v <= value for v in old) - 1, 0), len(old) - 2)
            if value < old[0] or value > old[-1]:        # past the building: as far from it as before
                edge = 0 if value < old[0] else -1
                return new[edge] + value - old[edge]
            return new[k] + (value - old[k]) * (new[k + 1] - new[k]) / (old[k + 1] - old[k])
        return move


def _least_change(rows, n):
    """The shortest list x of ``n`` numbers with row . x >= bound for every (row, bound, equal) of
    ``rows``, a row as {index: number} (== where equal), or None when none holds them all: the
    dual active-set method (Goldfarb and Idnani 1983)."""
    unit = []
    for row, bound, equal in rows:
        size = math.sqrt(math.fsum(v * v for v in row.values()))
        if size < 1e-14:
            if bound > 1e-12 or equal and bound < -1e-12:
                return None
            continue
        unit.append((tuple((k, v / size) for k, v in row.items()), bound / size, equal))
    unit.sort(key=lambda r: not r[2])                    # what is equal comes first
    dot = lambda a, b: sum(p * q for p, q in zip(a, b))
    x, active, force, turned = [0.0] * n, [], [], {}
    basis, corner = [], []                               # the active normals are corner . basis

    def split(vector):
        """``vector`` by the active normals' own directions, and what is left of it beside them."""
        parts, rest = [0.0] * len(basis), vector
        for _ in range(2):
            for k, q in enumerate(basis):
                by = dot(q, rest)
                parts[k] += by
                rest = [a - by * b for a, b in zip(rest, q)]
        return parts, rest

    def take(vector):
        parts, rest = split(vector)
        size = math.sqrt(dot(rest, rest))
        basis.append([v / size for v in rest])
        corner.append(parts + [size])

    for _ in range(40 * len(unit) + 40):
        p, worst = -1, -1e-13
        for k, (row, bound, equal) in enumerate(unit):
            if k in active:
                continue
            miss = sum(v * x[i] for i, v in row) - bound
            if (-abs(miss) if equal else miss) < worst:
                p, worst = k, -abs(miss) if equal else miss
                if equal:
                    break
        if p < 0:
            return x
        row, bound, equal = unit[p]
        sign = -1.0 if equal and sum(v * x[i] for i, v in row) > bound else 1.0
        normal, gain = [0.0] * n, 0.0
        for i, v in row:
            normal[i] = sign * v
        while True:
            left = sign * bound - dot(normal, x)
            parts, way = split(normal)
            back = [0.0] * len(active)
            for k in range(len(active) - 1, -1, -1):
                back[k] = (parts[k] - sum(corner[j][k] * back[j] for j in range(k + 1, len(active)))) / corner[k][k]
            slope = dot(way, way)
            full = left / slope if slope > 1e-11 else math.inf
            part, drop = math.inf, -1
            for k, by in enumerate(back):
                if by > 1e-12 and not unit[active[k]][2] and force[k] / by < part:
                    part, drop = force[k] / by, k
            by = min(part, full)
            if by == math.inf:
                return None
            force = [f - by * b for f, b in zip(force, back)]
            gain += by
            if full != math.inf:
                x = [a + by * b for a, b in zip(x, way)]
            if by == full:
                active.append(p)
                turned[p] = sign
                force.append(gain)
                take(normal)
                break
            del active[drop], force[drop]
            basis, corner = basis[:drop], corner[:drop]
            for k in active[drop:]:
                vector = [0.0] * n
                for i, v in unit[k][0]:
                    vector[i] = turned.get(k, 1.0) * v
                take(vector)
    return None


def _held(rooms):
    """The rooms of ``rooms`` that keep the size the planner gave them: a stair, a lift, a shaft,
    a washroom, a guard's room."""
    return [r for _, r, _ in rooms if core_kind(r) or WP._is_wc(r) or WP._OUTSIDE_FIRST.search(WP._words(r))]


def fit_soft_area(building, requirements, target, rows=(), keep=(), widen=True):
    """``building`` with its rooms' total at ``target`` m2 (as drawn when None), every confirmed
    role minimum met, and the stretches of ``rows`` [(axis, lo, hi, least, most, ...)], named by
    the planner's own lines, within their lengths; None when no plan close to the drawn one
    holds them all, ``building`` itself when it holds them already. ``keep``: (template, room id)
    of rooms that stand apart and stay as they are. ``widen``: a corridor beside a stair that has
    to be longer may be widened with it, where no other room can take the length."""
    target = float(target) if _num(target) and target > 0 else None
    every = _weighted_rooms(building)
    if not every: return building
    minima = _least_areas(requirements)
    hard=math.fsum(minima.values())
    if target is not None and hard > target + EPS:
        raise PlanError('INFEASIBLE_HARD_PROGRAM','Confirmed warehouse role-area minima exceed the building target')
    apart = {tuple(k) for k in keep}
    rooms = [item for item in every if (item[0], item[1].get('id')) not in apart]
    if not rooms: return building
    before = _area(every)
    grid, more_of = _Grid(rooms), {}
    if target is not None:
        grid.rule(grid.area(rooms), target - (before - _area(rooms)), 0)
    for role, least in minima.items():
        used = [item for item in every if _role(item[1]) == role]
        inside = [item for item in rooms if _role(item[1]) == role]
        if inside and least - (_area(used) - _area(inside)) > 0:
            grid.rule(grid.area(inside), least - (_area(used) - _area(inside)), 1)
            more_of[role] = max(1.0, least / _area(used))
    asked = target / before if target is not None else 1.0

    # A stair, a lift, a washroom keep the length they were drawn with, on every storey alike,
    # or the length a row asks for (a stair whose storey is higher than the planner reckoned).
    held = [r for r in _held(rooms) if more_of.get(_role(r), 1.0) == 1.0]
    lengths, longer = {}, []
    for room in held:
        for axis in (0, 1):
            lo, hi = room['rect'][axis], room['rect'][axis] + room['rect'][axis + 2]
            part = grid.between(axis, lo, hi)
            lengths[(axis, part)] = max(lengths.get((axis, part), (0.0,))[0], hi - lo), lo, hi
    for axis, lo, hi, least, most, *_ in rows:
        part = grid.between(axis, lo, hi)
        if (axis, part) in lengths and least is not None:
            if least > lengths[(axis, part)][0]:
                longer.append((axis, lo, hi, least - lengths[(axis, part)][0]))
                lengths[(axis, part)] = least, lo, hi
            least = None
        if least is not None:
            grid.rule(grid.length(axis, lo, hi), least, 1)
        if most is not None:
            grid.rule(grid.length(axis, lo, hi), most, -1)
    for (axis, _), (size, lo, hi) in lengths.items():
        grid.rule(grid.length(axis, lo, hi), size, 0)
    # A passage left open between two rooms stays wide enough to walk through.
    for axis, lo, hi in _passages(rooms):
        grid.rule(grid.length(axis, lo, hi), WP.SLOT_M, 1)

    rules, size = grid.rules, None
    for wide in (False, True) if longer and widen else (False,):
        # Beside a stair that has to be longer, a room grows by as much; a corridor stays as
        # wide as it was drawn where another room can take it.
        grid.rules = list(rules)
        for item in rooms:
            room = item[1]
            if any(room is h for h in held) or WP._open_air_room(room):
                continue
            reach = HALL_CHANGE if WP._forklift_room(room) else ROOM_CHANGE
            most = max(1.0, asked, more_of.get(_role(room), 1.0)) * reach       # a confirmed minimum is met
            x, z, w, d = room['rect']
            more = [math.fsum(by for along, lo, hi, by in longer
                              if along == axis and min(hi, at + side) - max(lo, at) > SNAP_M
                              and (wide or side > min(w, d) or _role(room) not in WP._PASS_ROLES))
                    for axis, at, side in ((0, x, w), (1, z, d))]
            for measure, now, by in ((grid.length(0, x, x + w), w, more[0]), (grid.length(1, z, z + d), d, more[1]),
                                     (grid.area([item]), w * d * item[2], (more[0] * d + more[1] * w) * item[2])):
                grid.rule(measure, now * most + by, -1)
                grid.rule(measure, now * min(1.0, asked) / reach, 1)
        if not grid.changed and grid.missed(grid.size) <= 1e-11:
            return building
        size = grid.solve()
        if size is not None:
            break
    if size is None:
        return None
    out, move = json.loads(canonical(building)), grid.moved(size)
    for (template, room, _), (_, new, _) in zip(every, _weighted_rooms(out)):
        if (template, room.get('id')) in apart:
            continue
        x, z, w, d = room['rect']
        left, top = move(0, x), move(1, z)
        new['rect'][:4] = [left, top, move(0, x + w) - left, move(1, z + d) - top]
    diag=out.setdefault('meta',{}).setdefault('acs_stage_diagnostics',[])
    diag.append({'code':'WAREHOUSE_SOFT_AREA_FIT','before_m2':round(before,4),'after_m2':round(_area(_weighted_rooms(out)),4),
                 'target_m2':target,'hard_minima_m2':round(hard,4),
                 'requirement_ids':sorted({q['id'] for q in _least_rows(requirements) if isinstance(q.get('id'),str)})})
    return out


def _least_hall(hall, intents, more):
    """m2 ``hall`` counts for beside a canopy: a part of what was drawn (HALL_CHANGE), and no less than the
    wall its dock doors stand on at their least spacing, as deep as it was drawn; ``more``: how many doors he
    asked for to each one the planner drew (``intents``), 0 to leave them out."""
    drawn, sides = hall['rect'][2:], []
    for axis, edges in ((0, 'NS'), (1, 'WE')):
        doors = max(sum(i['count'] for i in intents if i.get('room') == hall.get('id') and i.get('edge') == edge
                        and type(i.get('count')) is int) for edge in edges)
        sides.append(min(drawn[axis], doors * more * WP.DOCK_PITCH_MIN) if doors * more else None)
    docks = math.prod(side or whole for side, whole in zip(sides, drawn)) if any(sides) else 0.0
    return max(math.prod(drawn) / HALL_CHANGE, docks)


def _short_of(building, requirements, target):
    """How far ``building`` is from the docks he asked for or were drawn, the stated area (``target``) and the least
    areas he confirmed: {what: how much}."""
    every, area = _weighted_rooms(building), Counter()
    for item in every:
        area[_role(item[1])] += _area([item])
    return {'docks': -WP.dock_doors(building), 'area': abs(_area(every) - target) if target else 0.0,
            **{role: max(0.0, least - area[role]) for role, least in _least_areas(requirements).items()}}


ROOM_KEEPS = .8                                 # of the narrow side a room has beside shorter canopies
AREA_KEEPS = .9                                 # and of its area, for a roof that covers no more dock doors


def as_good(plan, other, outside, requirements, target, blocks, brief=''):
    """Whether ``plan``, whose canopies or porches are longer than ``other``'s, is no worse in anything the review
    or his own words measure: nothing more to stop it (``blocks``: plan -> Counter), no fewer docks, no more
    missing of the stated area (``target``) or of a least area, every roof of ``other`` there and no smaller,
    no fewer dock doors under them, and no room, stair or covered way between two buildings much narrower
    or, with no more doors under them, smaller (ROOM_KEEPS, AREA_KEEPS): the longer roof takes its area from
    them. No room is further from a size he stated. ``outside``: the ids of the roofs."""
    from acs_room_dimensions import TOLERANCE_M, size_misses
    ground = lambda p: WP._rooms(p, WP.ground_template(p))
    roofs = lambda p: {r['id']: r for r in ground(p) if r['id'] in outside}
    mine, its = roofs(plan), roofs(other)
    area = lambda some: math.fsum(math.prod(r['rect'][2:]) for r in some.values())
    if area(mine) <= area(its) + EPS or any(i not in mine or any(a < b - EPS for a, b in zip(mine[i]['rect'][2:], r['rect'][2:]))
                                            for i, r in its.items()):
        return False
    more = WP.doors_under(ground(plan), mine.values()) - WP.doors_under(ground(other), its.values())
    if more < 0:
        return False
    sides = lambda p: {(t, r['id']): r['rect'][2:] for t, f in p['floors'].items() for r in f['rooms'] if r['id'] not in outside}
    left = sides(plan)
    if any(key in left and (min(left[key]) < min(had) * ROOM_KEEPS - EPS or not more and math.prod(left[key]) < math.prod(had) * AREA_KEEPS - EPS)
           for key, had in sides(other).items()):
        return False
    here, there = (_short_of(p, requirements, target) for p in (plan, other))
    if any(here[what] > there[what] + EPS for what in here):
        return False
    here, there = (size_misses(p, requirements, brief) for p in (plan, other))
    if any(here[row] > there.get(row, 0.0) + TOLERANCE_M for row in here):
        return False
    stops, before = blocks(plan), blocks(other)
    return stops is not None and (before is None or all(n <= before[code] for code, n in stops.items()))


def roof_ways(building, aside, needs, requirements, target, intents=()):
    """[(aside, notes)]: the ways the canopies and porches of ``aside`` (WP.ground_apart) may stand beside the
    rooms of ``building``: with every one whole, with them shorter beside halls of a part of their size, and last
    beside halls that keep the wall their docks need (roofs_within). Only the last where they are all one.
    Each has an ``aside`` of its own."""
    ways = [(copy.deepcopy(aside), [])]
    for docks in (False, True):
        roofs = copy.deepcopy(aside)
        notes = roofs_within(building, roofs, needs, requirements, target, intents, docks)
        if [i['size'] for i in roofs] != [i['size'] for i in ways[-1][0]]:
            ways.append((roofs, notes))
    return ways


def roofs_within(building, aside, needs, requirements, target, intents=(), docks=False):
    """[] or the note on the canopies and porches of ``aside`` (WP.ground_apart) left out, and the others made
    shorter along their wall: the least areas he confirmed (``needs``) come first, and the stated area
    (``target``) has no place for these roofs whole beside them and beside the other rooms, a hall at a third
    of its size, or with ``docks`` at no less than its doors need (_least_hall). A roof keeps the least area he
    confirmed for it. Only its length is settled here ('size', and 'why' it is less): WP.ground_back places
    it, over the dock doors, and tells it."""
    least, own, area = _least_areas(needs), _least_areas(requirements), Counter()
    roofs = [i for i in aside if i['built'] and i['size']]
    for item in roofs:
        area[_role(item['room'])] += WP.built_area([item])
    drawn = sum(i['count'] for i in intents if type(i.get('count')) is int)
    more = (WP.dock_target(requirements)[0] or drawn) / drawn if drawn and docks else 0.0
    rooms = math.fsum((_least_hall(r, intents, more) if WP._forklift_room(r) else math.prod(r['rect'][2:])) * count
                      for _, r, count in _weighted_rooms(building) if _role(r) not in least)
    beside = (target or 0) - math.fsum(least.values())
    whole, held = math.fsum(area.values()), {role: min(1.0, own.get(role, 0.0) / m2) for role, m2 in area.items()}
    fixed = math.fsum(area[role] * part for role, part in held.items())
    if not (least and target) or whole <= max(beside - rooms, fixed) + EPS:
        return []
    share = max(0.0, beside - rooms - fixed) / (whole - fixed)
    why = ('لأن أقل المساحات التي أكدتها ومقاسات بقية الغرف تأخذ مساحة المبنى المطلوبة (%s م²)' if whole <= beside + EPS else
           'لأن أقل المساحات التي أكدتها تأخذ بقية مساحة المبنى المطلوبة (%s م²)') % WP._fmt(target)
    halls = {r.get('id'): r for r in WP._rooms(building, WP.ground_template(building))}
    gone = []
    for item in roofs:
        rect, was, part = item['room']['rect'], item['box'], held[_role(item['room'])]
        before = [i for i in intents if i.get('edge') in WP.EDGES and i.get('room') in halls
                  and WP.stands_before(rect, halls[i['room']]['rect'], i['edge'], WP.ROOF_REACH_M)]
        sides = [a for a in (0, 1) if rect[a] + rect[a + 2] <= was[a] + WP.SLOT_M or rect[a] >= was[a + 2] - WP.SLOT_M]
        axis = int(before[0]['edge'] in 'WE') if before else 1 - sides[0] if len(sides) == 1 else 0 if rect[2] >= rect[3] else 1
        long = rect[axis + 2] * (part + (1.0 - part) * share)
        long = long if part else math.floor(long / WP.ROOF_STEP_M + 1e-6) * WP.ROOF_STEP_M
        if not part and long < min(ROOF_LEAST_M, rect[axis + 2]) - 1e-6:
            aside[:] = [i for i in aside if i is not item]
            gone.append((WP.said_name(item['room']), WP.said_name(halls[before[0]['room']]) if before else ''))
            continue
        item['size'][axis] = long
        item['why'] = (why, list(item['size']))
    kept = {WP.said_name(i['room']) for i in aside}             # another of its name is drawn: he is told which is not
    said = dict.fromkeys('«%s»%s' % (name, ' أمام «%s»' % hall if name in kept and hall else '') for name, hall in gone)
    return ['تنبيه: لم تُرسم %s، %s. زد مساحة المبنى إن أردت غير ذلك.' % (' و'.join(said), why)] if gone else []


def clear_free(building, requirements, target, fitted, outside=0.0):
    """(drawn, plan, clear, why): the rooms of ``building`` cleared of each other with no paid request,
    as far as they go: placed beside each other as drawn (acs_plan_overlap_repair); or left to
    ``fitted`` (plan -> plan, the fit that follows), where that parts them; or, for a reply larger
    than the stated area, made smaller to it, as one drawing or else each room to its share, then
    placed. ``clear`` is False when none of them does: the plan is then the smaller one, for the paid correction. ``drawn``: the rooms
    before any was moved; ``why``, and ``outside``, as in fit_to_land, for the smaller one."""
    from acs_plan_overlap_repair import repair_overlap
    from acs_plan_review import _geometry, _structure
    crossed = lambda plan: any(i['code'] == 'ROOM_OVERLAP' for i in _geometry(plan)[0])

    def placed(plan):
        try:
            return repair_overlap(plan, '', {'used': 0, 'limit': 0})      # its free step alone
        except PlanError:                       # the rooms as drawn are more than the land
            return plan
    _structure(building)
    if not crossed(building):
        return building, building, True, []
    out = placed(building)
    if not crossed(out):
        return building, out, True, []
    if not crossed(fitted(building)):
        return building, building, True, []
    for whole in (True, False):                 # the second only where the first does not part them
        small = _made_smaller(building, requirements, target and target - outside, whole)
        if small is building:
            continue
        out, why = placed(small), ['تبلغ مساحة المبنى %s م² المطلوبة' % WP._fmt(target)]
        if not crossed(out):
            return small, out, True, why
    return (building, building, False, []) if small is building else (small, small, False, why)


def _made_smaller(building, requirements, target, whole=False):
    """``building`` at ``target`` m2, every room made smaller round its own corner by its role's share
    of what is over, no role under its confirmed minimum; ``whole``: the drawing made smaller as one,
    so rooms that meet still meet. ``building`` itself when it is no larger, or when the minima leave
    no room for it."""
    every, minima, drawn = _weighted_rooms(building), _least_areas(requirements), Counter()
    before = _area(every)
    if not (_num(target) and target > 0) or before <= target + EPS:
        return building
    for item in every:
        drawn[_role(item[1])] += _area([item])
    free = {role: max(0.0, area - minima.get(role, 0.0)) for role, area in drawn.items()}
    left = float(target) - math.fsum(minima.values())
    if left < 0 or not math.fsum(free.values()):
        return building
    part = left / math.fsum(free.values())
    out = json.loads(canonical(building))
    if whole:
        by, rooms = math.sqrt(float(target) / before), [r for _, r, _ in _weighted_rooms(out)]
        if any(drawn[role] * by * by < least - EPS for role, least in minima.items()):
            return building
        corner = [min(r['rect'][axis] for r in rooms) for axis in (0, 1)]
        for room in rooms:
            x, z, w, d = room['rect']
            room['rect'] = [corner[0] + (x - corner[0]) * by, corner[1] + (z - corner[1]) * by, w * by, d * by]
        return out
    for _, room, _ in _weighted_rooms(out):
        role = _role(room)
        if drawn[role] > 0:
            by = math.sqrt((minima.get(role, 0.0) + part * free[role]) / drawn[role])
            room['rect'][2] *= by
            room['rect'][3] *= by
    return out


def _passages(rooms):
    """[(axis, lo, hi)] of the open strips wide enough to walk through between two rooms of one
    storey that face each other with nothing between."""
    out = []
    for t, a, _ in rooms:
        for u, b, _ in rooms:
            if t != u or a is b:
                continue
            for axis in (0, 1):
                lo, hi = a['rect'][axis] + a['rect'][axis + 2], b['rect'][axis]
                along = max(a['rect'][1 - axis], b['rect'][1 - axis]), min(a['rect'][1 - axis] + a['rect'][3 - axis],
                                                                           b['rect'][1 - axis] + b['rect'][3 - axis])
                if hi - lo >= WP.SLOT_M - 1e-6 and along[1] - along[0] > SNAP_M and not any(
                        v == t and min(c['rect'][axis] + c['rect'][axis + 2], hi) - max(c['rect'][axis], lo) > SNAP_M
                        and min(c['rect'][1 - axis] + c['rect'][3 - axis], along[1]) - max(c['rect'][1 - axis], along[0]) > SNAP_M
                        for v, c, _ in rooms):
                    out.append((axis, lo, hi))
    return out


def _dock_walls(docked):
    """[(room, edge, doors)] of the main building's dock walls, the longest first."""
    main, rooms = WP._main(docked), WP._rooms(docked, WP.ground_template(docked))
    row = lambda r, edge: sum(d['count'] for d in r['docks'] if isinstance(d, dict) and d.get('edge') == edge
                              and type(d.get('count')) is int)      # a long row is several groups
    walls = [(r, edge, row(r, edge)) for r in main if any(r is g for g in rooms) and isinstance(r.get('docks'), list)
             for edge in WP.EDGES if row(r, edge)]
    return sorted(walls, key=lambda w: (w[0]['rect'][2 if w[1] in 'NS' else 3], w[1]), reverse=True)


def _shares(walls, intents, short):
    """How many of the ``short`` doors each dock wall is asked for, one list per way: the walls the
    planner meant them for, what is left on one wall, each in its turn (the longest may stand on
    the line of a washroom behind it, which stays as it is); then none."""
    if not short or not walls:
        return [(0,) * len(walls)]
    meant = Counter()
    for i in intents:
        if type(i.get('count')) is int:
            meant[(i.get('room'), i.get('edge'))] += i['count']
    own, ways = [], []
    for room, edge, count in walls:
        own.append(min(short - sum(own), max(0, meant[(room.get('id'), edge)] - count)))
    for given in (own, [0] * len(walls)):
        ways += [tuple(n + (short - sum(given) if k == j else 0) for j, n in enumerate(given)) for k in range(len(walls))]
    return list(dict.fromkeys(ways))


def _spans(docked, setbacks, court, more, share, still=True):
    """[(axis, lo, hi, least, most, what)] the building has to hold, by the planner's own lines:
    'dock', the wall a zone's dock doors need at their least spacing (``more`` doors on each of
    _dock_walls), and 'land', the length between the
    stated setbacks, and behind a truck court ``court`` deep before every dock wall. ``share``:
    how much of the land the planner left free round the building stays free. ``still``: a
    building drawn to the edge of its land by its lines may stay there when it keeps its size;
    otherwise the outer faces of its walls stand on the land."""
    from acs_plot_rules import wall_half
    site, main = WP._site(docked), WP._main(docked)
    box = WP.footprint_of(docked, main)
    if site is None or box is None:
        return []
    out, half = [], wall_half(docked)
    rooms, walls = WP._rooms(docked, WP.ground_template(docked)), _dock_walls(docked)
    for k, (room, edge, count) in enumerate(walls):
        axis = 0 if edge in 'NS' else 1
        run = WP._longest_run(room, rooms, edge)
        if run:
            out.append((axis, room['rect'][axis] + run[0], room['rect'][axis] + run[1],
                        (count + more[k]) * WP.DOCK_PITCH_MIN + 1e-6, None, 'dock'))
    faces = [(r, edge, court) for r, edge, _ in walls]
    faces += [(r, d['edge'], min(court, WP.ARTICULATED_TRUCK_M)) for r, d in WP.outside_vehicle_doors(rooms)
              if any(r is m for m in main)]
    for axis, (low_edge, high_edge, size) in enumerate((('W', 'E', site['w']), ('N', 'S', site['d']))):
        first, last = box[axis], box[axis + 2]
        lows, highs = [], []
        for edge, line, at, of in ((low_edge, first, first, lows), (high_edge, last, size - last, highs)):
            of.append((line, setbacks[edge] + half if edge in setbacks else max(0.0, min(half, at)) if still else half))
            of += [(r['rect'][axis] + (r['rect'][axis + 2] if of is highs else 0.0), deep)
                   for r, e, deep in faces if e == edge and deep]
        for lo, before in lows:
            for hi, after in highs:
                most = size - before - after
                if hi - lo > 1e-6:
                    out.append((axis, lo, hi, None, most - share * max(0.0, most - (hi - lo)), 'land'))
    return out


def _still_apart(plan, building, main):
    """``plan``, the fitted ``building``, with what stood apart from the warehouse (``main``, the id() of
    its rooms) set off again, as far from the side it stands at as it was drawn, where it now meets it."""
    if plan is None or plan is building:
        return plan
    now = {(t, r.get('id')): r for t, r, _ in _weighted_rooms(plan)}
    pairs = [(r, now[(t, r.get('id'))]) for t, r, _ in _weighted_rooms(building)]
    was, box = (WP.footprint_of(building, [p[k] for p in pairs if id(p[0]) in main]) for k in (0, 1))
    for group in WP._buildings(building) if was and box else ():
        if any(id(r) in main for r in group):
            continue
        moved = [new for old, new in pairs if any(old is r for r in group)]
        if any(WP._apart(new['rect'], other['rect']) < WP.SLOT_M - SNAP_M for new in moved for old, other in pairs if id(old) in main):
            x, z = min(r['rect'][0] for r in group), min(r['rect'][1] for r in group)
            own = [x, z, max(r['rect'][0] + r['rect'][2] for r in group) - x, max(r['rect'][1] + r['rect'][3] for r in group) - z]
            by = [b - a for a, b in zip(own[:2], WP._beside(own, was, box))]
            for new in moved:
                new['rect'][:2] = [new['rect'][0] + by[0], new['rect'][1] + by[1]]
    return plan


def _stairs(plan, building):
    """[(axis, lo, hi, least, None, 'stair')] for the stair rooms of ``plan`` too small for the
    stair the review draws in them (acs_life_safety.stair_review), by ``building``'s lines."""
    import acs_life_safety as LS
    out, wall = [], LS._wall_t(plan)
    for found in LS.stair_review(plan, notes_too=False)[0]:
        if found.get('code') != 'STAIR_ROOM_SHORT':
            continue
        template, rid = found['room_ref']
        room = next((r for r in building['floors'][template]['rooms'] if r.get('id') == rid), None)
        if room is None:
            continue
        x, z, w, d = room['rect']
        long_side = 0 if w >= d else 1
        for axis, need, clear in ((long_side, found['need_m'][0], found['clear_m'][0]),
                                  (1 - long_side, found['need_m'][1], found['clear_m'][1])):
            if need > clear + 1e-3:
                out.append((axis, (x, z)[axis], (x, z)[axis] + (w, d)[axis], need + wall + 2e-3, None, 'stair'))
    return out


def fit_to_land(building, requirements, target, intents=(), setbacks=None, court=0.0, truck=0.0, brief=None, margins=None, outside=0.0):
    """(plan, why): ``building`` as one building at its stated area (``target``, or None), on
    its land between the stated ``setbacks``, with a truck court ``court`` deep before its dock
    walls (at least ``truck``, one truck's length, where the full court does not fit), the stated
    docks on its walls and stairs long enough for its storeys; ``why``: what the new sizes are for,
    [] when the rooms stay as they are. Where the land cannot hold all of it, what is stated comes
    first: the area, then the docks; the planning notes and the review say the rest. ``outside``: m2
    of the canopies that come back as rooms (WP.ground_back), part of the stated area."""
    every = _weighted_rooms(building)
    if not every or any(not WP._rect(r) for _, r, _ in every):
        return building, []
    stated, least_rooms = float(target) if _num(target) and target > 0 else None, math.fsum(_least_areas(requirements).values())
    target = stated - outside if stated and stated > outside else None
    if target is not None and target < least_rooms <= stated:       # the least areas come before a canopy
        target = least_rooms
    before, own_site = _area(every), WP.site_is_building(requirements)
    setbacks = {} if own_site else dict(setbacks or {})
    asked, main = WP.dock_target(requirements)[0], {id(r) for r in WP._main(building)}
    keep = [(t, r.get('id')) for t, r, _ in every if id(r) not in main]
    docked = WP.layout_docks(building, requirements, intents, brief)[0]
    short = max(0, asked - WP.dock_doors(docked)) if asked and WP.ground_template(building) else 0
    stairs = _stairs(building, building)

    def fits(total, rows, widen=True):
        if total is not None and total < least_rooms - EPS:
            return None                 # a smaller building leaves no place for the least areas he confirmed
        some, out = list(stairs), None
        for _ in range(3):
            out = fit_soft_area(building, requirements, total, rows + some, keep, widen)
            more = _stairs(out, building) if out is not None else []
            if not more:
                break
            some = [s for s in some if all(s[:3] != m[:3] for m in more)] + more
        return _still_apart(out, building, main)

    def answer(plan):
        """(plan, why): what the customer is told the new sizes are for; and, where the building is not as
        large as he stated, the same two numbers as the review."""
        now, out = _area(_weighted_rooms(plan)) + outside, []
        missed = stated is not None and abs(now - stated) > EPS         # as the review measures it (acs_plan_review)
        if plan is not building:
            if stated is not None and not missed and abs(before + outside - stated) > 0.005 * stated:
                out.append('تبلغ مساحة المبنى %s م² المطلوبة' % WP._fmt(stated))
            if short and WP.dock_doors(WP.layout_docks(plan, requirements, intents, brief)[0]) >= asked:
                out.append('تتسع واجهات الأرصفة لأبوابها المطلوبة (%d)' % asked)
            if stairs and not _stairs(plan, plan):
                out.append('يتسع بيت الدرج لدرجات الدور كاملة')
            out = out or ['يبقى المبنى كله داخل حدود الأرض']
        if missed:
            reason = ('لا تتسع الأرض لها مع بقية المطلوب. وسّع الأرض أو عدّل المساحة أو أضف دورًا.' if now < stated else
                      'لم تصغر الفراغات إليها مع بقاء ترتيبها كما رُسمت. عدّل المساحة أو قلّل الفراغات.')
            plan = WP.disclose(json.loads(canonical(plan)) if plan is building else plan, [
                'تنبيه: مساحة المبنى المطلوبة %s م²، والمرسوم %s م²؛ %s' % (WP._fmt(stated), WP._fmt(now), reason)])
        return plan, out

    box = WP.footprint_of(building, WP._main(building))
    if WP._site(building) is None or box is None or own_site:
        rows = []
        if own_site and box:                     # the site is the building itself: its outline stays
            rows = [(axis, box[axis], box[axis + 2], box[axis + 2] - box[axis] - 1e-9, box[axis + 2] - box[axis] + 1e-9, 'land')
                    for axis in (0, 1)]
        fitted = fits(target, rows) or fits(None, rows) or fit_soft_area(building, requirements, target) or building
        return answer(fitted)
    docks = any(r.get('docks') for _, r, _ in _weighted_rooms(docked))
    courts = sorted({court, (court + truck) / 2, truck}, reverse=True) if docks and court > 0 else []
    # What the brief states (its area, its docks) comes first, and takes of the land left free
    # round the building no more than it needs. The planner's own area is its proposal: kept
    # inside its own outline, or made smaller where a truck's length or a stated setback asks
    # for the land.
    walls = _dock_walls(docked)
    places = ([_shares(walls, intents, short)] if short else []) + [_shares(walls, intents, 0)[:1]]
    # What the planner left for a setback nobody read is held as if it were stated while the
    # rest finds its place; then the least of it all round; and only then built on.
    court_sides = {d.get('edge') for r in WP._rooms(docked, WP.ground_template(docked)) for d in r.get('docks') or []}
    left = {e: v for e, v in (margins or {}).items() if e not in court_sides and v >= 0.05}
    least = min(left.values(), default=0.0)
    holds = [dict(left, **setbacks), dict({e: least for e in left}, **setbacks), setbacks]
    holds = [(h, w) for w in ((False, True) if stairs else (False,)) for k, h in enumerate(holds) if h not in holds[:k]]
    kept, stacked = [], WP.overlaid(building)
    still = not stairs and (target is None or abs(target - before) <= 0.005 * before)

    def first(tries, holds=holds):
        """The first plan of ``tries`` that holds, whose buildings do not stand on each other."""
        for held, widen in holds:
            for total, depth, share, more in dict.fromkeys(tries):
                fitted = fits(total, _spans(docked, held, depth, more, share, still and not any(more)), widen)
                if fitted is None:
                    continue
                placed = WP.place_for_truck_court(WP.layout_docks(fitted, requirements, intents, brief)[0],
                                                  requirements, setbacks, court or None, held)[0]
                if WP.overlaid(placed) <= stacked:
                    return fitted
                kept.append(fitted)
        return None

    for some in places:
        tries = []
        for share in (1.0, 0.5, 0.0) if target or any(some[0]) else (1.0,):
            for more in some:
                tries += [(target or before, depth, share, more) for depth in courts or (0,)]
                tries += [] if target else [(None, depth, share, more) for depth in courts[-1:]]
        fitted = first(tries)
        if fitted is None and target and courts:
            # The land holds not both the stated area and a truck before its dock: the building
            # is smaller, as little as it takes, and the customer is told (``answer``).
            low, high = 0.0, 1.0
            for part in (0.95, 0.9, 0.8, 0.65, 0.5):
                fitted = first([(target * part, courts[-1], 0.0, more) for more in some], holds[-1:])
                if fitted is not None:
                    low = part
                    break
                high = part
            for _ in range(5) if fitted is not None else ():
                part = (low + high) / 2
                more_of = first([(target * part, courts[-1], 0.0, more) for more in some], holds[-1:])
                low, high, fitted = (part, high, more_of) if more_of is not None else (low, part, fitted)
        if fitted is not None:
            return answer(fitted)
    fitted = first([(target, 0, 0.0 if target else 1.0, more) for some in places for more in some])
    if fitted is not None:
        return answer(fitted)
    kept = kept[0] if kept else None
    if kept is None:                             # the land cannot hold it all: the area alone
        land = [row for row in _spans(docked, {}, 0, (0,) * len(walls), 0.0) if row[5] == 'land']
        kept = fits(target, land) or fit_soft_area(building, requirements, target, land, keep) or fits(None, land) or building
    return answer(kept)
