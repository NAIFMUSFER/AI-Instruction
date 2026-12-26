"""What each storey is called, which one is below the ground (below_grade) and which one is
entered from the street (street_index): the one owner for the report, the sheets, the IFC,
the designer's drawings and every note.

``floor_name`` names a storey by its number: «الدور الأرضي»، «الدور الأول»… «الدور الحادي
عشر»، «القبو»، «القبو الثاني» (the page's twin is public/app/core/plan-labels.mjs
floorLabel). ``storey_name`` names a storey of a model: by the design's own Arabic name when
it has one («الملحق العلوي»، «الميزانين»), else by its number. Until 25 Dec 2026 ten modules
kept a list of their own: a customer's mezzanine was «الميزانين» in the report and the IFC,
«الدور الأول» on the approved sheet, and a basement was «الدور -1» in a note that stopped
his approval. Stdlib only; no provider call.
"""
from __future__ import annotations

import re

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
    («الأول»، «دور 1»), the word for a storey alone («الدور»), one that another of ``levels``
    carries too («الدور المتكرر»), and a name in other letters are no name of its own."""
    name = _written(level)
    if not any('\u0621' <= ch <= '\u064a' for ch in name):
        return None
    words = name.split()
    if words[0] in ('دور', 'الدور', 'قبو', 'القبو') and len(words) == 2 and words[1].lstrip('-').isdigit():
        return None
    if name in ('دور', 'الدور', 'طابق', 'الطابق'):
        return None
    if type(level.get('index')) is int and floor_name(level['index']) in (name, 'الدور ' + name):
        return None
    if sum(1 for l in levels if isinstance(l, dict) and l.get('kind') != 'roof' and _written(l) == name) > 1:
        return None
    return name


def _counted_anew(name, was, now):
    if name == floor_name(was):
        return floor_name(now)
    folded = name.translate(_LETTERS)          # letter for letter, so the places are those of ``name``
    said = re.match(r'(?:(?:ال)?(?:دور|طابق|قبو)\s+)?', folded).end()
    for n in range(99, 0, -1):                 # «الثاني عشر» before «الثاني»
        for form in (ordinal, lambda n: ordinal(n)[2:], str if said else ordinal):
            word, count = form(n), n + abs(now) - abs(was)
            if re.match(re.escape(word.translate(_LETTERS)) + r'(?!\w|\s+و)', folded[said:]):
                return name[:said] + form(count) + name[said + len(word):] if 1 <= count <= 99 else name
    return name


def recount(storeys):
    """The storeys' written names after some were added or removed. ``storeys``: [(name, its number before or
    None when it is new, its number now or None when it is gone)]. A name that counts the storey counts it
    anew («الدور الثاني»، «الثاني»، «دور ثاني»، «الطابق الثاني (إداري)»، «دور 2»), and any other is the design's own
    and stays. A mezzanine is not counted: «الدور الأول» over a new one is still «الدور الأول»."""
    def floor(number, side):
        return number - sum(1 for s in storeys if s[side] is not None and 0 < s[side] < number and _MEZZANINE.search(s[0].translate(_LETTERS)))
    return [name if None in (was, now) or was == now else _counted_anew(name, floor(was, 1), floor(now, 2)) for name, was, now in storeys]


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


def said_storeys(chosen, levels=(), label=''):
    """ («الدور الثالث»)», the names of the storeys ``chosen`` after the word ``label`` for what they are, and
    '' when the only one is called by that word («قبو» of «القبو»): never the plan's own ids. Two basements are
    «القبو» and «القبو الثاني», as every other note calls them, and storeys of one name are counted: a note that
    named two as one had the customer delete one and left him refused (26 Dec 2026)."""
    plain = lambda text: {w[2:] if w.startswith('ال') else w for w in text.translate(_LETTERS).split()}
    # One with no Arabic name of its own, under the street and numbered 0, is not «الدور الأرضي»: it is
    # counted from the street.
    low, street = {id(levels[at]) for at in under_street(levels)}, street_index(levels)

    def called(level):
        if id(level) not in low or own_name(level, levels):
            return storey_name(level, levels)
        return floor_name(min(-1, level['index'] - street)) if type(level.get('index')) is int else 'القبو'
    names = [called(level) for level in chosen]
    if len(names) == 1 and plain(names[0]) <= plain(label):
        return ''
    count = lambda name: names.count(name)
    return ' (%s)' % '، '.join(name if count(name) == 1 else '%s باسم %s' % (
        'دوران' if count(name) == 2 else '%d أدوار' % count(name), name) for name in dict.fromkeys(names))


# A storey under the ground. One reading for every check, whatever number the plan gives it: the
# designers and the quick generator were told that 0 is the lowest storey, or nothing, so a
# basement stored as storey 0 is common (repair round 1, 25 Dec 2026: such a house was told that
# its ground floor's street door opens onto the air, and the free repair took the door away).
BELOW_GRADE_M = -1.0        # a storey whose floor is this far below the ground is a basement
# «قبو» as a word of its own: «دور القبول والتسجيل» and «المراقبون» hold its letters and no basement
# (25 Dec 2026: a ground floor so named was numbered -1 and sunk 3.2 m, and a sound house refused).
BASEMENT_WORDS = re.compile(r'(?<![ء-ي])[وف]?[بلك]?(?:ال|لل)?قبو(?:ا|ان|ين|ات|ها)?(?![ء-ي])|سرداب|بدروم|بدرون|بيسمي?نت'
                            r'|basement|cellar|underground|تحت\s+(?:مستوي\s+)?(?:ال)?ارض')
# In a storey's own name «تحت مستوى الشارع» settles it even after «الدور الأرضي»: they are the words the question
# about the street asks him to write (acs_residential_access.no_entrance). In a brief they may speak of the land.
_BELOW_STREET = re.compile(r'تحت\s+(?:مستوي\s+)?(?:ال)?شارع')
# A floor half under the ground says the ground's word and is not the ground floor.
_HALF_GROUND = re.compile(r'(?:نصف|نص|شبه|half|semi|sub|lower)[\s_-]*(?:ال)?(?:ارضي|ground)|ارضي\s+(?:ال)?(?:سفلي|منخفض)')
# A storey that says it is the street's own is not put under the ground floor.
_STREET_WORDS = re.compile(r'شارع|street|مدخل(?!\s+(?:ال)?سيار)|entrance')
_GROUND_WORDS = re.compile(r'(?:^|[\s_(-])(?:ال)?ارضي|ground')
_OVER = re.compile(r'(?:^|[\s_(-])(?:فوق|اعلي|مع|over|above|with)\b')          # «الدور الأول فوق القبو» is no basement
_MEZZANINE = re.compile(r'ميزان|mezzanine', re.I)
_LETTERS = {ord(a): b for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ٱ', 'ا'), ('ة', 'ه'), ('ى', 'ي'))}


# A storey over another one, by the words a drawing gives it or by its height. A plinth is lower.
STOREY_UP_M = 2.0
_UPPER_WORDS = re.compile(r'(?:^|(?:دور|طابق)\s+)(?:ال)?(?:%s|حادي عشر)(?=\s|$)|علوي|متكرر|ميزانين|'
                          r'(?:^|[\s_(-])(?:upper|typical|mezzanine|first|second|third|fourth|fifth)(?=[\s_)-]|$)'
                          % '|'.join(w[2:].translate({ord('أ'): 'ا'}) for w in _UNITS[1:] + _TENS[1:2]))


def _elevation(level):
    value = level.get('elevation')
    return value if type(value) in (int, float) and value == value else None


def _plain(value):
    """A storey's words with their marks off and the letters people write in two ways made one."""
    return re.sub('[\u064b-\u0652\u0670\u0640]', '', str(value or '')).lower().translate(_LETTERS)


def _basement(level):
    """A basement by its number, its kind or its own words, whatever height it states."""
    return type(level.get('index')) is int and level['index'] < 0 or says_basement(level)


def says_basement(level):
    """Whether its kind or its own words call a storey a basement, whatever its number: «الدور
    الأرضي فوق القبو» is a ground floor, «القبو تحت الدور الأرضي» is not."""
    if str(level.get('kind') or '').strip().lower() == 'basement':
        return True
    for key in ('name', 'id', 'kind', 'template'):
        text = _plain(level.get(key))
        street = _BELOW_STREET.search(text)
        if street and not _OVER.search(text[:street.start()]):
            return True
        below, ground = BASEMENT_WORDS.search(text), None if _HALF_GROUND.search(text) else _GROUND_WORDS.search(text)
        if below or ground:
            return bool(below) and not (ground and ground.start() < below.start()) and not _OVER.search(text[:below.start()])
        if key == 'id' and re.match(r'\s*b\d', text):          # B1, B2
            return True
    return False


def _under_ground_floor(levels):
    """The places in ``levels`` of the storeys under one whose own name says it is the ground floor, whatever
    their numbers: «دور نصف أرضي»، «التسوية» and «دور الخدمات» stored as 0 under «الدور الأرضي» (26 Dec 2026:
    such a house was asked which storey is at the street, though its own names answer). Not one whose name
    says that it meets the street or is an upper storey: which of the two it is, is then asked."""
    rows = [(at, l, _plain(l.get('name')).strip() or _plain(l.get('id'))) for at, l in enumerate(levels or [])
            if isinstance(l, dict) and l.get('kind') != 'roof']

    def lower(a, b):
        known = [(x, y) for x, y in ((a[1].get('index'), b[1].get('index')), (_elevation(a[1]), _elevation(b[1])))
                 if type(x) in (int, float) and type(y) in (int, float)]
        return all(x < y for x, y in known) if known else a[0] < b[0]

    def ground(text):
        word, upper = _GROUND_WORDS.search(text), _UPPER_WORDS.search(text)
        return bool(word) and not (upper and upper.start() < word.start() or _OVER.search(text[:word.start()]) or _HALF_GROUND.search(text))
    floors = [row for row in rows if ground(row[2]) and not _basement(row[1])]
    return {row[0] for row in rows if not (ground(row[2]) or _STREET_WORDS.search(row[2]) or _UPPER_WORDS.search(row[2]))
            and any(lower(row, floor) for floor in floors)}


def below_grade(level, levels=()):
    """A storey under the ground: a basement by its number, kind or words (_basement), one whose
    floor is stated BELOW_GRADE_M or lower, or, of a plan's ``levels``, one under its ground floor."""
    height = _elevation(level)
    return (_basement(level) or (height is not None and height <= BELOW_GRADE_M)
            or any(levels[at] is level for at in _under_ground_floor(levels)))


def under_street(levels):
    """The places in ``levels`` of the storeys under the one entered from the street: the basements, those
    under the storey named the ground floor (_under_ground_floor), and one that is low by its stated height
    alone only where another stands at the street (a house on a slope): a floor a metre under the yard with
    nothing beside it is entered by steps. None where every storey is below: the lowest is then entered."""
    rows = [(at, l) for at, l in enumerate(levels or []) if isinstance(l, dict) and l.get('kind') != 'roof']
    under = {at for at, l in rows if _basement(l)} | _under_ground_floor(levels)
    if any(_elevation(l) is not None and abs(_elevation(l)) < -BELOW_GRADE_M for at, l in rows if at not in under):
        under |= {at for at, l in rows if below_grade(l)}
    return under if len(under) < len(rows) else set()


def street_index(levels):
    """The index of the storey a person walks into from the street: the lowest one that is not
    under it (under_street), whatever the plan numbers it.
    Live 2026-12-23: a villa's basement (index -1) was read as its ground floor, so the
    guest WC upstairs was reported missing and no room was walked to at all."""
    found = [l for l in levels if isinstance(l, dict) and type(l.get('index', 0)) is int]
    under = under_street(found)
    return min((l.get('index', 0) for at, l in enumerate(found) if at not in under), default=0)


def over_another(level):
    """Whether the lowest storey of a file, not numbered as the ground, stands over one the file leaves
    out: True where its name, its height or its number says so, False where it calls itself the ground
    floor or stands at the ground's height, None where its doors must tell (acs_residential_access.
    street_storey): one called «الدور الأول» at height 0, or at none, is an only storey as often as an
    upper one."""
    height = _elevation(level)
    low = height is not None and abs(height) < -BELOW_GRADE_M
    for key in ('name', 'id', 'kind', 'template'):
        text = _plain(level.get(key))
        ground, upper = _GROUND_WORDS.search(text), _UPPER_WORDS.search(text)
        if ground and not (upper and upper.start() < ground.start()):
            return False
        if upper and height is None and re.search('اول|first', upper.group()):
            break
        if upper:
            return None if low else True
    if height is not None and height >= STOREY_UP_M or type(level.get('index')) is int and level['index'] > 1 and not low:
        return True
    return False if low else None


def _follow(part, keys, had, by):
    """What ``part`` says of its storey (``keys[0]``) and of the one it leads to moves ``by`` with the
    storey, where it says one of the numbers in ``had``: the ones the storey had. A stair an edit kept
    from the saved plan says the number the storey keeps, and stays."""
    if isinstance(part, dict):
        own = part.get(keys[0])
        if type(own) in (int, float) and any(abs(own - was) < 1e-6 for was in had):
            for key in keys:
                if type(part.get(key)) in (int, float):
                    part[key] = round(part[key] - by, 4)
    if isinstance(part, (dict, list)):
        for item in part.values() if isinstance(part, dict) else part:
            _follow(item, keys, had, by)


def _shift(building, levels, key, by, *keys):
    """Every storey's ``key`` (its number, its height) goes down ``by``, and with it what is drawn on that
    storey and says it: a stair object (``keys``, acs_stairs) and the record of a floor copied for it."""
    had = {}
    for level in levels:
        if type(level.get(key)) in (int, float):
            had.setdefault(str(level.get('template')), []).append(level[key])
            if key == 'index':
                _follow(level.get('stair_template_instance'), ('level_index',), [level[key]], by)
            level[key] = round(level[key] - by, 4)
    floors = building.get('floors')
    for template, floor in floors.items() if isinstance(floors, dict) else ():
        _follow(floor, keys, had.get(template, ()), by)


def number_from_street(building, saved=None):
    """Number a plan's storeys from the one entered from the street: that is 0, a basement under
    it -1, the next one down -2, and the street's floor is height 0. Said to the designers too;
    done here for one that counts from its basement up. ``saved``: the levels of the plan an edit
    started from, whose street storey keeps the number it has. True when it changed them. A plan
    with nothing under its street storey keeps its numbers. A new plan's street storey is the one
    the review says people come into (acs_residential_access.entered_index): a house entered from
    «التسوية» alone was put 3.2 m under its yard and its sheets had no entrance (26 Dec 2026). An
    edit is read by the storeys alone: a door it adds or moves changes no storey's number."""
    levels = building.get('levels') if isinstance(building, dict) else None
    levels = [l for l in levels if isinstance(l, dict)] if isinstance(levels, list) else []
    if not levels or any(type(l.get('index')) is not int for l in levels):
        return False
    storeys = [l for l in levels if l.get('kind') != 'roof']
    if saved:
        street = street_index(storeys)
    else:
        from acs_residential_access import entered_index
        street = entered_index(building, storeys)
    under = [l for l in storeys if l['index'] < street]
    by = max(0, street - (street_index(saved) if saved else 0))
    if not under or saved and not by:
        return False
    if by:
        _shift(building, levels, 'index', by, 'source_level_index', 'target_level_index')
    # A basement whose floor stands at the street or over it is measured from its own floor.
    base = next((_elevation(l) for l in storeys if l['index'] == street - by), None)
    lifted = (base or 0) > 0 and any((_elevation(l) if _elevation(l) is not None else -1) >= 0 for l in under)
    if lifted:
        _shift(building, levels, 'elevation', base, 'source_elevation_m', 'target_elevation_m')
    return bool(by) or lifted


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
