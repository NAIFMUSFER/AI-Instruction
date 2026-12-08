"""Opt-in adapters. Not registered on production routes in this foundation PR.

The hosting API must use its existing quota/body guards and isolated job runner.
No paid call may run on the request event loop. In particular, these functions
must NOT be called automatically merely because this module is imported.
"""
from __future__ import annotations
import json
import re
from acs_plan_review import PlanError, PlanWorkspace, canonical, _number, vertical_geometry_coverage


# These top-level Building fields describe facts/authority that ACS derives or
# records outside the model-proposal provider. A provider may preserve an
# already-present legacy value byte-for-byte, but it must never introduce,
# delete, or alter one while proposing geometry. Review/scorecard code remains
# the authority for measured metrics; approval/baseline authority remains in the
# authenticated canonical workspace.
_SERVER_DERIVED_BUILDING_FIELDS = frozenset({
    'scorecard', 'metrics', 'validation', 'review',
    'regulatory_compliance', 'structural_safety',
    'construction_approved', 'engineer_approved',
    'approval', 'approval_receipt', 'baseline', 'authority',
})


CHAT_UNCHANGED_CODE = 'CHAT_EDIT_NO_CHANGE'
_REASON_MAX_CHARS = 200


# A plan id the model wrote in its reply (live QA 2026-11-30: «residential_2_landing»
# in the owner's message): ASCII words joined by underscores.
_PLAN_ID = re.compile(r'(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+(?![A-Za-z0-9_])')


# Live QA 2026-11-30 (A4-2): the designer's assumptions name elements and keys
# of the plan, not only rooms («وأُزيحت نقاط الإضاءة وlabel_at وcross_aisle»,
# «l0_cold_store/d_ante»، «z=30.0»). An element reads as its kind (of its room),
# a designer key as what it is, a coordinate in words; the page's ownerText
# (public/app/ui/connected-workspace.mjs) reads them with the same words.
ELEMENT_WORDS = {'doors': 'باب', 'windows': 'نافذة', 'docks': 'رصيف', 'lanes': 'ممر', 'racks': 'رفوف',
                 'stations': 'محطة عمل', 'furniture': 'قطعة أثاث', 'points': 'نقطة', 'objects': 'عنصر'}
ID_WORDS = {'label_at': 'موضع اسم الفراغ', 'cross_aisle': 'الممر العرضي', 'main_aisle': 'الممر الرئيسي',
            'side_aisle': 'الممر الجانبي', 'fire_lane': 'ممر الإطفاء', 'site_works': 'أعمال الموقع',
            'light_points': 'نقاط الإضاءة', 'floor_level': 'منسوب الأرضية', 'wall_h': 'ارتفاع الجدار',
            'floor_height': 'ارتفاع الدور'}
ID_KINDS = ((re.compile(r'^(?:st|stair|stairs|steps?|ramp)(?:_|\d|$)'), 'درج'),
            (re.compile(r'^(?:d|door)(?:_|\d|$)'), 'باب'), (re.compile(r'^(?:w|win|window)(?:_|\d|$)'), 'نافذة'),
            (re.compile(r'^(?:lt|light|lights|lamp)(?:_|\d|$)'), 'نقطة إضاءة'),
            (re.compile(r'^(?:dk|dock)(?:_|\d|$)'), 'رصيف'), (re.compile(r'^(?:rk|rack)(?:_|\d|$)'), 'رفوف'),
            (re.compile(r'^(?:ln|lane|aisle)(?:_|\d|$)'), 'ممر'), (re.compile(r'^(?:x|exit)(?:_|\d|$)'), 'مخرج'),
            (re.compile(r'^(?:conn|link|connection)(?:_|\d|$)'), 'اتصال'))
_PLAN_PATH = re.compile(r'(?<![A-Za-z0-9_/])([A-Za-z][A-Za-z0-9_-]*)/([A-Za-z][A-Za-z0-9_-]*)(?![A-Za-z0-9_/])')
_PLAN_PAIR = re.compile(r'(?<![A-Za-z0-9_-])([a-z][a-z0-9_]*)-([a-z][a-z0-9_]*)(?![A-Za-z0-9_-])')
_COORD_ASIDE = re.compile(r'\s*\([^()]*(?<![A-Za-z])[xyz]\s*=\s*[-+]?\d+(?:\.\d+)?[^()]*\)')
_COORD = re.compile(r'(?<![A-Za-z])([xyz])\s*=\s*([-+]?\d+(?:\.\d+)?)(?:\s*/\s*(\d+(?:\.\d+)?)(?:\s*م(?![\u0600-\u06FF]))?)?')
_AXIS_WORDS = {'x': 'من الطرف الغربي للمخطط', 'z': 'من الطرف الشمالي للمخطط', 'y': 'فوق الأرضية'}
# Live QA 2026-12-02 (C-4, V-1): a no-change reason read «جدرانها الثلاثة الأخرى (N, S, E)
# داخلية»، «موقف carport موجود أصلاً في site.features بسقيفة (canopy)», and the
# assumptions «(قيمة acs_plot_rules الافتراضية)». A wall's letter reads as its side,
# a block of the plan file and a check of ACS by what they are, and an English gloss
# in brackets after the Arabic word goes; the page's ownerText does the same.
WALL_WORDS = {'N': 'الشمالي', 'S': 'الجنوبي', 'E': 'الشرقي', 'W': 'الغربي'}
_WALL_ASIDE = re.compile(r'\(\s*([NSEW](?:\s*(?:,|،|/|و|and)\s*[NSEW])*)\s*\)')
_WALL_AFTER = re.compile(r'(الجدار|جدار|جدارها|جداره|الضلع|ضلع|الحافة|حافة|الواجهة|واجهة)\s+([NSEW])(?![A-Za-z])')
PATH_WORDS = {'site.features': 'عناصر الموقع', 'site.garden': 'حدائق الموقع', 'site.paths': 'ممرات الموقع',
              'site.gates': 'بوابات الموقع', 'site.streets': 'شوارع الموقع', 'site': 'الموقع',
              'meta.assumptions': 'افتراضات التصميم', 'meta.room_sizes': 'مقاسات الغرف'}
_CODE_PATH = re.compile(r'(?<![A-Za-z0-9_.])((?:site|meta|floors|levels)(?:\.[A-Za-z_][A-Za-z0-9_]*)+)(?![A-Za-z0-9_])')
MODULE_WORDS = {'acs_plot_rules': 'جدول اشتراطات الأرض', 'acs_validate': 'فحص التصميم',
                'acs_brief_check': 'فحص المتطلبات', 'acs_life_safety': 'فحص السلامة',
                'acs_fls': 'فحص السلامة من الحريق', 'acs_egress': 'فحص مخارج الطوارئ',
                'acs_room_dimensions': 'حساب المقاسات الصافية', 'acs_stairs': 'قواعد الدرج',
                'acs_apartment_quality': 'فحص جودة الشقق', 'acs_residential_access': 'فحص الوصول والحركة',
                'acs_dwelling_zoning': 'فحص تقسيم المسكن',
                'acs_site_features': 'عناصر الموقع', 'acs_programs': 'برامج المباني',
                'acs_drafting_standards': 'معايير الرسم', 'acs_drawing_text': 'فحص النص في الرسومات',
                'acs_report_facts': 'مطابقة التقرير للتصميم', 'acs_healthcare_program': 'برنامج المنشأة الصحية',
                'warehouse_planning': 'فحص تخطيط المستودع',
                # A function named apart from its module's check (round 5, 2026-12-07:
                # the stall count read «فحص السلامة», as the exit check above it).
                'acs_life_safety.apartment_parking': 'حساب المواقف المطلوبة'}
# A module, any call on it and its arguments («acs_validate.review_building»,
# «acs_plot_rules.check(resolve(...))» to one level): the check's name.
_MODULE = re.compile(r'(?<![A-Za-z0-9_])(acs_[a-z0-9_]+|warehouse_planning)((?:\.[A-Za-z_+]+)*(?:\((?:[^()]|\([^()]*\))*\))?)')
# English design words a reply may leave in its Arabic sentence.
LATIN_WORDS = {'carport': 'مظلل', 'canopy': 'مظلة', 'stalls': 'مواقف', 'stall': 'موقف', 'parking': 'مواقف',
               'driveway': 'ممر السيارات', 'setback': 'الارتداد', 'setbacks': 'الارتدادات'}
_LATIN_WORD = re.compile(r'(?<![A-Za-z])(' + '|'.join(sorted(LATIN_WORDS, key=len, reverse=True)) + r')(?![A-Za-z])', re.I)
_LATIN_GLOSS = re.compile(r'(?<=[\u0600-\u06FF»])\s*\(\s*[A-Za-z][A-Za-z ,./_-]*\)')


def module_word(name: str, call: str = '') -> str:
    """An ACS check or table named in a text (acs_plot_rules), as the owner reads it;
    ``call`` is what follows the name («.apartment_parking(12)»): a function named
    apart from its module is said by its own name."""
    name = name[:-3] if name.endswith('.py') else name
    function = re.match(r'\.([A-Za-z_]+)', call or '')
    return (function and MODULE_WORDS.get(name + '.' + function.group(1))) or MODULE_WORDS.get(name, 'أدوات الفحص في ACS')


def _walls(match):
    sides = [WALL_WORDS[s] for s in re.findall(r'[NSEW]', match.group(1))]
    return '(' + ' و'.join(sides) + ')'


def _kind_word(element_id: str, elements: dict) -> str | None:
    if element_id in ID_WORDS:
        return ID_WORDS[element_id]
    if element_id in elements:
        return ELEMENT_WORDS.get(elements[element_id][0], 'عنصر')
    return next((word for pattern, word in ID_KINDS if pattern.match(element_id)), None)


def owner_words(text: str, model: dict | None = None) -> str:
    """``text`` without the plan's raw ids: a room's id becomes its name when the
    text does not already say it, an element's or a designer key's id what it is
    (a door, a lane, the label's position…), any other id is left out; a
    coordinate («z=30.0») reads in metres, or goes with the aside that states it."""
    names, elements = {}, {}
    floors = model.get('floors') if isinstance(model, dict) and isinstance(model.get('floors'), dict) else {}
    for floor in floors.values():
        for room in (floor.get('rooms') if isinstance(floor, dict) else None) or []:
            if not isinstance(room, dict) or not isinstance(room.get('id'), str):
                continue
            if isinstance(room.get('name'), str) and room['name'].strip():
                names[room['id']] = room['name'].strip()
            for collection in ELEMENT_WORDS:
                for item in room.get(collection) if isinstance(room.get(collection), list) else []:
                    if isinstance(item, dict) and isinstance(item.get('id'), str):
                        elements.setdefault(item['id'], (collection, room['id']))

    def room_id(value):   # the room's id, or its id without the level prefix («cold_store»)
        if value in names:
            return value
        ends = [r for r in names if r.endswith('_' + value)]
        return ends[0] if len(ends) == 1 else None

    def room_word(value):
        found = room_id(value)
        return '«' + names[found] + '»' if found else None

    def pair(match):
        a, b = room_word(match.group(1)), room_word(match.group(2))
        return a + ' و' + b if a and b else match.group(0)

    def path(match):
        outer, inner = match.group(1), match.group(2)
        if not (re.search(r'[\d_]', outer + inner) or outer in names or inner in elements):
            return match.group(0)
        element = elements.get(inner)
        if room_id(outer) and element and element[1] == room_id(outer):
            return ELEMENT_WORDS.get(element[0], 'عنصر') + ' ' + room_word(outer)
        words = [w for w in (_kind_word(inner, elements) or room_word(inner),
                             room_word(outer) or _kind_word(outer, elements)) if w]
        return ' '.join(words)

    def named(match):
        found = room_id(match.group(0))
        name = names.get(found) if found else None
        if name:
            return '«' + name + '»' if name not in text else ''
        word = _kind_word(match.group(0), elements)
        return word if word and not match.string[:match.start()].rstrip().endswith(word) else ''
    def metres(value):
        return ('%.2f' % float(value)).rstrip('0').rstrip('.')

    def coord(match):
        said = '%s م %s' % (metres(match.group(2)), _AXIS_WORDS[match.group(1)])
        return said + (' (من أصل %s م)' % metres(match.group(3)) if match.group(3) else '')
    out = _MODULE.sub(lambda m: module_word(m.group(1), m.group(2)), text)
    out = _CODE_PATH.sub(lambda m: PATH_WORDS.get(m.group(1), PATH_WORDS.get(m.group(1).split('.')[0], '')), out)
    out = _WALL_ASIDE.sub(_walls, out)
    out = _WALL_AFTER.sub(lambda m: m.group(1) + ' ' + WALL_WORDS[m.group(2)], out)
    out = _LATIN_GLOSS.sub('', out)
    out = _LATIN_WORD.sub(lambda m: LATIN_WORDS[m.group(1).lower()], out)
    out = re.sub(r'\b(موقف|مواقف)\s+\1\b', r'\1', out)
    out = _PLAN_PATH.sub(path, out)
    out = _PLAN_PAIR.sub(pair, out)
    out = _COORD_ASIDE.sub('', out)
    out = _COORD.sub(coord, out)
    out = _PLAN_ID.sub(named, out)
    out = re.sub(r'(«|\()\s*(»|\))', '', out)
    out = re.sub(r'\s+([،؛:.!?»)])', r'\1', out)
    out = re.sub(r'[،؛:]+([.!?]|$)', r'\1', out)
    return re.sub(r'\s{2,}', ' ', out).strip(' ،؛:')


_JSON_OPEN = re.compile(r'\{\s*"')
_JSON_REASON = re.compile(r'"reason"\s*:\s*"((?:[^"\\]|\\.)*)')


def plain_reason(text) -> str:
    """A reply's reason as the owner reads it, never JSON (launch test round 4, L4-2).

    Live job a9daa457 showed «…بانتظار تحديد الشقة المقصودة.؛: {"kind": "unclear", "reason":
    "يوجد مطبخان في الدور المذك…» in the status line and the card: the model had put its
    outcome object in an assumption line too. An object is dropped where the line says
    something of its own; a line that is only an object gives its "reason" words."""
    if not isinstance(text, str):
        return ''
    out = text
    for _ in range(8):
        found = _JSON_OPEN.search(out)
        if not found:
            break
        start = found.start()
        try:
            value, length = json.JSONDecoder().raw_decode(out[start:])
            end = start + length
            said = value.get('reason') if isinstance(value, dict) else None
            inner = said.strip() if isinstance(said, str) else ''
        except ValueError:          # cut off (the reason is kept to 200 characters): the rest goes
            end = len(out)
            cut = _JSON_REASON.search(out[start:])
            inner = cut.group(1).strip().rstrip('…').strip() + '…' if cut and cut.group(1).strip() else ''
        before = out[:start].rstrip(' :،؛,')
        out = before + ('' if before.strip(' .') else inner) + out[end:]
    out = re.sub(r'[{}\[\]"]', '', out)
    out = re.sub(r'\.\s*[؛:،]+', '.', out)
    out = re.sub(r'\s+([،؛:.!?])', r'\1', out)
    out = re.sub(r'[؛:،\s]+$', '', out)
    return re.sub(r'\s{2,}', ' ', out).strip()


def chat_unchanged_message(reason: str | None = None) -> str:
    """Owner text for a chat edit whose reply left the plan as it was."""
    text = ('لم يتغيّر المخطط: أعاد الذكاء الاصطناعي المخطط نفسه دون أي تعديل في الغرف أو الأبواب '
            'أو النوافذ، فلم نحسب طلبك منفّذًا.')
    reason = owner_words(plain_reason(reason)) if reason else None
    if reason:
        text += ' وذكر في رده: «' + reason + '».'
    return text


# What a reply that changed nothing says it found (meta.chat_outcome, else read
# from its reason): the page's way on follows it (live QA 2026-12-02, C-4/V-1: the
# advice «اذكر الغرفة والمقاس» repeated what the owner had written).
OUTCOMES = ('already_done', 'no_space', 'not_possible', 'unclear')
_ALREADY = re.compile(r'بالفعل|أصلاً|أصلًا|أصلا|مسبقًا|مسبقاً|مسبقا|يحقق|كما هو مطلوب|كما طلبت|لم يلزم')
_NO_SPACE = re.compile(r'لا\s+(?:ي|ت)تسع|تتسع|يتسع|محصور|دون\s+تضييق|ضيق|المساحة\s+لا|لا\s+مساحة|تعذّر\s+(?:توسيع|توسعة|تكبير)|تعذر\s+(?:توسيع|توسعة|تكبير)')


def outcome_of(reason, said=None):
    """One of OUTCOMES for a reply that changed nothing."""
    if said in OUTCOMES:
        return said
    text = reason if isinstance(reason, str) else ''
    if _NO_SPACE.search(text):
        return 'no_space'
    if re.search(r'لم\s+(?:تُ?ضَ?ف|يُ?ضَ?ف|تُ?نقل|يُ?نقل)|لا يمكن|غير ممكن|تعذّر|تعذر', text):
        return 'not_possible'
    if _ALREADY.search(text):
        return 'already_done'
    return 'unclear'


def chat_outcome(candidate: dict) -> dict | None:
    """The reply's own word on what it did (meta.chat_outcome), taken out of the
    candidate: it is the reply's message to the owner, never saved with a plan."""
    meta = candidate.get('meta') if isinstance(candidate, dict) else None
    said = meta.pop('chat_outcome', None) if isinstance(meta, dict) else None
    if not isinstance(said, dict) or not isinstance(said.get('kind'), str):
        return None
    out = {'kind': said['kind'] if said['kind'] in OUTCOMES + ('proposed_size', 'done') else 'unclear'}
    if isinstance(said.get('reason'), str) and said['reason'].strip():
        out['reason'] = said['reason'].strip()[:400]
    if isinstance(said.get('room_id'), str) and said['room_id'].strip():
        out['room_id'] = said['room_id'].strip()[:200]
    requested = said.get('requested')
    if isinstance(requested, list) and len(requested) == 2 and all(
            type(v) in (int, float) and 0.5 <= v <= 200 for v in requested):
        out['requested'] = [float(requested[0]), float(requested[1])]
    return out


class ChatEditUnchanged(PlanError):
    """A chat edit whose provider reply is the base plan: no version, no success.

    Live QA 2026-11-29 (R-1): two paid edits reported «تم حفظ المخطط سحابيًا»
    while the plan and its review notes stayed exactly the same."""

    def __init__(self, reason: str | None = None, outcome: str | None = None):
        PlanError.__init__(self, CHAT_UNCHANGED_CODE, chat_unchanged_message(reason))
        self.reason = reason
        self.outcome = outcome_of(reason, outcome)

    def checkpoint(self) -> dict | None:
        if not self.reason and self.outcome == 'unclear':
            return None
        kept = {'kind': 'chat_unchanged', 'outcome': self.outcome}
        if self.reason:
            kept['reason'] = self.reason
        return kept


# Owner 2026-12-01 and live QA 2026-12-02 (C-4: «تعذّر توسعة غرفة الأشعة إلى 3×4.3 م»
# and nothing else): a room size that does not fit is offered as the nearest size
# that does («مقاس مقترح»), kept with the job and saved only when the owner takes it,
# without a new AI request.
CHAT_PROPOSED_CODE = 'CHAT_EDIT_PROPOSED_SIZE'


def _size_text(w, d):
    return '%s × %s م' % tuple(('%.2f' % v).rstrip('0').rstrip('.') for v in (w, d))


def proposed_size_message(proposal: dict) -> str:
    """Owner text for a kept «مقاس مقترح»."""
    name = proposal.get('room_name') or 'الغرفة'
    text = ('مقاس مقترح لـ«' + name + '»: ' + _size_text(*proposal['proposed']) + ' صافية بين الجدران')
    if proposal.get('requested'):
        text += '، بدل ' + _size_text(*proposal['requested']) + ' التي طلبتها، لأنها لا تتسع في مكانها'
    text += '.'
    reason = owner_words(proposal['reason']) if isinstance(proposal.get('reason'), str) else ''
    if reason:
        text += ' ' + reason.rstrip('.') + '.'
    return text + ' لم نحفظه بعد: اعتمده لنحفظه نسخة جديدة دون طلب جديد للذكاء الاصطناعي، أو اتركه فتبقى نسختك كما هي.'


def proposed_size(before: dict, candidate: dict, outcome: dict) -> dict | None:
    """The size the reply gave the room, measured, when it is the nearest to the
    one asked: larger than the room was, and not the size asked (that is done)."""
    import acs_room_dimensions as RD
    rid = outcome.get('room_id')
    requested = outcome.get('requested')

    def rooms(model):
        for template, floor in (model.get('floors') or {}).items():
            for room in (floor or {}).get('rooms') or [] if isinstance(floor, dict) else []:
                if isinstance(room, dict) and room.get('id') == rid:
                    yield template, room
    # Review 62: an id is a room's on its floor («kitchen» on the ground floor and on the
    # first): the room is the one on the same floor in both versions, the one the reply grew.
    olds = {}
    for template, old in rooms(before):
        olds.setdefault(template, old)
    for template, room in rooms(candidate):
        old = olds.get(template)
        if old is None:
            continue
        try:
            now = [round(v, 2) for v in RD.clear_room_size(room, candidate)]
            was = [round(v, 2) for v in RD.clear_room_size(old, before)]
        except Exception:                               # noqa: BLE001 - a proposal is optional
            continue
        if not (now[0] > was[0] + 0.04 or now[1] > was[1] + 0.04):
            continue                                    # no larger: nothing to propose here
        if requested and RD.matches(requested, now):
            return None                                 # the size asked: an ordinary edit
        name = room.get('name') if isinstance(room.get('name'), str) else None
        return {'room_id': rid, 'template': template, 'room_name': name, 'proposed': now, 'before': was,
                'requested': requested, 'reason': outcome.get('reason')}
    return None


class ChatEditProposedSize(PlanError):
    """A reply that gave a room the nearest size that fits, not the one asked."""

    def __init__(self, building: dict, proposal: dict):
        PlanError.__init__(self, CHAT_PROPOSED_CODE, proposed_size_message(proposal))
        self.building, self.proposal = building, proposal

    def checkpoint(self) -> dict:
        return {'kind': 'proposed_size', 'building': self.building, 'proposal': self.proposal}


def _plan_body(model: dict) -> dict:
    """The plan without what an edit reply restates: meta (assumptions, issue
    counts, carried server blocks) and opening identity bookkeeping."""
    body = json.loads(canonical({k: v for k, v in model.items() if k not in ('meta', '_opening_identity')}))
    floors = body.get('floors') if isinstance(body.get('floors'), dict) else {}
    for floor in floors.values():
        rooms = floor.get('rooms') if isinstance(floor, dict) else None
        for room in rooms if isinstance(rooms, list) else []:
            for kind in ('doors', 'windows'):
                openings = room.get(kind) if isinstance(room, dict) else None
                for opening in openings if isinstance(openings, list) else []:
                    if isinstance(opening, dict):
                        opening.pop('id', None)
    return body


def _new_assumptions(before: dict, candidate: dict) -> str | None:
    """Lines the reply added to meta.assumptions: the model's own explanation."""
    def lines(model):
        meta = model.get('meta') if isinstance(model.get('meta'), dict) else {}
        values = meta.get('assumptions') if isinstance(meta.get('assumptions'), list) else []
        return [v.strip() for v in values if isinstance(v, str) and v.strip()]
    known = set(lines(before))
    added = [plain_reason(v) for v in lines(candidate) if v not in known]
    text = owner_words('؛ '.join(dict.fromkeys(v for v in added if v)), before)
    if not text:
        return None
    return text if len(text) <= _REASON_MAX_CHARS else text[:_REASON_MAX_CHARS - 1].rstrip() + '…'


def reject_unchanged_chat_candidate(before: dict, candidate: dict, outcome: dict | None = None) -> None:
    """Raise ChatEditUnchanged when the admitted candidate is the base plan."""
    a, b = _plan_body(before), _plan_body(candidate)
    # acs_understand.validate() fills these when the base lacked them.
    for key, default in (('floor_height', 3.2), ('wall_h', 3.0), ('wall_t', 0.15)):
        if key not in a and b.get(key) == default:
            b.pop(key, None)
    if canonical(a) == canonical(b):
        reason = _new_assumptions(before, candidate)
        if not reason and outcome and outcome.get('reason'):
            text = owner_words(plain_reason(outcome['reason']), before)
            reason = text if len(text) <= _REASON_MAX_CHARS else text[:_REASON_MAX_CHARS - 1].rstrip() + '…'
        said = outcome.get('kind') if outcome else None
        raise ChatEditUnchanged(reason, 'no_space' if said == 'proposed_size' else said)


def carry_roof_for_admission(before: dict, candidate: dict) -> dict:
    """Preserve the owner's roof choice and expose a known admission failure."""
    import acs_roof
    try:
        return acs_roof.carry_auto_roof(before, candidate)
    except ValueError as exc:
        if str(exc) != 'ROOF_PREFERENCE_CONFLICT':
            raise
        raise PlanError(
            'ROOF_PREFERENCE_CONFLICT',
            'أعاد المقترح سطحًا رغم اختيارك إزالة السطح. لم تُحفظ المحاولة وبقيت نسختك السابقة كما هي.',
        ) from None


def _reject_provider_authority_changes(before: dict, candidate: dict) -> None:
    """Fail closed if provider output changes server-derived Building authority."""
    before_meta = before.get('meta') if isinstance(before.get('meta'), dict) else {}
    after_meta = candidate.get('meta') if isinstance(candidate.get('meta'), dict) else {}
    if canonical(before_meta.get('acs_plan_source')) != canonical(after_meta.get('acs_plan_source')):
        raise PlanError('PROVIDER_AUTHORITY_FIELD', 'Provider changed the stored plan-source receipt')
    for key in _SERVER_DERIVED_BUILDING_FIELDS:
        before_has = key in before
        candidate_has = key in candidate
        if before_has != candidate_has:
            raise PlanError(
                'PROVIDER_AUTHORITY_FIELD',
                'Provider candidate changed a server-derived review/approval field',
            )
        if before_has and canonical(before[key]) != canonical(candidate[key]):
            raise PlanError(
                'PROVIDER_AUTHORITY_FIELD',
                'Provider candidate changed a server-derived review/approval field',
            )


def generate_candidate(description: str, *, model=None, btype=None,
                       request_id=None) -> dict:
    """Run the existing bounded PLAN stage only, never details or 3D assembly."""
    if not isinstance(description, str) or not description.strip():
        raise PlanError('DESCRIPTION_REQUIRED', 'An engineer brief is required')
    if len(description) > 60_000:
        raise PlanError('INPUT_LIMIT', 'Brief exceeds the existing 60k character ceiling')
    import acs_understand as U
    kind = U.detect_type(description, btype)
    stages = []
    building = U._plan_bounded(description, model=model, btype=kind,
                               stages=stages, request_id=request_id)
    # Keep ALL planner disclosures/unresolved-space flags; never repair or hide.
    building = json.loads(canonical(building))
    return {'building': building, 'stage': 'PLAN_DRAFT',
            'engineer_approved': False, 'detail_stage_run': False,
            'model_compiled': False, 'stages': stages}


def propose_chat_edit(workspace: PlanWorkspace, notes: list[dict], *,
                      expected_head: str, model=None,
                      semantic_lock_manifest: dict | None = None):
    """One paid edit proposal, not a replacement of an approved 3D model.

    Workspace room locks and optional stable semantic locks are enforced after
    the provider reply, before revision admission. A rejected lock violation is
    NOT retried or switched to another provider here. The semantic manifest is a
    headless foundation artifact; the future authenticated host must persist and
    bind it to the project/revision before exposing cross-device editing.
    """
    if expected_head != workspace.head:
        raise PlanError('STALE_REVISION', 'The reviewed plan has changed')
    if not isinstance(notes, list) or not notes or any(
            not isinstance(n, dict) or not isinstance(n.get('text'), str)
            or not n['text'].strip() for n in notes):
        raise PlanError('INVALID_EDIT', 'Explicit engineer notes are required')
    canonical(notes)
    before = workspace.get(expected_head)
    import acs_understand as U
    candidate = U.apply_notes(before.model, json.loads(canonical(notes)), model=model)
    # Outdoor features drawn as rooms or room objects move to the site first,
    # so the roof below never covers a garden (acs_site_admission).
    from acs_site_admission import lift_outdoor
    candidate = lift_outdoor(candidate)
    # The automatic roof is rebuilt over the edited top storey before locks and
    # admission see the candidate; the provider is never trusted to maintain it.
    candidate = carry_roof_for_admission(before.model, candidate)
    import acs_plot_rules
    candidate = acs_plot_rules.carry(before.model, candidate)
    import acs_brief_reader
    candidate = acs_brief_reader.carry(before.model, candidate)
    if semantic_lock_manifest is not None:
        from acs_plan_semantic_locks import verify_lock_manifest
        verify_lock_manifest(before.model, candidate, semantic_lock_manifest)
    reject_unchanged_chat_candidate(before.model, candidate)
    return workspace.propose(candidate, brief=before.brief,
        requirements=json.loads(before.requirements_json), expected_head=expected_head,
        note='\n'.join(n['text'] for n in notes))


def _bound_chat_edit_context(workspace, notes: list[dict], expected_head: str):
    """Validate immutable Plan-first edit context without invoking a provider."""
    from acs_plan_lock_binding import PlanLockWorkspace
    if not isinstance(workspace, PlanLockWorkspace):
        raise PlanError('INVALID_WORKSPACE', 'Bound chat edits require PlanLockWorkspace')
    if expected_head != workspace.head:
        raise PlanError('STALE_REVISION', 'The reviewed plan has changed')
    if not isinstance(notes, list) or not notes or any(
            not isinstance(n, dict) or not isinstance(n.get('text'), str)
            or not n['text'].strip() for n in notes):
        raise PlanError('INVALID_EDIT', 'Explicit engineer notes are required')
    parsed_notes = json.loads(canonical(notes))
    # get() validates the stored revision-bound manifest before any candidate is
    # admitted or any provider work is started by the synchronous compatibility path.
    before = workspace.get(expected_head)
    return before, parsed_notes


def admit_bound_chat_edit_candidate(workspace, notes: list[dict], *,
                                    expected_head: str, candidate: dict):
    """Admit a precomputed chat candidate through canonical revision authority.

    This function intentionally performs **no provider work**. It is the parent-
    process seam needed by an isolated job runner: a worker may return proposed
    geometry, but only the authenticated host can re-check the expected head and
    ask ``PlanLockWorkspace`` to enforce inherited room/semantic locks before an
    immutable draft revision is created.

    Provider output also cannot manufacture measured scorecards, validation,
    compliance, approval, baseline, or other server-derived authority inside the
    Canonical Building. Those facts are preserved from the current canonical
    revision only when already present and unchanged; trusted ACS review and
    approval boundaries remain their source of truth.

    Approval is never copied to the new revision, an existing Frozen Baseline is
    never moved, and no CAD/BIM/3D/compiler path is invoked here.
    """
    before, parsed_notes = _bound_chat_edit_context(workspace, notes, expected_head)
    if not isinstance(candidate, dict):
        raise PlanError('INVALID_EDIT', 'Provider candidate must be a building object')
    detached_candidate = json.loads(canonical(candidate))
    _reject_provider_authority_changes(before.model, detached_candidate)
    # A pool or garden the provider drew as a room or a room object belongs to
    # the site (site.garden / site.paths): moved and disclosed here, before the
    # roof and the locks see the candidate (acs_site_admission).
    from acs_site_admission import lift_outdoor
    detached_candidate = lift_outdoor(detached_candidate)
    detached_candidate = carry_roof_for_admission(before.model, detached_candidate)
    # The revision's plot rules are server-derived: kept as they were, never
    # taken from the provider's reply.
    import acs_plot_rules
    detached_candidate = acs_plot_rules.carry(before.model, detached_candidate)
    import acs_brief_reader
    detached_candidate = acs_brief_reader.carry(before.model, detached_candidate)
    # The independent grader's verdict on a design stays with its edits (#2).
    from acs_designer_workspace import carry_grader
    detached_candidate = carry_grader(before.model, detached_candidate)
    # A reply that leaves the plan as it was is not a new version and not a
    # success: the owner is told nothing changed (and the model's reason).
    outcome = chat_outcome(detached_candidate)
    reject_unchanged_chat_candidate(before.model, detached_candidate, outcome)
    # A room given the nearest size that fits, not the one asked: kept for the
    # owner to take («مقاس مقترح»), never saved before he does.
    if outcome and outcome.get('kind') == 'proposed_size':
        proposal = proposed_size(before.model, detached_candidate, outcome)
        if proposal is not None:
            raise ChatEditProposedSize(detached_candidate, proposal)
    # Launch QA 2026-12-02 (W-3/V-3): a request that changes what the owner asked
    # for («أضف باب تحميل خامس», «كبّر المطبخ إلى 5 × 4 م») is his newer word: the
    # rows it names follow it, so the version is not blocked against his own request.
    import acs_brief_check
    brief, requirements, followed = acs_brief_check.follow_chat_request(
        before.model, detached_candidate, before.brief, json.loads(before.requirements_json),
        '\n'.join(n['text'] for n in parsed_notes))
    if followed:
        meta = detached_candidate.get('meta')
        if not isinstance(meta, dict):
            meta = detached_candidate['meta'] = {}
        said = '، '.join('%s من %s إلى %s' % change for change in followed)
        prior = meta.get('assumptions') if isinstance(meta.get('assumptions'), list) else []
        meta['assumptions'] = [CHAT_FOLLOWED_LEAD + said + '. تُراجع هذه النسخة على طلبك الجديد.'] + [
            a for a in prior if not (isinstance(a, str) and a.startswith(CHAT_FOLLOWED_LEAD))]
    return workspace.propose(
        detached_candidate,
        brief=brief,
        requirements=requirements,
        expected_head=expected_head,
        note='\n'.join(n['text'] for n in parsed_notes),
    )


CHAT_FOLLOWED_LEAD = 'غيّر تعديلك بالكتابة طلبك: '


def propose_bound_chat_edit(workspace, notes: list[dict], *,
                            expected_head: str, model=None):
    """Propose one synchronous chat edit against server-held revision-bound locks.

    This compatibility bridge still performs the provider call synchronously and
    therefore must not be wired directly to a production request loop. The
    provider only proposes geometry. Final admission is delegated to
    :func:`admit_bound_chat_edit_candidate`, which re-checks the current head and
    makes the canonical workspace enforce all inherited locks before history is
    extended. A successful edit is always a new draft revision; any approved
    baseline remains frozen and no 3D/compiler path is invoked here.
    """
    before, parsed_notes = _bound_chat_edit_context(workspace, notes, expected_head)
    import acs_understand as U
    candidate = U.apply_notes(before.model, parsed_notes, model=model)
    # Re-enter the provider-free admission seam after provider execution. This
    # intentionally re-checks expected_head so concurrent edits cannot be
    # admitted merely because provider work began against an older revision.
    return admit_bound_chat_edit_candidate(
        workspace, parsed_notes, expected_head=expected_head, candidate=candidate)


def existing_geometry_verifier(building: dict) -> dict:
    """Conservative bridge to ACS's existing validator, not code certification.

    Explicit door arrays or open-space intent are required for each space.
    Multi-floor core alignment additionally requires explicit role/core_id and
    an identical core rectangle on every level. Physical traversal is separately
    NOT_VERIFIED even when dimensioned core objects are present.
    All existing validator findings block conceptual approval in this first pass;
    no substring-based filtering suppresses an inconvenient finding. The
    validator itself classifies what never blocks (missing lighting points, and
    unseen doors/paths on a plan transcribed from the owner's file) by code.
    """
    import acs_validate as V
    findings, _, notes = V.review_building(building)
    from acs_residential_access import narrow_rooms, scoped
    if scoped(building):
        notes = notes + narrow_rooms(building)  # advisory: a width floor by role, never blocking
    # A plan transcribed from the owner's file draws only the doors visible in
    # it: missing doors and paths there are disclosed notes, not errors.
    transcription = V.transcribed(building)
    # Habitable rooms with no exterior window or too narrow block until the owner
    # accepts each in the review (#7, 2026-12-01; his decisions travel with the revision).
    from acs_residential_access import accepted_rooms, room_quality
    room_blocking, room_notes = room_quality(building, accepted_rooms(), transcription)
    notes = notes + room_notes
    floors, levels = building['floors'], building['levels']
    rooms = [r for f in floors.values() for r in f['rooms']]
    def openings_explicit(room):
        if room.get('walls') == 'none':
            return True
        if not isinstance(room.get('doors'), list) or not isinstance(room.get('windows'), list):
            return False
        def explicit(opening):
            if not isinstance(opening, dict):
                return False
            for short, long in (('w', 'width'), ('h', 'height')):
                value = opening.get(long, opening.get(short))
                if not _number(value) or value <= 0:
                    return False
                if short in opening and long in opening and opening[short] != opening[long]:
                    return False
            return opening.get('edge') in ('N', 'S', 'E', 'W') and _number(opening.get('offset'))
        return all(explicit(o) for o in room['doors'] + room['windows'])
    topology_known = all(openings_explicit(r) for r in rooms)
    from acs_residential_access import issues_as_drawn, opening_collisions
    # Owner's phone 2026-12-08: a room no door reaches was titled «ملاحظة في الأبعاد أو
    # الفتحات تحتاج المراجعة», the name of every validator message. Access and opening
    # findings keep their own codes (and rooms), so the review names what is wrong.
    coded = []
    if topology_known:
        # Every building's access, through its doors as drawn (#10, 2026-12-01).
        access = issues_as_drawn(building)
        if transcription:
            notes += [dict(item, code='PATH_NOT_VISIBLE') for item in access]
        else:
            coded += access
        coded += opening_collisions(building)
    # Vertical circulation is verified between occupied storeys. An explicit roof
    # level is an unoccupied deck: it needs no stair core to be a valid concept,
    # and nothing here claims that the roof is accessible.
    storeys = [level for level in levels if level.get('kind') != 'roof']
    vertical_known = len(storeys) == 1
    core_issue = False
    if len(storeys) > 1:
        stacks = []
        for level in storeys:
            cores = [r for r in floors[level['template']]['rooms']
                     if r.get('role') in ('stair', 'stairs', 'elevator')]
            ids = [r.get('core_id') for r in cores]
            if (not cores or any(not isinstance(i, str) or not i.strip() for i in ids)
                    or len(set(ids)) != len(ids)):
                stacks = []
                break
            stacks.append({r['core_id']: r['rect'] for r in cores})
        vertical_known = bool(stacks)
        core_issue = vertical_known and any(s != stacks[0] for s in stacks[1:])
    issues = [{'code': 'ACS_GEOMETRY_FINDING', 'message': str(x), 'severity': 'error'}
              for x in findings] + [
        {key: item[key] for key in ('code', 'message', 'room_ref') if key in item} | {'severity': 'error'}
        for item in coded] + room_blocking
    findings = findings + [item['message'] for item in coded]
    if core_issue:
        issues.append({'code': 'VERTICAL_CORE_MISMATCH', 'severity': 'error'})
    vertical_state = ('FAIL' if core_issue or findings else 'PASS') if vertical_known else 'NOT_VERIFIED'
    topology = ('FAIL' if findings else 'PASS') if topology_known else 'NOT_VERIFIED'
    if topology == 'PASS' and any(n['code'] in ('DOOR_NOT_VISIBLE', 'PATH_NOT_VISIBLE') for n in notes):
        topology = 'NOT_VERIFIED'  # a transcription with unseen doors proves no path
    return {'scopes': {'topology': topology, 'vertical_circulation': vertical_state},
        'issues': issues, 'advisories': advisory_notes(notes, transcription),
        'coverage': {'vertical_circulation': vertical_geometry_coverage(building, vertical_state)}}


TRANSCRIPTION_NOTE = 'المخطط مقروء من ملفك؛ الأبواب والنوافذ المرئية فقط مرسومة.'


def advisory_notes(notes, transcription=False):
    """Review notes that never block approval, in a short owner-facing form.

    Missing lighting points are one note for the whole plan (a detail-stage
    choice). A transcription opens with its disclosure; its unseen doors and
    paths stay per room so the owner can open each one."""
    out = [{'code': 'PLAN_SOURCE_TRANSCRIPTION', 'severity': 'advisory', 'message': TRANSCRIPTION_NOTE}] if transcription else []
    lights = [n for n in notes if n.get('code') == 'LIGHTING_NOT_DECLARED']
    for note in notes:
        if note.get('code') != 'LIGHTING_NOT_DECLARED':
            out.append({'code': note.get('code'), 'severity': 'advisory', 'room_ref': note.get('room_ref'),
                        'message': str(note.get('message') or '')})
    if lights:
        out.append({'code': 'LIGHTING_NOT_DECLARED', 'severity': 'advisory',
                    'message': 'لم تُحدَّد نقاط الإنارة في %d من الفراغات بعد. الإنارة من تفاصيل المرحلة التالية ولا تمنع الاعتماد المبدئي.' % len(lights)})
    return out[:128]
