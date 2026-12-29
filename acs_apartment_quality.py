"""Livability guards for generated apartment buildings (the quick generator).

Owner QA 2026-11-29 (R-6): the card «صالة أوسع» drew a 4 × 4 m living room
beside a 4 × 7 m bedroom and 2.8 × 7 m strip bedrooms; a later version put two
unequal flats (about 4 m and 7 m wide) on one floor, a 4 × 3 m living room and
an 8.5 × 3 m bedroom, and four storeys with no lift. A room count sees none of
that. These rules are measured on the layout after planning and before the
openings (acs_residential_generation.prepare_layout: a free deterministic
repair first, then the layout repair call within the job's call ceiling) and
again in the review, where whatever is left is an advisory note in Arabic.
Every threshold is a stated planning assumption, not a regulation:

APT_LIVING_SMALLER_THAN_BEDROOM
    In each flat the living room (the largest, when there are several) has at
    least the area of the flat's largest bedroom: the family's shared room is
    never the smallest of its main rooms.
APT_ROOM_PROPORTION
    Bedrooms, living rooms, majlis, dining and family rooms and offices: the
    long side at most twice the short side (1:2), flagged beyond 2.1 (a 5 %
    drawing tolerance). At 1:2 a room still furnishes on both axes (a 3 × 6 m
    living room takes facing sofas and a passage; a 3 × 6 m bedroom a bed and
    a wardrobe wall); beyond it the room is a strip whose furniture lines one
    wall and whose remainder is corridor (R-6's 2.8 × 7 m bedrooms are 1:2.5).
    Kitchens are exempt: a galley kitchen (say 2.4 × 5 m) is a sound layout.
APT_UNITS_UNBALANCED
    Flats with the same room program on one floor differ by at most 15 % of
    the larger one's area, unless the brief asks for different sizes (same
    rooms, same rent: R-6's 4 m and 7 m wide flats were about 43 % apart).
APT_LIFT_MISSING
    A building of four or more storeys has a passenger lift unless the brief
    rules one out. The codebase cites no residential lift clause (acs_plot_rules
    cites the 2024 MOMAH residential requirements for setbacks, coverage and
    parking only; the MOMRA lift clause in acs_healthcare_program is for health
    facilities), so this is ACS's disclosed planning assumption.
APT_OPTION_LIVING_SMALL
    The card «صالة أوسع» (residential-program.mjs option A) plans a 24 m²
    living room against 18 m² on the other cards: its drawn living room is at
    least 85 % of 24 m² (20.4 m²), so it really is the larger one.
APT_DOOR_NARROW (review only, D1-31)
    A flat's door narrower than the leaf acs_drafting_standards gives its room
    (narrow_doors). The standard calls those widths common practice, not legal
    minimums: a note, never blocking.
APT_FLATS_CONNECTED (review only)
    A door between two rooms of different flats (flats_connected). Two flats of one
    family may be joined on purpose, so it is a note that asks, never blocking.
"""
from collections import Counter
import math
import re

from acs_brief_check import IN_CLAUSE, NEGATION, NOT_NEEDED
from acs_geometry_contract import people_lift

EPS = 1e-6
MAX_RATIO = 2.0
RATIO_TOLERANCE = 0.05            # flagged above MAX_RATIO * (1 + RATIO_TOLERANCE) = 2.1
PROPORTION_ROLES = ('bedroom', 'living', 'majlis', 'dining', 'family', 'office')
BALANCE_TOLERANCE = 0.15          # smallest same-program flat >= 85 % of the largest
LIFT_MIN_STOREYS = 4
# residential-program.mjs ``areas.living`` per card (a parity test keeps them equal).
LIVING_TARGET_M2 = {'A': 24.0, 'B': 18.0, 'C': 18.0}
OPTION_TOLERANCE = 0.15
OPTION_TITLES = {'A': 'صالة أوسع', 'B': 'غرف أكثر للأسرة', 'C': 'خصوصية الضيوف'}
# Clear short sides the deterministic repair keeps (PLANNING_SYSTEM's targets).
MIN_SIDE_M = {'bedroom': 2.7, 'living': 3.0, 'majlis': 3.0, 'dining': 3.0, 'family': 3.0, 'office': 2.4, 'kitchen': 2.1}
MIN_AREA_M2 = {'bedroom': 9.0, 'living': 12.0, 'majlis': 12.0, 'dining': 9.0, 'family': 12.0, 'office': 6.0, 'kitchen': 6.0}
MOVABLE_ROLES = frozenset(MIN_SIDE_M)
PROGRAM_ROLES = ('bedroom', 'living', 'majlis', 'kitchen', 'bathroom', 'dining', 'office', 'maid_room', 'laundry')
GRID_M = 0.05
CODES = ('APT_LIVING_SMALLER_THAN_BEDROOM', 'APT_ROOM_PROPORTION', 'APT_UNITS_UNBALANCED', 'APT_LIFT_MISSING',
         'APT_OPTION_LIVING_SMALL', 'APT_DOOR_NARROW', 'APT_FLATS_CONNECTED')

def _norm(text):
    text = re.sub('[ـً-ْ]', '', text if isinstance(text, str) else '')
    return text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا').replace('ة', 'ه').replace('ى', 'ي')


_CHOSEN = re.compile(r'الخيار المختار:\s*(' + '|'.join(map(re.escape, OPTION_TITLES.values())) + ')')
# The negation words are acs_brief_check's (review 51: «ما أبي مصعد», «مو لازم مصعد» read as
# a lift asked for); a word that ends in «لا» («فيلا مع مصعد») is not «لا».
# Each word between stays in the clause: «بدون قبو. مصعد للدورين» and «مصعد للدورين. ما أبي
# مسبح» ask for a lift (acs_brief_check.IN_CLAUSE).
_NO_LIFT = re.compile(r'(?<!\w)(?:' + NEGATION + r'|دون|غير)[^\S\n]+(?:' + IN_CLAUSE + r'){0,2}(?:ال)?مصعد'
                      r'|(?:ال)?مصعد[^\S\n]+(?:' + IN_CLAUSE + r')?(?:' + NOT_NEEDED
                      + r'|(?:غير|مو|ما|ليس)[^\S\n]+(?:' + IN_CLAUSE + r')?(?:مطلوب|ضروري|لازم|يلزم|نحتاج|احتاج|نبي|ابي))'
                      r'|without\s+(?:an?\s+)?(?:elevator|lift)|no\s+(?:elevator|lift)'
                      r'|(?:elevator|lift)\s+(?:is\s+)?not\s+(?:needed|required)', re.I)
_UNEQUAL = re.compile(r'(?:مختلف|متفاوت|غير\s+متساوي|غير\s+متماثل)\S*\s+(?:\S+\s+){0,2}(?:ال)?(?:مساح|حجم|احجام)'
                      r'|(?:ال)?(?:شقق|شقتين|شقتان)\s+(?:\S+\s+){0,3}(?:مختلف|متفاوت|غير\s+متساوي)'
                      r'|شقه\s+(?:كبيره|اكبر|واسعه)\s+(?:\S+\s+){0,3}(?:و\s*)?(?:شقه\s+)?(?:صغيره|اصغر)'
                      r'|شقه\s+(?:صغيره|اصغر)\s+(?:\S+\s+){0,3}(?:و\s*)?(?:شقه\s+)?(?:كبيره|اكبر|واسعه)'
                      r'|different\s+sizes?|unequal', re.I)


def chosen_option(brief):
    """'A', 'B' or 'C' when the brief carries a per-flat card choice (residential-options.mjs)."""
    found = _CHOSEN.search(brief) if isinstance(brief, str) else None
    if not found:
        return None
    return next(k for k, v in OPTION_TITLES.items() if v == found.group(1))


def lift_ruled_out(brief):
    """Whether the brief rules a lift out: these words, or any the brief reader rules a lift
    out with (acs_brief_check.ruled_out: «ما ودي بمصعد»، «المصعد ماله داعي»، «بدون أصنصير», FB-04)."""
    import acs_brief_check as BC
    return bool(_NO_LIFT.search(_norm(brief))) or (isinstance(brief, str) and BC.ruled_out(brief, "elevator") is not None)


def unequal_requested(brief):
    return bool(_UNEQUAL.search(_norm(brief)))


def lift_assumed(levels, brief):
    """A lift the plan should carry under the LIFT rule (storeys counted from the ground)."""
    return type(levels) is int and levels >= LIFT_MIN_STOREYS and not lift_ruled_out(brief)


# The per-flat cards' room areas (residential-program.mjs ``areas``) as net
# [width, depth] targets for the planner, none longer than 1:1.5. A planning
# target, not a checked size: the review measures the APT_* rules above.
CARD_TARGET_M = {'bedroom': (3.3, 3.6), 'kitchen': (2.8, 3.6), 'bathroom': (1.8, 2.5), 'majlis': (3.6, 5.0)}
CARD_LIVING_M = {'A': (4.0, 6.0), 'B': (3.6, 5.0), 'C': (3.6, 5.0)}


def card_targets(option):
    """{role: (width, depth)} for a per-flat card's rooms, or {} without a card."""
    if option not in CARD_LIVING_M:
        return {}
    return dict(CARD_TARGET_M, living=CARD_LIVING_M[option])


LIFT_NOTE = ('مصعد ركاب بجوار الدرج في كل الأدوار: افتراض تخطيطي من ACS لمبنى من ' + str(LIFT_MIN_STOREYS)
             + ' أدوار فأكثر، لا اشتراط متحقق من «اشتراطات إنشاء المباني السكنية»؛ اطلب حذفه إن لم يلزم.')


# The lift's planning size on wall centrelines: the shaft acs_floor_program pre-places
# (LIFT_W × LIFT_D). An ACS planning size, not a checked rule: no source ACS holds gives
# a lift's minimum (readiness D1-29 leaves it open).
LIFT_TARGET_M = (2.0, 2.2)
_LIFT_SIZE = '%.1f × %.1f م' % LIFT_TARGET_M
# Where the lift opens (FB-13, D1-29): a lift the planner put into the stair room opened
# onto the flight on one storey and onto the half landing on the next.
LIFT_DOOR_PROMPT = 'بابه على بهو الدور أو الممر المشترك، لا داخل غرفة الدرج ولا على درجاتها.'
LIFT_PROMPT = ('مصعد ركاب role=elevator وcore_id=elevator_core بجوار الدرج بالمستطيل نفسه في كل الأدوار '
               '(نحو ' + _LIFT_SIZE + '): افتراض تخطيطي معلن لمبنى من ' + str(LIFT_MIN_STOREYS)
               + ' أدوار فأكثر؛ ' + LIFT_DOOR_PROMPT)
# A lift the brief names reached the planner with no size (FB-13, D1-27: the planner
# squeezed one in and left an unassigned pocket beside it). Its size is the same
# planning size, said as such, unless the brief gives one.
LIFT_NAMED_PROMPT = ('المصعد المذكور في الطلب: role=elevator وcore_id=elevator_core بجوار الدرج بالمستطيل نفسه '
                     'في كل الأدوار، نحو ' + _LIFT_SIZE + ' على محاور الجدران ما لم يذكر الطلب مقاسه '
                     '(مقاس تخطيطي من ACS، لا اشتراط متحقق)؛ ' + LIFT_DOOR_PROMPT)
_LIFT_WORD = re.compile(r'مصعد|\belevator\b|\blift\b', re.I)


def lift_named(brief):
    """The brief itself speaks of a lift (wanted or not): no assumption is made then."""
    return bool(_LIFT_WORD.search(_norm(brief)))


def disclose_lift(building):
    """State the lift assumption on a plan that carries a lift it was not asked for."""
    meta = building.get('meta') if isinstance(building, dict) else None
    floors = building.get('floors') if isinstance(building, dict) else None
    if not isinstance(floors, dict) or not any(
            isinstance(r, dict) and people_lift(r)
            for f in floors.values() if isinstance(f, dict) for r in f.get('rooms') or []):
        return building
    if not isinstance(meta, dict):
        building['meta'] = meta = {}
    notes = meta.get('assumptions')
    if not isinstance(notes, list):
        meta['assumptions'] = notes = []
    if LIFT_NOTE not in notes:
        notes.append(LIFT_NOTE)
    return building


# ── geometry ─────────────────────────────────────────────────────────────────
def _role(room):
    from acs_residential_generation import _canonical_role
    value = room.get('role')
    return _canonical_role(value) or (value.strip().lower() if isinstance(value, str) else '')


def _area(room):
    return room['rect'][2] * room['rect'][3]


def _ratio(rect):
    short, long_ = sorted(rect[2:])
    return long_ / short if short > EPS else math.inf


def _fmt(value):
    value = round(float(value), 1)
    return str(int(value)) if value == int(value) else str(value)


def _dims(rect):
    return _fmt(rect[2]) + ' × ' + _fmt(rect[3]) + ' م'


def _clear(room, building):
    """(w, d) of a room between its wall faces, as the sheets measure it (acs_room_dimensions)."""
    import acs_room_dimensions as RD
    try:
        return RD.clear_room_size(room, building)
    except Exception:          # malformed walls: measured as walled all round
        return RD.clear_from_rect(room['rect'][2], room['rect'][3], {e: 'interior' for e in RD.EDGES},
                                  RD.thicknesses(building))


def _clear_dims(room, building):
    """«3.00 × 4.20 م صافيًا»: owner launch test 2026-12-02 (A-9), a size the owner reads is
    clear, never the room's centreline rectangle unlabelled."""
    import acs_room_dimensions as RD
    return RD.size_label(*_clear(room, building)) + ' م صافيًا'


def _name(room):
    name = room.get('name')
    return name.strip()[:60] if isinstance(name, str) and name.strip() else str(room.get('id'))


def _label(template, room):
    return '[' + template + '/' + str(room.get('id')) + '] '


def _storeys(building):
    import acs_plot_rules as P
    return P._occupied(building)


def _templates(building):
    return list(dict.fromkeys(l['template'] for l in _storeys(building)))


def _units(rooms):
    out = {}
    for room in rooms:
        unit = room.get('unit_id')
        if isinstance(unit, str) and unit:
            out.setdefault(unit, []).append(room)
    return out


def applies(building, brief=None, requirements=None):
    """An apartment building: flats with bedrooms, not one villa or house."""
    from acs_residential_access import NON_DWELLING, SINGLE_DWELLING, dwelling_kind, scoped
    try:
        return scoped(building) and dwelling_kind(building, brief, requirements) not in (SINGLE_DWELLING, NON_DWELLING)
    except (AttributeError, KeyError, TypeError):
        return False


def _unit_problems(own, option):
    """Quality problems inside one flat: [(code, room, measured)]."""
    out = []
    living = [r for r in own if _role(r) == 'living']
    beds = [r for r in own if _role(r) == 'bedroom']
    if living and beds:
        hall, bed = max(living, key=_area), max(beds, key=_area)
        if _area(hall) + 0.05 < _area(bed):
            out.append(('APT_LIVING_SMALLER_THAN_BEDROOM', hall, {'living_m2': round(_area(hall), 2),
                                                                    'bedroom_m2': round(_area(bed), 2),
                                                                    'bedroom_id': bed.get('id')}))
    if living and option == 'A':
        hall = max(living, key=_area)
        floor = LIVING_TARGET_M2['A'] * (1 - OPTION_TOLERANCE)
        if _area(hall) + EPS < floor:
            out.append(('APT_OPTION_LIVING_SMALL', hall, {'living_m2': round(_area(hall), 2), 'min_m2': round(floor, 2)}))
    for room in own:
        if _role(room) in PROPORTION_ROLES and _ratio(room['rect']) > MAX_RATIO * (1 + RATIO_TOLERANCE) + EPS:
            out.append(('APT_ROOM_PROPORTION', room, {'ratio': round(_ratio(room['rect']), 2)}))
    return out


def _signature(own):
    counts = Counter(_role(r) for r in own)
    return tuple(counts.get(role, 0) for role in PROGRAM_ROLES)


def _measure(building, brief=None, requirements=None):
    """Every problem: [(code, template, room, measured)]."""
    if not applies(building, brief, requirements):
        return []
    option = chosen_option(brief)
    out = []
    for template in _templates(building):
        import acs_plot_rules as P
        units = _units(P._rooms(building, template))
        for unit, own in units.items():
            out += [(code, template, room, dict(measured, unit_id=unit)) for code, room, measured in _unit_problems(own, option)]
        if len(units) > 1 and not unequal_requested(brief):
            by_program = {}
            for unit, own in units.items():
                # A sleeping pavilion can share a family kitchen elsewhere on site.
                # Its unit_id groups the bedroom and en suite, not comparable flats.
                if ((building.get("meta") or {}).get("type") == "istiraha"
                        and not any(_role(r) in {"living", "kitchen", "kitchenette"} for r in own)):
                    continue
                by_program.setdefault(_signature(own), []).append((sum(_area(r) for r in own), unit, own))
            for group in by_program.values():
                if len(group) < 2:
                    continue
                small, large = min(group), max(group)
                if small[0] < (1 - BALANCE_TOLERANCE) * large[0] - EPS:
                    first = min(small[2], key=lambda r: str(r.get('id')))
                    out.append(('APT_UNITS_UNBALANCED', template, first,
                                {'unit_id': small[1], 'unit_m2': round(small[0], 1), 'largest_unit_id': large[1],
                                 'largest_m2': round(large[0], 1)}))
    storeys = _storeys(building)
    if len(storeys) >= LIFT_MIN_STOREYS and not lift_ruled_out(brief):
        lifted = any(people_lift(r) for t in _templates(building)
                     for r in (building['floors'][t].get('rooms') or []) if isinstance(r, dict))
        if not lifted:
            out.append(('APT_LIFT_MISSING', storeys[0]['template'], None, {'storeys': len(storeys)}))
    return out[:64]


FIXES = {
    'APT_LIVING_SMALLER_THAN_BEDROOM': "make this flat's living room at least as large as its largest bedroom "
                                       "(move the shared wall or swap the two rooms' rectangles)",
    'APT_OPTION_LIVING_SMALL': 'the chosen card is «صالة أوسع»: give this living room at least %g m2' % round(
        LIVING_TARGET_M2['A'] * (1 - OPTION_TOLERANCE), 1),
    'APT_ROOM_PROPORTION': 'reshape this room so its long side is at most %g times its short side' % MAX_RATIO,
    'APT_UNITS_UNBALANCED': 'flats with the same rooms on this floor must have about equal areas (within %d%%): '
                            'mirror them about the stair core' % round(BALANCE_TOLERANCE * 100),
    'APT_LIFT_MISSING': 'a building of %d or more storeys needs a passenger lift: add a room role elevator, '
                        'core_id elevator_core, about 2.0 x 2.2 m beside the stairs with the same rect on every '
                        'floor template' % LIFT_MIN_STOREYS,
}


def layout_findings(building, brief=None, requirements=None):
    """Soft findings for prepare_layout and its repair call (code, room_ref, fix, measured)."""
    out = []
    for code, template, room, measured in _measure(building, brief, requirements):
        item = {'code': code, 'room_ref': [template, room.get('id')] if room is not None else [template, None],
                'fix': FIXES[code], 'measured': measured}
        out.append(item)
    return out


def _message(code, template, room, measured, where='', building=None):
    if code == 'APT_LIVING_SMALLER_THAN_BEDROOM':
        import acs_plot_rules as P
        bed = next((r for r in P._rooms(building, template) if r.get('id') == measured.get('bedroom_id')), None)
        hall_w, hall_d = _clear(room, building)
        bed_m2 = math.prod(_clear(bed, building)) if bed is not None else measured['bedroom_m2']
        return (_label(template, room) + 'صالة الشقة ' + _clear_dims(room, building) + ' (' + _fmt(hall_w * hall_d)
                + ' م² صافية) أصغر من أكبر غرفة نوم فيها (' + _fmt(bed_m2) + ' م² صافية). الصالة مكان اجتماع الأسرة، '
                'فلتكن بمساحة أكبر غرفة نوم على الأقل.' + where)
    if code == 'APT_OPTION_LIVING_SMALL':
        # The card's promise is a rectangle on the wall centrelines; said so, beside the clear area (A-9).
        return (_label(template, room) + 'اخترت «صالة أوسع» وصالة هذه الشقة ' + _fmt(math.prod(_clear(room, building)))
                + ' م² صافية فقط (' + _fmt(measured['living_m2']) + ' م² على محاور الجدران)؛ هذا الخيار يعد بصالة نحو '
                + _fmt(LIVING_TARGET_M2['A']) + ' م² على محاور الجدران (' + _fmt(measured['min_m2']) + ' م² على الأقل).' + where)
    if code == 'APT_ROOM_PROPORTION':
        return (_label(template, room) + '«' + _name(room) + '» بأبعاد ' + _clear_dims(room, building) + '، طولها '
                + _fmt(measured['ratio']) + ' مرة عرضها؛ غرفة بشكل شريط يصعب فرشها. القاعدة: لا يزيد الطول على ضعف العرض.' + where)
    if code == 'APT_UNITS_UNBALANCED':
        return (_label(template, room) + 'شقق هذا الدور غير متوازنة: ' + _fmt(measured['unit_m2']) + ' م² مقابل '
                + _fmt(measured['largest_m2']) + ' م² للغرف نفسها. القاعدة: لا يزيد الفرق على '
                + str(round(BALANCE_TOLERANCE * 100)) + '٪ ما لم يطلب وصفك شققًا مختلفة.' + where)
    return ('المبنى ' + str(measured['storeys']) + ' أدوار بلا مصعد. افتراض ACS: مصعد ركاب بجوار الدرج لمبنى من '
            + str(LIFT_MIN_STOREYS) + ' أدوار فأكثر (ليس اشتراطًا متحققًا من الاشتراطات السكنية)؛ اطلب إضافته، '
            'أو اكتب «بدون مصعد» في وصفك إن لم يلزم.')


def check(building, brief=None, requirements=None):
    """Advisory review notes (never blocking): [{code, room_ref, severity, message}]."""
    import acs_plot_rules as P
    where = {}
    for template, indices in P._groups(building):
        where.setdefault(template, P._where(indices, building))
    out = []
    for code, template, room, measured in _measure(building, brief, requirements):
        item = {'code': code, 'severity': 'advisory',
                'message': _message(code, template, room, measured, where.get(template, ''), building)}
        if room is not None:
            item['room_ref'] = [template, room.get('id')]
        out.append(item)
    if applies(building, brief, requirements):
        out += narrow_doors(building, where) + flats_connected(building, where)
    return out


# ── a flat's doors (readiness D1-31) ─────────────────────────────────────────
# A 0.5 m bedroom door passed. Each door of a flat is held to the leaf ACS's drafting
# standard gives its room (acs_drafting_standards.DOOR_NOMINAL_LEAF_M): bedroom, other
# rooms people live in, kitchen and bathroom 0.9/0.9/0.9/0.8 m, a closet 0.7 m. The
# standard marks those widths as common practice, planning defaults and not legal
# minimums, so a narrower door is a note, never blocking. A room the standard gives no
# leaf (a corridor, a foyer, a dressing room, a pantry or store, a laundry, a balcony)
# is not checked, nor is the flat's own door from the common stair or corridor: the
# generator narrows that one to 0.9 m beside a shallow landing on purpose
# (acs_residential_generation.STAIR_DOOR_NARROW_M), against the standard's 1.0 m leaf.
# A door belongs to the room it leads into: the one farther from the common stair or
# corridor through the flat's doors (two rooms as far: the smaller leaf of the two).
DOOR_KINDS = {
    **dict.fromkeys(('bedroom', 'master_bedroom', 'master', 'guest_bedroom'), 'bedroom'),
    **dict.fromkeys(('living', 'living_room', 'majlis', 'dining', 'dining_room', 'family', 'family_room',
                     'family_living', 'lounge', 'sitting', 'sitting_room', 'office', 'study', 'maid_room',
                     'driver_room', 'guest_room'), 'habitable_room'),
    'kitchen': 'kitchen',
    **dict.fromkeys(('bathroom', 'bath', 'wc', 'toilet', 'guest_wc', 'guest_toilet', 'powder', 'powder_room',
                     'ensuite', 'en_suite', 'shower', 'washroom', 'restroom', 'lavatory'), 'bathroom'),
    **dict.fromkeys(('closet', 'wardrobe'), 'closet'),
}
DOOR_WORDS = {'bedroom': 'غرفة نوم', 'habitable_room': 'غرفة معيشة أو استقبال', 'kitchen': 'مطبخ',
              'bathroom': 'حمام أو دورة مياه', 'closet': 'خزانة', 'main_entrance': 'المدخل الرئيسي'}
DOOR_CODE = 'APT_DOOR_NARROW'


def door_leaf(kind):
    """The leaf width (m) ACS's drafting standard gives a door of this kind."""
    from acs_drafting_standards import DOOR_NOMINAL_LEAF_M
    return DOOR_NOMINAL_LEAF_M[kind]['value']


def _metres(value):
    return ('%.2f' % value).rstrip('0').rstrip('.')


def _doorway(a, b):
    """(width, whole) of the widest doorway between two rooms, through doors drawn on both
    sides of their shared wall (acs_residential_access.shared), or None: ``whole`` is the
    door's own width, more than ``width`` where the end of a wall cuts it. A side without a
    wall is open floor, not a door."""
    from acs_residential_access import OPPOSITE, TWIN_SLACK_M, edge, one_wall, portals, wall
    best = None
    for side, other in OPPOSITE.items():
        line, lo, hi = edge(a, side)
        line2, lo2, hi2 = edge(b, other)
        low, high = max(lo, lo2), min(hi, hi2)
        if not one_wall(line, line2) or high - low <= 1e-4 or not wall(a, side) or not wall(b, other):
            continue
        for p, q in portals(a, side):
            for r, s in portals(b, other):
                overlap = min(q, s, high) - max(p, r, low)
                leaf = min(q - p, s - r)        # the two records of one door stand a few centimetres apart
                if overlap > 1e-4 and overlap >= leaf - TWIN_SLACK_M - 1e-4:
                    best = max(best or (0, 0), (leaf, max(q - p, s - r)))
    return best


def narrow_doors(building, where=None):
    """Advisory notes for flat doors narrower than their room's leaf (DOOR_KINDS)."""
    import acs_plot_rules as P
    from acs_residential_access import as_drawn
    building = as_drawn(building)
    out = []
    for template in _templates(building):
        rooms = [r for r in P._rooms(building, template) if isinstance(r.get('id'), str)]
        unit = {r['id']: r.get('unit_id') if isinstance(r.get('unit_id'), str) and r['unit_id'] else None
                for r in rooms}
        doors = {}
        for i, a in enumerate(rooms):
            for b in rooms[i + 1:]:
                if unit[a['id']] is None and unit[b['id']] is None:
                    continue
                doorway = _doorway(a, b)
                if doorway is not None:
                    doors[(a['id'], b['id'])] = doorway
        depth = {rid: 0 for rid in unit if unit[rid] is None}
        frontier = list(depth)
        while frontier:
            step = []
            for rid in frontier:
                for a, b in doors:
                    other = b if a == rid else a if b == rid else None
                    if other is not None and other not in depth:
                        depth[other] = depth[rid] + 1
                        step.append(other)
            frontier = step
        by_id = {r['id']: r for r in rooms}
        for (a, b), (width, whole) in sorted(doors.items()):
            ua, ub = unit[a], unit[b]
            if ua is None or ub is None or ua != ub:
                continue                      # the flat's own door, or a door between two flats
            da, db = depth.get(a, math.inf), depth.get(b, math.inf)
            ka, kb = DOOR_KINDS.get(_role(by_id[a])), DOOR_KINDS.get(_role(by_id[b]))
            if da != db:
                owner, other = (b, a) if db > da else (a, b)
                kind = kb if owner == b else ka
            elif ka is None or kb is None:
                continue                      # a door beside a room the standard gives no leaf
            else:
                owner, other, kind = min(((a, b, ka), (b, a, kb)), key=lambda t: (door_leaf(t[2]), t[0]))
            if kind is None:
                continue
            leaf = door_leaf(kind)
            if width + 1e-6 >= leaf:
                continue
            out.append(_narrow(template, by_id[owner], by_id[other], width, whole, kind, where))
    return out[:64]


def _narrow(template, room, other, width, whole, kind, where):
    """The note of a narrow door into ``room`` from ``other`` (None: from outside): what is
    wrong, the usual width, and whether to widen it or to move it off the wall's end."""
    from acs_residential_access import TWIN_SLACK_M
    door = 'باب «' + _name(room) + '» ' + ('من «' + _name(other) + '»' if other else 'على الخارج')
    usual = ('العرض المعتاد لباب ' + DOOR_WORDS[kind] + ' ' + _metres(door_leaf(kind)) if kind
             else 'أضيق باب يمر منه شخص ' + _metres(_narrowest_leaf()))
    standard = usual + ' م في معيار الرسم لدى ACS (عرف بناء، لا بند في كود البناء)'
    if whole > width + TWIN_SLACK_M:
        text = (door + ' عرضه ' + _metres(whole) + ' م، لكن طرف الجدار يقطعه فلا يفتح منه إلا ' + _metres(width)
                + ' م؛ أزحه حتى يفتح كله على الجدار المشترك. ' + standard + '.')
    else:
        text = door + ' عرضه ' + _metres(width) + ' م، و' + standard + '؛ وسّعه إليه.'
    return {'code': DOOR_CODE, 'severity': 'advisory', 'room_ref': [template, room['id']],
            'message': _label(template, room) + text + (where or {}).get(template, '')}


def _narrowest_leaf():
    from acs_drafting_standards import DOOR_NOMINAL_LEAF_M
    return min(row['value'] for row in DOOR_NOMINAL_LEAF_M.values())


def narrow_ways(building, told=()):
    """Advisory notes, in every building, for a door wide enough to pass
    (acs_residential_access.PASSAGE_MIN_M; under it the room has no way in and is stopped) but
    narrower than the narrowest leaf of the drafting standard. ``told``: the notes narrow_doors
    gave a flat's doors. A hatch into a pipe shaft is no way in, however narrow."""
    import acs_plot_rules as P
    from acs_residential_access import (CIRCULATION_ROLES, ENTRY_ROLES, OPPOSITE, PASSAGE_MIN_M, as_drawn, edge, one_wall,
                                        portals, shaft)
    building, least = as_drawn(building), _narrowest_leaf()
    seen = {tuple(i['room_ref']) for i in told if i['code'] == DOOR_CODE}
    where = {t: P._where(indices, building) for t, indices in P._groups(building)}
    out = []

    def narrow(width):
        return PASSAGE_MIN_M - 1e-6 <= width < least - 1e-6
    for template in _templates(building):
        rooms = [r for r in P._rooms(building, template) if isinstance(r.get('id'), str) and not shaft(r)]
        for i, a in enumerate(rooms):
            for b in rooms[i + 1:]:
                doorway = _doorway(a, b)
                if not doorway or not narrow(doorway[0]) or {(template, a['id']), (template, b['id'])} & seen:
                    continue
                # The door is the room's it leads into: never the corridor's, else the one of the smaller leaf.
                owner = min((a, b), key=lambda r: (_role(r) in CIRCULATION_ROLES,
                                                   door_leaf(DOOR_KINDS[_role(r)]) if _role(r) in DOOR_KINDS else least))
                out.append(_narrow(template, owner, b if owner is a else a, *doorway, DOOR_KINDS.get(_role(owner)), where))
        for room in rooms:
            for side, facing in OPPOSITE.items():
                line = edge(room, side)[0]
                for lo, hi in portals(room, side):
                    if narrow(hi - lo) and not any(
                            other is not room and one_wall(line, edge(other, facing)[0])
                            and min(hi, edge(other, facing)[2]) - max(lo, edge(other, facing)[1]) > 1e-4
                            for other in P._rooms(building, template)):
                        kind = DOOR_KINDS.get(_role(room)) or ('main_entrance' if _role(room) in ENTRY_ROLES else None)
                        out.append(_narrow(template, room, None, hi - lo, hi - lo, kind, where))
    return out[:64]


def flats_connected(building, where=None):
    """Advisory notes for a door drawn from one flat straight into another."""
    import acs_plot_rules as P
    from acs_residential_access import as_drawn
    building = as_drawn(building)
    out = []
    for template in _templates(building):
        rooms = [r for r in P._rooms(building, template)
                 if isinstance(r.get('id'), str) and isinstance(r.get('unit_id'), str) and r['unit_id']]
        for i, a in enumerate(rooms):
            for b in rooms[i + 1:]:
                if a['unit_id'] == b['unit_id'] or _doorway(a, b) is None:
                    continue
                out.append({'code': 'APT_FLATS_CONNECTED', 'severity': 'advisory', 'room_ref': [template, a['id']],
                            'message': (_label(template, a) + 'الباب بين «' + _name(a) + '» و«' + _name(b)
                                        + '» يصل شقتين مختلفتين. إن لم يكن ذلك مقصودًا فاحذف الباب.'
                                        + (where or {}).get(template, ''))})
    return out[:64]


# ── deterministic repair ─────────────────────────────────────────────────────
def _round(rect):
    return [round(v, 2) for v in rect]


def _union(a, b):
    """(axis, first, second, union) when a and b share one full wall, else None.

    axis 'x': the wall is vertical (first is west of second); 'z': horizontal
    (first is north of second). Both rooms span the same extent along the wall."""
    for first, second in ((a, b), (b, a)):
        fx, fz, fw, fd = first['rect']
        sx, sz, sw, sd = second['rect']
        if abs(fx + fw - sx) <= 0.01 and abs(fz - sz) <= 0.01 and abs(fd - sd) <= 0.01:
            return 'x', first, second, [fx, fz, fw + sw, fd]
        if abs(fz + fd - sz) <= 0.01 and abs(fx - sx) <= 0.01 and abs(fw - sw) <= 0.01:
            return 'z', first, second, [fx, fz, fw, fd + sd]
    return None


def _fits(room, rect):
    role = _role(room)
    if role not in MIN_SIDE_M:
        return True
    if min(rect[2], rect[3]) < MIN_SIDE_M[role] - EPS or rect[2] * rect[3] < MIN_AREA_M2[role] - EPS:
        return False
    # Never below the least size the review holds the room to: the living room grew by taking
    # the majlis beside it to 2.80 x 3.80 m clear, which the review then blocked (2026-12-25).
    from acs_residential_access import fits_minimum
    return fits_minimum(room, rect[2], rect[3])


def _score(own, option):
    return len(_unit_problems(own, option))


ENTRY_BEDROOM_MIN_M = 3.0   # acs_plot_rules.ENTRY_BEDROOM_MIN_M: no bedroom door this close to the flat's door


def _entry_points(own, common):
    """Where the flat's door can be: the middle of each wall its entrance,
    lobby or corridor shares with the common landing, lobby or corridor."""
    from acs_residential_access import OPPOSITE, edge
    out = []
    for room in own:
        if _role(room) not in ('entrance', 'lobby', 'corridor'):
            continue
        for other in common:
            for side, opp in OPPOSITE.items():
                line, lo, hi = edge(room, side)
                line2, lo2, hi2 = edge(other, opp)
                a, b = max(lo, lo2), min(hi, hi2)
                if abs(line - line2) <= 1e-4 and b - a > 0.8:
                    out.append(((a + b) / 2, line) if side in ('N', 'S') else (line, (a + b) / 2))
    return out


def _gap(rect, point):
    x, z, w, d = rect
    px, pz = point
    return math.hypot(max(x - px, 0, px - x - w), max(z - pz, 0, pz - z - d))


def _toward_entry(room, rect, points):
    """A bedroom moved closer than ENTRY_BEDROOM_MIN_M to the flat's door (the
    review's PLOT_ZONING_BEDROOM_AT_ENTRY once doors exist)."""
    if _role(room) != 'bedroom' or not points:
        return False
    near = min(_gap(rect, p) for p in points)
    return near < ENTRY_BEDROOM_MIN_M - EPS and near < min(_gap(room['rect'], p) for p in points) - EPS


def _short(own):
    """1 when the flat's living room is smaller than its largest bedroom, else 0.

    Live QA 2026-12-10: the living-room rule allows 0.05 m2 of slack, so of two cuts that
    clear it the smaller move could leave the living room 3.57 x 5.30 m beside a 3.57 x 5.31 m
    bedroom, under a note saying «لتكون الصالة بمساحة أكبر غرفة نوم على الأقل». Between cuts
    that clear the same findings, one that keeps the note true is taken first."""
    living = [r for r in own if _role(r) == 'living']
    beds = [r for r in own if _role(r) == 'bedroom']
    if not (living and beds):
        return 0
    return int(_area(max(living, key=_area)) + EPS < _area(max(beds, key=_area)))


def _recuts(own, option, common=()):
    """Candidate re-cuts of one flat: (score, change, {room id: new rect}), best first."""
    base = _score(own, option)
    entries = _entry_points(own, common)
    movable = [r for r in own if _role(r) in MOVABLE_ROLES]
    out = []
    for i, a in enumerate(movable):
        for b in movable[i + 1:]:
            joined = _union(a, b)
            if joined is None:
                continue
            axis, first, second, (ux, uz, uw, ud) = joined
            span = uw if axis == 'x' else ud
            origin = ux if axis == 'x' else uz
            now = (first['rect'][2] if axis == 'x' else first['rect'][3])
            steps = int(span / GRID_M)
            best = None
            for k in range(1, steps):
                cut = round(k * GRID_M, 2)
                if axis == 'x':
                    r1, r2 = [ux, uz, cut, ud], [ux + cut, uz, uw - cut, ud]
                else:
                    r1, r2 = [ux, uz, uw, cut], [ux, uz + cut, uw, ud - cut]
                r1, r2 = _round(r1), _round(r2)
                if not (_fits(first, r1) and _fits(second, r2)):
                    continue
                if _toward_entry(first, r1, entries) or _toward_entry(second, r2, entries):
                    continue
                trial = [dict(r, rect=r1) if r is first else dict(r, rect=r2) if r is second else r for r in own]
                score = _score(trial, option)
                key = (score, _short(trial), abs(cut - now))
                if score < base and (best is None or key < best[0]):
                    best = (key, {first.get('id'): r1, second.get('id'): r2})
            if best is not None:
                out.append((best[0], best[1]))
    # Swap the living room and a larger bedroom whole (the doors come later).
    living = [r for r in own if _role(r) == 'living']
    beds = [r for r in own if _role(r) == 'bedroom']
    entry = [r for r in own if _role(r) in ('entrance', 'lobby')]
    if living and beds:
        from acs_residential_access import shared
        hall = max(living, key=_area)
        for bed in sorted(beds, key=_area, reverse=True):
            if _area(bed) <= _area(hall) + EPS:
                break
            if not (_fits(hall, bed['rect']) and _fits(bed, hall['rect'])):
                continue
            moved = dict(bed, rect=list(hall['rect']))
            # A bedroom at the flat's door: the zoning review would block it.
            if any(shared(moved, e, False) for e in entry + list(common)) or _toward_entry(bed, hall['rect'], entries):
                continue
            trial = [dict(r, rect=list(bed['rect'])) if r is hall else moved if r is bed else r for r in own]
            score = _score(trial, option)
            if score < base:
                out.append(((score, _short(trial), 0.0), {hall.get('id'): list(bed['rect']), bed.get('id'): list(hall['rect'])}))
    out.sort(key=lambda c: c[0])
    return [(key[0], key[2], rects) for key, rects in out]


def repair(building, brief, requirements, accept, rounds=6):
    """Free re-cuts that clear quality findings; each kept only when ``accept``
    (the caller's full check: nothing added, fewer quality findings) returns a
    truthy result for it. Returns (building, notes)."""
    import copy
    import acs_plot_rules as P
    option = chosen_option(brief)
    notes = []
    for _ in range(rounds):
        changed = False
        for template in _templates(building):
            rooms = P._rooms(building, template)
            # Where a flat's door opens: a bedroom moved against one of these sits at the entry.
            common = [r for r in rooms if not r.get('unit_id') and _role(r) in ('entrance', 'lobby', 'landing', 'corridor')]
            for unit, own in _units(rooms).items():
                if not _unit_problems(own, option):
                    continue
                for _score_, _change, rects in _recuts(own, option, common)[:8]:
                    candidate = copy.deepcopy(building)
                    before = {}
                    for room in candidate['floors'][template]['rooms']:
                        if isinstance(room, dict) and room.get('unit_id') == unit and room.get('id') in rects:
                            was = next(r for r in building['floors'][template]['rooms']
                                       if isinstance(r, dict) and r.get('id') == room.get('id'))
                            before[room.get('id')] = (room, was)
                            room['rect'] = list(rects[room['id']])
                    if accept(candidate):
                        # Clear sizes, as the owner reads them (A-9): «صالة» من 3.00 × 5.80 م صافيًا إلى …
                        notes.append('، '.join('«' + _name(room) + '» من ' + _clear_dims(was, building) + ' إلى '
                                               + _clear_dims(room, candidate) for room, was in before.values()))
                        building, changed = candidate, True
                        break
                if changed:
                    break
            if changed:
                break
        if not changed:
            break
    return building, notes


REPAIR_ADDENDUM = '''\nAPARTMENT QUALITY: correct every APT_* finding as well. In each flat the
living room is at least as large as the largest bedroom; a bedroom, living
room, majlis, dining room or office has its long side at most twice its short
side; flats with the same rooms on one floor have about equal areas (mirror
them about the stair core); a building of four or more storeys has a lift
(role elevator, core_id elevator_core, about 2.0 x 2.2 m) beside the stairs
with the same rect on every floor template.'''
