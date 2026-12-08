"""A bedroom given its own bathroom across the end of a corridor (owner, 2026-12-08).

Live (the owner's laptop, draft 3 of a two-storey villa): the brief asks for one
bedroom with a private bathroom. The master bedroom's bathroom was drawn on the
far side of the upper corridor, facing the bedroom across the corridor's last
3 m, with both doors opening onto the corridor. The bathroom was not private, so
the review held the draft with one blocking note (the en-suite count, 0 of 1),
and a chat edit asking for it was refused.

``pull_ensuite`` closes that gap with no provider call. When a confirmed
``ensuite_bedroom_count`` is short, and a bedroom with no private bathroom faces
a bathroom across the END of a corridor, the bathroom takes that end of the
corridor up to the bedroom's wall:

- the corridor gets shorter at that end and keeps at least ``MIN_LEFT_M``;
- the bathroom grows across the corridor's depth, so its clear size grows;
- its door now opens from the bedroom, at the place its old door was;
- a bedroom door that opened onto the part taken moves to what is left of the
  corridor, nearest where it was.

Nothing changes when a room involved is locked or has a size the owner stated
or a confirmed program fixes, when the storey has a stair variant, when a door
or window would be covered or left on no wall, when no other shared bathroom
would be left, or when the bedroom would have no door to the corridor. A change
is kept only if the en-suite count grows and the review adds no note of any
kind; the model given is never changed.
"""
from __future__ import annotations

import copy

import acs_villa_program as V
from acs_plan_voids import (DOOR_H, EPS, _blocking, _confirmed, _floors, _fmt, _groups, _ids, _movable,
                            _name, _num, _rect, _rooms, _taken, _unique)
from acs_residential_access import OPPOSITE, edge

METRIC = 'ensuite_bedroom_count'
MIN_LEFT_M = 1.2        # the shortest corridor left after its end is taken
END_CLEAR_M = 0.25      # wall kept between a moved bedroom door and the end of its run
CORNER_M = 0.1          # wall kept between the new bathroom door and a corner
CLEAR_M = 0.1           # wall kept between a moved door and another opening
MAX_STEPS = 4
MISMATCH = 'REQUIREMENT_MISMATCH'
PLACED = ('furniture', 'objects', 'points')
# Room kinds read the way the server reads them (acs_villa_program). acs_dwelling_zoning
# words them the same, but it is the designer's sandbox check, and no server module
# imports it (test_typology_packs).
NOT_FAMILY_WORDS = ('خادم', 'عامل', 'سائق', 'ضيوف', 'ضيف', 'maid', 'driver', 'guest')
GUEST_BATH_ROLES = frozenset({'guest_wc', 'guest_toilet', 'powder', 'powder_room'})
GUEST_BATH_WORDS = ('ضيوف', 'ضيف', 'guest', 'مجلس', 'رجال', 'نساء', 'majlis')
CORRIDOR_ROLES = frozenset({'corridor', 'hallway', 'passage'})
NOT_CORRIDOR_ROLES = frozenset({'stairs', 'stair', 'elevator', 'lift', 'service_elevator', 'shaft', 'duct'})


def _said(room):
    name = room.get('name')
    return V._norm(name) if isinstance(name, str) else ''


def _family_bed(room):
    """A family bedroom: not a maid's, driver's or guest bedroom."""
    return V.role(room) in V.BED_ROLES and not any(w in _said(room) for w in NOT_FAMILY_WORDS)


def _master(room):
    return _family_bed(room) and V.master(room)


def _corridor(room):
    """A corridor by its role, or a passage named «ممر» that is not a bathroom, bedroom,
    stair, lift or majlis."""
    role = V.role(room)
    if role in CORRIDOR_ROLES:
        return True
    if role in V.BATH_ROLES or role in V.BED_ROLES or role in NOT_CORRIDOR_ROLES or role.startswith('majlis'):
        return False
    return 'ممر' in _said(room)


def _guest_named(bath):
    """A WC named for guests, or for the majlis it serves («دورة مياه المجلس»)."""
    return V.role(bath) in GUEST_BATH_ROLES or any(w in _said(bath) for w in GUEST_BATH_WORDS)


def _wanted(model, requirements):
    """How many more bedrooms the requirements want with a private bathroom, or 0."""
    rows = [r for r in requirements or [] if isinstance(r, dict) and r.get('metric') == METRIC
            and type(r.get('expected')) is int and r.get('source') != 'unknown']
    if not rows:
        return 0
    actual = V.ensuite_bedroom_count(model)
    if actual is None:
        return 0
    return max(0, max(r['expected'] for r in rows) - actual)


def _width(op):
    w = op.get('width', op.get('w', 0.9))
    return float(w) if _num(w) and w > 0 else 0.9


def _on(room, side, keys=('doors', 'windows')):
    """[(key, opening, lo, hi)] of the openings on one edge, in plan coordinates."""
    _, origin, _ = edge(room, side)
    out = []
    for key in keys:
        for op in room.get(key) or []:
            if isinstance(op, dict) and op.get('edge') == side and _num(op.get('offset')):
                c = origin + op['offset']
                out.append((key, op, c - _width(op) / 2, c + _width(op) / 2))
    return out


def _cuts(a, b, lo, hi):
    return min(b, hi) - max(a, lo) > EPS


def _private(rooms):
    return {id(b) for b in (V.private_bedroom(r, rooms) for r in rooms if V.role(r) in V.BATH_ROLES)
            if b is not None}


def _shared_baths(rooms, unit):
    """Bathrooms of one dwelling that no bedroom holds as its own."""
    return [r for r in rooms if V.role(r) in V.BATH_ROLES and r.get('unit_id') == unit
            and V.private_bedroom(r, rooms) is None]


def _master_waits(model):
    """A master bedroom somewhere in the model still has no private bathroom: the
    brief's en-suite is the master's, so no other bedroom is given one first."""
    for template in model.get('floors') or {}:
        rooms = [r for r in _rooms(model, template) if isinstance(r, dict) and _rect(r)]
        private = _private(rooms)
        if any(_master(r) and id(r) not in private for r in rooms):
            return True
    return False


def _candidates(rooms, masters_only=False):
    """(bed, side, corridor, bath, lo, hi, at_hi): a bedroom without a private bathroom,
    a corridor along its ``side`` and a bathroom on the corridor's far side whose
    whole wall [lo, hi] faces the bedroom at one end of the corridor."""
    private = _private(rooms)
    beds = [r for r in rooms if _rect(r) and _family_bed(r) and id(r) not in private
            and (_master(r) or not masters_only)]
    beds.sort(key=lambda b: (not _master(b), -(_rect(b)[2] * _rect(b)[3])))
    for bed in beds:
        for side in ('N', 'S', 'W', 'E'):
            opp = OPPOSITE[side]
            bline, blo, bhi = edge(bed, side)
            for cor in rooms:
                if cor is bed or not _rect(cor) or not _corridor(cor) or cor.get('unit_id') != bed.get('unit_id'):
                    continue
                cline, clo, chi = edge(cor, opp)
                if abs(cline - bline) > EPS or not _cuts(blo, bhi, clo, chi):
                    continue
                far, _, _ = edge(cor, side)
                for bath in rooms:
                    if (bath is bed or bath is cor or not _rect(bath) or V.role(bath) not in V.BATH_ROLES
                            or _guest_named(bath) or bath.get('unit_id') != bed.get('unit_id')
                            or V.private_bedroom(bath, rooms) is not None):
                        continue
                    aline, alo, ahi = edge(bath, opp)
                    if abs(aline - far) > EPS:
                        continue
                    if alo < max(blo, clo) - EPS or ahi > min(bhi, chi) + EPS:
                        continue
                    at_lo, at_hi = abs(alo - clo) <= EPS, abs(ahi - chi) <= EPS
                    if at_lo != at_hi:
                        yield bed, side, cor, bath, alo, ahi, at_hi


def _door_centre(first, last, near, taken):
    """The centre in [first, last] nearest ``near`` whose door keeps CLEAR_M from ``taken``."""
    if last < first - EPS:
        return None
    from_near = min(max(near, first), last)
    tries = [from_near] + [from_near + sign * 0.05 * k for k in range(1, 400) for sign in (1, -1)]
    for c in tries:
        if first - EPS <= c <= last + EPS and all(
                c + half + CLEAR_M <= a + EPS or c - half - CLEAR_M >= b - EPS for half, a, b in taken):
            return round(c, 6)
    return None


def _apply(model, template, bed_id, side, cor_id, bath_id, lo, hi, at_hi):
    """``model`` changed in place; (the bathroom, the corridor, the bedroom) or None."""
    rooms = _rooms(model, template)
    find = {r.get('id'): r for r in rooms if isinstance(r, dict)}
    bed, cor, bath = find.get(bed_id), find.get(cor_id), find.get(bath_id)
    opp = OPPOSITE[side]
    along = 'x' if side in ('N', 'S') else 'z'        # the corridor's length runs along this axis
    across = 'z' if along == 'x' else 'x'             # the bathroom grows along this one
    end = ('E' if along == 'x' else 'S') if at_hi else ('W' if along == 'x' else 'N')
    strip = hi - lo
    cx, cz, cw, cd = _rect(cor)
    length, depth = (cw, cd) if along == 'x' else (cd, cw)
    if length - strip < MIN_LEFT_M - EPS:
        return None
    # The corridor's end wall and the part taken hold no opening; nothing in it is laid out from its box.
    if _on(cor, end) or any(_cuts(a, b, lo, hi) for _, _, a, b in _on(cor, side, ('windows',))):
        return None
    if any(_cuts(a, b, lo, hi) and not (a >= lo - EPS and b <= hi + EPS) for _, _, a, b in _on(cor, opp, ('doors',))):
        return None                                   # a door straddles the line the bathroom's wall takes
    if any(_cuts(a, b, lo, hi) and not (a >= lo - EPS and b <= hi + EPS) for _, _, a, b in _on(cor, side, ('doors',))):
        return None
    if not _movable(cor, along):
        return None
    # The bathroom: every door on the wall it shares with the corridor, no window there.
    bath_doors = [(op, a, b) for key, op, a, b in _on(bath, opp, ('doors',))]
    if not bath_doors or len(bath_doors) != len([d for d in bath.get('doors') or [] if isinstance(d, dict)]):
        return None
    if _on(bath, opp, ('windows',)):
        return None
    shift_bath = side in ('S', 'E')                   # the bathroom grows towards its own origin
    if shift_bath and not _movable(bath, across):
        return None
    # The bedroom: no window onto the part taken; its doors there move to the corridor left.
    if any(_cuts(a, b, lo, hi) for _, _, a, b in _on(bed, side, ('windows',))):
        return None
    moved = [(op, a, b) for _, op, a, b in _on(bed, side, ('doors',)) if _cuts(a, b, lo, hi)]
    if any(not (a >= lo - EPS and b <= hi + EPS) for _, a, b in moved):
        return None
    for key in PLACED:
        for item in cor.get(key) or []:
            if key != 'points' and isinstance(item, dict) and _num(item.get(along)):
                where = (cx if along == 'x' else cz) + item[along]
                if lo - EPS <= where <= hi + EPS:
                    return None                       # furniture in the part taken
    used = _ids(model)
    old_centre = (bath_doors[0][1] + bath_doors[0][2]) / 2
    old_width = _width(bath_doors[0][0])
    old_bed_centre = (moved[0][1] + moved[0][2]) / 2 if moved else None
    # 1. The corridor gets shorter at its end.
    gone = {id(op) for _, op, a, b in _on(cor, opp, ('doors',)) + _on(cor, side, ('doors',)) if _cuts(a, b, lo, hi)}
    cor['doors'] = [op for op in cor.get('doors') or [] if id(op) not in gone]
    if at_hi:
        rect = [cx, cz, cw - strip, cd] if along == 'x' else [cx, cz, cw, cd - strip]
    else:
        rect = [cx + strip, cz, cw - strip, cd] if along == 'x' else [cx, cz + strip, cw, cd - strip]
        for key in ('doors', 'windows'):
            for op in cor.get(key) or []:
                if isinstance(op, dict) and op.get('edge') in ((('N', 'S') if along == 'x' else ('W', 'E'))) \
                        and _num(op.get('offset')):
                    op['offset'] = round(op['offset'] - strip, 6)
    left = length - strip
    for key in PLACED:
        items = cor.get(key)
        if not isinstance(items, list):
            continue
        kept = []
        for item in items:
            if isinstance(item, dict) and _num(item.get(along)):
                value = item[along] - (0 if at_hi else strip)
                if value < -EPS or value > left + EPS:
                    continue                          # a light point in the part taken
                item[along] = round(value, 6)
            kept.append(item)
        cor[key] = kept
    cor['rect'] = [round(v, 6) for v in rect]
    # 2. The bathroom grows across the corridor's depth up to the bedroom's wall.
    bx, bz, bw, bd = _rect(bath)
    if side == 'N':
        grown = [bx, bz, bw, bd + depth]
    elif side == 'S':
        grown = [bx, bz - depth, bw, bd + depth]
    elif side == 'W':
        grown = [bx, bz, bw + depth, bd]
    else:
        grown = [bx - depth, bz, bw + depth, bd]
    bath['rect'] = [round(v, 6) for v in grown]
    bath['doors'] = []
    if shift_bath:
        for key in ('windows',):
            for op in bath.get(key) or []:
                if isinstance(op, dict) and op.get('edge') in (('W', 'E') if across == 'z' else ('N', 'S')) \
                        and _num(op.get('offset')):
                    op['offset'] = round(op['offset'] + depth, 6)
        for key in PLACED:
            for item in bath.get(key) or []:
                if isinstance(item, dict) and _num(item.get(across)):
                    item[across] = round(item[across] + depth, 6)
    # 3. The bedroom's doors onto the part taken are gone; the bathroom opens from the bedroom.
    bed['doors'] = [op for op in bed.get('doors') or [] if not any(op is m for m, _, _ in moved)]
    half = old_width / 2
    centre = min(max(old_centre, lo + CORNER_M + half), hi - CORNER_M - half)
    if hi - lo < old_width + 2 * CORNER_M - EPS:
        return None
    _, bed_origin, _ = edge(bed, side)
    _, bath_origin, _ = edge(bath, opp)
    pair = _unique(str(bed_id) + '_to_' + str(bath_id), used)
    bed['doors'].append({'id': pair, 'edge': side, 'width': old_width, 'height': DOOR_H,
                         'offset': round(centre - bed_origin, 6), 'material': 'wood'})
    bath['doors'].append({'id': _unique(str(bath_id) + '_to_' + str(bed_id), used), 'edge': opp, 'width': old_width,
                          'height': DOOR_H, 'offset': round(centre - bath_origin, 6), 'material': 'wood'})
    # 4. A bedroom left with no door onto the corridor gets one on what is left of it.
    _, blo, bhi = edge(bed, side)
    _, clo, chi = edge(cor, opp)
    run_lo, run_hi = max(blo, clo), min(bhi, chi)
    if moved and not any(_cuts(a, b, run_lo, run_hi) for _, _, a, b in _on(bed, side, ('doors',))):
        width = _width(moved[0][0])
        taken = [(width / 2, a, b) for _, _, a, b in _on(bed, side) + _on(cor, opp)]
        c = _door_centre(run_lo + END_CLEAR_M + width / 2, run_hi - END_CLEAR_M - width / 2, old_bed_centre, taken)
        if c is None:
            return None
        _, cor_origin, _ = edge(cor, opp)
        material = moved[0][0].get('material') or 'wood'
        height = moved[0][0].get('height') if _num(moved[0][0].get('height')) else DOOR_H
        bed['doors'].append({'id': _unique(str(bed_id) + '_to_' + str(cor_id), used), 'edge': side, 'width': width,
                             'height': height, 'offset': round(c - bed_origin, 6), 'material': material})
        cor['doors'].append({'id': _unique(str(cor_id) + '_to_' + str(bed_id), used), 'edge': opp, 'width': width,
                             'height': height, 'offset': round(c - cor_origin, 6), 'material': material})
    if not any(isinstance(d, dict) for d in bed['doors'] if d.get('id') != pair):
        return None                                   # the bedroom would open only into its bathroom
    return bath, cor, bed


def _clear_text(model, room):
    try:
        import acs_room_dimensions as RD
        w, d = RD.clear_room_size(room, model)
        return _fmt(round(w, 2)) + ' × ' + _fmt(round(d, 2))
    except Exception:
        x, z, w, d = _rect(room)
        return _fmt(w) + ' × ' + _fmt(d)


def _roofed(before, candidate):
    """The automatic roof kept in step with the changed top storey, as an edit does."""
    import acs_roof
    try:
        return acs_roof.carry_auto_roof(before, candidate)
    except ValueError:
        return None


def pull_ensuite(model, requirements=None, brief='', *, locked=(), disclose=True):
    """(model, notes): ``model`` with a bathroom made private to the bedroom it faces
    across a corridor's end, while the confirmed en-suite count is short, and one
    owner note per change. The model given is never changed; with nothing to change
    it is returned as it is, with no notes. ``disclose`` writes the notes in
    meta.assumptions too (a new generation)."""
    if not isinstance(model, dict) or not isinstance(model.get('floors'), dict):
        return model, []
    requirements = requirements if isinstance(requirements, list) else []
    try:
        if _wanted(model, requirements) <= 0:
            return model, []
    except Exception:
        return model, []
    locked = {tuple(ref) for ref in locked or () if isinstance(ref, (list, tuple)) and len(ref) == 2}
    base = _blocking(model, brief, requirements)
    if base is None:
        return model, []
    confirmed = _confirmed(model, requirements, brief)
    groups = _groups(model)
    current, notes, tried = model, [], set()
    for _ in range(MAX_STEPS):
        if _wanted(current, requirements) <= 0:
            break
        step = None
        for template in list(current['floors']):
            members = groups.get(template, [template])
            if len(members) > 1 or any(lv.get('kind') == 'roof' for lv in current.get('levels') or []
                                       if isinstance(lv, dict) and lv.get('template') == template):
                continue
            rooms = [r for r in _rooms(current, template) if isinstance(r, dict) and _rect(r)]
            unique = {r.get('id') for r in rooms}
            if len(unique) != len(rooms):
                continue
            for bed, side, cor, bath, lo, hi, at_hi in _candidates(rooms, _master_waits(current)):
                key = (template, bed.get('id'), cor.get('id'), bath.get('id'))
                if key in tried:
                    continue
                tried.add(key)
                if any((template, r.get('id')) in locked for r in (bed, cor, bath)):
                    continue
                if (template, cor.get('id')) in confirmed or (template, bath.get('id')) in confirmed:
                    continue
                if not [r for r in _shared_baths(rooms, bath.get('unit_id')) if r is not bath]:
                    continue
                candidate = copy.deepcopy(current)
                done = _apply(candidate, template, bed.get('id'), side, cor.get('id'), bath.get('id'), lo, hi, at_hi)
                if done is None:
                    continue
                roofed = _roofed(current, candidate)
                if roofed is None:
                    continue
                before_count = V.ensuite_bedroom_count(current) or 0
                if (V.ensuite_bedroom_count(roofed) or 0) <= before_count:
                    continue
                after = _blocking(roofed, brief, requirements)
                if after is None or after[MISMATCH] >= base[MISMATCH] or any(
                        n > base[code] for code, n in after.items()):
                    continue
                grown = next(r for r in _rooms(roofed, template) if r.get('id') == bath.get('id'))
                note = ('صار «' + _name(bath) + '» خاصًّا بـ«' + _name(bed) + '» في ' + _floors(roofed, members)
                        + ': امتدّ الحمام فوق آخر ' + _fmt(round(hi - lo, 2)) + ' م من «' + _name(cor)
                        + '» حتى جدار الغرفة فصار مقاسه الصافي ' + _clear_text(roofed, grown)
                        + ' م، وبابه الآن من الغرفة لا من الممر'
                        + ('، وانتقل باب الغرفة إلى ما بقي من الممر' if any(
                            str(d.get('id', '')).startswith(str(bed.get('id')) + '_to_' + str(cor.get('id')))
                            for d in done[2].get('doors') or []) else '')
                        + '. لم يتغير مقاس غرفة أخرى.')
                step = (roofed, after, note)
                break
            if step:
                break
        if step is None:
            break
        current, base, note = step
        notes.append(note)
    if not notes:
        return model, []
    if disclose:
        meta = current.setdefault('meta', {})
        if isinstance(meta, dict) and isinstance(meta.setdefault('assumptions', []), list):
            meta['assumptions'].extend(notes)
    return current, notes
