"""The owner's own numbers, read from his brief and held against the design.

Review 2026-12-01 (#1): a designer's design was reviewed against the plot and
the floor count only, and its import wrote the designer's own values as the
requirement rows («inferred», source designer:building), so the design was
compared with itself. Here every explicit number of the brief that ACS can
measure becomes a requested row, its words quoted from the brief: rooms by type
and count, room sizes and areas, setbacks, parking (#11), a pool, loading docks,
the clear height, flats per floor, and the facilities a program list names (a
tank, a prayer room ...). ``check`` holds each row against the design: lengths
within LENGTH_TOL, areas within AREA_TOL, counts exact. A difference blocks
approval and is said in plain Arabic; what the design cannot show is a note.

Read only and deterministic: no provider call, nothing here changes a model.
A number the brief states in a way this reader does not know is not read; the
rows say what was read, and nothing is guessed from the design.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
import functools
from itertools import islice
import json
import math
import re
from pathlib import Path

from acs_geometry_contract import core_room
from acs_site_features import STALL_FIX, car_stalls, stalls_against, street_sides
from acs_storey_names import floor_name
from acs_api_errors import ar_count
from acs_storey_names import below_grade, said_storeys

# Everyday Saudi words for rooms, counts and capacity (G-33, G-04): «مشب»، «مغاسل»، «مطبخ
# خارجي»، «نادي»، «سينما»، «ركن قهوة»، «منور»، «مظلة سيارات»، «مقلطين»، «15 فصلاً»، «يتسع 500
# مصلٍ». One file for both readers: public/app/core/brief-program.mjs reads it through
# tools/build_requirement_metrics.py. Its default sizes are assumptions shown as such
# («افتراض — عدّله»), never rules: nothing is checked or resized by them.
ROOM_WORDS = json.loads(Path(__file__).with_name("acs_room_words.json").read_text(encoding="utf-8"))
LIFT_SHAFT_KEY = ROOM_WORDS["lift_shaft"]["key"]

LENGTH_TOL = 0.05      # m, a stated length (owner 2026-12-01)
AREA_TOL = 0.03        # 3 % of a stated area
SOURCE_ID = "brief:text"
CONFIRMED_ID = "brief:confirmed"     # read in his words, then confirmed by him in step 1 («راجعت الوصف والأرقام»)
READ_IDS = (SOURCE_ID, CONFIRMED_ID)
READ_MARK = "brief:read"             # a row an AI's reading of the brief gave (acs_facts.rows)
DESIGNER_SOURCE = "designer:building"   # rows the import copied from the design itself (before #1)
MAX_ROWS = 80
NONE_STATED = "stated_none"

# The metrics this module reads and checks (acs_requirement_metrics.json marks
# them "checked_by": "acs_brief_check"; acs_plan_review._program skips them).
METRICS = ("stated_plot_m", "stated_plot_area_m2", "stated_room_size_m", "stated_room_count", "stated_room_area_m2",
           "stated_setback_m", "stated_parking_count", "stated_pool_size_m", "stated_dock_count",
           "stated_clear_height_m", "stated_units_per_level", "stated_space_present", "stated_entrance_side",
           "stated_shape", "stated_unsupported", "stated_capacity", "stated_other_area_m2", "stated_space_absent",
           "stated_level_max", NONE_STATED)
# A mismatch on these may be settled by the owner taking the design's value. A
# room size he stated and the design does not keep is a «مقاس مقترح» he approves
# that way, or the room is edited (owner 2026-12-01, acs_room_dimensions).
ACCEPTABLE = ("stated_room_count", "stated_room_area_m2", "stated_setback_m", "stated_dock_count",
              "stated_units_per_level", "stated_space_present", "stated_room_size_m", "stated_entrance_side",
              "stated_space_absent", "stated_level_max")

# ── text ─────────────────────────────────────────────────────────────────────
_DIGITS = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_DIGITS.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})
_DIGITS.update({ord("٫"): ".", ord("٬"): ",", ord("أ"): "ا", ord("إ"): "ا", ord("آ"): "ا", ord("ٱ"): "ا",
                ord("ة"): "ه", ord("ى"): "ي", ord("ـ"): None})
# FB-04 round 4 (F9): zero-width and direction marks (U+200B–U+200F, U+061C, U+2066–U+2069,
# U+FEFF) are dropped before reading: «مابي\ufeff مسبح» rules the pool out as «مابي مسبح» does.
# brief-program.mjs (plainMap, normal) and local-apartment.mjs (normalize) drop them too.
_DIGITS.update({ord(c): None for c in "\u200b\u200c\u200d\u200e\u200f\u061c\u2066\u2067\u2068\u2069\ufeff"})
_MARKS = re.compile("[ً-ْٰ]")


_DOUBLED = re.compile(r"(?<=نو)و+(?=م)")


def normal(text):
    """(text with ASCII digits and plain Arabic letters, original index of each character)."""
    out, where = [], []
    for i, ch in enumerate(text if isinstance(text, str) else ""):
        if _MARKS.match(ch):
            continue
        ch = ch.translate(_DIGITS)
        # A blank after eight of the same is left out: a phrase reader tries every length of a gap
        # at every place in it, so 20,000 spaces took 48 seconds (audit 25-12). No phrase needs more.
        if not ch or ch.isspace() and out[-8:] == [ch] * 8:
            continue
        out.append(ch)
        where.append(i)
    # FB-37 (D1-42): «غرف نووم», a letter typed twice in «نوم», is read as «نوم».
    # brief-program.mjs plainMap does the same.
    for m in reversed(list(_DOUBLED.finditer("".join(out)))):
        del out[m.start():m.end()], where[m.start():m.end()]
    return "".join(out), where


def plain(text):
    return normal(text)[0].lower()


NUM = r"\d+(?:\.\d+)?"
_WORDS = {"واحد": 1, "واحده": 1, "اثنان": 2, "اثنين": 2, "اثنتان": 2, "اثنتين": 2, "ثلاث": 3, "ثلاثه": 3,
          "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5, "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8,
          "ثماني": 8, "ثمانيه": 8, "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10}
_WORD = "|".join(sorted(_WORDS, key=len, reverse=True))
# «عشرين في خمسة عشر» is 20 × 15 m, «خمسطعش» as he says it; never its first word alone. brief-program.mjs (TEENS) reads the same.
_TEENS = ((r"ا?حد[اي]?", 11), (r"اثن[اي]|اثنت[اي]|ا?ثن|اطن", 12), (r"[ثت]لا?[ثت]?ه?", 13), (r"اربعه?", 14), (r"خمسه?", 15),
          (r"ست?ه?", 16), (r"سبعه?", 17), (r"[ثت]ما?ن(?:يه?)?", 18), (r"تسعه?", 19))
_TEEN = r"(?:(?:" + "|".join(w for w, _ in _TEENS) + r")(?:\s+عشره?|[تط]?عشر?))"
_TEEN_VALUES = tuple((re.compile(r"(?:" + w + r")(?:\s+عشره?|[تط]?عشر?)"), n) for w, n in _TEENS)
_TENS_SAID = r"(?:عشر|ثلاث|اربع|خمس|ست|سبع|ثمان|تسع)(?:ون|ين)"
# A count of 11 to 19 («خمسة عشر موقف» was held as 10), on one line. «دور واحد عشرة مواقف» is one storey and ten stalls,
# «لحد عشر» is «up to ten», «ثمن» a price, and «شارع خمسة عشر» a street's width. brief-program.mjs TEEN_COUNT does the same.
_TEEN_COUNT = r"(?<!شارع )(?<!عرض )(?<!عرضه )(?!(?<=و)احد)(?!(?:حد|ثلث|[ثت]ل|[ثت]من)\s)" + _TEEN.replace(r"\s+", r"[ \t]+")
# Only the two words, whose «عشر» was held as 10. «خمسطعش» was never read but of docks and stays so: «خمسطعش موقف للزوار
# و60 للسكان» is 60 stalls, and of each storey it would stand as the building's total.
_TEEN_TWO = _TEEN_COUNT.replace(r"(?:[ \t]+عشره?|[تط]?عشر?)", r"[ \t]+عشره?(?!\w)")
COUNT = r"(?P<n>\d{1,3}|" + _TEEN_TWO + "|" + _WORD + r")"
_B = r"(?<![\w.])"          # no letter, digit or decimal point before
_E = r"(?![\w])"
# «5 × 6»، «5x6 م»، and the spoken «5 في 6» (review of the intent research, 2026-12-08).
_BY = r"(?:\s*(?:م(?:تر)?\s*)?[×xX*]\s*|\s+(?:م(?:تر)?\s+)?في\s+)"
_TAIL = r"[^\s،.؛:()]*"
# Words that rule an item out, as the owner writes them, over plain() text: «بدون»,
# «بلا», «لا», «من غير», and the Saudi forms «ما أبي/أبغى/نبي/نبغى/نحتاج/نريد»,
# «مافي», «مو لازم/ضروري/مطلوب». Review 51: «ما أبي مصعد», «ما نحتاج مصعد» and «مو لازم
# مصعد» were read as asking for a lift, then required. One pattern for every reader of a
# ruled-out item (here, acs_apartment_quality.lift_ruled_out, acs_residential_manifest);
# public/app/core/brief-program.mjs NEGATION mirrors it (and local-apartment.mjs reads it there).
# FB-04 (2026-12-15): the joined forms «مابي/مابغى/مانبي/مانبغى/مايحتاج/ماودي/مابدي»,
# «ما ودي ب…»، «ما بدي»، «ما طلبت»، «ماله داعي»، «مش»، «بلاش»، «ممنوع»، «غير مطلوب»، «لا تسوي
# لي»، «لا نحتاج إلى»، «استغنينا عن»، and the words that take an item away («الغ»، «ألغينا»،
# «شيل»، «احذف») were read as asking for it: «فيلا دورين، مابي مسبح» held a pool. «لا بد من
# مصعد» and «لا مانع من مسبح» ask for it, and «ما يكون بدون مصعد» (it must not be without
# one) does too: «بدون» after «ما يكون/لا يكون» is not read as ruling it out.
# FB-04 round 2 (GM 2026-12-15): «لا تنسى المسبح»، «لا تنسون المصعد»، «لا تغفل/لا تهمل/لا تفوّت
# القبو» ask for it, the way «لا بد من» and «لا مانع من» do: «لا» before them rules nothing out.
_NOT_FORGET = r"(?:تنس|تنسي|تنسوا|تنسون|تنسين|تنساه|تنساها|تغفل|تغفلوا|تغفلون|تهمل|تهملوا|تهملون|تفوت|تفوتوا|تفوتون)"
_NOT_DOUBLE = "".join("(?<!%s )" % w for w in ("ما يكون", "لا يكون", "ما تكون", "لا تكون", "ما يصير", "لا يصير",
                                               "ما تصير", "لا تصير", "مايكون", "ماتكون", "مايصير", "ماتصير"))
NEGATION = (r"[وف]?(?:" + _NOT_DOUBLE + r"(?:بدون|بلاش|بلا|من\s+غير|من\s+دون)"
            r"|ما\s*(?:فيه|فيها|في|فيش|ا?بي|ا?بيه|ا?بيها|ا?بغ[يىا]|ا?بغاه|نبي|نبيه|نبيها|نبغ[يىا]|نبغاه|ا?بيش|نبيش|ا?بغاش|نبغاش|نريد|اريد"
            r"|نحتاج|احتاج|يحتاج|تحتاج|ودي|ودنا|بدي|بدنا|طلبت|طلبنا|يلزم)"
            r"|ما\s*(?:له|لها|فيه|فيها|في)\s+(?:داعي|لزوم)"
            r"|(?:لا|ما)\s*(?:نحتاج|احتاج|يحتاج|تحتاج)\s+الي"
            r"|لا\s+(?:تسوي|تسوون|تحط|تحطون|تضيف|تضيفون|تضف|تفترض|تفترضون|تعمل|تعملون|تبني|تبنون)(?:\s+(?:لي|لنا))?"
            r"|(?:مو|مب|مش|ماني|مانيب|مانا|ما\s*احنا)\s+(?:لازم|ضروري|مطلوب|عايز|عاوز|محتاج(?:ين)?|بحاجه)|مش|ممنوع"
            r"|غير\s+مطلوب(?:ه)?|(?:لا|ما)\s*(?:يوجد|توجد)"
            r"|الغ|الغي|الغوا|الغينا|الغاء|شيل|شيلوا|احذف|احذفوا|حذف|ازل|ازاله"
            r"|(?:استغنينا|استغنيت|نستغني|استغني)\s+عن"
            r"|لا(?![^\S\n]+(?:بد|مانع|" + _NOT_FORGET + r")(?:[^\S\n]|$))|ليس|ليست|without|no)")
# «المصعد مو لازم», «غرفة الخادمة غير مطلوبة», «المسبح ماله داعي», «القبو ممنوع», and
# «مسبح لا» at the end of its clause: the item, then the words that rule it out. «مسبح ليش
# لا» (why not) asks for it (FB-04 round 2: it was read as ruled out). FB-04 round 4 (F2):
# the item first and a word of wanting with its pronoun («المسبح ما نبيه»، «المصعد ما
# نحتاجه»، «المسبح والمصعد ما نبيهم»، «المسبح مو محتاجينه»), and «مسبح: لا يوجد» at the end
# of its clause, rule it out too.
_WHY_NOT = "".join("(?<!%s )" % w for w in ("ليش", "ليه", "لم", "لما", "لماذا", "why"))
NOT_NEEDED = (r"(?:(?:غير|مو|مب|مش|ليس|ليست)\s+(?:مطلوب|ضروري|لازم)(?:ه|ين)?"
              r"|ما\s*(?:له|لها|فيه|فيها|في)\s+(?:داعي|لزوم)|ممنوع(?:ه)?"
              r"|ما\s*(?:ا?بي|نبي|ا?بغي|ا?بغا|نبغي|نبغا|نريد|اريد|نحتاج|احتاج|ودنا|ودي|بدنا|بدي|طلبنا|طلبت)(?:ه|ها|هم|هن)"
              r"|(?:مو|مب|مش|ماني|مانا)\s+محتاج(?:ين)?(?:ه|ها|هم)"
              r"|(?:لا|ما)\s*(?:يوجد|توجد)(?=[^\S\n]*(?:[.،,؛;:!؟?\n]|$))"
              r"|" + _WHY_NOT + r"لا(?=[^\S\n]*(?:[.،,؛;:!؟?\n]|$)))")
# The one word a negation reaches past stays in its clause and on its line: «بدون قبو.
# مجلس رجال 5.75 × 5.50 م» and «بدون قبو، صالة 6 × 5» ask for the majlis and the living
# room. Before, «قبو.» and «قبو،» were read as that word, the size after them as ruled out,
# and the row was dropped without a word (final live check 2026-12-11). Every reader of a
# ruled-out item uses it (acs_residential_access, acs_apartment_quality, acs_room_dimensions);
# public/app/core/brief-program.mjs IN_CLAUSE mirrors it.
IN_CLAUSE = r"[^\s.،,؛;:!؟?]+[^\S\n]+"
# Words that begin another request (round 5, _tail). FB-04 round 6 (decision 9): one of them right
# after an item is no word a ruling-out word before that item reaches past: «المسبح ما نبيه ومع مشب»
# asks for the fire pit (here, ruled_mentions and said_state).
TAIL_NEW = r"(?:مع|ثم|نبي|نبغي|نبغا|ابي|ابغي|ابغا|نريد|اريد|نحتاج|احتاج|ودنا|ودي|بدنا|بدي)"
_GAP_ENDS = r"(?:و" + TAIL_NEW + r"|و?(?:مع|ثم|لكن|بس))[^\S\n]"
_NEGATED = re.compile(r"(?:^|\s)(?:" + NEGATION + r"|دون|غير)[^\S\n]+(?P<gap>(?!" + _GAP_ENDS + r")" + IN_CLAUSE + r"){0,1}$")
# «غيّر مقاس المطبخ إلى 4 × 3.5» (phone QA FA-2): the verb «غيّر» (change) is written
# «غير» once its shadda is dropped. It is that verb, not «other than», when the shadda is
# there, when a measure word follows it («غير مقاس/أبعاد المطبخ»), or when the size is
# said as the room's new one («غير المطبخ إلى 4 × 3.5»).
_BARE_GHAYR = re.compile(r"(?:^|\s)غير\s+(?P<what>\S+\s+)?$")


# «احذف غرفتي نوم»، «شيل حمام»: in an edit request a word that takes an item away is a step
# down of its count (follow_chat_request), not a count ruled out (_Reader ``steps``).
_REMOVAL = re.compile(r"\s?[وف]?(?:الغ|الغي|الغوا|الغينا|الغاء|شيل|شيلوا|احذف|احذفوا|حذف|ازل|ازاله)[^\S\n]")


def new_item(low, start, said):
    """D1-80: «فيلا دورين، بدون قبو ومجلس 6 × 5» rules out the basement and asks for the
    majlis 6 × 5: a sized item that starts with «و» after the word a negation reaches past
    (``said``, a _NEGATED match before ``start``) is a new item, not ruled out. «بدون
    ومجلس» (nothing between) stays ruled out. FB-04 round 6 (decision 14): a room said with «ال»
    after an item said with «ال» the negation rules out is a new item too («بدون القبو المجلس 6 × 5
    م»). brief-program.mjs (newItem) reads it alike."""
    gap = said.group("gap")
    if not gap:
        return False
    if low.startswith("و", start):
        return True
    item = gap.strip()
    return item.startswith("ال") and bool(_ROOM_NEXT.match(low, start)) and any(
        re.fullmatch(words, w) for _, _, words, _ in ABSENT_SPECS for w in (item, item[2:]))
_MEASURE_WORD = re.compile(r"(?:ال)?(?:مقاس|ابعاد|حجم|مساح)\S*\s+")
_TO_NEW = re.compile(r"\s*(?:ال[يى]|ل)\s")
# The words after an item stay in its clause: «مع مسبح، مو لازم مصعد» asks for the pool.
_NOT_NEEDED = re.compile(r"^[^\w.،,؛;!؟?\n]{0,3}(?:" + IN_CLAUSE + r"){0,1}" + NOT_NEEDED + r"(?!\w)")
_LATER = re.compile(r"^\W{0,3}(?:\S+\s+){0,2}(?:مستقبل|لاحق|اختياري|ان\s+امكن)")
# «مسطحات البناء 380 م² قبل خصم الجدران والدرج والمصعد والمناور»: what follows a word that
# takes an area apart («خصم», «طرح», «باستثناء», «عدا», «لا تشمل», «بدون احتساب», «غير
# شاملة») lists what the area leaves out, not spaces asked for. The list runs on «و», each
# item at most three words, to the end of its clause: a mark, a newline, or a word that
# starts a new request («وفيه», «ونبي», «مع», «ثم»...). public/app/core/brief-program.mjs
# deducted() mirrors it.
_DEDUCT = re.compile(r"(?:^|\s)(?:[وب]?(?:ال)?(?:خصم|طرح|استثناء)|(?:(?:في)?ما\s+)?عدا|لا\s+[تي]شمل"
                     r"|(?:ب|من\s+)?دون\s+(?:احتساب|حساب)|غير\s+شامل(?:ه|ين)?)(?=\s|$)")
_CLAUSE_END = re.compile(r"[.؛!؟:\n،,;?]")
_NEW_ASK = re.compile(r"و?(?:فيه|فيها|نبي|نبغي|ابي|ابغي|نريد|اريد|نحتاج|احتاج|يكون|يوجد|مع|ثم|كذلك|ايضا)")


@functools.lru_cache(maxsize=4)
def _deductions(low):
    """(where each clause of the text begins, where each of its deduction words ends), worked out
    once a text: a description without marks is one clause, and scanning it again from its start
    for every item in it took seconds of a long one (audit 25-12)."""
    begins = [0] + [m.end() for m in _CLAUSE_END.finditer(low)]
    return begins, [[a + m.end() for m in _DEDUCT.finditer(low[a:b])] for a, b in zip(begins, begins[1:] + [len(low)])]


def _deducted(low, start):
    """True where the item at ``start`` is in a list that follows a deduction word in its
    clause («قبل خصم الجدران والمصعد»): the brief leaves it out of an area, not asks for it."""
    begins, words = _deductions(low)
    at = bisect_right(begins, start) - 1
    clause = begins[at]
    said = [end - clause for end in words[at] if end <= start]
    if not said:
        return False
    if (re.search(r"(?:باستثناء|ما\s*عدا|عدا)\s*$", low[clause:start])
            and re.search(r"(?:ابعاد|مقاسات)[^.\n؛]{0,36}(?:محور|صاف)", low[max(0, start-100):start])):
        return False
    after = clause + said[-1]
    word = start
    while word > after and not low[word - 1].isspace():
        word -= 1
    tail = re.match(r"\S*", low[word:]).group(0)
    run = 0
    for token in low[after:word].split() + [tail]:
        if _NEW_ASK.fullmatch(token):
            return False
        run = 1 if token.startswith("و") else run + 1
        if run > 3:
            return False
    return True


def _teen(word):
    """11 to 19 when ``word`` says one of them in words, else None."""
    return next((n for said, n in _TEEN_VALUES if said.fullmatch(word)), None)


def _count(value):
    value = value.strip()
    return int(value) if value.isdigit() else _WORDS.get(value) or _teen(value)


# A side said in words, as the owner speaks it (G-55): «خمسة ونص في أربعة» is 5.5 × 4,
# «5 وربع» is 5.25. brief-program.mjs (SIDE) reads the same words.
_HALF = {"نص": 0.5, "نصف": 0.5, "ربع": 0.25}
# FB-05 (D1-06): a side may carry the decimal comma the owner types, «٥،٧٥» or «5,75» (one or two
# digits after it, no space), read as 5.75. A thousands comma («1,200») is not one.
SIDE = (r"(?:\d+(?:\.\d+|[،,]\d{1,2}(?!\d))?|(?<![\w])(?:" + _TEEN + r"|(?:" + _WORD + r")(?!\s+(?:عشر|و\s*"
        + _TENS_SAID + r"(?![\w]))))(?![\w]))(?:\s+و\s*(?:نصف|نص|ربع)(?![\w]))?")


def _side(value):
    """The metres of a side SIDE matched: «5.5»، «خمسه ونص» (5.5)، «اربعه وربع» (4.25)."""
    value = value.strip()
    teen = re.match(_TEEN + r"(?![\w])", value)
    head, _, tail = (teen.group(0), "", value[teen.end():].strip()) if teen else value.partition(" ")
    base = (float(head.replace("،", ".").replace(",", ".")) if head[:1].isdigit()
            else float(_teen(head) if teen else _WORDS[head]))
    tail = tail.strip().lstrip("و").strip()
    return base + _HALF.get(tail, 0.0)


# «12x14 ft»، «16 × 20 قدم» (G-59): a size in feet, read as feet and shown converted to metres.
FOOT_M = 0.3048
_FEET = re.compile(r"\s*(?:ft|feet|foot|قدم|اقدام)(?![\w])")


def _f(value):
    value = round(float(value), 2)
    return str(int(value)) if value == int(value) else ("%.2f" % value).rstrip("0").rstrip(".")


def _pair(a, b):
    return _f(a) + " × " + _f(b) + " م"


# ── the vocabulary of rooms ─────────────────────────────────────────────────
_DINING = r"طعام|مقلط|(?<![^\sو])(?:ال)?سفره"
# family: (roles, Arabic name words in a room's own name, label)
FAMILIES = {
    "bedroom": ({"bedroom", "master_bedroom", "guest_bedroom", "master"}, r"غرف\S*\s+(?:ال)?نوم|(?:^|\s)(?:ال)?نوم(?:\s|$)", "غرف النوم"),
    # «الديوانية» is the Gulf word for the majlis (readiness D1-41).
    "majlis": ({"majlis"}, r"مجلس|مجالس|ديواني", "المجلس"),
    # «المقلط» (the guests' dining room beside the majlis) and «السفرة» are the Saudi words.
    "dining": ({"dining"}, _DINING, "غرفة الطعام"),
    "living": ({"living", "family", "family_living", "living_room"},
               r"صال[هت](?!\s+(?:ال)?(?:طعام|سفره|رياض|العاب|سينما))|معيش", "الصالة"),
    # «المطبخ الخارجي» is a room of its own (ROOM_WORDS), not one of the kitchens.
    "kitchen": ({"kitchen"}, r"مطبخ(?!\s+(?:ال)?خارجي)|مطابخ(?!\s+(?:ال)?خارجي)", "المطبخ"),
    # «الشغالة» and «السواق» are the everyday words (readiness D1-41).
    "maid_room": ({"maid_room", "maid"}, r"خادم|شغال(?:ه|ات)|عامله", "غرفة الخادمة"),
    "driver_room": ({"driver_room", "driver"}, r"سائق|سواق", "غرفة السائق"),
    "bathroom": ({"bathroom", "toilet", "wc", "toilet_male", "toilet_female", "public_toilet",
                  "accessible_toilet", "toilet_accessible", "ensuite", "toilet_students",
                  "toilet_staff", "staff_toilet", "guest_wc", "guest_toilet"}, r"حمام|دور\S*\s+(?:ال)?مياه", "الحمامات"),
    "office": ({"office", "study"}, r"مكتب|اوفيس", "المكتب"),
    "laundry": ({"laundry"}, r"غسيل", "غرفة الغسيل"),
    "dressing": ({"dressing", "closet"}, r"ملابس|دريس(?:ي)?نج", "غرفة الملابس"),
    # Live QA 2026-12-10 (H2): the warehouse's «غرفة استراحة 5 × 4» and the villa's «غرفة
    # ضيف 4 × 4» and «مستودع 2 × 2» were read as no size at all, so a room drawn 20 cm
    # short of each passed. A generated warehouse rest room is role 'staff' named
    # «استراحة الموظفين» (_STAFF_WC_ROLES); a guest room drawn as a bedroom named «غرفة
    # الضيوف» is the guest room (in_family).
    "rest_room": ({"rest_room", "break_room", "staff_room"}, r"استراح", "غرفة الاستراحة"),
    "guest_room": ({"guest_room", "guest_bedroom"}, r"غرف\S*\s+(?:نوم\s+)?(?:ال)?ضي(?:ف|وف)", "غرفة الضيوف"),
    # FB-47: «مستودع المؤن»، «مخزن مؤن» is the pantry the brief reader (acs_brief_reader.ROLES) draws.
    "store": ({"store", "storeroom", "store_room", "storage", "storage_room", "pantry"}, r"مستودع|مخزن|تخزين", "المستودع"),
}
# The everyday rooms (ROOM_WORDS["rooms"]) and the counted kinds of other buildings
# (ROOM_WORDS["counts"]: classrooms, hotel rooms, beds, meeting rooms, shops, operating
# rooms), each with the roles a designer gives it: the role alias table the review
# counts by, on every path.
for _spec in ROOM_WORDS["rooms"] + [c for c in ROOM_WORDS["counts"] if c.get("roles")]:
    FAMILIES.setdefault(_spec.get("key") or _spec["family"], (set(_spec["roles"]), _spec["design"], _spec["family_label"]))
_UNNAMED_ROLES = {"", "room", "other", "space", "none", "unknown", "generic"}
# FE-2 (2026-12-08): the industrial room vocabulary has no WC role (acs_understand.
# SCHEMA_INDUSTRIAL), so a generated warehouse WC comes as role 'staff' named
# «دورة مياه», as a clinic's staff WC does (acs_healthcare_program). Such a room is
# one of the WCs; a 'staff' room of any other name is not a bathroom.
_STAFF_WC_ROLES = {"staff"}
_MASTER = r"ماستر|رئيسي|(?:^|\s)(?:ال)?جناح"
# Room names in a brief, most specific first: (family, pattern, master?, count)
_SIZE_NAMES = (
    ("bedroom", r"غرف\S*\s+(?:ال)?نوم\s+(?:ال)?(?:ماستر|رئيسي\S*)|(?:ال)?ماستر|(?:ال)?جناح\s+(?:ال)?رئيسي", True),
    ("bedroom", r"غرفتا\s+نوم|غرفتي\s+نوم|غرفتان\s+نوم|غرفتين\s+نوم|غرف\s+(?:ال)?نوم|غرفه\s+(?:ال)?نوم", False),
    ("maid_room", r"غرفه\s+(?:لل|ال)?(?:خادمه|شغاله|عامله)", False),
    ("driver_room", r"غرفه\s+(?:لل|ال)?(?:سائق|سواق)", False),
    # ROOM_WORDS' rooms, before the living room and kitchen their words begin like
    # («صالة رياضية»، «مطبخ خارجي»).
    ("outdoor_kitchen", r"(?:ال)?مطبخ\s+(?:ال)?خارجي", False),
    ("gym", r"(?:ال)?(?:جيم|نادي\s+(?:ال)?رياضي|صاله\s+(?:ال)?(?:رياضه|رياضيه))|غرفه\s+(?:ال)?رياضه", False),
    ("cinema", r"(?:غرفه\s+|صاله\s+)?(?:ال)?سينما", False),
    ("fire_pit", r"(?:ال)?مشب", False),
    ("basin_room", r"(?:ال)?مغاسل", False),
    ("coffee_pantry", r"(?:ركن|زاويه|غرفه)\s+(?:ال)?قهوه", False),
    ("light_well", r"(?:ال)?منور", False),
    ("carport", r"(?:ال)?مظله\s+(?:ال)?سيارات", False),
    ("majlis", r"(?:ال)?مجلس(?:\s+(?:ال)?(?:رجال|نساء|ضيوف|كبير|صغير))?|(?:ال)?ديوانيه", False),
    ("dining", r"(?:غرفه\s+|صاله\s+)?(?:ال)?(?:طعام|سفره)|(?:ال)?مقلط(?:\s+(?:ال)?(?:رجال|نساء|ضيوف))?", False),
    ("living", r"(?:ال)?صاله(?:\s+(?:ال)?(?:عائليه|معيشه))?|(?:ال)?معيشه", False),
    ("kitchen", r"(?:ال)?مطبخ", False),
    ("kitchen", r"kitchen\b", False), ("bedroom", r"bedroom\b", False), ("bathroom", r"bathroom\b", False),
    ("living", r"living\s+room\b", False), ("dining", r"dining\s+room\b", False), ("majlis", r"majlis\b", False),
    ("laundry", r"(?:غرفه\s+)?(?:ال)?غسيل", False),
    ("dressing", r"(?:غرفه\s+)?(?:ال)?(?:ملابس|دريسنج|دريسينج)", False),
    # Live QA 2026-12-10 (H2): «مكتب استقبال 6 × 5»، «مكتب مشرف 4 × 4»، «غرفة استراحة 5 × 4»،
    # «دورتا مياه كل واحدة 3 × 2»، «غرفة ضيف 4 × 4»، «مستودع 2 × 2».
    ("office", r"(?:غرفه\s+)?(?:ال)?(?:مكتب(?:ان|ين)?|مكاتب)(?:\s+(?:ال)?(?:استقبال|مشرف|مدير|اداره|اداري(?:ان|ين|ه)?|موظفين|محاسب|مبيعات))?|(?:ال)?اوفيس", False),
    ("rest_room", r"غرفه\s+(?:ال)?استراحه(?:\s+(?:ال)?(?:موظفين|عمال|سائقين))?|(?:ال)?استراحه\s+(?:ال)?(?:موظفين|عمال|سائقين)", False),
    # Study corpus 2026-12-10: «حمام عائلي 3.5 × 2.5 م»، «وحمامها 2.2 × 2 م»، «4 حمامات كل حمام
    # 2.5 × 2.5 م»; «حمام سباحة» is a pool.
    ("bathroom", r"دور(?:ه|تا|تي|تان|تين|ات)\s+(?:ال)?مياه|(?:ال)?حمام(?:ات|ه|ها)?(?!\s*(?:ال)?سباح)"
                 r"(?:\s+(?:ال)?(?:عائلي|مشترك|ضيوف|خدمه|خادمه|رئيسي|ماستر))?", False),
    ("guest_room", r"غرفه\s+(?:ال)?ضي(?:ف|وف)(?:ه)?", False),
    ("store", r"(?:غرفه\s+)?(?:ال)?(?:مستودع|مخزن)", False),
    ("pool", r"(?:ال)?مسبح|(?:ال)?حمام\s+(?:ال)?سباحه", False),
)
_DUAL = re.compile(r"^(?:ال)?(?:غرفتا|غرفتي|غرفتان|غرفتين|دورتا|دورتي|دورتان|دورتين|مكتبان|مكتبين)\s")
# A size said for several rooms named in the plural: «ثلاث غرف نوم 4 × 4»، «ثلاث دورات مياه 2 × 1.5».
_PLURAL_NAME = re.compile(r"^(?:غرف|دورات)\s|^(?:ال)?(?:حمامات|مكاتب)(?![\w])")
# «مكتب إداري من دورين 10 × 7 م» is the office block's footprint, not one room's size: a
# size said with its storeys is a building part's (the food store example).
_STOREYS = re.compile(r"(?:^|\s)(?:من|ب)\s*(?:" + _WORD + r"|\d{1,2})?\s*(?:دور|طابق)(?:ين|ان)?(?:\s|$)"
                      r"|(?:^|\s)(?:من|ب)\s*(?:" + _WORD + r"|\d{1,2})\s+(?:ادوار|طوابق)(?:\s|$)")
# «مستودع 2 × 2» is a store room only as one room of a list («، مستودع 2 × 2»، «ومخزن 2 × 2»):
# «مستودع مواد غذائية 50 × 36 م» opening a brief is the building.
# FB-47: a bulleted line («\n- مخزن مؤن … 3 × 3») is one item of a list too; a bullet opening the
# brief has no line before it and stays the building.
_LISTED = re.compile(r"[،,:؛;\n]\s*$|\n\s*[-•*]\s*$")
# The size after «غرفة نوم ماستر وثلاث غرف نوم أخرى 4 × 4» is the three bedrooms', not the
# master's: a gap that joins another room with «و» hands the size to that room (final audit
# FV-1 follow-up, 2026-12-09).
# Likewise «صالة عائلية ودرج 4.1 × 3.4 م» is the stair's size and «مطبخ وطاولة خدمة وغسيل
# 2.2 × 1.8 م» the laundry's (study corpus 2026-12-10), and «ومطبخ ومسبح 5×10» the pool's (FB-05, D1-08).
_GAP_JOINS_ROOM = (r"\s(?:مع\s+|و\s*)(?:ال)?مغاسل(?!\w)|\sو\s*(?:[^\s\d]+\s+)?(?:غرف|مجلس|مجالس|صال|مطبخ|مقلط|جناح|ماستر|مكتب|مستودع|مخزن"
                   r"|دور(?:ه|تا|تي|تان|تين|ات)\s+(?:ال)?مياه|حمام|درج|ممر|غسيل|مسبح)")
# «صالة معيشة وطعام لـ8 أشخاص 8 × 5 م»: who a room seats is no size (study corpus 2026-12-10).
_SEATS = r"ل\s*\d{1,3}\s+(?:اشخاص|شخص|افراد|فرد)(?![\w])"
# «غرفتي نوم، كل واحدة نحو 3.5 × 4 م»: the size is each of those rooms' (final audit 2026-12-11, M-1).
_EACH = r"(?:[،,]\s*(?:كل\s+(?:واحد[هة]?|منها|منهما)(?:\s+(?:منها|منهما))?|مقاس\s+كل\s+غرف[هة]|(?=ب?مقاس))|شبه\s+مفتوح\s+عل[ىي]\s+(?:منطق[هة]\s+)?الطعام\s+العائلي[هة])"
# «مسبح (استراحة صغيرة) مقاسها 10.4 × 8.3 م» is the building's size, not the pool's.
_BUILDING_SAID = re.compile(r"(?<![\w])(?:ال)?(?:استراحه|فيلا|مبني|عماره|منزل|بيت|ارض|مشروع|بناء)(?![\w])")
# «٤ غرف نوم والارض ٢٠×٣٠», «صالة وارضي ١٥ في ٢٥», «غرف نوم وابعاد ارضي ٢٠×٣٠»: the size is the land's or the
# building's, never the room's before it (visitor check 2026-12-29). «الدور الارضي» names a storey, «مجلس ارضه رخام
# ٥×٦» a floor.
_JOINED_SAID = re.compile(r"(?<![\w])(?:و(?:ال)?(?:استراحه|فيلا|مبني|عماره|منزل|بيت|ارض|مشروع|بناء)|(?:ال|و|وال)?(?:قطعه|بلك|بلوك)|والموقع"
                          r"|و?ارضنا|وارض(?:ه|ها|هم)(?=\s*$)|وارضي|(?:ال|و)*(?:ابعاد|مساحه|مقاس|مقاسات|حدود|عرض|طول)\s+ارض(?:ي|ه|ها|هم))(?![\w])")
# FB-05 (D1-06): «مجلس الرجال: 5.75 × 5.50 م» names the room before a colon and its size right after
# it («بأربع غرف نوم: مجلس 3.6 × 4» lists rooms: the size is the majlis's), and «٤ على ٥ م» says
# the size with «على» (read only when a unit in metres follows the second side).
_BY_ON = r"\s+(?:م(?:تر)?\s+)?علي\s+(?=\d+(?:[.،,]\d{1,2})?\s*(?:م|متر|مترا|امتار)(?![\w]))"
# FB-47 (owner villa test 2026-12-17): «مجلس رجال داخل الكتلة المنحنية بمقاس داخلي صافٍ يقارب 7 × 8»،
# «مطبخ رئيسي عائلي بمقاس تقريبي 6 × 7». The words that bring a size in («بمقاس داخلي صافٍ يقارب»،
# «بمساحة تقريبية»، «بأبعاد داخلية صافية لا تقل عن») say nothing of which room it is: they are one
# step of the gap, not one per letter, so the room's own words before them still fit.
_MIN_SIZE_WORDS = r"لا\s+[يت]قل\s+عن|علي\s+(?:ال)?اقل|(?:ك)?(?:ال)?حد\s+(?:ال)?ادني"
_SIZE_SAID = (r"\s*(?:(?:ب|ب?ال)?(?:مقاس|مقاسات|ابعاد|مساحه)(?:\s+(?:ال)?(?:داخلي|داخليه|صاف|صافي|صافيه|تقريبي"
              r"|تقريبيه|فعلي|فعليه))*(?:\s+(?:يقارب|تقارب|حوالي|نحو|تقريبا))?(?:\s+(?:" + _MIN_SIZE_WORDS + r"))?"
              r"|(?:" + _MIN_SIZE_WORDS + r"))(?![\w])\s*")
# A size said as a minimum («بمقاس لا يقل عن 3 × 3»، «4 × 5 على الأقل») is kept by a larger room
# (bound "min", keeps): never read as an exact size a larger room would fail.
_MIN_SIZE = re.compile(r"(?:^|\s)(?:" + _MIN_SIZE_WORDS + r")(?![\w])")
_MIN_AFTER = re.compile(r"\s*(?:م|متر|مترا|امتار)?\s*(?:" + _MIN_SIZE_WORDS + r"|كحد\s+(?:ال)?ادني)(?![\w])")
_SIZE = re.compile(_B + r"[وف]?(?P<name>" + "|".join("(?:%s)" % p for _, p, _ in _SIZE_NAMES)
                   + r"|غرفه(?=[ \t]+ب?(?:مقاس|ابعاد)))(?:\s*:(?=\s*\d))?"
                   + r"(?P<gap>(?:(?!" + _GAP_JOINS_ROOM + r")(?:" + _SIZE_SAID + r"|" + _SEATS + r"|" + _EACH + r"|[^\d\n.،؛:])){0,24}?)(?P<a>" + SIDE + r")(?:" + _BY + r"|" + _BY_ON + r")"
                   + r"(?P<b>" + SIDE + r")(?!\.?\d)")
# A count is the count of a stated size (its size row holds it) only when the size is said
# with it: «و3 غرف نوم وصالة عائلية ودرج 4.1 × 3.4 م» and «وصالتين ومطبخ … وغسيل 2.2 × 1.8 م»
# are counts of their own (study corpus 2026-12-10).
_SIZED_AFTER = re.compile(r"(?:(?!" + _GAP_JOINS_ROOM + r")[^\d\n.،؛]){0,26}" + NUM + _BY + NUM)
# «غرفة نوم غير الماستر 4 × 4» is a bedroom other than the master.
_NOT_MASTER = re.compile(r"(?:غير|عدا|سوي|بخلاف|باستثنا\S*|ليست?)\s+(?:ال)?(?:ماستر|رئيسي|جناح)")
# Counted rooms: (family, plural words, dual words); clinics are named, not a family.
_COUNTED = (
    ("bedroom", r"غرف\s+(?:ال)?نوم", r"غرفتا\s+نوم|غرفتي\s+نوم|غرفتان\s+نوم|غرفتين\s+نوم"),
    ("bathroom", r"حمامات|دورات\s+(?:ال)?مياه", r"حمامين|حمامان|دورتا\s+مياه|دورتي\s+مياه|دورتين\s+مياه"),
    ("majlis", r"مجالس", r"مجلسين|مجلسان"),
    ("kitchen", r"مطابخ", r"مطبخين|مطبخان"),
    ("living", r"صالات", r"صالتين|صالتان"),
    ("clinic", r"عيادات", r"عيادتا|عيادتي|عيادتين|عيادتان"),
)
_PLURAL = {"bedroom": "عدد غرف النوم", "bathroom": "عدد الحمامات ودورات المياه", "majlis": "عدد المجالس",
           "visitor_wc": "عدد دورات مياه الزوار", "staff_wc": "عدد دورات مياه الموظفين",
           "kitchen": "عدد المطابخ", "living": "عدد الصالات"}
# ROOM_WORDS' counted kinds: «مقلطين» (two dining rooms), «15 فصلاً»، «80 غرفة فندقية»، «170
# سريرًا»، «14 مكتبًا»، «5 غرف عمليات»، «218 محلًا». A number from 11 up takes the singular
# («فصلاً»), so each kind has its singular too; brief-program.mjs (statedRooms) reads them alike.
_MORE_COUNTED = tuple((c["family"], c["plural"], c["dual"], c["single"]) for c in ROOM_WORDS["counts"])
_PLURAL.update({c["family"]: c["label"] for c in ROOM_WORDS["counts"]})
_COUNT_WIDE = r"(?P<n>\d{1,4}|" + _WORD + r")"
# «خمسة عشر فصلاً»، «اثنا عشر مكتبا»: «عشر» is the end of a compound number, and no ten. It is not added up
# here: «في كل دور خمسة عشر محل» is a share, and would stand as the building's total.
_COMPOUND_BEFORE = re.compile(r"(?:^|\s)(?:" + _WORD + r"|[وف]?(?:احد[اي]?|حد[اي]|اثن[اي]|اثنت[اي])|\d+)\s+(?:و\s*)?$")
_QUAL_STOP = {"مع", "في", "على", "من", "الى", "منها", "بحيث", "لكل", "كل", "او", "ثم", "حول", "قرب", "بجوار"}
_STOP = {"منطقه", "غرفه", "غرف", "قاعه", "مساحه", "بمساحه", "مساحتها", "مساحته", "نحو", "حوالي", "تقريبا",
         "و", "مع", "في", "من", "على", "الى", "ذات", "مقاس", "مقاسه", "مقاسها", "بمقاس", "صغيره", "كبيره"}
_EXCLUDED_AREA = re.compile(r"ارض|مبني|المبني|مجموع|اجمالي|جدول|مساحات|كامل|الكلي")


def _tokens(text):
    return list(_words_of(plain(text)))


def _words_of(low):
    """The words of plain() text that name something, one by one."""
    for m in re.finditer(r"[^\W\d_]+", low):
        word = m.group(0)
        for prefix in ("وال", "بال", "لل", "فال", "كال", "ال", "و"):
            if word.startswith(prefix) and len(word) - len(prefix) >= 3:
                word = word[len(prefix):]
                break
        if len(word) >= 2 and word not in _STOP:
            yield word


def _token_match(want, have):
    return all(any(w == h or (min(len(w), len(h)) >= 3 and (w.startswith(h) or h.startswith(w)))
                   for h in have) for w in want)


# ── extraction ───────────────────────────────────────────────────────────────
_HEADERS = (("ارضي", 0), ("اول", 1), ("ثاني", 2), ("ثالث", 3), ("رابع", 4), ("خامس", 5))
_HEADER = re.compile(r"^\s*[-•*]?\s*(?:ال)?(?:دور|طابق)\s+(?:ال)?(ارضي|اول|ثاني|ثالث|رابع|خامس)\S*\s*:")
# The signed-in page appends «نوع المشروع: …» and the form's values to the brief (brief-program.mjs
# buildBriefProgram, residential-options.mjs): what comes before it is the owner's own words
# (acs_programs.owner_words). Live job f5637e48 (2026-12-11): the owner's «غرفة نوم ماستر
# بحمامها … وثلاثة حمامات» added up with the form's «4 حمامات ودورات مياه منها …» read 7.
_FORM_LINE = re.compile(r"(?m)^[ \t]*نوع المشروع[ \t]*:")


class _Reader:
    def __init__(self, brief, steps=False):
        self.brief = brief
        self.steps = steps
        self.text, self.where = normal(brief)
        self.low = self.text.lower()
        self.rows, self.ids = [], set()
        self.conflicts = []     # (family, level, [(start, end)]): two counts for the same rooms (unclear_items)
        self.land = []          # what _land_area read, (start, end): no room's or building's area (_areas)
        self.left_out = 0       # rows not kept once MAX_ROWS were read (D1-82: said, never silent)
        starts = [0] + [m.end() for m in re.finditer(r"\n", self.text)]
        self.lines = []
        for i, start in enumerate(starts):
            end = starts[i + 1] if i + 1 < len(starts) else len(self.text)
            header = _HEADER.match(self.text[start:end])
            level = dict(_HEADERS)[header.group(1)] if header else None
            self.lines.append((start, end, level))
        form = _FORM_LINE.search(self.low)
        self.owner_end = form.start() if form else len(self.text)

    def original(self, start, end):
        """The brief's own text of the normalised span [start, end)."""
        return self.brief[self.where[start]:self.where[end - 1] + 1] if end > start else ""

    def level_at(self, pos):
        for start, end, level in self.lines:
            if start <= pos < end or (pos == end and end == len(self.text)):
                return level
        return None

    def negated(self, start, end=None, to_new=False, later=True, sized=False):
        """Whether the item at ``start`` is ruled out; ``to_new``: a size follows it as
        its new one («إلى 4 × 3.5»), so a bare «غير» before it is the verb «غيّر».
        ``later``: an item said for later or as optional («مستقبلًا»، «إن أمكن») counts as
        ruled out (a facility reads it as reserved instead, _when). ``sized``: the item
        carries a size of its own, so a «و» that starts it after the ruled-out word begins
        a new item (new_item)."""
        before = self.low[max(0, start - 18):start]
        after = self.low[end:end + 30] if end is not None else ""
        said = _NEGATED.search(before)
        if said and sized and new_item(self.low, start, said):
            said = None
        if said and kept(self.low, start, end):
            said = None         # «ما أبي غير مسبح»، «لا يكون المسبح قريب من المجلس» (FB-04 round 2)
        if said and self.steps and _REMOVAL.match(said.group(0)):
            said = None
        verb = _BARE_GHAYR.search(before)
        if said and verb and verb.start() == said.start():
            at = max(0, start - 18) + before.index("غير", verb.start())
            if "\u0651" in self.original(at, at + 3) or to_new or _MEASURE_WORD.fullmatch(verb.group("what") or ""):
                said = None
        return bool(said) or (later and bool(_LATER.match(after))) or bool(_NOT_NEEDED.match(after)) \
            or _deducted(self.low, start)

    def through_marks(self, b):
        """``b`` moved over the marks that end the word before it («دائريّ»)."""
        while b < len(self.brief) and (_MARKS.match(self.brief[b]) or self.brief[b] == "\u0640"):
            b += 1
        return b

    def add(self, metric, start, end, label, shown, expected, marks=False, **extra):
        if len(self.rows) >= MAX_ROWS:
            self.left_out += 1
            return
        a, b = self.where[start], self.where[end - 1] + 1
        if marks:
            b = self.through_marks(b)
        evidence = self.brief[a:b]
        if not evidence.strip():
            return
        base = "brief-" + metric.replace("stated_", "").replace("_", "-")
        rid, n = base, 1
        while rid in self.ids:
            n += 1
            rid = "%s-%d" % (base, n)
        self.ids.add(rid)
        row = {"id": rid, "metric": metric, "source": "requested", "source_id": SOURCE_ID, "confirmed": True,
               "evidence": evidence, "source_span": {"start": a, "end": b}, "expected": expected,
               "label": label, "shown": shown}
        row.update({k: v for k, v in extra.items() if v is not None})
        self.rows.append(row)


def _first_sentence(text):
    # A full stop between two digits is a decimal point («7.3 × 7.3 م، دور واحد»).
    match = re.search(r"(?<!\d)\.|\.(?!\d)|[\n؟!]", text)
    return (0, match.start()) if match else (0, len(text))


# Study corpus 2026-12-10: «برج سكني 46 دور» and «عمارة 18 دور» (a count from eleven up
# takes the singular), «المبنى 14.4 × 13.4 م ودورين», «دورين عيادات ودور مكاتب» (three).
# The stated storey is the ground floor. A possible future addition is
# neither another current storey nor evidence of structural capacity.
_FUTURE_ABOVE = re.compile(_B + r"(?:دور|طابق)\s+ارضي\s+مصمم\s+(?:لتحمل|ليتحمل|يتحمل)\s+(?:اضافه\s+)?(?:دور|طابق)\s+اول\s+(?:مستقبلا?|لاحقا?)" + _E)
_LEVELS_SAID = (
    (_FUTURE_ABOVE, 1),
    (re.compile(_B + r"و?(?:من\s+)?(?:دورين|دوران|طابقين|طابقان)" + _E + r"(?!\s*(?:ال)?مياه|\s+(?:علوي|اضافي)\S*)"), 2),
    (re.compile(_B + r"و?(?:دور|طابق)\s+واحد" + _E), 1),
    # «فيلا أرضي فقط»، «دور أرضي بس» (FB-04 round 4, F5): one storey; «في الأرضي فقط» is a floor.
    (re.compile(_B + r"(?:(?:دور|طابق)\s+)?ارضي\s+(?:فقط|بس)" + _E + r"|" + _B + r"(?:دور|طابق)\s+ارضي\s+واحد" + _E), 1),
    (re.compile(_B + r"عدد\s+(?:ال)?(?:ادوار|طوابق)\s*[:：]?\s*(?P<n>\d{1,2})" + _E), None),
    (re.compile(_B + r"و?" + COUNT + r"\s+(?:ادوار|طوابق)" + _E), None),
    (re.compile(_B + r"و?(?P<n>1[1-9]|[2-9]\d)\s+(?:دور|طابق)" + _E), None),
)
# «صالة بارتفاع دورين» is a double-height room and «ممر كل ثلاث أدوار» a step, not the
# building's floors; «ودورين علويين» are floors added above others, not all of them.
_NOT_THE_FLOORS = re.compile(r"(?:ارتفاع|كل)\s*$")
# «دورين عيادات ودور مكاتب»: one more floor named for its use.
_ONE_MORE = re.compile(r"\s+[^\s،,.:؛\d]+\s+و\s*(?:دور|طابق)\s+(?!(?:ال)?(?:واحد|ارضي|اول|ثان|ثالث|رابع|خامس)|ب|ل)"
                       r"[^\s،,.:؛\d]+")
# «أرضي ودور ثانٍ»: the ground floor and a second one (indefinite, not «الدور الثاني»).
_GROUND_AND_ONE = re.compile(r"(?<!\w)(?:ال)?ارضي\s+و\s*(?:دور|طابق)\s+ثان(?:ي)?(?![\w])(?!\s*و)")


# «دورين وملحق علوي», «ثلاثة أدوار وقبو»: an annex, a roof room, a basement or a
# mezzanine may be a storey of the design too, so the brief's floor count is not
# held. Live 2026-12-07: «عمارة سكنية من ٣ أدوار إجمالًا … بدون قبو» held none,
# because «قبو» was read inside «بدون قبو». One the brief rules out (ruled_mentions:
# «بدون/بلا/لا/من غير/ما فيه قبو», «ولا ملحق», «no basement», «مابي قبو», «البدروم ماله
# داعي») is no extra storey, nor is «حمام ملحق» (an attached bathroom); and a total the
# brief states («٣ أدوار إجمالًا», «إجمالي ٣ أدوار», «٣ أدوار بما فيها القبو») is the
# count whatever it includes. The words are acs_room_words.json "storeys";
# public/app/core/brief-program.mjs (statesExtraLevel) reads them the same way, over
# the same normalised text.
_ATTACHED = re.compile(r"(?:حمام|مياه|مطبخ|غرفه)\s+$")    # «حمام ملحق»: attached, not an annex
# «ملحق أرضي»، «ملاحق أرضية»، «ملحق خارجي» (G-19): an annex on the ground beside the house,
# no storey of it; «ملحق علوي» (on the roof) is one.
_GROUND_ANNEX = re.compile(r"\s+(?:ال)?(?:ارضي|ارضيه|خارجي|خارجيه)(?![\w])")
_LEVEL_NOUN = r"(?:ادوار|طوابق|دورين|دوران|طابقين|طابقان|floors|storeys|stories|levels)"
_LEVELS_TOTAL = re.compile(
    r"(?<!\w)" + _LEVEL_NOUN + r"\s*[،,:]?\s*(?:اجمالا|اجمالي|بالاجمال|بالمجموع|في\s+المجموع|بما\s+(?:فيها|فيه|فيهم)"
    r"|شامل(?:ه|ا|ين)?|in\s+total|total|altogether|overall|including)(?!\w)"
    r"|(?<!\w)(?:اجمالي|اجمالا|مجموع|بمجموع|total\s+of|in\s+total)\s+(?:(?:عدد\s+)?(?:ال)?(?:ادوار|طوابق)\s*[:=]?\s*"
    r"(?:\d{1,2}|" + _WORD + r")|(?:\d{1,2}|" + _WORD + r")\s+" + _LEVEL_NOUN + r"|دورين|طابقين)(?!\w)")


ABOVE_KEYS = frozenset(("annex",))   # an annex or a roof room: a storey drawn above the others


def extra_level(low, above=False):
    """True when the normalised brief (``normal(...)[0].lower()``) names an extra
    storey it does not rule out (ruled_mentions: «مابي قبو»، «القبو ماله داعي» too, FB-04)
    and states no total floor count. One it leaves unclear («بدون قبو وملحق علوي») is asked
    about, not counted, until he answers (GM 2026-12-15, round 3; statesExtraLevel too)."""
    if _LEVELS_TOTAL.search(low):
        return False
    return any(_counted_extra(m, above) for m in ruled_mentions(low))


def names_storey_above(brief):
    """Do his words name an annex or a roof room beside the count, as a count read in them allows?"""
    return isinstance(brief, str) and extra_level(_Reader(brief).low, above=True)


def _counted_extra(mention, above=False):
    """``above``: only an annex or a roof room (ABOVE_KEYS), never a basement or a mezzanine."""
    return (_ABSENT_KIND[mention[0]] == "storey" and mention[3] not in ("ruled", "unclear")
            and (not above or mention[0] in ABOVE_KEYS))


_PHRASE_STOP = "،,.؛;:!?؟\n"
_PHRASE_JOINS = frozenset(("مع", "من", "في", "علي", "الي", "فوق", "تحت", "و", "او"))


def _phrase(low, start, end, before=2, after=1):
    """[from, to) of low[start:end] with up to ``before`` words before it and ``after``
    words after it in its own clause («وغرفة الشغالة بالسطح»، «دورين مع ملحق علوي»).
    brief-program.mjs (extraLevelWords) takes the same words."""
    a = start
    for _ in range(before):
        b = a
        while b > 0 and low[b - 1] in " \t":
            b -= 1
        c = b
        while c > 0 and not low[c - 1].isspace() and low[c - 1] not in _PHRASE_STOP:
            c -= 1
        if c == b or low[c:b] in _PHRASE_JOINS:
            break
        a = c
        if low[c] == "و":
            break                       # «وغرفة الشغالة بالسطح»: the item begins here
    z = end
    for _ in range(after):
        b = z
        while b < len(low) and low[b] in " \t":
            b += 1
        c = b
        while c < len(low) and not low[c].isspace() and low[c] not in _PHRASE_STOP:
            c += 1
        if c == b:
            break
        z = c
    return a, z


def extra_level_conflict(brief, rows):
    """FB-41 (live job b1a6, 15 Dec): «فيلا دورين … وغرفة الشغالة بالسطح» confirmed two
    storeys, the plan drew the roof room as a third and failed its own floor count after
    the paid calls. The plain Arabic question when the confirmed storey count in ``rows``
    is the count the brief states while it also names a storey above it it does not rule
    out (extra_level(above=True): an annex or a roof room), or None. Asked
    before any paid call; a count that takes the extra storey in, or a brief that states
    its total («٣ أدوار إجمالًا»), is no conflict."""
    if not isinstance(brief, str) or not brief.strip():
        return None
    typed = [r.get("expected") for r in rows or () if isinstance(r, dict) and r.get("metric") == "level_count"
             and r.get("confirmed") is True and r.get("template") is None and type(r.get("expected")) is int]
    if len(set(typed)) != 1:
        return None
    reader = _Reader(brief)
    low = reader.low
    if not extra_level(low, above=True):
        return None
    start, end = _first_sentence(low)
    found = _found_levels(low, low[start:end])
    if not found or len({n for _, _, n in found}) != 1:
        return None
    s, e, n = min(found)
    if typed[0] != n:
        return None
    extra = next(m for m in ruled_mentions(low) if _counted_extra(m, above=True))
    # The page (extraLevelQuestion) quotes the count without its preposition: «دورين», not «من دورين».
    count = re.sub(r"^(?:من|على|علي)\s+", "", reader.original(start + s, start + e).strip())
    words = reader.original(*_phrase(low, extra[1], extra[2])).strip()
    return ("ذكرتَ في الوصف «%s» و«%s»، وعدد الأدوار المؤكد %d. هل «%s» دور إضافي فوق الأدوار؟ "
            "إن كان كذلك فاجعل عدد الأدوار %d، وإن لم يكن فاحذفه من الوصف أو اكتب أنه لا يُبنى. "
            "لم يبدأ التصميم ولم يُحتسب أي طلب." % (count, words, n, words, n + 1))


# Review 95: «شقة على دورين», «يمتد على دورين»: the floors one dwelling spans (a duplex),
# not the building's floor count (over normal() text, so «على» reads «علي»).
# brief-program.mjs (spansWord) reads them alike.
_SPANS = re.compile(r"(?:شقه|يمتد|تمتد)\s+(?:من|علي)\s+(?:ال)?(?:دورين|دوران|طابقين|طابقان)$")


_LIST_GUARD = re.compile(r"(?:^|\s)و?(?:لا|ليس|بدون|اذا|او)(?:\s|$)|تقريب|حوالي|(?:في|علي|عن|الي)\s*$")
_LIST_SPANS = re.compile(r"(?:شقه|يمتد|تمتد)\s+(?:من|علي)\s+(?:ال)?(?:(?:دورين|طابقين)\s+)?$")
_ORDINAL_STEMS = ("اول", "ثان", "ثالث", "رابع", "خامس", "سادس", "سابع", "ثامن", "تاسع", "عاشر")
# A floor named anywhere: «الدور الثاني», or «من الثاني إلى الرابع» (education-07).
_NAMED_FLOOR = re.compile(r"(?<!\w)(?:و?(?:ال)?(?:دور|طابق)\s+|(?:من|الي|حتي)\s+)(?:ال)?(?P<o>" + "|".join(_ORDINAL_STEMS)
                          + r")(?:ي|يه)?(?![\w])")


# GM 2026-12-15 (FB-04 round 3): «فيلا أرضي وأول، بدون مسبح» read two floors on the page and none
# here. The page reads a sentence with a negation, a condition or «أو» again clause by clause
# (brief-program.mjs clauses, reachesAcross), so a «بدون» in another clause does not set the
# list aside; one that reaches across the clauses («إذا…، …»، «…، أو …») keeps the sentence whole.
_ACROSS = re.compile(r"(?:^|[\s،,])و?(?:اذا|ان|لو|او|ام|الا|سوي|عدا|ماعدا|باستثناء|بخلاف|غير)(?!\w)|ما\s+عدا"
                     r"|\b(?:if|or|unless|except)\b", re.I)
_COMMA = re.compile(r"[،,]")
_GROUND_EXCLUDED = re.compile(r"(?:ادوار|طوابق|دورين|طابقين|دوران|طابقان)\s+(?:غير|عدا|ماعدا|بخلاف|فوق)\s+"
                              r"(?:(?:ال)?(?:دور|طابق)\s+)?(?:ال)?ارضي(?!\w)")


def _clause_of(sentence, start, end):
    """(from, to) of the clause of ``sentence`` that holds [start, end): cut at a «،» or «,»
    that is no digit group («5,000») and not beside «×», or at «؛»; the whole sentence when
    something in it reaches across its clauses (brief-program.mjs clauses, reachesAcross)."""
    hard = [m.start() for m in re.finditer(r"[؛;]", sentence)]          # the page's own pieces
    a = max([i + 1 for i in hard if i < start], default=0)
    b = min([i for i in hard if i >= end], default=len(sentence))
    if _ACROSS.search(_GROUND_EXCLUDED.sub(" ", sentence[a:b])):
        return a, b
    cuts = []
    for m in _COMMA.finditer(sentence, a, b):
        i = m.start()
        before, after = sentence[max(0, i - 8):i], sentence[i + 1:i + 9]
        if (re.search(r"[0-9]$", before) and re.match(r"[0-9]", after)
                or re.search(r"[×xX*]\s*$", before) or re.match(r"\s*[×xX*]", after)):
            continue
        cuts.append(i)
    if any(start <= i < end for i in cuts):
        return a, b                     # «أرضي، وأول»: the page's clauses cut the list itself
    return (max([i + 1 for i in cuts if i < start], default=a),
            min([i + 1 for i in cuts if i >= end], default=b))


# FB-04 round 4 (F6): «أرضي وأول، الدور الثاني ما نبيه»: a floor ruled out after a list is no
# floor of it; the list ends before it (brief-program.mjs listKept).
_LIST_ITEM = re.compile(r"\s*(?:[،,+]\s*)?(?P<item>و?\s*(?:(?:ال)?(?:دور|طابق)\s+)?(?:ال)?(?:اول|ثان|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر)"
                        r"[^\s،,.:؛!؟]*)")


def _list_kept(sentence, m):
    """(stop, past): the end in ``sentence`` of the floors of the list ``m`` (_FLOOR_LIST) before
    the first one the owner rules out (None when he rules out the first), and the end of the
    words that rule it out (the list's own end when he rules out none)."""
    end = None
    for item in _LIST_ITEM.finditer(sentence, m.start(1), m.end(1)):
        ruled = said_state(sentence, item.start("item"), item.end("item"))
        if ruled:
            return (end if end is not None else None), max(ruled[1], m.end())
        end = item.end("item")
    return m.end(), m.end()


def _floor_lists(low, sentence, start=0):
    """«أرضي وأول وثانٍ» in ``sentence`` (at ``start`` of ``low``): (start, end, floors) for
    each list of floors in order from the ground, as brief-program.mjs (floorLists) reads it:
    a negation, condition or «أو» near it sets it aside only in its own clause (_clause_of),
    and a floor he rules out after it ends it (_list_kept)."""
    out = []
    # «بدون دور ثالث» names no floor of the building (FB-04 round 2, said_ruled).
    named = [_ORDINAL_STEMS.index(m.group("o")) for m in _NAMED_FLOOR.finditer(low)
             if not said_state(low, m.start(), m.end())]
    highest = max(named, default=-1)
    for m in _FLOOR_LIST.finditer(sentence):
        stop, past = _list_kept(sentence, m)
        if stop is None:
            continue
        stems = [next(o for o in _ORDINAL_STEMS if w.startswith(o)) for w in re.findall(_ORDINALS, sentence[m.start(1):stop])]
        if stems != list(_ORDINAL_STEMS[:len(stems)]):
            continue
        said = sentence[m.start():stop].rstrip("،,.:؛!؟")      # «أرضي وأول:» is said «أرضي وأول»
        a, b = _clause_of(sentence, m.start(), m.start() + len(said))
        before, after = sentence[max(a, m.start() - 25):m.start()], sentence[past:max(past, min(b, past + 25))] + " "
        if _LIST_GUARD.search(before) or _LIST_GUARD.search(after) or _LIST_SPANS.search(sentence[max(a, m.start() - 30):m.start()]):
            continue
        if 1 + len(stems) < highest + 2:      # a list below a floor named elsewhere is one dwelling's
            continue
        out.append((m.start(), m.start() + len(said), 1 + len(stems)))
    return out


def _levels(reader, stated):
    if "level_count" in stated:
        return
    start, end = _first_sentence(reader.low)
    # Only an annex or a roof room the brief names leaves its count unread (FB-41: asked
    # before any paid call). «مبنى مكاتب 4 أدوار وقبو» is four storeys and a basement (FB-05,
    # D1-39): the count is held and storeys_drawn counts the storeys without the basement,
    # as brief-program.mjs analyzeBrief reads it.
    if extra_level(reader.low, above=True):
        return
    found = _found_levels(reader.low, reader.low[start:end])
    # A short project title often precedes the lot and floor count. Only
    # consider a floor clause directly after the measured site, never a
    # later description of a wing, annex or room.
    if not found and not reader.steps:
        plot = next((r for r in reader.rows if r["metric"] == "stated_plot_m"), None)
        if not plot and {"site_width_m", "site_depth_m"} <= set(stated):
            plot = brief_plot(reader.brief)
        if plot and not plot.get("not_rectangle"):
            at = bisect_left(reader.where, plot["source_span"]["end"])
            tail = reader.low[at:]
            clause = re.match(r"\s*(?:م(?:تر)?|بالمتر)?\s*[،,؛]\s*([^،,؛.\n]{1,40})", tail)
            if clause:
                floor = clause[1].strip()
                found.extend((at + clause.start(1) + a, at + clause.start(1) + b, n)
                             for a, b, n in _found_levels(reader.low, floor)
                             if a == 0 and floor[b:].strip() in ("", "فقط"))
            # A bare ground floor in its own sentence after the plot or
            # its frontage is common for single-storey businesses. Never
            # infer it from a room on the ground or a list with upper floors.
            if not found and not re.search(r"(?<!\w)و?(?:ال)?(?:اول|ثاني|علوي|ادوار|طوابق|دورين|طابقين|ملحق|قبو)(?!\w)|\+", tail):
                ground = re.match(
                    r"\s*(?:م(?:تر)?|بالمتر)?\s*(?:(?:[،,.؛]\s*و?|و)ب?(?:ال)?شارع\s+[^.،,؛\n]{1,45})?"
                    r"[.،,؛\n]\s*((?:دور|طابق)\s+ارضي)(?=\s*(?:[.،,؛\n]|$)|\s+(?:بارتفاع|بواجهه)(?!\w))", tail)
                if ground:
                    found.append((at + ground.start(1), at + ground.end(1), 1))
    # The villa question is appended after the entire description. Other
    # sentences can describe a guest wing rather than the building.
    if not reader.steps and reader.brief.count("أدوار الفيلا:") == 1:
        answer = re.search(r"^ادوار الفيلا: (دور واحد|دوران|[1-9][0-9]{0,3} (?:ادوار|دور))\.$", reader.low, re.M)
        if answer:
            found.extend((answer.start(1) - start + a, answer.start(1) - start + b, n)
                         for a, b, n in _found_levels(reader.low, answer[1]))
    if found and len({n for _, _, n in found}) == 1:
        s, e, n = min(found)
        reader.add("level_count", start + s, start + e, "عدد الأدوار", str(n), n)


def _found_levels(low, sentence):
    """(start, end, floors) of each floor count ``sentence`` (of the brief ``low``) states."""
    found = _floor_lists(low, sentence, 0)
    listed = [(s, e) for s, e, _ in found]
    for m in _GROUND_AND_ONE.finditer(sentence):
        if not any(s <= m.start() < e for s, e in listed):
            found.append((m.start(), m.end(), 2))
    for pattern, value in _LEVELS_SAID:
        for m in pattern.finditer(sentence):
            if pattern is _FUTURE_ABOVE:
                denied = _NEGATED.search(sentence[max(0, m.start() - 18):m.start()])
                if (denied and not kept(sentence, m.start(), m.end())) or _NOT_NEEDED.match(sentence[m.end():m.end() + 30]):
                    continue
            if _SPANS.search(sentence[max(0, m.start() - 30):m.end()]) or _NOT_THE_FLOORS.search(sentence[max(0, m.start() - 12):m.start()]):
                continue
            if any(s <= m.start() < e for s, e, _ in found):
                continue
            n = value if value is not None else _count(m.group("n"))
            more = _ONE_MORE.match(sentence, m.end())
            # «أرضي و7 أدوار»، «3 أدوار غير الأرضي»: the ground floor and the floors above it.
            ground = re.search(r"(?<!\w)و?(?:ال)?ارضي\s*" + ("" if m.group(0).startswith("و") else r"(?:\+|زائد|و)\s*") + "$",
                               sentence[:m.start()])
            above = re.match(r"\s+(?:غير|عدا|ماعدا|بخلاف|فوق)\s+" + _STOREY + r"ارضي(?![\w])", sentence[m.end():])
            if n and (ground or above):
                found.append((ground.start() if ground else m.start(), m.end() + (above.end() if above else 0), n + 1))
            elif n and more:
                found.append((m.start(), more.end(), n + 1))
            elif n:
                found.append((m.start(), m.end(), n))
    lone = re.search(_B + r"(?:دور|طابق)\s+ارضي" + _E, sentence)
    if lone and not found and not re.search(r"اول|ثاني|علوي|ادوار|طوابق|ملحق|\+", sentence):
        found.append((lone.start(), lone.end(), 1))
    # The brief's opening names the building («برج سكني 46 دور … وفيلا معلقة من 3 أدوار»):
    # a count said there is the building's, whatever a part of it spans further on.
    lead_end = re.search(r"[،,:؛]|$", sentence).start()
    lead = [f for f in found if f[0] < lead_end]
    return lead if lead and len({n for _, _, n in lead}) == 1 else found


# «على أرضين مدموجة مقاسها 20 × 42 م»: two plots joined are read as the one they make.
_PLOT_WORD = r"[وب]?(?:ال)?(?:ارض(?:ين|ان)?|قطعه\s+(?:ال)?ارض|قطعتين|قطعتي\s+(?:ال)?ارض)"
# The words between the plot's word and its pair stay in the plot's clause. A comma ends it
# unless a size word follows («أرض زاوية مساحتها 720 م²، بأبعاد 24 × 30»), and «والمبنى» begins
# another thing: «… موازٍ لعمق الأرض، وسطح الماء ٣ × ٧ م» is the pool's water and «وعمق الأرض
# 30 م، والمبنى 20×25» the building, not the plot (live 2026-12-11, the owner's brief).
# brief-program.mjs sitePair reads a pair only right after the plot's word.
_SIZE_WORD = r"(?:و|ب|ذات\s+)?(?:ال)?(?:مقاس|ابعاد|مساح)"
_PLOT_GAP = (r"(?:(?![،,]|(?<![\w])وال(?!تي|ذي|مقاس|ابعاد|مساح))[^\n.؛]|[،,](?=\s*" + _SIZE_WORD + r"))")
# «أرضي» introduces a dimension pair directly. «دور أرضي» names a storey,
# never a plot. Keep this out of _PLOT_GAP so no distant room pair is picked up.
_PLOT_TENS = {"عشر": 20, "ثلاث": 30, "اربع": 40, "خمس": 50, "ست": 60, "سبع": 70, "ثمان": 80, "تسع": 90}
_TENS = r"(?:" + "|".join(_PLOT_TENS) + r")(?:ون|ين)"
_PLOT_DIM = r"(?:" + NUM + "|(?:(?:" + _WORD + r")\s+و\s*)?" + _TENS + "|" + _TEEN + "|(?:" + _WORD + r")(?!\s+عشر))"
_PLOT_UNIT = r"(?:سم|سنتيمتر|cm|centimet(?:er|re)s?|مم|مليمتر|mm|millimet(?:er|re)s?|م|متر|مترا|امتار|m|met(?:er|re)s?)"
_METRE_AFTER = re.compile(r"\s*(" + _PLOT_UNIT + r")(?![\w²2])", re.I)
_DIRECT_PLOT = re.compile(_B + r"(?:و?ارضي|" + _PLOT_WORD + r"|plot|site)" + _E
                          + r"\s*(?:ب?(?:مقاس|ابعاد)(?:ها|ات)?\s*)?[:=]?\s*(?P<a>" + _PLOT_DIM
                          + r")\s*(?:م(?:تر)?\s*)?(?:[×x*]|\sفي\s)\s*(?P<b>" + _PLOT_DIM
                          + r")(?:(?!\w)|(?=(?:" + _PLOT_UNIT + r"|قدم|اقدام|ft|feet|foot)(?!\w)))"
                          + r"(?![.،,]\d|\s+و\s*(?:" + _TENS + r"|نصف|نص|ربع)(?!\w))"
                          + r"(?!\s*(?:م\s*(?:2|²)|متر\s*مربع|%|(?:ال)?(?:دور|ادوار|طابق|طوابق|غرف|غرفه|شقق|شقه"
                          + r"|محلات|محل|مكاتب|فصول)(?!\w)))")


def _plot_value(word):
    if word[:1].isdigit():
        return float(word)
    if _teen(word):
        return _teen(word)
    parts = re.split(r"\s+و\s*", word)
    return sum(_WORDS.get(p) or _PLOT_TENS[p[:-2]] for p in parts)


_PLOT = re.compile(_B + _PLOT_WORD + _E
                   + _PLOT_GAP + r"{0,60}?(?P<a>" + NUM + r")\s*(?:م(?:تر)?)?\s*(?:[^\d\n×xX*،.]{0,22})?[×xX*]\s*(?P<b>"
                   + NUM + r")(?!\d|\.\d)")   # «… على أرض 20×30.»: a full stop ends the side
# «فيلا على أرض 400 م² فيها غرفة عمال 3×4 م»: the plot is said as its area, and the pair that
# follows other words is a room's, not the plot's sides. A pair after the area is the plot's only
# when a size word brings it: «أرض 600 م² بأبعاد 20 × 30» (FB-06; the page's sitePair reads a pair
# only right after the plot's word, so it never took the room).
_PAIR_AFTER_AREA = re.compile(NUM + r"\s*(?:م\s*(?:2|²)|م²|متر\s*مربع|م\s*مربع|مترمربع)(?![\w])"
                              r"(?!\s*[،,]?\s*" + _SIZE_WORD + r")")
# «على أرض 20 في 30»: the plot as it is said aloud (a room's «5 في 6» is _BY; the visitor's
# reader, local-apartment.mjs, takes it too). Only right after the plot's word or its
# «مقاسها/بأبعاد»: «على أرض واسعة، مجلس 5 في 7» is a room, not the plot. A number of floors,
# rooms or flats after «في» is no side: «أرض 600 م في 3 أدوار». brief-program.mjs sitePair
# reads the same words.
_PLOT_ALOUD = re.compile(_B + _PLOT_WORD + _E
                        + r"\s*(?:(?:ب|ذات\s+)?(?:ال)?(?:مقاس|ابعاد)(?:ها|ات)?\s*)?[:=]?\s*(?P<a>" + NUM
                        + r")\s*(?:م(?:تر)?\s+)?في\s+(?P<b>" + NUM + r")(?!\d|\.\d)"
                        + r"(?!\s*(?:م\s*(?:2|²)|م²|متر\s*مربع|%|(?:ال)?(?:دور|ادوار|طابق|طوابق|غرف|غرفه|شقق|شقه"
                        + r"|محلات|محل|مكاتب|فصول)(?![\w])))")


# ── B11: the deed's side lengths (G-12 part A) ───────────────────────────────
# A Saudi deed gives a plot by its four boundaries: «شمالاً ٢٥ م، جنوباً ٢٤٫٥ م، شرقاً
# ٣٥ م، غرباً ٣٥ م», or «الشمال والجنوب 35 م، الشرق 11.12 م، الغرب 12.5 م». Opposite
# sides equal within LENGTH_TOL make the rectangle that is the plot. Otherwise ACS uses
# the rectangle of the shorter north/south side (the plot's west-east width) by the
# shorter east/west side (its depth), which lies inside the plot only when its corners
# are right angles: the row says so, with its area against the plot's (the deed's area
# when the brief types it, else «نحو» the product of the mean sides), and the owner
# confirms it where he confirms what ACS read (the designer's confirmation, the form's
# inferred plot). «أرض شبه منحرف» says the same of a plot given as a pair. A street
# («على شارع شرقي 20 م») or a setback is no boundary. brief-program.mjs deedSides
# reads the same words (test_reading_slips).
_DEED_KEY = {"شمال": "N", "جنوب": "S", "شرق": "E", "غرب": "W"}
_DEED_WORD = r"(?:ال)?(?:(?:حد|ضلع)\s+(?:ال)?)?(?:شمال|جنوب|شرق|غرب)(?:ا|ي|يه)?"
_DEED_ITEM = re.compile(r"(?<![\w])(?P<sides>" + _DEED_WORD + r"(?:\s*(?:و|،|,)\s*" + _DEED_WORD + r")*)"
                        r"\s*[:：]?\s*(?:(?:بطول|طوله|طولها)\s*)?(?P<n>" + NUM + r")\s*(?:م|متر|مترا|امتار)(?![\w²2])")
_DEED_SIDE = re.compile(r"(?:شمال|جنوب|شرق|غرب)")
_DEED_NOT = re.compile(r"(?:شارع|ارتداد\S*|بارتداد\S*|واجهه|مدخل|باب|عرض|بعرض|عمق|جهه|من|الي|علي|نحو)\s*$")
_DEED_AREA = re.compile(r"(?:مساحه\s+(?:ال)?(?:ارض|قطعه|صك)|(?<![\w])[وب]?(?:ال)?(?:ارض|قطعه|صك)\S*[^.\n؛]{0,40}?مساحت(?:ها|ه))"
                        r"\s*[:=]?\s*(?P<a>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?:م\s*(?:2|²)|م²|متر\s*مربع)")
# «… غربًا 35 م ومساحتها 875 م²»، «، بمساحة 875 م²»: the area said with the sides is the plot's.
_DEED_AREA_AFTER = re.compile(r"\s*[،,]?\s*(?:و|ب)?(?:ال)?مساح(?:ه|تها|ته)(?:\s+(?:ال)?(?:ارض|صك|اجماليه))?\s*[:=]?\s*"
                              r"(?P<a>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?:م\s*(?:2|²)|م²|متر\s*مربع)")
_TRAPEZOID = re.compile(r"(?<![\w])[وبفل]?(?:ال|ل)?(?:ارض|قطعه)\s+(?:[^\s.،؛:]+\s+){0,2}?شبه\s+منحرف(?:ه)?(?![\w])")
NOT_RECTANGLE = "الأرض ليست مستطيلة؛ سنستخدم مستطيلًا داخلها بمساحة %s م²%s. افترضنا الزوايا قائمة."


def round2(value):
    """``value`` to the hundredth as the page rounds it (Math.round(v * 100) / 100: a half
    goes up), so a deed's estimate such as 20.25 × 30.5 = 617.625 m² reads 617.63 on both."""
    n = float(value) * 100
    whole = math.floor(n)
    return (whole + (1 if n - whole >= 0.5 else 0)) / 100


def plot_notice(inner, whole=None, said=False):
    """«الأرض ليست مستطيلة؛ سنستخدم مستطيلًا داخلها بمساحة 389.2 م² من نحو 413.35 م². افترضنا
    الزوايا قائمة.»: ``whole`` the plot's area, the deed's when ``said``, else an estimate."""
    of = "" if whole is None else " من %s%s م²" % ("" if said else "نحو ", _f(whole))
    return NOT_RECTANGLE % (_f(inner), of)


def deed_sides(brief):
    """The four boundary lengths ``brief`` states, read as a deed gives them, or None:
    {"sides": {"N", "S", "E", "W"}, "rectangle", "plot": [width, depth], "inner_m2",
    "area_m2", "area_said", "span": (start, end) over plain(brief), "evidence"}. Each
    side is said once (two lengths for one side, or a side left out, is no reading)."""
    text, where = normal(brief)
    low = text.lower()
    found, first, last = {}, None, None
    for m in _DEED_ITEM.finditer(low):
        clause = low[max(low.rfind(c, 0, m.start()) for c in ".\n؛") + 1:m.start()]
        if "ارتداد" in clause or _DEED_NOT.search(clause):
            continue
        value = float(m.group("n"))
        for word in _DEED_SIDE.findall(m.group("sides")):
            found.setdefault(_DEED_KEY[word], set()).add(value)
        first = m.start() if first is None else first
        last = m.end()
    if set(found) != set(_DEED_KEY.values()) or any(len(v) != 1 for v in found.values()):
        return None
    sides = {k: next(iter(found[k])) for k in ("N", "S", "E", "W")}
    if not all(2 <= v <= 1000 for v in sides.values()):
        return None
    rectangle = abs(sides["N"] - sides["S"]) <= LENGTH_TOL and abs(sides["E"] - sides["W"]) <= LENGTH_TOL
    width, depth = min(sides["N"], sides["S"]), min(sides["E"], sides["W"])
    area = _DEED_AREA_AFTER.match(low, last) or _DEED_AREA.search(low)
    said = float(area.group("a").replace(",", "")) if area else None
    whole = said if said is not None else (sides["N"] + sides["S"]) / 2 * (sides["E"] + sides["W"]) / 2
    return {"sides": sides, "rectangle": rectangle, "plot": [width, depth], "inner_m2": round2(width * depth),
            "area_m2": round2(whole), "area_said": said is not None, "span": (first, last),
            "evidence": brief[where[first]:where[last - 1] + 1]}


# Keep width first even when the client says the depth first. Both
# dimensions must belong to the same plot and carry explicit length units.
_NAMED_LAND = r"(?:و?ارضي|و?ب?(?:(?:ال)?ارض|القطعه|قطعه الارض))(?:\s+مستطيله)?"
_LABELLED_PLOTS = tuple(re.compile(
    rf"{_B}{prefix}\s*[:=]?\s*(?P<{first}>{NUM})\s*(?P<{first}_unit>{_PLOT_UNIT})"
    rf"\s*[،,]?\s*و\s*{second}\s*[:=]?\s*(?P<{last}>{NUM})\s*(?P<{last}_unit>{_PLOT_UNIT})(?![\w²]|\s*مربع)")
    for prefix, first, second, last in (
        (_NAMED_LAND + r"\s+ب?عرضها", "a", "عمقها", "b"),
        (_NAMED_LAND + r"\s+ب?عمقها", "b", "عرضها", "a"),
        (r"عرض (?:الارض|القطعه)", "a", "عمقها", "b"),
        (r"عمق (?:الارض|القطعه)", "b", "عرضها", "a"),
    ))


def _plot(reader, stated):
    # Both sides held (the step ١ fields, plot_conflict keeping them to the brief's plot):
    # nothing to read. One side alone leaves the plot to be read, so its other side is held.
    if {"site_width_m", "site_depth_m"} <= stated:
        return
    trapezoid = next((t for t in _TRAPEZOID.finditer(reader.low) if not reader.negated(t.start())), None)
    deed = deed_sides(reader.brief)
    if deed:
        (start, end), (a, b) = deed["span"], deed["plot"]
        plain_rect = deed["rectangle"] and not trapezoid
        shown = _pair(a, b) if plain_rect else plot_notice(deed["inner_m2"], deed["area_m2"], deed["area_said"])
        reader.add("stated_plot_m", start, end, "أبعاد الأرض", shown, deed["inner_m2"], sides=[a, b],
                   deed_m=dict(deed["sides"]), **({} if plain_rect else {"not_rectangle": True}))
        return
    m, by = _PLOT_ALOUD.search(reader.low), _PLOT.search(reader.low)
    if by and _PAIR_AFTER_AREA.search(reader.low[by.start():by.start("a")]):
        by = None
    if by and (m is None or by.start() < m.start()):
        m = by
    def ground_floor(pair):
        return re.search(r"(?:دور|طابق)\s+$", reader.low[max(0, pair.start()-16):pair.start()])

    direct = next((pair for pair in _DIRECT_PLOT.finditer(reader.low) if not ground_floor(pair)), None)
    if direct and (m is None or direct.start() < m.start()):
        m = direct
    for pattern in _LABELLED_PLOTS:
        labelled = next((pair for pair in pattern.finditer(reader.low)
                         if not ground_floor(pair) and not reader.negated(pair.start())), None)
        if labelled and (not m or labelled.start() < m.start()):
            m = labelled
    if m:
        a, b = _plot_value(m.group("a")), _plot_value(m.group("b"))
        end, feet, said = m.end(), _FEET.match(reader.low, m.end()), ""
        if m.re in _LABELLED_PLOTS:
            a = round(a * _length_scale(m.group("a_unit")), 6)
            b = round(b * _length_scale(m.group("b_unit")), 6)
        elif feet:          # «أرض 60 × 80 قدم» is in feet, not metres (G-59)
            said = "%s × %s قدم = " % (_f(a), _f(b))
            a, b, end = round(a * FOOT_M, 2), round(b * FOOT_M, 2), feet.end()
        else:
            unit = _METRE_AFTER.match(reader.low, end)
            if unit and _length_scale(unit.group(1)) != 1:
                scale = _length_scale(unit.group(1))
                said = "%s × %s %s = " % (_f(a), _f(b), unit.group(1))
                a, b, end = round(a * scale, 6), round(b * scale, 6), unit.end()
        if 2 <= a <= 1000 and 2 <= b <= 1000:
            if trapezoid:     # «أرض شبه منحرف 20 × 30 م»: the pair is the rectangle ACS uses
                area = _DEED_AREA.search(reader.low)
                whole = float(area.group("a").replace(",", "")) if area else None
                reader.add("stated_plot_m", m.start(), end, "أبعاد الأرض", said + plot_notice(a * b, whole, True),
                           round(a * b, 2), sides=[a, b], not_rectangle=True)
                return
            reader.add("stated_plot_m", m.start(), end, "أبعاد الأرض", said + _pair(a, b), round(a * b, 2),
                       sides=[a, b])


# ── the land's area (2026-12-24) ─────────────────────────────────────────────
# «مساحة الأرض: 300 متر مربع»، «فيلا على أرض مساحتها 300 م²»، «أرض 300 م²» name the land by its
# area alone, and «يمكن توسيع الأرض إلى 400 متر مربع كحد أقصى» its upper limit; no row held
# either. They make one row (LAND_AREA): the area said, and ``max`` when a limit is said. Only
# describing words may stand between the land's word and its number («الأرض السكنية المبدئية»),
# so what is on the land («أرض عليها فيلا مساحتها 300 م²»، «الأرض فيها حديقة 50 م²»), a part of it
# («جزء من الأرض 100 م²») and a neighbour's land are not read as it. Nothing is read when the
# brief gives two areas or two lands, or a land it says is not a rectangle, whose area is not
# width × depth.
# brief-program.mjs landArea reads the same words over the same plain text
# (tests/remediation/fixtures/brief_check/land_and_flats.json).
LAND_AREA = "stated_plot_area_m2"
_LAND_N = r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?"
_LAND_M2 = r"(?:م\s*[2²]|(?:م|متر|مترا)\s*مربع(?:ا|ه)?|مترمربع|m[2²]|sqm)(?!\w)"
_LAND_UNIT = r"(?:" + _LAND_M2 + r"|(?:متر|مترا|م)(?!\w)(?!\s*(?:[×xX*]|في\s|طول|عرض|واجهه\s*[×xX*])))"   # «مساحة … 300 متر»
_LAND_NOUN = r"(?:(?:ال|لل)ارض|ارض(?:ي|نا)?|(?:ال|لل)قطعه(?:\s+الارض)?|ل?قطعه\s+(?:ال)?ارض|(?:ال|لل)موقع)(?!\w)"
_LAND_KIND = (r"(?:ال)?(?:سكنيه|تجاريه|استثماريه|صناعيه|زراعيه|زاويه|ركنيه|مستطيله|مربعه|منتظمه|مستويه|فضاء|بيضاء|خام|صغيره"
              r"|كبيره|واسعه|متوسطه|مطوره|مبدئيه|اوليه|اجماليه|كليه|كامله|حاليه|تقريبيه|متوقعه|مطلوبه|متاحه|متوفره|مقترحه"
              r"|موجوده|شماليه|جنوبيه|شرقيه|غربيه)")
_LAND_GAP = (r"(?:\s+(?:" + _LAND_KIND + r"|(?:ال|لل)(?:فيلا|مشروع|عماره|بيت|منزل|مستودع|مصنع|استراحه|مجمع)"
             r"|راس\s+بلك|(?:(?:حسب|وفق|بحسب|في)\s+|ب)?(?:ال)?صك"
             r"|(?:في|ب)\s*(?:(?:ال)?(?:رياض|جده|مكه|مدينه|دمام|خبر|طائف|ابها|تبوك|بريده|حائل|جبيل)|(?:حي|مدينه)\s+[^\W\d]+)"
             r"|علي\s+شارع(?:ين)?(?:\s+(?:واحد|رئيسي|تجاري|داخلي|شمالي|جنوبي|شرقي|غربي))?"
             r"(?:\s+(?:ب?عرض(?:ه)?\s+)?\d+(?:\.\d+)?\s*(?:م|متر))?)(?!\w)){0,4}")
_LAND_TOP = (r"(?:(?:و?ا?لا|و?ب?ما\s+لا)\s+(?:تزيد|يزيد|تتجاوز|يتجاوز|تتعدي|يتعدي)(?:\s+مساحتها)?\s*(?:عن|علي)?"
             r"|ب?(?:ال)?حد(?:ها)?\s+(?:ال)?(?:اقصي|اعلي)\s*[:=]?|(?:ال)?قصوي\s*[:=]?|حتي|اقل\s+من)")
_LAND_LOW = (r"(?:(?:و?ا?لا|و?ب?ما\s+لا)\s+(?:تقل|يقل)(?:\s+مساحتها)?\s*(?:عن)?|ب?(?:ال)?حد(?:ها)?\s+(?:ال)?ادني\s*[:=]?"
             r"|(?:اكثر|اكبر)\s+من|(?:تزيد|يزيد)\s+(?:عن|علي)|تتجاوز)")
_LAND_NEAR = r"(?:نحو|حوالي|قرابه|تقريبا|(?:في\s+|ب)?حدود|(?:ما\s+)?[يت]قارب|تقدر\s+ب)"
_LAND_VALUE = (r"\s*(?:هي|تكون|تساوي|تبلغ|بلغت|(?P<to>الي|لتصبح|لتكون))?\s*[:=(–—-]?\s*(?:(?P<top>" + _LAND_TOP + r")|(?P<low>"
               + _LAND_LOW + r")|(?P<near>" + _LAND_NEAR + r"))?\s*(?:ب\s*)?(?:(?:ما\s+)?بين\s+(?P<between>" + _LAND_N + r")\s*(?:"
               + _LAND_UNIT + r"\s*)?و\s*|(?:من\s+)?(?P<lo>" + _LAND_N + r")\s*(?:" + _LAND_UNIT + r"\s*)?(?:الي|حتي|[-–—]"
               r"|قابله\s+للزياده\s+(?:الي|حتي)|و?لا\s+(?:تزيد|تتجاوز)\s+(?:عن|علي))\s*)?(?P<n>" + _LAND_N + r")\s*")
# «مساحة الأرض 300»; «أرض … مساحتها 300» and «أرض 300 م²», where «الأرض» itself must open its clause
# («الأرض: 300 م²», not «المسبح في الأرض 50 م²»), and «أرضي» its own words («أرضي مساحتها 300 م²»,
# not «دور أرضي 200 م²»).
_LAND_SAID = (
    re.compile(r"(?<![\w])[وب]?(?:ال)?مساحه\s+(?:" + _LAND_KIND + r"\s+){0,2}" + _LAND_NOUN + _LAND_GAP + _LAND_VALUE + _LAND_UNIT),
    re.compile(r"(?<![\w])(?P<noun>[وب]?" + _LAND_NOUN + r")" + _LAND_GAP + r"\s*[:،,(]?\s*(?:و|ب|ذات\s+)?(?:ال)?مساح(?:تها|ه)(?:\s+"
               + _LAND_KIND + r"|\s+(?:ال)?صك)?" + _LAND_VALUE + _LAND_UNIT),
    re.compile(r"(?<![\w])(?P<noun>[وب]?" + _LAND_NOUN + r")" + _LAND_GAP + _LAND_VALUE + _LAND_M2),
)
_LAND_TO = r"\s*(?:الي|حتي|لحد|ل)\s*(?:حد\s+(?:اقصي|اعلي)\s*)?(?:نحو\s+|حوالي\s+)?"
_LAND_LIMIT_N = (r"(?P<n>" + _LAND_N + r")(?:\s*" + _LAND_UNIT + r"|(?!\w)(?=\s*(?:$|[\n.،,؛;:)!؟?]|[كب]حد\s|علي\s+الاكثر"
                 r"|عند|اذا|حسب)))")
_LAND_MORE = r"(?:زياده|رفع|توسيع|توسعه|تكبير)"
# «يمكن توسيع الأرض إلى 400»، «لا تزيد مساحة الأرض عن 400»، «الحد الأقصى لمساحة الأرض 400».
_LAND_LIMITS = tuple((re.compile(r"(?<![\w])" + p + _LAND_LIMIT_N), top) for p, top in (
    (r"[وب]?(?:" + _LAND_MORE + r"|(?:ان\s+)?(?:تزيد|تصل|ترتفع))\s+(?:مساحه\s+)?" + _LAND_NOUN + _LAND_GAP + _LAND_TO, True),
    (r"و?(?:ا?لا|بحيث\s+لا)\s+(?:تزيد|تتجاوز|تتعدي)\s+مساحه\s+" + _LAND_NOUN + _LAND_GAP + r"\s*(?:عن|علي)?\s*", True),
    (r"و?(?:ال)?(?:حد\s+(?:ال)?(?:اقصي|اعلي)|اقصي|اكبر|اعلي)\s+(?:ل)?مساحه\s+" + _LAND_NOUN + _LAND_GAP
     + r"\s*(?:هو|هي)?\s*[:=]?\s*", True),
    (r"و?ا?لا\s+تقل\s+مساحه\s+" + _LAND_NOUN + _LAND_GAP + r"\s*(?:عن)?\s*", False),
    (r"و?(?:ال)?(?:حد\s+(?:ال)?ادني|اقل)\s+(?:ل)?مساحه\s+" + _LAND_NOUN + _LAND_GAP + r"\s*(?:هو|هي)?\s*[:=]?\s*", False),
))
# Said right after the area: «… قابلة للزيادة إلى 400»، «، ويمكن زيادتها إلى 400 م²»، «بحد أقصى 400 م²».
_LAND_THEN = re.compile(
    r"[\s()،,.؛]*(?:(?:و|مع|علي\s+ان|و?لكن)\s*)?(?:(?:يمكن|ممكن|يسمح|نقبل|اقبل|امكانيه|احتمال|قد)\s+)?(?:(?:"
    r"[بل]?(?:زيادتها|رفعها|توسيعها|توسعتها|تكبيرها|الزياده|التوسع)|" + _LAND_MORE + r"\s+(?:هذه\s+)?المساحه"
    r"|(?:هي\s+)?(?:ال)?قابله\s+لل?(?:زياده|توسع|توسعه|توسيع|تمديد|رفع)|(?:ان\s+)?(?:تزيد|تزداد|تصل|ترتفع))(?:\s+المساحه)?"
    + _LAND_TO + r"|[وب]?(?:ال)?حد(?:ها)?\s+(?:ال)?(?:اقصي|اعلي)\s*(?:هو|لها)?\s*[:=]?\s*"
    r"|(?:ب?ما\s+)?لا\s+(?:تزيد|يزيد|تتجاوز|يتجاوز)\s*(?:عن|علي)?\s*)" + _LAND_LIMIT_N)
_LAND_AFTER = (("top", re.compile(r"\s*[(،,]?\s*(?:[كب]?حد\s+(?:اقصي|اعلي)|علي\s+الاكثر|فاقل|او\s+اقل)(?!\w)")),
               ("low", re.compile(r"\s*[(،,]?\s*(?:[كب]?حد\s+ادني|علي\s+الاقل|فاكثر|او\s+اكثر)(?!\w)")),
               ("near", re.compile(r"\s*\(?\s*تقريبا(?!\w)")))
# «300 م² أو 400 م²»: which one is not said; «أرض 300 م² لكل فيلا»: a share, not the land.
_LAND_NOT_AFTER = re.compile(r"\s*(?:(?:او|ام|/)\s*(?:نحو\s+|حوالي\s+)?\d|لكل(?!\w)|لل(?:وحده|واحده|قطعه)(?!\w))")
_LAND_NOT_BEFORE = re.compile(
    r"(?<![\w])(?:" + _LAND_MORE + r"|تقليل|تقليص|انقاص|خصم|نصف|ربع|ثلث|باقي|بقيه|من|جوار|بجوار|بجانب|جنب|بجنب|قرب|خلف"
    r"|امام|مقابل|[يت]جاور|[يت]طل\s+علي|و?(?:ليس|ليست|لا|ما|مو|مب|بدون|بلا)(?:\s+(?!و)[^\s،.؛:]+)?)\s+$")
_LAND_STEP = re.compile(r"(?<![\w])[وف]?(?:زد|زيد|زود|اضف|ضف|كبر|وسع|قلل|انقص|صغر)\s+$")      # «زد مساحة الأرض 100 م²»: by 100
_LAND_FLOORS = re.compile(r"\s*[،,]?\s*و\s*(?:ال)?(?:(?:دور|طابق)\s+)?(?:ال)?(?:اول|ثاني|علوي)")   # «مساحة أرضي 200 وأول 180»
_LAND_UNEVEN = re.compile(r"(?<![\w])[وبفل]?(?:ال|ل)?(?:ارض|قطعه)\S*\s+(?:[^\s.،؛:]+\s+){0,2}?(?:شبه\s+منحرف|غير\s+منتظم|علي\s+شكل"
                          r"|مشطوف|(?:ال)?مثلث|(?:ال)?(?:دائري|بيضاوي|بيضوي)|حرف)"
                          r"|(?<![\w])[وب]?(?:ال)?(?:ارض(?:ين|ان)|قطعت(?:ين|ان|ي)|(?:ارض|قطعه)\s+(?:ال)?(?:اولي|ثانيه|اخري))(?!\w)")
_LAND_CLAUSE = re.compile(r"[.،,؛;:()\n](?!\d)|(?<!\d)[.,](?=\d)")
# «عرض الأرض 20 م. عمق الأرض 25 م.»: the owner's own sides, one by one, are the authority too. The
# form's lines («عرض الأرض: 20») carry no unit and are not his words.
_LAND_SIDES = tuple(re.compile(r"(?<![\w])[وب]?" + side + r"\s+(?:ال)?(?:ارض|قطعه|موقع)\s*[:=]?\s*\d+(?:\.\d+)?\s*(?:م|متر|مترا)(?!\w)")
                    for side in ("عرض", "(?:عمق|طول)"))
LAND_AREA_MIN, LAND_AREA_MAX = 20, 1000000


def _tight(low):
    """``low`` with each run of white space as one mark, and the place in ``low`` each mark came from
    (a run of thousands would hold the patterns with several optional gaps for minutes)."""
    runs = [(m.start(), m.end(), "\n" if "\n" in m.group() else " ") for m in re.finditer(r"\s{2,}", low)]
    if not runs:
        return low, range(len(low))
    text, at, last = [], [], 0
    for start, end, mark in runs:
        text += [low[last:start], mark]
        at += [*range(last, start), start]
        last = end
    return "".join(text) + low[last:], [*at, *range(last, len(low))]


def _land_spans(low, steps=False):
    """_land_said over ``low``, whatever its spacing."""
    text, at = _tight(low)
    land = _land_said(text, steps)
    if land is None or text is low:
        return land
    place = lambda a, b: (at[a], at[b - 1] + 1)
    start, end = place(land["start"], land["end"])
    return dict(land, start=start, end=end, spans=[place(a, b) for a, b in land["spans"]])


def _land_said(low, steps):
    """What ``low`` says of the land's area, or None: {"value", "max", "bound", "start", "end", "spans"}
    (``value`` the area said, or the limit when only a limit is; ``spans`` every mention it was read
    from). ``steps``: an edit request, where «من 300 إلى 400» is the new area, not a range."""
    if _LAND_UNEVEN.search(low) or all(side.search(low) for side in _LAND_SIDES):
        return None
    number = lambda text: float(text.replace(",", ""))
    clause = lambda at: low[max([m.end() for m in _LAND_CLAUSE.finditer(low, 0, at)] or [0]):at]
    free = lambda a, b, taken: not any(s < b and a < e for s, e in taken)
    exact, near, tops, lows, spans, first = set(), set(), set(), set(), [], None
    for pattern, top in _LAND_LIMITS:
        for m in pattern.finditer(low):
            if free(m.start(), m.end(), spans) and not _LAND_NOT_BEFORE.search(clause(m.start())):
                (tops if top else lows).add(number(m.group("n")))
                spans.append((m.start(), m.end()))
                first = first or (m.start(), m.end())
    blocked = [m.span() for pattern, _ in _LAND_LIMITS for m in pattern.finditer(low)]
    base = None
    for index, pattern in enumerate(_LAND_SAID):
        for m in pattern.finditer(low):
            before = clause(m.start())
            if not free(m.start(), m.end(), spans + blocked) or _LAND_NOT_BEFORE.search(before) \
                    or _LAND_NOT_AFTER.match(low, m.end()) or _LAND_STEP.search(before) and not m.group("to"):
                continue
            if index:
                noun, opens = m.group("noun").lstrip("وب"), not before.strip(" \t-•*")
                mine = noun in ("ارضي", "ارضنا")
                if noun.startswith("لل") or "موقع" in noun or noun.startswith("ال") and not opens \
                        or mine and (index == 2 or not (opens or re.search(r"(?:علي|عندي|لدي|عندنا|لدينا)\s+$", before))) \
                        or not opens and re.search(r"[،,](?!\d)", low[m.end("noun"):m.end()]):
                    continue
            elif re.search(r"\sارضي\s", m.group()) and _LAND_FLOORS.match(low, m.end()):
                continue
            how = next((k for k in ("top", "low", "near") if m.group(k)), None)
            value, lo, end = number(m.group("n")), m.group("lo") or m.group("between"), m.end()
            lo = number(lo) if lo and not steps else None
            then = _LAND_THEN.match(low, end)
            if then and (lo is not None or how == "top" or number(then.group("n")) < value):
                then = None
            if then is None and how is None and lo is None:
                after = next(((k, a) for k, a in ((k, p.match(low, end)) for k, p in _LAND_AFTER) if a), None)
                if after:
                    how, end = after[0], after[1].end()
            if then:
                tops.add(number(then.group("n")))
                end = then.end()
            if lo is not None:
                if how not in (None, "low") or lo >= value:
                    return None
                lows.add(lo)
                tops.add(value)
            else:
                {"top": tops, "low": lows, "near": near, None: exact}[how].add(value)
            if low[end:end + 1] == ")" and low.count("(", m.start(), end) > low.count(")", m.start(), end):
                end += 1
            if base is None or m.start() < base[0]:
                base = (m.start(), end)
            spans.append((m.start(), end))
    said = exact or near
    if not spans or len(exact) > 1 or not exact and len(near) > 1 or len(tops) > 1 or len(lows) > 1:
        return None
    value, top, low_end = (next(iter(s), None) for s in (said, tops, lows))
    bound = "about" if value is not None and not exact else None
    if value is None:
        value, bound = (low_end, "min") if low_end is not None else (top, "max")
        if bound == "min" and top is not None:
            bound = "range"
        elif bound == "max":
            top = None
    elif low_end is not None and low_end > value:
        return None
    if top is not None and top < value or not all(LAND_AREA_MIN <= v <= LAND_AREA_MAX for v in (value, top or value)):
        return None
    start, end = base or first
    start += low.startswith("و", start)
    return {"value": value, "max": top if top != value else None, "bound": bound, "start": start, "end": end, "spans": spans}


def _land_words(reader):
    """The owner's own words of ``reader``: before the form's lines, and before an edit's or a decision's."""
    cut = _DECISION_LINE.search(reader.brief)
    return reader.low[:min(reader.owner_end, bisect_left(reader.where, cut.start()) if cut else reader.owner_end)]


def land_area(brief, steps=False):
    """The land's area as the owner's own words of ``brief`` state it (_land_spans), or None, with
    ``shown`` (what the lists say of it) and ``evidence`` (his words)."""
    if not isinstance(brief, str) or not brief.strip():
        return None
    reader = _Reader(brief, steps)
    land = _land_spans(_land_words(reader), steps)
    return dict(land, shown=land_shown(land), evidence=reader.original(land["start"], land["end"]).strip(),
                source=[(reader.where[a], reader.where[b - 1] + 1) for a, b in land["spans"]]) if land else None


def land_shown(land):
    """«300 م²»، «300 م²، ويمكن زيادتها إلى 400 م² كحد أقصى»، «لا تزيد عن 400 م²»."""
    value, top, bound = _f(land["value"]) + " م²", land.get("max"), land.get("bound")
    if bound == "range":
        return "من %s إلى %s م²" % (_f(land["value"]), _f(top))
    if bound in ("max", "min"):
        return ("لا تزيد عن " if bound == "max" else "لا تقل عن ") + value
    return ("نحو " if bound == "about" else "") + value + (
        "" if top is None else "، ويمكن زيادتها إلى %s م² كحد أقصى" % _f(top))


# The area said is held to 1 % of itself, at least 0.5 m²: the page's own tolerance for width × depth
# against the land's area (brief-program.mjs analyzeBrief). It covers sides rounded to the centimetre
# and LENGTH_TOL on each side of any land from 10 × 10 m up; a limit takes the rounding alone.
def land_accepts(land, area):
    """"ok", "over" or "under": whether ``area`` (m²) is the land ``land`` states."""
    value, top, bound = float(land["value"]), land.get("max"), land.get("bound")
    slack = max(0.5, value * 0.01)
    if bound == "max":
        return "over" if area > value + 0.5 else "ok"
    if area < value - slack:
        return "under"
    if top is not None:
        return "over" if area > top + 0.5 else "ok"
    return "over" if bound != "min" and area > value + slack else "ok"


def land_conflict(brief, width, depth, before):
    """«تعارض بين الوصف والحقول في مساحة الأرض: الوصف يذكر «أرض 300 م²» (حتى 400 م²) والحقول عرض
    الأرض 20 م وعمق الأرض 25 م، أي 500 م². صحّح أحدهما قبل البدء.», or None: one side alone leaves
    the other to fit, and an approximate area («نحو 300 م²») is contradicted only over its limit."""
    land = land_area(brief) if width and depth else None
    state = land_accepts(land, width * depth) if land else "ok"
    if state == "ok" or land["bound"] == "about" and (state == "under" or land["max"] is None):
        return None
    top = land["max"]
    limit = " (حتى %s م²)" % _f(top) if top is not None and _f(top) not in plain(land["evidence"]).replace(",", "") else ""
    return ("تعارض بين الوصف والحقول في مساحة الأرض: الوصف يذكر «%s»%s والحقول عرض الأرض %s م وعمق الأرض %s م، أي %s م². "
            "صحّح أحدهما قبل %s." % (land["evidence"], limit, _f(width), _f(depth), _f(round2(width * depth)), before))


def _land_area(reader, stated):
    """The row of the land's area. A plot the brief gives by its sides or its deed is the
    authority, and so are both sides held in the fields (_plot; plot_conflict keeps them to it)."""
    if {"site_width_m", "site_depth_m"} <= stated or any(r["metric"] == "stated_plot_m" for r in reader.rows):
        return
    land = _land_spans(_land_words(reader), reader.steps)
    if land:
        reader.land = land["spans"]
        reader.add(LAND_AREA, land["start"], land["end"], "مساحة الأرض", land_shown(land), land["value"],
                   max=land["max"], bound=land["bound"])


# Live 2026-12-11: «مبنى إداري … على أرض 25 في 30» started a design held to 20 × 25 m, the
# step ١ fields the project kept from its last plan; _plot does not read a plot the stated
# rows hold, so the brief's plot was dropped and nothing said so. The plot typed in the
# fields must be the one the brief says, in either order: in its own unit, or for a pair said
# with no unit in metres or in feet (the page asks which, brief-program.mjs plotConflict).
# One side alone leaves the brief's plot read, so it must be a side of that reading. Anything
# else is refused before a design or a generation starts.
_SITE_WORDS = {"site_width_m": "عرض الأرض", "site_depth_m": "عمق الأرض"}


_TOLD_NEXT = re.compile(r"(?:(?<=[.؟])|^)\s*(?:إن كان كذلك|صحّح|وحّد|اكتب|راجع|عدّل|لم يبدأ|لم يُرسل)[^.]*\.\s*")


def was_told(text, shown):
    """Whether ``text``, a difference between his words and his boxes, is one of the sentences ``shown``
    to him before he started all the same. The page and the server each word the same difference: what
    he read is the difference and its numbers, not the verb after it («قبل التوليد»، «قبل البدء») nor the
    unit beside a quoted number."""
    def one(sentence):
        return re.sub(r"(?<=\d)\s*(?:م|متر|مترا|امتار|m)(?!\w)|[\s«»]", "", plain(_TOLD_NEXT.sub(" ", str(sentence))))
    # Several differences of his land come in one text (acs_plot_rules.fields_conflict): each was read.
    return text in shown or one(text) in {one(t) for s in shown for t in [s, *re.split(r"(?=تعارض بين الوصف)", str(s))]}


def brief_plot(brief):
    """The plot ``brief`` states, read as _plot reads it with nothing held, or None."""
    if not isinstance(brief, str) or not brief.strip():
        return None
    reader = _Reader(brief)
    _plot(reader, set())
    return next((r for r in reader.rows if r["metric"] == "stated_plot_m"), None)


def plot_conflict(brief, rows):
    """The plain Arabic refusal of a plot in ``rows`` (site_width_m, site_depth_m: the
    step ١ fields, or the brief's own words) unlike the plot ``brief`` states, or None. A
    brief that gives the land by its area alone is met by both sides together: their area is
    the area said, up to its limit when one is said (land_conflict). A row read in his words is no box
    of his, and boxes that only repeat them (CONFIRMED_ID) say nothing against them; beside a side he
    typed otherwise, the side that repeats them is said with it."""
    typed, own = {}, False
    for row in rows or ():
        if isinstance(row, dict) and row.get("metric") in _SITE_WORDS and type(row.get("expected")) in (int, float) \
                and row["expected"] > 0 and row.get("source_id") != SOURCE_ID:
            typed.setdefault(row["metric"], float(row["expected"]))
            own = own or row.get("source_id") != CONFIRMED_ID
    typed = typed if own else {}
    plot = brief_plot(brief) if typed else None
    sides = plot.get("sides") if plot else None
    if not sides:
        return land_conflict(brief, typed.get("site_width_m"), typed.get("site_depth_m"), "البدء") if plot is None else None
    readings = [list(sides)]
    span = plot.get("source_span") or {}
    unitless = "قدم" not in str(plot.get("shown")) and not plot.get("deed_m") \
        and not re.search(r"\d\s*" + _PLOT_UNIT + r"(?![\w²2])", plot.get("evidence") or "", re.I) \
        and not _METRE_AFTER.match(brief[span.get("end", len(brief)):])
    if unitless:
        readings.append([round(v * FOOT_M, 2) for v in sides])
    values = sorted(typed.values())
    shown = " و".join("%s %s م" % (_SITE_WORDS[m], _f(typed[m])) for m in ("site_width_m", "site_depth_m") if m in typed)

    def fits(pair):
        pair = sorted(pair)
        if len(values) == 2:
            return all(abs(v - p) <= LENGTH_TOL for v, p in zip(values, pair))
        return any(abs(values[0] - p) <= LENGTH_TOL for p in pair)
    said = str(plot.get("evidence") or "").strip()
    if not any(fits(pair) for pair in readings):
        return "تعارض بين الوصف والحقول في أبعاد الأرض: الوصف يذكر «%s» والحقول %s. صحّح أحدهما قبل البدء." % (said, shown)
    # One side alone leaves the brief's plot read as _plot reads it (metres for a pair with no
    # unit): a side that fits only the pair in feet would hold a plot in the other unit.
    if len(values) == 1 and not fits(readings[0]):
        return "الوصف يذكر أبعاد الأرض «%s» وفي الحقول %s وحده. اكتب العرض والعمق كليهما بالمتر قبل البدء." % (said, shown)
    return None


# Owner 2026-12-01: a size the owner writes is CLEAR internal, between the finished
# inside faces of the walls, unless he says it is on the wall centrelines; an area
# likewise, unless he says it includes the walls («إجمالية تشمل … الجدران»).
# Which words say centreline is acs_room_dimensions' (one convention for all of ACS).
_GROSS = re.compile(r"تشمل[^.\n]{0,40}(?:ال)?جدران|شامل\S*\s+(?:ال)?جدران|including\s+(?:the\s+)?walls|\bgross\b")
BASIS_AR = {"clear": "صافٍ بين الوجوه الداخلية للجدران", "centreline": "على محاور الجدران"}


def _basis(reader, pos, gross=False):
    """Room dimensions share their clause rules with the page. Areas may also include walls."""
    from acs_room_dimensions import size_basis
    if gross and _GROSS.search(reader.low):
        return "centreline"
    return size_basis(reader.low, pos)


# FB-37 (D3-15): a size row keeps the room's own words — «مقلط 4 × 6» beside «غرفة طعام
# 4 × 5» are two rooms, «مطبخ تحضيري» and «مجلس خارجي» keep the word that tells them apart.
# The one word after the name is kept when it is a describing word (an «ـي/ـية» adjective or
# one of _QUALIFIER_WORDS), not a size's word. brief-program.mjs sizeTitle mirrors it.
_QUALIFIER = re.compile(r"(?:ال)?[^\s\d]{2,}(?:ي|يه)|(?:ال|لل)?(?:رجال|نساء|ضيوف|عائله|كبير|صغير|كبيره|صغيره)")
_NOT_QUALIFIER = {"حوالي", "تقريبي", "تقريبيه", "صافي", "الصافي", "اجمالي", "الاجمالي", "كلي", "فعلي", "حقيقي",
                  "داخلي", "داخليه", "صافيه", "فعليه", "علي", "الي", "التي", "الذي", "حتي", "لكي", "اي"}


def _title_words(text):
    return [w[2:] if w.startswith("ال") and len(w) > 3 else w for w in plain(text).split()]


def _size_title(reader, m, family, name):
    """The room's own words for its size row, when they say more than its family's name
    («مقلط»، «مطبخ تحضيري»، «مجلس رجال»), else None."""
    if family in ("bedroom", "bathroom", "pool"):
        return None
    end = m.end("name")
    # FB-47: up to two describing words right after the name, whatever follows them
    # («مطبخ رئيسي عائلي بمقاس تقريبي»، «صالة عائلية علوية بمقاس»، «مطبخ تحضيري خلفي»).
    for n, word in enumerate(re.finditer(r"\S+", m.group("gap"))):
        if n >= 2 or not _QUALIFIER.fullmatch(word.group()) or word.group() in _NOT_QUALIFIER:
            break
        end = m.start("gap") + word.end()
    if end == m.end("name") and _title_words(name) == _title_words(FAMILIES[family][2]):
        return None
    return reader.original(m.start("name"), end).strip()


# «غرفة بمقاس …» alone names no room type. Accept it under an explicit
# unit heading only when the next entry independently lists beds. Do not
# turn a room of the same size elsewhere into a bedroom. See brief-program.mjs.
_UNIT_HEAD = re.compile(
    r"(?m)^[ \t*•-]*(?:ال)?وحده[ \t]+(الاولي|الثانيه|الثالثه|الرابعه|الخامسه|السادسه|[0-9]{1,2})"
    r"[ \t]*[:：-][ \t]*(غرفه (?:عائليه|متعدده الاسره|نوم))[ \t]*:?[ \t]*\r?\n[\s*•-]*\Z")
_UNIT_BED = re.compile(
    r"^[ \t]*(?:م|امتار|مترا|متر)?[.،]?[ \t]*\r?\n[\s*•-]*"
    r"(?:سرير(?:ان|ين)?|(?:[0-9]{1,2}|ثلاثه?|اربعه?|خمسه?|سته?) اسره)(?!\w)")
_UNIT_DROP = re.compile(
    r"(?<!\w)[وف]?(?:الغ(?:ي|يت|اء|ينا|وا)?|احذف|حذف|شيل|استغن(?:يت|ينا|ي) عن|تراجعت عن|بدون|لا اريد|ما ابي|مابي)"
    r"[ \t]+(?:مقاس |ابعاد )?(?:ال)?(?:وحده|غرفه)(?:[ \t]+(\w+))?")


def _unit_bedroom(text, start, end):
    head = _UNIT_HEAD.search(text[max(0, start - 160):start])
    bed = _UNIT_BED.match(text[end:end + 96])
    if not head or not bed or re.search(r"(?:غير مطلوب|ملغ|اختياري|اذا |مستقبلا)", text[end + bed.end():end + 96].split("\n")[0]):
        return False
    # Respect a later withdrawal of this unit without cancelling the others.
    number, label = head.groups()
    for match in _UNIT_DROP.finditer(text, end):
        if not match[1] or match[1].removeprefix("ال") in (number.removeprefix("ال"), "نوم", "هذه", "سابقه", label.split()[1]):
            return False
    return True


def _sizes(reader):
    pos = 0
    while True:
        m = _SIZE.search(reader.low, pos)
        if m is None:
            break
        pos = m.end()
        name = m.group("name").strip()
        family, master = next(((f, mst) for f, p, mst in _SIZE_NAMES if re.fullmatch(p, name)), (None, False))
        if name == "غرفه":
            if not _unit_bedroom(reader.low, m.start(), m.end()) or not re.fullmatch(_SIZE_SAID, m.group("gap")):
                pos = m.end("name")
                continue
            family = "bedroom"
        if family is None or reader.negated(m.start(), to_new=bool(_TO_NEW.match(m.group("gap"))), sized=True):
            # «بدون المسبح المجلس 6 × 5 م»، «بدون السينما المنزلية المجلس 6 × 5 م»: the size is the
            # majlis's (FB-04 round 6, decision 14); words of the item's own name said with «ال» come first.
            for word in re.finditer(r"\S+", m.group("gap")) if family is not None else ():
                if _ROOM_NEXT.fullmatch(word.group()):
                    pos = m.start("gap") + word.start()
                    break
                if not word.group().startswith("ال"):
                    break
            continue
        # «مكتب إداري من دورين 10 × 7»: a block of storeys, not a room. «مستودع مواد غذائية
        # 50 × 36 م»: the building, not a store room. A room may still follow its first word
        # («مستودع فيه مطبخ 3 × 2 م» is the kitchen's size): the search goes on from there.
        if _STOREYS.search(m.group("gap")) or _BUILDING_SAID.search(m.group("gap")) or _JOINED_SAID.search(m.group("gap")) or (
                family == "store" and not name.startswith("غرف") and m.start("name") == m.start()
                and not _LISTED.search(reader.low[max(0, m.start() - 6):m.start()])):
            pos = m.end("name")
            continue
        if re.match(r"[a-z]", name) and (
                not re.fullmatch(r"\s*(?:clear|internal|net|centreline|centerline|dimensions?|size|of|is|[:=])?\s*", m.group("gap"))
                or re.search(r"\b(?:no|without|except|exclude)\s+(?:a\s+|the\s+)?$", reader.low[max(0, m.start()-25):m.start()])):
            continue
        a, b = _side(m.group("a")), _side(m.group("b"))
        end, feet = m.end(), _FEET.match(reader.low, m.end())
        unit, conversion = _METRE_AFTER.match(reader.low, end), ""
        if feet:
            conversion = "%s × %s قدم = " % (_f(a), _f(b))
            a, b, end = round(a * FOOT_M, 2), round(b * FOOT_M, 2), feet.end()
        elif unit and _length_scale(unit.group(1)) != 1:
            scale = _length_scale(unit.group(1))
            conversion = "%s × %s %s = " % (_f(a), _f(b), unit.group(1))
            a, b, end = round(a * scale, 6), round(b * scale, 6), unit.end()
        if not (0.5 <= a <= 60 and 0.5 <= b <= 60):
            continue
        # Owner launch test 2026-12-02 (A-1): «ثلاث غرف نوم منها رئيسية 4.5 × 4 م» is the master
        # bedroom's size, one room, not three bedrooms of that size.
        if family == "bedroom" and not master and re.search(_MASTER, m.group("gap")) \
                and not _NOT_MASTER.search(m.group("gap")):
            master = True
        count = 2 if _DUAL.match(name + " ") else 1
        before = reader.low[max(0, m.start() - 12):m.start()]
        said = re.search(COUNT + r"\s*$", before)
        if said and _PLURAL_NAME.match(name) and _count(said.group("n")) and not master:
            count = _count(said.group("n"))
        level = reader.level_at(m.start())
        if family == "pool":
            if _pool_prep(reader.low, m.start()):
                continue  # dimensions of the provision stay in the brief
            reader.add("stated_pool_size_m", m.start(), end, "المسبح", conversion + _pair(a, b),
                       round(a * b, 2), sides=[a, b])
            continue
        label = ("غرفة النوم الرئيسية" if master else "غرفة النوم" if family == "bedroom"
                 else "دورة المياه" if family == "bathroom" else FAMILIES[family][2])
        # «مجلس رجال» and «مجلس نساء» are two rows: each keeps its own name (launch QA C-6),
        # and so do «مقلط» beside «غرفة طعام» and «مطبخ تحضيري» (FB-37, D3-15).
        title = _size_title(reader, m, family, name)
        basis = _basis(reader, m.start())
        after = _MIN_AFTER.match(reader.low, end)
        least = bool(_MIN_SIZE.search(m.group("gap")) or after)
        if after:
            end = after.end()
        reader.add("stated_room_size_m", m.start(), end, "مقاس " + (title or label),
                   ("لا يقل عن " if least else "") + conversion + _pair(a, b) + " " + BASIS_AR[basis]
                   + ("" if count == 1 else "، لكل غرفة من %d" % count),
                   round2(a * b), family=family, master=master or None, sides=[a, b], count=count, level=level,
                   basis=basis, **({"title": title} if title else {}), **({"bound": "min"} if least else {}))


# Only attach the prefix in a hospital capacity statement. The bed metric
# measures inpatient places, not hotel inventory or apartment furniture.
_HOSPITAL_BEDS = re.compile(r"(?<!\w)[وب]?(?:ال)?مستشفي(?:[ \t]+(?:عام|خاص|اهلي|حكومي|مركزي|جامعي|تخصصي|تعليمي|عسكري|الاطفال)){0,2}[ \t]+$")


def _count_patterns(plural, dual, single, wide, *, bed=False):
    """(pattern, dual?) of one counted kind; ROOM_WORDS' kinds (``wide``) take a number
    up to 9999, their singular too, and end at a word's end («3 مكتبات» is no office)."""
    if not wide:
        return ((re.compile(_B + r"[وف]?" + COUNT + r"[ \t]+(?P<noun>" + plural + r")(?P<qual>(?:[ \t]+[^\s\d،.؛:()]+){0,3})"), False),
                (re.compile(_B + r"[وف]?(?P<noun>" + dual + r")(?P<qual>(?:[ \t]+[^\s\d،.؛:()]+){0,3})"), True))
    # Arabic ب immediately before a numeral in a bed count («بـ١٧٠ سرير»).
    prefix = r"[وف]?(?:ب(?=\d))?" if bed else r"[وف]?"
    out = [(re.compile(_B + prefix + _COUNT_WIDE + r"[ \t]+(?P<noun>" + plural + ("|" + single if single else "")
                       + r")(?![\w])(?P<qual>(?:[ \t]+[^\s\d،.؛:()]+){0,3})"), False)]
    if dual:
        out.append((re.compile(_B + r"[وف]?(?P<noun>" + dual + r")(?![\w])(?P<qual>(?:[ \t]+[^\s\d،.؛:()]+){0,3})"), True))
    return tuple(out)


def _counted(reader):
    _totals(reader)
    for wide, (family, plural, dual, single) in [(False, k + (None,)) for k in _COUNTED] + [(True, k) for k in _MORE_COUNTED]:
        if family in ("bedroom", "bathroom"):
            continue      # the building's bedrooms and bathrooms are added up whole (_totals)
        for pattern, is_dual in _count_patterns(plural, dual, single, wide, bed=family == "bed"):
            for m in pattern.finditer(reader.low):
                if family == "bed" and re.match(r"[وف]?ب\d", m[0]):
                    subject = _HOSPITAL_BEDS.search(reader.low, max(0, m.start() - 64), m.start())
                    after = reader.low[m.end("noun"):m.end("noun") + 24]
                    if not subject or reader.negated(subject.start()) or re.match(r"\s+(?:في\s+كل|لكل)\s", after):
                        continue
                if wide and not is_dual and _COMPOUND_BEFORE.search(reader.low[max(0, m.start() - 14):m.start()]):
                    continue
                n = 2 if is_dual else _count(m.group("n"))
                around = reader.low[max(0, m.start() - 30):m.end() + 30]
                if not n or reader.negated(m.start()) or _PER_FLAT.search(around) \
                        or _SIZED_AFTER.match(reader.low[m.end():m.end() + 60]) \
                        and (not wide or _size_holds(reader, family, n, m.start(), m.end() + 60)):
                    continue      # per flat, or the count of a stated size (its size row holds it)
                qual = []
                for word in m.group("qual").split():
                    if word in _QUAL_STOP or word.startswith("و") and len(word) > 3 and word[1:] in _QUAL_STOP:
                        break
                    qual.append(word)
                words = _tokens(" ".join(qual))
                if family == "bathroom" and any(re.search(r"مشترك|خاص|ضيوف|ماستر|رئيسي", w) for w in words):
                    continue      # shared or private: not a total the design can be counted against
                if re.match(r"\s*(?:\S+\s+)?(?:ال)?(?:اخر|اخري|اخريان|اخريين|اخرتان|اخرتين|اضافي)", m.group("qual")):
                    continue      # «دورتا مياه أخريان»: more besides one named before, not a total
                if family == "clinic":
                    name = ["عياده"] + words
                    said = ""
                    if qual:
                        first = m.start("qual") + m.group("qual").index(qual[0])
                        last = m.start("qual") + m.group("qual").index(qual[-1]) + len(qual[-1])
                        said = reader.original(first, last)
                    label = "عدد العيادات" + ((" «" + said + "»") if said else "")
                    reader.add("stated_room_count", m.start(), m.end(), label, str(n), n,
                               words=name, level=reader.level_at(m.start()))
                    continue
                if family in ("bedroom", "majlis", "kitchen", "living") and words:
                    words = []    # «غرف نوم للأبناء»: the family is counted whole
                level = reader.level_at(m.start())
                # A continuous brief may introduce each floor in its own clause.
                # Two offices downstairs do not exclude a manager's office upstairs.
                if family == "office":
                    clause = reader.low[_sentence_of(reader.low, m.start())[0]:m.start()]
                    if not re.search(r"اجمالي|مجموع|في المبني|المبني كله", clause):
                        level = dict(_HEADERS).get(_inline_floor(reader.low, m.start()), level)
                reader.add("stated_room_count", m.start(), m.end("noun") if wide else m.end(), _PLURAL[family], str(n), n,
                           marks=wide, family=family, level=level)


# ── kitchens named apart (plan B8, G-20) ─────────────────────────────────────
# «مطبخ رئيسي ومطبخ خدمة»، «مطبخ مفتوح ومطبخ مغلق»، «مطبخ داخلي صغير، ومطبخ خارجي»: each
# kitchen named by its kind is one more kitchen, though no number is said. An adjective
# agrees with its kitchen («مطبخ رئيسي»، «المطبخ الرئيسي»); «المطبخ مفتوح» says how the one
# kitchen is. A noun follows a bare kitchen («مطبخ خدمة»، «مطبخ التحضير»). Each kind is
# counted once, whatever its spelling.
_KITCHEN_KINDS = {"رئيسي": "رئيسي", "اساسي": "رئيسي", "تحضيري": "تحضير", "خدمي": "خدمه", "خارجي": "خارجي",
                  "داخلي": "داخلي", "مفتوح": "مفتوح", "مغلق": "مغلق", "خدمه": "خدمه", "تحضير": "تحضير"}
_KITCHEN_ADJ = r"رئيسي|اساسي|تحضيري|خدمي|خارجي|داخلي|مفتوح|مغلق"
_KITCHEN_NOUN = r"خدمه|تحضير"
_NAMED_KITCHEN = re.compile(
    _B + r"[وب]?(?:المطبخ\s+ال(?P<a1>" + _KITCHEN_ADJ + r")"
    r"|مطبخ\s+(?:(?P<a2>" + _KITCHEN_ADJ + r")|(?:ال)?(?P<n>" + _KITCHEN_NOUN + r")))" + _E)


def _named_kitchens(reader):
    """A kitchen count from the kitchens a brief names by kind, where it says no number:
    two kinds or more. With an outdoor kitchen among them the design's outdoor kitchens
    count too (``also``: a room drawn as one is still one of the kitchens asked for)."""
    if any(r["metric"] == "stated_room_count" and r.get("family") == "kitchen" for r in reader.rows):
        return
    kinds, spans = {}, []
    for m in _NAMED_KITCHEN.finditer(reader.low):
        if reader.negated(m.start()) or _in_a_flat(reader.low, m.start(), m.end()):
            continue
        kind = _KITCHEN_KINDS[m.group("a1") or m.group("a2") or m.group("n")]
        kinds.setdefault(kind, reader.level_at(m.start()))
        spans.append((m.start(), m.end()))
    if len(kinds) < 2:
        return
    levels = set(kinds.values())
    start, end = spans[0][0], spans[-1][1]
    if end - start > 120:
        end = spans[0][1]
    reader.add("stated_room_count", start, end, _PLURAL["kitchen"], str(len(kinds)), len(kinds), family="kitchen",
               level=levels.pop() if len(levels) == 1 else None,
               also=["outdoor_kitchen"] if "خارجي" in kinds else None)


# ── the bedrooms and bathrooms a brief asks for, added up (FV-1, 2026-12-08) ──
# Phone audit: «الأرضي: … ودورة مياه للضيوف وغرفة سائق بحمام. الأول: غرفة نوم رئيسية
# بحمامها، وثلاث غرف نوم، وحمامين.» was read as 3 bedrooms and 2 bathrooms, and a design
# of the 4 bedrooms and 5 bathrooms the owner means was refused. A count is every room of
# its kind the brief names, each once:
# - bedrooms: a numbered group («ثلاث غرف نوم»، «غرفتا نوم») and each bedroom named beside
#   it: «غرفة نوم رئيسية … وثلاث غرف نوم» is 4, and «ماستر + ٣ غرف» and «غرفة نوم رئيسية
#   وغرفتين» read the bare «غرف» after the master as bedrooms. One named inside the group
#   («منها رئيسية»، «إحداها ماستر»، «بما فيها»، «:») is one of them. A staff room («غرفة
#   سائق»، «غرفة خادمة»، «غرفة نوم للعاملة») is never a family bedroom.
# - bathrooms, as the review counts them (FAMILIES["bathroom"]: WCs and en-suites too):
#   every bathroom and WC the brief names, «حمامين» 2, «٣ حمامات» 3, «بحمام»/«بحمامها»/
#   «حمام خاص» 1, «دورة مياه للضيوف» 1, a staff room's own bath too. As before, there is a
#   row only where an unqualified number is said («حمامين»، «٣ حمامات»).
# A count said as a minimum («على الأقل ٤ غرف نوم»), or one whose words leave the total open
# (a master named in a sentence before the count may be one of the group; «حمامات»
# unnumbered; «كل غرفة بحمام»), is a lower bound (bound "min"): more rooms keep it, fewer do not. An
# approximate one («حوالي ٤ غرف نوم») is "about": a difference is noted, never blocking.
# Two different numbers for the same rooms are still neither read (_settle_counts).
# public/app/core/brief-program.mjs (roomTotals) reads the same words alike.
STAFF_WORDS = (r"سائق|سواق|خادم|(?<![\w])(?:ال|لل)?خدم(?![\w])|(?<![مت])عامل|شغال|حارس|ناطور|مربي"
               r"|\b(?:maid|driver|guard|nanny|staff|servant)")
_STAFF = re.compile(STAFF_WORDS)
_SENTENCE = re.compile(r"(?<!\d)\.|\.(?!\d)|[\n؛؟!]")
_TOTAL_SAID = re.compile(r"(?:مجموع|اجمالي|الاجمالي|بالمجموع|بالاجمال|total)\S*(?:\s+(?:عدد\s+)?(?:ال)?(?:حمامات|دورات\s+(?:ال)?مياه))?"
                         r"\s*[:=]?\s*(?:عدد\s+)?$")
# «و6 دورات مياه بالمجموع»، «والمجموع 4 غرف نوم و5 حمامات» (study corpus 2026-12-10).
_TOTAL_AFTER = re.compile(r"^\s*(?:بالمجموع|بالاجمال|اجمالا|في\s+المجموع|in\s+total|total)(?![\w])")
# «الأرضي … و3 غرف نوم، والأول 3 غرف نوم»: a clause headed by its floor (villas-06).
_INLINE_FLOOR = re.compile(r"(?:^|[.،,:؛\n]\s*)و?(?:ال)?(?:(?:دور|طابق)\s+(?:ال)?)?(?P<o>ارضي|اول|ثاني|ثالث|رابع|خامس|علوي)(?![\w])")
# A line that heads a section of the brief: numbered («4. …», «- …») or opening with a
# floor («الدور الأرضي — …»). The floor it names holds the counts said in its section
# (_section_floor); brief-program.mjs SECTION_HEAD mirrors it.
_SECTION_HEAD = re.compile(r"(?:^|\n)[ \t]*(?P<mark>[-*•]|\d{1,2}\s*[.)\-])?[ \t]*(?:(?:ال)?(?:دور|طابق)\s+(?:ال)?"
                           r"(?P<o>ارضي|اول|ثاني|ثالث|رابع|خامس|علوي)(?![\w]))?")
_TOTAL_HEADS = re.compile(r"(?:مجموع|اجمالي|الاجمالي|total)\S*\s*[:=]?\s*(?:\d{1,3}|" + _WORD + r")\s+غرف\s+(?:ال)?نوم"
                          r"\s*[،,]?\s*و?\s*$")
_AT_LEAST_BEFORE = re.compile(r"(?:علي\s+(?:ال)?اقل|لا\s+(?:يقل|تقل)\s+(?:عن\s+)?|(?:ك)?(?:ال)?حد\s+(?:ال)?ادني"
                              r"|at\s+least|minimum(?:\s+of)?)\s*[:=]?\s*$")
_AT_LEAST_AFTER = re.compile(r"^\s*(?:علي\s+(?:ال)?اقل|كحد\s+(?:ال)?ادني|(?:ف|او\s+|و)(?:ما\s+)?(?:اكثر|فوق)(?![\w])"
                             r"|at\s+least|or\s+more|minimum)")
_ABOUT_BEFORE = re.compile(r"(?:حوالي|تقريبا|نحو|قرابه|تقارب|approximately|about|around)\s*$")
_ABOUT_AFTER = re.compile(r"^\s*(?:تقريبا|approximately)")
_INSIDE_AFTER = re.compile(r"(?<![\w])(?:منها|منهم|احداها|احدها|احداهما|احدهما|ضمنها|بينها|بما\s+في(?:ها|هم|ه)?|شامل\S*|تشمل|يشمل|including)(?![\w])"
                           r"|^[^\S\n]*(?:[^\s:(،,.]+[^\S\n]*){0,2}[:(]")    # «٣ حمامات: …»، «ثلاث غرف نوم كالتالي:»
_INSIDE_BEFORE = re.compile(r"(?:من\s+ضمن|ضمن|من\s+بين|(?<![\w])من|(?<![\w])احدي|(?<![\w])احد)\s*$")
_JOINED = re.compile(r"(?:\+|[،,]|(?<![\w])[وف]|(?<![\w])مع|(?<![\w])زائد|اضافه\s+(?:الي|ل)|(?<![\w])and)\s*$")
_OTHER_QUAL = re.compile(r"^\s*(?:[^\sو]\S*\s+)?(?:ال)?(?:اخر|اخري|اخريات|اخريان|اخريين|اخرتان|اخرتين|اضافي\S*)(?![\w])")
# FB-05 (D1-09): «كل شاليه غرفتين نوم»، «لكل فيلا 4 غرف» are one unit's rooms, like a flat's.
_PER_FLAT = re.compile(r"(?:ل|في\s+)?كل\s+(?:شق|شالي|فيلا|فله|استوديو)|لل(?:شق|شالي)|per\s+(?:unit|flat|chalet|villa)")
# «كل شقة: غرفة نوم رئيسية بحمامها وثلاث غرف نوم وحمامين»: a flat's part of the brief runs
# from «كل شقة» to the end of its sentence, or to a floor scope before that (brief-program.mjs
# flatSpans); its counts are the flat's, however far from «كل شقة» they are said.
_FLAT_FLOOR = re.compile(r"(?:(?:في|ل|ب)\s*)?كل\s+(?:دور|طابق)|[بل]الدور|[بل]الطابق|في\s+(?:الدور|الطابق)")
_EACH_ROOM = re.compile(r"(?<![\w])(?:ل?كل|جميع)\s+(?:ال)?غرف|كل\s+(?:واحده|منها|منهم)")
_BED_GROUP = re.compile(_B + r"(?P<p>[وفب])?" + COUNT + r"(?:[ \t]+|(?<=\d))غرف(?:ه)?\s+(?:ال)?نوم" + _E)      # «بأربع غرف نوم»
_BED_PAIR = re.compile(_B + r"(?P<p>[وف])?(?:غرفتا|غرفتي|غرفتان|غرفتين)\s+(?:ال)?نوم" + _E)
# «ماستر + ٣ غرف», «غرفة نوم رئيسية وغرفتين»: rooms counted right after a bedroom named.
_BED_BARE = re.compile(_B + r"(?P<p>[وف])?(?:" + COUNT + r"[ \t]+غرف|(?P<two>غرفتين|غرفتان|غرفتا|غرفتي))(?!\s+(?:ال)?نوم)" + _E)
_BARE_AFTER = re.compile(r"(?:\s*بحمام\S*(?:\s+(?:خاص|ملحق|داخلي)\S*)?)?(?:\s*(?:\+|،|,|و|مع|زائد))*\s*")
_BARE_TAIL = re.compile(r"(?:\s*$|\s*[.،,؛:)+]|\s+و|\s+ب|\s+(?:لل|ال)?(?:اولاد|ابناء|بنات|اطفال|ضيوف|عاديه|ثانويه"
                        r"|اخري|اضافيه|نوم)(?![\w]))")
_MASTER_AFTER = re.compile(r"(?:[ \t]+(?:ال)?(?:ماستر|رئيسي\S*|master))?")
_BED_ONE = re.compile(
    r"(?<![\w])(?P<p>[وب])?(?P<w>(?:ال)?غرفه\s+(?:ال)?نوم(?:\s+(?:ال)?(?:ماستر|رئيسي\S*))?"
    r"|(?:ال)?غرفه\s+(?:ال)?(?:ماستر|رئيسي\S*)|(?:ال)?جناح\s+(?:ال)?(?:رئيسي\S*|ماستر|نوم\S*)"
    r"|(?:ال)?ماستر(?:\s+(?:بيد\s*)?روم)?|master(?:\s+(?:bed)?room)?)(?![\w])")
_BED_PLURAL = re.compile(r"(?<![\w])[وب]?غرف\s+نوم(?![\w])")
_NOT_A_BEDROOM_BEFORE = re.compile(r"(?:حمام|مياه|ملابس|دولاب|خزانه|تواليت|مغسله|ممر|مدخل|باب)\s+$")
_BATH_GROUP = re.compile(_B + r"(?P<p>[وفب])?" + COUNT + r"(?:[ \t]+|(?<=\d))(?:حمامات|دورات\s+(?:ال)?مياه)" + _E)
_BATH_PAIR = re.compile(_B + r"(?P<p>[وفب])?(?:حمامين|حمامان|(?:دورتا|دورتي|دورتين|دورتان)\s+(?:ال)?مياه)" + _E)
# «المجموع غرفة نوم واحدة»، «المجموع 12 حمامًا ودورة مياه»: a whole of one, or of eleven and more,
# said as Arabic says it (the lines step 1's boxes are sent as). Anywhere else one room named is _BED_ONE's.
_WHOLE_ALONE = {"bedroom": re.compile(_B + r"غرفه\s+نوم\s+واحده" + _E),
                "bathroom": re.compile(_B + r"(?:حمام\s+واحد|دوره\s+مياه\s+واحده|" + COUNT + r"\s+حماما(?:\s+ودوره\s+مياه)?)" + _E)}
_BATH_ONE = re.compile(r"(?<![\w])(?P<p>[وب]|لل)?(?P<w>(?:ال)?حمام(?:ها|ه|هم|هما)?|(?:ال)?دوره\s+(?:ال)?مياه"
                       r"|(?:ال)?تواليت|wc|toilet)(?![\w])")
_BATH_PLURAL = re.compile(r"(?<![\w])[وب]?(?:حمامات|دورات\s+(?:ال)?مياه)(?![\w])")
_NOT_A_BATHROOM_AFTER = re.compile(r"^\s+(?:ال)?(?:سباحه|بخار|مغربي|تركي)")
_QUALIFIED_BATH = re.compile(r"مشترك|خاص|ضيوف|ماستر|رئيسي")

# «دورتا مياه للزوار إحداهما مهيأة» does not cap the building's WCs.
# Only a direct qualifier identifies the users. «للزوار والموظفين»
# gives a joint count and makes no claim about either group's share.
# Mirrored in brief-program.mjs (wcUse, wcCounts).
_VISITORS = r"زوار|ضيوف|عملاء|زبائن"
_EMPLOYEES = r"موظفين|موظفات|عاملين|عاملات|عمال|طاقم"
_WC_USER = r"(?:لل|ال|ل)?(?:(?P<visitor_wc>" + _VISITORS + r")|(?P<staff_wc>" + _EMPLOYEES + r"))(?!\w)"
_WC_FOR = re.compile(r"[ \t]+" + _WC_USER)
_WC_SHARED = re.compile(r"[ \t]*(?:و|او|/)[ \t]*" + _WC_USER)
_WC_FOR_ACCESS = r"لذوي[ \t]+(?:ال)?(?:اعاقه|احتياجات[ \t]+(?:ال)?خاصه)"
_WC_ACCESS = r"(?:(?:مهياه?|مهيئه?)(?:[ \t]+" + _WC_FOR_ACCESS + r")?|(?:مخصصه?[ \t]+)?" + _WC_FOR_ACCESS + r")"
_WC_ONE = re.compile(r"[ \t]*[،,]?[ \t]*(?:احداهما|احداها|احدهما|احدها|من(?:[ \t]+ضمن)?ه(?:ا|ما)[ \t]+واحده?|واحده?[ \t]+منه(?:ا|ما))"
                     r"[ \t]+" + _WC_ACCESS + r"(?!\w)")
_WC_NOT_WANTED = re.compile(r"[ \t]+(?:غير|مو|مب|مش|ليستا|ليسا)[ \t]+(?:مطلوب|ضروري|لازم)ت?(?:ان|ين)(?!\w)")
_WC_FAMILIES = {"visitor_wc", "staff_wc"}
_WC_ACCESS_SHOWN = "، مطلوب تحديد واحدة مهيأة. يلزم فحص سهولة الوصول هندسيًا"


def _wc_use(low, end):
    user = _WC_FOR.match(low, end)
    if user and not _WC_SHARED.match(low, user.end()):
        access = _WC_ONE.match(low, user.end())
        return user.lastgroup, (access or user).end(), bool(access)
    return None


def _wc_excluded(reader, start, stop):
    # A following item can be optional independently («للزوار، ومخزن اختياري»).
    after = re.split(r"[،,.;؛!؟?\n]|[ \t]+و(?=\w)", reader.low[stop:stop + 30], maxsplit=1)[0]
    return (_NOT_NEEDED.match(after) or _LATER.match(after) or _WC_NOT_WANTED.match(after)
            or re.search(r"(?<!\w)لم[ \t]+(?:اطلب|نطلب)[ \t]+$", reader.low[max(0, start - 16):start]))


def _wc_counts(reader, level, groups):
    """Keep a numbered audience separate from the whole and from the other audience.
    Include its explicit counterpart («ودورة مياه للعاملين»), never an unqualified WC."""
    low, uses = reader.low, {}

    def keep(start, end, n, use):
        family, stop, access = use
        bound = _bound(low, start, stop) or _bound(low, start, end)
        uses.setdefault(family, []).append((start, stop, n, bound, access))

    for g in groups:
        if g.wc:
            keep(g.start, g.end, g.n, g.wc)
    if not uses:
        return
    numbered = set(uses)
    for m in _named(reader, level, _BATH_ONE, lambda m: not _not_the_buildings(reader, m.start(), m.end(), sized=False)):
        use = _wc_use(low, m.end())
        if use and use[0] not in numbered and not _definite(m.group("w")) and not _wc_excluded(reader, m.start(), use[1]):
            keep(m.start(), m.end(), 1, use)
    for family, items in uses.items():
        if len({item[2] for item in items}) > 1:
            reader.conflicts.append((family, level, [(a, b) for a, b, *_ in items]))
            continue
        start, end, n, bound, access = max(items, key=lambda item: item[4])
        shown = "نحو %d" % n if bound == "about" else "%d على الأقل" % n if bound == "min" else str(n)
        label = _PLURAL[family] + (" في " + floor_name(level) if level is not None else "")
        reader.add("stated_room_count", start, end, label, shown + (_WC_ACCESS_SHOWN if access else ""),
                   n, family=family, level=level, bound=bound, accessible_one=access or None, marks=True)


@functools.lru_cache(maxsize=4)
def _sentence_ends(low):
    return [m.start() for m in _SENTENCE.finditer(low)]            # each is one mark


def _sentence_of(low, pos):
    ends = _sentence_ends(low)
    at = bisect_left(ends, pos)
    return ends[at - 1] + 1 if at else 0, ends[at] if at < len(ends) else len(low)


def _qual(low, end):
    """The words after a count up to its next item («و…», _QUAL_STOP)."""
    qual = []
    for word in re.match(r"(?:[ \t]+[^\s\d،.؛:()]+){0,3}", low[end:]).group(0).split():
        if word in _QUAL_STOP or word.startswith("و"):
            break
        qual.append(word)
    return " ".join(qual)


def _bound(low, start, end):
    """"min" for a count said as a minimum, "about" for an approximate one, else None."""
    before, after = low[max(0, start - 28):start], low[end:end + 24]
    if _AT_LEAST_BEFORE.search(before) or _AT_LEAST_AFTER.match(after):
        return "min"
    if _ABOUT_BEFORE.search(before) or _ABOUT_AFTER.match(after):
        return "about"
    return None


def _not_the_buildings(reader, start, end, sized=True):
    """A count of one flat, a ruled-out one, or (``sized``) the count of a stated size
    (its size row holds it): none is a count of the building."""
    low = reader.low
    return reader.negated(start) or _in_a_flat(low, start, end) or (
        sized and bool(_SIZED_AFTER.match(low[end:end + 60])))


def _in_a_flat(low, start, end):
    if _PER_FLAT.search(low[max(0, start - 30):end + 30]):
        return True
    flats = [floor for flat, floor in _flats_said(low, *_sentence_of(low, start)) if flat <= start]
    return bool(flats) and flats[-1] > start


@functools.lru_cache(maxsize=64)
def _flats_said(low, begin, end):
    """In one sentence: where each «كل شقة» ends, and where the floor said next after it does."""
    out = []
    for flat in _PER_FLAT.finditer(low, begin, end):
        floor = _FLAT_FLOOR.search(low, flat.end(), end)
        out.append((flat.end(), floor.end() if floor else math.inf))
    return out


class _Group:
    def __init__(self, start, end, n, joined, qual, wc=None):
        self.start, self.end, self.n, self.joined, self.qual = start, end, n, joined, qual
        self.wc = wc


class _One:
    def __init__(self, m, definite):
        self.start, self.end, self.definite, self.joined = m.start(), m.end(), definite, m.group("p") in ("و", "ب")
        self.word = m.group("w")


def _bedroom_named(reader, m):
    """True when ``m`` (_BED_ONE) names one family bedroom, not a staff room, a ruled-out
    room, a flat's own room, or the bathroom or dressing of a bedroom («حمام الماستر»)."""
    low = reader.low
    return not (_STAFF.search(re.split(r"[،,.\n]", low[m.end():m.end() + 16])[0])
                or _NOT_A_BEDROOM_BEFORE.search(low[max(0, m.start() - 12):m.start()])
                or _not_the_buildings(reader, m.start(), m.end(), sized=False))


def _definite(word):
    return word.startswith("ال") or word.startswith("غرفه ال")


def _groups(reader, family):
    """The numbered groups of ``family`` in the brief, in order."""
    low, out = reader.low, []
    patterns = ((_BED_GROUP, None), (_BED_PAIR, 2)) if family == "bedroom" else ((_BATH_GROUP, None), (_BATH_PAIR, 2))
    for pattern, two in patterns:
        for m in pattern.finditer(low):
            n = two or _count(m.group("n"))
            if n and not _not_the_buildings(reader, m.start(), m.end()):
                use = _wc_use(low, m.end()) if family == "bathroom" else None
                if not use or not _wc_excluded(reader, m.start(), use[1]):
                    out.append(_Group(m.start(), m.end(), n, m.group("p") == "و", _qual(low, m.end()), use))
    for m in _WHOLE_ALONE[family].finditer(low):
        group = _Group(m.start(), m.end(), _count(m.groupdict().get("n") or "1"), False, "")
        if _total_said(low, group) and not _not_the_buildings(reader, m.start(), m.end()):
            out.append(group)
    if family == "bedroom":
        named = [m for m in _BED_ONE.finditer(low) if _bedroom_named(reader, m)]
        for m in _BED_BARE.finditer(low):
            n = 2 if m.group("two") else _count(m.group("n"))
            last = next((o for o in reversed(named) if o.end() <= m.start()), None)
            if n and last is not None and _BARE_AFTER.fullmatch(low[last.end():m.start()] + ("و" if m.group("p") else "")) \
                    and _BARE_TAIL.match(low[m.end():m.end() + 14]) and not _not_the_buildings(reader, m.start(), m.end()):
                out.append(_Group(m.start(), m.end(), n, True, _qual(low, m.end())))
    return sorted(out, key=lambda g: g.start)


def _relation(low, group, one, family):
    """How a room named once stands to a numbered group: "added" (one more beside it),
    "inside" (one of the group) or "open" (either)."""
    if _sentence_of(low, one.start) != _sentence_of(low, group.start):
        if one.definite:
            return "inside"              # «غرفة النوم الرئيسية …» elsewhere: one already counted
        if family == "bathroom":
            return "added"               # a bath goes with its room («غرفة سائق بحمام»): one more
        # «أربع غرف نوم. غرفة نوم رئيسية 5 × 5»: one of the four described; named before
        # the count in another sentence, it may be one of them or one more.
        return "inside" if one.start > group.start else "open"
    if one.end <= group.start:           # named before the group
        if _INSIDE_BEFORE.search(low[one.end:group.start]):
            return "inside"              # «غرفة ماستر من ضمن ٤ غرف نوم»
        return "added" if group.joined or _JOINED.search(low[one.end:group.start]) else "open"
    gap = low[group.end:one.start]
    if _INSIDE_AFTER.search(gap):
        return "inside"                  # «ثلاث غرف نوم منها رئيسية»، «٣ حمامات: …»
    if one.definite:
        return "open"                    # «ثلاث غرف نوم، والرئيسية بحمام»
    return "added" if one.joined or _JOINED.search(gap) else "open"


# A programme with two named flats on *each* floor. Only two distinct
# section headings, never a passing comparison with the other apartment.
_FLAT_SECTION = re.compile(r"(?m)(?:^|[.؛،:])[ \t]*[-•*]?[ \t]*و?الشقه[ \t]+(الاماميه|الخلفيه)(?!\w)")
_FLAT_END = re.compile(r"(?m)^[ \t]*(?:الدور|الطابق|الادوار|الطوابق|الواجهه|المجموع|الاجمالي)(?!\w)")


def _flat_sections(low):
    if "الاماميه" not in low or "الخلفيه" not in low:
        return {}
    sections = list(_FLAT_SECTION.finditer(low))
    if len(sections) != 2 or sections[0][1] == sections[1][1]:
        return {}
    units = [m for pattern in (_UNITS_FLATS_FIRST, _UNITS_FLOOR_FIRST)
             for m in pattern.finditer(low[:sections[0].start()])]
    if len(units) != 1 or not units[0]["two"]:
        return {}
    at = units[0].start()
    if _NEGATED.search(low[max(0, at - 18):at]):
        return {}
    end = _FLAT_END.search(low, sections[1].end())
    return {m[1]: (m.end(), stop) for m, stop in zip(sections, (sections[1].start(), end.start() if end else len(low)))}


def _flat_bedrooms(reader):
    """Only substitute explicit, unambiguous programmes for the whole-building
    reading. A separate building total, bound or conflicting count keeps its
    original treatment. A master suite and its own bedroom describe one bed."""
    low = reader.low[:reader.owner_end]
    sections = _flat_sections(low)
    if not sections:
        return []
    groups = _groups(reader, "bedroom")
    named = [m for m in _BED_ONE.finditer(low) if _bedroom_named(reader, m)]
    if any(not any(a <= pos < b for a, b in sections.values())
           for pos in [g.start for g in groups] + [m.start() for m in named]):
        return []
    out = []
    for side, (a, b) in sections.items():
        counts = [g for g in groups if a <= g.start < b]
        names = [m for m in named if a <= m.start() < b]
        if len(counts) == 1:
            g = counts[0]
            if _total_said(low, g) or _bound(low, g.start, g.end):
                return []
            extra = _OTHER_QUAL.match(low[g.end:g.end + 30])
            if not names and not extra:
                out.append((side, g.start, g.end, g.n))
                continue
            if not names or names[-1].end() > g.start or not extra:
                return []
            if len(names) > 1 and not (len(names) == 2 and "جناح" in names[0].group()
                    and re.search(r"(?:يحتوي|يشتمل)\s+علي\s*$", low[names[0].end():names[1].start()])):
                return []
            out.append((side, names[0].start(), g.end + extra.end(), g.n + 1))
        elif not counts and len(names) == 2 and re.search(r"رئيسي|ماستر", names[0].group()):
            second = re.match(r"\s+(?:ال)?ثانيه(?!\w)", low[names[1].end():b])
            if not second:
                return []
            out.append((side, names[0].start(), names[1].end() + second.end(), 2))
        else:
            return []
    return out


def _rear_majlis(low, mentions):
    """A clear rear-flat exclusion is either explicit or in the same sentence
    as the header. A second mention in that section still needs a decision."""
    rear = _flat_sections(low).get("الخلفيه")
    if not rear:
        return None
    mentions = [m for m in mentions if m[0] == "majlis" and rear[0] <= m[1] < rear[1]]
    if len(mentions) != 1 or mentions[0][3] != "unclear":
        return None
    start, end = mentions[0][4:]
    exclusion = re.fullmatch(r"(?:لا\s+(?:احتاج|اريد)|بدون|بلا)\s+(?:ال)?مجلس(?:\s+ضيوف)?"
                             r"(?:\s+منفصلا?)?(\s+(?:في\s+|ل)هذه\s+الشقه)?", low[start:end])
    if exclusion and (exclusion[1] or not re.search(r"[.\n؛]", low[rear[0]:start])):
        return start, end


def _totals(reader):
    """One requested row per floor (by the brief's floor headers) for the bedrooms and
    one for the bathrooms the brief asks for (see above), in the owner's own words: the
    form's values after «نوع المشروع:» are requirement rows of their own (villaRows,
    programRows, a «عدد غرف النوم: 4» line each), so its summary line is not read again."""
    for family, read in (("bedroom", _bedrooms), ("bathroom", _bathrooms)):
        if family == "bedroom":
            scoped = _flat_bedrooms(reader)
            if scoped:
                for side, start, end, n in scoped:
                    front = side == "الاماميه"
                    label = "عدد غرف النوم في الشقة " + ("الأمامية" if front else "الخلفية") + " بكل دور"
                    reader.add("stated_room_count", start, end, label, str(n), n, family=family,
                               flat_scope="front" if front else "rear")
                continue
        by_level = {}
        for g in _groups(reader, family):
            if g.start >= reader.owner_end:
                continue
            by_level.setdefault(reader.level_at(g.start), []).append(g)
        for level, groups in by_level.items():
            if family == "bathroom":
                _wc_counts(reader, level, groups)
            found = read(reader, level, groups)
            if found is None:
                continue
            n, bound, start, end = found
            shown = "نحو %d" % n if bound == "about" else "%d على الأقل" % n if bound == "min" else str(n)
            reader.add("stated_room_count", start, end, _PLURAL[family], shown, n, family=family, level=level,
                       bound=bound)


def _named(reader, level, pattern, keep):
    return [m for m in pattern.finditer(reader.low)
            if m.start() < reader.owner_end and reader.level_at(m.start()) == level and keep(m)]


def _inline_floor(low, pos):
    """The floor named at the head of the clause ``pos`` is in («الأرضي …، والأول …»), in its
    sentence, else None."""
    start = _sentence_of(low, pos)[0]
    return next((m.group("o") for m in reversed(list(_INLINE_FLOOR.finditer(low, max(0, start - 1), pos)))), None)


def _section_floor(low, pos):
    """The floor whose section ``pos`` is in: «4. الدور الأرضي — …» heads every line up to
    the next numbered line, else None."""
    for m in reversed(list(_SECTION_HEAD.finditer(low, 0, pos))):
        if m.group("o"):
            return m.group("o")
        if m.group("mark"):
            return None
    return None


def _total_said(low, g):
    """True when the brief says the bathroom group ``g`` is the whole count: «المجموع 6
    حمامات»، «و6 دورات مياه بالمجموع»، «والمجموع 4 غرف نوم و5 حمامات»."""
    return bool(_TOTAL_SAID.search(low[max(0, g.start - 24):g.start]) or _TOTAL_AFTER.match(low[g.end:g.end + 20])
                or _TOTAL_HEADS.search(low[max(0, g.start - 48):g.start]))


# A singular guest *bedroom* with its own bath on another storey is
# additional to that storey's numbered bedrooms. A majlis is not a bedroom.
_GUEST_SLEEP = re.compile(r"(?<![\w])[وب]?(?:ال)?غرفه\s+(?:ال)?ضيف\s+(?:بحمام(?:ها)?|مع\s+حمام)(?![\w])")


_BEDROOMS = re.compile(r'^إجمالي غرف النوم: ([1-9][0-9]{0,3}) (?:غرفة|غرف) نوم\.$', re.M)


def villa_bedrooms(brief):
    """Only a single, intact answer from the whole-villa question."""
    if not isinstance(brief, str) or brief.count('إجمالي غرف النوم:') != 1:
        return None
    match = _BEDROOMS.search(brief)
    return int(match[1]) if match else None


def _bedrooms(reader, level, groups):
    low = reader.low
    # The villa answer is a building total. A smaller count in a floor
    # description is a subset. Competing whole-building numbers still need
    # clarification. Keep evidence anchored to the actual answer.
    if level is None and not reader.steps:
        total = villa_bedrooms(reader.brief)
        if total:
            answer = next((g for g in groups if g.n == total and low[:g.start].endswith("اجمالي غرف النوم: ")), None)
            if answer:
                partial = [g for g in groups if g is not answer]
                def on_floor(g):
                    line = low[_sentence_of(low, g.start)[0]:g.start]
                    return _inline_floor(low, g.start) or re.search(
                        r"(?<!\w)و?في (?:ال(?:دور|طابق) )?ال(?:ارضي|اول|ثاني|ثالث|علوي)(?!\w)", line)
                if (sum(g.n for g in partial) <= total and
                        all(on_floor(g) and not _total_said(low, g) for g in partial)):
                    return total, None, answer.start, answer.end
    more = [g for g in groups if _OTHER_QUAL.match(low[g.end:g.end + 30])]          # «… أخرى»
    counts = [g for g in groups if g not in more]
    # A bedroom named inside a numbered group, even one set aside as a stated size's
    # («و4 غرف نوم ماستر … كل غرفة 5 × 6 م»: four masters), is one of that group.
    spans = [(g.start, g.end) for g in groups] + [
        (m.start(), m.end() + len(_MASTER_AFTER.match(low, m.end()).group(0))) for p in (_BED_GROUP, _BED_PAIR) for m in p.finditer(low)]
    ones = [_One(m, _definite(m.group("w"))) for m in _named(
        reader, level, _BED_ONE, lambda m: _bedroom_named(reader, m)
        and not any(a < m.end() and m.start() < b for a, b in spans))]
    whole = [g for g in counts if _total_said(low, g)]
    if len({g.n for g in whole}) == 1 and all(
            g in whole or (_bound(low, g.start, g.end) and g.n <= whole[0].n) for g in counts):
        counts = whole[:1]               # «4 غرف نوم على الأقل … المجموع 5 غرف نوم»: five meet both
    floors = [_inline_floor(low, g.start) for g in counts]
    apart = len(counts) > 1 and None not in floors and len(set(floors)) == len(counts)
    if counts:
        if not apart and len({g.n for g in counts}) > 1:
            ns = sorted(g.n for g in counts)          # «4 غرف نوم: الأرضي غرفتين والأول غرفتين» adds up
            # He is asked only when one count is said as the whole («المجموع ٤ غرف نوم») and
            # the others do not add up to it. Counts each in its own floor's section («4. الدور
            # الأرضي — … بثلاث غرف نوم»، «5. الدور الأول — … إجمالي هذا الدور أربع غرف نوم»), a
            # flat's own («الدور الثاني لشقة مستقلة بثلاث غرف نوم») or a sized list's («غرفتا
            # النوم 3.7 × 3.5 م») are not read here, and not asked as a contradiction.
            sections = [floor or _section_floor(low, g.start) for floor, g in zip(floors, counts)]
            split = None not in sections and len(set(sections)) == len(counts)
            whole = any(_total_said(low, g) for g in counts)
            if whole and not split and ns[-1] not in (sum(ns[:-1]), sum(ns[:-1]) + len(ones)):
                reader.conflicts.append(("bedroom", level, [(g.start, g.end) for g in counts]))
            return None                  # two numbers for the same rooms: neither is read, he is asked (unclear_items)
        group = counts[0]
        relations = [(one, _relation(low, group, one, "bedroom")) for one in ones]
    elif more:
        group = more[0]
        relations = [(one, "added" if one.end <= group.start and not one.definite else "inside") for one in ones]
        if not any(how == "added" for _, how in relations):
            return None                  # «ثلاث غرف نوم أخرى» beside no bedroom named: not a total
    else:
        return None
    total, start, end, bound = group.n, group.start, group.end, _bound(low, group.start, group.end)
    # Only disjoint explicit floor clauses. A whole-house total, an
    # included room («منها»), or a repeated description must not be inflated.
    if len(counts) == 1 and floors[0] and not _total_said(low, group):
        guest = _named(reader, level, _GUEST_SLEEP,
                       lambda m: not _not_the_buildings(reader, m.start(), m.end(), sized=False))
        if len(guest) == 1:
            m = guest[0]
            floor = _inline_floor(low, m.start())
            gap = low[min(group.end, m.end()):max(group.start, m.start())]
            if (floor and floor != floors[0] and "علوي" not in (floor, floors[0])
                    and not (_INSIDE_BEFORE.search(gap) or _INSIDE_AFTER.search(gap))):
                total, start, end = total + 1, min(start, m.start()), max(end, m.end())
    open_ = False
    for g in counts[1:] if counts and apart else ():      # each floor's own, added up
        total, start, end = total + g.n, min(start, g.start), max(end, g.end)
    for g in more:
        if g is not group:
            total, start, end = total + g.n, min(start, g.start), max(end, g.end)
    for one, how in relations:
        if how == "added":
            total, start, end = total + 1, min(start, one.start), max(end, one.end)
        open_ = open_ or how == "open"
    # «وغرف نوم للضيوف» with no number beside the count: some more, how many unsaid.
    open_ = open_ or bool(_named(reader, level, _BED_PLURAL, lambda m: not any(
        g.start <= m.start() < g.end for g in groups) and not re.search(r"(?:\d|" + _WORD + r")\s*$", low[max(0, m.start() - 12):m.start()])
        and not _STAFF.search(low[m.end():m.end() + 16]) and not _not_the_buildings(reader, m.start(), m.end())))
    return total, bound or ("min" if open_ else None), start, end


def _bathrooms(reader, level, groups):
    low = reader.low
    counts = [g for g in groups if not (g.wc or (_QUALIFIED_BATH.search(g.qual) and not _WC_FOR.match(low, g.end))
                                        or _OTHER_QUAL.match(low[g.end:g.end + 30]))]
    # A further unnamed WC still matters («دورتا مياه للزوار وحمام آخر»).
    # It sets a minimum, never a ceiling on all the building's WCs.
    partial = not counts
    if partial:
        if len(groups) != 1 or not groups[0].wc:
            return None
        counts = groups
    said_total = [g for g in counts if not partial and _total_said(low, g)]
    if said_total:                       # «إجمالي الحمامات: 6»، «المجموع 6 حمامات»، «و6 دورات مياه بالمجموع»
        if len({g.n for g in said_total}) > 1:
            reader.conflicts.append(("bathroom", level, [(g.start, g.end) for g in said_total]))
            return None                  # two totals: neither is read, he is asked (unclear_items)
        g = said_total[0]
        return g.n, _bound(low, g.start, g.end), g.start, g.end
    # «حمامين … وثلاث حمامات»: the same count said twice, or the counts of two floors. The
    # larger is the least the brief asks for.
    open_ = partial or len(counts) > 1
    group = max(counts, key=lambda g: g.n)
    bound = next((b for b in (_bound(low, g.start, g.end) for g in counts) if b), None)
    # A count followed in its sentence by «منها …»، «بما فيها …»، «: …» holds what is named after it.
    inside = []
    for g in groups:
        tail_end = _sentence_of(low, g.start)[1]
        hit = _INSIDE_AFTER.search(low[g.end:tail_end])
        if hit:
            inside.append((g.end + hit.start(), tail_end))
    held = lambda pos: any(a <= pos < b for a, b in inside)
    total, start, end = group.n, group.start, group.end
    for g in groups:
        if g is not group and g not in counts and not held(g.start):
            total, start, end = total + g.n, min(start, g.start), max(end, g.end)
    for m in _named(reader, level, _BATH_ONE, lambda m: not any(g.start <= m.start() < g.end for g in groups)
                    and not _NOT_A_BATHROOM_AFTER.match(low[m.end():m.end() + 12])
                    and not _not_the_buildings(reader, m.start(), m.end(), sized=False) and not held(m.start())):
        if partial and _wc_use(low, m.end()):
            continue  # The expressly named counterpart is checked independently.
        if _EACH_ROOM.search(low[max(_sentence_of(low, m.start())[0], m.start() - 28):m.start()]):
            open_ = True                 # «كل غرفة بحمام»: as many as the rooms
            continue
        how = _relation(low, group, _One(m, _definite(m.group("w"))), "bathroom")
        if how == "added":
            total, start, end = total + 1, min(start, m.start()), max(end, m.end())
        open_ = open_ or how == "open"
    if partial and total == group.n:
        return None
    open_ = open_ or bool(_named(reader, level, _BATH_PLURAL, lambda m: not any(
        g.start <= m.start() < g.end for g in groups) and not held(m.start()) and not reader.negated(m.start())))
    return total, bound or ("min" if open_ else None), start, end


# Neither of these two looks for a number from inside one of more than 12 digits: a run of n digits
# was scanned n times (10,000 digits took 10 seconds; audit 25-12). No size or area is that long.
_AREA = re.compile(r"(?<!\d{12})(?P<n>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?:م\s*(?:2|²)|م²|متر(?:ا)?\s+مربع(?:ا)?|m2|m²)(?![\w])")
_COORD = re.compile(r"[سص]\s*" + NUM + r"\s*[–—-]\s*" + NUM + r"\s*،?")
_PRONOUN = re.compile(r"(?:مساحت(?:ه|ها))\s*(?:نحو|حوالي|تقريبا)?\s*$")
_LEAD = re.compile(r"(?:\s|ب?مساح\S*|نحو|حوالي|تقريبا|اجمالي\S*)+$")


# An explicitly stated total and a second count per courtyard can coexist.
# Never invent a total, choose a larger number or settle conflicting totals.
# Also read by statedRooms in brief-program.mjs.
_CLASS_COURTS = re.compile(
    r"(?:^|[،,:])\s*" + _COUNT_WIDE + r"\s+افنيه(?:\s+[ء-ي]{2,15}يه)?\s*[،,]\s*(?:في\s+كل|لكل)\s+فناء\s+"
    r"(?:(?:\d{1,2}|" + _WORD + r")\s+اضلاع\s+)?(?:(?:فيه|فيها|يضم|تضم)\s+)?$")


def _classroom_breakdown(reader, rows):
    if len(rows) != 2 or rows[0].get("family") != "classroom":
        return False
    total, part = rows
    start, end = total["source_span"]["end"], part["source_span"]["start"]
    if not 0 < end - start <= 192 or total["expected"] <= part["expected"]:
        return False
    if re.search(r"(?:في\s+كل|لكل)\s+\S+\s*$", plain(reader.brief[max(0, start - 56):total["source_span"]["start"]])):
        return False
    gap = plain(reader.brief[start:end])
    if re.search(r"[.؛!?؟\n]", gap):
        return False
    match = _CLASS_COURTS.search(gap)
    return bool(match and _count(match["n"]) * part["expected"] == total["expected"])


def _settle_counts(reader):
    """One row per counted kind and floor: repeats of one number are one row, and
    two different numbers for the same rooms are ambiguous, so neither is kept."""
    groups = {}
    for row in reader.rows:
        if row["metric"] == "stated_room_count":
            key = (row.get("family"), tuple(row.get("words") or ()), row.get("level"), row.get("flat_scope"))
            groups.setdefault(key, []).append(row)
    drop = set()
    for rows in groups.values():
        if len({r["expected"] for r in rows}) > 1 and not _classroom_breakdown(reader, rows):
            drop |= {id(r) for r in rows}
        else:
            drop |= {id(r) for r in rows[1:]}
    reader.rows = [r for r in reader.rows if id(r) not in drop]


# ── an area that is not one room's (study corpus, 2026-12-10) ────────────────
# «فيلا دورين بمسطح 362 م²»، «مسطحات البناء 382 م²»، «مستشفى عام 48,640 م²»، «فيلا
# مساحتها 850 م²»، «فندق … على مساحة 1,195 م²» state the building's floor area or the
# whole project's; «سطح أخضر 3,680 م²» is a planted roof and «34 وحدة من 26 إلى 44 م²» a
# range. Read as a room's area, each was compared with whatever room shares a word with
# it (71 of the study's 182 briefs). Each is a row of its own, told back as «غير مفحوصة
# بعد» (a note that does not block); a plot's area («على أرض 400 م²») stays the plot's.
OTHER_AREA = "stated_other_area_m2"
OTHER_AREA_LABEL = {"building": "مسطح البناء", "whole": "المساحة الإجمالية"}
_BUILT_AREA = re.compile(r"(?:(?<![\w])[وب]?(?:ال)?(?:مسطح(?:ات)?|مساحه|مساحات)\s+(?:ال)?(?:بناء|مبني|مباني)"
                         r"|(?<![\w])[وب]?(?:ال)?مسطح(?:ات)?)\s*(?:اجمالي\S*\s*)?(?:حوالي|نحو|تقريبا)?\s*$")
# The words a brief opens with before it names what is built («أبي فيلا…»، «تشطيب مكتب…»).
_OPENING = r"(?:(?:ابي|ابغي|ابغا|نبي|نبغي|نبغا|اريد|نريد|ودي|عندي|لدينا|لدي|مطلوب|المطلوب|تصميم|تشطيب|انشاء|بناء)\s+)*"
_PROJECT = re.compile(r"^\s*" + _OPENING + r"(?:\d+\s+)?(?:ال)?(?:فيلا|فيلتين|فلل|فله|بيت|منزل|قصر|عماره|عمائر|مبني|مباني|برج"
                      r"|برجين|ابراج|مشروع|مجمع|مقر|فرع|مركز|مصنع|مصانع|ورشه|مستودع|مستودعات|هنجر|مستشفي|طوارئ|عياده"
                      r"|عيادات|صيدليه|مختبر|مختبرات|روضه|حضانه|مدرسه|مكتبه|معهد|كليه|مسجد|جامع|مطعم|كافيه|مقهي|معرض"
                      r"|مول|متجر|محل|سوق|فندق|نزل|شقق|منتجع|شاليه|شاليهات|استراحه|تاون|دوبلكس|مكتب(?!\s*\d))(?![\w])")
# What the building holds starts here: an area after it is a room's («فيلا فيها مجلس 30 م²»).
_HOLDS = re.compile(r"(?<![\w])(?:فيه|فيها|بها|به|تضم|يضم|يحتوي|تحتوي|يتكون|تتكون|منها|تشمل|يشمل)(?![\w])")
_WHOLE_CUE = re.compile(r"(?:مساحت(?:ه|ها)|(?<![\w])(?:[وب]|علي\s+)?(?:ال)?مساحه(?:\s+(?:ال)?(?:اجماليه|كليه))?|(?<![\w])علي)"
                        r"\s*(?:حوالي|نحو|تقريبا|قرابه)?\s*$")
_PLOT_SAID = re.compile(r"(?<![\w])[وبل]?(?:ال)?(?:ارض|قطعه)(?![\w])")
_LEVELS_ONLY = {"ادوار", "دور", "دورين", "طابق", "طوابق", "طابقين", "حوالي", "نحو", "تقريبا"}
_SURFACE = re.compile(r"^[وب]?(?:ال)?(?:سطح|اسطح|جدار|جدران|واجهه|سقف)\s+(?:ال)?(?:اخضر|خضراء|خضرا|مزروع\S*|نباتي\S*)$")
_RANGE_FROM = re.compile(r"(?<![\w.])من\s+(?:حوالي\s+)?(?P<lo>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?:م\s*(?:2|²)|م²)?\s*"
                         r"(?:الي|حتي|[-–—])\s*$")


def _other_area(reader, work, m, value, line_start, before, name):
    """The kind of a stated area that is not a room's, with the span it is told from:
    (kind, start, low end of a range) or None."""
    clause_at = max(before.rfind(c) for c in "؛:\n•،") + 1
    clause = before[clause_at:]
    rng = _RANGE_FROM.search(before)
    if rng:
        return "range", line_start + rng.start(), float(rng.group("lo").replace(",", ""))
    built = _BUILT_AREA.search(before)
    if built:
        return "building", line_start + built.start() + len(built.group(0)) - len(built.group(0).lstrip()), None
    if _SURFACE.match(name):
        return "surface", None, None
    if _PLOT_SAID.search(clause):
        return None
    # The brief's opening, up to the first clause break: «مستشفى عام 48,640 م²»، «فيلا مساحتها 850 م²».
    head = work[:m.start()]
    if not re.search(r"[،:؛\n•]|(?<!\d)\.|\.(?!\d)", head) and _PROJECT.match(head) and not _HOLDS.search(head):
        return "whole", len(head) - len(head.lstrip()), None
    cue = _WHOLE_CUE.search(clause)
    if cue:
        lead = work[:m.start()]
        in_lead = not re.search(r"[:؛\n]|(?<!\d)\.|\.(?!\d)", lead)
        # «فندق فيه 108 غرف على مساحة 1,195 م²»: on an area, said of the building, not of a room in it.
        on_area = re.match(r"علي\s+(?:ال)?مساحه", cue.group(0).strip())
        if _PROJECT.match(clause) and (on_area or not _HOLDS.search(clause)) or (
                in_lead and all(word in _LEVELS_ONLY for word in _words_of(clause[:cue.start()]))):
            return "whole", line_start + clause_at + len(clause) - len(clause.lstrip()), None
    return None


def _areas(reader):
    work = _COORD.sub(lambda m: " " * len(m.group(0)), reader.low)
    for m in _AREA.finditer(work):
        value = float(m.group("n").replace(",", ""))
        if not 1 <= value <= 200000 or any(a < m.end() and m.start() < b for a, b in reader.land):
            continue
        line_start = work.rfind("\n", 0, m.start()) + 1
        before = work[line_start:m.start()]
        if before.rstrip().endswith("("):
            before = before.rstrip()[:-1]
        if _PRONOUN.search(before):
            item = re.sub(r"^\s*[-•*]?\s*", "", before)
            name = re.split(r"[،:(]", item, maxsplit=1)[0]
        else:
            clause = re.split(r"[؛:\n•،]", before)[-1]
            clause = re.sub(r"\([^)]*\)", " ", clause)
            name = _LEAD.sub("", clause)
        name = re.sub(r"^\s*[-•*]?\s*", "", name).strip()
        after = work[m.end():m.end() + 14]
        other = None if re.match(r"\s*لكل\s+(?:دور|طابق)", after) else _other_area(reader, work, m, value, line_start, before, name)
        if other:
            _other_row(reader, work, m, value, line_start, name, *other)
            continue
        words = list(islice(_words_of(name), 6))
        if not words or len(words) > 5 or _EXCLUDED_AREA.search(name) or re.match(r"\s*لكل\s+(?:دور|طابق)", after):
            continue
        start = line_start + work[line_start:m.start()].find(name) if name in work[line_start:m.start()] else m.start()
        basis = _basis(reader, m.start(), gross=True)
        reader.add("stated_room_area_m2", start, m.end(), "مساحة «" + reader.brief[reader.where[start]:reader.where[start + len(name) - 1] + 1].strip() + "»"
                   if name in work[line_start:m.start()] else "مساحة فراغ",
                   _f(value) + " م²" + (" صافية" if basis == "clear" else " على محاور الجدران"), value,
                   words=words, level=reader.level_at(m.start()), basis=basis)



def other_area_note(row):
    """What the review says of an area that is not a room's: told, not compared, not blocking."""
    kind, said = row.get("of"), str(row.get("shown") or "").split(" — ")[0]
    what = {"building": "ولا يقارن ACS مسطح البناء بالتصميم بعد؛ راجعه مع المصمم",
            "whole": "ولم يحدد الوصف أهي مساحة الأرض أم مسطح البناء، ولا يقارنها ACS بالتصميم بعد؛ راجعها مع المصمم",
            "surface": "ولا يقيس ACS مساحات الأسطح والجدران المزروعة في التصميم بعد؛ راجعها مع المصمم",
            "range": "ولا يقارن ACS نطاق المساحات بالتصميم بعد؛ راجعه مع المصمم"}.get(
        kind, "ولا يقارنها ACS بالتصميم بعد؛ راجعها مع المصمم")
    return "%s: ذكرتَ %s، %s. هذه ملاحظة لا تمنع الاعتماد." % (row.get("label") or "مساحة", said, what)


def _other_row(reader, work, m, value, line_start, name, kind, start, low):
    if kind in OTHER_AREA_LABEL:
        label = OTHER_AREA_LABEL[kind]
    else:
        at = -1
        if kind == "range":       # what the range is of: the words before «من», after any area said earlier
            head = work[line_start:start]
            head = head[max([a.end() for a in _AREA.finditer(head)] + [max(head.rfind(c) for c in "؛:\n•،") + 1]):]
            name = re.sub(r"(?:\s*(?:ب?مساح\S*|نحو|حوالي|تقريبا|(?<![\w])[وب]))+\s*$", "", head).strip()
            at = work.rfind(name, line_start, start) if name else -1
        elif name:
            name = re.sub(r"^[وب](?=(?:ال)?(?:سطح|اسطح|جدار|جدران|واجهه|سقف))", "", name)
            at = work.find(name, line_start, m.start())
        if at < 0:
            label = "نطاق مساحات" if kind == "range" else "مساحة سطح"
        else:
            start = at
            label = "مساحة «" + reader.original(at, at + len(name)).strip() + "»"
    start = m.start() if start is None else start
    said = (_f(low) + " إلى " + _f(value) if kind == "range" else _f(value)) + " م²"
    reader.add(OTHER_AREA, start, m.end(), label, "%s%s — %s" % ("من " if kind == "range" else "", said, NOT_CHECKED),
               value, of=kind, low=low)

# «من الشارع / من جهة الشارع / على الشارع» is the front: the setback on the street
# side (measured against the street, as «من الأمام»). Unread, «الارتداد ٦ م من
# الشارع» was taken as 6 m on every side, and with «و٣ م من الجوانب» after it the
# front was lost (launch 2026-12-08; ACS's own example briefs say it so).
_SIDE_WORDS = (("امام", "front"), ("واجهه", "front"), ("شارع", "front"), ("خلف", "back"), ("جانب", "sides"),
               ("جوانب", "sides"), ("شمال", "N"), ("جنوب", "S"), ("شرق", "E"), ("غرب", "W"))
SIDE_AR = {"front": "الأمامي", "back": "الخلفي", "sides": "الجانبي", "N": "الشمالي", "S": "الجنوبي",
           "E": "الشرقي", "W": "الغربي", "all": "من كل الجهات"}


# The side before its number: «الارتداد الأمامي 4 م والخلفي 2 م والجانبي 2 م»,
# «الارتدادات: أمامي 4 م، جانبي 1.5 م». Unread, the first gave no row at all and
# «الارتداد الأمامي 6 م» was read as 6 m on every side (live QA 2026-12-10). The
# street is not a side word here: «والشارع 15 م» is its width.
SIDE_FIRST = re.compile(r"(?:^|(?<=[\s،,:؛]))(?:و?ال|و)?(?P<side>امام|واجه|خلف|جوانب|جانب|شمال|جنوب|شرق|غرب)\S*"
                        r"\s*[:：]?\s*(?P<n>" + NUM + r")\s*م(?:تر)?(?![\w²2])")
_SIDE_FIRST_KEY = {"امام": "front", "واجه": "front", "خلف": "back", "جوانب": "sides", "جانب": "sides",
                   "شمال": "N", "جنوب": "S", "شرق": "E", "غرب": "W"}


def setback_words(low):
    """[(start, end, side, metres)] of the setbacks a normalised brief states, in order.
    ``side``: front, back, sides, N, E, S, W or all. The visitor's local generator reads
    the same words alike (public/app/core/plot-rules.mjs statedSetbacks; the cases
    are shared in tests/remediation/fixtures/brief_check/setback_words.json)."""
    out = []
    # A sentence ends at a full stop, not at the point of «1.5».
    # Match each sentence once. Searching for the keyword inside the greedy
    # pattern retried every suffix of a long unpunctuated description.
    for sentence in re.finditer(r"(?:[^.\n]|(?<=\d)\.(?=\d))+", low):
        text, base, found = sentence.group(0), sentence.start(), []
        if "ارتداد" not in text:
            continue
        for m in re.finditer(r"(?P<n>" + NUM + r")\s*م(?:تر)?\s+(?:من\s+جهه|علي|من|في|عند|جهه|لل|ل)\s*(?P<sides>(?:(?:ال|و|وال|و\s*ال|من\s+ال)?(?:امام|خلف|جانبين|جانب|جوانب|شمال|جنوب|شرق|غرب|واجهه|شارع)\S*\s*(?:،|و)?\s*)+)", text):
            sides = []
            for word, key in _SIDE_WORDS:
                if word in m.group("sides") and key not in sides:
                    sides.append(key)
            for side in sides:
                found.append((base + m.start(), base + m.end(), side, float(m.group("n"))))
        # «الارتداد 2 م من كل الجهات و5 م من الشارع»: every side, beside the one named.
        for m in re.finditer(r"(?P<n>" + NUM + r")\s*م(?:تر)?\s+(?:من\s+|في\s+|علي\s+)?(?:كل|جميع)\s+(?:ال)?"
                             r"(?:جهات|جهه|اتجاهات|جوانب)", text):
            found.append((base + m.start(), base + m.end(), "all", float(m.group("n"))))
        taken = [(a, b) for a, b, _, _ in found]
        for m in SIDE_FIRST.finditer(text):
            a, b = base + m.start(), base + m.end()
            if any(a < y and x < b for x, y in taken):
                continue
            found.append((a, b, _SIDE_FIRST_KEY[m.group("side")], float(m.group("n"))))
        if found:
            out.extend(sorted(found))
            continue
        m = re.search(r"ارتداد\S*\s*[:：]?\s*(?:(?P<word>\S+)\s+){0,1}?(?P<n>" + NUM + r")\s*م(?:تر)?(?![\w²2])", text)
        if m and re.fullmatch(r"[وفبل]{0,2}(?:ال)?شارع", m.group("word") or ""):
            # «ارتداد الشارع 6 م» is the front's setback, not every side's.
            out.append((base + m.start(), base + m.end(), "front", float(m.group("n"))))
            continue
        every = m and re.match(r"\s*(?:من\s+)?(?:كل|جميع)\s+(?:ال)?(?:جهات|جهه|اتجاهات|جوانب)", text[m.end():])
        if m and (every or not re.search(r"امام|خلف|جانب|شمال|جنوب|شرق|غرب|شارع", text[m.end():m.end() + 30])):
            out.append((base + m.start(), base + m.end(), "all", float(m.group("n"))))
    return out


def _setbacks(reader):
    for start, end, side, value in setback_words(reader.low):
        reader.add("stated_setback_m", start, end, "الارتداد " + SIDE_AR[side], _f(value) + " م على الأقل", value, side=side)


# Study corpus, 2026-12-10: «ومواقف لـ120 سيارة» and «لـ3,500 سيارة» (a count of ten or
# more takes the singular «سيارة», and a big one its thousands comma), and the bare dual
# «وموقفين» at the end of a house's list: two car places, unless trucks, buses or
# loading are named with it.
_CARS_N = r"(?P<n>\d{1,3}(?:,\d{3})+|\d{1,4}|" + _TEEN_TWO + "|" + _WORD + r")"
_NOT_CARS = r"(?!\s+(?:لل|ل|ال)?(?:شحن|شاحن|حافل|باص|دراج|انتظار|رافع|تحميل))"
# Readiness A09-08 (2026-12-16): one or two plain words may stand between «مواقف» and
# its count («مواقف أمامية لـ 8 سيارات»، «مواقف قدام تكفي 10 سيارات»), and a count of
# eleven or more names the place in the singular («المواقف ١٢ موقف»، «60 موقفًا»).
_PLACE_WORDS = r"(?:\s+(?!(?:لل|ل|ال)?(?:شحن|شاحن|حافل|باص|دراج|انتظار|رافع|تحميل)|ل?" + _TEEN_TWO + r"(?!\w))[^\d\s،.؛:]+){0,2}"
# «كراج لسيارتين»، «جراج يكفي 3 سيارات»: the garage is where the cars are parked (readiness D1-41).
_GARAGE = r"(?:ال)?[كجق]راج"
_PARKING = (
    (re.compile(_B + r"[وب]?" + COUNT + r"\s+مواقف" + r"(?!\s+(?:ال)?(?:شحن|شاحنات|للشاحنات|انتظار|للرافعات|رافعات))"), None),
    (re.compile(_B + r"[وب]?(?:مواقف|" + _GARAGE + r")" + _PLACE_WORDS + r"\s+(?:ل\s*|لعدد\s+|[تي]كفي\s+(?:ل\s*)?|يسع\s+)?" + _CARS_N
                + r"\s+سيار" + _TAIL), None),
    (re.compile(_B + r"[وب]?" + _CARS_N + r"\s+موقفا?" + _E + _NOT_CARS), None),
    (re.compile(_B + r"[وب]?موقف(?:ان|ين)\s+(?:لل|ل)?سيار" + _TAIL), 2),
    (re.compile(_B + r"[وب]?(?:موقف\S*|مواقف|" + _GARAGE + r")(?:\s+[^\d\s،.]+){0,2}\s+(?:[تي]كفي\s+|يسع\s+)?لسيارتين" + _E), 2),
    (re.compile(_B + r"[وب]?موقف(?:ان|ين)" + _E + _NOT_CARS), 2),
    # The line a parking box of one is sent as.
    (re.compile(_B + r"[وب]?موقف\s+(?:واحد\s+لل?سيار|ل?سياره\s+واحد)" + _TAIL + _E + r"(?!\s+(?:ل|في\s+)?كل)"), 1),
)
_EACH_BEFORE = re.compile(r"كل\s+\S+\s+(?:(?:لها|له|فيها|فيه|معها|معه)\s+)?$")     # «لكل شقة موقف واحد للسيارات»


def _parking(reader):
    for pattern, value in _PARKING:
        m = pattern.search(reader.low)
        if m and not reader.negated(m.start()) and not (value == 1 and _EACH_BEFORE.search(reader.low[:m.start()])):
            n = value or _count(m.group("n").replace(",", ""))
            if n:
                reader.add("stated_parking_count", m.start(), m.end(), "عدد المواقف", str(n), n)
                return


# Docks are read by use with warehouse_planning's reader (one reader for the review
# row and the warehouse's own blocking finding). Owner's AI-designer warehouse
# 2026-12-06: «ورصيفان للاستلام ورصيفان للشحن» is four docks, two of each; the row
# was 2 (its two numbers were alike, so one was kept) and blocked a design that
# drew all four. The row's ``expected`` is the total and ``by_use`` the counts by
# use when the brief gives them; a total the brief states that is not their sum is
# the owner's own words disagreeing: the row is told, never blocking (_measure).
DOCK_USE_AR = {"receiving": "للاستلام", "shipping": "للشحن"}
_DOCK_USE_NAME = {"receiving": "أرصفة الاستلام", "shipping": "أرصفة الشحن"}


def dock_uses(row):
    """The counts by use («receiving», «shipping») a dock row holds, else {}."""
    value = row.get("by_use") if isinstance(row, dict) else None
    if not isinstance(value, dict):
        return {}
    from warehouse_planning import DOCK_USES
    return {use: value[use] for use in DOCK_USES if type(value.get(use)) is int and value[use] >= 0}


def _dock_split(uses):
    return " و".join("%d %s" % (n, DOCK_USE_AR[use]) for use, n in uses.items())


def dock_shown(total, uses):
    """«4 (2 للاستلام و2 للشحن)»; a total that is not the sum of its uses says both."""
    if not uses:
        return str(total)
    if sum(uses.values()) == total:
        return "%s (%s)" % (total, _dock_split(uses))
    return "%s (وفي وصفك أيضًا %s، ومجموعها %d)" % (total, _dock_split(uses), sum(uses.values()))


def _docks(reader):
    from warehouse_planning import brief_docks
    found = brief_docks(reader.brief)
    if not found or not found["total"]:
        return
    a, b = found["span"]
    start, end = bisect_left(reader.where, a), bisect_left(reader.where, b)
    uses = found["by_use"]
    reader.add("stated_dock_count", start, end, "عدد أرصفة التحميل", dock_shown(found["total"], uses), found["total"],
               by_use=dict(uses) if uses else None)


_CLEAR_HEIGHT = re.compile(
    r"(?:ارتفاع(?:ه|ها)?\s+(?:داخلي\s+)?(?:ال)?صافي?(?:\s+للتخزين)?|clear\s+height(?:\s+for\s+storage)?)"
    r"\s*(?:[:=]|هو|of|لا يقل عن)?\s*"
    r"(?P<n>\d+(?:[.،,]\d+)?)\s*(?P<u>" + _PLOT_UNIT + r"|قدم|اقدام|ft|feet|foot)" + _E)


def _clear_height(reader):
    seen = set()
    for m in _CLEAR_HEIGHT.finditer(reader.low):
        if reader.negated(m.start()) or re.search(r"(?:بدون|بلا|لا اريد|ما ابي|no|without)\s+(?:ال)?$",
                                                 reader.low[max(0, m.start()-24):m.start()]):
            continue
        u = m.group("u")
        scale = FOOT_M if _FEET.fullmatch(u) else _length_scale(u)
        value = round(float(re.sub(r"[،,]", ".", m.group("n"))) * scale, 6)
        if 2 <= value <= 60 and value not in seen:
            seen.add(value)
            reader.add("stated_clear_height_m", m.start(), m.end(), "الارتفاع الصافي", _f(value) + " م", value)


# «شقتين في كل دور», and the floor first, as the page reads it (brief-program.mjs
# flatsPerFloor): «في كل دور شقتين متماثلتين», «لكل طابق 4 شقق», «كل دور فيه شقة واحدة»,
# «يحتوي كل طابق على شقتين سكنيتين منفصلتين», «كل دور يضم شقتين» (2026-12-24).
# A range («شقتين إلى ثلاث») is not one count (study corpus, 2026-12-10).
_FLATS_ARE = r"(?:\s+و?(?:ال)?(?:سكني|مستقل|متماثل|متطابق|متشابه|متساوي|منفصل|متناظر)\S*){0,3}"    # «شقتين سكنيتين مستقلتين في كل دور»
_HOLDS_FLATS = r"(?:[يت]?حتوي|محتوي|[يت]ضم|[يت]شمل|[يت]تضمن|[يت]تكون|مكون|[يت]نقسم|مقسم|عباره|[يت]وجد|[يت]كون)"
_UNITS_FLOOR_FIRST = re.compile(
    r"(?<![\w])(?:و\s*)?(?:" + _HOLDS_FLATS + r"\s+)?(?:(?:في|ب)\s*كل|لكل|كل)\s+(?:دور|طابق)"
    r"(?:\s+" + _HOLDS_FLATS + r")?(?:\s+(?:فيه|فيها|به|بها|علي|من|الي|عن))?\s+"
    r"(?:(?P<two>شقتين|شقتان)|(?P<one>شقه\s+واحده)|" + COUNT + r"\s*(?:شقق|شقه))" + _E
    + r"(?!" + _FLATS_ARE + r"\s*(?:[-–—/−]|(?:الي|الى|حتي|او)" + _E + r"))")


# The question card labels a quantity already in the owner's text. Keep
# the original digits as evidence, and use the exact approved answer to
# distinguish a building total from a count on each occupied storey.
_SCOPE_ANSWER = re.compile(
    r"^نطاق الشقق: عدد الشقق المذكور (?:(?P<all>اجمالي لكامل المبني)|لكل دور)\.[ \t]*$", re.M)
_FLAT_QUANTITY = re.compile(r"(\d+)[ \t]*(?:شقق|شقه|apartments?)" + _E)


def _flat_decision(reader):
    if reader.low.count("نطاق الشقق:") != 1:
        return None
    answer = _SCOPE_ANSWER.search(reader.low)
    counts = list(_FLAT_QUANTITY.finditer(reader.low[:reader.owner_end]))
    if not answer or len(counts) != 1:
        return None
    count = counts[0]
    before, after = reader.low[max(0, count.start()-50):count.start()], reader.low[count.end():count.end()+50]
    # A direct clause written later supersedes a stale card. Do not turn
    # the old answer into a new requirement against the owner's words.
    if re.search(r"(?:(?:في\s*كل|بكل|لكل|كل)\s+(?:دور|طابق)(?:\s+(?:فيها?|بها?))?"
                 r"|(?:اجمالي|مجموع)(?: عدد)?(?: الشقق)?|total|per (?:floor|storey))\s*[:=]?\s*$", before) or \
            re.match(r"\s*(?:(?:في\s*كل|بكل|لكل|كل)\s+(?:دور|طابق)|(?:في |ب|ل)?ال(?:دور|طابق)"
                     r"|ب?(?:ال)?(?:اجمال|مجموع)|(?:ل|في )?كامل المبني|per (?:floor|storey)|total)", after):
        return None
    if (len(count[1]) > 4 or int(count[1]) < 1 or reader.negated(count.start(), count.end())
            or re.search(r"(?:\d[.,،]|[-–—/−]|(?:الي|او|حوالي|تقريبا|بين)\s+)\s*$", before)):
        return None
    return count, "unit_count" if answer["all"] else "unit_count_per_level"


def flat_decision(brief):
    """A number and scope for the designer, never a copied client instruction."""
    if not isinstance(brief, str) or "نطاق الشقق:" not in brief:
        return None
    choice = _flat_decision(_Reader(brief))
    return (int(choice[0][1]), choice[1]) if choice else None


_UNITS_FLATS_FIRST = re.compile(
    _B + r"[وب]?(?:(?P<two>شقتين|شقتان)|" + COUNT + r"\s+شقق)" + _FLATS_ARE
    + r"\s+(?:في|ب|ل)?\s*كل\s+(?:دور|طابق)" + _E)


def _units(reader, stated):
    choice = _flat_decision(reader)
    if choice:
        count, metric = choice
        # Quick generation may already carry the user's confirmed form
        # counts. The full designer receives the decision in the text.
        if not stated.intersection(("unit_count", "unit_count_per_level")):
            label = "إجمالي الشقق" if metric == "unit_count" else "الشقق في كل دور"
            reader.add(metric, count.start(), count.end(), label, str(int(count[1])), int(count[1]))
        return
    m = _UNITS_FLATS_FIRST.search(reader.low) or _UNITS_FLOOR_FIRST.search(reader.low)
    if m and not re.search(r"(?<!\w)(?:لا|ما|ليس)\s+$", reader.low[:m.start()]):
        n = 2 if m.group("two") else 1 if m.groupdict().get("one") else _count(m.group("n"))
        if n:
            reader.add("stated_units_per_level", m.start(), m.end(), "الشقق في كل دور", str(n), n)


# Facilities a program list names, without a number: each must be in the design.
# (key, words in the brief, words in a design name, roles, label). acs_room_words.json
# "elements" holds them, so brief-program.mjs reads the same words for the rows the brief
# rules out («مابي مسبح»، «بدون مصعد», FB-04). «يتسع 500 مصلي» counts worshippers
# (stated_capacity), not a prayer room; the plurals «ومصليات» and «ودرج ومصاعد» name the
# same rooms (study corpus, 2026-12-10); «أصنصير» and «أسانسير» are a lift too.
PRESENCE = tuple((e["key"], e["brief"], e["design"], set(e["roles"]), e["label"]) for e in ROOM_WORDS["elements"])
PRESENCE_WORDS = {key: words for key, words, _, _, _ in PRESENCE}
# key: (words in a design name, roles) of every facility a presence row may name.
_PRESENT = {key: (words, roles) for key, _, words, roles, _ in PRESENCE}
_PRESENT.update({w["key"]: (w["design"], set(w["roles"])) for w in ROOM_WORDS["rooms"]})
_PRESENT[LIFT_SHAFT_KEY] = (ROOM_WORDS["lift_shaft"]["design"], set(ROOM_WORDS["lift_shaft"]["roles"]))
_MAJLIS_NAMED = {w["key"]: w for w in ROOM_WORDS["majlis"]}


# B9 (G-65): an item said for later is kept, never dropped: «مصعد مستقبلي»، «مسبح لاحقًا» are
# «محجوز لاحقًا», «إن أمكن» is optional; «تأسيس مصعد» reserves a lift shaft, not a lift.
_RESERVED = re.compile(ROOM_WORDS["later"]["reserved"])
_OPTIONAL = re.compile(ROOM_WORDS["later"]["optional"])
WHEN_SHOWN = {"reserved": "محجوز لاحقًا", "optional": "اختياري — إن أمكن"}
ASSUMED = "افتراض — عدّله"
LIFT_SHAFT = ROOM_WORDS["lift_shaft"]
_LIFT_SHAFT_WORDS = re.compile(LIFT_SHAFT["brief"])
_TAASIS_BEFORE = re.compile(r"تاسيس\s+(?:لل|ل|ال)?$")

# A provision or reserved site is not an instruction to construct a pool.
# Bare «تجهيز مسبح» stays an ordinary pool request.
_POOL_PROVISION = r"(?:تاسيس|(?:حجز|ترك|تخصيص|تجهيز)\s+(?:مكان|مساحه|موقع))\s+"
_POOL_PREP = re.compile(r"(?<!\w)[وف]?(?:ب|لل)?(?:ال)?" + _POOL_PROVISION + r"(?:لل|ل|ال)?$")
_POOL_FEATURE = _POOL_PROVISION + r"(?:لل|ل|ال)?(?:مسبحا?|حمام\s+(?:ال)?سباحه)"
_POOL_PREP_NEXT = re.compile(r"\s+(?:الان\s+)?مع\s+(?:ال)?" + _POOL_FEATURE + r"(?!\w)")


def _pool_prep(low, start):
    return _POOL_PREP.search(low, max(0, start - 45), start)


def _when(reader, end):
    """"reserved" («مستقبلًا»، «لاحقًا») or "optional" («اختياري»، «إن أمكن») when the words
    after an item say so, else None."""
    after = reader.low[end:end + 30]
    return "reserved" if _RESERVED.match(after) else "optional" if _OPTIONAL.match(after) else None


def assumed_shown(sides):
    """«4 × 5 م (افتراض — عدّله)»: a default size, said as the assumption it is."""
    return "%s (%s)" % (_pair(*sides), ASSUMED)


# The letters a facility's word may carry in front («والمصعد»، «للمصلى»): a ruling-out word
# before them is read («بدون المصعد» is no lift), and «بدل الدرج والمصاعد» (instead of
# them) asks for none (study corpus, 2026-12-10).
_WORD_PREFIX = re.compile(r"(?<![\w])(?:[وبف]?لل|[وبلف]?(?:ال)?)\Z")
_INSTEAD = re.compile(r"(?:^|\s)(?:بدل|بدلا\s+(?:من|عن)|عوضا\s+عن|عوض\s+عن)[^\S\n]+(?:" + IN_CLAUSE + r"){0,1}\Z")


def _presence(reader):
    for key, words, _, _, label in PRESENCE:
        for m in re.finditer(words, reader.low):
            if key == "pool" and _pool_prep(reader.low, m.start()):
                continue  # a separate explicit request for a pool still counts
            head = _WORD_PREFIX.search(reader.low, max(0, m.start() - 4), m.start())
            word = m.start() - len(head.group(0)) if head else m.start()
            if reader.negated(word, m.end(), later=False) or _INSTEAD.search(reader.low, max(0, word - 30), word) \
                    or _ruled_at(reader, key, m.start()):
                continue
            when = _when(reader, m.end())
            if key == "elevator" and (when == "reserved" or _TAASIS_BEFORE.search(reader.low[max(0, m.start() - 12):m.start()])):
                continue      # a lift for later is its shaft, reserved (_named_rooms)
            reader.add("stated_space_present", m.start(), m.end(), label, WHEN_SHOWN.get(when, "موجود"), 1, key=key,
                       when=when)
            break


def _size_holds(reader, family, n, start, end):
    """Whether a size row of ``family`` read between ``start`` and ``end`` (of the plain
    text) holds a count of
    ``n``: «6 محلات كل محل 5×12» has no shop size row, so its count of 6 is kept."""
    a, b = reader.where[start], reader.where[min(end, len(reader.low)) - 1] + 1
    return any(r["metric"] == "stated_room_size_m" and r.get("family") == family and r.get("count") == n
               and r["source_span"]["end"] > a and r["source_span"]["start"] < b for r in reader.rows)


def _sized(reader, family, words=None):
    """Whether the brief states a size for a room of ``family`` (its size row holds it),
    one whose words say ``words`` when given («مجلس نساء 4 × 5»)."""
    return any(r["metric"] == "stated_room_size_m" and r.get("family") == family
               and (words is None or re.search(words, plain(r["evidence"]))) for r in reader.rows)


def _named_rooms(reader):
    """ROOM_WORDS' rooms, «مجلس رجال» and «مجلس نساء» as rows of their own, and a lift
    shaft reserved for later. A room the brief gives a size has its size row instead;
    a default size is shown as the assumption it is."""
    for spec in ROOM_WORDS["rooms"] + ROOM_WORDS["majlis"]:
        majlis = spec["key"].startswith("majlis_")
        if _sized(reader, "majlis" if majlis else spec["key"], spec["brief"] if majlis else None):
            continue
        for m in re.finditer(spec["brief"], reader.low):
            if reader.negated(m.start(), m.end(), later=False) or _ruled_at(reader, spec["key"], m.end() - 1):
                continue
            when, sides = _when(reader, m.end()), spec.get("default_m")
            shown = WHEN_SHOWN.get(when) or ("موجود — " + assumed_shown(sides) if sides else "موجود")
            reader.add("stated_space_present", m.start(), m.end(), spec["label"], shown, 1, key=spec["key"], when=when,
                       assumed_m=list(sides) if sides and not when else None)
            break
    found = None
    for m in _LIFT_SHAFT_WORDS.finditer(reader.low):
        if not reader.negated(m.start(), m.end(), later=False):
            found = (m.start(), m.end())
            break
    if found is None:
        for m in re.finditer(PRESENCE_WORDS["elevator"], reader.low):
            if not reader.negated(m.start(), m.end(), later=False) and _when(reader, m.end()) == "reserved":
                found = (m.start(), m.end())
                break
    if found:
        reader.add("stated_space_present", found[0], found[1], LIFT_SHAFT["label"], WHEN_SHOWN["reserved"], 1,
                   key=LIFT_SHAFT["key"], when="reserved")


_EVERY_PATH_KEYS = {w["key"] for w in ROOM_WORDS["rooms"] + ROOM_WORDS["majlis"]} | {LIFT_SHAFT_KEY}
_EVERY_PATH_FAMILIES = {c["family"] for c in ROOM_WORDS["counts"]} | _WC_FAMILIES
_BED_FAMILIES = {c["family"] for c in ROOM_WORDS["counts"] if c.get("beds")}
COUNT_SHORT = "%s: طلبتَ %s%s، والمرسوم في التصميم %d من %d؛ ينقص %d."
# Each inpatient, isolation or intensive-care room holds one bed, as acs_healthcare_program counts them.
BEDS_COUNTED = " (تُعدّ كل غرفة تنويم أو عزل أو عناية مركزة سريرًا واحدًا.)"


def every_path(row):
    """Whether ``row`` is one ROOM_WORDS reads (an everyday room, a majlis for men or women,
    a lift shaft reserved, a counted kind, a capacity): the quick path holds it as the
    designer's does (acs_workspace_service.stated_rows; brief-program.mjs statedRooms)."""
    metric = row.get("metric") if isinstance(row, dict) else None
    return (metric in ("stated_capacity", ABSENT_METRIC, LEVEL_MAX_METRIC)
            or (metric == "stated_space_present" and row.get("key") in _EVERY_PATH_KEYS)
            or (metric == "stated_room_count" and row.get("family") in _EVERY_PATH_FAMILIES))


# ── what the brief rules out: rows the design must not draw (FB-04) ─────────
# «فيلا دورين، مابي مسبح»، «بدون قبو»، «المصعد ماله داعي»، «ما نبي مسبح ولا مصعد»: an
# element, a room, a majlis or a storey the brief rules out is a row of its own
# (ABSENT_METRIC, expected 0), and the review blocks a design that draws it, on every
# path (every_path, current_rows), naming the owner's own words. Before (A22,
# 2026-12-14), «مابي/مابغى/ماله داعي/الغ/شيل/بلاش…» were read as asking for the thing, and a
# pool or a basement drawn against «بدون» passed the review. A word said both ways
# («بدون مسبح … مع مسبح») holds no row of either kind: the brief is unclear. A word said
# after «و» begins an item of its own (D1-80): asked for with a size («بدون قبو ومشب 4 × 5»),
# else left unread («بدون قبو وملحق علوي»); one listed after a ruled-out item with «أو»
# («بدون قبو أو ملحق») is ruled out with it, as one the words rule out again is («ما نبي
# مسبح ولا مصعد»، «بدون ملحق وبدون قبو»); one a deduction lists («بدون احتساب المصعد»), one said instead («بدل المصاعد») and a
# lift kept for later (its shaft, «تأسيس مصعد») are neither. public/app/core/brief-program.mjs
# (ruledMentions, absentRows) reads the same words the same way, and
# test_negation_requirements.py with test_negation_parity.mjs hold the two readers equal.
ABSENT_METRIC = "stated_space_absent"
ABSENT_SHOWN = "لا يُرسم — كما في وصفك"
ABSENT_ASKED = "لا يُرسم — كما في طلبك"
ABSENT_KEPT = "يبقى كما في التصميم"
# (key, label, words in the brief, kind): acs_room_words.json elements, rooms, majlis, storeys.
# A generic exclusion («بدون مجلس») applies to any majlis. A men's or women's
# majlis stays scoped to the corresponding named rule.
_BARE_MAJLIS = r"(?<!\w)(?:[وبل]?(?:ال)?مجلسا?|majlis)(?!\w)(?!\s+(?:لل|ال)?(?:رجال|نساء|حريم|سيدات)(?!\w))"
ABSENT_SPECS = tuple([(e["key"], e["label"], e["brief"], "element") for e in ROOM_WORDS["elements"]]
                     + [(r["key"], r["label"], r["brief"], "room") for r in ROOM_WORDS["rooms"]]
                     + [(r["key"], r["label"], r["brief"], "majlis") for r in ROOM_WORDS["majlis"]]
                     + [("majlis", "المجلس", _BARE_MAJLIS, "majlis")]
                     + [(s["key"], s["label"], s["brief"], "storey") for s in ROOM_WORDS["storeys"]])
_ABSENT_KIND = {key: kind for key, _, _, kind in ABSENT_SPECS}
_ABSENT_LABEL = {key: label for key, label, _, _ in ABSENT_SPECS}
STOREY_KEYS = frozenset(s["key"] for s in ROOM_WORDS["storeys"])
# The words before a mention that rule it out: a ruling-out word and at most one word
# of its clause («بدون اي قبو»، «ما ودي ببدروم»), or with the words that say «there is»
# or «we want» between («لا يوجد أي قبو»، «لا نريد أي مسبح»); a bare «غير» (other than,
# or «غيّر» without its shadda) rules nothing out.
_RULED_BEFORE = re.compile(r"(?:^|\s)(?P<neg>" + NEGATION + r"|دون)[^\S\n]+(?P<gap>(?!" + _GAP_ENDS + r")" + IN_CLAUSE
                           + r"){0,1}\Z")
_RULED_FILLED = re.compile(r"(?:^|[^\w])(?P<neg>" + NEGATION + r")(?:[^\S\n]+(?:يوجد|توجد|يكون|تكون|نريد|اريد|نحتاج"
                          r"|احتاج|يلزم|فيه|فيها|بها|به|له|لها|هناك|اي|any|a|an))+[^\S\n]+\Z")
# «مسبح؟ لا»: the item asked about, and the answer no (FB-04 round 2).
_RULED_AFTER = re.compile(r"(?:[^\S\n]*[؟?])?[^\w.،,؛;!؟?\n]{0,3}(?:" + IN_CLAUSE + r"){0,1}" + NOT_NEEDED + r"(?!\w)")
_BARE_NOT = re.compile(r"(?:^|\s)غير[^\S\n]+(?:" + IN_CLAUSE + r"){0,1}\Z")
# «بدون تغيير المسبح»، «لا تشيل المصعد»، «بدون حذف القبو»: the word a ruling-out word reaches
# past is a change to the item, so the item is kept, not ruled out.
_GAP_CHANGE = re.compile(r"(?:(?:ال)?(?:تغيير|تعديل|نقل|تحريك|حذف|ازاله|الغاء|مساس|تكبير|تصغير|توسيع|تقليل|تحويل|لمس)"
                         r"|تشيل|تشيلون|تحذف|تحذفون|تلغي|تلغون|تزيل|تزيلون|تغير|تغيرون|تنقل|تنقلون|تعدل|تعدلون|تحرك"
                         r"|تحركون|تمس|تقلل|تصغر|تكبر)[^\S\n]+\Z")
# A list can start with amenities that have no ABSENT_SPECS entry.
# Carry an explicit exclusion across «أو» only, never across free text.
_SITE_ALTERNATIVES = re.compile(r"(?:^|[\s،,؛;.؟!])(?P<neg>[وف]?(?:لا[ ]+(?:تضف|تضيف|تضع|اريد|احتاج)|ما[ ]*(?:ابي|ابغي|نبي|نبغي)|بدون|بلا))"
                                r"(?P<list>(?:[ ]+(?:ال)?(?:حديقه|حدائق|مواقف(?: سيارات)?|موقف|كراج|سكن|"
                                r"جلسات(?: خارجيه)?|فناء|حوش|سطح|غرفه نوم|مطبخ|مظله|شرفه|حوض|مسبح|مصعد|قبو|ملحق)ا?[ ]+او){1,8})[ ]+$")
_LISTED_OR = re.compile(r"[^\S\n]+(?:او|or|nor)[^\S\n]+")
_SIZED_NEXT = re.compile(r"[^\S\n]*(?:[^\s0-9.،,؛;:!؟?×*]+[^\S\n]+){0,2}" + r"[0-9]+(?:\.[0-9]+)?" + _BY
                         + r"[0-9]+(?:\.[0-9]+)?")


def _word_start(low, at):
    """``at`` moved back to the start of its word, so a window never begins inside one."""
    while at > 0 and not low[at - 1].isspace():
        at -= 1
    return at


# FB-04 round 2 (GM 2026-12-15): the words a ruling-out word is said with may keep the item.
# «ما أبي غير مسبح صغير»، «ما نبي إلا مسبح»: it is asked for, and only it (ONLY_ASKED after a
# ruling-out word). «نبي كل شي إلا المسبح»، «أي شي ما عدا المسبح»: everything but it, so it is
# ruled out (EXCEPT). «لا يكون المسبح قريب من المجلس»، «ما يكون المصعد في الواجهة»: asked for
# where it goes («لا/ما يكون/يصير» before it, said with «ال», and words of its clause after it:
# round 5, _tail); «لا يكون فيه مسبح»، «ما يكون فيه قبو» and «ما يكون مسبح» said alone rule it
# out, as «لا يكون قبو في الفيلا» does. Said with «ال» it is one he asks for, placed: «ما يكون
# المسبح داخل الفيلا» (outside it), «ما تكون غرفة السائق داخل الفيلا». The whole building before
# the item says «there is» as «فيه» does: «ما يكون بالفيلا قبو»، «لا يكون في البيت مسبح» rule it
# out. brief-program.mjs reads the same words.
ONLY_ASKED = r"(?:غير|الا|سوي|سوى)"
EXCEPT = r"(?:كل|اي)[^\S\n]+(?:شي|شيء|شيئ|حاجه)[^\S\n]+(?:(?:في)?ما[^\S\n]*عدا|عدا|الا|غير|سوي|باستثناء)"
BE_NOT = r"[وف]?(?:لا|ما)[^\S\n]*(?:يكون|تكون|يصير|تصير)"
WHOLE_PLACE = r"(?:ال)?(?:فيلا|بيت|منزل|مبني|عماره|بنايه|تصميم|مشروع|مخطط|ارض|دار|قصر|سكن)"
BE_THERE = r"(?:فيه|فيها|به|بها|هناك|عندنا|عندي|لنا|لي|(?:ب|(?:في|داخل)[^\S\n]+)" + WHOLE_PLACE + r")"
_ONLY_BEFORE = re.compile(r"(?:^|\s)(?:" + NEGATION + r")[^\S\n]+(?:" + IN_CLAUSE + r"){0,2}" + ONLY_ASKED
                          + r"[^\S\n]+\Z")
_EXCEPT_BEFORE = re.compile(r"(?:^|\s)(?P<neg>" + EXCEPT + r")[^\S\n]+\Z")
_BE_BEFORE = re.compile(r"(?:^|\s)(?P<neg>" + BE_NOT + r")(?P<there>[^\S\n]+" + BE_THERE + r")?[^\S\n]+\Z")
# FB-04 round 5 (GM 2026-12-15, decision 2): an item a ruling-out word is said with, then more
# words of its clause after it, in either word order, is asked about, never ruled out alone nor
# passed over: «بدون مسبح خاص»، «ما نبي مصعد بين الأدوار»، «المسبح ما نبيه إلا صغير»، «المسبح ما
# نبيه بالواجهة»، «ما نبي المسبح قدام المجلس». Only these words after it (a closed list) leave it
# ruled out: «ما نبي مصعد على الإطلاق»، «بدون مسبح في الوقت الحالي»، «المسبح ممنوع في التصميم»،
# «القبو مو لازم في المشروع»، «لا يكون قبو في الفيلا»، «احذف المسبح من التصميم». «لا/ما يكون»
# before an item said with «ال» keeps it, placed (round 2: «ما يكون المسبح داخل الفيلا»). The
# clause ends at a mark, at the next item («بدون قبو ومسبح»، «بدون قبو أو ملحق»، «بدون قبو مسبح»),
# or at words that begin another («بدون قبو ما نبي ملحق»، «بدون قبو مع مسبح»); «لكن/بس» are
# words of the clause («ما نبي مسبح بس نبي مكانه»: asked about), unless another item follows them
# in it («بدون مصعد لكن مع تأسيس مصعد»). A word of courtesy says nothing of the item («شيل المصعد لو
# سمحت»). brief-program.mjs (TAIL_OK, tail) reads the same words.
TAIL_OK = (r"(?:ابدا|ابد|نهائيا|اصلا|علي الاطلاق|حاليا|في الوقت الحالي|في هذه المرحله|بالمره|تماما|خالص"
           r"|(?:في |ب)ال(?:تصميم|مشروع|بيت|فيلا|مبني)|تحت ال(?:فيلا|بيت)|من ال(?:تصميم|مخطط|مشروع|رسم|نسخه|ملف)"
           r"|من (?:ملفي|ملفنا|مخططي|مخططنا)"
           r"|لو سمحت|لو سمحتم|اذا سمحت|من فضلك|من فضلكم|الله يعافيك|رجاء|الرجاء)")
_TAIL_OK = re.compile(TAIL_OK + r"(?: " + TAIL_OK + r")*")
_TAIL_NEW = re.compile(r"(?:" + NEGATION + r"|" + BE_NOT + r"|" + TAIL_NEW + r")(?!\w)")
_TAIL_STOP = re.compile(r"[.،,؛;:!؟?\n]")
_TAIL_WORD = re.compile(r"[^\s.،,؛;:!؟?]+")
_TAIL_MARKS = "«»\"'()[]{}<>*•…-–—"
# «للأطفال» after an item, or «الكبير» after one said with «ال», is its name («بدون مسبح للأطفال»،
# «ما نبي للمسبح الكبير»: round 2, ruled out); these are not.
_NOT_NAME = frozenset(("الا", "الي", "اللي", "الذي", "التي", "الذين"))
_DEFINITE = re.compile(r"(?:^|[^\S\n])[وف]?(?:لل|[بلك]?ال)\w")
# FB-04 round 4 (F1): «شيل المسبح من الواجهة وحطه ورا البيت» moves it; it is not taken away.
_MOVED = re.compile(r"(?:[^\S\n]+من[^\S\n]+[^\n.؛;!؟?،,]{1,30}?)?[^\S\n]+و?(?:حط|حطه|حطها|حطوه|حطوها|انقله|انقلها"
                    r"|انقلوه|خله|خلها|خلوه|اجعله|اجعلها|ضعه|ضعها|وده|ودها|رجعه|رجعها|سوه|سوها)(?!\w)"
                    r"|[^\S\n]+من[^\S\n]+[^\n.؛;!؟?،,]{1,30}?[^\S\n]+الي(?!\w)")


def _name_rest(key):
    """The words of ``key``'s own label after its first, without «ال» («منزليه» of «سينما
    منزلية»): said after the item, they finish its name and are no words of his about it."""
    if key not in _NAME_REST:
        label = plain(_ABSENT_LABEL.get(key, ""))
        _NAME_REST[key] = frozenset(re.sub(r"^ال", "", w) for w in label.split()[1:])
    return _NAME_REST[key]


_NAME_REST = {}


# FB-04 round 6 (GM 2026-12-15, decision 9): what follows the item decides it. Only these leave it
# ruled out: the end of its clause; TAIL_OK's words; a reason («لأنه مكلف»، «عشان الصيانة»، «بسبب
# التكلفة»: REASON), which never qualifies the item and is cut off; another item said after «و/ولا/أو»
# («بدون قبو ومسبح»، «ما نبي مسبح ولا مصعد»); and words that ask for another item («بدون قبو ومع
# مسبح»، «بدون قبو مع مسبح ٤ × ٨»، «ما نبي مسبح ونبي مشب»، «لكن نبي مشب»: the next one is asked for).
# Anything else asks about it: a word after «و» that is no item («ما نبي المسبح وسط البيت»، «لا تحط
# المسبح ورا المجلس»، «واسع»), «مع» straight after it and no item after «مع» («ما نبي المصعد مع
# الدرج»), «بدون/من غير» or another ruling-out word and no item after them («لا تسوي المسبح بدون
# سور»), and words of place or size. Decision 14: a room said with «ال» right after an item said with
# «ال» begins a new item («بدون القبو المجلس 6 × 5 م»). brief-program.mjs (REASON, tail) reads the same.
REASON = r"(?:و?(?:لان|لانه|لانها|لانهم|لاننا|لاني|عشان|عشانه|عشانها|علشان|بسبب|كون|كونه|كونها|حيث))"
_REASON = re.compile(REASON + r"(?!\w)")
_ROOM_NEXT = re.compile(r"ال(?:غرف|مجلس|مجالس|صال|مطبخ|مقلط|جناح|ماستر|مكتب|مستودع|مخزن|حمام|ممر|ديوانيه|استقبال)\w*")
# A room or a space of the program (D1-80's words, and a garden, a yard, parking…): after «و» or «أو»
# it begins an item of its own («بدون قبو ومجلس 6 × 5»، «بدون قبو وصالة»، «بدون مسبح وحديقة خلفية»).
_ROOM_WORD = re.compile(r"(?:ال)?(?:غرف|مجلس|مجالس|صال|مطبخ|مطابخ|مقلط|جناح|ماستر|مكتب|مستودع|مخزن|حمام|دوره|دورات|درج"
                        r"|ممر|غسيل|حديق|حدائق|حوش|فناء|موقف|مواقف|كراج|جراج|مدخل|بهو|ديوانيه|استقبال|سفره|معيشه"
                        r"|شرفه|بلكون|تراس|سطح|ملعب|مصلي|ملحق (?:ال)?خارجي)")
_SPACES = re.compile(r"[^\S\n]*")
_TAIL_RULING = re.compile(r"(?:" + NEGATION + r"|" + BE_NOT + r")(?!\w)")
_TAIL_WANT = re.compile(r"و?" + TAIL_NEW + r"(?!\w)")


def _tail(low, end, definite=False, key=None):
    """(state, to, next_at) of the words of its clause after an item ruled out at ``end`` (see
    above): state "ruled" when there are none, or TAIL_OK's alone, else "unclear"; ``to`` where
    those words end; ``next_at`` where the next item said after «و» begins, if it ends them.
    ``key``: the item's, whose own label words finish its name («بدون سينما منزلية»)."""
    if key == "pool" and _POOL_PREP_NEXT.match(low, end):
        return "ruled", end, None  # «بدون مسبح الآن مع تأسيس مسبح»
    stop = _TAIL_STOP.search(low, end)
    limit = stop.start() if stop else len(low)
    starts = [s for s in _item_starts(low) if end < s < limit]
    words, to, next_at = [], end, None
    name = lambda w: (w.startswith("لل") or definite and w.startswith("ال") and w not in _NOT_NAME
                      or re.sub(r"^ال", "", w) in _name_rest(key))
    for m in _TAIL_WORD.finditer(low, end, limit):
        word = m.group(0).strip(_TAIL_MARKS)
        if m.start() == end or not word:
            continue                    # the item's own word goes on («مسبحين»), or a mark
        at, past = m.start(), m.end()
        straight = not words or (len(words) == 1 and name(words[0]))     # right after the item's name
        later = any(s >= past for s in starts)
        right_after = any(not low[past:s].strip() for s in starts if s >= past)
        room_after = bool(_ROOM_WORD.match(low, _SPACES.match(low, past).end(), limit))
        if _REASON.match(low, at):
            break                       # «لأنه مكلف»: the reason is cut off
        if any(at <= s < past for s in starts):
            next_at = at if word.startswith("و") else None
            break                       # «بدون قبو ومسبح»، «بدون قبو مسبح»
        if straight and definite and _ROOM_NEXT.fullmatch(word):
            break                       # «بدون القبو المجلس 6 × 5 م» (decision 14)
        if len(word) > 1 and word.startswith("و") and _ROOM_WORD.match(low, at + 1, past):
            next_at = at
            break                       # «بدون قبو ومجلس 6 × 5»، «بدون قبو وصالة» (D1-80)
        if word in ("و", "او", "or", "nor", "ولا"):
            if right_after or room_after or (word == "ولا" and later):
                next_at = at if word == "و" else None
                break                   # «بدون قبو أو ملحق»، «ما نبي مسبح ولا حتى مصعد»
        elif word == "مع" and straight:
            if right_after:
                break                   # «بدون قبو مع مسبح ٤ × ٨»: the pool is asked for
        elif word in ("لكن", "ولكن", "بس", "وبس"):
            if later:
                break                   # «بدون مصعد لكن مع تأسيس مصعد»
        elif _TAIL_RULING.match(low, at):
            if later or (word == "وبدون" and room_after):
                break                   # «بدون قبو بدون ملحق»، «بدون قبو ما نبي ملحق»، «ما نبي مسبح ولا مصعد»
        elif _TAIL_WANT.match(low, at):
            break                       # «ومع مسبح»، «ونبي مشب»، «نبي مكانه حديقة»: words that begin another
        words.append(word)
        to = past
    if words and name(words[0]):
        words = words[1:]
    return ("unclear" if words and not _TAIL_OK.fullmatch(" ".join(words)) else "ruled"), to, next_at


# FB-04 round 2 probe: «لا يكون بالمسبح سلم»، «ما يكون للمصعد باب على المجلس»، «بدون سلم للمسبح»،
# «بدون نوافذ بالقبو»، «ما نبي للمسبح سور»: an item said with «بـ/لـ» after a ruling-out word is
# where or whose the thing ruled out is, so it is asked for. Said after a word of wanting or
# needing, «بـ/لـ» marks what is ruled out: «ما ودي ببدروم»، «ما نحتاج لمسبح»، «بدون حاجة لمسبح»،
# and «ما نحتاج للمسبح» with no word after it of its own (_OF_NEXT: not «ال…», «و…», nor
# «أبدًا»). brief-program.mjs (ofAnother) reads the same words.
_FILLER = r"ابد|ابدا|اصلا|نهائيا|بتاتا|خالص|حتي|حاليا|مره|اي"
_GAP_OBJECT = re.compile(r"(?:" + _FILLER + r"|ا?بي|نبي|ا?بغي|ا?بغا|نبغي|نبغا|نريد|اريد|نحتاج|احتاج|يحتاج|تحتاج"
                         r"|ودي|ودنا|بدي|بدنا|يلزم|يلزمنا|حاجه|داعي|لزوم|ضروره)[^\S\n]+")
_OF_NEXT = re.compile(r"[^\S\n]+(?!ال|و)(?!(?:" + _FILLER + r"|لا|ما|مو|مب|مش|غير|ليس|ليست|ممنوع|ممنوعه)"
                      r"(?![^\s.،,؛;:!؟?]))[^\s0-9.،,؛;:!؟?]+")


def _of_another(low, start, end, words, be, said):
    """Whether the item at low[start:end] (one of ``words``), said with «بـ/لـ» after the
    ruling-out words ``be`` («لا/ما يكون») or ``said``, is where or whose the thing they rule
    out is: always after «لا/ما يكون»; after a word between that is not one of wanting or
    needing («بدون سلم للمسبح»); else said with «ال» and a word of its own after it («ما نبي
    للمسبح سور»)."""
    at = start + (1 if low.startswith(("و", "ف"), start) else 0)
    if at >= end or low[at] not in "بل":
        return False
    rest = low[at + 1:end]
    if not any(rest.startswith(cut) and re.fullmatch(words, rest[len(cut):]) for cut in ("", "ال", "ل")):
        return False
    if be:
        return True
    gap = said.group("gap") if said else None
    if gap and not _GAP_OBJECT.fullmatch(gap):
        return True
    definite = rest.startswith("ال") or (low[at] == "ل" and rest.startswith("ل"))
    return definite and bool(_OF_NEXT.match(low, end))
# «بدون قبو ومسبح»: an item said after «و» with no size is left unread (D1-80); the owner is
# asked about it (unclear) when it is one of these, never an ordinary room.
UNCLEAR_KEYS = frozenset(ROOM_WORDS["ask_when_unclear"])
# FB-04 round 4 (F2): «بدون: مسبح، مصعد»، «ما نبي:» and a line for each: a ruling-out word that
# heads a list rules out every item of it, to the end of its line, or through the lines after
# it that each begin with a mark of a list («-»، «•»، «1.»). Round 5 (GM 2026-12-15, decision 1):
# lines with no mark after it are its items too, to a blank line, a heading or the end; and the
# list ends at the first item that asks for something («بدون: قبو، ومع مسبح ومصعد»، «ما نبي: قبو،
# نبي مسبح بداله»، «3. مسبح مطلوب»): that item and those after it are not ruled out.
# brief-program.mjs (listHeads) reads the same words.
_LIST_HEAD = re.compile(r"(?:^|[^\w])(?P<neg>" + NEGATION + r")[^\S\n]*:[^\S\n]*")
_BULLET = re.compile(r"[^\S\n]*(?:[-–—•*·▪]|\d{1,2}[.)\-])")
_LIST_STOP = re.compile(r"[.؛;!؟?]")
LIST_POSITIVE = (r"(?:مع|نبي|نبغي|نبغا|ابي|ابغي|ابغا|نريد|اريد|(?:ال)?مطلوب|(?:ال)?مطلوبه|بداله|بدالها|بدلها|لكن"
                 r"|بس[^\S\n]+نبي)")
_LIST_POSITIVE = re.compile(r"(?<!\w)(?<!ما )(?<!لا )(?<!مو )(?<!مب )(?<!مش )(?<!غير )(?<!ليس )و?" + LIST_POSITIVE
                            + r"(?!\w)")
_LIST_CUT = re.compile(r"[،,;؛\n]")
# Round 6: a word that asks for what follows it («مع مشب»، «نبي مشب»، «المطلوب: مسبح»); the others
# («مسبح مطلوب»، «نبي مسبح بداله») ask for what is before them.
_LIST_AFTER = re.compile(r"و?(?:مع|نبي|نبغي|نبغا|ابي|ابغي|ابغا|نريد|اريد|لكن|بس|المطلوب|المطلوبه)(?!\w)"
                         r"|و?مطلوب(?:ه)?[^\S\n]*:")
_AND_WORD = re.compile(r"(?<!\S)و\S")
# FB-04 round 6 (GM 2026-12-15, decision 8): a line, or a part of a list said on one line, that holds
# «:» with words after it, or that starts with a word of wanting or a storey («المطلوب: مسبح ومصعد»،
# «الدور الأرضي: مجلس ومسبح»، «نبي مسبح»، «الطابق الأول فيه مجلس»), is a heading: the list above it
# ends there. A storey named by its order alone («دور ثالث»، «- الدور الثالث») stays an item of it.
_LIST_HEADING = re.compile(r"[^\S\n]*(?:و?(?:ال)?(?:مطلوب|مطلوبه|نبي|نبغي|نبغا|ابي|ابغي|ابغا|نريد|اريد|نحتاج|احتاج|ودنا|ودي"
                           r"|بدنا|بدي|دور|طابق|ارضي|اول|ثاني|ثالث|رابع|خامس|علوي|سطح))(?!\w)")


def _heading(line):
    """Whether ``line`` (after its mark of a list, if any) is a heading that ends a list (decision 8)."""
    text = line.strip()
    colon = text.find(":")
    if 0 <= colon < len(text) - 1 and text[colon + 1:].strip():
        return True
    if not _LIST_HEADING.match(text):
        return False
    storey = _CAP_STOREY.match(text)
    return not (storey and (not text[storey.end():].strip() or _TAIL_OK.fullmatch(text[storey.end():].strip())))


def _list_end(low, a, b):
    """Where the items of a list in low[a:b] end: where the first item that asks for something
    begins (after a «،», a line, or at its «و»), else ``b``. A word that asks for what follows it
    («مع»، «نبي»، «لكن»، «بس نبي»، «المطلوب:») said after an item of its own part ends the list there:
    the item stays in it, and the words after it are read with it («بدون: مسبح، مصعد لكن نبي مكان
    له»: asked about, round 5; «بدون: مصعد، مسبح ومع مشب»: ruled out, round 6)."""
    m = _LIST_POSITIVE.search(low, a, b)
    if not m:
        return b
    cut = max([c.end() for c in _LIST_CUT.finditer(low, a, m.start())], default=a)
    part = low[cut:m.start()]
    bullet = _BULLET.match(part)
    if _LIST_AFTER.match(low, m.start()) and part[bullet.end() if bullet else 0:].strip(" \tو"):
        return m.start()
    joined = [w.start() for w in _AND_WORD.finditer(low, cut, m.start())]
    return joined[-1] if joined else cut


def _list_heads(low):
    """[(said_from, from, to)] of each list a ruling-out word heads in ``low``: its items lie
    in low[from:to], and the words that rule them out begin at said_from."""
    out = []
    for m in _LIST_HEAD.finditer(low):
        line_end = low.find("\n", m.end())
        line_end = len(low) if line_end < 0 else line_end
        rest = low[m.end():line_end]
        if rest.strip():
            stop = _LIST_STOP.search(rest)
            to = m.end() + (stop.start() if stop else len(rest))
            cuts = list(_LIST_CUT.finditer(low, m.end(), to))
            for i, c in enumerate(cuts):
                if _heading(low[c.end():cuts[i + 1].start() if i + 1 < len(cuts) else to]):
                    to = c.start()          # «بدون: قبو، الدور الأرضي: مجلس ومسبح» (decision 8)
                    break
            out.append((m.start("neg"), m.end(), _list_end(low, m.end(), to)))
            continue
        to, marked = line_end, None
        while to < len(low):
            nxt = low.find("\n", to + 1)
            nxt = len(low) if nxt < 0 else nxt
            line = low[to + 1:nxt]
            if marked is None:
                marked = bool(_BULLET.match(line))
            bullet = _BULLET.match(line)
            if (not bullet) if marked else (not line.strip() or line.rstrip().endswith(":")):
                break
            if _heading(line[bullet.end():] if bullet else line):
                break                       # «المطلوب: مسبح ومصعد» (decision 8)
            to = nxt
        if to > line_end:
            out.append((m.start("neg"), line_end, _list_end(low, line_end, to)))
    return out

_MENTIONS = {}
_KEPT = {}
_FOUND = {}


def _found(low):
    """[(key, start, end, words)] of each word of ABSENT_SPECS in ``low``, in order of place;
    ``start`` takes in the «و/ب/ل/ال» before the word."""
    if low in _FOUND:
        return _FOUND[low]
    found = []
    for key, _, words, kind in ABSENT_SPECS:
        for m in re.finditer(words, low):
            head = _WORD_PREFIX.search(low, max(0, m.start() - 4), m.start())
            start = m.start() - len(head.group(0)) if head else m.start()
            word = m.group(0)
            # Ignore location references («ورا المجلس») and the next room
            # after an excluded item («بدون القبو المجلس 6×5»).
            if key == "majlis":
                before = low[_word_start(low, max(0, start - 40)):start]
                direct = _RULED_BEFORE.search(before)
                if not (direct and not direct.group("gap") or _RULED_FILLED.search(before)
                        or re.search(r"(?:^|\s)(?:اضف|ضف|مع|ابي|ابغي|اريد)\s+$", before)):
                    continue
            if kind == "storey" and word.endswith(("ملحق", "ملاحق")) and (
                    _GROUND_ANNEX.match(low, m.end())
                    or (word in ("ملحق", "الملحق") and _ATTACHED.search(low[max(0, m.start() - 12):m.start()]))):
                continue        # «ملحق أرضي»، «حمام ملحق»: no storey of the building (extra_level)
            found.append((key, start, m.end(), words))
    found.sort(key=lambda f: (f[1], -f[2]))
    if len(_FOUND) > 256:
        _FOUND.clear()
    _FOUND[low] = found
    return found


def _item_starts(low):
    """Where each item ruled_mentions reads, and each storey named by its order, begins in ``low``."""
    return sorted({f[1] for f in _found(low)} | {m.start() for m in _CAP_STOREY.finditer(low)})


def ruled_mentions(low):
    """Every word of ABSENT_SPECS in plain ``low`` (normal(...)[0].lower()), in order of
    place: tuples (key, start, end, state, said_from, said_to). ``start`` takes in the
    «و/ب/ل/ال» before the word; ``state`` is "ruled", "neutral", "unclear" (the owner is asked:
    «بدون قبو ومسبح»، «بدون مسبح خاص») or "asked"; the owner's words that rule a ruled one out,
    or leave an unclear one so, are low[said_from:said_to]. FB-04 round 5 (GM 2026-12-15): a
    mention a ruling-out word is said with is ruled out, asked about, or asked for only by words
    that ask for it («ما أبي غير مسبح»، «لا يكون المسبح قريب من المجلس»، «وحطه ورا البيت»)."""
    if low in _MENTIONS:
        return _MENTIONS[low]
    found = _found(low)
    heads = _list_heads(low)
    out, kept, last, last_only, last_joined, last_next, last_to = [], [], None, False, False, None, 0
    for key, start, end, words in found:
        window = _word_start(low, max(0, start - 18))
        said = _RULED_BEFORE.search(low[window:start])
        wide = _word_start(low, max(0, start - 40))
        before = low[wide:start]
        # «و» right after the item before it, or after the words of its clause, begins an item of its own.
        next_to = last is not None and low.startswith("و", start) and (not low[last[2]:start].strip() or last_next == start)
        # «بدون قبو ومشب 4 × 5» (D1-80, new_item), «بدون قبو وملحق علوي»، «ما يكون فيه مسبح ومصعد»:
        # an item that starts with «و» after the word a ruling-out word reaches past, or right
        # after a ruled-out one, is joined: asked for with a size, else unread («بدون مسبح ومصعد»).
        # FB-04 round 4 (F3): «بدون قبو ومصعد ومسبح»: each item after the first is joined, not the
        # second alone (one joined before it carries the words on); round 5: after one asked about
        # too («بدون مسبح خاص ومصعد»).
        joined = low.startswith("و", start) and (bool(said and said.group("gap"))
                                                  or (next_to and (last[3] in ("ruled", "unclear") or last_joined)))
        state, said_from, said_to, only, next_at, to = "asked", start, end, False, None, end
        definite = bool(_DEFINITE.search(low[start:end]))
        exc = _EXCEPT_BEFORE.search(before)
        be = None if joined else _BE_BEFORE.search(before)
        filled = None if joined else _RULED_FILLED.search(before)
        head = next((h for h in heads if h[1] <= start < h[2]), None)
        if key == "pool" and _pool_prep(low, start):
            state = "neutral"  # even a negated provision does not rule out a pool
        elif head:
            if not _SIZED_NEXT.match(low, end):                         # «بدون: مسبح، مصعد»
                state, to, next_at = _tail(low, end, definite, key)
                said_from, said_to = head[0], (end if state == "ruled" else to)
        elif exc:
            state, said_from = "ruled", wide + exc.start("neg")        # «كل شي إلا المسبح»
        elif _ONLY_BEFORE.search(before) or (next_to and last_only):
            only = True                                                 # «ما أبي غير مسبح»
        elif (not joined and _deducted(low, start)) or _INSTEAD.search(low[_word_start(low, max(0, start - 30)):start]) \
                or (said and said.group("gap") and _GAP_CHANGE.match(said.group("gap"))):
            state = "neutral"                                           # «بدون تغيير المسبح»
        elif (said or filled) and _MOVED.match(low, end):
            only = True                                                 # «شيل المسبح … وحطه ورا البيت»
        elif (be or (said and not joined) or filled) and _of_another(low, start, end, words, be, None if joined else said):
            only = True                                                 # «لا يكون بالمسبح سلم»، «بدون سلم للمسبح»
        elif be or (said and not joined) or filled:
            neg = (wide + be.start("neg") if be else window + said.start("neg") if said and not joined
                   else wide + filled.start("neg"))
            tail, to, next_at = _tail(low, end, definite, key)
            if tail == "ruled":
                state, said_from = "ruled", neg                         # «ما يكون فيه مسبح»، «بدون مسبح أبدًا»
            elif be and not be.group("there") and definite:
                only = True                                             # «لا يكون المسبح قريب من المجلس»
            else:
                state, said_from, said_to = "unclear", neg, to          # «بدون مسبح خاص»
        else:
            after = _RULED_AFTER.match(low, end)
            if after:
                tail, to, next_at = _tail(low, after.end(), definite, key)
                state, said_to = (tail, after.end() if tail == "ruled" else to)     # «المسبح ما نبيه إلا صغير»
            elif joined:
                if _SIZED_NEXT.match(low, end):
                    state = "asked"
                elif key in UNCLEAR_KEYS:
                    state, said_from = "unclear", (window + said.start("neg") if said and said.group("gap") else last[4])
                else:
                    state = "neutral"
            elif _BARE_NOT.search(low[window:start]):
                state = "neutral"
            elif key == "elevator" and (_TAASIS_BEFORE.search(low[max(0, start - 12):start])
                                        or _RESERVED.match(low[end:end + 30])):
                state = "neutral"   # a lift for later: its shaft, reserved (_named_rooms)
            elif last is not None and last[3] in ("ruled", "unclear") and _LISTED_OR.fullmatch(low, last_to, start):
                state, said_from = last[3], last[4]     # «بدون قبو أو ملحق»
        if state == "asked" and not only and low[max(0, start-5):start].rstrip().endswith("او"):
            left = _word_start(low, max(0, start-160))
            items = _SITE_ALTERNATIVES.search(low[left:start])
            if items and not _SIZED_NEXT.match(low, end):
                neg = left + items.start("neg")
                if not re.search(r"(?:ما|لا) *(?:يكون|تكون|يصير|تصير) +$", low[max(0, neg-24):neg]):
                    state, to, next_at = _tail(low, end, definite, key)
                    said_from, said_to = neg, (end if state == "ruled" else to)
        mention = (key, start, end, state, said_from, said_to)
        out.append(mention)
        if only:
            kept.append((start, end))
        if state in ("ruled", "asked", "unclear") or (joined and state == "neutral"):
            last, last_only, last_joined, last_next = mention, only, joined and state in ("unclear", "neutral"), next_at
            last_to = max(end, to, said_to)
    if len(_MENTIONS) > 256:
        _MENTIONS.clear()
        _KEPT.clear()
    _MENTIONS[low], _KEPT[low] = tuple(out), tuple(kept)
    return _MENTIONS[low]


def kept(low, start, end=None):
    """Whether the words around the item at low[start:end] ask for it though a ruling-out
    word is before it: «ما أبي غير مجلس 5 × 6» (ONLY_ASKED), or a mention ruled_mentions
    reads so («لا يكون المسبح قريب من المجلس»، «ما نبي غير مسبح ومصعد»). _Reader.negated
    and brief-program.mjs (kept) read it alike."""
    if _ONLY_BEFORE.search(low[_word_start(low, max(0, start - 40)):start]):
        return True
    ruled_mentions(low)
    stop = start + 1 if end is None else end
    return any(a < stop and start < b for a, b in _KEPT.get(low, ()))


def _ruled_at(reader, key, start):
    """Whether the mention of ``key`` whose word ends the prefix before ``start`` is ruled out,
    or left unclear («كل شي إلا المسبح والمصعد»: the owner is asked, nothing is read)."""
    return any(m[0] == key and m[3] in ("ruled", "unclear") and m[1] <= start < m[2] for m in ruled_mentions(reader.low))


def _absent(reader):
    """One ABSENT_METRIC row per ABSENT_SPECS key the brief rules out and never asks for."""
    mentions = ruled_mentions(reader.low)
    for key, label, _, _ in ABSENT_SPECS:
        mine = [m for m in mentions if m[0] == key]
        ruled = [m for m in mine if m[3] == "ruled"]
        if ruled and not any(m[3] == "asked" for m in mine):
            reader.add(ABSENT_METRIC, ruled[0][4], ruled[0][5], label, ABSENT_SHOWN, 0, key=key)


def absent_rows(brief):
    """The ABSENT_METRIC rows of ``brief`` (its own words only: no edit or decision line)."""
    if not isinstance(brief, str) or not brief.strip():
        return []
    reader = _Reader(_own_words(brief))
    _absent(reader)
    return reader.rows


def ruled_out(brief, key):
    """The owner's own words that rule ``key`` out («مابي قبو»، «البدروم ماله داعي»), or None
    when the brief does not, or asks for it as well."""
    return next((r["evidence"] for r in absent_rows(brief) if r.get("key") == key), None)


def ruled_spans(brief):
    """[(start, end)] in plain(brief) of every mention the brief rules out (acs_dwelling_zoning.asks_for)."""
    return [(m[1], m[2]) for m in ruled_mentions(plain(brief)) if m[3] == "ruled"] if isinstance(brief, str) else []


# FB-04 round 5 (GM 2026-12-15, decision 4): «بدون مطبخ الدور الثاني»، «شيل غرف الدور الثاني»،
# «الغ مطبخ الدور الثاني»، «بدون درج الدور الثالث»: a room or element of a storey is what the
# words rule out, not the storey; only the storey itself as their object is («احذف الدور الثاني»،
# «ما نبي أي دور ثالث»، «بدون إضافة دور ثالث»). brief-program.mjs (ofStorey) reads the same words.
_STOREY_OBJECT = re.compile(r"(?:" + _FILLER + r"|ا?بي|نبي|ا?بغي|ا?بغا|نبغي|نبغا|نريد|اريد|نحتاج|احتاج|يحتاج|تحتاج"
                            r"|ودي|ودنا|بدي|بدنا|يلزم|يلزمنا|حاجه|داعي|لزوم|ضروره|اضافه|زياده|بناء|عمل|تسويه"
                            r"|[نت](?:بني|سوي|ضيف|عمل|زيد|زود|رفع)(?:ون)?|يبني|يضاف|يكون)[^\S\n]+")
_CLAUSE_WORDS = re.compile(r"(?:^|[.،,؛;:!؟?\n])(?P<words>[^.،,؛;:!؟?\n]*)\Z")
# FB-04 round 6 (GM 2026-12-15, decision 11): «فيلا، صراحة الدور الثالث ما نبيه»، «أكيد الدور الثالث مو
# لازم»، «ما نبي نبني/نسوي/نضيف الدور الثالث»: a word of his own about what he says, or a verb of
# building or adding, before the storey is no room it belongs to: the storey is ruled out (capped).
_LEADS = frozenset(("و", "ف", "ثم", "لكن", "بس", "اما", "يعني", "صراحه", "بصراحه", "اكيد", "طبعا", "اصلا", "حقيقه",
                    "فعلا", "والله", "ترى", "تري", "عاد", "حاليا", "ايضا", "كذلك", "برضو", "انا", "احنا", "نحن"))


def _of_storey(low, start, end, said):
    """Whether the storey at low[start:end], said with «ال», is named as where a room or an
    element is (decision 4 above): a word other than wanting or adding between it and the
    ruling-out words ``said`` before it, or a word of its clause right before it when they
    follow it («غرف الدور الثاني ما نبيها»)."""
    if not low[start:end].lstrip("و").startswith("ال"):
        return False
    if said is not None:
        gap = said.group("gap")
        return bool(gap) and not _STOREY_OBJECT.fullmatch(gap)
    words = _CLAUSE_WORDS.search(low, 0, start).group("words").split()
    return bool(words) and words[-1] not in _LEADS


def said_state(low, start, end):
    """(from, to, state) of the owner's words that rule out the one item at low[start:end] by
    themselves (not as one of a list), state "ruled", or leave it asked about ("unclear":
    «بدون دور ثالث كبير»), or None: ruled_mentions' reading of a single item, for the storey
    named by its order (level_cap)."""
    window, wide = _word_start(low, max(0, start - 18)), _word_start(low, max(0, start - 40))
    before = low[wide:start]
    said = _RULED_BEFORE.search(low[window:start])
    exc = _EXCEPT_BEFORE.search(before)
    if exc:
        return wide + exc.start("neg"), end, "ruled"
    if _ONLY_BEFORE.search(before) or _deducted(low, start) or (said and said.group("gap") and _GAP_CHANGE.match(said.group("gap"))):
        return None
    definite = bool(_DEFINITE.search(low[start:end]))
    after = _RULED_AFTER.match(low, end)
    if said and said.group("gap") and low.startswith("و", start):
        if not after:
            return None                 # joined: «بدون قبو ودور ثالث» (level_cap)
        tail, to, _ = _tail(low, after.end(), definite)
        return (start, after.end(), "ruled") if tail == "ruled" else (start, to, "unclear")
    be = _BE_BEFORE.search(before)
    filled = None if said or be else _RULED_FILLED.search(before)
    if be or said or filled:
        if _MOVED.match(low, end) or (said and not be and _of_storey(low, start, end, said)):
            return None
        neg = wide + be.start("neg") if be else window + said.start("neg") if said else wide + filled.start("neg")
        tail, to, _ = _tail(low, end, definite)
        if tail == "ruled":
            return neg, end, "ruled"
        return None if be and not be.group("there") and definite else (neg, to, "unclear")
    if after and not _of_storey(low, start, end, None):
        tail, to, _ = _tail(low, after.end(), definite)
        return (start, after.end(), "ruled") if tail == "ruled" else (start, to, "unclear")
    return None


def said_ruled(low, start, end):
    """(from, to) of said_state's words when they rule the item out, else None."""
    said = said_state(low, start, end)
    return said[:2] if said and said[2] == "ruled" else None


# ── the storeys a storey ruled out by its order caps (FB-04 rounds 2 and 3) ─
# «فيلا، بدون دور ثالث»، «ما نبي دور رابع»، «الدور الثالث لا»: with no storey count stated,
# the storeys are at most the order (GM 2026-12-15, round 3: the ground floor is «الأرضي» and
# the orders count above it, so a third ruled out keeps the ground, the first and the second),
# a row (LEVEL_MAX_METRIC) the review blocks a design above, on every path, as it does an
# absence row. The count is ACS's reading, not his words: the row names the storeys kept and
# says «هكذا فهمنا». A count the brief states at or under the cap wins (no row); one above it
# («فيلا 4 أدوار، بدون دور ثالث»), in a form field or in an edit, is asked about on the page
# and noted by the review, never decided alone. An edit that adds the storey ruled out
# («أضف دور ثالث») is his newer word: the cap gives way to it (_follow_level_cap).
# brief-program.mjs (levelCap, statedRooms, levelMaxShown) reads the same words.
LEVEL_MAX_METRIC = "stated_level_max"
LEVEL_MAX_LABEL = "عدد الأدوار"
_CAP = ROOM_WORDS["level_cap"]
_CAP_STOREY = re.compile(_CAP["storey"])
_CAP_COUNT = re.compile(_CAP["count"])


def storeys_said(n):
    """«دور واحد»، «دوران»، «3 أدوار»، «11 دورًا»."""
    return "دور واحد" if n == 1 else "دوران" if n == 2 else ("%d أدوار" % n if 3 <= n <= 10 else "%d دورًا" % n)


def level_max_kept(n):
    """«3 أدوار على الأكثر (الأرضي والأول والثاني)»: the storeys a cap of ``n`` keeps."""
    floors = _CAP["floors"]
    kept = " و".join(floors[:n]) if type(n) is int and 1 <= n <= len(floors) else ""
    return "%s على الأكثر%s" % (storeys_said(n), " (%s)" % kept if kept else "")


def level_max_shown(n, words=""):
    """«3 أدوار على الأكثر (الأرضي والأول والثاني) — هكذا فهمنا «بدون دور ثالث»»: ACS's reading of
    his ``words``, said as such (GM 2026-12-15, round 3); brief-program.mjs levelMaxShown says the same."""
    words = _cut_words(words)
    return level_max_kept(n) + (" — هكذا فهمنا «%s»" % words if words else "")


def _count_value(m):
    if m.group(1):
        return int(m.group(1)) if m.group(1).isdigit() else _CAP["numbers"].get(m.group(1))
    if m.group(2):
        return 2
    if m.group(3):
        return 1
    if m.group(4):
        return int(m.group(4)) + 1
    return 3 if m.group(6) else 2


def level_cap(low):
    """What plain ``low`` says of its storeys by their order: {"caps": [(n, from, to)] of each
    storey it rules out by its order (n: the storeys it keeps: the ground floor and the orders
    below it), "unclear": [(from, to, word_from,
    word_to)] of one said after «و» («بدون قبو ودور ثالث»), "counts": [(n, start, end)] of
    each storey count it states and does not rule out}."""
    caps, unclear, counts = [], [], []
    for m in _CAP_STOREY.finditer(low):
        start, end, n = m.start(), m.end(), _CAP["ordinals"][m.group(1)]
        window = _word_start(low, max(0, start - 18))
        said = _RULED_BEFORE.search(low[window:start])
        if said and said.group("gap") and low.startswith("و", start) and not _SIZED_NEXT.match(low, end) \
                and not _RULED_AFTER.match(low, end):
            unclear.append((window + said.start("neg"), end, start + 1, end))
            continue
        words = said_state(low, start, end)
        if words and words[2] == "ruled":
            caps.append((n, words[0], words[1]))
        elif words:                     # «بدون دور ثالث كبير»: asked about (round 5)
            unclear.append((words[0], words[1], start + (1 if low.startswith("و", start) else 0), end))
    for m in _CAP_COUNT.finditer(low):
        n = _count_value(m)
        if n and not said_state(low, m.start(), m.end()):
            counts.append((n, m.start(), m.end()))
    return {"caps": caps, "unclear": unclear, "counts": counts}


def _his_count(row):
    """Whether ``row`` is a storey count the owner asked for (his words, a form field or an edit)."""
    return (isinstance(row, dict) and row.get("metric") == "level_count" and row.get("source") == "requested"
            and not row.get("role") and type(row.get("expected")) is int)


def _level_cap(reader, stated=(), rows=None):
    """The LEVEL_MAX_METRIC row of a storey the brief rules out by its order (level_cap):
    read when the brief states no storey count. A count he states that is over the cap
    («فيلا 4 أدوار، بدون دور ثالث») is asked about instead (unclear_items). ``rows``: a
    revision's rows (with_absent), where his count wins only as a row of its own and at or
    under the cap: a revision that holds none (a plan read from a file, a count the floor
    reader set aside) holds the cap, and one above it (a form field, an edit) is asked about
    (_cap_asked)."""
    if LEVEL_MAX_METRIC in stated:
        return
    said = level_cap(reader.low)
    if not said["caps"]:
        return
    n, a, b = min(said["caps"])
    if any(c[0] > n for c in said["counts"]):
        return                          # asked about, never decided alone (unclear_items)
    if rows is None:
        if said["counts"]:
            return
    else:
        held = [r["expected"] for r in rows if _his_count(r)]
        if held and all(c <= n for c in held):
            return                      # a count of his is held (his words, the form or an edit)
                                        # and wins: the review holds the design to that count
    words = reader.brief[reader.where[a]:reader.where[b - 1] + 1]
    reader.add(LEVEL_MAX_METRIC, a, b, LEVEL_MAX_LABEL, level_max_shown(n, words), n)


def _cap_asked(rows, whole):
    """``rows`` with each LEVEL_MAX_METRIC row of his brief that a storey count of his in
    ``whole`` is above (a form field, an edit, or his words the cap reader did not read as a
    count) marked as asked about (GM 2026-12-15, round 3: a conflict, never silent): the review
    notes both and does not hold the design to the cap (_measure, cap_note)."""
    counts = [r for r in whole if _his_count(r)] if isinstance(whole, list) else []
    if not counts or read_by_ai(whole):
        return rows
    out = []
    for row in rows:
        if isinstance(row, dict) and row.get("metric") == LEVEL_MAX_METRIC and row.get("source_id") == SOURCE_ID \
                and type(row.get("expected")) is int and not row.get("conflict") and not row.get("lifted"):
            over = [r for r in counts if r["expected"] > row["expected"]]
            if over:
                source = over[0].get("source_id")
                row = dict(row, conflict=over[0]["expected"], asked=_cut_words(over[0].get("evidence")),
                           asked_in="form" if source == "brief:form" else "brief" if source in READ_IDS else "chat")
        out.append(row)
    return out


def cap_note(row):
    """The review's note on a LEVEL_MAX_METRIC row asked about (_cap_asked, _follow_level_cap)
    or given way to his newer request (lifted), in his words."""
    n, asked = row.get("expected"), _cut_words(row.get("asked"))
    words = _cut_words(row.get("was") or (row.get("said") or _his_edit_words(row) if row.get("source_id") == CHAT_SOURCE
                                          else row.get("evidence")))
    if row.get("lifted"):
        first, of = (("طلبتَ في تعديل سابق", "من تعديلك السابق") if row.get("was_in") == "chat"
                     else ("كتبتَ في وصفك", "من وصفك"))
        return ("%s «%s»، ثم طلبتَ في تعديلك «%s». اعتمد ACS طلبك الأحدث: لم يعد عدد الأدوار محدودًا بما "
                "فهمناه %s، وهو %s. هذه ملاحظة لا تمنع الاعتماد." % (first, words, asked, of, level_max_kept(row.get("was_max"))))
    other = {"form": "وفي حقل عدد الأدوار %s" % row.get("conflict"), "brief": "وكتبتَ «%s»" % asked}.get(
        row.get("asked_in"), "وطلبتَ في تعديلك «%s»" % asked)
    first = "طلبتَ في تعديل سابق" if row.get("source_id") == CHAT_SOURCE else "كتبتَ في وصفك"
    return ("%s «%s»، وفهمنا منه %s، %s؛ ولم يتضح عدد الأدوار المطلوب، فلم يطبّق ACS هذا الحد على "
            "التصميم. اكتب العدد الذي تريده. هذه ملاحظة لا تمنع الاعتماد." % (first, words, level_max_kept(n), other))


def _his_edit_words(row):
    """His words in the evidence of a cap row an edit stated before round 5 kept them («… — هكذا
    فهمنا «ما نبي دور ثالث»»): the words after the last «, never ACS's label."""
    was = str(row.get("evidence") or "")
    return was[was.rfind("«") + 1:].rstrip("»").strip() if "«" in was else ""


def cap_rows(brief, rows=None):
    """The LEVEL_MAX_METRIC row of ``brief``'s own words, if any (_level_cap; with_absent
    passes the revision's ``rows``)."""
    if not isinstance(brief, str) or not brief.strip():
        return []
    reader = _Reader(_own_words(brief))
    _level_cap(reader, (), rows)
    return reader.rows


def is_service_roof(building, level):
    """A labelled upper roof containing only a stair/lift head and circulation.
    Keep its geometry for egress, access, area and structural checks. A roof
    name alone, an empty template or even one occupied room is insufficient.
    """
    if not isinstance(level, dict) or not isinstance(level.get('template'), str):
        return False
    index = level.get('index')
    if type(index) is not int or index <= 0:
        return False
    labels = {str(level.get(k) or '').strip().lower() for k in ('id', 'name', 'kind', 'template')}
    if not labels.intersection({'roof', 'roof_access', 'roof_service', 'service_roof', 'السطح', 'سطح', 'بيت الدرج'}):
        return False
    floor = (building.get('floors') or {}).get(level['template'])
    rooms = floor.get('rooms') if isinstance(floor, dict) else None
    if not isinstance(rooms, list) or not rooms or not all(isinstance(r, dict) and _rect(r) for r in rooms):
        return False
    return any(core_room(r) for r in rooms) and all(
        core_room(r) or str(r.get('role') or '').strip().lower() in ('corridor', 'landing', 'roof_deck') for r in rooms)


def storeys_drawn(model):
    """The storeys ``model`` draws that a storey count counts (occupied, and neither a
    basement, a mezzanine nor a roof annex: storey_kind), each named as the review names a
    level: «الدور الأول (L1)», its id alone when it has no name."""
    out = []
    for lv in model.get("levels") or []:
        if not (isinstance(lv, dict) and lv.get("kind") != "roof" and isinstance(lv.get("template"), str)
                and storey_kind(model, lv) is None and not is_service_roof(model, lv)):
            continue
        name, lid = str(lv.get("name") or "").strip(), str(lv.get("id") or "").strip()
        out.append("%s (%s)" % (name, lid) if name and lid and name != lid else name or lid or lv["template"])
    return out


# ── what the owner is asked about before any paid call, and the review notes ──
# GM 2026-12-15 (FB-04 round 2): an unclear item («بدون قبو ومسبح») and a storey count above
# a storey the brief rules out by its order («فيلا ثلاث أدوار، بدون دور ثالث») are neither
# decided nor passed over: the page asks (brief-program.mjs unclearItems, unclearQuestion) and the review
# says so in the owner's words on every path (check, BRIEF_UNCLEAR, advisory).
UNCLEAR_CODE = "BRIEF_UNCLEAR"


def _bare(word):
    """The item without its article: «المسبح» → «مسبح»; a noun and its adjective lose both
    («الدور الثالث» → «دور ثالث», «المطبخ الخارجي» → «مطبخ خارجي», FB-04 round 5)."""
    words = word.split(" ")
    if len(words) > 1 and all(w.startswith("ال") and len(w) > 3 for w in words):
        return " ".join(w[2:] for w in words)
    return word[2:] if word.startswith("ال") and len(word) > 3 else word


def _feminine(key):
    return any(w.endswith("ة") for w in _ABSENT_LABEL.get(key, "").split())


def unclear_items(brief):
    """[(id, quote, item, item_bare, feminine, others, how)] of what ``brief``'s own words leave
    unclear: each optional item said after «و» right after one it rules out, and a storey count
    above the storeys left by one it rules out by its order (item None, quote the count's words
    and the order's). Items the same words leave unclear («بدون قبو ومصعد ومسبح») are one item,
    asked about once (FB-04 round 4, F3): ``others`` holds (key, item, item_bare, feminine) of
    each after the first, and ``quote`` all their words. ``how``: "joined" (said after «و»),
    "said" (words of its clause after it: «بدون مسبح خاص», round 5), "both", "count", "rooms"
    (a flat's rooms with no word of which are bedrooms, flat_rooms), or None (a storey count)."""
    if not isinstance(brief, str) or not brief.strip():
        return []
    text = _own_words(brief)
    low, where = normal(text)
    low = low.lower()
    original = lambda a, b: text[where[a]:where[b - 1] + 1].strip()
    out, seen, groups = [], set(), {}
    mentions = ruled_mentions(low)
    asked = {m[0] for m in mentions if m[3] == "asked"}
    rear = _rear_majlis(low, mentions)
    for key, start, end, state, said_from, said_to in mentions:
        if key == "majlis" and rear == (said_from, said_to):
            continue
        if state != "unclear" or key in seen or key in asked:
            continue                    # decision 13: asked for elsewhere (qualified_items)
        seen.add(key)
        word = original(start + 1 if low.startswith("و", start) else start, end)
        if said_from in groups:
            at = groups[said_from]
            item = out[at]
            out[at] = item[:1] + (original(said_from, said_to),) + item[2:5] + (
                item[5] + ((key, word, _bare(word), _feminine(key)),), item[6])
            continue
        groups[said_from] = len(out)
        out.append(("brief-unclear-" + key, original(said_from, said_to), word, _bare(word), _feminine(key), (),
                    "said" if said_to > end else "joined"))
    said = level_cap(low)
    for said_from, said_to, a, b in said["unclear"][:1]:
        word = original(a, b)
        out.append(("brief-unclear-level", original(said_from, said_to), word, _bare(word), False, (),
                    "said" if said_to > b else "joined"))
    if said["caps"] and said["counts"]:
        n, a, b = min(said["caps"])
        over = [c for c in said["counts"] if c[0] > n]
        if over:
            out.append(("brief-level-cap", "%s» و«%s" % (original(over[0][1], over[0][2]), original(a, b)), None, None,
                        False, (), None))
    # FB-37 (D1-38): an item ruled out in one place and asked for in another («بدون قبو» … «غرفة
    # خادمة في القبو»). The review counts it as asked for (_absent); he is asked which he means.
    ruled = {}
    for key, start, end, state, said_from, said_to in mentions:
        if state == "ruled":
            ruled.setdefault(key, (said_from, said_to))
    done = set()
    for key, start, end, state, said_from, said_to in mentions:
        if state != "asked" or key not in ruled or key in done:
            continue
        done.add(key)
        word = original(start + 1 if low.startswith("و", start) else start, end)
        out.append(("brief-conflict-" + key, "%s» و«%s" % (original(*ruled[key]), original(_clause_start(low, start),
                                                                                         _clause_end(low, end))),
                    word, _bare(word), _feminine(key), (), "both"))
    # Two counts for the same rooms («خمس غرف نوم … المجموع ٤ غرف نوم»): neither is read (_bedrooms,
    # _bathrooms); he is asked how many.
    seen_counts = set()
    for family, level, spans in _read(text).conflicts:
        quotes = []
        for a, b in spans:
            said = original(a, b)
            if said not in quotes:
                quotes.append(said)
        rid = "brief-conflict-count-%s%s" % (family, "" if level is None else "-%s" % level)
        if rid in seen_counts or len(quotes) < 2:
            continue
        seen_counts.add(rid)
        what = _PLURAL[family][len("عدد "):]
        out.append((rid, "» و«".join(quotes), what, what, False, (), "count"))
    rooms = flat_rooms(low)
    if rooms:
        out.append(("brief-flat-rooms", original(*rooms), "غرف النوم", "غرف النوم", False, (), "rooms"))
    return out


# «كل شقة مكونة من أربع غرف»: four bedrooms, or four rooms with the majlis and the living room?
# The words do not say, so no row counts them; he is asked how many are bedrooms, and the review
# says they were not counted (2026-12-24). A brief that gives its bedrooms is not asked.
# brief-program.mjs unclearRooms reads the same words.
_FLAT_ROOMS = re.compile(
    r"(?<![\w])(?:[وفل]?كل\s+شقه|[وبل]?(?:ال)?(?:شقه|شقق|شقتين|شقتان))(?:\s+(?:ال)?(?:واحده|سكنيه|منها|منهما))?\s*:?"
    r"(?:\s+(?:[يت]تكون|مكونه|[يت]?حتوي|[يت]ضم|[يت]شمل|فيها|بها|عباره|من|علي|عن)){0,3}\s+" + COUNT
    + r"\s+غرف(?!\w)(?!\s+(?:لل|ال)?(?:نوم|ماستر))")
_BEDROOMS_SAID = re.compile(r"(?<![\w])(?:" + COUNT[len("(?P<n>"):-1] + r")\s+غرف\s+(?:لل|ال)?نوم|غرفت(?:ين|ان|ي|ا)\s+(?:لل|ال)?نوم"
                            r"|غرف\s+(?:ال)?نوم\s*[:=]?\s*\d|(?<!\w)للنوم(?!\w)")


def flat_rooms(low):
    """Where ``low`` gives a flat a number of rooms without saying which are bedrooms, or None."""
    text, at = _tight(low)
    m = None if _BEDROOMS_SAID.search(text) else _FLAT_ROOMS.search(text)
    return (at[m.start() + text.startswith("و", m.start())], at[m.end() - 1] + 1) if m else None


_CLAUSE_MARK = re.compile(r"[،,.؛;:\n]")


def _clause_start(low, pos):
    """Where the clause holding ``pos`` starts: after the last mark before it («غرفة خادمة في القبو»),
    at most 40 characters back, at a word's start (brief-program.mjs clauseStart)."""
    start = max([m.end() for m in _CLAUSE_MARK.finditer(low, 0, pos)] or [0])
    if pos - start > 40:
        space = low.find(" ", pos - 40, pos)
        start = space + 1 if space >= 0 else pos - 40
    while start < pos and low[start] == " ":
        start += 1
    return start


def _clause_end(low, pos):
    """Where the clause holding ``pos`` ends: at the next mark, at most 30 characters on, at a word's
    end (brief-program.mjs clauseEnd)."""
    mark = _CLAUSE_MARK.search(low, pos)
    end = mark.start() if mark else len(low)
    if end - pos > 30:
        space = low.rfind(" ", pos, pos + 30)
        end = space if space >= 0 else pos + 30
    while end > pos and low[end - 1] == " ":
        end -= 1
    return end


def qualified_items(brief):
    """[(id, quote, item, item_bare, feminine)] of each item ``brief``'s own words ask for in one place
    («فيلا دورين مع مسبح») and leave unclear in another («لا يطل المسبح على الشارع»): FB-04 round 6
    (GM 2026-12-15, decision 13) it is asked for, never asked about again; what he says of where or
    how it goes is a note of the review (qualified_note). brief-program.mjs qualifiedItems reads alike."""
    if not isinstance(brief, str) or not brief.strip():
        return []
    text = _own_words(brief)
    low, where = normal(text)
    low = low.lower()
    original = lambda a, b: text[where[a]:where[b - 1] + 1].strip()
    mentions = ruled_mentions(low)
    asked = {m[0] for m in mentions if m[3] == "asked"}
    out, seen = [], set()
    for key, start, end, state, said_from, said_to in mentions:
        if state != "unclear" or key not in asked or key in seen:
            continue
        seen.add(key)
        word = original(start + 1 if low.startswith("و", start) else start, end)
        out.append(("brief-qualified-" + key, original(said_from, said_to), word, _bare(word), _feminine(key)))
    return out


def qualified_note(item):
    """The review's note of an item asked for, with words of his about it elsewhere (qualified_items)."""
    rid, quote, word, bare, feminine = item
    ending, its = ("ة", "ها") if feminine else ("ًا", "ه")
    return ("كتبتَ في وصفك «%s»، وطلبتَ «%s» في موضع آخر منه، فعدّ%s ACS مطلوب%s؛ ولم يتحقق ACS مما كتبته عن مكان%s "
            "أو شكل%s: راجع%s في التصميم. هذه ملاحظة لا تمنع الاعتماد." % (quote, bare, its, ending, its, its, its))


def unclear_keys(brief):
    """{key: (quote, item, item_bare, feminine, how)} of each item ``brief``'s own words leave
    unclear, one by one (acs_dwelling_zoning: neither planned nor counted until he answers)."""
    out = {}
    for rid, quote, word, bare, feminine, others, how in unclear_items(brief):
        if rid.startswith("brief-unclear-") and word is not None and rid != "brief-unclear-level":
            out[rid[len("brief-unclear-"):]] = (quote, word, bare, feminine, how)
            for key, w, b, f in others:
                out[key] = (quote, w, b, f, how)
    return out


def _named_all(word, others):
    """«مصعد» و«مسبح»: every item an unclear item names."""
    return "«%s»" % "» و«".join([word] + [o[1] for o in others])


def _unclear_words(how):
    """(also, about): «أيضًا» after «مستبعد» for an item said after «و» («بدون قبو ومسبح»), «بما
    كتبته عنه» after «مطلوب» for one with words of its own after it («بدون مسبح خاص», round 5)."""
    return ("", " بما كتبته عنه") if how == "said" else (" أيضًا", "")


def unclear_question(item):
    """The page's question about an unclear item (brief-program.mjs unclearQuestion says the same)."""
    rid, quote, word, bare, feminine, others, how = item
    if word is None:
        return "كتبتَ «%s»: كم عدد الأدوار المطلوب؟ اكتب العدد الذي تريده في الوصف أو في حقل عدد الأدوار." % quote
    if how == "count":
        return "كتبتَ «%s»: كم عدد %s المطلوب؟ اكتب العدد الذي تريده مرة واحدة في الوصف." % (quote, word)
    if how == "rooms":
        return ("كتبتَ «%s»: كم منها غرف نوم؟ اكتب عدد غرف النوم في الوصف، واذكر المجلس والصالة إن كانا من هذه الغرف." % quote)
    if how == "both":
        ending = "ة" if feminine else ""
        return "كتبتَ «%s»: هل «%s» مطلوب%s أم مستبعد%s؟ اكتب «مع %s» أو «بدون %s» مرة واحدة في الوصف." % (
            quote, bare, ending, ending, bare, bare)
    also, about = _unclear_words(how)
    if others:
        return "كتبتَ «%s»: هل كلٌّ من %s مستبعد%s أم مطلوب%s؟ اكتب «بدون» أو «مع» قبل كلٍّ منها في الوصف." % (
            quote, _named_all(word, others), also, about)
    ending = "ة" if feminine else ""
    return "كتبتَ «%s»: هل «%s» مستبعد%s%s أم مطلوب%s%s؟ اكتب «بدون %s» أو «مع %s» في الوصف." % (
        quote, word, ending, also, ending, about, bare, bare)


def unclear_note(item):
    """The review's advisory about an unclear item, in the owner's words."""
    rid, quote, word, bare, feminine, others, how = item
    if word is None:
        return ("كتبتَ في وصفك «%s»، ولم يتضح عدد الأدوار المطلوب، فلم يطبّق ACS الحد الأعلى للأدوار على التصميم. "
                "اكتب العدد الذي تريده. هذه ملاحظة لا تمنع الاعتماد." % quote)
    if how == "count":
        return ("كتبتَ في وصفك «%s»، ولم يتضح عدد %s المطلوب، فلم يُعدّ في المراجعة. اكتب العدد الذي تريده مرة "
                "واحدة في الوصف. هذه ملاحظة لا تمنع الاعتماد." % (quote, word))
    if how == "rooms":
        return ("كتبتَ في وصفك «%s»، ولم يتضح كم منها غرف نوم، فلم تُعدّ في المراجعة. اكتب عدد غرف النوم في الوصف. "
                "هذه ملاحظة لا تمنع الاعتماد." % quote)
    if how == "both":
        ending, it = ("ة", "ها") if feminine else ("ًا", "ه")
        return ("كتبتَ في وصفك «%s»، فعدّ%s ACS مطلوب%s ولم يتحقق من أنك تريد%s. اكتب «مع %s» أو «بدون %s» مرة "
                "واحدة في الوصف. هذه ملاحظة لا تمنع الاعتماد." % (quote, it, ending, it, bare, bare))
    also, about = _unclear_words(how)
    if others:
        return ("كتبتَ في وصفك «%s»، ولم يتضح هل كلٌّ من %s مستبعد%s أم مطلوب%s؛ لم يُعدّ أيٌّ منها في المراجعة. "
                "اكتب «بدون» أو «مع» قبل كلٍّ منها في الوصف. هذه ملاحظة لا تمنع الاعتماد." % (
                    quote, _named_all(word, others), also, about))
    ending = "ة" if feminine else ""
    return ("كتبتَ في وصفك «%s»، ولم يتضح هل «%s» مستبعد%s%s أم مطلوب%s%s؛ لم يُعدّ في المراجعة. اكتب «بدون %s» "
            "أو «مع %s» في الوصف. هذه ملاحظة لا تمنع الاعتماد." % (quote, word, ending, also, ending, about, bare, bare))


CAPACITY_LABEL = ROOM_WORDS["capacity"]["label"]
NOT_CHECKED = "غير مفحوصة بعد"
_CAPACITY = re.compile(ROOM_WORDS["capacity"]["pattern"])
_CAPACITY_EXCLUDED = re.compile(ROOM_WORDS["capacity"]["excluded"])


def _capacity(reader):
    """«يتسع 500 مصلٍ»، «بسعة 300 طالب» (G-04): the capacity the owner states is a row,
    said «غير مفحوصة بعد» until ACS can check it. No area per person is assumed."""
    for m in _CAPACITY.finditer(reader.low):
        n = int(m.group(1).replace(",", ""))
        if (not n or reader.negated(m.start(), m.end())
                or _CAPACITY_EXCLUDED.search(reader.low, max(0, m.start() - 60), m.start())):
            continue
        who = reader.brief[reader.where[m.start(2)]:reader.through_marks(reader.where[m.end(2) - 1] + 1)]
        reader.add("stated_capacity", m.start(), m.end(), CAPACITY_LABEL, "%d %s — %s" % (n, who, NOT_CHECKED), n,
                   marks=True, unit="people")


# ── the entrance side the owner states (GM decision 07, 2026-12-08) ──────────
# «المدخل من الشمال»، «مدخل العائلة من الشمال»، «المدخل الرئيسي على الشارع الشرقي»، «باب
# البيت جهة الجنوب» name the side of the building's main (family) entrance, for a
# building of flats its lobby's: a row (role "main") held against the plan's ground
# entrance door. «يدخل ضيف المجلس من الشرق» names the guests' entrance (role "guest"),
# read as acs_plot_rules.guest_entrance_side reads it for the guest door. The side
# follows the words at once: «المدخل على الشارع» (no side), «مدخل السيارات من الشمال»,
# «مدخل الشقة من البسطة» make no row. Over plain() text; brief-program.mjs
# (entranceSides) reads the same words alike (test_entrance_side).
SIDE_NAME = {"N": "الشمال", "E": "الشرق", "S": "الجنوب", "W": "الغرب"}
_SIDE_KEY = {"شمال": "N", "شرق": "E", "جنوب": "S", "غرب": "W"}
ENTRANCE_ROLES = ("main", "guest", "service")
ENTRANCE_LABEL = {"main": "المدخل الرئيسي", "guest": "مدخل الضيوف", "service": "مدخل الخدمة"}
_TO_PLACE = r"(?:(?:جهه|واجهه|ناحيه|طرف|شارع|اتجاه|جانب)\s+(?:ال)?)?"
_SIDE_WORD = (r"(?P<side>شمال|شرق|جنوب|غرب)(?:ي|يه)?(?![\w])"
              r"(?!\s+(?:ال)?(?:شرق|غرب)(?:ي|يه)?(?![\w]))")          # «الشمال الشرقي»: a corner, not a side
_AT_SIDE = (r"\s+(?:(?:من|علي|في|الي|نحو|باتجاه|ناحيه|جهه)\s+(?:ال)?|لل|بال|ب|ل)" + _TO_PLACE + _SIDE_WORD)
_MAIN_ENTRANCE = re.compile(
    r"(?<![\w])[وف]?(?P<entry>"
    r"(?:ال)?مدخل(?:\s+(?:ال)?رئيسي(?:ه)?)?"
    r"(?:\s+(?:لل|ل)?(?:ال)?(?:عائله|اسره|اهل|بيت|منزل|فيلا|فله|عماره|مبني|بنايه|سكن|دار))?(?:\s+(?:ال)?رئيسي(?:ه)?)?"
    r"|(?:ال)?باب\s+(?:ال)?(?:رئيسي|بيت|منزل|فيلا|فله|عماره|مبني|بنايه|سكن|دار)(?:\s+(?:ال)?رئيسي)?"
    r"|[تي]دخل\s+(?:ال)?(?:عائله|اسره|اهل)"
    r")(?:\s+(?:ال)?واحد(?:ه)?)?(?:\s+(?:يكون|تكون|يطل|تطل|مطل|يفتح|مفتوح|يقع))?" + _AT_SIDE)   # «ومدخل رئيسي واحد من الجنوب»
# The guests' side is read as the guest door's is (acs_plot_rules.guest_side_reading, here over
# plain() text): from the guests' entry words first, then the first guest word, over its own
# clause («بمجلس رجال، يدخل ضيف المجلس من الشرق» is read from «ضيف»; «مجلس يطل من الشمال،
# وباب خاص للضيوف من الشرق» is the east); a reading that differs from the guest door's is no row.
# A chat request for the guests' door («انقل مدخل الضيوف إلى الشرق»).
# Service access is a distinct entrance; never let its direction certify the main entrance.
_SERVICE_ENTRY_WORD = r"(?:ال)?(?:مدخل|باب|بوابه)\s+(?:خاص\s+)?(?:لل|ل|ال)?خدم(?:ه|ات)(?!\w)"
_SERVICE_ENTRANCE = re.compile(r"(?<!\w)[وف]?(?P<entry>" + _SERVICE_ENTRY_WORD
    + r")(?:\s+(?:ال)?مستقل)?\s+(?:(?:من|علي|في|جهه|ناحيه|الي|باتجاه)\s+)?(?:ال)?" + _SIDE_WORD)
_SERVICE_LABEL = re.compile(r"(?<!\w)[وف]?(?:" + _SERVICE_ENTRY_WORD
    + r"|(?:ال)?(?:ردهه|بهو|ممر)\s+(?:ال)?خدم(?:ه|ات)|service (?:entrance|entry|door|lobby))(?!\w)")
_MAIN_DIRECTION = re.compile(r"(?<!\w)[وف]?(?P<entry>(?:ال)?مدخل\s+(?:ال)?رئيسي)\s+(?:ال)?" + _SIDE_WORD)
_GUEST_REQUEST = re.compile(r"(?<![\w])[وف]?(?P<entry>(?:ال)?(?:مدخل|باب))\s+(?:خاص\s+)?(?:لل|ال)?(?:ضيف|ضيوف|مجلس)" + _AT_SIDE)
# «من الشمال إلى الشرق»: in an edit request the side after «إلى» is the new one.
_TO_SIDE = re.compile(r"\s*(?:(?:الي|نحو|باتجاه)\s+(?:ال)?|لل)" + _TO_PLACE + _SIDE_WORD)


def _entrance_row(reader, role, start, end, side):
    reader.add("stated_entrance_side", start, end, ENTRANCE_LABEL[role], SIDE_NAME[side], side, role=role)


def _entrances(reader):
    """One row for the main entrance's side, one for the guests', when the brief states it
    in words; none where its words name two sides (unclear) or rule it out."""
    found = [(m, _SIDE_KEY[m.group("side")]) for pattern in (_MAIN_ENTRANCE, _MAIN_DIRECTION) for m in pattern.finditer(reader.low)
             if not reader.negated(m.start("entry"), m.end())]
    if found and len({side for _, side in found}) == 1:
        _entrance_row(reader, "main", found[0][0].start("entry"), found[0][0].end(), found[0][1])
    service = [(m, _SIDE_KEY[m.group("side")]) for m in _SERVICE_ENTRANCE.finditer(reader.low)
               if not reader.negated(m.start("entry"), m.end())]
    if service and len({side for _, side in service}) == 1:
        _entrance_row(reader, "service", service[0][0].start("entry"), service[0][0].end(), service[0][1])
    import acs_plot_rules as P
    side = P.guest_entrance_side(reader.brief)
    found = P.guest_side_reading(reader.low) if side else None
    if found and found[2] == side and not reader.negated(found[0], found[1]):
        _entrance_row(reader, "guest", found[0], found[1], side)


def stated_side(requirements, brief=None, role="main"):
    """The side (N/E/S/W) the owner states for the main or guests' entrance: his row among
    ``requirements`` (as a chat edit or his review decision left it), else the words of
    ``brief`` when given; None when he states none or two."""
    rows = [r for r in requirements or [] if isinstance(r, dict) and r.get("metric") == "stated_entrance_side"
            and (r.get("role") or "main") == role and r.get("expected") in SIDE_NAME]
    if not rows and isinstance(brief, str):
        rows = [r for r in extract(brief) if r["metric"] == "stated_entrance_side" and r.get("role") == role]
    sides = {r["expected"] for r in rows}
    return sides.pop() if len(sides) == 1 else None


# ── a curved or angled shape the owner states (stage 1: said, not drawn) ─────
# ACS draws every room and wall as a right-angled rectangle, so «مجلس بواجهة نصف
# دائرية»، «جدار مائل»، «درج حلزوني» or «أرض مثلثة» came out rectangular and nobody was
# told (owner rule: never drop a stated requirement silently). Each such shape is a row
# in the owner's own words (stated_shape): before a design it says the part is drawn
# with straight walls; after one the review says so in an advisory note (SHAPE_CODE)
# that never blocks approval. A shape word counts only after a building noun of its
# own clause, at most two other words between them («مسبح كبير دائري»), so «قريب من
# الدائري الشمالي» (a ring road), «مدخل بقوس» (an arch), «أرض زاوية» (a corner plot)
# and a shape ruled out («بدون جدران مائلة»، «بلا أقواس أو جدران مائلة») make no row.
# English puts the shape word before its noun («curved facade»، «bay window»). Over
# plain() text; brief-program.mjs (statedShapes) reads the same words alike
# (test_brief_shape_words).
SHAPE_METRIC = "stated_shape"
SHAPE_CODE = "STATED_SHAPE_DRAWN_STRAIGHT"
SHAPE_SHOWN = "يُرسم بجدران مستقيمة — الشكل المنحني أو المائل غير مدعوم بعد"
PLOT_SHAPE_SHOWN = "تُرسم الأرض مستطيلة — الأرض غير المستطيلة غير مدعومة بعد"
MAX_SHAPES = 8
# (kind, words): the kind is the row's expected value.
_SHAPE_KINDS = (
    ("curved", r"نصف\s+(?:ال)?دائر(?:ي|يه|ه|يا)|دائري(?:ه|ا)?|دائره|مدور(?:ه|ا)?|مقوس(?:ه|ا)?|منحني(?:ه|ات|ا)?|بيضاوي(?:ه|ا)?"
               r"|حلزوني(?:ه|ا)?|semi[\s-]?circular|curved|round(?:ed)?|circular|oval|spiral"),
    ("polygon", r"مثمن(?:ه|ا)?|مسدس(?:ه|ا)?|مثلث(?:ه|ي|يه|ا)?|شبه\s+منحرف(?:ه|ا)?|octagonal|hexagonal|triangular"),
    ("angled", r"ما[ئي]ل(?:ه|ا)?|مشطوف(?:ه|ا)?|بارز(?:ه|ا)?|angled|slanted|diagonal|chamfered|bay"),
)
_SHAPE_AR = (r"نصف\s+(?:ال)?دائر(?:ي|يه|ه|يا)|دائري(?:ه|ا)?|مدور(?:ه|ا)?|مقوس(?:ه|ا)?|منحني(?:ه|ات|ا)?|بيضاوي(?:ه|ا)?|حلزوني(?:ه|ا)?"
             r"|مثمن(?:ه|ا)?|مسدس(?:ه|ا)?|مثلث(?:ه|ي|يه|ا)?|شبه\s+منحرف(?:ه|ا)?|ما[ئي]ل(?:ه|ا)?|مشطوف(?:ه|ا)?|بارز(?:ه|ا)?")
# «على شكل دائرة»: the noun «دائرة» is a shape after «شكل» only («غرفة الدائرة الكهربائية» is not).
_SHAPE_WORD = re.compile(r"(?<![\w])(?:و?(?:ال)?(?:" + _SHAPE_AR + r")|(?<=شكل\s)(?:ال)?دائره)(?![\w])")
_SHAPE_TOKEN = re.compile(r"و?(?:ال)?(?:" + _SHAPE_AR + r"|دائره)")
_SHAPE_EN = re.compile(r"(?<![\w-])(?:semi[\s-]?circular|curved|round(?:ed)?|circular|oval|octagonal|hexagonal"
                       r"|triangular|angled|slanted|diagonal|chamfered|spiral|bay)(?![\w-])")
_SHAPE_NOUN = re.compile(
    r"[وبفل]?(?:ال|ل)?(?:واجه(?:ه|ات|ت(?:ه|ها))|جدار(?:ه|ها|ا)?|جدران(?:ه|ها)?|جدر|حائط(?:ا)?|حوائط|مجلس(?:ا)?|مجالس"
    r"|صال(?:ه|ات|ون|ونا|ونات)|بهو(?:ا)?|رده(?:ه|ات)|غرف(?:ه|ات|تين|تان)?|مدخل(?:ا)?|مداخل|درج(?:ا)?|سلم(?:ا)?|سلالم"
    r"|شرف(?:ه|ات)|بلكون(?:ه|ات)?|تراس(?:ات|ا)?|شباك(?:ا)?|شبابيك|نافذه|نوافذ|بروز(?:ات|ا)?|سقف(?:ا)?|اسقف|سقوف"
    r"|زاوي(?:ه|تين|تان)|زوايا(?:ه|ها)?|مبني|مباني|فيلا|فله|فلل|عماره|بيت(?:ا)?|منزل(?:ا)?|مستودع(?:ا)?|مصنع(?:ا)?|مسبح(?:ا)?|حوض(?:ا)?|ارض|قطعه)")
_PLOT_NOUN = re.compile(r"[وبفل]?(?:ال|ل)?(?:ارض|قطعه)|plots?|land|site|lot")
# The whole building: «فيلا بدرج حلزوني» and «مستودع بسقف مائل» give the stair and the roof
# their shape, not the villa or the warehouse.
_SHAPE_WHOLE = re.compile(r"[وبفل]?(?:ال|ل)?(?:مبني|مباني|فيلا|فله|فلل|عماره|بيت|منزل|مستودع|مصنع)")
_SHAPE_NOUN_EN = re.compile(r"facades?|façades?|fronts?|walls?|majlis|halls?|salons?|lobby|lobbies|foyers?|rooms?"
                            r"|bedrooms?|entrances?|entry|entries|stairs?|staircases?|stairways?|balcony|balconies"
                            r"|terraces?|windows?|projections?|roofs?|ceilings?|corners?|buildings?|villas?|houses?|warehouses?"
                            r"|pools?|plots?|land|site|lot")
# Words a shape is read across (a list of shapes, «على شكل»), and words that end the reading:
# a place said from it (a ring road, a street), a word that rules it out, or an arch.
_SHAPE_JOIN = frozenset(("او", "و", "شكل", "بشكل", "الشكل", "هيئه", "بهيئه", "ذو", "ذات", "ذا", "نصف",
                         "and", "or", "&"))
_SHAPE_STOP = frozenset((
    "من", "علي", "الي", "في", "عن", "عند", "حول", "قرب", "بقرب", "قريب", "قريبه", "بجوار", "بجانب", "جنب",
    "مع", "مقابل", "امام", "خلف", "وراء", "طريق", "الطريق", "طريقه", "شارع", "الشارع", "حي", "الحي", "مثل",
    "غير", "مو", "مب", "ليس", "ليست", "لا", "ولا", "بدون", "بلا", "دون",
    "قوس", "بقوس", "القوس", "اقواس", "باقواس", "الاقواس", "عقد", "بعقد", "عقود",
    "the", "a", "an", "to", "of", "in", "on", "at", "by", "for", "from", "with", "near", "around", "into",
    "onto", "road", "roads", "street", "not", "no", "is", "are", "was", "be", "arch", "arches", "arched", "archway"))
_SHAPE_CLAUSE = re.compile(r"[،,؛;:\n!؟?()]|\.(?!\d)")
_SHAPE_LIST_NEGATED = re.compile(r"(?:^|\s)(?:" + NEGATION + r"|دون)\s+(?:\S+\s+){1,3}(?:او|ولا|or|nor)\s+$")
# «اجعل الواجهة الدائرية مستقيمة»: the shape is the one to undo.
_MADE_STRAIGHT = re.compile(r"^\W{0,3}(?:\S+\s+){0,2}(?:مستقيم|مستطيل|متعامد|straight|rectangular)")
# «لا أريد أن تكون الواجهة دائرية»، «ما نبي المجلس يطلع دائري»: a wish ruled out earlier in the
# clause, the words after it up to the noun (none of them a new wish: «لا أريد قبو وأريد …»).
_WISH = r"(?:اريد|نريد|ابي|نبي|ابغ[يىا]|نبغ[يىا]|احب|نحب|ودي|ودنا|بغيت|بغينا|ابا|نبا)"
_SHAPE_WISH_NEGATED = re.compile(r"(?:^|\s)(?:لا|ما)\s*" + _WISH + r"\s+(?:(?!(?:و|ف)?(?:" + _WISH
                                 + r"|لكن|بل|بس)\s)\S+\s+){0,5}$")
# «شباك بارز» is a bay window; «مدخل بارز» or «واجهة بارزة» says it stands out, not its shape.
_BAY_WORD = re.compile(r"و?(?:ال)?بارز(?:ه)?")
_WINDOW_NOUN = re.compile(r"[وبفل]?(?:ال|ل)?(?:شباك|شبابيك|نافذه|نوافذ)")
_SHAPE_EN_NEGATED = re.compile(r"(?:^|[^\w'])(?:no|not|without|never|avoid|nor|don't|dont|doesn't|do\s+not)"
                               r"(?:\W+[\w']+){0,3}\W*$")


def _shape_stop(word):
    return word in _SHAPE_STOP or (word[:1] == "و" and word[1:] in _SHAPE_STOP)


# ── what ACS draws of a shape (room shapes stage 4, 2026-12-12) ──────────────
# A curved wall or façade is drawn as a semicircular bay on an outside wall of its
# room, an angled one as a cut corner (a chamfer), and a bay window as a three-sided
# bay with its window (acs_shape_apply, after the plan is drawn, on every path).
# The row says which in "drawn" ("curve", "chamfer", "window"); a room said to be
# round («مجلس دائري») gets its curved outside wall and "part": a whole round room
# ACS does not draw yet. An oval or spiral, a polygon, a stair, a roof, a balcony, a
# pool, the whole building, the plot and an arched entrance keep no "drawn": drawn
# straight and said so, as before. brief-program.mjs (shapeDrawn) reads alike.
_DRAWN_ODD = re.compile(r"و?(?:ال)?(?:بيضاوي(?:ه|ا)?|حلزوني(?:ه|ا)?)|oval|spiral")
_DRAWN_BAY = re.compile(r"و?(?:ال)?بارز(?:ه|ا)?|bay")
_DRAWN_ARCH = re.compile(r"و?(?:ال)?مقوس(?:ه|ا)?")
_DRAWN_WINDOW = re.compile(r"[وبفل]?(?:ال|ل)?(?:شباك(?:ا)?|شبابيك|نافذه|نوافذ)|windows?")
_DRAWN_PROJECTION = re.compile(r"[وبفل]?(?:ال|ل)?بروز(?:ات|ا)?|projections?")
_DRAWN_CORNER = re.compile(r"[وبفل]?(?:ال|ل)?(?:زاوي(?:ه|تين|تان)|زوايا(?:ه|ها)?)|corners?")
_DRAWN_WALL = re.compile(r"[وبفل]?(?:ال|ل)?(?:واجه(?:ه|ات|ت(?:ه|ها))|جدار(?:ه|ها|ا)?|جدران(?:ه|ها)?|جدر|حائط(?:ا)?|حوائط)"
                         r"|facades?|façades?|fronts?|walls?")
_DRAWN_ROOM = re.compile(r"[وبفل]?(?:ال|ل)?(?:مجلس(?:ا)?|مجالس|صال(?:ه|ات|ون|ونا|ونات)|بهو(?:ا)?|رده(?:ه|ات)|غرف(?:ه|ات|تين|تان)?)"
                         r"|majlis|halls?|salons?|lobby|lobbies|foyers?|rooms?|bedrooms?")
_DRAWN_ENTRANCE = re.compile(r"[وبفل]?(?:ال|ل)?(?:مدخل(?:ا)?|مداخل)|entrances?|entry|entries")


def shape_drawn(head, shapes, kind):
    """(drawn, part) of a shape row whose noun is ``head`` and shape words ``shapes``
    (plain text): drawn is "curve", "chamfer", "window" or None (drawn straight);
    part is True when the room itself is said to be round and only its outside wall
    is drawn curved."""
    words = [w for w in shapes if isinstance(w, str)]
    if kind not in ("curved", "angled") or any(_DRAWN_ODD.fullmatch(w) for w in words):
        return None, False
    if _DRAWN_WINDOW.fullmatch(head):
        return ("window" if kind == "angled" and any(_DRAWN_BAY.fullmatch(w) for w in words) else None), False
    if _DRAWN_PROJECTION.fullmatch(head):
        return ("curve" if kind == "curved" else "window"), False
    if _DRAWN_CORNER.fullmatch(head):
        return ("chamfer" if kind == "angled" else None), False
    if _DRAWN_ENTRANCE.fullmatch(head):
        if kind == "curved" and any(_DRAWN_ARCH.fullmatch(w) for w in words):
            return None, False                # «مدخل مقوس»: an arch
        return ("curve" if kind == "curved" else "chamfer"), kind == "curved"
    if _DRAWN_WALL.fullmatch(head):
        return ("curve" if kind == "curved" else "chamfer"), False
    if _DRAWN_ROOM.fullmatch(head):
        return ("curve" if kind == "curved" else "chamfer"), kind == "curved"
    return None, False


def _shape_noun_before(tokens, shape):
    """(start, head word, said as a change) of the building noun the shape word ``shape``
    after ``tokens`` describes, the nouns said before it joined («مجلس بواجهة»، «جدار
    المجلس»), or None. «على شكل دائرة» and «حوّله إلى دائري» are read across; «على
    الدائري» and «إلى الدائري» name a road."""
    gap, i, to_new = 0, len(tokens) - 1, False
    while i >= 0:
        word = tokens[i][2]
        after = tokens[i + 1][2] if i + 1 < len(tokens) else shape
        if word == "الي" and (after in ("شكل", "هيئه", "نصف") or (i + 1 == len(tokens) and not re.match(r"و?ال", shape))):
            to_new = True
            i -= 1
            continue
        if _SHAPE_TOKEN.fullmatch(word) or word in _SHAPE_JOIN or (word == "علي" and after in ("شكل", "هيئه")):
            i -= 1
            continue
        if _shape_stop(word):
            return None
        if _SHAPE_NOUN.fullmatch(word):
            head = word
            # «مجلس بواجهة»: the nouns said just before it are its own; «مجلس وجدران» is two things.
            # A noun joined by «ب» or «ل» belongs to one a word before it («مجلس كبير بواجهة»،
            # «الجدار الخارجي للمجلس»), never across a number («الأرض 60×40 بسقف مائل»).
            while i > 0:
                first = tokens[i][2]
                if first[:1] == "و" and _SHAPE_NOUN.fullmatch(first[1:]):
                    break
                if _SHAPE_NOUN.fullmatch(tokens[i - 1][2]) and not _SHAPE_WHOLE.fullmatch(tokens[i - 1][2]):
                    i -= 1
                elif first[:1] in "بل" and _SHAPE_NOUN.fullmatch(first[1:]) and i > 1 \
                        and re.fullmatch(r"[^\W\d_]+", tokens[i - 1][2]) and not _shape_stop(tokens[i - 1][2]) \
                        and _SHAPE_NOUN.fullmatch(tokens[i - 2][2]) and not _SHAPE_WHOLE.fullmatch(tokens[i - 2][2]):
                    i -= 2
                else:
                    break
            start, first = tokens[i][0], tokens[i][2]
            if first[:1] in "وبف" and _SHAPE_NOUN.fullmatch(first[1:]):
                start += 1                    # «بواجهة»، «وجدران»: the noun without its joining letter
            if first != head and _DRAWN_ROOM.fullmatch(head) and _DRAWN_WALL.fullmatch(first):
                head = first                  # «جدار المجلس منحني»: a wall is asked, not a round room
            return start, head, to_new
        gap += 1
        if gap > 2:
            return None
        i -= 1
    return None


def _shape_noun_after(tokens, bay):
    """(end, head word) of the noun an English shape word comes before, or None."""
    gap = 0
    for start, end, word in tokens:
        if _SHAPE_EN.fullmatch(word) or word in _SHAPE_JOIN:
            continue
        if _shape_stop(word):
            return None
        if _SHAPE_NOUN_EN.fullmatch(word) and (not bay or word in ("window", "windows")):
            return end, word
        if bay:
            return None                       # «bay» is a shape only as «bay window»
        gap += 1
        if gap > 2:
            return None
    return None


def _shape_ruled_out(reader, cs, start, end, to_new, *, feature=False):
    """Whether the shape row [start, end) of the clause from ``cs`` is ruled out, as
    _Reader.negated reads it but over its own clause only («بدون قبو، مجلس دائري»
    asks for the round majlis), or in a list after the words that rule it out («بلا
    أقواس أو جدران مائلة»), or in English («no curved walls»), or asked straight
    («اجعل الواجهة الدائرية مستقيمة»)."""
    low = reader.low
    at = max(cs, start - 18)
    before, after, clause = low[at:start], low[end:end + 30], low[cs:start]
    said = _NEGATED.search(before)
    verb = _BARE_GHAYR.search(before)
    if said and verb and verb.start() == said.start():
        ghayr = at + before.index("غير", verb.start())
        if "\u0651" in reader.original(ghayr, ghayr + 3) or to_new:
            said = None                       # «غيّر المجلس إلى دائري»: the verb «غيّر»
    # «قبة ودرج مستقيم» requests both. A straightening instruction
    # concerns a shape only, never an unrelated preceding feature.
    if feature:
        if _EXCEPT_BEFORE.search(clause) or _FEATURE_INSTEAD.search(clause):
            return True
        if (_ONLY_BEFORE.search(clause) or _FEATURE_KEEP.search(clause)
                or (said and _GAP_CHANGE.match(said.group("gap") or ""))):
            return False
        if _FEATURE_REMOVED.search(clause) or _FEATURE_LIST.search(clause) or _RULED_FILLED.search(clause):
            return True
        # Only the feature's own clause can postpone it. In «نافورة، وشلال
        # مستقبلاً» the fountain still belongs to the present design.
        cut = _SHAPE_CLAUSE.search(after)
        if cut:
            after = after[:cut.start()]
    return bool(said or _LATER.match(after) or _NOT_NEEDED.match(after) or (not feature and _MADE_STRAIGHT.match(after))
                or _SHAPE_LIST_NEGATED.search(clause) or _SHAPE_EN_NEGATED.search(clause)
                or _SHAPE_WISH_NEGATED.search(clause))


def _shapes(reader):
    """One row per building part (or the plot) the brief gives a shape ACS cannot draw yet."""
    low = reader.low
    cuts = list(_SHAPE_CLAUSE.finditer(low))
    after_cut = [m.end() for m in cuts]
    clause_start = lambda at: next((p for p in reversed(after_cut) if p <= at), 0)
    clause_end = lambda at: next((m.start() for m in cuts if m.start() >= at), len(low))
    words = lambda a, b: [(a + m.start(), a + m.end(), m.group()) for m in re.finditer(r"[^\s/]+", low[a:b])]
    found = {}
    for m in _SHAPE_WORD.finditer(low):
        cs = clause_start(m.start())
        noun = _shape_noun_before(words(cs, m.start()), m.group())
        if noun and _BAY_WORD.fullmatch(m.group()) and not _WINDOW_NOUN.fullmatch(noun[1]):
            noun = None
        if noun:
            row = found.setdefault(noun[0], [noun[0], m.end(), [], noun[1], cs, noun[2]])
            row[1], row[2] = max(row[1], m.end()), row[2] + [m.group()]
    for m in _SHAPE_EN.finditer(low):
        cs = clause_start(m.start())
        noun = _shape_noun_after(words(m.end(), clause_end(m.end())), m.group() == "bay")
        if noun:
            key = ("en", noun[0])
            row = found.setdefault(key, [m.start(), noun[0], [], noun[1], cs, False])
            row[0], row[2] = min(row[0], m.start()), row[2] + [m.group()]
    seen = set()
    for start, end, shapes, head, cs, to_new in sorted(found.values()):
        if _shape_ruled_out(reader, cs, start, end, to_new):
            continue
        label = reader.brief[reader.where[start]:reader.through_marks(reader.where[end - 1] + 1)].strip()
        if not label or plain(label) in seen or len(seen) >= MAX_SHAPES:
            continue
        seen.add(plain(label))
        kind = next(k for k, words_ in _SHAPE_KINDS if re.fullmatch(r"و?(?:ال)?(?:%s)" % words_, shapes[0]))
        plot = bool(_PLOT_NOUN.fullmatch(head))
        drawn, part = (None, False) if plot else shape_drawn(head, shapes, kind)
        reader.add(SHAPE_METRIC, start, end, label, PLOT_SHAPE_SHOWN if plot else SHAPE_SHOWN, kind, marks=True,
                   kind="plot" if plot else None, drawn=drawn, part=True if part and drawn else None)


def shape_note(row):
    """The review's plain Arabic note on a shape the design drew straight (advisory)."""
    words = "«%s»" % (str(row.get("label") or "").strip() or "الشكل الذي طلبته")
    if row.get("kind") == "plot":
        return "ذكرتَ %s، ويرسم ACS الأرض حاليًا مستطيلة فقط، فرُسمت الأرض مستطيلة." % words
    return "طلبتَ %s، ويرسم ACS حاليًا الجدران مستقيمة ومتعامدة فقط، فرُسم هذا الجزء بجدران مستقيمة." % words


# A shape ACS draws (shape_drawn): what the lists say of it. Before a run on the
# server's paths it is not among what ACS will not do, unless only part of it is
# drawn; after one, it is listed only when the plan had no room for it.
DRAWN_KINDS = ("curve", "chamfer", "window")
PART_SHOWN = "يُرسم بجدار خارجي منحني — الغرفة الدائرية بالكامل غير مدعومة بعد"
UNPLACED_SHOWN = "لم يتّسع له المخطط على جدار خارجي، فرُسم بجدران مستقيمة"
_SHAPE_CUT = re.compile(r"[،,؛;:\n!؟?()]|\.(?!\d)")
# The rooms a shape names, most specific first («غرفة نوم الضيوف» is the guest room).
_SHAPE_FAMILY_ORDER = ("guest_room", "maid_room", "driver_room")


def shape_drawn_of(row):
    """The row's "drawn" when ACS draws it, else None."""
    if not isinstance(row, dict) or row.get("metric") != SHAPE_METRIC or row.get("kind") == "plot":
        return None
    return row.get("drawn") if row.get("drawn") in DRAWN_KINDS else None


def _shape_clause(row, brief=""):
    """(label, before, after) of a shape row, plain: its own words, and the rest of its
    clause before and after them."""
    label = plain(str(row.get("label") or "")) if isinstance(row, dict) else ""
    text = brief if isinstance(brief, str) else ""
    span = row.get("source_span") if isinstance(row, dict) and isinstance(row.get("source_span"), dict) else {}
    a, b = span.get("start"), span.get("end")
    before = after = ""
    if type(a) is int and type(b) is int and 0 <= a < b <= len(text):
        cuts = [m for m in _SHAPE_CUT.finditer(text)]
        cs = max([m.end() for m in cuts if m.end() <= a] or [0])
        ce = min([m.start() for m in cuts if m.start() >= b] or [len(text)])
        before, after = plain(text[cs:a]), plain(text[b:ce])
    return label, before, after


def shape_room(row, brief=""):
    """(family, master) of the room a shape row names, read in its own words first and
    then in the rest of its clause, the nearest name first («جدار مائل في الصالة» is the
    living room's); (None, False) when its clause names none (the building's face)."""
    label, before, after = _shape_clause(row, brief)
    order = list(_SHAPE_FAMILY_ORDER) + [f for f in FAMILIES if f not in _SHAPE_FAMILY_ORDER]
    best = None
    for rank, family in enumerate(order):
        words = FAMILIES[family][1]
        for where, part in ((0, label), (1, before), (1, after)):
            found = list(re.finditer(words, part))
            if not found:
                continue
            m = found[-1] if part is before and where else found[0]
            distance = 0 if where == 0 else (len(before) - m.end() if part is before else m.start() + 1)
            key = (where, distance, rank)
            if best is None or key < best[0]:
                best = (key, family, part[m.start():m.end() + 24])
    if best is None:
        return None, False
    family = best[1]
    master = family == "bedroom" and bool(re.search(_MASTER, best[2]))
    return family, master


def _bare_words(text):
    """The words of plain ``text`` without their article («النساء», «للنساء» and «نساء» alike)."""
    return {w for w in (re.sub(r"^(?:[وبفك]?ال|[وبفك]?لل)", "", t) for t in re.findall(r"\w+", text)) if len(w) > 1}


def _named_hosts(hosts, label, before, after):
    """The rooms of ``hosts`` the shape's words name by the words that tell their names
    apart («مجلس النساء» of a plan with «مجلس الرجال» and «مجلس النساء»), read in the
    row's own words first and then in its clause; all of them when the words name none
    of them, or all."""
    if len(hosts) < 2:
        return hosts
    words = [_bare_words(plain(_name(room))) for _, room in hosts]
    common = set.intersection(*words)
    for part in (label, before + " " + after):
        said = _bare_words(part)
        hit = [host for host, own in zip(hosts, words) if (own - common) & said]
        if hit and len(hit) < len(hosts):
            return hit
    return hosts


def shape_hosts(model, row, brief=""):
    """[(template, room)] of the rooms a drawn shape row may be drawn in: the rooms of
    the kind it names (the ones it names by name, when it does), or every room when it
    names none."""
    family, master = shape_room(row, brief)
    out, seen = [], set()
    for template, room in _rooms(model):
        if (template, room.get("id")) in seen:
            continue
        if family is None or in_family(room, family, master):
            seen.add((template, room.get("id")))
            out.append((template, room))
    if family is None:
        return out
    return _named_hosts(out, *_shape_clause(row, brief))


def _has_drawn(room, drawn):
    bays = [b for b in room.get("bays") or [] if isinstance(b, dict)]
    if drawn == "curve":
        return any(b.get("kind") == "semicircle" for b in bays)
    angled = any(b.get("kind") in ("polygon3", "polygon5") for b in bays)
    if drawn == "window":
        return angled
    return angled or any(isinstance(c, dict) for c in room.get("chamfers") or [])


def shape_placed(model, row, brief=""):
    """Whether ``model`` draws the shape of a drawn row in a room it names."""
    drawn = shape_drawn_of(row)
    if drawn is None or not isinstance(model, dict):
        return False
    return any(_has_drawn(room, drawn) for _, room in shape_hosts(model, row, brief))


def drawn_note(row, placed):
    """The review's note on a shape ACS draws: None when it is drawn whole."""
    words = "«%s»" % (str(row.get("label") or "").strip() or "الشكل الذي طلبته")
    if placed:
        return ("طلبتَ %s، فرُسم بجدار خارجي منحني؛ أما غرفة دائرية بالكامل فلا يرسمها ACS بعد." % words
                if row.get("part") is True else None)
    return ("طلبتَ %s، ولم يتّسع المخطط لرسمه على جدار خارجي دون أن يمسّ غرفة أخرى "
            "أو بابًا أو موقفًا، أو يخرج عن المساحة القابلة للبناء، فرُسم هذا الجزء بجدران مستقيمة." % words)


# ── an element the owner asks for that ACS does not draw yet (B6, 2026-12-10) ──
# «مجلس بقبة»، «سقف جملون»، «صالة دبل هايت»، «مشربيات»، «سكاي لايت»، «درج على شكل L»: ACS
# drew none of them and said nothing (owner rule: never drop a stated requirement
# silently). Each is a row in the owner's own words (stated_unsupported), one per element
# (the first mention still requested after corrections): before a run it is listed among what ACS will not do
# from his request, and after one the review says what was drawn instead in an advisory
# note (FEATURE_CODE) that never blocks approval. The words are UNSUPPORTED_WORDS below;
# the page reads the same list (brief-program.mjs statedFeatures, generated by
# tools/build_unsupported_words.py). A word ruled out reads as _shapes reads it, over its
# own clause («بدون قبة»، «لا نريد مشربيات»، «no skylight»).
FEATURE_METRIC = "stated_unsupported"
FEATURE_CODE = "STATED_FEATURE_NOT_DRAWN"
# What ACS will not do from the owner's request, in his words (the confirmation before a
# run, the result card and report.md): a shape drawn straight and an element not drawn.
NOT_DONE_METRICS = (SHAPE_METRIC, FEATURE_METRIC)
# Each pattern is read over plain() text, lower case: no tashkeel or tatweel, ة as ه, ى as
# ي, every alef as ا, ASCII digits. Patterns use regex syntax shared by Python and JS.
# _feature_patterns adds the joining letters (و ب
# ف، ال، لل) and the word boundaries. "shown" is what the design does instead (the list
# before a run, the result card, report.md); "note" ends the review's note. Curved and
# angled shapes are _shapes'; what ACS draws (a pool, a garden, a mezzanine, a basement,
# a sunken room, a court open to the sky) is not listed. Kept here, not in a data file, so
# the designer's sandbox, which mounts this module alone, reads the same words.
# A height needs a *room* as subject. A building «بارتفاع دورين» is a normal
# two-storey building. Limit intervening words to room qualifiers, never a
# free-text gap across a negation, a building name, a size or a second request.
_TALL_ROOM = (r"(?:فراغ|سقف|صال(?:ه|ون)|بهو|مدخل|مجلس|استقبال|ردهه|قاعه|لوبي|اتريوم|غرفه)"
              r"(?:\s+(?:ال)?(?:معيشه|جلوس|استقبال(?:يه?)?|عرض|طعام|مناسبات|احتفالات|محاضرات|متعدده\s+(?:ال)?اغراض"
              r"|مفتوحه?|مغلقه?|رئيسيه?|داخليه?|وسطيه?|مركزيه?|عائليه?|كبيره?)){0,2}\s+")
_ROOM_HEIGHT = _TALL_ROOM + r"(?:ب|ذو\s+|ذات\s+)?ارتفاع\s+(?:ال)?"
_ROOF = r"(?:سقف|اسقف|سقوف)"
_STAIR = r"(?:درج|سلم|سلالم|ادراج)"
UNSUPPORTED_WORDS = (
    {
        "key": "dome",
        "name": "القبة",
        "ar": "قب(?:ه|تين|تان)|قباب",
        "en": "domes?|domed|cupolas?",
        "shown": "يُرسم السقف مستويًا — القبة غير مدعومة بعد",
        "note": "ولا يرسم ACS القباب بعد، فرُسم السقف مستويًا.",
    },
    {
        "key": "pitched_roof",
        "name": "السقف المائل أو الجملون",
        "ar": r"(?:سقف|اسقف|سقوف)\s+(?:ال)?(?:جملون(?:ي|يه)?|جمالون(?:ي|يه)?|هرمي(?:ه)?|مسنم(?:ه)?|منحدر(?:ه)?|قرميد(?:ي|يه)?)|جملون(?:ات|ي|يه)?|جمالون(?:ات|ي|يه)?|قرميد(?:ي|يه)?",
        "en": r"(?:gabled?|hipped|hip|pitched|sloped|sloping)\s+roofs?|gables?",
        "shown": "يُرسم السقف مستويًا — السقف المائل أو الجملون غير مدعوم بعد",
        "note": "ويرسم ACS حاليًا الأسقف مستوية فقط، فرُسم السقف مستويًا.",
    },
    {
        "key": "double_height",
        "name": "الفراغ بارتفاع دورين",
        "ar": (r"دبل\s*-?\s*ه(?:ا)?يت(?:س)?|ارتفاع\s+مزدوج|مزدوج(?:ه)?\s+(?:ال)?ارتفاع|فراغ(?:ات)?\s+مزدوج(?:ه)?|"
               + _ROOM_HEIGHT + r"(?:دورين|طابقين|2\s+(?:ادوار|طوابق))"),
        "en": r"double[\s-]+(?:height|volume)|open\s+to\s+below",
        "shown": "يُرسم كل دور بسقفه — الفراغ بارتفاع دورين غير مدعوم بعد",
        "note": "ولا يرسم ACS بعد فراغًا بارتفاع دورين، فرُسم لكل دور سقفه.",
    },
    {
        "key": "mashrabiya",
        "name": "المشربية",
        "ar": "مشربي(?:ه|ات)|رواشين",
        "en": "mashrabiy{1,2}as?|moucharabiehs?",
        "shown": "تُرسم النوافذ عادية — المشربية غير مدعومة بعد",
        "note": "ولا يرسم ACS المشربيات بعد، فرُسمت النوافذ عادية.",
    },
    {
        "key": "glass_roof",
        "name": "السقف الزجاجي",
        "ar": (_ROOF + r"\s+(?:من\s+)?(?:ال)?(?:زجاجي(?:ه)?|زجاج|شفاف(?:ه)?)|سكاي\s*-?\s*لايت(?:س)?"
               r"|مسقوفه?\s+ب(?:ال)?زجاج|تسقيف\s+(?:ب)?(?:ال)?زجاجي?"),
        "en": r"skylights?|roof\s*lights?|(?:glass|glazed)\s+roofs?",
        "shown": "تظهر الأسقف دون تزجيج، فالسقف الزجاجي غير مدعوم",
        "note": "ولا يظهر تزجيج السقف في النموذج.",
    },
    {
        "key": "stair_form",
        "name": "شكل الدرج",
        "ar": (_STAIR + r"\s+(?:(?:علي\s+)?(?:شكل\s+)?(?:حرف\s+)?l|مستقيم|بقلبه\s+واحده|بمشوار\s+واحد"
               r"|(?:(?:ال)?(?:خشبي|رخامي?|معدني|حديدي?|زجاجي|خرساني|داخلي|خارجي)ه?\s+)?(?:ال)?(?:معلق|طائر|طاير|كابولي)ه?)"),
        "en": (r"(?:l[\s-]?shaped|straight(?:[\s-]run)?|single[\s-]flight|floating|suspended|cantilevered)"
               r"\s+stair(?:s|case|cases|way|ways)?"),
        "shown": "يُرسم درج بقلبتين متعاكستين — شكل الدرج المطلوب غير مدعوم بعد",
        "note": "ويرسم ACS حاليًا الدرج بقلبتين متعاكستين فقط، فرُسم الدرج كذلك.",
    },
    {
        "key": "interstorey_void",
        "name": "الفراغ المفتوح بين الأدوار",
        "ar": (_ROOM_HEIGHT + r"(?:(?:[3-9]|[1-9][0-9]|ثلاثه?|اربعه?|خمسه?|سته?|سبعه?|ثمانيه?|تسعه?|عشره?|عده)\s+"
               r"(?:ادوار|طوابق|دورا?|طابقا?))|" + _TALL_ROOM + r"بكامل\s+الارتفاع"
               # The model already cuts service openings for stairs and lifts.
               r"|(?:فراغ(?:ات)?\s+(?:(?:ال)?(?:مفتوحه?|راسيه?)\s+)?|فتح(?:ه|ات)\s+(?:ال)?(?:كبيره|واسعه)\s+)"
               r"بين\s+(?:ال)?(?:ادوار|طوابق)(?!\s+ل(?:ل)?(?:درج|سلم|مصعد|سلالم|مصاعد|منور|مناور))"),
        "en": r"triple[\s-]+(?:height|volume)|(?:multi|three|four)[\s-]*stor(?:e?y|ied)\s+(?:void|atrium|lobby|hall)",
        "shown": "يظهر كل دور على حدة، وفتح الفراغ بين الأدوار غير مدعوم",
        "note": "ويظهر كل دور على حدة دون فتح الفراغ المطلوب بين الأدوار.",
    },
    {
        "key": "roof_window",
        "name": "الفتحات السقفية",
        "ar": (r"(?:فتحه|فتحات|نافذه|نوافذ|شباك|شبابيك|كوه|كوات)\s+(?:ال)?سقفيه?"
               r"|(?:نافذه|نوافذ|شباك|شبابيك|كوه|كوات|فتح(?:ات|ه)\s+(?:ال)?اضاءه)\s+"
               r"(?:في\s+|ب)(?:ال)?" + _ROOF),
        "en": r"roof[\s-]+(?:windows?|openings?)|sky[\s-]+lights?",
        "shown": "الفتحة السقفية غير مدعومة. يمكنك طلب منور مفتوح للسماء إن ناسبك",
        "note": "ولا تظهر فتحات الإضاءة السقفية في النموذج.",
    },
    {
        "key": "folded_roof",
        "name": "السقف المطوي أو المنحوت",
        "ar": (_ROOF + r"\s+(?:(?:ال)?(?:معدني|خرساني|المنيوم|الومنيوم)ه?\s+)?(?:ال)?(?:منشاري|مطوي|منحوت|متموج)ه?"),
        "en": r"(?:saw[\s-]?tooth|folded(?:[\s-]plate)?|sculpted|undulating)\s+roofs?",
        "shown": "يظهر السقف مستويًا، وتشكيل السقف المطلوب غير مدعوم",
        "note": "ويظهر السقف مستويًا دون الطيّات أو التشكيل المطلوب.",
    },
    # The designer draws a plain canopy with posts. A carport, a porch and
    # ordinary shade remain available. Only the requested detail is missing.
    {
        "key": "pergola",
        "name": "البرجولة",
        "ar": r"(?:برجول|برغول|بيرجول|بيرغول)(?:ه|ا|ات)",
        "en": r"pergolas?",
        "shown": "عوارض البرجولة المتباعدة غير مدعومة. يمكنك طلب مظلة بسيطة إن ناسبتك",
        "note": "ولا تظهر عوارض البرجولة المتباعدة في النموذج.",
    },
    {
        "key": "tensile_shade",
        "name": "المظلات والأسقف القماشية",
        "ar": (r"(?:مظله|مظلات|سقف|اسقف|سقوف)\s+(?:من\s+)?(?:ال)?(?:شد|شديه?|مشدوده?|قماش(?:يه?)?(?:\s+مشدوده?)?)"
               r"|اشرعه\s+(?:ال)?تظليل"),
        "en": r"(?:tensile|tensioned|fabric|membrane)\s+(?:canop(?:y|ies)|roofs?)|shade\s+sails?",
        "shown": "تشكيل القماش المشدود غير مدعوم. يمكنك طلب غطاء مستوٍ إن ناسبك",
        "note": "ولا يظهر شكل القماش المشدود أو تفاصيل تثبيته.",
    },
    {
        "key": "sun_breaker",
        "name": "كاسرات الشمس",
        "ar": r"(?:كاسر|كواسر|كاسرات)\s+(?:ال)?شمس|شرائح\s+(?:ال)?تظليل",
        "en": r"brise[\s-]soleil|solar\s+(?:fins?|louvers?|louvres?)",
        "shown": "تظهر الواجهة دون شرائح التظليل، فتفصيل كاسرات الشمس غير مدعوم",
        "note": "ولا تظهر شرائح كاسرات الشمس على الواجهة.",
    },
    {
        "key": "escalator",
        "name": "السلم الكهربائي",
        "ar": _STAIR + r"\s+(?:ال)?(?:كهربائي|متحرك)ه?",
        "en": r"escalators?|moving\s+staircases?",
        "shown": "يتوفر الدرج الثابت، والسلم الكهربائي غير مدعوم",
        "note": "ويقتصر النموذج على السلالم الثابتة.",
    },
    {
        "key": "moving_partition",
        "name": "القواطع المتحركة",
        "ar": (r"(?:جدار|جدران|حائط|حوائط|قاطع|قواطع|فاصل|فواصل)\s+"
               r"(?:(?:ال)?(?:زجاجي|خشبي|صوتي|داخلي)ه?\s+)?(?:ال)?(?:متحركه?|قابله?\s+للطي|منزلقه?)"),
        "en": r"(?:move?able|operable|sliding|folding)\s+(?:glass\s+)?(?:partitions?|walls?)",
        "shown": "يظهر تقسيم ثابت للغرف، وتحريك القواطع وطيّها غير مدعوم",
        "note": "ويظهر تقسيم الغرف في وضع واحد دون تحريك القواطع أو طيّها.",
    },
    {
        "key": "tiered_seating",
        "name": "المقاعد المتدرجة",
        "ar": (r"(?:مقاعد|جلسات|صفوف\s+(?:ال)?مقاعد)\s+(?:ال)?(?:مدرجه|متدرجه)"
               r"|مدرج(?:ات)?\s+(?:ال)?(?:جلوس|جمهور|متفرجين)"),
        "en": r"(?:tiered|raked|stadium)\s+seating|bleachers",
        "shown": "يمكن تخصيص مساحة للجلوس، وتدرّج ارتفاع صفوف المقاعد غير مدعوم",
        "note": "ولا يظهر تدرّج ارتفاع صفوف المقاعد في النموذج.",
    },
    # Colour alone («جدار أخضر»، «طلاء السطح أخضر») is not a planting request.
    {
        "key": "green_roof",
        "name": "السطح المزروع",
        "ar": (r"(?:سطح|اسطح|سطوح|سقف|اسقف)\s+(?:(?:ال)?(?:اخضر|خضراء)\s+)?(?:ال)?(?:مزروع|مشجر|نباتي)ه?"
               r"|زراعه\s+(?:ال)?(?:سطح|اسطح|سطوح)"),
        "en": r"(?:planted|vegetated|living)\s+roofs?|green\s+roof\s+systems?",
        "shown": "يظهر السطح، وتمثيل طبقات الزراعة فوقه غير مدعوم",
        "note": "ولا تظهر طبقات الزراعة فوق السطح.",
    },
    {
        "key": "living_wall",
        "name": "الحديقة العمودية",
        "ar": (r"(?:جدار|جدران|حائط|حوائط|واجهه|واجهات)\s+(?:(?:ال)?(?:اخضر|خضراء)\s+)?(?:ال)?(?:نباتي|مزروع)ه?"
               r"|(?:حديقه|حدائق)\s+(?:ال)?(?:عموديه|راسيه)"),
        "en": r"living\s+walls?|vertical\s+gardens?",
        "shown": "يظهر الجدار، وتغطيته بالنباتات الحيّة غير مدعومة",
        "note": "ولا تظهر الزراعة العمودية على الجدار.",
    },
    # Site drawings use one ground level. Access ramps and individual steps
    # have their own rise and run (acs_site_features) and are supported.
    {
        "key": "site_slope",
        "name": "انحدار الأرض",
        "ar": (r"(?:ارض|قطعه|قطعه\s+الارض|تضاريس|موقع)\s+(?:(?:صخريه?|مرتفعه?|فيها?|ذات|ذو)\s+){0,2}"
               r"(?:ال)?(?:منحدره?|انحدار|فرق\s+(?:ال)?مناسيب)"
               r"|(?:انحدار|فرق\s+(?:ال)?مناسيب)\s+(?:في\s+)?(?:ال)?(?:ارض|موقع|تضاريس)"),
        "en": r"(?:sloping|sloped|steep|hilly)\s+(?:plots?|sites?|land|terrain)|(?:site|terrain)\s+slope",
        "shown": "تظهر الأرض مستوية. تمثيل الانحدار غير مدعوم، فراجع المناسيب مع مسّاح",
        "note": "وتظهر الأرض بمنسوب واحد، فتحتاج مناسيب الموقع إلى مراجعة مسّاح.",
    },
    {
        "key": "earth_berm",
        "name": "الساتر الترابي",
        "ar": r"(?:ساتر|سواتر)\s+(?:ال)?ترابيه?",
        "en": r"earth(?:en)?\s+berms?",
        "shown": "تظهر الأرض مستوية، وتشكيل السواتر الترابية غير مدعوم",
        "note": "ولا يظهر تشكيل الساتر الترابي في الموقع.",
    },
    # Decorative water jets and cascades are not plain swimming pools.
    {
        "key": "fountain",
        "name": "النافورة",
        "ar": r"نافوره|نافورت(?:ان|ين)|نوافير",
        "en": r"(?:ornamental|decorative|garden|outdoor)\s+fountains?",
        "shown": "يظهر الموقع دون نافورة، فرسم نوافير الزينة غير مدعوم",
        "note": "ولا تظهر نوافير الزينة في الموقع.",
    },
    {
        "key": "waterfall",
        "name": "الشلال",
        "ar": r"شلال(?:ا|ات|ان|ين)?",
        "en": r"waterfalls?",
        "shown": "رسم الشلال غير مدعوم. يمكنك إبقاء المسبح أو الحديقة ضمن طلبك",
        "note": "ولا يظهر الشلال في النموذج.",
    },
    {
        "key": "footbridge",
        "name": "جسر المشاة",
        "ar": r"(?:جسر|جسور|كوبري)\s+(?:(?:ال)?(?:زجاجي|معلق|معدني)ه?\s+)?(?:ال|لل)?مشاه",
        "en": r"foot[\s-]?bridges?|pedestrian\s+bridges?|sky[\s-]?bridges?",
        "shown": "تتوفر ممرات أرضية، وجسر المشاة المرتفع غير مدعوم",
        "note": "ولا يظهر جسر المشاة المرتفع في النموذج.",
    },
    # The engineering layers retain supplied elements. They do not calculate
    # reinforcement, size services or produce construction documents.
    {
        "key": "structural_design",
        "name": "التصميم الإنشائي",
        "ar": (r"(?:تصميم|تحليل|حسابات|مخطط(?:ات)?|رسومات)\s+(?:ال)?انشائيه?"
               r"|(?:تفاصيل|مخطط|مخططات|حساب)\s+(?:ال)?تسليح|حساب\s+(?:ال)?احمال\s+(?:ال)?انشائيه"),
        "en": r"structural\s+(?:design|analysis|calculations|drawings|plans)|reinforcement\s+(?:drawings|details)",
        "shown": "المخطط معماري مبدئي. حساب التسليح غير مدعوم، فاستعن بمهندس إنشائي",
        "note": "ويحتاج التصميم الإنشائي والتسليح إلى مهندس إنشائي.",
    },
    {
        "key": "services_design",
        "name": "مخططات التمديدات",
        "ar": (r"(?:مخطط|مخططات|رسومات|تصميم)\s+(?:ال)?(?:كهربائيه?|ميكانيكيه?|كهرباء|سباكه|تكييف|تمديدات)"
               r"|حساب\s+(?:ال)?احمال\s+(?:ال)?(?:كهربائيه|حراريه)"),
        "en": r"(?:electrical|plumbing|hvac|mep)\s+(?:design|drawings|plans|load\s+calculations)",
        "shown": "تصميم شبكات الخدمات غير مدعوم. راجع المخطط المعماري مع مهندس مختص",
        "note": "وتحتاج مخططات التمديدات وحساب الأحمال إلى مهندس مختص.",
    },
    {
        "key": "pool_preparation",
        "name": "التجهيز لمسبح مستقبلي",
        "ar": _POOL_FEATURE + r"(?:\s+(?:للمستقبل|مستقبلي|مستقبلا?))?",
        "en": r"(?!)",  # this distinction in the presence reader is Arabic only
        "shown": "التحقق من تجهيزات المسبح غير مدعوم. لا يلزم تنفيذ المسبح الآن",
        "note": "ولا يتحقق المخطط من التمديدات أو يفرض تنفيذ المسبح الآن.",
    },
)


def _feature_patterns():
    out = []
    for feature in UNSUPPORTED_WORDS:
        # «بقبة»، «والقبة»، «للقبة»: the joining letters before it are not his element's words.
        ar = re.compile(r"(?<![\w])[وف]?(?:ب|لل)?(?P<w>(?:ال)?(?:" + feature["ar"] + r"))(?![\w])")
        en = re.compile(r"(?<![\w-])(?P<w>" + feature["en"] + r")(?![\w-])")
        out.append((feature, ar, en))
    return tuple(out)


FEATURES = _feature_patterns()
FEATURE_BY_KEY = {f["key"]: f for f, _, _ in FEATURES}


# «احذف القبة»، «remove the skylight»: the element named to be taken away is not asked for.
_FEATURE_REMOVED = re.compile(r"(?:^|\s)[وف]?(?:احذف|ازل|الغ|الغي|شيل|remove|delete|drop)\s+(?:(?:لي|لنا|the|a|an)\s+)?$")
_FEATURE_INSTEAD = re.compile(r"(?:^|\s)(?:بدل(?:ا)?(?:\s+من)?|بدال|عوضا?\s+عن|باستثناء|instead\s+of|rather\s+than|except)\s+(?:(?:the|a|an)\s+)?$")
_FEATURE_LIST = re.compile(r"(?:^|\s)(?:" + NEGATION + r"|دون|never|avoid|nor|do\s+not|don't|dont)\s+"
                           r"(?:\S+\s+){1,10}(?:او|ولا|or|nor)\s+(?:(?:a|an|the)\s+)?$")
_FEATURE_KEEP = re.compile(r"(?:^|\s)(?:do\s+not|don't|dont|never)\s+(?:remove|delete|drop)\s+(?:the\s+)?$")
# A new affirmative request ends the reach of «ما نبي» or «no». Keep
# «لا تضف» and «do not add» intact. An explicit retraction cancels only
# the same unqualified item, never one ruled out in a different location.
_FEATURE_NEW = re.compile(r"(?:^|\s)(?:و?(?:لكن|بل|بس|اضف|ضيف)|و" + TAIL_NEW + r"|but|however|instead\s+add)\s+")
_FEATURE_CORRECTION = re.compile(r"(?:^|\s)(?:و?(?:لكن|بل|بس|ثم)|but|however)\s+(?:" + NEGATION
                                 + r"|دون)\s+(?:(?:اريد|نريد|a|an|the)\s+)?$")
_FEATURE_END = re.compile(r"\s*(?:$|[،,؛;:\n!؟?().])")


def _features(reader):
    """One row per element of UNSUPPORTED_WORDS the brief asks for."""
    low = reader.low
    heads = _list_heads(low)
    after_cut = sorted(m.end() for cut in (_SHAPE_CLAUSE, _FEATURE_NEW) for m in cut.finditer(low))
    first = []
    for feature, ar, en in FEATURES:
        found = sorted(list(ar.finditer(low)) + list(en.finditer(low)), key=lambda m: m.start())
        selected = None
        next_cut = 0
        for m in found:
            start, end = m.start("w"), m.end("w")
            # Mentions are in source order. Advance through each clause once
            # and re-read a repeated item only for an explicit cancellation.
            while next_cut < len(after_cut) and after_cut[next_cut] <= m.start():
                next_cut += 1
            cs = max(after_cut[next_cut - 1] if next_cut else 0, m.start() - 128)
            if selected:
                if not _FEATURE_END.match(low, end):
                    continue
                if low[start:end].removeprefix("ال") != low[selected[0]:selected[1]].removeprefix("ال"):
                    continue
                if not (_FEATURE_REMOVED.search(low[cs:m.start()])
                        or _FEATURE_CORRECTION.search(low[max(0, m.start() - 48):m.start()])):
                    continue
            if any(a <= m.start() < b for _, a, b in heads):
                continue
            if _shape_ruled_out(reader, cs, m.start(), end, False, feature=True):
                selected = None
                continue
            if not selected:
                label = reader.brief[reader.where[start]:reader.through_marks(reader.where[end - 1] + 1)].strip()
                if label:
                    selected = (start, end, label, feature)
        if selected:
            first.append(selected)
    for start, end, label, feature in sorted(first, key=lambda f: f[0]):   # in the order he wrote them
        reader.add(FEATURE_METRIC, start, end, label, feature["shown"], feature["key"], marks=True)


def feature_note(row):
    """The review's plain Arabic note on an element the design does not draw (advisory)."""
    feature = FEATURE_BY_KEY.get(row.get("expected")) or {}
    words = "«%s»" % (str(row.get("label") or "").strip() or feature.get("name") or "ما طلبته")
    return "طلبتَ %s، %s" % (words, feature.get("note") or "ولا يرسمه ACS بعد.")


# ── a size or an area the owner wrote that no row read (FB-06, D1-12) ─────────
# «غرفة عمال 3 × 4»، «أرض 400 م²»، «تراس خشب 20 × 3.5 م»: no row held them, so the design was
# never checked against them and nothing said so (owner rule: never drop a stated requirement
# silently). Each is listed with what ACS will not do, in his words, before any paid start and
# on the result: it reaches the designer as written, but the review does not check it. The
# page has no reader of its own for them: both paid confirmations ask the server (design_rows),
# and the result card shows the state's not_done (test_unread_phrases).
UNREAD_SIZE_SHOWN = "لم نقرأ هذا المقاس آليًا؛ يصل إلى المصمم كما كتبته، لكن لا نراجع التصميم عليه"
UNREAD_AREA_SHOWN = "لم نقرأ هذه المساحة آليًا؛ تصل إلى المصمم كما كتبتها، لكن لا نراجع التصميم عليها"
UNREAD_LISTED = 8
_UD = r"[0-9\u0660-\u0669\u06f0-\u06f9]+(?:[.,\u066b][0-9\u0660-\u0669\u06f0-\u06f9]+)?"
_UNREAD = re.compile(
    r"(?<![0-9\u0660-\u0669\u06f0-\u06f9]{12})(?:(?P<size>" + _UD + r"\s*(?:م(?:تر)?\s*)?(?:[×xX*]|\s+في\s+)\s*" + _UD + r"(?:\s*م(?:تر)?(?![\w²]))?)"
    r"|(?P<area>" + _UD + r"\s*(?:م²|م2|م\s*مربع|متر\s*مربع|مترمربع)(?!\w)))")
_UNREAD_CLAUSE = re.compile(r"(?:[^،,.؛;:\n()]|(?<=\d)[.,](?=\d))+")
_UNREAD_PLOT = re.compile(r"(?:^|\s)[وبفل]?(?:ال)?(?:ارض|قطع[ةه])(?:\s|$)")
_UNREAD_WORDS = 4
_UNREAD_AFTER_NUMBER = re.compile(r"^.*[0-9\u0660-\u0669\u06f0-\u06f9](?:\s*(?:م²|م2|م(?:تر)?)(?!\w))?", re.S)


# A dimension decision repeats the owner's opening size as a separate,
# labelled answer. Only the answer normally has a requirement source span.
_OPENING_SIZE = re.compile(
    r"\s*(?:(?:ابي|ابغي|اريد|احتاج|صمم|تصميم)\s+(?:لي\s+)?)?"
    r"(?:(?:ال)?(?:فيل{1,2}ا|فله|بيت|منزل|عماره(?:\s+سكنيه)?|مستودع|مبني)\s+)?"
    r"(?:ب?مساح(?:ه|تها|ته)\s+)?"
    r"(" + NUM + r")" + _BY + r"(" + NUM + r")(?:\s*م(?:تر)?)?\s*")


# «20 × 30 م (600 م²)»: the area beside a size it is the product of says the size again.
_AREA_OF_SIZE = re.compile(
    r"(" + _UD + r")\s*(?:م(?:تر)?\s*)?(?:[×xX*]|\s+في\s+)\s*(" + _UD + r")(?:\s*م(?:تر)?(?![\w²]))?"
    r"[\s(=،,:\-–]*(?:(?:أي|يعني|و?بمساحة|و?المساحة|و?مساحتها|و?مساحته|و?مساحة)\s*[=:]?\s*)?$")


def _area_of_the_size(before, area):
    """Is ``area`` («600 م²») the product, to half a percent, of the size the text ``before`` it ends
    with? An area that is not stays listed: the two disagree, and nothing here says which holds."""
    size = _AREA_OF_SIZE.search(before[-80:])
    if not size:
        return False
    w, d, stated = (float(n) for n in re.findall(NUM, plain(" ".join(size.groups() + (area,))))[:3])
    return w > 0 and d > 0 and abs(w * d - stated) <= 0.005 * w * d


def _answered_plot(brief, extracted):
    """Return the exact first size covered by a *reviewed* plot answer."""
    if "نطاق القياس:" not in brief:
        return None
    from acs_brief_frame import measurement
    choice = measurement(brief)
    if not choice or choice[0] != "الأرض":
        return None
    sides = [float(v) for v in choice[1:]]
    start = brief.index("نطاق القياس:")
    if not all(2 <= side <= 200 for side in sides) or not any(
            r.get("metric") == "stated_plot_m" and r.get("sides") == sides
            and r.get("source_span", {}).get("start", -1) >= start for r in extracted):
        return None
    clause = _UNREAD_CLAUSE.match(brief)
    if not clause or clause.end() > start:
        return None
    match = _OPENING_SIZE.fullmatch(plain(clause.group()))
    if match and [float(v) for v in match.groups()] == sides:
        return clause.span()
    return None


def _land_read(brief, rows):
    """Where ``brief`` says the land's area, when a row holds it (LAND_AREA, or the plot's sides
    that make it): the area said twice and its limit in another sentence are read with it."""
    land = land_area(brief)
    if not land:
        return []
    sides = next((r["sides"] for r in rows if r.get("metric") == "stated_plot_m" and isinstance(r.get("sides"), list)
                  and len(r["sides"]) == 2), None)
    if sides is None:
        typed = {r["metric"]: r.get("expected") for r in rows if r.get("metric") in _SITE_WORDS and _num(r.get("expected"))}
        sides = [typed[k] for k in _SITE_WORDS] if len(typed) == 2 else None
    held = sides and land_accepts(land, sides[0] * sides[1]) == "ok" or any(
        r.get("metric") == LAND_AREA or r.get("metric") == "stated_plot_m" and r.get("source_id") == CHAT_SOURCE for r in rows)
    return list(land["source"]) if held else []


def unread_items(brief, rows=()):
    """The sizes and areas of ``brief`` no row of ``rows`` read: [{"label", "shown", "unread"}], in
    the order he wrote them, at most UNREAD_LISTED. ``label`` is his words: up to four words
    before the number, within its clause, and the number. A plot's area is left out when a row
    holds the plot (the plot fields', read from no words), and nothing is listed for a brief
    longer than the reader reads (its own note says so: unread_note). What extract() reads of
    ``brief`` counts as read whatever ``rows`` hold."""
    if not isinstance(brief, str) or not brief.strip() or left_unread(brief):
        return []
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, (list, tuple)) else []
    # What the reader reads is read, held by the rows given or another way (a quick run's table).
    extracted = extract(brief)
    rows = rows + extracted
    spans = [(r["source_span"].get("start"), r["source_span"].get("end")) for r in rows
             if isinstance(r.get("source_span"), dict)]
    spans = [(s, e) for s, e in spans if isinstance(s, int) and isinstance(e, int)]
    answered = _answered_plot(brief, extracted)
    if answered:
        spans.append(answered)
    spans += _land_read(brief, rows)
    plot_held = any(r.get("metric") in ("stated_plot_m", "site_width_m", "site_depth_m") for r in rows)
    out, seen = [], set()
    for clause in _UNREAD_CLAUSE.finditer(brief):
        for m in _UNREAD.finditer(clause.group()):
            a, b = clause.start() + m.start(), clause.start() + m.end()
            if any(s < b and a < e for s, e in spans):
                continue
            if m.group("area") and _area_of_the_size(brief[:a], m.group("area")):
                continue
            # His words for it: those before the number, after any number before it in the clause.
            before = _UNREAD_AFTER_NUMBER.sub("", clause.group()[:m.start()]).split()[-_UNREAD_WORDS:]
            if plot_held and m.group("area") and _UNREAD_PLOT.search(plain(" ".join(before[-2:]))):
                continue
            label = " ".join(before + [m.group().strip()]).strip()
            if label and plain(label) not in seen:
                seen.add(plain(label))
                out.append({"label": label[:120], "unread": True,
                            "shown": UNREAD_AREA_SHOWN if m.group("area") else UNREAD_SIZE_SHOWN})
    return out[:UNREAD_LISTED]


_EXCLUSION = re.compile(r"(?<!\w)لا\s+تضف\s+[^.،,؛;!؟\n]{1,100}(?=[.،,؛;!؟\n]|$)")


def mixed_floor_clauses(brief):
    """Short verbatim floor clauses, never inferred uses, counts or partial sentences."""
    found = []
    for sentence in re.split(r"(?<!\d)\.|\.(?!\d)|[؛;!?؟\n]", brief):
        text = sentence.strip()
        if not text or len(text) > 120 or text in found:
            continue
        if re.search(r"(?<!\w)و?(?:ب|ل)?(?:الارضي|الاول|الثاني|الثالث|(?:ال)?دور (?:علوي|ارضي)|الادوار العلويه)(?!\w)", plain(text)):
            found.append(text)
            if len(found) == 6:
                break
    return found


def unread_exclusions(brief, rows):
    """Surface an explicit exclusion that isn't covered by an absence rule.
    This is advisory only and cannot make a brief eligible for paid design."""
    if not isinstance(brief, str) or not brief or not rows:
        return []
    spans = [r["source_span"] for r in rows if isinstance(r, dict)
             and r.get("metric") == ABSENT_METRIC and isinstance(r.get("source_span"), dict)]
    out = []
    for m in _EXCLUSION.finditer(brief):
        if any(isinstance(s.get("start"), int) and isinstance(s.get("end"), int)
               and m.start() <= s["start"] < s["end"] <= m.end()
               and not brief[s["end"]:m.end()].strip() for s in spans):
            continue
        item = {"label": m.group().strip(), "unread": True,
                "shown": "يصل هذا الاستثناء إلى المصمم. راجع غياب العنصر في المخطط يدويًا قبل الاعتماد."}
        if item not in out:
            out.append(item)
        if len(out) >= UNREAD_LISTED:
            break
    return out


def not_done(rows, model=None, brief="", drawing=False):
    """What ACS will not do from the owner's request, in his words: [{"label", "shown"}],
    once per element, from requirement rows (a shape drawn straight, an element not drawn).
    A shape ACS draws (shape_drawn) is left out on the server's paths (``drawing``)
    before a run, and after one (``model``, its ``brief``) when the plan draws it; a
    round room is listed with what is drawn of it, and a shape with no room as such.
    With ``brief``, the sizes and areas no row read follow (unread_items)."""
    out = _not_done(rows, model, brief, drawing)
    missing, judged = _missing_demands(model)
    brief = "" if read_by_ai(rows) else brief              # what no line of his list held was named to him there
    seen = {plain(r["label"]) for r in out}
    for item in missing:
        if plain(item["label"]) not in seen and len(out) < 16:
            seen.add(plain(item["label"]))
            out.append(item)
    for item in unread_items(brief, rows) + unread_exclusions(brief, rows):
        # What no pattern read was still read by the AI, and found in the design or listed above.
        words = " ".join(plain(item["label"]).split())
        if any(words in said or said in words for said in judged):
            continue
        if plain(item["label"]) not in seen and len(out) < 16:
            out.append(item)
    return out


def _not_done(rows, model, brief, drawing):
    out, seen = [], set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or row.get("metric") not in NOT_DONE_METRICS:
            continue
        label, shown = str(row.get("label") or "").strip(), str(row.get("shown") or "").strip()
        if (drawing or model is not None) and shape_drawn_of(row):
            placed = model is None or shape_placed(model, row, brief)
            if placed and row.get("part") is not True:
                continue
            shown = PART_SHOWN if placed else UNPLACED_SHOWN
        if label and shown and plain(label) not in seen and len(out) < 16:
            seen.add(plain(label))
            out.append({"label": label[:120], "shown": shown[:160]})
    return out


def extract(brief, stated=(), steps=False):
    """Requested rows for every number of ``brief`` this reader measures.

    ``stated``: rows already held (the client's plot and floors): their metrics
    are not read again. Each row quotes its words (evidence, source_span) and
    carries a plain Arabic label and value; none comes from a design. ``steps``: an
    edit request, whose «احذف غرفتي نوم» is a count to take away (request_rows)."""
    if not isinstance(brief, str) or not brief.strip():
        return []
    return _read(brief, stated, steps).rows


def left_unread(brief, stated=()):
    """How many rows of ``brief`` extract() did not keep because it had already read MAX_ROWS
    (D1-82: a brief stating 95 room sizes kept 80 rows, and nothing said the rest were not read)."""
    if not isinstance(brief, str) or not brief.strip():
        return 0
    return _read(brief, stated).left_out


def unread_note(count):
    """The owner's words for ``count`` rows of his brief left unread (left_unread)."""
    return ("وصفك طويل، فقرأنا منه أول %d بندًا فقط، ولم نقرأ ما بعدها (عددها %d). تصل إلى المصمم كما "
            "كتبتها، لكن لا نراجع التصميم عليها آليًا؛ اختصر الوصف أو راجعها بنفسك إن كانت مهمة."
            % (MAX_ROWS, count))


def _read(brief, stated=(), steps=False):
    """The reader of ``brief`` after every step of extract (its rows, and the counts it could not
    read because the brief gives two: ``conflicts``)."""
    reader = _Reader(brief, steps)
    said = {r.get("metric") for r in stated if isinstance(r, dict)}
    _plot(reader, said)
    _land_area(reader, said)
    _levels(reader, said)
    _sizes(reader)
    _counted(reader)
    _named_kitchens(reader)
    _settle_counts(reader)
    _areas(reader)
    _setbacks(reader)
    _parking(reader)
    _docks(reader)
    _clear_height(reader)
    _units(reader, said)
    _presence(reader)
    _named_rooms(reader)
    _absent(reader)
    if "الخلفيه" in reader.low:
        low = reader.low[:reader.owner_end]
        rear = _rear_majlis(low, ruled_mentions(low))
        if rear:
            reader.add("stated_room_count", *rear, "عدد المجالس في الشقة الخلفية بكل دور", "بدون مجلس", 0,
                       family="majlis", flat_scope="rear")
    _level_cap(reader, said)
    _capacity(reader)
    _entrances(reader)
    _shapes(reader)
    _features(reader)
    return reader


def none_stated(brief):
    """The one row of a brief that states no number this reader measures: says so,
    quoting the brief's opening words, so the review compares nothing with itself."""
    text = brief.strip() if isinstance(brief, str) else ""
    if not text:
        return []
    start = brief.find(text[:1])
    end = start + min(len(text), 120)
    return [{"id": "brief-none-stated", "metric": NONE_STATED, "source": "requested", "source_id": SOURCE_ID,
             "confirmed": True, "evidence": brief[start:end], "source_span": {"start": start, "end": end},
             "expected": 0, "label": "أرقام صريحة في وصفك", "shown": "لا يوجد ما يُقارن بالتصميم"}]


# ── the design ───────────────────────────────────────────────────────────────
OUTDOOR_ROLES = {"parking", "carport", "garage", "porch", "terrace", "balcony", "yard", "garden", "courtyard",
                 "pool", "deck", "patio", "roof_deck", "roof", "canopy", "walkway"}


def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def _rect(room):
    rect = room.get("rect") if isinstance(room, dict) else None
    return rect if isinstance(rect, list) and len(rect) == 4 and all(_num(v) for v in rect) \
        and rect[2] > 0 and rect[3] > 0 else None


def _levels_of(model):
    """[(level number, template)] of occupied storeys, numbered as a brief says them: the ground
    floor is 0, the first 1, and a basement below them is -1 (the deepest first). A basement
    counted as 0 made every size stated for the ground floor «not drawn» (live 2026-12-23)."""
    levels = [l for l in model.get("levels") or [] if isinstance(l, dict) and l.get("kind") != "roof"
              and isinstance(l.get("template"), str)]
    below = {id(l) for l in levels if storey_kind(model, l) == "basement"}
    if len(below) == len(levels):       # nothing above it: the only storeys there are
        below = set()
    levels.sort(key=lambda l: (id(l) not in below, l.get("index") if _num(l.get("index")) else 0))
    return [(i - len(below), l["template"]) for i, l in enumerate(levels)]


def _rooms(model, level=None):
    """[(template, room)] of every occupied level instance (a template used twice is there twice)."""
    floors = model.get("floors") if isinstance(model.get("floors"), dict) else {}
    out = []
    for i, template in _levels_of(model):
        if level is not None and i != level:
            continue
        floor = floors.get(template)
        for room in (floor.get("rooms") if isinstance(floor, dict) else None) or []:
            if isinstance(room, dict) and _rect(room):
                out.append((template, room))
    return out


def _name(room):
    return room.get("name") if isinstance(room.get("name"), str) and room["name"].strip() else str(room.get("id"))


def _role(room):
    return str(room.get("role") or "").strip().lower()


_STAFF_ROLES = (("driver_room", r"سائق|سواق|\bdriver"), ("maid_room", r"خادم|(?<![مت])عامل|شغال|مربي|\b(?:maid|nanny)"),
                ("staff_room", STAFF_WORDS))


def staff_role(room):
    """The staff room a room drawn as a bedroom is by its name («غرفة السائق»، «غرفة نوم
    العاملة»): "driver_room", "maid_room" or "staff_room"; None for any other room. The
    review counts it so, never as a family bedroom (FV-1: a design with a driver's room
    drawn as a bedroom is not one bedroom too many)."""
    role = _role(room)
    if role not in FAMILIES["bedroom"][0] and role not in _UNNAMED_ROLES:
        return None
    name = plain(_name(room))
    if role in _UNNAMED_ROLES and not re.search(r"غرف|room", name):
        return None
    return next((staff for staff, words in _STAFF_ROLES if re.search(words, name)), None)


def counted_role(room):
    """The role a room is counted under: its own, or for a staff room drawn as a bedroom
    the staff room it is (staff_role). acs_plan_review and acs_floor_program count by it."""
    role = room.get("role") if isinstance(room, dict) else None
    return (staff_role(room) or role) if isinstance(role, str) and _role(room) in FAMILIES["bedroom"][0] else role


# A generic hall can be a named reception or dining room. Require its own
# leading noun, never a reference to the room served by a lobby or corridor.
_HALL_USES = {
    "majlis": re.compile(r"^(?:ال)?(?:مجلس|ديوانيه)(?!\w)"),
    "dining": re.compile(r"^(?:(?:غرفه|صاله)\s+(?:ال)?(?:طعام|سفره)|(?:ال)?مقلط)(?!\w)"),
}


def in_family(room, family, master=False):
    roles, words, _ = FAMILIES[family]
    role, name = _role(room), plain(_name(room))
    # A room's own role decides; its name only when it has no role of its own
    # («ممر النوم» is a corridor, not a bedroom).
    unnamed = role in _UNNAMED_ROLES or (family in ("bathroom", "rest_room") and role in _STAFF_WC_ROLES)
    member = role in roles or (unnamed and bool(re.search(words, name)))
    if role == "hall" and family in _HALL_USES:
        member = bool(_HALL_USES[family].match(name.strip()))
    if family == "guest_room" and role in FAMILIES["bedroom"][0] and re.search(words, name):
        member = True                     # «غرفة الضيوف» drawn as a bedroom
    # Hotels may encode a numbered guest unit as a bedroom. Do not count
    # its vestibule, bathroom or staff quarters, or infer it from unit_id alone.
    if (family == "hotel_room" and role == "bedroom" and isinstance(room.get("unit_id"), str)
            and room["unit_id"].strip() and re.search(r"^غرفه (?:ال)?(?:نزلاء|نزيل|فندقيه)(?!\w)", name)):
        member = True
    if family == "living" and re.search(_DINING, name) and role != "living":
        member = False
    staff = staff_role(room)
    if family == "bedroom" and staff:
        member = False                    # «غرفة السائق» drawn as a bedroom: a staff room
    elif family in ("maid_room", "driver_room") and staff == family:
        member = True
    if member and master:
        return role in ("master_bedroom", "master") or bool(re.search(_MASTER, name))
    return member


def named_room(row):
    """The id of the one room a size row names (a size written on the owner's own
    drawing, acs_room_dimensions.proposals), else None: the row names a kind of room."""
    rid = row.get("room_id") if isinstance(row, dict) else None
    return rid if isinstance(rid, str) and rid.strip() else None


def _pair_match(have, want):
    """Two sides against the stated two, in either order, within LENGTH_TOL each."""
    a, b = sorted(have)
    x, y = sorted(want)
    return abs(a - x) <= LENGTH_TOL + 1e-9 and abs(b - y) <= LENGTH_TOL + 1e-9


def size_pairs(value):
    """The valid [w, d] pairs of a list of sizes (a row's ``accepted`` or ``proposed_also``)."""
    return [list(p) for p in value if isinstance(p, (list, tuple)) and len(p) == 2
            and all(_num(v) and 0 < v <= 1000 for v in p)][:8] if isinstance(value, list) else []


def keeps(size, row):
    """True when a built (w, d) keeps the size a row states, or another the owner
    accepted for it in the review (``accepted``: one flat's kitchen 3.5 × 2.8, its
    neighbour's 3.56 × 2.8), in either order, within LENGTH_TOL each."""
    if row.get("bound") == "min":     # FB-47: «لا يقل عن 3 × 3»: each side at least the stated one
        have, want = sorted(size), sorted(row["sides"])
        if all(h >= w - LENGTH_TOL - 1e-9 for h, w in zip(have, want)):
            return True
    return _pair_match(size, row["sides"]) or any(_pair_match(size, p) for p in size_pairs(row.get("accepted")))


def _thickness(*values):
    return next((float(v) for v in values if _num(v) and 0 < v < 2), 0.2)


def clear_room_size(room, model):
    """(clear x-extent, clear z-extent) of ``room``: between the finished inside
    faces of its walls (owner 2026-12-01). One reading for all of ACS: the
    sheets, the IFC, the page and this check measure with acs_room_dimensions
    (each wall's thickness from the model: the room's wall_t, meta.exterior_wall_t
    or meta.interior_wall_t, else wall_t; a side with no wall takes nothing)."""
    import acs_room_dimensions as RD
    w, d = RD.clear_room_size(room, model)
    return round(w, 4), round(d, 4)


def _size(room, model, basis):
    return clear_room_size(room, model) if basis == "clear" else tuple(_rect(room)[2:])


def footprint(model):
    """(x0, z0, x1, z1) of the enclosed rooms of every occupied storey, or None. A room
    with bays (acs_room_shape) counts with them: a bay keeps a stated setback as any
    wall does, as acs_plot_rules._extent measures it (a semicircular majlis front drawn
    into a stated 10 m east setback passed when only the rects were read)."""
    boxes = [_extent(r) for _, r in _rooms(model) if _role(r) not in OUTDOOR_ROLES
             and not (r.get("walls") in ("none", []) and _role(r) in ("porch", "canopy"))]
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes))


def _extent(room):
    """The room's rect, or with bays the rect that holds them too (acs_room_shape.bounds)."""
    rect = _rect(room)
    if rect is None or room.get("bays") in (None, []):
        return rect
    import acs_room_shape as RS
    box = RS.bounds(room) if RS.has_shape(room) else None
    return [box[0], box[1], box[2] - box[0], box[3] - box[1]] if box else rect


def _street(model, brief):
    text = plain(brief or "")
    for word, side in (("شمال", "N"), ("جنوب", "S"), ("شرق", "E"), ("غرب", "W")):
        if re.search(r"شارع[^.\n]{0,40}?(?:من\s+)?(?:جهه\s+)?(?:ال)?" + word, text):
            return side
    streets = street_sides(model.get("site"))
    if streets:
        return streets[0]
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    street = meta.get("street")
    side = street.get("side") if isinstance(street, dict) else street if isinstance(street, str) else None
    return side if side in ("N", "S", "E", "W") else None


_OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}
_AROUND = {"N": ("E", "W"), "S": ("E", "W"), "E": ("N", "S"), "W": ("N", "S")}


def setback_sides(row, model, brief=""):
    """The plot sides a stated_setback_m row holds: every side, the one it names, or
    the street's front, back or sides; None when it is by the street and no street is
    known (from the brief or the design)."""
    side = row.get("side")
    if side == "all":
        return ["N", "S", "E", "W"]
    if side in ("N", "S", "E", "W"):
        return [side]
    front = row.get("street") or _street(model, "" if read_by_ai([row]) else brief)
    if front is None:
        return None
    return [front] if side == "front" else [_OPPOSITE[front]] if side == "back" else list(_AROUND[front])


def stated_setbacks(model, brief="", requirements=()):
    """{side: metres} the brief's stated setbacks keep open, from ``requirements``'
    stated_setback_m rows, else from the brief's own (a project whose stored
    requirements predate them still keeps them)."""
    rows = [r for r in requirements or () if isinstance(r, dict) and r.get("metric") == "stated_setback_m"]
    if not rows and brief and not read_by_ai(requirements):
        rows = [r for r in extract(brief) if r.get("metric") == "stated_setback_m"]
    need = {}
    for row in rows:
        try:
            value = float(row.get("expected"))
        except (TypeError, ValueError):
            continue
        for side in setback_sides(row, model, brief) or ():
            need[side] = max(need.get(side, 0.0), value)
    return need
_BEARING = {"N": 0, "E": 90, "S": 180, "W": 270}
_GUEST_ROOM = re.compile(r"ضيف|ضيوف|مجلس")


def _compass(model, edge):
    """The side of the world a wall on ``edge`` of the plan faces: the plan's top is north,
    or the north the owner stated for the drawing his plan was read from."""
    from acs_geometry_contract import plan_north_deg
    turn = plan_north_deg(model) or 0
    return {0: "N", 90: "E", 180: "S", 270: "W"}.get((_BEARING[edge] - turn) % 360)


def entrance_sides(model, role, brief=""):
    """The sides (N/E/S/W) the plan's main or guest entrance doors face, or None when the
    plan has no such door. Main: the ground storey's exterior doors marked the main entrance
    (``main`` or ``entrance``), else those of its entrance rooms (the building's, or a
    dwelling's own that opens outside: a duplex's family entrance beside the upper flat's
    lobby), else of its lobby (for a building of flats, the common one, not a flat's); a
    side any of them faces is the side asked for. Guest: the exterior doors of the ground
    storey's majlis or guest entrance. A door opens outside when no room is across it, or a
    wall-less porch is (acs_plot_rules._entries reads them so)."""
    from acs_plot_rules import _OUT, _across, _outside
    from acs_residential_access import SINGLE_DWELLING, dwelling_kind
    rooms = [r for _, r in _rooms(model, 0)]

    def outward(room):
        return [d for d in room.get("doors") or [] if isinstance(d, dict) and d.get("edge") in _OUT
                and _across(rooms, room, d)[1] is not None and _outside(_across(rooms, room, d)[0])]

    def sides(doors):
        return {_compass(model, d["edge"]) for d in doors} - {None} or None

    def guests(room):
        return _role(room) in ("majlis", "guest_lobby") or (
            _role(room) in ("entrance", "lobby") + tuple(_UNNAMED_ROLES) and bool(_GUEST_ROOM.search(plain(_name(room)))))

    if role == "guest":
        return sides([d for r in rooms if guests(r) for d in outward(r)])
    def service(room, door):
        # A door is service access only if its own label says so or it opens from
        # a service vestibule/corridor. A direction in a label is not evidence.
        return bool(_SERVICE_LABEL.search(plain(str(door.get("name") or ""))) or
                    (_role(room) in ("entrance", "lobby", "corridor") and
                     _SERVICE_LABEL.search(plain(_name(room)))))
    if role == "service":
        return sides([d for r in rooms for d in outward(r) if service(r, d)])
    marked = [d for r in rooms if not guests(r) for d in outward(r) if not service(r, d) and (d.get("main") is True or d.get("entrance") is True)]
    if marked:
        return sides(marked)
    single = dwelling_kind(model, brief if isinstance(brief, str) else None) == SINGLE_DWELLING
    for kind in ("entrance", "lobby"):
        doors = [d for r in rooms if _role(r) == kind and (single or kind == "entrance" or not r.get("unit_id"))
                 and not guests(r) for d in outward(r) if not service(r, d)]
        if doors:
            return sides(doors)
    return None


def setbacks(model):
    """{side: open strip between the plot edge and the building}, or None. The strip
    ends at the outer face of the exterior wall, half a wall outside the room rects
    on its centreline (live QA 2026-12-10, H1: a 2 m side setback measured 1.90 m to
    the wall and passed): acs_plot_rules.wall_half reads the thickness."""
    site = model.get("site") if isinstance(model.get("site"), dict) else {}
    box = footprint(model)
    if box is None or not (_num(site.get("w")) and _num(site.get("d"))):
        return None
    from acs_plot_rules import wall_half
    h = wall_half(model)
    x0, z0, x1, z1 = box
    return {"W": x0 - h, "N": z0 - h, "E": site["w"] - x1 - h, "S": site["d"] - z1 - h}


def _site_items(model):
    """Every object on the site (features, garden, paths, parking ...), as dicts."""
    site = model.get("site") if isinstance(model.get("site"), dict) else {}
    out = []
    for key, value in site.items():
        if isinstance(value, list):
            out += [dict(v, _list=key) for v in value if isinstance(v, dict)]
    return out


def _stalls(model):
    """(stalls drawn, stalls of a usable size, the short ones' sizes), as every output counts them."""
    found = car_stalls(model)
    return found["drawn"], found["usable"], found["short"]


def _pools(model, level=None):
    import acs_site_features as SITE
    out = [] if level else [f["rect"] for f in SITE.site_plan(model.get("site")) if f.get("kind") == "pool"]
    # «صالة مطلة على المسبح» and «سطح المسبح» describe a view or an
    # adjacent surface. Their dimensions cannot fulfil a requested pool size.
    for _, room in _rooms(model, level):
        role = _role(room)
        if role in ("pool", "swimming_pool"):
            out.append(_rect(room))
        elif role in _UNNAMED_ROLES:
            name = plain(_name(room)).strip()
            if re.match(r"(?:ال)?مسبح(?!\w)", name) and not re.search(r"حمام|دور", name):
                out.append(_rect(room))
    return [r for r in out if r]


def _dock_groups(model):
    """[(dock group, its room, its count)] of every occupied storey."""
    out = []
    for _, room in _rooms(model):
        for dock in room.get("docks") or []:
            if isinstance(dock, dict):
                n = dock.get("count", 1)
                out.append((dock, room, n if type(n) is int and n >= 0 else 1))
    return out


def _docks_of(model):
    return sum(n for _, _, n in _dock_groups(model))


def docks_by_use(model):
    """{use: count} of the design's docks when every dock group says its use (its
    own ``use``, or its room's role or name: warehouse_planning.dock_use), else None.
    A room named for loading alone («أرصفة التحميل») is the shipping side beside a
    receiving group and no shipping one, as «تحميل» is in the brief
    (warehouse_planning.brief_docks); otherwise its docks are any docks."""
    from warehouse_planning import DOCK_USES, dock_use
    out = dict.fromkeys(DOCK_USES, 0)
    groups = _dock_groups(model)
    uses = [(dock_use(dock, room), n) for dock, room, n in groups]
    said = {use for use, _ in uses}
    loading = "shipping" if "receiving" in said and "shipping" not in said else None
    for use, n in uses:
        use = loading if use == "loading" else use
        if use is None:
            return None
        out[use] += n
    return out if groups else None


def _things(model, level=None):
    """Every room, object in a room and site item of ``model`` (a roof tank or plant counts as well), or of its
    one storey ``level``: the site is the ground storey's."""
    floors = model.get("floors") if isinstance(model.get("floors"), dict) else {}
    things = []
    for floor in floors.values() if level is None else [floors.get(t) for i, t in _levels_of(model) if i == level]:
        for room in (floor.get("rooms") if isinstance(floor, dict) else None) or []:
            if isinstance(room, dict):
                things.append(room)
                things += [o for o in room.get("objects") or [] if isinstance(o, dict)]
    return things if level else things + _site_items(model)


def _thing_text(thing):
    return plain(" ".join(str(thing.get(k) or "") for k in ("name", "label", "kind", "type")))


def _present(model, key):
    words, roles = _PRESENT[key]
    if key == "pool":
        return bool(_pools(model))
    for thing in _things(model):
        if str(thing.get("role") or thing.get("kind") or "").strip().lower() in roles:
            return True
        if words and re.search(words, _thing_text(thing)):
            return True
    return False


# A lift shaft kept for later («بئر مصعد محجوز») is no lift drawn (ruled_mentions).
_SHAFT_ROLES = frozenset({"lift_shaft", "shaft", "elevator_shaft"})
_SHAFT_NAME = re.compile(r"بئر|تاسيس|محجوز|مستقبل|لاحق|shaft|reserved|future")
_STOREY_KIND = {"basement": "basement", "mezzanine": "mezzanine", "annex": "roof_annex"}
# A storey the brief rules out, found as the type review finds it (acs_dwelling_zoning.level_kind):
# a basement by acs_storey_names.below_grade, the others by the words here;
# tests/remediation/test_negation_requirements.py holds the two to the same answers.
_LEVEL_MEZZANINE = re.compile(r"ميزانين|ميزانيين|mezzanine")
_LEVEL_ANNEX = re.compile(r"ملحق|روف|بنتهاوس|annex|penthouse|roof\s*(?:top\s+)?(?:room|annex|floor|unit)")
_LEVEL_ROOF = re.compile(r"roof|سطح")
# Rooms lived in (acs_dwelling_zoning HABITABLE_ROLES, its bedroom, majlis and bath rooms): a
# roof with only its stair head, tanks or plant is no annex.
_LIVED_ROLES = frozenset({"bedroom", "master_bedroom", "master", "living", "family", "majlis", "kitchen", "dining",
                          "bathroom", "bath", "toilet", "wc", "office", "maid_room", "guest_room", "multipurpose",
                          "majlis_men", "majlis_women", "men_majlis", "women_majlis", "guest_majlis", "diwaniya",
                          "guest_wc", "guest_toilet", "powder", "powder_room", "ensuite", "en_suite", "washroom",
                          "restroom", "lavatory"})
_LIVED_NAME = re.compile(r"نوم|مجلس|ديوانيه|صاله|معيشه|مطبخ|طعام|حمام|دوره مياه|دورات مياه|مرحاض"
                         r"|bed|majlis|living|kitchen|toilet|bath|\bwc\b")


def storey_kind(model, level):
    """'basement', 'mezzanine', 'roof_annex', or None: what ``level`` of ``model`` is among the
    storeys a brief can rule out (acs_dwelling_zoning.level_kind gives the same answer)."""
    if not isinstance(level, dict):
        return None
    kind = str(level.get("kind") or "").strip().lower()
    words = plain(" ".join(str(level.get(k) or "") for k in ("id", "name", "kind", "template")))
    if below_grade(level):
        return "basement"
    if _LEVEL_MEZZANINE.search(words) or kind == "mezzanine":
        return "mezzanine"
    if (kind in ("roof", "roof_annex", "annex") or _LEVEL_ANNEX.search(words) or _LEVEL_ROOF.search(words)
            or str(level.get("id") or "").strip().lower() in ("r", "rf")):
        floors = model.get("floors") if isinstance(model.get("floors"), dict) else {}
        floor = floors.get(level.get("template"))
        rooms = [r for r in (floor.get("rooms") if isinstance(floor, dict) else None) or [] if _rect(r)]
        lived = any(str(r.get("role") or "").strip().lower() in _LIVED_ROLES
                    or str(r.get("role") or "").strip().lower().startswith(("toilet", "majlis"))
                    or _LIVED_NAME.search(plain(str(r.get("name") or ""))) for r in rooms)
        return "roof_annex" if lived else None
    return None


def ruled_storeys(model, keys):
    """The storeys of ``model`` that are what the brief rules out under ``keys`` (STOREY_KEYS)."""
    kinds = {_STOREY_KIND[key] for key in keys if key in _STOREY_KIND}
    return [lv for lv in model.get("levels") or [] if isinstance(lv, dict) and storey_kind(model, lv) in kinds]


def absent_found(model, key, level=None):
    """What ``model`` draws of a thing the brief rules out (ABSENT_SPECS ``key``), in plain
    Arabic («قبو»، «ملحق (السطح)»، «مسبح»، «غرفة الخادمة («غرفة خادمة»)»), or None when it draws none.
    ``level``: in that storey alone («بلا مجلس في الدور الأول»)."""
    kind, label = _ABSENT_KIND.get(key), _ABSENT_LABEL.get(key)
    if kind == "storey":
        levels = ruled_storeys(model, [key])
        return ("أكثر من " * (len(levels) > 1) + label + said_storeys(levels[:4], model["levels"], label)) if levels else None
    if kind == "majlis":
        named = [r for _, r in _rooms(model, level) if in_family(r, "majlis")
                 and (key == "majlis" or re.search(_MAJLIS_NAMED[key]["design"], plain(_name(r))))]
        return "%s («%s»)" % (label, _name(named[0]).strip()[:40]) if named else None
    if key == "pool":
        return label if _pools(model, level) else None
    words, roles = _PRESENT[key]
    for thing in _things(model, level):
        role = str(thing.get("role") or thing.get("kind") or "").strip().lower()
        text = _thing_text(thing)
        if key == "elevator" and (role in _SHAFT_ROLES or _SHAFT_NAME.search(text)):
            continue
        if role in roles or (words and re.search(words, text)):
            name = str(thing.get("name") or thing.get("label") or "").strip()[:40]
            return "%s («%s»)" % (label, name) if name and plain(name) != plain(label) else label
    return None


# ── what a finding asked about says ───────────────────────────────────────────
# A finding that rests on words a machine read (from_words) does not stop the approval: he is asked
# about it once, in three short pieces: his own words, what was understood, what the plan has. They
# are built where the thing is measured, never cut out of the finding's message.
ASK_WORDS = 60
# a counted kind: (one, two, few, many), as ar_count takes them
_ASK_COUNTS = {
    "bedroom": ("غرفة نوم واحدة", "غرفتا نوم", "غرف نوم", "غرفة نوم"),
    "bathroom": ("حمام واحد", "حمامان", "حمامات", "حمامًا"),
    "visitor_wc": ("دورة مياه واحدة للزوار", "دورتا مياه للزوار", "دورات مياه للزوار", "دورة مياه للزوار"),
    "staff_wc": ("دورة مياه واحدة للموظفين", "دورتا مياه للموظفين", "دورات مياه للموظفين", "دورة مياه للموظفين"),
    "majlis": ("مجلس واحد", "مجلسان", "مجالس", "مجلسًا"),
    "living": ("صالة واحدة", "صالتان", "صالات", "صالة"),
    "kitchen": ("مطبخ واحد", "مطبخان", "مطابخ", "مطبخًا"),
    "dining": ("غرفة طعام واحدة", "غرفتا طعام", "غرف طعام", "غرفة طعام"),
    "laundry": ("غرفة غسيل واحدة", "غرفتا غسيل", "غرف غسيل", "غرفة غسيل"),
    "maid_room": ("غرفة خادمة واحدة", "غرفتا خادمات", "غرف خادمات", "غرفة خادمة"),
    "driver_room": ("غرفة سائق واحدة", "غرفتا سائقين", "غرف سائقين", "غرفة سائق"),
    "elevator": ("مصعد واحد", "مصعدان", "مصاعد", "مصعدًا"),
    "store": ("مستودع واحد", "مستودعان", "مستودعات", "مستودعًا"),
    "classroom": ("فصل واحد", "فصلان", "فصول", "فصلًا"),
    "hotel_room": ("غرفة فندقية واحدة", "غرفتان فندقيتان", "غرف فندقية", "غرفة فندقية"),
    "bed": ("سرير واحد", "سريران", "أسرّة", "سريرًا"),
    "office": ("مكتب واحد", "مكتبان", "مكاتب", "مكتبًا"),
    "meeting_room": ("غرفة اجتماعات واحدة", "غرفتا اجتماعات", "غرف اجتماعات", "غرفة اجتماعات"),
    "shop": ("محل واحد", "محلان", "محلات", "محلًا"),
    "operating_room": ("غرفة عمليات واحدة", "غرفتا عمليات", "غرف عمليات", "غرفة عمليات"),
    "exam_room": ("غرفة كشف واحدة", "غرفتا كشف", "غرف كشف", "غرفة كشف"),
    "chalet": ("شاليه واحد", "شاليهان", "شاليهات", "شاليهًا"),
    "unit": ("شقة واحدة", "شقتان", "شقق", "شقة"),
    "dock": ("رصيف تحميل واحد", "رصيفا تحميل", "أرصفة تحميل", "رصيف تحميل"),
    "stall": ("موقف سيارة واحد", "موقفان للسيارات", "مواقف سيارات", "موقف سيارة"),
    "forklift": ("رافعة واحدة", "رافعتان", "رافعات", "رافعة"),
}
_ADJECTIVES = ("خارجي", "رياضية", "منزلية")
_SAID_AS = {"نادي رياضي": "صالة رياضية"}      # «بلا نادي رياضي» is no sentence, and in a home it is a room
NONE_THERE = "لا يوجد"
HOLDS = {"holds": True}      # in place of _told: a difference no tick answers, whoever read it


def ask(understood, drawn, said=None, tick=None, own=False, size=False, edit=False, held_out=False):
    """The ``ask`` of a finding he is asked about before approval, the one place it is built.
    ``said``: his own words, or None. ``understood`` and ``drawn``: what the machine understood and
    what the plan has. ``tick``: the words of his tick when the line has one of its own (``own``: a
    thing he ruled out, a number of 0, the storeys, his written edit). ``size``: a clear size drawn
    smaller than he wrote. ``held_out``: a thing he ruled out, which no reading may excuse."""
    return {"said": said or None, "understood": str(understood or "")[:200] or None, "drawn": str(drawn or "")[:200] or NONE_THERE,
            "own": bool(own), "size": bool(size), "edit": bool(edit), "held_out": bool(held_out),
            "tick": str(tick or "أقبل ما في التصميم")[:200]}


def ask_row(row, told, brief):
    """The ``ask`` of a finding on the requirement ``row``, ``told`` being what _told says of it."""
    edit = row.get("source_id") == CHAT_SOURCE
    none = type(row.get("expected")) in (int, float) and row["expected"] == 0
    meant = (told["understood"] or "") + _UNCOUNTED if _several_said(brief, row) else told["understood"]
    return ask(meant, told["drawn"], his_words(brief, row), told.get("tick"), size=told.get("size"), edit=edit,
               own=edit or none or told.get("own"), held_out=none or told.get("held_out"))


def his_words(brief, row, limit=ASK_WORDS):
    """The words of ``brief`` that ``row`` was read from, with the clause around them, at most
    ``limit`` characters and cut only between words. None when they are not his own words there:
    a written edit's evidence is a sentence ACS wrote."""
    evidence = row.get("evidence") if isinstance(row, dict) else None
    if not isinstance(brief, str) or not isinstance(evidence, str) or not evidence.strip() \
            or not from_words(row) or row.get("source_id") == CHAT_SOURCE:
        return None
    span = row.get("source_span") if isinstance(row.get("source_span"), dict) else {}
    a, b = span.get("start"), span.get("end")
    if not (type(a) is int and type(b) is int and 0 <= a < b and brief[a:b] == evidence):
        a = brief.find(evidence)
        if a < 0:
            return None
        b = a + len(evidence)
    first = lambda text: " ".join(text.split())
    ends = [m.end() for m in _ASK_ENDS.finditer(brief, 0, a)]
    left, stop = ends[-1] if ends else 0, _ASK_ENDS.search(brief, b)
    if not left or brief[left - 1] == "\n":        # «- 5 غرف نوم»، «2) غرفة سائق»: the mark of his list is not his word
        left = _LIST_MARK.match(brief, left, a).end()
    right = stop.start() if stop else len(brief)
    if brief.count("(", left, right) > brief.count(")", left, right):     # «مسبح للأطفال (لا، ألغوه)» to its end
        closed, line = brief.find(")", right), brief.find("\n", right)
        right = closed + 1 if closed >= 0 and (line < 0 or closed < line) else right
    before, words, after = first(brief[left:a]).split(), first(brief[a:b]), first(brief[b:right]).split()
    # a span that begins or ends inside a word takes the whole word
    if before and a and not brief[a - 1].isspace() and not brief[a].isspace():
        words = before.pop() + words
    if after and not brief[b - 1].isspace() and b < len(brief) and not brief[b].isspace():
        words += after.pop(0)
    if len(words) > limit - 2:
        return _cut_words(words, limit - 1)
    turn = 0
    while before or after:
        near = turn % 2 == 0 and before or not after       # a word before, a word after
        grown = " ".join([before[-1], words] if near else [words, after[0]])
        rest = len(before) + len(after) - 1
        if len(grown) + (2 if rest else 0) > limit:
            break
        words = grown
        before.pop() if near else after.pop(0)
        turn += 1
    return ("…" if before else "") + words + ("…" if after else "")


_LIST_MARK = re.compile(r"[ \t]*(?:(?:[-–—•*·]|\(?[0-9٠-٩]{1,2}[)\-–.])[ \t]+)?")
_ASK_ENDS = re.compile(r"[\n؛;!؟?]|(?<![0-9٠-٩])[.،,]|[.،,](?![0-9٠-٩])")


def ask_line(told):
    """An ``ask`` in one line, as the approval card says it (public/app/ui/approval-differences.mjs differenceParts)."""
    said, meant, drawn = told.get("said"), str(told.get("understood") or "").rstrip(" .،"), str(told.get("drawn") or "").rstrip(" .،")
    out = []
    if told.get("edit"):
        out += ["طلبتَ في تعديلك: %s." % (meant or said)] if meant or said else []
    elif said:
        out += ["كتبتَ: «%s»." % said] + (["فهمنا: %s." % meant] if meant else [])
    elif meant:
        out.append("فهمنا من وصفك أنك تريد: %s." % meant)
    return " ".join(out + (["في التصميم: %s." % drawn] if drawn else []))


def ask_request(told):
    """The same difference as a demand of a written edit: only what he wants. With what is drawn beside
    it, an edit's own reader took the drawn size for the one asked (27 Dec 2026)."""
    meant = str(told.get("understood") or "")
    if meant.endswith(_UNCOUNTED):
        meant = meant[:-len(_UNCOUNTED)] + "، والعدد كما كتبته في وصفي"
    return "المطلوب: %s." % meant.strip("…").rstrip(" .،") if meant else None


def counted(n, family):
    """«5 غرف نوم»، «حمامان»، «بلا مواقف سيارات»: ``n`` things of a kind he counts."""
    one, two, few, many = _ASK_COUNTS[family]
    return ar_count(n, one, two, few, many) if n else "بلا " + few


def indefinite(label):
    """«غرفة السائق» → «غرفة سائق», «المجلس» → «مجلس»: after «بلا» and «لا»."""
    return " ".join(w[2:] if w.startswith("ال") and len(w) > 3 else w for w in _SAID_AS.get(label, str(label)).split())


def definite(label):
    """«مسبح» → «المسبح», «مظلة سيارات» → «مظلة السيارات», «مطبخ خارجي» → «المطبخ الخارجي»."""
    words = _SAID_AS.get(label, str(label)).split()
    if any(w.startswith("ال") and len(w) > 3 for w in words) or not words:
        return " ".join(words)
    if len(words) == 1 or words[1] in _ADJECTIVES:
        return " ".join("ال" + w for w in words)
    return " ".join([words[0], "ال" + words[1]] + words[2:])


def storeys_tick(have, want):
    """«أقبل 3 أدوار بدل دورين»، «أقبل دورًا واحدًا بدل 3 أدوار»."""
    return "أقبل %s بدل %s" % ("دورًا واحدًا" if have == 1 else "دورين" if have == 2 else storeys_said(have),
                               "دورين" if want == 2 else storeys_said(want))


def _one_of(row):
    """What one room of a size row is called, in the row's own words: «مجلس»، «غرفة نوم رئيسية»."""
    return indefinite(re.sub(r"^مقاس\s+", "", str(row.get("label") or "").strip())) or "غرفة بهذا الاسم"


def _like(size, wanted):
    """The two sides of ``size`` in the order he wrote his own: «3.6 × 3.5» beside «4 × 3.5»."""
    a, b = size
    off = lambda p: sum(abs(x - y) for x, y in zip(p, wanted))
    return (a, b) if off((a, b)) <= off((b, a)) else (b, a)


_UNCOUNTED = "، ولم نقرأ العدد"


# A word whose own number follows it: «الأدوار 2»، «المواقف 3»، «عدد 4».
_COUNTED_BEFORE = re.compile(r"(?:عدد|دور|ادوار|طوابق|مواقف|غرف|نوم|شقق|مساحه|ارض|بناء|عرض|عمق|طول|ارتفاع|شارع)$")


def _several_said(brief, row):
    """Do his words say more than one of a thing whose number is not read («مصعدين»، «3 مصاعد»)?"""
    span, said = row.get("source_span"), row.get("evidence")
    if read_by_ai([row]) or row.get("metric") != "stated_space_present" or not isinstance(brief, str) or not isinstance(span, dict) or not said \
            or type(span.get("start")) is not int or brief[span["start"]:span["start"] + len(said)] != said:
        return False
    a = span["start"]
    ending = re.match(r"\w*", brief[a + len(said):]).group(0)
    if plain(ending) in ("ين", "ان"):
        return True
    # The number stands right before the thing, on its own line, and ends nothing said before it:
    # «عدد الأدوار 2» above «غرفة سائق» and «مساحة البناء 300 غرفة سائق» count no driver's room.
    before = plain(brief[:a].rsplit("\n", 1)[-1]).split()
    n = _count(before[-1]) if before else None
    return bool(n) and 1 < n <= 20 and not (len(before) > 1 and _COUNTED_BEFORE.search(before[-2]))


def understood(row):
    """What ACS understood of one brief row, short and without «طلبتَ»: «5 غرف نوم»، «المجلس
    8 × 6 م صافيًا»، «بلا قبو». Never empty."""
    if row.get("source_id") == READ_MARK:
        return _understood_read(row)
    metric, n = row.get("metric"), row.get("expected")
    level = row.get("level") if type(row.get("level")) is int else None
    where = " في " + floor_name(level) if level is not None else ""
    label, said = str(row.get("label") or "").strip(), str(row.get("shown") or "").strip()
    family = row.get("family")
    if row.get("told") is True and label:                  # a line of his list, whoever settled it
        return label
    if metric == "stated_plot_m" and row.get("sides"):
        return "أرض " + _pair(*row["sides"])
    if metric == LAND_AREA:
        return "أرض مساحتها " + said
    if metric == "stated_room_size_m" and row.get("sides"):
        count = row.get("count") if type(row.get("count")) is int else 1
        size = "%s%s %s" % (_pair(*row["sides"]), " على الأقل" if row.get("bound") == "min" else "",
                            "على محاور الجدران" if row.get("basis") == "centreline" else "صافيًا")
        if count > 1 and family in _ASK_COUNTS and row.get("master") is not True:
            return "%s%s، مقاس كل منها %s" % (counted(count, family), where, size)
        return "%s %s%s%s" % (re.sub(r"^مقاس\s+", "", label) or "غرفة", size, where, "، لكل غرفة من %d" % count if count > 1 else "")
    if metric == "stated_room_count" and type(n) is int:
        if row.get("flat_scope") in ("front", "rear"):
            return label + " " + str(n)
        some = counted(n, family) if family in _ASK_COUNTS else "%s: %d" % (re.sub(r"^عدد\s+", "", label) or "العدد", n)
        return some + {"min": " على الأقل", "about": " تقريبًا"}.get(row.get("bound"), "") * bool(n) \
            + "، إحداها مهيأة لذوي الإعاقة" * (row.get("accessible_one") is True) + where
    if metric == "stated_dock_count" and type(n) is int:
        uses = dock_uses(row)
        return counted(n, "dock") + (" (%s)" % _dock_split(uses) if uses and n else "")
    if metric == "stated_parking_count" and type(n) is int:
        return counted(n, "stall")
    if metric == "stated_units_per_level" and type(n) is int:
        return counted(n, "unit") + " في كل دور"
    if metric == "stated_pool_size_m":
        return "مسبح " + said
    if metric == "stated_clear_height_m":
        return "ارتفاع صافٍ " + said
    if metric == "stated_space_present":
        return indefinite(label) or said
    if metric == ABSENT_METRIC:
        return "بلا " + indefinite(_ABSENT_LABEL.get(row.get("key")) or label)
    if metric == LEVEL_MAX_METRIC and type(n) is int:
        return level_max_kept(n)
    if metric == "stated_entrance_side":
        return "%s من %s" % (label or ENTRANCE_LABEL["main"], SIDE_NAME.get(n, said))
    return " ".join(x for x in (label, said) if x) or "ما ذكرته في وصفك"


BOUND_SHOWN = {"min": " على الأقل", "max": " على الأكثر", "about": " تقريبًا"}
_READ_COUNTS = {"stated_units_per_level": "unit", "stated_parking_count": "stall", "stated_dock_count": "dock"}
# What a row of the reading is called, from its own words; «موجود» is no number of things.
_READ_TEXT = {"stated_told": "{label}", "stated_unsupported": "{label}", "ensuite_bedroom_count": "{label}", ABSENT_METRIC: "بلا {label}",
              "stated_plot_m": "أرض {shown}", "level_count": "{shown}", "stated_street": "{shown}", "stated_room_count": "{shown}",
              **dict.fromkeys(_READ_COUNTS, "{shown}")}


def _understood_read(row):
    """understood() of a row that an AI's reading gave: «منها » for a part of another line, the thing with
    its bound, then where («في كل شقة»), when («محجوز لاحقًا») and on which side. ``shown`` ends with the
    bound already; where it is the bare number, _ASK_COUNTS words the kind."""
    metric, label, said = row.get("metric"), str(row.get("label") or ""), str(row.get("shown") or "")
    part = row.get("master") is True or row.get("wc") is True          # «غرفتا نوم رئيسيتان»: counted in ``shown``
    counts = _READ_COUNTS.get(metric) or (row.get("family") if metric == "stated_room_count" and not part else None)
    bound = BOUND_SHOWN.get(row.get("bound"), "")
    if counts in _ASK_COUNTS and said == str(row.get("expected")) + bound:
        text = counted(row["expected"], counts) + bound
    elif metric == "stated_space_present":
        text = label if said == "موجود" else said
    elif metric in _READ_TEXT:
        text = _READ_TEXT[metric].format(label=label, shown=said)
    elif metric == "stated_room_size_m":
        text = understood(dict(row, source_id=None, level=None, bound=None, family=None if part else row.get("family"))) + bound
        text = text.replace("صافيًا", "من الداخل")
    else:
        text = understood(dict(row, source_id=None))
    place = str(row.get("place") or "")
    if place:
        sized = metric in ("stated_room_size_m", "stated_room_area_m2") and not place.startswith("(")
        text += ("، " if sized else " ") + place
    text = "منها " * (row.get("part_of") is True) + text
    if row.get("when") in WHEN_SHOWN:
        text += " (%s)" % WHEN_SHOWN[row["when"]]
    if row.get("side") in SIDE_NAME and metric in ("stated_dock_count", "stated_space_present", "stated_room_count", ABSENT_METRIC, FEATURE_METRIC):
        text += " من " + SIDE_NAME[row["side"]]
    return text


def _told(row, drawn, tick=None, meant=None, **flags):
    """What _measure adds to a mismatch of ``row``: the pieces of its ``ask``."""
    return dict({"understood": meant or understood(row), "drawn": drawn, "tick": tick}, **flags)


def _instead(have, want):
    return "أقبل %s بدل %s" % (have, want) if have else "أقبل التصميم بلا " + want


def _smaller(size, wanted):
    return any(h < w - LENGTH_TOL - 1e-9 for h, w in zip(sorted(size), sorted(wanted)))


def flats_drawn(per, wanted):
    """(what the plan has, his tick) of the flats of each storey, ``wanted`` in each: one number when
    the storeys have the same, never «3، 3، 3»."""
    if len(set(per)) == 1:
        return "%d في كل دور" % per[0], _instead(per[0], wanted)
    return "من %d إلى %d في الدور" % (min(per), max(per)), "أقبل عدد الشقق كما في التصميم"


def stalls_told(wanted, found):
    """The pieces of the ``ask`` of a stall count that ``found`` (car_stalls) falls short of, the same
    for his row and for the site's own check."""
    if found["drawn"]:
        drawn = str(found["drawn"]) + ("، يصلح منها %d" % found["usable"] if found["usable"] < found["drawn"] else "")
    else:
        drawn = "مساحة وقوف لا تتسع لها" if found["undivided_m2"] else NONE_THERE
    return {"understood": counted(wanted, "stall"), "drawn": drawn,
            "tick": "أقبل المواقف كما في التصميم" if found["undivided_m2"] else _instead(found["usable"], wanted if found["usable"] else "مواقف سيارات")}


def _told_size(row, model, candidates, fits, count, basis):
    """A room size he wrote that its room does not keep: the nearest room alone, in the clear size he
    wrote in; the several rooms he gave one size to, from the smallest of those that stand for them."""
    if not candidates:
        return _told(row, "لا توجد غرفة" if named_room(row) else "لا " + _one_of(row), "أقبل التصميم بلا " + _one_of(row))
    want = row["sides"]
    far = lambda r: sum(abs(a - b) for a, b in zip(sorted(_size(r, model, basis)), sorted(want)))
    off = sorted((r for r in candidates if r not in fits), key=far)[:max(1, count - len(fits))]
    if not off:
        have = counted(len(fits), row["family"]) if row.get("family") in _ASK_COUNTS else _rooms_count(len(fits))
        return _told(row, have + " فقط بهذا المقاس", "أقبل العدد كما في التصميم")
    sizes = sorted({_like([round(v, 2) for v in _size(r, model, basis)], want) for r in off}, key=lambda p: p[0] * p[1])
    drawn = _pair(*sizes[0]) if len(sizes) == 1 else "من %s إلى %s" % (_pair(*sizes[0]), _pair(*sizes[-1]))
    if count > len(candidates):     # a room fewer is no matter of sizes: its number comes first
        have = counted(len(candidates), row["family"]) if row.get("family") in _ASK_COUNTS else _rooms_count(len(candidates))
        return _told(row, "%s فقط، %s" % (have, drawn), "أقبل %d بدل %d، والمقاسات كما في التصميم" % (len(candidates), count))
    return _told(row, drawn, _instead(drawn, _pair(*want)) if len(sizes) == 1 else "أقبل المقاسات كما في التصميم",
                 size=any(_smaller(p, want) for p in sizes))


# ── the check ────────────────────────────────────────────────────────────────
def _mismatch(row, message):
    return {"code": "REQUIREMENT_MISMATCH", "requirement_id": row.get("id"), "severity": "error",
            "message": message[:1000]}


def _note(row, message):
    code = {SHAPE_METRIC: SHAPE_CODE, FEATURE_METRIC: FEATURE_CODE}.get(row.get("metric"), "BRIEF_NOT_COMPARED")
    return {"code": code, "requirement_id": row.get("id"), "severity": "advisory", "message": message[:1000]}


def _quote(row):
    return "«" + str(row.get("label") or "طلبك") + "»"


def _rooms_count(n):
    return ar_count(n, "غرفة واحدة", "غرفتان", "غرف", "غرفة")


def _listing(rooms, model, basis, limit=3):
    """The rooms a size note names. Identical rooms (the same name and size, as on
    every storey of a repeated plan) are named once with their count: launch test
    L3-13 read one note that said the same master bedroom three times."""
    counts = {}
    for r in rooms:
        if basis == "centreline":
            text = "«%s» %s على المحاور" % (_name(r).strip()[:40], _pair(*_rect(r)[2:]))
        else:
            text = "«%s» %s صافيًا (%s على المحاور)" % (_name(r).strip()[:40], _pair(*clear_room_size(r, model)),
                                                      _pair(*_rect(r)[2:]))
        counts[text] = counts.get(text, 0) + 1
    return "، ".join(text if n == 1 else _rooms_count(n) + " " + text for text, n in list(counts.items())[:limit])


def shown(row, value):
    """The plain Arabic value of ``row`` set to ``value`` (an owner's decision in the review)."""
    metric = row.get("metric")
    if metric == "stated_room_size_m":     # one size, or the several sizes its rooms have
        pairs = value if value and isinstance(value[0], (list, tuple)) else [value]
        return " و".join(_pair(*p) for p in pairs) + " " + BASIS_AR[row.get("basis") if row.get("basis") in BASIS_AR else "clear"]
    if metric == "stated_room_area_m2":
        return _f(value) + " م²" + (" على محاور الجدران" if row.get("basis") == "centreline" else " صافية")
    if metric == "stated_setback_m":
        return _f(value) + " م على الأقل"
    if metric == "stated_space_present":
        return "موجود" if value else "لا أحتاجه"
    if metric == ABSENT_METRIC:
        return ABSENT_KEPT if value else ABSENT_SHOWN
    if metric == LEVEL_MAX_METRIC:
        return (level_max_shown(value, row.get("evidence")) if value == row.get("expected")
                else "%s — كما في التصميم" % storeys_said(value))
    if metric == "stated_entrance_side":
        return SIDE_NAME.get(value, str(value))
    return str(value)


def acceptable(row):
    """Whether the owner may take the design's value of this row. Of a list an AI read, also of a line that is compared
    only in part («4 غرف نوم في كل شقة») and of the stalls: what he corrected there holds, and he must have a way back."""
    return row.get("metric") in ACCEPTABLE or row.get("read_by") == READ_MARK and (
        isinstance(row.get("least"), dict) or row.get("metric") == "stated_parking_count")


def design_value(model, row, brief="", rows=()):
    """The design's own value for an ``acceptable`` row, or None when it has none: in words («3 في شقتين») for a line of
    his list that is compared only in part. ``rows``: every row of the version, so that a room another stated size
    names (the master bedroom) is not this row's as well."""
    if not acceptable(row):
        return None
    try:
        if row.get("read_by") == READ_MARK and (isinstance(row.get("least"), dict) or row.get("metric") == "stated_parking_count"):
            state, _, _, *told = _measured(model, row, set(), brief)
            if row["metric"] == "stated_parking_count":
                return _stalls(model)[1] if state == "mismatch" else None
            if state == "mismatch" and told and (row.get("metric") not in ACCEPTABLE or _lacking(model, row, brief)):
                return told[0]["drawn"]
            if row.get("metric") not in ACCEPTABLE:
                return None
        if row.get("metric") == "stated_room_size_m":
            # The one size its rooms have ([w, d]); where they differ (the flats of a floor),
            # each size they have ([[w, d], …], smallest first).
            import acs_room_dimensions as RD
            rooms = RD.rooms_of(model, row, rows)
            one = RD.built_size(model, row, rooms)
            if one is not None:
                return one
            several = RD.built_sizes(model, row, rooms)
            return several[0] if several and len(several) == 1 else several
        value = _measure(model, row, set(), brief)[2]
        if value is None and row["metric"] == "stated_units_per_level" and isinstance(row.get("least"), dict):
            told = _lacking(model, {**row, "told": True}, brief)       # storeys of different numbers: no one value, and his way back all the same
            return told[3]["drawn"] if told and told[0] == "mismatch" else None
        return value
    except (KeyError, TypeError, ValueError, IndexError):
        return None


def _mandatory_clearance(model, brief, row=None):
    local = isinstance(model.get("meta"), dict) and model["meta"].get("source") == "local-from-text"
    if row and read_by_ai([row]):
        return local or row.get("bound") == "min"
    mandatory = re.search(r"(?:الزامي|لا يقل عن|حد ادني|minimum|required).{0,16}(?:ارتفاع|clear height)"
                          r"|(?:ارتفاع|clear height)[^\n،,؛]{0,28}(?:الزامي|لا يقل عن|حد ادني|minimum|required)",
                          plain(brief or ""))
    return local or bool(mandatory)


_WC_VISITOR_NAME = re.compile(r"(?<!\w)(?:و?(?:ال|لل|ل)?(?:" + _VISITORS + r")|visitors?|guests?|customers?|public)(?!\w)")
_WC_STAFF_NAME = re.compile(r"(?<!\w)(?:و?(?:ال|لل|ل)?(?:" + _EMPLOYEES + r")|staff|employees?)(?!\w)")
_WC_DESIGNATION = re.compile(r"(?<!\w)(?:(?:ال)?" + _WC_ACCESS + r"|accessible)(?!\w)")
_WC_DENIAL = r"(?:ل?غير|ليست?|لا|بدون|مو|مب|مش|ما[ \t]*ه[وي])"
_WC_UNCONFIRMED = re.compile(r"[؟?]|(?<!\w)(?:" + _WC_DENIAL + r"|جزئي\S*|ربما|مقترح\S*|مستقبل\S*|لاحق\S*|"
                             r"not|non|inaccessible|partial(?:ly)?|proposed|future)(?!\w)")
_WC_EXCLUDES = re.compile(r"(?<!\w)" + _WC_DENIAL + r"[ \t]+(?:مخصصه?[ \t]+)?" + _WC_USER)


def _wc_description(room):
    """What a WC is expressly labelled for, never inferred from IDs, size or position.
    A conflicting label is no evidence for either count. A designation is not proof
    of an accessible route, clear door width or turning space."""
    name = plain(room["name"]) if isinstance(room.get("name"), str) else ""
    role = _role(room)
    visitors = role in ("public_toilet", "guest_wc", "guest_toilet") or bool(_WC_VISITOR_NAME.search(name))
    staff = role in ("staff", "toilet_staff", "staff_toilet") or bool(_WC_STAFF_NAME.search(name))
    if visitors == staff or _WC_EXCLUDES.search(name) or role in ("ensuite", "toilet_students"):
        return None, False
    designated = role in ("toilet_accessible", "accessible_toilet") or bool(_WC_DESIGNATION.search(name))
    return ("visitor_wc" if visitors else "staff_wc"), designated and not _WC_UNCONFIRMED.search(name)


def _measure_wc(model, row, level):
    expected, family, bound = row["expected"], row["family"], row.get("bound")
    assignments = [_wc_description(r) for _, r in _rooms(model, level) if in_family(r, "bathroom")]
    matching = [designated for audience, designated in assignments if audience == family]
    actual = len(matching)
    where = " في " + floor_name(level) if level is not None else ""
    text = "%s%s" % (_PLURAL[family], where)
    designated = row.get("accessible_one") is True
    if actual != expected and not (bound == "min" and actual > expected):
        want = "نحو %d" % expected if bound == "about" else "%d على الأقل" % expected if bound == "min" else str(expected)
        text += "، طلبتَ %s، والمحدد في التصميم %d." % (want, actual)
        if bound != "about":
            if designated and not any(matching):
                text += " لم تُحدَّد بينها دورة مياه مهيأة."
            told = _told(row, (str(actual) if actual else NONE_THERE) + "، وليس بينها واحدة مهيأة" * bool(designated and actual and not any(matching)),
                         _instead(actual, counted(expected, family) if not actual else expected))
            return "mismatch", text + " راجع العدد وتسمية كل دورة مياه حسب مستخدميها.", None if designated else actual, told
    else:
        text += " في التصميم %d." % actual
    if designated:
        if not any(matching):
            told = _told(row, "%d، وليس بينها واحدة مهيأة" % actual if actual else NONE_THERE, "أقبل التصميم بلا دورة مياه مهيأة")
            return "mismatch", text + " لم تُحدَّد بينها دورة مياه مهيأة. حدّدها في التصميم وراجع سهولة الوصول.", None, told
        return "note", text + " وُصفت إحداها بأنها مهيأة. التسمية لا تثبت المطابقة. راجع مسار الوصول وعرض الباب ومساحة الدوران مع مختص.", actual
    if bound == "about" and actual != expected:
        return "note", text + " راجع العدد مع المصمم.", actual
    return "ok", "", actual


def _measure_flat(model, row):
    """Check the requested apartment on every occupied level, not a grand
    total. A missing or ambiguous unit assignment is never a successful check."""
    meta = model.get("meta")
    apartment = meta.get("acs_apartment") if isinstance(meta, dict) else None
    edges = apartment.get("unit_edges") if isinstance(apartment, dict) else None
    street = apartment.get("street_edge") if isinstance(apartment, dict) else None
    opposite = {"N": "S", "S": "N", "E": "W", "W": "E"}
    rear = opposite.get(street) if isinstance(street, str) else None
    side = street if row["flat_scope"] == "front" else rear
    ids = [k for k, v in edges.items() if v == side and k] if isinstance(edges, dict) and rear else []
    levels = _levels_of(model)
    label, expected = row.get("label"), row.get("expected")
    if (len(ids) != 1 or len(edges) != 2 or opposite[side] not in edges.values()
            or not levels or row.get("family") not in ("bedroom", "majlis")):
        return "mismatch", "%s: تعذّر تحديد الشقة في التصميم. راجع توزيع الشقق." % label, None
    for i, _ in levels:
        flat = [r for _, r in _rooms(model, i) if r.get("unit_id") == ids[0]]
        n = sum(in_family(r, row["family"]) for r in flat)
        if not flat or n != expected:
            return "mismatch", "%s: طلبتَ %s، وفي %s %s." % (label, expected, floor_name(i), n if flat else "شقة غير محددة"), n
    return "ok", "", expected


def _measure(model, row, used, brief):
    """(state, message, design value): state is "ok", "mismatch" or "note"."""
    return _measured(model, row, used, brief)[:3]


def _single_bed_furniture(model, row, brief, level):
    """An explicit single-bed furniture request is not hospital capacity.
    A bedroom-specific request must be met within that room. Never add a
    child's bed or an unrelated unit's beds to an identified bedroom."""
    span = row.get("source_span")
    end = span.get("end") if isinstance(span, dict) else None
    if not isinstance(brief, str) or type(end) is not int or not 0 < end <= len(brief):
        return None
    if not re.match(r"\s+مفرد(?:ه|ا)?(?!\w)", plain(brief[end:end + 32])):
        return None
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    context = plain(brief[max(0, end - 220):end])
    rooms = [r for _, r in _rooms(model, level)]
    if (meta.get("type") in ("hospital", "healthcare") or re.search(r"مستشفي|تنويم|عنايه مركزه|مريض|مرضي", context)
            or any(_role(r) in FAMILIES["bed"][0] for r in rooms)):
        return None
    rooms = [r for r in rooms if in_family(r, "bedroom")]
    # Only select a named multi-bed room when that is the last bedroom
    # heading before the count. A missing or ambiguous target stays open.
    titles = list(re.finditer(r"غرفه\s+(?:(?:ال)?نوم\s+)?(?:متعدده\s+(?:ال)?اسره|عائليه|رئيسيه|نوم)", context))
    multi = bool(titles and "متعدده" in titles[-1][0])
    if multi:
        rooms = [r for r in rooms if re.search(r"متعدده\s+(?:ال)?اسره", plain(_name(r)))]
    if len(rooms) != 1:
        message = "حدّد غرفة النوم المقصودة لمراجعة عدد الأسرّة المفردة فيها."
        return "mismatch", message, None, _told(row, "لم تتحدد غرفة واحدة للقياس")
    from acs_designer_draw import room_item_boxes
    room, expected = rooms[0], row.get("expected")
    rx, rz, rw, rd = _rect(room)
    beds = set()
    for key in ("objects", "furniture"):
        for obj, (x, z, w, d) in room_item_boxes(meta, room, key):
            if (obj.get("kind") == "bed_single" and min(w, d) > 0 and x >= rx - .001 and z >= rz - .001
                    and x + w <= rx + rw + .001 and z + d <= rz + rd + .001):
                beds.add(tuple(round(a, 4) for a in (x, z, w, d)))
    n = len(beds)
    if n == expected or (row.get("bound") == "min" and n > expected):
        return "ok", "", n
    msg = "الأسرّة المفردة في «%s». المطلوب %s والمرسوم %d." % (_name(room)[:90], expected, n)
    return "mismatch", msg, n, _told(row, str(n), meant="عدد الأسرّة المفردة %s" % expected)


# A combined function is not a second room. Recognise only a drawn, furnished
# shared use that the owner actually described, never infer one from a room's title.
_SHARED_USES = (
    (("lobby", "entrance", "reception"), r"(?:ال)?بهو (?:ال)?استقبال مع (?:ال)?انتظار",
     ({"chair", "sofa", "bench", "seat"},)),
    (("pantry", "break_room", "rest_room", "staff_room", "kitchen"),
     r"(?:ال)?استراحه (?:ال)?موظفين مع (?:ال)?مطبخ تحضيري",
     ({"table"}, {"chair", "sofa", "bench", "seat"}, {"counter"}, {"sink"})),
)


def shared_use(room, model):
    """A plain name with «مع» is evidence only for explicitly supported, furnished
    combinations. Uses have their own furniture, not merely text in a label."""
    if not _rect(room):
        return None
    from acs_designer_draw import room_item_boxes
    name = " ".join(plain(_name(room)).split())
    for roles, pattern, requirements in _SHARED_USES:
        if _role(room) not in roles or not re.fullmatch(pattern, name):
            continue
        rx, rz, rw, rd = _rect(room)
        kinds = {item.get("kind") for key in ("objects", "furniture")
                 for item, (x, z, w, d) in room_item_boxes(model.get("meta") or {}, room, key)
                 if isinstance(item.get("kind"), str) and min(w, d) > 0
                 and x >= rx - .001 and z >= rz - .001 and x + w <= rx + rw + .001 and z + d <= rz + rd + .001}
        if all(kinds & group for group in requirements):
            return name
    return None


def _shared_count(model, row, brief, room):
    """Satisfy only a one-of-kind request that is a fragment of the same explicitly
    combined staff room and pantry. Distinct kitchens/rest rooms stay distinct."""
    family, evidence = row.get("family"), row.get("evidence")
    if family not in ("kitchen", "rest_room") or row.get("expected") != 1 or not isinstance(evidence, str):
        return False
    combined = shared_use(room, model)
    if not combined or "تحضيري" not in combined:
        return False
    words = " ".join(plain(evidence).split()).removeprefix("و")
    phrase = combined.split(" مع ")[family == "kitchen"]
    if words != phrase:         # no count, distinctness or other qualifier is swallowed
        return False
    low = " ".join(plain(brief).split())
    # If the same words are separately requested elsewhere the room cannot
    # meet both counts; leave the ambiguity in the review.
    return low.count(combined) == 1 and low.count(phrase) == 1


def _of_kind(rooms, row):
    """Which of ``rooms`` the count ``row`` counts."""
    if row.get("family") in FAMILIES:
        # «مطبخ رئيسي ومطبخ خارجي»: the outdoor kitchen drawn as one is one of them (_named_kitchens).
        kin = [row["family"]] + [f for f in row.get("also") or () if isinstance(f, str) and f in FAMILIES]
        return [r for r in rooms if any(in_family(r, f) for f in kin)]
    if isinstance(row.get("roles"), list):       # a thing he refuses, by the role a plan gives it (acs_facts.json drawn_as)
        return [r for r in rooms if _role(r) in row["roles"]]
    words = row.get("words") if isinstance(row.get("words"), list) else []
    return [r for r in rooms if words and _token_match(words, _tokens(_name(r)))]


def _homes(model, rooms_of):
    """{a dwelling the plan marks: its rooms}, the owner's own beside his flats left out. An id on two storeys is one home
    over both, unless each storey has a kitchen of its own: plans tell flats apart on each storey alone."""
    from acs_villa_program import owner_unit
    owner, drawn = owner_unit(model), {}
    for i, rooms in rooms_of:
        for room in rooms:
            if isinstance(room.get("unit_id"), str) and room["unit_id"] and room["unit_id"] != owner:
                drawn.setdefault(room["unit_id"], {}).setdefault(i, []).append(room)
    homes = {}
    for unit, storeys in drawn.items():
        apart = all(any(in_family(r, "kitchen") for r in rooms) for rooms in storeys.values())
        for i, rooms in storeys.items():
            homes.setdefault((unit, i if apart else None), []).extend(rooms)
    return homes


def _places(model, want):
    """[(its name, its rooms, its homes)] of the places ``want`` is said of: every storey, or each above the ground one, every
    flat, the basement, the annex, one storey, or the whole building. None when the plan marks no such place."""
    scope, level = want.get("scope"), want.get("level")
    levels = [(i, t, [r for r in model["floors"][t].get("rooms") or [] if isinstance(r, dict) and _rect(r)]) for i, t in _levels_of(model)]
    at = lambda found: [(floor_name(i), rooms, len(_homes(model, [(i, rooms)]))) for i, _, rooms in found] or None
    annex, half = ({lv["template"] for lv in ruled_storeys(model, [key])} for key in ("annex", "mezzanine"))
    if type(level) is int or scope == "basement":
        return at([x for x in levels if (x[0] < 0 if level is None else x[0] == level)])
    if scope == "annex":
        return at([x for x in levels if x[1] in annex])
    if scope == "above":                                   # all that stands over the ground storey, counted together
        up = [(i, rooms) for i, t, rooms in levels if i > 0 and t not in annex | half]
        return [("الأدوار فوق الأرضي", [r for _, rooms in up for r in rooms], len(_homes(model, up)))] if up else None
    if scope in ("floor", "upper"):
        found = [x for x in levels if x[1] not in annex | half and x[0] >= (scope == "upper") and x[0] not in want.get("except", ())]
        flats = [x for x in found if any(r.get("unit_id") for r in x[2])]      # a storey of shops or of parking holds no flats
        return at(flats if want["metric"] == "stated_units_per_level" else found)
    homes = _homes(model, [(i, rooms) for i, _, rooms in levels])
    if scope == "flat":
        return [("شقة", rooms, 1) for rooms in homes.values()] or None
    return [("", [r for _, _, rooms in levels for r in rooms], len(homes))]


def in_flats(n):
    """«شقة واحدة»، «شقتين»، «3 شقق», as they stand after «في»."""
    return counted(n, "unit").replace("شقتان", "شقتين")


def _lacking(model, row, brief):
    """What the plan lacks of a line of his list that no measure holds in full (acs_facts._as_measured), as _measured's four;
    None when nothing is known to be missing. ``least`` says what is sure of it: a number in every storey or flat he names
    is counted in each of them, and of anything else the whole building holds that much at the least."""
    want = row["least"]
    metric, n, tick = want["metric"], want["expected"], "أقبل التصميم كما هو"
    if metric == "level_count":
        have = len(storeys_drawn(model))
        if have == n or have > n and want.get("bound") == "min":
            return None
        drawn, tick = storeys_said(have), storeys_tick(have, n)
    elif metric == "stated_room_size_m" and want.get("family") not in FAMILIES:     # «صالة تخزين 60 × 40»: some room is that large
        sizes = [_size(r, model, want.get("basis")) for _, r in _rooms(model)]
        if not sizes or not all(_smaller(size, want["sides"]) for size in sizes):
            return None
        drawn = "أكبر فراغ " + _pair(*(round(v, 2) for v in max(sizes, key=lambda p: p[0] * p[1])))
    elif want.get("key") in STOREY_KEYS:
        if ruled_storeys(model, [want["key"]]):
            return None
        drawn, tick = NONE_THERE, "أقبل التصميم بلا " + _ABSENT_LABEL[want["key"]]
    elif metric == "stated_units_per_level" and row.get("told") is not True:       # «شقة في كل دور»: each storey is counted below, and here one home that fills two
        there = _places(model, want) or []
        whole = _places(model, {"metric": metric})[0][2] + any(not homes for _, _, homes in there)      # and the owner's own
        if whole >= n * max(1, len(there)) or any((homes or 1) != n for _, _, homes in there):
            return None
        drawn = "%d في المبنى كله" % whole if whole else NONE_THERE
    elif metric in ("stated_units_per_level", "stated_room_count"):
        there = _places(model, want)
        enough = there is None or want.get("bound") == "min"
        found = [(name, max(homes * (metric == "stated_units_per_level"), len(_of_kind(rooms, want))))      # «3 استوديوهات»: homes, or named so
                 for name, rooms, homes in there or _places(model, {"metric": metric})]
        off = [(name, have) for name, have in found if have != n and not (enough and have > n)]
        if metric == "stated_units_per_level" and off == [("", n + 1)]:
            from acs_residential_access import VILLA_WITH_UNITS, dwelling_kind
            off = off * (dwelling_kind(model, brief) != VILLA_WITH_UNITS)          # the owner's own home beside them
        if not off:
            return ("ok", "", None) if there and ("scope" in want or "level" in want or n == 0) else None
        counts = [(have, name) for name, have in off]
        if n == 0:                                     # «بلا شرفة»: the rooms it draws all the same
            where = in_flats(len(off)) if want.get("scope") == "flat" and there else "، ".join(name for name, _ in off)
            counts = [("%d منها" % sum(have for _, have in off), where)]
        elif want.get("scope") == "flat" and there:
            counts = [(have, in_flats(k)) for have, k in sorted(Counter(have for have, _ in counts).items())]
        others = " مع الرئيسية" * (_of_masters(row) is False and n > 0)
        drawn = "، ".join("%s%s" % (have or NONE_THERE, others * bool(have) + (" في " + name if name else "")) for have, name in counts)
        drawn = drawn if any(have for _, have in found) else NONE_THERE
    else:
        state, _, _, *told = _measured(model, {**row, **want, "told": None, "least": None}, set(), brief)
        if state != "mismatch" or metric == "stated_dock_count" and _docks_of(model) > n:
            return None
        drawn, tick = told[0]["drawn"], told[0]["tick"]
        drawn = NONE_THERE if drawn.startswith("لا ") else drawn
    said = "ولم نجد ذلك في التصميم" if drawn == NONE_THERE else "وفي التصميم " + drawn
    meant = row["label"] if row.get("told") is True else understood(row)
    return "mismatch", "طلبتَ «%s»، %s." % (meant, said), None, _told(row, drawn, tick, meant=meant)


NOT_DRAWN = "ذكرتَ في وصفك «%s»، ولا يوجد في التصميم فراغ أو عنصر بهذا الاسم."


def _unnumbered(row):
    """Whether the AI read a thing he gave no number of («محلات»): he is never told that he asked for one of it."""
    return row.get("read_by") == READ_MARK and row.get("bound") == "min" and row.get("expected") == 1 and not re.search(r"\d", str(row.get("shown")))


def _measured(model, row, used, brief):
    """``_measure``'s three, and for a mismatch or a height that can not be measured a fourth: the pieces
    of its ``ask`` (_told)."""
    metric, expected = row.get("metric"), row.get("expected")
    level = row.get("level") if type(row.get("level")) is int else None
    if metric == NONE_STATED:
        return "ok", "", None
    taken = row.get("taken")
    missed = _lacking(model, {**row, "told": True} if isinstance(taken, str) else row, brief) if isinstance(row.get("least"), dict) else None
    if isinstance(taken, str) and (missed is None or missed[0] == "mismatch" and missed[3]["drawn"] == taken):
        return "ok", "", None          # he took what the design had of it (acs_workspace_service._owner_decision), and it still has that
    if missed is not None and isinstance(taken, str) and missed[0] == "mismatch":
        drawn, meant = missed[3]["drawn"], "%s (وقبلتَ في المراجعة: %s)" % (row["label"], taken)
        return "mismatch", "طلبتَ «%s» وقبلتَ في المراجعة «%s»، وفي التصميم الآن %s." % (row["label"], taken, drawn), None, _told(row, drawn, "أقبل التصميم كما هو", meant=meant)
    if missed is not None:
        return missed
    if row.get("told") is True and row.get("open") is True:       # a question he left open, and nothing to compare
        return "note", "كتبتَ «%s»، ولم يتضح لنا المقصود، ولم يؤكَّد قبل التصميم؛ راجعه في المخطط بنفسك. هذه ملاحظة لا تمنع الاعتماد." % (
            _cut_words(row.get("evidence"))), None
    if row.get("told") is True:       # a line of his list that no measure holds yet (acs_facts.start_rows)
        return "note", "طلبتَ «%s». لا يقيس ACS هذا البند في المخطط بعد؛ راجعه بنفسك. هذه ملاحظة لا تمنع الاعتماد." % row.get("label"), None
    if metric == SHAPE_METRIC and shape_drawn_of(row):
        # Stage 4: a curved or angled wall, a cut corner or a bay window is drawn on an
        # outside wall of its room (acs_shape_apply); said when it is not, or in part.
        note = drawn_note(row, shape_placed(model, row, brief))
        return ("ok", "", None) if note is None else ("note", note, None)
    if metric == SHAPE_METRIC:        # a shape ACS draws straight: an oval, a polygon, a roof
        return "note", shape_note(row), None
    if metric == FEATURE_METRIC:      # an element ACS does not draw yet: said, never blocking
        return "note", feature_note(row), None
    if metric == "stated_plot_m":
        site = model.get("site") if isinstance(model.get("site"), dict) else {}
        if not (_num(site.get("w")) and _num(site.get("d"))):
            return "note", "أبعاد الأرض غير محددة في التصميم لتُقارن بما طلبته (%s)." % row.get("shown"), None
        if _pair_match((site["w"], site["d"]), row["sides"]):
            return "ok", "", None
        have, want = _pair(site["w"], site["d"]), _pair(*row["sides"])
        near = _pair(*_like((site["w"], site["d"]), row["sides"]))
        return "mismatch", "أبعاد الأرض: طلبتَ %s، وفي التصميم %s." % (want, have), None, _told(
            row, near, "أقبل أرضًا %s بدل %s" % (near, want))
    if metric == LAND_AREA:
        site = model.get("site") if isinstance(model.get("site"), dict) else {}
        if not (_num(site.get("w")) and _num(site.get("d"))):
            return "note", "مساحة الأرض غير محددة في التصميم لتُقارن بما طلبته (%s)." % row.get("shown"), None
        area = round2(site["w"] * site["d"])
        state = land_accepts({"value": expected, "max": row.get("max"), "bound": row.get("bound")}, area)
        if state == "ok":
            return "ok", "", area
        asked = "أن " * (row.get("bound") in ("max", "min")) + str(row.get("shown"))
        said = "مساحة الأرض: طلبتَ %s، وفي التصميم %s م² (%s)." % (asked, _f(area), _pair(site["w"], site["d"]))
        if row.get("bound") == "about" and (state == "under" or row.get("max") is None):
            return "note", said + " القيمة في وصفك تقريبية؛ راجعها قبل الاعتماد.", area
        return "mismatch", said, area, _told(row, _f(round(area, 1)) + " م²", "أقبل أرضًا مساحتها %s م²" % _f(round(area, 1)))
    if metric == "stated_room_size_m":
        family, master = row.get("family"), row.get("master") is True
        named = named_room(row)
        if family not in FAMILIES and named is None:
            return "note", "تعذّر على ACS قراءة نوع الغرفة في %s." % _quote(row), None
        candidates = [r for t, r in _rooms(model, level) if (t, r.get("id")) not in used
                      and (r.get("id") == named if named is not None else in_family(r, family, master))]
        if family == "bedroom" and not master:
            others = [r for r in candidates if not in_family(r, "bedroom", True)]
            candidates = others + [r for r in candidates if r not in others]
        basis = row.get("basis") if row.get("basis") in BASIS_AR else "clear"
        fits = [r for r in candidates if keeps(_size(r, model, basis), row)]
        count = row.get("count") if type(row.get("count")) is int and row["count"] > 0 else 1
        if len(fits) >= count:
            for room in fits[:count]:
                used.add(next((t, room.get("id")) for t, r in _rooms(model, level) if r is room))
            return "ok", "", None
        where = " في " + floor_name(level) if level is not None else ""
        want = row.get("shown") or _pair(*row["sides"])
        if not candidates:
            text = "%s: طلبتَ %s، ولا توجد في التصميم%s غرفة من هذا النوع." % (row.get("label"), want, where)
            # In a building nobody lives in («صالة التخزين») the word is not this room.
            return ("mismatch" if _lived_in(model) else "note"), text, None, _told_size(row, model, [], fits, count, basis)
        return "mismatch", "%s: طلبتَ %s%s، وفي التصميم %s." % (
            row.get("label"), want, where,
            _listing([r for r in candidates if r not in fits] or candidates, model, basis)), None, _told_size(
                row, model, candidates, fits, count, basis)
    if metric == "stated_room_count":
        if row.get("flat_scope") in ("front", "rear"):
            return _measure_flat(model, row)
        if row.get("family") == "bed":
            furniture = _single_bed_furniture(model, row, brief, level)
            if furniture is not None:
                return furniture
        if row.get("family") in _WC_FAMILIES:
            return _measure_wc(model, row, level)
        if row.get("family") in FAMILIES:
            strong = True
        else:
            strong = False
        candidates = [r for _, r in _rooms(model, level)]
        rooms = _of_kind(candidates, row)
        if not rooms:
            rooms = [r for r in candidates if _shared_count(model, row, brief, r)]
        where = " في " + floor_name(level) if level is not None else ""
        # FV-1: a count said as a minimum, or whose words leave the total open, is kept by
        # more rooms; an approximate one is noted, never blocking (_totals).
        bound = row.get("bound") if row.get("bound") in ("min", "about") else None
        want = row.get("shown") if bound and row.get("shown") else expected
        if len(rooms) == expected or (bound == "min" and len(rooms) > expected):
            return "ok", "", len(rooms)
        some = _ASK_COUNTS[row["family"]][2] if row.get("family") in _ASK_COUNTS else re.sub(r"^عدد\s+(?:ال)?", "", str(row.get("label") or "هذه الغرف"))
        # «في كل دور 5 مكاتب» read as 5 in all, 15 drawn: he sees what was misread only when it is said.
        whole = understood(row) + " في المبنى كله" if level is None and type(expected) is int and 0 < expected < len(rooms) else None
        told = _told(row, str(len(rooms)) if rooms else NONE_THERE,
                     "وجود %s يناسبني" % some if not expected else _instead(len(rooms), expected if rooms else some), meant=whole)
        if row.get("family") in _EVERY_PATH_FAMILIES and type(expected) is int and bound != "about" \
                and len(rooms) < expected:
            # G-04 (2026-12-10): a count a school, hotel, hospital or mall states is said as
            # drawn out of asked, and what is missing is named: «المرسوم 12 من 14؛ ينقص 2».
            if _unnumbered(row):
                return "mismatch", NOT_DRAWN % understood(row), 0, told
            return "mismatch", COUNT_SHORT % (row.get("label"), want, where, len(rooms), expected, expected - len(rooms)) \
                + (BEDS_COUNTED if row["family"] in _BED_FAMILIES else ""), len(rooms), told
        # A pattern's word may be another room in a building nobody lives in; what an AI read is that room.
        if not rooms and not (strong and (_lived_in(model) or row.get("read_by") == READ_MARK)):
            return "note", "%s: طلبتَ %s%s، ولم يجد ACS في التصميم فراغات بهذا الاسم ليعدّها؛ راجعها بنفسك." % (
                row.get("label"), want, where), None
        if bound == "about":
            return "note", "%s: طلبتَ %s%s، وفي التصميم %d؛ راجعها بنفسك." % (row.get("label"), want, where, len(rooms)), len(rooms)
        return "mismatch", "%s: طلبتَ %s%s، وفي التصميم %d." % (row.get("label"), want, where, len(rooms)), len(rooms), told
    if metric == "stated_room_area_m2":
        words = row.get("words") if isinstance(row.get("words"), list) else []
        rooms = [r for _, r in _rooms(model, level) if words and _token_match(words, _tokens(_name(r)))]
        if not rooms:
            return "note", "%s: طلبتَ %s، ولم يجد ACS في التصميم فراغًا بهذا الاسم ليقارن مساحته؛ راجعه بنفسك." % (
                row.get("label"), row.get("shown")), None
        basis = row.get("basis") if row.get("basis") in BASIS_AR else "clear"
        area = {id(r): math.prod(_size(r, model, basis)) for r in rooms}
        best = min(rooms, key=lambda r: abs(area[id(r)] - expected))
        total = sum(area.values())
        value = area[id(best)]
        if abs(value - expected) <= AREA_TOL * expected + 1e-9 or abs(total - expected) <= AREA_TOL * expected + 1e-9:
            return "ok", "", round(value, 2)
        diff = (value - expected) / expected * 100
        return "mismatch", "%s: طلبتَ %s، وفي التصميم «%s» %s م²%s (%s بـ%s٪، والسماح %s٪)." % (
            row.get("label"), row.get("shown"), _name(best).strip()[:60], _f(value),
            " صافية" if basis == "clear" else " على المحاور",
            "أكبر" if diff > 0 else "أقل", _f(abs(diff)), _f(AREA_TOL * 100)), round(value, 2), _told(
                row, _f(round(value, 1)) + " م²", _instead(_f(round(value, 1)) + " م²", _f(expected) + " م²"),
                "مساحة «%s» %s" % (_name(best).strip()[:40], row.get("shown")), size=diff < 0)
    if metric == "stated_setback_m":
        open_ = setbacks(model)
        if open_ is None:
            return "note", "%s: لم يجد ACS في التصميم أرضًا ومبنى يقيس بينهما." % row.get("label"), None
        sides = setback_sides(row, model, brief)
        if sides is None:
            return "note", "%s: جهة الشارع غير محددة في الوصف ولا في التصميم، فلم يُقَس." % row.get("label"), None
        short = [(s, open_[s]) for s in sides if open_[s] + LENGTH_TOL < expected]
        least = min(open_[s] for s in sides)
        if not short:
            return "ok", "", round(least, 2)
        names = {"N": "الشمال", "S": "الجنوب", "E": "الشرق", "W": "الغرب"}
        return "mismatch", "%s: طلبتَ %s، وفي التصميم %s." % (
            row.get("label"), row.get("shown"), "، ".join("%s م من %s" % (_f(v), names[s]) for s, v in short)), round(least, 2), _told(
                row, "، ".join("%s م من %s" % (v, " و".join(names[s] for s, w in short if _f(w) == v))
                               for v in dict.fromkeys(_f(v) for _, v in short)),
                "أقبل ارتدادًا %s م بدل %s م" % (_f(min(v for _, v in short)), _f(expected)))
    if metric == "stated_parking_count":
        found = car_stalls(model)
        state, words = stalls_against(expected, found)
        if state == "short" and _unnumbered(row):
            words = NOT_DRAWN % understood(row)
        return {"ok": "ok", "short": "mismatch", "undrawn": "note"}[state], words, None, stalls_told(expected, found)
    if metric == "stated_pool_size_m":
        pools = _pools(model)
        if not pools:
            return "mismatch", "المسبح: طلبتَ %s، ولا يوجد مسبح في التصميم." % row.get("shown"), None, _told(
                row, "لا مسبح", "أقبل التصميم بلا مسبح")
        if any(_pair_match(p[2:], row["sides"]) for p in pools):
            return "ok", "", None
        near = min((p[2:] for p in pools), key=lambda p: sum(abs(a - b) for a, b in zip(sorted(p), sorted(row["sides"]))))
        return "mismatch", "المسبح: طلبتَ %s، وفي التصميم %s." % (
            row.get("shown"), "، ".join(_pair(*p[2:]) for p in pools[:3])), None, _told(
                row, _pair(*_like(near, row["sides"])), "أقبل مسبحًا %s بدل %s" % (_pair(*_like(near, row["sides"])), _pair(*row["sides"])),
                size=_smaller(near, row["sides"]))
    if metric == "stated_dock_count":
        found, uses = _docks_of(model), dock_uses(row)
        if uses and sum(uses.values()) != expected:
            # «4 أرصفة: رصيف للاستلام ورصيفين للشحن»: his own words disagree; told, not blocking.
            return "note", ("أرصفة التحميل: عددها في وصفك %s، ومجموع ما ذكرته لكل استخدام %d (%s)، وفي التصميم %d. "
                            "حدّد العدد الذي تريده؛ هذه ملاحظة لا تمنع الاعتماد." % (
                                expected, sum(uses.values()), _dock_split(uses), found)), found
        if found != expected:
            site = model.get("site")
            if not found and isinstance(site, dict) and any(
                    isinstance(item, dict) and item.get("kind") == "dock" and _rect(item)
                    for item in site.get("features") or []):
                return "mismatch", ("أرصفة التحميل: طلبتَ %s. يظهر رصيف في مخطط الموقع، لكن لا يوجد "
                                    "باب تحميل مسجّل له في المبنى. اربط الرصيف بباب التحميل." %
                                    (dock_shown(expected, uses) if uses else expected)), found, _told(
                                        row, "رصيف على الأرض بلا باب تحميل في المبنى", "أقبل التصميم بلا باب تحميل")
            return "mismatch", "أرصفة التحميل: طلبتَ %s، وفي التصميم %d." % (
                dock_shown(expected, uses) if uses else expected, found), found, _told(
                    row, str(found) if found else NONE_THERE,
                    "وجود أرصفة التحميل يناسبني" if not expected else _instead(found, expected if found else "أرصفة تحميل"))
        built = docks_by_use(model) if uses else None
        wrong = [(use, n, built[use]) for use, n in uses.items() if built is not None and built[use] != n]
        if wrong:
            return "mismatch", " ".join("%s: طلبتَ %d، وفي التصميم %d." % (_DOCK_USE_NAME[use], n, have)
                                        for use, n, have in wrong), found, _told(
                                            row, _dock_split({use: built[use] for use in uses}), "أقبل توزيع الأرصفة كما في التصميم")
        return "ok", "", found
    if metric == "stated_clear_height_m":
        # An unrelated tall office cannot raise the hall's upper bound.
        rooms, hall, lower = [room for _, room in _rooms(model)], "", ""
        shell = [r["wall_h"] for r in rooms if r.get("id") == "envelope" and _num(r.get("wall_h"))]
        if re.search(r"للتخزين|for\s+storage", plain(row.get("evidence"))):
            from warehouse_planning import space_name, storage_spaces, storage_wall_heights
            shell = storage_wall_heights(model, rooms)
            goods, others = storage_spaces(model, rooms)
            hall = next((space_name(r) for h, r in goods if h == min(shell)), "") if shell else ""
            lower = "، ".join(sorted({"%s %s م" % (space_name(r).strip() or "مخزن آخر", _f(h)) for h, r in others
                                      if h + LENGTH_TOL < expected})[:5])
        walls = [r.get("wall_h") for r in rooms if _num(r.get("wall_h"))] + \
                ([model["wall_h"]] if _num(model.get("wall_h")) else [])
        if not walls:
            return "note", "الارتفاع الصافي المطلوب %s غير محدد في التصميم؛ تحقّق منه." % row.get("shown"), None, _told(
                row, "الارتفاع غير محدد", "أقبل التصميم قبل التأكد من الارتفاع الصافي")
        top = min(shell) if shell else max(walls)
        if top + LENGTH_TOL < expected:
            label = "ارتفاع جدار" + (hall or " المستودع") if shell else "ارتفاع أعلى جدار في التصميم"
            return "mismatch", "طلبت ارتفاعًا صافيًا %s. %s %s م فقط." % (row.get("shown"), label, _f(top)), None, _told(
                row, "ارتفاع الجدار %s م" % _f(top), "أقبل ارتفاع %s م بدل %s م" % (_f(top), _f(expected)))
        lower = " ومخازن أخرى في المخطط أخفض من المطلوب: %s." % lower if lower else ""
        if not _mandatory_clearance(model, brief, row):
            return "note", ("الارتفاع الصافي المطلوب %s: ارتفاع الجدار في التصميم %s م، وعمق الإنشاء تحت السقف غير محدد، "
                            "فلم يُتحقق من الصافي؛ أكّده مع المصمم الإنشائي.%s" % (row.get("shown"), _f(top), lower)), None
        return "note", ("تعذّر التحقق من الارتفاع الصافي المطلوب %s. ارتفاع الجدار %s م. يلزم قياس الخلوص من "
                        "الأرضية إلى أدنى عائق إنشائي أو خدمي قبل الاعتماد.%s" % (row.get("shown"), _f(top), lower)), None, _told(
                            row, "ارتفاع الجدار %s م، والصافي تحت السقف غير معروف" % _f(top), "أقبل التصميم قبل التأكد من الارتفاع الصافي")
    if metric == "stated_units_per_level":
        per = []
        for i, template in _levels_of(model):
            units = {r.get("unit_id") for _, r in _rooms(model, i) if isinstance(r.get("unit_id"), str) and r["unit_id"]}
            if units:
                per.append(len(units))
        if not per:
            return "note", "الشقق في كل دور: طلبتَ %s، والتصميم لا يميّز الشقق في غرفه ليعدّها؛ راجعها بنفسك." % expected, None
        if all(n == expected for n in per):
            return "ok", "", per[0]
        from acs_residential_access import _typed_house, one_house_drawn
        return "mismatch", "الشقق في كل دور: طلبتَ %s، وفي التصميم %s." % (
            expected, "، ".join(str(n) for n in per)), (per[0] if len(set(per)) == 1 else None), (
                # A plan typed as one house whose rooms are marked as several homes holds: which entrance is
                # whose is not checked there. One house drawn as one home has its own entrance checked
                # whatever his words name (acs_residential_access.issues), so flats read in them are asked about.
                HOLDS if _typed_house(model) and not one_house_drawn(model) else _told(row, *flats_drawn(per, expected)))
    if metric == "stated_space_present":
        key = row.get("key")
        if key == "majlis" or key in _MAJLIS_NAMED:          # «مجلس رجال»، «مجلس نساء»: a majlis named for them
            majlis = [r for _, r in _rooms(model) if in_family(r, "majlis")]
            if expected == 0 or (majlis if key == "majlis" else any(re.search(_MAJLIS_NAMED[key]["design"], plain(_name(r))) for r in majlis)):
                return "ok", "", 1
            if majlis:
                n = len(majlis)
                said = "مجلس واحد" if n == 1 else "مجلسان" if n == 2 else ("%d مجالس" if n <= 10 else "%d مجلسًا") % n
                return "note", "%s: في التصميم %s، ولم يُسمَّ أيٌّ منها «%s»؛ راجعه بنفسك." % (
                    row.get("label"), said, row.get("label")), None
            return "mismatch", "ذكرتَ في وصفك «%s»، ولا يوجد في التصميم مجلس." % row.get("label"), 0, _told(
                row, "لا مجلس", "أقبل التصميم بلا مجلس")
        if key not in _PRESENT:
            return "note", "تعذّر على ACS قراءة %s." % _quote(row), None
        here = _present(model, key)
        if expected == 0 or here:
            return "ok", "", 1 if here else 0
        if key == LIFT_SHAFT_KEY:
            return "mismatch", "ذكرتَ في وصفك «%s»، ولا يوجد في التصميم بئر مصعد محجوز له." % str(row.get("evidence") or "").strip()[:80], 0, _told(
                row, "لا بئر مصعد", "أقبل التصميم بلا بئر مصعد", "بئر مصعد محجوز")
        if row.get("when") in WHEN_SHOWN:     # said for later or as optional: kept, told, not blocking
            return "note", "«%s» %s كما في وصفك، ولم يُرسم في هذا التصميم؛ هذه ملاحظة لا تمنع الاعتماد." % (
                row.get("label"), WHEN_SHOWN[row["when"]]), 0
        thing = indefinite(row.get("label") or "هذا العنصر")
        return "mismatch", NOT_DRAWN % row.get("label"), 0, _told(
            row, "لا " + thing, "أقبل التصميم بلا " + thing)
    if metric == ABSENT_METRIC:
        key = row.get("key")
        if key not in _ABSENT_KIND:
            return "note", "تعذّر على ACS قراءة %s." % _quote(row), None
        found = absent_found(model, key, level)
        if type(expected) in (int, float) and expected >= 1:     # the owner took the design's value
            return "ok", "", 1 if found else 0
        if found is None:
            return "ok", "", 0
        label = _ABSENT_LABEL[key]
        # «غرفة الخادمة («غرفة خادمة»)» is one name said twice: the room's own is enough.
        named = re.fullmatch(re.escape(label) + r" \(«(.+)»\)", found)
        told = _told(row, named[1] if named else indefinite(found) if found == label else found, "وجود %s يناسبني" % definite(label), own=True, held_out=True)
        if row.get("source_id") == CHAT_SOURCE:
            return "mismatch", "طلبتَ في تعديلك ألّا يكون في التصميم %s، وفيه %s." % (
                _ABSENT_LABEL[key], found), 1, told
        if row.get("read_by") == READ_MARK and row.get("source_id") != READ_MARK:      # pressed on his list, or a box
            return "mismatch", "طلبتَ «%s»، وفي التصميم %s." % (understood(row), found), 1, told
        return "mismatch", "كتبتَ في وصفك «%s»، وفي التصميم %s." % (
            " ".join(str(row.get("evidence") or row.get("label") or "").split())[:80], found), 1, told
    if metric == LEVEL_MAX_METRIC:
        if row.get("lifted") or row.get("conflict"):
            return "note", cap_note(row), None
        drawn = storeys_drawn(model)
        if type(expected) is not int or expected < 1:
            return "note", "تعذّر على ACS قراءة %s." % _quote(row), None
        if len(drawn) <= expected:
            return "ok", "", len(drawn)
        # FB-04 round 5 (decision 5): a cap he stated in an edit is said as his edit's own words.
        first = ("طلبتَ في تعديلك «%s»" % _cut_words(row.get("said") or _his_edit_words(row))
                 if row.get("source_id") == CHAT_SOURCE else "كتبتَ في وصفك «%s»" % _cut_words(row.get("evidence")))
        return "mismatch", "%s، وفهمنا منه %s، وفي التصميم %s: %s." % (
            first, level_max_kept(expected), storeys_said(len(drawn)), "، ".join(drawn[:6])), len(drawn), _told(
                row, storeys_said(len(drawn)), storeys_tick(len(drawn), expected), own=True, held_out=True)
    if metric == "stated_capacity":
        return "note", ("%s: %s. طلبتَ «%s»، ولا يحسب ACS السعة من مساحات التصميم بعد؛ راجعها مع المصمم. "
                        "هذه ملاحظة لا تمنع الاعتماد." % (CAPACITY_LABEL, NOT_CHECKED,
                                                          str(row.get("evidence") or "").strip()[:80])), None
    if metric == OTHER_AREA:
        return "note", other_area_note(row), None
    if metric == "stated_entrance_side":
        role = row.get("role") if row.get("role") in ENTRANCE_ROLES else "main"
        label = row.get("label") or ENTRANCE_LABEL[role]
        if expected not in SIDE_NAME:
            return "note", "تعذّر على ACS قراءة الجهة في %s." % _quote(row), None
        found = entrance_sides(model, role, brief)
        if not found:
            where = {"guest": "باب خارجي للمجلس أو لمدخل الضيوف", "service": "باب خدمة خارجي في الدور الأرضي"}.get(role, "باب مدخل خارجي في الدور الأرضي")
            return "note", "%s: طلبتَ %s، ولم يجد ACS في التصميم %s ليقارن جهته؛ تحقّق منه." % (
                label, SIDE_NAME[expected], where), None
        value = next(iter(found)) if len(found) == 1 else None
        if expected in found:
            return "ok", "", value
        sides = " و".join(SIDE_NAME[s] for s in "NESW" if s in found)
        return "mismatch", "%s: طلبتَ %s، وفي التصميم %s." % (
            label, SIDE_NAME[expected], " و".join(SIDE_NAME[s] for s in "NESW" if s in found)), value, _told(
                row, "من " + sides, "أقبل %s من %s" % (label, sides))
    return "note", "تعذّر على ACS مقارنة %s بالتصميم." % _quote(row), None


def _lived_in(model):
    from acs_residential_access import residential
    return residential(model)


_ORDER = {"stated_room_size_m": 0}


# A row read from the brief («brief:text») is a reading of the revision's own
# words, and reading them better changes it: a version saved before keeps the
# reading of its day (the owner's warehouse 2026-12-06 kept «طلبتَ 2» for
# «ورصيفان للاستلام ورصيفان للشحن» after the reader learned it is four). Where a
# version's rows are held against its design, a stored row of these metrics
# stands for what the current reader reads in that version's brief: it is read
# again, and the current reading takes its place (the same id; dropped when the
# brief now states none). Rows from anywhere else (the owner's decision in the
# review, his chat request, a file) are his own words and stay. Nothing stored
# changes: a version's hashes and its approval binding are its stored content.
# Only the brief's own words are read: a line a later version added for a decision
# (CHAT_LEAD, «قرار المالك في المراجعة») quotes the request that changed another
# row, and is not what the brief asked.
REREAD = {"stated_dock_count": _docks}
_DECISION_LINE = re.compile(r"\n(?:طلبك في التعديل بالكتابة|قرار المالك في المراجعة)")

# A row read from the brief carries the words its number was read from (evidence).
# A row whose number is not what those words say («عدد الأدوار 2» quoting «٤ أدوار»,
# «2 أرصفة» quoting «٤ أرصفة») is not the owner's request, whether the page sent it
# at a design's start (acs_designer_workspace.stated_requirements) or a version
# stored it: it is read again from its own words, and dropped when they state
# several numbers and none is its own (the brief is then read for that metric).
# The metrics whose number ACS can read from the words alone; a dock row of the
# brief (stated_dock_count) is read again from the whole brief (REREAD).
EVIDENCE_METRICS = ("level_count", "site_width_m", "site_depth_m", "dock_count")
BRIEF_SOURCES = READ_IDS + ("brief:form",)
_ORDINALS = r"(?:اول|ثان|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر)\S*"
_STOREY = r"(?:(?:ال)?(?:دور|طابق)\s+)?(?:ال)?"
_FLOOR_LIST = re.compile(r"(?<!\w)" + _STOREY + r"ارضي((?:\s*(?:[،,+]\s*)?و?\s*" + _STOREY + _ORDINALS + r")+)")
_GROUND_AFTER = re.compile(_B + COUNT + r"\s+(?:ادوار|طوابق)\s+(?:غير|عدا|ماعدا|بخلاف|فوق)\s+" + _STOREY + r"ارضي" + _E)
_GROUND_BEFORE = re.compile(r"(?<!\w)(?:ال)?ارضي\s*(?:\+|و|زائد)\s*" + COUNT + r"(?:\s+(?:ادوار|طوابق))?" + _E)
_UNIT = re.compile(r"(?<![\w.])(?P<n>\d+(?:\.\d+)?)\s*(?P<u>سم|سنتيمتر|cm|centimet\w*|مم|مليمتر|mm|millimet\w*"
                   r"|م|متر|مترا|امتار|m|met(?:er|re)s?)?(?!\w)")
_SCALE = {"سم": 0.01, "سنتيمتر": 0.01, "cm": 0.01, "مم": 0.001, "مليمتر": 0.001, "mm": 0.001}


def _levels_said(low):
    """The storeys the words ``low`` (plain()) state, as the page reads them
    (brief-program.mjs: a list of floors, «أرضي + ٢», «٣ أدوار غير الأرضي»)."""
    listed = _FLOOR_LIST.search(low)
    if listed:
        return {1 + len(re.findall(_ORDINALS, listed.group(1)))}
    plus = _GROUND_AFTER.search(low) or _GROUND_BEFORE.search(low)
    if plus and _count(plus.group("n")):
        return {_count(plus.group("n")) + 1}
    return {n for _, _, n in _found_levels(low, low)}


def _length_scale(unit):
    unit = unit or ""
    return _SCALE.get(unit, 0.01 if unit.startswith("centimet") else 0.001 if unit.startswith("millimet") else 1)


def _numbers_said(low):
    """The lengths the words ``low`` state, in metres."""
    return {round(float(m.group("n")) * _length_scale(m.group("u")), 6) for m in _UNIT.finditer(low)}


def evidence_values(row):
    """The numbers a brief row's own words (``evidence``) state for its metric, or
    None when ACS reads none from them alone."""
    metric, evidence = row.get("metric"), row.get("evidence")
    if metric not in EVIDENCE_METRICS or not isinstance(evidence, str):
        return None
    if metric == "dock_count":
        from warehouse_planning import brief_docks
        found = brief_docks(evidence)
        said = {found["total"], sum(found["by_use"].values()) or found["total"]} if found else set()
    elif metric == "level_count":
        said = _levels_said(plain(evidence))
    else:
        said = _numbers_said(plain(evidence))
    return said or None


def read_by_ai(rows):
    """Did an AI read this version's brief (acs_facts.start_rows)? Then its rows are the whole reading and stand as
    stored: no pattern of this file or of another reads the brief again, adds a row or changes one. Every row of such
    a version says so (``read_by``), whoever changed it later."""
    return any(isinstance(r, dict) and READ_MARK in (r.get("source_id"), r.get("read_by")) for r in rows or ())


_SERVERS = ("read_by", "told", "unmeasured", "about", "least", "street", "open", "taken")     # what only acs_facts.start_rows and read_start write


def from_a_request(rows):
    """``rows`` as a client may send them. Only the server says that an AI read the words: a request that said it of its
    own rows would silence every rule about them, and the plan would be approved without its differences."""
    if not isinstance(rows, list):
        return rows
    return [{**{k: v for k, v in r.items() if k not in _SERVERS}, **({"source_id": SOURCE_ID} if r.get("source_id") == READ_MARK else {})}
            if isinstance(r, dict) else r for r in rows]


def held_to_its_words(row):
    """``row``, or for a row read from the brief whose number is not one its own
    words state, that row read again from them (None when they state several)."""
    if not isinstance(row, dict) or row.get("source") != "requested" or row.get("source_id") not in BRIEF_SOURCES:
        return row
    if read_by_ai([row]):
        return row
    said = evidence_values(row)
    expected = row.get("expected")
    if not said or (type(expected) in (int, float) and any(abs(expected - v) < 1e-6 for v in said)):
        return row
    if len(said) != 1:
        return None
    value = next(iter(said))
    return dict(row, expected=int(value) if row.get("metric") in ("level_count", "dock_count") else float(value))


def _own_words(brief):
    found = _DECISION_LINE.search(brief)
    return brief[:found.start()] if found else brief


def current_rows(requirements, brief, absent=True):
    """``requirements`` with each brief row of REREAD read again from ``brief``,
    and each brief row whose number is not what its own words say read again from
    them (held_to_its_words). ``absent``: with the rows of what the owner's own words
    rule out (with_absent, FB-04)."""
    rows = _current_rows(requirements, brief)
    return with_absent(rows, brief) if absent else rows


def with_absent(rows, brief, whole=None):
    """``rows`` held to what the owner's own words rule out (absent_rows, FB-04): a version
    saved before, or by a path that did not read them, gets each such row no row of its
    own is about; a present row read from the brief that its words rule out («مابي مسبح»,
    read as a pool asked for before) is that absence row instead. A row he decided or
    asked for in an edit stays as it is. FB-04 round 2: the storeys a storey ruled out by its
    order caps (cap_rows) are held the same way, unless ``whole`` (the revision's whole
    requirements, ``rows`` by default) holds a storey count of his at or under it; one above it
    is asked about (_cap_asked, round 3)."""
    if read_by_ai(rows) or read_by_ai(whole):
        return rows
    return _cap_asked(_with_absent(rows, brief, whole), rows if whole is None else whole)


def _with_absent(rows, brief, whole):
    found = {r["key"]: r for r in absent_rows(brief)}
    if not any(isinstance(r, dict) and r.get("metric") == LEVEL_MAX_METRIC for r in rows):
        found.update({LEVEL_MAX_METRIC: r for r in cap_rows(brief, rows if whole is None else whole)})
    if not found:
        return rows
    out, held = [], set()
    ids = {r.get("id") for r in rows if isinstance(r, dict)}
    for row in rows:
        key = row.get("key") if isinstance(row, dict) else None
        if key in found and row.get("metric") == "stated_space_present" and row.get("source_id") == SOURCE_ID:
            row = dict(found[key], id=row.get("id"))
        if isinstance(row, dict) and row.get("metric") in ("stated_space_present", ABSENT_METRIC):
            held.add(key)
        out.append(row)
    for key, row in found.items():
        if key in held:
            continue
        rid = row["id"]
        while rid in ids:
            rid = "read-" + rid
        ids.add(rid)
        out.append(dict(row, id=rid))
    return out


def _current_rows(requirements, brief):
    rows = list(requirements) if isinstance(requirements, list) else []
    if read_by_ai(rows):
        return rows
    if any(held_to_its_words(r) is not r for r in rows):
        rows = [kept for kept in (held_to_its_words(r) for r in rows) if kept is not None]
    stale = {r.get("metric") for r in rows if isinstance(r, dict) and r.get("source_id") == SOURCE_ID
             and r.get("metric") in REREAD}
    if not stale:
        return rows
    fresh = {}
    if isinstance(brief, str) and brief.strip():
        for metric in stale:
            reader = _Reader(_own_words(brief))
            REREAD[metric](reader)
            fresh[metric] = next((r for r in reader.rows if r["metric"] == metric), None)
    out, done = [], set()
    for row in rows:
        metric = row.get("metric") if isinstance(row, dict) else None
        if metric not in stale or row.get("source_id") != SOURCE_ID:
            out.append(row)
            continue
        now = fresh.get(metric)
        if now is None or metric in done:
            continue
        done.add(metric)
        same = now.get("expected") == row.get("expected") and (now.get("by_use") or {}) == (row.get("by_use") or {})
        out.append(row if same else dict(now, id=row.get("id")))
    return out


def rows_for(requirements, brief, absent=True):
    """The brief rows a revision is held to: its own (each re-read row as the
    brief reads now, current_rows), or for a design imported before #1 (its rows
    copied from the design itself) the rows read now from its brief. ``absent``:
    with what the owner's words rule out (with_absent)."""
    rows = [r for r in current_rows(requirements, brief, absent=False) if isinstance(r, dict) and r.get("metric") in METRICS]
    if not rows and any(isinstance(r, dict) and r.get("source_id") == DESIGNER_SOURCE for r in requirements):
        return [r for r in extract(brief, requirements) if absent or r.get("metric") != ABSENT_METRIC]
    return with_absent(rows, brief, requirements) if absent else rows


# A width or depth on its own cannot be made into a requested rectangle by
# inventing the other dimension. Compare it again on the actual saved plan,
# including a quick drawing or an edit, before accepting a difference.
_ONE_SIDE_NAMES = {"مطبخ": "kitchen", "مجلس": "majlis", "صاله": "living", "حمام": "bathroom",
                   "غرفه نوم": "bedroom", "غرفه طعام": "dining", "غرفه غسيل": "laundry"}
_ROOM_OF_SIDE = r"(?:ال)?(?P<room>" + "|".join(w.replace(" ", r" (?:ال)?") for w in _ONE_SIDE_NAMES) + r")ا?"
# «3 م»، «3 متر ونص»، «3 متر و20 سم»، «ثلاثة أمتار وعشرين سم»، «320 سم».
_TENS_CM = {a + b: n for a, n in (("عشر", 20), ("ثلاث", 30), ("اربع", 40), ("خمس", 50), ("ست", 60), ("سبع", 70), ("ثمان", 80), ("تسع", 90)) for b in ("ين", "ون")}
_METRE_HALF = r"(?:(?:امتار|مترا?|م|m)(?P<half>\s+و\s*(?:نصف|نص|ربع|(?:\d{1,2}|" + "|".join(_TENS_CM) + r")\s*(?:سم|سنتي\w*)))?|(?P<cm>سم|سنتي\w*))(?![\w²])"
_SIDE_LIMIT = r"(?:(?P<top>" + _LAND_TOP + r")|(?P<low>" + _LAND_LOW + r")|(?P<near>" + _LAND_NEAR + r"))?\s*"
_SIDE_VALUE = (r"\s+(?:(?:ال)?صافي\s+)?" + _SIDE_LIMIT + r"(?P<n>" + SIDE + r")\s*(?:(?P<unit>" + _METRE_HALF
               + r")(?!\s*(?:[×x*]|(?:في|علي|الي)\s+(?:\d|(?:" + _WORD + r")(?![\w]))|مربع|مكعب))|(?=[،,]?\s*و\s*ب?(?:عرض|عمق|طول)(?:ها|ه)?\s))")
_ONE_SIDE = re.compile(_B + r"[وف]?" + _ROOM_OF_SIDE + r"[^\S\n]+ب?(?P<axis>عرض|عمق|طول)(?:ها|ه)?" + _SIDE_VALUE)
_SIDE_FIRST = re.compile(_B + r"[وف]?(?P<axis>عرض|عمق|طول)\s+" + _ROOM_OF_SIDE + _SIDE_VALUE)      # «عرض المجلس 8 م»
# «عرضه 3 م وعمقه 4 م»: the room's other side, said right after the first.
_OTHER_SIDE = re.compile(r"\s*[،,]?\s*و\s*ب?(?P<axis>عرض|عمق|طول)(?:ها|ه)?\s+(?:(?:ال)?صافي\s+)?" + _SIDE_LIMIT + r"(?P<n>" + SIDE
                         + r")(?:\s*(?P<unit>" + _METRE_HALF + r")|(?!\s*(?:سم|سنتي|[\w²%])))")
# Whose side it is. «طاولة غرفة الطعام طولها 2 م»، «باب بين المجلس والصالة عرضه 2 م» measure another
# thing, and no list of such things is ever whole. So the room is read only where it opens its phrase:
# a sentence, a wish, a storey, or one more room in a list that itself opens there.
_SIDE_ASKS = re.compile(r"(?:^|\s)[وف]?(?:[انتي](?:ريد|بي|بغي|بغا|حتاج|طلب|تمني)|بغي(?:ت|نا)|ودي|[ان]رغب(?:\s+ب)?|من\s+فضلك\w?|لو\s+سمحت\w{0,2}|رجاء"
                        r"|(?:اجعل|خل|سو|ضع|حط|اعمل)(?:ي|وا|و|ه|ها|يه|يها|وه|وها)?|اضف|اضيفوا|صمم(?:وا|ي|و)?"
                        r"|[يت]كون|[يت]صير|لازم|ضروري|المطلوب|مطلوب|المهم|اهم\s+ش[يئ]ء?|لذلك|ان|انا|يوجد|هناك|عند(?:ي|نا)|(?:في|ب)(?:ه|ها)"
                        r"|[يت]شمل|[يت]ضم|[يت]حتوي\s+علي|(?:[يت]تكون|مكونه?)\s+من|(?:ال)?(?:دور|طابق)(?:\s+(?:ال)?\w+)?|(?:دور|طابق)ين"
                        r"|(?:فيلا|فله|بيت|منزل|شقه|دوبلكس|استراحه|شاليه)(?:\s+صغيره?|\s+كبيره?)?)\s+$")
_SIDE_SAID = re.compile(r"(?:(?P<bare>\d)|" + _B + r"(?:متر|مترين|امتار|م|سم|سنتي\w*)|\sو\s*(?:نصف|نص|ربع))\s*$")     # a size just finished, not «في نص المطبخ»
_SIDE_LISTED = re.compile(r"(?:^|\s)(?P<and>[وفل]?)(?:(?:\d{1,2}|" + _WORD + r")\s+)?(?:ال)?(?:مطبخ|مجلس|مجالس|مقلط|ديوانيه|صاله|صالات|صالتين|حمام|حمامات|حمامين"
                          r"|غرف(?:ه|تين|تا)?(?:\s+(?:ال)?(?:نوم|طعام|غسيل|ملابس|خادمه|سا[يئ]ق|ضيوف|معيشه))?|دور(?:ه|تين|ات)\s+(?:ال)?مياه|مغاسل"
                          r"|مكتب|مخزن|مستودع|مصلي|مسبح|حوش|فناء|حديقه|ملحق|قبو|مصعد|بلكونه|شرفه)ا?"
                          r"(?:\s+(?:ال)?(?:كبيره?|صغيره?|واسعه?|مفتوحه?|مغلقه?|خارجيه?|داخليه?|رئيسيه?|ماستر|واحده?|ضيوف|رجال|نساء|معيشه))?\s*$")


_SIDE_EACH = re.compile(r"(?:^|\s)(?P<and>و?)(?:مع\s+)?(?:ل?كل|مع)\s+$")
# «الأبواب:» and the lines under it: the rooms there name the openings.
_OPENINGS_TITLE = re.compile(r"(?:ابواب|شباب?يك|نوافذ|درايش|فتحات|اثاث|بلكونات|ستا[يئ]ر)(?:[^\n:.]{0,40}:(?:[^:.]|(?<=\d)\.(?=\d))*|\s+[-–—][^\n]*)$")

_OPENING_SIZED = re.compile(r"(?<!\w)[وف]?(?:ال)?(?:باب|ابواب|شباك|شباب?يك|نافذه|نوافذ|دريشه|درايش|فتحه|فتحات|دولاب|دواليب)(?!\w).*(?:\d|متر)")


def _opens_phrase(before, joined):
    """Whether what follows ``before``, the clause up to it, is a new thing said and not the end of the
    phrase of another. ``joined``: it is tied to what is before it by «و»."""
    for _ in range(12):
        each = _SIDE_EACH.search(before)          # «باب كل غرفة نوم»، «حمام مع غرفة نوم»: what stands before it says whose
        if each:
            before, joined = before[:each.start()] + " ", joined or each["and"] == "و"
        said = _SIDE_SAID.search(before)
        if not before.strip() or not joined and _SIDE_ASKS.search(before) or said and (joined or not said["bare"]):
            return True
        listed = joined and _SIDE_LISTED.search(before)
        if not listed:
            return False
        before, joined = before[:listed.start()] + " ", listed["and"] == "و"
    return False


_WITH_WALLS = re.compile(r"\s*(?:صافي\s+)?(?:شامل\w*|مع|بما\s+فيها?)\s+(?:سماكه\s+|سمك\s+)?ال(?:جدران|جدار|حوا[يئ]ط)")      # not a clear size
# «زد عرض المجلس 1 م»: by one metre.
_BY_HOW_MUCH = re.compile(r"(?<![\w])[وفب]?(?:زد|زيد\w*|زياده|كبر\w*|تكبير|وسع\w*|توسيع|قلل\w*|تقليل|ا?نقص\w*|صغر\w*|تصغير|بدل\w*|نفس|مثل|كامل)(?![\w])")
_CLAUSE_OF = re.compile(r"[\n،,؛;:؟?!()\-–—•*]|(?<!\d)\.|\.(?!\d)")
_SIDE_AFTER = (("min", re.compile(r"\s*[،,]?\s*(?:و|ف|او\s+)(?:اكثر|اكبر|اوسع|فوق|اعلي|(?:لا|ما)\s+[يت]قل)(?!\w)")),
               ("max", re.compile(r"\s*[،,]?\s*(?:و|ف|او\s+)(?:اقل|اصغر|(?:لا|ما)\s+[يت]زيد)(?!\w)")))
_SIDE_RANGE = re.compile(r"\s*(?:[-–—]|(?:او|ام|الي|حتي)\s)\s*(?:\d|(?:" + _WORD + r")(?![\w]))")      # «6 م أو 7 م»: which one is not said


def _side_said(low, m):
    """({"axis", "metres", "bound"}, where it ends) of a side _ONE_SIDE or _OTHER_SIDE matched, the limit
    said before the number or after it: «لا يقل عن 3 م»، «3 م أو أكثر» (min)، «3 م بحد أقصى» (max)."""
    bound, end = next((b for b, key in (("max", "top"), ("min", "low"), ("about", "near")) if m[key]), None), m.end()
    if bound is None:
        ends = _SIDE_AFTER + tuple(zip(("max", "min", "about"), (p for _, p in _LAND_AFTER)))
        after = next(((b, p.match(low, end)) for b, p in ends if p.match(low, end)), None)
        if after:
            bound, end = after[0], after[1].end()
    more = (m["half"] or "").strip().lstrip("و").strip()
    tens = _TENS_CM.get(more.split()[0]) if more else None
    metres = _side(m["n"]) / (100.0 if m["cm"] else 1.0) + (tens / 100.0 if tens else
             float(re.match(r"\d+", more)[0]) / 100.0 if more[:1].isdigit() else _HALF.get(more, 0.0))
    return {"axis": m["axis"], "metres": metres, "bound": bound}, end


def _side_kept(value, side):
    """A drawn side against a stated one, within the tolerance of the two-sided sizes."""
    over = value - side["metres"]
    return ((side["bound"] == "min" or over <= LENGTH_TOL + 1e-9) and (side["bound"] == "max" or over >= -LENGTH_TOL - 1e-9))


def _single_sides(model, brief):
    """(blocking, advisory) findings on the rooms whose width or depth is said alone. Which wall is
    the width is not said, so either clear side may carry it, as in a size of two sides (_pair_match);
    where both are said, one each. A difference from an approximate side is noted, never blocking, as
    for an approximate count (_bound)."""
    if not isinstance(brief, str) or not any(w in brief for w in ("عرض", "عمق", "طول")):
        return [], []
    reader = _Reader(_DECISION_LINE.split(brief, 1)[0])
    issues, notes, by_level, read, others = [], [], {}, 0, None
    found = sorted((m for p in (_ONE_SIDE, _SIDE_FIRST) for m in islice(p.finditer(reader.low, 0, reader.owner_end), MAX_ROWS)),
                   key=lambda m: m.start())
    for m in found:
        before = _CLAUSE_OF.split(reader.low[max(0, m.start()-160):m.start()])[-1]
        if m.start() < read or reader.negated(m.start(), m.end(), sized=True) or _BY_HOW_MUCH.search(before) \
                or _OPENINGS_TITLE.search(reader.low[max(0, m.start()-400):m.start()]) \
                or _LAND_STEP.search(before):
            continue
        # «شباك المجلس طوله 3 م والصالة 2 م»: after another thing's measure the next room is that thing's too.
        if not _opens_phrase(before, reader.low[m.start()] in "وف") or others and others[0] >= m.start()-len(before) and others[1] != m["room"] \
                or _OPENING_SIZED.search(before) and m["room"] not in before:
            others = m.start(), m["room"]
            continue
        side, end = _side_said(reader.low, m)
        sides, second = [side], _OTHER_SIDE.match(reader.low, end, reader.owner_end)
        if second and second["axis"] != side["axis"] and (m["unit"] or second["unit"]):
            other, end = _side_said(reader.low, second)
            sides.append(other)
        elif not m["unit"]:
            continue                      # «عرضه 3» with no unit on either side: which one is not said
        if not all(0 < s["metres"] <= 1000 for s in sides) or _SIDE_RANGE.match(reader.low, end, reader.owner_end) \
                or _WITH_WALLS.match(reader.low, end, reader.owner_end):
            continue
        read = end
        family = _ONE_SIDE_NAMES[m["room"].replace(" ال", " ")]
        its_side = {"عرض": lambda size: size[0], "عمق": lambda size: size[1]}.get(side["axis"], max)
        level, basis = reader.level_at(m.start()), _basis(reader, m.start())
        if level not in by_level:
            by_level[level] = _rooms(model, level)
        rooms = [room for _, room in by_level[level] if in_family(room, family)]
        sizes = [_size(room, model, basis) for room in rooms]

        def kept(said):
            """Whether a room carries the sides ``said``, either way round."""
            return any(all(map(_side_kept, way, said)) for size in sizes for way in (size, size[::-1]))

        if kept(sides):
            continue
        said, name = reader.original(m.start(), end), {"bedroom": "غرفة النوم", "bathroom": "دورة المياه"}.get(family, FAMILIES[family][2])
        its = "ها" if name.split()[0].endswith("ة") else "ه"
        wanted = " و".join("%s %s م%s" % (s["axis"] + (" " + name if s is side else its), _f(s["metres"]),
                                         BOUND_SHOWN.get(s["bound"], "")) for s in sides) + " " + BASIS_AR[basis]
        drawn = " أو ".join(_f(n) + " م" for n in sorted({its_side(size) for size in sizes})[:5]) if len(sides) == 1 else \
            " أو ".join(_pair(*size) for size in sorted(set(sizes))[:5])
        row = {"id": "brief-room-side-%d" % m.start()}
        message = "طلبت %s%s" % (wanted, "، وفي المخطط %s." % _listing(rooms, model, basis) if rooms else "، ولم نجد الغرفة في المخطط.")
        exact = [s if s["bound"] != "about" else dict(s, metres=0.0, bound="min") for s in sides]
        if rooms and kept(exact):
            notes.append(_note(row, message + " القيمة في وصفك تقريبية؛ راجعها قبل الاعتماد."))
            continue
        issues.append(dict(_mismatch(row, message + " صحّح التصميم أو غيّر طلبك قبل الاعتماد."), ask=ask(wanted, drawn or "لم نجد الغرفة في المخطط", said[:ASK_WORDS],
                                                            size=True, held_out=True)))
    return issues, notes


_FLEET_COUNT = re.compile(
    r"(?<![\w.×])[وبل]?(?:(?P<n>\d{1,4}|" + _WORD + r")\s+(?:رافعات|رافعه|forklifts?)"
    r"|(?P<dual>رافعتين|رافعتان)|عدد\s+(?:ال)?رافعات\s*[:=]?\s*(?P<answer>\d{1,4})"
    r"|(?P<none>بدون|بلا|ما ابي|لا اريد|no|without)\s+(?:ال)?(?:رافعات|رافعه|forklifts?)"
    r"(?!\s+(?:الا|عدا|باستثناء|except)))(?!\w)")


FLEET_ID = "brief-forklift-count"


def _fleet_check(model, brief):
    """Compare explicit warehouse quantities with equipment instances, not
    charging points, drawn lanes or the number of parking spaces."""
    low = plain(brief or "")
    # A parts store in a repair shop is not a warehouse. Its lifts can
    # be vehicle hoists. Only explicit warehouse or forklift wording
    # gives a bare «رافعتين» the meaning of material-handling equipment.
    if not re.search(r"مستودع|\bwarehouse\b|\bforklifts?\b|رافع(?:ه|ات|تين|تان)\s+شوكي|^\s*(?:ال)?مخزن\b", low):
        return None
    counts, headed = set(), set()
    breakdown_end = 0
    for m in _FLEET_COUNT.finditer(low):
        if m.start() < breakdown_end or re.search(r"(?:مواقف|موقف|شحن|charging|parking for)\s*$",
                                                  low[max(0, m.start()-24):m.start()]):
            continue
        n = 0 if m.group("none") else 2 if m.group("dual") else _count(m.group("n") or m.group("answer"))
        counts.add(n)
        # «عدد الرافعات: 3» on a line of its own is the number he put in the page's box: it holds.
        if m.group("answer") and ":" in m.group() and not low[low.rfind("\n", 0, m.start()) + 1:m.start()].strip():
            headed.add(n)
        # A breakdown between a colon and the end of the same sentence
        # describes the stated total. A new sentence can still contradict it.
        tail = re.match(r"\s*(?:فقط|اجمالا|in total)?\s*:\s*([^\n.؛;]{1,160})", low[m.end():])
        if tail and re.search(r"ريتش|شوكي|متوازن|reach[ -]?truck|counterbalance", tail.group(1)):
            breakdown_end = m.end() + tail.end()
    if not counts:
        return None
    row = {"id": FLEET_ID}
    several = None if len(counts) == 1 else dict(
        _note(row, "ورد أكثر من عدد للرافعات. حدّد العدد الإجمالي المطلوب قبل الاعتماد."), severity="error")
    total = 0
    for _, room in _rooms(model):
        # Both canonical room collections hold located equipment. The
        # metadata inventory is a summary and cannot prove any placement.
        for obj in (o for key in ("objects", "furniture") if isinstance(room.get(key), list) for o in room[key]):
            if not isinstance(obj, dict) or str(obj.get("kind") or "").lower() not in (
                    "forklift", "reachtruck", "reach_truck", "counterbalance_forklift"):
                continue
            n = obj.get("count", 1)
            if not _num(n) or int(n) != n or n < 1:
                return several or dict(_note(row, "تعذّر التحقق من عدد الرافعات بسبب عدد غير صالح في النموذج."), severity="error")
            total += int(n)
    drawn = str(total) if total else NONE_THERE
    if several:
        return several if headed - {total} else dict(several, ask=ask(
            "أكثر من عدد للرافعات: " + " و".join(str(n) for n in sorted(counts)), drawn, tick="أقبل عدد الرافعات كما في التصميم"))
    expected = counts.pop()
    if total != expected:
        missed = _mismatch(row, "عدد الرافعات المطلوب %s. وجدنا %d في بيانات النموذج. راجع العدد قبل الاعتماد."
                           % (expected, total))
        return missed if headed else dict(missed, ask=ask(
            counted(expected, "forklift"), drawn, own=not expected, held_out=not expected,
            tick=_instead(total, expected if total else "رافعات") if expected else "وجود الرافعات يناسبني"))
    return None


# ── the AI's own reading of the description (acs_brief_judge) ─────────────────
# The rows above are read by patterns, which know only the sentences they were written for.
# A second reading by the AI, of the whole description against the measured design, says
# which of their findings misunderstood the owner; such a finding is a note, not a block.
# It is kept in the plan's meta under JUDGED_KEY, which only ACS writes. Read here, not
# imported: this module also runs alone in the designer's sandbox.
JUDGED_KEY = "acs_brief_judgement"
# What such a reading may settle: what a number counts, and whether a thing he named is there.
# A size, an area, a distance, his land, a «بدون …» and a storey limit stay his own: one press
# in the review takes the design's value, and no reading takes it for him.
_READ_METRICS = ("stated_room_count", "stated_units_per_level", "stated_parking_count", "stated_dock_count",
                 "stated_capacity", "stated_space_present", "stated_entrance_side", "stated_shape", "stated_unsupported")
_JUDGED_FIELDS = ("metric", "expected", "max", "sides", "bound", "level", "side", "family", "flat_scope", "master", "key", "evidence")


def judged_key(row, message=None):
    """What a reading of ``row`` is known by: its own number and words, so the same reading
    in a later version is the same, and a number the owner changes is judged afresh. None for
    what no reading settles (_READ_METRICS), and for what he said later himself (an edit, a
    decision in the review)."""
    if not isinstance(row, dict) or row.get("source_id", SOURCE_ID) not in (SOURCE_ID, READ_MARK) \
            or row.get("metric") not in _READ_METRICS and row.get("id") != FLEET_ID:
        return None
    kept = {k: row[k] for k in _JUDGED_FIELDS if row.get(k) is not None}
    return json.dumps(kept or {"id": row.get("id"), "said": message}, ensure_ascii=False, sort_keys=True)


def from_words(row):
    """Does this requirement rest on what a machine read in his sentences? A plan that differs from
    such a row is asked about before approval (``ask`` on its finding); it does not make approval
    impossible. What he put in a box, pressed or decided holds, and so does a source not known here."""
    if not isinstance(row, dict):
        return False
    source = row.get("source_id")
    return source in (SOURCE_ID, READ_MARK, CHAT_SOURCE) or source is None and row.get("metric") in METRICS


def finding_key(row, issue):
    """What an AI reading of one asked finding is known by, for every kind of finding: the reading of
    its row (judged_key), else the finding's own words. ``row`` is None for a check with no row."""
    key = judged_key(row, issue.get("message")) if isinstance(row, dict) else None
    return key or json.dumps({"code": issue.get("code"), "id": issue.get("requirement_id"),
                              "said": issue.get("message")}, ensure_ascii=False, sort_keys=True)


def readings(model):
    """{(finding_key, the finding's words): ("right" | "misread", what the owner meant)} of the
    judgement kept on ``model``. One not in it was not judged, or the reader was not sure (a
    judgement of version 1 names only the misread)."""
    meta = model.get("meta") if isinstance(model, dict) and isinstance(model.get("meta"), dict) else {}
    kept = meta.get(JUDGED_KEY) if isinstance(meta.get(JUDGED_KEY), dict) else {}
    return {(m["key"], m.get("said")): (state, str(m.get("why") or ""))
            for state in ("right", "misread") for m in (kept.get(state) if isinstance(kept.get(state), list) else [])
            if isinstance(m, dict) and isinstance(m.get("key"), str)}


def misread(model):
    """{(judged_key, the finding's words): what the owner meant} of the findings the AI's
    reading found mistaken. The words hold what the design had: when an edit changes that,
    the finding is no longer the one that was read, and it stands."""
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    kept = meta.get(JUDGED_KEY) if isinstance(meta.get(JUDGED_KEY), dict) else {}
    return {(m["key"], m.get("said")): str(m.get("why") or "") for m in kept.get("misread") or []
            if isinstance(m, dict) and isinstance(m.get("key"), str)}


def _excused(finding):
    """May an AI reading turn this finding into a note? Only one that rests on his words, and never a
    thing he ruled out."""
    return isinstance(finding.get("ask"), dict) and not finding["ask"]["held_out"]


def _misread_note(row, message, why):
    return _note(row, "قال الفحص الآلي: «%s». وقرأ الذكاء الاصطناعي وصفك كاملًا فوجد أن المقصود غير ذلك: %s. "
                      "تأكد من القراءة." % (message.rstrip(". "), why.rstrip(". ")))


def _missing_demands(model):
    """(what the AI's reading found missing, as rows of not_done; every demand's words)."""
    meta = model.get("meta") if isinstance(model, dict) and isinstance(model.get("meta"), dict) else {}
    kept = meta.get(JUDGED_KEY) if isinstance(meta.get(JUDGED_KEY), dict) else {}
    demands = [d for d in kept.get("demands") or [] if isinstance(d, dict) and isinstance(d.get("words"), str)]
    return ([{"label": d["words"][:120], "shown": str(d.get("why") or "")[:160], "judged": True} for d in demands
             if d.get("state") in ("part", "unmet")], [" ".join(plain(d["words"]).split()) for d in demands])


def check(model, requirements, brief, absent=True):
    """(blocking, advisory) findings of the brief's rows against ``model``; ``absent``
    False: only the rows given (an owner's decision on one row), not those with_absent adds."""
    rows = rows_for(requirements if isinstance(requirements, list) else [], brief, absent)
    blocking, advisory, used = [], [], set()
    settled = misread(model)
    patterns = absent and not read_by_ai(requirements)
    if patterns:  # a full review, never a decision about a different individual row
        issues, notes = _single_sides(model, brief)
        blocking.extend(issues)
        advisory.extend(notes)
        fleet = _fleet_check(model, brief)
        if fleet:
            why = settled.get((judged_key({"id": fleet.get("requirement_id")}, fleet["message"]), fleet["message"])) if _excused(fleet) else None
            if why is None:
                blocking.append(fleet)
            else:
                advisory.append(_misread_note({"id": fleet.get("requirement_id")}, fleet["message"], why))
    # The most specific room sizes first: the master bedroom before «غرفتا نوم».
    ordered = sorted(rows, key=lambda r: (0 if r.get("master") else 1, rows.index(r)))
    for row in ordered:
        try:
            state, message, _, *told = _measured(model, row, used, brief)
        except (KeyError, TypeError, ValueError, IndexError):
            state, message, told = "note", "تعذّر على ACS مقارنة %s بالتصميم." % _quote(row), []
        if state == "ok" and row.get("unmeasured"):        # «مسبحان»، «مصلى في الدور الأول»: found, and no more than that
            state, message = "note", "«%s»: موجود في المخطط، ولم يتحقق ACS من %s؛ راجعه بنفسك. هذه ملاحظة لا تمنع الاعتماد." % (
                understood(row), row["unmeasured"])
        # What rests on words a machine read is asked about once; his box, press or decision holds.
        asked = {"ask": ask_row(row, told[0] if told else _told(row, "غير ذلك"), brief)} \
            if from_words(row) and told[:1] != [HOLDS] else {}
        missed = dict(_mismatch(row, message + STALL_FIX), **asked) if state == "mismatch" else None
        why = settled.get((judged_key(row), missed["message"])) if settled and missed and _excused(missed) else None
        if why is not None:
            advisory.append(_misread_note(row, message, why))
        elif state == "mismatch" and row.get("metric") == "stated_room_size_m" and isinstance(row.get("proposed"), list):
            # A size the design could not keep, proposed with its reason: approval waits for the owner.
            why = (" السبب: %s." % row["proposed_reason"]) if row.get("proposed_reason") else ""
            also = size_pairs(row.get("proposed_also"))     # its rooms have several sizes: each is said
            offer = shown(row, [row["proposed"]] + also if also else row["proposed"])
            blocking.append(dict(_mismatch(row, "مقاس مقترح — %s المقترح %s.%s وافق على المقاس المقترح أو عدّل الغرفة قبل "
                                                "الاعتماد." % (message, offer, why)), **asked))
        elif state == "mismatch":
            blocking.append(missed)
        elif state == "note":
            finding = _note(row, message)
            # Older imported plans without clearance evidence retain their
            # review note. A local provisional hall or a mandatory minimum
            # must not pass as measured while the soffit is unknown.
            if row.get("metric") == "stated_clear_height_m" and _mandatory_clearance(model, brief, row):
                blocking.append(dict(finding, severity="error", **asked))
                continue
            advisory.append(finding)
    if patterns:
        # GM 2026-12-15: what the owner's words leave unclear is said, on every path.
        advisory.extend({"code": UNCLEAR_CODE, "requirement_id": item[0], "severity": "advisory",
                         "message": unclear_note(item)[:1000]} for item in unclear_items(brief))
    if absent:
        # FB-04 round 6 (decision 10): what an edit left unclear is said too, never nothing.
        advisory.extend({"code": UNCLEAR_CODE, "requirement_id": "chat-unclear-%d" % n, "severity": "advisory",
                         "message": note[:1000]} for n, note in enumerate(edit_notes(brief), 1))
    if patterns:
        # Decision 13: an item asked for, with words of his elsewhere about where or how it goes.
        advisory.extend({"code": UNCLEAR_CODE, "requirement_id": item[0], "severity": "advisory",
                         "message": qualified_note(item)[:1000]} for item in qualified_items(brief))
        # D1-82: rows past MAX_ROWS are not held; the review says so instead of passing them by,
        # first, so the notes' own limit never cuts it.
        unread = left_unread(brief)
        if unread:
            advisory.insert(0, {"code": UNCLEAR_CODE, "requirement_id": "brief-unread", "severity": "advisory",
                                "message": unread_note(unread)})
    return blocking[:128], advisory[:64]


# ── a chat edit that changes what the owner asked for (launch QA 2026-12-02) ──
# W-3: «أضف باب تحميل خامس على الواجهة الجنوبية» gave the warehouse its fifth
# dock, and the new version was blocked: «أرصفة التحميل: طلبتَ 4، وفي التصميم 5».
# V-3: «كبّر المطبخ إلى 5 × 4 م» gave the kitchen 5 × 4, and the version was
# blocked against the brief's «مطبخ 4.5 × 4». The owner's own request in the
# chat is his newer word: the row it changes follows it in the new version,
# the brief carrying his request as the row's evidence. Only rows the request
# names change: a number it states for that row («إلى 5 × 4»), or, for a count,
# the design's own count when the request adds or removes one of those things
# (a dock, a parking stall) and the version before held the count he asked for.
# Rooms counted by kind do the same (2026-12-08: «أضف غرفة نوم» and «زد غرف النوم
# إلى ٤» built the fourth bedroom and the version was blocked against «3 غرف نوم»):
# a total said after the kind («غرف النوم إلى 4») is the new count, a step he says
# («أضف غرفتي نوم») is added to the count before, and a step he does not say
# follows the design when it moved the way he asked.
# A request to fix the design while keeping the requirements changes no row.
CHAT_LEAD = "طلبك في التعديل بالكتابة"
CHAT_SOURCE = "chat:edit"
_BESIDE_TYPED = "-edit"      # the id of an edit's row that stands beside the row of a box (follow_chat_request)
_FOLLOW_ID = re.compile(r"معرّف متابعة التعديل:\s*task:\S*")
_KEEP_ROWS = re.compile(r"(?:الحفاظ|المحافظه|حافظ)\s+علي\s+(?:ال)?متطلبات")
_CHANGE = re.compile(r"(?:^|[\s،.؛])[وف]?(?:اضف|ضف|زد|زيد|زود|اضافه|زياده|اجعل|خل|خلي|حط|ضع|احذف|ازل|الغ|قلل|"
                     r"انقص|نقص|شيل|add|remove|delete|drop|make)(?![\w])")
_ADD_REMOVE = re.compile(r"(?:^|[\s،.؛])[وف]?(?:اضف|ضف|زد|زيد|زود|اضافه|زياده|احذف|ازل|الغ|قلل|انقص|نقص|شيل|"
                         r"add|remove|delete|drop)(?![\w])")
_ADDS = re.compile(r"(?:^|[\s،.؛])[وف]?(?:اضف|ضف|زد|زيد|زود|اضافه|زياده|add)(?![\w])")
_REMOVES = re.compile(r"(?:^|[\s،.؛])[وف]?(?:احذف|ازل|الغ|قلل|انقص|نقص|شيل|remove|delete|drop)(?![\w])")
_EACH = re.compile(r"(?:^|\s)[وف]?ل?كل(?![\w])|\beach\b|\bper\b")      # «حمامين لكل غرفة»: no total step
_COUNT_SUBJECT = {"stated_dock_count": re.compile(r"رصيف|ارصفه|(?:باب|ابواب|بوابه|بوابات)\s+(?:ال)?تحميل|dock"),
                  "stated_parking_count": re.compile(r"موقف|مواقف|parking")}
_TO_SIZE = re.compile(r"\s*(?:م(?:تر)?\s*)?(?:الي|الى|ليصبح|لتصبح|ليكون|لتكون|to)\s*(?P<a>" + NUM + r")" + _BY
                      + r"(?P<b>" + NUM + r")(?!\.?\d)")
_FOLLOWED = ("stated_room_size_m", "stated_room_count", "stated_room_area_m2", "stated_setback_m",
             "stated_parking_count", "stated_pool_size_m", "stated_dock_count", "stated_clear_height_m",
             "stated_units_per_level", "stated_plot_m", LAND_AREA, "stated_entrance_side")
_SIDED = ("stated_room_size_m", "stated_pool_size_m", "stated_plot_m")


def _subject(row):
    """What a row is about, so a request's row and a version's row can meet."""
    metric = row.get("metric")
    if metric == "stated_room_size_m":
        return metric, row.get("family") or named_room(row), row.get("master") is True
    if metric == "stated_room_count":
        return metric, row.get("family"), tuple(row.get("words") or ())
    if metric == "stated_room_area_m2":
        return metric, tuple(row.get("words") or ())
    if metric == "stated_setback_m":
        return metric, row.get("side")
    if metric == "stated_entrance_side":
        return metric, row.get("role") if row.get("role") in ENTRANCE_ROLES else "main"
    return (metric,)


def thing_of(row):
    """The room or the thing a row asks for, counts or refuses, whichever way it is written; None of any other row."""
    row = row.get("about") or row
    return row.get("key") or row.get("family") if row.get("metric") in ("stated_room_count", "stated_space_present", ABSENT_METRIC) \
        and True not in (row.get("master"), row.get("wc")) else None


def _value_of(row):
    return tuple(sorted(row["sides"])) if row.get("metric") in _SIDED else row.get("expected")


def _changes(new, row):
    """Whether a request's row asks other than ``row``: its value, for a room size the
    basis it says (review 30: «اجعل المطبخ 5.75 × 5.50 م على محاور الجدران» of a clear
    5.75 × 5.50 changed nothing, the numbers being equal), or for docks the counts by
    use it states («اجعلها 3 للاستلام و1 للشحن» of four docks)."""
    if _value_of(new) != _value_of(row):
        return True
    if row.get("metric") == LAND_AREA:
        return (new.get("max"), new.get("bound")) != (row.get("max"), row.get("bound"))
    if row.get("family") in _WC_FAMILIES and new.get("accessible_one") and not row.get("accessible_one"):
        return True
    if row.get("metric") == "stated_room_size_m" and new.get("basis_said"):
        return new.get("basis", "clear") != (row.get("basis") if row.get("basis") in BASIS_AR else "clear")
    return row.get("metric") == "stated_dock_count" and bool(dock_uses(new)) and dock_uses(new) != dock_uses(row)


# A size the request says is clear in words («صافي بين التشطيبات»، «صافيًا»), over plain()
# text: with the same numbers, a centreline row then becomes clear. A size said without
# a basis keeps the row's basis when its numbers do not change.
_CLEAR_SAID = re.compile(r"(?<!\w)(?:ال)?صاف(?:ي|يا|يه|ين)?(?!\w)|بين\s+(?:ال)?(?:تشطيبات|وجوه|اوجه)|\bclear\b")
_NOT_A_CLEAR_SIZE = re.compile(r"(?:ليس|ليست|غير|لا|not|ارتفاع\S*(?:\s+داخلي)?)\s*$")     # «بارتفاع صافي 3 م»


def _clear_said(low, start, end):
    clause = re.split(r"[،؛\n]|\.(?!\d)", low[end:], maxsplit=1)[0]
    text = low[start:end] + clause
    return any(not _NOT_A_CLEAR_SIZE.search(text[max(0, m.start() - 16):m.start()]) for m in _CLEAR_SAID.finditer(text))


def _entrance_requests(text, rows):
    """An edit request's entrance rows: «انقل المدخل من الشمال إلى الشرق» moves it to the
    east (the side after «إلى»), and «انقل مدخل الضيوف إلى الشرق» names the guests' door."""
    reader = _Reader(text)
    if not any(r.get("metric") == "stated_entrance_side" and r.get("role") == "guest" for r in rows):
        found = [m for m in _GUEST_REQUEST.finditer(reader.low) if not reader.negated(m.start("entry"), m.end())]
        if found and len({m.group("side") for m in found}) == 1:
            _entrance_row(reader, "guest", found[0].start("entry"), found[0].end(), _SIDE_KEY[found[0].group("side")])
            rows += reader.rows
    for row in rows:
        if row.get("metric") != "stated_entrance_side":
            continue
        end = len(normal(text[:(row.get("source_span") or {}).get("end", 0)])[0])
        to = _TO_SIDE.match(reader.low, end)
        if to:
            row["expected"] = _SIDE_KEY[to.group("side")]
            row["shown"] = SIDE_NAME[row["expected"]]


# «زد غرف النوم إلى 4»، «اجعل الحمامات 5»، «عدد المجالس: 2»: an edit request often names
# the kind first and its new total after it (a brief says «4 غرف نوم», which _counted
# reads). That total is his whole new count, even after «زد» or «أضف» (row "total"); a
# size is none («غرف النوم 4 × 4»، «عرض غرف النوم 4 م»).
_TOTAL_KINDS = (("bedroom", r"غرف\s+(?:ال)?نوم"), ("bathroom", r"(?:ال)?حمامات|دورات\s+(?:ال)?مياه"),
                ("majlis", r"(?:ال)?مجالس"), ("kitchen", r"(?:ال)?مطابخ"), ("living", r"(?:ال)?صالات"))
_TOTAL = re.compile(
    _B + r"[وف]?(?:عدد\s+)?(?P<noun>" + "|".join("(?:%s)" % p for _, p in _TOTAL_KINDS) + r")"
    + r"(?:\s+(?:الي|الى|ليصبح|لتصبح|ليكون|لتكون|يصير|تصير|يكون|تكون|سيكون|ستكون|يصبح|تصبح|سيصبح|ستصبح|to))?"
    + r"\s*[:=]?\s*" + COUNT + r"(?![\w])(?!\.\d)"
    + r"(?!\s*(?:[×xX*%]|م(?:تر)?(?:\s*(?:2|²))?(?![\w])|m(?![\w])))")
_DIMENSION_BEFORE = re.compile(r"(?:عرض|طول|مساح\S*|ارتفاع|مقاس\S*|حجم|ابعاد)\s+$")


def _count_totals(text, rows):
    """Adds an edit request's totals said after the kind («غرف النوم إلى 4») to ``rows``;
    a kind's other count rows give way to its total."""
    reader = _Reader(text)
    for m in _TOTAL.finditer(reader.low):
        noun = m.group("noun")
        family = next((f for f, p in _TOTAL_KINDS if re.fullmatch(p, noun)), None)
        n = _count(m.group("n"))
        if family is None or not n or reader.negated(m.start()) \
                or _DIMENSION_BEFORE.search(reader.low[max(0, m.start() - 16):m.start()]):
            continue
        reader.add("stated_room_count", m.start(), m.end(), _PLURAL[family], str(n), n, family=family,
                   level=reader.level_at(m.start()), total=True)
    kinds = {r["family"] for r in reader.rows}
    rows[:] = [r for r in rows if not (r.get("metric") == "stated_room_count" and r.get("family") in kinds)]
    rows += reader.rows


def request_rows(text):
    """The numbers an edit request states, read as the brief's are (extract); a
    size said with its old value first («من 4.5 × 4 إلى 5 × 4») is the new one,
    and a count said after its kind («غرف النوم إلى 4») a total (_count_totals)."""
    reader_text = text if isinstance(text, str) else ""
    rows = extract(reader_text, steps=True)
    low = plain(reader_text)
    _count_totals(reader_text, rows)
    _entrance_requests(reader_text, rows)
    for row in rows:
        if row.get("metric") not in _SIDED:
            continue
        span = row.get("source_span") or {}
        end = len(normal(reader_text[:span.get("end", 0)])[0])
        if row.get("metric") == "stated_room_size_m":
            row["basis_said"] = row.get("basis") == "centreline" or _clear_said(
                low, len(normal(reader_text[:span.get("start", 0)])[0]), end)
        to = _TO_SIZE.match(low, end)
        if to:
            a, b = float(to.group("a")), float(to.group("b"))
            if 0.5 <= a <= 1000 and 0.5 <= b <= 1000:
                row["sides"], row["expected"] = [a, b], round2(a * b)
                tail = row["shown"].split(" م", 1)[1] if " م" in row["shown"] else ""
                row["shown"] = _pair(a, b) + tail
    return rows


def _count_named(row, low, adding):
    """Whether an edit request names the things ``row`` counts: docks and parking
    for any change, a kind of room («غرفة نوم»، «حمام») only when it adds or removes."""
    metric = row.get("metric")
    if metric in _COUNT_SUBJECT:
        return bool(_COUNT_SUBJECT[metric].search(low))
    family = row.get("family")
    return adding and metric == "stated_room_count" and family in FAMILIES and bool(re.search(FAMILIES[family][1], low))


def _step_of(name, low):
    """+1 when the request adds the rooms ``name`` matches, -1 when it removes them, by
    the verb said last before each mention («احذف حمامًا وأضف غرفة نوم»); 0 when unclear."""
    signs = set()
    for m in re.finditer(name, low):
        added = [v.end() for v in _ADDS.finditer(low, 0, m.start())]
        removed = [v.end() for v in _REMOVES.finditer(low, 0, m.start())]
        if added or removed:
            signs.add(1 if max(added or [-1]) > max(removed or [-1]) else -1)
    return signs.pop() if len(signs) == 1 else 0


def _design_count(model, row):
    if row.get("metric") == "stated_parking_count":
        return _stalls(model)[1]
    if row.get("metric") == "stated_dock_count":
        return _docks_of(model)
    if row.get("metric") == "stated_room_count":
        return _measure(model, row, set(), "")[2]
    return None


def _follow_land(rows, asked, brief, changes):
    """«اجعل الأرض 20 × 25 م» after a brief that gave the land by its area alone: his newer word is
    its sides, so the row of its area becomes the row of its sides (in place); returns the brief."""
    new = [r for r in asked if r.get("metric") == "stated_plot_m"]
    at = next((i for i, r in enumerate(rows) if isinstance(r, dict) and r.get("metric") == LAND_AREA), None)
    if at is None or len({_value_of(r) for r in new}) != 1 or any(
            isinstance(r, dict) and r.get("metric") == "stated_plot_m" for r in rows):
        return brief
    row, new = rows[at], new[0]
    was, evidence = "مساحتها %s" % row.get("shown"), "%s: %s" % (new["label"], new["shown"])
    brief = brief + "\n" + "%s (بدل %s): %s" % (CHAT_LEAD, was, evidence)
    rows[at] = dict(new, id=row.get("id"), source_id=CHAT_SOURCE, evidence=evidence,
                    source_span={"start": len(brief) - len(evidence), "end": len(brief)})
    changes.append((new["label"], was, new["shown"]))
    return brief


# FB-04: «احذف المسبح»، «شيل القبو»، «بدون مصعد» in an edit request rule the thing out: the row
# about it becomes one the design must not draw (ABSENT_METRIC, ABSENT_ASKED), in place of a
# row that asked for it, or a row of its own. «أضف مسبح» after a brief that ruled the pool out
# asks for it now: the absence row gives way to the request's presence row, or for a storey
# (which no presence row holds) to the absence row lifted (expected 1, ABSENT_LIFTED).
ABSENT_LIFTED = "يُسمح به — كما في طلبك"
NOT_SAID = "لم يُذكر"


def _rows_of_thing(rows, key, low, ruled):
    """The places of the rows an edit that refuses ``key`` (``ruled``), or adds it, takes the place of. Of a brief read by
    pattern, the one row of the key. Of his list, every line of the thing when he now refuses it; when he adds it, each
    refusal of it, in the whole building or in the storey he names."""
    plain_row = lambda r: r.get("key") == key and r.get("metric") in ("stated_space_present", ABSENT_METRIC)
    at = [i for i, r in enumerate(rows) if isinstance(r, dict) and plain_row(r)][:1]
    if not any(isinstance(r, dict) and r.get("read_by") == READ_MARK for r in rows):
        return at
    out = []
    for i, r in enumerate(rows):
        thing = thing_of(r) if isinstance(r, dict) else None
        if thing != key and not (key == "majlis" and str(thing).startswith("majlis")):
            continue
        what = r.get("about") or r
        refuses = r.get("expected") == 0 or what["metric"] == ABSENT_METRIC and not what.get("expected")
        if ruled or refuses and (what.get("level") is None or plain(floor_name(what["level"])) in low):
            out.append(i)
    return out


def _follow_absence(rows, read, low, brief, changes, settled=()):
    """Applies an edit request's ruled-out and asked-for items to ``rows`` (in place),
    each said in a line added to ``brief``; returns the brief. A thing whose number the edit's own
    reply ``settled`` (the rows' ids) is not read again: «شيل المجلس الثاني» leaves one."""
    ruled = {r["key"]: r for r in read if r.get("metric") == ABSENT_METRIC}
    asked = {}
    if _ADDS.search(low):
        asked = {r["key"]: r for r in read if r.get("metric") == "stated_space_present"
                 and r.get("key") in _ABSENT_KIND and r["key"] not in ruled}
        # A bare majlis has no automatic presence row. Only a direct addition
        # reverses its exclusion, never a passing reference «أضف بابًا قرب المجلس».
        for m in ruled_mentions(low):
            if m[0] == "majlis" and m[3] == "asked" and m[0] not in ruled and any(
                    not low[a.end():m[1]].strip() for a in _ADDS.finditer(low, 0, m[1])):
                asked["majlis"] = {"metric": "stated_space_present", "key": "majlis", "label": "المجلس",
                                    "expected": 1, "shown": "موجود"}
            if m[3] == "asked" and _ABSENT_KIND[m[0]] == "storey" and m[0] not in ruled:
                asked.setdefault(m[0], None)
    ids = {r.get("id") for r in rows if isinstance(r, dict)}
    for key, request in list(ruled.items()) + list(asked.items()):
        places = _rows_of_thing(rows, key, low, key in ruled)
        if any(id(rows[i]) in settled for i in places):
            continue
        at = places[0] if places else None
        row = rows[at] if at is not None else None
        if key in ruled:
            if len(places) == 1 and row.get("metric") == ABSENT_METRIC and not row.get("expected") and row.get("level") is None:
                continue                      # already ruled out
            new = {"metric": ABSENT_METRIC, "key": key, "label": _ABSENT_LABEL[key], "expected": 0,
                   "shown": ABSENT_ASKED}
        else:
            if row is None or row.get("read_by") != READ_MARK and (row.get("metric") != ABSENT_METRIC or row.get("expected")):
                continue                      # the brief did not rule it out: nothing to lift
            if request is None:
                new = {"metric": ABSENT_METRIC, "key": key, "label": _ABSENT_LABEL[key], "expected": 1,
                       "shown": ABSENT_LIFTED}
            else:
                new = {k: v for k, v in request.items() if k not in ("id", "source_span", "evidence")}
        label = str(new.get("label") or _ABSENT_LABEL[key])
        evidence = "%s: %s" % (label, new["shown"])
        was_shown = "، ".join(dict.fromkeys(str(rows[i]["label"] if rows[i].get("told") else rows[i].get("shown") or rows[i].get("expected"))
                                            for i in places)) or NOT_SAID
        brief = brief + "\n" + ("%s (بدل %s): %s" % (CHAT_LEAD, was_shown, evidence) if row is not None
                                else "%s: %s" % (CHAT_LEAD, evidence))
        if row is not None:
            rid = row.get("id")
        else:
            rid, n = "chat-space-absent", 1
            while rid in ids:
                n += 1
                rid = "chat-space-absent-%d" % n
        ids.add(rid)
        new.update(id=rid, source="requested", source_id=CHAT_SOURCE, confirmed=True, evidence=evidence,
                   source_span={"start": len(brief) - len(evidence), "end": len(brief)})
        if row is not None:
            rows[:] = [new if i == at else r for i, r in enumerate(rows) if i == at or i not in places]
        else:
            rows.append(new)
        changes.append((label, was_shown, new["shown"]))
    return brief


# GM 2026-12-15 (FB-04 round 3): «أضف دور ثالث» after «بدون دور ثالث» is his newer word. The
# cap gives way to it (lifted): the review says so with both his words (cap_note), and the
# version is not blocked against his own request. Round 5 (decision 3): only a verb of adding or
# raising at the head of its clause lifts it («أضف دور رابع»، «زد عدد الأدوار إلى 4»، «ارفعها إلى
# 4 أدوار»); a count or a storey asked for otherwise («اجعلها 4 أدوار»، «نبيها 4 أدوار»، «نبي دور
# ثالث») is asked about (round 3, decision 2): the review notes both, and holds the design to
# neither. A question, a complaint or a step down («ليش صارت 4 أدوار؟»، «التصميم طلع 4 أدوار وهذا
# غلط»، «قللها من 4 أدوار إلى 3») and a storey named in what he says of it («نبي الدور الثالث يكون
# سطح بس») do neither. A count at or under the cap answers a count asked about before. A cap he
# states in an edit («ما نبي دور ثالث»، «احذف الدور الثالث») is kept as «بدون قبو» in an edit is:
# a row of its own in place of a lower one, or of a count of his above it.
LEVEL_CAP_LIFTED = "بلا حد أعلى — كما في طلبك الأحدث «%s»"
_ADDED_STOREY = re.compile(r"[^\S\n]+(?:(?:لي|لنا|كمان|ايضا|زياده|اضافي)[^\S\n]+)*$")
_WANTS_STOREY = re.compile(r"(?:^|[\s،.؛])[وف]?(?:اضف|ضف|ضيف|ضيفوا|ضيفو|اضيفوا|زد|زيد|زود|زيدوا|اضافه|زياده|add"
                           r"|نبي|ابي|نبغي|نبغا|ابغي|ابغا|نريد|اريد|ودنا|ودي|بدنا|بدي|نحتاج|احتاج|ابا|نبا)(?![\w])")
# Round 6 (GM 2026-12-15, decision 12): «أبي/نبي/نبغى تضيف/نضيف/تزيد/نزيد دور ثالث» is a verb of adding too.
_RAISE = re.compile(r"[^\S\n]*(?:(?:لو[^\S\n]+سمحت|من[^\S\n]+فضلك|الرجاء|رجاء)[^\S\n]+)?[وف]?"
                    r"(?:(?:اضف|ضف|ضيف|اضيف|زد|زيد|ارفع|زود|add|raise)(?:وا|و)?"
                    r"|(?:ا?بي|نبي|ا?بغي|ا?بغا|نبغي|نبغا|نريد|اريد|ودي|ودنا|ابيك|ابغاك|نبيك|نبغاك)[^\S\n]+"
                    r"[تن](?:ضيف|زيد|زود|رفع)(?:ون)?)(?:ها|ه|لي|لنا)?(?!\w)")
_NEVER_MORE = re.compile(r"[؟?]|(?<!\w)(?:ليش|ليه|لماذا|لمذا|كيف|غلط|خطا|ما[^\S\n]*طلبت|ما[^\S\n]*طلبنا|قلل|نزل|خفض|احذف"
                         r"|حذف|شيل)(?:ها|ه|وا|و|وها)?(?!\w)")
_STOREY_SAID_ONLY = re.compile(r"(?:[^\S\n]+(?:لي|لنا|كمان|ايضا|زياده|اضافي|بعد|من فضلك|لو سمحت))*[^\S\n]*$")
_STOREYS_TO = re.compile(r"(?:ادوار|طوابق)[^\S\n]+(?:الي|ل|ليصبح|لتصبح|ليكون|لتكون|يصير|تصير|يكون|تكون|يصبح|تصبح)"
                         r"[^\S\n]*(?P<n>\d{1,2}|" + _WORD + r")(?!\w)")
_CLAUSE_START = re.compile(r"[^.،,؛;!؟?\n]*$")
_EDIT_CLAUSE_END = re.compile(r"[.،,؛;!؟?\n]")


def _clause_at(low, at):
    """(from, to) of the clause of ``low`` that holds ``at``: from after the mark before it to the next."""
    a = at - len(_CLAUSE_START.search(low, 0, at).group(0))
    b = _EDIT_CLAUSE_END.search(low, at)
    return a + len(low[a:at]) - len(low[a:at].lstrip()), (b.start() if b else len(low))


def _more_storeys(low, n):
    """(how, start, end) in an edit's plain ``low`` of his asking for more storeys than ``n``
    (see above): how "lift" (a verb of adding or raising heads its clause) or "ask"; None when
    he asks for none, or asks, complains or steps down."""
    if _NEVER_MORE.search(low):
        return None
    for m in _CAP_STOREY.finditer(low):
        if _CAP["ordinals"][m.group(1)] < n or said_state(low, m.start(), m.end()):
            continue
        a, b = _clause_at(low, m.start())
        head = _RAISE.match(low, a)
        if head and head.end() <= m.start() and _ADDED_STOREY.match(low[head.end():m.start()] or " "):
            return "lift", a, m.end()       # «أضف دور ثالث», not «أضف غرفة نوم في الدور الثالث»
        verbs = [v for v in _WANTS_STOREY.finditer(low, a, m.start()) if _ADDED_STOREY.match(low[v.end():m.start()] or " ")]
        if verbs and _STOREY_SAID_ONLY.match(low[m.end():b]):
            v = verbs[-1]
            return "ask", v.start() + len(v.group(0)) - len(v.group(0).lstrip(" \t\n،.؛")), m.end()
    counts = [(c[1], c[2], c[0]) for c in level_cap(low)["counts"]]
    counts += [(m.start(), m.end(), _count(m.group("n"))) for m in _STOREYS_TO.finditer(low)
               if not said_state(low, m.start(), m.end())]
    for c, d, k in sorted(counts):
        if type(k) is int and k > n:
            a, _ = _clause_at(low, c)
            return ("lift" if _RAISE.match(low, a) else "ask"), a, d
    return None


def _cut_words(text, limit=80):
    """``text`` on one line, cut at a word boundary to at most ``limit`` characters («…» after
    it), never inside a word (FB-04 round 5, decision 5). brief-program.mjs cutWords cuts alike."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    head = text[:limit + 1]
    head = head[:head.rfind(" ")] if " " in head else text[:limit]
    return head.rstrip("،,.؛;:") + "…"


def _follow_level_cap(rows, said, low, read, brief, changes):
    """Applies an edit request's storeys to the LEVEL_MAX_METRIC row in ``rows`` (in place);
    returns the brief, with a line for a cap the edit lifts or states."""
    at = next((i for i, r in enumerate(rows) if isinstance(r, dict) and r.get("metric") == LEVEL_MAX_METRIC), None)
    row = rows[at] if at is not None else None
    where = normal(said)[1]
    words = lambda a, b: said[where[a]:where[b - 1] + 1].strip()
    held = row is not None and not row.get("lifted") and type(row.get("expected")) is int
    caps = level_cap(low)["caps"]
    if caps:
        n, a, b = min(caps)
        if held and row["expected"] <= n:
            return brief                        # no more than the cap he holds already
        shown = level_max_shown(n, words(a, b))
        evidence = "%s: %s" % (LEVEL_MAX_LABEL, shown)
        over = next((i for i, r in enumerate(rows) if _his_count(r) and r["expected"] > n), None)
        if at is None and over is not None:
            at, row = over, rows[over]          # «احذف الدور الثالث» from «فيلا 4 أدوار»: the count gives way
        was_shown = (level_max_kept(row["expected"]) if held else str(row.get("shown") or row.get("expected"))
                     if row is not None else NOT_SAID)
        brief = brief + "\n" + ("%s (بدل %s): %s" % (CHAT_LEAD, was_shown, evidence) if row is not None
                                else "%s: %s" % (CHAT_LEAD, evidence))
        ids = {r.get("id") for r in rows if isinstance(r, dict)}
        new = {"id": row.get("id") if row is not None else "chat-level-max" if "chat-level-max" not in ids
               else "chat-level-max-%d" % len(ids), "metric": LEVEL_MAX_METRIC, "label": LEVEL_MAX_LABEL,
               "expected": n, "shown": shown, "said": _cut_words(words(a, b)), "source": "requested",
               "source_id": CHAT_SOURCE, "confirmed": True, "evidence": evidence,
               "source_span": {"start": len(brief) - len(evidence), "end": len(brief)}}
        if row is not None:
            rows[at] = new
            rows[:] = [r for i, r in enumerate(rows) if i == at or not (_his_count(r) and r["expected"] > n)]
        else:
            rows.append(new)
        changes.append((LEVEL_MAX_LABEL, was_shown, shown))
        return brief
    if not held:
        return brief
    n = row["expected"]
    more = _more_storeys(low, n)
    if more and more[0] == "ask":
        if not row.get("conflict"):           # asked about, never decided alone (round 3, decision 2)
            rows[at] = dict(row, conflict=n + 1, asked=_cut_words(words(*more[1:])), asked_in="chat")
        return brief
    if more:
        asked = _cut_words(words(*more[1:]))
        shown = LEVEL_CAP_LIFTED % asked
        evidence = "%s: %s" % (LEVEL_MAX_LABEL, shown)
        was_shown = "%s على الأكثر" % storeys_said(n)
        brief = brief + "\n" + "%s (بدل %s): %s" % (CHAT_LEAD, was_shown, evidence)
        was = row.get("said") if row.get("source_id") == CHAT_SOURCE else row.get("evidence")
        rows[at] = {"id": row.get("id"), "metric": LEVEL_MAX_METRIC, "label": LEVEL_MAX_LABEL, "expected": None,
                    "lifted": True, "was": _cut_words(was), "was_max": n, "was_in": "chat" if row.get("source_id") == CHAT_SOURCE
                    else "brief", "asked": asked, "shown": shown, "source": "requested", "source_id": CHAT_SOURCE,
                    "confirmed": True, "evidence": evidence,
                    "source_span": {"start": len(brief) - len(evidence), "end": len(brief)}}
        changes.append((LEVEL_MAX_LABEL, was_shown, shown))
        return brief
    counts = [r for r in read if _his_count(r)]
    if row.get("conflict") and len({r["expected"] for r in counts}) == 1 and counts[0]["expected"] <= n:
        rows[at] = {k: v for k, v in row.items() if k not in ("conflict", "asked", "asked_in")}
    return brief


# FB-04 round 6 (GM 2026-12-15, decision 10): an item an edit leaves unclear («لا تحط المسبح ورا
# المجلس»، «ما نبي الدور الثالث وسط البيت») changes no row, and is said: a line of the version's brief
# (CHAT_UNCLEAR) the review gives as a note (edit_notes), in his words. A reason he gives («احذف
# المسبح لأنه مكلف») is cut off (_tail): the item is taken away. The notes of an edit belong to the
# version it makes: the next edit drops them.
CHAT_UNCLEAR = CHAT_LEAD + " (لم يتضح): "
_CHAT_UNCLEAR_LINE = re.compile(r"\n" + re.escape(CHAT_UNCLEAR) + r"[^\n]*")
_EDIT_UNCLEAR = ("طلبتَ في تعديلك «%s»، ولم يتضح هل «%s» مستبعد%s%s أم مطلوب%s%s؛ لم يُغيّر ACS بسببه شيئًا في "
                 "المراجعة. اكتب «احذف %s» أو «أبقِ %s» في تعديل جديد. هذه ملاحظة لا تمنع الاعتماد.")
_EDIT_LEVEL_UNCLEAR = ("طلبتَ في تعديلك «%s»، ولم يتضح هل «%s» مستبعد%s أم مطلوب%s؛ لم يطبّق ACS بسببه حدًّا "
                       "لعدد الأدوار. اكتب عدد الأدوار الذي تريده في تعديل جديد. هذه ملاحظة لا تمنع الاعتماد.")


_EDIT_NUMBER_UNCLEAR = ("طلبتَ في تعديلك «%s»، ولم يتضح العدد الذي تريده؛ بقي طلبك «%s» كما هو في المراجعة. اكتب العدد وحده في "
                        "تعديل جديد. هذه ملاحظة لا تمنع الاعتماد.")
_EDIT_NUMBER_APART = ("طلبتَ في تعديلك «%s»، والعدد يختلف في التصميم من مكان إلى آخر؛ بقي طلبك «%s» كما هو في المراجعة. اكتب العدد الذي "
                      "تريده في تعديل جديد. هذه ملاحظة لا تمنع الاعتماد.")
_EDIT_NUMBER_OF_NONE = ("طلبتَ في تعديلك «%s»، ولم يتضح أي طلب من طلباتك السابقة يقصده العدد؛ بقيت كلها كما هي في المراجعة. اكتب الشيء "
                        "مع عدده في تعديل جديد. هذه ملاحظة لا تمنع الاعتماد.")
_EDIT_NUMBER_NOT_DONE = ("طلبتَ في تعديلك «%s»، ولم نجد ذلك في التصميم الجديد؛ بقي طلبك «%s» كما هو في المراجعة. اكتب التعديل "
                         "مرة أخرى إن كنت ما زلت تريده. هذه ملاحظة لا تمنع الاعتماد.")


def _edit_unclear(said, low, followed=()):
    """The notes of what the edit ``said`` (plain ``low``) leaves unclear (see above), at most four; none of a kind
    whose line has ``followed`` it."""
    where = normal(said)[1]
    words = lambda a, b: said[where[a]:where[b - 1] + 1].strip()
    mentions = ruled_mentions(low)
    asked = {m[0] for m in mentions if m[3] == "asked"}
    out, seen = [], set()
    for key, start, end, state, a, b in mentions:
        if state != "unclear" or key in seen or key in asked or key in followed:
            continue
        seen.add(key)
        word = words(start + 1 if low.startswith("و", start) else start, end)
        also, about = _unclear_words("said" if b > end else "joined")
        ending = "ة" if _feminine(key) else ""
        out.append(_EDIT_UNCLEAR % (_cut_words(words(a, b)), word, ending, also, ending, about, word, word))
    for a, b, wa, wb in level_cap(low)["unclear"][:1]:
        also, about = _unclear_words("said" if b > wb else "joined")
        out.append(_EDIT_LEVEL_UNCLEAR % (_cut_words(words(a, b)), words(wa, wb), also, about))
    return out[:4]


def edit_notes(brief):
    """The notes of what the edit that made this version left unclear (CHAT_UNCLEAR lines of ``brief``)."""
    if not isinstance(brief, str):
        return []
    return [line[len(CHAT_UNCLEAR):] for line in brief.split("\n") if line.startswith(CHAT_UNCLEAR)]


# A request can introduce a requirement the original description never gave.
# Use the same reader and checks as an existing row. Require an instruction at
# the head of its clause: a room mentioned as a landmark is not a new demand.
_CHAT_WANT = re.compile(
    r"^[^\w]*[وف]?(?:اريد|نريد|ابي|نبي|ابغي|ابغا|نبغي|نبغا|ودي|ودنا|بدي|بدنا|احتاج|نحتاج|مطلوب|"
    r"اجعل(?:ها)?|خل(?:ي|ها|يها)?|حط|ضع|اضف|ضف|زد|زيد|زود|make|add|i want|i need)(?!\w)\s*[:=]?\s*")
_CHAT_UNCERTAIN = re.compile(r"[؟?]|(?<!\w)(?:او|هل|ربما|ممكن|اختياري\w*|تقريبا?|or|maybe|optional)(?!\w)")
_CHAT_LOCAL = re.compile(r"(?<!\w)[وف]?(?:[بل]?(?:ال)?|لل)(?:شقه|دور|طابق|وحده|flat|unit|floor|apartment)(?!\w)")
_CHAT_LANDMARK = re.compile(r"(?<!\w)(?:قرب|بجانب|بجوار|حول|مجاور\w*|بالقرب|بين|امام|خلف|near|beside|around)(?!\w)")
_CHAT_EXTRA = re.compile(r"(?<!\w)(?:اضافي\w*|زياده|اخري|additional|extra|more)(?!\w)")
_CHAT_COUNTS = ("stated_room_count", "stated_parking_count", "stated_dock_count")
_CHAT_BREAK = re.compile(r"[\n،,؛;!?؟]|(?<!\d)\.|\.(?!\d)|[ \t](?=و(?:[اأ]ريد|[اأ]حتاج|[اأ]ضف|اجعل|ضع|خل)(?!\w))")


def _chat_clause(said, row):
    """The original clause naming this value, including the target of «من … إلى …»."""
    span = row.get("source_span") or {}
    start, end = span.get("start"), span.get("end")
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(said):
        return "", ""
    a = max((m.end() for m in _CHAT_BREAK.finditer(said, 0, start)), default=0)
    stop = _CHAT_BREAK.search(said, end)
    b = stop.end() if stop and stop.group() in "؟?" else stop.start() if stop else len(said)
    return said[a:b].strip(), plain(said[a:start]).lstrip()


def _chat_scoped(row, clause):
    """A count or dimension local to one unit is not a building-wide request."""
    metric = row.get("metric")
    if metric in _CHAT_COUNTS and (_EACH.search(clause) or _CHAT_EXTRA.search(clause)):
        return True
    return (metric in _CHAT_COUNTS + ("stated_room_size_m", "stated_room_area_m2")
            and bool(_PER_FLAT.search(clause) or _CHAT_LOCAL.search(clause)))


def _new_chat_rows(rows, asked, read, said, brief):
    """Keep a clear first instruction in its owner's own words. No count inferred
    from the candidate and no relative addition interpreted as a total. A first
    request has no previous value to replace in the model's change summary."""
    held = [r for r in rows if isinstance(r, dict)]
    ids = {r.get("id") for r in held}
    quotes = {}
    disputed = {key for key, _, _, state, *_ in ruled_mentions(plain(said)) if state in ("ruled", "unclear")}
    for new in read:
        metric = new.get("metric")
        presence = metric == "stated_space_present"
        if presence:
            key = new.get("key")
            if not key or key in disputed or any(r.get("key") == key and not (      # refused in another storey alone
                    r.get("metric") == ABSENT_METRIC and r.get("level") is not None) for r in held) or (
                    key == "pool" and any(r.get("metric") == "stated_pool_size_m" for r in read)):
                continue
        elif new not in asked or any(_subject(r) == _subject(new) for r in held) or sum(
                _subject(r) == _subject(new) for r in asked) != 1:
            continue
        quote, before = _chat_clause(said, new)
        low = plain(quote)
        if not _CHAT_WANT.match(low) and not (new.get("total") and not before):
            continue
        if (_CHAT_UNCERTAIN.search(low) or _REMOVES.search(low) or _chat_scoped(new, low)
                or _CHAT_LANDMARK.search(before) or metric == "stated_pool_size_m" and "pool" in disputed):
            continue
        if presence and (not _CHAT_WANT.fullmatch(before) or before.strip() in ("اجعل", "خل", "خلي")):
            continue
        # A room's clear height after its dimensions is not the building's.
        if metric == "stated_clear_height_m" and not _CHAT_WANT.fullmatch(before.removesuffix("ال")):
            continue
        if metric in _COUNT_SUBJECT and _ADD_REMOVE.search(low):
            continue
        if metric in ("stated_plot_m", LAND_AREA) and any(
                r.get("metric") in ("stated_plot_m", LAND_AREA, "site_width_m", "site_depth_m") for r in held):
            continue
        if quote not in quotes:
            brief += "\n" + CHAT_LEAD + ": " + quote
            quotes[quote] = len(brief) - len(quote)
        start = quotes[quote]
        base = "chat-" + metric.removeprefix("stated_").replace("_", "-")
        rid, n = base, 1
        while rid in ids:
            n += 1
            rid = "%s-%d" % (base, n)
        ids.add(rid)
        saved = {k: v for k, v in new.items() if k not in ("total", "basis_said")}
        saved.update(id=rid, source_id=CHAT_SOURCE, evidence=quote,
                     source_span={"start": start, "end": start + len(quote)})
        held.append(saved)
        rows.append(saved)
    if quotes:
        rows[:] = [r for r in rows if not (isinstance(r, dict) and r.get("metric") == NONE_STATED)]
    return brief


NOW_ASKED = "كما طلبتَ في تعديلك"


# What his written edit asks for the number of a line of his list is read by the AI that makes the edit: its request shows
# it the lines, numbered (his_lines), and its reply says of each he speaks of what he settled on (meta.chat_outcome.lines:
# {"line": 2, "to": 4, "quote": "لا خلوها 4"}; "by" for more or fewer; "same", "part" for some of what the line covers,
# null where it is not clear). No rule here reads his sentence for its meaning: nine lists of words were each beaten by the
# next ordinary wording (rv10a). The code holds the answer to his words (the quote stands in them, the number in the quote,
# and neither speaks of another line) and to the plan; what does not hold leaves his line as it was, and a note says so.
def _counted_in_places(row):
    """(what a line of his list counts, its key in _ASK_COUNTS, his words for it) where the plan can be counted for it in the
    places the line names («4 غرف نوم في كل شقة»، «موقفان»), or None."""
    if row.get("read_by") != READ_MARK:
        return None
    if row.get("metric") == "stated_parking_count":
        return row, "stall", _COUNT_SUBJECT["stated_parking_count"]
    want = row.get("least")
    metric, family = (want.get("metric"), want.get("family")) if isinstance(want, dict) else (None, None)
    if metric == "stated_parking_count":                   # «8 مواقف في الدور الأرضي»، «موقفان للضيوف»
        return want, "stall", _COUNT_SUBJECT[metric]
    if metric == "stated_units_per_level" and not want.get("words"):
        return want, "unit", re.compile(r"(?:ال|لل|ل)?(?:شق(?:ه|ق|تين|تان)|في?ل(?:ا|ه|ل|تين|تان))(?!\w)")
    if metric == "stated_room_count" and family in _ASK_COUNTS and family in FAMILIES:
        return want, family, _thing_said(family)
    return None


@functools.lru_cache(maxsize=None)
def _thing_said(family):
    """His words for the rooms of a family: as a plan names them, and as they are counted («مكاتب»، «مكتبين»)."""
    import acs_facts as FACTS
    forms = {re.sub(r"\s+واحده?$", "", FACTS.said(form).low) for form in _ASK_COUNTS[family]}
    forms |= {re.sub(r"^(\w+?)(?:ا|ان)(?=\s|$)", r"\1ين", form) for form in [FACTS.said(_ASK_COUNTS[family][1]).low]}
    drawn = [FAMILIES[family][1]] if family in FAMILIES else []      # «دورة مياه للزوار»: counted, and no family of its own
    return re.compile("|".join([*map(re.escape, sorted(forms, key=len, reverse=True)), *drawn]))


def _his_counts(rows):
    """[(place in ``rows``, the row, what it counts, its key in _ASK_COUNTS, his words for it)] of the lines of a list the AI read whose number
    a written edit may change, in their order: the numbers his_lines gives them are their places here, from 1."""
    out = []
    for at, row in enumerate(rows or ()):
        if not isinstance(row, dict) or row.get("read_by") != READ_MARK:
            continue
        thing = _counted_in_places(row)
        if thing:
            out.append((at, row, *thing))
        elif row.get("metric") == "stated_room_count" and type(row.get("expected")) is int and row.get("family") in _ASK_COUNTS:
            out.append((at, row, row, row["family"], _thing_said(row["family"])))
    # «غرفة نوم رئيسية و3 غرف نوم»: four in the plan (acs_facts._sure), and his own number of this line is three.
    masters = Counter()
    for _, row, want, *_ in out:
        if _of_masters(row) is True:
            masters[_same_place(want)] += want["expected"]
    return [(at, row, {**want, "expected": want["expected"] - masters[_same_place(want)], "beside": masters[_same_place(want)]}, *rest)
            if _of_masters(row) is False and 0 < masters[_same_place(want)] < want["expected"] else (at, row, want, *rest) for at, row, want, *rest in out]


def _of_masters(row):
    """True of a line that counts master bedrooms, False of the bedrooms told beside one, else None."""
    about = row.get("about") if isinstance(row.get("about"), dict) else {}
    return about.get("master", row.get("master"))


def _for_whom(row):
    """Whose part of a thing a line that is only told speaks of, in his words («موقفان للسيارات («للضيوف»)»), else ""."""
    found = re.search(r"\(«([^»]*)»\)", str(row.get("label") or ""))
    return found[1] if found else ""


def _gives_way(row, newer, rows, low):
    """Whether his older line of a part («حمام للضيوف»، «غرفة رئيسية») is one his newer word speaks of: the same part, or
    none left of the whole thing («بدون مكاتب» takes «مكتبان للموظفين» along). The reply turns a number itself; of any other
    line («صالة العائلة 5 في 6»، «بلا مواقف في الدور الأرضي») his sentence speaks of the part it names, or of the one there is."""
    about, now = row["about"], newer.get("about") or newer
    if any((about.get(mark) is True) != (now.get(mark, newer.get(mark)) is True) for mark in ("master", "wc")):
        return False                                       # «دورة مياه في الدور الأرضي» beside «4 حمامات», too
    if about.get("scope") == "flat" and now.get("scope") != "flat" and newer.get("metric") != ABSENT_METRIC and newer.get("expected") != 0:
        return False                                       # «موقفان لكل شقة» beside «25 موقف»
    part = now.get("part") is True
    if part == (about.get("part") is True) or not part and (newer.get("metric") == ABSENT_METRIC or newer.get("expected") == 0):
        return True
    if part or about["metric"] not in _FOLLOWED or about["metric"] in ("stated_room_count", "stated_units_per_level") or (
            _counted_in_places(row) and not (row.get("least") or {}).get("everywhere")):      # «بدون مواقف», and no storey named
        return False
    if _for_whom(row):
        return _names_part(row, low)
    return newer.get("source_id") == CHAT_SOURCE and 1 == sum(
        isinstance(r, dict) and isinstance(r.get("about"), dict) and _subject(r["about"]) == _subject(about) for r in rows)


def _names_part(row, low):
    """Does he name the part of ``row`` («النساء»، «للضيوف») in his words ``low``?"""
    named = {re.sub(r"^(?:و|ب|ل)?(?:ال|لل|ل)?", "", word) for word in re.findall(r"\w+", _flat(_for_whom(row)))}
    return any(len(word) > 2 and re.search(r"(?<!\w)(?:و|ب|ل)?(?:ال|لل|ل)?" + re.escape(word) + r"(?!\w)", _flat(low)) for word in named)


def _follow_sizes(rows, asked, brief, changes):
    """«خل مجلس النساء 3 في 3»: his newer size of a room he named stands on that room's own line, and the other named rooms of
    the kind keep theirs. Returns the brief, what he asks beside that, and the lines that are turned."""
    turned = set()
    for at, row in enumerate(rows):
        about, least = (row.get("about"), row.get("least")) if isinstance(row, dict) and row.get("read_by") == READ_MARK else (None, None)
        if not isinstance(about, dict) or not isinstance(least, dict) or least.get("metric") != "stated_room_size_m" or not _for_whom(row):
            continue
        mine = [a for a in asked if _subject(a) == _subject(about) and _names_part(row, str(a.get("evidence") or ""))]
        was = _pair(*least["sides"]) if len(mine) == 1 else None
        if not was or was not in str(row.get("label")):
            continue
        new = mine[0]
        now = row["label"].replace(was, _pair(*new["sides"]), 1)
        asked = [a for a in asked if a is not new]
        if list(new["sides"]) == list(least["sides"]) and not isinstance(row.get("taken"), str):
            turned.add(id(row))
            continue
        brief = brief + "\n" + "%s (بدل %s): %s" % (CHAT_LEAD, row["label"], now)
        rows[at] = {**{k: v for k, v in row.items() if k not in ("taken", "proposed", "proposed_reason", "proposed_also", "accepted", "open", "unmeasured")},
                    "source": "requested", "source_id": CHAT_SOURCE, "confirmed": True, "label": now, "shown": NOW_ASKED, "evidence": now,
                    "source_span": {"start": len(brief) - len(now), "end": len(brief)},
                    "least": {**least, "sides": list(new["sides"]), "expected": new["expected"], "basis": new.get("basis", "clear"), "shown": new["shown"]}}
        turned.add(id(rows[at]))
        changes.append(("المقاس", "«%s»" % row["label"], "«%s»" % now))
    return brief, asked, turned


def _stalls_by_place(counted):
    """{(the storey, the name without its number): the stalls drawn there} of car_stalls: «انقل موقفين من الأرضي إلى القبو» and
    «زد مواقف الضيوف اثنين» leave the number of all stalls as it was."""
    out = Counter()
    for storey, name, drawn, _ in counted["places"]:
        out[storey, re.sub(r"[\W\d_]+", " ", name or "").strip()] += drawn
    return out


def _names_place(row, text):
    """Does he name the storey or basement of ``row`` in ``text``?"""
    from acs_storey_names import BASEMENT_ASKED, _plain
    if (row.get("about") or {}).get("scope") == "basement":
        return bool(BASEMENT_ASKED.search(_plain(text)))
    place = _flat(str(row.get("label") or "").split(" (")[0]).rpartition(" في ")[2].split()      # «… في الدور الأرضي («للسكان»)»
    return bool(place) and bool(re.search(r"(?<!\w)[وف]?" + re.sub(r"^ال", "(?:[بك]?ال|لل)", re.escape(place[-1])) + r"(?!\w)", _flat(text)))      # «بالأرضي» too


def _none_there(row, places):
    """The plan draws every stall somewhere else: none in the basement, or none outside it for a line of the ground floor."""
    from acs_storey_names import BASEMENT_ASKED, _plain
    about, below = row.get("about") or {}, {bool(BASEMENT_ASKED.search(_plain(" ".join(place)))) for place, n in places.items() if n}
    return about.get("scope") == "basement" and True not in below or about.get("level") == 0 and False not in below


_STALLS_ALONE = re.compile(r"(?:(?:موقف|مواقف)(?!\w)\s*)?(?:(?:لل)?سيار(?:ات|ه)(?!\w))?\W*")
_THEM = re.compile(r"(?<!\w)[وف]?(?:خل|اجعل)\w*ها(?!\w)")


def _of_the_whole(row, want, said, model):
    """«أبي 12 موقف سيارات» beside «موقف لكل شقة»، «موقفان للضيوف» or «بلا مواقف في القبو»: is his edit the number of all stalls and
    nothing else? Of any other sentence («أضف 4 مواقف للزوار»، «أبي 4 مواقف في القبو») he is asked for the number alone."""
    if want is row or want["metric"] != "stated_parking_count":
        return False
    if want.get("expected") and not (_for_whom(row) or (row.get("about") or {}).get("scope") == "flat"):
        return False
    low, stands = _numbers_at(_flat(said))
    asks, total = _CHAT_WANT.match(low), [r.get("expected") for r in request_rows(said) if r.get("metric") == "stated_parking_count"]
    try:
        homes = len(_places(model, row["about"]) or ()) if row["about"].get("scope") == "flat" else 1
    except (KeyError, TypeError, ValueError, IndexError):
        homes = 1
    return (len(stands) == len(total) == 1 and total[0] in stands[0][2]      # the line he would get has his number: «خمسة عشر» is no 10
            and total[0] >= want.get("expected", 0) * homes                  # «أبي 3 مواقف» beside «موقفان لكل شقة» of 3 flats: 3 for each?
            and bool(asks) and asks.end() == stands[0][0] and bool(_STALLS_ALONE.fullmatch(low, stands[0][1]))
            and bool(_COUNT_SUBJECT["stated_parking_count"].search(low)) and not _ADD_REMOVE.search(low) and not _THEM.search(low))


def _same_place(want):
    return want.get("scope"), want.get("level")


def _forms(n, kind):
    """The ways a line of his list says ``n`` of a kind, the longest first: «غرفتا نوم رئيسيتان», «غرفتا نوم»."""
    import acs_facts as FACTS
    many = [_ASK_COUNTS[kind]] + [spec["forms"] for role, spec in {**FACTS.ROLES, **FACTS.KINDS}.items() if "forms" in spec
                                  and (role in FACTS.SPEC["homes"]["roles"] + ["flats"] if kind == "unit" else (spec.get("as") or {}).get("family") == kind)]
    out = [(text, forms) for forms in many for text in ([ar_count(n, *forms)] if n != 1 else [forms[0], re.sub(r"\s+واحده?ة?$", "", forms[0]), *["موقف سيارات"] * (kind == "stall")]) if n]
    return sorted(out, key=lambda one: -len(one[0]))


def _said_as(text, n, kind):
    """(from, to, the forms) of where ``text`` says ``n`` of the kind, or None."""
    for said, forms in _forms(n, kind):
        found = re.search(r"(?<!\w)" + re.escape(said) + r"(?!\w)", text)
        if found:
            return found.start(), found.end(), forms
    return None


def _words_after(row, kind, name, text):
    """What his own words say after the thing and ``text`` leaves out: «للموظفين», «نساء»."""
    import acs_facts as FACTS
    his = str(row.get("evidence") or "").split() if row.get("taken") is None else []
    low = [FACTS.said(word).low for word in his]
    found = name.search(" ".join(low)) or _rooms_kind(kind) and _A_ROOM.search(" ".join(low))      # «غرفتين للبنات»
    if not found:
        return ""
    bare = lambda word: re.sub(r"^(?:و?لل|و?ال|و)(?=\w{3})", "", word.strip("،,.؛:()«»"))
    there, out = {bare(word)[:4] for word in FACTS.said(" ".join([text, *_ASK_COUNTS[kind]])).low.split()}, []
    for word, plain_ in zip(his[" ".join(low)[:found.end()].count(" ") + 1:], low[" ".join(low)[:found.end()].count(" ") + 1:]):
        # «حمامين واحد للضيوف وواحد…», «مجلس للرجال ومجلس للنساء», «لا تقل عن»: what follows is not said of all of them.
        if re.fullmatch(r"[ولبف]*كل|علي|[ول]?[لم]ا|واحده?", plain_) or len(out) == 4 or FACTS.numbers(plain_) or name.match(bare(plain_)):
            break
        if len(bare(plain_)) > 2 and bare(plain_)[:4] not in there and plain_ != "ماستر":
            out.append(word.strip("،,.؛:"))
    return " ".join(out)


def his_line(row, want, kind, name):
    """One line of his list with its thing named, in the list's words and with his own where they drop them: «6 مكاتب للموظفين»,
    «مجلس نساء في كل شقة»، also where he took the design's number for it."""
    text, turned = row["label"] if isinstance(row.get("taken"), str) else understood(row), str(row.get("evidence") or "")
    if row.get("source_id") == CHAT_SOURCE and (_said_as(turned, want["expected"], kind) or turned.startswith("بلا ")):
        return turned                                      # as an edit worded it, not ACS's «على الأقل» for a count it cannot hold alone
    own, at = _words_after(row, kind, name, text), _said_as(text, want["expected"], kind)
    return text[:at[1]] + " " + own + text[at[1]:] if own and at else text


def _line_texts(counts, brief):
    """[(each line of _his_counts, his words around it)]: the words only where two lines of one thing are told alike
    («الشقة الشمالية 3 غرف نوم والجنوبية غرفتين»), else ""."""
    def around(row):
        start, end = ((row.get("source_span") or {}).get(key) for key in ("start", "end"))
        if not isinstance(brief, str) or type(start) is not int or type(end) is not int or brief[start:end] != row.get("evidence"):
            return ""
        stops = [at for at in (brief.find(c, end) for c in "،,؛.\n") if at >= 0]
        said = _cut_words(brief[max(brief.rfind(c, 0, start) for c in "،,؛.\n") + 1:min(stops, default=len(brief))], 120)
        return said if plain(said) != plain(row["evidence"]) and "«" not in said else ""
    lines = [his_line(row, want, kind, name) for _, row, want, kind, name in counts]
    alike = []
    for text, (_, _, want, kind, _) in zip(lines, counts):
        at = _said_as(text, want["expected"], kind)
        alike.append((kind, at[2][2], text[:at[0]] + text[at[1]:]) if at else (kind, text))      # «غرفة نوم رئيسية» is not «3 غرف نوم»
    return [(text, around(row) if alike.count(same) > 1 else "") for text, same, (_, row, *_) in zip(lines, alike, counts)]


def _listed(rows, brief):
    counts = _his_counts(rows)
    return counts, _line_texts(counts, brief)


def _shown_line(row, text, around):
    if isinstance(row.get("taken"), str):
        return "%s (ثم قُبل ما في التصميم: %s)" % (text, row["taken"])
    return text + " («%s»)" % around * bool(around)


def his_lines(requirements, brief):
    """The lines an edit's request shows the AI, in his list's words; none for a version whose brief no AI read."""
    if not read_by_ai(requirements):
        return []
    counts = _his_counts([dict(r) if isinstance(r, dict) else r for r in current_rows(requirements, brief)])
    return [_shown_line(row, *said) for (_, row, *_), said in zip(counts, _line_texts(counts, brief))]


def with_answers_named(reply, notes):
    """An edit's reply with what it says of his lines as answers_of has it, for the lines that ``notes`` showed the AI."""
    lines = [line for note in notes for line in note.get("his_lines") or ()]
    meta = reply.get("meta") if isinstance(reply, dict) else None
    said = meta.get("chat_outcome") if isinstance(meta, dict) else None
    if lines and isinstance(said, dict) and isinstance(said.get("lines"), list):
        said["lines"] = answers_of(said["lines"], lines)
    return reply


def answers_of(told, lines=()):
    """What an edit's reply says of his lines, made safe to keep: whole numbers and his words, a thing that is neither as an
    answer that is not clear. ``lines``: each gets the line it was given for («of»), since a kept result may be saved on a
    newer list, whose lines have other numbers."""
    def whole(value):
        value = int(value) if isinstance(value, str) and re.fullmatch(r"\d{1,3}", value) else value
        return value if type(value) is int and abs(value) < 10 ** 6 else None
    out = []
    for one in told[:80]:
        one = one if isinstance(one, dict) else {}
        line, of = whole(one.get("line")) or 0, one.get("of")
        of = lines[line - 1] if 1 <= line <= len(lines) else of if not lines and isinstance(of, str) else None
        out.append({"line": line, "quote": one["quote"] if isinstance(one.get("quote"), str) else "",
                    **{k: one[k] if one[k] in ("same", "part") else whole(one[k]) if type(one[k]) is int else None for k in ("to", "by") if k in one},
                    **({"of": of} if of else {})})
    return out


_NONE_LEFT = re.compile(r"(?<!\w)(?:بدون|بلا(?:ش|ه|ها)?|من\s+غير|ما|مو|لا|ولا|(?:احذف|شيل|شل|ازل|الغ|كنسل)(?:وا?|ي)?(?:ه|ها|هم)?)(?!\w)")
_MORE_OF = re.compile(r"(?<!\w)(?<!لا )(?<!ما )(?:[وف]?(?:س?[اتني])?(?:ضف|ضيف|زيد|زود|زد)\w*|[وف]?اضاف\w*)\s+(?:(?:لي|لنا|لهم|كمان|بعد|ايضا|فقط|بس)\s+)*")
_A_ROOM = re.compile(r"(?:ال)?غرف(?:ه|تين|تان|تي|تا)?(?!\w)")      # «٤ غرف», whatever rooms they are
_IN_ORDER = re.compile(r"(?<!\w)(?:ال)?(?:" + _ORDINALS + r")(?!\w)")      # «مجلس ثالث»
_OWN_LINE = re.compile(r"\n[^\n]*\btask:\S+\s*$")           # the line ACS writes under his words


def _flat(text):
    """His words as they are compared: plain letters, one blank between, no quotation marks."""
    import acs_facts as FACTS
    return " ".join(re.sub(r"[«»\"“”'‘’]", " ", FACTS.said(text or "").low).split())


def _numbers_at(low):
    """(``low``, [(where a number begins, where the next word does, its values)]). «غرف النوم 2» is no square metre."""
    import acs_facts as FACTS
    low = re.sub(r"(?<=\wم )2(?![\w.])", "02", low)
    return low, [(a, b + len(low[b:]) - len(low[b:].lstrip()), values) for a, b, values in FACTS.numbers(low)]


def _numbers_in(low):
    """Every number ``low`` says, «خمسًا» and «وحدة» too."""
    return {v for text in (low, re.sub(r"ا(?!\w)", "", low)) for _, _, values in _numbers_at(text)[1] for v in values} | {1 for _ in re.findall(r"(?<!\w)(?:واحده?|وحده)(?!\w)", low)}


def _rooms_kind(kind):
    return "غرف" in _ASK_COUNTS[kind][2]


def _together(low, a, name, other):
    """«خل الغرف والحمامات 3»: is the number at ``a`` said of both?"""
    low = low[:a].rstrip()
    ends = lambda at: any(found and found.end() == len(low) for found in [other.match(low, at)])
    return any(ends(at) for mine in name.finditer(low) for joined in [re.compile(r"\s+(و)(ال)?").match(low, mine.end())] if joined
               for at in (joined.start(1), joined.end(1), joined.end()))


def _said_of_another(low, n, kind, name, others):
    """Do the words ``low`` give the number ``n`` to a thing of another line of his list, and not to this one's? The thing after
    the number has it («الشقق 3 غرف»), then the one before it («الحمامات 3 للشقة»). Flats are also the place of the other things
    («للشقة»، «كل الشقق فيها ٤ غرف»): they are spoken of only where the number is theirs."""
    low, stands = _numbers_at(low)
    stands, others, rooms = [(a, b) for a, b, values in stands if n in values], [(key, other) for key, other in others if key != kind], _rooms_kind(kind)
    if len(stands) > 1:                                    # «غرفتين وحمامين»، «3 غرف و3 حمامات»: each has a thing of its own
        return all(_owned(low, [one], kind, name, others, rooms) for one in stands)
    return _owned(low, stands, kind, name, others, rooms)


def _owned(low, stands, kind, name, others, rooms):
    """``_said_of_another`` for the numbers that stand at ``stands``."""
    def after(what):
        return any(found and not found.group().startswith(barred) for a, b in stands
                   for found, barred in ((what.match(low, a + (low[a] == "و")), "لل"), (what.match(low, b), ("لل", "و"))))
    before = lambda what: any(len(low[:a].rstrip()) == found.end() for a, _ in stands for found in what.finditer(low))
    if after(name):
        return False
    if any(after(other) for _, other in others):
        return True
    if after(_A_ROOM) and (rooms or any(_rooms_kind(key) for key, _ in others)):
        return not rooms
    if before(name) or rooms and before(_A_ROOM):
        return False
    if before(_A_ROOM) and any(_rooms_kind(key) for key, _ in others):   # «الغرف 5 والحمامات 2»: the 5 is no bathrooms'
        return True
    if any(before(other) and not _together(low, a, name if name.search(low) else _A_ROOM, other) for a, _ in stands for _, other in others):
        return True
    return not (name.search(low) or rooms and _A_ROOM.search(low)) and any(key != "unit" and (other.search(low) or _rooms_kind(key) and _A_ROOM.search(low)) for key, other in others)


def _ordered(low):
    """The places in a row that ``low`` names, without a storey's: {3} of «مجلس ثالث», none of «الدور الثالث»."""
    low = re.sub(r"(?<!\w)\w{0,3}(?:دور|طابق)\s+" + _IN_ORDER.pattern, " ", low)
    return {next(i for i, stem in enumerate(_ORDINAL_STEMS, 1) if stem in m.group()) for m in _IN_ORDER.finditer(low)}


def _he_asks(told, number, said, things=()):
    """What the reply ``told`` says he asks for the line ``number``: ("to", 4, True), ("by", -1, True), "same" (also for a part
    of the line alone); None where it does not name the line; False where it is not clear, or his words do not hold what it
    says. The third is False where his words give no number («المكتب ما له داعي»، «بدون مجلس ثالث»): the plan has to show it.
    ``things``: the kind and his words of each line, in their order."""
    mine = [one for one in told if one.get("line") == number]
    if not mine:
        return None
    low, asks = _flat(said), set()
    for one in mine:
        quote, to, by = _flat(one.get("quote")), one.get("to"), one.get("by")
        if to in ("same", "part"):
            asks.add("same")
            continue
        parts = [part.strip() for part in re.split(r"…|\.{2,}", quote) if part.strip()]
        if not parts or any(part not in low for part in parts):
            return False
        numbers, n = _numbers_in(quote), to if type(to) is int and "by" not in one else abs(by) if type(by) is int and "to" not in one else None
        if n is None or things and _said_of_another(quote, n, *things[number - 1], things):
            return False
        if "to" in one:
            nth = _ordered(quote)
            his = to in numbers | nth or to == 1 and (not numbers or things and _names_one(quote, things[number - 1][0]))
            if not his and (to + 1 not in nth if to else numbers and not _NONE_LEFT.search(low)):      # «3 غرف نوم» is not none of them
                return False
            asks.add(("to", to, bool(his)))
        elif by and (n in numbers or n in (1, 2)):
            asks.add(("by", by, True))
        else:
            return False
    return asks.pop() if len(asks) == 1 else False


def _names_one(low, kind):
    """«حمام بدل حمامين»: does ``low`` name one of the kind?"""
    return any(re.search(r"(?<!\w)" + re.escape(_flat(text)) + r"(?!\w)", low) for text, _ in _forms(1, kind))


def _a_step(told, number, name, said, n, old, was, have):
    """Did the reply write a number to add or take away as a total? «أضف غرفة نوم لكل شقة» answered by "to": 1, where the
    plan has one more than it ``was``, or where it has not that total and he speaks of adding fewer than there are."""
    steps = {b - a for a, b in zip(was, have)}
    if set(have) == {n} or steps == {n - old}:
        return False
    if len(steps) == 1 and abs(min(steps)) == n:
        return True
    low, stands = _numbers_at(_flat(said))
    quotes = [(low.find(quote), len(quote)) for quote in (_flat(one.get("quote")) for one in told if one.get("line") == number and one.get("to") == n)]
    return n < min([old, *was]) and any(
        any(m.end() == a and n in values for a, _, values in stands) or n == 1 and (name.match(low, m.end()) or _A_ROOM.match(low, m.end()))
        for m in _MORE_OF.finditer(low) if any(at - len(m.group()) <= m.start() and m.end() <= at + long for at, long in quotes))


def _numbers_it(name, said, answered):
    """The numbers he puts to what ``name`` names («3 غرف نوم», «غرفتين نوم»). Where the reply answered for no line at all (not
    ``answered``), also after it («غرف النوم 3»), and never the size of one («وسّع الحمام 50 سم»)."""
    import acs_facts as FACTS
    low, stands = _numbers_at(FACTS.said(said).low)
    return {v for a, b, values in stands if answered or not _A_SIZE.match(low, b) and not _A_SIZE_ENDS.search(low, 0, a) for v in values
            if name.match(low, a) or name.match(low, b) or not answered and any(len(low[:a].rstrip()) == m.end() for m in name.finditer(low))}


_A_SIZE = re.compile(r"\s*(?:م(?:تر\w*|2|²)?|سم|سنتي?\w*|في|[×x*]|ضرب|%|بالميه)(?!\w)")
_A_SIZE_ENDS = re.compile(r"(?:[×x*]|\d\s*في)\s*$")


def _follow_told(rows, told, said, before, candidate, brief, changes):
    """A line of his list that is a number of rooms, flats or stalls follows his written edit, as the AI that made the edit
    read it (_he_asks). A total he gives is his newer word whatever the plan has, and the review compares again; what he
    pressed or typed holds until the plan does it, and so does a number to add or take away. The line keeps what bounds it
    («رئيسية»، «على الأقل»، «للموظفين»). Returns the brief, [(row, what it counts, is it settled)] of the lines his edit
    speaks of, and [(the note, his line, the row)] of the ones that stay where he spoke of their number."""
    counts, notes, spoken = _his_counts(rows), [], []
    if not counts:
        return brief, spoken, notes
    import acs_facts as FACTS
    said, worded, things = _OWN_LINE.sub("", said), _line_texts(counts, brief), [(kind, name) for *_, kind, name in counts]
    texts = [_shown_line(row, *words) for (_, row, *_), words in zip(counts, worded)]
    given, strays, left = [], 0, None
    for one in told or ():                                 # on the list the reply was given, whatever number the line has now
        at = [n for n, text in enumerate(texts, 1) if text == one["of"]] if isinstance(one.get("of"), str) else [one.get("line")]
        at = one.get("line") if one.get("line") in at else at[0] if len(at) == 1 else 0
        given.append(dict(one, line=at if type(at) is int and 1 <= at <= len(counts) else 0))
        strays += given[-1]["line"] == 0 and one.get("to") not in ("same", "part")
    asks = [_he_asks(given, number, said, things) for number in range(1, len(counts) + 1)]
    rest = _flat(said)                                     # his words that the reply gives to one line speak of no other
    for one in given:
        if one["line"] and asks[one["line"] - 1] is not False:
            rest = rest.replace(_flat(one.get("quote")) or "\n", "، ")
    more = Counter()                                       # master bedrooms this edit adds, told beside other bedrooms
    each = sorted(enumerate(zip(counts, asks, texts, worded), 1), key=lambda one: _of_masters(one[1][0][1]) is not True)
    for number, ((at, row, want, kind, name), asked, mine, (text, around)) in each:
        whole, flats, old = want is row and kind != "stall", want["metric"] == "stated_units_per_level", want["expected"]
        beside = want.get("beside", 0) and (want["beside"], want["beside"] + more[_same_place(want)])
        if asked is None:                                  # the reply passes over a thing he puts a number to, or answers for no line at all
            if not _numbers_it(name, rest, told is not None) - ({old} if row.get("taken") is None else set()):      # «المجلسين على الشارع»: as many as they are
                continue
            if told is not None and _of_the_whole(row, want, said, candidate):
                left = row
                continue
            asked = False
        elif asked == "same" and kind == "stall" and want is not row:
            if _of_the_whole(row, want, said, candidate):  # «أبي 12 موقف سيارات»: this line stays, and his total is one of its own
                continue
            others = {abs(one[1]) for one, (*_, thing, _) in zip(asks, counts) if thing == kind and isinstance(one, tuple)}
            some_of_it = bool(old) and any(one["line"] == number and one.get("to") == "part" for one in given)
            if not some_of_it and (_numbers_it(name, _flat(said), True) & _numbers_it(name, _flat(said), False)) - others - {old}:      # «أبي 4 مواقف في القبو» beside «8 في الدور الأرضي»
                asked = False
        spoken.append((row, want, asked is not False))
        if asked == "same":
            continue
        if asked is False:
            notes.append((_EDIT_NUMBER_UNCLEAR, mine, row))
            continue
        about = row.get("about") if isinstance(row.get("about"), dict) else {}
        per = kind == "stall" and want is not row and about.get("part") is not True      # «موقفان لكل شقة»: no stall of a plan names its flat
        some = about.get("part") is True or _of_masters(row) is True or per      # «رئيسية», «الشقق الكبيرة»: the plan is not counted for these alone
        taken = row.get("source_id") == "review:owner" if kind == "stall" and want is row else isinstance(row.get("taken"), str)
        try:
            was, have = ([_stalls(model)[1]] if kind == "stall" else [_design_count(model, row)] if whole else
                         [max(homes * flats, len(_of_kind(rooms, want))) for _, rooms, homes in _places(model, want) or []]
                         for model in (before, candidate))
        except (KeyError, TypeError, ValueError, IndexError):     # a storey of the plan names no floor: nothing is counted
            was, have = [], []
        drawn = [car_stalls(model) for model in (before, candidate)] if kind == "stall" and want is not row and have else []      # every stall: none names its place
        drawn = None if not drawn or any(one["undivided_m2"] for one in drawn) else [_stalls_by_place(one) for one in drawn]
        moved = lambda way: drawn is None or any((drawn[1][key] - drawn[0][key]) * way > 0 for key in {*drawn[0], *drawn[1]})
        was, have = ([], []) if per else (was, have)
        if beside and all(type(v) is int for v in was + have):
            was, have = [max(0, v - beside[0]) for v in was], [max(0, v - beside[1]) for v in have]
        steps = [b - a for a, b in zip(was, have)] if len(was) == len(have) and all(type(v) is int for v in was + have) else []
        own = bool(_words_after(row, kind, name, understood(row)))
        bound = bool(old) and want.get("bound") == "min" and (some or own or old > 1 or BOUND_SHOWN["min"] in text)
        alone = not (some or bound and own)                # «مجلس نساء»: counted in the plan with every other majlis
        how, n, his = asked
        if how == "by":
            if not (some or bound) and len(set(was)) > 1:
                notes.append((_EDIT_NUMBER_APART if steps and set(steps) == {n} else _EDIT_NUMBER_NOT_DONE, mine, row))
                continue
            since = int(row["taken"]) if some and re.fullmatch(r"\d+", str(row.get("taken") or "")) else old      # he took the design's 7 for his 10: one more is 8
            still = not moved(n)                           # «أضف موقفين في القبو»، and no place of the plan has more than before
            n, done = (since if some or bound else was[0] if was and type(was[0]) is int else old) + n, some and not still or bool(steps) and set(steps) == {n}
            if n < 0:                                      # one less than none: he was clear, and the plan has none to take away
                notes.append((_EDIT_NUMBER_NOT_DONE, mine, row))
                continue
        else:
            quotes = " ".join(_flat(one.get("quote")) for one in given if one["line"] == number)
            if his and beside and n > beside[1] and have and set(have) == {n - beside[1]} and re.search(_MASTER, quotes) and not _NOT_MASTER.search(quotes):
                n -= beside[1]                             # «5 غرف نوم مع الماستر»، and the plan has five in all
            if n and n not in _numbers_in(_flat(said)) and n in _ordered(_flat(said)) and n != old + 1:
                n = -1                                     # «كبّر الحمام الثاني»: which one it is, not how many
            if n > 0 and _a_step(given, number, name, said, n, old, was if steps else [], have if steps else []):
                n = -1
            done = some or not n and not alone or bool(have) and (set(have) == {n} or bound and (n >= old and min(have) >= n or bool(steps) and set(steps) == {n - old}))
            if not his and done and (some or not alone):   # a part the plan does not mark: fewer of the kind, or his word of none
                done = min(steps, default=0) <= (n - old if not n else -1) or bool(_NONE_LEFT.search(_flat(said)))
            if not n and drawn and sum(drawn[1].values()) and not moved(-1) and not (_names_place(row, said) and _none_there(row, drawn[1])):
                done = False                               # «بدون مواقف في القبو»، and every place has as many as before
        if n < 0:
            notes.append((_EDIT_NUMBER_UNCLEAR, mine, row))
            continue
        if n == old and not taken:
            continue
        if not done and not his and n:
            notes.append((_EDIT_NUMBER_UNCLEAR, mine, row))
            continue
        if not done and (not n or not taken and (how == "by" or bound and n < old or row.get("source_id") in ("brief:form", CONFIRMED_ID))):
            notes.append((_EDIT_NUMBER_NOT_DONE, mine, row))
            continue
        place = _said_as(text, old, kind)
        if place:
            now = text[:place[0]] + (ar_count(n, *place[2]) if n else "بلا " + place[2][2]) + text[place[1]:]
        else:                                              # «بلا مجالس في كل شقة», or a thing its text does not count
            none = counted(0, kind)
            now = counted(n, kind) + text[len(none):] if not old and text.startswith(none) else "%s، والعدد الآن %d" % (text, n)
        if not (bound and n):
            now = now.replace(BOUND_SHOWN.get(want.get("bound"), "\n"), "")
        now += " (بدل «%s»)" % around * bool(around)
        brief = brief + "\n" + "%s (بدل %s): %s" % (CHAT_LEAD, mine, now)
        new = {k: v for k, v in row.items() if k not in ("bound", "open", "unmeasured", "taken", "proposed", "proposed_reason", "proposed_also", "accepted", "max")}
        new.update(source="requested", source_id=CHAT_SOURCE, confirmed=True, evidence=now, source_span={"start": len(brief) - len(now), "end": len(brief)})
        keeps_min, held = {"bound": "min"} if bound and n else {}, n + (beside[1] if beside else 0)
        if _of_masters(row) is True:
            more[_same_place(want)] += n - old
        new.update({"expected": n, "shown": counted(n, kind) if keeps_min and BOUND_SHOWN["min"] not in text else str(n) + BOUND_SHOWN["min"] * bool(keeps_min), **keeps_min} if want is row else
                   {"least": {**{k: v for k, v in want.items() if k not in ("bound", "beside", "everywhere")}, "expected": held, **keeps_min, **({"bound": "min"} if beside else {})}, "label": now, "shown": NOW_ASKED})
        if row.get("metric") == want["metric"]:
            new["expected"] = n
        if not alone and not n:                            # «بلا غرف نوم رئيسية»: the plan's other bedrooms say nothing of it
            new = {**{k: v for k, v in new.items() if k not in ("least", "family")}, "metric": "stated_capacity", "expected": 1, "told": True, "label": now, "shown": FACTS.UNTOLD}
            if kind == "stall":                            # «رجع المواقف 6» turns it again
                new["least"] = {"metric": want["metric"], "expected": 0, "bound": "min", **{k: want[k] for k in ("scope", "level") if k in want},
                                **({"everywhere": True} if about.get("level") is not None and not _names_place(row, said) else {})}
        rows[at] = new
        spoken[-1] = (new, want, True)
        changes.append(("العدد", "«%s»" % mine, "«%s»" % now))
    for at, row, want, *_ in counts:                       # «3 غرف نوم» beside two masters now: five in the plan
        if want.get("beside") and more[_same_place(want)] and rows[at] is row:
            rows[at] = {**row, "least": {**row["least"], "expected": row["least"]["expected"] + more[_same_place(want)]}}
    if strays and not notes and not spoken:
        notes.append((_EDIT_NUMBER_OF_NONE, "", None))
    if left is not None and not any(want["metric"] == "stated_parking_count" for _, want, _ in spoken):
        notes.append((_EDIT_NUMBER_OF_NONE, "", left))     # «أبي 12 موقف سيارات» beside «موقفان لكل شقة»: no line counts them, unless his total gets one
    return brief, spoken, notes


def _without_notes(rows, brief):
    """(rows, brief) without the notes the edit before left in ``brief``, which belong to its version: a row whose words stand
    after a note moves with them, or it would point at other letters and no version could be saved."""
    gone = [m.span() for m in _CHAT_UNCLEAR_LINE.finditer(brief)] if isinstance(brief, str) else []
    if not gone:
        return rows, brief
    def moved(row):
        span = row.get("source_span") if isinstance(row, dict) else None
        start, end = (span.get("start"), span.get("end")) if isinstance(span, dict) else (None, None)
        if type(start) is not int or type(end) is not int:
            return row
        if any(a < end and start < b for a, b in gone):    # words of a note: no place of the brief is left to them
            return {k: v for k, v in row.items() if k != "source_span"}
        less = sum(b - a for a, b in gone if b <= start)
        return dict(row, source_span={"start": start - less, "end": end - less})
    return [moved(r) for r in rows], _CHAT_UNCLEAR_LINE.sub("", brief)


def settles_as_drawn(model, brief, requirements, text, told):
    """(brief, requirements, changes) of an edit that asks for nothing the plan lacks and gives his lines the numbers the plan
    has («خلاص 3 تكفي»), or None: the plan stays, and his lines follow."""
    if not told or not his_lines(requirements, brief):
        return None
    # As the request meets them: a line of his that only moved up, where the note of the edit before stood, is no new one.
    was = [_row_text(r) for r in _without_notes(current_rows(requirements, brief), brief)[0]]
    after = follow_chat_request(model, model, brief, requirements, text, told)
    new = [r for r in after[1] if _row_text(r) not in was]
    return after if after[2] and new and not any(check(model, [r], after[0], absent=False)[0] for r in new) else None


def _row_text(row):
    return json.dumps({k: v for k, v in row.items() if k != "read_by"} if isinstance(row, dict) else row, sort_keys=True, ensure_ascii=False)


def follow_chat_request(before, candidate, brief, requirements, text, told=None):
    """(brief, requirements, changes) for the version a chat edit makes: each
    row the owner's request changes follows it (see above), its evidence his
    request, said in a line added to the brief; ``changes`` is [(label, was,
    now)] in plain Arabic. Nothing changes when the request asks to keep the
    requirements, states no clear instruction, or is unclear (two values for
    one row, a size for one of several rooms of a kind). ``told`` is what the edit's reply
    says he asks for the lines of a list the AI read (_follow_told)."""
    # The version is held to its brief as read now (current_rows), so the request meets that row.
    rows, brief = _without_notes(current_rows(requirements, brief), brief)
    rows = [dict(r) if isinstance(r, dict) else r for r in rows]
    said = _FOLLOW_ID.sub(" ", text if isinstance(text, str) else "").strip()
    low = plain(said)
    if not said or _KEEP_ROWS.search(low):
        return brief, rows, []
    changing = bool(_CHANGE.search(low))
    # «أضف رصيف استلام»، «أضف رصيفين»: docks added or removed, not a new total (the
    # design's own count follows below); «اجعل الأرصفة 6» states the total.
    adding = bool(_ADD_REMOVE.search(low))
    # «أضف غرفتي نوم»: two bedrooms more, not two in all; a total said after the kind
    # («زد غرف النوم إلى 4») stays his whole count.
    stepped = {}
    asked = []
    read = request_rows(said)
    for r in read:
        if r.get("metric") not in _FOLLOWED:
            continue
        # «أضف مسبح، أريد ٤ غرف نوم» gives a total despite the other clause's
        # addition. A continuation with no new directive keeps the original verb.
        relative = adding
        if adding and r.get("metric") in _CHAT_COUNTS:
            clause = plain(_chat_clause(said, r)[0])
            if _CHAT_WANT.match(clause) and not _ADD_REMOVE.search(clause):
                relative = False
        if relative and r.get("metric") == "stated_dock_count":
            continue
        if relative and r.get("metric") == "stated_room_count" and not r.get("total"):
            stepped.setdefault(r.get("family"), set()).add(r.get("expected"))
            continue
        asked.append(r)
    # A scoped or ambiguous number cannot supersede a previous total, including
    # an unresolved request beside a typed value.
    uncertain = set()
    for new in asked:
        if new.get("metric") in _CHAT_COUNTS + ("stated_room_size_m", "stated_room_area_m2"):
            quote, before_words = _chat_clause(said, new)
            clause = plain(quote)
            if _CHAT_UNCERTAIN.search(clause) or _chat_scoped(new, clause) or _CHAT_LANDMARK.search(before_words):
                uncertain.add(_subject(new))
    asked = [r for r in asked if _subject(r) not in uncertain]
    changes, beside = [], []
    # A line of his list that his edit gives its number is done here: the same words make no second change, and no row beside it.
    brief, spoken, notes = _follow_told(rows, told, said, before, candidate, brief, changes)
    done = {id(row) for row, *_ in spoken}
    counted_now = {(want["metric"], want.get("family")) for _, want, _ in spoken}
    asked = [r for r in asked if (r.get("metric"), r.get("family")) not in counted_now]
    brief, asked, sized = _follow_sizes(rows, asked, brief, changes)
    done |= sized
    # A line the edit before left beside a value he typed (below) gives way to his newer word.
    rows = [r for r in rows if not (isinstance(r, dict) and r.get("source_id") == CHAT_SOURCE
                                    and str(r.get("id")).endswith(_BESIDE_TYPED) and any(_subject(r) == _subject(a) for a in asked))]
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or row.get("metric") not in _FOLLOWED or id(row) in done:
            continue
        if _subject(row) in uncertain:
            continue
        same = [r for r in rows if isinstance(r, dict) and _subject(r) == _subject(row)]
        found = [r for r in asked if _subject(r) == _subject(row)]
        if row.get("read_by") == READ_MARK:                # a list has a line for each storey: the request meets the one it names
            found = [r for r in found if r.get("level") in (None, row.get("level"))]
            if any(type(r.get("level")) is int for r in found):
                same = [r for r in same if r.get("level") == row.get("level")]
        value = shown_now = uses = bound = None
        if found and len(same) == 1 and len({_value_of(r) for r in found}) == 1:
            new = found[0]
            if row.get("flat_scope") != new.get("flat_scope"):
                continue
            uses, bound = dock_uses(new) or None, new.get("bound")
            if _changes(new, row) and (row.get("metric") != "stated_room_size_m"
                                       or new.get("count", 1) == row.get("count", 1)):
                value = list(new["sides"]) if row.get("metric") in _SIDED else new.get("expected")
                shown_now = new.get("shown")
                if row.get("metric") == "stated_room_size_m":
                    row = dict(row, basis=new.get("basis", "clear"))
                elif row.get("family") in _WC_FAMILIES:
                    # A change of count does not waive an existing accessibility request.
                    if new.get("accessible_one"):
                        row = dict(row, accessible_one=True)
                    elif row.get("accessible_one"):
                        shown_now += _WC_ACCESS_SHOWN
        elif not found and changing and _count_named(row, low, adding):
            try:
                was, now = _design_count(before, row), _design_count(candidate, row)
            except (KeyError, TypeError, ValueError, IndexError):
                was = now = None
            if type(was) is int and type(now) is int and row.get("metric") == "stated_room_count":
                step = _step_of(FAMILIES[row["family"]][1], low)
                if step and (now - was) * step < 0:
                    now = was                 # the design went the other way: his count stays, the review says so
                kin = [r for r in rows if isinstance(r, dict) and r.get("metric") == "stated_room_count"
                       and r.get("family") == row.get("family")]
                said_step = stepped.get(row.get("family")) or set()
                if now != was and step and len(said_step) == 1 and len(kin) == 1 and not _EACH.search(low):
                    now = max(0, was + step * next(iter(said_step)))      # the step he said, whatever was built
            if type(was) is int and type(now) is int and was == row.get("expected") and now != was and now >= 0:
                value, shown_now = now, str(now)
                # Docks he asked for by use follow the design's own split, where it says it.
                built = docks_by_use(candidate) if row.get("metric") == "stated_dock_count" and dock_uses(row) else None
                uses = {use: n for use, n in built.items() if n} if built else None
                if uses:
                    shown_now = dock_shown(now, uses)
        if value is None or not shown_now:
            continue
        label = str(row.get("label") or "طلبك")
        evidence = "%s: %s" % (label, shown_now)
        was_shown = str(row.get("shown") or row.get("expected"))
        brief = brief + "\n" + "%s (بدل %s): %s" % (CHAT_LEAD, was_shown, evidence)
        start = len(brief) - len(evidence)
        new_row = {k: v for k, v in row.items()
                   if k not in ("source_span", "proposed", "proposed_reason", "proposed_also", "accepted", "by_use", "bound", "max")}
        new_row.update(source="requested", source_id=CHAT_SOURCE, confirmed=True, evidence=evidence,
                       source_span={"start": start, "end": len(brief)}, shown=shown_now)
        if uses:                              # «اجعلها 3 للاستلام و2 للشحن»: his new counts by use
            new_row["by_use"] = uses
        if bound:                             # «على الأقل 5 غرف نوم»: a minimum still
            new_row["bound"] = bound
        if row.get("metric") == LAND_AREA and found[0].get("max") is not None:
            new_row["max"] = found[0]["max"]  # «أرض 350 م² وحتى 400 م²»: the limit he says now
        if isinstance(value, list):
            new_row.update(sides=value, expected=round2(value[0] * value[1]))
        else:
            new_row["expected"] = value
        if row.get("source_id") in ("brief:form", CONFIRMED_ID) and check(candidate, [new_row], brief, absent=False)[0]:
            # What he typed in a box or confirmed, and the new plan does not do what the edit says: it was
            # read another way, or not done. His entry stays, and the edit is a line he is asked about beside it.
            beside.append(dict(new_row, id="%s%s" % (row.get("id"), _BESIDE_TYPED)))
            continue
        rows[index] = new_row
        changes.append((label, was_shown, shown_now))
    rows += beside
    brief = _follow_land(rows, asked, brief, changes)
    brief = _follow_absence(rows, read, low, brief, changes, {id(row) for row, _, settled in spoken if settled})
    brief = _follow_level_cap(rows, said, low, read, brief, changes)
    # «خل الحمامات 3», and the reply passes over «حمامان في كل شقة»: no line of the whole building beside it, he is asked.
    placed = {(want["metric"], want.get("family")): (row, _shown_line(row, *words)) for (_, row, want, *_), words in zip(*_listed(rows, brief))
              if (_same_place(want) != (None, None) or want is not row and want["metric"] == "stated_parking_count" and not _for_whom(row))
              and id(row) not in done and not (told is not None and _of_the_whole(row, want, said, candidate))}
    would = list(rows)
    if placed:
        _new_chat_rows(would, asked, read, said, brief)
    passed = {(r.get("metric"), r.get("family")) for r in would[len(rows):]} & set(placed)
    notes += [(_EDIT_NUMBER_UNCLEAR, placed[key][1], placed[key][0]) for key in sorted(passed, key=str)]
    asked = [r for r in asked if (r.get("metric"), r.get("family")) not in passed]
    had = len(rows)
    brief = _new_chat_rows(rows, asked, read, said, brief)
    # A number of none of his lines may have one of its own now: «أبي 4 حمامات و3 أرصفة»; «4 مخازن و4 مواقف» are two numbers, and one line.
    new = [(r["metric"] == "stated_parking_count", r.get("expected")) for r in rows[had:] if r.get("metric") in _CHAT_COUNTS]
    given = [one for one in told or () if one.get("to") not in ("same", "part")]
    words, stands = _numbers_at(_flat(said))               # «ومخزنين», «وشجرتين» are numbers too
    twos = [m for m in re.finditer(r"(?<!\w)\w{3,}(?:ين|ان)(?!\w)", words) if not any(a <= m.start() < b or m.start() <= a < m.end() for a, b, _ in stands)]
    takes_all = (bool(new) and not Counter(one.get("to") for one in given if not one.get("line")) - Counter(n for _, n in new)
                 and len(stands) + len(twos) <= len(new) + sum(bool(one.get("line")) for one in given))
    notes = [one for one in notes if one[0] != _EDIT_NUMBER_OF_NONE or not (takes_all if one[2] is None else any(stalls for stalls, _ in new))]
    # A line of his list that was only told gives way to his newer word of the same thing.
    newer, every = [r for r in rows if isinstance(r, dict) and r.get("source_id") == CHAT_SOURCE and r.get("told") is not True], list(rows)
    rows[:] = [r for r in rows if id(r) in sized or not (isinstance(r, dict) and isinstance(r.get("about"), dict) and any(
        (thing_of(r) == thing_of(a) is not None if r["about"]["metric"] not in _FOLLOWED else _subject(r["about"]) == _subject(a))
        and r["about"]["metric"] != ABSENT_METRIC and a.get("level") in (None, r["about"].get("level"))
        and not (r["about"].get("scope") and "scope" not in a) and _gives_way(r, a, every, low) for a in newer))]
    still = {id(r) for r in rows}                          # a line that an older reader took out needs no note
    notes = [(note, mine) for note, mine, row in notes if row is None or id(row) in still]
    notes = [note % (_cut_words(_OWN_LINE.sub("", said)), "»، «".join(dict.fromkeys(mine for which, mine in notes if which == note)))
             if note != _EDIT_NUMBER_OF_NONE else note % _cut_words(_OWN_LINE.sub("", said)) for note in dict.fromkeys(note for note, _ in notes)]
    for note in notes + _edit_unclear(said, low, {want.get("family") for _, want, _ in spoken}):
        brief = brief + "\n" + CHAT_UNCLEAR + note
    # «اجعل المجلس دائري»، «أضف قبة للمجلس»: a shape or an element ACS does not draw yet the
    # request states is a row of its own, in his words, so the new version's review says
    # what was drawn instead (stage 1, _shapes and _features) and its card lists it (B6).
    have = {plain(str(r.get("label") or "")) for r in rows
            if isinstance(r, dict) and r.get("metric") in NOT_DONE_METRICS}
    ids = {r.get("id") for r in rows if isinstance(r, dict)}
    for shape in (r for r in read if r.get("metric") in NOT_DONE_METRICS):
        if plain(shape["label"]) in have:
            continue
        have.add(plain(shape["label"]))
        evidence = shape["label"]
        brief = brief + "\n" + "%s: %s" % (CHAT_LEAD, evidence)
        base = "chat-shape" if shape["metric"] == SHAPE_METRIC else "chat-feature"
        rid, n = base, 1
        while rid in ids:
            n += 1
            rid = "%s-%d" % (base, n)
        ids.add(rid)
        rows.append(dict(shape, id=rid, source_id=CHAT_SOURCE, evidence=evidence,
                         source_span={"start": len(brief) - len(evidence), "end": len(brief)}))
    if read_by_ai(requirements):                           # the edit read its own words alone: the brief stays as the AI read it
        rows = [dict(r, read_by=READ_MARK) if isinstance(r, dict) else r for r in rows or none_stated(brief)]
    return brief, rows, changes
