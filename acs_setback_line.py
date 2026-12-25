"""A stated setback kept to the wall's outer face (one-request hotel, 2026-12-25).

Live: a hotel's customer asked for 6 m in front and 3 m on the other sides. The design put
its rooms' edges on those lines. A wall is centred on its rooms' edges, so half its thickness
stood over the line: 5.9 m and 2.9 m, three findings that stop approval, on a sound plan. The
AI correction would have had to write every outer room of six storeys again, and was cut.

``pull_in`` closes the gap with no provider call: on each side where the building misses a
stated setback by no more than half its wall, the outer wall moves in by what is missing, on
every storey that crosses the line. The rooms along it give those centimetres; every opening
and piece stays where it is in the plan. A side short by more is another plan's matter and is
left to the review. So is a side with a room that is locked, has a bay or a cut corner, or
holds racks or docks laid out from its own box.

The caller (acs_self_heal) keeps the change only when the review then blocks on fewer
findings and nothing new, and asks the owner first when a room he sized is on that wall. The
model given is never changed.
"""
from __future__ import annotations

import copy
import math

SIDES = ('N', 'S', 'E', 'W')
EPS = 1e-6
SLACK_M = 0.011             # a gap of half a wall, and a centimetre of rounding


def _edge(rect, side):
    x, z, w, d = (float(v) for v in rect)
    return {'W': x, 'E': x + w, 'N': z, 'S': z + d}[side]


def _outward(side, value):
    """``value`` along the side's outward direction, so that larger is always further out."""
    return -value if side in ('W', 'N') else value


def _pull(room, side, by):
    """The room's wall on ``side`` moved in by ``by``; False when an opening or a piece would
    no longer be inside the room."""
    from acs_plan_voids import PLACED
    from acs_residential_generation import _move_wall
    if not _move_wall([room], [], side, -by):
        return False
    axis, size = ('x', room['rect'][2]) if side in ('W', 'E') else ('z', room['rect'][3])
    for key in PLACED:
        for item in room.get(key) or []:
            if not isinstance(item, dict) or not isinstance(item.get(axis), (int, float)):
                return False
            at = round(item[axis] - (by if side in ('W', 'N') else 0.0), 6)
            if not 0 <= at <= size + EPS:
                return False
            item[axis] = at
    return True


def _cm(value):
    return ('%.1f' % (value * 100)).rstrip('0').rstrip('.')


def pull_in(model, requirements=None, brief='', *, locked=(), disclose=True):
    """(model, notes): see the module's words."""
    import acs_brief_check as BC
    import acs_room_shape as shape
    from acs_plan_voids import LAID_OUT
    from acs_plot_rules import wall_half
    need, has = BC.stated_setbacks(model, brief, requirements or ()), BC.setbacks(model)
    if not need or not has:
        return model, []
    half, box = wall_half(model), BC.footprint(model)
    line = dict(zip(('W', 'N', 'E', 'S'), box))
    locked = {tuple(ref) for ref in locked or () if isinstance(ref, (list, tuple)) and len(ref) == 2}
    current, moved = model, []
    for side in SIDES:
        gap = need.get(side, 0.0) - has[side]
        if gap <= BC.LENGTH_TOL or gap > half + SLACK_M:
            continue
        by = math.ceil(gap * 1000 - 1e-6) / 1000
        limit = _outward(side, line[side]) - by
        candidate, ok = copy.deepcopy(current), True
        for template, floor in candidate['floors'].items():
            for room in (floor or {}).get('rooms') or []:
                try:
                    over = _outward(side, _edge(room['rect'], side)) - limit
                except (TypeError, ValueError, KeyError):
                    continue
                if over <= EPS:
                    continue
                if (over > by + EPS or (template, room.get('id')) in locked or shape.has_shape(room)
                        or any(room.get(key) for key in LAID_OUT) or not _pull(room, side, round(over, 6))):
                    ok = False
                    break
            if not ok:
                break
        if ok:
            current = candidate
            moved.append((side, by))
    if not moved:
        return model, []
    names = {'N': 'الشمالية', 'S': 'الجنوبية', 'E': 'الشرقية', 'W': 'الغربية'}
    notes = ['أُدخل الجدار الخارجي ' + _cm(by) + ' سم من الجهة ' + names[side]
             + ' ليُقاس الارتداد الذي طلبتَه إلى وجه الجدار.' for side, by in moved]
    if disclose:
        meta = current.setdefault('meta', {})
        if isinstance(meta, dict) and isinstance(meta.setdefault('assumptions', []), list):
            meta['assumptions'].extend(notes)
    return current, notes
