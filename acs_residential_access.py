"""Geometric access from declared apartment entrances, not code certification.

Apartment interiors connect through their own rooms to common circulation.
A single-family dwelling (villa or house) has no common corridor between
apartments: its rooms connect to its entrance, and on upper floors to its
stairs, through the dwelling's own rooms. Finished plans need aligned doors
through both sides of a wall. Street access, escape widths, accessibility and
regulatory compliance are outside this check.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
import json
import math
from pathlib import Path
import re

import acs_programs as P
from acs_geometry_contract import VEHICLE_DOOR_WORDS,core_room,court,lift_room,open_passage,stair_room
from acs_room_shape import EDGE_AR,opening_record
from acs_storey_names import below_grade, over_another, said_name, says_ground, says_under_street, street_index

EPS = 0.0001
OPPOSITE = {'N':'S','S':'N','E':'W','W':'E'}
# Two walls no further apart than this are one wall on the sheets and in the 3D: a door on
# one is the door of the other. A strip before a door begins where they end.
WALL_GAP_M = 0.10
# ACS's own reading, one figure for every check: nobody walks through less, a door or a strip
# between two walls (acs_plan_integrity.VOID_MIN_WIDTH_M). A door from here up to the narrowest
# leaf of the drafting standard is a way in told as narrow (acs_apartment_quality.narrow_ways).
PASSAGE_MIN_M = 0.5
# Where a person comes in, what he walks through and where he sits (acs_dwelling_zoning reads them here).
ENTRY_ROLES = frozenset({'entrance','entry','lobby','foyer','hall','guest_lobby','vestibule'})
CIRCULATION_ROLES = ENTRY_ROLES|{'hallway','corridor','passage','landing','distributor','circulation','reception'}
LIVING_ROLES = frozenset({'living', 'living_room', 'family', 'family_room', 'family_living', 'lounge', 'sitting',
                          'sitting_room'})
MAJLIS_ROLES = frozenset({'majlis', 'majlis_men', 'majlis_women', 'men_majlis', 'women_majlis', 'guest_majlis',
                          'diwaniya'})
SINGLE_DWELLING = 'single_dwelling'
APARTMENTS = 'apartments'
# A building for another use (a clinic, a warehouse, an office…): no dwelling, so
# neither the villa program nor the apartment rules apply to it.
NON_DWELLING = 'non_dwelling'
# B10 (plans study G-10, 2026-12-11): the Saudi investment villa, «فيلا دورين والدور
# الأول شقتين للإيجار», «الملحق العلوي شقة للإيجار», «فيلا مقسومة 4 شقق», is one villa
# with units: the owner's dwelling and flats, each flat a unit of its own. Its flats are
# reviewed as units, as a building of flats is (every check that is not for one villa
# still runs); the plot keeps the villa's rules (acs_plot_rules.dwelling) and the
# owner's dwelling the villa program (acs_plan_review).
VILLA_WITH_UNITS = 'villa_with_units'

# A reviewer that only receives the model (the plan review verifier) reads the
# revision's own brief and requirements from here. Unset, only the building's
# own shape is used, and anything unclear keeps the apartment rules.
_dwelling_brief = ContextVar('acs_residential_dwelling_brief', default=None)


@contextmanager
def dwelling_context(brief, requirements):
    token = _dwelling_brief.set((brief, requirements))
    try:
        yield
    finally:
        _dwelling_brief.reset(token)


# B13 (2026-12-10): the review of a version the owner approved reads the room
# minimums it was approved under (acs_room_minimums.json before_width_m). What only
# the newer table finds is told there, never blocking, so an approved design never
# turns failing when it is opened again (acs_plan_review.PlanWorkspace.review sets it).
_approved_review = ContextVar('acs_residential_approved_review', default=False)


@contextmanager
def approved_context(approved):
    token = _approved_review.set(bool(approved))
    try:
        yield
    finally:
        _approved_review.reset(token)


def brief_known():
    """True inside dwelling_context: the review knows the revision's own brief, so
    dwelling_kind reads it rather than falling back to the apartment rules."""
    return _dwelling_brief.get() is not None


def reviewing_approved():
    """True inside approved_context(True): what a newer rule finds is told, never blocking."""
    return bool(_approved_review.get())


# Whole words with optional Arabic conjunction/preposition/article prefixes and
# pronoun suffixes (acs_programs.words_pattern, the visitor page's builder too).
# Dual and plural houses (فيلتين، فلل، بيوت) are several dwellings and never count
# as one; dual apartments (شقتين) are apartments.
_OWNER = P.OWNER
def _words(stems):
    return re.compile(P.words_pattern(stems), re.I)

def _feminine(stem, dual=False):
    return stem + '(?:[ةه]|ت' + ('(?:ين|ان)|ت' if dual else '') + _OWNER + ')'

# The house words and the other-use words are the shared list in acs_programs.json
# (building_words), which the visitor page reads too. «تاون هاوس» is one dwelling
# (a row house), so it is a house word there (study corpus 2026-12-10).
_HOUSE = _words(P.building_word_stems('house'))
_APARTMENT = _words([_feminine('شق', True), 'شقق', _feminine('عمار', True), 'عمائر',
                     'apartments?', 'flats?', 'condo(?:minium)?s?'])
# «دوبلكس» alone is one dwelling (a house word); «دوبلكس من وحدتين», «فيلا من وحدتين» are a
# pair of dwellings, as a dual house word (فيلتين) is. «4 تاون هاوس متلاصقة» is four
# dwellings: the word has no plural.
_UNITS = re.compile(r'وحدات\s+سكني[ةه]|residential\s+units|(?<!\w)[وب]?وحدت(?:ين|ان)(?!\w)'
                    r'|(?<![\w.])(?:[2-9]|\d{2,}|اثن|ثلاث|اربع|خمس|ست|سبع|ثمان|تسع|عشر)\S*\s+تاون\s*هاوس', re.I)
# Launch test 2026-12-02: a dental clinic, its rooms one unit, was read as a house
# and its approval blocked by «المسكن بلا حمام». A building declared (meta.type) or
# described for another use holds no dwelling. Whole words, as above; a villa's
# «مكتب» or «مستودع» room never decides, as a house or apartment word wins first.
_OTHER_USE_TYPES = frozenset({
    'clinic', 'clinics', 'polyclinic', 'hospital', 'medical', 'healthcare', 'warehouse', 'warehouses',
    'storage', 'logistics', 'industrial', 'factory', 'workshop', 'office', 'offices', 'commercial',
    'retail', 'shop', 'shops', 'showroom', 'mall', 'restaurant', 'cafe', 'hotel', 'school', 'mosque',
    'gym', 'عيادة', 'مستشفى', 'مستودع', 'مخزن', 'مكتب', 'مكاتب', 'تجاري', 'مصنع', 'ورشة', 'فندق',
    'مدرسة', 'مسجد', 'مطعم', 'معرض', 'resort', 'resorts', 'منتجع'})
# A type declared by its program id (event_hall, bank_branch, cold_store…).
_OTHER_USE_IDS = P.other_use_ids()
# A resort («منتجع») holds no dwelling, as a hotel does not: its words are other-use
# words in acs_programs.json (study corpus 2026-12-10).
_OTHER_USE = _words(P.building_word_stems('other_use'))
# «قصر أفراح» names a wedding hall, not a palace: an other-use name of several words
# is taken out before a house or apartment word is looked for.
_OTHER_USE_NAMES = _words(P.building_word_stems('phrases'))


def _other_use(building, said, text):
    """True for a building of another use: its declared type names one (and no
    dwelling), or, with no type, its brief names one and no house or apartment."""
    from acs_drafting_standards import residential_type
    meta = building.get('meta') if isinstance(building.get('meta'), dict) else {}
    declared = meta.get('type')
    if isinstance(declared, str) and declared.strip():
        words = set(re.findall(r'[^\W\d_]+', declared.lower()))
        if not residential_type(declared) and (words & _OTHER_USE_TYPES or declared.strip().lower() in _OTHER_USE_IDS):
            return True
        if residential_type(declared):
            return False
    return said is None and isinstance(text, str) and bool(_OTHER_USE.search(text))
# A roof stair or lift housing is not a house.
_CORE_HOUSING = re.compile(r'بيت\s+(?:ال)?(?:درج|سلم|مصعد)')
# The signed-in form appends «نوع المشروع: سكني / عمارة / فيلا» to every
# residential brief. That category label names both kinds, so its «عمارة» must
# not decide that a villa brief describes an apartment building.
_FORM_TYPE_LINE = re.compile(r'(?m)^\s*نوع المشروع\s*:.*$')
# A villa with units (VILLA_WITH_UNITS): one villa or house word, never a dual or plural
# one (فيلتين، فلل: several dwellings), and one flat word. «عمارة» alone is not a flat:
# «عمارة استثمارية: فيلا للمالك وشقتين للإيجار» is told by its flats. A tower with a
# «فيلا معلقة» on top is a building of flats, and «مكتب منزلي» a home office, not a house.
_VILLA_ONE = _words(['فيلا', _feminine('فيل'), _feminine('فل'), 'بيت', 'منزل', 'villa', 'house'])
_FLAT = _words([_feminine('شق', True), 'شقق', 'apartments?', 'flats?'])
_BLOCK = _words([_feminine('عمار', True), 'عمائر'])
_HOME_ADJECTIVE = re.compile(r'(?<!\w)(?:ال)?منزلي[ةه]?(?!\w)')
_TOWER = re.compile(r'(?<!\w)(?:و|ف)?(?:ال)?(?:برج|ابراج)(?!\w)|(?:فيلا|فيل[ةه]|فلل|فل[ةه])\s+(?:ال)?معلق')


@lru_cache(maxsize=1)
def _ruled_out():
    """A negation just before a word: «فيلا بدون شقق», «ما نبي شقة للإيجار». A negation is
    a requirement (CLAUDE.md), never the flat it rules out. acs_brief_check.NEGATION, the
    same words every reader of a ruled-out item uses (plot-rules.mjs reads its mirror)."""
    from acs_brief_check import IN_CLAUSE, NEGATION
    # The negation's reach ends at its clause: «فيلا بدون قبو. شقة للإيجار» asks for the flat.
    return re.compile(r'(?:^|\s)(?:' + NEGATION + r'|دون)[^\S\n]+(?:' + IN_CLAUSE + r'){0,1}$', re.I)


def _kept(pattern, text):
    """The matches of ``pattern`` not ruled out just before them."""
    ruled = _ruled_out()
    return [m for m in pattern.finditer(text) if not ruled.search(text[max(0, m.start() - 40):m.start()])]


def _said(pattern, text):
    """True when a word of ``pattern`` is written and not ruled out just before it."""
    return bool(_kept(pattern, text))


def _clean(text):
    text = _FORM_TYPE_LINE.sub(' ', text)
    text = _CORE_HOUSING.sub(' ', text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا'))
    return _OTHER_USE_NAMES.sub(' ', text)


def _brief_says(text):
    text = _clean(text)
    if (_said(_FLAT, text) and _VILLA_ONE.search(_HOME_ADJECTIVE.sub(' ', text))
            and not _TOWER.search(text)):
        return VILLA_WITH_UNITS
    if _said(_APARTMENT, text) or _UNITS.search(text):
        return APARTMENTS
    return SINGLE_DWELLING if _HOUSE.search(text) else None


def names_block(text):
    """True when the brief calls the building an apartment building («عمارة»): a villa
    with units described so is planned on the apartment building's plot rules."""
    return isinstance(text, str) and _said(_BLOCK, _clean(text))


# The flats of a villa with units, as its brief writes them (villa_units).
_COUNT = (r'(\d{1,2}|اثن(?:ين|تين|ان|تان)|ثنتين|ثلاث[ةه]?|اربع[ةه]?|خمس[ةه]?|ست[ةه]?|سبع[ةه]?'
          r'|ثمان(?:ي[ةه]?)?|تسع[ةه]?|عشر[ةه]?)')
_COUNT_WORDS = (('اثن', 2), ('ثنت', 2), ('ثلاث', 3), ('اربع', 4), ('خمس', 5), ('ست', 6), ('سبع', 7),
                ('ثمان', 8), ('تسع', 9), ('عشر', 10))
_FLATS_N = re.compile(r'(?<![\w.])[وب]?' + _COUNT + r'\s+شقق(?!\w)')
_FLATS_TWO = re.compile(r'(?<!\w)(?:و|ف)?(?:لل|ب|ل)?(?:ال)?شقت(?:ين|ان)(?!\w)')
_FLAT_ONE = re.compile(r'(?<!\w)(?:و|ف)?(?:لل|ب|ل)?(?:ال)?شق[ةه](?!\w)')
# «والملحق العلوي شقة كاملة», «الملحق شقة للإيجار»: the upper annex is a flat.
_ANNEX_FLAT = re.compile(r'ملحق[^،.؛:\n]{0,30}?شق[ةه](?!\w)')
# The whole villa divided into flats: a feminine participle agrees with «فيلا» («فيلا
# مقسومة 4 شقق», «فيلا محولة إلى 6 شقق»); «الدور الأول مقسم إلى شقتين» is one floor of it.
_SPLIT = re.compile(r'(?<!\w)(?:مقسوم|مقسم|محول)[ةه]\s+(?:(?:الى|ل)\s*)?(?:' + _COUNT
                    + r'\s+(?:شقق|وحدات)|(?:ال)?شقت(?:ين|ان))(?!\w)')
_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')


def _count(word):
    if word is None:
        return 2   # «شقتين»
    if word.isdigit():
        return int(word)
    return next((n for stem, n in _COUNT_WORDS if word.startswith(stem)), 1)


def villa_units(text):
    """The flats of a villa with units as its brief writes them, or None when the brief
    is not one: {'flats': n, 'annex': bool, 'split': bool}. ``split``: the whole villa is
    divided into flats and no owner's dwelling stands apart from them; ``annex``: the
    upper annex is a flat. The count is the largest one written («4 شقق: شقتين … وشقتين»
    is four), with an annex flat added, and one when no number is written. It is a
    reading the owner can correct (the flats count of step ١ wins, acs_plot_rules)."""
    if not isinstance(text, str) or _brief_says(text) != VILLA_WITH_UNITS:
        return None
    t = _clean(text).translate(_DIGITS)
    split = _kept(_SPLIT, t)
    if split:
        return {'flats': max(_count(split[0].group(1)), 2), 'annex': False, 'split': True}
    annex = bool(_kept(_ANNEX_FLAT, t))
    rest = _ANNEX_FLAT.sub(' ', t)
    counts = ([_count(m.group(1)) for m in _kept(_FLATS_N, rest)] + [2] * len(_kept(_FLATS_TWO, rest))
              + [1] * len(_kept(_FLAT_ONE, rest)))
    return {'flats': max(max(counts, default=0) + annex, 1), 'annex': annex, 'split': False}


def _unit_ids(rooms):
    return {r['unit_id'] for r in rooms if isinstance(r, dict)
            and isinstance(r.get('unit_id'), str) and r['unit_id']}


# A building's own type says who lives in it only when it is one of these words and nothing more. Any longer phrase
# («بيت طلبة»، «قصر الضيافة»، «فيلا سكنية فاخرة») says nothing here: every list that tried to tell a family's house
# from a shared one by its words refused sound buildings (26 December 2026).
_ONE_HOUSE = frozenset({'villa', 'house', 'townhouse', 'duplex', 'فيلا', 'فيله', 'فله', 'بيت', 'منزل', 'قصر', 'دوبلكس'})


def _typed_house(building):
    """Whether the building's type is one plain word for one house, and so is the word its designer wrote, where
    another was read from it (acs_agent_designer.read_type_word)."""
    from acs_storey_names import _plain
    meta = building.get('meta') if isinstance(building.get('meta'), dict) else {}
    return all(_plain(word).strip() in _ONE_HOUSE for word in (meta.get('type'), meta.get('type_stated') or meta.get('type')))


def one_house_drawn(building):
    """Whether the plan draws one home alone, whatever else his words name («فيلا سكنية بجانب عمارة شقق»):
    its own entrance is then asked for (issues). Its type is one plain word for one house and the rooms
    lived in carry one unit_id or none; or its type says nothing («residential») and one unit_id marks its
    entrance and every room lived in. A flat marked beside the family's own rooms is a second home."""
    floors = building.get('floors') if isinstance(building, dict) else None
    if not isinstance(floors, dict):
        return False
    rooms = [r for f in floors.values() if isinstance(f, dict) for r in f.get('rooms') or [] if isinstance(r, dict)]
    marks = lambda roles: {r.get('unit_id') or None for r in rooms if str(r.get('role') or '').lower() in roles}
    lived = marks(SLEEPING | {'living', 'majlis', 'suite'})
    if len(_unit_ids(rooms)) > 1 or len(lived) > 1:
        return False
    meta = building.get('meta') if isinstance(building.get('meta'), dict) else {}
    return _typed_house(building) or (str(meta.get('type') or 'residential').strip().lower() == 'residential' and None not in lived
                                      and lived == marks({'entrance', 'lobby', 'foyer', 'vestibule'}))


def dwelling_kind(building, brief=None, requirements=None, by_type=True):
    """Return SINGLE_DWELLING for one villa/house, VILLA_WITH_UNITS for a villa with
    flats (its brief names one villa or house and a flat), NON_DWELLING for a
    building of another use (a clinic, a warehouse…), otherwise APARTMENTS.

    A villa with units is told by its brief alone: its units share floors as a
    building of flats does. Otherwise apartment evidence always wins: two
    dwellings on one floor, a dwelling on a template repeated over several
    storeys, an apartment brief, or a confirmed unit count other than one. A
    single dwelling then needs positive evidence: a villa/house brief, exactly
    one confirmed unit, one unit_id spanning every occupied room of the building, or its
    own type (_typed_house) over a plan that does not draw two homes, whose repeated storeys
    are then one home's. ``by_type`` False leaves the type out: what only the type says may
    spare a home the rules of flats, and refuses no plan (issues, acs_plan_review).
    """
    if brief is None and requirements is None and _dwelling_brief.get() is not None:
        brief, requirements = _dwelling_brief.get()
    floors = building.get('floors') if isinstance(building, dict) else None
    levels = building.get('levels') if isinstance(building, dict) else None
    if not isinstance(floors, dict) or not isinstance(levels, list):
        return APARTMENTS
    said = _brief_says(brief) if isinstance(brief, str) else None
    if said == VILLA_WITH_UNITS and not _other_use(building, said, brief):
        return VILLA_WITH_UNITS
    occupied = Counter(l.get('template') for l in levels
                       if isinstance(l, dict) and l.get('kind') != 'roof')
    house_ids, repeated, rooms = set(), False, []
    for template, floor in floors.items():
        if template not in occupied or not isinstance(floor, dict) or not isinstance(floor.get('rooms'), list):
            continue
        ids = _unit_ids(floor['rooms'])
        if len(ids) > 1:
            return APARTMENTS
        house_ids |= ids
        repeated |= bool(ids) and occupied[template] > 1
        rooms += floor['rooms']
    # «villa» over two families, one above the other, was approved with the upper one reached through the lower.
    typed = by_type and _typed_house(building) and len(lived_in(r for r in rooms if isinstance(r, dict))) < 2
    if repeated and not (typed and len(house_ids) == 1):
        return APARTMENTS
    if _other_use(building, said, brief):
        return NON_DWELLING
    if said == APARTMENTS:
        return APARTMENTS
    units = [r.get('expected') for r in requirements or [] if isinstance(r, dict) and r.get('metric') == 'unit_count']
    per_level = [r.get('expected') for r in requirements or [] if isinstance(r, dict) and r.get('metric') == 'unit_count_per_level']
    if (any(type(n) is not int or n != 1 for n in units)
            or (per_level and (not units or any(type(n) is not int or n != 1 for n in per_level)))):
        return APARTMENTS
    spans_house = (len(house_ids) == 1 and bool(rooms)
                   and all(isinstance(r, dict) and r.get('unit_id') in house_ids for r in rooms))
    return SINGLE_DWELLING if said == SINGLE_DWELLING or typed or units or spans_house else APARTMENTS

def scoped(building):
    return any(r.get('unit_id') and r.get('role') in FLAT_BEHIND_ROLES
               for f in building.get('floors',{}).values() for r in f.get('rooms',[]))

def lived_in(rooms):
    """The unit_ids that are someone's home or a hotel guest's: the flats over a shop, an imam's flat.
    No building is asked for one, so its designer needs no word of it."""
    return {r['unit_id'] for r in rooms if isinstance(r.get('unit_id'),str) and r['unit_id']
            and str(r.get('role') or '').lower() in SLEEPING|{'living','majlis','guest_room','suite'}}

def edge(room, side):
    x,z,w,d=room['rect']
    return (z if side=='N' else z+d,x,x+w) if side in {'N','S'} else (x if side=='W' else x+w,z,z+d)

def one_wall(a,b):
    """Two wall lines the sheets and the 3D draw as one wall."""
    return abs(a-b)<WALL_GAP_M-EPS

def wall(room,side):
    value=room.get('walls')
    return False if value in ('none','line') else side in value if isinstance(value,list) else True

def enclosed(room):
    """A space with no wall on any side (an open porch or canopy) is outdoors."""
    return any(wall(room,side) for side in OPPOSITE)

def portals(room,side):
    _,origin,_=edge(room,side);out=[]
    for o in room.get('doors',[]) or []:
        if not isinstance(o,dict) or o.get('edge')!=side:continue
        try:offset=float(o.get('offset',0));width=float(o.get('width',o.get('w',.9)))
        except (TypeError,ValueError):continue
        if math.isfinite(offset) and math.isfinite(width) and width>0:
            out.append((origin+offset-width/2,origin+offset+width/2))
    return out

def _open_side_need(a,side,b,other):
    """The width that passes where one of the two spaces has no wall on the shared edge: only
    the opening is drawn there, and it may run on past the edge's end to serve the next space
    too (live 2026-12-24: a row of cars opened 12.6 m wide onto two parts of one garage and
    was told it had no way in). Between two walls the doors must meet, so nothing here."""
    return math.inf if walled_from(a,side,b) and walled_from(b,other,a) else PASSAGE_MIN_M-EPS

def shared(a,b,doors):
    """Whether two spaces touch (a layout, ``doors`` False), or a person walks from one to
    the other through their doors as drawn (drawn_passage, one reading for every building)."""
    if doors:return drawn_passage(a,b) is not None
    for side,other in OPPOSITE.items():
        line,lo,hi=edge(a,side);line2,lo2,hi2=edge(b,other)
        if abs(line-line2)<=EPS and min(hi,hi2)-max(lo,lo2)>EPS:return True
    return False

DOOR_RUN_M=1.0   # the shortest shared wall that takes a room door and its two jambs

def door_run(a,b):
    """[(side of a, low, high)] of the walls a and b share that are long enough for a door."""
    out=[]
    for side,other in OPPOSITE.items():
        line,lo,hi=edge(a,side);line2,lo2,hi2=edge(b,other)
        low,high=max(lo,lo2),min(hi,hi2)
        if one_wall(line,line2) and high-low>=DOOR_RUN_M-EPS:out.append((side,low,high))
    return out

# A small ground-floor service room the brief opens to a yard (pump and filter
# room, garden store, pool bathroom) is reached from outside, and is no way into a flat.
YARD_SERVICE_ROLES={'storage','equipment','utility','pump_room','service','bathroom'}
YARD_SERVICE_MAX_M2=6.0

# What is outside, and how a person comes in (audit of 25 December 2026). A court walled all
# round, a gap between two rooms and a loading dock used to count as the outside, so a house
# whose every door opened onto a closed court was approved with no entrance. A space is
# outside when a person can walk into it as the sheets draw it. Every check reads it here.
def outdoor_role(room):
    """An open-air space by its role (acs_geometry_contract), whatever low walls stand round
    it: a garden, a yard, a court, a terrace. A walled car park or a walled porch is a room."""
    from acs_geometry_contract import OUTSIDE_FACE_ROLES,exterior_space,role_words
    role=role_words(room)[0]
    if role not in OPEN_AIR_ROLES|PORCH_ROLES|OUTSIDE_FACE_ROLES and not exterior_space(room):return False
    return wall_less(room) or not _roofed(room)

def _roofed(room):
    """A porch, an arcade or parking under a roof: outside only where it has no wall."""
    from acs_geometry_contract import role_words
    role,words=role_words(room)
    return role in PORCH_ROLES or bool(words&{'porch','canopy','parking'})

def _open_ground(room):
    """A space outside: an outdoor one, or a room listed with no wall at all."""
    return outdoor_role(room) or isinstance(room.get('walls'),list) and not enclosed(room)

def open_side(room,side):
    """A side with nothing drawn on it. An indoor hall whose walls are «none» is open to the
    rooms beside it, but the sheets draw the building's outline as a wall round it
    (acs_plan_drafting._envelope_pieces); a list of walls means exactly those walls."""
    return not wall(room,side) and (isinstance(room.get('walls'),list) or outdoor_role(room))

def walled_from(room,side,other):
    """Whether a wall stands on ``room``'s side toward ``other``: its own, or the building's
    outline between an open-plan hall and a space outside."""
    return wall(room,side) or not open_side(room,side) and _open_ground(other)

def _before(room,rooms,side,every=False):
    """Sorted (lo, hi) stretches of a side that a room stands in front of, nearer than a person
    can pass (PASSAGE_MIN_M): the slit between two rooms is no way out. ``every`` counts the
    rooms with no walls too."""
    line,lo,hi=edge(room,side);out=[]
    for other in rooms:
        if other is room or not every and wall_less(other):continue
        x,z,w,d=other['rect']
        near,far,a,b=(z,z+d,x,x+w) if side in ('N','S') else (x,x+w,z,z+d)
        if side in ('N','W'):near,far=2*line-far,2*line-near      # as if it stood on the larger side
        if far>line+WALL_GAP_M and near<line+PASSAGE_MIN_M-EPS and min(hi,b)-max(lo,a)>EPS:
            out.append((max(lo,a),min(hi,b)))
    return sorted(out)

def outside_doors(room,rooms,outside=None,narrow=False):
    """The doors of a room's own walls that open whole, and wide enough for a person, onto what
    is outside: the open air or a space of ``outside`` (_walked_into, read when not given).
    ``narrow``: those that open there and are not wide enough, instead."""
    if outside is None:outside=_walked_into(rooms)
    held,out={},[]
    for door in room.get('doors') or []:
        side=door.get('edge') if isinstance(door,dict) else None
        if side not in OPPOSITE:continue
        for p,q in portals({'rect':room['rect'],'doors':[door]},side):
            _,lo,hi=edge(room,side)
            if side not in held:held[side]=_before(room,[o for o in rooms if id(o) not in outside],side,True)
            open_m,need=min(q,hi)-max(p,lo),PASSAGE_MIN_M if not narrow else q-p if q-p<PASSAGE_MIN_M-EPS else math.inf
            if open_m>=need-EPS and not any(min(q,b)-max(p,a)>EPS for a,b in held[side]):out.append(door)
    return out

def _entered(room,rooms,outside):
    """Whether a person walks into ``room`` from the open air or from a space of ``outside``."""
    if outside_doors(room,rooms,outside):return True
    for side,facing in OPPOSITE.items():
        if not open_side(room,side):continue
        held=[o for o in rooms if id(o) not in outside or walled_from(o,facing,room)]
        if any(b-a>=PASSAGE_MIN_M-EPS for a,b in exterior_runs(room,held,side,True)):return True
    if any(o is not room and id(o) in outside and _drawn_link(room,o) for o in rooms):return True
    return any(f['width']>=PASSAGE_MIN_M-EPS for f in feature_outside(room,[o for o in rooms if id(o) not in outside],'doors'))

def _walked_into(rooms):
    """id() of the open spaces of a storey a person walks into: over a side with no wall, or
    through a gate, from the open air or from another such space. A porch or open parking with a
    wall on some of its sides is one; a court, a garden or a terrace walled on every side with no
    gate is not."""
    airy=[r for r in rooms if _open_ground(r) or _roofed(r) and any(open_side(r,side) for side in OPPOSITE)]
    out=set()
    while True:
        more={id(r) for r in airy if id(r) not in out and _entered(r,rooms,out)}
        if not more:return out
        out|=more

def ways_in(rooms):
    """The ids of a storey's spaces a person comes into from outside: the open spaces he walks
    into, and every room with a door onto them or onto the open air (never a loading dock,
    a hatch or a door onto the slit between two rooms). The one rule for every building."""
    outside=_walked_into(rooms)
    return {r['id'] for r in rooms if id(r) in outside or _entered(r,rooms,outside)}

def opens_outside(room,rooms):
    """Whether one of the room's own doors leads a person outside (ways_in)."""
    outside=_walked_into(rooms)
    return bool(outside_doors(room,rooms,outside)) or any(
        f['width']>=PASSAGE_MIN_M-EPS for f in feature_outside(room,[o for o in rooms if id(o) not in outside],'doors'))

# The doors people leave a building by. One rule for the review's exit checks, the building-type
# packs and the warehouse planner (26 Dec 2026): a roller door and a 0.4 m hatch were ways out of a
# shop and none of a warehouse, and a door onto an open porch was a way in and no way out.
# A door forklifts drive through: the low end of the dock opening the planner is given (2.7-3.0 m,
# acs_understand KNOWLEDGE_WAREHOUSE). Narrower is a pedestrian door. acs_plan_integrity blocks an
# edit that narrows a vehicle door below it.
VEHICLE_DOOR_MIN_W=2.7
# Two leaves of 1 m, the widest door made for people (acs_drafting_standards.DOOR_NOMINAL_LEAF_M): no wider,
# and a name that speaks of cars says what the door stands beside («باب يؤدي إلى الكراج»).
PERSON_DOOR_MAX_W=2.0
_PERSON_DOOR=re.compile(r'personnel|pedestrian|exit|emergency|escape|أفراد|افراد|مشاة|طوار')

def vehicle_door(door,industrial=False):
    """A door for cars or goods (VEHICLE_DOOR_WORDS): one whose kind or type says so, one whose name or
    label says so and that is wider than a person's door and not called one, and, in a store or a factory,
    any door VEHICLE_DOOR_MIN_W wide (elsewhere a wide opening is the open front of a hall, open_passage)."""
    width=door.get('width',door.get('w'))
    wide=width if type(width) in (int,float) else 0
    kind,name=(' '.join(str(door.get(k) or '') for k in keys).lower() for keys in (('kind','type'),('name','label')))
    return bool(VEHICLE_DOOR_WORDS.search(kind)
                or wide>PERSON_DOOR_MAX_W+1e-6 and VEHICLE_DOOR_WORDS.search(name) and not _PERSON_DOOR.search(kind)
                or industrial and wide>=VEHICLE_DOOR_MIN_W-1e-6)

def exit_doors(rooms,industrial=False,street=True):
    """[(room, door)] of one storey: the doors a person leaves the building by. Each opens whole, and
    wide enough for him, onto the open air or an open space he walks out of (outside_doors), and is
    not for cars or goods. The gate of a court or a yard is no door of the building. On a storey not
    at the ``street`` nobody walks off a terrace, so only a door straight onto the open air counts.
    The door of a bay or a cut corner is one too: its record with its ``point`` on the plan, and the
    ``edge`` and ``offset`` of the wall it stands before."""
    outside=_walked_into(rooms) if street else set()
    held=[o for o in rooms if id(o) not in outside];out=[]
    for room in rooms:
        if outdoor_role(room):continue
        out+=[(room,door) for door in outside_doors(room,rooms,outside) if type(door.get('offset')) in (int,float)]
        for f in feature_outside(room,held,'doors'):
            if f['width']<PASSAGE_MIN_M-EPS:continue
            side=f['edge'] or f['corner'][0]
            out.append((room,dict(opening_record(room,f),width=f['width'],point=tuple(f['point']),edge=side,
                                  offset=f['point'][0 if side in ('N','S') else 1]-edge(room,side)[1])))
    return [(room,door) for room,door in out if not vehicle_door(door,industrial)]

# What a person walks up to from the street. A balcony, a terrace, a deck or a garden may hang on any storey.
GROUND_WORDS={'porch','portico','canopy','arcade','colonnade','riwaq','forecourt','yard','sidewalk','street','plaza','driveway','parking','carport'}

def street_storey(building):
    """The number of the storey people leave the building by, from which the exit checks count the
    others (entered_index); None for upper floors handed in without it. A lowest storey not numbered as
    the ground says which it is by its name or height (acs_storey_names.over_another), else by its doors:
    one straight onto the open air or onto a space on the ground, never one onto a balcony. A shop of one
    storey numbered 1 was asked for an escape stair, and an upper floor alone was told that its stairs
    are none, then (26 Dec 2026) that its balcony is the street."""
    levels=[l for l in building.get('levels') or [] if isinstance(l,dict) and l.get('kind')!='roof']
    street=entered_index(building,levels)
    if not street or any(type(l.get('index')) is int and l['index']<street for l in levels):return street
    level=street_level(levels)
    over=over_another(level) if level else None
    if over is not None:return None if over else street
    rooms=next((rooms for template,rooms in _rooms_of(building) if level and template==level.get('template')),[])
    return street if _from_ground(rooms) else None

# A bay's or a chamfer's door or window (acs_room_shape, beside this file in the
# designer's sandbox) faces outside when, just beyond its facet, no enclosed indoor
# room stands and, on a chamfer, the corner it cuts off is not solid
# (acs_room_shape.solid_corners).
FEATURE_PROBE_M=0.25   # past the facet's centreline: beyond the outer face of a wall up to 0.4 m

def feature_outside(room,rooms,key):
    """The doors (``key`` "doors") or windows of the room's bays and chamfers that
    face outside (acs_room_shape.feature_openings rows); none for a rectangle."""
    if not any(room.get(k) not in (None,[]) for k in ('bays','chamfers')):return []
    import acs_room_shape as RS
    if not RS.has_shape(room):return []
    out=[]
    for f in RS.feature_openings(room):
        if f['kind']!=key or not f.get('width'):continue
        if f['feature_kind']=='chamfer' and f['corner'] in RS.solid_corners(
                room,[o for o in rooms if o is not room and o.get('id')!=room.get('id') and enclosed(o)]):continue
        px,pz=f['point'][0]+f['normal'][0]*FEATURE_PROBE_M,f['point'][1]+f['normal'][1]*FEATURE_PROBE_M
        if any(other is not room and other.get('id')!=room.get('id') and isinstance(other.get('rect'),list)
               and (key=='doors' or enclosed(other) and not outdoor_role(other))
               and other['rect'][0]<px<other['rect'][0]+other['rect'][2] and other['rect'][1]<pz<other['rect'][1]+other['rect'][3]
               for other in rooms):continue
        out.append(f)
    return out

def exterior_runs(room,rooms,side,every=False):
    """Free (lo, hi) runs of a room's side, along its edge, with room for a person before them:
    no enclosed room (no room at all with ``every``) stands there (_before)."""
    _,lo,hi=edge(room,side)
    runs,cursor=[],lo
    for a,b in _before(room,rooms,side,every):
        if a-cursor>1e-4:runs.append((cursor,a))
        cursor=max(cursor,b)
    if hi-cursor>1e-4:runs.append((cursor,hi))
    return runs

ENTRANCE_RUN_M=0.9   # free exterior wall the narrowest door needs (OPENINGS_SYSTEM: rooms 0.9, entrance 1.0-1.2)

def entrance_wall(room,rooms):
    """(side, lo, hi) of the longest run of a side with a wall and the outside before it, or None."""
    best=None;outside=_walked_into(rooms)
    held=[o for o in rooms if id(o) not in outside]
    for side in ('N','E','S','W'):
        if open_side(room,side):continue
        for a,b in exterior_runs(room,held,side,True):
            if best is None or b-a>best[2]-best[1]+1e-9:best=(side,a,b)
    return best

def yard_service(room,rooms):
    role=str(room.get('role') or '').lower()
    rect=room.get('rect') or [0,0,0,0]
    small=len(rect)==4 and all(isinstance(v,(int,float)) for v in rect) and rect[2]*rect[3]<=YARD_SERVICE_MAX_M2
    return (role in YARD_SERVICE_ROLES or role=='other') and small and opens_outside(room,rooms)

# Rooms of the ground floor that are entered from the street or the yard by design, whatever
# their size: a guard's or a driver's room in any home and, below flats, a shop or a room of
# the building's own plant. With a door of their own to the outside they need no way from the
# lobby (2026-12-24: a block of flats whose guard's room opened to the yard could not be
# approved, nor could any block with shops on the street).
STAFF_ROLES={'guard','guard_room','security','driver_room'}
STAFF_NAMED_ROLES={'bedroom','office','staff','staff_room','other','room',''}
_STAFF_NAME=re.compile(r'(?<!\w)(?:ال|لل)?(?:حارس|بواب|سا[ئي]ق|سواق)(?!\w)|\b(?:guard|driver|caretaker)\b',re.I)
# A business under flats has its customers come from the street, never through the homes' lobby.
BUSINESS_ROLES={'shop','retail','showroom','store','kiosk','pharmacy','cafe','restaurant','commercial','office','clinic'}
STREET_ROLES=BUSINESS_ROLES|{'storage','equipment','utility','service','electrical','mechanical','plant','pump_room',
              'fire_pump','generator','transformer','water_tank','waste','waste_hold','garbage'}
# What may be reached only through such a room: its own bathroom, store or pantry.
STREET_BEHIND={'dressing','pantry','kitchenette','storage','store','shop_storage'}
# The rooms a building is entered by, whatever stands beside them: the flats' own over the shops too.
ENTRANCE_ROLES=frozenset({'entrance','lobby','women_entrance','residential_lobby'})

def street_room(room,single=False):
    role=str(room.get('role') or '').lower()
    if role in STAFF_ROLES or role in STAFF_NAMED_ROLES and _STAFF_NAME.search(str(room.get('name') or '')):return True
    return not single and role in STREET_ROLES

def _behind_business(room,single=False):
    """Its own bathroom, store or pantry, and a restaurant's kitchen under flats: reached through it."""
    return str(room.get('role') or '').lower() in WET_PASS_ROLES|STREET_BEHIND|(set() if single else {'kitchen'})

def by_own_door(by_id,way,area,graph):
    """The rooms of ``area`` a person comes to by the outside doors of ``way``, whatever their unit_id says: the
    villa's detached kitchen, garage or gym, an annex entered by its living room, and what is behind them. A
    bedroom, a driver's room or a bathroom is entered, and lets into its own bathroom or closet, never through to
    a kitchen or a living room. An entrance or a corridor that lets into no room is a way to nowhere."""
    role=lambda rid:str(by_id[rid].get('role') or '').lower()
    private={rid for rid in area if role(rid) in WET_PASS_ROLES|FLAT_BEHIND_ROLES or street_room(by_id[rid],True)}
    walked=reachable(way-private,area-private,graph)
    entered={rid for rid in private if rid in way or graph[rid]&walked}
    found=walked|reachable(entered,entered|{rid for rid in area-walked if role(rid) not in OWN_ENTRY_ROLES},graph)
    halls={rid for rid in found if role(rid) in (CIRCULATION_ROLES|ENTRANCE_ROLES)-{'hall'}}
    return found-{rid for rid in halls if all(r in halls or role(r) in WET_PASS_ROLES for r in reachable({rid},found,graph))}

def street_entered(by_id,area,graph,rooms,single=False,by=None):
    """The rooms of ``area`` entered by a street_room's own outside door, and what is behind it;
    ``by`` asks what these street rooms would let in once each has its door."""
    own={rid for rid in area if street_room(by_id[rid],single)}
    behind={rid for rid in area if _behind_business(by_id[rid],single)}
    return reachable({rid for rid in own if opens_outside(by_id[rid],rooms)} if by is None else set(by),own|behind,graph)

def _missing_ways(cut,by_id,common,graph,rooms,access,street,at_ground):
    """{room id: what to do} for the rooms ``cut`` off in a finished plan of flats. A business with an
    outside wall opens to the street; what is behind it is reached with it; any other room is told
    the neighbour its door is missing to: its own shop, a corridor, the entrance; never a bathroom
    or a lift, never a business as a way through and never the flats' entrance as a way into one."""
    role=lambda rid:str(by_id[rid].get('role') or '').lower()
    out={};told=[]
    for rid in cut:
        if not at_ground or role(rid) not in BUSINESS_ROLES or rid in street_entered(by_id,common,graph,rooms,by=told):continue
        run=entrance_wall(by_id[rid],rooms)
        if run is None or run[2]-run[1]<ENTRANCE_RUN_M-EPS:continue
        told.append(rid)
        out[rid]='لا يُدخل إلى «%s» من الخارج. افتح له بابًا في جداره %s، فهو خارجي بطول %s م.'%(
            said_name(by_id[rid]),EDGE_AR[run[0]],_metres(run[2]-run[1]))
    for rid in cut:
        if rid in out:continue
        shop=next((s for s in told if rid in street_entered(by_id,common,graph,rooms,by=[s])),None)
        if shop:
            out[rid]='يُدخل إليه من «%s»، ولا يُدخل إلى «%s» من الخارج: يكفيه الباب المطلوب هناك.'%((said_name(by_id[shop]),)*2)
            continue
        own=at_ground and role(rid) in BUSINESS_ROLES|{'shop_storage'}
        near=[]
        for o in access|street|set(told):
            r=by_id[o];business=role(o) in BUSINESS_ROLES
            if role(o) in WET_PASS_ROLES or lift_room(r) or business and not _behind_business(by_id[rid]) \
                    or not business and o not in access or own and role(o) in ENTRANCE_ROLES:continue
            wall=max((high-low for _,low,high in door_run(by_id[rid],r)),default=0)
            if wall:near.append((0 if business else 1 if role(o) in CIRCULATION_ROLES-ENTRY_ROLES else 2 if role(o) in ENTRY_ROLES|ENTRANCE_ROLES
                                 else 3,-round(wall,2),o))
        out[rid]='اربط المدخل والممر المشترك والدرج والمصعد بمسار متصل وأبواب متقابلة متطابقة.'+(
            ' لا باب يُمر منه بين «%s» و«%s».'%(said_name(by_id[rid]),said_name(by_id[min(near)[2]])) if near else '')
    return out

def wall_less(room):
    """Declares no wall at all (walls "none", "line" or []): a porch or canopy, never a room."""
    walls=room.get('walls')
    # ["none"] is how some plans spell it: a list naming no side has no wall,
    # exactly as wall() reads it.
    return (isinstance(walls,str) and walls.strip().lower() in ('none','line')) or (
        isinstance(walls,list) and not any(side in walls for side in OPPOSITE))

PORCH_ROLES={'porch','portico','canopy','arcade','colonnade','loggia','riwaq','forecourt'}

def open_air(room,rooms):
    """A wall-less porch (a covered porch under an upper room) with a side on
    the exterior is outdoors: reached from the yard, it needs no door path."""
    if not wall_less(room) or str(room.get('role') or '').lower() not in PORCH_ROLES:return False
    for side in OPPOSITE:
        line,lo,hi=edge(room,side)
        cover=sorted((max(lo,edge(o,OPPOSITE[side])[1]),min(hi,edge(o,OPPOSITE[side])[2])) for o in rooms
                     if o is not room and not wall_less(o) and abs(edge(o,OPPOSITE[side])[0]-line)<=EPS)
        cursor=lo
        for a,b in cover:
            if a-cursor>EPS:return True
            cursor=max(cursor,b)
        if hi-cursor>EPS:return True
    return False

# B13 (2026-12-10): the least size of a room by its use, its clear area and its clear
# short side, from acs_room_minimums.json (read beside this module, here and in the
# designer's sandbox, acs_agent_designer.CHECK_DATA): the Saudi housing minimums
# («اشتراطات المباني السكنية، البند 4-1-5») and ACS's own practical floors kept from
# before (IRC R304.3 habitable 2.13 m, R311.6 hallway 0.914 m). Absolute floors, not
# planning targets (PLANNING_SYSTEM states those). It replaces MIN_SHORT_SIDE_M, the
# clear short sides alone, which it keeps as before_width_m for approved versions.
_MINIMUM_TABLE=json.loads(Path(__file__).with_name('acs_room_minimums.json').read_text(encoding='utf-8'))
MINIMUM_CITATION=_MINIMUM_TABLE['citation_ar']
MINIMUM_SOURCE='momah_2024'
MINIMUMS={role:row for row in _MINIMUM_TABLE['rooms'] for role in row['roles']}
BEFORE_WIDTH_M=dict(_MINIMUM_TABLE['before_width_m'])
# A villa's bedroom: a bed, a wardrobe and the way round them. An assumption, told to the designer
# and noted by the villa's review (acs_villa_program), never a block.
VILLA_BEDROOM_MIN_M2=9.0
_WC_NAME=re.compile(_MINIMUM_TABLE['wc_name'])
_BATH_NAME=re.compile(_MINIMUM_TABLE['bath_name'])
_CORNER_NAME=re.compile(_MINIMUM_TABLE['corner_name'])
ROLE_AR={'bedroom':'غرفة نوم','maid_room':'غرفة خادمة','driver_room':'غرفة سائق','living':'صالة','majlis':'مجلس',
         'dining':'غرفة طعام','office':'مكتب','kitchen':'مطبخ','bathroom':'حمام أو دورة مياه','corridor':'ممر',
         'entrance':'مدخل','lobby':'بهو'}


def _plain_name(room):
    name=room.get('name') if isinstance(room.get('name'),str) else ''
    for a,b in (('ة','ه'),('أ','ا'),('إ','ا'),('آ','ا'),('ـ','')):
        name=name.replace(a,b)
    return name.lower()


def minimum_of(room):
    """The row of acs_room_minimums.json a room is held to, by its role, or None. A
    room drawn as a bathroom but named a WC («دورة مياه الضيوف»، «مرحاض»), not «حمام»,
    is the WC the clause names «دورة المياه (المرحاض)» and is held to its row; a corner
    of the sitting room («ركن قراءة») is held to none."""
    role=str(room.get('role') or '').strip().lower()
    row=MINIMUMS.get(role)
    if role=='bathroom':
        name=_plain_name(room)
        if _WC_NAME.search(name) and not _BATH_NAME.search(name):
            row=MINIMUMS['wc']
    # The clause's row is the sitting room's («الصالة»). A corner off it, «ركن قراءة عائلي» of
    # 2 x 4 m in a real villa (2026-12-23), is not one and must not stop the approval.
    if role=='living' and _CORNER_NAME.search(_plain_name(room)):
        return None
    return row


def min_width(room):
    """The clear short side (m) a room is held to (minimum_of), or None."""
    row=minimum_of(room)
    return row.get('min_width_m') if row else None


def min_area(room):
    """The clear area (m²) a room is held to (minimum_of), or None."""
    row=minimum_of(room)
    return row.get('min_area_m2') if row else None


def fits_minimum(room,w,d,wall_t=0.2):
    """True when a w × d wall-centreline rectangle walled on every side by ``wall_t``
    walls meets the room's minimum clear width and area (minimum_of): what a
    generator checks before it draws the room."""
    need,least=min_width(room),min_area(room)
    cw,cd=w-wall_t,d-wall_t
    return not ((need is not None and min(cw,cd)<need-EPS) or (least is not None and cw*cd<least-EPS))


def minimum_depth(room,width,wall_t=0.2):
    """The least wall-centreline depth across a ``width`` centreline side that meets
    the room's minimum clear width and area (minimum_of), 0.0 for a room with none."""
    need,least=min_width(room),min_area(room)
    out=0.0 if need is None else need+wall_t
    if least is not None and width-wall_t>EPS:
        out=max(out,least/(width-wall_t)+wall_t)
    return out


def row_ends(rows,weights,width,start,stop,floors,wall_t=0.2,digits=None):
    """Where each row of a column ``width`` wide ends, from ``start`` to ``stop``, as the
    two-flat fallbacks share a column: by ``weights`` (each end to ``digits`` decimals).
    A row that would fall below its least side (``floors``) or its minimum clear size
    (fits_minimum) takes the depth it needs from rows that can spare it; with no such
    row, the ends are the shares by weight, as before. A column too short for every
    row's need keeps the shares by weight: the review then holds the rooms below their
    minimum for the owner, as for any plan, instead of the job failing."""
    def ends_of(depths):
        out,cursor=[],start
        for i,depth in enumerate(depths):
            cursor=stop if i==len(depths)-1 else cursor+depth if digits is None else round(cursor+depth,digits)
            out.append(cursor)
        return out
    run,total=stop-start,sum(weights)
    plain=ends_of([run*w/total for w in weights])
    depths=[b-a for a,b in zip([start]+plain[:-1],plain)]
    if all(d>=f-EPS and fits_minimum(r,width,d,wall_t) for r,d,f in zip(rows,depths,floors)):
        return plain
    need=[max(f,minimum_depth(r,width,wall_t)) for r,f in zip(rows,floors)]
    if digits is not None:
        need=[math.ceil(n*10**digits-1e-9)/10**digits for n in need]
    if sum(need)>run+EPS:
        return plain
    fixed={}
    while True:
        free=[i for i in range(len(rows)) if i not in fixed]
        rest=run-sum(fixed.values())
        if not free or rest<=EPS:break
        share=sum(weights[i] for i in free)
        short=[i for i in free if rest*weights[i]/share<need[i]-EPS]
        if not short:break
        fixed.update((i,need[i]) for i in short)
    rest=run-sum(fixed.values())
    share=sum(weights[i] for i in range(len(rows)) if i not in fixed) or 1.0
    return ends_of([fixed[i] if i in fixed else rest*weights[i]/share for i in range(len(rows))])


def outer_column(free,inner=2.0,wall_t=0.2):
    """The width of the column a flat's living room, majlis and bedrooms share in the two-flat
    fallbacks, of ``free`` m beside its corridor: 58 %, and more where one of them needs it for
    its minimum clear width (min_width) as long as the kitchen's column keeps ``inner`` m."""
    need=max(min_width({'role':role,'name':''}) for role in ('living','majlis','bedroom'))+wall_t
    return max(free*.58,min(need,free-inner))


def clear_size(building,room,*,_walls_by_template=None):
    """(w, d, True): a room's sides clear between the finished inside faces of its
    walls (acs_room_dimensions), the size acs_room_minimums.json is a floor for;
    (w, d, False) its wall-centreline sides when its walls cannot be read."""
    w,d=float(room['rect'][2]),float(room['rect'][3])
    try:
        try:
            import acs_room_dimensions as RD
        except ImportError:
            cw,cd=_clear_in_sandbox(building,room)
        else:
            cw,cd=RD.clear_room_size(room,building,_walls_by_template=_walls_by_template)
        mine=min(cw,cd)
        if not (math.isfinite(cw) and math.isfinite(cd) and 0<mine<=min(w,d)+EPS):raise ValueError('clear side')
        return cw,cd,True
    except Exception:
        return w,d,False


def short_side(building,room):
    """(metres, True): a room's shortest side clear between the finished inside faces
    of its walls (clear_size); (metres, False) on its wall centrelines when its walls
    cannot be read. Review 70: the rule compared the centreline rectangle, so a
    bedroom 2.29 m on its centrelines, 2.09 m clear, passed a 2.1 m clear minimum."""
    w,d,clear=clear_size(building,room)
    return min(w,d),clear


def _clear_in_sandbox(building,room):
    """The designer's sandbox has no acs_room_dimensions (it needs the drawing module):
    there its standard-library copy (acs_report_facts.clear_sizes, held to it by a
    parity test) measures the room, so the designer's own check agrees with the review."""
    import acs_report_facts as RF
    for floor in (building.get('floors') or {}).values():
        rooms=floor.get('rooms') if isinstance(floor,dict) else None
        if isinstance(rooms,list) and any(r is room for r in rooms):
            return RF.clear_sizes(building,[r for r in rooms if isinstance(r,dict)])[id(room)]
    raise LookupError(room.get('id'))


def too_narrow(building,room,minimum):
    """True when the room's short side (short_side) is below ``minimum``. Walls take
    less than 2 m off a side, so a room 2 m wider than the floor is not measured."""
    if min(room['rect'][2],room['rect'][3])>=minimum+2:return False
    return short_side(building,room)[0]<minimum-EPS


def below_minimum(building,room,row=None,*,_walls_by_template=None):
    """(narrow, small, clear w, clear d, clear?) of a room below its row of
    acs_room_minimums.json (minimum_of): its clear short side under the row's width,
    its clear area (to the centimetre² the note states) under the row's area; None
    when it meets its row or has none. Walls take less than 2 m off a side, so a
    room 2 m wider than the floor on both sides is not measured."""
    row=row or minimum_of(room)
    if row is None:return None
    width,area=row.get('min_width_m'),row.get('min_area_m2')
    floor=max(width or 0,math.sqrt(area) if area else 0)
    if min(room['rect'][2],room['rect'][3])>=floor+2:return None
    w,d,clear=clear_size(building,room,_walls_by_template=_walls_by_template)
    narrow=width is not None and min(w,d)<width-EPS
    small=area is not None and round(w*d,2)<area-EPS
    return (narrow,small,w,d,clear) if narrow or small else None


def _m(value):
    return '%g'%round(value,2)


def narrow_text(building,room,minimum):
    """«أقصر أضلاعه الصافية 1.8 م، أقل من الحد الأدنى العملي 2.1 م»: a narrow room's
    short side as the owner reads it on the plan, between the finished inside
    faces of the walls (launch QA round 2, P-101: the note said «2 م», on wall
    centrelines and unlabelled, of a room the plan and its PDF show 1.80 clear;
    the owner's rule is clear sizes everywhere). An ACS practical floor of
    acs_room_minimums.json is a clear floor too, and the side compared with it is
    this one (short_side). A room whose walls cannot be read is said on its
    centrelines, labelled."""
    short,clear=short_side(building,room)
    said=('أقصر أضلاعه الصافية ' if clear else 'أقصر أضلاعه على محاور الجدران ')+_m(short)
    return said+' م، أقل من الحد الأدنى العملي '+('%g'%minimum)+' م'


def minimum_text(building,room,row,short):
    """What a room below its row (below_minimum's ``short``) is short of, in the owner's
    words, with its source: «مساحته الصافية 9.8 م²، أقل من الحد الأدنى للمجلس (مساحة
    11.2 م²) في اشتراطات المباني السكنية، البند 4-1-5». An ACS practical floor is said
    as before (narrow_text): it is no regulation."""
    narrow,small,w,d,clear=short
    if row.get('source')!=MINIMUM_SOURCE:
        role=str(room.get('role') or '').strip().lower()
        return narrow_text(building,room,row['min_width_m'])+' لـ'+ROLE_AR.get(role,role)
    how='الصافية ' if clear else 'على محاور الجدران '
    said,limits=[],[]
    if narrow:
        said.append('أقصر أضلاعه '+how+_m(min(w,d))+' م')
        limits.append('عرض '+_m(row['min_width_m'])+' م')
    if small:
        said.append('مساحته '+how+_m(w*d)+' م²')
        limits.append('مساحة '+_m(row['min_area_m2'])+' م²')
    return ' و'.join(said)+'، أقل من الحد الأدنى '+row['for_ar']+' ('+' و'.join(limits)+') في '+MINIMUM_CITATION


def held_before(building,room):
    """True when the rules before acs_room_minimums.json (its before_width_m, the clear
    short sides alone) find this room too narrow too: what an approved version was
    approved under."""
    before=BEFORE_WIDTH_M.get(str(room.get('role') or '').strip().lower())
    return before is not None and too_narrow(building,room,before)


# A version the owner approved before the room minimums of acs_room_minimums.json
# applied: what only they find is told, never blocking (approved_context).
APPROVED_BEFORE='؛ اعتُمدت هذه النسخة قبل العمل بهذا الحد، فيُطبَّق على نسخها الجديدة.'


def narrow_rooms(building):
    """Advisory notes for rooms that are not habitable (a kitchen, a bathroom or WC, a
    corridor ...) below their row of acs_room_minimums.json; a habitable room is
    room_quality's (#7, it blocks)."""
    out=[]
    walls_by_template={}
    for template,floor in (building.get('floors') or {}).items():
        for room in (floor.get('rooms') or []) if isinstance(floor,dict) else []:
            if not isinstance(room,dict):continue
            role,rect=str(room.get('role') or '').strip().lower(),room.get('rect')
            row=minimum_of(room)
            if row is None or role in HABITABLE_WIDTH or not isinstance(rect,list) or len(rect)!=4 \
                    or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in rect):continue
            short=below_minimum(building,room,row,_walls_by_template=walls_by_template)
            if short:
                name=room.get('name') if isinstance(room.get('name'),str) and room['name'].strip() else room.get('id')
                out.append({'code':'ROOM_TOO_NARROW','room_ref':[template,room.get('id')],'severity':'advisory',
                            'message':'['+template+'/'+str(room.get('id'))+'] «'+str(name).strip()[:60]+'» '
                            +minimum_text(building,room,row,short)+'؛ وسّعه.'})
    return out[:64]

# Review 2026-12-01 (#7): habitable rooms without an exterior window (five
# projects) and a maid's room 1.95 m wide were approvable: the designer's rubric
# asks for the window, the review did not, and narrow rooms were a note only. A
# bedroom, living room or majlis with no window on an exterior wall, and a
# habitable room below its row of acs_room_minimums.json (B13: the Saudi minimum
# area and width; the 2.10 m clear short side before), now block approval until
# the owner accepts that room explicitly (accepted_room_finding, saved with the
# revision); a kitchen or dining room without one stays a note.
WINDOW_REQUIRED={'bedroom','master_bedroom','maid_room','driver_room','living','majlis','family','family_living','living_room'}
WINDOW_ADVISED={'kitchen','dining'}
SLEEPING={'bedroom','master_bedroom','maid_room','driver_room'}
HABITABLE_WIDTH={'bedroom','maid_room','driver_room','living','majlis','dining','office'}
RESIDENTIAL_ROLES={'bedroom','master_bedroom','majlis','maid_room','driver_room'}
# A window onto these (or onto a space with no wall) looks outdoors: a courtyard, a yard, a porch.
# roof_terrace and roof_garden are the open roof of an annex storey (acs_validate.OPEN_AIR_ROLES): a
# guest room's window onto the roof terrace looks outdoors (owner villa review, 2026-12-17).
OPEN_AIR_ROLES={'courtyard','yard','garden','patio','terrace','balcony','pool','deck','porch','parking',
                'carport','roof_deck','roof_terrace','roof_garden','light_well','open'}
ROOM_FINDINGS=('ROOM_NO_EXTERIOR_WINDOW','ROOM_TOO_NARROW')
ACCEPT_AR={'ROOM_NO_EXTERIOR_WINDOW':'أقبل غرفة بلا نافذة','ROOM_TOO_NARROW':'أقبل غرفة ضيقة'}

def accepted_rooms(requirements=None):
    """{(code, template, room_id)} the owner accepted in the review (accepted_room_finding rows)."""
    if requirements is None:
        held=_dwelling_brief.get()
        requirements=held[1] if held else []
    out=set()
    for r in requirements or []:
        room=r.get('room') if isinstance(r,dict) else None
        if (isinstance(r,dict) and r.get('metric')=='accepted_room_finding' and r.get('code') in ROOM_FINDINGS
                and isinstance(room,list) and len(room)==2 and all(isinstance(v,str) for v in room)):
            out.add((r['code'],room[0],room[1]))
    return out

# What the storeys whose door goes are given: a copy of the layout they shared (acs_plot_rules.drop_fall_doors).
APART='__upper'
# The names of ACS's own copies of a layout: that one, and a storey's with stairs drawn for it alone (acs_stairs).
_COPY=re.compile('('+APART+r'_*|__stairs_\d+(_\d+)?)+$')

def _accepted(accepted,building,code,template,room):
    """True when the owner accepted this finding of ``room``, on its layout or on the one it was drawn apart from: the
    same room, with the same walls and windows, is one decision of his and not two (26 Dec 2026)."""
    first=lambda t:_COPY.sub('',t)
    same=lambda r:isinstance(r,dict) and all(r.get(k)==room.get(k) for k in ('id','role','rect','walls','windows'))
    return any(c==code and rid==str(room.get('id')) and (t==template or first(t)==first(template) and any(
        same(r) for r in ((building.get('floors') or {}).get(t) or {}).get('rooms') or [])) for c,t,rid in accepted)

def accept(brief,requirements,building,code,ref):
    """(brief, requirements, evidence) with the owner's acceptance of one room
    finding added: «قرار المالك في المراجعة: أقبل غرفة بلا نافذة: «…»» appended to
    the brief, quoted by a new accepted_room_finding row."""
    room=next((r for r in ((building.get('floors') or {}).get(ref[0]) or {}).get('rooms') or []
               if isinstance(r,dict) and r.get('id')==ref[1]),{})
    name=room.get('name') if isinstance(room.get('name'),str) and room['name'].strip() else ref[1]
    evidence=ACCEPT_AR[code]+': «'+name.strip()[:80]+'»'
    brief=brief+'\nقرار المالك في المراجعة: '+evidence
    start=len(brief)-len(evidence)
    rid=('accept-'+('window' if code=='ROOM_NO_EXTERIOR_WINDOW' else 'width')+'-'+ref[0]+'-'+ref[1])[:160]
    rows=list(requirements)+[{'id':rid,'metric':'accepted_room_finding','code':code,'room':list(ref),'expected':1,
                              'source':'requested','source_id':'review:owner','confirmed':True,'evidence':evidence,
                              'source_span':{'start':start,'end':len(brief)},'label':'قرار المالك في المراجعة',
                              'shown':evidence}]
    return brief,rows,evidence

def residential(building):
    """A building with a bedroom, a majlis or a domestic worker's room: its rooms are lived in."""
    return any(isinstance(r,dict) and str(r.get('role') or '').lower() in RESIDENTIAL_ROLES
               for f in (building.get('floors') or {}).values() if isinstance(f,dict) for r in f.get('rooms') or [])

def _looks_out(room,side,window,rooms):
    """True when the window's span on ``side`` meets no enclosed indoor neighbour."""
    line,lo,_=edge(room,side)
    try:centre=lo+float(window.get('offset'));half=float(window.get('width',window.get('w',1.2)))/2
    except (TypeError,ValueError):return False
    if not (math.isfinite(centre) and math.isfinite(half)) or half<=0:return False
    for other in rooms:
        if other is room or not isinstance(other,dict) or not isinstance(other.get('rect'),list):continue
        line2,lo2,hi2=edge(other,OPPOSITE[side])
        if abs(line-line2)>EPS or min(centre+half,hi2)-max(centre-half,lo2)<=EPS:continue
        if str(other.get('role') or '').lower() in OPEN_AIR_ROLES or not enclosed(other) or not wall(other,OPPOSITE[side]):continue
        return False
    return True

def _measured_rect(room):
    rect=room.get('rect')
    return isinstance(rect,list) and len(rect)==4 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in rect)

def _rooms_of(building,every=False):
    levels=building.get('levels') or []
    used=[l.get('template') for l in levels if isinstance(l,dict) and (every or l.get('kind')!='roof')]
    for template in dict.fromkeys(used):
        floor=(building.get('floors') or {}).get(template)
        rooms=[r for r in (floor.get('rooms') or []) if isinstance(r,dict) and _measured_rect(r)] if isinstance(floor,dict) else []
        yield template,rooms

def _underground(building):
    """The templates used only below grade (acs_storey_names.below_grade)."""
    used=defaultdict(list)
    for level in building.get('levels') or []:
        if isinstance(level,dict) and level.get('kind')!='roof' and type(level.get('index',0)) is int:
            used[level.get('template')].append(below_grade(level))
    return {template for template,found in used.items() if all(found)}

def room_quality(building,accepted=frozenset(),transcription=False):
    """(blocking, advisory) for habitable rooms of a lived-in building: no exterior
    window, or below its row of acs_room_minimums.json (area or width). A room the
    owner accepted, and the owner's own drawing (a transcription), are notes; so is,
    on a version he approved before that table (approved_context), what only the
    table finds."""
    blocking,advisory=[],[]
    if not residential(building):
        return blocking,advisory
    walls_by_template={}
    underground=_underground(building)
    for template,rooms in _rooms_of(building):
        for room in rooms:
            role=str(room.get('role') or '').lower();rid=str(room.get('id'))
            name=room.get('name') if isinstance(room.get('name'),str) and room['name'].strip() else rid
            label='['+template+'/'+rid+'] «'+str(name).strip()[:60]+'»'
            def put(code,text,advice,block):
                item={'code':code,'room_ref':[template,rid],'severity':'error' if block else 'advisory',
                      'message':label+' '+text+advice}
                if block and _accepted(accepted,building,code,template,room):
                    item.update(severity='advisory',accepted=True,
                                message=label+' '+text+'، وقبلتَ ذلك في المراجعة («'+ACCEPT_AR[code]+'»).')
                elif block and not transcription:
                    item['accept']=ACCEPT_AR[code]
                    blocking.append(item);return
                else:
                    item['severity']='advisory'
                advisory.append(item)
            if (role in WINDOW_REQUIRED or role in WINDOW_ADVISED) and enclosed(room):
                windows=[w for w in room.get('windows') or [] if isinstance(w,dict) and w.get('edge') in OPPOSITE
                         and wall(room,w['edge'])]
                dark=not any(_looks_out(room,w['edge'],w,rooms) for w in windows) and not feature_outside(room,rooms,'windows')
                if dark and template in underground:
                    # Earth stands against its walls: «أضف نافذة» cannot be done there. A sleeping
                    # room still needs a way to the open air; a games room is a note.
                    sleeps=role in SLEEPING
                    put('ROOM_NO_EXTERIOR_WINDOW','بلا نافذة لأنه تحت مستوى الأرض',
                        '؛ اجعل نافذته على منور أو فناء مكشوف، أو انقله إلى دور فوق الأرض.' if sleeps
                        else '؛ يحتاج منورًا مكشوفًا أو تهوية ميكانيكية وإضاءة صناعية. راجعه مع المهندس.',sleeps)
                elif dark:
                    put('ROOM_NO_EXTERIOR_WINDOW','بلا نافذة على جدار خارجي أو فناء مكشوف',
                        '؛ أضف نافذة.' if role in WINDOW_REQUIRED else ' (ملاحظة: المطبخ والطعام يُفضَّل لهما ضوء وتهوية طبيعيان).',
                        role in WINDOW_REQUIRED)
            row=minimum_of(room) if role in HABITABLE_WIDTH else None
            short=below_minimum(building,room,row,_walls_by_template=walls_by_template) if row else None
            if short:
                later=(_approved_review.get() and not _accepted(accepted,building,'ROOM_TOO_NARROW',template,room)
                       and not held_before(building,room))
                put('ROOM_TOO_NARROW',minimum_text(building,room,row,short),
                    APPROVED_BEFORE if later else '؛ وسّعه.',not later)
    return blocking[:64],advisory[:64]

# Review 2026-12-01 (#10): a door the designer wrote on one room only (37 places
# in one warehouse), or a little off its twin, is drawn as one door through the
# shared wall (acs_plan_drafting groups them, the compiler cuts both walls), but
# the access check needs it on both sides and skipped every building whose
# bedrooms carry no unit_id. Imports now register each shared door on both rooms
# (mirror_shared_doors), and the review reads every building's access through
# the doors as drawn (issues_as_drawn).
# acs_geometry_contract's reading of a warehouse room's walls, kept here so this
# check stays self-contained in the designer's sandbox (twin pinned by a test).
INDUSTRIAL_TYPES=('warehouse','industrial','factory','logistics')
ADMIN_ROLES=('office','admin','it','staff','maintenance','meeting')

def industrial(building):
    meta=building.get('meta') if isinstance(building,dict) and isinstance(building.get('meta'),dict) else {}
    return str(meta.get('type') or '').strip().lower() in INDUSTRIAL_TYPES

def industrial_wall(room,side):
    """wall_edges(room, industrial=True): a zone without stated walls is open floor."""
    value=room.get('walls')
    if isinstance(value,list):return side in value
    if value in ('none','line'):return False
    if not value and room.get('role') and room['role'] not in ADMIN_ROLES:return False
    return True

def _door_span(room,side,door):
    _,origin,_=edge(room,side)
    try:offset=float(door.get('offset'));width=float(door.get('width',door.get('w')))
    except (TypeError,ValueError):return None
    if not (math.isfinite(offset) and math.isfinite(width)) or width<=0:return None
    return origin+offset-width/2,origin+offset+width/2

def _offset_to(origin,u):
    """An offset o with origin + o == u to the last bit, or None."""
    o=u-origin
    for _ in range(4):
        got=origin+o
        if got==u:return o
        o=math.nextafter(o,math.inf if got<u else -math.inf)
    return None

def _one_centre(origin,offset,origin2):
    """(offset on the door's room, offset on the room behind) putting both at one
    float centre, as the 3D needs to keep one leaf (acs_compiler.add_door_box keys
    on the exact centre): the door's own centre, else the nearest round one a few
    bits away (5.05 + o never equals 14.6 + 0.95). None when no centre serves both."""
    u=origin+offset
    near=[]
    for base in dict.fromkeys([u,round(u,6)]):
        up=down=base;near.append(base)
        for _ in range(32):
            up,down=math.nextafter(up,math.inf),math.nextafter(down,-math.inf);near+=[up,down]
    for c in dict.fromkeys(near):
        if abs(c-u)>1e-9:continue
        own=offset if c==u else _offset_to(origin,c)
        other=_offset_to(origin2,c)
        if own is not None and other is not None:return own,other
    return None

def mirror_shared_doors(building,exact=True):
    """Write each door that opens into a walled neighbour on that neighbour too
    (the same opening: centre, width and every other field; opposite edge), when
    the neighbour has no door there; a door on an open zone's edge is the walled
    neighbour's door (the compiler cuts it there). Changes ``building`` in place;
    returns the number of doors added. This is the one rule both the import
    (normalise_building) and the review (issues_as_drawn, on a copy) pair doors by.

    Launch QA 2026-12-02 (P-1): four rooms of a designed villa were «not reached»
    though their doors were drawn: three twins failed the exactness below
    (14.6 + 0.95 never equals 5.05 + o), and the stair's 2.55 m opening spans two
    neighbours (the hall and the lobby), so no one neighbour held all of it.
    Now: an opening without a leaf (acs_geometry_contract.open_passage) that spans
    neighbours is written on each of them holding at least PASSAGE_MIN_M of it,
    cut to its part there; a door's twin takes the door's own centre, else both
    take the nearest centre a few bits away (a change of about 1e-15 m).

    ``exact`` (the import): a twin with a leaf is written only where the 3D keeps
    one leaf for the two (acs_compiler.add_door_box keys on the exact centre and
    wall line); elsewhere the compiler and the sheets already open the wall behind
    from the door's own room, and the review reads it so. ``exact=False`` (the
    review): every such twin is written, and a door with a leaf that spans
    neighbours opens into the one holding its centre, the wall the compiler cuts.

    Two records on the two sides of one wall that lie partly over each other are one
    door nobody can place: they stay as they are, and a room with no other way in is
    told. Two that stand clear of each other are two doors, each cut through the wall."""
    from acs_storey_geometry import twin_side
    factory=industrial(building)
    walled=industrial_wall if factory else wall
    added=0
    for template,rooms in _rooms_of(building,every=True):
        faces={}                   # side: [(line, lo, hi, place in rooms)] of the walls on it, by line
        for room in rooms:
            for door in list(room.get('doors') or []):
                side=door.get('edge') if isinstance(door,dict) else None
                if side not in OPPOSITE:continue     # an open zone's door is the wall's behind it
                span=_door_span(room,side,door)
                if span is None:continue
                line,lo,hi=edge(room,side)
                if span[0]<lo-EPS or span[1]>hi+EPS:continue
                centre=(span[0]+span[1])/2
                leafless=open_passage(door,factory)
                if side not in faces:
                    faces[side]=sorted((*edge(r,OPPOSITE[side]),i) for i,r in enumerate(rooms) if walled(r,OPPOSITE[side]))
                near=faces[side][bisect_left(faces[side],(line-WALL_GAP_M,)):bisect_right(faces[side],(line+WALL_GAP_M,math.inf))]
                for i,line2,lo2,hi2 in sorted((i,line2,lo2,hi2) for line2,lo2,hi2,i in near):
                    other=rooms[i]
                    if other is room or (abs(line-line2)>EPS if exact else not one_wall(line,line2)):continue
                    part=(max(span[0],lo2),min(span[1],hi2))
                    if part[1]-part[0]<=EPS:continue
                    whole=span[0]>=lo2-EPS and span[1]<=hi2+EPS
                    if not whole and (part[1]-part[0]<PASSAGE_MIN_M-EPS or (
                            not leafless and (exact or not lo2<centre<hi2))):
                        continue
                    if exact and whole and not leafless and line!=line2:
                        continue    # walls a bit apart (2.1 + 5.2 against 7.3): the 3D would build two leaves
                    if any(isinstance(d,dict) and d.get('edge')==OPPOSITE[side] and (twin:=_door_span(other,OPPOSITE[side],d))
                           and min(twin[1],part[1])-max(twin[0],part[0])>EPS for d in other.get('doors') or []):
                        continue
                    if whole and leafless:
                        twin=dict(door,edge=OPPOSITE[side],offset=centre-lo2)
                    elif whole:
                        pair=_one_centre(lo,float(door['offset']),lo2)
                        if pair is None and exact:continue
                        if pair is not None and pair[0]!=door['offset']:
                            door['offset']=pair[0]           # the same door, a few bits off
                        twin=dict(door,edge=OPPOSITE[side],offset=pair[1] if pair else centre-lo2)
                    else:
                        twin=dict(door,edge=OPPOSITE[side],offset=round((part[0]+part[1])/2-lo2,6),
                                  width=round(part[1]-part[0],6))
                        twin.pop('w',None)
                    twin_side(twin,other,room)
                    twin.pop('to',None)         # it names the room behind the door it was written from
                    if isinstance(door.get('id'),str):
                        twin['id']=door['id']+'_twin'
                        taken={d.get('id') for d in other.get('doors') or [] if isinstance(d,dict)}
                        while twin['id'] in taken:twin['id']+='_'
                    other.setdefault('doors',[])
                    if isinstance(other['doors'],list):
                        other['doors'].append(twin);added+=1
    return added

def _doorways(building,template):
    """[(room, index, room, index)]: the two records of each door that both rooms beside one wall
    state, a door each could have meant: the review passes them as one way (drawn_passage: up to
    TWIN_SLACK_M less than the narrower one). An opening without a leaf is not one of these: its
    records on two neighbours are its parts (mirror_shared_doors)."""
    factory,rows=industrial(building),{side:[] for side in OPPOSITE}
    for t,rooms in _rooms_of(building,every=True):
        if t!=template:continue
        for r,room in enumerate(rooms):
            for i,door in enumerate(room['doors'] if isinstance(room.get('doors'),list) else []):
                side=door.get('edge') if isinstance(door,dict) else None
                span=_door_span(room,side,door) if side in OPPOSITE and not open_passage(door,factory) else None
                if span:rows[side].append((edge(room,side)[0],r,i,span,room))
    found=[]
    for side in ('N','W'):
        behind=sorted(rows[OPPOSITE[side]],key=lambda row:row[:3])
        for line,r,i,(lo,hi),room in rows[side]:
            for line2,r2,i2,(lo2,hi2),other in behind[bisect_left(behind,(line-WALL_GAP_M,)):bisect_right(behind,(line+WALL_GAP_M,math.inf))]:
                over=min(hi,hi2)-max(lo,lo2)
                if other is not room and one_wall(line,line2) and over>max(EPS,min(hi-lo,hi2-lo2)-TWIN_SLACK_M-EPS):
                    found.append((abs(lo+hi-lo2-hi2),r,i,r2,i2,room,other))
    out,used=[],set()
    for _,r,i,r2,i2,room,other in sorted(found,key=lambda row:row[:5]):
        if not {(r,i),(r2,i2)}&used:
            used|={(r,i),(r2,i2)};out.append((room,i,other,i2) if r<r2 else (other,i2,room,i))
    return out

def _one_span(a,i,b,j):
    """(lo, hi) the door two rooms state is drawn at: the wider of the two where both walls hold it
    clear of their other doors and windows, else the narrower, else None (each stays as written)."""
    def free(span):
        for room,index in ((a,i),(b,j)):
            side=room['doors'][index]['edge'];_,lo,hi=edge(room,side)
            if span[0]<lo-EPS or span[1]>hi+EPS:return False
            for key in ('doors','windows'):
                for k,o in enumerate(room[key] if isinstance(room.get(key),list) else []):
                    s=_door_span(room,side,o) if isinstance(o,dict) and o.get('edge')==side and (key,k)!=('doors',index) else None
                    if s and min(s[1],span[1])-max(s[0],span[0])>EPS:return False
        return True
    # Of two alike the one of the first room by id, so the order rooms are listed in moves no door.
    spans=[(_door_span(room,room['doors'][k]['edge'],room['doors'][k]),str(room.get('id'))) for room,k in ((a,i),(b,j))]
    return next((s for s,_ in sorted(spans,key=lambda s:(-round(s[0][1]-s[0][0],6),s[1])) if free(s)),None)

# Two walls nearer than this are one line in every file: the 3D keys on the micron (acs_compiler.add_door_box).
_ONE_LINE_M=1e-6

def _one_line(ends):
    """Whether the files draw the two records on one wall line: they share it, or they are one leaf
    the local author wrote to the millimetre (acs_compiler._declared_door_pairs)."""
    (a,_,one),(b,_,two)=ends
    gap=abs(edge(a,one['edge'])[0]-edge(b,two['edge'])[0])
    pair=[d['acs_door_pair'].get('id') if isinstance(d.get('acs_door_pair'),dict) else None for d in (one,two)]
    return gap<=_ONE_LINE_M or pair[0] is not None and pair[0]==pair[1] and gap<=0.00101

def one_doorway(building,template=None):
    """The plan with every door that its two rooms state apart, or in two widths, written at one
    place in one width: what the sheets, the exchange files and the 3D draw. Both records keep
    their ids and every other field; where the two walls stand a few centimetres apart one of them
    alone keeps the leaf (acs_storey_geometry.one_leaf). The building given comes back when it
    states each door once, and is never changed. The review tells the two widths (two_widths).

    25 December 2026: a door of 1 m in the kitchen and 0.8 m in the bath, or two records 1 cm
    apart, passed the review as one door and stood in the IFC and the sheets as two."""
    drawn,floors=building,building.get('floors')
    for name in ([template] if template is not None else list(floors) if isinstance(floors,dict) else []):
        moved={}
        for a,i,b,j in _doorways(building,name):
            span=_one_span(a,i,b,j)
            if not span:continue
            ends=[]
            for room,k in sorted(((a,i),(b,j)),key=lambda end:str(end[0].get('id'))):
                door=room['doors'][k];own=_door_span(room,door['edge'],door)
                if abs(own[0]-span[0])>1e-6 or abs(own[1]-span[1])>1e-6:
                    door=dict({f:v for f,v in door.items() if f!='w'},width=round(span[1]-span[0],6),
                              offset=round((span[0]+span[1])/2-edge(room,door['edge'])[1],6))
                ends.append((room,k,door))
            if not _one_line(ends):
                from acs_storey_geometry import one_leaf
                factory=industrial(building);walled=industrial_wall if factory else wall
                ends=one_leaf(ends,[walled(room,door['edge']) for room,_,door in ends],factory,
                              next((l.get('index') for l in building.get('levels') or [] if isinstance(l,dict) and l.get('template')==name),None))
            for room,k,door in ends:
                if door is not room['doors'][k]:moved.setdefault(id(room),{})[k]=door
        if moved:
            if drawn is building:drawn=dict(building,floors=dict(floors))
            drawn['floors'][name]=dict(floors[name],rooms=[
                dict(r,doors=[moved[id(r)].get(k,d) for k,d in enumerate(r['doors'])]) if id(r) in moved else r
                for r in floors[name]['rooms']])
    return drawn

def two_widths(building):
    """Advice, never a stop: a door its two rooms state in two widths, and the one that is drawn."""
    from acs_storey_names import floors_text,said_name
    out=[]
    for template in dict.fromkeys(l.get('template') for l in building.get('levels') or [] if isinstance(l,dict) and l.get('kind')!='roof'):
        at=floors_text([l.get('index',0) for l in building['levels'] if isinstance(l,dict) and l.get('template')==template],building)
        for a,i,b,j in _doorways(building,template):
            wide=[hi-lo for lo,hi in (_door_span(r,r['doors'][k]['edge'],r['doors'][k]) for r,k in ((a,i),(b,j)))]
            span=_one_span(a,i,b,j)
            if span is None or abs(wide[0]-wide[1])<0.01-EPS:continue
            out.append({'code':'DOOR_TWO_WIDTHS','room_ref':[template,a.get('id')],'severity':'advisory',
                        'message':'الباب بين «%s» و«%s» في %s مكتوب بعرضين: %s م و%s م. نرسمه في المخططات والملفات بعرض %s م. '
                                  'إن كان الصحيح غيره فاكتب عرضه في تعديل مكتوب.'%(
                                      said_name(a)[:60],said_name(b)[:60],at,*map(_metres,wide),_metres(span[1]-span[0]))})
    return out[:16]

def as_drawn(building):
    """A copy of the plan with every door written in both of the rooms it joins, as the sheets
    and the 3D draw it: a door on one side of a shared wall opens both, and a wide opening
    every neighbour it spans. The one plan every check that walks through doors reads. Only what
    is written here is copied (rooms and doors): each check asks for this copy, and a hotel's
    4,000 beds were copied for every one of them. The rest is the plan's own: read, never write it."""
    copied=lambda items:[dict(i) if isinstance(i,dict) else i for i in items]
    drawn,floors=dict(building),building.get('floors')
    if isinstance(floors,dict):
        drawn['floors']={t:dict(f,rooms=[dict(r,doors=copied(r['doors'])) if isinstance(r,dict) and isinstance(r.get('doors'),list)
                                         else r for r in copied(f['rooms'])]) if isinstance(f,dict) and isinstance(f.get('rooms'),list)
                         else f for t,f in floors.items()}
    if industrial(drawn):
        # A warehouse zone without stated walls is open floor (the compiler's reading), under a roof.
        for _,rooms in _rooms_of(drawn,every=True):
            for room in rooms:
                room['walls']=_industrial_walls(room)
    mirror_shared_doors(drawn,exact=False)
    if isinstance(drawn.get('floors'),dict):
        for template,floor in drawn['floors'].items():
            if isinstance(floor,dict) and isinstance(floor.get('rooms'),list):
                floor['rooms']=yards_drawn(building,template,floor['rooms'])
    return drawn

def _industrial_walls(room):
    sides=[side for side in OPPOSITE if industrial_wall(room,side)]
    return sides if sides or isinstance(room.get('walls'),list) else 'none'

def yards_drawn(building,template,rooms):
    """The rooms of one storey, its yards and car parks as the sheets draw them. A gate of the plot's
    wall (site.features, site.gates: acs_site_features.gate_spans) standing in the wall of a yard is
    the yard's gate: the designer is told to draw it there, and a warehouse and a home so drawn were
    told that their yard is shut (26 Dec 2026). The two walls are one where nobody can stand between
    them. A yard of a warehouse with no walls stated has none. The other rooms are the ones given,
    and the plan is not changed."""
    levels=[l for l in building.get('levels') or [] if isinstance(l,dict) and l.get('kind')!='roof']
    street=street_index(levels)
    if not any(l.get('template')==template and l.get('index',0)==street for l in levels):return rooms
    from acs_site_features import BOUNDARY_T_M,gate_spans,plot_size
    factory,site=industrial(building),building.get('site')
    size,gates=plot_size(site),gate_spans(site)
    if not factory and not gates:return rooms
    out=[]
    for room in rooms:
        # Its walls are stated first: a canopy that states none has none, and read before that it was a closed room.
        drawn=dict(room,walls=_industrial_walls(room)) if factory and isinstance(room,dict) else room
        if isinstance(room,dict) and _measured_rect(room) and (_yard(room) or _yard(drawn)):
            room=drawn
            for side,start,end,name in gates:
                line,lo,hi=edge(room,side)
                a,b=max(lo,start),min(hi,end)
                if (b-a<=EPS or not wall(room,side)
                        or abs(line-{'N':0,'W':0,'S':size[1],'E':size[0]}[side])>=BOUNDARY_T_M+PASSAGE_MIN_M-EPS
                        or any(min(b,q)-max(a,p)>EPS for p,q in portals(room,side))):continue
                room=dict(room,doors=[*(room.get('doors') or []),{'edge':side,'offset':(a+b)/2-lo,'width':b-a,
                                                                 'kind':'gate','name':name}])
        out.append(room)
    return out

def with_doors_drawn(model,rooms):
    """The storey's rooms for the stairs: a stair room carries the doors written in the rooms beside
    it as well (as_drawn, the one reading of a door). A stair starts at its door, so one whose door
    is written in the hall was drawn turned the wrong way, and the storeys no longer matched. The
    other rooms are the ones given, and the plan is not changed."""
    if not any(stair_room(r) for r in rooms if isinstance(r,dict)):return rooms
    try:
        whole=as_drawn({'meta':model.get('meta'),'levels':[{'index':0,'template':'one'}],
                        'floors':{'one':{'rooms':rooms}}})['floors']['one']['rooms']
    except Exception:            # a plan the checks refuse is still drawn from what it states
        return rooms
    return [dict(room,doors=twin['doors']) if isinstance(room,dict) and isinstance(twin.get('doors'),list)
            and stair_room(room) else room for room,twin in zip(rooms,whole)]

def stair_as_drawn(building,room):
    """One stair room with the doors the sheets start its flights from (with_doors_drawn): the
    report and the drawing kit read its own list alone, and a stair whose only door is written in the
    hall was counted and turned otherwise there than on ACS's sheets (26 Dec 2026)."""
    floors=building.get('floors') if isinstance(building,dict) and isinstance(building.get('floors'),dict) else {}
    for template,floor in floors.items():
        rooms=floor.get('rooms') if isinstance(floor,dict) and isinstance(floor.get('rooms'),list) else []
        at=next((i for i,r in enumerate(rooms) if r is room),None)
        if at is not None:return with_doors_drawn(building,one_doorway(building,template)['floors'][template]['rooms'])[at]
    return room

def issues_as_drawn(building,dwelling=None):
    """Access for every building (#10), read through its doors as drawn (as_drawn). A building
    whose bedrooms carry a unit_id keeps the dwelling and apartment rules of issues(); any
    other is one building entered from outside (ways_in).

    Live 2026-12-25: six flats, every door drawn, were told fifteen times that no
    way led to their rooms. Their walls stood at 5.6 + 3.3 and at 8.9, one float
    bit apart, so the import had left six doors on their own room alone (the 3D
    opens both walls from it)."""
    drawn=as_drawn(building)
    return _too_narrow_to_pass(drawn,issues(drawn,dwelling=dwelling) if scoped(building) else _unreached(drawn))

def _too_narrow_to_pass(drawn,found):
    """The findings, each room told of its door that is drawn but too narrow to walk through:
    asked for a way in beside a door he sees, the customer would not know what is wrong."""
    rooms={(template,r.get('id')):r for template,rows in _rooms_of(drawn,every=True) for r in rows}
    for item in found:
        room=rooms.get(tuple(item.get('room_ref') or ()))
        slit=next(((side,hi-lo) for side in OPPOSITE for lo,hi in portals(room,side) if hi-lo<PASSAGE_MIN_M-EPS),None) if room else None
        if slit and item['code']=='RESIDENTIAL_ACCESS_DISCONNECTED':
            item['message']+=' بابه على الجدار '+EDGE_AR[slit[0]]+' عرضه '+_metres(slit[1])+' م، ولا يمر شخص من أقل من ' \
                +_metres(PASSAGE_MIN_M)+' م في فحص ACS؛ وسّعه.'
    return found

# Pipes and ducts run in these; nobody walks to one or through one. An inspection hatch is
# no entrance (live 2026-12-24: a hotel's pipe shaft blocked its approval on every storey).
SHAFT_WORDS={'shaft','duct','riser','void'}

def shaft(room):
    """A room pipes run in, whatever they are called («pipe_shaft»); a lift's or a stair's is entered.
    With no role its name or id says it («منور خدمات»), and a role written in Arabic says it itself, as
    acs_core_align reads them: a washroom named after the shaft beside it («مغسلة المنور») is a room, and
    a «core» alone may hold the stair."""
    import acs_core_align as CA
    from acs_geometry_contract import role_words
    if not isinstance(room,dict):return False
    kind=CA.core_kind(room);role=str(room.get('role') or '').strip().lower()
    silent=role in CA.SILENT_ROLES
    if role.isascii() and not silent:
        return bool(role_words(room)[1]&SHAFT_WORDS) and kind not in ('stairs','lift')
    if kind!='shaft':return False
    said=role if not silent else room.get('name') if CA.named_core(room.get('name')) else room.get('id')
    words=CA._words(said)
    return 'core' not in words and (CA._word_kinds(said)[0]=='shaft' or words[0] in CA.NAMELESS or words[0].isascii())

def no_floor(room):
    """A space of an upper storey with nothing to stand on: a court and a light well are open to
    the sky (no plate is built across them, acs_compiler._plated), an atrium and a void to the
    storey below. A door onto one is a fall (acs_plot_rules.fall_findings), so none is asked for."""
    from acs_geometry_contract import role_words
    role,words=role_words(room)
    return court(room) or role in ('open_to_below','double_height') or bool(words&{'void','atrium'})

# Entered, never walked through (live re-verify 2026-12-09, N3): a house's room reached
# only through one of these is not reached on foot.
WET_PASS_ROLES={'bathroom','bath','wc','toilet','guest_wc','guest_toilet','powder','powder_room',
                'ensuite','shower','ablution'}
# Rooms that need their own way in. A suite's closet, dressing room or store entered
# through its bathroom is a sound plan (the pilot villa's «خزانة الجناح»), so only these
# are flagged behind a WC.
OWN_ENTRY_ROLES=WINDOW_REQUIRED|WINDOW_ADVISED|HABITABLE_WIDTH|{
    'guest','guest_room','study','sitting','sitting_room','family_room','lounge','prayer','prayer_room'}
# Readiness D1-31: in a flat a bedroom is no passage to another bedroom, and neither is
# the kitchen, besides the bathroom the villa rule names. Only a bedroom is told behind
# one of these two (a maid's room off the kitchen, a study inside a bedroom are sound
# plans); behind a bathroom every room of OWN_ENTRY_ROLES is told, as in a villa.
FLAT_PASS_ROLES={'kitchen','bedroom','master_bedroom'}
FLAT_BEHIND_ROLES={'bedroom','master_bedroom'}
# Rooms nobody comes home through. A flat is entered by any other room of its own, whatever it
# is called (audit of 25 December 2026: only a corridor, an entrance, a living room and a majlis
# were read as entrances, so a studio and a flat whose first room was a lobby or a family room
# were told eleven times that their rooms cannot be reached). A bedroom is the entrance of a
# studio only, where it is the one room to live in.
NO_FLAT_ENTRY_ROLES=WET_PASS_ROLES|FLAT_PASS_ROLES|{
    'kitchenette','pantry','storage','store','laundry','utility','equipment','service','closet','wardrobe','dressing',
    'dressing_room','maid_room','driver_room','terrace','balcony','roof_terrace','pool'}
FLAT_LIVING_ROLES=OWN_ENTRY_ROLES-FLAT_BEHIND_ROLES-{'kitchen','maid_room','driver_room'}
# The rooms a family goes to from inside its house: one entered from the yard alone is told (outside_only).
FAMILY_DAY_ROLES={'kitchen','dining','dining_room','living','living_room','family','family_living','family_room','bedroom','master_bedroom'}

def flat_entrance(rid,own,by_id):
    """Whether a person comes into the flat ``own`` by its room ``rid``."""
    role=lambda r:str(by_id[r].get('role') or '').lower()
    if lift_room(by_id[rid]):return False
    if role(rid) in FLAT_BEHIND_ROLES:
        return not any(role(r) in OWN_ENTRY_ROLES-{'kitchen'} for r in own-{rid})
    return role(rid) not in NO_FLAT_ENTRY_ROLES

def _wrong_entry(by_id,own,ways,walk,doors,hotel):
    """(room, message, the flat's own entrance or None) for a flat whose only ways in, ``ways``,
    are rooms nobody comes home through: told once, with the room its door belongs to.
    ``walk``: the shared rooms a person reaches."""
    role=lambda r:str(by_id[r].get('role') or '').lower()
    name=lambda r:'«'+str(by_id[r].get('name') or r)[:40]+'»'
    first=sorted(ways)[0];kind=role(first)
    beside=lambda rid:any(door_run(by_id[rid],by_id[other]) for other in walk if not lift_room(by_id[other]))
    rank=lambda rid:0 if role(rid) in CIRCULATION_ROLES else 1 if role(rid) in FLAT_LIVING_ROLES else 2
    fit=sorted((r for r in own if flat_entrance(r,own,by_id) and rank(r)<2),key=lambda r:(not beside(r),rank(r),r))
    why=('والمطبخ ليس مدخلًا لها' if kind=='kitchen' else 'ودورة المياه ليست مدخلًا لها' if kind in WET_PASS_ROLES
         else 'وغرفة النوم ليست مدخلًا لها' if kind in FLAT_BEHIND_ROLES else 'وهذا الفراغ ليس مدخلًا لها')
    fix=('أضف لها مدخلًا أو صالة تفتح على الممر المشترك.' if not fit
         else 'اجعل '+name(fit[0])+' يلامس الممر المشترك بحافة متلامسة.' if not doors
         else 'افتح بابها على الممر المشترك من '+name(fit[0])+'، بباب على الجدار المشترك بينهما.' if beside(fit[0])
         else 'بابها موضعه '+name(fit[0])+'، ولا يلامس الممر المشترك، فانقله حتى يلامسه ثم افتح الباب بينهما.')
    return first,('لا تُدخل وحدة النزيل هذه' if hotel else 'لا تُدخل هذه الشقة')+' إلا عبر '+name(first)+'، '+why+': '+fix,\
        (fit or [None])[0]

TWIN_SLACK_M=0.10   # two doors of one opening drawn up to 10 cm apart still pass (2ae75592: 5 cm)

def drawn_passage(a,b):
    """Centre of the usable overlap between the two drawn faces of a passage."""
    x,z,w,d=a['rect'];u,v,p,q=b['rect']
    if x>u+p+WALL_GAP_M or u>x+w+WALL_GAP_M or z>v+q+WALL_GAP_M or v>z+d+WALL_GAP_M:
        return None     # nowhere near each other: most pairs of a large storey
    for side,other in OPPOSITE.items():
        line,lo,hi=edge(a,side);line2,lo2,hi2=edge(b,other)
        low,high=max(lo,lo2),min(hi,hi2)
        if not one_wall(line,line2) or high-low<=EPS:continue
        aa=portals(a,side) if walled_from(a,side,b) else [(low,high)]
        bb=portals(b,other) if walled_from(b,other,a) else [(low,high)]
        for p,q in aa:
            for r,t in bb:
                overlap=min(q,t,high)-max(p,r,low)
                if overlap>=min(max(PASSAGE_MIN_M,min(q-p,t-r)-TWIN_SLACK_M)-EPS,_open_side_need(a,side,b,other)):
                    mid=max(p,r,low)+overlap/2
                    return (mid,line) if side in ('N','S') else (line,mid)
    return None

def _shared_drawn(a,b):
    """shared() with twin doors up to TWIN_SLACK_M apart, as the sheets draw them."""
    return drawn_passage(a,b) is not None

def _from_ground(rooms):
    """Whether people come into the rooms of a storey from the ground: straight from the open air or over a
    space on the ground (GROUND_WORDS), never from a balcony."""
    from acs_geometry_contract import role_words
    walked=_walked_into(rooms)
    ground={id(r) for r in rooms if id(r) in walked and role_words(r)[1]&GROUND_WORDS}
    return any(_entered(r,rooms,ground) for r in rooms if not outdoor_role(r))

CAR_ROLES={'parking','garage','carport','driveway','ramp','car_ramp'}

def _people_come_in(rooms):
    """Whether people come into the rooms of a storey from outside, and not its cars alone: neither a door for
    cars nor the door of a garage is a way in for the house."""
    walked=[dict(r,doors=[d for d in r.get('doors') or [] if not (isinstance(d,dict) and vehicle_door(d))]) for r in rooms]
    return bool({r['id'] for r in walked if not _open_ground(r) and str(r.get('role') or '').lower() not in CAR_ROLES}&ways_in(walked))

def _comes_in_over(rooms):
    """Whether people come into a storey over others once that is the storey at the street: from the ground
    (_from_ground), through a door of the house, or through the gate of its garden, terrace or balcony. Nobody comes in
    over an edge with no wall there, nor across a space with no floor. The one rule for the storey the review asks about
    (street_door_above) and for the one it counts from after the answer (entered_index)."""
    from acs_geometry_contract import role_words
    def drawn(room):
        if no_floor(room):return dict(room,walls='full',doors=[])
        return dict(room,walls='full') if _open_ground(room) and not role_words(room)[1]&GROUND_WORDS else room
    return _from_ground(rooms) or _people_come_in([drawn(r) for r in rooms])

def entered_index(building,levels,under=()):
    """The number, among the occupied ``levels``, of the storey people come into from the street. It is
    street_index while they have a way into that storey, whatever the names say. Where they have none, it is the
    lowest storey above it that has one from the ground, when that one is called the ground floor and none under it
    is, or all under it are said to be under the street: a house whose «التسوية» is stored as 0 under its «الدور
    الأرضي» was told that it has no entrance, and one over its cars to delete it (26 Dec 2026). A storey that is said
    to be under the street itself comes after the one that is not: the stray door of its bedroom is no entrance. Told
    by the review and the sheets; no storey is numbered by it. ``under``: the numbers of storeys read as if they were
    said to be under the street: where his answer would lead, before he gives it (street_door_above)."""
    street=street_index(levels)
    rows=sorted((l for l in levels if isinstance(l,dict) and type(l.get('index',0)) is int and l.get('index',0)>=street),
                key=lambda l:l.get('index',0))
    if len(rows)<2:return street
    low=lambda level:level.get('index',0) in under or says_under_street(level)
    rooms=lambda level:next((found for template,found in of.items() if template==level.get('template')),[])
    try:
        of={template:[r for r in rooms if isinstance(r.get('id'),str)] for template,rooms in _rooms_of(building)}
        if _people_come_in(rooms(rows[0])):return street
        found=[n for n,level in enumerate(rows) if n and (_comes_in_over if all(map(low,rows[:n])) else _from_ground)(rooms(level))]
    except TypeError:return street                          # doors no one can read: the plan's own check says so
    for at in [n for n in found if not low(rows[n])][:1]+found[:1]:
        if says_ground(rows[at]) and not any(map(says_ground,rows[:at])) or all(map(low,rows[:at])):
            return rows[at].get('index',0)
    return street

def under_entrance(building,levels):
    """The storeys under the one people come into (entered_index) that are no basement (street_index): those a
    house on a slope leaves under its street."""
    at,street=entered_index(building,levels),street_index(levels)
    return [l for l in levels if isinstance(l,dict) and type(l.get('index',0)) is int and street<=l.get('index',0)<at]

def street_by_word(building,levels):
    """The number of the storey people come into (entered_index) where only words put it at the street: every storey
    under it is said to be under the street, and it is not the one called the ground floor. Nothing drawn shows the
    ground there, so the review says it is an assumption (acs_plot_rules.street_door_notes). None otherwise."""
    at,under=entered_index(building,levels),under_entrance(building,levels)
    here=next((l for l in levels if isinstance(l,dict) and l.get('index',0)==at),None)
    return at if under and here and (not says_ground(here) or any(map(says_ground,under))) else None

def street_level(levels,building=None):
    """The storey street_index (entered_index, of a whole ``building``) names among the occupied ``levels``, or None."""
    at=entered_index(building,levels) if building else street_index(levels)
    return next((l for l in levels if isinstance(l,dict) and l.get('index',0)==at),None)

def driven_in(rooms):
    """A basement for cars and the plant beside them, entered by a ramp or door of its own: it is
    reached from the street, so it needs no stair."""
    roles={str(r.get('role') or '').lower() for r in rooms if not shaft(r) and not core_room(r)}
    return (bool({'parking','garage'}&roles) and bool(ways_in(rooms))
            and roles<=CAR_ROLES|YARD_SERVICE_ROLES|CIRCULATION_ROLES)

def measured(building):
    """A plan whose missing exit the warehouse check tells in its own words, to the same end."""
    from warehouse_planning import measured as told
    return told(building)

# Who the missing entrance is named to: the hall it belongs to, then a room visitors enter.
_FIRST_ROOMS=(ENTRY_ROLES,CIRCULATION_ROLES,{'living','living_room','family','family_living','majlis','reception','waiting',
                                             'showroom','shop','retail','sales','office','prayer_hall','dining'})

def _welcome(room):
    """How far a room is from the one a visitor is let into: (private, how late in _FIRST_ROOMS)."""
    role=str(room.get('role') or '').lower()
    return (shaft(room) or core_room(room) or role in WET_PASS_ROLES|SLEEPING|{'kitchen'},
            next((n for n,roles in enumerate(_FIRST_ROOMS) if role in roles),len(_FIRST_ROOMS)))

def _narrow_way(rooms):
    """(room, metres) of the street door a person cannot walk through because it is narrower than
    PASSAGE_MIN_M, or None. A hatch of a bathroom, a kitchen or a stair is no street door."""
    outside=_walked_into(rooms)
    found=[(room,door) for room in rooms if not _welcome(room)[0] for door in outside_doors(room,rooms,outside,True)]
    if not found:return None
    room,door=min(found,key=lambda f:_welcome(f[0]))
    lo,hi=portals({'rect':room['rect'],'doors':[door]},door['edge'])[0]
    return room,hi-lo

def street_door_above(building):
    """(index, room, side) of the door that may be the entrance of a house on a slope: the storey
    people come into (entered_index) has its doors and none to the outside, and the lowest storey above it
    with a door to the outside has one in a room a visitor is let into. Which of the two meets the
    street is the customer's to say (no_entrance asks), so until then no door of that storey is
    called a fall (acs_plot_rules.falls). None otherwise: also where people would not come in by that very
    door once the storeys under it are said to be under the street (the gate of a garden no door opens onto).
    He is asked only what his answer settles, and never again once he has said it."""
    levels=[l for l in building.get('levels') or [] if isinstance(l,dict) and l.get('kind')!='roof']
    street,storeys=street_level(levels,building),dict(_rooms_of(building))
    rooms=[r for r in storeys.get(street.get('template') if street else None,[]) if isinstance(r.get('id'),str)]
    indoor={r['id'] for r in rooms if not _open_ground(r)}
    if not any(r.get('doors') for r in rooms) or not indoor or indoor&ways_in(rooms) or measured(building):return None
    from acs_plot_rules import upper_doors
    found=[(min(void),room,side,door,template) for template,_,door,void,_,(room,side,well) in upper_doors(building) if void and well is None]
    airy={id(f[3]) for f in found}
    def counts(at,room,side,door,template):         # with that door alone onto the air
        alone=[dict(r,doors=[d for d in r.get('doors') or [] if d is door or id(d) not in airy]) for r in storeys[template] if isinstance(r.get('id'),str)]
        return _comes_in_over(alone) and entered_index(building,levels,range(street.get('index',0),at))==at
    found=sorted((f for f in found if (not _welcome(f[1])[0] or stair_room(f[1]))
           and any(hi-lo>=PASSAGE_MIN_M-EPS for lo,hi in portals({'rect':f[1]['rect'],'doors':[f[3]]},f[3]['edge']))),
                 key=lambda f:(f[0],_welcome(f[1])))
    return next((f[:3] for f in found if counts(*f)),None)

def street_question(building):
    """(street_door_above's row, the numbers of the storeys that are then under the street, the customer's answer in his
    own words) of the question no_entrance asks, or None where nothing is asked. The words are what he may write, and
    what the button under the note writes for him (acs_plot_rules.take_street_answer)."""
    above=street_door_above(building) if building is not None and street_storey(building) is not None else None
    if not above:return None
    from acs_storey_names import floor_name
    levels=[l for l in building['levels'] if isinstance(l,dict) and l.get('kind')!='roof' and type(l.get('index',0)) is int]
    street=street_index(levels)
    under=sorted({l.get('index',0) for l in levels if street<=l.get('index',0)<above[0]})
    up=floor_name(above[0],building);low=floor_name(under[0],building) if len(under)==1 else 'ما تحت '+up
    return above,under,low+' تحت مستوى الشارع، والمدخل من '+up

# A house on a slope has a street at two of its storeys, and only the plan or the customer can say so.
# A customer's words never open an upper door, and none is read for one: they turn the review's question about an
# entrance of the storey's own into a stated assumption (acs_plot_rules._upper_voids).
_ENTRANCE_ROOM={'entrance','entry','women_entrance'}
UPPER_HALLS=CIRCULATION_ROLES|ENTRANCE_ROLES
# The letters are acs_storey_names._plain's: «على» is «علي», «منحدرة» is «منحدره».
_WHICH=r'(?:خلفي|امامي|جانبي|ثاني|علوي|اعلي|فوقي)'
_STREET=r'(?:علي\s+|من\s+|ب)(?:(?:ال)?(?:مستوي|منسوب)\s+)?(?:ال)?شارع(?!\w)'
_LEVEL_STREET=r'(?:علي\s+|ب)(?:ال)?(?:مستوي|منسوب)\s+(?:ال)?شارع(?!\w)'
_FIRST=r'(?:ال)?(?:دور|طابق)\s+(?:ال)?(?:اول|علوي)'
_IS=r'\s*[(«-]?\s*(?:(?:هو|يقع|يكون|يصير|يفتح|ايضا|كذلك)\s+){0,2}'
_CLAUSE=r'(?:(?:^|[\n.,،؛;:(«"!؟?-]\s*|(?<!\w)(?:ان|لان|اجعل|خل|خلي|يكون|و)\s+)و?|(?<=\s)و)'

# The words a brief tells a slope by, in the letters of _plain; the ramp a person or a car goes up is «منحدر» too.
_LAND=r'(?:(?:ال)?(?:ارض|قطعه|موقع)|(?<!دور )(?<!طابق )(?<!ملحق )(?:ارضي|ارضنا|قطعتي|قطعتنا|موقعنا))'
_LAND_IS=(r'(?:\s+(?:الارض|المشروع|البناء|البيت|الفيلا|السكن|المبني|في|فيها|فيه|بها|لها|ذات|ذو|كبيره|سكنيه|شديده?|قويه?|حاده?|'
          r'خفيفه?|بسيطه?|متوسطه?)){0,3}')
_RAMP=r'(?!\s+(?:ل?ل?سيارات|لل?معاق|لذوي|ل?ل?مواقف|لل?مشاه|لل?عرب|لل?كراسي|لل?تحميل))'
_LEVELS=r'(?:ال)?(?:منسوب|مناسيب|مستوي|مستويات|ارتفاع|ارتفاعات)'
_SLOPES=(r'(?:منحدره?'+_RAMP+r'|ما[يئ]له?|نازله|ميول|ميل|ميلان|انحدار|جبليه?|مناسيب|(?:فرق|اختلاف|تفاوت)\s+(?:في\s+|ب)?'+_LEVELS
         +r'|(?:غير|مو|مش)\s+مستويه?)')
_WHICH_STREET=r'(?:ال)?(?:خلفي|امامي|جانبي|ثاني|اول|رئيسي|فرعي|شمالي|جنوبي|شرقي|غربي)'
_HIGHER=r'(?:اعلي|ارفع|اخفض|اوطي|انزل|اوطا|مرتفع)'
_STREETS=r'(?:ال)?شارعين(?:\s+|\s*[،,:]\s*)'

@lru_cache(maxsize=1)
def _uphill():
    """A slope, or a street above another, as a brief tells it («أرض شديدة الانحدار»، «الأرض فيها ميول»، «شارع علوي»،
    «على شارعين الأمامي أعلى من الخلفي»، «الدور الأول على الشارع الخلفي»). Two streets alone tell of none, and a wall
    or a room's level is no land's; nor is a room of the first storey that looks onto the street."""
    from acs_brief_check import UNSUPPORTED_WORDS
    slope=next(w for w in UNSUPPORTED_WORDS if w['key']=='site_slope')
    return re.compile(r'(?<!\w)(?:و|ف)?(?:ب|لل|ل)?(?:(?:ال)?(?:'+slope['ar']+r')'+_RAMP+r'|'
        +_LAND+_LAND_IS+r'\s+(?:ب?ال|ب)?'+_SLOPES+r'|(?:ميول|ميل|ميلان)\s+(?:في\s+)?(?:ال)?(?:ارض|موقع)|(?:علي\s+)?سفح|'
        r'(?:(?:علي|من|ب)\s*)?(?:ال)?شارع\s+(?:ال)?(?:علوي|اعلي|فوقي)|'
        +_STREETS+r'(?:(?:ب|علي\s+)(?:منسوبين|مستويين|ارتفاعين)|(?:مختلفين|غير\s+متساويين)\s+(?:في\s+|ب)'+_LEVELS+'|'
        r'(?:و?بينهما?\s+(?:فرق|فارق)|بفارق|بفرق)\s+(?:[^\s.،,؛;:!؟?]+\s+)?(?:دور|طابق|مترين|متر|م|امتار|'+_LEVELS+r')(?!\s+(?:في\s+|ب)?(?:ال)?عرض)|'
        r'(?:'+_WHICH_STREET+r'|واحد|احدهما?)\s+(?:منهما?\s+)?'+_HIGHER+r')|'
        r'(?<!سور )(?<!علي )(?:ال)?شارع\s+'+_WHICH_STREET+r'\s+(?:'+_HIGHER+r'(?=\s+(?:من|عن|ب)|\s*(?:[^\w\s]|$))|(?:علي\s+|ب)(?:ال)?(?:مستوي|منسوب)\s+'+_FIRST+r')|'
        r'(?:فرق|فارق|اختلاف|تفاوت)\s+'+_LEVELS+r'\s+(?:بين\s+)?(?:ال)?شارعين)(?!\w)|'
        +_CLAUSE+_FIRST+_IS+_STREET+r'\s+(?:ال)?'+_WHICH+r'(?!\w)|(?<!\w)(?:و|ف)?'+_FIRST+_IS+_LEVEL_STREET+'|'
        r'(?<![\w-])(?:'+slope['en']+r'|hillside|(?:upper|higher)\s+(?:street|road))(?![\w-])')

# «مدخل علوي»، «مدخل الدور الأول من الشارع الخلفي»، «الدور الأول له مدخل من الشارع»: not one reached by a stair outside.
_UPPER_ENTRANCE=re.compile(r'(?<!\w)(?:و|ف)?(?:ال)?مدخل\s+(?:(?:ال)?علوي(?!\w)|(?:لل|ل)?'+_FIRST+r'\s+'+_STREET+')(?![^.،,؛\n]*درج)|'
                           r'(?<!\w)(?:و|ف)?'+_FIRST+r'\s+(?:(?:له|فيه)\s+مدخل|مدخله|بابه)\s+'+_STREET+r'(?![^.،,؛\n]*درج)')

def _in_brief(pattern,brief):
    """Whether the customer's words (dwelling_context's when None) hold ``pattern`` and do not rule it out."""
    from acs_storey_names import _plain
    if brief is None:brief=(_dwelling_brief.get() or ('',))[0]
    return isinstance(brief,str) and _said(pattern,_plain(brief))

def upper_entrance_told(brief=None):
    """Whether the brief asks for an entrance of the upper storey («مدخل علوي من الشارع الخلفي»)."""
    return _in_brief(_UPPER_ENTRANCE,brief)

def upper_street_told(brief=None):
    """Whether the brief tells of a slope, of an upper street or of an upper entrance."""
    return upper_entrance_told(brief) or _in_brief(_uphill(),brief)

_ON_STREET=re.compile(r'(?<![^\s(«-])(?<!مطل )(?<!يطل )(?<!اطلاله )(?:'+_STREET+r'|(?<=دور )(?:ال)?شارع(?!\w))')

def on_a_street(level):
    """Whether a storey's own name puts it on a street: «الدور العلوي (على الشارع الأمامي)»."""
    from acs_storey_names import _plain
    name=_plain(level.get('name'))
    return _said(_ON_STREET,name) or _said(_uphill(),name)

def _named_entrance(room):
    from acs_storey_names import _plain
    return bool(re.match(r'(?:(?:بهو|ردهه|صاله)\s+)?(?:ال)?مدخل(?!\w)',_plain(room.get('name')).strip()))

def upper_hall(room):
    """A hall, a corridor or an entrance of an upper storey, whoever's it is."""
    return str(room.get('role') or '').lower() in UPPER_HALLS or _named_entrance(room)

# A door upstairs stands in the place of the one below it no further than this along the wall.
SAME_DOOR_M=1.0

def street_entrance_again(building,room,door):
    """Whether an upper room and its outside door are the street storey's drawn again: the same name as it is written,
    and the door on the same side, in the same place."""
    from acs_storey_names import _plain,said_name
    def place(r,d):
        lo,hi=portals({'rect':r['rect'],'doors':[d]},d['edge'])[0]
        return d['edge'],(lo+hi)/2
    name=lambda r:' '.join(_plain(said_name(r)).split())
    street=(street_level([l for l in building.get('levels') or [] if isinstance(l,dict) and l.get('kind')!='roof'],building) or {}).get('template')
    below=next((rows for t,rows in _rooms_of(building) if t==street),[])
    side,at=place(room,door)
    return any(name(r)==name(room) and any(s==side and abs(a-at)<=SAME_DOOR_M+EPS for s,a in (place(r,d) for d in outside_doors(r,below)))
               for r in below)

def own_upper_entrance(building,template,room,door,brief=None):
    """Whether ``door``, of a room of the first storey above the street's, is that storey's own way in. It is where the
    room is an entrance by its role or its name, but for two. The street storey's entrance drawn again
    (street_entrance_again). And the inner hall of a flat, among two lived-in homes or more, which is entered from the
    common landing; a house of a pair has a stair of its own."""
    if str(room.get('role') or '').lower() not in _ENTRANCE_ROOM and not _named_entrance(room):return False
    if street_entrance_again(building,room,door):return False
    storeys=list(_rooms_of(building))
    unit=room.get('unit_id')
    return (not unit or len(lived_in(r for _,rows in storeys for r in rows))<2 or dwelling_kind(building,brief)==SINGLE_DWELLING
            or any(r.get('unit_id')==unit and stair_room(r) and _climbs(building,template,r) for t,rows in storeys if t==template for r in rows))

def no_entrance(template,index,rooms,building=None):
    """NO_EXTERIOR_DOOR: nobody can come into the building. It names the room the door belongs to
    and the outside wall that takes it or, where there is a street door too narrow for a person,
    that door, or, where the doors open onto a garage or a space walled all round, the wall of
    that space that takes a gate. A house on a slope whose door is upstairs is asked which storey
    meets the street (street_question): the note is marked ``asks`` and carries the ``answer`` the button under
    it sends (acs_plot_rules.fall_findings); for upper floors handed in alone it names the storey the
    file lacks. Told once, for a building of any type."""
    from acs_storey_names import floor_name,said_name
    name=lambda room:'«'+said_name(room)[:60]+'»'
    storey=floor_name(index,building)
    fits=lambda room:(best:=entrance_wall(room,rooms)) is not None and best[2]-best[1]>=ENTRANCE_RUN_M-EPS
    indoor=[r for r in rooms if not _open_ground(r)] or rooms
    def rank(room):
        run=entrance_wall(room,rooms);private,first=_welcome(room)
        return (not fits(room),private,first,-round(run[2]-run[1],2) if run else 0)
    room=min(indoor,key=rank);best=entrance_wall(room,rooms)
    add='أضف باب المدخل'+(
        ' في جدار '+name(room)+' '+EDGE_AR[best[0]]+'، فهو خارجي بطول '+_metres(best[2]-best[1])+' م،' if fits(room)
        else ': لا جدار خارجي فيه يتسع لباب ('+_metres(ENTRANCE_RUN_M)+' م)، فانقل '+name(room)+' إلى واجهة المبنى وافتح بابه عليها')
    why,fix='لا يوجد في '+storey+' أي باب يفتح إلى الخارج، فلا مدخل للمبنى.',add
    slit,shut=_narrow_way(rooms),next((r for r,side in shut_yards(rooms) if side),None)
    if slit:
        room,what=slit[0],'بوابة ' if _open_ground(slit[0]) else 'باب '
        why='لا يُدخل إلى المبنى من الخارج: '+what+name(room)+' الخارجي'+('ة' if _open_ground(room) else '')+' في '+storey \
            +' عرض'+('ها ' if _open_ground(room) else 'ه ')+_metres(slit[1])+' م، ولا يمر شخص من أقل من '+_metres(PASSAGE_MIN_M)+' م في فحص ACS.'
        fix='وسّع '+what+name(room)+' إلى '+_metres(PASSAGE_MIN_M)+' م أو أكثر'
    elif shut is not None:
        room,gate=shut,EDGE_AR[entrance_wall(shut,rooms)[0]]+' الخارجي، أو '
        why='لا يُدخل إلى المبنى من الخارج: أبواب '+storey+' تفتح على '+name(shut)+'، و'
        if _open_ground(shut):
            why+='هذه المساحة يحيط بها الجدار من كل جهة.'
            fix='افتح بوابة في جدارها '+gate+'أضف باب المدخل على جدار خارجي للمبنى'
        else:
            why+='هو مغلق من الخارج بلا بوابة.'
            fix='افتح بوابة في جداره '+gate+add
    # Upper floors handed in alone: nobody is asked to open a door to the street upstairs.
    alone=building is not None and street_storey(building) is None
    ground='ضف مخطط الدور الأرضي بباب مدخله ودرجه'
    asked=street_question(building) if not alone else None
    answer={}
    if alone and over_another(street_level([l for l in building.get('levels') or [] if isinstance(l,dict) and l.get('kind')!='roof']) or {}):
        why='أدنى دور في المخطط هو '+storey+'، والدور الأرضي غير موجود فيه، فلا يُعرف من أين يُدخل إلى المبنى ويُخرج منه.'
        fix='أ'+ground
    elif alone:
        fix+=' قبل الاعتماد. وإن كان '+storey+' دورًا علويًا، فأ'+ground
    elif asked:
        above,_,words=asked
        up=floor_name(above[0],building)
        answer={'asks':True,'answer':{'question':'street_storey','level_index':above[0],'words':words,'short':[],
                                      'label':up+' هو الذي على مستوى الشارع','change':'في '+storey+': '+fix.rstrip('،')+'.'}}
        # A storey may have any name of its own («التسوية»، «مواقف السيارات»): «من» fits them all.
        why='لا يُدخل إلى '+storey+' من الخارج، وفي '+up+' باب خارجي في جدار '+name(above[1])+' '+EDGE_AR[above[2]] \
            +'. أي الدورين على مستوى الشارع؟ إن كان المدخل من '+up+' فاضغط زر جوابك تحت هذه الملاحظة في المراجعة، بلا تكلفة، ' \
            'أو اكتب في تعديل مكتوب: «'+words+'». وإن كان من '+storey
        fix='ف'+fix
    return {'code':'NO_EXTERIOR_DOOR','room_ref':[template,room['id']],'severity':'error','no_way_in':True,**answer,
            'message':why+' '+fix+' قبل الاعتماد.'}

def _yard(room):
    """A space outside, or a car park with walls: one whose outside wall takes a gate."""
    from acs_geometry_contract import role_words
    return _open_ground(room) or enclosed(room) and bool(role_words(room)[1]&{'garage','parking','carport'})

def shut_yards(rooms):
    """[(space, side)] of one storey: the yards and car parks the doors of its rooms open onto and nobody
    walks out of, with a wall all round and no gate. ``side`` is the outside wall that takes a gate, None
    where there is none. A yard under the sky first."""
    outside,out=_walked_into(rooms),[]
    indoor=[r for r in rooms if not _open_ground(r)] or rooms
    for room in rooms:
        if (not _yard(room) or _entered(room,rooms,outside) or not any(o is not room and _drawn_link(room,o) for o in indoor)):continue
        best=entrance_wall(room,rooms)
        out.append((room,best[0] if best and best[2]-best[1]>=ENTRANCE_RUN_M-EPS else None))
    return sorted(out,key=lambda found:not _open_ground(found[0]))

def shut_out(building):
    """Advice, never a stop: a garden, a terrace or a pool of the street storey with a wall all round
    it, no gate and no door from the building. The house beside it is sound."""
    levels=[l for l in building.get('levels') or [] if isinstance(l,dict) and l.get('kind')!='roof']
    street=street_level(levels,building)
    if street is None:return []
    from acs_storey_names import floor_name,said_name
    rooms=next((rooms for template,rooms in _rooms_of(building) if template==street.get('template')),[])
    rooms=[r for r in rooms if isinstance(r.get('id'),str)]
    outside=_walked_into(rooms);out=[]
    for room in rooms:
        if (not outdoor_role(room) or id(room) in outside or court(room)
                or any(o is not room and _drawn_link(room,o) for o in rooms)):continue
        best=entrance_wall(room,rooms)
        gate='افتح بوابة في جدارها '+EDGE_AR[best[0]]+'، أو بابًا إليها' if best and best[2]-best[1]>=ENTRANCE_RUN_M-EPS else 'افتح بابًا إليها'
        out.append({'code':'RESIDENTIAL_ACCESS_DISCONNECTED','room_ref':[street['template'],room['id']],'severity':'advisory',
                    'message':'لا باب ولا بوابة إلى «'+said_name(room)[:60]+'» في '+floor_name(street.get('index',0),building)
                              +'، وهذه المساحة يحيط بها الجدار من كل جهة. '+gate+' من غرفة تلاصقها.'})
    return out[:16]

def outside_only(building):
    """Advice: a room of the family's day drawn against the house, with a door to the outside and none to the
    house, so whoever wants the kitchen goes out into the yard. It is reached, and may be meant so."""
    from acs_storey_names import floor_name,said_name
    if not residential(building) or dwelling_kind(building)!=SINGLE_DWELLING:return []
    street=street_level([l for l in building.get('levels') or [] if isinstance(l,dict) and l.get('kind')!='roof']) or {}
    rooms=next((rows for template,rows in _rooms_of(building) if template==street.get('template')),[])
    by_id={r['id']:r for r in rooms if isinstance(r.get('id'),str) and not shaft(r) and not court(r)};graph=defaultdict(set)
    for a in by_id:
        for b in by_id:
            if a<b and _shared_drawn(by_id[a],by_id[b]):graph[a].add(b);graph[b].add(a)
    way=ways_in(rooms)&set(by_id)
    house=reachable({r for r in way if by_id[r].get('role') in ENTRANCE_ROLES-{'women_entrance'}},set(by_id),graph)
    alone=by_own_door(by_id,way-house,set(by_id),graph) if house else set()
    out,told=[],set()
    for rid in sorted(alone):
        if rid in told or outdoor_role(by_id[rid]):continue
        part=reachable({rid},alone,graph);told|=part
        beside=max(((high-low,a,b) for a in part for b in house if not outdoor_role(by_id[b]) and not core_room(by_id[b])
                    and str(by_id[a].get('role') or '').lower() in FAMILY_DAY_ROLES
                    for _,low,high in door_run(by_id[a],by_id[b])),default=None)
        if beside is None or beside[0]<ENTRANCE_RUN_M-EPS:continue
        out.append({'code':'RESIDENTIAL_ACCESS_DISCONNECTED','room_ref':[street['template'],beside[1]],'severity':'advisory',
                    'message':'لا يُدخل إلى «'+said_name(by_id[beside[1]])[:60]+'» في '+floor_name(street.get('index',0),building)
                              +' إلا من خارج البيت: لا باب بينه وبين «'+said_name(by_id[beside[2]])[:60]+'» الملاصق له. '
                              'إن لم تقصد ذلك فافتح بينهما بابًا على الجدار المشترك.'})
    return out[:16]

def _unreached(building):
    """Rooms of one building not reached through its doors: on the storey entered from the street
    from its ways in (ways_in), on the others from their stairs or lift (a basement also from a
    ramp or door of its own). A building with no way in at all is told that once (no_entrance).
    In a home a room is not reached through a bathroom either (_not_a_passage)."""
    out=[]
    levels=[l for l in building.get('levels') or [] if isinstance(l,dict) and l.get('kind')!='roof']
    if not levels:return out
    ground=entered_index(building,levels)
    home=residential(building)
    for template,rooms in _rooms_of(building):
        at_ground=any(l.get('index',0)==ground and l.get('template')==template for l in levels)
        below=all(l.get('index',0)<ground for l in levels if l.get('template')==template)
        rooms=[r for r in rooms if isinstance(r.get('id'),str)]
        if not rooms:continue
        graph=defaultdict(set)
        for i,a in enumerate(rooms):
            for b in rooms[i+1:]:
                if _shared_drawn(a,b):graph[a['id']].add(b['id']);graph[b['id']].add(a['id'])
        if at_ground:
            roots=ways_in(rooms)
            indoor={r['id'] for r in rooms if not _open_ground(r)}
            if indoor and not indoor&roots:
                if not measured(building):
                    # Told once and alone: where the walk starts is not known yet.
                    return [no_entrance(template,ground,rooms,building)]
                roots|={r['id'] for r in rooms if r.get('docks')} or indoor-{r['id'] for r in rooms if enclosed(r)}
            if industrial(building):
                # A zone with no walls stands on the hall's open floor: from any side that no room stands
                # before, a person walks into it, as through a door onto that same floor.
                held=[o for o in rooms if not _open_ground(o)]
                roots|={r['id'] for r in held if not enclosed(r)
                        and any(b-a>=PASSAGE_MIN_M-EPS for side in OPPOSITE for a,b in exterior_runs(r,held,side,True))}
            # No way in and nowhere to walk from: the warehouse check has told it, once (measured).
            if indoor and not roots:continue
        else:
            roots={r['id'] for r in rooms if core_room(r)}|(ways_in(rooms) if below else set())
        # As in the apartment walk, a court or light well is open to
        # the sky, not an occupied room needing an entrance. There is
        # no slab across it upstairs, even if its edges have doors.
        courts={r['id'] for r in rooms if court(r) or (not at_ground and no_floor(r))}
        shafts={r['id'] for r in rooms if shaft(r)}
        walkable={r['id'] for r in rooms}-shafts
        reached=reachable(roots,walkable if at_ground else walkable-courts,graph)
        for room in rooms:
            if (room['id'] in courts|shafts or room['id'] in reached or not enclosed(room)
                    or at_ground and (open_air(room,rooms) or outdoor_role(room))):continue
            out.append({'code':'RESIDENTIAL_ACCESS_DISCONNECTED','room_ref':[template,room['id']],'severity':'error',
                        'message':'['+template+'/'+room['id']+'] '+('اربط هذا الفراغ بمدخل المبنى أو بباب خارجي'
                        if at_ground else 'اربط هذا الفراغ بدرج هذا الدور أو مصعده')+' عبر أبواب الفراغات وممراته.'})
        if home:
            def issue(rid,text,template=template):
                out.append({'code':'RESIDENTIAL_ACCESS_DISCONNECTED','room_ref':[template,rid],'severity':'error',
                            'message':'['+template+'/'+rid+'] '+text})
                return out[-1]
            by_id={r['id']:r for r in rooms}
            _not_a_passage(by_id,graph,roots,(walkable if at_ground else walkable-courts),True,
                           lambda rid:not enclosed(by_id[rid]) or (at_ground and open_air(by_id[rid],rooms)),
                           issue,'المدخل' if at_ground else 'الدرج')
    return out[:128]

def _metres(value):
    return ('%.2f'%value).rstrip('0').rstrip('.')

def review_only(item):
    """A finding the generator keeps for the review (never a failed job): a room reached
    only through the lift (A-104), only through a bathroom (N3), or, in a flat, a bedroom
    reached only through the kitchen or another bedroom (D1-31)."""
    return bool(item.get('via_lift') or item.get('via_wet') or item.get('via_room'))

def _not_a_passage(by_id,graph,roots,area,doors,outside,issue,start,flat=False):
    """Rooms of ``area`` reached from ``roots`` only through a room that is entered, never
    walked through: a bathroom (live re-verify 2026-12-09, N3: the villa's kitchen touched
    the house only at the guest WC, so the layout passed, and the openings gave it its one
    door into the driver's room); in a flat (``flat``) also a bedroom reached only through
    the kitchen or another bedroom (readiness D1-31). Said once, at the first room behind;
    the rooms beyond it are not listed again. ``start`` names where the walk starts."""
    role=lambda rid:str(by_id[rid].get('role') or '').lower()
    wet={rid for rid in area if role(rid) in WET_PASS_ROLES}
    through=wet|({rid for rid in area if role(rid) in FLAT_PASS_ROLES} if flat else set())
    if not through or not roots:return
    access=reachable(roots,area,graph)
    def walk(passes):
        dry=reachable(roots,area-passes,graph)
        return dry,dry|{rid for rid in passes if graph[rid]&dry}
    dry,entered=walk(wet)
    # A second kitchen off the first, a study inside a bedroom stay sound: only a bedroom
    # is read through the kitchen and the bedrooms.
    dry_all,entered_all=walk(through) if flat else (dry,entered)
    for rid in sorted(access-entered_all):
        if role(rid) not in OWN_ENTRY_ROLES or outside(rid):continue
        bedroom=role(rid) in FLAT_BEHIND_ROLES
        if rid not in entered:
            via=sorted(graph[rid]&wet&entered)
        elif bedroom:
            via=sorted(graph[rid]&through&entered_all,key=lambda v:(role(v)!='kitchen',v in wet,v))
        else:continue
        if not via:continue
        first=via[0];kind=role(first)
        wet_first=kind in WET_PASS_ROLES
        # A flat's bedroom opens onto a corridor or living room, not the kitchen or a bedroom.
        touching=any(door_run(by_id[rid],by_id[other]) for other in (dry_all if bedroom else dry)
                     if not core_room(by_id[other]))
        what='«'+str(by_id[rid].get('name') or rid)[:40]+'»'
        why=('ودورة المياه ليست ممرًا' if wet_first else 'والمطبخ ليس ممرًا إلى غرفة نوم' if kind=='kitchen'
             else 'وغرفة النوم ليست ممرًا إلى غرفة نوم أخرى')
        item=issue(rid,what+' لا يُوصل إليه من '+start+' إلا عبر «'
                   +str(by_id[first].get('name') or first)[:40]+'»، '+why+': '
                   +('اجعله يلامس ممرًا أو صالة أو بهوًا بحافة متلامسة.' if not doors
                     else 'افتح بابه على الممر أو الصالة التي يلامسها، بباب على الجدار المشترك بينهما.' if touching
                     else 'لا يلامس ممرًا أو صالة، فانقله حتى يلامس أحدها ثم افتحه عليه بباب.'))
        # Kept for the review like via_lift (never a failed job); the review blocks it.
        item['via_wet' if wet_first else 'via_room']=True
        item['through']=first
        if flat:item['in_flat']=True   # D1-31: the generator's doorway steps leave it to the review

def reachable(roots,allowed,graph):
    seen=set(roots)&allowed;pending=list(seen)
    while pending:
        for item in graph[pending.pop()]:
            if item in allowed and item not in seen:seen.add(item);pending.append(item)
    return seen

def _hotel_wording(building):
    """Some hotels use bedroom + unit_id, so the apartment walk also runs on them.
    Keep that walk and its blockers. Name the guest unit correctly in the guidance."""
    meta = building.get('meta')
    declared = meta.get('type') if isinstance(meta, dict) else None
    label = declared.strip().lower() if isinstance(declared, str) else ''
    if label in P.PROGRAMS:
        return P.treated_as(label) == 'hotel'
    brief = _dwelling_brief.get()
    if not label and brief and isinstance(brief[0], str):
        label = brief[0]
    return bool(label) and P.detect_type(label) == 'hotel'


def _climbs(building,template,room):
    """Whether the stair ``room`` of an upper storey or a basement goes on, for every storey drawn by ``template``, as
    the same home's stair on the storey next to it on the way to the street: one stair is one core (acs_core_align)."""
    from acs_core_align import joined
    levels=sorted((l for l in building['levels'] if l.get('kind')!='roof'),key=lambda l:l['index'])
    ground,stairs=street_index(levels),joined(building,template,room)
    for at,level in enumerate(levels):
        if level['template']!=template:continue
        if level['index']==ground:return False
        beside=at-1 if level['index']>ground else at+1
        below=stairs.get(levels[beside]['template']) if 0<=beside<len(levels) else None
        if below is None or below.get('unit_id')!=room.get('unit_id'):return False
    return True

def issues(building,doors=True,dwelling=None,every=False):
    """Rooms not reached from the entrance (or a storey's stair). ``every``: any
    building, not only one whose bedrooms carry a unit_id (#10)."""
    if not every and not scoped(building):return []
    kind=dwelling or dwelling_kind(building)
    single=kind==SINGLE_DWELLING
    # One home drawn alone: what his words name beside it (a neighbour's building of flats, a later flat)
    # never leaves its own entrance unchecked.
    house=dwelling is None and one_house_drawn(building)
    if house and not single or single and dwelling is None and dwelling_kind(building,by_type=False)!=SINGLE_DWELLING:
        # What stands by the rules of flats is not refused by a house's, but for its way in.
        found=issues(building,doors,APARTMENTS,every)
        if not found:
            # Entered by its living room or majlis, as a flat may be (FLAT_LIVING_ROLES): it has a way in. The
            # door of a kitchen, a washroom or a driver's room is none.
            entered=lambda rooms:any(str(r.get('role') or '').lower() in CIRCULATION_ROLES|FLAT_LIVING_ROLES
                                     for r in rooms if r['id'] in ways_in(rooms))
            return [i for i in issues(building,doors,SINGLE_DWELLING,every) if i.get('no_way_in')
                    and not entered(building['floors'][i['room_ref'][0]]['rooms'])] if house else []
        if not single:return found
    hotel=not single and _hotel_wording(building)
    out=[]
    # A declared roof deck is unoccupied; this check proves apartment/common
    # circulation only, not roof access. Keep checking templates also used by
    # any occupied instance. Names and room IDs never grant this exemption.
    levels=building['levels']
    occupied_levels=[l for l in levels if l.get('kind')!='roof']
    ground=entered_index(building,occupied_levels)
    occupied_templates={l['template'] for l in occupied_levels}
    roof_only_templates={l['template'] for l in levels if l.get('kind')=='roof'}-occupied_templates
    for template,floor in building['floors'].items():
        if template in roof_only_templates:continue
        rooms=floor['rooms'];by_id={r['id']:r for r in rooms};graph=defaultdict(set)
        def issue(rid,text):
            out.append({'code':'RESIDENTIAL_ACCESS_DISCONNECTED','room_ref':[template,rid],
                        'message':'['+template+'/'+rid+'] '+text,'severity':'error'})
            return out[-1]
        for i,a in enumerate(rooms):
            for b in rooms[i+1:]:
                if shared(a,b,doors):graph[a['id']].add(b['id']);graph[b['id']].add(a['id'])
        # One dwelling owns every room; apartments share only unit-less rooms. A court
        # or light well open to the sky is walked to by no one (live 2026-12-07: the
        # light well both flats' kitchens open onto was asked for a path to the stair).
        at_ground=any(l['index']==ground and l['template']==template for l in occupied_levels)
        common=({r['id'] for r in rooms} if single else {r['id'] for r in rooms if not r.get('unit_id')}) \
            -{r['id'] for r in rooms if court(r) or shaft(r) or (not at_ground and no_floor(r))}
        # A women's entrance is one more way into a home that has its own: it never stands for that one.
        declared={r['id'] for r in rooms if r['id'] in common and (
            r.get('role') in ENTRANCE_ROLES-{'women_entrance'} if at_ground else stair_room(r))}
        if at_ground and not declared and not single and ground!=street_index(occupied_levels):
            # A storey over others that the street meets: its common hall is its entrance, whatever it is
            # called, or every room of the storey would be told that no way leads to it.
            declared={rid for rid in common if str(by_id[rid].get('role') or '').lower() in CIRCULATION_ROLES}
        roots,way=declared,set()
        below=all(l['index']<ground for l in occupied_levels if l['template']==template)
        if doors and not declared and below:
            roots=ways_in(rooms)        # a car basement without a stair is entered by its ramp
        if doors and at_ground:
            # A declared entrance is entered from outside (ways_in, the one rule).
            way=ways_in(rooms)
            roots=declared&way
            if declared and not roots:
                # No declared entrance opens outside. Said once, at the room the door belongs
                # to, with the wall that takes it (live job 43d8751b: the lobby's street door
                # was drawn on its wall to the stair, and all 23 rooms of the storey got a note
                # that named no door). The walk then starts at the declared entrance, so what
                # follows lists only the rooms still cut off once that door is drawn.
                def fits(rid):
                    best=entrance_wall(by_id[rid],rooms)
                    return best is not None and best[2]-best[1]>=ENTRANCE_RUN_M-EPS
                rid=sorted(declared,key=lambda r:(not fits(r),by_id[r].get('role')!='entrance',r))[0]
                best=entrance_wall(by_id[rid],rooms)
                if _narrow_way(rooms) or street_door_above(building):
                    out.append(no_entrance(template,ground,rooms,building))
                elif hotel:
                    issue(rid,'تعذّر التحقق من مدخل الفندق. حدّد المدخل الفعلي في المخطط وتأكد من أن بابه يفتح بكامل عرضه على الخارج.')
                elif ground!=street_index(occupied_levels):
                    # The storey he said meets the street: what it still lacks is told, and nothing is asked again.
                    from acs_storey_names import floor_name
                    issue(rid,'لا يُدخل إلى «'+said_name(by_id[rid])[:60]+'» في '+floor_name(ground,building)+' من الشارع، وهو مدخل المبنى. '
                          +('أضف له بابًا في جداره '+EDGE_AR[best[0]]+'، فهو خارجي بطول '+_metres(best[2]-best[1])+' م.' if fits(rid)
                            else 'لا جدار خارجي له يتسع لباب ('+_metres(ENTRANCE_RUN_M)+' م)، فانقله إلى واجهة المبنى وافتح بابه عليها.'))
                else:
                    issue(rid,'لا باب لهذا المدخل على الخارج: باب الدخول الرئيسي يجب أن يقع كله على جدار خارجي لا يلامسه فراغ آخر.'
                          +('' if not enclosed(by_id[rid])
                            else ' جداره '+EDGE_AR[best[0]]+' خارجي بطول '+_metres(best[2]-best[1])+' م ويتسع له.' if fits(rid)
                            else ' لا جدار خارجي لهذا الفراغ يتسع لباب ('+_metres(ENTRANCE_RUN_M)+' م)، فانقله إلى واجهة المبنى ثم افتح بابه عليها.'))
                out[-1]['no_way_in']=True
                roots=declared
        access=reachable(roots,common,graph)
        street=street_entered(by_id,common,graph,rooms,single) if doors and at_ground else set()
        walked=_walked_into(rooms) if doors and at_ground else ()
        yard=by_own_door(by_id,way&common-access,common,graph)
        if not single and any(core_room(by_id[rid]) for rid in yard):
            yard={rid for rid in yard if not any(core_room(by_id[r]) for r in reachable({rid},common,graph))}
        def outside(rid):
            # Reached from the yard: a porch open to it, parking under the building with a side
            # open to it, a small service room (pool bathroom, pump room) whose door opens to it,
            # or a street_room. An outdoor space nobody can enter is advice (shut_out).
            return at_ground and (rid in yard or rid in street or id(by_id[rid]) in walked or open_air(by_id[rid],rooms) or doors and (
                outdoor_role(by_id[rid]) or yard_service(by_id[rid],rooms)))
        if single:
            for rid in sorted(common-access):
                if outside(rid):continue
                issue(rid,('اربط هذا الفراغ بمدخل المسكن' if at_ground else 'اربط هذا الفراغ بدرج المسكن في هذا الدور')
                +' عبر فراغات المسكن وممراته، دون ممر مشترك بين شقق'+(' وبأبواب متقابلة متطابقة.' if doors else ' وبحواف متلامسة.'))
            # A bathroom is entered, never walked through (N3, _not_a_passage).
            _not_a_passage(by_id,graph,roots,common,doors,outside,issue,'المدخل' if at_ground else 'الدرج')
            continue
        cut=[rid for rid in sorted(common-access) if not outside(rid)]
        ways=_missing_ways(cut,by_id,common,graph,rooms,access,street,at_ground) if cut and doors else {}
        for rid in cut:
            issue(rid,ways.get(rid,'اربط المدخل والممر المشترك والدرج والمصعد بمسار متصل وحواف متلامسة.'))
        # A lift shaft is entered, never walked through: what the common walk reaches
        # only through one is not reached on foot (launch QA round 2, A-104: lobby,
        # then the lift, then the stair behind it). Said once, at the first room
        # behind the lift; the rooms beyond it are not listed again.
        lifts={rid for rid in common if lift_room(by_id[rid])}
        if lifts:
            on_foot=reachable(roots,common-lifts,graph)
            for rid in sorted(access-on_foot-lifts):
                if not graph[rid]&lifts or outside(rid):continue
                stair=stair_room(by_id[rid])
                what='الدرج' if stair or not at_ground else 'هذا الفراغ'
                # A door needs a shared wall: where the two do not touch, a room has to move.
                touching=any(shared(by_id[rid],by_id[other],False) for other in on_foot)
                issue(rid,'لا يُوصل إلى '+('الدرج' if stair else 'هذا الفراغ')+' من '+('المدخل' if at_ground else 'الدرج')
                      +' إلا عبر المصعد، وبئر المصعد ليس ممرًا: '
                      +('افتح '+what+' على البهو أو الممر المشترك مباشرة، بحافة متلامسة معه.' if not doors
                        else 'افتح '+what+' على البهو أو الممر المشترك مباشرة، بباب على الجدار المشترك بينهما.' if touching
                        else what+' لا يلامس البهو أو الممر المشترك، فانقله أو انقل المصعد حتى يلامسه ثم افتحه عليه بباب.'))
                out[-1]['via_lift']=True   # the generator keeps such a plan for the review (never a failed job)
        for unit in sorted({r.get('unit_id') for r in rooms if isinstance(r.get('unit_id'),str) and r['unit_id']}):
            own={r['id'] for r in rooms if r.get('unit_id')==unit and not shaft(r)}
            # Entered from the shared walk, or by the street door of a ground-floor home (the
            # guest wing a brief brings in from the street, majlis and guest lobby). A pool bathroom
            # entered from the yard is reached there, and is no way into the flat.
            # Upstairs a home of its own, half of a duplex or a town house, is entered by its own stair.
            by_door={rid for rid in own&way if not yard_service(by_id[rid],rooms)}
            by_stair=set() if at_ground else {rid for rid in own if stair_room(by_id[rid]) and _climbs(building,template,by_id[rid])}
            ways={rid for rid in own if graph[rid]&access}|by_door|by_stair
            entries={rid for rid in ways if flat_entrance(rid,own,by_id)}
            if not entries and not any(str(by_id[r].get('role') or '').lower() in FLAT_LIVING_ROLES|FLAT_BEHIND_ROLES for r in own):
                entries=by_door        # no home: a driver's room, a garage or a kitchen in the garden, whatever its unit_id
            if ways and not entries:
                first,text,belongs=_wrong_entry(by_id,own,ways,access,doors,hotel)
                issue(first,text)
                out[-1]['wrong_entry']=True
                # What follows lists only the rooms still cut off once the door is where it belongs.
                entries={belongs} if belongs else ways
            for rid in sorted(own-reachable(entries,own,graph)):
                if outside(rid):continue
                if hotel:
                    issue(rid,'تعذّر التحقق من مسار الدخول إلى وحدة النزيل. راجع تصنيف غرفة النزلاء واتصالها بالممر المشترك وبحمامها الخاص دون المرور بوحدة أخرى.'
                          +(' طابق مواضع الأبواب على جانبي الجدار المشترك.' if doors else ''))
                elif not access:
                    # No shared walk on this storey: a home of its own, never told of a corridor nobody drew.
                    issue(rid,('افتح لهذا المسكن بابًا من الخارج يُدخل منه إلى مدخله أو صالته، ثم اربط به هذا الفراغ' if not ways and at_ground
                               else 'لا طريق من الدرج إلى هذا المسكن في هذا الدور. صِله بالدرج عبر الممر المشترك، أو ارسم درجه الخاص '+('تحت درجه في الدور الأعلى' if below else 'فوق درجه في الدور الأسفل')+'، ثم اربط به هذا الفراغ' if not ways
                               else 'اربط هذا الفراغ '+('بمدخل' if at_ground else 'بدرج')+' هذا المسكن')
                          +'، دون المرور بمسكن آخر'+('؛ يجب أن تتقابل الأبواب على الجدار المشترك.' if doors else '.'))
                else:
                    issue(rid,'أكمل مسار الدخول من الممر المشترك إلى هذه الشقة ثم غرفها، دون المرور بشقة أخرى'+('؛ يجب أن تتقابل الأبواب على الجدار المشترك.' if doors else '.'))
            # Readiness D1-31: the villa's rule inside each flat (a room reached only through a
            # bathroom), and a bedroom reached only through the kitchen or another bedroom.
            _not_a_passage(by_id,graph,entries,own,doors,outside,issue,'مدخل وحدة النزيل' if hotel else 'مدخل الشقة',flat=True)
    return out[:128]

def opening_collisions(building,told=()):
    """Doors and windows share a wall; compare both height and wall position.
    ``told``: the validator's own lines. A wall one of them names already is not named twice."""
    from acs_validate import OVERLAP_LINE
    out=[]
    if not scoped(building):return out
    for template,floor in building['floors'].items():
        for room in floor['rooms']:
            for door in room.get('doors',[]) or []:
                for window in room.get('windows',[]) or []:
                    if door.get('edge')!=window.get('edge') or door.get('edge') not in EDGE_AR:continue
                    try:
                        center=float(door['offset']);width=float(door.get('width',door.get('w')))
                        wc=float(window['offset']);ww=float(window.get('width',window.get('w')))
                        top=float(door.get('height',door.get('h')))
                        sill=float(window.get('sill',0));height=float(window.get('height',window.get('h')))
                    except (TypeError,ValueError,KeyError):continue
                    if (min(center+width/2,wc+ww/2)-max(center-width/2,wc-ww/2)>EPS
                            and min(top,sill+height)-max(0,sill)>EPS
                            and not any(str(x).startswith(OVERLAP_LINE%(template,room['id'],EDGE_AR[door['edge']])) for x in told)):
                        out.append({'code':'RESIDENTIAL_OPENING_COLLISION','room_ref':[template,room['id']],
                                    'severity':'error','message':'['+template+'/'+room['id']+'] باب ونافذة متداخلان في الجدار '+EDGE_AR[door['edge']]+'؛ باعد بين الفتحتين.'})
    return out[:128]

def detail_issues(building,dwelling=None):
    import acs_validate as V
    findings,_=V.validate_building(building)
    return ([{'code':'ACS_GEOMETRY_FINDING','message':str(x)} for x in findings]
            + issues(building,dwelling=dwelling) + opening_collisions(building))[:128]     # each names its room, for the repair


# ── a way in (review 2026-12-01 #9) ─────────────────────────────────────────
# The DXF villa «QA r3» (92819704) was read with no door at all on its ground
# floor and no path to its stair, and stayed approvable: a plan read from the
# owner's file reported its missing doors and paths as notes only. A plan read
# from a file now needs one exterior door on its ground floor, and every
# occupied room reached from it (upper floors from their stair), through doors
# drawn on either side of a shared wall.
NOT_REACHED_ROLES = {'roof_deck', 'void', 'shaft', 'duct', 'parking', 'garage', 'garden', 'yard', 'courtyard',
                     'pool', 'terrace', 'balcony', 'porch', 'portico', 'canopy', 'carport'}


def _rect_ok(room):
    r = room.get('rect') if isinstance(room, dict) else None
    return (isinstance(r, list) and len(r) == 4 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in r)
            and r[2] > 0 and r[3] > 0 and isinstance(room.get('id'), str))


def _drawn_link(a, b):
    """Two rooms joined by sides with no wall between them, or by a door either of them draws
    on their shared wall: a plan read from a file draws a door once, sometimes across the
    corner of the room behind it."""
    for side, other in OPPOSITE.items():
        line, lo, hi = edge(a, side); line2, lo2, hi2 = edge(b, other)
        low, high = max(lo, lo2), min(hi, hi2)
        if not one_wall(line, line2) or high - low < PASSAGE_MIN_M - EPS:
            continue
        if not walled_from(a, side, b) and not walled_from(b, other, a):
            return True
        if any(q - p >= PASSAGE_MIN_M - EPS and min(q, high) - max(p, low) > EPS
               for p, q in portals(a, side) + portals(b, other)):
            return True
    return False


def entry_findings(building, transcription=False):
    """Blocking review issues on a plan read from the owner's file
    (``transcription``): a ground floor without any exterior door, and an
    occupied room no drawn door reaches from it (on upper floors, from the
    stair). A designed plan's access is the access check's (issues above)."""
    floors, levels = building.get('floors'), building.get('levels')
    if not transcription or not isinstance(floors, dict) or not isinstance(levels, list):
        return []
    occupied = sorted((l for l in levels if isinstance(l, dict) and l.get('kind') != 'roof'
                       and type(l.get('index')) is int and isinstance(floors.get(l.get('template')), dict)),
                      key=lambda l: l['index'])
    if not occupied:
        return []
    ground = street_level(occupied, building)
    out, seen = [], set()
    for level in occupied:
        template = level['template']
        if template in seen:
            continue
        seen.add(template)
        rooms = [r for r in floors[template].get('rooms') or [] if _rect_ok(r)]
        if not rooms:
            continue
        at_ground = level is ground or template == ground['template']
        roots = ways_in(rooms) if at_ground else {r['id'] for r in rooms if core_room(r)}
        if at_ground and not any(r['id'] in roots and not _open_ground(r) for r in rooms):
            return [no_entrance(template, ground['index'], rooms, building)]
        if not roots:
            continue
        graph = defaultdict(set)
        for i, a in enumerate(rooms):
            for b in rooms[i + 1:]:
                if _drawn_link(a, b):
                    graph[a['id']].add(b['id']); graph[b['id']].add(a['id'])
        reached = reachable(roots, {r['id'] for r in rooms}, graph)
        lost = [r for r in rooms if r['id'] not in reached and enclosed(r)
                and str(r.get('role') or '').lower() not in NOT_REACHED_ROLES
                and not (at_ground and yard_service(r, rooms))]
        for room in lost[:12]:
            name = room.get('name') if isinstance(room.get('name'), str) and room['name'].strip() else room['id']
            out.append({'code': 'ROOM_UNREACHABLE', 'severity': 'error', 'room_ref': [template, room['id']],
                        'message': '[%s/%s] «%s» لا يُوصل إليه من %s: لا باب مرسوم بينه وبين فراغ موصول. '
                                   'أضف الباب الناقص قبل الاعتماد.'
                                   % (template, room['id'], str(name).strip()[:60],
                                      'باب المدخل' if at_ground else 'درج هذا الدور')})
    return out[:64]
