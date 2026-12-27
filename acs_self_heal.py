"""The same free repairs on every path, each one recorded (FB-35: D1-63, D1-65).

A plan from the quick generator, the AI designer, an imported or uploaded drawing,
a chat edit or the room editor is given the same free, deterministic repairs
before it is saved, then the same review (acs_workspace_service.review_gate):

0. a door or window without a height given the stated default (complete_openings);
1. a lift or shaft put back over its place below (acs_core_align);
2. a stair room a few centimetres short of its stair widened by moving the one wall
   between it and the room beside it, on every storey of its core
   (acs_residential_generation.widen_stair_rooms, FB-12);
3. a stair door slid onto its landing, and onto the end of the stair room the flight
   continues to on the storey it joins (acs_residential_generation.land_stair_doors);
4. floor no room covers joined, made a store or named a light well (acs_plan_voids);
5. a bathroom across a corridor's end made a bedroom's own (acs_ensuite_repair);
6. a room entered only through a bathroom given a door from the hall, straight or
   through its dressing room (acs_reach_door);
7. on a new designer draft with a hall junction, slide the obstructed bedroom leaf;
8. an outer wall drawn with its centre on a stated setback moved in by the half that
   stands over the line (acs_setback_line).

``heal`` runs them in that order for at most REPAIR_ROUNDS rounds, stopping as soon
as a round changes nothing. A step's change is kept only when the review then
blocks on fewer findings and on no kind it blocked on less: FB-15's rule. No
provider call is made; no budget is touched.

Every kept change writes one row in the version's record, ``meta.repairs``: what
was repaired, where (the storey and the room in the plan's own words), its size or
place before and after, and the rule that asked for it. A change that would alter
what the owner stated (a clear room size, a count, «بدون …») is never applied
silently: it is written as a proposal (status ``proposed``) with the change it
would make, and applied only on the owner's yes (accept_repair). A core that
cannot be moved is written with why (status ``not_possible``); its finding stays.

A plan read from the owner's own file is his drawing, so his stated requirement
(GM decision, FB-35): there ``heal(..., hold=True)`` applies nothing; every change
that would help (a room moved, resized or added, a shaft or a door moved) is a
proposal for his yes, and the version keeps his rooms as read.

The rows carry plain Arabic for the page (``view_rows``); the codes and room ids
in them are for the server only and are never shown.
"""
from __future__ import annotations

import copy
import math
from collections import Counter

REPAIR_ROUNDS = 3
META_KEY = 'repairs'
STEPS = ('opening', 'core', 'stair_room', 'stair_door', 'void', 'ensuite', 'fall_door', 'reach_door', 'door_junction', 'setback')
# The rule each repair answers, in the owner's words.
RULES = {
    'opening': 'لكل باب ونافذة ارتفاع مذكور',
    'core': 'عمود المصعد أو المنور في الموضع نفسه في كل دور',
    'stair_room': 'غرفة الدرج تتسع لدرج بقلبتين وبسطة دور',
    'stair_door': 'باب الدرج يفتح على بسطة الدور لا على الدرجات',
    'void': 'لا أرض داخل المبنى لا تغطيها غرفة',
    'ensuite': 'غرفة نوم طلبتَ لها حمامًا خاصًّا يُدخل إليه منها',
    'fall_door': 'لا يفتح باب في دور علوي على الفراغ',
    'reach_door': 'لا يُدخل إلى غرفة عبر حمام',
    'overlap': 'لا تتداخل غرفتان',
    'slip': 'كل جدار على خطه: لا يدخل في الغرفة المجاورة ولا يتجاوز حد الأرض',
    'truck_court': 'ساحة الشاحنات أمام أبواب التحميل',
    'door_junction': 'عرض باب غرفة النوم خالٍ من تقاطعات الممر',
    'setback': 'الارتداد الذي طلبتَه يُقاس إلى وجه الجدار الخارجي',
    'owner': 'تصحيح طلبتَه من المراجعة',
    'correction': 'ملاحظة كانت تمنع اعتماد التصميم، صُحّحت قبل حفظه',
}
# The review finding each repair answers (server only).
FINDINGS = {'opening': 'OPENING_INCOMPLETE', 'core': 'VERTICAL_CORE_MISMATCH', 'stair_room': 'STAIR_ROOM_SHORT', 'stair_door': 'STAIR_DOOR_ON_FLIGHT',
            'void': 'PLAN_INTERIOR_VOID', 'ensuite': 'REQUIREMENT_MISMATCH', 'overlap': 'ROOM_OVERLAP',
            'fall_door': 'PLOT_UPPER_EXTERIOR_DOOR', 'reach_door': 'RESIDENTIAL_ACCESS_DISCONNECTED',
            'truck_court': 'WAREHOUSE_TRUCK_COURT', 'door_junction': 'BEDROOM_DOOR_JUNCTION',
            'setback': 'REQUIREMENT_MISMATCH'}
WALLS = {'N': 'الشمالي', 'S': 'الجنوبي', 'E': 'الشرقي', 'W': 'الغربي'}
STATUS_WORDS = {'applied': 'صُحّح', 'proposed': 'ينتظر موافقتك', 'not_possible': 'لم يُصحَّح'}
# Why every change to a plan read from his file waits for him.
DRAWING = 'هذا المخطط مقروء من ملفك، فلا يتغير فيه شيء إلا بموافقتك'
# A change made says what was done; a change proposed says what would be done.
VERBS = {
    False: {'moved': 'نُقل ', 'nudged': 'عُدّل جدار ', 'same': 'ولم يتغير', 'became': 'صار', 'was': ' بعد أن كان ', 'changed': 'تغيّر',
            'added': 'أُضيف ', 'removed': 'أُزيل ', 'door': 'انتقل باب ', 'doors': 'تغيّرت أبواب ',
            'pulled': 'أُدخل ', 'filled': 'أُكمل '},
    True: {'moved': 'يُنقل ', 'nudged': 'يُعدَّل جدار ', 'same': 'ولا يتغير', 'became': 'يصير', 'was': ' بدل ', 'changed': 'يتغيّر',
           'added': 'يُضاف ', 'removed': 'يُزال ', 'door': 'ينتقل باب ', 'doors': 'تتغيّر أبواب ',
           'pulled': 'يُدخل ', 'filled': 'يُكمل '},
}
MOVE_EPS = 1e-6
SIZE_EPS = 0.01


def complete_openings(model, requirements=None, brief='', *, locked=(), disclose=True):
    """(model, notes): every door and window whose height is not written given the stated
    default, as the approved 3D would give it, said once in meta.assumptions."""
    from acs_agent_designer import fill_opening_defaults
    locked = {tuple(r) for r in locked or ()}
    candidate = copy.deepcopy(model)
    before = list((candidate.get('meta') or {}).get('assumptions') or [])
    for template, floor in (candidate.get('floors') or {}).items():
        for room in (floor or {}).get('rooms') or []:
            for opening in (o for kind in ('doors', 'windows') for o in room.get(kind) or [] if isinstance(o, dict)):
                for key in ('h', 'height') if (template, room.get('id')) not in locked else ():
                    if key in opening and opening[key] is None:
                        del opening[key]                # «height»: nothing is no height
    fill_opening_defaults(candidate, lead='لم يحدّد المخطط', only=lambda template, room, opening:
                          opening.get('h') is None and opening.get('height') is None
                          and (template, room.get('id')) not in locked)
    notes = [a for a in (candidate.get('meta') or {}).get('assumptions') or [] if a not in before]
    return (candidate, notes) if notes else (model, [])


def _step(name):
    if name == 'opening':
        return complete_openings
    if name == 'core':
        from acs_core_align import align_cores
        return align_cores
    if name == 'stair_room':
        from acs_residential_generation import widen_stair_rooms
        return widen_stair_rooms
    if name == 'stair_door':
        from acs_residential_generation import land_stair_doors
        return land_stair_doors
    if name == 'fall_door':
        from acs_reach_door import close_fall_door
        return close_fall_door
    if name == 'reach_door':
        from acs_reach_door import open_door
        return open_door
    if name == 'door_junction':
        from acs_door_junction import slide
        return slide
    if name == 'setback':
        from acs_setback_line import pull_in
        return pull_in
    if name == 'void':
        from acs_plan_voids import close_voids
        return close_voids
    from acs_ensuite_repair import pull_ensuite
    return pull_ensuite


def steps():
    """[(name, step)] in the order they are tried."""
    return [(name, _step(name)) for name in STEPS]


def _review(model, requirements, brief):
    """The review's blocking findings by code (acs_plan_review), or None."""
    from acs_plan_voids import _blocking
    return _blocking(model, brief, requirements)


def split_layouts(before, after):
    """{layout: the one it was copied from}: the layouts a step gave storeys of ``before`` that shared one
    (acs_plot_rules.drop_fall_doors)."""
    used = {lv.get('index'): lv.get('template') for lv in _levels(before)}
    had = before.get('floors') if isinstance(before.get('floors'), dict) else {}
    out = {}
    for template in after.get('floors') or {}:
        of = {used.get(lv.get('index')) for lv in _levels(after) if lv.get('template') == template}
        if template not in had and len(of) == 1 and of <= set(had):
            out[template] = of.pop()
    return out


def drawn_apart(before, after):
    """``before`` with the storeys ``after`` gives layouts of their own drawn apart too, and nothing else changed;
    None where it gives none. The review tells a layout's finding once however many storeys share it, so a door taken
    from one storey is judged against this: a bedroom without a window, told for both storeys, had the free removal
    refused as one finding more, and a paid correction asked for the door (26 Dec 2026)."""
    own = split_layouts(before, after)
    if not own:
        return None
    plan, use = copy.deepcopy(before), {lv.get('index'): lv.get('template') for lv in _levels(after)}
    for template, of in own.items():
        plan['floors'][template] = copy.deepcopy(before['floors'][of])
    left = {lv.get('template') for lv in _levels(plan)}
    for level in _levels(plan):
        if use.get(level.get('index')) in own:
            level['template'] = use[level.get('index')]
    # A layout no storey uses any more is not a fault of ``before``: told as one, it took the place of the stop
    # the correction repaired, and a paid correction was thrown away for it (27 Dec 2026).
    left -= {lv.get('template') for lv in _levels(plan)}
    plan['floors'] = {k: v for k, v in plan['floors'].items() if k not in left}
    return plan


def _fewer(after, before):
    return (after is not None and sum(after.values()) < sum(before.values())
            and all(n <= before.get(code, 0) for code, n in after.items()))


# ── geometry words ──────────────────────────────────────────────────────

def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def _rect(room):
    r = room.get('rect') if isinstance(room, dict) else None
    if isinstance(r, list) and len(r) == 4 and all(_num(v) for v in r):
        return [float(v) for v in r]
    return None


def _fmt(v):
    text = ('%.2f' % v).rstrip('0').rstrip('.')
    return '0' if text in ('-0', '') else text


def _size(sides):
    """A clear size, «4.8 × 3.8 م»: between the finished inside faces of the walls."""
    return _fmt(sides[0]) + ' × ' + _fmt(sides[1]) + ' م'


def _clear(model, room):
    """(clear w, clear d) of ``room`` as the sheets give it (acs_room_dimensions), or None."""
    if not isinstance(room, dict) or _rect(room) is None:
        return None
    try:
        import acs_room_dimensions as RD
        w, d = RD.clear_room_size(room, model)
        return [round(float(w), 3), round(float(d), 3)]
    except Exception:
        return None


def _place(rect):
    return ('موضعه ' + _fmt(rect[0]) + ' م من الحد الغربي للأرض و' + _fmt(rect[1])
            + ' م من حدها الشمالي (إلى محور جداره)')


def _toward(dx, dy):
    parts = []
    if abs(dx) > MOVE_EPS:
        parts.append(_fmt(abs(dx)) + ' م نحو ' + ('الشرق' if dx > 0 else 'الغرب'))
    if abs(dy) > MOVE_EPS:
        parts.append(_fmt(abs(dy)) + ' م نحو ' + ('الجنوب' if dy > 0 else 'الشمال'))
    return ' و'.join(parts)


def _door_words(door):
    wall = WALLS.get(str(door.get('edge')), 'جداره')
    return 'باب على الجدار ' + wall + ' عند ' + _fmt(float(door.get('offset') or 0)) + ' م من طرفه'


def _name(room):
    name = room.get('name') if isinstance(room, dict) else None
    return name.strip()[:60] if isinstance(name, str) and name.strip() else 'غرفة'


def _levels(model):
    return [lv for lv in model.get('levels') or [] if isinstance(lv, dict)]


def _storey(model, templates):
    from acs_storey_names import floors_text
    indices = sorted({lv['index'] for lv in _levels(model) if lv.get('template') in templates
                      and lv.get('kind') != 'roof' and type(lv.get('index')) is int})
    return floors_text(indices, model) or 'المخطط'


def _rooms(model, template):
    floor = (model.get('floors') or {}).get(template) if isinstance(model.get('floors'), dict) else None
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    return {r.get('id'): r for r in rooms if isinstance(r, dict)} if isinstance(rooms, list) else {}


def _doors(room):
    """{id: (wall, offset, width)}; a door written with no id is known by its place."""
    placed = [(d.get('id'), (d.get('edge'), d.get('offset'), d.get('width')))
              for d in room.get('doors') or [] if isinstance(d, dict)]
    return {(rid if rid else repr(at)): at for rid, at in placed}


def _heights(room):
    return [(kind, o.get('height'), o.get('sill')) for kind in ('doors', 'windows')
            for o in room.get(kind) or [] if isinstance(o, dict)]


# ── what changed ────────────────────────────────────────────────────────

def changes(before, after):
    """The room-level changes from ``before`` to ``after``: one dict each (template,
    room_id, name, kind: moved | resized | added | removed | door | opening | shifted, before,
    after; ``gone``: every door of a room that lost more than one, and nothing else of its doors
    changed). A whole building moved as one is one change (``shifted``)."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return []
    from acs_roof import is_auto_roof_template
    out = []
    templates = [t for t in dict.fromkeys(list((before.get('floors') or {}).keys()) + list((after.get('floors') or {}).keys()))
                 if not is_auto_roof_template(before, t)]      # ACS builds that roof over the rooms: it only follows them
    shifts = set()
    used = {lv.get('index'): lv.get('template') for lv in _levels(before)}
    for template in templates:
        # A storey given its own copy of a shared layout is read against the layout it had.
        was = template if template in (before.get('floors') or {}) else next(
            (used.get(lv.get('index')) for lv in _levels(after) if lv.get('template') == template), template)
        old, new = _rooms(before, was), _rooms(after, template)
        for rid, room in new.items():
            if rid not in old:
                out.append({'template': template, 'room_id': rid, 'name': _name(room), 'kind': 'added',
                            'before': None, 'after': _rect(room), 'size_after': _clear(after, room)})
                continue
            a, b = _rect(old[rid]), _rect(room)
            if a and b and a != b:
                resized = abs(a[2] - b[2]) > MOVE_EPS or abs(a[3] - b[3]) > MOVE_EPS
                out.append({'template': template, 'room_id': rid, 'name': _name(room),
                            'kind': 'resized' if resized else 'moved', 'before': a, 'after': b,
                            'size_before': _clear(before, old[rid]), 'size_after': _clear(after, room)})
                shifts.add(None if resized else (round(b[0] - a[0], 6), round(b[1] - a[1], 6)))
            elif _doors(old[rid]) != _doors(room):
                was, now = _doors(old[rid]), _doors(room)
                moved = [(was[k], now[k]) for k in now if k in was and was[k] != now[k]]
                moved += [(None, now[k]) for k in now if k not in was] + [(was[k], None) for k in was if k not in now]
                first = moved[0] if moved else (None, None)
                gone = [dict(zip(('edge', 'offset', 'width'), a)) for a, b in moved if b is None]
                out.append({'template': template, 'room_id': rid, 'name': _name(room), 'kind': 'door',
                            'before': dict(zip(('edge', 'offset', 'width'), first[0])) if first[0] else None,
                            'after': dict(zip(('edge', 'offset', 'width'), first[1])) if first[1] else None,
                            **({'gone': gone} if len(gone) == len(moved) > 1 else {})})
            elif _heights(old[rid]) != _heights(room):
                out.append({'template': template, 'room_id': rid, 'name': _name(room), 'kind': 'opening',
                            'before': None, 'after': None})
        for rid, room in old.items():
            if rid not in new:
                out.append({'template': template, 'room_id': rid, 'name': _name(room), 'kind': 'removed',
                            'before': _rect(room), 'after': None, 'size_before': _clear(before, room)})
    moved = [c for c in out if c['kind'] == 'moved']
    every = sum(len(_rooms(after, t)) for t in templates)
    if len(shifts) == 1 and None not in shifts and len(moved) == len(out) == every and every > 1:
        dx, dy = next(iter(shifts))
        return [{'template': None, 'room_id': None, 'name': 'المبنى', 'kind': 'shifted',
                 'before': [0.0, 0.0], 'after': [dx, dy]}]
    return out


def _outer_walls(before, after):
    """The one change of outer walls moved in to a stated setback: {side: metres}, not a
    row for every room along them."""
    import acs_brief_check as BC
    a, b = BC.setbacks(before), BC.setbacks(after)
    moved = {side: round(b[side] - a[side], 3) for side in WALLS if a and b and b[side] - a[side] > MOVE_EPS}
    return [{'template': None, 'room_id': None, 'name': 'المبنى', 'kind': 'walls', 'before': None,
             'after': moved}] if moved else []


def _text(model, change, proposed=False):
    v = VERBS[bool(proposed)]
    kind, name, a, b = change['kind'], change['name'], change['before'], change['after']
    where = change.get('storey') or (_storey(model, [change['template']]) if change.get('template') else '')
    at = '«' + name + '» في ' + where
    if kind == 'walls':
        walls = ['الجدار الخارجي ' + WALLS[side] + ' ' + _fmt(m * 100) + ' سم' for side, m in b.items()]
        return v['pulled'] + ' و'.join(walls) + ' إلى الداخل، فيبدأ الارتداد من وجه الجدار. ' \
            'أخذ ذلك من الغرف الملاصقة له وحدها.'
    if kind == 'shifted':
        return v['moved'] + 'المبنى كله ' + _toward(b[0], b[1]) + ' بغرفه كلها، ' + v['same'] + ' مقاس أي غرفة.'
    sa, sb = change.get('size_before'), change.get('size_after')
    if kind == 'moved':
        return v['moved'] + at + ' ' + _toward(b[0] - a[0], b[1] - a[1]) + '، ' + v['same'] + ' مقاسه' + (
            ' الصافي (' + _size(sb) + ')' if sb else '') + '.'
    if kind == 'resized':
        if sa and sb and _size(sa) == _size(sb):
            return v['nudged'] + at + ' بأقل من سنتيمتر، ' + v['same'] + ' مقاسه الصافي (' + _size(sb) + ').'
        if sa and sb:
            return v['became'] + ' المقاس الصافي لـ' + at + ' ' + _size(sb) + v['was'] + _size(sa) + '.'
        return v['changed'] + ' مقاس ' + at + '.'
    if kind == 'added':
        return v['added'] + at + (' بمقاس صافٍ ' + _size(sb) if sb else '') + '.'
    if kind == 'removed':
        return v['removed'] + at + '.'
    if kind == 'opening':
        return v['filled'] + 'ارتفاع أبواب ونوافذ ' + at + ' بالقيم المعتادة.'
    if b and a:
        return v['door'] + at + ' على الجدار ' + WALLS.get(str(b.get('edge')), '') + ' من ' \
            + _fmt(float(a.get('offset') or 0)) + ' م إلى ' + _fmt(float(b.get('offset') or 0)) + ' م من طرفه.'
    if b or a:
        walls = [WALLS.get(str(d.get('edge'))) for d in change.get('gone') or [b or a]]
        return (v['added'] if b else v['removed']) + ' و'.join(
            'باب' + (' على الجدار ' + wall if wall else '') for wall in walls) + ' لـ' + at + '.'
    return v['doors'] + at + '.'


# A step's changes said together: the room it adds or resizes first, the doors last.
ORDER = ('shifted', 'walls', 'added', 'resized', 'moved', 'removed', 'door', 'opening')


def one_row(step, before, after, *, status='applied', round_=0):
    """Every change ``step`` made from ``before`` to ``after`` as one row (its main room's),
    its text each change's sentence in turn; None when nothing changed."""
    found = sorted(_told_rows(step, before, after, status, round_),
                   key=lambda told: ORDER.index(told[0]['kind']) if told[0]['kind'] in ORDER else len(ORDER))
    if not found:
        return None
    row = found[0][0]
    row['text'] = ' '.join(r['text'] for r, _ in found) + ''.join(dict.fromkeys(more for _, more in found))
    return row


def _side_words(kind, value, size=None, gone=None):
    if value is None or kind in ('shifted', 'walls'):
        return ''
    if kind == 'door':
        return ' و'.join(_door_words(door) for door in gone or [value])
    return ('مقاسه الصافي ' + _size(size) + '، ' if size else '') + _place(value)


def rows_for(step, before, after, *, status='applied', round_=0, why=None):
    """One record row per change from ``before`` to ``after`` made by ``step``; the
    same change on several storeys drawn from one layout is one row naming them all."""
    return [dict(row, text=row['text'] + more) for row, more in _told_rows(step, before, after, status, round_, why)]


def _told_rows(step, before, after, status, round_, why=None):
    """[(a row of rows_for, what its text goes on to say)]: where a door onto the air may have been meant as an
    entrance, how to have one there. The record is what the customer reads of a free repair, so it is said in it."""
    found = _outer_walls(before, after) if step == 'setback' else changes(before, after)
    ways = {}
    if step == 'fall_door' and found:
        from acs_plot_rules import way_in_words
        ways = way_in_words(before)
    merged = {}
    for change in found:
        key = (change['room_id'], change['name'], change['kind'], repr(change['before']), repr(change['after']),
               repr(change.get('size_before')), repr(change.get('size_after')), repr(change.get('gone')))
        merged.setdefault(key, []).append(change)
    out = []
    for group in merged.values():
        change = dict(group[0])
        templates = [c['template'] for c in group if c['template']]
        change['storey'] = _storey(after, templates) if templates else ''
        row = {'step': step, 'rule': RULES.get(step, RULES['owner']), 'finding': FINDINGS.get(step),
               'storey': change['storey'], 'room': change['name'],
               'room_ref': [templates[0], change['room_id']] if templates else None,
               'kind': change['kind'], 'before': change['before'], 'after': change['after'],
               'size_before': change.get('size_before'), 'size_after': change.get('size_after'),
               'text': _text(after, change, status == 'proposed'), 'status': status, 'round': round_}
        if why:
            row['why'] = why
        if change.get('gone'):
            row['gone'] = change['gone']
        out.append((row, next((ways[at] for at in ((lv.get('index'), change['room_id']) for lv in _levels(after)
                                                   if lv.get('template') in templates) if at in ways), '')))
    return out


def _held_reasons(before, after, requirements, brief, keep):
    """(reasons, settled): what ``after`` would change of the owner's own words (a
    stated clear size, a count or a «بدون …» newly missed, or the storeys), [] when
    nothing; and how many review findings his yes would settle (the rows it newly
    misses, each recorded then as his decision)."""
    reasons, settled = [], 0
    for template, rid in sorted(keep, key=repr):
        a, b = _rooms(before, template).get(rid), _rooms(after, template).get(rid)
        if a is None:
            continue
        ra, rb = _rect(a), _rect(b) if b is not None else None
        if ra is None:
            continue
        if rb is None or abs(ra[2] - rb[2]) > SIZE_EPS or abs(ra[3] - rb[3]) > SIZE_EPS:
            sa, sb = _clear(before, a), _clear(after, b) if b is not None else None
            reasons.append('«' + _name(a) + '» في ' + _storey(before, [template]) + ' مقاسه الصافي '
                           + (_size(sa) if sa else '') + ' كما ذكرتَ'
                           + (('، وكان سيصير ' + _size(sb)) if sb else '، وكان سيُزال' if b is None else ''))
    try:
        import acs_brief_check as BC
        rows = BC.current_rows(requirements, brief)
        was = {f.get('requirement_id') for f in BC.check(before, rows, brief)[0]}
        now = BC.check(after, rows, brief)[0]
        by_id = {r.get('id'): r for r in rows if isinstance(r, dict)}
        sized = bool(reasons)
        for finding in now:
            rid = finding.get('requirement_id')
            if rid in was or rid not in by_id:
                continue
            settled += 1
            row = by_id[rid]
            if sized and row.get('metric') == 'stated_room_size_m':
                continue                    # said above, with its sizes
            words = row.get('evidence') if isinstance(row.get('evidence'), str) and row['evidence'].strip() else row.get('label')
            if words and not any(str(words) in r for r in reasons):
                reasons.append('طلبتَ «' + str(words).strip()[:80] + '» وكان التصحيح سيخالفه')
    except Exception:
        pass
    storeys = lambda m: sorted(str(lv.get('index')) for lv in _levels(m) if lv.get('kind') != 'roof')
    if storeys(before) != storeys(after):
        reasons.append('كان التصحيح سيغيّر عدد الأدوار')
    return reasons, settled


def patch_of(before, after):
    """The rooms a held change replaces: [{template, room_id, before, after}]. On a storey it gives a layout of its own
    (acs_plot_rules.drop_fall_doors), each says that storey (``levels``) and the layout it had (``of``) too."""
    out, own = [], split_layouts(before, after)
    templates = set((before.get('floors') or {}).keys()) | set((after.get('floors') or {}).keys())
    for template in sorted(templates):
        split = {'of': own[template], 'levels': [lv.get('index') for lv in _levels(after) if lv.get('template') == template]
                 } if template in own else {}
        old, new = _rooms(before, split.get('of', template)), _rooms(after, template)
        for rid in list(dict.fromkeys(list(old) + list(new))):
            if old.get(rid) != new.get(rid):
                out.append({'template': template, 'room_id': rid, 'before': old.get(rid), 'after': new.get(rid), **split})
    return out


def apply_patch(model, patch):
    """``model`` with a held change applied, or None when its rooms are no longer as
    the change found them (a later version changed them)."""
    candidate = copy.deepcopy(model)
    floors = candidate.get('floors') if isinstance(candidate.get('floors'), dict) else {}
    for item in patch or []:
        if item.get('of') in floors and item.get('template') not in floors:
            storeys = [lv for lv in _levels(candidate) if lv.get('index') in (item.get('levels') or [])]
            if not storeys or any(lv.get('template') != item['of'] for lv in storeys):
                return None
            floors[item['template']] = copy.deepcopy(model['floors'][item['of']])   # as it was before the patch
            for level in storeys:
                level['template'] = item['template']
        floor = floors.get(item.get('template'))
        rooms = floor.get('rooms') if isinstance(floor, dict) else None
        if not isinstance(rooms, list):
            return None
        index = next((i for i, r in enumerate(rooms) if isinstance(r, dict) and r.get('id') == item.get('room_id')), None)
        current = rooms[index] if index is not None else None
        if current != item.get('before'):
            return None
        if item.get('after') is None:
            rooms.pop(index)
        elif index is None:
            rooms.append(copy.deepcopy(item['after']))
        else:
            rooms[index] = copy.deepcopy(item['after'])
    return candidate


def _stated_rooms(model, requirements, brief):
    """(template, room id) of every room whose clear size the owner stated."""
    try:
        import acs_room_dimensions as RD
        return {(t, r.get('id')) for _, rooms in RD.size_targets(model, RD.size_rows(requirements, brief))
                for t, r in rooms}
    except Exception:
        return set()


def heal(model, requirements, brief, *, locked=(), rounds=REPAIR_ROUNDS, hold=False, edit=False):
    """(model, notes, rows, rounds used): ``model`` given the free repairs while its
    review blocks, at most ``rounds`` rounds; ``rows`` are its record rows (applied,
    proposed and not possible), ``notes`` the steps' own sentences for what was
    applied. The model given is never changed. ``hold``: ``model`` is the owner's
    own drawing; every change that would help is proposed, none is applied. ``edit``: it is a
    saved plan with a change of his; what he sees drawn in it or asked for is no slip of a new
    design (acs_plot_rules.drop_fall_doors)."""
    requirements = requirements if isinstance(requirements, list) else []
    if not isinstance(model, dict) or not isinstance(model.get('floors'), dict):
        return model, [], [], 0
    base = _review(model, requirements, brief)
    if base is None or not sum(base.values()):
        return model, [], [], 0

    def helps(after, base, candidate):
        if _fewer(after, base):
            return True
        plain = drawn_apart(current, candidate) if after is not None else None
        apart = plain and _review(plain, requirements, brief)
        return apart is not None and _fewer(after, apart)

    locked = tuple(tuple(r) for r in locked or () if isinstance(r, (list, tuple)) and len(r) == 2)
    keep = _stated_rooms(model, requirements, brief)
    current, notes, rows, held, used = model, [], [], set(), 0
    rounds, again = max(0, int(rounds)), False
    for round_ in range(1, rounds + 2):
        # A proposal is a patch of the rooms as they stood: one worked out before a change that was then
        # applied named a storey it no longer touched, beside the new one in the same words (26 Dec 2026).
        # A change drops what was proposed before it, and the rounds after it work it out again; past the
        # last round this is done once more, and nothing is applied.
        last = round_ > rounds
        if last and not again:
            break
        used, changed = min(round_, rounds), False
        for name, step in steps():
            if name == 'door_junction' and not base.get(FINDINGS[name]):
                continue
            kwargs = {'locked': locked, 'disclose': False}
            if name == 'core':
                kwargs['keep'] = keep
            if name == 'fall_door':
                kwargs['edit'] = hold or edit
            try:
                candidate, more = step(current, requirements, brief, **kwargs)
            except Exception:
                continue
            if not more or candidate is current:
                continue
            after = _review(candidate, requirements, brief)
            reasons, settled = _held_reasons(current, candidate, requirements, brief, keep)
            if hold:
                reasons = [DRAWING] + reasons
            if reasons:
                # It waits for his yes when it would help once he takes it: the stated rows it
                # misses are then his decision, so their findings are not counted against it.
                if after is not None:
                    after = after.copy()
                    after['REQUIREMENT_MISMATCH'] = max(0, after.get('REQUIREMENT_MISMATCH', 0) - settled)
                    after += Counter()
                if not helps(after, base, candidate):
                    continue
                patch = patch_of(current, candidate)
                key = repr(patch)
                if key not in held:
                    held.add(key)
                    row = one_row(name, current, candidate, status='proposed', round_=used)
                    if row:
                        row['why'] = 'لم يُطبَّق دون موافقتك: ' + '؛ '.join(reasons) + '.'
                        row['patch'] = patch
                        rows.append(row)
                continue
            if last:
                continue
            if not helps(after, base, candidate):
                if name == 'core':
                    for row in rows_for(name, current, candidate, status='not_possible', round_=round_):
                        row['text'] = 'لم يُنقل «' + row['room'] + '» في ' + row['storey'] + \
                            ' لأن نقله كان سيُحدث ملاحظة جديدة في المراجعة.'
                        if not any(r['text'] == row['text'] for r in rows):
                            rows.append(row)
                continue
            rows.extend(rows_for(name, current, candidate, round_=round_))
            notes.extend(more)
            current, base, changed = candidate, after, True
            again = again or bool(held)
            rows, held = [r for r in rows if r['status'] != 'proposed'], set()
            if not sum(base.values()):
                break
        if not changed or not sum(base.values()):
            break
    try:
        from acs_core_align import mismatches
        for item in mismatches(current, locked=locked, keep=keep):
            if item['movable'] or not item.get('reason'):
                continue
            rows.append({'step': 'core', 'rule': RULES['core'], 'finding': FINDINGS['core'],
                         'storey': item['storey'], 'room': item['name'],
                         'room_ref': [item['template'], item['room_id']], 'kind': 'moved',
                         'before': item['before'], 'after': item['after'], 'text': item['reason'],
                         'status': 'not_possible', 'round': used})
    except Exception:
        pass
    return current, notes, rows, used


def reset(model):
    """A new version's record starts empty: the rows say what was repaired when it was made."""
    meta = model.get('meta') if isinstance(model, dict) else None
    if isinstance(meta, dict):
        meta.pop(META_KEY, None)
    return model


def stamp(model, rows):
    """Append ``rows`` to ``model``'s record (meta.repairs), each with its id in this version."""
    if not rows or not isinstance(model, dict):
        return model
    meta = model.setdefault('meta', {})
    if not isinstance(meta, dict):
        return model
    record = meta.get(META_KEY) if isinstance(meta.get(META_KEY), list) else []
    for row in rows:
        record.append(dict(row, id='r' + str(len(record) + 1)))
    meta[META_KEY] = record
    return model


def record(step, before, after, *, round_=0):
    """Write in ``after``'s record one row per change ``step`` made from ``before``."""
    if before is after or not isinstance(after, dict):
        return after
    return stamp(after, rows_for(step, before, after, round_=round_))


def rows(model):
    meta = model.get('meta') if isinstance(model, dict) else None
    found = meta.get(META_KEY) if isinstance(meta, dict) else None
    return [r for r in found if isinstance(r, dict)] if isinstance(found, list) else []


def view_rows(model):
    """The record as the page shows it: plain Arabic only, and the id an owner's yes names."""
    out = []
    for row in rows(model):
        kind = row.get('kind')
        out.append({'id': str(row.get('id') or ''), 'status': row.get('status') if row.get('status') in STATUS_WORDS else 'applied',
                    'state': STATUS_WORDS.get(row.get('status'), STATUS_WORDS['applied']),
                    'text': str(row.get('text') or ''), 'rule': str(row.get('rule') or ''),
                    'storey': str(row.get('storey') or ''), 'room': str(row.get('room') or ''),
                    'before': _side_words(kind, row.get('before'), row.get('size_before'), row.get('gone')),
                    'after': '' if row.get('status') == 'not_possible' else _side_words(kind, row.get('after'), row.get('size_after')),
                    'why': str(row.get('why') or ''),
                    # Made by a short AI request (acs_design_correct), not by a free step.
                    'asked': row.get('step') == 'correction',
                    'can_accept': row.get('status') == 'proposed' and isinstance(row.get('patch'), list)})
    return out


def waiting(before, after, but=None):
    """The proposals of the version ``before`` that still wait for his yes in the version ``after`` made from it: those
    whose rooms are as they found them, each said on ``after``: his answer about the street gives a storey its new
    name. ``but``: the id of the one he took."""
    out = []
    for row in rows(before):
        if row.get('status') != 'proposed' or row.get('id') == but or not isinstance(row.get('patch'), list):
            continue
        then, now = (one_row(row.get('step'), model, apply_patch(model, row['patch']) or model, status='proposed')
                     for model in (before, after))
        if apply_patch(after, row['patch']) is None:
            continue
        same = then and now and then['text'] == row.get('text')         # a sentence said otherwise is left as it is
        out.append({**{k: v for k, v in row.items() if k != 'id'}, **({k: now[k] for k in ('text', 'storey')} if same else {})})
    return out


def held(model, repair_id):
    """The proposed row ``repair_id`` of ``model``'s record, or None."""
    return next((r for r in rows(model) if r.get('id') == repair_id and r.get('status') == 'proposed'
                 and isinstance(r.get('patch'), list)), None)
