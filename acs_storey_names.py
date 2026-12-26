"""A storey named as the review's storey list names it (launch test round 4, L4-2), and which
storey is which: below the ground (below_grade), entered from the street (street_index).

The review's notes said «الدور 1» and «الدور 2» beside a storey list that says «الدور
الأول» and «الدور الثاني» (public/app/core/plan-labels.mjs floorLabel). The notes now use
the list's words: «الدور الأرضي»، «الدور الأول»… «الدور الحادي عشر»، «القبو»، «القبو
الثاني». Stdlib only; no provider call.
"""
from __future__ import annotations

import re

_UNITS = ('', 'الأول', 'الثاني', 'الثالث', 'الرابع', 'الخامس', 'السادس', 'السابع', 'الثامن', 'التاسع')
_TENS = ('', 'العاشر', 'العشرون', 'الثلاثون', 'الأربعون', 'الخمسون', 'الستون', 'السبعون', 'الثمانون', 'التسعون')


def ordinal(n):
    """plan-labels.mjs arabicOrdinal: «الأول» … «العاشر»، «الحادي عشر» … «الحادي والعشرون»; None outside 1..99."""
    if type(n) is not int or not 1 <= n <= 99:
        return None
    if n < 10:
        return _UNITS[n]
    if n == 10:
        return _TENS[1]
    if n < 20:
        return ('الحادي' if n == 11 else _UNITS[n - 10]) + ' عشر'
    unit, tens = n % 10, _TENS[n // 10]
    return (('الحادي' if unit == 1 else _UNITS[unit]) + ' و' + tens) if unit else tens


def floor_name(index):
    """plan-labels.mjs floorLabel: «الدور الأرضي»، «الدور الأول»، «القبو»، «القبو الثاني»."""
    if type(index) is not int:
        return 'الدور ' + str(index)
    if index == 0:
        return 'الدور الأرضي'
    word = ordinal(abs(index))
    if index < 0:
        return 'القبو' if index == -1 else 'القبو ' + (word or str(abs(index)))
    return 'الدور ' + (word or str(index))


# A storey under the ground. One reading for every check, whatever number the plan gives it: the
# designers and the quick generator were told that 0 is the lowest storey, or nothing, so a
# basement stored as storey 0 is common (repair round 1, 25 Dec 2026: such a house was told that
# its ground floor's street door opens onto the air, and the free repair took the door away).
BELOW_GRADE_M = -1.0        # a storey whose floor is this far below the ground is a basement
BASEMENT_WORDS = re.compile(r'قبو|سرداب|بدروم|بدرون|basement|cellar|underground|تحت\s+(?:مستوي\s+)?(?:ال)?ارض')
_GROUND_WORDS = re.compile(r'(?:^|[\s_(-])(?:ال)?ارضي|ground')
_LETTERS = {ord(a): b for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ٱ', 'ا'), ('ة', 'ه'), ('ى', 'ي'))}


def _elevation(level):
    value = level.get('elevation')
    return value if type(value) in (int, float) and value == value else None


def _basement(level):
    """A basement by its number, its kind or its own words, whatever height it states: «الدور
    الأرضي فوق القبو» is a ground floor, «القبو تحت الدور الأرضي» is not."""
    index, kind = level.get('index'), str(level.get('kind') or '').strip().lower()
    if kind == 'basement' or (type(index) is int and index < 0):
        return True
    for key in ('name', 'id', 'kind', 'template'):
        text = re.sub('[\u064b-\u0652\u0670\u0640]', '', str(level.get(key) or '')).lower().translate(_LETTERS)
        below, ground = BASEMENT_WORDS.search(text), _GROUND_WORDS.search(text)
        if below or ground:
            return bool(below) and not (ground and ground.start() < below.start())
        if key == 'id' and re.match(r'\s*b\d', text):          # B1, B2
            return True
    return False


def below_grade(level):
    """A storey under the ground: a basement by its number, kind or words (_basement), or one whose
    floor is stated BELOW_GRADE_M or lower."""
    height = _elevation(level)
    return _basement(level) or (height is not None and height <= BELOW_GRADE_M)


def street_index(levels):
    """The index of the storey a person walks into from the street: the lowest one that is not a
    basement, whatever the plan numbers it; the lowest of all when every storey is below. A storey
    that is low by its stated height alone is under the street only where another one stands at it
    (a house on a slope): a floor a metre under the yard with nothing beside it is entered by steps.
    Live 2026-12-23: a villa's basement (index -1) was read as its ground floor, so the
    guest WC upstairs was reported missing and no room was walked to at all."""
    found = [l for l in levels if isinstance(l, dict) and type(l.get('index', 0)) is int]
    stands = [l for l in found if not _basement(l)]
    if any(abs(_elevation(l) if _elevation(l) is not None else 9.0) < -BELOW_GRADE_M for l in stands):
        stands = [l for l in stands if not below_grade(l)]
    return min((l.get('index', 0) for l in stands or found), default=0)


def number_from_street(building):
    """Number a new plan's storeys from the one entered from the street: that is 0, a basement
    under it -1. Said to the designers too; done here for one that counts from its basement up.
    True when it changed them. A plan with nothing under its street storey keeps its numbers."""
    levels = building.get('levels') if isinstance(building, dict) else None
    levels = [l for l in levels if isinstance(l, dict)] if isinstance(levels, list) else []
    if not levels or any(type(l.get('index')) is not int for l in levels):
        return False
    storeys = [l for l in levels if l.get('kind') != 'roof']
    street = street_index(storeys)
    if street <= 0 or all(l['index'] >= street for l in storeys):
        return False
    for level in levels:
        level['index'] -= street
    return True


def floors_text(indices):
    """«الدور الأول»، «الدور الأول والدور الثاني»، «الدور الأرضي، الدور الأول والدور الثاني»."""
    names = [floor_name(i) for i in indices]
    if not names:
        return ''
    return names[0] if len(names) == 1 else '، '.join(names[:-1]) + ' و' + names[-1]


# A room's role in ACS's own Arabic words (acs_residential_access.ROLE_AR and
# acs_plan_ifc_elements.ROLE_WORDS, plus the roles of the families acs_brief_check reads).
# Here because the designer's sandbox mounts this module with the checks that read it.
ROLE_LABELS = {
    "bedroom": "غرفة نوم", "master_bedroom": "غرفة نوم رئيسية", "guest_bedroom": "غرفة ضيوف",
    "maid_room": "غرفة خادمة", "driver_room": "غرفة سائق", "living": "صالة", "family": "صالة",
    "majlis": "مجلس", "dining": "غرفة طعام", "office": "مكتب", "study": "مكتب", "kitchen": "مطبخ",
    "pantry": "مخزن مطبخ", "bathroom": "حمام أو دورة مياه", "toilet": "دورة مياه", "wc": "دورة مياه",
    "ensuite": "حمام خاص", "toilet_accessible": "دورة مياه لذوي الإعاقة",
    "corridor": "ممر", "entrance": "مدخل", "lobby": "بهو", "roof_deck": "سطح", "stairs": "درج",
    "stair": "درج", "elevator": "مصعد", "storage": "مخزن", "store": "مخزن", "laundry": "غرفة غسيل",
    "closet": "خزانة", "dressing": "غرفة ملابس", "balcony": "شرفة", "terrace": "تراس",
    "courtyard": "فناء", "light_well": "منور", "parking": "موقف سيارات", "garage": "مرآب",
    "staff_room": "غرفة استراحة", "rest_room": "غرفة استراحة", "lockers": "خزائن الموظفين",
    "receiving": "منطقة الاستلام", "shipping": "منطقة الشحن", "inspection": "منطقة الفحص",
    "quarantine": "منطقة الحجز", "packing": "منطقة التغليف", "picking": "منطقة التجهيز",
    "charging": "منطقة الشحن الكهربائي", "electrical": "غرفة كهرباء", "storage_zone": "منطقة التخزين",
}
UNNAMED = "فراغ"


def said_name(room) -> str:
    """What a message calls a room: its own name, else its role in Arabic, else its id."""
    name = str(room.get("name") or "").strip()
    return name or ROLE_LABELS.get(str(room.get("role") or "").strip().lower()) or str(room.get("id") or UNNAMED)
