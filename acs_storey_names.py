"""What each storey is called, and which one is entered from the street: the one owner for
the report, the sheets, the IFC, the designer's drawings and every note.

``floor_name`` names a storey by its number: «الدور الأرضي»، «الدور الأول»… «الدور الحادي
عشر»، «القبو»، «القبو الثاني» (the page's twin is public/app/core/plan-labels.mjs
floorLabel). ``storey_name`` names a storey of a model: by the design's own Arabic name when
it has one («الملحق العلوي»، «الميزانين»), else by its number. Until 25 Dec 2026 ten modules
kept a list of their own: a customer's mezzanine was «الميزانين» in the report and the IFC,
«الدور الأول» on the approved sheet, and a basement was «الدور -1» in a note that stopped
his approval. Stdlib only; no provider call.
"""
from __future__ import annotations

from acs_geometry_contract import lift_room, stair_room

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


def floor_name(index, model=None):
    """The storey with that number: «الدور الأرضي»، «الدور الأول»، «القبو»، «القبو الثاني»;
    in a ``model``, as that model names it (storey_name)."""
    levels = _occupied(model)
    level = next((l for l in levels if l.get('index') == index), None) if type(index) is int else None
    if level is not None:
        return storey_name(level, levels)
    if type(index) is not int:
        return 'الدور ' + str(index)
    if index == 0:
        return 'الدور الأرضي'
    word = ordinal(abs(index))
    if index < 0:
        return 'القبو' if index == -1 else 'القبو ' + (word or str(abs(index)))
    return 'الدور ' + (word or str(index))


def _occupied(model):
    levels = model.get('levels') if isinstance(model, dict) else None
    return [l for l in levels if isinstance(l, dict) and l.get('kind') != 'roof'] if isinstance(levels, list) else []


def _written(level):
    name = ' '.join(level['name'].split()) if isinstance(level.get('name'), str) else ''
    return name[5:] if name.startswith('مخطط ') else name


def own_name(level, levels=()):
    """The Arabic name the design itself gives a storey, or None: one that only counts it
    («الأول»، «دور 1»), one that another of ``levels`` carries too («الدور المتكرر»), and a
    name in other letters are no name of its own."""
    name = _written(level)
    if not any('\u0621' <= ch <= '\u064a' for ch in name):
        return None
    words = name.split()
    if words[0] in ('دور', 'الدور', 'قبو', 'القبو') and len(words) == 2 and words[1].lstrip('-').isdigit():
        return None
    if type(level.get('index')) is int and floor_name(level['index']) in (name, 'الدور ' + name):
        return None
    if sum(1 for l in levels if isinstance(l, dict) and l.get('kind') != 'roof' and _written(l) == name) > 1:
        return None
    return name


def storey_name(level, levels=()):
    """What every output calls one storey of a model (a level {index, name, kind}): its own
    name, else its number. ``levels``: the model's levels, so that no two share one name."""
    if level.get('kind') == 'roof':
        return 'السطح'
    name = own_name(level, levels)
    if name:
        return name
    if type(level.get('index')) is int:
        return floor_name(level['index'])
    return str(level.get('name') or level.get('id') or level.get('template') or '')


def street_index(levels):
    """The index of the storey a person walks into from the street: the lowest one at or
    above grade, never a basement under it; the lowest of all when every storey is below.
    Live 2026-12-23: a villa's basement (index -1) was read as its ground floor, so the
    guest WC upstairs was reported missing and no room was walked to at all."""
    found = [l.get('index', 0) for l in levels if isinstance(l, dict) and type(l.get('index', 0)) is int]
    return min([i for i in found if i >= 0] or found, default=0)


def floors_text(indices, model=None):
    """«الدور الأول»، «الدور الأول والدور الثاني»، «الدور الأرضي، الدور الأول والدور الثاني»;
    in a ``model``, by the names it gives them."""
    names = [floor_name(i, model) for i in indices]
    if not names:
        return ''
    return names[0] if len(names) == 1 else '، '.join(names[:-1]) + ' و' + names[-1]


# A room's role in ACS's own Arabic words (acs_residential_access.ROLE_AR and
# the roles of the families acs_brief_check reads).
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


def role_label(role) -> str:
    """A role in Arabic, or "" for one this list does not know."""
    room = {"role": role}
    return (ROLE_LABELS.get(str(role or "").strip().lower())
            or ("درج" if stair_room(room) else "مصعد" if lift_room(room) else ""))


def said_name(room) -> str:
    """What a message calls a room: its own name, else its role in Arabic, else its id."""
    name = str(room.get("name") or "").strip()
    return name or role_label(room.get("role")) or str(room.get("id") or UNNAMED)
