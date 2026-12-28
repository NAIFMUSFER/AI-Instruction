"""PROPOSED, not the product: what the facts file (acs_facts.json) would have to hold for G2 to stop
asking about true lines. Kept apart from guards.py so that both can be measured: ``fill(guards)``.

1. ``words``: the closed set of Arabic number words above ten that no Python module gives a value
   (11-19, «ثنتين», hundreds, thousands, and their sums): grammar, not taken from the test texts.
2. ``halves``: «متر ونص», «مترين», «خمسه متر ونص», «أربعة أمتار ونصف»: a half after the unit.
3. ``dual``: used by G2 alone, and only to accept a value of 2: a word of his ending in «ين/ان».
4. ``each`` (G5): «كل» before any noun that is no storey and no room, «الواحد/الواحدة», and a line said of
   one unit («الشقة», «شقة ١», «بالوحدة»): BC._PER_FLAT knows only «كل شقة/شاليه/فيلا/استوديو».
"""
import re

import acs_brief_check as BC

_ONE = {**BC._WORDS, "ثنتين": 2, "ثنتان": 2, "اثنا": 2, "اثني": 2, "اثنتا": 2, "اثنتي": 2, "احد": 1, "احدي": 1}
_UNIT3 = {"ثلاث": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثمان": 8, "تسع": 9}
_TEEN = {"احدعش": 11, "اثنعش": 12, "ثلطعش": 13, "ثلاثطعش": 13, "اربعطعش": 14, "خمسطعش": 15, "ستطعش": 16, "سبعطعش": 17,
         "ثمنطعش": 18, "ثمانطعش": 18, "تسعطعش": 19}
_HUNDRED = r"(?:ميه|مئه|مايه|مائه|ميت|مية)"
_TWO_HUNDRED = r"(?:ميتين|مئتين|مئتان|مئتي|مئتا|متين|مائتين|مائتان|مائتي)"
_J = r"(?:\s+و\s*|\s+و|و)"
_TEN = BC._TENS
_LOW = (r"(?:(?:" + "|".join(sorted(_ONE, key=len, reverse=True)) + r")\s+عشر(?:ه)?|(?:" + "|".join(sorted(_TEEN, key=len, reverse=True))
        + r")(?:ر)?|(?:(?:" + "|".join(sorted(_ONE, key=len, reverse=True)) + r")\s+و\s*)?" + _TEN + "|"
        + "|".join(sorted(_ONE, key=len, reverse=True)) + ")")
_H = r"(?:" + _TWO_HUNDRED + r"|(?:(?:" + "|".join(_UNIT3) + r")\s*)?" + _HUNDRED + ")"
_BELOW = r"(?:" + _H + r"(?:\s+و\s*" + _LOW + r")?(?!\w)|" + _LOW + r"(?!\w))"
_NUMBER = re.compile(r"(?:(?P<two>الفين|الفان)|(?:(?P<k>" + _BELOW + r")\s+)?(?P<one>الف|الاف)(?!\w))(?:\s+و\s*(?P<r>" + _BELOW + r"))?"
                     + r"(?!\w)|(?P<b>" + _BELOW + ")")


def _low(word):
    word = re.sub(r"\s+", " ", word)
    m = re.fullmatch(r"(\S+) عشره?", word)
    if m and m.group(1) in _ONE:
        return 10 + _ONE[m.group(1)]
    if word.rstrip("ر") in _TEEN:
        return _TEEN[word.rstrip("ر")]
    parts = re.split(r"\s+و\s*", word)
    return sum(_ONE[p] if p in _ONE else BC._PLOT_TENS[p[:-2]] for p in parts)


def _below(word):
    m = re.match(_H, word)
    if not m:
        return _low(word)
    h = m.group(0)
    head = 200 if re.fullmatch(_TWO_HUNDRED, h) else 100 * next((n for w, n in _UNIT3.items() if h.startswith(w)), 1)
    rest = re.sub(r"^\s+و\s*", "", word[m.end():])
    return head + (_low(rest) if rest else 0)


def words(low):
    out = []
    for m in _NUMBER.finditer(low):
        a, b = m.span()
        if not BC._WORD_PREFIX.search(low, max(0, a - 4), a):
            continue
        if m.group("b"):
            value = _below(m.group("b"))
            if value <= 10 and m.group(0) in BC._WORDS:
                continue                                       # the product reads it
        else:
            value = 2000 if m.group("two") else 1000 * (_below(m.group("k")) if m.group("k") else 1)
            value += _below(m.group("r")) if m.group("r") else 0
        out.append((a, b, (float(value),)))
    return out


_M = r"(?:متر|مترا|امتار|م)"
_HALF = re.compile(r"(?:(?P<n>" + BC.NUM + "|" + BC._PLOT_DIM + r")\s*" + _M + r"|(?P<two>مترين)|(?P<one>متر))(?:\s+و\s*(?P<h>نصف|نص|ربع))?(?!\w)")


def halves(low):
    out = []
    for m in _HALF.finditer(low):
        if not (m.group("h") or m.group("two")) or not BC._WORD_PREFIX.search(low, max(0, m.start() - 4), m.start()):
            continue
        base = 2 if m.group("two") else 1 if m.group("one") else BC._plot_value(m.group("n"))
        out.append((m.start(), m.end(), (float(base) + BC._HALF.get(m.group("h") or "", 0),)))
    return out


_DUAL = re.compile(r"(?<!\w)\w{2,}(?:ين|ان|تي)(?!\w)")


def dual(low, numbers):
    """A word of two letters or more and «ين/ان/تي» that is not itself a number word («اربعين»)."""
    said = [(a, b) for a, b, _ in numbers(low)]
    return any(not any(a < m.end() and m.start() < b for a, b in said) for m in _DUAL.finditer(low))


each = [re.compile(r"(?<!\w)[ولبف]{0,2}(?:في\s+)?كل\s+(?!(?:ال)?غرف|(?:ال)?دور|طابق|شي|ما(?!\w)|من(?!\w)|ال)\w+|(?<!\w)(?:ال|لل|بال)واحده?(?!\w)"),
        re.compile(r"(?<!\w)(?:و?ال|لل|بال)(?:شقه|وحده)(?!\w)|(?<!\w)و?شقه\s+(?:رقم\s+)?[0-9a-z](?!\w)")]


def fill(G, words_=True, halves_=True, dual_=True, each_=False):
    """Close the gaps in ``G`` (guards.py): returns what undoes it."""
    was = G.g2, list(G.EXTRA), list(G.EACH)
    G.EACH[:] = each if each_ else []
    G.EXTRA[:] = [read for read, on in ((halves, halves_), (words, words_)) if on]
    G.numbers.cache_clear()
    if dual_:
        plain = G.g2

        def g2(fact):
            if not plain(fact):
                return False
            want = G.needed(fact)
            if fact["kind"] in G.COUNTS and fact["kind"] != "storeys" and all(n == 2 for _, n in want):
                return not dual(G.said(fact["quote"]).low, G.numbers)
            return True
        G.g2 = g2

    def undo():
        G.g2, G.EXTRA[:], G.EACH[:] = was
        G.numbers.cache_clear()
    return undo
