"""Livability of one villa or house: the confirmed villa program and its checks.

Step 01 of the signed-in form sends a villa's program as confirmed requirement
rows whose ``source_id`` is VILLA_PROGRAM_SOURCE (residential-options.mjs):
``room_count`` for bedroom, bathroom, maid_room and driver_room, and
``ensuite_bedroom_count`` for the master suite. acs_plan_review._program
measures those counts like any confirmed count. This module checks what a count
cannot see: one room drawn for several rooms («غرف النوم»), a bedroom of an
implausible size, a storey with bedrooms and no bathroom, the guest WC, the
majlis beside the entrance and the kitchen on an exterior wall.

Severity follows the evidence. A failure that is unambiguous in any dwelling
blocks every revision, old ones included: an aggregate room, a house without
any bathroom, a bedroom of BEDROOM_UNAMBIGUOUS_M2 or more. A check that rests on
the owner's program blocks only when the revision carries the confirmed villa
program, or when the brief asked for that feature; otherwise it is advisory.
Every threshold below is a stated planning assumption, not a regulation, and
nothing here claims code compliance.
"""
from collections import Counter
import heapq
import math
import re

import acs_plot_rules as P
from acs_geometry_contract import core_room
from acs_residential_access import OPPOSITE, VILLA_BEDROOM_MIN_M2 as BEDROOM_MIN_M2, drawn_passage, edge, enclosed, reachable, shared, under_entrance, wall
from acs_storey_names import floor_name

VILLA_PROGRAM_SOURCE = 'brief:villa-program'
BEDROOM_MAX_M2 = 30.0          # assumption: one bedroom; its bath and closet are separate rooms
BEDROOM_UNAMBIGUOUS_M2 = 45.0  # no single bedroom is this large: several rooms drawn as one
# Owner's phone 2026-12-08: «غرفة نوم أكبر من المعتاد… قسّمها إلى غرف» of his 31.2 m² master
# bedroom; shrinking it as told left its door on a gap. A Saudi villa's master bedroom is
# commonly 30-40 m² clear (GM decision): a master is told only above this, and never to split.
MASTER_BEDROOM_MAX_M2 = 40.0
# Live re-verify 2026-12-09 (N11): a quick generation drew the master bedroom 3.30 x 2.80 m
# (9.2 m² clear) beside bedrooms of 14 m² and a fourth bedroom of 2.80 x 2.80 m (7.8 m²),
# and the review said «لا توجد ملاحظات». Both are advisory notes, never a block: the
# smallest bedroom (BEDROOM_MIN_M2, acs_residential_access), and a master bedroom
# smaller than another bedroom by more than MASTER_SMALLER_TOL_M2.
MASTER_SMALLER_TOL_M2 = 0.5
_MASTER = re.compile(r'ماستر|رئيسي|master|principal')
WINDOW_RUN_M = 0.9             # assumption: exterior wall run long enough for a window
EPS = 1e-4
BATH_ROLES = {'bathroom', 'wc', 'toilet', 'guest_wc', 'ensuite', 'en_suite', 'powder_room', 'restroom', 'bath'}
BED_ROLES = {'bedroom', 'master_bedroom'}
PROGRAM_ROLES = ('bedroom', 'bathroom', 'maid_room', 'driver_room')  # the villa form's room_count roles
OUTDOOR_ROLES = {'courtyard', 'porch', 'terrace', 'balcony', 'garden', 'yard', 'patio', 'parking', 'roof_deck'}

_TASHKEEL = re.compile('[ـً-ْ]')
# Plural room nouns at the head of a name: «غرف النوم»، «الحمامات»، «دورات المياه».
_PLURAL_HEADS = {'غرف', 'حمامات', 'دورات', 'مجالس', 'صالات', 'مطابخ'}
# «منطقة النوم»، «جناح غرف النوم»: a zone of rooms, not a room.
_ZONE_HEADS = {'منطقه', 'جناح', 'قسم'}
_ZONE_OF = {'نوم', 'غرف'}
_EN_AGGREGATE = re.compile(r'\b(?:bedrooms|bathrooms|toilets|wcs|rooms|(?:sleeping|bedroom)\s+(?:area|zone|wing))\b')
_AGGREGATE_ROLES = {'bedrooms', 'bathrooms', 'rooms', 'toilets', 'wcs', 'kitchens', 'majlises', 'living_rooms',
                    'sleeping_area', 'sleeping_zone', 'bedroom_area', 'bedroom_zone', 'bedroom_wing'}
_GUEST_WC = re.compile(r'(?:دوره\s+(?:ال)?مياه|حمام|wc|toilet)\s+(?:لل|ال)?ضيوف|guest\s+(?:wc|toilet|bath)')
_KITCHEN_OUT = re.compile(r'مطبخ[^.\n،]{0,30}?(?:جدار\s+خارجي|واجه|نافذ|شباك|تهوي|يطل)')
# B10: a villa with rental flats. The owner's dwelling is the unit whose id says so
# (the plot-rules prompt asks for unit_id "owner"); every other unit is a flat.
_OWNER_ID = re.compile(r'owner|villa|family|main|home|house|مالك|فيل|فله|عائل|اسر|أسر|رئيس|مسكن|بيت|منزل', re.I)
_FLAT_ID = re.compile(r'flat|apart|rent|annex|شق|ايجار|إيجار|ملحق', re.I)
LIVING_ROLES = {'living', 'majlis', 'family', 'salon', 'sitting'}
UNIT_ELEMENTS_REF = ('البند 4-1-5 (1) من اشتراطات المباني السكنية: الحد الأدنى لعناصر الوحدة السكنية '
                     'مجلس أو صالة وغرفة نوم ودورة مياه ومطبخ')


# «ماستر 4.12 × 7.50»: a size the owner wrote is never called oversized back to
# him (review 2026-12-01 #13: VILLA_BEDROOM_OVERSIZED on the master he sized
# 4.12 x 7.50). Matched within STATED_SIZE_TOL on the room's rect or its clear
# size (the rect less one wall), either way round.
STATED_SIZE_TOL = 0.05
_SIZE = re.compile(r'(\d{1,3}(?:\.\d{1,3})?)\s*(?:×|x|\*|في)\s*(\d{1,3}(?:\.\d{1,3})?)', re.I)


def stated_sizes(brief):
    """Every «a × b» size in metres the brief writes (Arabic or Latin digits)."""
    if not isinstance(brief, str):
        return []
    text = brief.translate(str.maketrans('٠١٢٣٤٥٦٧٨٩٫', '0123456789.'))
    out = []
    for m in _SIZE.finditer(text):
        a, b = float(m.group(1)), float(m.group(2))
        if 0.5 <= a <= 60 and 0.5 <= b <= 60:
            out.append((a, b))
    return out


def owner_sized(room, sizes, wall_t=0.2):
    """True when the room's size is one the owner stated."""
    rect = room.get('rect') if isinstance(room, dict) else None
    if not sizes or not isinstance(rect, list) or len(rect) != 4:
        return False
    w, d = float(rect[2]), float(rect[3])
    for x, z in ((w, d), (w - wall_t, d - wall_t)):
        for a, b in sizes:
            if (abs(x - a) <= STATED_SIZE_TOL and abs(z - b) <= STATED_SIZE_TOL) or \
                    (abs(x - b) <= STATED_SIZE_TOL and abs(z - a) <= STATED_SIZE_TOL):
                return True
    return False


def _wall_t(building):
    t = building.get('wall_t') if isinstance(building, dict) else None
    return float(t) if isinstance(t, (int, float)) and 0 < t < 1 else 0.2


def _norm(text):
    text = _TASHKEEL.sub('', text).replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    return text.replace('ة', 'ه').replace('ى', 'ي').lower()


def master(room):
    """The master bedroom: its role says so, or its name or id does («غرفة النوم الرئيسية (ماستر)»)."""
    if role(room) == 'master_bedroom':
        return True
    return any(isinstance(t, str) and _MASTER.search(_norm(t)) for t in (room.get('name'), room.get('id')))


def bed_max(room):
    """The clear area above which a bedroom is said to be oversized."""
    return MASTER_BEDROOM_MAX_M2 if master(room) else BEDROOM_MAX_M2


def _words(text):
    return [w[2:] if w.startswith('ال') and len(w) > 3 else w for w in re.findall(r'\w+', _norm(text))]


def role(room):
    """Canonical role: explicit Arabic aliases mapped, otherwise the role as written."""
    from acs_residential_generation import _canonical_role
    value = room.get('role')
    return _canonical_role(value) or (value.strip().lower() if isinstance(value, str) else '')


def aggregate(room):
    """One room drawn and named for several rooms (plural or zone name or role)."""
    value = room.get('role')
    if isinstance(value, str) and value.strip().lower() in _AGGREGATE_ROLES:
        return True
    for text in (room.get('name'), value):
        if not isinstance(text, str) or not text.strip():
            continue
        words = _words(text)
        if words and (words[0] in _PLURAL_HEADS
                      or (words[0] in _ZONE_HEADS and len(words) > 1 and words[1] in _ZONE_OF)):
            return True
        if _EN_AGGREGATE.search(_norm(text)):
            return True
    return False


def confirmed_program(requirements):
    """The villa program the owner confirmed, or None.

    {'bedroom', 'bathroom', 'maid_room', 'driver_room', 'ensuite'}: counts, 0 when
    not asked. The program is present when whole-building bedroom and bathroom
    counts are both confirmed, as the step-01 villa fields always send them
    (rows with source_id VILLA_PROGRAM_SOURCE) or as an owner typed them."""
    out = {'bedroom': None, 'bathroom': None, 'maid_room': 0, 'driver_room': 0, 'ensuite': 0}
    for r in requirements or []:
        if not isinstance(r, dict) or r.get('confirmed') is not True or type(r.get('expected')) is not int:
            continue
        if r.get('metric') == 'room_count' and r.get('role') in PROGRAM_ROLES and r.get('template') is None:
            out[r['role']] = r['expected']
        elif r.get('metric') == 'ensuite_bedroom_count':
            out['ensuite'] = r['expected']
    return out if out['bedroom'] is not None and out['bathroom'] is not None else None


# The answer lines written by household.mjs and brief-decisions.mjs. Read only
# complete affirmative answers. A skipped, edited or repeated question does not
# add a constraint, nor does merely mentioning guests or an elderly relative.
_HOUSEHOLD = {
    'إقامة الأجداد: غرفة في الدور الأرضي.': ('elders',),
    'إقامة الأجداد: غرفة في الدور الأرضي قرب حمام مهيأ مع وصول دون درجات.': ('elders', 'step_free'),
    'مبيت الضيوف: غرفة مستقلة قريبة من المدخل.': ('overnight',),
    'حركة الأسرة: ممر خاص يربط غرف الأسرة بحمام قريب بعيدًا عن مسار الضيوف.': ('private_corridor',),
    'حركة الأسرة: تقليل طول الممرات مع حجب أبواب الحمامات عن الصالة والمدخل.': ('screened_baths',),
}


def household_preferences(brief):
    """Confirmed household interview preferences that the review can check."""
    if not isinstance(brief, str):
        return frozenset()
    answers = {}
    for line in brief.splitlines():
        line = line.rstrip()
        heading, sep, _ = line.partition(': ')
        if sep and line.endswith('.'):
            answers[heading] = () if heading in answers else _HOUSEHOLD.get(line, ())
    return frozenset(key for keys in answers.values() for key in keys)


def bathroom_least(program, levels):
    """(least, shared): the fewest bathrooms ``program`` can be drawn with on ``levels``
    storeys, and whether that includes a shared bathroom for the bedrooms without
    their own.

    Live re-verify 2026-12-09 (N8): «ماستر بحمامها وثلاث غرف نوم، وحمامين، وغرفة سائق» on
    two storeys was confirmed as 3 bathrooms, the en-suite, the guest WC and the driver's
    WC; bedrooms 2-4 upstairs had none and VILLA_FLOOR_WITHOUT_SHARED_BATHROOM refused the
    paid draft. On one storey the guest WC is reachable from the bedrooms (shared_baths);
    over several it serves no bedroom floor. residential-program.mjs (villaProgram) asks
    the same least of the villa form."""
    own = program.get('ensuite') or 0
    shared = 1 if type(levels) is int and levels > 1 and program['bedroom'] > own else 0
    return own + 1 + shared + (program.get('maid_room') or 0) + (program.get('driver_room') or 0), shared


def bathroom_shortfall(requirements, levels):
    """The owner's Arabic message when the confirmed villa program has fewer bathrooms
    than ``bathroom_least``; None when it has enough or there is no program."""
    program = confirmed_program(requirements)
    if program is None:
        return None
    least, shared = bathroom_least(program, levels)
    if program['bathroom'] >= least:
        return None
    own = program.get('ensuite') or 0
    return ('الحمامات ودورات المياه (' + str(program['bathroom']) + ') أقل من الحد الأدنى لهذا البرنامج ('
            + str(least) + '): ' + ('حمام خاص لغرفة النوم الرئيسية و' if own == 1 else
                                    'حمام خاص لكل غرفة من ' + str(own) + ' غرف نوم بحمام خاص و' if own else '')
            + 'دورة مياه للضيوف' + (' وحمام مشترك يُدخل إليه من الممر لغرف النوم الأخرى' if shared else '')
            + (' ودورة مياه لكل غرفة خدمة' if program.get('maid_room') or program.get('driver_room') else '')
            + '. اجعل العدد ' + str(least) + ' أو أكثر.')


def guest_wc_requested(brief):
    return isinstance(brief, str) and bool(_GUEST_WC.search(_norm(brief)))


def kitchen_exterior_requested(brief):
    return isinstance(brief, str) and bool(_KITCHEN_OUT.search(_norm(brief)))


# ── geometry ─────────────────────────────────────────────────────────────────
def _storeys(building):
    """Occupied storeys: (ordered unique templates, first level index of each)."""
    first = {}
    for level in P._occupied(building):
        first.setdefault(level['template'], level['index'] if type(level.get('index')) is int else 0)
    return list(first), first


def _ground(building, templates):
    """The storey entered from the street among ``templates`` (never the basement under it), or None."""
    from acs_residential_access import street_level
    levels = [l for l in P._occupied(building) if l['template'] in templates]
    return (street_level(levels, building) or (levels[0] if levels else {})).get('template')


def _area(room):
    return room['rect'][2] * room['rect'][3]


def _clear_area(building, room):
    """The room's area between the finished inside faces of its walls: the size
    the owner reads on the plan. The centreline rectangle when its walls cannot
    be read."""
    try:
        import acs_room_dimensions as RD
        w, d = RD.clear_room_size(room, building)
        return w * d if 0 < w * d <= _area(room) + EPS else _area(room)
    except Exception:
        return _area(room)


def _doors(room):
    return [d for d in room.get('doors') or [] if isinstance(d, dict) and d.get('edge') in OPPOSITE]


def _door_neighbours(room, rooms):
    """Distinct rooms beyond the doors, or [] for an exterior door or missing schedule."""
    across = {}
    for door in _doors(room):
        other, _ = P._across(rooms, room, door)
        if other is None:
            return []
        across[id(other)] = other
    return list(across.values())


def _only_room(bath, rooms):
    """The one room every door of ``bath`` opens into; None for none, several or the outside."""
    across = _door_neighbours(bath, rooms)
    return across[0] if len(across) == 1 else None


def private_bedroom(bath, rooms):
    """The bedroom an en-suite bathroom opens into, and nothing else; or None."""
    bed = _only_room(bath, rooms)
    return bed if bed is not None and role(bed) in BED_ROLES and shared(bath, bed, True) else None


SERVICE_ROLES = {'maid_room', 'driver_room'}
DRESSING_ROLES = {'dressing', 'closet', 'walk_in_closet', 'wardrobe'}
_SLEEPING = BED_ROLES | SERVICE_ROLES | {'guest_bedroom', 'guest_room'}


def _restricted_bath_users(bath, rooms):
    """Bedrooms served when all doors are private, including a two-bedroom bath.

    An enclosed dressing room can be the only way into the bathroom. Follow
    its drawn doors back to the suite. A hall door, an open zone or a missing
    schedule is insufficient evidence to reject shared access. This does not
    change the confirmed en-suite count, which requires a direct paired door.
    """
    users = {}
    for room in _door_neighbours(bath, rooms):
        if role(room) in DRESSING_ROLES and all(wall(room, side) for side in OPPOSITE):
            entries = [r for r in _door_neighbours(room, rooms) if r is not bath]
            if not entries:
                return []
        else:
            entries = [room]
        for entry in entries:
            if role(entry) not in _SLEEPING:
                return []
            users[id(entry)] = entry
    return list(users.values())


def shared_baths(baths, rooms):
    """Bathrooms not reserved for specific bedrooms or service staff."""
    return [bath for bath in baths if not _restricted_bath_users(bath, rooms)]


def unserved_bedrooms(beds, baths, rooms):
    """Bedrooms with neither their own bathroom nor one shared by the storey."""
    served = set()
    for bath in baths:
        users = _restricted_bath_users(bath, rooms)
        if not users:
            return []
        served.update(id(r) for r in users)
    return [b for b in beds if id(b) not in served]


def ensuite_bedroom_count(model):
    """Bedrooms with a private bathroom, over every occupied storey instance.

    None when the model has no door data yet (a layout before openings)."""
    levels = P._occupied(model)
    instances = Counter(level['template'] for level in levels)
    rooms = {t: P._rooms(model, t) for t in instances}
    if not any(_doors(r) for floor in rooms.values() for r in floor):
        return None
    total = 0
    for template, floor in rooms.items():
        beds = {id(b) for b in (private_bedroom(r, floor) for r in floor if role(r) in BATH_ROLES) if b is not None}
        total += len(beds) * instances[template]
    return total


def _exterior_run(room, rooms):
    """Longest run of the room's perimeter not shared with an enclosed indoor room."""
    best = 0.0
    for side, other_side in OPPOSITE.items():
        line, lo, hi = edge(room, side)
        covered = []
        for other in rooms:
            if other is room or not enclosed(other) or role(other) in OUTDOOR_ROLES:
                continue
            line2, lo2, hi2 = edge(other, other_side)
            if abs(line - line2) <= EPS and min(hi, hi2) - max(lo, lo2) > EPS:
                covered.append((max(lo, lo2), min(hi, hi2)))
        cursor = lo
        for a, b in sorted(covered):
            best = max(best, a - cursor)
            cursor = max(cursor, b)
        best = max(best, hi - cursor)
    return best


def _bath_adjacent(bed, rooms):
    return any(role(r) in BATH_ROLES and shared(bed, r, False) for r in rooms if r is not bed)


DRESSING_WORDS = ('ملابس', 'دولاب', 'خزانة', 'dressing', 'closet', 'wardrobe')


def _dressing_adjacent(bed, rooms):
    """A dressing room of its own beside the bedroom (by its use, or its name)."""
    def dressing(r):
        name = str(r.get('name') or '').lower()
        return role(r) in DRESSING_ROLES or any(w in name for w in DRESSING_WORDS)
    return any(dressing(r) and shared(bed, r, False) for r in rooms if r is not bed)


def _finding(code, severity, message, template=None, room=None):
    out = {'code': code, 'severity': severity, 'message': message}
    if template is not None and room is not None:
        out['room_ref'] = [template, room.get('id')]
    return out


def _name(room):
    name = room.get('name') if isinstance(room.get('name'), str) and room['name'].strip() else room.get('id')
    return str(name).strip()[:60]


def _label(template, room):
    name = room.get('name') if isinstance(room.get('name'), str) and room['name'].strip() else room.get('id')
    return '[' + template + '/' + str(room.get('id')) + '] «' + str(name).strip()[:60] + '» '


def _fmt(value):
    return P._fmt(value)


def _small_bedrooms(building, templates, first, rooms, merged, sizes, wall_t):
    """Advisory findings: a bedroom under BEDROOM_MIN_M2 clear, and a master bedroom
    smaller than another bedroom of the dwelling (N11). A size the owner stated is never
    called small, nor compared."""
    out, sized = [], []
    for t in templates:
        for room in rooms[t]:
            if id(room) in merged or role(room) not in BED_ROLES:
                continue
            mine = owner_sized(room, sizes, wall_t)
            area = _clear_area(building, room)
            sized.append((t, room, area, mine))
            if not mine and area < BEDROOM_MIN_M2 - EPS:
                out.append(_finding('VILLA_BEDROOM_SMALL', '', _label(t, room) + 'غرفة نوم مساحتها الصافية '
                    + _fmt(area) + ' م²، أصغر من ' + _fmt(BEDROOM_MIN_M2) + ' م² المفترضة حدًّا أدنى لغرفة نوم '
                    '(سرير وخزانة وممر حولهما). كبّرها على حساب الممر أو غرفة مجاورة. (' + floor_name(first[t], building) + ')',
                    t, room))
    masters = [x for x in sized if master(x[1])]
    others = [x for x in sized if not master(x[1])]
    if len(masters) == 1 and others and not masters[0][3]:
        t, room, area, _ = masters[0]
        t2, big, big_area, big_sized = max(others, key=lambda x: x[2])
        if not big_sized and big_area > area + MASTER_SMALLER_TOL_M2:
            where = '' if first[t2] == first[t] else ' في ' + floor_name(first[t2], building)
            out.append(_finding('VILLA_MASTER_SMALLER', '', _label(t, room) + 'مساحتها الصافية ' + _fmt(area)
                + ' م²، أصغر من «' + _name(big) + '» (' + _fmt(big_area) + ' م²' + where + '). '
                'المعتاد أن تكون غرفة النوم الرئيسية أكبر غرف النوم: كبّرها، أو اجعل الغرفة الأكبر هي الرئيسية '
                'وانقل إليها حمامها الخاص. (' + floor_name(first[t], building) + ')', t, room))
    return out


# ── villa with rental flats (B10) ────────────────────────────────────────────
_CIRCULATION = {'corridor', 'lobby', 'entrance', 'landing'}       # beside the stairs and lifts


def _unit_of(room):
    value = room.get('unit_id')
    return value.strip() if isinstance(value, str) else ''


def _owned(room, unit):
    """A room the owner's dwelling ``unit`` reads: its own, or one drawn without a unit
    id (the shared stair and entrance; with ``unit`` '' the dwelling itself)."""
    return unit is None or _unit_of(room) in ('', unit)


def _owner_room(room, unit):
    """A room of the owner's dwelling proper, not a shared stair or hall."""
    return _unit_of(room) == unit if unit else (not _unit_of(room) and not core_room(room) and role(room) not in _CIRCULATION)


def owner_unit(building, brief=None, requirements=None):
    """The owner's dwelling in a villa with rental flats: its unit id; '' when it is
    the rooms drawn without one; None when the villa is divided into flats only or
    the plan draws no dwelling for the owner.

    Found by its id («owner», «مسكن المالك»…), else by bedrooms drawn without a unit
    id, else, when the plan draws one unit more than the flats asked for, as the
    largest unit."""
    found = P.villa_units(brief, requirements)
    if found is not None and found['split']:
        return None
    templates, _ = _storeys(building)
    area, loose_beds = Counter(), False
    for t in templates:
        for room in P._rooms(building, t):
            if _unit_of(room):
                area[_unit_of(room)] += _area(room)
            elif role(room) in BED_ROLES:
                loose_beds = True
    named = [u for u in area if _OWNER_ID.search(u) and not _FLAT_ID.search(u)]
    if len(named) == 1:
        return named[0]
    if loose_beds:
        return ''
    if found is not None and area and flats_drawn(building, None) > found['flats']:
        return max(area, key=lambda u: (area[u], u))
    return None


def flats_drawn(building, owner):
    """The rental flats a plan draws: unit ids other than the owner's, storey by
    storey. One id on two different storeys' plans is one flat over both (a
    duplex); on a plan repeated over storeys it is one flat a storey."""
    seen, keys = Counter(), set()
    for level in P._occupied(building):
        t = level['template']
        n, seen[t] = seen[t], seen[t] + 1
        for room in P._rooms(building, t):
            if _unit_of(room) and _unit_of(room) != owner:
                keys.add((_unit_of(room), n))
    return len(keys)


_DRAW = {'مطبخ': 'مطبخًا', 'مجلس أو صالة': 'مجلسًا أو صالة'}   # «ارسم فيها مطبخًا…»


def _flats_said(n):
    return 'شقة واحدة' if n == 1 else 'شقتين' if n == 2 else '%d شقق' % n if n <= 10 else '%d شقة' % n


def units_check(building, brief, requirements, owner):
    """(blocking, advisory) for the flats of a villa with rental flats.

    Each flat holds the minimum elements of a dwelling (UNIT_ELEMENTS_REF): one
    without a kitchen or a bathroom blocks; one without a bedroom or a living room
    or majlis is told. Fewer flats than asked, and no dwelling for the owner, are
    told in the brief's words. Each flat's own way to the street is the access
    walk's (acs_residential_access.issues)."""
    from acs_brief_check import read_by_ai
    blocking, advisory = [], []
    found = P.villa_units(brief, requirements)
    templates, first = _storeys(building)
    flats = {}
    for t in templates:
        for room in P._rooms(building, t):
            if _unit_of(room) and _unit_of(room) != owner:
                flats.setdefault(_unit_of(room), []).append((t, room))
    for number, (unit, own) in enumerate(flats.items(), 1):
        roles = {role(r) for _, r in own}
        hard = [w for w, ok in (('مطبخ', 'kitchen' in roles), ('دورة مياه', bool(roles & BATH_ROLES))) if not ok]
        soft = [w for w, ok in (('غرفة نوم', bool(roles & BED_ROLES)),
                                ('مجلس أو صالة', bool(roles & LIVING_ROLES))) if not ok]
        if not hard and not soft:
            continue
        t, room = own[0]
        floors = ' و'.join(dict.fromkeys(floor_name(first[x], building) for x, _ in own))
        named = re.fullmatch(r'(?:apartment|flat)[_-]?(\d+)', unit)
        item = _finding('VILLA_UNIT_INCOMPLETE' if hard else 'VILLA_UNIT_ELEMENTS', '', _label(t, room)
                        + 'الشقة ' + (named.group(1) if named else str(number)) + ' (' + floors + ') بلا '
                        + ' ولا '.join(hard + soft) + '. كل شقة وحدة سكنية مستقلة: ارسم فيها '
                        + ' و'.join(_DRAW.get(w, w) for w in hard + soft) + '. — ' + UNIT_ELEMENTS_REF + '.', t, room)
        item['severity'] = 'error' if hard else 'advisory'
        (blocking if hard else advisory).append(item)
    if found is not None:
        asked = P.villa_units_text(found)
        drawn = flats_drawn(building, owner)
        if drawn < found['flats'] and not read_by_ai(requirements):      # his list's own line counts them
            more = found['flats'] - drawn
            # «في طلبك» keeps the asked units in the nominative («وشقتان»).
            advisory.append(_finding('VILLA_UNITS_FEWER', 'advisory', 'في طلبك ' + asked + '، والمخطط '
                                     + ('يرسم ' + _flats_said(drawn) + ' فقط' if drawn else 'لا يرسم أي شقة')
                                     + '. أضف ' + _flats_said(more)
                                     + ('، لها' if more == 1 else '، لكل منهما' if more == 2 else '، لكل منها')
                                     + ' مطبخ ودورة مياه.'))
        if owner is None and not found['split']:
            advisory.append(_finding('VILLA_OWNER_UNIT_MISSING', 'advisory', 'في طلبك ' + asked + '، ولا يظهر في '
                                     'المخطط مسكن للمالك: كل وحداته شقق. اجعل مسكن المالك وحدة واحدة واضحة '
                                     'بمجلسه وغرف نومه ومطبخه.'))
    return blocking[:64], advisory[:64]


# ── review ───────────────────────────────────────────────────────────────────
# These are comfort targets for the interview, not accessibility standards.
NEAR_DOOR_M = 6.0
ELDER_CORRIDOR_M = 1.2
_ELDER = re.compile(r'اجداد|كبار السن|المسنين|(?:^|\s)(?:لل|ال)?جد(?:ه|ين|ان)?\b|grand(?:parent|mother|father)|elder|senior')
_VISITOR = re.compile(r'ضيوف|ضيف|guest')


def _bed_label(room):
    return _norm(_name(room) + ' ' + str(room.get('id', ''))).replace('_', ' ')


_ENTRY = {'entrance', 'entry', 'lobby', 'foyer', 'guest_lobby', 'vestibule'}
_HALL = _ENTRY | {'hall', 'hallway', 'corridor', 'passage', 'landing', 'distributor', 'circulation', 'reception'}
_FAMILY_LIVING = (LIVING_ROLES - {'majlis'}) | {'family_room', 'family_living', 'living_room', 'lounge'}


def _household_links(floor):
    """Only open passages and aligned door pairs join the rooms."""
    links = {i: {} for i in range(len(floor))}
    for i, a in enumerate(floor):
        for j in range(i + 1, len(floor)):
            point = drawn_passage(a, floor[j])
            if point is not None:
                links[i][j] = links[j][i] = point
    return links


def _nearest(links, starts, targets, passage):
    """Shortest door-to-door walk, straight inside each permitted room.
    Two doors entering the same room are different points in the search."""
    queue = [(0., i, point, ()) for i, point in starts]
    heapq.heapify(queue)
    visited = set()
    while queue:
        distance, i, point, path = heapq.heappop(queue)
        if i in targets:
            return distance, i, path
        if i not in passage or (i, point) in visited:
            continue
        visited.add((i, point))
        for j, door in links[i].items():
            if j in targets or j in passage:
                heapq.heappush(queue, (distance + math.dist(point, door), j, door, path + (i,)))


def _elder_route(building, t, floor, links, bed, baths, passage):
    """Walk from the bedroom door to a bath door on the same level. Neither
    furniture nor thresholds are measured, so a short walk never certifies access."""
    from acs_residential_access import short_side

    room = floor[bed]
    near = _nearest(links, links[bed].items(), baths, passage)
    if near is None:
        return _finding('VILLA_ELDER_BATH_ROUTE', '', _label(t, room) +
            'لا يظهر طريق داخلي إلى حمام في الدور نفسه عبر الممر أو الصالة. اجعل الحمام ملاصقًا للغرفة أو '
            'اربطهما بممر قصير دون عبور المطبخ أو غرفة نوم أخرى.', t, room)
    distance, bath, path = near
    if distance > NEAR_DOOR_M + EPS:
        return _finding('VILLA_ELDER_BATH_FAR', '', _label(t, room) +
            'المسار إلى باب «' + _name(floor[bath]) + '» نحو ' + _fmt(distance) +
            ' م بين الأبواب. نقترح تقريب الحمام إلى ' + _fmt(NEAR_DOOR_M) + ' م أو أقل لراحة الأجداد.', t, room)
    # Flag a narrow corridor only when *every* allowed way to a bath needs it.
    # A second, wider route takes precedence over a narrow shortcut.
    for i in path:
        if role(floor[i]) not in {'corridor', 'hallway', 'passage'}:
            continue
        width, clear = short_side(building, floor[i])
        if clear and width < ELDER_CORRIDOR_M - EPS and not baths.intersection(
                reachable([bed], (passage - {i}) | baths | {bed}, links)):
            return _finding('VILLA_ELDER_CORRIDOR', '', _label(t, floor[i]) +
                'عرض الممر الصافي على طريق الأجداد إلى الحمام ' + _fmt(width) +
                ' م. نقترح توسيعه إلى ' + _fmt(ELDER_CORRIDOR_M) + ' م على الأقل لسهولة الحركة، '
                'ومراجعة العتبات ومساحة الدوران مع المهندس.', t, floor[i])


def _overnight_route(t, floor, links, guests, halls):
    """One independent overnight room near an entry fulfils this preference."""
    indices = {id(room): i for i, room in enumerate(floor)}
    exterior = [(indices[id(r)], point) for _, r, point, _ in P._entries(floor, single=True)]
    entries = [(i, point) for i, point in exterior if i in halls]
    if not entries or any(i in guests for i, _ in exterior):
        return
    near = _nearest(links, entries, set(guests), halls)
    if near is not None and near[0] <= NEAR_DOOR_M + EPS:
        return
    room = floor[guests[0]]
    return _finding('VILLA_OVERNIGHT_ENTRY', '', _label(t, room) +
        'راجع طريق الضيوف من المدخل إلى غرفة المبيت. نقترح ممرًا مستقلًا بطول ' +
        _fmt(NEAR_DOOR_M) + ' م أو أقل يحفظ خصوصية الأسرة.', t, room)


def _household_advice(building, brief, templates, rooms, ground):
    """Optional interview answers add review notes only, scoped to this dwelling. ``ground``: the storey
    entered from the street (_ground), where the grandparents climb no stair and the guests come in."""
    wanted = household_preferences(brief)
    if not wanted:
        return
    storey = floor_name(_storeys(building)[1].get(ground, 0), building)
    for t in templates:
        if t != ground and not wanted.intersection(('private_corridor', 'screened_baths')):
            continue
        floor = rooms[t]
        roles = [role(r) for r in floor]
        bedrooms = {i: _bed_label(r)
                    for i, r in enumerate(floor) if roles[i] in BED_ROLES | {'guest_bedroom', 'guest_room'}}
        elders = [i for i, label in bedrooms.items() if _ELDER.search(label)]
        guests = [i for i, label in bedrooms.items() if _VISITOR.search(label) or roles[i].startswith('guest')]
        overnight = [i for i in guests if i not in elders]
        if t == ground and 'elders' in wanted and not elders:
            other = next(((u, r) for u in templates if u != ground for r in rooms[u]
                          if role(r) in BED_ROLES and _ELDER.search(_bed_label(r))), None)
            if other:
                yield _finding('VILLA_ELDER_ROOM', '', _label(*other) +
                               'تقع خارج ' + storey + '. انقلها إلى ' + storey + ' لتقليل الحاجة إلى الدرج.', *other)
            else:
                yield _finding('VILLA_ELDER_ROOM', '', 'لم نتعرّف على غرفة نوم للأجداد في ' + storey + '. '
                               'حدّد الغرفة باسم «غرفة نوم الأجداد» أو خصّص لهم غرفة في هذا الدور.')
        if t == ground and 'overnight' in wanted and not overnight:
            yield _finding('VILLA_OVERNIGHT_ROOM', '', 'لم نتعرّف على غرفة مستقلة لمبيت الضيوف قرب المدخل. '
                           'حدّدها باسم «غرفة نوم الضيوف» أو خصّص لهم غرفة مستقلة عن المجلس وغرف الأسرة.')
        baths = {i for i, use in enumerate(roles) if use in BATH_ROLES}
        elder_route = t == ground and 'step_free' in wanted and elders and baths
        guest_route = t == ground and 'overnight' in wanted and overnight
        family_route = baths and wanted.intersection(('private_corridor', 'screened_baths'))
        if not (elder_route or guest_route or family_route) or not any(_doors(r) for r in floor):
            continue
        links = _household_links(floor)
        halls = {i for i, use in enumerate(roles) if use in _HALL}
        living = {i for i, use in enumerate(roles) if use in _FAMILY_LIVING}
        dressing = {i for i, use in enumerate(roles) if use in DRESSING_ROLES}
        if elder_route:
            note = _elder_route(building, t, floor, links, elders[0], baths, halls | living | dressing)
            if note:
                yield note
        if guest_route:
            note = _overnight_route(t, floor, links, overnight, halls)
            if note:
                yield note
        if 'private_corridor' in wanted and baths:
            guest_zone = {i for i in halls | baths if roles[i].startswith('guest')
                          or _VISITOR.search(_norm(_name(floor[i]))) or 'مجلس' in _name(floor[i])}
            private = {i for i in halls - guest_zone if roles[i] not in _ENTRY
                       and not any(roles[j].startswith('majlis') for j in links[i])}
            family = baths - guest_zone
            reached = reachable(family, family | private | dressing, links)
            for i in bedrooms:
                if i not in guests and not reached.intersection(links[i]):
                    yield _finding('VILLA_FAMILY_BATH_ROUTE', '', _label(t, floor[i]) +
                        'لا يظهر طريق خاص إلى حمام الأسرة. اربط باب الغرفة بحمام مباشر أو بممر عائلي '
                        'بعيد عن المدخل ومسار المجلس.', t, floor[i])
                    break
        if 'screened_baths' in wanted:
            for b in sorted(baths):
                direct = next((j for j in links[b] if j in living or roles[j] in ('entry', 'entrance')), None)
                if direct is not None:
                    yield _finding('VILLA_BATH_PRIVACY', '', _label(t, floor[b]) +
                        'يفتح مباشرة على «' + _name(floor[direct]) +
                        '». راجع خط النظر وفكّر في نقل الباب إلى موزّع جانبي أو إضافة حاجز للخصوصية.', t, floor[b])
                    break


def check(building, brief, requirements, plot=None, unit=None):
    """(blocking, advisory) livability findings for one villa or house.

    The caller has established a single dwelling and valid geometry. ``plot``
    is the revision's plot-rules block: its own zoning check already reports a
    majlis far from the entrance, so that check runs here only without it.

    B10: in a villa with rental flats ``unit`` is the owner's dwelling
    (``owner_unit``): only its rooms and the rooms drawn without a unit id (the
    shared stair and entrance) are read, on the storeys it is drawn on."""
    from acs_brief_check import read_by_ai
    program = confirmed_program(requirements)
    listed = read_by_ai(requirements)              # his list says what he asks for, and its rows are checked
    wishes = None if listed else brief
    blocking, advisory = [], []
    def add(hard, item, **told):
        """``told``: what was read in his sentences and what the plan has, when only his words make this
        a stop: he is asked about it (acs_brief_check.ask). A rule and the villa form hold."""
        item['severity'] = 'error' if hard else 'advisory'
        if hard and told:
            from acs_brief_check import ask
            item['ask'] = ask(**told)
        (blocking if hard else advisory).append(item)
    templates, first = _storeys(building)
    if not templates:
        return blocking, advisory
    every = {t: P._rooms(building, t) for t in templates}
    rooms = {t: [r for r in every[t] if _owned(r, unit)] for t in templates}
    building_ground = _ground(building, templates)
    if unit is not None:
        templates = [t for t in templates if any(_owner_room(r, unit) for r in rooms[t])]
        if not templates:
            return blocking, advisory
    ground = _ground(building, templates)
    merged = set()
    for t in templates:
        for room in rooms[t]:
            if aggregate(room):
                merged.add(id(room))
                add(True, _finding('VILLA_AGGREGATE_ROOM', 'error', _label(t, room) + 'فراغ واحد مساحته '
                    + _fmt(_area(room)) + ' م² باسم أو استخدام يجمع عدة غرف. ارسم كل غرفة نوم وكل حمام فراغًا '
                    'مستقلًا باسم مفرد (غرفة نوم ١، غرفة نوم ٢، حمام…) بأبعاده وبابه. (' + floor_name(first[t], building) + ')', t, room))
    sizes, wall_t = stated_sizes(brief), _wall_t(building)
    for t in templates:
        for room in rooms[t]:
            if id(room) in merged or role(room) not in BED_ROLES or _area(room) <= bed_max(room) + EPS \
                    or owner_sized(room, sizes, wall_t):
                continue
            # Launch QA round 2 (P-101): the note said «مساحتها 30.96 م²» of a master
            # bedroom the plan and its PDF show 4.10 x 7.00 = 28.70 m² clear, under the
            # 30 m² it is compared with. The owner reads and states clear sizes, so the
            # bedroom's clear area is what is compared and said.
            area, limit, main = _clear_area(building, room), bed_max(room), master(room)
            if area <= limit + EPS:
                continue
            hard = program is not None or area >= BEDROOM_UNAMBIGUOUS_M2 - EPS
            # Owner journey 2026-11-30: a master bedroom whose bath and dressing are already
            # their own rooms beside it was told to separate them. Only what is missing is said.
            missing = [word for word, found in (('الحمام الخاص', _bath_adjacent(room, rooms[t])),
                                                ('غرفة الملابس', _dressing_adjacent(room, rooms[t]))) if not found]
            separate = ('، واجعل ' + ' و'.join(missing) + (' فراغين منفصلين' if len(missing) == 2 else ' فراغًا منفصلًا')
                        ) if missing else ''
            add(hard, _finding('VILLA_BEDROOM_OVERSIZED', '', _label(t, room) + 'غرفة نوم مساحتها الصافية ' + _fmt(area)
                + ' م²، أكبر من ' + _fmt(limit) + (' م² المعتادة لغرفة النوم الرئيسية. صغّرها' if main else
                ' م² المفترضة لغرفة نوم واحدة. قسّمها إلى غرف أو صغّرها')
                + separate + '. (' + floor_name(first[t], building) + ')', t, room))
    for item in _small_bedrooms(building, templates, first, rooms, merged, sizes, wall_t):
        add(False, item)
    for item in _household_advice(building, brief, templates, rooms, building_ground):
        add(False, item)
    baths = {t: [r for r in rooms[t] if role(r) in BATH_ROLES] for t in templates}
    beds = {t: [r for r in rooms[t] if role(r) in BED_ROLES] for t in templates}
    if not any(baths.values()):
        floors = [floor_name(first[t], building) for t in templates if beds[t]]
        add(True, _finding('VILLA_NO_BATHROOM', 'error', 'لا يوجد في المسكن أي حمام أو دورة مياه'
            + (' (غرف النوم في ' + ' و'.join(floors) + ')' if floors else '') + '. أضف حمامًا في كل دور فيه '
            'غرف نوم، وحمامًا خاصًا لغرفة النوم الرئيسية، ودورة مياه للضيوف قرب المجلس.'))
    else:
        for t in templates:
            if beds[t] and not baths[t]:
                add(program is not None, _finding('VILLA_FLOOR_WITHOUT_BATHROOM', '', _label(t, beds[t][0])
                    + floor_name(first[t], building) + ' فيه ' + str(len(beds[t])) + ' من غرف النوم بلا أي حمام. أضف حمامًا '
                    'مشتركًا في هذا الدور أو حمامًا خاصًا لغرفة النوم الرئيسية.', t, beds[t][0]))
                continue
            left = unserved_bedrooms(beds[t], baths[t], rooms[t])
            if left:
                owners = list(dict.fromkeys(_name(r) for bath in baths[t]
                                            for r in _restricted_bath_users(bath, rooms[t])))
                add(program is not None, _finding('VILLA_FLOOR_WITHOUT_SHARED_BATHROOM', '', _label(t, left[0])
                    + ''.join('و«' + _name(b) + '» ' for b in left[1:4]) + ('وغيرها ' if len(left) > 4 else '')
                    + 'في ' + floor_name(first[t], building) + ' بلا حمام تصل إليه: '
                    + ('حمام هذا الدور لا يُدخل إليه إلا من ' + ' أو '.join('«' + n + '»' for n in owners[:3])
                       if owners else 'لا حمام في هذا الدور يُدخل إليه من الممر')
                    + '. أضف حمامًا مشتركًا يُدخل إليه من الممر أو الصالة.', t, left[0]))
        guest = shared_baths(baths[ground], rooms[ground])
        # The owner's dwelling drawn only upstairs has no ground floor of its own to ask of.
        if not guest and ground == building_ground:
            # A house on a slope: the bathroom its guests use may stand under the storey the street meets. The
            # design has it, so that is told and never stops the approval (26 Dec 2026: the free answer to «أي الدورين
            # على مستوى الشارع؟» stopped a sound villa with «لا توجد دورة مياه للضيوف في الدور الأرضي», where it was).
            low = {l['template'] for l in under_entrance(building, P._occupied(building))}
            below = next(((t, bath) for t in templates if t in low for bath in shared_baths(baths[t], rooms[t])), None)
            # The confirmed bathroom count includes the guest WC (villa form).
            asked = not below and (program is not None or guest_wc_requested(wishes))
            add(asked, _finding('VILLA_GUEST_WC_MISSING', '', 'لا توجد دورة مياه للضيوف في ' + floor_name(first[ground], building)
                + ' (حمام يمكن دخوله دون المرور بغرفة نوم أو غرفة السائق أو العاملة). أضفها قرب المجلس أو بهو المدخل حتى لا يعبر الضيوف منطقة الأسرة.'
                + (' الحمام الذي يصلون إليه الآن هو «' + _name(below[1]) + '» في ' + floor_name(first[below[0]], building)
                   + '، فهي ملاحظة لا تمنع الاعتماد.' if below else
                   '' if asked or listed else ' لم يذكرها الوصف صراحة، فهي ملاحظة لا تمنع الاعتماد.')),
                **({} if program is not None else {'understood': 'دورة مياه للضيوف قرب المجلس أو المدخل', 'drawn': 'لا يوجد',
                                                   'tick': 'أقبل التصميم بلا دورة مياه للضيوف'}))
    if plot is None:
        hard = P.zoning_requested(wishes)
        found_hard, found_soft = [], []
        P._zoning(building, {'zoning_requested': hard, 'dwelling': P.VILLA_UNITS if unit else P.VILLA},
                  found_hard, found_soft)
        mine = {(t, r.get('id')) for t in templates for r in rooms[t]}
        for item in found_hard + found_soft:
            if item.get('code') == 'PLOT_ZONING_MAJLIS_FAR' and (unit is None or tuple(item.get('room_ref') or ()) in mine):
                add(hard, dict(item, code='VILLA_MAJLIS_FAR'))
    asked = kitchen_exterior_requested(wishes)
    for t in templates:
        for room in rooms[t]:
            # Measured against every room of the storey: a flat beside the kitchen is not outside.
            if role(room) == 'kitchen' and _exterior_run(room, every[t]) < WINDOW_RUN_M - EPS:
                add(asked, _finding('VILLA_KITCHEN_INTERIOR', '', _label(t, room) + 'المطبخ لا يقع على جدار خارجي، '
                    'فلا نافذة ولا تهوية طبيعية له. انقله إلى واجهة خارجية بجوار غرفة الطعام. ('
                    + floor_name(first[t], building) + ')', t, room), understood='المطبخ على جدار خارجي',
                    drawn='«' + _name(room) + '» بلا جدار خارجي', tick='أقبل المطبخ في مكانه')
    return blocking[:128], advisory[:128]


# ── layout repair ────────────────────────────────────────────────────────────
def layout_findings(building, requirements, brief=None):
    """Structured findings for the layout repair, before any opening exists.

    The unambiguous failures always; with the confirmed villa program also a
    bedroom over BEDROOM_MAX_M2, a bedroom storey without a bathroom, no
    bathroom on the ground storey, an interior kitchen and a master bedroom
    with no bathroom beside it. They inform the repair; the review decides. A
    bedroom the brief sized itself (``brief``) is not called oversized."""
    program = confirmed_program(requirements)
    templates, first = _storeys(building)
    ground = _ground(building, templates)
    rooms = {t: P._rooms(building, t) for t in templates}
    sizes, wall_t = stated_sizes(brief), _wall_t(building)
    out = []
    for t in templates:
        for room in rooms[t]:
            area = round(_clear_area(building, room), 2)     # the size the review reads
            if aggregate(room):
                out.append({'code': 'VILLA_AGGREGATE_ROOM', 'room_ref': [t, room.get('id')], 'area_m2': area,
                            'fix': 'split into separate rooms: one bedroom or one bathroom each, singular names'})
            elif role(room) in BED_ROLES and not owner_sized(room, sizes, wall_t) and (
                    area >= BEDROOM_UNAMBIGUOUS_M2 - EPS or (program is not None and area > bed_max(room) + EPS)):
                out.append({'code': 'VILLA_BEDROOM_OVERSIZED', 'room_ref': [t, room.get('id')], 'area_m2': area,
                            'max_m2': bed_max(room)})
    baths = {t: [r for r in rooms[t] if role(r) in BATH_ROLES] for t in templates}
    beds = {t: [r for r in rooms[t] if role(r) in BED_ROLES] for t in templates}
    if templates and not any(baths.values()):
        out.append({'code': 'VILLA_NO_BATHROOM', 'fix': 'add the confirmed bathrooms (role bathroom)'})
    elif program is not None:
        for t in templates:
            if beds[t] and not baths[t]:
                out.append({'code': 'VILLA_FLOOR_WITHOUT_BATHROOM', 'room_ref': [t, beds[t][0].get('id')]})
            elif beds[t] and unserved_bedrooms(beds[t], baths[t], rooms[t]):
                left = unserved_bedrooms(beds[t], baths[t], rooms[t])
                out.append({'code': 'VILLA_FLOOR_WITHOUT_SHARED_BATHROOM', 'room_ref': [t, left[0].get('id')],
                            'fix': 'a shared bathroom (role bathroom) entered from the corridor or hall of this '
                                   'storey, for the bedrooms without their own'})
        if templates and not shared_baths(baths[ground], rooms[ground]):
            out.append({'code': 'VILLA_GUEST_WC_MISSING', 'template': ground,
                        'fix': 'guest WC (role bathroom) on the ground storey beside the majlis or the entrance'})
        if program.get('ensuite') and not any(_bath_adjacent(b, rooms[t]) for t in templates for b in beds[t]):
            out.append({'code': 'VILLA_ENSUITE_MISSING',
                        'fix': 'a bathroom sharing a wall with the master bedroom, entered only from it'})
    if program is not None:
        for t in templates:
            for room in rooms[t]:
                if role(room) == 'kitchen' and _exterior_run(room, rooms[t]) < WINDOW_RUN_M - EPS:
                    out.append({'code': 'VILLA_KITCHEN_INTERIOR', 'room_ref': [t, room.get('id')],
                                'fix': 'move the kitchen onto an exterior wall'})
    return out[:64]
