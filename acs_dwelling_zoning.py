"""Dwelling zoning: guests at the door, the family's rooms private (standard library only).

Owner 2026-12-06: the designer drew a three-storey building of two flats a floor
along a 10.8 m flat corridor - the majlis at the front with a bedroom right
behind it sharing its wall, the guest WC halfway down the corridor past that
bedroom's door, one bathroom and no en-suite - and added a parking basement no
one asked for. «بالعقل كيف المجلس جنبه غرفة نوم والحمام حق الضيوف بعيد جدا سيء
التصميم» and «ما طلبت قبو؛ المصمّم أضافه للمواقف». These checks catch that. The
designer runs them on its own building.json in the sandbox (step 5 of its
workflow), and ACS can run them on any building.

    check(building, brief=None) -> (blocking, advisory)

Each finding is a dict: "code", "blocking" (bool), "ar" (the owner's Arabic),
"rooms" (room ids), and where it applies "template", "levels" (level ids) and
"unit_id", plus the measured values it names.

Dwellings. Every flat of an apartment building, a villa, a house. The rooms of
one dwelling are those sharing a unit_id on one floor template; with no unit_id
on a floor, the floor's rooms are read as one dwelling. A building that
acs_residential_access.dwelling_kind reads as one villa or house is one dwelling
over all its storeys; one it reads as another use (a clinic, an office ...) is
not zoned. The stair, the lift and a common lobby (rooms without a unit_id on a
floor whose flats carry one) belong to no dwelling.

Blocking:
- MAJLIS_DINING_ACCESS: where openings are supplied, a guest dining room
  (or shared dining when no dedicated guest dining is drawn) needs a door
  from the majlis or a route through guest circulation in the same dwelling.
  Explicitly family-only dining remains private.
- GUEST_WC_FAR: the guest WC's door is more than GUEST_WC_MAX_M from the
  majlis door. The guest WC is a bathroom named for guests («ضيوف») or for a
  majlis («دورة مياه المجلس», «الرجال», «النساء»: each majlis is measured to the
  nearest), else the bathroom nearest the dwelling's door that is not entered
  from a bedroom.
  Measured as a walk from door to door, straight across each room it passes
  (every room is a rectangle), through the dwelling's entry, lobbies and
  corridors only (acs_typology_common.graph gives the doors); where no such walk
  exists, the straight line between the nearest doors ("measure": "straight").
- BEDROOM_IN_GUEST_ZONE: a bedroom door opens into the majlis, or into the
  entry, lobby or corridor the majlis opens off.
- GUEST_PATH_THROUGH_BEDROOM (plan B8, G-20): the guests can reach the majlis,
  the مقلط or the guest WC from the guest entrance only through a bedroom.
  The guest entrance is a door out of the dwelling (to the outside on a floor at
  grade, or to the common landing) in the majlis or in an entry or lobby named
  for guests or for the majlis («مدخل الضيوف», «مدخل المجلس»). These walks are
  judged only where doors are drawn, a majlis and a guest entrance exist and the
  dwelling has another way in: one front door for all is never judged.
- UNASKED_BASEMENT, UNASKED_STOREY (only when ``brief`` is given): a basement,
  or a storey above the count the brief states, a mezzanine or a roof annex,
  that the brief does not ask for. Where his words can also mean one storey more («محلات وفوقها
  3 أدوار شقق»), that one is not called unasked (perhaps_more). A basement is a level below grade (a
  negative index, an elevation of acs_storey_names.BELOW_GRADE_M or lower, kind "basement", an
  id B1, B2 ... or a name with «قبو»); the brief asks for one with «قبو», «سرداب», «بدروم», basement or
  cellar, not negated («بدون قبو», «ما طلبت قبو», "no basement"). A roof (kind
  "roof", or a level named for it: «السطح», roof, id R) counts only when rooms
  to live in stand on it, as a roof annex. The storey count is the one the
  brief states («٣ أدوار» is the ground, first and second floors; «أرضي +
  دورين» is three; G+2 is three); none is checked when it states none or two.

Advisory:
- BEDROOM_WALL_MAJLIS: a bedroom shares a wall with the majlis.
- MASTER_NO_ENSUITE: the master bedroom (named so, else the largest of two or
  more bedrooms) has no bathroom of its own (directly or through its dressing).
- SINGLE_BATHROOM: two or more bedrooms and at most one bathroom besides the
  guest WC.
- LONG_CORRIDOR: a flat's internal corridor (rooms of the flat open off it)
  longer than CORRIDOR_MAX_M clear. Villas and houses are not measured.
- LIVING_SMALLER_THAN_MASTER: the dwelling's family living room (its largest
  living, family or sitting room: «صالة», «معيشة», not the majlis, a dining
  room or a passage) is smaller, clear of its walls, than its master bedroom.
  Round 5 (2026-12-07): a flat's «صالة» of 17.6 m2 clear beside a master
  bedroom of 18.9 m2.
- GUEST_PATH_THROUGH_FAMILY (B8): as GUEST_PATH_THROUGH_BEDROOM, the guests'
  only way avoiding bedrooms crosses the family living room or a kitchen.
- SERVING_PATH_THROUGH_MAJLIS (B8): every way from a kitchen to the مقلط passes
  through the majlis (doors drawn; a مقلط and a kitchen that both open outside
  are served across the yard).
- MUQALLAT_NOT_BY_MAJLIS (B8): the مقلط neither opens into a majlis nor shares a
  wall of SHARED_WALL_MIN_M with one on its floor. The مقلط is a room named
  «مقلط», or a dining room named for guests or for the majlis.
- WOMEN_MAJLIS_NO_WC (B8): a women's majlis beside another majlis on its floor
  has no WC of its own: none named for women, none opening into it or into a
  lobby of its own (one the other majlis does not open into). The men's and
  women's majlis are told apart by the "majlis" design words of
  acs_room_words.json, the brief reader's (read beside this module; without the
  file no majlis is read as the women's).

Every threshold is a planning assumption stated here, not a regulation, and
nothing here claims code compliance.

    python3 acs_dwelling_zoning.py <outputs dir or building.json> [--brief-file <brief.txt>]

prints the checks.json entry {"module", "function", "blocking", "advisory"} and
exits 1 when a finding blocks.
"""
from __future__ import annotations

import heapq
import json
import math
import os
import re
import sys
from collections import defaultdict, deque

import acs_typology_common as T
from acs_geometry_contract import core_room
from acs_api_errors import ar_count, unit_ar as _unit_ar, unit_names
from acs_core_align import PASSAGE_WORDS as _PASSAGE_WORDS
from acs_residential_access import CIRCULATION_ROLES, ENTRY_ROLES     # where a person comes in and walks
from acs_storey_names import BASEMENT_WORDS as _BASEMENT, below_grade

GUEST_WC_MAX_M = 6.0        # a guest WC "next to the majlis": a few steps from its door, never a walk down the flat
SHARED_WALL_MIN_M = T.SHARED_EDGE_MIN_M   # 0.6 m: a wall, not a corner touch (as acs_validate)
CORRIDOR_MAX_M = 8.0        # a flat's own corridor longer than this only lines rooms up
MASTER_FROM_BEDROOMS = 2    # with no room named master, the largest of this many bedrooms or more is the master
MAX_FINDINGS = 64           # enough to name every defect of a large building; more only repeat them

BATH_ROLES = frozenset({'bathroom', 'bath', 'toilet', 'wc', 'guest_wc', 'guest_toilet', 'powder', 'powder_room',
                        'ensuite', 'en_suite', 'washroom', 'restroom', 'lavatory'})
GUEST_BATH_ROLES = frozenset({'guest_wc', 'guest_toilet', 'powder', 'powder_room'})
BED_ROLES = frozenset({'bedroom', 'master_bedroom', 'master'})
MASTER_ROLES = frozenset({'master_bedroom', 'master'})
LIVING_ROLES = frozenset({'living', 'living_room', 'family', 'family_room', 'family_living', 'lounge', 'sitting',
                          'sitting_room'})
NOT_FAMILY_BED_ROLES = frozenset({'maid_room', 'maid', 'driver_room', 'driver', 'guest_bedroom', 'guest_room'})
MAJLIS_ROLES = frozenset({'majlis', 'majlis_men', 'majlis_women', 'men_majlis', 'women_majlis', 'guest_majlis',
                          'diwaniya'})
CORRIDOR_ROLES = frozenset({'corridor', 'hallway', 'passage'})
DRESSING_ROLES = frozenset({'dressing', 'closet', 'walk_in_closet', 'wardrobe'})
SHAFT_ROLES = frozenset({'shaft', 'duct'})
HABITABLE_ROLES = frozenset({'bedroom', 'master_bedroom', 'living', 'family', 'majlis', 'kitchen', 'dining',
                             'bathroom', 'toilet', 'wc', 'office', 'maid_room', 'guest_room', 'multipurpose'})
KITCHEN_ROLES = frozenset({'kitchen', 'outdoor_kitchen', 'external_kitchen', 'service_kitchen', 'prep_kitchen'})
MUQALLAT_ROLES = frozenset({'muqallat', 'guest_dining'})
WOMEN_MAJLIS_ROLES = frozenset({'majlis_women', 'women_majlis'})
GUEST_ENTRY_ROLES = frozenset({'guest_lobby', 'guest_entrance', 'guest_entry', 'majlis_entrance'})

# ── words ────────────────────────────────────────────────────────────────────
_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
_MARKS = re.compile('[ـً-ْٰ]')


def _norm(text):
    """Lower case, ASCII digits, one alef, ه for ة and ي for ى, no diacritics."""
    if not isinstance(text, str):
        return ''
    text = _MARKS.sub('', text.translate(_DIGITS)).lower()
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ٱ', 'ا'), ('ة', 'ه'), ('ى', 'ي')):
        text = text.replace(a, b)
    return text


def _has(text, words):
    return any(w in text for w in words)


def _role(room):
    return T.role(room)


def _name(room):
    return _norm(room.get('name'))


def _named(room):
    name = room.get('name') if isinstance(room.get('name'), str) and room['name'].strip() else room.get('id')
    return '«%s»' % str(name).strip()[:60]


def _passage(room):
    """A room whose role says it is a passage, a core or a dressing room: its name
    («ممر غرف النوم», «ممر الحمامات») names the rooms it serves, not what it is."""
    return core_room(room) or _role(room) in CIRCULATION_ROLES | SHAFT_ROLES | DRESSING_ROLES


def is_bath(room):
    role, name = _role(room), _name(room)
    if role in BATH_ROLES or role.startswith('toilet'):
        return True
    return not _passage(room) and (_has(name, ('حمام', 'دوره مياه', 'دورات مياه', 'دورة مياه', 'مرحاض', 'wc', 'toilet', 'bath'))
            and 'سباح' not in name and 'pool' not in name)


def is_guest_named(room):
    """A WC named for guests, or for the majlis it serves («دورة مياه المجلس»,
    «دورة مياه الرجال» and «دورة مياه النساء» beside the men's and women's majlis)."""
    return _role(room) in GUEST_BATH_ROLES or _has(_name(room), ('ضيوف', 'ضيف', 'guest', 'مجلس', 'رجال',
                                                                  'نساء', 'majlis'))


def is_bedroom(room):
    """A family bedroom: not a maid's, driver's or guest bedroom (those belong to their own zones)."""
    role, name = _role(room), _name(room)
    if role in NOT_FAMILY_BED_ROLES or _has(name, ('خادم', 'عامل', 'سائق', 'ضيوف', 'ضيف', 'maid', 'driver', 'guest')):
        return False
    if role in BED_ROLES:
        return True
    if _passage(room) or is_bath(room) or _has(name, _PASSAGE_WORDS) or is_dressing(room):
        return False
    return 'نوم' in name or 'bedroom' in name


def is_master(room):
    ident = str(room.get('id') or '').lower()
    return is_bedroom(room) and (_role(room) in MASTER_ROLES or 'master' in ident
                                 or _has(_name(room), ('رئيسي', 'ماستر', 'master')))


def is_living(room):
    """The family's living room («صالة العائلة», «صالة الشقة», «المعيشة»): not the
    majlis, a dining room, a reception or a passage («صالة المدخل»)."""
    role, name = _role(room), _name(room)
    if is_majlis(room) or is_bedroom(room) or is_bath(room) or _passage(room) or role in ('dining', 'kitchen'):
        return False
    if _has(name, _PASSAGE_WORDS + ('طعام', 'استقبال', 'ضيوف', 'رياض', 'dining', 'reception', 'guest')):
        return False
    return role in LIVING_ROLES or _has(name, ('صاله', 'معيشه', 'جلوس', 'living', 'family', 'lounge'))


def is_majlis(room):
    """The guests' sitting room; «مدخل المجلس» and «دورة مياه المجلس» are its lobby and its WC."""
    role, name = _role(room), _name(room)
    if role in MAJLIS_ROLES or role.startswith('majlis'):
        return True
    if role in CIRCULATION_ROLES or is_bath(room) or _has(name, _PASSAGE_WORDS + ('عائل', 'family')):
        return False
    return _has(name, ('مجلس', 'ديوانيه', 'majlis'))


def is_circulation(room):
    role, name = _role(room), _name(room)
    if core_room(room) or role in SHAFT_ROLES or role in MAJLIS_ROLES or role.startswith('majlis') or is_bath(room) or is_bedroom(room):
        return False
    return role in CIRCULATION_ROLES or _has(name, _PASSAGE_WORDS)


def is_corridor(room):
    return is_circulation(room) and (_role(room) in CORRIDOR_ROLES or 'ممر' in _name(room))


def is_dressing(room):
    return _role(room) in DRESSING_ROLES or _has(_name(room), ('ملابس', 'دريسنج', 'dressing', 'closet'))


def _majlis_words():
    """{'majlis_men': pattern, 'majlis_women': pattern} over _norm() text: the design
    words of acs_room_words.json, the ones the brief reader and the review use (the
    sandbox has the file beside this module); none when it cannot be read."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'acs_room_words.json'),
                  encoding='utf-8') as handle:
            spec = json.load(handle)
        return {m['key']: re.compile(m['design']) for m in spec.get('majlis') or []
                if isinstance(m, dict) and isinstance(m.get('key'), str) and isinstance(m.get('design'), str)}
    except (OSError, ValueError, TypeError, AttributeError, re.error):
        return {}


MAJLIS_WORDS = _majlis_words()


def is_women_majlis(room):
    """«مجلس النساء» (or «الحريم», «السيدات»): a majlis named with the women's words."""
    words = MAJLIS_WORDS.get('majlis_women')
    return is_majlis(room) and (_role(room) in WOMEN_MAJLIS_ROLES
                                or bool(words and words.search(_name(room))))


def _women_named(room):
    words = MAJLIS_WORDS.get('majlis_women')
    return bool(words and words.search(_name(room)))


def is_kitchen(room):
    """A kitchen of the dwelling: the main, service, preparation or outdoor kitchen."""
    role, name = _role(room), _name(room)
    if role in KITCHEN_ROLES or 'مطبخ' in _norm(role):
        return True
    if role and role not in ('room', 'other', 'space', 'pantry'):
        return False
    return not (_passage(room) or is_bath(room)) and _has(name, ('مطبخ', 'kitchen'))


def is_muqallat(room):
    """The guests' dining room beside the majlis: «المقلط», or a dining room named for
    guests or for the majlis («طعام الضيوف», «طعام الرجال»)."""
    role, name = _role(room), _name(room)
    if role in MUQALLAT_ROLES or 'مقلط' in name:
        return True
    if _passage(room) or is_bath(room) or is_majlis(room):
        return False
    dining = role == 'dining' or _has(name, ('طعام', 'سفره', 'dining'))
    return dining and _has(name, ('ضيوف', 'ضيف', 'رجال', 'نساء', 'مجلس', 'guest'))


# ── storeys the brief did not ask for ───────────────────────────────────────
_MEZZANINE = re.compile(r'ميزانين|ميزانيين|mezzanine')
_ANNEX = re.compile(r'ملحق|روف|بنتهاوس|annex|penthouse|roof\s*(?:top\s+)?(?:room|annex|floor|unit)')
_ROOF = re.compile(r'roof|سطح')
_NEGATION = frozenset({'بدون', 'بلا', 'دون', 'غير', 'لا', 'ما', 'مافي', 'مافيه', 'ماابي', 'ليس', 'ليست', 'مب',
                       'no', 'not', 'without', 'never', "don't", 'dont', 'nor'})
_CLAUSE = re.compile(r'[،,.؛;:!?؟\n]')
_COUNT_WORDS = {'واحد': 1, 'اثنين': 2, 'اثنان': 2, 'ثلاث': 3, 'ثلاثه': 3, 'اربع': 4, 'اربعه': 4, 'خمس': 5,
                'خمسه': 5, 'ست': 6, 'سته': 6, 'سبع': 7, 'سبعه': 7, 'ثمان': 8, 'ثماني': 8, 'ثمانيه': 8,
                'تسع': 9, 'تسعه': 9, 'عشر': 10, 'عشره': 10,
                'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8,
                'nine': 9, 'ten': 10}
_NUM = r'(\d{1,2}|' + '|'.join(sorted(_COUNT_WORDS, key=len, reverse=True)) + r')'
_B, _E = r'(?<!\w)', r'(?!\w)'
_COUNT_AR = _NUM + r'\s*(?:ادوار|طوابق)'
_TWO_AR = r'(?:دورين|دوران|طابقين|طابقان)'
_ONE_AR = r'(?:دور|طابق)\s+واحد'
_GROUND_PLUS = re.compile(_B + r'(?:(?:ال)?(?:دور|طابق)\s+)?(?:ال)?ارضي\s*(?:\+|و|مع)\s*(?:'
                          + _COUNT_AR + '|(' + _TWO_AR + ')|(' + _ONE_AR + '))' + _E)
_STOREY_SAID = (
    (re.compile(_B + r'عدد\s+(?:ال)?(?:ادوار|طوابق)\s*[:：]?\s*(\d{1,2})' + _E), None),
    (re.compile(_B + r'(?:من\s+)?' + _COUNT_AR + _E), None),
    (re.compile(_B + r'[وبل]?' + _TWO_AR + _E), 2),
    (re.compile(_B + _ONE_AR + _E), 1),
    (re.compile(_B + _NUM + r'[\s-]*(?:floors?|stor(?:e)?ys?|stories)' + _E), None),
    (re.compile(_B + r'g\s*\+\s*(\d{1,2})' + _E), 'g+'),
)
# «الدور الثالث»: a storey the brief names by its order (the ground is the 0th).
_ORDINALS = {'اول': 1, 'ثاني': 2, 'ثالث': 3, 'رابع': 4, 'خامس': 5, 'سادس': 6, 'سابع': 7, 'ثامن': 8}
_ORDINAL = re.compile(_B + r'[وبفل]?(?:ال|ل)?(?:دور|طابق)\s+(?:ال)?(' + '|'.join(_ORDINALS) + ')' + _E)


def _count(word):
    return int(word) if word.isdigit() else _COUNT_WORDS.get(word)


def _storey_counts(brief):
    """(text, [(from, to, storeys)]): the storey counts the brief states, in its folded text; one that
    counts the ground floor by its name («أرضي + دورين») is blanked there."""
    text, found = _norm(brief), []
    for m in _GROUND_PLUS.finditer(text):
        n = _count(m.group(1)) if m.group(1) else 2 if m.group(2) else 1
        if n:
            found.append((m.start(), m.end(), n + 1))
        text = text[:m.start()] + ' ' * (m.end() - m.start()) + text[m.end():]
    for pattern, value in _STOREY_SAID:
        for m in pattern.finditer(text):
            n = int(m.group(1)) + 1 if value == 'g+' else value if value is not None else _count(m.group(1))
            if n:
                found.append((m.start(), m.end(), n))
    return text, found


def stated_storeys(brief):
    """The storey count above ground the brief states («٣ أدوار» is three: the
    ground, the first and the second; «أرضي + دورين» is three), or None when it
    states none, two different ones, or names a storey above its count."""
    text, counts = _storey_counts(brief)
    found = {n for _, _, n in counts}
    if len(found) != 1:
        return None
    stated = found.pop()
    # «فيلا دورين، بدون دور ثالث»: a storey the brief rules out by its order names none of the
    # building's (FB-04 round 2; round 5: acs_brief_check.said_state reads its words).
    import acs_brief_check as BC
    named = [_ORDINALS[m.group(1)] for m in _ORDINAL.finditer(text) if not BC.said_state(text, m.start(), m.end())]
    return None if named and max(named) + 1 > stated else stated


# What a brief says of a storey apart from the ones it counts (perhaps_more): the ground storey, a use
# that fills a storey under others, and how the two stand (above, below, repeated, then, the rest).
_OVER = r'(?:فوق|تحت|اسفل|اعلا|بعد|يعلو|تعلو|علي)(?:ه|ها|هم|نا)'
_GROUND = re.compile(_B + r'(?:[وبف]?(?:ال|لل?)?(?:دور|طابق)\s+(?:ال)?|[وبف]?(?:ال|لل))ارضي' + _E + r'|\bground\s+(?:floor|storey|story)\b')
_LAND = re.compile(_B + r'و?ارضي' + _E)                    # «أرضي محلات وفوقه 3 أدوار», or his land
_PARKING = re.compile(_B + r'[وبف]?(?:ال|لل?)?(?:مواقف|موقف|كراج(?:ات)?|قراج|جراج)(?:ه|نا)?' + _E + r'|\b(?:garages?|parking)\b')
_SHOPS = re.compile(_B + r'[وبف]?(?:ال|لل?)?(?:محل(?:ات|ين|ان)?|معرض(?:ين|ان)?|معارض|دكان(?:ين)?|دكاكين|متجر|متاجر|سوبرماركت|بقاله|'
                    r'تجاري(?:ه)?|مكتب(?:ين)?|مكاتب|مطعم|مطاعم|مقهي|كافيه|صيدليه|عياده|عيادات|ورشه|ورش|مستودع(?:ات)?|بنك|مسجد|مصلي|'
                    r'قاعه|قاعات|حضانه|روضه|نادي|بهو|استقبال|خدمات)(?:ي|ه|ها|نا)?' + _E
                    + r'|\b(?:shops?|offices?|showrooms?|restaurants?|retail)\b')
_STANDS = re.compile(_B + r'و?(?:من\s+|في\s+)?(?:ال|بال)?(?:' + _OVER + r'|فوق|تحت|اسفل|اعلي|عليا|سفلي|متكرر(?:ه|ات)?|ثم|باقي)' + _E
                     + r'|\b(?:above|over|below|under)\b')
_JOINED = re.compile(r'(?:(?<!\w)و(?:(?:ال)?(?:شقق|سكن)\s+)?|\+|(?<!\w)زائد|\band)\s*$')
_OVER_IT = re.compile(_B + r'و?(?:من\s+)?فوق(?:ه|ها|هم)\s*$')
_UNDER_ALL = re.compile(_B + r'و?(?:ال)?(?:ارض|قبو|بدروم|بدرون|سرداب)' + _E)
_FILLED = re.compile(r'\s*(?:متكرره\s+)?(?:لل?|ال)?(?:شقق|سكن|سكني|سكنيه|مكاتب|عيادات|اداريه?)' + _E)      # «3 أدوار شقق ومحلات»
_AND_A_STOREY = re.compile(r'\s*(?:(?:غير|عدا|ماعدا|بخلاف)\s+(?:ال)?(?:دور|طابق|ارضي|محلات|معارض|مواقف)|(?:و|(?:بدون|زائد|\+)\s*(?:ال)?)(?:(?:دور|طابق)\s+)?ارضي|'
                          r'و(?:دور|طابق)|ونصف?(?!\s+(?:حمام|ملحق))|زياده|وفوق(?:ه|ها)(?!\s+(?:ال)?(?:سطح|ملحق|روف)))' + _E)
_ADDED = re.compile(_B + r'(?:(?:بيت|عماره|مبني|دور)\s+قائمه?|(?:اضيف|نضيف|تعليه)\s+(?:دور|طابق))' + _E)
_AND_COUNT = re.compile(r'(?<!\w)و' + _COUNT_AR + _E)          # «دورين محلات و3 أدوار سكنية»
_STOP = re.compile(r'[؛;!?؟\n]|\.(?!\d)')


def perhaps_more(brief):
    """How many storeys more than stated_storeys the brief may ask for. Where the sentence of a count also
    speaks of a ground storey, shops, a garage or the like apart from it («محلات في الدور الأرضي وفوقها
    3 أدوار شقق»), the count can be the whole building's or the storeys over that one: no new count is read,
    and one storey over it is not called unasked, for he may have asked for it (26 Dec 2026: «احذفه»)."""
    import acs_brief_check as BC
    said = lambda pattern, words: any(not BC.said_state(words, *m.span()) for m in pattern.finditer(words))
    text, counts = _storey_counts(brief)
    more = 0
    for start, end, _ in counts:
        if not text[start:end].strip():
            continue                                       # «أرضي + دورين»: the ground is counted
        # Read near the count: his sentence, and what stands below may be named in the one before it.
        cut = max(0, start - 200)
        near, at, to = text[cut:end + 120], start - cut, end - cut
        before, after = _STOP.split(near[:at])[-1], _STOP.split(near[to:])[0]
        joined = _JOINED.search(before + ('و' if near[at] == 'و' else ''))
        stands = joined or _STANDS.search(before) or _STANDS.search(after)
        filled = _FILLED.match(after)
        rest = near[:to] + near[to + filled.end():] if filled else near
        apart = (stands and (_GROUND.search(near) or _LAND.search(near) or said(_PARKING, near) or said(_SHOPS, rest))
                 or filled and said(_SHOPS, rest) or _ADDED.search(near)
                 # Whatever he named, the storeys are over it: «صالون وفوقه دورين», «سكن الوالد تحت ودورين فوق».
                 or (_OVER_IT.search(before) or joined and _STANDS.search(before)) and not _UNDER_ALL.search(before))
        more = max(more, bool(apart or _AND_A_STOREY.match(near, to)) + bool(BC._ONE_MORE.match(near, to)))
    # A second count beside the first, unless it is a part of it («4 أدوار: محلات و3 أدوار شقق»).
    second = [_count(m.group(1)) or 0 for m in _AND_COUNT.finditer(text)]
    return max([more] + [n for n in second if n >= max([c for _, _, c in counts], default=0)])


def asks_for(brief, pattern):
    """True when the brief names it without negating it («مع قبو» yes; «بدون قبو», «ما طلبت قبو» no).
    FB-04: a word the brief reader rules out (acs_brief_check.ruled_mentions: «مابي قبو»،
    «البدروم ماله داعي»، «قبو لا») is no ask either, and one it reads as asked for after
    Arabic words of its own («ما يكون بدون قبو»: it must not be without one) is an ask."""
    import acs_brief_check as BC
    text = BC.plain(brief) if isinstance(brief, str) else ''
    mentions = BC.ruled_mentions(text)
    # FB-04 round 5: one his words leave unclear («القبو ما نبيه إلا صغير») is no ask either (unasked).
    ruled = BC.ruled_spans(brief) + [(m[1], m[2]) for m in mentions if m[3] == 'unclear']
    asked = [(m[1], m[2]) for m in mentions if m[3] == 'asked']
    for m in pattern.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in ruled):
            continue
        clause = _CLAUSE.split(text[:m.start()])[-1]
        words = [w[1:] if len(w) > 2 and w[0] in 'وف' and w[1:] in _NEGATION else w
                 for w in re.findall(r"[\w']+", clause)][-3:]
        negated = [w for w in words if w in _NEGATION]
        if not negated or (any(a < m.end() and m.start() < b for a, b in asked)
                           and not any(w.isascii() for w in negated)):
            return True
    return False


def _level_text(level):
    return _norm(' '.join(str(level.get(k) or '') for k in ('id', 'name', 'kind', 'template')))


def _habitable_rooms(building, template):
    return [r for r in T.rooms_of(building, template)
            if _role(r) in HABITABLE_ROLES or is_bedroom(r) or is_majlis(r) or is_bath(r)
            or _has(_name(r), ('صاله', 'معيشه', 'مطبخ', 'طعام'))]


def level_kind(building, level):
    """'basement', 'mezzanine', 'roof_annex', 'storey', or None for a roof that holds no rooms to live in."""
    kind = str(level.get('kind') or '').lower()
    words = _level_text(level)
    if below_grade(level):
        return 'basement'
    if _MEZZANINE.search(words) or kind == 'mezzanine':
        return 'mezzanine'
    if (kind in ('roof', 'roof_annex', 'annex') or _ANNEX.search(words) or _ROOF.search(words)
            or str(level.get('id') or '').strip().lower() in ('r', 'rf')):
        # A roof with its stair head, tanks or plant is no storey; rooms to live in on it are an annex.
        return 'roof_annex' if _habitable_rooms(building, level.get('template')) else None
    # A level with nothing drawn on it is no storey either.
    return 'storey' if T.rooms_of(building, level.get('template')) else None


def storey_findings(building, brief):
    """UNASKED_BASEMENT and UNASKED_STOREY: storeys drawn that the brief does not ask for."""
    out = []
    levels = [l for l in building.get('levels') or [] if isinstance(l, dict)]
    by_kind = defaultdict(list)
    for level in levels:
        kind = level_kind(building, level)
        if kind:
            by_kind[kind].append(level)
    # FB-04 round 5 (GM 2026-12-15, decision 6): ``ar`` reaches him (the review's findings and
    # «التفاصيل») and speaks to him, in the second person; ``designer`` is the designer's own
    # instruction, read only by the designer (acs_agent_designer: «قرار للمالك:»).
    decision = (' احذفه من التصميم، أو اعرضه على المالك قرارًا يختاره في افتراضات التصميم والتقرير («قرار للمالك:») '
                'مع ما يغيّره وعدد المواقف أو المساحة التي يعطيها.')

    def finding(code, chosen, ar, designer=None, **data):
        ids = [str(l.get('id') or l.get('template')) for l in chosen]
        templates = list(dict.fromkeys(str(l.get('template')) for l in chosen if l.get('template')))
        rooms = list(dict.fromkeys(r.get('id') for t in templates for r in T.rooms_of(building, t) if r.get('id')))
        extra = {'designer': designer % '، '.join(ids)} if designer else {}
        out.append(dict({'code': code, 'blocking': True, 'levels': ids, 'templates': templates,
                         'rooms': rooms[:MAX_FINDINGS], 'ar': ar % '، '.join(ids)}, **extra, **data))

    # FB-04: a storey the brief rules out («بدون قبو»، «مابي قبو»، «ما نبي ملحق») is a
    # requirement, not a silence: the finding names his words, carries ``ruled_out`` (the
    # storey's key) and blocks (acs_type_review); one the brief only does not mention stays a
    # planning assumption for the owner to decide.
    import acs_brief_check as BC

    # GM 2026-12-15 (FB-04 round 3): one his words leave unclear («بدون قبو وملحق علوي») is neither
    # planned nor counted until he answers; the finding names it in his words (unclear_items).
    # FB-04 round 4 (F8): every message speaks to him, in the second person.
    unclear = BC.unclear_keys(brief) if isinstance(brief, str) else {}

    def unasked(code, chosen, key, what, **data):
        said = BC.ruled_out(brief, key) if isinstance(brief, str) else None
        if said:
            finding(code, chosen, 'كتبتَ في وصفك «%s»، وفي التصميم %s (%%s). احذفه من التصميم.'
                    % (' '.join(said.split()).replace('%', '%%')[:80], what), ruled_out=key, **data)
        elif key in unclear:
            quote, word, bare, feminine, how = unclear[key]
            ending = 'ة' if feminine else ''
            also, about = ('', ' بما كتبته عنه') if how == 'said' else (' أيضًا', '')
            finding(code, chosen, ('كتبتَ في وصفك «%s»، ولم يتضح هل «%s» مستبعد%s%s أم مطلوب%s%s، وفي التصميم %s (%%s). '
                                   'لا يُضاف قبل أن تجيب: احذفه من التصميم، أو اكتب «بدون %s» أو «مع %s» في الوصف.')
                    % tuple(str(v).replace('%', '%%')[:80] for v in (quote, word, ending, also, ending, about, what, bare, bare)),
                    unclear=key, **data)
        else:
            finding(code, chosen, 'أُضيف إلى التصميم %s (%%s) لم تطلبه في وصفك. احذفه من التصميم، أو اكتب «مع %s» في الوصف '
                    'إن أردته.' % (what, what), 'أُضيف %s (%%s) لم يطلبه الوصف.' % what + decision, **data)
    if by_kind['basement'] and not asks_for(brief, _BASEMENT):
        unasked('UNASKED_BASEMENT', by_kind['basement'], 'basement', 'قبو')
    if by_kind['mezzanine'] and not asks_for(brief, _MEZZANINE):
        unasked('UNASKED_STOREY', by_kind['mezzanine'], 'mezzanine', 'دور ميزانين', kind='mezzanine')
    if by_kind['roof_annex'] and not asks_for(brief, _ANNEX):
        unasked('UNASKED_STOREY', by_kind['roof_annex'], 'annex', 'ملحق علوي', kind='roof_annex')
    stated = stated_storeys(brief)
    above = sorted(by_kind['storey'], key=lambda l: l['index'] if type(l.get('index')) is int else 0)
    asked = stated + perhaps_more(brief) if stated and len(above) > stated else len(above)
    if len(above) > asked:
        finding('UNASKED_STOREY', above[asked:],
                'رُسم في التصميم %s فوق الأرض، وكتبتَ في وصفك %s؛ الدور الزائد (%%s) لم تطلبه. احذفه من التصميم، '
                'أو اكتب في الوصف عدد الأدوار الذي تريده.' % (_floors_ar(len(above)), _floors_ar(stated, True)),
                'رُسم %s فوق الأرض والوصف يذكر %s؛ الدور الزائد (%%s) لم يطلبه المالك.%s'
                % (_floors_ar(len(above)), _floors_ar(stated, True), decision), kind='extra', stated=stated, drawn=len(above))
    return out


# ── the dwellings of a floor ────────────────────────────────────────────────
_HOUSE_TYPES = frozenset({'villa', 'house', 'townhouse', 'duplex', 'فيلا', 'فله', 'بيت', 'منزل', 'قصر', 'دوبلكس'})


def _dwelling_kind(building, brief):
    """'single', 'other' (not a dwelling) or 'apartments', as acs_residential_access reads the building.
    Without a brief, a building whose meta.type names a villa or house is read as one (two flats on a
    floor, or a flat repeated over storeys, still make it apartments there)."""
    if not (isinstance(brief, str) and brief.strip()):
        said = (building.get('meta') or {}).get('type') if isinstance(building.get('meta'), dict) else None
        brief = 'فيلا' if set(re.findall(r'[^\W\d_]+', _norm(str(said or '')))) & _HOUSE_TYPES else None
    try:
        import acs_residential_access as A
        kind = A.dwelling_kind(building, brief)
    except Exception:
        return 'apartments'
    return {A.SINGLE_DWELLING: 'single', A.NON_DWELLING: 'other'}.get(kind, 'apartments')


def _unit(room):
    unit = room.get('unit_id')
    return unit if isinstance(unit, str) and unit else None


def _groups(rooms, single):
    """{dwelling key: [room indices]} of one floor. A villa or house is one
    dwelling; flats are their unit_id, and the rooms of a floor whose flats carry
    none are read as one. Common rooms of a floor whose flats carry one (the
    stair, the lift, the landing) belong to none."""
    groups = defaultdict(list)
    units = any(_unit(r) for r in rooms)
    for i, room in enumerate(rooms):
        if single:
            groups['house'].append(i)
        elif not units:
            groups[''].append(i)
        elif _unit(room):
            groups[_unit(room)].append(i)
    return groups


def _nodes(links):
    """Door points of a floor: {(i, j): point} and {room: [keys of its doors]}."""
    nodes, by_room = {}, defaultdict(list)
    for i in links:
        for j, point in links[i].items():
            key = (min(i, j), max(i, j))
            if key not in nodes:
                nodes[key] = point
                by_room[key[0]].append(key)
                by_room[key[1]].append(key)
    return nodes, by_room


def _walk(nodes, by_room, starts, target, allowed):
    """Shortest walk (m) from any start (room, point) to a door of ``target``,
    straight across each room it passes, through rooms in ``allowed`` only; None
    when there is none. Crossing a start room is always allowed."""
    best, heap = {}, []
    for room, point in starts:
        for key in by_room.get(room, ()):
            d = math.dist(point, nodes[key])
            if d < best.get(key, math.inf):
                best[key] = d
                heapq.heappush(heap, (d, key))
    done = set()
    while heap:
        d, key = heapq.heappop(heap)
        if key in done:
            continue
        done.add(key)
        if target in key:
            return d
        for room in key:
            if room not in allowed:
                continue
            for other in by_room[room]:
                nd = d + math.dist(nodes[key], nodes[other])
                if other not in done and nd < best.get(other, math.inf) - 1e-12:
                    best[other] = nd
                    heapq.heappush(heap, (nd, other))
    return None


def _exterior_doors(room, rooms):
    """Points of the room's doors that open to the outside."""
    out = []
    for side in T.EDGES:
        runs = T.exterior_runs(room, rooms, side)
        for p, q in T.door_spans(room, side):
            for a, b in runs:
                lo, hi = max(p, a), min(q, b)
                if hi - lo > T.EPS:
                    out.append(T.point_on(room, side, (lo + hi) / 2.0))
    return out


def _entries(rooms, mine, nodes):
    """Where the dwelling is entered on this floor: its doors to a room of no
    dwelling (the common lobby or landing), else its doors to the outside (an
    entrance, lobby or majlis door first)."""
    out = []
    for (i, j), point in nodes.items():
        if (i in mine) != (j in mine):
            inside, other = (i, j) if i in mine else (j, i)
            if _unit(rooms[other]) is None:
                out.append((inside, point))
    if out:
        return out
    outside = [(i, p) for i in sorted(mine) for p in _exterior_doors(rooms[i], rooms)]
    preferred = [(i, p) for i, p in outside if _role(rooms[i]) in ENTRY_ROLES or is_majlis(rooms[i])]
    return preferred or outside


def _ensuite(bed, mine, links, rooms):
    """True when the bedroom opens into a bathroom, directly or through its own dressing room."""
    for j in links[bed]:
        if j in mine and is_bath(rooms[j]):
            return True
        if j in mine and is_dressing(rooms[j]) and any(k in mine and is_bath(rooms[k]) for k in links[j]):
            return True
    return False


def _bedroom_bath(bath, mine, links, rooms):
    """True when every door of the bathroom opens into a bedroom or a dressing room (an en-suite)."""
    doors = [j for j in links[bath] if j in mine]
    return bool(doors) and all(is_bedroom(rooms[j]) or is_dressing(rooms[j]) for j in doors)


def _fmt(value):
    return T.fmt(round(value, 1))


class _Place:
    """Where a finding is: the floor template, its levels and the flat."""

    def __init__(self, template, levels, unit, single, names=None, building=None):
        self.template, self.unit, self.single = template, unit, single
        self.levels = [str(l.get('id') or template) for l in levels]
        # A floor at grade: its doors to the outside are entrances (an upper floor's open onto balconies).
        self.ground = any(l.get('index') in (0, None) for l in levels)
        floors = ' و'.join(T.floor_name(l['index'] if type(l.get('index')) is int else 0, building) for l in levels)
        self.ar = (floors + ': ' if floors else '') if single or not unit else \
            ('%s، %s: ' % (floors, _unit_ar(unit, names)) if floors else '%s: ' % _unit_ar(unit, names))

    def finding(self, code, hard, ar, rooms, **data):
        item = dict({'code': code, 'blocking': hard, 'ar': self.ar + ar, 'template': self.template,
                     'levels': self.levels, 'rooms': [r.get('id') for r in rooms]}, **data)
        if self.unit and not self.single:
            item['unit_id'] = self.unit
        return item


def _path(links, starts, target, allowed):
    """The rooms of a shortest walk, room to room through doors, from a start to
    ``target`` through rooms in ``allowed`` (the starts always), else None."""
    before = {s: None for s in starts}
    queue = deque(sorted(starts))
    while queue:
        i = queue.popleft()
        if i == target:
            out = []
            while i is not None:
                out.append(i)
                i = before[i]
            return out[::-1]
        for j in sorted(links[i]):
            if j not in before and (j == target or j in allowed):
                before[j] = i
                queue.append(j)
    return None


def _names(rooms, ids):
    named = [_named(rooms[i]) for i in dict.fromkeys(ids)]
    return named[0] if len(named) == 1 else '، '.join(named[:-1]) + ' و' + named[-1]


def _what(room):
    """How a guest-path target is named: «المجلس «…»», «المقلط «…»», «دورة مياه الضيوف «…»»."""
    if is_majlis(room):
        return 'المجلس %s' % _named(room)
    if is_muqallat(room):
        return 'المقلط %s' % _named(room)
    return 'دورة مياه الضيوف %s' % _named(room)


def _dining_request(brief):
    """Only a named relationship can turn the ordinary choice of routes into
    a constraint. A direct door to the street or kitchen says nothing here."""
    text = _norm(brief)
    dining = r'(?:مقلط|غرفه (?:ال)?طعام|سفره)'
    pair = r'(?:ال)?مجلس(?: (?:ال)?(?:رجال|ضيوف))?\s+(?:و|الي |ل)(?:ال|ل)?' + dining
    direct = r'بابا?\s+مباشر(?:ا)?'
    private = r'ممر\s+(?:ضيوف\s+)?خاص'
    negation = r'(?:بدون|بلا|دون|ما\s*(?:ابي|ابغي|نبي)|لا(?: اريد)?)\s+(?:ال)?'
    negatable = r'(?P<negative>' + negation + r')?'
    # Includes both the explicit card text and the colloquial sentence
    # «أبي الضيوف يروحون للمقلط بممر خاص، ما أبي باب مباشر».
    for line in reversed(re.split(r'[.؛;!؟?\n]', text)):
        relation = re.search(r'\b(?P<no>no |without (?:a )?)?direct door (?:between|from) (?:the )?majlis '
                             r'(?:and|to) (?:the )?(?:guest )?(?:dining room|dining|muqallat)\b', line)
        if relation:
            return 'forbidden' if relation.group('no') else 'required'
        corridor = (re.search(negatable + private + r'\s+(?:بين|من)\s+' + pair, line)
                    or re.search(r'(?:الضيوف|مجلس)[^،,]{0,40}' + dining + r'\s+ب' + private, line))
        if corridor and corridor.groupdict().get('negative'):
            corridor = None
        # Bind the negation to this pair. «المطبخ بدون باب مباشر» in a
        # separate clause must not reverse a door requested for the majlis.
        door = (re.search(negatable + direct + r'\s+(?:بين|من)\s+' + pair, line)
                or re.search(pair + r'[\s،,]+' + negatable + r'ب?' + direct + r'(?!\s+(?:بين|من|الي)\s)', line))
        if (door and door.group('negative')) or (corridor and re.match(
                r'[\s،,]+' + negation + direct + r'(?!\s+(?:بين|من|الي)\s)', line[corridor.end():])):
            return 'private' if corridor else 'forbidden'
        if door:
            return 'required'
        if corridor:
            return 'corridor'
    return None


def _wall_doors(room, side):
    """Doors with a measured height and no overlapping window on this face."""
    _, origin, _ = T.edge(room, side)
    for door in room.get('doors') or []:
        if not isinstance(door, dict) or door.get('edge') != side:
            continue
        off, width, height = (door.get(k) for k in ('offset', 'width', 'height'))
        if not all(T.num(n) and n > T.EPS for n in (off, width, height)):
            continue
        if T.num(room.get('wall_h')) and height > room['wall_h'] + T.EPS:
            continue
        if any(isinstance(w, dict) and w.get('edge') == side and T.num(w.get('offset'))
               and T.num(w.get('width')) and w['width'] > 0
               and abs(w['offset'] - off) < (width + w['width']) / 2 - T.EPS
               and (not T.num(w.get('sill')) or w['sill'] < height - T.EPS)
               for w in room.get('windows') or []):
            continue
        yield origin + off - width / 2, origin + off + width / 2, height, door.get('id')


def _matching_door(a, b):
    """One physical aperture represented on both faces of the same wall.
    T.graph alone also admits one-sided doors and mere adjacency. T.EPS is
    the plan kernel's contact tolerance (0.0001 m), not a regulatory limit."""
    if not (T.enclosed(a) and T.enclosed(b)):
        return None
    for side, lo, hi in T.contact(a, b):
        other = T.OPPOSITE[side]
        if any(isinstance(r.get('walls'), list) and e not in r['walls'] for r, e in ((a, side), (b, other))):
            continue
        for p, q, h, first in _wall_doors(a, side):
            if p < lo - T.EPS or q > hi + T.EPS or q - p <= T.EPS:
                continue
            for u, v, k, second in _wall_doors(b, other):
                if (abs(p - u) <= T.EPS and abs(q - v) <= T.EPS and abs((q - p) - (v - u)) <= T.EPS
                        and abs(h - k) <= T.EPS):
                    return {'point_m': T.point_on(a, side, (p + q) / 2), 'width_m': q - p, 'height_m': h,
                            'edges': [side, other], 'door_ids': [first, second]}
    return None


def _floors_ar(n, written=False):
    """``written``: the object of «كتبتَ» or «يذكر» («دورًا واحدًا»، «دورين»)."""
    if written:
        return ar_count(n, 'دورًا واحدًا', 'دورين', 'أدوار', 'دورًا') if n < 100 else ar_count(n, 'دور واحد', '', 'أدوار', 'دورًا')
    return ar_count(n, 'دور واحد', 'دوران', 'أدوار', 'دورًا')


def _specified_route(request, rooms, links, majlis, dining, corridors):
    """Return a reason when the requested guest route is not demonstrated."""
    if request == 'required':
        if not any(_matching_door(rooms[m], rooms[dining]) for m in majlis):
            return 'طلبت بابًا مباشرًا بين المجلس وغرفة الطعام. تعذّر إثبات فتحة متطابقة الموضع والعرض والارتفاع على جانبي الجدار المشترك دون تعارض مع نافذة. افتح الباب بين المجلس وغرفة الطعام في الجدار المشترك بالمقاس نفسه من الجانبين، ثم أعِد الفحص.'
    elif request in ('private', 'forbidden') and any(T.portal(rooms[m], rooms[dining], True) for m in majlis):
        return 'طلبت عدم وجود باب مباشر بين المجلس وغرفة الطعام. تظهر فتحة على الجدار المشترك، راجعها وافصل المسار.'
    elif request in ('private', 'corridor'):
        # Only the guest circulation is allowed. An open family hall, an
        # inaccessible corridor, or two one-sided doors is insufficient.
        allowed = {i for i in corridors if is_guest_named(rooms[i]) or _role(rooms[i]) in GUEST_ENTRY_ROLES}
        own = allowed | set(majlis) | {dining}
        strict = {i: {j for j in links[i] if j in own and _matching_door(rooms[i], rooms[j])} for i in own}
        # The corridor still has to work when a separate door also exists.
        for m in majlis:
            strict[m].discard(dining)
        path = _path(strict, majlis, dining, allowed)
        if not path or len(path) < 3:
            return 'طلبت ممر ضيوف خاصًا. تعذّر إثبات مسار متصل بفتحات متطابقة من المجلس عبر ممر الضيوف إلى غرفة الطعام. اجعل أبواب الممر متقابلة بالمقاس نفسه من الجانبين، ثم أعِد الفحص.'


def _guest_rules(rooms, own, links, majlis, beds, guests, place, found, request):
    """B8 (G-20): guests reach the majlis without crossing the family.

    GUEST_PATH_THROUGH_BEDROOM, GUEST_PATH_THROUGH_FAMILY: the walk from the guest
    entrance to the majlis, the مقلط and the guest WC. SERVING_PATH_THROUGH_MAJLIS:
    the kitchen to the مقلط. MUQALLAT_NOT_BY_MAJLIS and WOMEN_MAJLIS_NO_WC."""
    mine = set(own)
    inside = {i for i in own if T.enclosed(rooms[i])}
    doors = T.has_doors(rooms)
    muqallat = [i for i in own if is_muqallat(rooms[i]) and i not in majlis]
    kitchens = [i for i in own if is_kitchen(rooms[i])]
    # Doors out of the dwelling: to a room of no dwelling (the common landing), and on a
    # floor at grade to the outside (a porch, a yard or the street).
    outer = {i for i in inside
             if any(j not in mine and _unit(rooms[j]) is None for j in links[i])
             or (place.ground and _exterior_doors(rooms[i], rooms))}
    entrance = {i for i in outer if is_majlis(rooms[i]) or (is_circulation(rooms[i]) and (
        is_guest_named(rooms[i]) or _role(rooms[i]) in GUEST_ENTRY_ROLES))}
    # The guests' own entrance beside another way in: one front door for all is never judged.
    if doors and majlis and entrance and outer - entrance:
        family = {i for i in inside if is_living(rooms[i]) or is_kitchen(rooms[i])}
        bedrooms = set(beds)
        crossed = defaultdict(list)
        for t in dict.fromkeys(majlis + muqallat + list(guests)):
            if t in outer or t not in inside:
                continue                      # its own door from outside
            if _path(links, entrance, t, inside - bedrooms - family):
                continue
            path = _path(links, entrance, t, inside - bedrooms)
            if path:
                crossed[('GUEST_PATH_THROUGH_FAMILY', tuple(i for i in path[1:-1] if i in family))].append(t)
                continue
            path = _path(links, entrance, t, inside)
            if path:
                crossed[('GUEST_PATH_THROUGH_BEDROOM', tuple(i for i in path[1:-1] if i in bedrooms))].append(t)
        for (code, through), targets in crossed.items():
            what = ' و'.join(_what(rooms[t]) for t in targets)
            if code == 'GUEST_PATH_THROUGH_BEDROOM':
                found.append(place.finding(
                    code, True,
                    'يصل الضيف من مدخل الضيوف إلى %s مرورًا بغرفة النوم %s. اجعل طريق الضيوف من مدخلهم لا يمر '
                    'بأي غرفة نوم.' % (what, _names(rooms, through)),
                    [rooms[i] for i in through + tuple(targets)]))
            else:
                found.append(place.finding(
                    code, False,
                    'يصل الضيف من مدخل الضيوف إلى %s مرورًا بـ%s، وهي من فراغات العائلة. اجعل طريق الضيوف من '
                    'مدخلهم إلى المجلس والمقلط ودورة مياه الضيوف لا يمر بصالة العائلة أو المطبخ.'
                    % (what, _names(rooms, through)), [rooms[i] for i in through + tuple(targets)]))
    # A shared wall is not a route. The check also applies to homes with
    # one front door. Without openings T.graph models adjacency only.
    shared = []
    if (doors or request) and majlis:
        shared = [i for i in own if i not in majlis
                  and (_role(rooms[i]) in ('dining', 'dining_room')
                       or _has(_name(rooms[i]), ('صاله الطعام', 'غرفه الطعام', 'dining room')))
                  and not _has(_name(rooms[i]), ('عائل', 'اسره', 'خاص', 'family', 'private'))]
        corridors = {i for i in inside if is_circulation(rooms[i])
                     and ('خاص' not in _name(rooms[i]) or (request in ('private', 'corridor') and is_guest_named(rooms[i])))
                     and not _has(_name(rooms[i]), ('عائل', 'اسره', 'خدم', 'نوم',
                                                   'private', 'family', 'service', 'bedroom'))
                     and not any(j in beds for j in links[i])}
        for dining in muqallat or shared:
            if request:
                reason = _specified_route(request, rooms, links, majlis, dining, corridors)
                if reason:
                    found.append(place.finding('MAJLIS_DINING_ACCESS', True, reason,
                                               [rooms[i] for i in majlis + [dining]], request=request))
                    continue
                if request == 'forbidden' and not doors:
                    found.append(place.finding('MAJLIS_DINING_ACCESS', True,
                                               'تعذّر التحقق من مسار الضيوف لغياب بيانات الأبواب.',
                                               [rooms[i] for i in majlis + [dining]], request=request))
                    continue
            if dining not in inside or _path(links, majlis, dining, corridors):
                continue
            nearest = min(majlis, key=lambda j: math.dist(T.centre(rooms[dining]), T.centre(rooms[j])))
            found.append(place.finding(
                'MAJLIS_DINING_ACCESS', True,
                'لا يوجد مسار ضيوف داخلي من %s إلى %s. أضف بابًا مباشرًا أو اربطهما ببهو ضيوف '
                'دون المرور بصالة العائلة أو المطبخ أو جناح النوم.'
                % (_named(rooms[nearest]), _named(rooms[dining])), [rooms[nearest], rooms[dining]], inferred_dining=not muqallat))
            if request == 'forbidden':
                found[-1].update(ar=place.ar + 'اربط المجلس بغرفة الطعام عبر ممر ضيوف دون باب مباشر.',
                                 inferred_dining=False)
    # Serving: from the kitchen to the مقلط without passing through the majlis.
    for m in muqallat if doors and majlis and kitchens else ():
        if m not in inside or (m in outer and any(k in outer for k in kitchens)):
            continue                          # served from outside (an outdoor kitchen, a yard door)
        if _path(links, [k for k in kitchens if k in inside], m, inside - set(majlis)):
            continue
        path = _path(links, [k for k in kitchens if k in inside], m, inside)
        through = [i for i in path[1:-1] if i in majlis] if path else []
        if through:
            found.append(place.finding(
                'SERVING_PATH_THROUGH_MAJLIS', False,
                'طريق التقديم من المطبخ %s إلى المقلط %s يمر بالمجلس %s. اجعل للمقلط بابًا من جهة المطبخ أو '
                'ممر خدمة لا يمر بالمجلس.' % (_named(rooms[path[0]]), _named(rooms[m]), _names(rooms, through)),
                [rooms[path[0]], rooms[m]] + [rooms[i] for i in through]))
    # The مقلط beside the majlis: a door between them or a shared wall.
    for m in muqallat if majlis and request not in ('private', 'corridor', 'forbidden') else ():
        if any(j in links[m] or T.shared_length(rooms[m], rooms[j]) >= SHARED_WALL_MIN_M - T.EPS for j in majlis):
            continue
        near = min(majlis, key=lambda j: math.dist(T.centre(rooms[m]), T.centre(rooms[j])))
        found.append(place.finding(
            'MUQALLAT_NOT_BY_MAJLIS', False,
            'المقلط %s لا يلاصق المجلس %s: لا باب بينهما ولا جدار مشترك. اجعل المقلط ملاصقًا للمجلس يُدخل إليه منه '
            'أو من بهو الضيوف.' % (_named(rooms[m]), _named(rooms[near])), [rooms[m], rooms[near]]))
    # The women's majlis beside another: a WC of its own.
    women = [i for i in majlis if is_women_majlis(rooms[i])]
    others = [i for i in majlis if i not in women]
    for w in women if others else ():
        lobbies = [z for z in links[w] if z in mine and is_circulation(rooms[z])
                   and not any(o in links[z] for o in others)]
        baths = [b for b in own if is_bath(rooms[b])]
        if any(_women_named(rooms[b]) or b in links[w] or any(b in links[z] for z in lobbies) for b in baths):
            continue
        found.append(place.finding(
            'WOMEN_MAJLIS_NO_WC', False,
            'مجلس النساء %s ليس له دورة مياه خاصة: لا دورة مياه تفتح عليه أو على مدخله، ولا دورة مياه للنساء. أضف '
            'دورة مياه تفتح على مجلس النساء أو على مدخله.' % _named(rooms[w]), [rooms[w]]))
    return bool(majlis and (muqallat or shared))


def _floor(rooms, own, place, wall_t, found, request=None):
    """The zoning of one dwelling on one floor; what the dwelling's counts need."""
    links = T.graph(rooms)
    nodes, by_room = _nodes(links)
    mine = set(own)
    majlis = [i for i in own if is_majlis(rooms[i])]
    beds = [i for i in own if is_bedroom(rooms[i])]
    baths = [i for i in own if is_bath(rooms[i])]
    named = [i for i in baths if is_guest_named(rooms[i])]
    guests = list(named)
    if majlis and not guests:
        # No bathroom named for guests: the one nearest the dwelling's door that is not an en-suite.
        entry = _entries(rooms, mine, nodes) or [(m, nodes[k]) for m in majlis for k in by_room.get(m, ())]
        walks = [(_walk(nodes, by_room, entry, b, mine), b) for b in baths
                 if not _bedroom_bath(b, mine, links, rooms)]
        walks = sorted((d, b) for d, b in walks if d is not None)
        guests = [walks[0][1]] if walks else []
    # The majlis and its guest WC: a walk through the entry, lobbies and corridors.
    through = {i for i in own if is_circulation(rooms[i]) or is_majlis(rooms[i])}
    for m in majlis:
        doors = [(m, nodes[k]) for k in by_room.get(m, ())]
        measured = []
        for wc in guests if doors else ():
            d = _walk(nodes, by_room, doors, wc, through)
            ends = [nodes[k] for k in by_room.get(wc, ())]
            if d is not None:
                measured.append((d, 'walk', wc))
            elif ends:
                measured.append((min(math.dist(p, q) for _, p in doors for q in ends), 'straight', wc))
        if measured and min(measured)[0] > GUEST_WC_MAX_M + 1e-6:
            d, how, wc = min(measured)
            found.append(place.finding(
                'GUEST_WC_FAR', True,
                'دورة مياه الضيوف %s تبعد نحو %s م عن باب المجلس %s (الحد %s م)، فيمشي الضيف داخل المسكن '
                'ليصلها. اجعلها تفتح على مدخل المسكن أو بهو الضيوف بجوار المجلس.'
                % (_named(rooms[wc]), _fmt(d), _named(rooms[m]), _fmt(GUEST_WC_MAX_M)),
                [rooms[m], rooms[wc]], distance_m=round(d, 2), measure=how, limit_m=GUEST_WC_MAX_M))
    # The guest zone: the majlis and the entry, lobby or corridor it opens off.
    told = set()
    for m in majlis:
        zone = [m] + [j for j in links[m] if j in mine and is_circulation(rooms[j])]
        for b in beds:
            into = [z for z in zone if b in links[z]]
            if into and b not in told:
                told.add(b)
                z = into[0]
                what = ('المجلس %s' % _named(rooms[z]) if z == m else
                        '%s، وعليه يفتح المجلس %s أيضًا' % (_named(rooms[z]), _named(rooms[m])))
                found.append(place.finding(
                    'BEDROOM_IN_GUEST_ZONE', True,
                    'باب غرفة النوم %s يفتح على %s، فغرفة النوم في منطقة الضيوف. اجعل غرف النوم على صالة '
                    'العائلة أو ممر خاص لا يستعمله الضيوف.' % (_named(rooms[b]), what), [rooms[b], rooms[z]]))
        for b in beds:
            length = T.shared_length(rooms[b], rooms[m])
            if length >= SHARED_WALL_MIN_M - T.EPS:
                found.append(place.finding(
                    'BEDROOM_WALL_MAJLIS', False,
                    'غرفة النوم %s تشارك المجلس %s جدارًا بطول %s م. افصل بينهما بفراغ آخر (خزانة أو حمام أو '
                    'ممر)، أو اذكر السبب في افتراضات التصميم.' % (_named(rooms[b]), _named(rooms[m]), _fmt(length)),
                    [rooms[b], rooms[m]], shared_m=round(length, 2)))
    has_pair = _guest_rules(rooms, own, links, majlis, beds, guests, place, found, request)
    # A flat's own corridor: rooms of the flat open off it. A villa's or house's
    # corridors, and a common corridor that only leads to the flats' doors, are
    # not measured.
    for c in own if not place.single else ():
        if is_corridor(rooms[c]) and any(j in mine and not is_circulation(rooms[j]) and not core_room(rooms[j])
                                         and _role(rooms[j]) not in SHAFT_ROLES for j in links[c]):
            clear = max(rooms[c]['rect'][2], rooms[c]['rect'][3]) - wall_t
            if clear > CORRIDOR_MAX_M + 1e-6:
                found.append(place.finding(
                    'LONG_CORRIDOR', False,
                    'الممر %s طوله الصافي نحو %s م (أكثر من %s م): ممر طويل يصفّ الغرف صفًا. قصّره، واجعل صالة '
                    'العائلة توزّع الغرف الخاصة.' % (_named(rooms[c]), _fmt(clear), _fmt(CORRIDOR_MAX_M)),
                    [rooms[c]], length_m=round(clear, 2), limit_m=CORRIDOR_MAX_M))
    return {'has_pair': has_pair, 'beds': [(rooms[b], _ensuite(b, mine, links, rooms), place) for b in beds],
            'living': [(rooms[i], place) for i in own if is_living(rooms[i])],
            'baths': len(baths), 'guest_baths': len(named), 'place': place, 'zoned': bool(beds or majlis)}


def _clear_area(room, wall_t):
    """A room's floor clear of its walls: its rect runs on the wall centrelines."""
    w, d = room['rect'][2], room['rect'][3]
    return max(0.0, w - wall_t) * max(0.0, d - wall_t)


def zoning_findings(building, brief=None):
    """(blocking, advisory) of every dwelling's zoning."""
    kind = _dwelling_kind(building, brief)
    if kind == 'other':
        return [], []
    single = kind == 'single'
    wall_t = building.get('wall_t') if T.num(building.get('wall_t')) and 0 < building['wall_t'] < 1 else 0.2
    by_template = defaultdict(list)
    for level in T.occupied_levels(building):
        by_template[level['template']].append(level)
    found, dwellings = [], defaultdict(list)
    request, names = _dining_request(brief), unit_names(building)
    for template, levels in by_template.items():
        rooms = T.rooms_of(building, template)
        for unit, own in _groups(rooms, single).items():
            here = []
            counts = _floor(rooms, own, _Place(template, levels, unit or None, single, names, building), wall_t, here, request)
            # A floor read as one dwelling for want of unit_ids is zoned only where
            # someone lives: not a basement car park, nor a lobby floor.
            if single or unit or counts['zoned']:
                found += here
                dwellings['house' if single else (template, unit)].append(counts)
    if request and not any(f['has_pair'] for floors in dwellings.values() for f in floors):
        found.append({'code': 'MAJLIS_DINING_ACCESS', 'blocking': True, 'request': request, 'rooms': [],
                      'ar': 'تعذّر التحقق من طلبك. لم نجد المجلس وغرفة طعام الضيوف معًا في الدور والمسكن نفسيهما. ضع المجلس وغرفة الطعام في الدور نفسه، أو غيّر الطلب.'})
    for floors in dwellings.values():
        beds = [b for counts in floors for b in counts['beds']]
        if not beds:
            continue
        masters = [b for b in beds if is_master(b[0])]
        if not masters and len(beds) >= MASTER_FROM_BEDROOMS:
            masters = [max(beds, key=lambda b: T.area(b[0]))]
        for room, ensuite, place in masters:
            if not ensuite:
                found.append(place.finding(
                    'MASTER_NO_ENSUITE', False,
                    'غرفة النوم الرئيسية %s بلا حمام خاص يُدخل إليه منها. أضف لها حمامًا خاصًا، وحمامًا آخر لبقية '
                    'غرف النوم.' % _named(room), [room]))
        living = [l for counts in floors for l in counts['living']]
        if masters and living:
            # The family's living room is the dwelling's largest room after the
            # majlis: never smaller than the master bedroom (round 5, 2026-12-07).
            master = max((b[0] for b in masters), key=lambda r: _clear_area(r, wall_t))
            room, place = max(living, key=lambda l: _clear_area(l[0], wall_t))
            area, master_area = _clear_area(room, wall_t), _clear_area(master, wall_t)
            if area < master_area - 0.05:
                found.append(place.finding(
                    'LIVING_SMALLER_THAN_MASTER', False,
                    'صالة العائلة %s صافيها نحو %s م²، وهي أصغر من غرفة النوم الرئيسية %s (نحو %s م²). اجعل '
                    'الصالة أكبر من غرفة النوم الرئيسية، أو اذكر السبب في افتراضات التصميم.'
                    % (_named(room), _fmt(area), _named(master), _fmt(master_area)),
                    [room, master], living_m2=round(area, 2), master_m2=round(master_area, 2)))
        guest = sum(c['guest_baths'] for c in floors)             # named only where one is drawn
        family = sum(c['baths'] for c in floors) - guest
        if len(beds) >= MASTER_FROM_BEDROOMS and family <= 1:
            place = floors[0]['place'] if not single else _Place(None, [], None, True)
            found.append(place.finding(
                'SINGLE_BATHROOM', False,
                'عدد غرف النوم في المسكن %d، و%s%s. اجعل لغرفة النوم الرئيسية '
                'حمامًا خاصًا، ولبقية الغرف حمامًا آخر.' % (len(beds), 'لها حمام واحد فقط' if family == 1 else 'لا حمام لها',
                                                          ' عدا دورة مياه الضيوف' if guest else ''),
                [b[0] for b in beds], bedrooms=len(beds), bathrooms=family))
    # An uploaded drawing records only the openings visible in the source.
    # For unnamed dining only, report the uncertainty without vetoing
    # a faithful transcription. Explicit guest dining still requires the route.
    from acs_validate import transcribed
    if transcribed(building):
        for item in found:
            if item['code'] == 'MAJLIS_DINING_ACCESS' and item.get('inferred_dining'):
                item['blocking'] = False
                item['ar'] = item['ar'].replace('لا يوجد مسار', 'لا يظهر في الرسم المرفوع مسار')
    return [f for f in found if f['blocking']], [f for f in found if not f['blocking']]


def check(building, brief=None):
    """(blocking, advisory) for every dwelling of the building, and, with the
    owner's ``brief``, for every storey he did not ask for."""
    if not isinstance(building, dict):
        return [], []
    blocking = storey_findings(building, brief) if isinstance(brief, str) and brief.strip() else []
    hard, advisory = zoning_findings(building, brief)
    return (blocking + hard)[:MAX_FINDINGS], advisory[:MAX_FINDINGS]


def summary_ar(blocking):
    return ['تنبيه تقسيم المسكن: ' + f['ar'] for f in blocking]


def main(argv):
    args = list(argv)
    brief = None
    if '--brief-file' in args:
        at = args.index('--brief-file')
        with open(args[at + 1], encoding='utf-8') as handle:
            brief = handle.read()
        del args[at:at + 2]
    path = args[0] if args else '/mnt/session/outputs'
    if os.path.isdir(path):
        path = os.path.join(path, 'building.json')
    with open(path, encoding='utf-8') as handle:
        building = json.load(handle)
    blocking, advisory = check(building, brief)
    print(json.dumps({'module': 'acs_dwelling_zoning', 'function': 'check', 'blocking': blocking,
                      'advisory': advisory}, ensure_ascii=False, indent=1))
    return 1 if blocking else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
