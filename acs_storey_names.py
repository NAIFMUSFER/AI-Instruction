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
