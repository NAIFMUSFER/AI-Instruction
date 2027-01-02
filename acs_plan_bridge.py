"""Opt-in adapters. Not registered on production routes in this foundation PR.

The hosting API must use its existing quota/body guards and isolated job runner.
No paid call may run on the request event loop. In particular, these functions
must NOT be called automatically merely because this module is imported.
"""
from __future__ import annotations
import copy
import json
import math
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
            'floor_height': 'ارتفاع الدور', 'wall_t': 'سماكة الجدار'}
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
                'warehouse_planning': 'فحص تخطيط المستودع', 'acs_storey_geometry': 'مناسيب المبنى وفتحات الأبواب',
                # A function named apart from its module's check (round 5, 2026-12-07:
                # the stall count read «فحص السلامة», as the exit check above it).
                'acs_life_safety.apartment_parking': 'حساب المواقف المطلوبة'}
# A module, any call on it and its arguments («acs_validate.review_building»,
# «acs_plot_rules.check(resolve(...))» to one level): the check's name.
_MODULE = re.compile(r'(?<![A-Za-z0-9_])(acs_[a-z0-9_]+|warehouse_planning)((?:\.[A-Za-z_+]+)*(?:\((?:[^()]|\([^()]*\))*\))?)')
# English design words a reply may leave in its Arabic sentence. D3-02: a carport is
# «مظلة سيارات» («مظلل» alone is no noun); «موقف carport» stays «موقف مظلل».
LATIN_WORDS = {'carport': 'مظلة سيارات', 'canopy': 'مظلة', 'stalls': 'مواقف', 'stall': 'موقف', 'parking': 'مواقف',
               'driveway': 'ممر السيارات', 'setback': 'الارتداد', 'setbacks': 'الارتدادات'}
_LATIN_WORD = re.compile(r'(?<![A-Za-z])(' + '|'.join(sorted(LATIN_WORDS, key=len, reverse=True)) + r')(?![A-Za-z])', re.I)
_SHADED_STALL = re.compile(r'موقف carport(?![A-Za-z])', re.I)
# An English gloss of one word after the Arabic one («بسقيفة (canopy)») goes; a bracket of
# several words is a reason and is kept (D3-02: «(pending structural confirmation)»).
_LATIN_GLOSS = re.compile(r'(?<=[\u0600-\u06FF»])\s*\(\s*[A-Za-z][A-Za-z./_-]*\s*\)')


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
    out = _SHADED_STALL.sub('موقف مظلل', out)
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
    out = text.replace('\u0964', '.').replace('\u0965', '.')     # «।» «॥»: a Devanagari stop (N4)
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


# A part of a reply's reason that states the plot's raw bounds («x من 1.5 إلى 18.5 م وz من …»).
_AXIS_PART = re.compile(r'(?<![A-Za-z])[xyz]\s*(?:من|=|:)\s*-?\d')


def quotable(reason: str) -> str:
    """A kept reason as the owner reads it: no part stating raw x/z bounds, and a reason
    kept before clip_reason (cut at its 200th character, inside a word) ends on a whole word (N4)."""
    parts = [plain_reason(p) for p in reason.split('؛')]
    text = re.sub(r'\.(?=؛)', '', '؛ '.join(p for p in parts if p and not _AXIS_PART.search(p)))
    if text.endswith('…') and len(reason) >= _REASON_MAX_CHARS:
        text = re.sub(r'(?:^|\s)[^\s…]*…$', '…', text).rstrip(' ،؛:…') + '…'
    return re.sub(r'\.{2,}$', '.', text.strip(' ؛')) if text.strip(' ؛…') else ''


# Stage 1 of shapes (2026-12-10): «اجعل المجلس دائري» comes back as the same plan, since ACS
# draws every wall straight; the owner reads that in ACS's words, not the reply's (kept as the
# job's reason like a reply's, so the job says it again the same way).
_SHAPE_TAIL = '، ويرسم ACS حاليًا الجدران مستقيمة ومتعامدة فقط، فبقي المخطط كما هو ولم نحسب طلبك منفّذًا.'
# B6: «أضف قبة للمجلس» or «اجعل السقف جملون» (acs_brief_check._features) the same way.
_FEATURE_TAIL = '، وهذا لا يرسمه ACS بعد، فبقي المخطط كما هو ولم نحسب طلبك منفّذًا.'
# Room shapes stage 4 (2026-12-12): a curved or angled wall, a cut corner or a bay
# window ACS draws (acs_shape_apply) that found no outside wall it fits on.
_SPACE_TAIL = ('، ولم يتّسع المخطط لرسمه على جدار خارجي دون أن يمسّ غرفة أخرى أو بابًا '
               'أو موقفًا، أو يخرج عن المساحة القابلة للبناء، '
               'فبقي المخطط كما هو ولم نحسب طلبك منفّذًا.')


def shape_unchanged_reason(request: str | None) -> str | None:
    """ACS's words for a request that asks for a curved or angled shape, or for an
    element ACS does not draw yet, or None."""
    import acs_brief_check as BC
    labels, features, drawn = [], False, True
    for row in BC.extract(request if isinstance(request, str) else ''):
        if row.get('metric') in BC.NOT_DONE_METRICS and sum(len(v) + 4 for v in labels) + len(row['label']) <= 90:
            labels.append(row['label'])
            features = features or row['metric'] != BC.SHAPE_METRIC
            drawn = drawn and bool(BC.shape_drawn_of(row))
    if not labels:
        return None
    tail = _FEATURE_TAIL if features else _SPACE_TAIL if drawn else _SHAPE_TAIL
    return 'طلبتَ ' + ' و'.join('«%s»' % v for v in labels) + tail


def chat_unchanged_message(reason: str | None = None, asks: bool = False) -> str:
    """Owner text for a chat edit whose reply left the plan as it was. ``asks``: the plan's review holds a question
    about the street that he can answer for free."""
    if asks:
        return chat_unchanged_message(reason) + (' وفي المراجعة سؤال عن الشارع ينتظر جوابك: أجب عنه من الأزرار '
                                                 'تحت ملاحظته، بلا تكلفة.')
    if isinstance(reason, str) and reason.startswith('طلبتَ «') and reason.endswith((_SHAPE_TAIL, _FEATURE_TAIL, _SPACE_TAIL)):
        return reason                        # shape_unchanged_reason: ACS's own words
    from acs_stairs import EDIT_LEAD
    if isinstance(reason, str) and reason.startswith(EDIT_LEAD):     # so are those on a stair it drew again
        return 'لم يتغيّر المخطط، فلم نحسب طلبك منفّذًا. ' + reason[len(EDIT_LEAD):]
    text = ('لم يتغيّر المخطط: أعاد الذكاء الاصطناعي المخطط نفسه دون أي تعديل في الغرف أو الأبواب '
            'أو النوافذ، فلم نحسب طلبك منفّذًا.')
    reason = owner_words(quotable(reason)) if reason else None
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
    if not isinstance(said, dict) or not isinstance(said.get('kind'), str) and not isinstance(said.get('lines'), list):
        return None
    out = {'kind': said['kind'] if said['kind'] in OUTCOMES + ('proposed_size', 'done') else 'unclear'} if isinstance(said.get('kind'), str) else {}
    if isinstance(said.get('reason'), str) and said['reason'].strip():
        out['reason'] = said['reason'].strip()[:400]
    if isinstance(said.get('room_id'), str) and said['room_id'].strip():
        out['room_id'] = said['room_id'].strip()[:200]
    requested = said.get('requested')
    if isinstance(requested, list) and len(requested) == 2 and all(
            type(v) in (int, float) and 0.5 <= v <= 200 for v in requested):
        out['requested'] = [float(requested[0]), float(requested[1])]
    # What it says he asks for the numbers of his list (acs_brief_check.his_lines): held to his words there.
    if isinstance(said.get('lines'), list):
        import acs_brief_check
        out['lines'] = acs_brief_check.answers_of(said['lines'])
    return out


class ChatEditUnchanged(PlanError):
    """A chat edit whose provider reply is the base plan: no version, no success.

    Live QA 2026-11-29 (R-1): two paid edits reported «تم حفظ المخطط سحابيًا»
    while the plan and its review notes stayed exactly the same."""

    def __init__(self, reason: str | None = None, outcome: str | None = None, asks: bool = False):
        PlanError.__init__(self, CHAT_UNCHANGED_CODE, chat_unchanged_message(reason, asks))
        self.reason, self.asks = reason, asks
        self.outcome = outcome_of(reason, outcome)

    def checkpoint(self) -> dict | None:
        if not self.reason and self.outcome == 'unclear' and not self.asks:
            return None
        kept = {'kind': 'chat_unchanged', 'outcome': self.outcome, **({'question': True} if self.asks else {})}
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
    asked = proposal.get('requested')
    same = isinstance(asked, list) and len(asked) == 2 and all(
        abs(a - b) <= 0.05 for a, b in zip(sorted(asked), sorted(proposal['proposed'])))
    if asked and not same:
        text += '، بدل ' + _size_text(*asked) + ' التي طلبتها، لأنها لا تتسع في مكانها'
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

    def answered(self, lines):
        """The same, with what the reply says of the numbers of his list: they are his words whenever he takes the size."""
        if lines:
            self.building = dict(self.building, meta=dict(self.building.get('meta') or {}, chat_outcome={'kind': 'done', 'lines': lines}))
        return self

    def checkpoint(self) -> dict:
        return {'kind': 'proposed_size', 'building': self.building, 'proposal': self.proposal}


# ── a resize keeps the building line (phone QA 2026-12-08, FV-2 and FA-2) ─────
# «كبّر المطبخ إلى ٤٫٥ × ٣٫٥» gave a villa's kitchen its exact clear size by
# pushing its outer wall 0.5 m past the building line (its window 1 m from the
# neighbour, against 1.5 m), and an apartment edit pushed its hall outside the
# building; both were saved. The product rule: «If the requested clear size
# cannot fit within the building footprint, show the proposed size and ask for
# approval before reducing it.» A reply to a request that resizes rooms may
# grow them into their neighbours or shift partitions inside the building's
# footprint (the rooms of its storeys) and its building line (the plot's
# buildable envelope, else the plot less the setbacks its site records:
# acs_room_dimensions._envelope, the extent the deterministic enlargement keeps).
# A room it takes outside them is cut back inside and offered as «مقاس مقترح»,
# saved only on the owner's yes; when it cannot be cut back to a size larger
# than it had, nothing is saved and he reads the largest size that fits. Only
# «للخارج» (build outward) lets a room leave the footprint, never the line.
FOOTPRINT_CODE = 'CHAT_EDIT_OUTSIDE_FOOTPRINT'
_RESIZE = re.compile(r'كبر|وسع|صغر|ضيق|قلص|مدد|زد\s+(?:مساح|عرض|طول|عمق)|(?:غير|عدل)\s+(?:مقاس|ابعاد|مساح)')
_OUTWARD = re.compile(r'(?:لل|ال[يى]\s+ال|نحو\s+ال)خارج|خارج\s+(?:ال)?(?:مبن[يى]|بيت|فيلا|فله|منزل)')
_FIT_EPS = 0.01        # metres: the drawing tolerance of the plot rules (acs_plot_rules.EPS)
_FIT_AREA = 0.05       # m²: what lies outside by less than this is drawing noise
_FIT_MIN_SIDE = 0.5    # metres: a room cut back narrower than this is no proposal
_PLACED = ('furniture', 'objects', 'points')
_FOOTPRINT_MAX_CHARS = 500


def requested_sizes(text: str) -> list[dict]:
    """The room sizes an edit request states (acs_brief_check reads them as the brief's)."""
    import acs_brief_check as BC
    try:
        rows = BC.request_rows(text)
    except Exception:                                   # noqa: BLE001 - an unread request states no size
        return []
    return [r for r in rows if isinstance(r, dict) and r.get('metric') == 'stated_room_size_m'
            and isinstance(r.get('sides'), list) and len(r['sides']) == 2
            and all(_number(v) and v > 0 for v in r['sides'])]


def resize_request(text: str) -> bool:
    """True when an edit request resizes rooms: it states a room's size, or asks to
    enlarge, widen, shrink or resize one («كبّر»، «وسّع»، «صغّر»، «غيّر مقاس»)."""
    if requested_sizes(text):
        return True
    import acs_brief_check as BC
    return bool(_RESIZE.search(BC.plain(text or '')))


def _storeys(model: dict) -> dict:
    """{storey index: template} of the occupied storeys (the roof is rebuilt, not edited)."""
    out = {}
    levels = model.get('levels') if isinstance(model.get('levels'), list) else []
    for level in levels:
        if (isinstance(level, dict) and level.get('kind') != 'roof' and type(level.get('index')) is int
                and isinstance(level.get('template'), str)):
            out.setdefault(level['index'], level['template'])
    return out


def _floor_rects(model: dict, template: str) -> list:
    floors = model.get('floors') if isinstance(model.get('floors'), dict) else {}
    floor = floors.get(template)
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    out = []
    for room in rooms if isinstance(rooms, list) else []:
        rect = room.get('rect') if isinstance(room, dict) else None
        if (isinstance(rect, list) and len(rect) == 4 and all(_number(v) for v in rect)
                and rect[2] > 0 and rect[3] > 0):
            out.append((room, [float(v) for v in rect]))
    return out


def _box(rect):
    return (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3])


def _uncovered(rect, cover) -> float:
    """Area of ``rect`` (x, z, w, d) that no box of ``cover`` (x0, z0, x1, z1) holds."""
    x0, z0, x1, z1 = _box(rect)
    boxes = [(max(a - _FIT_EPS, x0), max(b - _FIT_EPS, z0), min(c + _FIT_EPS, x1), min(d + _FIT_EPS, z1))
             for a, b, c, d in cover]
    boxes = [b for b in boxes if b[2] > b[0] and b[3] > b[1]]     # only the boxes it overlaps
    if any(b[0] <= x0 and b[1] <= z0 and b[2] >= x1 and b[3] >= z1 for b in boxes):
        return 0.0
    xs = sorted({x0, x1, *(b[0] for b in boxes), *(b[2] for b in boxes)})
    zs = sorted({z0, z1, *(b[1] for b in boxes), *(b[3] for b in boxes)})
    area = 0.0
    for i in range(len(xs) - 1):
        for j in range(len(zs) - 1):
            cx, cz = (xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
            if not any(b[0] <= cx <= b[2] and b[1] <= cz <= b[3] for b in boxes):
                area += (xs[i + 1] - xs[i]) * (zs[j + 1] - zs[j])
    return area


def _cut_room(room: dict, rect: list) -> bool:
    """Cut ``room`` back to ``rect`` (inside its own): its openings keep their place
    on the walls that stay, a window on a shorter wall slides along it, and what is
    laid out inside stays inside. False, and nothing changed, when a door would move
    or a window no longer fits its wall."""
    old = [float(v) for v in room['rect']]
    dx, dz = rect[0] - old[0], rect[1] - old[1]
    moved = {}
    for kind in ('doors', 'windows'):
        for index, op in enumerate(room.get(kind) or []):
            if not isinstance(op, dict) or not _number(op.get('offset')) or op.get('edge') not in ('N', 'S', 'E', 'W'):
                continue
            along, length = (dx, rect[2]) if op['edge'] in ('N', 'S') else (dz, rect[3])
            width = op.get('width') if _number(op.get('width')) and op['width'] > 0 else 0.9
            offset = op['offset'] - along
            fitted = min(max(offset, width / 2), length - width / 2)
            if width > length or (abs(fitted - offset) > 1e-6 and kind == 'doors'):
                return False
            if abs(fitted - offset) > 1e-6 or abs(along) > 1e-9:
                moved[(kind, index)] = round(fitted, 4)
    for (kind, index), offset in moved.items():
        room[kind][index]['offset'] = offset
    for key in _PLACED:
        for item in room.get(key) or []:
            if not isinstance(item, dict):
                continue
            for axis, shift, size in (('x', dx, rect[2]), ('z', dz, rect[3])):
                if _number(item.get(axis)):
                    item[axis] = round(min(max(item[axis] - shift, 0.0), size), 4)
    room['rect'] = [round(v, 4) for v in rect]
    return True


def _clear(room: dict, model: dict):
    import acs_room_dimensions as RD
    try:
        return [round(v, 2) for v in RD.clear_room_size(room, model)]
    except Exception:                                   # noqa: BLE001 - an unmeasured room has no size to say
        return None


def _room_name(room: dict) -> str:
    name = room.get('name') if isinstance(room.get('name'), str) and room['name'].strip() else None
    return (name or 'الغرفة').strip()[:60]


def _named_rooms(model: dict, rows: list) -> dict:
    """{(template, room id): requested sides} for the rooms the request's sizes name."""
    import acs_room_dimensions as RD
    try:
        pairs = RD.size_targets(model, rows)
    except Exception:                                   # noqa: BLE001 - no room named: nothing said of one
        return {}
    return {(template, room.get('id')): row for row, rooms in pairs for template, room in rooms}


def _kept_line(before: dict, env: tuple) -> tuple:
    """The building line a resize keeps. Live QA 2026-12-10 (H1): the envelope keeps
    the outer face of the wall inside the setback, so a version drawn before that,
    with its outer walls' centrelines on the line, stands half a wall past it. Its
    building keeps the line its walls were drawn on (as its review measures it): a
    resize runs along the walls it has, never further out, and never more than half
    an exterior wall past the envelope."""
    import acs_room_dimensions as RD
    boxes = [_box(rect) for template in dict.fromkeys(_storeys(before).values())
             for _, rect in _floor_rects(before, template)]
    if not boxes:
        return env
    hull = _hull(boxes)
    h = RD.thicknesses(before)['exterior'] / 2.0
    return (max(min(env[0], hull[0]), env[0] - h), max(min(env[1], hull[1]), env[1] - h),
            min(max(env[2], hull[2]), env[2] + h), min(max(env[3], hull[3]), env[3] + h))


def _allowed(before: dict, text: str, line_only: bool = False):
    """(boxes, envelope): where a resized room may lie. The building's footprint
    (the rooms of its occupied storeys) inside the buildable envelope when the
    version has one; the envelope alone when he asked to build outward
    («للخارج») or the reply already offers its size for his yes (``line_only``);
    no boxes when nothing bounds the request."""
    import acs_brief_check as BC
    import acs_room_dimensions as RD
    env = RD._envelope(before)
    env = _kept_line(before, tuple(float(v) for v in env)) if env is not None else None
    if line_only or _OUTWARD.search(BC.plain(text or '')):
        return ([env] if env is not None else None), env
    boxes = [_box(rect) for template in dict.fromkeys(_storeys(before).values())
             for _, rect in _floor_rects(before, template)]
    if env is not None:
        boxes = [(max(b[0], env[0]), max(b[1], env[1]), min(b[2], env[2]), min(b[3], env[3])) for b in boxes]
        boxes = [b for b in boxes if b[2] - b[0] > _FIT_EPS and b[3] - b[1] > _FIT_EPS]
    return (boxes or None), env


def _hull(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _meet(rect, box):
    """``rect`` (x, z, w, d) cut to ``box`` (x0, z0, x1, z1); None when nothing is left."""
    x0, z0 = max(rect[0], box[0]), max(rect[1], box[1])
    x1, z1 = min(rect[0] + rect[2], box[2]), min(rect[1] + rect[3], box[3])
    return [x0, z0, x1 - x0, z1 - z0] if x1 - x0 > _FIT_EPS and z1 - z0 > _FIT_EPS else None


def _fit_rect(rect, cover):
    """The largest part of ``rect`` that ``cover`` holds, cut back along its own
    sides (to the whole cover's extent, to that of the boxes it overlaps, or to
    one of them); None when none is held."""
    near = [b for b in cover if _meet(rect, b) is not None]
    best = None
    for box in [_hull(cover)] + ([_hull(near)] + near if near else []):
        part = _meet(rect, box)
        if part is not None and _uncovered(part, cover) <= _FIT_AREA and (
                best is None or part[2] * part[3] > best[2] * best[3] + 1e-9):
            best = part
    return best


def outside_footprint(before: dict, candidate: dict, text: str, line_only: bool = False) -> list:
    """[(template, room, boxes it may occupy, past the setback line)] of the rooms
    a resize reply takes outside the building (see above); [] for any other
    request. A room keeps what it already had past the line."""
    if not resize_request(text):
        return []
    cover, env = _allowed(before, text, line_only)
    if not cover:
        return []
    parent = _storeys(before)
    out, seen = [], set()
    for index, template in _storeys(candidate).items():
        base = parent.get(index)
        if base is None or template in seen:
            continue                                    # a storey the reply added is not a resize
        seen.add(template)
        olds = {}
        for old, rect in _floor_rects(before, base):
            olds.setdefault(old.get('id'), _box(rect))
        for room, rect in _floor_rects(candidate, template):
            if room.get('id') not in olds:
                continue                                # a room the reply added is not one resized
            was = [olds[room.get('id')]]
            if _uncovered(rect, cover + was) <= _FIT_AREA:
                continue
            past = env is not None and _uncovered(rect, [env] + was) > _FIT_AREA
            out.append((template, room, cover + was, past))
    return out


class ChatEditOutsideFootprint(ChatEditUnchanged):
    """A resize whose rooms cannot be cut back inside the building to a size
    larger than they had: no version; the owner reads which rooms, the size he
    asked and the largest that fits there. Kept like an unchanged edit's reason
    (the job's receipt), with «no_space» as its way on."""

    def __init__(self, message: str):
        PlanError.__init__(self, FOOTPRINT_CODE, message)
        self.reason = message
        self.outcome = 'no_space'

    def checkpoint(self) -> dict:
        return {'kind': 'chat_unchanged', 'outcome': 'no_space', 'reason': self.reason}


def footprint_proposal(before: dict, candidate: dict, text: str, line_only: bool = False):
    """(building, proposal) for a resize reply that took rooms outside the building:
    the reply with those rooms cut back inside it, offered for the room he asked
    to resize; None when every room stays inside. Raises ChatEditOutsideFootprint
    when a room cannot be cut back, or the room he asked for would be no larger
    than it was. ``line_only``: only the building line bounds the rooms (the
    reply already offers its size for his yes, and says where it reaches)."""
    import copy
    import acs_room_dimensions as RD
    outside = outside_footprint(before, candidate, text, line_only)
    if not outside:
        return None
    named = _named_rooms(candidate, requested_sizes(text))
    fitted = copy.deepcopy(candidate)
    cut, failed = [], []
    for template, room, cover, past in outside:
        mine = next((r for r in fitted['floors'][template]['rooms'] if isinstance(r, dict)
                     and r.get('id') == room.get('id') and r.get('rect') == room.get('rect')), None)
        wanted = _clear(mine, fitted) if mine is not None else None
        part = _fit_rect([float(v) for v in mine['rect']], cover) if mine is not None else None
        if mine is None:
            failed.append((template, room, wanted, past))
        elif part is None or part[2] < _FIT_MIN_SIDE or part[3] < _FIT_MIN_SIDE or not _cut_room(mine, part):
            failed.append((template, mine, wanted, past))
        else:
            cut.append((template, mine, wanted, past))
    parent = _storeys(before)
    base_of = {template: parent.get(index) for index, template in _storeys(candidate).items()}

    def was_of(template, room):
        base = base_of.get(template)
        old = next((o for o, _ in _floor_rects(before, base) if o.get('id') == room.get('id')), None) if base else None
        return _clear(old, before) if old is not None else None

    def asked_of(template, room, wanted):
        row = named.get((template, room.get('id')))
        return [float(v) for v in row['sides']] if row else wanted

    line = 'خط البناء (الارتداد)' if any(item[3] for item in cut + failed) else 'حدود المبنى'
    main = next((item for item in cut if (item[0], item[1].get('id')) in named), cut[0] if cut else None)
    proposed = _clear(main[1], fitted) if main else None
    was = was_of(main[0], main[1]) if main else None
    larger = proposed is not None and (was is None or proposed[0] * proposed[1] > was[0] * was[1] + 0.01)
    if failed or not larger:
        parts = []
        for template, room, _, _ in failed + cut:
            asked, have = asked_of(template, room, None), was_of(template, room)
            part = '«' + _room_name(room) + '»' + (' بمقاس ' + _size_text(*asked) if asked else '')
            if have:
                part += '، وأكبر ما يتسع لها في مكانها مقاسها الحالي ' + _size_text(*(RD.oriented(asked, have) if asked else have))
            parts.append(part)
        # The other rooms the request sized that the reply did not do (FA-2).
        rest = unmet_parts(before, candidate, text, {(t, r.get('id')) for t, r, _, _ in failed + cut})
        tries = [(n, m) for n in range(min(len(parts), 4), 0, -1) for m in range(len(rest), -1, -1)]
        for count, more in tries:                       # the page shows up to 600 characters
            message = ('لا يتسع ما طلبته داخل ' + line + ': ' + '؛ '.join(parts[:count]) + '. كان رد الذكاء الاصطناعي'
                       ' سيُخرج الغرفة عنه، فلم تُحفظ نسخة جديدة ولم تتغير نسختك.'
                       + (' وفي الرد كذلك: ' + '؛ '.join(rest[:more]) + '.' if more else '')
                       + ' اطلب مقاسًا أصغر، أو أن تأخذ الغرفة من غرفة مجاورة تسمّيها.')
            if len(message) <= _FOOTPRINT_MAX_CHARS:
                break
        raise ChatEditOutsideFootprint(message[:_FOOTPRINT_MAX_CHARS])
    requested = asked_of(main[0], main[1], main[2])
    reason = 'كان رد الذكاء الاصطناعي سيُخرجها عن ' + line + ' ليبلغ المقاس المطلوب'
    others = [r for _, r, _, _ in cut if r is not main[1]]
    if others:
        reason += '، وقُصّت معها ' + '، '.join('«%s» إلى %s' % (_room_name(r), _size_text(*(_clear(r, fitted) or r['rect'][2:])))
                                            for r in others[:4]) + ' لتبقى داخله'
    shown = (lambda size: [round(v, 2) for v in (RD.oriented(requested, size) if requested else size)])
    return fitted, {'room_id': main[1].get('id'), 'template': main[0], 'room_name': _room_name(main[1]),
                    'proposed': shown(proposed), 'before': shown(was) if was else None,
                    'requested': requested, 'reason': reason}


# ── what a request named and the reply did not do (FA-2) ──────────────────────
# An edit that asked to resize the kitchen and the hall skipped the kitchen and
# said nothing of it. Each room size the request names is measured on the reply:
# one left as it was, or given another size, is said in the version's notes (and
# in the owner's message), with the reply's own reason when it gave one.
CHAT_PARTIAL_LEAD = 'لم يُنفَّذ كل طلبك: '
_ADOPTED = 'مقاس مقترح وافق عليه المالك'
# The line the service writes under the customer's words, with the job's id (acs_workspace_service.adoption_marker).
_JOB_LINE = re.compile(r'\n[^\n]*\btask:\S+\s*$')


def unmet_parts(before: dict, candidate: dict, text: str, skip=()) -> list:
    """What the reply did not do of the room sizes the request states, one phrase
    a room (the rooms of ``skip``, (template, id), left out); [] when it did all."""
    rows = requested_sizes(text)
    if not rows or _ADOPTED in (text or ''):
        return []
    import acs_brief_check as BC
    import acs_room_dimensions as RD
    try:
        pairs = RD.size_targets(candidate, rows)
    except Exception:                                   # noqa: BLE001 - a plan the sizes cannot be read on
        return []
    olds = {}
    for template, floor in (before.get('floors') or {}).items():
        for room in (floor or {}).get('rooms') or [] if isinstance(floor, dict) else []:
            if isinstance(room, dict):
                olds.setdefault((template, room.get('id')), room)
    parts = []
    for row, rooms in pairs:
        asked = _size_text(*row['sides'])
        basis = row.get('basis') if row.get('basis') in RD.BASES else RD.CLEAR
        if not rooms:
            label = str(row.get('label') or '').replace('مقاس ', '', 1).strip() or 'الغرفة'
            parts.append('لم نجد «%s» في المخطط (طلبت لها %s)' % (label, asked))
            continue
        for template, room in rooms:
            if (template, room.get('id')) in skip:
                continue
            try:
                now = BC._size(room, candidate, basis)
            except Exception:                           # noqa: BLE001
                continue
            if BC.keeps(now, row):
                continue
            old = olds.get((template, room.get('id')))
            try:
                was = BC._size(old, before, basis) if old is not None else None
            except Exception:                           # noqa: BLE001
                was = None
            now_text = _size_text(*RD.oriented(row['sides'], now))
            if was is not None and BC._pair_match(now, was):
                parts.append('مقاس «%s» بقي %s كما كان، لا %s التي طلبتها؛ لم يغيّره الرد' % (_room_name(room), now_text, asked))
            else:
                parts.append('مقاس «%s» صار %s، لا %s التي طلبتها' % (_room_name(room), now_text, asked))
    return parts[:8]


def unmet_sizes(before: dict, candidate: dict, text: str, reason: str | None = None, skip=()) -> str | None:
    """The sentence that says which requested room sizes the reply skipped or did
    in part, and why (the reply's own reason when it gave one); None when it did
    every one, or the request named none."""
    parts = unmet_parts(before, candidate, text, skip)
    if not parts:
        return None
    text_out = CHAT_PARTIAL_LEAD + '؛ '.join(parts) + '.'
    said = owner_words(plain_reason(reason), candidate) if reason else ''
    if said:
        text_out += ' وذكر الرد: «' + said[:_REASON_MAX_CHARS] + '».'
    return text_out


def _tell_unmet(proposal: dict, parts: list) -> None:
    """The other rooms of the request the reply did not do, said with a proposal (FA-2)."""
    if parts:
        proposal['reason'] = ((proposal.get('reason') or '').rstrip('.') + '. '
                              + CHAT_PARTIAL_LEAD + '؛ '.join(parts)).lstrip('. ')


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


def _line_key(text: str) -> str:
    """A note as compared with the version's own: without its closing marks and spacing.
    Live re-verify 2026-12-09 (N4): the reply wrote the plot rules' «المساحة القابلة للبناء:
    x من 1.5 إلى 18.5 م …» back with «।» added, and it was quoted as the reply's reason."""
    return re.sub(r'\s+', ' ', re.sub(r'[\s.।॥؛،:!؟?]+$', '', text)).strip()


_LATIN_LETTER = re.compile(r'[A-Za-z]')
_ARABIC_LETTER = re.compile(r'[ء-ي]')
# What a note names rather than says (D3-02): a token with a digit («L0», «3.6m»,
# «level_0_majlis_1»), an id or a field of the plan (snake_case, «site.features»,
# «l0_cold_store/d_ante», «dock-s#1»), a unit, or an axis or a wall's letter.
_SYMBOL = re.compile(r'(?<![A-Za-z0-9_])(?:[A-Za-z0-9_.#/-]*\d[A-Za-z0-9_.#/-]*'
                     r'|[A-Za-z]+(?:[_.#/][A-Za-z0-9]+)+'
                     r'|(?:mm|cm|m2|m|sqm|kn|kpa|[xyzNSEW]))(?![A-Za-z0-9_])')
# Single-word keys of the plan file a note may name («rect», «walls»).
_PLAN_KEYS = frozenset({'rect', 'role', 'walls', 'template', 'edge', 'offset', 'sill', 'levels', 'floors',
                        'site', 'meta'}) | frozenset(ELEMENT_WORDS) | frozenset(ID_WORDS)


def _plan_names(model) -> set:
    """The ids the plan holds (its rooms, elements, units, cores, storeys and templates)."""
    names = set(_PLAN_KEYS)
    body = model if isinstance(model, dict) else {}
    floors = body.get('floors') if isinstance(body.get('floors'), dict) else {}
    for key, floor in floors.items():
        names.add(key)
        for room in (floor.get('rooms') if isinstance(floor, dict) else None) or []:
            if not isinstance(room, dict):
                continue
            names.update(room[k] for k in ('id', 'unit_id', 'core_id') if isinstance(room.get(k), str))
            for collection in ELEMENT_WORDS:
                items = room.get(collection) if isinstance(room.get(collection), list) else []
                names.update(i['id'] for i in items if isinstance(i, dict) and isinstance(i.get('id'), str))
    for level in body.get('levels') if isinstance(body.get('levels'), list) else []:
        if isinstance(level, dict):
            names.update(level[k] for k in ('id', 'template') if isinstance(level.get(k), str))
    return {n for n in names if n and re.fullmatch(r'[A-Za-z0-9_.#/-]+', n)}


def untranslated(text, model: dict | None = None) -> bool:
    """A line written in another language than Arabic: more Latin letters than Arabic
    ones, once the plan's ids, field names, numbers and units are set aside (D3-02:
    «غرفة bedroom_master_1 بحمام خاص» is Arabic). ACS's own lines may hold a Latin
    letter or two («x من 1.5 إلى 23.5 م»); they never hold more Latin letters than Arabic."""
    if not isinstance(text, str):
        return False
    said = text
    names = sorted(_plan_names(model), key=len, reverse=True)
    if names:
        said = re.sub(r'(?<![A-Za-z0-9_-])(?:' + '|'.join(map(re.escape, names)) + r')(?![A-Za-z0-9_-])', ' ', said)
    said = _SYMBOL.sub(' ', said)
    return len(_LATIN_LETTER.findall(said)) > len(_ARABIC_LETTER.findall(said))


# A line that opens with one of ACS's marks is the owner's, in whatever language the
# words after it are (D3-02): ACS's own lines (acs_plot_rules «افتراض:» «تنبيه:», an
# edit's «لم يُنفَّذ كل طلبك:» «غيّر تعديلك بالكتابة طلبك:», a reimport, a plan read
# kept as a draft) and those the designer is told to start so («قرار للمالك:»،
# «أبعاد المبنى:»).
OWNER_MARKERS = ('قرار للمالك:', 'افتراض:', 'تنبيه:', 'تنبيه درج:', 'أبعاد المبنى:',
                 CHAT_PARTIAL_LEAD.strip(), 'غيّر تعديلك بالكتابة طلبك:', 'طلبك في التعديل بالكتابة',
                 'أُعيد استيراد التصميم', 'هذه القراءة مسودة تحتاج تصحيحك:')


def _bare_arabic(text: str) -> str:
    """Arabic without its marks and with one alef, so «لم ينفذ» is «لم يُنفَّذ»."""
    text = re.sub('[\u064B-\u0652\u0670\u0640]', '', text)
    return re.sub('[أإآ]', 'ا', text)


_MARKERS = tuple(_bare_arabic(m) for m in OWNER_MARKERS)


def marked(text) -> bool:
    """``text`` opens with one of ACS's marks (OWNER_MARKERS), past a list bullet."""
    return isinstance(text, str) and _bare_arabic(text.lstrip(' \t-–•*·▪')).startswith(_MARKERS)


def _count_notes(n: int) -> str:
    return ('ملاحظة واحدة' if n == 1 else 'ملاحظتين' if n == 2
            else str(n) + ' ملاحظات' if n <= 10 else str(n) + ' ملاحظة')


# The count line of the notes written in another language; the page
# (public/app/ui/assumption-notes.mjs, OTHER_LANGUAGE_LINE) opens them from it.
OTHER_LANGUAGE_WORDS = 'بلغة غير العربية أو برموز هندسية'


def other_language_line(n: int) -> str:
    return 'كتب الذكاء الاصطناعي ' + _count_notes(n) + ' ' + OTHER_LANGUAGE_WORDS + '، ولم نترجمها.'


def owner_notes(values: list, model: dict | None = None) -> tuple[list, list]:
    """The design's assumptions as the owner reads them in the review: (shown, other).

    Live A/B 2026-12-12 (villa V1 plan_ebe4e5d7…): the planner wrote four of its
    notes in English, with the plan's field names («floor_height 3.6 m and wall_h
    3.0 m, wall_t 0.2 m assumed pending structural confirmation»), and the review
    showed them half translated. Until D3-02 such a line was not shown at all, and one
    of them was an engineering fact («Only 3 bathrooms total …»). Now nothing is
    dropped: ``shown`` keeps, in their order, every line in Arabic and every line that
    opens with an ACS mark (marked); a line still mostly in another language goes to
    ``other``, as written, and ``shown`` ends with its count line (other_language_line),
    from which the owner opens them. The storey and wall heights such a line most often
    states are said in Arabic from the plan itself."""
    shown, other = [], []
    for v in values:
        (other if untranslated(v, model) and not marked(v) else shown).append(v)
    if not other:
        return shown, other
    body = model if isinstance(model, dict) else {}
    heights = [body.get(k) for k in ('floor_height', 'wall_h', 'wall_t')]
    if all(type(v) in (int, float) and 0 < v < 100 for v in heights) \
            and not any(isinstance(v, str) and 'ارتفاع الدور' in v for v in shown):
        def m(v):
            return ('%.2f' % float(v)).rstrip('0').rstrip('.')
        shown.append('ارتفاع الدور %s م، وارتفاع الجدار %s م وسماكته %s م قيم أولية للمراجعة.'
                     % tuple(m(v) for v in heights))
    shown.append(other_language_line(len(other)))
    return shown, other


def owner_assumptions(values: list, model: dict | None = None) -> list:
    """The lines shown in the review (owner_notes); the lines in another language
    are owner_notes(...)[1]."""
    return owner_notes(values, model)[0]


def clip_reason(text: str, limit: int = _REASON_MAX_CHARS) -> str:
    """``text`` cut to ``limit`` characters at a sentence's or a word's end, never inside
    a word (N4: «… من الجهتين الشرقية والجنوبية وحا…»)."""
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    end = max(cut.rfind(mark) for mark in ('.', '؛', '!', '؟'))
    if end >= limit // 2:
        return cut[:end + 1].strip()
    space = cut.rfind(' ')
    return (cut[:space] if space > 0 else cut).rstrip(' ،؛:') + '…'


def _added_lines(before: dict, candidate: dict) -> list:
    """The lines of meta.assumptions the plan did not have."""
    def lines(model):
        meta = model.get('meta') if isinstance(model.get('meta'), dict) else {}
        values = meta.get('assumptions') if isinstance(meta.get('assumptions'), list) else []
        return [v.strip() for v in values if isinstance(v, str) and v.strip()]
    known = {_line_key(v) for v in lines(before)}
    return [v for v in lines(candidate) if _line_key(v) not in known]


def _new_assumptions(before: dict, candidate: dict) -> str | None:
    """Lines the reply added to meta.assumptions: the model's own explanation."""
    text = owner_words('؛ '.join(dict.fromkeys(v for v in map(plain_reason, _added_lines(before, candidate)) if v)), before)
    if not text:
        return None
    return clip_reason(text)


def reject_unchanged_chat_candidate(before: dict, candidate: dict, outcome: dict | None = None,
                                    request: str | None = None) -> None:
    """Raise ChatEditUnchanged when the admitted candidate is the base plan; for a
    request that states a room size the plan does not have, the size ACS can give it
    (unchanged_resize) instead of the reply's own words."""
    a, b = _plan_body(before), _plan_body(candidate)
    # acs_understand.validate() fills these when the base lacked them.
    for key, default in (('floor_height', 3.2), ('wall_h', 3.0), ('wall_t', 0.15)):
        if key not in a and b.get(key) == default:
            b.pop(key, None)
    if canonical(a) == canonical(b):
        # The reply did change the plan: a stair ACS draws, which ACS drew again as it was (26 Dec 2026).
        from acs_stairs import EDIT_LEAD
        stair = ' '.join(v[len(EDIT_LEAD):] for v in _added_lines(before, candidate) if v.startswith(EDIT_LEAD))
        if stair:
            raise ChatEditUnchanged(clip_reason(EDIT_LEAD + stair), 'not_possible')
        reason = _new_assumptions(before, candidate)
        if not reason and outcome and outcome.get('reason'):
            reason = clip_reason(owner_words(plain_reason(outcome['reason']), before))
        said = outcome.get('kind') if outcome else None
        if request and said not in ('unclear', 'already_done') and outcome_of(reason, said) != 'already_done':
            unchanged_resize(before, request)
        shape = shape_unchanged_reason(request)
        if shape:
            raise ChatEditUnchanged(shape, 'not_possible')
        raise ChatEditUnchanged(reason, 'no_space' if said == 'proposed_size' else said)


# ── a resize the reply would not do (live re-verify 2026-12-09, N4) ───────────
# «كبّر المطبخ إلى ٩ × ٧» on a villa came back unchanged, and the owner read the
# reply's own words (the plot's x/z bounds, a «।», cut mid-word) with no size. The
# product rule: «If the requested clear size cannot fit within the building
# footprint, show the proposed size and ask for approval before reducing it.» ACS
# grows the building to the size where its building line allows
# (acs_room_dimensions.enlarge: other rooms move with it and none shrinks) and
# offers that for his yes («مقاس مقترح»); where nothing grows, he reads in ACS's
# words the size the room has, the largest that fits, and what he can ask instead.
_UNCHANGED_LEAD = 'لم يغيّر رد الذكاء الاصطناعي المخطط'


def unchanged_resize(before: dict, text: str) -> None:
    """For a reply that left the plan as it was: raise ChatEditProposedSize with the
    building grown to the room sizes ``text`` states where they fit, or
    ChatEditOutsideFootprint naming the rooms and the size they keep. Returns
    (nothing to say) when the request states no size, or every size is kept."""
    import acs_brief_check as BC
    import acs_room_dimensions as RD
    from acs_plan_review import _geometry
    rows = requested_sizes(text)
    if not rows or _ADOPTED in (text or ''):
        return
    try:
        pairs = RD.size_targets(before, rows)
    except Exception:                                   # noqa: BLE001 - a plan the sizes cannot be read on
        return
    short = []
    for row, rooms in pairs:
        basis = row.get('basis') if row.get('basis') in RD.BASES else RD.CLEAR
        for template, room in rooms:
            if not BC.keeps(BC._size(room, before, basis), row):
                short.append((row, template, room))
    if not short:
        return
    try:
        grown, _, _ = RD.enlarge(before, [row for row, _, _ in short], '')
        broken = bool(_geometry(grown)[0])
    except Exception:                                   # noqa: BLE001 - nothing ACS can grow: said as such
        grown, broken = None, True
    rooms_after = {}
    if grown is not None and not broken:
        for template, floor in (grown.get('floors') or {}).items():
            for item in (floor or {}).get('rooms') or [] if isinstance(floor, dict) else []:
                if isinstance(item, dict):
                    rooms_after[(template, item.get('id'))] = item

    def sizes(row, template, room):
        asked = [float(v) for v in row['sides']]
        was = _clear(room, before)
        after = rooms_after.get((template, room.get('id')))
        now = _clear(after, grown) if after is not None else None
        return asked, was, now

    row, template, room = short[0]
    asked, was, now = sizes(row, template, room)
    larger = was is not None and now is not None and now[0] >= was[0] - 0.01 and now[1] >= was[1] - 0.01 \
        and now[0] * now[1] > was[0] * was[1] + 0.05
    if larger:
        shown = [round(v, 2) for v in RD.oriented(asked, now)]
        exact = RD.matches(asked, shown)
        reason = ('يتسع بالمقاس الذي طلبته' if exact else 'هذا أكبر ما يتسع له') + \
            ' إذا امتد المبنى نحو الخارج داخل خط البناء (الارتداد)، وتتحرك الغرف الأخرى معه دون أن تصغر أي غرفة'
        others = []
        for other_row, other_template, other in short[1:4]:
            _, other_was, other_now = sizes(other_row, other_template, other)
            if other_now and other_was and other_now != other_was:
                others.append('«%s» %s' % (_room_name(other), _size_text(*RD.oriented(other_row['sides'], other_now))))
        if others:
            reason += '، وتكبر معه ' + '، '.join(others)
        meta = grown.setdefault('meta', {})
        meta['assumptions'] = [a for a in meta.get('assumptions') or [] if isinstance(a, str)] + [
            'كُبّرت «%s» إلى %s صافية بمدّ المبنى نحو الخارج داخل خط البناء؛ تحركت الغرف الأخرى معها دون أن تصغر.'
            % (_room_name(room), _size_text(*shown))]
        raise ChatEditProposedSize(grown, {
            'room_id': room.get('id'), 'template': template, 'room_name': _room_name(room), 'proposed': shown,
            'before': [round(v, 2) for v in RD.oriented(asked, was)], 'requested': asked,
            'reason': _UNCHANGED_LEAD + '؛ ' + reason})
    parts = []
    for row, template, item in short[:4]:
        asked, have, _ = sizes(row, template, item)
        part = '«' + _room_name(item) + '» بمقاس ' + _size_text(*asked)
        if have:
            part += '، وأكبر ما يتسع لها في مكانها مقاسها الحالي ' + _size_text(*RD.oriented(asked, have))
        parts.append(part)
    raise ChatEditOutsideFootprint(clip_reason(
        'لا يتسع ما طلبته داخل حدود المبنى وخط البناء دون تصغير غرف أخرى: ' + '؛ '.join(parts) + '. '
        + _UNCHANGED_LEAD + '، فلم تُحفظ نسخة جديدة ولم تتغير نسختك.'
        + ' اطلب مقاسًا أصغر، أو أن تأخذ الغرفة من غرفة مجاورة تسمّيها.', _FOOTPRINT_MAX_CHARS))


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


def _carry_review_versions(before, candidate: dict) -> dict:
    """An edited plan is held to the checks of the version it was made from (acs_door_junction,
    acs_spatial_review): what a reply writes of them is not read."""
    from acs_door_junction import VERSION_KEY
    from acs_spatial_review import carry
    kept = before.model.get('meta') if isinstance(before.model.get('meta'), dict) else {}
    if isinstance(candidate.get('meta', {}), dict):
        meta = {k: v for k, v in candidate.get('meta', {}).items() if k != VERSION_KEY}
        if VERSION_KEY in kept:
            meta[VERSION_KEY] = kept[VERSION_KEY]
        if meta != candidate.get('meta', {}):
            candidate = dict(candidate, meta=meta)
    return carry(before.model, candidate, before.brief)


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


def _state_new_openings_and_cores(before, candidate, locked, held=()):
    """What a chat reply leaves out of what it adds, completed when it is admitted: the stated
    height of a new door or window (said in meta.assumptions), and the hidden id that ties a
    new stair or lift to itself on the other storeys. A locked room stays as it was, and so does
    the record of a stair or lift that holds a locked door (``held``)."""
    from acs_agent_designer import fill_opening_defaults
    from acs_core_align import tie_cores
    had = {(template, room.get('id'), str(opening.get('id')))
           for template, floor in (before.get('floors') or {}).items() for room in floor.get('rooms') or []
           for kind in ('doors', 'windows') for opening in room.get(kind) or [] if isinstance(opening, dict)
           and opening.get('height', opening.get('h')) is None}
    fill_opening_defaults(candidate, lead='لم يحدّد التعديل', only=lambda template, room, opening:
                          opening.get('height', opening.get('h')) is None
                          and (template, room.get('id')) not in locked
                          and (template, room.get('id'), str(opening.get('id'))) not in had)
    tie_cores(candidate, skip={*locked, *held})


def _state_new_seating_defaults(before, candidate):
    """Prepare new, explicitly placed pieces for review, never at export time.

    A chat reply may omit nested ids or draw a table as a box. Only complete
    additions when every previous item in the room is still accounted for.
    An ambiguous replacement must go through the usual identity/lock checks.
    """
    def rooms(model):
        floors = model.get('floors')
        for template, floor in floors.items() if isinstance(floors, dict) else ():
            rows = floor.get('rooms') if isinstance(floor, dict) else None
            for room in rows if isinstance(rows, list) else ():
                if isinstance(room, dict) and isinstance(room.get('id'), str):
                    yield (template, room['id']), room

    def placed(item):
        return (all(_number(item.get(k)) for k in ('x', 'z', 'w', 'd', 'h'))
                and min(item['w'], item['d'], item['h']) > 0)

    def identity(obj):
        value = obj.get('id')
        return value if isinstance(value, str) and value.strip() else None

    original = dict(rooms(before))
    labels = {'طاولة':'table', 'كرسي':'chair', 'table':'table', 'chair':'chair'}
    assigned = converted = completed = 0
    for key, room in rooms(candidate):
        was = original.get(key, {})
        collections = ('furniture', 'objects')
        if any(not isinstance(r.get(k, []), list) for r in (was, room) for k in collections):
            continue
        old = [o for k in collections for o in was.get(k, [])]
        new = [o for k in collections for o in room.get(k, [])]
        if len(new) <= len(old) or not all(isinstance(o, dict) for o in old + new):
            continue
        existing = {identity(o) for o in old}
        taken = {identity(o) for o in new}
        if None in existing or not existing.issubset(taken):
            continue
        # Use the designer import's room-local naming scheme, reserving all
        # supplied IDs first. Never assign a source link or touch a prior ID.
        for collection in collections:
            serial = 0
            for obj in room.get(collection, []):
                if (identity(obj) is not None or not placed(obj) or 'form' in obj
                        or 'stair_provenance' in obj or obj.get('id') not in (None, '')):
                    continue
                while True:
                    serial += 1
                    name = '%s_%s_%d' % (key[1][:100], collection, serial)
                    if name not in taken:
                        break
                obj['id'] = name
                taken.add(name)
                assigned += 1
        # A generic furniture block otherwise stays a solid cuboid in 3D.
        # Only an unambiguous plain table/chair is read as its library kind.
        kept = []
        object_ids = {identity(o) for o in room.get('objects', [])}
        for piece in room.get('furniture', []):
            kind = labels.get(str(piece.get('name', '')).strip().lower())
            if (kind and identity(piece) and identity(piece) not in existing and placed(piece)
                    and identity(piece) not in object_ids and piece.get('mat', 'furn') == 'furn'
                    and set(piece) <= {'id', 'name', 'x', 'z', 'w', 'd', 'h', 'mat'}):
                room.setdefault('objects', []).append(dict(piece, kind=kind))
                converted += 1
            else:
                kept.append(piece)
        if 'furniture' in room:
            room['furniture'] = kept
        for obj in room.get('objects', []):
            if not identity(obj) or identity(obj) in existing or not placed(obj):
                continue
            if obj.get('kind') not in ('table', 'chair') or 'form' in obj or 'stair_provenance' in obj:
                continue
            if obj.get('count', 1) != 1 or obj.get('dir', 'x') not in ('x', 'z'):
                continue
            defaults = dict(y=0, count=1, dir='x', pitch=obj['d'] if obj.get('dir') == 'z' else obj['w'])
            if any(k not in obj for k in defaults):
                for field, value in defaults.items():
                    obj.setdefault(field, value)
                completed += 1
    if not (assigned or converted or completed):
        return
    meta = candidate.setdefault('meta', {})
    notes = meta.setdefault('assumptions', []) if isinstance(meta, dict) else None
    if isinstance(notes, list):
        if assigned:
            notes.append('أُعطيت %d من القطع الجديدة معرّفات ثابتة لربطها بالمجسّم.' % assigned)
        if converted:
            notes.append('حُوّلت %d من قطع الأثاث إلى طاولات أو كراسٍ حسب أسمائها بنفس الأبعاد والمواقع.' % converted)
        if completed:
            notes.append('أكملنا القيم الناقصة لعدد %d من الطاولات والكراسي الجديدة. الافتراضات للقطعة المفردة هي وضعها على الأرض دون تكرار، واتجاه العرض وتباعد بمقاس القطعة في اتجاه الصف.' % completed)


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
    detached_candidate = _carry_review_versions(before, detached_candidate)
    # A reply that leaves the plan as it was is not a new version and not a
    # success: the owner is told nothing changed (and the model's reason).
    outcome = chat_outcome(detached_candidate)
    said = '\n'.join(n['text'] for n in parsed_notes)
    # Room shapes stage 4 (2026-12-12): «اجعل جدار المجلس منحنيًا» is drawn by ACS on
    # an outside wall of the room where it fits, as for a new plan (acs_shape_apply);
    # a reply that left the plan as it was then saves the shape as its version.
    import acs_brief_check
    from acs_shape_apply import apply_shapes
    detached_candidate, _ = apply_shapes(
        detached_candidate, [r for r in acs_brief_check.extract(said) if r.get('metric') == acs_brief_check.SHAPE_METRIC],
        said, brief=before.brief, requirements=json.loads(before.requirements_json), locked=before.locked_rooms)
    # «هل الدور الأول على شارع؟»: a text that is the customer's answer and nothing more is kept, whatever the reply
    # did with it. An edit that asks for anything is not read for one, so an unchanged reply is refused as it was.
    acs_plot_rules.take_street_answer(before.model, detached_candidate, _JOB_LINE.sub('', said), before.brief)
    told = (outcome or {}).get('lines')
    requirements = json.loads(before.requirements_json)
    as_drawn = None
    try:
        reject_unchanged_chat_candidate(before.model, detached_candidate, outcome, said)
    except ChatEditProposedSize as offer:
        raise offer.answered(told)
    except ChatEditUnchanged as same:
        # «خلاص 3 تكفي» on a plan that has three: nothing to draw, and his line follows him. Where the reply says why it
        # could not do a thing he asked for beside it, he is told that.
        if (outcome or {}).get('kind') in (None, 'done', 'already_done'):
            as_drawn = acs_brief_check.settles_as_drawn(before.model, before.brief, requirements, said, told)
        from acs_residential_access import street_question
        if as_drawn is None and type(same) is ChatEditUnchanged and (street_question(before.model) or any(
                note.get('asks') for note in acs_plot_rules.fall_findings(before.model, before.brief))):
            raise ChatEditUnchanged(same.reason, same.outcome, asks=True) from None
        if as_drawn is None:
            raise
    _state_new_seating_defaults(before.model, detached_candidate)
    manifest = getattr(before, 'semantic_lock_manifest', None) or {}
    _state_new_openings_and_cores(before.model, detached_candidate, {tuple(r) for r in before.locked_rooms}, {
        (lock['selector'].get('template'), lock['selector'].get('room_id')) for lock in manifest.get('locks') or []})
    reason = (outcome or {}).get('reason') or _new_assumptions(before.model, detached_candidate)
    # A resize that took rooms past the building line or outside the building
    # (FV-2, FA-2): cut back and offered for the owner's yes («مقاس مقترح»), or
    # refused; never saved as the reply drew it. A size the reply itself offers
    # for his yes, or one he took, is seen by him: only the line bounds it here.
    offered = bool(outcome and outcome.get('kind') == 'proposed_size') or _ADOPTED in said
    fitted = footprint_proposal(before.model, detached_candidate, said, line_only=offered)
    if fitted is not None:
        building, proposal = fitted
        _tell_unmet(proposal, unmet_parts(before.model, building, said,
                                          {(proposal['template'], proposal['room_id'])}))
        raise ChatEditProposedSize(building, proposal).answered(told)
    # A room given the nearest size that fits, not the one asked: kept for the
    # owner to take («مقاس مقترح»), never saved before he does.
    if outcome and outcome.get('kind') == 'proposed_size':
        proposal = proposed_size(before.model, detached_candidate, outcome)
        if proposal is not None:
            if any(t == proposal.get('template') and r.get('id') == proposal.get('room_id')
                   for t, r, _, _ in outside_footprint(before.model, detached_candidate, said)):
                # Inside the building line but past the building's walls: said with the size.
                proposal['reason'] = ((proposal.get('reason') or '').rstrip('.') + '. '
                                      + 'يمتد هذا المقاس بالغرفة خارج حدود المبنى الحالية').lstrip('. ')
            _tell_unmet(proposal, unmet_parts(before.model, detached_candidate, said,
                                              {(proposal['template'], proposal['room_id'])}))
            raise ChatEditProposedSize(detached_candidate, proposal).answered(told)
    # The rooms the request sized that the reply skipped or did in part: said
    # first in the version's notes, with the reply's reason (FA-2).
    unmet = unmet_sizes(before.model, detached_candidate, said, reason)
    meta = detached_candidate.get('meta')
    if isinstance(meta, dict) and isinstance(meta.get('assumptions'), list):
        meta['assumptions'] = [a for a in meta['assumptions']
                               if not (isinstance(a, str) and a.startswith(CHAT_PARTIAL_LEAD))]
    # Launch QA 2026-12-02 (W-3/V-3): a request that changes what the owner asked
    # for («أضف باب تحميل خامس», «كبّر المطبخ إلى 5 × 4 م») is his newer word: the
    # rows it names follow it, so the version is not blocked against his own request.
    brief, requirements, followed = as_drawn or acs_brief_check.follow_chat_request(
        before.model, detached_candidate, before.brief, requirements, said, told)
    if followed:
        meta = detached_candidate.get('meta')
        if not isinstance(meta, dict):
            meta = detached_candidate['meta'] = {}
        said = '، '.join(_followed_words(*change) for change in followed)
        prior = meta.get('assumptions') if isinstance(meta.get('assumptions'), list) else []
        meta['assumptions'] = [CHAT_FOLLOWED_LEAD + said + '. تُراجع هذه النسخة على طلبك الجديد.'] + [
            a for a in prior if not (isinstance(a, str) and a.startswith(CHAT_FOLLOWED_LEAD))]
    if unmet:
        meta = detached_candidate.get('meta')
        if not isinstance(meta, dict):
            meta = detached_candidate['meta'] = {}
        prior = meta.get('assumptions') if isinstance(meta.get('assumptions'), list) else []
        meta['assumptions'] = [unmet] + prior
    return workspace.propose(
        detached_candidate,
        brief=brief,
        requirements=requirements,
        expected_head=expected_head,
        note='\n'.join(n['text'] for n in parsed_notes),
    )


CHAT_FOLLOWED_LEAD = 'غيّر تعديلك بالكتابة طلبك: '


def _followed_words(label, was, now):
    """One change of his request, after the lead: «العدد من «6 غرف نوم» إلى «4 غرف نوم»», «بدون مسبح», «مع مسبح»."""
    from acs_brief_check import ABSENT_ASKED
    now = str(now)
    if now == ABSENT_ASKED:
        return 'بدون ' + label
    # A thing with a usual size says it: «مع غرفة طعام — 4 × 5 م (افتراض — عدّله)».
    return 'مع ' + label + now[len('موجود'):] if now.startswith('موجود') else '%s من %s إلى %s' % (label, was, now)


def with_his_lines(notes, revision):
    """The notes as the AI is given them: with the numbered lines of his list, where an AI read his description."""
    from acs_brief_check import his_lines
    lines = his_lines(json.loads(revision.requirements_json), revision.brief)
    return [*notes[:-1], dict(notes[-1], his_lines=lines)] if lines else notes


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
    candidate = U.apply_notes(before.model, with_his_lines(parsed_notes, before), model=model)
    # Re-enter the provider-free admission seam after provider execution. This
    # intentionally re-checks expected_head so concurrent edits cannot be
    # admitted merely because provider work began against an older revision.
    return admit_bound_chat_edit_candidate(
        workspace, parsed_notes, expected_head=expected_head, candidate=candidate)


def existing_geometry_verifier(building: dict) -> dict:
    """Conservative bridge to ACS's existing validator, not code certification.

    A designed plan is always judged: what it lacks (a height, a stair) is a finding with
    its room, never a scope left NOT_VERIFIED without a word (audit, 25 Dec 2026: a lift
    without its hidden core id refused a plan in silence). Only a plan transcribed from the
    owner's file may leave a scope open, since it shows what his file shows. Physical
    traversal is separately NOT_VERIFIED even when dimensioned core objects are present.
    All existing validator findings block conceptual approval in this first pass;
    no substring-based filtering suppresses an inconvenient finding. The
    validator itself classifies what never blocks (missing lighting points, and
    unseen doors/paths on a plan transcribed from the owner's file) by code.
    """
    import acs_validate as V
    unstated, assumed, building = _unstated_openings(building)
    findings, _, notes = V.review_building(building)
    if V.transcribed(building):         # the file does not show it: a note, like a door it does not show
        unstated, assumed = [], [dict(item, severity='advisory') for item in unstated] + assumed
    notes = notes + assumed
    # A kitchen, bathroom, WC or corridor below its minimum size (acs_room_minimums.json)
    # is a note in every lived-in building, a villa as an apartment (B13); never blocking.
    from acs_residential_access import narrow_rooms, residential
    if residential(building):
        notes = notes + narrow_rooms(building)
    # A plan transcribed from the owner's file draws only the doors visible in
    # it: missing doors and paths there are disclosed notes, not errors.
    transcription = V.transcribed(building)
    # Habitable rooms with no exterior window or too narrow block until the owner
    # accepts each in the review (#7, 2026-12-01; his decisions travel with the revision).
    from acs_residential_access import accepted_rooms, room_quality
    room_blocking, room_notes = room_quality(building, accepted_rooms(), transcription)
    # A garden or a terrace walled all round, with no gate, beside a sound house.
    from acs_residential_access import as_drawn, outside_only, shut_out, two_widths
    notes = notes + room_notes + shut_out(as_drawn(building)) + outside_only(as_drawn(building)) + two_widths(building)
    floors, levels = building['floors'], building['levels']
    from acs_residential_access import issues_as_drawn, opening_collisions
    # Owner's phone 2026-12-08: a room no door reaches was titled «ملاحظة في الأبعاد أو
    # الفتحات تحتاج المراجعة», the name of every validator message. Access and opening
    # findings keep their own codes (and rooms), so the review names what is wrong.
    coded = unstated
    # Every building's access, through its doors as drawn (#10, 2026-12-01).
    access = issues_as_drawn(building)
    if transcription:
        notes += [dict(item, code='PATH_NOT_VISIBLE') for item in access]
    else:
        coded += access
    coded += opening_collisions(building, findings)
    import acs_door_junction as junction
    if not transcription and junction.enabled(building):
        coded += junction.findings(building)
    # Vertical circulation is verified between occupied storeys. An explicit roof
    # level is an unoccupied deck: it needs no stair core to be a valid concept,
    # and nothing here claims that the roof is accessible.
    storeys = [level for level in levels if level.get('kind') != 'roof']
    import acs_core_align as CA
    vertical_known, cores, unserved, stairless = True, [], {}, []
    if len(storeys) > 1:
        def tied(level):
            ids = [r.get('core_id') for r in floors[level['template']]['rooms']
                   if CA.core_kind(r) in ('stairs', 'lift')]
            return bool(ids) and all(isinstance(i, str) and i.strip() for i in ids) and len(set(ids)) == len(ids)
        # A file draws what its owner drew: a stair it does not show is not a missing stair.
        vertical_known = not transcription or all(tied(level) for level in storeys)
        if vertical_known:
            cores, basements, (unserved, stairless) = _core_breaks(building, storeys)
            notes += basements
            told = {CA.finding(row) for row in CA.mismatches(building)}
            findings = [x for x in findings if x not in told]
    issues = [{'code': 'ACS_GEOMETRY_FINDING', 'message': str(x), 'severity': 'error'}
              for x in findings] + [
        {key: item[key] for key in ('code', 'message', 'room_ref', 'asks', 'answer', 'change', 'place') if key in item} | {'severity': 'error'}
        for item in coded if not (item['code'] == 'RESIDENTIAL_ACCESS_DISCONNECTED'
                                  and item['room_ref'][1] in unserved.get(item['room_ref'][0], ()))] + room_blocking
    findings = findings + [item['message'] for item in coded]
    issues += cores
    vertical_state = ('FAIL' if cores or findings else 'PASS') if vertical_known else 'NOT_VERIFIED'
    topology = 'FAIL' if findings else 'PASS'
    if topology == 'PASS' and any(n['code'] in ('DOOR_NOT_VISIBLE', 'PATH_NOT_VISIBLE') for n in notes):
        topology = 'NOT_VERIFIED'  # a transcription with unseen doors proves no path
    return {'scopes': {'topology': topology, 'vertical_circulation': vertical_state},
        'issues': issues, 'advisories': advisory_notes(notes, transcription), 'stairless': stairless,
        'coverage': {'vertical_circulation': vertical_geometry_coverage(building, vertical_state)}}


def _unsized(opening, window):
    """[(what, its keys)]: the sizes of an opening that are missing or are no size (text, a yes, nought)."""
    rows = [('ارتفاع', ('height', 'h'), 1e-6), ('عرض', ('width', 'w'), 1e-6), ('موضع على الجدار', ('offset',), -math.inf)]
    if window and 'sill' in opening:
        rows.append(('ارتفاع عن الأرض', ('sill',), 0))
    value = lambda keys: next((opening[k] for k in keys if k in opening), None)
    return [(what, keys) for what, keys, least in rows if not (_number(value(keys)) and value(keys) >= least)]


def _example(what, opening, room, rooms, window):
    """A line he can copy for one size an opening lacks: that size, this wall and this room. A door the
    room on its other side states too takes the size written there."""
    from acs_agent_designer import DOOR_HEIGHT, WINDOW_HEIGHT, WINDOW_SILL
    from acs_residential_access import OPPOSITE, edge
    from acs_room_shape import EDGE_AR
    side, value = opening.get('edge'), lambda o, *keys: next((o[k] for k in keys if _number(o.get(k))), None)
    walled = lambda r: isinstance(r.get('rect'), list) and len(r['rect']) == 4 and all(map(_number, r['rect']))
    said = ('نافذة' if window else 'باب') + ' الجدار ' + EDGE_AR[side] if side in EDGE_AR else 'النافذة' if window else 'الباب'
    said += ' في ' + str(room['name']) if room.get('name') else ''
    twin, at, lo, hi = None, opening.get('offset'), 0, 2
    if side in EDGE_AR and walled(room):
        line, lo, hi = edge(room, side)
        # The doors the rooms across this wall state on it, but those another door of this room answers to.
        own = [lo + o['offset'] for o in room.get('doors') or [] if o is not opening and isinstance(o, dict)
               and o.get('edge') == side and _number(o.get('offset'))]
        across = [(edge(r, OPPOSITE[side])[1] + o['offset'], o, r) for r in rooms if r is not room and walled(r)
                  and abs(edge(r, OPPOSITE[side])[0] - line) < .3 for o in r.get('doors') or []
                  if isinstance(o, dict) and o.get('edge') == OPPOSITE[side] and _number(o.get('offset'))]
        across = [row for row in across if not window and lo < row[0] < hi and all(abs(row[0] - c) > .3 for c in own)
                  and (not _number(at) or abs(row[0] - lo - at) < .3)]
        twin = across[0] if len(across) == 1 else None
    size = lambda v: ('%.2f' % v).rstrip('0').rstrip('.') + ' م'
    if what == 'موضع على الجدار':
        end = {'N': 'طرفه الغربي', 'S': 'طرفه الغربي', 'E': 'طرفه الشمالي', 'W': 'طرفه الشمالي'}.get(side, 'طرف الجدار')
        text = 'منتصف %s على بعد %s من %s' % (said, size(twin[0] - lo if twin else (hi - lo) / 2), end)
    elif what == 'ارتفاع عن الأرض':
        text, twin = 'أسفل %s على ارتفاع %s عن الأرض' % (said, size(WINDOW_SILL)), None
    else:
        keys, usual = (('width', 'w'), 1.2 if window else .9) if what == 'عرض' else (
            ('height', 'h'), WINDOW_HEIGHT if window else DOOR_HEIGHT)
        there = value(twin[1], *keys) if twin else None
        text, twin = '%s %s %s' % (what, said, size(there or usual)), twin if there else None
    return '«%s»' % text + (' كما كُتب لهذا الباب في «%s»' % twin[2]['name'] if twin and twin[2].get('name') else '')


def _unstated_openings(building):
    """(findings, notes, building): one finding per room whose doors or windows lack a size, or
    state one twice, saying which wall and what to write; one note per room whose windows take the
    drawings' own sill; and the building with what they lack on the stated defaults (a door with no
    place in the middle of its wall), to check everything else by."""
    from acs_agent_designer import WINDOW_SILL, fill_opening_defaults
    from acs_room_shape import EDGE_AR
    size = lambda v: ('%.2f' % v).rstrip('0').rstrip('.') + ' م'
    out, notes, short_of = [], [], False
    for template, floor in building['floors'].items():
        for room in floor['rooms']:
            lacks, like, twice, low = {}, {}, [], []
            for kind, word in (('doors', 'باب'), ('windows', 'نافذة')):
                if not isinstance(room.get(kind), list):
                    short_of = True
                    continue
                for opening in room[kind]:
                    if not isinstance(opening, dict):
                        continue
                    where = word + (' الجدار ' + EDGE_AR[opening['edge']] if opening.get('edge') in EDGE_AR else '')
                    for what, _ in _unsized(opening, kind == 'windows'):
                        lacks.setdefault(what, []).append(where)
                        like.setdefault(what, (opening, kind == 'windows'))
                    if kind == 'windows' and 'sill' not in opening:
                        low.append(where)
                    for short, long, ar in (('w', 'width', 'عرضان'), ('h', 'height', 'ارتفاعان')):
                        a, b = opening.get(long), opening.get(short)
                        if _number(a) and _number(b) and a != b:
                            twice.append('%s له %s: %s و%s' % (where, ar, size(a), size(b)))
            said = ['بلا %s: %s.' % (what, '، '.join(dict.fromkeys(them))) for what, them in lacks.items()]
            said += (['اكتب الناقص في تعديل مكتوب، مثل %s.' % ' و'.join(
                _example(what, opening, room, floor['rooms'], window) for what, (opening, window) in like.items())]
                     if said else []) + (
                ['، '.join(twice) + '. اكتب المقاس الصحيح في تعديل مكتوب.'] if twice else [])
            short_of = short_of or bool(lacks)
            tell = lambda severity, text: {'code': 'OPENING_INCOMPLETE', 'severity': severity, 'room_ref': [template, room.get('id')],
                                           'message': '[%s/%s] %s' % (template, room.get('id'), text)}
            if room.get('walls') != 'none':             # an open zone has no wall for it to stand in
                out += [tell('error', ' '.join(said))] if said else []
                notes += [tell('advisory', 'لم يُذكر ارتفاع الحافة السفلية عن الأرض: %s. افتراض الرسم %s؛ اكتب غيره في تعديل مكتوب '
                               'إن أردت.' % ('، '.join(dict.fromkeys(low)), size(WINDOW_SILL)))] if low else []
    if short_of:
        building = copy.deepcopy(building)
        for floor in building['floors'].values():
            for room in floor['rooms']:
                for kind in ('doors', 'windows'):
                    if not isinstance(room.get(kind), list):
                        room[kind] = []
                    for opening in room[kind]:
                        for _, keys in _unsized(opening, kind == 'windows') if isinstance(opening, dict) else ():
                            for key in keys:
                                opening.pop(key, None)
                            if keys == ('offset',) and isinstance(room.get('rect'), list) and len(room['rect']) == 4:
                                opening['offset'] = room['rect'][2 if opening.get('edge') in ('N', 'S') else 3] / 2
        fill_opening_defaults(building, only=lambda template, room, opening: opening.get('h') is None
                              and opening.get('height') is None)
    return out, notes, building


def _core_breaks(building, storeys):
    """(findings, notes, said): what stops the stairs and lifts of these occupied storeys from
    being shafts, each with its room, in plain Arabic. A shaft keeps one place, and shows on every
    storey between its two ends. It need not serve them all: a car lift between the street and the
    basement ends there (a hotel was stopped for one, 24 Dec 2026). A stair joins every two
    storeys, but a basement cars enter by a ramp of its own is reached without one: that is a note.
    A stair on the top storey alone may lead to the roof.

    A missing stair is told once (26 Dec 2026: seven notes, one of them to delete the only stair).
    ``said``: {floor nobody comes to for want of the stairs told here: its rooms a note on each, to join
    it to a stair that is not there, says nothing more of}, and the storeys told to have no stair.
    Of a storey his brief rules out (acs_plan_review.ruled_out_here) no stair is asked: the brief's
    own finding stops the plan."""
    import acs_core_align as CA
    from acs_plan_review import ruled_out_here
    from acs_residential_access import as_drawn, driven_in, reviewing_approved, street_index, ways_in
    from acs_storey_names import floor_name
    if all(type(level.get('index')) is int for level in storeys):
        storeys = sorted(storeys, key=lambda level: level['index'])
    name = lambda i: floor_name(storeys[i].get('index'), building)
    street, found, cores, out, notes = street_index(storeys), CA.cores(building), {}, [], []
    for i, level in enumerate(storeys):
        for row in found:
            if row['template'] == level['template'] and row['kind'] != 'shaft':
                cores.setdefault((row['kind'], row['core']), {})[i] = row

    def tell(text, row=None):
        out.append({'code': 'VERTICAL_CORE_MISMATCH', 'severity': 'error', 'message': text}
                   | ({'room_ref': [row['template'], row['room'].get('id')]} if row else {}))
    for row in CA.mismatches(building):
        tell('عمود المصعد أو الدرج أو المنور يمرّ خلال البلاطات، فيجب أن يكون في الموضع نفسه في كل دور. ' + CA.note(row),
             {'template': row['template'], 'room': {'id': row['room_id']}})
    top, roof = len(storeys) - 1, any(level.get('kind') == 'roof' for level in building['levels'])
    ruled = ruled_out_here(building)
    kept = [i for i, level in enumerate(storeys) if not any(level is r for r in ruled)]
    stairs = [at for (kind, _), at in cores.items() if kind == 'stairs']
    called = lambda row: row['room'].get('name') or CA.CORE_AR[row['kind']]
    missing, named = [], []     # the storeys no stair joins, and the stairs a note on them names
    for i, up in zip(kept, kept[1:]):
        if any(i in at and up in at for at in stairs):
            continue
        rooms = building['floors'][storeys[i]['template']]['rooms']
        if type(storeys[i].get('index')) is int and storeys[i]['index'] < street and driven_in(rooms):
            cars = next(r for r in rooms if str(r.get('role') or '').lower() in ('parking', 'garage'))
            notes.append({'code': 'BASEMENT_WITHOUT_STAIR', 'severity': 'advisory', 'room_ref': [storeys[i]['template'], cars.get('id')],
                          'message': 'لا درج بين %s و%s، ويُدخل إلى %s من منحدر السيارات وحده. أضف درجًا إن أردت النزول إليه من داخل المبنى.'
                                     % (name(i), name(up), name(i))})
            continue
        if any(min(at) <= i and up <= max(at) for at in stairs):
            missing += [i, up]
            continue        # a stair that passes through without being drawn there: told below
        text, row = 'لا يصل درج بين %s و%s. ' % (name(i), name(up)), None
        # Of the stairs on one of the two, the one that joins nothing yet is the one to carry on.
        low, high = ([at for at in sorted(stairs, key=len) if n in at] for n in (i, up))
        if low and high:
            row = low[0][i]
            text += ('«%s» في %s و«%s» في %s ليسا درجًا واحدًا: ارسم أحدهما في موضعه نفسه في الدورين.'
                     % (called(row), name(i), called(high[0][up]), name(up)))
            named += [low[0], high[0]]
        elif low or high:
            here, there = (i, up) if low else (up, i)
            row = (low or high)[0][here]
            text += '«%s» مرسوم في %s ولا يظهر في %s: ارسمه في موضعه نفسه في %s.' % (called(row), name(here), name(there), name(there))
            named.append((low or high)[0])
        else:
            text += 'ارسم درجًا في الموضع نفسه في الدورين.'
        tell(text, row)
        if reviewing_approved() and not stairs:
            notes.append(out.pop())     # approved with lifts alone, before a stair was asked for
        else:
            missing += [i, up]
    for (kind, _), at in cores.items():
        gaps = [i for i in kept if min(at) < i < max(at) and i not in at]
        first = at[min(at)]
        if gaps:
            tell('«%s» يمرّ خلال %s ولا يظهر فيه. ارسمه في موضعه نفسه في كل دور يمرّ به.'
                 % (called(first), ' و'.join(name(i) for i in gaps)), first)
        elif len(at) == 1 and min(at) in kept and not (kind == 'stairs' and top in at and roof) \
                and not any(at is one for one in named):
            # A stair is taken out only where another already leads up from its storey, or to the top one.
            served = kind != 'stairs' or min(at) not in missing
            tell('«%s» مرسوم في %s وحده، فلا يصل إلى دور آخر. ارسمه في موضعه نفسه في الدور الذي يصل إليه%s.'
                 % (called(first), name(min(at)), '، أو احذفه' if served else ''), first)
    told = [i for i in range(len(storeys)) if i in missing or i not in kept]
    number = lambda i: storeys[i].get('index', 0)

    def cut_off(i):
        return (i in told and not any(i in at for at in cores.values()) and number(i) != street
                and not (number(i) < street and ways_in(building['floors'][storeys[i]['template']]['rooms'])))
    unserved = {level['template'] for level in storeys} - {level['template'] for i, level in enumerate(storeys) if not cut_off(i)}
    drawn = as_drawn(building)['floors'] if unserved else {}
    return out, notes, ({t: _walked_together(drawn[t]['rooms']) for t in unserved}, [number(i) for i in told if not any(i in at for at in stairs)])


def _walked_together(rooms):
    """The ids of the most rooms of a storey that its doors join to each other: they wait for its stair
    together. A room those doors do not reach stays cut off when the stair is drawn, and is told."""
    import acs_residential_access as A
    walked = [r for r in rooms if not (A.shaft(r) or A.court(r) or A.no_floor(r))]
    graph = {r['id']: {o['id'] for o in walked if o is not r and A._shared_drawn(r, o)} for r in walked}
    return max((A.reachable({rid}, set(graph), graph) for rid in graph), key=len, default=set())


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
