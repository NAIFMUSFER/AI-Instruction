"""A small deterministic reader for spatial relationships the owner explicitly requests.

The same constraints guide the first design and measure the result. Never pass
free text from a model or brief back to the designer here. Room references
follow acs_brief_judge.indexed_rooms. A footprint is a connected component
of indoor room boundaries, not proof of construction or legal independence.
"""
from collections import defaultdict
from itertools import combinations
import math
import re

import acs_brief_check as brief_check
from acs_geometry_contract import INDUSTRIAL_TYPES, every_word, open_air, open_passage, wall_edges
from acs_plot_rules import wall_half


# Keep service, guest and bedroom circulation distinct. Match the head noun,
# never "المجلس" in "دورة مياه المجلس" or "المطبخ" in "ممر المطبخ".
_SPACES = {
    "majlis": ("المجلس", r"مجلس|ديوانيه", ("majlis", "guest_majlis", "men_majlis", "women_majlis")),
    "dining": ("غرفة الطعام", r"غرفه (?:ال)?(?:طعام|سفره)|مقلط|سفره", ("dining", "dining_room")),
    "kitchen": ("المطبخ", r"مطبخ(?: (?:ال)?(?:مغلق|مفتوح))?", ("kitchen",)),
    "pantry": ("المخزن", r"مخزن(?: (?:ال)?مواد (?:ال)?غذائيه)?|تموين", ("pantry",)),
    "laundry": ("غرفة الغسيل", r"غرفه (?:ال)?غسيل", ("laundry", "laundry_room")),
    "service": ("ممر الخدمة", r"ممر (?:ال)?خدمه", ("service_corridor",)),
    "reception": ("الاستقبال", r"استقبال|صاله (?:ال)?استقبال", ("reception",)),
    "waiting": ("الانتظار", r"انتظار|(?:صاله|غرفه) (?:ال)?انتظار", ("waiting",)),
    "exam": ("غرفة الكشف", r"غرفه (?:ال)?(?:كشف|فحص)", ("exam_room",)),
    "meeting": ("غرفة الاجتماعات", r"(?:غرفه|قاعه) (?:ال)?اجتماعات", ("meeting_room",)),
    "classroom": ("الفصل", r"فصل|غرفه (?:ال)?صف", ("classroom",)),
    "library": ("المكتبة", "مكتبه", ("library",)),
    "lab": ("المختبر", "مختبر|معمل", ("lab", "laboratory")),
    "workshop": ("الورشة", "ورشه", ("workshop",)),
    "living": ("الصالة", r"صاله|غرفه (?:ال)?معيشه", ("living", "living_room", "family_living")),
    "manager_office": ("مكتب المدير", r"مكتب (?:ال)?مدير(?:ه)?", ("manager_office",)),
    "librarian_office": ("مكتب أمين المكتبة", r"مكتب (?:ال)?امين(?:ه)? (?:ال)?مكتبه", ("librarian_office",)),
    "office": ("المكتب", "مكتب", ("office",)),
    "bed": ("غرفة النوم", r"غرفه (?:ال)?نوم", ("bedroom", "master_bedroom", "bed_room")),
    "bath": ("الحمام", r"حمام|دوره (?:ال)?مياه", ("bath", "bathroom", "ensuite", "toilet")),
    "dressing": ("غرفة الملابس", r"غرفه (?:ال)?ملابس", ("dressing", "dressing_room", "walk_in_closet")),
}
_NAMES = {k: v[0] for k, v in _SPACES.items()}
_ROLES = {role: k for k, (_, _, roles) in _SPACES.items() for role in every_word(roles)}
_TOILETS = every_word(("toilet",))
_NOUN = r"(?:ال)?(?:" + "|".join(v[1] for v in _SPACES.values()) + r")(?!\w)"
_NOUN_RX = re.compile(_NOUN)
_ROLE_RX = {k: re.compile(r"(?:ال)?(?:" + pattern + r")(?!\w)") for k, (_, pattern, _) in _SPACES.items()}
# The grammar is deliberately narrow. In particular, «قريب» does not imply a
# common wall, and «غرفة مستقلة» does not imply a freestanding building.
_PAIRS = {
    "door": re.compile(r"\bو?(?:ال)?باب(?:ا)?(?: (?:اخر|مباشر|داخلي|يربط)ا?){0,3} (?:بين (" + _NOUN
                       + r") و ?|من (" + _NOUN + r") (?:الي |ل|لل))(" + _NOUN + ")"),
    "wall": re.compile(r"\bو?(" + _NOUN + r") (?:ال)?ملاصق[ها]? (?:لل|ل|ب)(" + _NOUN + ")"),
    "connection": re.compile(r"\bو?(" + _NOUN + r") (?:متصل|مرتبط)[ه]? (?:ب|بـ)(" + _NOUN + ")"),
}
_PROHIBIT = (r"لا (?:اريد|نريد|ارغب(?: في)?|نرغب(?: في)?|تضع|تفتح|تضيف|يوجد|يكون|يسمح)"
             r"|ما ?(?:ا?بي|ا?بغي|نبي|نبغي|اريد|نريد)|بدون|دون|ممنوع|يمنع|عدم|ارفض|نرفض"
             r"|تجنب|امنع|احذف|استبعد|الغ|الغي|الغاء")
_RELAX = r"لا (?:احتاج|نحتاج)(?: الي)?|(?:استغني|نستغني) عن|(?:الغاء|الغ|الغي|احذف) (?:طلب|شرط|اشتراط)"
_NEG = re.compile(r"\bو?(?:لا|غير|ليس|ليست|" + _PROHIBIT + "|" + _RELAX + r")\b")
_DENY = re.compile(r"\bو?(?:" + _PROHIBIT + r")(?: (?:وضع|وجود|فتح|اضافه|عمل|انشاء))? $")
_WITHDRAW = re.compile(r"\bو?(?:" + _RELAX + r")(?: (?:وضع|وجود|فتح|اضافه|عمل|انشاء))? $")
_POST_DENY = re.compile(r" (?:ممنوع|محظور|مرفوض)\b")
_AMBIGUOUS = re.compile(r"\bو?(?:لا|غير|ليس|ليست|ما ?(?:ا?بي|ا?بغي|نبي|نبغي)) (?:ممنوع|ارفض|نرفض|يمنع|الغاء|الغي|احذف|عدم)\b")
_OPTION = re.compile(r"\b(?:اذا|لو|او|اختياري|اختياريا|ان امكن|هل|مثلا|بدلا من|قد|ربما|لا مانع|لا يشترط|غير مطلوب|غير ضروري)\b")
_RANGE = re.compile(r"\b(?:علي الاقل|علي الاكثر|اكثر من|اقل من|حوالي|حتي|من \d+ الي|بحد (?:ادني|اقصي))\b")
_MULTI = re.compile(r"\b(?:" + brief_check.COUNT + r" )?(?:(?P<two>مبني[يا]ن)|(?:عده )?(?:ال)?مبان(?:ي)?|كتل)(?: (?:صغيره|سكنيه))? "
                    r"(?:مستقل|منفصل|متباعد)(?:ه|ان|ين)\b")
_ONE = re.compile(r"\b(?:مبني واحدا?|كتله واحده|مبني موحدا?)\b")
_SLEEP = r"(?:ال)?(?:وحدات|وحدت[يا]ن?|اجنحه|جناح[يا]ن?) (?:ال)?نوم"
_UNITS = re.compile(r"\b(?:" + brief_check.COUNT + r" )?(" + _SLEEP + r") (مستقل|منفصل)(?:ه|ت?[اي]ن)\b")
_PRIVATE = r"(?:حمام(?:ا)? خاص(?:ا)?|دوره مياه خاصه)"
_PER_BED = r"(?:ل?كل (?:غرفه|وحده|جناح) (?:ال)?نوم)"
_BATH = re.compile(r"\b(?:" + _PER_BED + r"(?: لها| له| فيها| مع| ب)? ?" + _PRIVATE
                   + "|" + _PRIVATE + " " + _PER_BED + r"|(?:ال)?غرف (?:ال)?نوم لكل (?:منها|واحده) " + _PRIVATE + r")\b")
_ELIDED = re.compile(r"\b(?:لكل (?:منها|واحده|وحده|غرفه) " + _PRIVATE + "|" + _PRIVATE + r" لكل (?:وحده|غرفه))\b")
# What follows a request can take it back or say more than is measured here. A design that did what the
# whole sentence says was then refused for the half that was read («كل غرفة نوم بحمام خاص ما عدا غرفتي
# الأولاد»): such a request is not measured, and the review of the whole description looks at it.
# It takes the request back only when it says no more than that: «لا أريده». What goes on refuses another
# thing («المطبخ متصل بالصالة لا أريد جدارا بينهما»), and the request stands.
# «و» goes on to the next thing, but «واسع» and «واجهة» are words of their own.
_NO_MORE = (r"(?= و(?!اسع|اطي|اقف|اضح|احد|اجه|صل|سط|سخ|ساخ|زن|حد|رق|ردي|حيد|همي)| ?$| (?:ابدا|نهائيا|اطلاقا|بتاتا|بالمره|خلاص|الان|الحين|حاليا|لان\w*|عشان\w*|علشان\w*|بسبب"
            r"|من فضل\w*|(?:في (?:ال)?(?:تصميم|مخطط|بيت|فيلا)|بينهما?) ?$)(?:\b|$))")
_NOT_NEEDED = re.compile(r"^(?: (?!و)\w+)? (?:(?:لا|ما|مو|مب|موب|مهو|ماهو|ما هو|ليس|غير) ?(?:احتاج|نحتاج|يحتاج|يلزم|ضروري|لازم|مهم|مطلوب|شرط)\w*"
                         r"|(?:ما ?له|لا) داعي(?: (?:له|لها|لذلك))?|(?:است|نست)غني عن(?:ه|ها))" + _NO_MORE)
_NOT_WANTED = re.compile(r"^(?: (?!و)\w+)? (?:(?:لا|ما) ?(?:اريد|نريد|ا?بي|ا?بغ[اي]|نبي|نبغ[اي]|ارغب|نرغب)\w*(?: (?:به|بها|فيه|فيها))?"
                         r"|(?:ال)?غ[يو]ه|احذف\w*|شيل\w*)" + _NO_MORE)
# Joined by a passage of its own, which is not measured. «باب ... يمر منه الأكل» is still a door.
_PASSAGE = r"(?:ال)?(?:ممر|موزع|ردهه|بهو|دهليز)\w*"
_BY_PASSAGE = re.compile(r"\b(?:ب|(?:عبر|عن طريق|من خلال|بواسطه|مرورا ب|[يت]مر (?:من|في|عبر)) ?)" + _PASSAGE)
_THROUGH = re.compile(r"\bو?(?:عبر|عن طريق|من خلال|بواسطه)\b(?! (?:ال)?(?:باب|فتحه))")
_EXCEPT = re.compile(r"\bو?(?:ما ?عد[اي]|عد[اي]|الا|باستثناء|بخلاف|سوي)\b")
_SHARED_BATH = re.compile(r"(?:حمام|دور(?:ه|ات|تا|تين|تي) (?:ال)?مياه)(?:\w* \w+){0,4}?\w* (?:مشترك\w*|بينهما?)\b|\b[وف]?[يت](?:ت)?شا?ر?ت?ا?رك\w*(?: \w+){0,4} حمام")
# A room he puts outside what he calls one building: «مبنى واحد، وغرفة حارس عند البوابة».
_OUTSIDE = re.compile(r"\b[وفبل]*(?:ال)?(?:(?:غرفه|غرف|كشك|مبني|بيت|مكتب)(?: (?:صغير|خارجي|مستقل|منفصل)ه?){0,2} (?:ال|لل|ل)?"
                      r"(?:حارس|حراسه|امن|سا[يئ]ق|كهرباء|مضخات|مولد)|ملحق|ملاحق|بيت شعر"
                      r"|(?:غرفه|مجلس|ديوانيه|مطبخ|مستودع|مخزن|دوره مياه|حمام)(?: \w+){0,2} (?:ال)?(?:خارجي|منفصل|مستقل)ه?)\b")
_INSIDE = re.compile(r"\b(?:ال)?حمامات داخل (?:ال)?وحدات(?: (?:ال)?نوم)? (?:وليست|وغير|غير) مشتركه\b")


def _noun(value):
    return next(k for k, rx in _ROLE_RX.items() if rx.fullmatch(value))


def _asked_for(clauses, pattern):
    """Whether a clause names what ``pattern`` finds without ruling it out."""
    return any(not _NEG.search(clause[:match.end()]) for clause in clauses for match in pattern.finditer(clause))


_CLAUSE_END = re.compile(r"[\n،,؛;.؟!?]+|[^\S\n]+(?:لكن|بل|بدل[^\S\n]+ذلك)[^\S\n]+")


def _clauses(brief):
    """[(a clause as the patterns read it, where it stands in his own words)]."""
    low, where = brief_check.normal(brief)
    ends = [(0, 0)] + [m.span() for m in _CLAUSE_END.finditer(low)] + [(len(low), len(low))]
    return [(re.sub(r"[^\S\n]+", " ", low[a:b]).lower(), (where[a], where[b-1] + 1) if a < b else (0, 0))
            for (_, a), (b, _) in zip(ends, ends[1:])]


def said(brief, rule):
    """His own sentence behind a rule of ``extract`` or a row of ``evaluate``, on one line."""
    a, b = _clauses(brief)[rule["at"]][1]
    return " ".join(brief[a:b].split())


def extract(brief):
    """Return bounded canonical rules, without copied names, prompts or project IDs. ``at``: which
    clause of the brief each was read from (``said``)."""
    if not isinstance(brief, str) or len(brief) > 64000:
        return []
    rules = {}

    def put(key, kind, requirement, **fields):
        rules[key] = dict(key=key, kind=kind, requirement=requirement, at=index, **fields)

    clauses = [clause for clause, _ in _clauses(brief)]
    shared_bath, outside = _asked_for(clauses, _SHARED_BATH), _asked_for(clauses, _OUTSIDE)
    for index, clause in enumerate(clauses):
        if _OPTION.search(clause) or _AMBIGUOUS.search(clause):
            continue
        previous = clauses[index-1] if index else ""
        sleep_before = "sleep" in rules and bool(_UNITS.search(previous))
        negative = _NEG.search(clause)
        multi, one, units = _MULTI.search(clause), _ONE.search(clause), _UNITS.search(clause)
        after = clauses[index+1] if index + 1 < len(clauses) else ""
        for match, key in ((multi, "blocks"), (one, "blocks"), (units, "sleep"), (_BATH.search(clause) or _ELIDED.search(clause), "private")):
            if match and (_NOT_NEEDED.search(clause[match.end():]) or _NOT_WANTED.search(clause[match.end():])):
                rules.pop(key, None)
                break
        else:
            match = None
        if match:
            continue
        if negative:
            # A later explicit withdrawal can drop a requirement. Never turn
            # a withdrawal into a positive instruction for its opposite.
            for match, key in ((multi, "blocks"), (one, "blocks"), (units, "sleep"), (_BATH.search(clause), "private")):
                if match and key in rules and (_DENY.search(clause[:match.start()]) or _WITHDRAW.search(clause[:match.start()])):
                    if key != "blocks" or (rules[key]["count"] == 1) == bool(one):
                        rules.pop(key)
        elif not _RANGE.search(clause):
            if multi:
                count = 2 if multi["two"] else brief_check._count(multi["n"] or "")
                title = "افصل المبنيين بفراغ خارجي" if count == 2 else (
                    f"وزع الفراغات على {count or 'عدة'} مبان مستقلة تفصل بينها مسافات")
                put("blocks", "blocks", title, count=count)
            elif one and outside:
                rules.pop("blocks", None)
            elif one and not re.search(r"\b(?:وحدات|غرف|الضيافه|الخدمات|الاستقبال|النوم)\b.{0,48}\bفي مبني", clause):
                put("blocks", "blocks", "اجمع الفراغات في مبنى واحد", count=1)
            if units:
                number = brief_check._count(units["n"]) if units["n"] else None
                if units[2].removeprefix("ال").startswith(("وحدت", "جناح")):
                    number = 2
                separated = units[3] == "منفصل" or "مسافات" in clause
                desc = "وحدتي نوم مستقلتين" if number == 2 else (f"{number} " if number else "") + "وحدات نوم مستقلة"
                put("sleep", "sleep", "خصص " + desc + (" تفصلها مسافات" if separated else ""),
                    count=number, detached=separated)
            if sleep_before and "sleep" in rules and re.search(r"\b(?:مسافات\b.{0,48}\bبينها|بينها مسافات)\b", clause):
                rules["sleep"]["detached"] = True
                rules["sleep"]["requirement"] = rules["sleep"]["requirement"].split(" تفصلها")[0] + " تفصلها مسافات"
            if _BATH.search(clause) or (_ELIDED.search(clause) and
                                        (sleep_before or units or re.search(r"\bغرف (?:ال)?نوم\b", previous + " " + clause))):
                per_unit = bool(sleep_before or units or "وحده نوم" in clause)
                scope = "وحدة" if per_unit else "غرفة"
                if shared_bath or _EXCEPT.search(clause) or _EXCEPT.match(after.lstrip()):
                    rules.pop("private", None)
                else:
                    put("private", "private", f"خصص لكل {scope} نوم حماما خاصا لا يدخله غير شاغليها", units=per_unit)
        if "sleep" in rules and _INSIDE.search(clause) and not _NEG.search(clause.split("حمامات")[0]):
            put("private", "private", "ضع حماما خاصا داخل كل وحدة نوم دون مشاركة بين الوحدات", units=True)
        for kind, pattern in _PAIRS.items():
            for match in pattern.finditer(clause):
                before = clause[max(0, match.start()-80):match.start()]
                a, b = [_noun(w) for w in match.groups() if w]
                if a == b:
                    continue
                key = kind + "_" + "_".join(sorted((a, b)))
                # Dropping a requirement leaves the choice open. Removing
                # the door itself explicitly ("إلغاء الباب") forbids it.
                rest = clause[match.end():match.end()+200]
                if _WITHDRAW.search(before) or _NOT_NEEDED.search(rest):
                    rules.pop(key, None)
                    continue
                passage = kind != "wall" and (_BY_PASSAGE.search(rest) or kind == "connection" and _THROUGH.search(rest))
                if passage and not re.search(r"\b(?:لا|ما|بدون|بلا|دون)\b", rest[:passage.start()]):
                    continue
                deny = bool(_DENY.search(before) or _POST_DENY.match(clause, match.end()) or _NOT_WANTED.search(rest))
                if negative and negative.start() < match.start() and not deny:
                    continue
                label = {"door": "باب مباشر", "wall": "جدار مشترك", "connection": "اتصال بفتحة مرور"}[kind]
                put(key, kind, ("تجنب " if deny else "وفر ") + label + f" بين {_NAMES[a]} و{_NAMES[b]}",
                    a=a, b=b, deny=deny)
        if len(rules) >= 16:
            break
    return list(rules.values())[:16]


def wanted(requirement):
    """A rule's instruction to the designer as the thing he wants, for a sentence said to him."""
    for told, asked in (("وفر ", ""), ("تجنب ", "ألا يكون "), ("خصص لكل ", "لكل "), ("خصص ", "تخصيص "), ("ضع ", ""),
                        ("افصل المبنيين بفراغ", "مبنيان يفصل بينهما فراغ"), ("وزع ", "توزيع "), ("اجمع ", "جمع ")):
        if requirement.startswith(told):
            return (asked + requirement[len(told):]).replace("حماما خاصا", "حمام خاص")
    return requirement


def guidance(brief):
    """Positive and negative requirements in stable, finite designer vocabulary."""
    return "\n".join("- " + rule["requirement"] for rule in extract(brief))


def _family(room):
    role = room.get("role")
    if isinstance(role, str) and role in _ROLES:
        return _ROLES[role]
    name = room.get("name")
    if isinstance(name, str):
        match = _NOUN_RX.match(brief_check.plain(name[:80].strip()))
        if match:
            return _noun(match[0])


def _number(n):
    return type(n) in (int, float) and -1000000 < n < 1000000 and math.isfinite(n)


def _sides(rect):
    x, z, w, d = rect
    return {"N": (z, x, x+w), "S": (z+d, x, x+w), "E": (x+w, z, z+d), "W": (x, z, z+d)}


def _components(graph):
    groups = {}
    for start in graph:
        if start not in groups:
            stack = [start]
            while stack:
                room = stack.pop()
                if room not in groups:
                    groups[room] = start
                    stack.extend(graph[room])
    return groups


class _Plan:
    """Three separate graphs: boundary contact, traversable opening, actual door."""
    def __init__(self, model):
        self.model = model
        self.rooms = {}
        self.types = defaultdict(list)
        self.touch, self.links, self.leaves = {}, defaultdict(set), defaultdict(set)
        self.exposed = set()
        self.half, self.close = {}, []
        self.repeated = False
        self.storeys = []
        floor_count = 0
        seen, ref = set(), 0
        industrial = (model.get("meta") or {}).get("type") in INDUSTRIAL_TYPES
        if len(model["levels"]) > 256:
            raise ValueError
        for level in model["levels"]:
            template = level["template"]
            if template in seen:
                self.repeated = True
                continue
            seen.add(template)
            if level.get("kind") == "roof" and template not in model["floors"]:
                continue
            same_floor = {}
            for room in model["floors"][template]["rooms"]:
                ref += 1
                if ref > 256:
                    raise ValueError
                if open_air(room):
                    continue
                rect = room["rect"]
                if (not isinstance(rect, (tuple, list)) or len(rect) != 4 or not all(map(_number, rect))
                        or min(rect[2:]) <= 0 or room.get("bays") or room.get("chamfers")):
                    raise ValueError
                edges = wall_edges(room, industrial)
                if not edges:
                    continue
                key = "r%d" % ref
                self.rooms[key] = room
                self.half[key] = wall_half(model, room)
                family = _family(room)
                self.types[family].append(key)
                # A named office is also an office, but a generic office
                # alone cannot prove a request for a particular occupant.
                for specific in ("manager_office", "librarian_office"):
                    if family == specific:
                        self.types["office"].append(key)
                    elif family == "office" and _ROLE_RX[specific].match(
                            brief_check.plain(str(room.get("name") or "")[:80].strip())):
                        self.types[specific].append(key)
                self.touch[key] = set()
                sides = _sides(rect)
                doors = {}
                if len(room.get("doors", [])) > 48:
                    raise ValueError
                for i, door in enumerate(room.get("doors", [])):
                    wall, at, width = door["edge"], door["offset"], door["width"]
                    if wall not in edges or not _number(at) or not _number(width) or width <= 0:
                        raise ValueError
                    start = at + sides[wall][1] - width/2
                    if start < sides[wall][1] - 1e-6 or start + width > sides[wall][2] + 1e-6:
                        raise ValueError
                    doors[i] = (wall, start, start + width, not open_passage(door, industrial))
                same_floor[key] = (sides, edges, doors)
                if len(edges) < 4:
                    self.exposed.add(key)
            self._connect(same_floor)
            if same_floor:
                self.storeys.append((level.get("index"), tuple(same_floor)))
            floor_count += bool(same_floor)
        self.multi_floor = floor_count > 1
        if not self.rooms:
            raise ValueError
        self.group = _components(self.touch)
        self.unclear_gap = any(self.group[a] != self.group[b] for a, b in self.close)

    def _connect(self, floor):
        matched = defaultdict(set)
        for a, b in combinations(floor, 2):
            sa, wa, _ = floor[a]
            sb, wb, _ = floor[b]
            gap = max(max(sa["W"][0], sb["W"][0]) - min(sa["E"][0], sb["E"][0]),
                      max(sa["N"][0], sb["N"][0]) - min(sa["S"][0], sb["S"][0]))
            if gap < -.001:
                raise ValueError  # overlapping footprints cannot give reliable evidence
            if gap <= self.half[a] + self.half[b] + .001:
                self.close.append((a, b))  # centreline gap does not imply clearance
            for ea, eb in (("N", "S"), ("S", "N"), ("W", "E"), ("E", "W")):
                p, x, y = sa[ea]
                q, u, v = sb[eb]
                lo, hi = max(x, u), min(y, v)
                if abs(p-q) > .001 or hi-lo < .6-1e-6:
                    continue
                if ea not in wa and eb not in wb:
                    continue
                self.touch[a].add(b)
                self.touch[b].add(a)
                # Shared doors may be recorded on one or both sides. A window,
                # nearby door, or door partly beyond the common span cannot count.
                for key, edge in ((a, ea), (b, eb)):
                    for i, (wall, start, end, leaf) in floor[key][2].items():
                        if wall != edge or start < lo-1e-6 or end > hi+1e-6:
                            continue
                        matched[key].add(i)
                        self.links[a].add(b)
                        self.links[b].add(a)
                        if leaf:
                            self.leaves[a].add(b)
                            self.leaves[b].add(a)
        for key, (_, _, doors) in floor.items():
            if len(doors) > len(matched[key]):
                self.exposed.add(key)

    def pair(self, rule, brief):
        a, b = self.types[rule["a"]], self.types[rule["b"]]
        # Office kitchenettes are often encoded as a pantry. Only use that
        # fallback when both sides explicitly say preparation kitchen. Never
        # turn a store cupboard (or the other endpoint) into a kitchen.
        if ("kitchen" in (rule["a"], rule["b"]) and not self.types["kitchen"]
                and "pantry" not in (rule["a"], rule["b"])):
            prep = re.compile(r"(?:ال)?مطبخ (?:ال)?تحضير(?:ي)?\b")
            if prep.search(brief_check.plain(brief or "")):
                rooms = [r for r in self.types["pantry"] if prep.match(
                    brief_check.plain(str(self.rooms[r].get("name") or "")[:80].strip()))]
                if rule["a"] == "kitchen":
                    a = rooms
                else:
                    b = rooms
        # A guest dining room can coexist with family dining. Resolve only
        # when names unambiguously distinguish the two uses, before geometry.
        if {rule["a"], rule["b"]} == {"dining", "majlis"} and not rule["deny"]:
            def guest_dining(rows):
                named = {r: brief_check.plain(str(self.rooms[r].get("name") or "")) for r in rows}
                guest = [r for r in rows if re.search(r"مقلط|ضيوف|ضيافه|guest", named[r])]
                if len(guest) == 1 and all(re.search(r"عايل|عائل|family", named[r]) for r in rows if r not in guest):
                    return guest
                return rows
            if rule["a"] == "dining":
                a = guest_dining(a)
            else:
                b = guest_dining(b)
        if len(a) != 1 or len(b) != 1:
            if "service" in (rule["a"], rule["b"]) and not self.types["service"]:
                return None, "لا يظهر ممر الخدمة غرفةً في المخطط. راجع في الرسم المسار الخارجي وأبوابه.", a+b
            unsure = ["لم نجد «%s» باسم واضح في المخطط" % _NAMES[k] if not rows else "في المخطط أكثر من غرفة تصلح أن تكون «%s»" % _NAMES[k]
                      for k, rows in ((rule["a"], a), (rule["b"], b)) if len(rows) != 1]
            return None, "، و".join(unsure) + ". راجع في الرسم العلاقة التي طلبتها.", a+b
        i, j = a[0], b[0]
        graph = {"door": self.leaves, "connection": self.links, "wall": self.touch}[rule["kind"]]
        if (rule["kind"] == "connection" and "service" in (rule["a"], rule["b"])
                and self.group[i] != self.group[j] and i in self.exposed and j in self.exposed):
            from acs_service_path import connected
            if connected(self.model, [self.rooms[i], self.rooms[j]], brief):
                return not rule["deny"], "تصل عتبتا البابين إلى رصف خدمة خارجي متصل بين المبنيين.", [i, j]
        if j in self.leaves[i]:
            note = "يوجد باب على الحد المشترك."
        elif j in self.links[i]:
            note = "توجد فتحة مرور بلا ضلفة."
        elif j in self.touch[i]:
            note = "يوجد جدار مشترك دون فتحة مرور."
        else:
            note = "لا يوجد جدار مشترك بين الفراغين."
        return (j in graph[i]) != rule["deny"], note, [i, j]

    def private(self, rule):
        beds = self.types["bed"]
        unit_ids = [self.rooms[b].get("unit_id") for b in beds if self.rooms[b].get("unit_id")]
        if not beds or (rule["units"] and (self.repeated or len(set(unit_ids)) < len(unit_ids))):
            return None, "لم نستطع معرفة غرف نوم كل وحدة في المخطط. راجعها في الرسم.", beds
        missing, uncertain, evidence = [], [], []
        for bed in beds:
            possible = False
            for bath in self.types["bath"]:
                if self.group[bath] != self.group[bed] or bath in self.exposed:
                    continue
                suite = {bath}
                # An internal dressing room is allowed, a shared hall is not.
                suite.update(self.links[bath].intersection(self.types["dressing"]))
                # A closet or a linen room that opens on the suite alone is part of it: whoever
                # stands in it came through the suite.
                grown = True
                while grown:
                    inside = {r for r in set().union(*(self.links[s] for s in suite)) - suite - self.exposed - set(beds)
                              if self.links[r] <= suite | {bed}}
                    grown = bool(inside)
                    suite |= inside
                exits = set().union(*(self.links[r] for r in suite)) - suite
                if exits == {bed} and not suite.intersection(self.exposed):
                    ids = {self.rooms[r].get("unit_id") for r in suite | {bed}} - {None, ""}
                    if len(ids) <= 1 and self.rooms[bath].get("role") not in _TOILETS:
                        evidence.extend([bed, bath])
                        break
                    possible = True
                elif exits and not exits.intersection(beds):
                    possible = True  # private vestibule? no proof of exclusivity
            else:
                (uncertain if possible else missing).append(bed)

        def named(rows):
            return "، ".join("«%s»" % (str(self.rooms[r].get("name") or "").strip()[:60] or "غرفة نوم") for r in rows[:6])

        if missing:
            return False, "لا حمام يُدخل إليه من داخل الغرفة وحدها في: %s." % named(missing), missing
        if uncertain:
            return None, "تعذر إثبات أن حمام الغرفة لا يدخله غير شاغليها في: %s." % named(uncertain), uncertain
        return True, f"ثبت وصول داخلي حصري إلى حمام خاص لكل من غرف النوم وعددها {len(beds)}.", evidence

    def _one_stack(self):
        # Footprint grouping only. Stair travel and vertical circulation are
        # still reviewed separately. No inference from overlapping slabs alone.
        if not all(type(i) is int for i, _ in self.storeys):
            return False
        previous, cores = None, set()
        for i, refs in sorted(self.storeys):
            if len({self.group[r] for r in refs}) != 1:
                return False
            stairs = {tuple(self.rooms[r]["rect"]) for r in refs if self.rooms[r].get("role") in ("stair", "stairs")}
            if previous is not None and (i != previous + 1 or not cores.intersection(stairs)):
                return False
            previous, cores = i, stairs
        return True

    def check(self, rule, brief):
        kind = rule["kind"]
        if kind == "private":
            return self.private(rule)
        if kind not in ("blocks", "sleep"):
            return self.pair(rule, brief)
        if self.unclear_gap:
            return None, "المسافة بين بعض المباني لا تزيد على سمك جدرانها، فلا يتضح هل هي منفصلة. راجعها في الرسم.", []
        count = rule["count"]
        if kind == "blocks":
            groups = list(dict.fromkeys(self.group.values()))
            if count == 1 and self.multi_floor and not self.repeated and self._one_stack():
                return True, "كتلة متصلة في كل دور وبصمة الدرج متطابقة بين الأدوار المتتالية.", groups
            if self.repeated or self.multi_floor:
                return None, "المخطط من أكثر من دور، فلم نستطع عدّ المباني المنفصلة فيه. راجعها في الرسم.", groups
            ok = len(groups) == count if count else len(groups) > 1
            return ok, f"عدد المباني المنفصلة في المخطط: {len(groups)}.", groups
        beds = self.types["bed"]
        if not beds or self.repeated or self.multi_floor:
            return None, "لم نستطع عدّ وحدات النوم في أدوار المخطط. راجعها في الرسم.", beds
        if len(beds) < (count or 2):
            return False, f"غرف النوم المرسومة ({len(beds)}) أقل من الوحدات المطلوبة ({count or 2}).", beds
        if count and len(beds) > count:
            return None, "غرف النوم أكثر من الوحدات، فلا يتضح أي الغرف لكل وحدة. راجعها في الرسم.", beds
        detached = len({self.group[r] for r in beds})
        if detached == len(beds):
            return True, f"تتوزع غرف النوم على {detached} كتل منفصلة.", beds
        if not rule["detached"]:
            return None, "غرف النوم في مبنى واحد. راجع في الرسم أن لكل وحدة مدخلًا مستقلًا.", beds
        return False, f"غرف النوم المرسومة ({len(beds)}) في عدد أقل من المباني ({detached}). افصل بين الوحدات بمسافة مكشوفة.", beds


def evaluate(model, brief):
    """Verify only extracted requests. Unknown or unsupported geometry stays unverified."""
    rules = extract(brief)
    if not rules:
        return []
    result = []
    try:
        plan = _Plan(model)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError):
        plan = None
    for rule in rules:
        try:
            if not plan:
                raise ValueError
            ok, note, refs = plan.check(rule, brief)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            ok, note, refs = None, "لم نستطع قياس هذا من حدود الغرف والأبواب المرسومة. راجعه في الرسم.", []
        result.append(dict(key=rule["key"], requirement=rule["requirement"], at=rule["at"],
                           status="unverified" if ok is None else "met" if ok else "unmet",
                           message=note, rooms=refs[:12]))
    return result
