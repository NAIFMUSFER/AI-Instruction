"""Plot rules for residential concepts: buildable envelope, parking, basic layout checks.

ACS does not invent regulation. A plot rule is an input: the user states it,
or ACS applies a clearly labelled, editable default assumption that cites its
source. Every assumption is written in plain Arabic to ``meta.assumptions`` and
the resolved rules travel with the revision in ``meta.acs_plot_rules`` (a
server-derived block; the provider never authors it). Revisions without that
block keep their previous review unchanged.

Coordinates are the canonical plan's: x grows east, z grows south (north is
-Z), so the N edge of the land is z = 0 and the W edge is x = 0. With plot
rules the model's ``site`` is the land itself and every room sits inside the
buildable envelope (land minus setbacks, capped by the coverage ratio).

Defaults come from «اشتراطات إنشاء المباني السكنية» (Ministry of Municipalities
and Housing, July 2024). Values this file could not verify in that source are
marked ``unverified`` and are still disclosed as assumptions. Nothing here is
a compliance certificate: structure, fire code, MEP and municipal approval are
out of scope.
"""
from __future__ import annotations

import copy
import math
import re
from bisect import bisect_left

from acs_api_errors import ar_count, unit_ar, unit_names
from acs_geometry_contract import core_room, stair_room
from acs_storey_names import BASEMENT_NOUN

SCHEMA = 'acs.plot-rules/1'
META_KEY = 'acs_plot_rules'
SIDES = ('N', 'E', 'S', 'W')
OPPOSITE = {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}
SIDE_AR = {'N': 'الشمال', 'E': 'الشرق', 'S': 'الجنوب', 'W': 'الغرب'}
PLACEMENTS = ('front_setback', 'pilotis', 'none')
POSITIONS = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW', 'center')
POSITION_AR = {'N': 'شمال', 'NE': 'الشمال الشرقي من', 'E': 'شرق', 'SE': 'الجنوب الشرقي من', 'S': 'جنوب',
               'SW': 'الجنوب الغربي من', 'W': 'غرب', 'NW': 'الشمال الغربي من', 'center': 'وسط'}
APARTMENTS, VILLA = 'apartments', 'villa'
# B10 (plans study G-10): a villa with units, «فيلا دورين والدور الأول شقتين للإيجار» or
# «الملحق شقة للإيجار» (acs_residential_access.VILLA_WITH_UNITS). The land keeps the
# villa's rules (setbacks, coverage); its parking is the villa's and one space for every
# other unit, and its frontage is told against the clause that allows the units.
VILLA_UNITS = 'villa_with_units'
EPS = 0.01  # metres: drawing tolerance, not a regulatory allowance

MOMAH_URL = ('https://momah.gov.sa/sites/default/files/2024-07/'
             'ashtratat%20a%27nsha%20almbany%20alsknyt%20almnshwrt%20%60ly%20mwq%60%20alwzart%20.pdf')
SOURCE = {'id': 'momah_residential_2024',
          'title': 'اشتراطات إنشاء المباني السكنية — وزارة البلديات والإسكان (يوليو 2024)',
          'url': MOMAH_URL, 'retrieved': '2026-11-26'}

# Defaults by dwelling type. ``ref`` is the clause in SOURCE; ``None`` = unverified.
# Clause numbers are written as the Ministry text prints them (FB-09, D1-61): the villa
# section is 1-4 and the apartment section 2-4 (the text itself refers to «البند 1-4»).
# The general items at the head of chapter 4 have no section number of their own.
# ``coverage`` is the ground floor's ratio; ``coverage_upper`` the ratio the same section
# gives the storeys above it (D1-62): 2-4 (2) the first and typical floors of an apartment
# building, 1-4 (2) a villa's first floor only (``coverage_upper_top`` is that storey).
DEFAULTS = {
    APARTMENTS: {
        'front_min_m': 3.0, 'front_ref': 'البند 2-4 (4): خمس عرض الشارع ولا يقل عن 3 م',
        'street_min_m': 2.0, 'street_ref': 'البند 2-4 (4): الشوارع الخلفية والجانبية خمس عرض الشارع ولا يقل عن 2 م',
        'neighbor_m': 2.0, 'neighbor_tall_m': 3.0,
        'neighbor_ref': 'البند 2-4 (4): المجاورون 2 م حتى خمسة أدوار و3 م لما زاد',
        'coverage': 0.65, 'coverage_ref': 'البند 2-4 (1): الدور الأرضي حتى 65٪ من مساحة الأرض',
        'coverage_upper': 0.75, 'coverage_upper_top': None,
        'coverage_upper_ref': 'البند 2-4 (2): الدور الأول والأدوار المتكررة حتى 75٪ من مساحة الأرض',
        'parking_per_unit': 1.5, 'parking_ref': 'البند 2-4 (6): 1.5 موقف لكل شقة داخل حدود الملكية',
    },
    VILLA: {
        'front_min_m': 3.0, 'front_wide_m': 6.0,
        'front_ref': 'البند 1-4 (4، 5): خمس عرض الشارع ولا يقل عن 3 م، و6 م للشوارع 30 م فأكثر',
        'street_min_m': 2.0, 'street_ref': 'البند 1-4 (4): الشوارع الخلفية والجانبية خمس عرض الشارع ولا يقل عن 2 م',
        'neighbor_m': 1.5, 'neighbor_tall_m': 1.5, 'neighbor_ref': 'البند 1-4 (4): جهة المجاورين لا يقل عن 1.5 م',
        'coverage': 0.75, 'coverage_ref': 'البند 1-4 (1): الدور الأرضي حتى 75٪ من مساحة الأرض',
        'coverage_upper': 0.75, 'coverage_upper_top': 1,
        'coverage_upper_ref': 'البند 1-4 (2): الدور الأول حتى 75٪ من مساحة الأرض',
        'parking_ref': 'البند 1-4 (14): موقف لكل فيلا حتى 400 م² وموقفان لما زاد',
    },
}
VILLA_UNITS_REF = ('البند 1-4 (11): يُسمح بعد موافقة الأمانة أو البلدية بفصل أدوار الفيلا بحيث يكون كل دور وحدة '
                   'سكنية مستقلة لها مدخل مستقل، بشرط موقف لكل وحدة داخل حدود الملكية، وألا يقل عرض القطعة على '
                   'الشارع عن 12 م للفلل المنفصلة و10 م للمتصلة وشبه المتصلة')
ANNEX_UNIT_REF = 'البند 1-4 (3): الملحق العلوي المستخدم وحدة سكنية مستقلة يلزمه موقف إضافي داخل حدود الملكية'
VILLA_UNITS_FRONTAGE_M, VILLA_UNITS_FRONTAGE_ATTACHED_M = 12.0, 10.0
CHAPTER4_AR = 'من الفصل 4 (متطلبات التنظيم المكاني)'
PILOTIS_REF = ('البند 5 ' + CHAPTER4_AR + ': يسمح بأن يكون الدور الأرضي مواقف في العمائر متعددة الأدوار '
               'بارتفاع لا يقل عن 2.5 م')
FRONT_PARKING_REF = ('البند 8 ' + CHAPTER4_AR + ' والبند 1-4 (11): يسمح بإلغاء السور الأمامي لتكون مساحة '
                     'الارتداد مواقف')
def coverage_text(d):
    """The default ratios with their clauses: «65٪ للدور الأرضي و75٪ … — البند 2-4 (1)…، والبند 2-4 (2)…»."""
    upper = 'للدور الأول' if d['coverage_upper_top'] == 1 else 'للدور الأول والأدوار المتكررة'
    return (_fmt(d['coverage'] * 100) + '٪ للدور الأرضي و' + _fmt(d['coverage_upper'] * 100) + '٪ ' + upper
            + ' — ' + d['coverage_ref'] + '، و' + d['coverage_upper_ref'])


def coverage_limit(rules, index):
    """(ratio, ref) for the storey at ``index``: ref is the clause when the Ministry text
    gives that storey its ratio, None when the ground ratio is applied as an assumption.

    The user's own ratio is theirs for every storey. A default ratio is the section's:
    the ground floor's, and the storeys above it the section gives a ratio (D1-62). A
    stamp written before the upper ratio was stored takes it from the same defaults.
    """
    ground = rules['max_coverage']
    if type(index) is int and index == 0:
        return ground, 'ground'
    if rules.get('coverage_source') != 'default' or type(index) is not int or index < 1:
        return ground, None
    d = DEFAULTS.get(VILLA if rules.get('dwelling') == VILLA_UNITS else rules.get('dwelling'))
    if not d:
        return ground, None
    upper = rules.get('max_coverage_upper', d['coverage_upper'])
    if not _num(upper) or (d['coverage_upper_top'] is not None and index > d['coverage_upper_top']):
        return ground, None
    return upper, d['coverage_upper_ref']

STREET_PART = 5                 # the clauses' «خمس عرض الشارع»: a street's setback is this part of its width
VILLA_ONE_CAR_M2 = 400.0        # clause 1-4 (14): one space for a villa up to this plot, two above it
ASSUMED_STREET_WIDTH_M = 15.0   # unverified: used only when the street width is unknown
WIDE_STREET_M = 30.0
STALL_W, STALL_D = 2.5, 5.5     # unverified common stall size, perpendicular to the street
STALL_SIDE_MIN_M = 1.8          # a side shorter than this is read as no stall (a sign, a painted line)
PATH_W = 1.5                    # assumption: pedestrian path to the entrance through the parking row
PILOTIS_M2_PER_STALL = 25.0     # unverified planning ratio including the aisle
CORE_M2 = 20.0                  # assumption: stairs and landing allowance per floor (preflight only)
PILOTIS_CORE_M2 = 30.0          # assumption: lobby and stairs on a pilotis ground floor
UNIT_AREA_TOLERANCE = 0.25      # assumption: the option estimate is coarse
ENTRY_MAJLIS_MAX_M = 5.0        # assumption: door-to-door distance for "next to the majlis"
ENTRY_BEDROOM_MIN_M = 3.0       # assumption: a bedroom door closer than this "faces" the entry
LANDING_MAX_M = 6.0             # assumption: a landing lobby, not a corridor
LANDING_HALL_RATIO = 2.0        # assumption: a landing hall is at most twice as long as wide
MIN_ENVELOPE_M = 3.0
# Live QA 2026-12-10 (H1): a villa asked for 2 m side setbacks had its walls' outer faces
# 1.90 m from the plot line, and the site check passed. A setback is measured to the
# outer face of the exterior wall. Room rects run on wall centrelines (acs_room_dimensions),
# so the rects must stay half an exterior wall inside the land less its setbacks:
# rules['envelope_faces'] is that land less its setbacks (what the owner reads), and
# rules['envelope'] the rectangle the planners fill, inset by half of ENVELOPE_WALL_T,
# the wall the planners build with (acs_floor_program.WALL_T). Every check measures
# a building with its own exterior wall (wall_half). Rules saved before this hold the
# land less its setbacks as 'envelope' (face_envelope reads both) and keep their own
# measure, to the wall's centreline, as a saved version was checked when it was made
# (face_sides): default_check, which measures a version without saved rules, measures
# to the outer face the sides whose setback the owner stated in his brief.
ENVELOPE_WALL_T = 0.2
DEFAULT_WALL_T = 0.15   # acs_room_dimensions.DEFAULT_WALL_T: the drafting's fallback when a model states none
HABITABLE = {'bedroom', 'living', 'majlis', 'kitchen', 'dining', 'office', 'family'}
_ALLOWED = {'streets', 'street_width_m', 'street_widths_m', 'setbacks_m', 'max_coverage', 'parking', 'landing_entries'}
# A plot fronts one to four streets (owner 2026-12-08: «أرض على شارع أو شارعين أو أكثر»).
# streets[0] is the front: the entrance, the parking row and the front setback face it.
# Each street may state its own width (street_widths_m); street_width_m stays the front's.
MAX_STREETS = 4
ORDINAL_AR = {1: 'الثاني', 2: 'الثالث', 3: 'الرابع'}


class _Error(ValueError):
    pass


def _plan_error(code, message):
    from acs_plan_review import PlanError
    return PlanError(code, message)


def _num(value):
    return type(value) in (int, float) and math.isfinite(value)


def _fmt(value):
    value = round(float(value), 2)
    return str(int(value)) if value == int(value) else str(value)


# ── input ────────────────────────────────────────────────────────────────────
def validate_input(plot):
    """Strict, bounded copy of the client's plot block. Raises PlanError."""
    def bad(message='بيانات الأرض غير صالحة. راجع جهة الشارع والارتدادات والمواقف.'):
        return _plan_error('INVALID_PLOT_RULES', message)
    if not isinstance(plot, dict) or set(plot) - _ALLOWED:
        raise bad()
    streets = plot.get('streets', [])
    if (not isinstance(streets, list) or len(streets) > MAX_STREETS or len(set(streets)) != len(streets)
            or any(s not in SIDES for s in streets)):
        raise bad('اختر من شارع واحد إلى أربعة شوارع، كل شارع على جهة مختلفة.')
    width = plot.get('street_width_m')
    if width is not None and (not _num(width) or not 4 <= width <= 120):
        raise bad('عرض الشارع يجب أن يكون بين 4 و120 م.')
    given = plot.get('street_widths_m', {})
    if not isinstance(given, dict) or set(given) - set(streets):
        raise bad('عرض كل شارع يُذكر لجهة فيها شارع.')
    for value in given.values():
        if value is not None and (not _num(value) or not 4 <= value <= 120):
            raise bad('عرض الشارع يجب أن يكون بين 4 و120 م.')
    if streets and given.get(streets[0]) is not None:
        if width is not None and given[streets[0]] != width:
            raise bad('عرض الشارع الأمامي مذكور بقيمتين مختلفتين.')
        width = given[streets[0]]
    widths = {s: given.get(s) for s in streets}
    if streets:
        widths[streets[0]] = width
    setbacks = plot.get('setbacks_m', {})
    if not isinstance(setbacks, dict) or set(setbacks) - set(SIDES):
        raise bad()
    for value in setbacks.values():
        if value is not None and (not _num(value) or not 0 <= value <= 30):
            raise bad('كل ارتداد يجب أن يكون بين 0 و30 م.')
    coverage = plot.get('max_coverage')
    if coverage is not None and (not _num(coverage) or not 0.2 <= coverage <= 1):
        raise bad('نسبة البناء يجب أن تكون بين 20٪ و100٪.')
    parking = plot.get('parking', {})
    if not isinstance(parking, dict) or set(parking) - {'placement', 'count'}:
        raise bad()
    placement = parking.get('placement', 'front_setback')
    count = parking.get('count')
    if placement not in PLACEMENTS or (count is not None and (type(count) is not int or not 0 <= count <= 500)):
        raise bad('اختر مكان المواقف وعددًا صحيحًا من 0 إلى 500.')
    landing = plot.get('landing_entries', False)
    if type(landing) is not bool:
        raise bad()
    return {'streets': list(streets), 'street_width_m': width, 'street_widths_m': widths,
            'setbacks_m': {s: setbacks.get(s) for s in SIDES},
            'max_coverage': coverage, 'parking': {'placement': placement, 'count': count},
            'landing_entries': landing}


def _confirmed(requirements, metric, role=None):
    values = {r.get('expected') for r in requirements or [] if isinstance(r, dict)
              and r.get('metric') == metric and (role is None or r.get('role') == role)
              and r.get('expected') is not None}
    return values.pop() if len(values) == 1 else None


def _normal(text):
    text = text.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا').replace('ة', 'ه')
    return re.sub('[ـً-ْ]', '', text)


_LANDING = re.compile(r'(?:مدخل|مداخل|باب|ابواب)\s+(?:كل\s+)?(?:ال)?(?:شقه|شقق)[^\n.]{0,30}?'
                      r'(?:بسطه|ردهه|صاله)\s+(?:ال)?(?:درج|سلم)')
_ZONING = (re.compile(r'(?:غرف\s+)?(?:ال)?نوم[^\n.]{0,25}?(?:بعيد|منفصل|معزول)[^\n.]{0,25}?(?:مدخل|ضيوف|مجلس)'),
           re.compile(r'خصوصيه\s+(?:ال)?ضيوف'),
           re.compile(r'(?:ال)?مجلس[^\n.]{0,20}?(?:عند|قرب|بجانب|جنب|قريب\s+من)\s+(?:ال)?مدخل'))


def landing_requested(brief):
    return bool(isinstance(brief, str) and _LANDING.search(_normal(brief)))


def zoning_requested(brief):
    text = _normal(brief) if isinstance(brief, str) else ''
    return any(p.search(text) for p in _ZONING)


# «يدخل ضيف المجلس من الشرق»، «مدخل الضيوف»، «باب خاص للمجلس»: guests get a door of their own.
_GUEST_ENTRY = (re.compile(r'(?:يدخل|مدخل|باب|بوابه)\s+(?:خاص\s+)?(?:لل|ال)?(?:ضيف|ضيوف|مجلس)'),
                re.compile(r'(?:ال)?(?:ضيف|ضيوف)\s+(?:ال)?مجلس\s+(?:من|عبر)'))


# The side is read from a guest word (ضيف، ضيوف، مجلس) over words of its own clause: no
# comma, no family or main entrance, no other door between, and «يطل من الشمال» is a view,
# not a way in. The guests' own entry words are read first: «مجلس كبير يطل من الشمال،
# وباب خاص للضيوف من الشرق» is the east, «مجلس رجال، والمدخل من الشمال، وباب خاص للمجلس»
# none. acs_brief_check reads the guests' row the same way (guest_side_reading over its
# own plain text), and brief-program.mjs (guestSideReading) is its twin.
_GUEST_WORD = re.compile(r'ضيف|ضيوف|مجلس')
_GUEST_SIDE = re.compile(r'(?:ضيف|ضيوف|مجلس)(?P<gap>[^\n.]{0,25}?)من\s+(?:ال)?(?P<side>شمال|شرق|جنوب|غرب)')
_GUEST_GAP = re.compile(r'[،,؛;]|عائل|اسر|اهل|رئيسي|تدخل|[يت]طل|مطل|[يت]شرف|(?<![\w])و?(?:ال)?(?:مدخل|باب)(?![\w])')
_SIDE_WORD = {'شمال': 'N', 'شرق': 'E', 'جنوب': 'S', 'غرب': 'W'}


def guest_entrance_requested(brief):
    text = _normal(brief) if isinstance(brief, str) else ''
    return any(p.search(text) for p in _GUEST_ENTRY)


def guest_side_reading(text):
    """(start, end, side) of the guests' side in normalised ``text``, or None: from the
    guests' entry words first, then from the first guest word, over its own clause."""
    if not isinstance(text, str) or not any(p.search(text) for p in _GUEST_ENTRY):
        return None
    entries = sorted({_GUEST_WORD.search(text, m.start(), m.end()).start() for p in _GUEST_ENTRY
                      for m in p.finditer(text)})
    for start in entries + [w.start() for w in _GUEST_WORD.finditer(text)]:
        m = _GUEST_SIDE.match(text, start)
        if m and not _GUEST_GAP.search(m.group('gap')):
            return m.start(), m.end(), _SIDE_WORD[m.group('side')]
    return None


def guest_entrance_side(brief):
    """The side guests come in from («يدخل ضيف المجلس من الشرق» -> 'E'), or None."""
    found = guest_side_reading(_normal(brief)) if isinstance(brief, str) else None
    return found[2] if found else None


# The form appends «نوع المشروع: سكني / عمارة / فيلا» to every residential
# brief; that category label names both kinds and says nothing about this one.
_TYPE_LINE = re.compile(r'(?m)^\s*نوع المشروع:.*$')


def dwelling(brief, requirements, chosen=None):
    """The dwelling the land's rules are read for. ``chosen``: the type he picked (building_type),
    which his words do not change: «مبنى سكني لعائلة، نسكن الآن في شقة بعمارة» under «فيلا» is a villa."""
    from acs_residential_access import SINGLE_DWELLING, VILLA_WITH_UNITS, _brief_says, names_block
    text = _TYPE_LINE.sub(' ', brief) if isinstance(brief, str) else None
    said = _brief_says(text) if text is not None else None
    if said == VILLA_WITH_UNITS:
        # «عمارة: فيلا للمالك وشقتين للإيجار» is an apartment building on its own rules.
        return APARTMENTS if names_block(text) else VILLA_UNITS
    units = _confirmed(requirements, 'unit_count')
    if chosen in ('villa', 'apartment'):
        return VILLA if chosen == 'villa' and units in (None, 1) else APARTMENTS
    if said == SINGLE_DWELLING and units in (None, 1):
        return VILLA
    if said is None and units == 1:
        return VILLA
    return APARTMENTS


def as_drawn_type(kind, brief, rows):
    """``rows`` as the review of a plan whose meta.type is ``kind`` reads them: a type that names
    one villa or house counts one unit, unless the owner confirmed a count or his words tell a
    villa with units. One rule for the review (default_check) and for what a designer is told
    before he draws (acs_design_rules)."""
    words = set(re.findall(r'[^\W\d_]+', str(kind or '').lower()))
    if words & {'villa', 'villas', 'house', 'houses', 'townhouse', 'فيلا', 'منزل', 'بيت'} \
            and _confirmed(rows, 'unit_count') is None and villa_units(brief, rows) is None:
        return rows + [{'metric': 'unit_count', 'expected': 1}]
    return rows


def villa_cars(area):
    """The spaces a villa keeps on a plot of ``area`` m² (clause 1-4 (14))."""
    return 1 if area <= VILLA_ONE_CAR_M2 + 1e-9 else 2


def _flats_words(n, after=False):
    """``after``: the count follows a verb or a preposition («لا تكفي شقتين»)."""
    return ar_count(n, 'شقة واحدة', 'شقتين' if after else 'شقتان', 'شقق', 'شقة')


def _stalls_words(n):
    return ar_count(n, 'موقف واحد', 'موقفان', 'مواقف', 'موقفًا')


def _floors_words(n, after=False):
    return ar_count(n, 'دور واحد', 'دورين' if after else 'دوران', 'أدوار', 'دورًا')


def villa_units(brief, requirements):
    """The units of a villa with units, or None for any other brief: {'flats', 'annex',
    'split', 'units', 'source'}. The flats are read from the brief (acs_residential_access.
    villa_units); a flats count the owner confirmed in step ١ («عدد الشقق») wins, and
    ``source`` says which. ``units`` adds the owner's dwelling unless the whole villa is
    divided into flats (``split``)."""
    from acs_residential_access import villa_units as read
    found = read(_TYPE_LINE.sub(' ', brief)) if isinstance(brief, str) else None
    if found is None:
        return None
    from acs_brief_check import read_by_ai
    if read_by_ai(requirements):          # the number is his list's, whatever his first words were
        said = [r['expected'] for r in (r.get('least') or r for r in requirements if isinstance(r, dict)) if r.get('metric') in (
            'unit_count', 'stated_units_per_level') and type(r.get('expected')) is int]
        if not said:
            return None
        found = dict(found, flats=max(said))
    given = _confirmed(requirements, 'unit_count')
    flats, source = (given, 'user') if type(given) is int and given >= 1 else (found['flats'], 'brief')
    return dict(found, flats=flats, source=source, units=flats + (0 if found['split'] else 1))


def villa_units_text(found):
    """«مسكن المالك وشقتان (منها الملحق)» / «الفيلا مقسومة 4 شقق»."""
    if found['split']:
        return 'الفيلا مقسومة ' + _flats_words(found['flats'])
    if found['annex'] and found['flats'] == 1:
        return 'مسكن المالك وشقة الملحق'
    return 'مسكن المالك و' + _flats_words(found['flats']) + ('، منها شقة الملحق' if found['annex'] else '')


def villa_units_frontage_note(frontage):
    """The frontage told against clause 1-4 (11), or '' when it is 12 m or more."""
    if frontage >= VILLA_UNITS_FRONTAGE_M - EPS:
        return ''
    return ('عرض الأرض على الشارع ' + _fmt(frontage) + ' م، أقل من ' + _fmt(VILLA_UNITS_FRONTAGE_M)
            + ' م التي يشترطها البند لفصل الفيلا المنفصلة إلى وحدات سكنية (' + _fmt(VILLA_UNITS_FRONTAGE_ATTACHED_M)
            + ' م للفلل المتصلة وشبه المتصلة)'
            + ('. هل الفيلا متصلة أو شبه متصلة؟ إن لم تكن فتحقق من الأمانة أو البلدية قبل اعتماد الشقق.'
               if frontage >= VILLA_UNITS_FRONTAGE_ATTACHED_M - EPS else
               '، وأقل من ' + _fmt(VILLA_UNITS_FRONTAGE_ATTACHED_M) + ' م للمتصلة؛ قد لا تُقبل الوحدات المستقلة على هذه '
               'الأرض، فتحقق من الأمانة أو البلدية قبل اعتماد الشقق.')
            + ' — ' + VILLA_UNITS_REF + '.')


def unit_area_estimate(option, requirements, brief):
    """The residential option card's per-flat estimate (residential-program.mjs).

    Same formula as ``residentialOptions``; a parity test keeps them in sync.
    Only for a confirmed per-flat card program (the brief names the option).
    """
    if option not in ('A', 'B', 'C') or not isinstance(brief, str) or 'الخيار المختار' not in brief:
        return None
    count = {role: _confirmed(requirements, 'room_count_per_unit', role)
             for role in ('bedroom', 'bathroom', 'majlis', 'living', 'kitchen')}
    if any(type(count[r]) is not int for r in ('bedroom', 'bathroom')):
        return None
    majlis = count['majlis'] if type(count['majlis']) is int else 0
    living = 24 if option == 'A' else 18
    estimate = (count['bedroom'] * 12 + living + 10 + count['bathroom'] * 4.5 + majlis * 18 + 10) * 1.15
    return int(math.floor(estimate + 0.5))  # Math.round for positive values


# ── resolution ───────────────────────────────────────────────────────────────
def _from_program(p, program):
    """Fill what the plot block leaves empty from a confirmed brief program.

    The plot block's own values win (the owner set them in step 01); the
    program's stated street sides, street width, setbacks and parking count are
    the owner's words too, so they are inputs, not assumptions."""
    if not isinstance(program, dict):
        return p
    site, parking = program.get('site') or {}, program.get('parking') or {}
    out = dict(p, setbacks_m=dict(p['setbacks_m']), parking=dict(p['parking']),
               street_widths_m=dict(p.get('street_widths_m') or {}))
    if not out['streets'] and site.get('street_sides'):
        out['streets'] = [s for s in site['street_sides'] if s in SIDES][:MAX_STREETS]
    stated = site.get('street_widths_m') if isinstance(site.get('street_widths_m'), dict) else {}
    front = out['streets'][0] if out['streets'] else None
    if out['street_width_m'] is None and _num(site.get('street_width_m')):
        out['street_width_m'] = site['street_width_m']
    elif out['street_width_m'] is None and front is not None and _num(stated.get(front)):
        out['street_width_m'] = stated[front]
    for side in out['streets']:
        if out['street_widths_m'].get(side) is None and side != front and _num(stated.get(side)):
            out['street_widths_m'][side] = stated[side]
    if front is not None:
        out['street_widths_m'][front] = out['street_width_m']
    for side in SIDES:
        given = (site.get('setbacks_m') or {}).get(side)
        if out['setbacks_m'][side] is None and _num(given):
            out['setbacks_m'][side] = given
    if out['parking']['count'] is None and type(parking.get('count')) is int:
        out['parking']['count'] = parking['count']
    return out


# ── the street and setbacks the brief states (live job f5637e48) ─────────────
# «والمدخل من الشمال على شارع بعرض 15 م. الارتداد 6 م من الشارع و2 م من الجوانب والخلف»
# reached a quick generation's plot rules as nothing: the street was assumed north and
# 15 m wide, the setbacks 3 m and 1.5 m. The brief's own words now fill what the plot
# block and the confirmed program leave empty, as the owner's values. The member page
# reads them alike before the paid step (public/app/core/plot-rules.mjs briefPlot; the
# cases are shared in tests/remediation/fixtures/plot_rules/brief_plot.json).
_SIDE_NAMED = r'(?P<side>شمال|جنوب|شرق|غرب)(?:يه|ي|ا)?(?![ء-ي])'
_STREET_WORD = r'(?<![ء-ي])[وفبل]{0,2}(?:ال)?شارع(?![ء-ي])'
_STREET_UNIT = r'(?:مترا?|امتار|م(?![ء-ي]))'
_STREET_SAID = r'(?:بعرض|عرضه|عرضها|عرض)\s*[:=]?\s*'
# «الشارع من الشمال», «شارع شمالي», «الشارع جنوب الأرض», «جهة الشارع: جنوب»,
# «الشارع بعرض 15 م من الجهة الشمالية».
_STREET_THEN_SIDE = re.compile(
    _STREET_WORD + r'(?:\s+(?:' + _STREET_SAID + r'\d+(?:\.\d+)?\s*' + _STREET_UNIT + r'?|\d+(?:\.\d+)?\s*'
    + _STREET_UNIT + r'))?(?:\s*[:：]\s*|\s+)(?:(?:من|في|علي|على|عند)\s+)?(?:(?:ال)?(?:جهه|ناحيه)\s+)?(?:ال)?'
    + _SIDE_NAMED)
# «المدخل من الشمال على شارع», «الواجهة الشمالية على الشارع».
_SIDE_THEN_STREET = re.compile(r'(?<![ء-ي])[وب]?(?:ال)?' + _SIDE_NAMED + r'\s+(?:(?:مطل\S*|يطل|تطل)\s+)?(?:علي|على)\s+'
                               + _STREET_WORD)
# A direct boundary description, e.g. «شمالها شارع ١٨ م».
_BOUNDARY_STREET = re.compile(r'(?<![ء-ي])[و]?(?P<side>شمال|جنوب|شرق|غرب)ها\s+' + _STREET_WORD)
# The street's width: «شارع بعرض 15 م», «الشارع جنوب الأرض بعرض 15 متر» (a few words of where
# it runs first, as local-apartment.mjs withoutStreetWidth reads them), «شارع 15 م».
_STREET_WIDTH = re.compile(
    _STREET_WORD + r'(?P<where>(?:\s+(?!(?:ال)?(?:مبني|عماره|بناء|بنايه)(?![ء-ي])|(?:ب|و)?عرض)[ء-ي]+){0,4})\s+'
    + _STREET_SAID + r'(?P<n>\d+(?:\.\d+)?)\s*' + _STREET_UNIT + r'?')
_STREET_BARE_WIDTH = re.compile(_STREET_WORD + r'(?:\s+(?:ال)?(?:شمال|جنوب|شرق|غرب)ي)?\s+(?P<n>\d+(?:\.\d+)?)\s*' + _STREET_UNIT + r'(?![\d²])')


def _street_token(match, last=False):
    """Where the word «شارع» of a match starts: a side and a width of one street share it."""
    text = match.group(0)
    return match.start() + (text.rindex('شارع') if last else text.index('شارع'))


# A number beside «الشارع» can be another thing's: «يبعد عن الشارع 6 أمتار»، «بين البيت والشارع 4 متر»،
# «واجهتها على الشارع 20 متر»، «البوابة على الشارع بعرض 6 م». Whole words only: «بعدد» and «تركيب» are no
# distance, and «عن» is one only of the street or a neighbour («الأرض عبارة عن 20 × 30»).
_APART = re.compile(r'(?<![ء-ي])[وف]?(?:بين|عن\s+(?=\S*(?:شارع|طريق|جار|جيران|سور|حد))|[تين]?ا?بعد(?:ها|ه|وا)?'
                    r'|بعيد[هة]?|(?:ال)?مساف(?:ه|ات)|خل(?:ي|وا|و)|[اتين]?تر(?:ك|كوا|كو))(?![ء-ي])|(?<![ء-ي])[وف]?(?:عن|عدا|الا|باستثناء)\s+(?:ال)?$')
_STREET_OPENS = re.compile(r'(?:^|[\n،,؛:(]|\.(?!\d)|\sو|(?<![ء-ي])[وب]?عرض)\s*$')
_ON_THE_STREET = re.compile(r'(?<![ء-ي])[وفبل]*(?:ال|لل)?(?:بواب|باب|ابواب|مدخل|مداخل|محل|معرض|معارض|واجه|سور|حوش|كراج|قراج|جراج|موقف|مواقف'
                            r'|ارض|قطع|ضلع|طول|عرض|مظل|غرف|مجلس|ملحق|حديق|رصيف|ممر)')
_NO_SETBACK_M = 12.0     # after setbacks in one sentence «الشارع الشمالي 15 م» is a street; «والشارع 6 م» may be one more setback


def _surely_a_width(low, token, said, value):
    """Whether the metres after the word «شارع» at ``token`` can only be the street's width. ``said``: the
    words name a width («بعرض 15 م»). «شارع شمالي 15 م» is one unless a distance opens its clause;
    «الشارع 15 م» only as a statement of its own, where the sentence tells no distance before it or the
    number is too large for one more; and «على الشارع الشمالي بعرض 15 م» where nothing else named in the
    clause may have that width."""
    before = low[max(0, token - 160):token]
    clause, sentence = (re.split(ends, before)[-1] for ends in (r'\.(?!\d)|[\n؛،,]', r'\.(?!\d)|[\n؛]'))
    apart, large = _APART.search(clause), value >= _NO_SETBACK_M
    if before[-2:] not in ('ال', 'لل'):
        return said or not apart and (large or 'ارتداد' not in clause)
    if before[-2:] == 'ال' and _STREET_OPENS.search(before[:-2]):
        return said or not apart and (large or 'ارتداد' not in sentence and not _APART.search(sentence))
    return said and not apart and 'ارتداد' not in clause and not _ON_THE_STREET.search(clause)


def brief_streets(brief, sure=False):
    """(sides, widths, loose) the brief states for the land's streets. ``sure``: only the widths that
    can be nothing else (_surely_a_width), for a comparison with a box (field_conflicts).

    ``sides``: N/E/S/W in the order the brief first names them (the first is the
    entrance street); ``widths``: {side: metres} of a width said with its side;
    ``loose``: the one width said of a street with no side, or None (none, or two
    different ones). A side or width said twice differently is not read."""
    if not isinstance(brief, str) or not brief.strip():
        return [], {}, None
    from acs_brief_check import plain
    low = plain(brief)
    named = []
    for pattern, last in ((_STREET_THEN_SIDE, False), (_SIDE_THEN_STREET, True), (_BOUNDARY_STREET, True)):
        for m in pattern.finditer(low):
            named.append((m.start(), _street_token(m, last), _SIDE_WORD[m.group('side')]))
    sides, at = [], {}
    for _, token, side in sorted(named):
        if side not in sides:
            sides.append(side)
        at.setdefault(token, set()).add(side)
    said = {}
    for pattern in (_STREET_WIDTH, _STREET_BARE_WIDTH):
        for m in pattern.finditer(low):
            token = _street_token(m)
            if token in said:
                continue
            if pattern is _STREET_BARE_WIDTH and 'ارتداد' in re.split(r'[.\n،؛]', low[max(0, token - 25):token])[-1]:
                continue   # «ارتداد الشارع 6 م» is a setback, not a width
            value = float(m.group('n'))
            if sure and not _surely_a_width(low, token, pattern is _STREET_WIDTH, value):
                continue
            if 4 <= value <= 120:
                side = None
                where = at.get(token, set())
                if len(where) == 1:
                    side = next(iter(where))
                elif not where and pattern is _STREET_WIDTH:
                    words = {_SIDE_WORD[w] for w in re.findall(r'(شمال|جنوب|شرق|غرب)', m.group('where'))}
                    side = words.pop() if len(words) == 1 else None
                said[token] = (side, value)
    widths, clash, loose = {}, set(), set()
    for side, value in said.values():
        if side is None:
            loose.add(value)
        elif widths.get(side, value) != value:
            clash.add(side)
        else:
            widths[side] = value
    for side in clash:
        widths.pop(side, None)
    return sides, widths, (loose.pop() if len(loose) == 1 else None)


_BACK_OF = {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}
_SIDES_OF = {'N': ('E', 'W'), 'S': ('E', 'W'), 'E': ('N', 'S'), 'W': ('N', 'S')}


def setback_edges(side, street):
    """The compass sides a setback said of ``side`` (a side, front, back, sides, all) keeps open,
    with the entrance street on ``street`` (north when none is known, as resolve() assumes)."""
    street = street or 'N'
    return (SIDES if side == 'all' else (street,) if side == 'front' else (_BACK_OF[street],) if side == 'back'
            else _SIDES_OF[street] if side == 'sides' else (side,) if side in SIDES else ())


def entrance_street(brief, plot):
    """The entrance street of the plot block, else the first the brief names, or None."""
    streets = (plot or {}).get('streets') or brief_streets(brief)[0]
    return streets[0] if streets else None


# A part of the building or a thing on the land that has a setback or a building ratio of its own
# («ارتداد الملحق 3 م»، «ارتداد 2 م للبلكونة»، «نسبة بناء الملحق العلوي 50%»), beside the ones a
# space of the brief names (the pool, a guard's room). A storey above the ground floor is one too
# («ارتداد الدور الأول 3 م»): the ground floor is the part of the building that meets the land.
_UPPER_STOREY = (r'(?:(?:(?:دور|طابق)\s+(?:ال)?|(?<=لل))(?:اول|ثاني|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر|اخير|علوي|متكرر)(?!\w)'
                 r'|(?:ادوار|طوابق)\s+(?:ال)?(?:علوي|متكرر|باقي|اخر)\S*)')
_OWN_SETBACK = (r'(?:ملحق|ملاحق|روف|بنتهاوس|سطح|غرف|بلكون|شرف|تراس|برند|مظل|كراج|قراج|جراج|بروز|برجول|خزان|خيم'
                r'|بيت\s+(?:ال)?شعر|درج|سلم|ميزانين|' + BASEMENT_NOUN + '|' + _UPPER_STOREY + r')')
# «للملحق»، «في القبو»، «من السطح» after a number; and a clause that opens with the thing
# («في الدور الأول ارتداد 3 م»، «الملحق نسبة بنائه 50%»).
_OF_IT = r'\s(?:لل?|ب(?:ال)?|(?:من|في|علي)\s+(?:مساحه\s+)?(?:ال)?)'
_OPENS_WITH = re.compile(r'^\s*و?(?:في\s+|ل|ب)?(?:ال|لل)?' + _OWN_SETBACK + r'\S*(?:\s+(?!و|مع\s)\S+){0,3}\s*$')
_CLAUSE_ENDS = re.compile(r'[\n،,؛:]|\.(?!\d)')


def _opens_with_a_thing(low, start):
    """Whether the clause before ``start`` of the plain words is headed by a thing of its own."""
    return bool(_OPENS_WITH.match(_CLAUSE_ENDS.split(low[max(0, start - 60):start])[-1]))


_STANDS_APART = r'(?:' + _OWN_SETBACK + r'|مسبح|محل|معرض|معارض)'
_STREETS_LIST = re.compile(r'(?<![ء-ي])[وبل]?(?:ال)?(?:شوارع|شارعين|شارعان)(?![ء-ي])(?:(?!ارتداد)[^.\n؛]|(?<=\d)\.(?=\d))*')

# «ارتداد الشارع 6 م»، «الارتداد الأمامي من الشارع 6 م»، «الارتداد من الشارع الشمالي 4 م ومن الشارع الغربي 3 م».
_SETBACK_OF_IT = re.compile(r'ارتداد[^\d.\n؛،,]*(?:$|\s(?:من|عن)\s+(?:ال)?شارع(?:(?!مدخل|دخول|تحد|يحد|مفتوح)[^.\n؛])*\sو(?:من|عن)\s+(?:ال)?$)')
# «شارع واحد شمالي 12 م»، «طريق الملك فهد عرض 80 م من الجنوب».
_STREET_NUMBER = re.compile(r'(?<![ء-ي])[وفبل]{0,2}(?:ال)?(?:شارع|طريق)(?![ء-ي])(?:\s+(?!ارتداد|و(?:ال|من|عن|علي))[ء-ي]+){0,5}\s+(?P<n>\d+(?:\.\d+)?)')
# «أطوال الأرض: شمال 20 م، شرق 30 م»، «واجهتها الشمالية 20 م»: the land's own sides.
_LAND_SIDES = re.compile(r'(?<![ء-ي])[وب]?(?:ال)?(?:اطوال|ابعاد|اضلاع|حدود|مقاسات|ضلع|واجه(?:ه|ات|تها|ته|تي)|(?:طول|عرض)(?:ها|ه)?)(?![ء-ي])(?:(?!ارتداد|يرتد|ترتد)[^.\n؛]|(?<=\d)\.(?=\d))*')
# «حديقة جنوبية 4 م»، «حوش جانبي 4 م»: the thing's own size.
_THING_ON_A_SIDE = re.compile(r'(?<![ء-ي])[وب]?(?:ال)?(?:حديق[هة]|حوش|فناء|رصيف|مجلس|ممر|مواقف|موقف|مظل[هة])\s+(?:ال)?(?:امام|خلف|جانب|شمال|جنوب|شرق|غرب)\S*\s+(?:بعرض\s+|بعمق\s+)?\d+(?:\.\d+)?')
# A number too large for an unnamed setback is one only where «ارتداد» opens its clause or its list
# («الارتدادات: أمامي 15 م، جانبي 12 م»), not in «الارتداد 4 م و3 م، الشمالي 20 م والشرقي 15 م».
_LIST_OF_SETBACKS = re.compile(r'ارتداد(?:[^.\n؛،,]|(?<=\d)\.(?=\d))*$|ارتداد[^\d.\n؛،,]*[:：](?:[^.\n؛]|(?<=\d)\.(?=\d))*$')


def _no_setbacks(low):
    """Where the plain words give a street's width or the land's own sides: [(start, end)]. «شارع شمالي 15 م
    والارتداد 3 م»، «٣ شوارع: شمال ٣٠ م، شرق ٢٠ م» and «أطوال الأرض: شمال 20 م» read beside «ارتداد» as
    setbacks of 15, 30 and 20 m. A number after «شارع» is a setback only where «ارتداد» is said of it."""
    out = [m.span() for m in _STREETS_LIST.finditer(low)]
    out += [m.span() for m in _LAND_SIDES.finditer(low) if not _SETBACK_OF_IT.search(low[max(0, m.start() - 60):m.start()])]
    out += [m.span() for m in _THING_ON_A_SIDE.finditer(low)]
    out += [m.span('n') for m in _STREET_NUMBER.finditer(low) if not _SETBACK_OF_IT.search(low[max(0, m.start() - 60):m.start()])]
    return out


def _of_a_thing(low, start):
    """Whether the setback read at ``start`` of the plain words is said of a thing, not of the land."""
    import acs_brief_check as BC
    number = start + re.search(r'\d', low[start:]).start()
    word = low.rfind('ارتداد', 0, number)
    heads = re.split(r'\d+(?:\.\d+)?', low[max(word, 0):number])      # «ارتداد الملحق 3 م من الأمام و2 م من الخلف»
    after = re.split(r'\.(?!\d)|[\n،,؛]|ارتداد|\sو(?=\s*(?:\d|لل|في\s))', low[number:number + 60])[0]
    return bool(any(re.search(r'\s(?:ال|لل|ل)?' + _STANDS_APART, ' ' + head.lstrip('و '))
                    or re.search(_OF_IT + _STANDS_APART, head.replace(' ولل', ' لل'))
                    or any(row.get('metric') == 'stated_space_present' for row in BC.extract(head))
                    for head in (heads[0], heads[-1]))
                or re.search(r'(?:\sلل?|\sفي\s+(?:ال)?)' + _STANDS_APART, after)
                or word >= 0 and _opens_with_a_thing(low, word))


_AT_MOST_BEFORE = re.compile(r'(?:لا\s+[يت](?:زيد|تجاوز|تعدي)\s+(?:عن\s+|علي\s+)?|(?:ال)?حد\s+(?:ال)?اقصي|(?:ال)?اقصي|[يت]صل\s+الي)\s*[:=]?\s*$')
_AT_MOST_AFTER = re.compile(r'^\s*(?:م(?:تر)?\s+)?(?:(?:ك|ب)?حد\s+(?:ال)?اقصي|علي\s+(?:ال)?اكثر|او\s+اقل|فاقل)')
_FROM = re.compile(r'(\d+(?:\.\d+)?)\s*(?:م(?:تر)?\s*)?(?:الي|حتي|او|[-–—−])\s*$')


def _least(low, start, end, value):
    """The least a number of the plain words allows, or None: «لا يزيد عن 3 م» and «حوالي 6» are met
    by less, and «من 2 إلى 3 م» by its first number."""
    import acs_brief_check as BC
    if _AT_MOST_BEFORE.search(low[max(0, start - 28):start]) or _AT_MOST_AFTER.match(low[end:end + 24]) \
            or BC._bound(low, start, end) == 'about':
        return None
    first = _FROM.search(low[max(0, start - 16):start])
    return min(value, float(first.group(1))) if first else value


def stated_setbacks(brief, street, land_only=False):
    """{compass side: metres} the brief's words keep open (acs_brief_check.setback_words); a side
    said twice keeps the larger. ``land_only``: without one said of a thing on the land («ارتداد
    الملحق 3 م من كل الجهات»، «ارتداد المسبح 2 م») and without the land's own size («أرض 20 × 30 م
    على شارع شمالي، ارتداد 3 م»), without a street's width or the land's sides (_no_setbacks), and a range or
    a limit by the least it allows (_least): those are no reason to refuse the land's box."""
    import acs_brief_check as BC
    stated, low = {}, BC.plain(brief)
    others = _no_setbacks(low) if land_only else ()
    for start, _, side, value in BC.setback_words(low):
        if land_only and (re.search(r'\d\s*(?:م\s*)?(?:[×x*]|في)\s*$', low[max(0, start - 12):start]) or _of_a_thing(low, start)):
            continue
        if land_only:
            number = re.search(r'\d+(?:\.\d+)?\s*(?:م(?:تر)?(?!\w))?', low[start:])
            at = start + number.start()
            if any(a <= at < b for a, b in others) or value >= _NO_SETBACK_M and not _LIST_OF_SETBACKS.search(low[max(0, at - 160):at]):
                continue
            value = _least(low, start + number.start(), start + number.end(), value)
            if value is None:
                continue
        for edge in setback_edges(side, street):
            stated[edge] = max(stated.get(edge, 0.0), float(value))
    return stated


_RATIO = re.compile(r'نسبه\s+(?:ال)?بناء(?!\w)')
_PERCENT = re.compile(r'(?:\d{1,3}(?:\.\d+)?\s*[%٪]?\s*(?:الي|حتي|[-–—−])\s*)?(?P<n>\d{1,3}(?:\.\d+)?)\s*[%٪]')
_WITH_IT = r'(?<!مع)(?<!شامله)(?<!شامل)(?<!بدون)(?<!عدا)(?<!غير)'      # «نسبة البناء مع الملحق 60%» is the land's



def stated_coverage(brief):
    """The building ratio (percent) the brief's words allow the land, or None. A ratio belongs to
    what it is said of: one of the annex, the roof or the basement is not the land's («نسبة بناء
    الملحق العلوي 50% من السطح»). A minimum or an approximate one is no limit («لا تقل عن 50%»),
    and of several the largest is («من 50% إلى 60%»، «60% للأرضي و75% للأول»)."""
    import acs_brief_check as BC
    low, land, upper = BC.plain(brief), [], []
    marks = list(_RATIO.finditer(low))
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(low)
        stop = re.search(r'[\n؛]|\.(?!\d)|[،,](?!\s*و?\s*\d{1,3}(?:\.\d+)?\s*[%٪])', low[mark.end():end])
        text = low[mark.end():mark.end() + stop.start() if stop else end]
        if _opens_with_a_thing(low, mark.start()):
            continue
        at = 0
        for m in _PERCENT.finditer(text):
            head = ' ' + text[at:m.start()]
            tail = re.split(r'\sو|[،,]|\d', text[m.end():])[0]
            at = m.end() + len(tail)
            if len(head.split()) > 6:
                break                       # too far from «نسبة البناء» to be its number
            whose = re.search(_OF_IT + _OWN_SETBACK, tail) or re.search(_WITH_IT + r'\s(?:ال|لل|ل)?' + _OWN_SETBACK, head)
            if BC._bound(low, mark.end() + m.start(), mark.end() + m.end()):
                continue
            storey = whose and re.search(_UPPER_STOREY, whose.group(0))
            if not whose or storey:
                (upper if storey else land).append(float(m.group('n')))
    return max(land + upper) if land else None


def _or_wider(words, width):
    """Whether his words give a street's width as the least it has («بعرض 15 م أو أكثر»)."""
    import acs_brief_check as BC
    low = BC.plain(words)
    return any(float(m.group('n')) == width and BC._bound(low, m.start('n'), m.end())
               for pattern in (_STREET_WIDTH, _STREET_BARE_WIDTH) for m in pattern.finditer(low))


def _sides_text(sides):
    names = [SIDE_AR[s] for s in SIDES if s in sides]
    return names[0] if len(names) == 1 else '، '.join(names[:-1]) + ' و' + names[-1]


def field_conflicts(brief, plot, front=None):
    """[{box, label, said, typed}]: the boxes of the land that say otherwise than his own words.

    The one comparison of both ways in: the page reads it from design_rows, writes no copy of it and
    asks each before either starts; a quick generation he was not asked about is refused with it
    (fields_conflict). Less than
    the words: a setback, the parking places; more than them: the building ratio; other than them:
    the sides with a street, a street's width, the entrance street (``front``, the one he chose
    among several). A box that states more, or names one of the streets described, meets them, and
    words that may mean something else ask nothing."""
    if not isinstance(brief, str) or not brief.strip() or not isinstance(plot, dict):
        return []
    import acs_brief_check as BC
    from acs_programs import owner_words
    words, out = owner_words(brief), []          # the form's own «جهة الشارع» is the box itself

    def clash(box, label, said, typed):
        out.append({'box': box, 'label': label, 'said': said, 'typed': typed})

    streets = [s for s in plot.get('streets') or [] if s in SIDES]
    sides, widths, loose = brief_streets(words, sure=True)
    if streets and sides and not (set(streets) <= set(sides) or set(sides) <= set(streets)):
        clash('streets', 'جهة الشارع', _sides_text(sides), _sides_text(streets))
    for side in streets:
        typed = (plot.get('street_widths_m') or {}).get(side)
        if typed is None and side == streets[0]:
            typed = plot.get('street_width_m')
        said = widths.get(side)
        if said is None and len(streets) == 1 and set(sides) <= {side}:
            said = loose
        if typed is not None and said is not None and abs(typed - said) > 1e-8 and not (typed > said and _or_wider(words, said)):
            clash('width_' + side, 'عرض شارع ' + SIDE_AR[side], _fmt(said) + ' م', _fmt(typed) + ' م')
    entrance = BC.stated_side(None, words) if front in SIDES and len(streets) > 1 else None
    if entrance and entrance != front:
        clash('front', 'جهة المدخل', SIDE_AR[entrance], SIDE_AR[front])
    typed = {k: v for k, v in (plot.get('setbacks_m') or {}).items() if k in SIDES and _num(v)}
    stated = stated_setbacks(words, entrance_street(brief, plot), land_only=True) if typed else {}
    for side in SIDES:
        if side in typed and side in stated and typed[side] < stated[side] - 1e-8:
            clash('setback_' + side, 'ارتداد ' + SIDE_AR[side], _fmt(stated[side]) + ' م', _fmt(typed[side]) + ' م')
    ratio, said = plot.get('max_coverage'), stated_coverage(words)
    if _num(ratio) and said is not None and ratio * 100 > said + 1e-6:
        clash('coverage', 'نسبة البناء', _fmt(said) + '%', _fmt(ratio * 100) + '%')
    count = (plot.get('parking') or {}).get('count')
    if type(count) is int:
        for row in BC.extract(words):
            if row.get('metric') != 'stated_parking_count':
                continue
            chars, where = BC.normal(words)
            least = _least(chars.lower(), *(bisect_left(where, row['source_span'][k]) for k in ('start', 'end')), row['expected'])
            if least is not None and count < least:
                clash('parking', 'عدد المواقف', _fmt(least), str(count))
    return out


def fields_conflict(brief, plot, shown=()):
    """The plain Arabic refusal of a generation whose land boxes say otherwise than its
    description (field_conflicts), or None. ``shown``: the sentences he read before he started
    all the same (generation_command's as_written); his boxes are taken in those."""
    said = ['تعارض بين الوصف والحقول في %(label)s: الوصف يذكر %(said)s والحقل %(typed)s. صحّح أحدهما قبل البدء.' % c
            for c in field_conflicts(brief, plot)]
    from acs_brief_check import was_told
    return ' '.join(t for t in said if not was_told(t, shown)) or None


def _from_brief(p, brief):
    """Fill what the plot block and the confirmed program leave empty from the brief's words.

    The street sides the brief names, their widths, and the setbacks it states
    (acs_brief_check.setback_words): front, back and sides are read from the entrance
    street, or from the north that resolve() assumes when no street is known."""
    if not isinstance(brief, str) or not brief.strip():
        return p
    sides, widths, loose = brief_streets(brief)
    out = dict(p, setbacks_m=dict(p['setbacks_m']), street_widths_m=dict(p.get('street_widths_m') or {}))
    boxes = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
             for k, v in p.items() if k in ('streets', 'street_width_m', 'street_widths_m', 'setbacks_m')}
    if set(out['streets']) < set(sides):   # none typed, or one of those described: the words name the others
        out['streets'] = (out['streets'] + [s for s in sides if s not in out['streets']])[:MAX_STREETS]
    front = out['streets'][0] if out['streets'] else None
    if out['street_width_m'] is None:
        if front is not None and front in widths:
            out['street_width_m'] = widths[front]
        elif loose is not None and len(out['streets']) <= 1 and len(sides) <= 1:
            out['street_width_m'] = loose
    for side in out['streets'][1:]:
        if out['street_widths_m'].get(side) is None and side in widths:
            out['street_widths_m'][side] = widths[side]
    if front is not None:
        out['street_widths_m'][front] = out['street_width_m']
    for edge, value in stated_setbacks(brief, front).items():
        if out['setbacks_m'][edge] is None and 0 <= value <= 30:
            out['setbacks_m'][edge] = value
    # What a rule read in his sentences is no box of his: resolve() records it beside the values,
    # a room past a line only read is asked about (check), and plot_input leaves those boxes empty.
    read = [side for side in SIDES if boxes['setbacks_m'][side] is None and out['setbacks_m'][side] is not None]
    if read:
        out['read_setbacks'] = read
    if out['streets'] != boxes['streets']:
        out['read_streets'] = [s for s in out['streets'] if s not in boxes['streets']]
    wide = [s for s in out['streets'] if _num(out['street_widths_m'].get(s))
            and not _num(boxes['street_widths_m'].get(s))
            and not (s == front and _num(boxes['street_width_m']))]
    if wide:
        out['read_widths'] = wide
    return out


def _program_stall(program):
    parking = (program or {}).get('parking') if isinstance(program, dict) else None
    w, d = (parking or {}).get('stall_width_m'), (parking or {}).get('stall_depth_m')
    if _num(w) and _num(d) and STALL_SIDE_MIN_M <= w <= 8 and STALL_SIDE_MIN_M <= d <= 8:
        return float(w), float(d), 'user'
    return STALL_W, STALL_D, 'default'


def _parking_floor(program):
    """True when the confirmed program's ground floor holds parking and no flats."""
    levels = (program or {}).get('levels') if isinstance(program, dict) else None
    if not levels:
        return False
    ground = levels[0]
    return not ground.get('units') and (ground.get('use') == 'parking'
                                        or (program.get('parking') or {}).get('placement') == 'pilotis')


# S0-03 (stage 0, brief A03): «بدون قبو» and the parking question still offered «في قبو». A
# negation is a requirement: when the owner's words rule a basement out, the choice that
# draws no parking is named for what it does («لا تُرسم في هذا المقترح», as the page's
# «مكان المواقف» names it then, public/app/core/plot-rules.mjs) and no message offers a
# basement; it says why, in his words.
NO_BASEMENT_CHOICE = 'لا تُرسم في هذا المقترح'


def basement_ruled_out(brief, requirements=()):
    """The owner's words that rule a basement out («بدون قبو»، «مابي قبو»), or None. Of a version an
    AI read, its rows say it (acs_brief_check.read_by_ai)."""
    import acs_brief_check
    if acs_brief_check.read_by_ai(requirements):
        return next((r.get('evidence') for r in requirements if isinstance(r, dict)
                     and r.get('metric') == acs_brief_check.ABSENT_METRIC and r.get('key') == 'basement'), None)
    return acs_brief_check.ruled_out(brief, 'basement') if isinstance(brief, str) else None


def resolve(plot, brief, requirements, option=None, program=None, brief_words=False, chosen=None):
    """Deterministic plot rules (the stamped ``meta.acs_plot_rules``).

    ``program`` is a validated confirmed brief program (acs_brief_reader) or
    None: it fills inputs the plot block leaves empty (street, setbacks,
    parking count), sets the stall size, places the building footprint at its
    stated position and makes a parking-only ground floor pilotis parking.
    ``brief_words``: the street sides, street widths and setbacks the brief
    states then fill what is still empty (a generation from the description;
    the review of a version made without plot rules measures as before).
    ``chosen``: the building type he picked (dwelling).
    Raises PlanError before any paid call when the land is unknown, the
    setbacks leave no envelope, or the requested program/parking cannot fit.
    """
    p = _from_program(validate_input(plot), program)
    from acs_brief_check import read_by_ai
    if brief_words and not read_by_ai(requirements):
        typed, p = p, _from_brief(p, brief)
        if p.get('read_setbacks'):
            # Setbacks read in his sentences that leave no room for what is confirmed («عمارة الجار
            # ارتدادها 9 م من كل الجهات») end no start: the boxes win, he is told of them before it
            # (public/app/core/plot-rules.mjs plotPreflight), and the plan says so.
            try:
                return _resolved(p, brief, requirements, option, program, chosen)
            except Exception as exc:
                if getattr(exc, 'code', None) not in SETBACK_REFUSALS:
                    raise
            # Refused without them too: that is another reason, and the one he is told.
            rules = _resolved(dict(p, setbacks_m=typed['setbacks_m'], read_setbacks=[]), brief, requirements,
                              option, program, chosen)
            rules['assumptions'].insert(0, setbacks_left({s: p['setbacks_m'][s] for s in p['read_setbacks']}))
            return rules
    return _resolved(p, brief, requirements, option, program, chosen)


# What setbacks can make of a land that holds the building without them. The page checks the first three
# before the start; a flat too small for its floor it cannot: generation_command asks about that one.
SETBACK_REFUSALS = frozenset({'PLOT_ENVELOPE_EMPTY', 'PLOT_BUILDING_EXCEEDS_ENVELOPE', 'PLOT_PARKING_DOES_NOT_FIT',
                              'PLOT_ENVELOPE_TOO_SMALL'})


SETBACKS_LEFT = 'قرأنا في وصفك ارتدادات ('


def setbacks_left(read):
    """Said of setbacks {side: metres} read in his words and not taken (the page's setbacksLeft)."""
    return (SETBACKS_LEFT + '، '.join(SIDE_AR[s] + ' ' + _fmt(read[s]) + ' م' for s in SIDES if s in read)
            + ') لا يتسع معها مبناك أو مواقفه في أرضك، فلم نأخذ بها. إن كانت لأرضك فاكتبها في خانات الارتدادات.')


def _resolved(p, brief, requirements, option, program, chosen):
    """resolve() for one block of inputs, whatever filled it."""
    W, D = _confirmed(requirements, 'site_width_m'), _confirmed(requirements, 'site_depth_m')
    if not (_num(W) and _num(D) and W > 0 and D > 0):
        raise _plan_error('PLOT_SITE_REQUIRED', 'أدخل عرض الأرض وعمقها حتى تُحسب المساحة القابلة للبناء بعد الارتدادات.')
    W, D = float(W), float(D)
    kind = dwelling(brief, requirements, chosen)
    d = DEFAULTS[VILLA if kind == VILLA_UNITS else kind]
    level_count = _confirmed(requirements, 'level_count')
    levels = level_count if type(level_count) is int and level_count > 0 else 1
    units = _confirmed(requirements, 'unit_count')
    units = units if type(units) is int and units > 0 else (1 if kind == VILLA else None)
    with_units = villa_units(brief, requirements) if kind == VILLA_UNITS else None
    if with_units is not None:
        units = with_units['units']
    assumptions = []
    # S0-03: «بدون قبو» is a requirement; a basement is not offered for the parking then.
    no_basement = basement_ruled_out(brief, requirements)
    none_choice = NO_BASEMENT_CHOICE if no_basement else 'في قبو'
    why_not = ('؛ لا نقترح القبو لأن وصفك يقول «' + no_basement + '»') if no_basement else ''

    def assume(text):
        assumptions.append('افتراض: ' + text)

    streets = list(p['streets'])
    street_source = 'user'
    if not streets:
        streets, street_source = ['N'], 'assumed'
        assume('الشارع من جهة الشمال لأن جهة الشارع غير محددة؛ حدّدها في بيانات الأرض لأنها تحدد المدخل والمواقف والارتدادات.')
    primary = streets[0]
    street_width = p['street_width_m']
    width_source = 'user'
    if street_width is None:
        street_width, width_source = ASSUMED_STREET_WIDTH_M, 'assumed'
        assume('عرض الشارع ' + _fmt(street_width) + ' م لأنه غير محدد (قيمة تقديرية غير متحقق منها)؛ الارتداد الأمامي يتبع عرض الشارع.')
    # Each street its own width: the front's as before, every other one stated or the
    # same assumed width (no new sentence: its setback says it, as it always did).
    widths, width_sources = {primary: street_width}, {primary: width_source}
    for side in streets[1:]:
        own = (p.get('street_widths_m') or {}).get(side)
        widths[side], width_sources[side] = (own, 'user') if _num(own) else (ASSUMED_STREET_WIDTH_M, 'assumed')
    neighbor = d['neighbor_tall_m'] if levels > 5 else d['neighbor_m']
    setbacks, sources = {}, {}
    for side in SIDES:
        given = p['setbacks_m'][side]
        if given is not None:
            setbacks[side], sources[side] = float(given), 'user'
            continue
        if side == primary:
            value = (d['front_wide_m'] if kind in (VILLA, VILLA_UNITS) and street_width >= WIDE_STREET_M
                     else max(d['front_min_m'], street_width / STREET_PART))
            assume('ارتداد أمامي (' + SIDE_AR[side] + ') ' + _fmt(value) + ' م — ' + d['front_ref']
                   + '؛ عدّله حسب اشتراطات أمانة منطقتك.')
        elif side in streets:
            value = max(d['street_min_m'], widths[side] / STREET_PART)
            assume('ارتداد على الشارع ' + ORDINAL_AR[streets.index(side)] + ' (' + SIDE_AR[side] + ') ' + _fmt(value)
                   + (' م لعرضه ' + _fmt(widths[side]) + ' م' if width_sources[side] == 'user'
                      else ' م بافتراض عرضه ' + _fmt(ASSUMED_STREET_WIDTH_M) + ' م')
                   + ' — ' + d['street_ref'] + '؛ عدّله حسب اشتراطات أمانة منطقتك.')
        else:
            value = neighbor
            assume('ارتداد جانبي (' + SIDE_AR[side] + ') ' + _fmt(value) + ' م — ' + d['neighbor_ref']
                   + '؛ عدّله حسب اشتراطات أمانة منطقتك.')
        setbacks[side], sources[side] = round(value, 2), 'default'
    coverage = p['max_coverage']
    coverage_source, coverage_upper = 'user', None
    if coverage is None:
        coverage, coverage_source, coverage_upper = d['coverage'], 'default', d['coverage_upper']
        assume('نسبة البناء القصوى ' + coverage_text(d) + '؛ عدّلها حسب اشتراطات أمانة منطقتك.')

    placement = p['parking']['placement']
    if placement == 'front_setback' and _parking_floor(program):
        placement = 'pilotis'
        assume('الدور الأرضي مواقف تحت المبنى ومدخل ودرج فقط كما في برنامج الأدوار المؤكد، والشقق في الأدوار فوقه.')
    stall_w, stall_d, stall_source = _program_stall(program)
    if kind in (VILLA, VILLA_UNITS):
        regulatory = villa_cars(W * D)
        if with_units is not None:
            # Clause 1-4 (11): a space for every unit; (3): one more for an annex flat.
            regulatory += with_units['units'] - 1
    else:
        regulatory = math.ceil(d['parking_per_unit'] * units - 1e-9) if units else None
    required = p['parking']['count'] if p['parking']['count'] is not None else regulatory
    required_source = 'user' if p['parking']['count'] is not None else 'default'
    parking_ref = d['parking_ref'] + ('، والبند 1-4 (11): موقف لكل وحدة سكنية' if with_units is not None else '')
    if placement == 'none':
        assume('لن يُخصَّص موقف في هذا المقترح بناءً على اختيارك؛ الاشتراط الافتراضي '
               + (ar_count(regulatory, 'موقف واحد', 'موقفان', 'مواقف', 'موقفًا') if regulatory is not None else 'غير محسوب')
               + ' — ' + parking_ref + ('. وفّرها بحل آخر قبل الترخيص' + why_not + '.' if no_basement
                                         else '. وفّرها في قبو أو حل آخر قبل الترخيص.'))
        required = 0
    elif required is None:
        raise _plan_error('PLOT_PARKING_COUNT_REQUIRED', 'حدّد عدد الشقق أو عدد المواقف المطلوبة حتى تُحجز المواقف.')
    elif required_source == 'default' and with_units is not None:
        assume(str(required) + ' مواقف: ' + ('موقف' if villa_cars(W * D) == 1 else 'موقفان') + ' للفيلا على أرض '
               + _fmt(W * D) + ' م² وموقف لكل وحدة غيرها (' + villa_units_text(with_units)
               + ('، من وصفك؛ عدّل «عدد الشقق» في الخطوة 1 إن كان غير ذلك' if with_units['source'] == 'brief' else '')
               + ') — ' + d['parking_ref'] + '؛ ' + VILLA_UNITS_REF
               + ('؛ ' + ANNEX_UNIT_REF if with_units['annex'] else '') + '.')
    elif required_source == 'default':
        basis = ('1.5 موقف لكل شقة × ' + _flats_words(units) + ' مقربة للأعلى' if kind == APARTMENTS
                 else 'لفيلا على أرض ' + _fmt(W * D) + ' م²')
        assume(_stalls_words(required) + ' (' + basis + ') — ' + d['parking_ref'] + '.')
    elif regulatory is not None and required < regulatory:
        assumptions.append('تنبيه: عدد المواقف الذي أدخلته (' + str(required) + ') أقل من الافتراض النظامي ('
                           + str(regulatory) + ') — ' + parking_ref + '.')

    x0, x1, z0, z1 = setbacks['W'], W - setbacks['E'], setbacks['N'], D - setbacks['S']
    parking_depth = 0.0
    if placement == 'front_setback' and required > 0:
        parking_depth = stall_d
        if setbacks[primary] < stall_d:
            if primary == 'N': z0 = stall_d
            elif primary == 'S': z1 = D - stall_d
            elif primary == 'W': x0 = stall_d
            else: x1 = W - stall_d
        assume('المواقف في الارتداد الأمامي على شارع ' + SIDE_AR[primary] + ' بصف عمودي عمقه '
               + _fmt(stall_d) + ' م (موقف ' + _fmt(stall_w) + ' × ' + _fmt(stall_d)
               + (' م من وصفك' if stall_source == 'user' else ' م مقاس شائع غير متحقق من المصدر') + ') — '
               + FRONT_PARKING_REF + '.')
    elif placement == 'pilotis':
        assume('المواقف تحت المبنى في الدور الأرضي (بيلوتي) والشقق في الأدوار فوقه — ' + PILOTIS_REF
               + '. السعة تقدير ' + _fmt(PILOTIS_M2_PER_STALL) + ' م² للموقف مع الممر (غير متحقق).')
    if x1 - x0 < MIN_ENVELOPE_M or z1 - z0 < MIN_ENVELOPE_M:
        raise _plan_error('PLOT_ENVELOPE_EMPTY', 'الارتدادات' + (' وصف المواقف' if parking_depth else '')
                          + ' لا تترك مساحة بناء كافية (أقل من 3 م) في أرض ' + _fmt(W) + ' × ' + _fmt(D)
                          + ' م. راجع الارتدادات أو مكان المواقف.')
    cap = coverage * W * D
    if (x1 - x0) * (z1 - z0) > cap + 1e-6:
        if primary in ('N', 'S'):
            depth = math.floor(cap / (x1 - x0) * 100) / 100
            if primary == 'N': z1 = z0 + depth
            else: z0 = z1 - depth
        else:
            depth = math.floor(cap / (z1 - z0) * 100) / 100
            if primary == 'W': x1 = x0 + depth
            else: x0 = x1 - depth
        assumptions.append('قُصّت المساحة القابلة للبناء من الخلف لتبقى ضمن نسبة البناء ' + _fmt(coverage * 100) + '٪'
                           + ('، وهي نسبة الدور الأرضي ومساحة البناء واحدة لكل الأدوار، فلا يستعمل المقترح نسبة '
                              + _fmt(coverage_upper * 100) + '٪ المسموحة لما فوقه'
                              if coverage_upper is not None and coverage_upper > coverage else '') + '.')
    envelope = [round(x0, 2), round(z0, 2), round(x1 - x0, 2), round(z1 - z0, 2)]   # outer faces
    footprint = None
    bw, bd = _confirmed(requirements, 'building_width_m'), _confirmed(requirements, 'building_depth_m')
    footprint_stated = ((program or {}).get('site') or {}).get('footprint') if isinstance(program, dict) else None
    footprint_stated = footprint_stated if isinstance(footprint_stated, dict) else {}
    if not (_num(bw) and _num(bd)) and _num(footprint_stated.get('width_m')) and _num(footprint_stated.get('depth_m')):
        bw, bd = footprint_stated['width_m'], footprint_stated['depth_m']
    position = footprint_stated.get('position')
    if _num(bw) and _num(bd):
        if bw > envelope[2] + EPS or bd > envelope[3] + EPS:
            raise _plan_error('PLOT_BUILDING_EXCEEDS_ENVELOPE', 'أبعاد المبنى المؤكدة ' + _fmt(bw) + ' × ' + _fmt(bd)
                              + ' م أكبر من المساحة القابلة للبناء بعد الارتدادات ' + _fmt(envelope[2]) + ' × '
                              + _fmt(envelope[3]) + ' م. صغّر المبنى أو راجع الارتدادات.')
        ex, ez, ew, ed = envelope
        fx = ex + (ew - bw) / 2 if primary in ('N', 'S') else (ex if primary == 'W' else ex + ew - bw)
        fz = ez + (ed - bd) / 2 if primary in ('E', 'W') else (ez if primary == 'N' else ez + ed - bd)
        # A stated position («ضع المبنى أقرب إلى الجهة الغربية») wins on its axis.
        if isinstance(position, str) and position in POSITIONS:
            if 'W' in position: fx = ex
            elif 'E' in position: fx = ex + ew - bw
            elif position == 'center': fx = ex + (ew - bw) / 2
            if 'N' in position: fz = ez
            elif 'S' in position: fz = ez + ed - bd
            elif position == 'center': fz = ez + (ed - bd) / 2
        footprint = envelope = [round(fx, 2), round(fz, 2), float(bw), float(bd)]
        if isinstance(position, str) and position in POSITIONS:
            lanes = [(SIDE_AR[side], gap) for side, gap in (('W', fx), ('E', W - fx - bw), ('N', fz), ('S', D - fz - bd))]
            assumptions.append('وُضع المبنى ' + _fmt(bw) + ' × ' + _fmt(bd) + ' م في ' + POSITION_AR[position]
                               + ' الأرض كما في وصفك؛ المسافة إلى حد الأرض: ' + '، '.join(name + ' ' + _fmt(gap) + ' م' for name, gap in lanes) + '.')
        else:
            assumptions.append('وُضع المبنى المؤكد ' + _fmt(bw) + ' × ' + _fmt(bd) + ' م داخل المساحة القابلة للبناء ملاصقًا لخط الارتداد على الشارع.')
    env_area = envelope[2] * envelope[3]
    faces, half = envelope, ENVELOPE_WALL_T / 2
    envelope = [round(faces[0] + half, 4), round(faces[1] + half, 4),
                round(faces[2] - 2 * half, 4), round(faces[3] - 2 * half, 4)]

    frontage = W if primary in ('N', 'S') else D
    if with_units is not None:
        with_units = dict(with_units, frontage_m=frontage)
        note = villa_units_frontage_note(frontage)
        if note:
            assumptions.append('تنبيه: ' + note)
        floors = levels + (1 if with_units['annex'] else 0)
        if type(level_count) is int and with_units['units'] > floors:
            # The clause makes every floor a unit; it says nothing of a floor divided.
            assumptions.append('تنبيه: ' + str(with_units['units']) + ' وحدات (' + villa_units_text(with_units) + ') على '
                               + (str(floors) + ' دورًا' if floors > 10 else str(floors) + ' أدوار' if floors > 2 else 'دورين' if floors == 2 else 'دور واحد')
                               + '. يذكر البند أن يكون كل دور وحدة سكنية مستقلة، ولا يذكر تقسيم الدور الواحد إلى أكثر من وحدة؛ '
                               'تحقق من الأمانة أو البلدية — البند 1-4 (11).')
    if placement == 'front_setback' and required > 0:
        capacity = max(0, int(math.floor((frontage - PATH_W) / stall_w + 1e-9)) - 1)
        if capacity < required:
            raise _plan_error('PLOT_PARKING_DOES_NOT_FIT', 'المواقف المطلوبة ' + str(required)
                              + ' ولا يتسع الارتداد الأمامي بطول ' + _fmt(frontage) + ' م إلا لـ' + str(capacity)
                              + '. اختر في «مكان المواقف» «تحت المبنى» (بيلوتي) أو «' + none_choice + '»' + why_not + '.')
    elif placement == 'pilotis':
        if levels < 2:
            raise _plan_error('PLOT_PILOTIS_NEEDS_LEVELS', 'المواقف تحت المبنى تحتاج دورين على الأقل: دور أرضي للمواقف وفوقه الشقق.')
        capacity = int(math.floor((env_area - PILOTIS_CORE_M2) / PILOTIS_M2_PER_STALL + 1e-9))
        if capacity < required:
            raise _plan_error('PLOT_PARKING_DOES_NOT_FIT', 'المواقف المطلوبة ' + str(required) + ' ولا يتسع الدور الأرضي تحت المبنى ('
                              + _fmt(env_area) + ' م²) إلا لـ' + str(max(capacity, 0))
                              + '. قلّل عدد الشقق، أو اختر في «مكان المواقف» «' + none_choice + '»' + why_not + '.')
    else:
        capacity = None

    residential_levels = levels - 1 if placement == 'pilotis' else levels
    per_level = _confirmed(requirements, 'unit_count_per_level')
    if placement == 'pilotis' and kind == APARTMENTS and units:
        if type(per_level) is int and per_level * residential_levels != units:
            raise _plan_error('PLOT_PILOTIS_PROGRAM_CONFLICT', 'اخترت المواقف تحت المبنى، فالدور الأرضي بلا شقق والشقق في '
                              + _floors_words(residential_levels, True) + ' فوقه. البرنامج المؤكد ' + _flats_words(units) + ' بواقع '
                              + _flats_words(per_level, True) + ' في كل دور لا يتوافق مع ذلك. أكّد البدائل من جديد بعد اختيار مكان المواقف.')
    target = unit_area_estimate(option, requirements, brief) if kind == APARTMENTS else None
    if target is not None:
        assumptions.append('مساحة الشقة المستهدفة ≈ ' + str(target) + ' م² (±' + _fmt(UNIT_AREA_TOLERANCE * 100)
                           + '٪) من تقدير الخيار المختار؛ تقدير تخطيطي لا اشتراط.')
        if units and residential_levels > 0:
            per_floor = -(-units // residential_levels)
            need = per_floor * target * (1 - UNIT_AREA_TOLERANCE) + CORE_M2
            if env_area + 1e-6 < need:
                raise _plan_error('PLOT_ENVELOPE_TOO_SMALL', 'المساحة القابلة للبناء ' + _fmt(env_area) + ' م² في الدور لا تكفي '
                                  + _flats_words(per_floor, True) + ' بنحو ' + str(target) + ' م² للشقة مع الدرج (تحتاج نحو '
                                  + _fmt(need) + ' م² على الأقل). قلّل الشقق في الدور أو عدد الغرف، أو راجع الارتدادات ونسبة البناء.')
    from acs_brief_check import read_by_ai
    wishes = None if read_by_ai(requirements) else brief          # else his list's rows are his wishes
    landing = p['landing_entries'] or landing_requested(wishes)
    zoning = zoning_requested(wishes)
    assumptions.append('المساحة القابلة للبناء حتى الوجه الخارجي للجدران: x من ' + _fmt(faces[0]) + ' إلى '
                       + _fmt(faces[0] + faces[2]) + ' م وz من ' + _fmt(faces[1]) + ' إلى ' + _fmt(faces[1] + faces[3])
                       + ' م (' + _fmt(faces[2]) + ' × ' + _fmt(faces[3]) + ' م = ' + _fmt(env_area) + ' م²، '
                       + _fmt(env_area / (W * D) * 100) + '٪ من الأرض). الارتداد يُقاس إلى الوجه الخارجي للجدار.')
    return {
        'schema': SCHEMA, 'dwelling': kind, 'land': {'w': W, 'd': D}, 'levels': levels,
        'units': units, 'streets': streets, 'street_source': street_source,
        'street_width_m': street_width, 'street_width_source': width_source,
        'street_widths_m': widths, 'street_width_sources': width_sources,
        'setbacks_m': setbacks, 'setback_sources': sources, 'window_min_m': neighbor,
        'max_coverage': coverage, 'coverage_source': coverage_source, 'max_coverage_upper': coverage_upper,
        'envelope': envelope, 'envelope_faces': faces, 'envelope_wall_t': ENVELOPE_WALL_T,
        'building_footprint': footprint,
        'parking': {'placement': placement, 'required': required, 'required_source': required_source,
                    'regulatory_default': regulatory, 'depth_m': parking_depth,
                    'stall_m': [stall_w, stall_d], 'capacity_estimate': capacity},
        'landing_entries': landing, 'zoning_requested': zoning,
        # Read in his words, in no box of his (_from_brief).
        **{k: p[k] for k in ('read_setbacks', 'read_streets', 'read_widths') if p.get(k)},
        # Not the box he ticks: read in his words, so a plan without it is asked about, not stopped.
        **({'landing_source': 'words'} if landing and not p['landing_entries'] else {}),
        'unit_area_target_m2': target, 'unit_area_tolerance': UNIT_AREA_TOLERANCE,
        'villa_units': with_units, 'source': dict(SOURCE), 'assumptions': assumptions,
    }


def usable(rules):
    """Return a structurally valid stamped rules block, or None."""
    if not isinstance(rules, dict) or rules.get('schema') != SCHEMA:
        return None
    env, land = rules.get('envelope'), rules.get('land')
    if (not isinstance(env, list) or len(env) != 4 or not all(_num(v) for v in env)
            or not isinstance(land, dict) or not all(_num(land.get(k)) and land[k] > 0 for k in ('w', 'd'))
            or not isinstance(rules.get('streets'), list) or not rules['streets']
            or any(s not in SIDES for s in rules['streets'])
            or not isinstance(rules.get('setbacks_m'), dict)
            or not all(_num(rules['setbacks_m'].get(s)) for s in SIDES)
            or not isinstance(rules.get('parking'), dict)):
        return None
    return rules


def stamp(building, rules):
    """Write the server-derived rules and their Arabic assumptions (no provider input)."""
    meta = building.get('meta')
    if isinstance(meta, dict):
        meta.pop(META_KEY, None)
    if rules is None:
        return building
    if not isinstance(meta, dict):
        building['meta'] = meta = {}
    meta[META_KEY] = rules
    notes = meta.get('assumptions')
    if not isinstance(notes, list):
        meta['assumptions'] = notes = []
    for text in rules.get('assumptions', []):
        if text not in notes:
            notes.append(text)
    return building


def carry(before, candidate):
    """A chat edit keeps the revision's plot rules; the provider cannot change them.

    The plot a version records beside them is kept too (FV-2): the setbacks its
    site states (site.setbacks_m / site.setbacks, the lines its review holds it to
    when it has no stamped rules) and the land recorded beside a building that is
    its site (meta.acs_plot). A reply that dropped or rewrote them gets them back
    as they were; one that added them where the version had none loses them."""
    before_meta = (before.get('meta') or {}) if isinstance(before, dict) else {}
    before_meta = before_meta if isinstance(before_meta, dict) else {}
    rules = before_meta.get(META_KEY)
    meta = candidate.get('meta')
    if isinstance(meta, dict):
        meta.pop(META_KEY, None)
    if rules is not None:
        candidate.setdefault('meta', {})
        if isinstance(candidate['meta'], dict):
            candidate['meta'][META_KEY] = rules
    meta = candidate.get('meta')
    if isinstance(meta, dict):
        if 'acs_plot' in before_meta:
            meta['acs_plot'] = before_meta['acs_plot']
        else:
            meta.pop('acs_plot', None)
    before_site = before.get('site') if isinstance(before, dict) else None
    site = candidate.get('site')
    if isinstance(before_site, dict) and isinstance(site, dict):
        for key in ('setbacks_m', 'setbacks'):
            if key in before_site:
                site[key] = before_site[key]
            else:
                site.pop(key, None)
    return candidate


# ── prompts ──────────────────────────────────────────────────────────────────
def prompt_text(rules, ground_template=None, typical_template=None):
    """Arabic plot section of the planning prompt; numbers only from the rules."""
    W, D = rules['land']['w'], rules['land']['d']
    x, z, w, d = rules['envelope']
    fx, fz, fw, fd = face_envelope(rules)
    sb = rules['setbacks_m']
    park = rules['parking']
    lines = ['اشتراطات الأرض (مدخلات المستخدم أو افتراضات معلنة قابلة للتعديل، وليست شهادة مطابقة):',
             '- الأرض ' + _fmt(W) + ' × ' + _fmt(D) + ' م: اجعل site.w = ' + _fmt(W) + ' وsite.d = ' + _fmt(D)
             + '. الشمال حافة z=0 والجنوب z=' + _fmt(D) + ' والغرب x=0 والشرق x=' + _fmt(W) + '.',
             '- الشارع: ' + ' و'.join(SIDE_AR[s] for s in rules['streets']) + '. الارتدادات: '
             + '، '.join(SIDE_AR[s] + ' ' + _fmt(sb[s]) + ' م' for s in SIDES) + '.',
             '- المساحة القابلة للبناء حتى الوجه الخارجي للجدران: x من ' + _fmt(fx) + ' إلى ' + _fmt(fx + fw)
             + ' وz من ' + _fmt(fz) + ' إلى ' + _fmt(fz + fd) + '. مستطيلات الغرف على محاور الجدران، فضع كل غرف كل الأدوار '
             'داخل x من ' + _fmt(x) + ' إلى ' + _fmt(x + w) + ' وz من ' + _fmt(z) + ' إلى ' + _fmt(z + d) + ' (' + _fmt(w)
             + ' × ' + _fmt(d) + ' م، نصف سماكة الجدار الخارجي داخل خط الارتداد)، ولا تضع أي غرفة في الارتدادات. '
             'إن زادت عن حاجة البرنامج فلا تكبّر الشقق لملئها؛ اترك الباقي فراغًا خارجيًا لا تعلوه غرفة في دور أعلى.']
    stated = [side for side in rules['streets'][1:] if (rules.get('street_width_sources') or {}).get(side) == 'user']
    if stated:
        # Only a width the user gave for a side street is told (a front width never was:
        # its setback says it); a plot on one street, or with no side width, reads as before.
        lines.append('- المدخل على شارع ' + SIDE_AR[rules['streets'][0]] + '. عرض '
                     + '، '.join('شارع ' + SIDE_AR[side] + ' ' + _fmt(rules['street_widths_m'][side]) + ' م'
                                 for side in stated) + '.')
    if park['placement'] == 'front_setback' and park['required']:
        lines.append('- المواقف: ' + str(park['required']) + ' مواقف في الارتداد الأمامي على شارع '
                     + SIDE_AR[rules['streets'][0]] + ' تحسبها المنصة؛ لا ترسمها غرفًا واترك واجهة المدخل مطلة عليها.')
    elif park['placement'] == 'pilotis':
        lines.append('- المواقف: الدور الأرضي مواقف تحت المبنى (بيلوتي) بفراغ role=parking وجدران walls="none"، '
                     'ومعه مدخل العمارة والدرج فقط، بلا شقق. الشقق في الأدوار فوقه. ' + str(park['required']) + ' مواقف مطلوبة.')
    lines.append('- مدخل ' + ('المسكن' if rules['dwelling'] == VILLA else 'الفيلا' if rules['dwelling'] == VILLA_UNITS
                              else 'العمارة') + ' في الدور الأرضي فقط، وبابه الخارجي على واجهة تطل على الشارع.')
    found = rules.get('villa_units') if rules['dwelling'] == VILLA_UNITS else None
    if isinstance(found, dict) and type(found.get('flats')) is int:
        lines.append('- فيلا فيها وحدات سكنية: ' + villa_units_text(found) + '. '
                     + ('' if found.get('split') else 'مسكن المالك وحدة واحدة: كل غرفه بـ unit_id "owner". ')
                     + 'كل شقة وحدة مستقلة بـ unit_id خاص بها ("apartment_1"، "apartment_2"…)، فيها مطبخ ودورة مياه وغرفة نوم '
                     'ومجلس أو صالة، ومدخلها من الدور الأرضي (باب خارجي على الشارع أو بهو ودرج مشترك بلا unit_id) '
                     'دون المرور بوحدة أخرى.')
    if rules['dwelling'] == APARTMENTS:
        lines.append('- قالب الدور الأرضي' + (' (' + ground_template + ')' if ground_template else '')
                     + ' مستقل عن قالب الدور المتكرر' + (' (' + typical_template + ')' if typical_template else '')
                     + '. الدور المتكرر بلا باب خارجي وبلا بهو مدخل؛ فراغه المشترك بسطة/ردهة الدرج (role=lobby) '
                     'ملاصقة للدرج، بمستطيل خاص بها لا يتداخل مع مستطيل الدرج ولا المصعد.')
        if rules['landing_entries']:
            lines.append('- مدخل كل شقة في الأدوار المتكررة يفتح مباشرة على بسطة الدرج (ردهة لا يزيد طولها عن '
                         + _fmt(LANDING_MAX_M) + ' م)، لا على ممر طويل، ولا تترك ممرًا مشتركًا مسدود النهاية.')
    if rules.get('unit_area_target_m2'):
        lines.append('- مساحة كل شقة (مجموع مستطيلات غرفها) ≈ ' + str(rules['unit_area_target_m2']) + ' م² (±'
                     + _fmt(rules['unit_area_tolerance'] * 100) + '٪).')
    lines.append('- النوافذ: لا نافذة ولا باب على جدار يقع على حد أرض جار (مسافة 0). نوافذ الغرف السكنية على واجهة '
                 'تطل على الشارع أو تبعد عن حد الجار ' + _fmt(rules['window_min_m']) + ' م على الأقل.')
    lines.append('- الخصوصية: باب المجلس (منطقة الضيوف) على ' + _fmt(ENTRY_MAJLIS_MAX_M) + ' م على الأكثر من باب الشقة أو '
                 'المسكن، أو للمجلس باب ضيوف خارجي خاص في الأرضي، ولا يواجه باب غرفة نوم باب المدخل على أقل من '
                 + _fmt(ENTRY_BEDROOM_MIN_M) + ' م.')
    return '\n'.join(lines)


def opening_context(rules, building):
    levels = _from_street(building)
    ground = levels[0]['template'] if levels else None
    return {'land': rules['land'], 'streets': rules['streets'], 'envelope': rules['envelope'],
            'setbacks_m': rules['setbacks_m'], 'window_min_m': rules['window_min_m'],
            'ground_template': ground,
            'upper_templates': sorted({l['template'] for l in levels[1:]} - {ground})}


PLANNING_ADDENDUM = '''\nPLOT RULES are supplied in the brief. They are user inputs or labelled
default assumptions: use exactly those numbers and no other setback, coverage or
parking value. site is the whole land; put every room of every storey inside the
stated buildable envelope rectangle and leave the setbacks empty. The ground
storey uses its own template with the building entrance lobby and its external
door on a street side. Upper storeys use a typical template with no external
door and no entrance lobby: their common space is the stair landing (role
lobby) beside the stairs, a rectangle of its own that overlaps neither the
stairs nor the lift. With up to two apartments per storey the lobby or
landing is the common circulation and each apartment's own entrance opens onto
it next to its majlis; add a common corridor only for more apartments, and
never when entries from the landing are requested.'''

OPENINGS_ADDENDUM = '''\ncontext.plot holds the PLOT RULES. External doors exist only on the ground
template: the building or dwelling entrance door faces a street side in
plot.streets. Never put an external door on an upper template (it would open
onto the void). Never put a window or door on a wall lying on a plot line of a
non-street side (distance 0). Windows of bedrooms, living rooms, majlis and
kitchens go on façades facing a street or at least plot.window_min_m from a
non-street plot line. No bedroom door within 3 m of an entrance door. The
lobby or landing counts as the COMMON corridor when the plan has no separate one.'''


def repair_instruction(findings):
    env = next((f.get('envelope') for f in findings if f.get('code') == 'PLOT_OUTSIDE_ENVELOPE'), None)
    if not (isinstance(env, list) and len(env) == 4 and all(_num(v) for v in env)):
        return ''
    x, z, w, d = env
    return ('\nBUILDABLE ENVELOPE: every room rect must satisfy x >= ' + _fmt(x) + ', z >= ' + _fmt(z)
            + ', x + w <= ' + _fmt(x + w) + ', z + d <= ' + _fmt(z + d) + '. Move or resize the rooms listed in '
            'PLOT_OUTSIDE_ENVELOPE findings (keep cores aligned between storeys); do not change site.')


# ── geometry helpers ─────────────────────────────────────────────────────────
# Owner launch test 2026-12-02 (A-6): the pilotis parking hall stood with no column under
# the flats in the 3D, the glTF and the IFC. Its columns are concept positions (stated
# assumptions, not a structural design): a square column every PILOTIS_SPAN_M at most on
# a grid over the hall, where the storey above covers it.
PILOTIS_COLUMN_M = 0.4          # assumption: a concept column's side
PILOTIS_SPAN_M = 6.0            # assumption: the largest span between column lines
PILOTIS_COLUMN_NOTE = ('أعمدة المواقف تحت المبنى (بيلوتي): %d عمود %s × %s م على شبكة لا يزيد فيها البعد بين '
                       'الأعمدة على %s م تحت الأدوار فوقها؛ مواضع تخطيطية مقترحة، لا تصميم إنشائي، يحددها المهندس الإنشائي.')


def _column_lines(span, side=PILOTIS_COLUMN_M, most=PILOTIS_SPAN_M):
    """Local centres of column lines across ``span``: both ends and as few between as keep every gap <= most."""
    reach = span - side
    if reach <= 0:
        return [span / 2.0]
    gaps = max(1, int(math.ceil(reach / most - 1e-9)))
    return [round(side / 2.0 + reach * i / gaps, 3) for i in range(gaps + 1)]


def with_pilotis_columns(building):
    """``building`` with concept columns (room objects, kind column) in each wall-less
    parking hall of the street storey that a storey stands over, and the assumption stated.
    A hall that already has columns keeps them; two halls side by side share the line between
    them. Deterministic; no provider call."""
    levels = _from_street(building)
    if len(levels) < 2:
        return building
    ground, upper = levels[0]['template'], levels[1]['template']
    above = [r['rect'] for r in _rooms(building, upper)]
    height = building.get('floor_height') if _num(building.get('floor_height')) else 3.2
    added, columned = 0, []
    for room in _rooms(building, ground):
        if str(room.get('role') or '').lower() not in ('parking', 'carport', 'garage') or room.get('walls') not in ('none', []):
            continue
        if any(isinstance(o, dict) and o.get('kind') == 'column' for o in room.get('objects') or []):
            continue
        x, z, w, d = room['rect']
        columns = []
        for cz in _column_lines(d):
            for cx in _column_lines(w):
                gx, gz = x + cx, z + cz
                reach = PILOTIS_COLUMN_M / 2 + EPS
                if any(h[0] - reach <= gx <= h[0] + h[2] + reach and h[1] - reach <= gz <= h[1] + h[3] + reach for h in columned):
                    continue
                if any(a[0] - EPS <= gx <= a[0] + a[2] + EPS and a[1] - EPS <= gz <= a[1] + a[3] + EPS for a in above):
                    columns.append({'id': '%s_column_%d' % (room.get('id'), len(columns) + 1), 'kind': 'column',
                                    'name': 'عمود', 'x': cx, 'z': cz, 'w': PILOTIS_COLUMN_M, 'd': PILOTIS_COLUMN_M,
                                    'h': height})
        if columns:
            room['objects'] = [o for o in room.get('objects') or [] if isinstance(o, dict)] + columns
            added += len(columns)
            columned.append(room['rect'])
    if added:
        meta = building.setdefault('meta', {})
        if isinstance(meta, dict):
            notes = meta.setdefault('assumptions', [])
            if isinstance(notes, list):
                notes.append(PILOTIS_COLUMN_NOTE % (added, _fmt(PILOTIS_COLUMN_M), _fmt(PILOTIS_COLUMN_M), _fmt(PILOTIS_SPAN_M)))
    return building


def _occupied(building):
    levels = [l for l in (building.get('levels') or []) if isinstance(l, dict) and l.get('kind') != 'roof'
              and isinstance(l.get('template'), str) and l['template'] in (building.get('floors') or {})]
    return sorted(levels, key=lambda l: l['index'] if type(l.get('index')) is int else 0)


def _index(level):
    return level['index'] if type(level.get('index')) is int else 0


def _from_street(building):
    """The occupied storeys from the one entered from the street up (acs_residential_access.
    street_index): a basement under it is no ground floor. Until 25 Dec 2026 the lowest storey
    was, so over a basement the real ground floor's street door was a door onto the air."""
    from acs_residential_access import street_index
    levels = _occupied(building)
    street = street_index(levels)
    return [l for l in levels if _index(l) >= street]


def _rooms(building, template):
    floor = (building.get('floors') or {}).get(template)
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    return [r for r in rooms or [] if isinstance(r, dict) and isinstance(r.get('rect'), list)
            and len(r['rect']) == 4 and all(_num(v) for v in r['rect'])]


def _extent(room):
    """The room's rect [x, z, w, d], or, with bays (acs_room_shape), the rect that
    holds them too: a bay keeps the setbacks as any wall does, with no allowance for
    a projection (the plot rules give none)."""
    if room.get('bays') in (None, []):
        return room['rect']
    import acs_room_shape as RS
    box = RS.bounds(room) if RS.has_shape(room) else None
    return [box[0], box[1], box[2] - box[0], box[3] - box[1]] if box else room['rect']


def _covered(room, rooms):
    """The plot area the room covers on its walls' centrelines: its rect, with its
    bays added and each chamfer that leaves its corner outside taken away
    (acs_room_shape.footprint_area)."""
    if room.get('bays') in (None, []) and room.get('chamfers') in (None, []):
        return room['rect'][2] * room['rect'][3]
    import acs_room_shape as RS
    from acs_residential_access import wall_less
    return RS.footprint_area(room, [o for o in rooms if o is not room and not wall_less(o)])


def _inside(rect, env):
    x, z, w, d = rect
    ex, ez, ew, ed = env
    return x >= ex - EPS and z >= ez - EPS and x + w <= ex + ew + EPS and z + d <= ez + ed + EPS


def _wall_t(*values):
    return next((float(v) for v in values if _num(v) and 0 < v < 2), None)


def wall_half(building, room=None):
    """Half the exterior wall of ``room`` (or the building): from a room rect's edge,
    on the wall's centreline, to the wall's outer face. The thickness is read as
    acs_room_dimensions.thicknesses reads it (the room's wall_t, else
    meta.exterior_wall_t, else the model's wall_t), standard library only for the
    designer's sandbox."""
    building = building if isinstance(building, dict) else {}
    meta = building.get('meta') if isinstance(building.get('meta'), dict) else {}
    own = room.get('wall_t') if isinstance(room, dict) else None
    base = _wall_t(building.get('wall_t')) or DEFAULT_WALL_T
    return (_wall_t(own, meta.get('exterior_wall_t')) or base) / 2.0


def face_envelope(rules):
    """[x, z, w, d]: the land less its setbacks, which the outer faces of the
    exterior walls keep inside (rules saved before 2026-12-10 hold it as 'envelope')."""
    faces = rules.get('envelope_faces')
    if isinstance(faces, list) and len(faces) == 4 and all(_num(v) for v in faces):
        return faces
    return rules['envelope']


def face_sides(rules):
    """The sides whose setback ends at the exterior wall's outer face: every side
    of rules resolved since 2026-12-10, none of rules saved before (their versions
    keep the measure they were checked with), or the sides default_check names."""
    named = rules.get('face_sides')
    if isinstance(named, (list, tuple)):
        return {side for side in named if side in SIDES}
    faces = rules.get('envelope_faces')
    return set(SIDES) if isinstance(faces, list) and len(faces) == 4 else set()


def _grow(rect, h, sides):
    """``rect`` [x, z, w, d] grown by ``h`` on each of ``sides``."""
    x, z, w, d = rect
    west, east = (h if 'W' in sides else 0.0), (h if 'E' in sides else 0.0)
    north, south = (h if 'N' in sides else 0.0), (h if 'S' in sides else 0.0)
    return [x - west, z - north, w + west + east, d + north + south]


def centre_envelope(building, rules):
    """[x, z, w, d]: the rectangle a room rect keeps inside so that the building's
    exterior walls keep the setbacks (the face envelope inset by half a wall on
    the sides measured to the outer face)."""
    h = wall_half(building)
    x, z, w, d = _grow(face_envelope(rules), -h, face_sides(rules))
    return [round(x, 4), round(z, 4), round(w, 4), round(d, 4)]


def _faces_inside(building, room, faces, sides=SIDES):
    """True when the room keeps inside ``faces``: the outer faces of its walls on
    ``sides``, its rect (the walls' centreline) on the others."""
    return _inside(_grow(_extent(room), wall_half(building, room), sides), faces)


def _door_width(o):
    value = o.get('width', o.get('w'))
    return value if _num(value) and value > 0 else 0.9


def _center(room, opening):
    x, z, w, d = room['rect']
    off = opening.get('offset')
    if not _num(off):
        return None
    edge = opening.get('edge')
    if edge == 'N': return (x + off, z)
    if edge == 'S': return (x + off, z + d)
    if edge == 'W': return (x, z + off)
    if edge == 'E': return (x + w, z + off)
    return None


_OUT = {'N': (0, -1), 'S': (0, 1), 'W': (-1, 0), 'E': (1, 0)}


def _at(rooms, point, skip=None):
    px, pz = point
    for r in rooms:
        if r is skip:
            continue
        x, z, w, d = r['rect']
        if x - 1e-6 <= px <= x + w + 1e-6 and z - 1e-6 <= pz <= z + d + 1e-6:
            return r
    return None


def _across(rooms, room, opening, step=0.05):
    c = _center(room, opening)
    if c is None:
        return None, None
    dx, dz = _OUT[opening['edge']]
    return _at(rooms, (c[0] + dx * step, c[1] + dz * step), skip=room), c


def _plot_distance(rules, room, side, whole=False):
    W, D = rules['land']['w'], rules['land']['d']
    x, z, w, d = _extent(room) if whole else room['rect']
    return {'N': z, 'S': D - (z + d), 'W': x, 'E': W - (x + w)}[side]


def _face_distance(building, rules, room, side, whole=False):
    """The open strip from the plot line to the outer face of the room's wall on
    ``side`` (to the rect, the wall's centreline, on a side not measured to the face);
    ``whole``: to the room's bays where they stand out (_extent)."""
    return _plot_distance(rules, room, side, whole) - (wall_half(building, room) if side in face_sides(rules) else 0.0)


def _label(template, room):
    return '[' + template + '/' + str(room.get('id')) + '] '


def _called(room):
    """A room as its owner knows it: «name»; a short id («gf») only where it has no name."""
    name = str(room.get('name') or '').strip()
    return '«' + name + '»' if name else str(room.get('id'))


ENTRY_ROLES = ('entrance', 'lobby', 'majlis')


def _unit_name(unit, names=None):
    """«الشقة 1» for the unit id apartment_1 (QA 2026-11-29: «مدخل الشقة apartment_1»), else the name the
    dwelling review gives the same flat: its own, «الشقة الغربية», «مسكن المالك» or «الشقة «A»»."""
    match = None if (names or {}).get(str(unit)) else re.fullmatch(r'(?:apartment|apt|unit|flat|u)[_-]?0*(\d+)', str(unit), re.I)
    return 'الشقة ' + match.group(1) if match else unit_ar(unit, names)


def _outside(other):
    """Nothing across the door, or a wall-less porch: the door opens to the exterior."""
    from acs_residential_access import PORCH_ROLES, wall_less
    return other is None or (wall_less(other) and str(other.get('role') or '').lower() in PORCH_ROLES)


def _entries(rooms, single, at_ground=False):
    """Entry doors as (unit, room, centre, room across). Apartments open onto a
    common room, and on the ground storey a flat's own entrance, guest lobby or
    majlis may also open to the exterior (a guest door); a single dwelling's
    entry is a ground-floor external door."""
    out = []
    for room in rooms:
        unit = room.get('unit_id')
        if not single and not (isinstance(unit, str) and unit):
            continue
        for door in room.get('doors') or []:
            if not isinstance(door, dict) or door.get('edge') not in _OUT:
                continue
            other, c = _across(rooms, room, door)
            if c is None:
                continue
            if single:
                if _outside(other):
                    out.append((unit or 'dwelling', room, c, None))
            elif other is not None and not other.get('unit_id'):
                out.append((unit, room, c, other))
            elif at_ground and room.get('role') in ENTRY_ROLES and _outside(other):
                out.append((unit, room, c, None))
    return out


def _door_centres(room):
    return [c for c in (_center(room, o) for o in room.get('doors') or [] if isinstance(o, dict)) if c]


def _signature(rooms):
    def openings(room, kind):
        return [(o.get('edge'), o.get('offset'), o.get('width', o.get('w'))) for o in room.get(kind) or []
                if isinstance(o, dict)]
    return repr([(r.get('id'), r.get('role'), r.get('unit_id'), r['rect'], openings(r, 'doors'),
                  openings(r, 'windows')) for r in rooms])


def _groups(building, part='all', apart=False):
    """Occupied storeys grouped by identical room layout: [(template, [indices])].

    Stair variants copy their source floor, so identical storeys are reported
    once. ``part`` is 'all', 'ground' (the storey entered from the street) or 'upper'
    (the storeys above it); a basement is in 'all' alone. ``apart``: storeys drawn alike in
    two layouts are two groups, for whoever changes a layout and does not only tell of it."""
    levels = _from_street(building)
    if not levels:
        return []
    ground = _index(levels[0])
    levels = {'all': _occupied(building), 'ground': levels[:1], 'upper': levels[1:]}[part]
    groups = {}
    for level in levels:
        at = _index(level)
        key = ((at > ground) - (at < ground), level['template'] if apart else _signature(_rooms(building, level['template'])))
        groups.setdefault(key, (level['template'], []))[1].append(at)
    return list(groups.values())


def _where(indices, building):
    """« (الدور الأول)»: the storey list's own words (launch test round 4, L4-2)."""
    from acs_storey_names import floors_text
    return ' (' + floors_text(indices, building) + ')'


# ── checks ───────────────────────────────────────────────────────────────────
def envelope_findings(building, rules):
    """Per-room envelope findings for the layout repair (structured)."""
    out = []
    faces, env, sides = face_envelope(rules), centre_envelope(building, rules), face_sides(rules)
    for template in dict.fromkeys(l['template'] for l in _occupied(building)):
        for room in _rooms(building, template):
            if not _faces_inside(building, room, faces, sides):
                out.append({'code': 'PLOT_OUTSIDE_ENVELOPE', 'room_ref': [template, room.get('id')],
                            'rect': room['rect'], 'envelope': env})
    return out[:128]


def fit_to_envelope(building, rules):
    """Translate every occupied storey by one shared offset when the layout's
    bounding box fits the envelope but sits outside it. Sizes, cores and
    openings are unchanged; anything else is left to the repair step."""
    levels = _occupied(building)
    templates = list(dict.fromkeys(l['template'] for l in levels))
    rects = [_extent(r) for t in templates for r in _rooms(building, t)]
    if not rects:
        return building, False
    bx0 = min(r[0] for r in rects); bz0 = min(r[1] for r in rects)
    bx1 = max(r[0] + r[2] for r in rects); bz1 = max(r[1] + r[3] for r in rects)
    ex, ez, ew, ed = env = centre_envelope(building, rules)
    if bx1 - bx0 > ew + EPS or bz1 - bz0 > ed + EPS or all(_inside(r, env) for r in rects):
        return building, False
    dx = ex - bx0 if bx0 < ex else (ex + ew - bx1 if bx1 > ex + ew else 0.0)
    dz = ez - bz0 if bz0 < ez else (ez + ed - bz1 if bz1 > ez + ed else 0.0)
    import copy
    moved = copy.deepcopy(building)
    for template in templates:
        for room in _rooms(moved, template):
            room['rect'] = [round(room['rect'][0] + dx, 4), round(room['rect'][1] + dz, 4)] + room['rect'][2:]
    meta = moved.setdefault('meta', {})
    if isinstance(meta, dict) and isinstance(meta.setdefault('assumptions', []), list):
        meta['assumptions'].append('نُقل المبنى كله ' + _fmt(math.hypot(dx, dz)) + ' م ليقع داخل المساحة القابلة'
                                   ' للبناء، ومقاسات الغرف كما هي. راجعه مع المعماري.')
    return moved, True


def opening_findings(building, rules, brief=None):
    """Blocking opening findings: openings on plot lines, upper external doors and,
    when the brief asks for it, a flat door off the stair landing: the openings
    stage's corrective call sees them, and its free fixes may not add one."""
    blocking, advisory = [], []
    _openings(building, rules, blocking, advisory)
    blocking += fall_findings(building, brief)
    from acs_residential_access import as_drawn
    _landing(as_drawn(building), rules, blocking, advisory)
    return blocking


def _openings(building, rules, blocking, advisory, only=None):
    """Façade openings against the plot lines, one finding per storey group and side
    (``only``: the sides to measure, every side when None)."""
    streets = set(rules['streets'])
    minimum = rules['window_min_m']
    for template, indices in _groups(building):
        rooms = _rooms(building, template)
        found = {}
        for room in rooms:
            for kind in ('windows', 'doors'):
                for o in room.get(kind) or []:
                    side = o.get('edge') if isinstance(o, dict) else None
                    if side not in _OUT or side in streets or (only is not None and side not in only):
                        continue
                    other, c = _across(rooms, room, o)
                    if c is None or other is not None:
                        continue  # interior wall: not a façade opening
                    gap = max(_face_distance(building, rules, room, side), 0.0)
                    limit = min(rules['setbacks_m'][side], minimum)
                    if gap < EPS:
                        code = 'PLOT_OPENING_ON_BOUNDARY'
                    elif kind == 'windows' and room.get('role') in HABITABLE and gap < limit - EPS:
                        code = 'PLOT_WINDOW_TOO_CLOSE'
                    elif kind == 'windows' and room.get('role') in HABITABLE and gap < minimum - EPS:
                        code = 'PLOT_WINDOW_BELOW_DEFAULT'
                    else:
                        continue
                    rows = found.setdefault((code, side), [])
                    if room not in rows:
                        rows.append(room)
                    found[(code, side, 'gap')] = min(found.get((code, side, 'gap'), 1e9), gap)
        for key, rows in found.items():
            if len(key) != 2:
                continue
            code, side = key
            gap = found[(code, side, 'gap')]
            names = '، '.join(str(r.get('name') or r.get('id')) for r in rows[:6]) + ('…' if len(rows) > 6 else '')
            head = _label(template, rows[0])
            if code == 'PLOT_OPENING_ON_BOUNDARY':
                text = ('فتحات على حد أرض الجار من جهة ' + SIDE_AR[side] + ' (مسافة 0 م) في: ' + names
                        + '. انقلها إلى واجهة تطل على الشارع أو على ارتداد.')
            elif code == 'PLOT_WINDOW_TOO_CLOSE':
                text = ('نوافذ غرف سكنية تبعد ' + _fmt(gap) + ' م فقط عن حد الجار من جهة ' + SIDE_AR[side]
                        + ' (الحد الأدنى ' + _fmt(min(rules['setbacks_m'][side], minimum)) + ' م) في: ' + names + '.')
            else:
                text = ('نوافذ على ارتداد ' + _fmt(gap) + ' م من جهة ' + SIDE_AR[side] + '، أقل من الافتراض النظامي '
                        + _fmt(minimum) + ' م للارتداد الجانبي، في: ' + names + '. تأكد من اشتراطات أمانتك.')
            item = {'code': code, 'room_ref': [template, rows[0].get('id')], 'message': head + text + _where(indices, building)}
            (advisory if code == 'PLOT_WINDOW_BELOW_DEFAULT' else blocking).append(
                dict(item, severity='advisory' if code == 'PLOT_WINDOW_BELOW_DEFAULT' else 'error'))


def _roofs_under(building, index):
    """The rects of the storey directly below ``index`` that carry a roof at its floor. A garden,
    a pool, a court and a car space with no walls have none, and a room taller than its storey
    ends above it. Taller by its own stated wall height, that is: the building's default says so
    only of a hall, from half a storey over the floor above, and never of a room that floor
    covers. A default a little higher than its storeys is a slip of the plan, and a real terrace
    was called a fall for it. Only the storey directly below holds a terrace: a deck two storeys
    down leaves the door opening onto the air (review 87)."""
    from acs_geometry_contract import CAR_WORDS, LEVEL_JOIN_M, court, level_elevation, open_air, role_words
    from acs_residential_access import enclosed
    from acs_validate import COVERED_WORDS, SUPPORTED_SHARE
    levels = {_index(l): l for l in _from_street(building)}
    below = [i for i in levels if i < index]
    if not below:
        return []
    storey, default = building.get('floor_height'), building.get('wall_h')
    base, floor = (level_elevation(dict(levels[i], index=i), storey if _num(storey) else 3.2) for i in (max(below), index))
    here = [r['rect'] for r in _rooms(building, levels[index]['template'])] if index in levels else []

    def passes(room):
        own = room.get('wall_h')
        if _num(own):
            return base + own > floor + LEVEL_JOIN_M
        x, z, w, d = room['rect']
        under = sum(max(0, min(x + w, a + c) - max(x, a)) * max(0, min(z + d, b + e) - max(z, b)) for a, b, c, e in here)
        return _num(default) and base + default > floor + (floor - base) / 2 and under < SUPPORTED_SHARE * w * d

    out = []
    for room in _rooms(building, levels[max(below)]['template']):
        words = role_words(room)[1]
        covered = words & COVERED_WORDS and (enclosed(room) or not words & CAR_WORDS)
        if (covered or not open_air(room) and not court(room)) and not passes(room):
            out.append(room['rect'])
    return out


def _stands_on(roofs, room, door, into=False):
    """Whether the ``roofs`` hold whoever steps out of the door, or ``into`` its room, across its
    whole width: a roof shallower than LEDGE_M is a ledge along the wall."""
    from acs_geometry_contract import LEDGE_M
    from acs_plan_integrity import _minus
    from acs_residential_access import WALL_GAP_M, _door_span, edge
    span = _door_span(room, door['edge'], door)
    if span is None:
        return True         # a door with no size is asked for it (OPENING_INCOMPLETE)
    line, (lo, hi), half = edge(room, door['edge'])[0], span, WALL_GAP_M / 2
    near = line if (door['edge'] in ('S', 'E')) != into else line - LEDGE_M
    left = [(lo, near, hi - lo, LEDGE_M) if door['edge'] in ('N', 'S') else (near, lo, LEDGE_M, hi - lo)]
    for x, z, w, d in roofs:            # two roofs with their wall between them are one
        left = [piece for r in left for piece in _minus(r, (x - half, z - half, w + 2 * half, d + 2 * half))]
    return not left


def _drops(room, other, door):
    """Whether the door from ``other`` drops into ``room``: a space with no floor. A pipe shaft
    has none either; it takes a hatch, and a service door from a landing or a service room."""
    from acs_drafting_standards import DOOR_NOMINAL_LEAF_M
    from acs_geometry_contract import role_words
    from acs_residential_access import OWN_ENTRY_ROLES, no_floor, shaft
    width = door.get('width', door.get('w'))
    return no_floor(room) or (shaft(room) and role_words(other)[0] in OWN_ENTRY_ROLES and _num(width)
                              and width >= min(row['value'] for row in DOOR_NOMINAL_LEAF_M.values()) - EPS)


def upper_doors(building, apart=False):
    """[(template, room, door, indices over nothing, indices over the roof below, (the room it
    leads out of, its wall, the space with no floor or None))]: every door of a storey above the
    street's that leads onto no floor of its own storey. Over a roof of the storey below it opens
    onto a terrace; over nothing it is a fall. A court or a light well of the storey is held to
    the same: over a roof it stands on it, over an open court or the air it has no floor. Not
    listed: a door across a strip too narrow to be floor (acs_plan_integrity.door_gaps names
    it), nor one on a side with no wall. ``apart``: as in _groups."""
    if len(_from_street(building)) < 2:
        return []
    from acs_plan_integrity import _door_gap
    from acs_geometry_contract import court
    from acs_residential_access import OPPOSITE, WALL_GAP_M, open_side
    out = []
    for template, indices in _groups(building, 'upper', apart):
        rooms = _rooms(building, template)
        roofs = {i: _roofs_under(building, i) for i in indices}
        for room in rooms:
            for door in room.get('doors') or []:
                if not isinstance(door, dict) or door.get('edge') not in _OUT or open_side(room, door['edge']):
                    continue
                other, c = _across(rooms, room, door, WALL_GAP_M)       # nearer than this is one wall
                if c is None:
                    continue
                if other is not None:
                    wells = [r for r, inside in ((other, room), (room, other)) if _drops(r, inside, door)]
                    if len(wells) == 1:
                        well = wells[0]
                        inside, side = (room, door['edge']) if well is other else (other, OPPOSITE[door['edge']])
                        void = [i for i in indices if not (court(well) and _stands_on(roofs[i], room, door, well is room))]
                        if void:
                            out.append((template, room, door, void, [], (inside, side, well)))
                elif _door_gap(rooms, room, door, []) is None:
                    over = [i for i in indices if _stands_on(roofs[i], room, door)]
                    out.append((template, room, door, [i for i in indices if i not in over], over, (room, door['edge'], None)))
    return out


def _lets_a_person(row):
    """Whether the door of an upper_doors row is wide enough for a person to walk through."""
    from acs_residential_access import PASSAGE_MIN_M, portals
    return any(hi - lo >= PASSAGE_MIN_M - EPS
               for lo, hi in portals({'rect': row[5][0]['rect'], 'doors': [row[2]]}, row[2]['edge']))


def _upper_voids(building, brief=None, apart=False):
    """[(an upper_doors row, the storeys it is a fall on, the storey whose street it leads to or None, the storey the
    customer is asked about or None)] of the upper doors over nothing.

    The doors to the outside of the storey people come into (acs_residential_access.entered_index) are its entrances,
    whatever its number: a house over its cars. Left out too are those of a storey that may be the one at the street,
    until the customer says which it is (street_door_above, no_entrance asks).

    A house on a slope has a street at two of its storeys, and no drawing here shows the land. Only a door of the
    first storey above the street, wide enough for a person, can lead to the upper one. One that leads out of a hall, a
    corridor or an entrance there (acs_residential_access.upper_hall) is a slip or the entrance the customer wants, and
    only he can say which: it is always asked about, whatever his words, and never taken away but in a new plan
    (drop_fall_doors, the street's entrance drawn again). Until 26 Dec 2026 they were read for it, and three times
    ordinary ones were not. It is told as an assumption where the storey's own name puts it on a street, as his answer
    does, and an entrance of its own (own_upper_entrance) where the brief tells of such a street too."""
    from acs_residential_access import on_a_street, own_upper_entrance, upper_hall, upper_street_told
    rows = [row for row in upper_doors(building, apart) if row[3]]
    if not rows:
        return []
    street, level, at_first = _above_street(building, rows)
    first, named = level and _index(level), level and on_a_street(level)
    doors = {id(row[2]): row for row in at_first if upper_hall(row[5][0])}
    own = {key for key, row in doors.items() if own_upper_entrance(building, row[0], row[5][0], row[2], brief)}
    met = set(doors) if named else own if upper_street_told(brief) else set()
    out = []
    for row in rows:
        void = [i for i in row[3] if row[5][2] is not None or i not in street]
        passes = id(row[2]) in met
        out.append((row, [i for i in void if not (passes and i == first)], first if passes else None,
                    first if not passes and id(row[2]) in doors else None))
    return out


def _first_above(building):
    """The first storey above the one people come into (acs_residential_access.entered_index), or None. Over a storey
    whose name puts it under the street, that one is the second from the lowest: until 26 Dec 2026 the door of its
    corridor was told as a fall, or taken away without a word."""
    from acs_residential_access import entered_index
    at = entered_index(building, _occupied(building))
    return next((l for l in _from_street(building) if _index(l) > at), None)


def _above_street(building, rows):
    """(the storeys that are at the street, the first storey above it or None, the upper_doors rows of that storey that
    may be a way into it from a street of its own)."""
    from acs_residential_access import entered_index, street_door_above
    street = {entered_index(building, _occupied(building)), *(street_door_above(building) or [])[:1]}
    level = _first_above(building)
    first = level and _index(level)
    return street, level, [row for row in rows if first in row[3] and first not in street and row[5][2] is None and _lets_a_person(row)]


def _way_in_words(building, row, void):
    """How to have a way in where a door onto the air is told or taken away that he may have meant as one: a door of the
    first storey above the street, wide enough for a person, of a hall or of a room people sit in. Empty for others."""
    from acs_residential_access import _FIRST_ROOMS, LIVING_ROLES, MAJLIS_ROLES, _welcome, upper_hall
    from acs_storey_names import floor_name
    room, level = row[5][0], _first_above(building)
    first = level and _index(level)
    if first not in void or row[5][2] is not None or not _lets_a_person(row) or not (
            upper_hall(room) or _welcome(room)[1] < len(_FIRST_ROOMS)
            or str(room.get('role') or '').lower() in LIVING_ROLES | MAJLIS_ROLES):
        return ''
    return (' وإن أردته مدخلًا من شارع فاطلب في تعديل مكتوب: «أضف بهو مدخل في ' + floor_name(first, building)
            + ' بابه على الشارع».')


def way_in_words(building):
    """{(storey, room id): _way_in_words} of the rooms with an upper door onto the air that he may have meant as an
    entrance: what the record of its removal from that storey says too (acs_self_heal)."""
    rows = [row for row in upper_doors(building, True) if row[3]]
    return {(_index(_first_above(building)), row[5][0].get('id')): words
            for row, words in ((row, _way_in_words(building, row, row[3])) for row in rows) if words}


def falls(building, brief=None):
    """The upper_doors that open onto a fall, each with the storeys it is a fall on. Left out: the doors to the
    street of an upper storey, and of one that may stand on it (_upper_voids)."""
    for (template, room, door, _, over, inner), void, _, _ in _upper_voids(building, brief):
        if void:
            yield template, room, door, void, over, inner


def _each_door(rows):
    """The rows, a door written in both of its rooms once. The wall is that of the room it leads out of, whichever room
    it is written in, so the doors at the two ends of a corridor are two."""
    told = set()
    for row in rows:
        (template, room, door, _, _, (inside, side, well)) = row[0]
        x, z = _center(room, door)
        key = (template, side, round(x if side in ('N', 'S') else z, 1), id(inside), id(well))
        if key not in told:
            told.add(key)
            yield row


def fall_findings(building, brief=None):
    """A door of an upper storey that opens onto a fall, blocking for every building whatever
    its type or the path it came by. Until 25 Dec 2026 only a plan that carried plot rules was
    asked, so a design's bedroom door three metres up passed without a word. A door of an upper hall may be
    the way in from a street above the first one (_upper_voids): the note asks, and its buttons settle it
    (take_street_answer). ``asks`` marks that note: only the customer can answer it, so no
    paid correction is asked to (acs_workspace_service.correctable, the quick generator).

    ``answer`` is what the page needs to let him answer it with one press, at no cost: which question, about which
    storey, the button's words, the words the answer is (kept by the server), the ``short`` ways of writing it, so that
    the page never offers to send one to the AI, and the change to ask for in writing. ``no`` in it is the other answer
    in the same shape (_no_street), where the door may go. ``change`` beside a note that tells him how to have an
    entrance there instead (_way_in_words): the note without that offer, which is his to take, not to be sent for him.
    ``place`` names the room and the storeys of a note about some of the storeys one layout is drawn for."""
    from acs_room_shape import EDGE_AR
    from acs_storey_names import floor_name, floors_text, said_name
    out = []
    # The storeys above the one that is asked about are told on their own: there the door goes for free.
    rows = [(row, part, part == [held]) for row, void, _, held in _each_door(_upper_voids(building, brief))
            for part in ([i for i in void if i == held], [i for i in void if i != held]) if part]
    no = _no_street(building, brief) if any(held for _, _, held in rows) else None
    for row, void, held in rows:
        template, _, _, _, _, (inside, side, well) = row
        where = ('على «' + said_name(well) + '»، ولا أرضية فيه في هذا الدور' if well is not None
                 else 'على الفراغ: لا أرضية خلفه في هذا الدور ولا سطح تحته')
        answer, offer = {}, ''
        if held:
            storey = floor_name(void[0], building)
            yes = 'نعم، ' + storey + ' على شارع'
            answer = {'asks': True, 'answer': {
                'question': 'upper_street', 'level_index': void[0], 'label': yes, 'words': yes,
                'short': ['نعم', 'نعم على شارع', 'نعم على الشارع', *(storey + on for on in (' على شارع', ' على الشارع', ' على الشارع العلوي'))],
                'change': 'في ' + storey + ': ارسم خلف باب «' + said_name(inside) + '» في الجدار ' + EDGE_AR[side]
                          + ' شرفة بحاجز، أو احذف هذا الباب.', **({'no': no} if no else {})}}
            todo = ('. هل ' + storey + ' على شارع؟ اضغط زر جوابك تحت هذه الملاحظة في المراجعة، أو اكتبه وحده في تعديل مكتوب، بلا تكلفة: «'
                    + yes + '» فيُعدّ هذا الباب مدخلًا' + (
                        '، أو «' + no['label'] + '». وإن أردت خلفه شرفة بحاجز فاطلبها في تعديل مكتوب.' if no else
                        '. وإن لم يكن على شارع، فارسم خلف الباب شرفة بحاجز، أو احذفه.'))
        else:
            todo = ('. احذف هذا الباب، أو انقله إلى جدار يلاصق غرفة' + ('' if well is not None else
                    '، أو ارسم خلفه شرفة بحاجز') + '.')
            offer = _way_in_words(building, row, void)
        label = _label(template, inside)
        rest = [_index(l) for l in _occupied(building) if l['template'] == template and _index(l) not in void]
        if rest:
            # One layout for several storeys, and the door is a fall on some of them: the note is headed by those (the page
            # names a layout by its first storey), and says that the same door stands on the others (26 Dec 2026).
            answer = {**answer, 'place': said_name(inside) + ' – ' + floors_text(void, building)}
            label = answer['place'] + ': '
            if not held:
                todo += (' والباب نفسه مرسوم في ' + floors_text(rest, building) + ' لأن المخطط واحد، فاطلب التعديل في '
                         + floors_text(void, building) + ' فقط.')
        told = ' في الجدار ' + EDGE_AR[side] + ' يفتح ' + where + _where(void, building) + todo
        if offer:
            answer = {**answer, 'change': 'باب «' + said_name(inside) + '»' + told}
        out.append({'code': 'PLOT_UPPER_EXTERIOR_DOOR', 'room_ref': [template, inside.get('id')], 'severity': 'error',
                    **answer, 'message': label + 'باب' + told + offer})
    return out[:128]


_ANSWERED = 'سجّلنا جوابك'
_PLACES = (' (على الشارع العلوي)', ' (تحت مستوى الشارع)')


def answered_street(text):
    """Whether a saved plan's text holds an answer that take_street_answer wrote."""
    return _ANSWERED in text


def without_street_answer(model):
    """``model`` (a copy of a saved plan) as it is without the answers take_street_answer wrote in it: the storeys by
    the names they had, and none of its notes. An answer changes nothing drawn, so two versions that are one plan
    here are one design (the designer's files are not «قبل تعديلاتك» after it). The record of ACS's own repairs
    is a version's, not the plan's, and a version that keeps an answer starts it empty."""
    from acs_self_heal import reset
    from acs_storey_names import storey_name
    levels = [l for l in model.get('levels') or [] if isinstance(l, dict) and l.get('kind') != 'roof']
    for level, name in zip(levels, [storey_name(l, levels) for l in levels]):
        level['name'] = next((name[:-len(place)] for place in _PLACES if name.endswith(place)), name)
    meta = reset(model).get('meta')
    if isinstance(meta, dict) and isinstance(meta.get('assumptions'), list):
        meta['assumptions'] = [a for a in meta['assumptions'] if not str(a).startswith(_ANSWERED)]
        if not meta['assumptions']:
            meta.pop('assumptions')
    if not meta:
        model.pop('meta', None)
    return model


def _doors_words(doors, building):
    """«باب «الموزع» في الجدار الشمالي من الدور الأول»: what drop_fall_doors took away, each door by its room, its wall
    and the storeys that lost it."""
    from acs_room_shape import EDGE_AR
    from acs_storey_names import floors_text, said_name
    storeys = {}
    for _, room, _, side, at in doors:
        storeys.setdefault(tuple(at), []).append('«' + said_name(room) + '» في الجدار ' + EDGE_AR[side])
    return '، و'.join('، و'.join({1: 'باب ', 2: 'بابي '}.get(told.count(door), 'أبواب ') + door for door in dict.fromkeys(told))
                      + ' من ' + floors_text(list(at), building) for at, told in storeys.items())


def _no_street(building, brief=None):
    """The other answer to «هل الدور الأول على شارع؟», as fall_findings carries it: every door the question is about is
    taken away. ``removes`` names those that go, for the page's confirmation. None where one of them is needed."""
    without = copy.deepcopy(building)
    gone = drop_fall_doors(without, brief=brief, asked=True)
    at = next((at for _, _, _, at in _upper_voids(building, brief) if at is not None), None)
    if not gone or any(at is not None for _, _, _, at in _upper_voids(without, brief)):
        return None
    label = 'لا، احذف ' + {1: 'هذا الباب', 2: 'هذين البابين'}.get(len(gone), 'هذه الأبواب')
    return {'question': 'no_upper_street', 'level_index': at, 'label': label, 'words': label, 'short': ['لا'],
            'removes': 'حذف ' + _doors_words(gone, building)}


def _version_notes(building):
    meta = building['meta'] = building['meta'] if isinstance(building.get('meta'), dict) else {}
    notes = meta['assumptions'] = meta['assumptions'] if isinstance(meta.get('assumptions'), list) else []
    return notes


def take_street_answer(before, candidate, text, brief=None):
    """What the customer's answer to a question of the review about the street does to the plan, whether he wrote it or
    pressed the button under the note: the one place that does it. ``before`` is the saved plan the review asks about,
    ``candidate`` the version that keeps the answer. Returns the question it answers ('upper_street', 'no_upper_street',
    'street_storey'), or None, and nothing is changed, where ``text`` is no such answer.

    «هل الدور الأول على شارع؟» (fall_findings): the whole text is the note's own words, or «نعم», and the storey is named
    as standing on the upper street; or it is «لا», or that button's words, and the doors it asks about are taken away
    (_no_street). «أي الدورين على مستوى الشارع؟» (acs_residential_access.no_entrance): the whole text is
    the note's own words, and the storeys under the one he comes in by are named as under the street. The names are where
    every later review reads it, and the version's notes say so. A text that asks for anything more is no answer: the edit
    is judged by what it asks, and the question stays in the review."""
    from acs_residential_access import entered_index, issues_as_drawn, on_a_street, street_question
    from acs_storey_names import _plain, floor_name, says_under_street, storey_name
    words = lambda part: ' '.join(re.sub(r'[^\w\s]', ' ', _plain(part)).split())
    text = str(text or '').strip()
    levels = [l for l in candidate.get('levels') or [] if isinstance(l, dict) and l.get('kind') != 'roof']
    at = next((at for _, _, _, at in _upper_voids(before, brief) if at is not None), None)
    named, place, asked = [], '', None
    if at is not None and words(text).startswith('لا') and not re.search('[?؟]', text):
        no = _no_street(before, brief)
        gone = drop_fall_doors(candidate, brief=brief, asked=True) if no and words(text) in ('لا', words(no['label'])) else []
        if gone:
            _version_notes(candidate).append(_ANSWERED + ': تم حذف ' + _doors_words(gone, candidate) + {
                1: '، وكان يفتح', 2: '، وكانا يفتحان'}.get(len(gone), '، وكانت تفتح') + ' على الفراغ.')
            return no['question']
    if at is not None:
        storey = '(?:%s)' % '|'.join({words(floor_name(at, before)), words(floor_name(at))})
        on = '(?:هو )?(?:عليه? |ب)(?:(?:ال)?(?:مستوي|منسوب) )?(?:ال)?شارع(?: (?:ال)?(?:علوي|اعلي|خلفي|امامي|جانبي|ثاني))?'
        if text == 'نعم، ' + floor_name(at, before) + ' على شارع' or not re.search('[?؟]', text) and re.fullmatch(
                f'نعم|(?:نعم )?{storey} {on}|نعم {on}', words(text)):
            named, place = [l for l in levels if l.get('index') == at and not on_a_street(l)], _PLACES[0]
    if not named:
        asked = street_question(before)
        # Where the reply to a written edit has settled it (its own names, its own numbers), nothing is left to name.
        if asked and (text == asked[2] or not re.search('[?؟]', text) and words(text) == words(asked[2])) \
                and (street_question(candidate) or [None, None])[1] == asked[1]:
            named, place = [l for l in levels if l.get('index') in asked[1] and not says_under_street(l)], _PLACES[1]
    if not named:
        return None
    was = [storey_name(level, levels) for level in named]
    for level, name in zip(named, was):
        level['name'] = name + place
    # The reply to a written edit may have taken the door away, and a flat's own door is no entrance of the
    # building: the door is told as one only where the review of this version counts it.
    if asked:
        up = asked[0][0]
        counted = entered_index(candidate, levels) == up and not any(i.get('no_way_in') for i in issues_as_drawn(candidate))
        kept = '، وعددنا باب ' + floor_name(up, candidate) + ' الخارجي مدخلًا من الشارع' if counted else ''
    else:
        doors = sum(street == at for _, _, street, _ in _each_door(_upper_voids(candidate, brief)))
        kept = '، وعددنا ' + {1: 'بابه الخارجي مدخلًا', 2: 'بابيه الخارجيين مدخلين'}.get(
            doors, 'أبوابه الخارجية مداخل') + ' من الشارع' if doors else ''
    _version_notes(candidate).append(_ANSWERED + ' في ' + ('اسم الدور' if len(named) == 1 else 'أسماء الأدوار') + ': أصبح '
                 + '، و'.join('«' + name + '» يُسمّى «' + level['name'] + '»' for level, name in zip(named, was)) + kept + '.')
    return 'street_storey' if asked else 'upper_street'


def street_door_notes(building, brief=None):
    """Advice: the entrance of the storey above the street's that the plan or the customer puts on a street of its own.
    It is an assumption about the ground, which no drawing here shows, so it is said. Where only the names of the
    storeys under it put a storey at the street (acs_residential_access.street_by_word), its doors are no falls: the
    entrance is told as the same assumption, and so is each door on another side, which the street does not show to
    stand on the ground: a bathroom's door over the storey below passed without a word (26 Dec 2026)."""
    from acs_residential_access import _welcome, on_a_street, street_by_word
    from acs_room_shape import EDGE_AR
    from acs_storey_names import floor_name
    rows, out = list(_each_door(_upper_voids(building, brief))), []
    at = street_by_word(building, _occupied(building)) if rows else None
    doors = sorted((row for row, _, _, _ in rows if row[5][2] is None and at in row[3]),
                   key=lambda row: (not _lets_a_person(row), _welcome(row[5][0])))
    for template, _, _, _, _, (inside, side, _) in doors[:1] + [row for row in doors if row[5][1] != doors[0][5][1]]:
        storey = floor_name(at, building)
        out.append({'code': 'PLOT_UPPER_EXTERIOR_DOOR' if out else 'PLOT_UPPER_STREET_DOOR', 'room_ref': [template, inside.get('id')],
                    'severity': 'advisory', 'message': _label(template, inside) + (
                        'باب في الجدار ' + EDGE_AR[side] + ' يفتح إلى الخارج في ' + storey + '، وقد عددنا هذا الدور على مستوى الشارع من جهة أخرى. '
                        'تأكد من مناسيب الأرض أمام هذا الباب، فإن كانت أخفض من الدور فارسم خلفه شرفة بحاجز أو احذفه.' if out else
                        'افترضنا أن ' + storey + ' على مستوى شارع، لأن اسم ما تحته يضعه تحت الشارع. لذلك عددنا باب الجدار '
                        + EDGE_AR[side] + ' بابًا على الشارع. تأكد من مناسيب الأرض أمامه.')})
    for (template, _, _, _, _, (inside, side, _)), _, street, _ in rows:
        if street is None or street == at:
            continue
        storey, level = floor_name(street, building), next(l for l in _occupied(building) if _index(l) == street)
        why = 'اسم الدور يقول ذلك' if on_a_street(level) else 'وصفك يذكر أرضًا منحدرة أو شارعًا أعلى أو مدخلًا علويًا'
        out.append({'code': 'PLOT_UPPER_STREET_DOOR', 'room_ref': [template, inside.get('id')], 'severity': 'advisory',
                    'message': _label(template, inside) + 'افترضنا أن ' + storey + ' على مستوى شارع، لأن ' + why
                               + '. لذلك عددنا باب الجدار ' + EDGE_AR[side] + ' مدخلًا من الشارع. تأكد من مناسيب الأرض، '
                               'فإن لم يكن أمام الباب شارع أو رصيف فارسم خلفه شرفة بحاجز أو احذفه.'})
    return out[:16]


_RAIL = re.compile('railing|guard[ _-]?rail|barrier|balustrade|parapet|درابزين|دربزين|حاجز|سياج', re.I)


def _railed(room, side, line):
    """[(lo, hi)] of a room's side that a rail drawn in the room stands along."""
    from acs_geometry_contract import LEDGE_M
    out = []
    for o in room.get('objects') or []:
        if not isinstance(o, dict) or not _RAIL.search('%s %s' % (o.get('kind'), o.get('name'))) or not all(_num(o.get(k)) for k in 'xzw'):
            continue
        x, z = room['rect'][0] + o['x'], room['rect'][1] + o['z']
        along, across = (x, z) if side in ('N', 'S') else (z, x)
        turned = _num(o.get('rot')) and round(o['rot'] / 90) % 2 == 1
        if turned == (side in ('E', 'W')) and abs(across - line) <= LEDGE_M + EPS:
            out.append((along - o['w'] / 2, along + o['w'] / 2))
    return out


def _open_runs(room, side, rooms, roofs, below):
    """[(the hall it looks down on, or None for the air, metres)] of a side a person walks off: no wall and no rail
    on it, behind it no floor of the storey (its stair counts as one) and no roof of the storey below (``roofs``)."""
    from acs_geometry_contract import LEDGE_M, open_air
    from acs_plan_integrity import _minus
    from acs_residential_access import OPPOSITE, PASSAGE_MIN_M, WALL_GAP_M, edge, no_floor, open_side, outdoor_role, walled_from
    line, lo, hi = edge(room, side)
    flat, half = side in ('N', 'S'), WALL_GAP_M / 2
    near = line if side in ('S', 'E') else line - LEDGE_M
    strip = lambda a, b: (a, near, b - a, LEDGE_M) if flat else (near, a, LEDGE_M, b - a)
    metres = lambda left: sum(r[2 if flat else 3] for r in left if min(r[2:]) >= PASSAGE_MIN_M - EPS)
    left, out = [strip(lo, hi)], []

    def take(rect):
        """The metres of the side over ``rect``, which is taken off it: a room behind the wall touches it."""
        nonlocal left
        x, z, w, d = (rect[0], rect[1] - half, rect[2], rect[3] + 2 * half) if flat else (rect[0] - half, rect[1], rect[2] + 2 * half, rect[3])
        over = [(max(a, x), max(b, z), min(a + c, x + w) - max(a, x), min(b + e, z + d) - max(b, z)) for a, b, c, e in left]
        left = [piece for r in left for piece in _minus(r, (x, z, w, d))]
        return metres(over)
    # A space with no floor beside the room, and no wall between the two.
    wells = [r for r in rooms if r is not room and no_floor(r) and not walled_from(room, side, r) and not walled_from(r, OPPOSITE[side], room)]
    for rect in [strip(a, b) for a, b in _railed(room, side, line)] + [r['rect'] for r in rooms if r is not room and not any(r is w for w in wells)]:
        take(rect)
    out += [(well, take(well['rect'])) for well in wells]
    if open_side(room, side):       # the outline of an open-plan hall is a wall to the air, not to a well beside it
        for rect in roofs:
            take(rect)
        out += [(hall, take(hall['rect'])) for hall in below if not open_air(hall) and not outdoor_role(hall)]
        out.append((None, metres(left)))
    return [(hall, round(run, 2)) for hall, run in out if run >= PASSAGE_MIN_M - EPS]


def open_edge_notes(building):
    """Advice: a room of a storey above the street's with a side a person walks off, as through a door onto a fall
    (fall_findings). It is told, never stopped for: plans kept from before may hold one. Left out: a space outside,
    whose rail no plan here states (a balcony, a terrace), an outside stair, and the halls of a storey whose own name
    puts it on a street (acs_residential_access.on_a_street): a slope in the brief takes no note away."""
    from acs_geometry_contract import core_room
    from acs_residential_access import OPPOSITE, enclosed, no_floor, on_a_street, open_side, outdoor_role, shaft, upper_hall
    from acs_room_shape import EDGE_AR
    from acs_storey_names import said_name
    levels, found, roofs = _from_street(building), {}, {}
    met = {_index(l) for l in levels if on_a_street(l)}
    for template, indices in _groups(building, 'upper'):
        rooms = _rooms(building, template)
        void = any(no_floor(r) for r in rooms)
        for room in rooms:
            sides = [side for side in OPPOSITE if void or open_side(room, side)]
            if not sides or outdoor_role(room) or no_floor(room) or shaft(room) or core_room(room) and not enclosed(room):
                continue
            for index in indices:
                if index in met and upper_hall(room):
                    continue
                if index not in roofs:
                    under = [l for l in levels if _index(l) < index][-1]
                    roofs[index] = _roofs_under(building, index), _rooms(building, under['template'])
                for side in sides:
                    for hall, run in _open_runs(room, side, rooms, *roofs[index]):
                        key = template, room.get('id'), side, run, hall and said_name(hall)
                        found.setdefault(key, (room, []))[1].append(index)
    return [{'code': 'PLOT_UPPER_OPEN_EDGE', 'room_ref': [template, rid], 'severity': 'advisory',
             'message': _label(template, room) + 'الجانب ' + EDGE_AR[side] + ' مفتوح بطول ' + _fmt(run) + ' م على '
             + ('الفراغ: لا جدار عليه، ولا أرضية خلفه في هذا الدور ولا سطح تحته. أغلقه بجدار، ولو بنافذة فيه، أو ضع عليه حاجزًا يمنع السقوط.'
                if hall is None else '«' + hall + '» بلا حاجز، ولا أرضية خلفه في هذا الدور. ضع على حافته حاجزًا يمنع السقوط.')
             + _where(indices, building)}
            for (template, rid, side, run, hall), (room, indices) in found.items()][:16]


def _upper_notes(building, advisory, brief=None):
    """What an upper storey is told, never stopped for: a lobby repeated upstairs, and a door
    onto the roof below, which needs a paved terrace with a rail before anyone uses it."""
    street = {(row[0], id(row[5][0]), at) for row, _, *way_in in _upper_voids(building, brief) for at in way_in}
    for template, indices in _groups(building, 'upper'):
        for room in _rooms(building, template):
            again = [i for i in indices if (template, id(room), i) not in street]
            if again and room.get('role') == 'entrance' and not room.get('unit_id'):
                advisory.append({'code': 'PLOT_UPPER_ENTRANCE_LOBBY', 'room_ref': [template, room.get('id')],
                                 'severity': 'advisory', 'message': _label(template, room)
                                 + 'بهو مدخل العمارة يتكرر في دور علوي؛ فراغ الدور المتكرر المشترك بسطة الدرج فقط.'
                                 + _where(again, building)})
    for template, room, _, _, over, _ in upper_doors(building):
        if over:
            advisory.append({'code': 'PLOT_UPPER_TERRACE_DOOR', 'room_ref': [template, room.get('id')], 'severity': 'advisory',
                             'message': _label(template, room) + 'باب خارجي في دور علوي يفتح على سطح الدور الأسفل؛ '
                                        'يحتاج سطحًا مستخدمًا وحاجزًا وتصريف مياه قبل اعتماده.' + _where(over, building)})


def drop_fall_doors(building, others=None, locked=(), split=True, brief=None, asked=False, edit=False):
    """Take away every upper door that opens onto a fall, when nothing else becomes a finding
    without it: a room whose only door it is keeps it. A door the customer is asked
    about (_upper_voids) is left to his answer; with ``asked``, his «لا», those alone are taken. Without ``split`` a door of
    a layout shared with the street storey is left. ``others()`` is the set of the plan's other
    findings, as the review reads them unless given; ``locked`` holds (template, room id). Changes ``building``;
    [(template, the room it led out of, what the note of it adds (_way_in_words), its wall, the storeys that lost it)].

    One door he would be asked about goes unasked: the street's entrance drawn again upstairs in the same place
    (acs_residential_access.street_entrance_again), a slip of a design or a layout that arrives whole. Not in the owner's
    own drawing or after a change to a saved plan (``edit``): he asked for that door, or has seen it. And not where the
    brief tells of an upper street or entrance (upper_street_told): it may be the one he asked for.

    The doors of one storey are tried together, and by halves where one of them is needed: read
    again after every single door, a hotel of 1,080 rooms took minutes to save (26 Dec 2026)."""
    from acs_residential_access import APART, detail_issues, issues_as_drawn, street_entrance_again, upper_street_told
    others = others or (lambda: {i.get('message') or i.get('code') for i in issues_as_drawn(building) + detail_issues(building)})
    slips = not (asked or edit or upper_street_told(brief))
    removed, kept, before, size = [], set(), {}, None
    while True:     # each layout is read on its own (``apart``), whichever of the storeys drawn alike keeps its door
        rows = [(*row[:3], [i for i in void if (held is not None if asked else i != held)
                            or slips and street_entrance_again(building, row[5][0], row[2])], *row[4:])
                for row, void, _, held in _upper_voids(building, brief, apart=True)]
        rows = [r for r in rows if r[3] and id(r[2]) not in kept]
        if not rows:
            return removed
        template, void = rows[0][0], rows[0][3]
        levels = [l for l in building['levels'] if l.get('template') == template]
        fall = [l for l in levels if _index(l) in void]
        shared = len(fall) < len(levels)
        rows = [r for r in rows if r[0] == template and set(r[3]) == set(void)]
        left = [r for r in rows if (template, r[1].get('id')) in locked or shared and not split]
        if left:
            kept.update(id(r[2]) for r in left)
            continue
        rows = rows[:size]
        if shared:
            # One layout serves the ground storey too, where the same door is its entrance:
            # the storeys above get a copy of it, and lose the door there alone.
            own = template + APART
            while own in building['floors']:
                own += '_'
            building['floors'][own] = copy.deepcopy(building['floors'][template])
            for level in fall:
                level['template'] = own
        else:
            own = template
        # The other findings before the doors go, with the storeys drawn as they are now: one that names the storeys or
        # the layout of its room is told in other words once they are drawn apart, and is no new finding (26 Dec 2026).
        drawn = (own, *map(_index, fall)) if shared else None
        if drawn not in before:
            before[drawn] = others()
        # The room each door stands on and the one it leads out of, in the layout that loses it.
        twin = {id(r): c for r, c in zip(building['floors'][template]['rooms'], building['floors'][own]['rooms'])}
        drop, was = {}, []
        for _, room, door, _, _, _ in rows:
            drop.setdefault(id(room), (room, set()))[1].add(next(i for i, d in enumerate(room['doors']) if d is door))
        for room, places in drop.values():
            spot = twin[id(room)]
            was.append((spot, spot['doors']))
            spot['doors'] = [d for i, d in enumerate(spot['doors']) if i not in places]
        found = others()
        if found <= before[drawn]:
            removed += [(own, twin[id(r[5][0])], _way_in_words(building, r, void), r[5][1], [_index(l) for l in fall])
                        for (r,) in _each_door((r,) for r in rows)]
            before, size = {None: found}, size and size * 2
            continue
        for spot, doors in was:
            spot['doors'] = doors
        if own != template:
            del building['floors'][own]
            for level in fall:
                level['template'] = template
        if len(rows) == 1:
            kept.add(id(rows[0][2]))
        size = max(1, len(rows) // 2)


def stalls(building, rules):
    """Every front-setback stall position that fits beside the entrance path.

    This is the capacity layout the parking check counts (not stored). The plan
    draws only the requested stalls: see ``requested_stalls``."""
    return _front_row(building, rules)[0]


def requested_stalls(building, rules):
    """The stalls the plan draws: the requested count, not the capacity.

    Picks the fitting positions nearest the entrance path (ties: the lower
    position), keeps the capacity layout's order, and never draws more than
    fit; a shortfall is reported by ``check``."""
    row, gap = _front_row(building, rules)
    required = (rules.get('parking') or {}).get('required')
    if type(required) is not int or required >= len(row):
        return row
    if required <= 0:
        return []
    primary = rules['streets'][0]
    axis = 0 if primary in ('N', 'S') else 1
    centre = lambda s: s[axis] + s[axis + 2] / 2
    keep = sorted(range(len(row)), key=lambda i: (abs(centre(row[i]) - gap), i))[:required]
    return [row[i] for i in sorted(keep)]


def _front_row(building, rules):
    """(stall rectangles that fit, the entrance path's centre along the frontage)."""
    park = rules['parking']
    if park.get('placement') != 'front_setback' or not park.get('required'):
        return [], None
    levels = _from_street(building)
    if not levels:
        return [], None
    W, D = rules['land']['w'], rules['land']['d']
    primary = rules['streets'][0]
    rooms = _rooms(building, levels[0]['template'])
    stall_w, stall_d = _stall(rules)
    depth = min([_face_distance(building, rules, r, primary, True) for r in rooms] or [0.0])
    if depth < stall_d - EPS:
        return [], None
    along = W if primary in ('N', 'S') else D
    gap = along / 2
    for room in rooms:
        for door in room.get('doors') or []:
            if isinstance(door, dict) and door.get('edge') == primary:
                other, c = _across(rooms, room, door)
                if c is not None and other is None:
                    gap = c[0] if primary in ('N', 'S') else c[1]
                    if room.get('role') in ('entrance', 'lobby') and not room.get('unit_id'):
                        break
        else:
            continue
        break
    out = []
    for lo, hi in ((0.0, gap - PATH_W / 2), (gap + PATH_W / 2, along)):
        n = int(math.floor((hi - lo) / stall_w + 1e-9)) if hi > lo else 0
        for i in range(n):
            s = round(lo + i * stall_w, 3)
            out.append({'N': [s, 0.0, stall_w, stall_d], 'S': [s, D - stall_d, stall_w, stall_d],
                        'W': [0.0, s, stall_d, stall_w], 'E': [W - stall_d, s, stall_d, stall_w]}[primary])
    return out, gap


def _stall(rules):
    """The stall the rules were resolved with ([w, d]); revisions before phase 2 carry the default."""
    stall = (rules.get('parking') or {}).get('stall_m')
    if isinstance(stall, list) and len(stall) == 2 and all(_num(v) and STALL_SIDE_MIN_M <= v <= 8 for v in stall):
        return float(stall[0]), float(stall[1])
    return STALL_W, STALL_D


def parking_capacity(building, rules):
    park = rules['parking']
    if park.get('placement') == 'front_setback':
        return len(stalls(building, rules))
    if park.get('placement') == 'pilotis':
        levels = _from_street(building)
        area = sum(r['rect'][2] * r['rect'][3] for r in _rooms(building, levels[0]['template'])
                   if r.get('role') == 'parking') if levels else 0
        return int(math.floor(area / PILOTIS_M2_PER_STALL + 1e-9))
    return 0


def _car_stalls(building):
    """The car stalls a plan draws, in its parking rooms and on its land: one count for the
    review, the sheets and the report (acs_site_features.car_stalls)."""
    try:
        from acs_site_features import car_stalls
        return car_stalls(building)
    except Exception:
        return {'drawn': 0, 'usable': 0, 'short': [], 'holds': 0, 'undivided_m2': 0.0}


def drawn_stalls_words(building):
    """What a plan draws for cars, in the words of a review note: «موقفان», «4 مواقف أصغر من
    مقاس الموقف 2.5 × 5.5 م», «لا شيء». A stall drawn too short is short, never absent, and
    a car park not divided into stalls is said by its area, never as a number of them."""
    from acs_site_features import stalls_said
    found = _car_stalls(building)
    if found['undivided_m2']:
        area = stalls_said(dict(found, drawn=0))
        return (_stalls_words(found['drawn']) + '، و' if found['drawn'] else '') + area
    drawn, usable, size = found['drawn'], found['usable'], _fmt(STALL_W) + ' × ' + _fmt(STALL_D) + ' م'
    if not drawn:
        return 'لا شيء'
    if usable == drawn:
        return _stalls_words(drawn)
    if not usable:
        return _stalls_words(drawn) + ' أصغر من مقاس الموقف ' + size
    return _stalls_words(drawn) + '، يصلح منها ' + _stalls_words(usable) + ' (مقاس الموقف ' + size + ')'


def _drawn_stalls(building):
    """The car stalls a plan draws at a usable size, wherever on the plot (_car_stalls), and
    the most that a car park not divided into stalls could take: no plan is told that
    cars do not fit where nobody has drawn them yet.
    Launch QA round 2 (P-102, «إطلاق2-مخطط»): «يتسع الارتداد الأمامي لـ 0 فقط» of an
    owner's plan that draws its two stalls beside the house, with «عدد المواقف 2»
    confirmed in the same review."""
    found = _car_stalls(building)
    return int(found['usable'] + found['holds'])


def _distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _asked(understood, drawn, tick):
    """The ``ask`` of a finding that stops the plan only because of words read in his description."""
    from acs_brief_check import ask
    return {'ask': ask(understood, drawn, tick=tick)}


def _zoning(building, rules, blocking, advisory):
    hard = bool(rules.get('zoning_requested'))       # read in his words, and in nothing else (zoning_requested)
    target = blocking if hard else advisory
    severity = 'error' if hard else 'advisory'
    single = rules.get('dwelling') == VILLA
    street = [_index(l) for l in _from_street(building)[:1]]
    for template, indices in _groups(building, 'ground' if single else 'all'):
        where = _where(indices, building)
        rooms = _rooms(building, template)
        entries = _entries(rooms, single, at_ground=bool(set(street) & set(indices)))
        for unit in dict.fromkeys(e[0] for e in entries):
            doors = [(room, c) for u, room, c, _ in entries if u == unit]
            own = rooms if single else [r for r in rooms if r.get('unit_id') == unit]
            majlis = [r for r in own if r.get('role') == 'majlis']
            inner = [m for r in majlis for m in _door_centres(r)]
            if inner:       # a majlis with no door is told that by the review of every plan
                own_entry = any(room.get('role') == 'majlis' for room, _ in doors)
                near = min(_distance(c, m) for _, c in doors for m in inner)
                if not own_entry and near > ENTRY_MAJLIS_MAX_M + EPS:
                    target.append({'code': 'PLOT_ZONING_MAJLIS_FAR', 'room_ref': [template, majlis[0].get('id')],
                                   'severity': severity, 'message': _label(template, majlis[0]) + 'المجلس يبعد نحو '
                                   + _fmt(near) + ' م عن باب ' + ('المسكن' if single else 'الشقة') + '؛ اجعله بجوار المدخل (حتى '
                                   + _fmt(ENTRY_MAJLIS_MAX_M) + ' م) حتى لا يعبر الضيوف منطقة الأسرة.' + where,
                                   **(_asked('المجلس قريب من المدخل', 'يبعد نحو ' + _fmt(near) + ' م عن باب ' + ('المسكن' if single else 'الشقة'),
                                             'أقبل المجلس في مكانه') if hard else {})})
            for bed in (r for r in own if r.get('role') == 'bedroom'):
                close = min((_distance(c, b) for _, c in doors for b in _door_centres(bed)), default=None)
                if close is not None and close < ENTRY_BEDROOM_MIN_M - EPS:
                    target.append({'code': 'PLOT_ZONING_BEDROOM_AT_ENTRY', 'room_ref': [template, bed.get('id')],
                                   'severity': severity, 'message': _label(template, bed) + 'باب غرفة النوم على بعد '
                                   + _fmt(close) + ' م من باب ' + ('المسكن' if single else 'الشقة') + '؛ أبعده '
                                   + _fmt(ENTRY_BEDROOM_MIN_M) + ' م على الأقل أو اجعل منطقة الضيوف بينهما.' + where,
                                   **(_asked('غرف النوم بعيدة عن المدخل', 'باب غرفة نوم على بعد ' + _fmt(close) + ' م من باب '
                                             + ('المسكن' if single else 'الشقة'), 'أقبل غرفة النوم في مكانها') if hard else {})})


def _stair_mouths(room, rooms, stairs):
    """Where the stair opens onto ``room``: centres of the doors between them
    (on either room) and, where one of them has no wall on that side, the whole
    shared run, as ((x0, z0), (x1, z1)) segments (a door is a zero-length one)."""
    from acs_residential_access import OPPOSITE as OPP, edge, wall
    mouths = []
    for stair in stairs:
        for side, other_side in OPP.items():
            line, lo, hi = edge(room, side)
            line2, lo2, hi2 = edge(stair, other_side)
            a, b = max(lo, lo2), min(hi, hi2)
            if abs(line - line2) > EPS or b - a <= EPS:
                continue
            def point(t):
                return (t, line) if side in ('N', 'S') else (line, t)
            if not wall(room, side) or not wall(stair, other_side):
                mouths.append((point(a), point(b)))
                continue
            for owner, target, edge_side in ((room, stair, side), (stair, room, other_side)):
                for door in owner.get('doors') or []:
                    if isinstance(door, dict) and door.get('edge') == edge_side:
                        across, c = _across(rooms, owner, door)
                        if across is target and c is not None:
                            mouths.append((c, c))
    return mouths


def _to_mouth(point, mouth):
    (x0, z0), (x1, z1) = mouth
    px, pz = point
    dx, dz = x1 - x0, z1 - z0
    t = 0.0 if dx == dz == 0 else max(0.0, min(1.0, ((px - x0) * dx + (pz - z0) * dz) / (dx * dx + dz * dz)))
    return math.hypot(px - (x0 + t * dx), pz - (z0 + t * dz))


def _landing(building, rules, blocking, advisory):
    """A flat's entry opens onto the stair or onto a landing the stair opens onto:
    a common room at most LANDING_MAX_M long, or a landing hall (not a corridor,
    at most LANDING_HALL_RATIO times as long as wide) whose flat door is within
    LANDING_MAX_M of the stair. Live QA R-1 (2026-11-29): on the site's own
    example the landing between the two flats grows with the frontage (6.4-7.2
    x 4 m on an 18-20 m wide envelope); measuring only its longest side called
    it a corridor and blocked both flats, although their doors were 1.7 and
    5.5 m from the stair door. A stair opening onto the landing counts whichever
    room carries the door, or with no wall between them. A common corridor
    longer than LANDING_MAX_M still fails (the reviewed 3 x 15 m corridor)."""
    if not rules.get('landing_entries') or rules.get('dwelling') == VILLA:
        return
    said = rules.get('landing_source') == 'words'    # else he ticked the box, and it holds
    for template, indices in _groups(building, 'upper'):
        rooms = _rooms(building, template)
        stairs = [r for r in rooms if stair_room(r)]
        mouths = {}
        for room in rooms:
            if room.get('unit_id') or core_room(room):
                continue
            found = _stair_mouths(room, rooms, stairs)
            if found:
                mouths[id(room)] = (room, found)
        for unit, room, c, other in _entries(rooms, False):
            if other in stairs:
                continue
            landing = mouths.get(id(other))
            if landing is not None:
                long_side, short_side = max(other['rect'][2:]), min(other['rect'][2:])
                if long_side <= LANDING_MAX_M + EPS:
                    continue
                hall = other.get('role') != 'corridor' and long_side <= LANDING_HALL_RATIO * short_side + EPS
                if hall and min(_to_mouth(c, m) for m in landing[1]) <= LANDING_MAX_M + EPS:
                    continue
            blocking.append({'code': 'PLOT_ENTRY_NOT_ON_LANDING', 'room_ref': [template, room.get('id')],
                             'severity': 'error', 'message': _label(template, room) + 'مدخل ' + _unit_name(unit, unit_names(building))
                             + ' يفتح على ' + ('ممر مشترك' if other and other.get('role') == 'corridor' else 'فراغ مشترك')
                             + ' وليس على بسطة الدرج كما طلبت. افتح الشقة مباشرة على ردهة الدرج.' + _where(indices, building),
                             **(_asked('باب كل شقة على بسطة الدرج', 'باب ' + _unit_name(unit, unit_names(building)) + ' على '
                                       + ('ممر مشترك' if other and other.get('role') == 'corridor' else 'فراغ مشترك'),
                                       'أقبل باب الشقة في مكانه') if said else {})})


def _unit_areas(building, rules, advisory):
    target = rules.get('unit_area_target_m2')
    if not _num(target) or target <= 0:
        return
    tol = rules.get('unit_area_tolerance', UNIT_AREA_TOLERANCE)
    for template, indices in _groups(building):
        areas, rooms = {}, _rooms(building, template)
        for room in rooms:
            if isinstance(room.get('unit_id'), str) and room['unit_id']:
                areas[room['unit_id']] = areas.get(room['unit_id'], 0.0) + _covered(room, rooms)
        off = {u: a for u, a in areas.items() if abs(a - target) > target * tol + EPS}
        if off:
            first = next(r for r in _rooms(building, template) if r.get('unit_id') == next(iter(off)))
            advisory.append({'code': 'PLOT_UNIT_AREA_OFF_TARGET', 'room_ref': [template, first.get('id')],
                             'severity': 'advisory', 'message': _label(template, first) + 'مساحات الشقق: '
                             + '، '.join(_unit_name(u, unit_names(building)) + ' نحو ' + _fmt(a) + ' م²' for u, a in sorted(off.items()))
                             + '، خارج الهدف ' + _fmt(target) + ' م² ±' + _fmt(tol * 100) + '٪ من تقدير الخيار المختار.' + _where(indices, building)})


def _past(env, land, sides):
    """The envelope ``env`` [x, z, w, d] with its lines on ``sides`` moved out to the land's edge."""
    x0, z0, x1, z1 = env[0], env[1], env[0] + env[2], env[1] + env[3]
    x0, x1 = 0.0 if 'W' in sides else x0, land['w'] if 'E' in sides else x1
    z0, z1 = 0.0 if 'N' in sides else z0, land['d'] if 'S' in sides else z1
    return [x0, z0, x1 - x0, z1 - z0]


def check(building, rules, brief=None):
    """Return (blocking, advisory) findings for a revision with plot rules (``brief``: the customer's words).

    Hard rules block approval: rooms outside the envelope, coverage, openings
    on a neighbour's plot line, parking shortfall, upper external doors, and
    landing entries / guest zoning when the brief explicitly asked for them.
    """
    blocking, advisory = [], []
    rules = usable(rules)
    if rules is None:
        return [{'code': 'PLOT_RULES_INVALID', 'severity': 'error',
                 'message': 'بيانات اشتراطات الأرض في هذه النسخة غير صالحة؛ أعد التوليد من بيانات الأرض.'}], []
    levels = _occupied(building)
    env, sides = face_envelope(rules), face_sides(rules)
    read = [s for s in rules.get('read_setbacks') or [] if s in SIDES]
    beyond = _past(env, rules['land'], read)
    for template, indices in _groups(building):
        out = [r for r in _rooms(building, template) if not _faces_inside(building, r, env, sides)]
        if out:
            # Past a line that was only read in his words, and no other: he is asked, once.
            only_read = read and all(_faces_inside(building, r, beyond, sides) for r in out)
            blocking.append({**(_asked('ارتداد ' + '، '.join(SIDE_AR[s] + ' ' + _fmt(rules['setbacks_m'][s]) + ' م' for s in read),
                                       'المبنى أقرب من ذلك إلى حد الأرض', 'أقبل موقع المبنى كما رُسم') if only_read else {}),
                             'code': 'PLOT_OUTSIDE_ENVELOPE', 'room_ref': [template, out[0].get('id')], 'severity': 'error',
                             'message': _label(template, out[0]) + ar_count(len(out), 'فراغ واحد', 'فراغان', 'فراغات', 'فراغًا') + (
                                 ' تتجاوز ' + {1: 'جدرانه', 2: 'جدرانهما'}.get(len(out), 'جدرانها')
                                 + ' الخارجية المساحة القابلة للبناء ' if sides else ' خارج المساحة القابلة للبناء ')
                             + '(x من ' + _fmt(env[0]) + ' إلى ' + _fmt(env[0] + env[2]) + '، z من ' + _fmt(env[1])
                             + ' إلى ' + _fmt(env[1] + env[3]) + ('، حتى الوجه الخارجي للجدار' if sides else '')
                             + ') — داخل الارتدادات: ' + '، '.join(_called(r) for r in out[:6])
                             + ('…' if len(out) > 6 else '') + '.' + _where(indices, building)})
    land = rules['land']['w'] * rules['land']['d']
    # Audit ENG-09, FB-09 (D1-62): each storey is measured against the ratio its clause
    # gives it: the ground floor's (2-4 (1), 1-4 (1)), the first and typical floors of an
    # apartment building at 2-4 (2), a villa's first floor at 1-4 (2). A storey no clause
    # or plot datum gives a ratio (a basement, a villa storey above the first, any storey
    # under a ratio the user gave for the ground) is held to the ground ratio, and its
    # finding says that this is an assumption.
    sized = [(sum(_covered(r, rooms) for rooms in [_rooms(building, l['template'])] for r in rooms), l) for l in levels]
    street = _from_street(building)[:1]
    ground = next((s for s in sized if any(s[1] is l for l in street)), None)
    over = []
    for footprint, level in sized:
        ratio, ref = coverage_limit(rules, 0 if ground is not None and level is ground[1] else level.get('index'))
        if footprint > ratio * land + 1e-6:
            over.append((footprint, level, ratio, ref))
    if over:
        ground_over = [o for o in over if ground is not None and o[1] is ground[1]]
        footprint, level, ratio, ref = ground_over[0] if ground_over else max(over, key=lambda o: o[0] / land - o[2])
        message = ('مساحة الدور ' + _fmt(footprint) + ' م² = ' + _fmt(footprint / land * 100)
                   + '٪ من الأرض، أكثر من نسبة البناء ' + _fmt(ratio * 100) + '٪'
                   + (' (' + ref + ')' if ref not in (None, 'ground') else '') + '.')
        if ref is None:
            message += (' لا تذكر بيانات الأرض حدًّا مختلفًا لهذا الدور، فطُبّقت عليه نسبة الدور الأرضي'
                        ' احتياطًا؛ راجع ذلك مع أمانة منطقتك.')
        index = level.get('index')
        blocking.append({'code': 'PLOT_COVERAGE_EXCEEDED', 'severity': 'error',
                         'message': message + (_where([index], building) if type(index) is int else '')})
    _openings(building, rules, blocking, advisory)
    park = rules['parking']
    if park.get('placement') == 'none':
        if park.get('regulatory_default'):
            advisory.append({'code': 'PLOT_PARKING_NOT_PROVIDED', 'severity': 'advisory',
                             'message': 'لا مواقف في هذا المقترح باختيارك؛ الاشتراط الافتراضي '
                             + ar_count(park['regulatory_default'], 'موقف واحد', 'موقفان', 'مواقف', 'موقفًا')
                             + ' داخل حدود الملكية.'})
    elif park.get('required'):
        capacity = max(parking_capacity(building, rules), _drawn_stalls(building))
        if capacity < park['required']:
            found = _car_stalls(building)
            where = 'الارتداد الأمامي' if park['placement'] == 'front_setback' else 'مواقف الدور الأرضي'
            blocking.append({'code': 'PLOT_PARKING_SHORTFALL', 'severity': 'error',
                             'message': 'المواقف المطلوبة ' + str(park['required']) + ' ويتسع ' + where + ' في هذا المخطط لـ '
                             + str(capacity) + ' فقط' + (' (عمق الارتداد أمام المبنى أقل من ' + _fmt(_stall(rules)[1]) + ' م أو الواجهة لا تكفي)'
                                                         if park['placement'] == 'front_setback' else '')
                             + ('، والمرسوم ' + drawn_stalls_words(building) if found['drawn'] > found['usable'] else '') + '.'})
    blocking += fall_findings(building, brief)
    _upper_notes(building, advisory, brief)
    found = rules.get('villa_units') if rules.get('dwelling') == VILLA_UNITS else None
    frontage = found.get('frontage_m') if isinstance(found, dict) else None
    if _num(frontage) and villa_units_frontage_note(frontage):
        advisory.append({'code': 'PLOT_VILLA_UNITS_FRONTAGE', 'severity': 'advisory',
                         'message': villa_units_frontage_note(frontage)})
    if street and rules.get('dwelling') in (APARTMENTS, VILLA_UNITS):
        ground_rooms = _rooms(building, street[0]['template'])
        door_sides = {d.get('edge') for r in ground_rooms if not r.get('unit_id') and r.get('role') in ('entrance', 'lobby')
                      for d in r.get('doors') or [] if isinstance(d, dict) and d.get('edge') in _OUT
                      and _across(ground_rooms, r, d)[0] is None}
        if door_sides and not door_sides & set(rules['streets']):
            advisory.append({'code': 'PLOT_ENTRANCE_NOT_ON_STREET', 'severity': 'advisory',
                             'message': 'باب مدخل ' + ('الفيلا' if rules.get('dwelling') == VILLA_UNITS else 'العمارة')
                             + ' لا يطل على الشارع (' + '، '.join(SIDE_AR[s] for s in rules['streets']) + ').'})
    # The rules about a door between two rooms read it whichever of the two it is written in.
    from acs_residential_access import as_drawn
    drawn = as_drawn(building)
    _landing(drawn, rules, blocking, advisory)
    # Readiness FB-10 (D1-64): the dead-end corridors are measured on every building
    # type by acs_life_safety.dead_ends (the review's type rules), not here.
    _unit_areas(building, rules, advisory)
    _zoning(drawn, rules, blocking, advisory)
    return blocking[:128], advisory[:128]


# ── a revision without plot rules (review 2026-12-01 #8) ─────────────────────
# Setbacks, coverage and parking were checked only on revisions generated with
# plot rules: 12 of 15 live projects had none, among them a villa on its plot
# lines at 91% coverage. Every residential revision is now measured, against the
# defaults above (and the street the site names) when nothing was stated. What
# rests on defaults is told, never blocking; a plot line the owner stated (his
# confirmed brief program) blocks where a room crosses it, unless the plan is
# his own drawing read from a file, which is read as drawn.
#
# Phone QA 2026-12-08 (FV-2): a villa from the ACS Designer records its setbacks
# in site.setbacks_m (1.5 m to the neighbours, listed in its assumptions) and has
# no stamped rules. A chat edit pushed its kitchen 0.5 m past the east line, its
# window 1 m from the neighbour, and the review told it as «للعلم» under the note
# that no plot rules were set for this version. The setbacks a version records
# are its stated plot lines too: a room or a window that crosses one keeps its
# severity, and the note is said only of what truly rests on defaults.
DEFAULT_NOTE = 'تنبيه بقيم افتراضية (لم تُحدَّد اشتراطات الأرض لهذه النسخة): '
# What the plot itself decides: setbacks, coverage, openings on a neighbour's
# line, parking. The layout notes of check() (zoning, landings, corridors, unit
# areas, upper doors) belong to the plot rules a revision was generated with.
DEFAULT_CODES = frozenset({'PLOT_OUTSIDE_ENVELOPE', 'PLOT_COVERAGE_EXCEEDED', 'PLOT_OPENING_ON_BOUNDARY',
                           'PLOT_WINDOW_TOO_CLOSE', 'PLOT_WINDOW_BELOW_DEFAULT', 'PLOT_PARKING_SHORTFALL'})


def _site_streets(site):
    from acs_site_features import street_sides
    return street_sides(site)[:MAX_STREETS]


def site_setbacks(site):
    """{side: metres} of the setbacks a model's site records (site.setbacks_m, as the
    ACS Designer writes it; site.setbacks as its drawing reads it), each 0 to 30 m."""
    value = site.get('setbacks_m') if isinstance(site, dict) else None
    if not isinstance(value, dict) and isinstance(site, dict):
        value = site.get('setbacks')
    if not isinstance(value, dict):
        return {}
    return {side: float(value[side]) for side in SIDES if _num(value.get(side)) and 0 <= value[side] <= 30}


def _site_street_widths(site, streets):
    """Per-side widths a model's site states for its side streets."""
    from acs_site_features import street_width
    widths = {side: street_width(dict(site, street_width_m=None, street_width=None), side) for side in streets[1:]}
    return {side: width for side, width in widths.items() if _num(width) and 4 <= width <= 120}


def _flats_drawn(building):
    """The flats a plan draws: its distinct flat ids, storey by storey, a dwelling
    over two floors of the confirmed program (a duplex, review 95) counted once."""
    ids = [{r['unit_id'].strip() for r in _rooms(building, level['template'])
            if isinstance(r.get('unit_id'), str) and r['unit_id'].strip()}
           for level in _occupied(building)]
    from acs_floor_program import plan_links, stamped_program
    program = stamped_program(building)
    return sum(len(i) for i in ids) - (len(plan_links(program, ids)) if program is not None else 0)


def _parking_note(building, rows):
    """Live 2026-12-07 (three storeys, two flats a floor, no unit count stated): the
    designer drew 6 stalls in the front setback and its report said «المطلوب 9 مواقف …
    النقص 3 مواقف», while the review said nothing. An apartment building whose plan
    draws fewer stalls than 1.5 per flat (stated, else drawn) is told so in plain words,
    never blocking."""
    units = _confirmed(rows, 'unit_count')
    units = units if type(units) is int and units > 0 else _flats_drawn(building)
    if units < 2:
        return []
    from acs_life_safety import apartment_parking
    required, drawn = apartment_parking(units), _drawn_stalls(building)
    if drawn >= required:
        return []
    stalls = _stalls_words
    flats = _flats_words(units)
    return [{'code': 'PLOT_PARKING_SHORTFALL', 'severity': 'advisory',
             'message': DEFAULT_NOTE + 'تحتاج العمارة ' + stalls(required) + ' للسيارات (موقف ونصف لكل شقة × '
             + flats + '، حسب اشتراطات المباني السكنية لوزارة البلديات والإسكان)، والمرسوم في المخطط '
             + drawn_stalls_words(building) + '، فينقص ' + stalls(required - drawn)
             + '. لا يمنع ذلك الاعتماد؛ راجعه مع الأمانة قبل طلب الترخيص.'}]


def _villa_parking_note(building, rules):
    """B10: a villa with rental flats whose stalls do not fit where the defaults put them
    is told the villa's own count (clause 1-4 (14) and a space for every further unit,
    (11) and (3)) against the stalls the plan draws, never the 1.5 per flat of an
    apartment building. Never blocking."""
    found = rules.get('villa_units') or {}
    land = rules.get('land') or {}
    if not found.get('units') or not land.get('w') or not land.get('d'):
        return []
    base = villa_cars(land['w'] * land['d'])
    required, drawn = base + found['units'] - 1, _drawn_stalls(building)
    if drawn >= required:
        return []

    stalls = _stalls_words
    return [{'code': 'PLOT_PARKING_SHORTFALL', 'severity': 'advisory',
             'message': DEFAULT_NOTE + 'تحتاج الفيلا ' + stalls(required) + ' للسيارات ('
             + ('موقف للفيلا' if base == 1 else 'موقفان للفيلا') + ' وموقف لكل وحدة أخرى: '
             + villa_units_text(found) + ' — ' + DEFAULTS[VILLA]['parking_ref'] + '، والبند 1-4 (11)'
             + ('، و(3) لشقة الملحق' if found.get('annex') else '') + ')، والمرسوم في المخطط '
             + drawn_stalls_words(building) + '، فينقص ' + stalls(required - drawn)
             + '. لا يمنع ذلك الاعتماد؛ راجعه مع الأمانة قبل طلب الترخيص.'}]


# ── a requested back yard with no door from the building (round 6) ───────────
# The brief «… مع درج مركزي وحوش خلفي» got a back yard drawn behind the flats
# (fixtures/designer/light_well_flats.building) and no ground-floor door onto it,
# and the review said nothing. Told in plain words, never blocking.
_BACK_YARD = re.compile(r'(?:حوش|فناء)ا?\s+(?:ال)?خلفي'
                        r'|(?:حوش|فناء)ا?\s+(?:في|من)\s+الخلف'
                        r'|(?:حوش|فناء)ا?\s+خلف\s+(?:ال)?(?:مبنى|بيت|فيلا|فله|منزل|عماره|بنايه)'
                        r'|\bback\s*-?\s*yards?\b|\brear\s+yards?\b', re.I)
_NOT_WANTED = re.compile(r'(?:\bبدون|\bبلا|\bدون|\bغير|\bwithout|\bno)\s+$|(?:^|\s)و?لا\s+(?:\S+\s+)?$', re.I)
YARD_KINDS = frozenset({'yard', 'backyard', 'back_yard', 'rear_yard'})


def back_yard_requested(brief):
    """True when the brief asks for a back yard (حوش خلفي، فناء خلفي، back yard),
    not when it asks for none («بدون حوش خلفي»)."""
    text = _normal(brief) if isinstance(brief, str) else ''
    return any(not _NOT_WANTED.search(text[max(0, m.start() - 16):m.start()]) for m in _BACK_YARD.finditer(text))


def _yard_like(item):
    kind = str(item.get('kind') or item.get('role') or '').strip().lower()
    return kind in YARD_KINDS or 'حوش' in str(item.get('name') or '')


def _along(rect, edge):
    """(near, far, low, high) of a rect seen from a wall facing ``edge``: the
    distance range outwards and the range across the door's width."""
    x, z, w, d = rect
    if edge == 'S': return z, z + d, x, x + w
    if edge == 'N': return -(z + d), -z, x, x + w
    if edge == 'E': return x, x + w, z, z + d
    return -(x + w), -x, z, z + d


def _door_reaches(rooms, room, door, centre, target):
    """The door's own width, carried outwards, meets ``target`` (a rect, or None
    for the plot's edge) before any room of the floor stands in the way."""
    edge, half = door['edge'], _door_width(door) / 2
    line = centre[1] if edge in ('N', 'S') else centre[0]
    line = -line if edge in ('N', 'W') else line
    across = centre[0] if edge in ('N', 'S') else centre[1]
    low, high = across - half, across + half
    stop = math.inf
    if target is not None:
        near, far, t_low, t_high = _along(target, edge)
        if far <= line + EPS or min(high, t_high) - max(low, t_low) <= EPS:
            return False
        stop = max(near, line)
    for other in rooms:
        if other is room or _outside(other):
            continue
        near, far, o_low, o_high = _along(other['rect'], edge)
        if far > line + EPS and near < stop - EPS and min(high, o_high) - max(low, o_low) > EPS:
            return False
    return True


def back_yard_note(building, brief):
    """An advisory when the brief asks for a back yard and no ground-floor door
    leads onto it: onto the drawn yard (a site feature or a floor space of kind
    yard), else, with no yard drawn, out of the back wall (the side opposite the
    one street). Nothing when the plan cannot tell where the back is."""
    if not isinstance(building, dict) or not back_yard_requested(brief):
        return []
    levels = _from_street(building)
    if not levels:
        return []
    floor = _rooms(building, levels[0]['template'])
    yard_rooms = [r for r in floor if _yard_like(r)]
    rooms = [r for r in floor if not _yard_like(r)]
    site = building.get('site') if isinstance(building.get('site'), dict) else {}
    yards = [f['rect'] for f in site.get('features') or [] if isinstance(f, dict) and _yard_like(f)
             and isinstance(f.get('rect'), list) and len(f['rect']) == 4 and all(_num(v) for v in f['rect'])]
    yards += [r['rect'] for r in yard_rooms]
    streets = _site_streets(site)
    back = OPPOSITE[streets[0]] if len(streets) == 1 else None
    if yards and back is not None and rooms:
        # A yard drawn on the street side is not the back yard asked for.
        def depth(rect):
            near, far, _, _ = _along(rect, back)
            return (near + far) / 2
        middle = sum(depth(r['rect']) for r in rooms) / len(rooms)
        yards = [y for y in yards if depth(y) > middle]
    if not yards and back is None:
        return []
    for room in floor:
        for door in room.get('doors') or []:
            if not isinstance(door, dict) or door.get('edge') not in _OUT:
                continue
            other, centre = _across(rooms, room, door)
            if centre is None:
                continue
            if room in yard_rooms:
                if other is not None and not _outside(other):
                    return []   # drawn on the yard's side of the shared wall
                continue
            if not _outside(other):
                continue
            if yards and any(_door_reaches(rooms, room, door, centre, y) for y in yards):
                return []
            if not yards and door['edge'] == back and _door_reaches(rooms, room, door, centre, None):
                return []
    return [{'code': 'PLOT_BACK_YARD_NO_DOOR', 'severity': 'advisory',
             'message': 'طلبتَ حوشًا خلفيًا، ولا يوجد باب من المبنى إليه في الدور الأرضي. '
                        'لا يمنع ذلك الاعتماد؛ أضف بابًا من الدور الأرضي إلى الحوش إن أردت الخروج إليه من الداخل.'}]

# Night audit 2026-12-23 (F): the free generator draws the building alone, and its site is then the
# building itself. The review measured setbacks and coverage against that: «تبعد 0.09 م فقط عن حد
# الجار», «98.68٪ من الأرض», of a land nobody had given.
PLOT_NOT_GIVEN_AR = ('لم تُذكر أبعاد الأرض، فرُسم المبنى وحده ولم تُفحص الارتدادات ولا نسبة البناء ولا بُعد النوافذ '
                     'عن حدود الجيران. اذكر عرض الأرض وعمقها لفحصها.')
# What cannot be said without a land. The parking count is the building's own and stays.
LAND_CODES = DEFAULT_CODES - {'PLOT_PARKING_SHORTFALL'}


def plot_not_given(building, rows):
    """The free generator's own record that the brief gave no plot sizes (meta.acs_apartment.plot_given;
    a project saved before it keeps what was understood: plot null, or its area alone), while the
    site is still the building's own outline. A land the owner confirmed (``rows``), a recorded
    setback or street, or a site larger than the building is a plot, and is measured as before."""
    meta = building.get('meta') if isinstance(building.get('meta'), dict) else {}
    own = meta.get('acs_apartment')
    if not isinstance(own, dict) or own.get('schema') != 'acs.local-apartment/1':
        return False
    if 'plot_given' in own:
        given = own['plot_given'] is not False
    else:
        read = own.get('understanding')
        if not isinstance(read, dict) or 'plot' not in read:
            return False
        plot = read['plot'] if isinstance(read['plot'], dict) else {}
        given = _num(plot.get('w')) and _num(plot.get('d'))
    if given:
        return False
    site = building.get('site') if isinstance(building.get('site'), dict) else {}
    if any(_confirmed(rows, m) is not None for m in ('site_width_m', 'site_depth_m')) \
            or _site_streets(site) or site_setbacks(site):
        return False
    return all(_num(site.get(k)) and _num(own.get(m)) and abs(site[k] - own[m]) <= EPS
               for k, m in (('w', 'width_m'), ('d', 'depth_m')))


def default_check(building, brief, requirements, transcription=False, ran=None):
    """(blocking, advisory) for a revision without meta.acs_plot_rules. ``ran``, a
    list, gets "plot_defaults" when the plan was measured against the defaults."""
    meta = building.get('meta') if isinstance(building.get('meta'), dict) else {}
    from acs_drafting_standards import residential_type
    if not residential_type(meta.get('type', 'residential')):
        return [], []
    site = building.get('site') if isinstance(building.get('site'), dict) else {}
    rows = [r for r in requirements or [] if isinstance(r, dict)]
    # The owner stated the land (not only the site the model holds, which is the
    # building itself when only a building size was confirmed).
    land_stated = any(_confirmed(rows, m) is not None for m in ('site_width_m', 'site_depth_m'))
    no_plot = plot_not_given(building, rows)
    for metric, value in (('site_width_m', site.get('w')), ('site_depth_m', site.get('d'))):
        if _confirmed(rows, metric) is None and _num(value) and value > 0:
            rows.append({'metric': metric, 'expected': value})
    rows = as_drawn_type(meta.get('type'), brief, rows)     # a villa's defaults, not an apartment building's
    program = meta.get('acs_brief_program')
    if program is not None:
        from acs_brief_reader import usable as usable_program
        program = usable_program(program)
    streets = _site_streets(site)
    plot = {'streets': streets} if streets else {}
    if _site_street_widths(site, streets):
        plot['street_widths_m'] = _site_street_widths(site, streets)
    # The owner's confirmed program says its setbacks first (resolve reads them as his);
    # the setbacks the version records fill the sides it leaves (FV-2).
    given = ((program or {}).get('site') or {}).get('setbacks_m') if isinstance(program, dict) else None
    in_brief = {side for side in SIDES if isinstance(given, dict) and _num(given.get(side))}
    recorded = {side: value for side, value in site_setbacks(site).items() if side not in in_brief}
    rules, parking_set_aside, refused = None, False, None
    # Setbacks the defaults cannot measure with (none left to build on) are set aside,
    # and the version is measured as before against the defaults.
    for base in ([dict(plot, setbacks_m=recorded)] if recorded else []) + [plot]:
        for attempt in (base, dict(base, parking={'placement': 'none'})):
            try:
                rules = resolve(attempt, brief, rows, program=program)
                parking_set_aside = attempt is not base
                break
            except Exception as exc:
                refused = exc
                continue
        if rules is not None:
            break
    if rules is None:
        # Review 48: a land the defaults could not be measured on (a confirmed building
        # larger than what the default setbacks leave of it) was said nowhere. It is
        # told with resolve()'s own words; a land never stated has nothing to tell
        # (a site that is the confirmed building leaves no room for default setbacks).
        code = getattr(refused, 'code', None)
        if land_stated and isinstance(code, str) and code.startswith('PLOT_') and code != 'PLOT_SITE_REQUIRED':
            return [], [{'code': code, 'severity': 'advisory', 'message': DEFAULT_NOTE + str(refused)}]
        return [], []
    # H1 (live QA 2026-12-10): a setback the owner stated in his brief is measured to
    # the wall's outer face; a side the version only records, or a default, keeps the
    # measure the version was made with (its walls on the line, as the planners drew them).
    rules = dict(rules, face_sides=sorted(in_brief))
    # Live 2026-12-24 (a corner villa, «الارتدادات: 4 م من الشارعين», both cars drawn in the
    # yard): the row of cars ACS assumes in the front setback moves the line to 5.5 m, and
    # rooms on the owner's own 4 m were told to stand inside the setbacks. The assumed row
    # moves no line the owner stated, nor one of a plan that draws its cars itself.
    if rules['parking'].get('placement') == 'front_setback' and (
            rules['setback_sources'].get(rules['streets'][0]) == 'user'
            or 0 < (rules['parking'].get('required') or 0) <= _drawn_stalls(building)):
        try:
            line = resolve(dict(base, parking={'placement': 'none'}), brief, rows, program=program)
            rules.update({key: line[key] for key in ('envelope', 'envelope_faces') if key in line})
        except Exception:
            pass   # measured with the row, as before
    blocking, advisory = check(building, rules)
    if no_plot:
        blocking, advisory = ([i for i in items if i.get('code') not in LAND_CODES] for items in (blocking, advisory))
    elif ran is not None:
        ran.append('plot_defaults')
    stated = [side for side in SIDES if rules['setback_sources'].get(side) == 'user']
    # Openings on a stated side are measured against the stated line: told with
    # their own severity, never under the note of default values.
    on_stated = []
    if stated:
        _openings(building, rules, on_stated, on_stated, only=set(stated))
    keys = {(item['code'], tuple(item.get('room_ref') or ()), item['message']) for item in on_stated}

    def of_stated(item):
        return (item.get('code'), tuple(item.get('room_ref') or ()), item.get('message')) in keys
    hard, crossing = [], {}
    if stated and not transcription:
        for template, indices in _groups(building):
            for side in stated:
                inside = [r for r in _rooms(building, template)
                          if _face_distance(building, rules, r, side, True) < rules['setbacks_m'][side] - EPS]
                if inside:
                    crossing.setdefault(template, set()).update(id(r) for r in inside)
                    gap = min(_face_distance(building, rules, r, side, True) for r in inside)
                    where = 'في وصفك' if side in in_brief else 'في بيانات الأرض لهذه النسخة'
                    hard.append({'code': 'PLOT_SETBACK_VIOLATED', 'room_ref': [template, inside[0].get('id')],
                                 'severity': 'error', 'message': _label(template, inside[0]) + 'الارتداد من جهة '
                                 + SIDE_AR[side] + ' ' + _fmt(max(gap, 0.0))
                                 + (' م حتى الوجه الخارجي للجدار، والمذكور ' if side in in_brief else ' م، والمذكور ')
                                 + where + ' '
                                 + _fmt(rules['setbacks_m'][side]) + ' م، في: '
                                 + '، '.join(str(r.get('name') or r.get('id')) for r in inside[:6])
                                 + ('…' if len(inside) > 6 else '') + '.' + _where(indices, building)})
        hard.extend(item for item in blocking if of_stated(item))

    def told_as_stated(item):
        # A room outside the envelope only where it crosses a stated line is that
        # crossing, said above; the envelope's other lines rest on defaults.
        if item.get('code') != 'PLOT_OUTSIDE_ENVELOPE' or not crossing:
            return False
        template = (item.get('room_ref') or [None])[0]
        out = [r for r in _rooms(building, template)
               if not _faces_inside(building, r, face_envelope(rules), face_sides(rules))]
        return bool(out) and all(id(r) in crossing.get(template, ()) for r in out)
    soft = [dict(item, severity='advisory') if of_stated(item) else
            dict(item, severity='advisory', message=DEFAULT_NOTE + str(item.get('message') or ''))
            for item in blocking + advisory if item.get('code') in DEFAULT_CODES
            and not (of_stated(item) and item.get('severity') == 'error' and not transcription)
            and not told_as_stated(item)]
    # The 1.5-per-flat count is an apartment building's; a villa with flats is told its own.
    if parking_set_aside and not any(item.get('code') == 'PLOT_PARKING_SHORTFALL' for item in soft):
        if rules.get('dwelling') == APARTMENTS:
            soft.extend(_parking_note(building, rows))
        elif rules.get('dwelling') == VILLA_UNITS:
            soft.extend(_villa_parking_note(building, rules))
    if no_plot:
        soft.insert(0, {'code': 'PLOT_NOT_GIVEN', 'severity': 'advisory', 'message': PLOT_NOT_GIVEN_AR})
    return hard[:64], soft[:128]


def summary(building, rules):
    """Compact drawing data for the review UI (no authority)."""
    rules = usable(rules)
    if rules is None:
        return None
    park = rules['parking']
    # The drawing shows the requested stalls; the capacity stays a number.
    capacity = parking_capacity(building, rules) if park.get('placement') in ('front_setback', 'pilotis') else None
    widths = rules.get('street_widths_m') or {rules['streets'][0]: rules.get('street_width_m')}
    sources = rules.get('street_width_sources') or {rules['streets'][0]: rules.get('street_width_source')}
    return {'land': rules['land'], 'streets': rules['streets'], 'setbacks_m': rules['setbacks_m'],
            'street_source': rules.get('street_source'), 'street_widths_m': widths, 'street_width_sources': sources,
            'envelope': face_envelope(rules), 'max_coverage': rules['max_coverage'],
            'parking': {'placement': park.get('placement'), 'required': park.get('required'),
                        'stall_m': list(_stall(rules)), 'capacity': capacity,
                        'stalls': requested_stalls(building, rules)[:200]}}
