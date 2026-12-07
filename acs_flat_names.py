"""Room names that say which flat a room belongs to (launch test round 4, L4-2).

V1 of the round-4 apartment building named the ground storey's rooms «مطبخ الشقة 1»
and «مطبخ الشقة 2», but both flats on the storeys above «مطبخ», «صالة», «غرفة نوم 1»
alike. The owner's chat edit «وسّع المطبخ في الدور الأول إلى 4 × 3» could not say
which kitchen: it spent a request and changed nothing.

In a storey of two flats or more, each flat's room now carries its flat, the way the
ground storey already did: «مطبخ الشقة 1»، «صالة الشقة 2»، «غرفة نوم 1 - شقة 2»،
«ممر الشقة 1». A room no flat owns («الدرج»، «البهو»، «سطحة الدرج») keeps its name, and
a name that already says its flat is left as it is. No provider call; stdlib only.
"""
from __future__ import annotations

import re

# «الشقة 2»، «شقة 1»، «الشقة ٢», a floor program's « — الشقة 2», «flat 2».
HAS_FLAT = re.compile(r'(?:ال)?شق[ةه]\s*[0-9٠-٩]+|\b(?:flat|apartment|unit)\s*[0-9]+', re.I)


def _unit(room):
    unit = room.get('unit_id') if isinstance(room, dict) else None
    return unit.strip() if isinstance(unit, str) and unit.strip() else None


def flat_numbers(rooms):
    """{unit_id: number} for the flats of one storey, or {} for one flat or none.

    A unit id ending in a number keeps it («apartment_2» is flat 2) when every flat's
    does and no two share one; otherwise flats are numbered in drawing order."""
    units = list(dict.fromkeys(u for u in (_unit(r) for r in rooms or []) if u))
    if len(units) < 2:
        return {}
    tails = [re.search(r'(\d+)$', u) for u in units]
    numbers = [int(t.group(1)) if t else 0 for t in tails]
    if all(n > 0 for n in numbers) and len(set(numbers)) == len(numbers):
        return dict(zip(units, numbers))
    return {u: k + 1 for k, u in enumerate(units)}


def flat_name(name, number):
    """``name`` with its flat: «مطبخ» -> «مطبخ الشقة 1», «ممر الشقة» -> «ممر الشقة 1»,
    «غرفة نوم 1» -> «غرفة نوم 1 - شقة 1». A name that says its flat already is kept."""
    text = ' '.join(str(name or '').split())
    if not text or HAS_FLAT.search(text):
        return text
    if text.endswith('الشقة'):
        return text + ' ' + str(number)
    if len(text.split()) == 1:
        return text + ' الشقة ' + str(number)
    return text + ' - شقة ' + str(number)


def _occupied(model):
    out = []
    for level in model.get('levels') or []:
        if not isinstance(level, dict) or level.get('kind') == 'roof':
            continue
        template = level.get('template')
        if isinstance(template, str) and template not in out:
            out.append(template)
    return out


def name_flats(model):
    """Give each flat's rooms its flat in every storey of several flats, in place.
    Returns the number of rooms renamed."""
    if not isinstance(model, dict) or not isinstance(model.get('floors'), dict):
        return 0
    renamed = 0
    for template in _occupied(model):
        floor = model['floors'].get(template)
        rooms = [r for r in (floor.get('rooms') if isinstance(floor, dict) else None) or [] if isinstance(r, dict)]
        numbers = flat_numbers(rooms)
        if not numbers:
            continue
        for room in rooms:
            unit = _unit(room)
            if unit not in numbers or not isinstance(room.get('name'), str) or not room['name'].strip():
                continue
            name = flat_name(room['name'], numbers[unit])
            if name != room['name']:
                room['name'] = name[:120]
                renamed += 1
    return renamed
