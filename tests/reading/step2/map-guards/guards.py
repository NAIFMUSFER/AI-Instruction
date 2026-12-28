"""Prototype of the guards G1-G6 (DESIGN_reading.md 4.3) made ONLY of what the product owns.

Every number, unit, negation and scope word comes from a constant or a function of the product
(module and name at its use). The words written here only pick out one alternative of such a table
(«شقتين», «ارضي») or repeat BC._NEGATED's own two extra words («دون», «غير»). ``check(text, facts)`` never changes or drops a line: it says which lines
become a question, and which of his numbers and refusals are named to him.

    cd /home/user/wt/rc && env -u ANTHROPIC_BASE_URL ACS_ENV=test TMPDIR=/home/user/wt/tmp \
      PYTHONPATH=.:tests/remediation python3 -W ignore <this folder>/measure.py < /dev/null
"""
import bisect
import functools
import re

import acs_brief_check as BC
import acs_plot_rules as PR
import warehouse_planning as WP

# ── his text, folded once, with the place of every character ────────────────


class Said:
    """``low``: plain letters, one blank per gap (a gap with a line break in it is a line break)."""

    def __init__(self, text):
        self.text = text if isinstance(text, str) else ""
        low, where = BC.normal(self.text)                    # digits, letters, tatweel, marks
        low = low.lower() if len(low.lower()) == len(low) else low
        out, at, i = [], [], 0
        while i < len(low):
            j = i
            while j < len(low) and low[j].isspace():
                j += 1
            if j > i:
                out.append("\n" if "\n" in low[i:j] else " ")
                at.append(where[i])
                i = j
            else:
                out.append(low[i])
                at.append(where[i])
                i += 1
        self.low, self.where = "".join(out), at
        self.flat = self.low.replace("\n", " ")

    def words(self, a, b):
        return self.text[self.where[a]:self.where[b - 1] + 1].strip() if b > a else ""


@functools.lru_cache(maxsize=4096)
def said(text):
    return Said(text)


def _whole(low, a, b):
    """Whole words: only a joined «و/ب/ل/ال» of his may stand before the quote (_WORD_PREFIX), and
    nothing after it: «3 غرف» does not stand in «13 غرف», nor «حمام» in «حمامين»."""
    before = not low[a].isalnum() or bool(BC._WORD_PREFIX.search(low, max(0, a - 4), a))
    after = b >= len(low) or not (low[b - 1].isalnum() and low[b].isalnum())
    return before and after


def places(text, quote):
    """[(from, to)] of every place the quote stands in his text: same words, any spacing."""
    him, q = said(text), said(quote).flat.strip()
    out, at = [], 0
    while q and (at := him.flat.find(q, at)) >= 0:
        if _whole(him.flat, at, at + len(q)):
            out.append((at, at + len(q)))
        at += 1
    return out


# ── the numbers his words say ───────────────────────────────────────────────
_AREA_UNIT = re.compile(BC._LAND_M2)                          # the 2 of «م2» is no number of his
_NUM, _WORDY = re.compile(BC.NUM), re.compile(BC._PLOT_DIM + BC._E)
_SIDE, _THOUSANDS = re.compile(BC.SIDE), re.compile(BC._LAND_N)
_DUALS = tuple(re.compile("(?:" + d + ")" + BC._E) for d in
               [d for _, _, d in BC._COUNTED] + [d for _, _, d, _ in BC._MORE_COUNTED if d])
_FIXED = tuple((p, n) for table in (BC._LEVELS_SAID, BC._PARKING) for p, n in table if n is not None) \
    + ((BC._BED_PAIR, 2), (BC._BATH_PAIR, 2))


EXTRA = []          # gaps.py puts here what no owner reads today; empty in the prototype itself


@functools.lru_cache(maxsize=8192)
def numbers(low):
    """((from, to, values), …): each number the words ``low`` say, in digits, in words or as a dual.
    ``values`` holds every reading (a comma may be a decimal mark or part two numbers)."""
    out = [found for read in EXTRA for found in read(low)]
    units = [m.span() for m in _AREA_UNIT.finditer(low)]
    free = lambda a, b: all(b <= x or a >= y for x, y, _ in out)
    for m in _NUM.finditer(low):
        a, b = m.span()
        if any(x < a < y for x, y in units) or not free(a, b):
            continue
        thousands, side = _THOUSANDS.match(low, a), _SIDE.match(low[a:])
        if "," in thousands.group(0):
            out.append((a, thousands.end(), (float(thousands.group(0).replace(",", "")),)))
            continue
        values = {float(m.group(0)), BC._side(side.group(0))} if side else {float(m.group(0))}
        b = a + side.end() if side else b
        values |= {float(x) for x in re.findall(BC.NUM, low[a:b])}
        out.append((a, b, tuple(sorted(values))))
    for pattern, value in _FIXED:                              # «دورين», «موقفين», «غرفتين نوم»
        out += [(m.start(), m.end(), (float(value),)) for m in pattern.finditer(low) if free(*m.span())]
    for pattern in _DUALS:                                     # «حمامين», «مجلسين», «محلين»
        out += [(m.start(), m.end(), (2.0,)) for m in pattern.finditer(low)
                if free(*m.span()) and BC._WORD_PREFIX.search(low, max(0, m.start() - 4), m.start())]
    for m in re.finditer(r"(?<!\w)[وب]?(?:" + "|".join(p for p in ("شقتين", "شقتان") if p in BC._UNITS_FLOOR_FIRST.pattern)
                         + ")" + BC._E, low):                  # BC._units: the dual of a flat
        if free(*m.span()):
            out.append((m.start(), m.end(), (2.0,)))
    for m in BC._BED_BARE.finditer(low):                       # «وغرفتين»
        if m.group("two") and free(*m.span()):
            out.append((m.start(), m.end(), (2.0,)))
    for m in _WORDY.finditer(low):                             # «ثلاث», «خمسه وعشرين», «خمسة ونص»
        a, b = m.span()
        if low[a].isdigit() or not free(a, b) or not BC._WORD_PREFIX.search(low, max(0, a - 4), a):
            continue
        side = _SIDE.match(low[a:])
        values = {float(BC._plot_value(m.group(0)))}
        if side and side.end() > b - a:
            values, b = {BC._side(side.group(0))}, a + side.end()
        out.append((a, b, tuple(sorted(values))))
    return tuple(sorted(out))


_PAIR = re.compile(r"(?<![\w.])(?:" + BC.SIDE + ")" + BC._BY + "(?:" + BC.SIDE + ")")      # a size: «5 × 4», «5 في 4»


def counts(low):
    """numbers() without the ones that measure: a side of a size, and one a unit follows."""
    pairs = [m.span() for m in _PAIR.finditer(low)]
    return [n for n in numbers(low) if not any(a <= n[0] < b for a, b in pairs)
            and not BC._METRE_AFTER.match(low, n[1]) and not _AREA_UNIT.match(low[n[1]:].lstrip())]


_POINT = re.compile(BC._SECTION_HEAD.pattern)                 # «4) …», «2- …» at the head of a line


def points(low):
    """The numbers that only number his lines (BC._SECTION_HEAD's mark)."""
    return [m.span("mark") for m in _POINT.finditer(low) if m.group("mark") and m.group("mark")[0].isdigit()
            and not low[m.end("mark"):m.end("mark") + 1].isdigit()]


GROUND = re.compile(r"(?<!\w)" + BC._STOREY + r"ارضي" + BC._E)         # the word of BC._GROUND_AFTER/_GROUND_BEFORE


LENGTHS = {"plot": ("w", "d", "area"), "building": ("w", "d", "area"), "street": ("width",), "setback": ("value",),
           "height": ("value",), "room_size": ("w", "d", "count"), "room_area": ("value", "min", "max")}
COUNTS = {"storeys": ("value", "ground", "above"), "basement": ("value",), "annex": ("value",), "rooms": ("value", "min", "max"),
          "flats": ("value",), "parking": ("value", "min", "max"), "docks": ("value",), "element": ("value",)}


def needed(fact):
    """[(field, number)] the line gives."""
    names = LENGTHS.get(fact.get("kind")) or COUNTS.get(fact.get("kind")) or ()
    return [(k, float(fact[k])) for k in names if type(fact.get(k)) in (int, float)]


def values(kind, quote):
    """Every number the words of one quote say, read for the line's kind."""
    him = said(quote)
    found = {v for _, _, got in (counts(him.low) if kind in COUNTS else numbers(him.low)) for v in got}      # a side of a size is no count
    if kind == "storeys":
        found |= {float(n) for n in BC._levels_said(him.low)}              # «أرضي + 3», «أرضي وأول»
        found |= {float(n) for _, _, n in BC._found_levels(him.low, him.low)}
    elif kind == "docks":
        docks = WP.brief_docks(quote)
        found |= {float(n) for n in ((docks["total"], docks["stated_total"], *docks["by_use"].values()) if docks else ()) if n}
    elif kind == "setback":
        found |= {float(v) for _, _, _, v in BC.setback_words(him.low)}
    if kind in LENGTHS:
        found |= {float(v) for v in BC._numbers_said(him.low)}             # «850 سم» is 8.5
    if kind == "plot":
        land = BC.land_area(quote)
        found |= {float(v) for v in (land if isinstance(land, (tuple, list)) else (land,)) if type(v) in (int, float)}
    return found


# ── his refusals ────────────────────────────────────────────────────────────
_NO = re.compile(r"(?:^|(?<=\s))(?:" + BC.NEGATION + r"|دون|غير)(?!\w)")     # as BC._NEGATED reads it
_NO_AFTER = re.compile(r"(?<!\w)" + BC.NOT_NEEDED + r"(?!\w)")
_LIMITS = tuple(re.compile(p) for p in (BC._LAND_TOP, BC._LAND_LOW)) \
    + (re.compile(BC._AT_LEAST_BEFORE.pattern.removesuffix(r"\s*[:=]?\s*$")),
       re.compile(PR._AT_MOST_BEFORE.pattern.removesuffix(r"\s*[:=]?\s*$")))


_ONLY = re.compile(BC._ONLY_BEFORE.pattern.removesuffix(r"\Z"))          # «ما نبي إلا أربع»: asks for four


@functools.lru_cache(maxsize=8192)
def refusals(low):
    """((from, to), …) of each word that rules something out. A limit («لا يقل عن») is a number's, and
    «3 أدوار غير الأرضي» counts storeys: neither refuses a thing."""
    limits = [m.span() for p in (*_LIMITS, BC._GROUND_AFTER, _ONLY) for m in p.finditer(low)]
    out = []
    for p in (_NO, _NO_AFTER):
        for m in p.finditer(low):
            if not any(a <= m.start() + 1 < b for a, b in limits) and not any(a < m.end() and m.start() < b for a, b in out):
                out.append(m.span())
    return tuple(sorted(out))


def refused(fact):
    return fact.get("state") == "ruled_out" or any(fact.get(k) == 0 for k in ("value", "max"))


# ── the scope his words give ────────────────────────────────────────────────


_NAMED = re.compile(r"\s*(?:ال)?(?:ارضي|" + BC._ORDINALS + ")")           # the words of BC._FLOOR_LIST


EACH = []           # gaps.py puts more scope words here; empty in the prototype itself


def _marks(low, x, y):
    out = [(m.start(), m.end(), "flat") for m in BC._PER_FLAT.finditer(low, x, y)]
    for m in BC._FLAT_FLOOR.finditer(low, x, y):
        out.append((m.start(), m.end(), None if _NAMED.match(low, m.end()) else "floor"))
    out += [(m.start(), m.end(), "room") for m in BC._EACH_ROOM.finditer(low, x, y)]
    out += [(m.start(), m.end(), "flat") for p in EACH for m in p.finditer(low, x, y) if not any(a <= m.start() < b for a, b, _ in out)]
    out += [(m.start("o"), m.end(), None) for m in BC._INLINE_FLOOR.finditer(low, x, y)]     # «، والأول …» ends it
    return sorted(out, key=lambda m: m[:2])


def _headed(low, a):
    """The lines over a list line up to the one that is no list line itself («كل شقة:»), as a span."""
    x = low.rfind("\n", 0, a) + 1
    if not BC._BULLET.match(low, x):
        return None
    while x > 0:
        y, x = x - 1, low.rfind("\n", 0, x - 1) + 1
        if not BC._BULLET.match(low, x):
            return x, y
    return None


def scope_at(low, a, b):
    """"flat", "floor" or "room" («كل شقة», «كل دور», «كل غرفة») that the words put on low[a:b]: the last
    mark of its sentence before or in it, else one said right after it («شقتين في كل دور»), else the
    mark of the line that heads its list. None where a named storey comes between, or nothing is said."""
    x, y = BC._sentence_of(low, a)
    found = [m for m in _marks(low, x, max(y, b)) if m[0] < b]
    if found:
        return found[-1][2]
    end = max(b, BC._clause_end(low, b))
    after = [m for m in _marks(low, b, min(len(low), end + 1)) if m[2]]
    if after and not numbers(low[b:after[0][0]]) and " و" not in low[b:after[0][0]]:
        return after[0][2]
    head = _headed(low, a)
    found = _marks(low, *head) if head else []
    return found[-1][2] if found else None


def _order(word):
    """0 for «ارضي», 1 for «اول», …: the order of BC._ORDINAL_STEMS; «علوي» names no storey."""
    return 0 if word == "ارضي" else next((i + 1 for i, stem in enumerate(BC._ORDINAL_STEMS) if word.startswith(stem)), None)


def storey_of(low, a):
    """The storey the place is said under (BC._inline_floor, BC._section_floor), or None."""
    word = BC._inline_floor(low, a + 1) or BC._section_floor(low, a + 1)
    return _order(word) if word else None


SCOPED = ("rooms", "flats", "parking", "element", "room_size", "room_area")

# ── the guards ──────────────────────────────────────────────────────────────


def g1(text, fact):
    return not places(text, fact.get("quote"))


def g2(fact):
    want = needed(fact)
    if not want:
        return False
    low, kind = said(fact["quote"]).low, fact["kind"]
    got = values(kind, fact["quote"])
    if kind in ("room_size", "plot", "building"):              # «4×5» is not 5×5: each side is said by its own number
        for n in {n for _, n in want}:
            if sum(n == x for _, x in want) > max(1, sum(n in v or n * 100 in v for _, _, v in numbers(low))):
                return True
    for field, n in want:
        if any(abs(n - v) < 0.005 for v in got):
            continue
        if field == "ground" and n == 1 and GROUND.search(low):
            continue                                           # «أرضي + 3» copied as ground 1, above 3
        if n == 1 and kind in COUNTS and kind != "storeys" and not counts(low):
            continue                                           # «مجلس رجال 5 × 6»: one, said by the bare noun
        if n == 0 and refusals(low):
            continue
        return True
    return False


def g4_line(fact):
    """A line whose words and state disagree: ruled out with no refusal in its words, or asked for
    with one right before its thing."""
    him = said(fact["quote"])
    no = bool(refusals(him.low))
    if refused(fact) and fact["kind"] != "storeys":
        return not no and 0.0 not in values(fact["kind"], fact["quote"])       # «الأجنحة: 0»
    if fact.get("state") == "asked" and no:
        return any(m[3] in ("ruled", "unclear") for m in BC.ruled_mentions(him.low))
    return False


def g5(text, fact):
    """A count given to the whole building where his words say «كل»."""
    if fact["kind"] not in ("rooms", "flats", "parking", "element") or fact.get("scope") not in (None, "building") \
            or not needed(fact):
        return False
    low, ignore = said(text).low, {"room", None} | ({"flat"} if fact["kind"] == "flats" else set())
    found = places(text, fact["quote"])
    return bool(found) and all(scope_at(low, a, b) not in ignore for a, b in found)


def g5_wide(text, fact):
    """(not in the design) the other way: a line for each flat or each storey, or a named storey, whose
    place in his text has no such word. Measured to say what it would cost."""
    scope = fact.get("scope")
    if fact["kind"] not in SCOPED or scope in (None, "building", "basement", "annex"):
        return False
    low = said(text).low
    for a, b in places(text, fact["quote"]):
        if scope in ("flat", "floor"):
            if scope_at(low, a, b) == scope:
                return False
        elif storey_of(low, a) == int(scope.split(":")[1]):
            return False
    return True


def g6(text, fact):
    him = said(text)
    found = places(text, fact.get("quote"))
    return bool(found) and all("\n" in him.low[a:b] for a, b in found)


GUARDS = ("G1", "G2", "G4", "G5", "G6")


def line_guards(text, fact):
    if fact.get("kind") == "unclear":                          # already a question
        return ["G1"] if g1(text, fact) else []
    out = [n for n, hit in (("G1", g1(text, fact)), ("G2", g2(fact)), ("G4", g4_line(fact)), ("G5", g5(text, fact)),
                            ("G6", g6(text, fact))) if hit]
    return out


def held(text, facts):
    """The places of his text the lines hold: lines that share a quote hold as many places as they are."""
    count, out = {}, []
    for f in facts:
        q = said(f.get("quote")).flat.strip()
        count[q] = count.get(q, 0) + 1
    for q, n in count.items():
        out += places(text, q)[:n]
    return out


def g3(text, facts):
    """[(from, to)] of each number of his no line holds: named to him. The number of a list line is none
    of his, and «واحد» alone is a word for «a», not a count, unless it counts storeys («دور واحد»)."""
    low, spans = said(text).low, held(text, facts) + points(said(text).low)
    return [(a, b) for a, b, got in numbers(low) if not any(x < b and a < y for x, y in spans)
            and not (got == (1.0,) and low[a:b].isalpha())]


def g4(text, facts):
    """[(from, to)] of each refusal of his no line of a refusal, a limit or a question holds."""
    him = said(text)
    spans = held(text, [f for f in facts if refused(f) or f.get("kind") == "unclear" or f.get("bound") or "min" in f or "max" in f])
    return [(a, b) for a, b in refusals(him.low) if not any(x < b and a < y for x, y in spans)]


def check(text, facts):
    return {"lines": [line_guards(text, f) for f in facts], "numbers": g3(text, facts), "refusals": g4(text, facts)}
