"""A lift or shaft drawn elsewhere on an upper storey, put back over its place below (FB-35, D1-66).

A lift, a shaft or a light well passes through every slab: it must have the same
footprint on every storey. The review blocks a plan whose cores do not stack
(acs_plan_bridge VERTICAL_CORE_MISMATCH; acs_validate «عمود النواة … غير متطابق
رأسياً»). Until now nothing repaired it for free.

``align_cores`` moves the upper room onto the rectangle its core has on the lowest
storey that draws it, when nothing stops it:

- the room is not one the owner placed himself in this version (``locked``);
- its size does not change, or it is not a size the owner stated (``keep``);
- no other room on that storey covers any part of the place;
- the room holds nothing laid out from its own walls (racks, lanes, stations, docks).

A stair is never moved here: its flights, landings and doors are drawn from its own
room. Everything placed inside the room moves with it, since it is placed from the
room's corner. When a core cannot be moved, ``mismatches`` says why, in plain
Arabic, naming the room and the storey as the plan names them; the review's note
for VERTICAL_CORE_MISMATCH reads it, and the finding stays.

The model given is never changed. Standard library only (plus acs_storey_names);
no provider call. It is also one of the designer's read-only checks.
"""
from __future__ import annotations

import copy
import math

from acs_storey_names import floor_name, floors_text

# Rooms that run through the slabs (acs_validate.CORE_IDS, acs_plan_bridge's roles).
CORE_WORDS = ('stair', 'staircase', 'lift', 'elevator', 'shaft', 'duct', 'riser', 'core',
              'درج', 'سلم', 'مصعد', 'منور', 'ناظور')
STAIR_WORDS = ('stair', 'درج', 'سلم')
# Contents sized or laid out from the room's own box or edges: such a room is not moved.
LAID_OUT = ('racks', 'lanes', 'stations', 'docks')
SIZE_TOL_M = 0.05
OVERLAP_M2 = 0.01
RULE = 'عمود المصعد أو المنور في الموضع نفسه في كل دور'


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
    return name.strip()[:60] if isinstance(name, str) and name.strip() else None


def _words(room):
    return ' '.join(str(room.get(k) or '') for k in ('id', 'role', 'core_id', 'name')).lower()


def _is_core(room):
    return isinstance(room, dict) and any(w in _words(room) for w in CORE_WORDS)


def _is_stair(room):
    role = str(room.get('role') or '').lower()
    if role:
        return 'stair' in role
    return any(w in _words(room) for w in STAIR_WORDS)


def _key(room):
    core = room.get('core_id')
    if isinstance(core, str) and core.strip():
        return 'core:' + core.strip()
    low = ''.join(c if (c.isalnum() or c == '_') else '_' for c in str(room.get('id')).lower())
    for suffix in ('_l0', '_l1', '_l2', '_l3', '_l4', '_l5', '_g', '_ground', '_typical', '_roof'):
        if low.endswith(suffix):
            return 'id:' + low[:-len(suffix)]
    return 'id:' + low


def _storeys(model):
    """[(template, [indices])] of the occupied storeys, lowest first."""
    floors = model.get('floors') if isinstance(model.get('floors'), dict) else {}
    order = {}
    for level in model.get('levels') or []:
        if not isinstance(level, dict) or level.get('kind') == 'roof':
            continue
        template, index = level.get('template'), level.get('index')
        if isinstance(template, str) and template in floors and type(index) is int:
            order.setdefault(template, []).append(index)
    return sorted(((t, sorted(i)) for t, i in order.items()), key=lambda item: item[1][0])


def _rooms(model, template):
    floor = (model.get('floors') or {}).get(template)
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    return [r for r in rooms if isinstance(r, dict)] if isinstance(rooms, list) else []


def _overlap(a, b):
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    d = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w * d if w > 0 and d > 0 else 0.0


def _where(dx, dy):
    """«0.5 م نحو الغرب و1 م نحو الجنوب»: x grows to the east, y to the south."""
    parts = []
    if abs(dx) > 1e-6:
        parts.append(_fmt(abs(dx)) + ' م نحو ' + ('الشرق' if dx > 0 else 'الغرب'))
    if abs(dy) > 1e-6:
        parts.append(_fmt(abs(dy)) + ' م نحو ' + ('الجنوب' if dy > 0 else 'الشمال'))
    return ' و'.join(parts)


def mismatches(model, *, locked=(), keep=()):
    """Every core room drawn off its place on the lowest storey, one dict each:
    template, room_id, name, storey, base_storey, before, after, movable and,
    when it cannot be moved, ``reason`` (plain Arabic, the room in the plan's words)."""
    if not isinstance(model, dict) or not isinstance(model.get('floors'), dict):
        return []
    locked = {tuple(r) for r in locked or () if isinstance(r, (list, tuple)) and len(r) == 2}
    keep = {tuple(r) for r in keep or () if isinstance(r, (list, tuple)) and len(r) == 2}
    storeys = _storeys(model)
    if len(storeys) < 2:
        return []
    groups = {}
    for template, indices in storeys:
        for room in _rooms(model, template):
            if _is_core(room) and _rect(room):
                groups.setdefault(_key(room), []).append((template, indices, room))
    out = []
    for key, entries in groups.items():
        if len({e[0] for e in entries}) < 2:
            continue
        base_t, base_i, base_room = entries[0]
        base = _rect(base_room)
        for template, indices, room in entries[1:]:
            rect = _rect(room)
            if template == base_t or rect == base:
                continue
            name = _name(room) or _name(base_room) or ('الدرج' if _is_stair(room) else 'المصعد')
            row = {'template': template, 'room_id': room.get('id'), 'name': name,
                   'storey': floors_text(indices, model), 'base_storey': floor_name(base_i[0], model),
                   'before': rect, 'after': list(base), 'movable': False, 'key': key}
            head = '«' + name + '» في ' + row['storey'] + ' ليس فوق موضعه في ' + row['base_storey']
            if _is_stair(room) or _is_stair(base_room):
                row['reason'] = (head + '، ولم يُنقل تلقائيًا: قلبات الدرج وبساطه وأبوابه مرسومة من غرفته. '
                                 'انقله من محرر الغرف.')
            elif (template, room.get('id')) in locked:
                row['reason'] = head + '، ولم يُنقل لأنك وضعته في موضعه هذا بنفسك.'
            elif (abs(rect[2] - base[2]) > SIZE_TOL_M or abs(rect[3] - base[3]) > SIZE_TOL_M) and (
                    (template, room.get('id')) in keep):
                row['reason'] = (head + '، ولم يُنقل لأن مقاسه هنا مقاس ذكرتَه، ويختلف عن مقاسه في '
                                 + row['base_storey'] + '.')
            elif any(room.get(k) for k in LAID_OUT):
                row['reason'] = head + '، ولم يُنقل لأن فيه تجهيزات مرسومة على جدرانه.'
            else:
                taken = [r for r in _rooms(model, template)
                         if r is not room and _rect(r) and _overlap(_rect(r), base) > OVERLAP_M2]
                if taken:
                    names = '، '.join('«' + (_name(r) or 'غرفة') + '»' for r in taken[:3])
                    row['reason'] = (head + '، ولم يُنقل لأن موضعه في هذا الدور فيه ' + names + '. '
                                     'انقل أحدهما من محرر الغرف.')
                else:
                    row['movable'] = True
            out.append(row)
    return out


def note(row):
    """The review's words for one core drawn off its place."""
    if row.get('reason'):
        return row['reason']
    return ('«' + row['name'] + '» في ' + row['storey'] + ' ليس فوق موضعه في ' + row['base_storey']
            + '، ويمكن نقله إليه دون تغيير مقاسه.')


def align_cores(model, requirements=None, brief='', *, locked=(), disclose=True, keep=(), records=None):
    """(model, notes): ``model`` with every movable upper lift or shaft put over its
    place on the lowest storey, one owner note per move. ``records`` (a list) gets
    one row per move: template, room_id, name, storey, before, after. ``disclose``
    writes the notes in meta.assumptions too. The model given is never changed."""
    rows = [r for r in mismatches(model, locked=locked, keep=keep) if r['movable']]
    if not rows:
        return model, []
    candidate = copy.deepcopy(model)
    notes = []
    for row in rows:
        room = next((r for r in _rooms(candidate, row['template']) if r.get('id') == row['room_id']), None)
        if room is None:
            continue
        before, after = row['before'], row['after']
        room['rect'] = list(after)
        resized = abs(before[2] - after[2]) > 1e-6 or abs(before[3] - after[3]) > 1e-6
        text = ('نُقل «' + row['name'] + '» في ' + row['storey'] + ' ' + _where(after[0] - before[0], after[1] - before[1])
                + ' ليقع فوق موضعه في ' + row['base_storey'] + ' تمامًا، لأن العمود يمرّ خلال البلاطات. '
                + ('وصار مقاسه كمقاسه في ' + row['base_storey'] + '.' if resized else 'لم يتغير مقاسه.'))
        notes.append(text)
        if isinstance(records, list):
            records.append({'template': row['template'], 'room_id': row['room_id'], 'name': row['name'],
                            'storey': row['storey'], 'before': list(before), 'after': list(after), 'text': text})
    if not notes:
        return model, []
    if disclose:
        meta = candidate.setdefault('meta', {})
        if isinstance(meta, dict) and isinstance(meta.setdefault('assumptions', []), list):
            meta['assumptions'].extend(notes)
    return candidate, notes
