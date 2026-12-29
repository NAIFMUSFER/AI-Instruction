"""A lift or shaft drawn elsewhere on an upper storey, put back over its place below (FB-35, D1-66).

A lift, a shaft or a light well passes through every slab: it must have the same
footprint on every storey. The review blocks a plan whose cores do not stack
(acs_plan_bridge VERTICAL_CORE_MISMATCH; acs_validate «ليس فوق موضعه»). Until now
nothing repaired it for free.

This module alone says what a core is (``core_kind``), which rooms are one core on
several storeys (``cores``) and when two rooms are one place (``same_place``). The review,
the sheets, the 3D, the files and the report read it (``joined``, ``core_ids``).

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

The model given is never changed. Standard library only, and the checks mounted beside it;
no provider call. It is also one of the designer's read-only checks.
"""
from __future__ import annotations

import copy
import functools
import math
import re

from acs_geometry_contract import lift_room, stair_room
from acs_storey_names import floor_name, floors_text

# What runs through the slabs, by kind. The one list: the review, the type packs, the designer's import and
# the reader of uploaded files ask core_kind and cores, and keep no words of their own.
CORE_WORDS = {
    'stairs': ('stair', 'درج', 'سلم', 'سلالم'),
    'lift': ('lift', 'elevator', 'مصعد', 'مصاعد'),
    'shaft': ('shaft', 'duct', 'riser', 'core', 'منور', 'ناظور', 'شافت', 'دكت', 'داكت'),
}
# The site's own words for a shaft; of a lift or a stair («شافت المصعد») it is the lift or the stair, as in an id.
SHAFT_OF = ('شافت', 'دكت', 'داكت')
# What a shaft carries, and the storey it is on: joined to its name («شافت سباكة وكهرباء»), the shaft is still one thing.
CARRIES = ('تهويه', 'اضاءه', 'اناره', 'ضوء', 'هواء', 'دخان', 'كهرباء', 'اتصالات', 'كابلات', 'كيابل', 'تكييف', 'سباكه', 'صرف',
           'مياه', 'ماء', 'مجاري', 'مطر', 'امطار', 'طرد', 'ميكانيك', 'ميكانيكي', 'انترنت', 'بيانات', 'هاتف',
           'مواسير', 'انابيب', 'غاز', 'حريق', 'تمديدات', 'خدمات', 'خدمه', 'دور', 'طابق')
# Words that begin with «و» themselves, and what a dash after the name says of the one shaft: its side, or the wet rooms it serves.
WHOLE = ('وسط', 'وسطي', 'واجهه', 'واجهات', 'واسع', 'واحد', 'وحده', 'وحدات', 'وصله', 'وصلات')
OF_IT = ('شمالي', 'جنوبي', 'شرقي', 'غربي', 'يمين', 'ايمن', 'يسار', 'ايسر', 'امامي', 'خلفي', 'وسط', 'وسطي', 'داخلي', 'خارجي', 'حمام', 'حمامات', 'دورات', 'مطبخ', 'مطابخ')
CORE_AR = {'stairs': 'الدرج', 'lift': 'المصعد', 'shaft': 'المنور'}
CORE_USE = {'stairs': 'stairs', 'lift': 'elevator'}    # the use every check reads (name_cores)
SILENT_ROLES = ('', 'room', 'space', 'zone', 'area', 'other', 'unknown', 'none')     # roles that say nothing
# An id's word for a room about a stair or a lift, not the stair itself («lift_lobby», «stair_hall»).
ABOUT = ('lobby', 'hall', 'landing', 'corridor', 'passage', 'vestibule', 'store', 'storage', 'closet', 'wc', 'toilet', 'machine')
# A stair's landing, what stands under it, its cupboard and a lift's machines are not the stair or the lift.
BESIDE = ('بسطه', 'تحت', 'اسفل', 'خزانه', 'خزائن', 'دولاب', 'كهرباء', 'مكائن', 'ماكينه', 'ماكينات', 'محرك', 'محركات')
PASSAGE_WORDS = ('مدخل', 'ردهه', 'ممر', 'موزع', 'بهو', 'دهليز', 'لوبي')    # spaces to walk through, as acs_dwelling_zoning reads them
NAMELESS = ('غرفه', 'حجره', 'فراغ', 'حيز', 'مساحه', 'منطقه', 'نواه', 'room', 'space', 'zone', 'area')    # a name of these words alone says nothing
# What an id ends with to tell one storey's room from another's: «stair_l0» and «stair_l1» are one stair.
STOREY_SUFFIX = ('_l0', '_l1', '_l2', '_l3', '_l4', '_l5', '_g', '_ground', '_typical', '_roof')
# Contents sized or laid out from the room's own box or edges: such a room is not moved.
LAID_OUT = ('racks', 'lanes', 'stations', 'docks')
SIZE_TOL_M = 0.05
PLACE_TOL_M = 0.10    # half a wall: under it two storeys draw one place, and the difference is rounding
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


@functools.lru_cache(maxsize=2048)
def _read(text):
    """(words, kinds) of one text. A search for a better stair door reads the same names thousands of times."""
    found = re.findall('[a-z]+|[\u0621-\u064a]+', text.lower().translate(str.maketrans('ةىأإآ', 'هيااا')))
    words = tuple(w[2:] if w.startswith('ال') and len(w) > 4 else w for w in found)
    return words, tuple(next((kind for kind, known in CORE_WORDS.items() for w in known
                              if word == w or (w.isascii() and w != 'core' and word.startswith(w))), None)
                        for word in words)


def _words(text):
    """The words of an id, a role or a name: whole, without digits, Arabic letters in one spelling."""
    return list(_read(str(text or ''))[0])


def _word_kinds(text):
    """The kind of core each word of ``text`` names, or None. Words are read whole: «production» is no
    duct, «forklift» no lift and «سلمان» no stair; «stairwell» and «liftcar» are one."""
    return list(_read(str(text or ''))[1])


def named_core(name):
    """What a room's Arabic name says it is: «الدرج»، «مصعد 2», or one word of it, whatever the
    word («بيت الدرج»، «نواة الدرج»); None where that word is a space of its own («بهو الدرج»،
    «مخزن الدرج»، «Lift lobby») and for «غرفة سلمان»."""
    if any(w in ABOUT for w in _words(name)):
        return None
    kinds = _word_kinds(name)[:2]
    if len(kinds) == 2 and kinds[1] in ('stairs', 'lift') and _words(name)[0] in SHAFT_OF:
        return kinds[1]
    if len(kinds) < 2 or kinds[0] or not kinds[1]:
        return kinds[0] if kinds else None
    from acs_brief_check import _ROOM_WORD
    first = _words(name)[0]
    space = first in BESIDE or first in PASSAGE_WORDS or (_ROOM_WORD.match(first) and not first.startswith('غرف'))
    return None if space else kinds[1]


def core_kind(room):
    """'stairs', 'lift' or 'shaft' for a room that runs through the slabs, else None. Its role says it,
    by the word that names the thing («service_elevator», «fire_stair»; a «lift_lobby» is a lobby); its
    name and then its id only when it states no role. An id is hidden from the customer: «production»
    was once a duct by its letters (audit 2026-12-25), and «مخزن تحت الدرج» a stair by its id
    «under_stairs», so an id makes no stair or lift of a room whose name calls it something else."""
    if not isinstance(room, dict):
        return None
    role = str(room.get('role') or '').strip().lower()
    if role not in SILENT_ROLES:
        if stair_room(room) or lift_room(room):     # acs_geometry_contract's reading, for every file
            return 'stairs' if stair_room(room) else 'lift'
        if not role.isascii():
            return named_core(role)
        words = [w for w in _words(role) if len(w) > 1]
        kinds = _word_kinds(' '.join(words))
        shaft = bool(kinds) and kinds[-1] == 'shaft'
        while len(words) > 1 and (words[-1] == 'room' or kinds[-1] == 'shaft'):
            words.pop(), kinds.pop()
        return (kinds[-1] if kinds else None) or ('shaft' if shaft else None)
    named, kinds = named_core(room.get('name')), [k for k in _word_kinds(room.get('id')) if k]
    if named or not kinds or any(w in ABOUT for w in _words(room.get('id'))):
        return named
    kind = next((k for k in kinds if k != 'shaft'), 'shaft')      # «lift_shaft» is the lift's
    return kind if kind == 'shaft' or all(w in NAMELESS for w in _words(room.get('name'))) else None


def _joined_space(text):
    """Does an Arabic name join a second space to the first: «منور ومخزن», «منور خدمات و مخزن», «منور - مغسلة»?
    What a shaft carries is no second space, nor the second of the rooms it serves («منور حمام ومطبخ»). Any
    other joined word is one: a room asked for a door in vain is said, a store shut without one is not."""
    from acs_brief_check import _ROOM_WORD
    before, joined, apart, dash = '', False, False, False
    for part in re.findall('[\u0621-\u064a]+|[-–—/+،,]', str(text or '')):
        word = (_words(part) or [''])[0]
        if word in ('', 'و'):
            joined, apart, dash = True, apart or not word, part in '-–—'    # a lone «و», or a mark between two names
            continue
        if part[0] == 'و' and word not in WHOLE and len(word) > 3:
            joined, dash, word = True, False, _words(word[1:])[0]
        if joined and word not in CARRIES + OF_IT * dash and (apart or not _ROOM_WORD.match(before)):
            return True
        before, joined, apart, dash = word, False, False, False
    return False


def called_shaft(room):
    """A room whose Arabic role, or with no role its name or then its id, calls it a shaft and nothing
    else: a washroom named after the shaft beside it («مغسلة المنور») is a room, a «core» alone may hold
    the stair, «منور المصعد» a lift, and «منور ومخزن» is a store too."""
    if core_kind(room) != 'shaft':
        return False
    role, name = str(room.get('role') or '').strip().lower(), room.get('name')
    said = role if role not in SILENT_ROLES else name if named_core(name) else room.get('id')
    words, kinds = _words(said), _word_kinds(said)
    if 'core' in words or any(k in ('stairs', 'lift') for k in kinds) or _joined_space(said):
        return False
    return kinds[0] == 'shaft' or words[0] in NAMELESS or words[0].isascii()


def same_place(a, b):
    """True when two rects [x, y, w, d] are one place on two storeys: the last bit of a decimal
    (15.3 and 15.300000000000002) moves nothing."""
    return all(abs(p - q) <= PLACE_TOL_M + 1e-9 for p, q in zip(a, b))


def _key(rid):
    """An id without the letters of its storey."""
    low = ''.join(c if (c.isalnum() or c == '_') else '_' for c in str(rid).lower())
    return next((low[:-len(suffix)] for suffix in STOREY_SUFFIX if low.endswith(suffix)), low)


def cores(model):
    """Every stair, lift and shaft, the lowest storey first: {template, room, kind, core}. ``core`` is
    one word for one shaft on every storey. Its place says it first, as a person reads the plan: rooms
    of one kind in the same place on different storeys are one, whatever ids are written on them (two
    stairs one over the other with two hidden ids were «not joined», and the customer was asked to draw
    what he had drawn, 26 Dec 2026). Then the core id written on the rooms, then the same id but for its
    storey's letters where one of the two states no core id, then a room mostly over the other: these
    are one shaft drawn off its place. No storey holds two rooms of one core. Read only."""
    rows = [{'template': template, 'room': room, 'kind': kind, 'core': None}
            for template, _, _ in _storeys(model) for room in _rooms(model, template)
            for kind in [core_kind(room)] if kind and _rect(room)]
    seen = [(row['template'], row['kind'], str(row['room'].get('core_id') or '').strip()) for row in rows]
    twice = {(kind, core) for template, kind, core in seen if seen.count((template, kind, core)) > 1}

    def own(row):
        """The core id written on a room, or '' where one storey writes it on two."""
        core = str(row['room'].get('core_id') or '').strip()
        return '' if (row['kind'], core) in twice else core

    def shared(read, a, b):
        return {read(r) for r in a} & {read(r) for r in b} - {''}

    def over(a, b):
        return any(_overlap(p, q) > min(p[2] * p[3], q[2] * q[3]) / 2
                   for p in (_rect(r['room']) for r in a) for q in (_rect(r['room']) for r in b))
    key = lambda row: _key(row['room'].get('id'))
    groups = [[row] for row in rows]
    for one in (lambda a, b: any(same_place(_rect(p['room']), _rect(q['room'])) for p in a for q in b),
                lambda a, b: shared(own, a, b),
                lambda a, b: shared(key, a, b) and not (any(map(own, a)) and any(map(own, b))),
                over):
        kept = []
        for group in groups:
            mate = next((k for k in kept if k[0]['kind'] == group[0]['kind'] and one(k, group)
                         and not {r['template'] for r in k} & {r['template'] for r in group}), None)
            kept.append(group) if mate is None else mate.extend(group)
        groups = kept
    taken = {core for _, _, core in seen}
    used = set()
    for group in groups:
        kind = group[0]['kind']
        core = next((c for c in map(own, group) if c and (kind, c) not in used), None)
        if core is None:
            count = 1
            while 'core_%s_%d' % (kind, count) in taken:
                count += 1
            core = 'core_%s_%d' % (kind, count)
            taken.add(core)
        used.add((kind, core))
        for row in group:
            row['core'] = core
    return rows


def joined(model, template, room):
    """{template: room} of the storeys that hold the stair or lift ``room`` of ``template``, its own
    included: what the sheets, the 3D and the report join between storeys is what the review passed as
    joined. They matched equal ids, or a place within a centimetre, and a stair approved a few
    centimetres apart was drawn on two storeys as two stairs that lead nowhere (26 Dec 2026)."""
    found = cores(model)
    own = next((r for r in found if r['room'] is room), None) or next(
        (r for r in found if r['template'] == template and r['room'].get('id') == room.get('id')), None)
    return {template: room} | ({} if own is None else {
        r['template']: r['room'] for r in found
        if (r['kind'], r['core']) == (own['kind'], own['core']) and r['template'] != template})


def core_ids(model):
    """{(template, room id): (kind, core)} of every stair, lift and shaft: who counts them, or tells
    one note for one shaft, counts it once."""
    return {(row['template'], row['room'].get('id')): (row['kind'], row['core']) for row in cores(model)}


def name_cores(model, skip=()):
    """Write the use on a stair or lift known only by its Arabic word or its name («درج», or no use
    and «الدرج»), and say it once in the assumptions. The core check read that room as the stair, and
    the exits and the ways in, which read the use, said the storey had none (26 Dec 2026). Never from
    the id: the customer cannot see it, and is told that the name or the use says it."""
    floors = model.get('floors') if isinstance(model, dict) and isinstance(model.get('floors'), dict) else {}
    index = {level.get('template'): level.get('index') for level in model.get('levels') or []
             if isinstance(level, dict)} if floors else {}
    said = {}
    for template in floors:
        for room in _rooms(model, template):
            kind = core_kind(room)
            if str(room.get('role') or '').strip().lower() in SILENT_ROLES:
                kind = named_core(room.get('name'))
            if kind in CORE_USE and not (stair_room(room) or lift_room(room)) and (template, room.get('id')) not in skip:
                room['role'] = CORE_USE[kind]
                at = index.get(template)
                said.setdefault((kind, str(room.get('name') or '').strip()), set()).update([at] if type(at) is int else [])
    if said:
        meta = model.get('meta') if isinstance(model.get('meta'), dict) else model.setdefault('meta', {})
        lines = ['قرأنا «%s»%s %s من اسمها أو استعمالها المكتوب، ونفحصها ونرسمها على ذلك. إن كانت غرفة أخرى فسمّها باسمها في تعديل مكتوب.'
                 % (name or CORE_AR[kind], ' في ' + floors_text(sorted(at), model) if at else '',
                    'غرفة درج' if kind == 'stairs' else 'غرفة مصعد') for (kind, name), at in said.items()]
        old = meta.get('assumptions') if isinstance(meta, dict) and isinstance(meta.get('assumptions'), list) else []
        if isinstance(meta, dict):
            meta['assumptions'] = old + [line for line in lines if line not in old]
    return model


def tie_cores(model, skip=()):
    """Write on every stair and lift of ``model`` its use (name_cores) and the core id it is read with
    (cores), so the checks read it and the sheets, the 3D and the files join it between storeys.
    ``skip``: (template, room id) left as is."""
    name_cores(model, skip)
    for row in cores(model):
        if row['kind'] != 'shaft' and (row['template'], row['room'].get('id')) not in skip:
            row['room']['core_id'] = row['core']
    return model


def _storeys(model):
    """[(template, [indices], roof)] of the storeys, lowest first and a roof deck last."""
    if not isinstance(model, dict) or not isinstance(model.get('floors'), dict):
        return []
    order = {}
    for level in model.get('levels') or []:
        template, index = (level.get('template'), level.get('index')) if isinstance(level, dict) else (None, None)
        if isinstance(template, str) and template in model['floors'] and type(index) is int:
            order.setdefault(template, {}).setdefault(level.get('kind') == 'roof', []).append(index)
    return sorted(((t, sorted(at.get(False) or at[True]), False not in at) for t, at in order.items()),
                  key=lambda item: (item[2], item[1][0]))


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
    groups, found = {}, cores(model)
    for template, indices, roof in storeys:
        for row in found:
            if row['template'] == template:
                groups.setdefault((row['kind'], row['core']), []).append((template, indices, roof, row['room']))
    out = []
    for key, entries in groups.items():
        if len({e[0] for e in entries}) < 2:
            continue
        base_t, base_i, _, base_room = entries[0]
        base = _rect(base_room)
        for template, indices, roof, room in entries[1:]:
            rect = _rect(room)
            if template == base_t or same_place(rect, base):
                continue
            name = _name(room) or _name(base_room) or CORE_AR[key[0]]
            row = {'template': template, 'room_id': room.get('id'), 'name': name,
                   'storey': 'السطح' if roof else floors_text(indices, model), 'base_storey': floor_name(base_i[0], model),
                   'before': rect, 'after': list(base), 'movable': False}
            head = '«' + name + '» في ' + row['storey'] + ' ليس فوق موضعه في ' + row['base_storey']
            if key[0] == 'stairs':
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


def seat_cores(model):
    """(model, notes): ``model`` with every upper stair, lift and shaft that stands within PLACE_TOL_M
    of its place on the lowest storey put on that very place, a note for each a person could measure.
    A layout before its openings only: nothing here moves a door. The model given is never changed."""
    base, off = {}, []
    for row in cores(model):
        first = base.setdefault((row['kind'], row['core']), row)
        rect, low = _rect(row['room']), _rect(first['room'])
        if rect != low and same_place(rect, low):
            off.append((row, first, max(abs(a - b) for a, b in zip(rect, low))))
    if not off:
        return model, []
    seated, notes = copy.deepcopy(model), []
    storey = {template: 'السطح' if roof else floors_text(indices, model) for template, indices, roof in _storeys(model)}
    for row, first, gap in off:
        at = next(i for i, r in enumerate(model['floors'][row['template']]['rooms']) if r is row['room'])
        seated['floors'][row['template']]['rooms'][at]['rect'] = list(first['room']['rect'])
        if gap >= 0.005:
            notes.append('ضُبط «%s» في %s على موضعه في %s تمامًا؛ كان الفرق %s سم.' % (
                _name(row['room']) or _name(first['room']) or CORE_AR[row['kind']], storey[row['template']],
                storey[first['template']], _fmt(gap * 100)))
    return seated, notes


def finding(row):
    """The validator's line for one core drawn off its place, its room written as in its other lines."""
    return '[%s/%s] «%s» في %s ليس فوق موضعه في %s.' % (row['template'], row['room_id'], row['name'], row['storey'], row['base_storey'])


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
