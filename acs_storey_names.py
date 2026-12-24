"""A storey named as the review's storey list names it (launch test round 4, L4-2).

The review's notes said «الدور 1» and «الدور 2» beside a storey list that says «الدور
الأول» and «الدور الثاني» (public/app/core/plan-labels.mjs floorLabel). The notes now use
the list's words: «الدور الأرضي»، «الدور الأول»… «الدور الحادي عشر»، «القبو»، «القبو
الثاني». Stdlib only; no provider call.
"""
from __future__ import annotations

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
