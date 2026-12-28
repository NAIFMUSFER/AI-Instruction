# -*- coding: utf-8 -*-
# =============================================================================
# acs_programs.py — سجل برامج أنواع المباني (المصدر الوحيد للحقيقة).
#
# البرنامج = مفردات نوع المبنى + تصنيفات فراغاته + اقتراحات اختيارية.
# البرنامج ليس محرّكاً ولا يفرض متطلّبات ولا يدّعي مطابقة أي كود.
# النواة (الهندسة/الأدوار/الفراغات/العناصر) تبقى عامّة ومستقلّة عن البرامج.
#
# النطاق الصناعي مطابق تماماً لما كان في المرحلة 1، حتى تبقى عزلة الصناعي
# كما هي في acs_validate / acs_layout / acs_compiler بلا أي تعديل عليها.
# =============================================================================
import json
import os
import re

_HERE = os.path.dirname(os.path.abspath(__file__))
_PATH = os.path.join(_HERE, "acs_programs.json")

with open(_PATH, "r", encoding="utf-8") as _f:
    REGISTRY = json.load(_f)

PROGRAMS = {p["id"]: p for p in REGISTRY["programs"]}
INDUSTRIAL = set(REGISTRY["industrial_domain"])
DEFAULT_PROGRAM = REGISTRY.get("default_program", "residential")
_DET = REGISTRY.get("detection", {})
_STRONG_W = int(_DET.get("strong_weight", 3))
_WEAK_W = int(_DET.get("weak_weight", 1))
_IND_MIN = int(_DET.get("industrial_min_score", 3))
_SURE = int(_DET.get("confident_score", 3))
QUICK = frozenset(REGISTRY.get("quick_generator", ("residential", "warehouse")))


def is_industrial(building_type):
    """هل النوع ضمن النطاق الصناعي؟ (نفس مجموعة المرحلة 1 حرفياً)"""
    return str(building_type or "").lower() in INDUSTRIAL


def program(pid):
    return PROGRAMS.get(str(pid or "").lower())


def space_categories(pid):
    """تصنيفات الفراغات المقترحة للبرنامج — تصنيف فقط، بلا قواعد."""
    p = program(pid)
    if not p:
        return []
    return list(REGISTRY.get("space_categories", {}).get(p.get("categories", ""), []))


def suggested_spaces(pid):
    """اقتراحات إرشادية. أي عنصر يُؤخذ منها يُصنَّف AI_SUGGESTED/SYSTEM_DEFAULT — لا USER_REQUESTED."""
    return list(REGISTRY.get("suggested_spaces", {}).get(str(pid or "").lower(), []))


def _found(text, kw, guard=None, start=0):
    """First index of ``kw`` in ``text`` from ``start`` that its guard allows, or -1.

    A guard drops an occurrence followed (not_followed_by) or preceded
    (not_preceded_by) by one of its strings: «قصر» in «قصر أفراح» is not a villa
    word, «جامع» in «جامعة» is not a mosque word. Plain text, no patterns, so the
    page's reading (public/app/core/building-type.mjs) does exactly the same."""
    after = tuple((guard or {}).get("not_followed_by") or ())
    before = tuple((guard or {}).get("not_preceded_by") or ())
    i = text.find(kw, start)
    while i >= 0:
        end = i + len(kw)
        if not (any(text.startswith(a, end) for a in after)
                or any(text.endswith(b, 0, i) for b in before)):
            return i
        i = text.find(kw, i + 1)
    return -1


_UNNAMED = 10 ** 6  # the position of a type no strong word names


def _score(text, pid):
    """(النقاط, أوّل موضع لكلمة مفتاحية) — الموضع يفصل التعادل لصالح الاسم الوارد أولاً."""
    p = PROGRAMS[pid]
    guards = p.get("guards") or {}
    score, first = 0, None
    for kw in p.get("strong", []):
        i = _found(text, kw, guards.get(kw))
        if i >= 0:
            score += _STRONG_W
            first = i if first is None else min(first, i)
    for kw in p.get("weak", []):
        if _found(text, kw, guards.get(kw)) >= 0:
            score += _WEAK_W
    return score, (first if first is not None else _UNNAMED)


def treated_as(pid):
    """The program the server's generators and checks use for ``pid``: a cold store
    stays a warehouse and a car workshop a factory, as they were read before."""
    p = program(pid)
    return str((p or {}).get("treated_as") or pid or "").lower()


def family(pid):
    """The family a type belongs to: «residential» for every dwelling program
    (house, villa, apartments), otherwise the program it is treated as."""
    p = program(pid)
    if p and p.get("categories") == "residential":
        return "residential"
    return treated_as(pid)


def quick_route(pid):
    """'residential' or 'warehouse' when the quick generator draws this type, else
    None (the AI designer draws it)."""
    fam = family(pid)
    return fam if fam in QUICK else None


def read_type(text, explicit=None, by_name=True):
    """The building type a brief names, with how sure the reading is.

    Returns {type, treated_as, score, runner_up, runner_up_score, confident,
    explicit}. ``type`` is the program the words name (mosque, cold_store…);
    ``treated_as`` is what detect_type returns. ``runner_up`` is the best type of
    another family, so a villa and an apartment building are never offered as
    two choices. The reading is unsure when its score is below confident_score
    (a list of rooms, or nothing at all) or a type of another family scores the
    same: the workspace then asks «هل تقصد … أم …؟» and never decides alone.
    An explicit choice (a chip, an answer, a saved revision's type) always wins.

    The same rules as before for the winner:
      • كلمة قاطعة = 3 نقاط، كلمة محتملة = 1.
      • الصناعي لا يُحسب إلا بنقاط >= 3 وتفوّق واضح على المؤشّرات السكنية
        (نفس حارس المرحلة 1: "رفوف تخزين" في بيت لا تجعله مستودعاً).
      • يفوز النوع الذي سُمّي المبنى باسمه (كلمة قاطعة) على نوع لم يُذكر إلا بغرفه:
        «استراحة … مجلس … مطبخ … حمام» استراحة لا بيت، مهما كثرت كلمات الغرف.
        وبين نوعين سُمّي كلاهما يفوز الأعلى نقاطًا، وعند التعادل الذي ورد اسمه أولاً.
      • لا يُختار نوع إلا بدليل قاطع (3 نقاط)، والافتراضي سكني.
      • القراءة واثقة حين يتقدّم الفائز على أقرب نوع من عائلة أخرى بالترتيب نفسه.
    ``by_name=False`` ranks by points alone, as before FB-38: the trial gate of closed
    types (acs_type_scopes) reads that way, so a clinic's room words still close a
    brief that also names an open building («استراحة فيها غرف كشف ومختبر وأشعة»).
    """
    if explicit and str(explicit).lower() not in ("", "auto", "none"):
        pid = str(explicit).lower()
        return {"type": pid, "treated_as": treated_as(pid), "score": None, "runner_up": None,
                "runner_up_score": 0, "confident": True, "explicit": True}
    t = (text or "").lower()
    scores = {pid: _score(t, pid) for pid in PROGRAMS}
    res_score = max(s for pid, (s, _) in scores.items() if PROGRAMS[pid].get("categories") == "residential")
    # (named, score, -position, id): a type the brief names comes before one only its rooms suggest.
    ranked = sorted(((by_name and pos < _UNNAMED, s, -pos, pid) for pid, (s, pos) in scores.items() if s > 0 and (
        PROGRAMS[pid].get("domain") != "industrial" or (s >= _IND_MIN and s > res_score))), reverse=True)
    if ranked and ranked[0][1] >= _STRONG_W:
        named, score, _, pid = ranked[0]
    else:
        pid, score = DEFAULT_PROGRAM, res_score
        named = by_name and scores[pid][1] < _UNNAMED
    other = next(((n, s, q) for n, s, _, q in ranked if family(q) != family(pid)), (False, 0, None))
    return {"type": pid, "treated_as": treated_as(pid), "score": score, "runner_up": other[2],
            "runner_up_score": other[1], "confident": score >= _SURE and other[:2] < (named, score),
            "explicit": False}


def named_type(word):
    """The program a design's own type word names, or None when nothing in the word is
    evidence of one («building», «نادي رياضي»).

    ``word`` is what a designer or an uploaded file wrote as the building's type, never a
    customer's text: beside the types' ids and strong words it is read for the ``type_labels``
    of acs_programs.json, plain words («industrial building», «مبنى صناعي») that inside a
    description would only name its surroundings. The first evidence wins, in this order:
    the id, a strong word, a label. A word written as a key that names nothing is read as words
    ("office_building", "cold-storage")."""
    raw = str(word or "").strip().lower()
    if raw in PROGRAMS:
        return raw
    for text in (raw, re.sub(r"[_-]+", " ", raw)):
        if text in PROGRAMS:
            return text
        pid = read_type(text)["type"]
        if any(word in text for word in PROGRAMS[pid].get("strong", [])):
            return pid
    words = " " + " ".join(re.findall(r"\w+", re.sub(r"[_-]+", " ", raw))) + " "
    return next((pid for pid, labels in REGISTRY["type_labels"].items() if pid in PROGRAMS
                 and any(" " + label + " " in words for label in labels)), None)


def checked_type(word):
    """The program id a design whose type is ``word`` is checked, drawn and compiled as, or
    None: named_type, and for an industrial type the readers have no list for (a cold
    store) the one it is treated as."""
    pid = named_type(word)
    if pid and PROGRAMS[pid].get("domain") == "industrial" and not is_industrial(pid):
        return treated_as(pid)
    return pid


def detect_type(text, explicit=None):
    """يكشف برنامج المبنى من الوصف. الاختيار الصريح من الواجهة يغلب الكشف دائماً.

    منطق موحّد يستخدمه الخادم والواجهة معاً (read_type، بقواعده). يُرجع البرنامج
    الذي تعامل به المولّدات النوع (treated_as): مستودع التبريد مستودع."""
    if explicit and str(explicit).lower() not in ("", "auto", "none"):
        return treated_as(explicit) if program(explicit) else str(explicit).lower()
    return read_type(text)["treated_as"]


# The signed-in form appends «نوع المشروع: …» and then the form's values to the brief
# (brief-program.mjs): the owner's own words are the text before that line.
_FORM_LINE = re.compile(r"(?ms)^[ \t]*نوع المشروع[ \t]*:.*")


def owner_words(text):
    """The brief before the form's «نوع المشروع:» line: what the owner wrote."""
    return _FORM_LINE.sub("", text or "").rstrip()


def type_question(reading):
    """«هل تقصد «مسجد» أم «قاعة مناسبات»؟» for an unsure reading, else ''."""
    if not reading or reading.get("confident"):
        return ""
    first = (program(reading["type"]) or {}).get("name_ar", reading["type"])
    if not reading.get("runner_up"):
        return "لم نعرف نوع المبنى من وصفك. هل تقصد «%s» أم نوعًا آخر؟" % first
    second = (program(reading["runner_up"]) or {}).get("name_ar", reading["runner_up"])
    return "هل تقصد «%s» أم «%s»؟" % (first, second)


_TYPE_LINE = re.compile(r"(?m)^[ \t]*نوع المبنى[ \t]*:[ \t]*(.+?)[ \t]*$")


def chosen_type(explicit, brief=""):
    """The owner's own choice of type, else None: a known type id sent with the request
    (a chip, an answer, the form), else the «نوع المبنى: …» line the page adds to the
    designer's brief for an answer (building-type.mjs forDesigner)."""
    if isinstance(explicit, str) and program(explicit.strip().lower()) is not None:
        return explicit.strip().lower()
    found = _TYPE_LINE.findall(str(brief or ""))
    if found:
        name = found[-1].strip()
        return next((pid for pid, p in PROGRAMS.items() if p.get("name_ar") == name), None)
    return None


# ── Words that name the building itself (building_words) ────────────────────
# Whole words, with an optional conjunction (و/ف), preposition (لل/ب/ل/ك), article
# and possessive suffix. One builder for the server's review (acs_residential_access)
# and the visitor page (tools/build_building_words.py writes its pattern), so the
# two read the same words the same way.
BUILDING_WORDS = REGISTRY.get("building_words", {})
OWNER = "(?:ي|ه|ها|نا|كم|هم)"


def word_stems(words, dual=False):
    """Pattern stems for plain words: a space matches any run of spaces, and a word
    ending in «ة» is also read with «ه» and, with a possessive, «ت» (عيادتي); with
    ``dual`` its dual too (عيادتين). Dual houses are several dwellings, never one."""
    out = []
    for w in words:
        w = str(w).lower().strip()
        if not w:
            continue
        fem = w.endswith("ة")
        parts = [re.escape(x) for x in (w[:-1] if fem else w).split()]
        stem = r"\s+".join(parts)
        if fem:
            stem += "(?:[ةه]|ت" + ("(?:ين|ان)|ت" if dual else "") + OWNER + ")"
        out.append(stem)
    return out


def building_word_stems(kind):
    """'house': one dwelling; 'other_use': a building of another use; 'phrases':
    the other-use names of more than one word (قصر أفراح), masked before a house
    word is looked for; 'visitor': what the visitor's device does not draw (a house,
    or another use not drawn as a warehouse)."""
    other = BUILDING_WORDS.get("other_use", {})
    if kind == "house":
        return word_stems(BUILDING_WORDS.get("house", []))
    if kind == "other_use":
        return word_stems(other, dual=True)
    if kind == "phrases":
        return word_stems([w for w in other if len(w.split()) > 1], dual=True)
    if kind == "visitor":
        return (word_stems(BUILDING_WORDS.get("house", []))
                + word_stems([w for w, pid in other.items() if not is_industrial(treated_as(pid))], dual=True))
    raise ValueError(kind)


def words_pattern(stems, word=r"\w"):
    r"""Regex source for whole words; ``word`` is the class of a letter (``\w`` here,
    ``[\p{L}\p{N}_]`` with the u flag in the page)."""
    return ("(?<!" + word + ")(?:و|ف)?(?:لل|ب|ل|ك)?(?:ال)?(?:" + "|".join(stems) + ")"
            + OWNER + "?(?!" + word + ")")


# ── The closed vocabulary (trial_closed, readiness FB-01) ─────────────────────
# The words that name a type closed during the trial, whatever words the type
# reader weighs: building_words.other_use's words for it, its program's strong
# words and trial_closed.words, whole words with their ة/ه spellings, a possessive
# and the dual (عياده، عيادتين، مستوصف، مركز صحي، مستشفي). One builder for the
# server (acs_type_scopes) and the page (tools/build_building_words.py writes the
# sources), so the two read the same words the same way. Both fold the letters of
# trial_closed.fold in the text and in the words before they match (re-review:
# «مجمع طبى», «مركز صحى»), one letter for one, so a hit's index is the text's.
_FOLD = str.maketrans((REGISTRY.get("trial_closed") or {}).get("fold") or {})


def fold(text):
    """``text`` with ى→ي, ة→ه and أ/إ/آ→ا (trial_closed.fold): the same length."""
    return str(text or "").translate(_FOLD)


def closed_words(type_id):
    """The plain words of ``type_id``'s closed vocabulary, lower case, once each."""
    trial = REGISTRY.get("trial_closed") or {}
    words = [w for w, pid in BUILDING_WORDS.get("other_use", {}).items() if pid == type_id]
    words += list((PROGRAMS.get(type_id) or {}).get("strong", []))
    words += list((trial.get("words") or {}).get(type_id, []))
    out = []
    for word in words:
        word = " ".join(str(word).lower().split())
        if word and word not in out:
            out.append(word)
    return out


def _alternatives(words):
    """Regex alternatives for plain words, folded, the longest first, once each."""
    return "|".join(sorted({fold(w) for w in words}, key=lambda w: (-len(w), w)))


def place_before():
    """Regex source over folded text (fold) for the words that make the name after them a
    place beside the building, not the building: «قرب المستشفى», «مقابل المدرسة»
    (trial_closed.not_preceded_by); "" when none is set."""
    return _just_before("not_preceded_by", r"(?:ال)?")


def _just_before(key, article=""):
    words = (REGISTRY.get("trial_closed") or {}).get(key) or ()
    before = "|".join(r"\s+".join(re.escape(p) for p in w.split()) for w in words)
    return fold(r"(?:^|\s)" + article + "(?:" + before + r")\s+$") if before else ""


def closed_beside(word=r"\w"):
    r"""{type: regex source over folded text} of the plain words that name another building beside a
    closed one («مكاتب»، «محل»: trial_closed.beside), whole words. The type reader gives them no
    weight, and with a clinic in the same words the request is asked about, never refused. Not one he
    rules out («عيادة بدون مكاتب»), nor a room of the clinic («مكتب للمدير»), nor a neighbour's («محل ورد جارنا»)."""
    trial = REGISTRY.get("trial_closed") or {}
    ruled_out = "".join("(?<!" + fold(w) + " )" for w in trial.get("ruled_out_by") or ())
    room = _alternatives(re.escape(fold(w)) for w in trial.get("beside_room_of") or ())
    near = _alternatives(re.escape(fold(w)) for w in trial.get("beside_neighbour") or ())
    after = (r"(?!\s+(?:لل|ل)?(?:" + room + ")(?!" + word + "))" if room else "") \
        + (r"(?!\s+(?:" + word + r"+\s+)?(?:لل|ل)?(?:" + near + ")(?!" + word + "))" if near else "")
    return {type_id: "(?<!" + word + ")" + ruled_out + "(?:و|ف)?(?:لل|ب|ل)?(?:ال)?(?:"
            + _alternatives(re.escape(fold(w)) for w in words) + ")(?!" + word + ")" + after
            for type_id, words in (trial.get("beside") or {}).items()}


def closed_vocabulary(word=r"\w"):
    r"""[{type, pattern, after, before, served}] for each type closed during the
    trial, as regex sources over folded text (fold): ``pattern`` finds a word of
    its vocabulary (``word`` is the class of a letter: ``\w`` here,
    ``[\p{L}\p{N}_]`` with the u flag in the page); a hit does not count when
    ``after`` matches right after it (a home or school clinic), when ``before``
    matches the text before it (a place: «قرب المستشفى», «المجاور للمستشفى»; ruled out: «بلا عيادات»), or
    when ``served`` matches the text up to its end (whom a building serves: «تخدم
    المستشفيات», «للمستشفيات», not «مبنى للعيادات»). A word of
    word_not_followed_by is no hit before one of its words («مركز صحي رياضي»)."""
    trial = REGISTRY.get("trial_closed") or {}
    after = "|".join(re.escape(w) for w in trial.get("not_followed_by") or ())
    guarded = {" ".join(str(w).lower().split()): v for w, v in (trial.get("word_not_followed_by") or {}).items()}
    verbs = _alternatives(re.escape(w) for w in trial.get("served_after") or ())
    nouns = "".join("(?<!" + re.escape(fold(w)) + r"\s)" for w in trial.get("served_not_after") or ())
    out = []
    for type_id in trial.get("types") or ():
        words = closed_words(type_id)
        stems = []
        for w in words:
            stem = word_stems([w], dual=True)[0]
            if guarded.get(w):
                stem += r"(?!\s+(?:و)?(?:ال)?(?:" + _alternatives(re.escape(x) for x in guarded[w]) + "))"
            stems.append(stem)
        plurals = [s for w, s in zip(words, word_stems(words)) if " " not in w and w.endswith("ات")]
        served = ""
        if plurals:
            joined = nouns + "(?<!" + word + ")(?:و|ف)?(?:لل|ل)"          # «للمستشفيات», not «مبنى للعيادات»
            serving = r"|(?:^|\s)(?:" + verbs + r")\s+(?:و|ف)?" if verbs else ""   # «تخدم المستشفيات»
            served = "(?:" + joined + serving + ")(?:ال)?(?:" + _alternatives(plurals) + ")" + OWNER + "?$"
        out.append({"type": type_id,
                    "pattern": "(?<!" + word + ")(?:و|ف)?(?:لل|ب|ل|ك)?ـ?(?:ال)?(?:" + _alternatives(stems) + ")"
                               + OWNER + "?(?!" + word + ")",
                    "after": fold(r"\s+(?:ال)?(?:" + after + ")") if after else "",
                    # Ruled out («بلا عيادات»، «بدون مستوصف») is not asked for, as a place is not.
                    "before": "|".join(p for p in (place_before(), _just_before("ruled_out_by")) if p),
                    "served": served})
    return out


def closed_owner(word=r"\w"):
    r"""Regex source over folded text for what owns a building, which is not its
    type: «تابع لوزارة الصحة», «التابعة للجامعة», from the word of trial_closed
    owned_by to the end of its clause; "" when none is set. ``word`` as for
    closed_vocabulary."""
    words = (REGISTRY.get("trial_closed") or {}).get("owned_by") or ()
    if not words:
        return ""
    return ("(?<!" + word + ")(?:و)?(?:ال)?(?:" + _alternatives(re.escape(w) for w in words) + r")\s+(?:لل|ل)"
            + r"[^\n.،,؛;!?؟]*")


def other_use_ids():
    """The program ids building_words names as another use (a declared meta.type)."""
    return frozenset(BUILDING_WORDS.get("other_use", {}).values())


def program_context(pid):
    """سياق نصّي مختصر يمكن تمريره للنموذج — إرشادي، وممنوع أن يُقدَّم كمتطلّب."""
    p = program(pid)
    if not p:
        return ""
    cats = space_categories(pid)
    if not cats:
        return ""
    return ("سياق نوع المبنى (%s): تصنيفات الفراغات الشائعة: %s. "
            "هذه إرشادية فقط — لا تُضِف فراغاً لم يطلبه العميل، وإن أضفت شيئاً "
            "فاذكره في added لا في requirements." % (p.get("name_ar", pid), " · ".join(cats)))
