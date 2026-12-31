"""Was a description read right? Every labelled fact lands in one class: right, asked, named, left or wrong.

``score(items)`` compares readings (acs_facts.check) with the labels of labels.py by the rules of the build
contract, 5.3. The verdict decides whether the product changes, so a doubt never counts as right: a line
serves a label only when it quotes its words, is the same thing and says the same in every field judged.
"""
from __future__ import annotations

import collections
import functools
import json
import math
import re

import acs_facts as F
import labels as L

CLASSES = ("right", "asked", "named", "left", "wrong", "unscored")
HARD = ("plot", "storeys", "ruled_out")                    # one wrong fact of these fails the gate
LATE = 25                                                  # seconds: a failed reading counts as slower than this
# One thing under two names. ``near`` counts them, so that a reader sees how often it was needed. Two by two:
# a villa and a chalet are both flats of a project, and not each other.
NEAR = ({"bathroom", "wc"}, {"flat", "villa"}, {"flat", "chalet"}, {"flat", "studio"})
_NEAR_AT_HOME = ({"room", "bedroom"},)                     # «غرف» of a home sleep; those of a mill or an hotel need not
_DWELLINGS = set(F.SPEC["homes"]["roles"])
_THING = {"flats": "flat", "parking": "parking", "basement": "basement", "annex": "annex", "docks": "docks"}
_SIDED = ("street", "entrance", "setback", "docks")
_COUNTED = ("rooms", "element", *_THING)
_ONE_STOREY = ("floor", "storey:0")
_PRINTED = ("role", "name", "scope", "only", "part_of", "each", "what", "side", "when")
_HOUSES = {"duplex", "townhouse", "villa", "compound"}     # each unit stands on the ground: its storeys are the building's


# ── is it the same thing? ────────────────────────────────────────────────────
def _what(fact):
    """(sort, role): a room is one thing whether it is asked for as rooms or as an element."""
    kind = fact["kind"]
    if kind in _COUNTED:
        return "thing", _THING.get(kind) or fact.get("role")
    return kind, fact.get("role") if kind in ("room_size", "room_area", "capacity", "height") else None


def _same(label, line, home):
    """0 for another thing, 1 for the same, 2 for the same under a near name."""
    (sort, role), (other, theirs) = _what(label), _what(line)
    if sort != other:
        return 0
    if home:                                               # part A calls a guest room of a home a bedroom for guests
        role, theirs = ("guest_bedroom" if r == "guest_room" else r for r in (role, theirs))
    if role == theirs != "other":
        return 1
    if kind_is(label, line, "capacity") and theirs is None:   # «لثمانين طفلًا»: his words name no room, and the form asks a label for one
        return 0 if _names_its_room(label) else 2
    if {role, theirs} == {"other", "separate_entrance"} and all(_A_DOOR.match(F.said(f.get("name") or f["quote"]).low) for f in (label, line) if f.get("role") == "other"):
        return 2                                           # «مدخل البضائع», by his word or as a door of its own
    if role == theirs:                                     # a label without a name takes his own words for one
        return int(not label.get("name") or bool((_stems(label["name"]) | _stems(label.get("quote"))) & _stems(line.get("name"))))
    return 2 if any({role, theirs} == near for near in NEAR + _NEAR_AT_HOME * home) else 0


def kind_is(label, line, kind):
    return label["kind"] == line["kind"] == kind


def _names_its_room(label):
    """«قاعة تتسع ٣٠٠», not «لستين طفل»: a reading without the room has lost it."""
    own, low = F._own_words(label), F.said(label["quote"]).low
    return bool(own and own.search(low) or _stems(F.ROLES.get(label.get("role"), {}).get("ar")) & _stems(label["quote"]) or _A_ROOM.search(low))


_A_ROOM = re.compile(r"(?<!\w)(?:و|ال|لل|ب|ل)*(?:قاع|غرف|صال|فصل|فصول|عنبر|جناح|مجلس|مكتب|مصلي|مطعم|كافتيري|انتظار)")
_A_DOOR = re.compile(r"(?:(?:و|ف)?(?:له|لها|لهم|فيه|فيها|مع|ابغي|نبي|ابي|كل \w+|لكل \w+)\s+)*" + F._DOORS.pattern.replace("(?P<name>", "(?:"))


def _stems(words):
    """The words without «و» and «ال»."""
    out = set()
    for word in F.said(str(words or "")).flat.split():
        for lead in ("و", "ال", "لل"):
            word = word[len(lead):] if word.startswith(lead) and len(word) > len(lead) + 2 else word
        out.add(word)
    return out


# ── does it say the same? ────────────────────────────────────────────────────
def _number(value):
    return None if value is None else round(float(value), 6)


def _count(fact):
    """Storeys as one number: the total he gave, or the ground storey and those above it."""
    return fact["total"] if fact.get("total") else 1 + fact.get("above", 0)


def _place(fact, levels, both_only, houses):
    """Where the number belongs, in one name for places that are the same in this building."""
    scope = fact.get("scope") or "building"
    if scope == "flat" and (both_only or fact.get("role") in _DWELLINGS and fact["kind"] in ("room_size", "room_area")
                            or fact["kind"] == "storeys" and houses):
        return "building"
    if fact["kind"] == "building" and scope in _ONE_STOREY:
        return "building"                                  # its size on one storey: _measure_of says so
    if levels == 2 and scope == "upper":
        return "storey:1"
    return "building" if levels == 1 and scope in _ONE_STOREY else scope


def _measure_of(fact, levels):
    """``what`` of a height or a building. A building's two sides, and its size on one storey, are its
    footprint; its area is all of it unless a storey is named, and one storey is all of it."""
    if fact["kind"] != "building":
        return fact.get("what")
    if levels == 1:
        return None
    if fact.get("scope") in _ONE_STOREY or not fact.get("what") and ("w" in fact or "d" in fact):
        return "footprint"
    return None if fact.get("what") == "total" else fact.get("what")


def _same_part(label, line):
    """Do both speak of all, or of the same part? One may name it in fewer words; «شقة أ» is not «شقة ب»."""
    only, theirs = label.get("only"), line.get("only")
    if line.get("role") == "separate_entrance" and not only:
        named = {w for w in _stems(label["quote"]) if re.match(F._SOMEBODY, w)} | _stems(" ".join(re.findall(r"(?<!\w)لل\w+", F.said(label["quote"]).low)))
        return not theirs or not named or bool(named & _stems(theirs))      # whose door it is: more than the label says, or another's door
    if not only or not theirs or only is True:             # True: its words do not matter (corrections.py)
        return bool(only) == bool(theirs)
    only, theirs = _stems(only), _stems(theirs)
    return only <= theirs or theirs <= only


def differs(label, line, levels=None, houses=False):
    """The judged fields in which a line of the same thing does not say what the label says."""
    out, kind, refused = [], label["kind"], F.refused(label)
    if refused != F.refused(line):
        return ["state"]
    if kind in _COUNTED:
        wanted, given = label.get("value"), line.get("value")
        if not refused and (1 if wanted is None else wanted) != (1 if given is None else given):
            out.append("value")
    elif kind == "storeys":
        if "you_choose" not in (label.get("when"), line.get("when")) and _count(label) != _count(line):
            out.append("total")
    else:
        out += [k for k in ("value", "width") if _number(label.get(k)) != _number(line.get(k)) and not (refused and k == "value")]
    sides = [sorted(_number(f[k]) for k in ("w", "d") if f.get(k) is not None) for f in (label, line)]
    if sides[0] != sides[1]:
        out.append("size")
    area, given = _number(label.get("area")), _number(line.get("area"))
    if area != given and not (area is None and len(sides[0]) == 2 and math.isclose(given, sides[0][0] * sides[0][1], rel_tol=1e-6)):
        out.append("area")
    least = "min" if kind == "setback" else None           # a setback alone is the least one
    if not refused and (label.get("bound") or least) != (line.get("bound") or least):
        out.append("bound")
    both = bool(label.get("only")) and bool(line.get("only"))
    # of one part, a storey that the label does not name is printed and never judged: nothing measures that line
    if not (both and not label.get("scope")) and _place(label, levels, both, houses) != _place(line, levels, both, houses):
        out.append("scope")
    what, theirs = _measure_of(label, levels), _measure_of(line, levels)
    if (kind == "building" or "what" in label) and what != theirs:    # a height whose label names none does not judge it
        out.append("what")
    side, theirs = label.get("side"), line.get("side")
    if side != theirs and (kind in _SIDED or theirs):      # of a thing, a side that is not told is only printed
        out.append("side")
    if kind == "entrance" and (label.get("role") or "main") != (line.get("role") or "main"):
        out.append("role")
    if not _same_part(label, line):
        out.append("only")
    if kind in _COUNTED and not both and bool(label.get("part_of")) != bool(line.get("part_of")) and (line.get("part_of") or not _tells_its_part(line)):
        out.append("part_of")
    if label.get("when") != line.get("when"):
        out.append("when")
    return out


def _tells_its_part(line):
    """Of six rooms «four on the first storey»: its place, or the words of the part, say that it is a share."""
    return bool(line.get("only")) or str(line.get("scope")).startswith("storey:")


def _besides(label, line):
    """The fields that still differ where the two say the same, by the nearest of the label's right readings:
    printed and counted, never judged (contract 5.3)."""
    ways = [{}, *[way for way in label.get("or", ()) if isinstance(way, dict)]]
    return min(([k for k in _PRINTED if {**label, **way}.get(k) != line.get(k)] for way in ways), key=len)


# ── the words they rest on ───────────────────────────────────────────────────
@functools.lru_cache(maxsize=65536)
def _spans(text, quote, second):
    """Every place his text holds these words: where a short quote stands twice, either may be meant."""
    return tuple(span for q in (quote, second) if q for span in F.places(text, q))


def _touch(text, one, other):
    return _meet(_words(text, one), _words(text, other))


def _meet(spans, others):
    return any(a < y and x < b for a, b in spans for x, y in others)


def _words(text, fact):
    return _spans(text, fact.get("quote") or "", fact.get("d_quote") or "")


def _asked_words(text, line):
    """The words an asked line rests on. One is asked about because its quote does not stand in his text: then
    the longest run of its words that does, when it is half of them."""
    words, quote = _words(text, line), F.said(line.get("quote") or "").flat.split()
    for size in range(len(quote) - 1, len(quote) // 2 - (len(quote) % 2 == 0), -1) if not words else ():
        for at in range(len(quote) - size + 1):
            words += _spans(text, " ".join(quote[at:at + size]), "")
        if words:
            break
    return words


def _start(text, fact):
    return min((a for a, _ in _words(text, fact)), default=len(text))


# ── one text ─────────────────────────────────────────────────────────────────
class Judged:
    """The verdict on one reading. ``facts``: [{"fact", "state", "near", "lines", "why"}] in label order;
    ``more``: the read lines that are one more wrong; ``seen``: what is only counted."""

    def __init__(self, row, reading):
        self.row, self.text, self.reading = row, row["text"], reading
        self.home = L.home(row)
        every = L.facts(row)
        self.facts = [{"fact": f, "state": None, "near": False, "lines": [], "why": ""} for f in every
                      if f["kind"] not in ("unclear", "wish") and not f.get("may") and not f.get("again")]
        self.unclear = [f for f in every if f["kind"] == "unclear"]
        self.spare = [f for f in every if f["kind"] not in ("unclear", "wish") and (f.get("may") or f.get("again"))]
        above = any(f["kind"] in ("annex", "basement") or f.get("role") in ("annex", "basement", "mezzanine") for f in every if not F.refused(f))
        whole = {_count(f) for f in every if f["kind"] == "storeys" and not (f.get("scope") or f.get("only") or f.get("bound") or f.get("when"))}
        self.levels = whole.pop() if len(whole) == 1 else None
        if self.levels == 1 and above:                     # «دور وربع»: the one storey is not the whole building
            self.levels = None
        names = row.get("type")
        named = {names} if isinstance(names, str) else set(names or ())
        self.houses = bool(named & _HOUSES) and sum(f["kind"] == "storeys" for f in every) == 1
        self.more, self.seen = [], collections.Counter()
        if reading is None:
            for one in self.facts:
                one.update(state="left", why="no reading")
            return
        self.lines = [x["fact"] for x in reading["lines"] if x["state"] == "read"]
        self.numbers = [x["n"] for x in reading["lines"] if x["state"] == "read"]
        self.asks = [x["fact"] for x in reading["lines"] if x["state"] != "read"]
        self.taken = {}                                    # line -> the label it serves
        for one in self.facts:
            if not _comparable(one["fact"]):
                one.update(state="unscored", why="no shape of the prompt")
        self._serve()
        self._judge()

    # which line serves which label
    def _serve(self):
        open_ = [n for n, one in enumerate(self.facts) if not one["state"]]
        options = {n: self._options(self.facts[n]["fact"]) for n in open_}
        served = {}

        def place(n, tried):
            for i, near in options[n][0]:
                if i in tried:
                    continue
                tried.add(i)
                if i not in self.taken or place(self.taken[i], tried):
                    self.taken[i], served[n] = n, ([i], near)
                    return True
            return False

        for n in open_:
            place(n, set())
        for n in open_:                                    # several lines that say one label together
            for lines, near in options[n][1] if n not in served else ():
                if not any(i in self.taken for i in lines):
                    self.taken.update(dict.fromkeys(lines, n))
                    served[n] = (lines, near)
                    break
        for n, (lines, near) in served.items():
            besides = _besides(self.facts[n]["fact"], self.lines[lines[0]]) if len(lines) == 1 else []
            self.facts[n].update(state="right", near=near, lines=lines, why=", ".join(besides))

    def _options(self, label):
        """([(line, near)…] each alone, best first; [(lines, near)…] together)."""
        alone, together = [], []
        base, ways = {k: v for k, v in label.items() if k not in L._MARKS}, label.get("or", ())
        for rank, way in enumerate([{}, *[w for w in ways if isinstance(w, dict)]]):
            for i, near in self._fits(base, way):
                if i not in [x for _, x, _ in alone]:
                    alone.append((rank, i, near))
        parts = [i for i, _ in self._fits(base, {}, sum_=True)]
        scopes = {(self.lines[i].get("scope"), self.lines[i].get("only")) for i in parts}
        if len(parts) > 1 and len(scopes) == 1 and sum(self.lines[i].get("value") or 1 for i in parts) == label.get("value"):
            together.append((parts, any(_same(base, self.lines[i], self.home) == 2 for i in parts)))
        for way in [w for w in ways if isinstance(w, list)]:
            chosen, near = [], False
            for fields in way:
                fit = next(((i, n) for i, n in self._fits(base, fields) if i not in chosen), None)
                if fit is None:
                    break
                chosen.append(fit[0])
                near = near or fit[1]
            else:
                together.append((chosen, near))
        return [(i, near) for _, i, near in sorted(alone, key=lambda x: (x[0], x[2]))], together

    def _fits(self, base, fields, sum_=False):
        """[(line, near)…] of the read lines that say the label, with ``fields`` of another right reading."""
        label = {k: v for k, v in {**base, **fields}.items() if v is not None or k == "what"}
        out = []
        for i, line in enumerate(self.lines):
            same = _same(label, line, self.home) if _touch(self.text, label, line) else 0
            same = 0 if same == 2 and {"role", "kind"} & set(fields) else same    # near the label's own name, not near another reading
            wrong = differs(label, line, self.levels, self.houses) if same else ["thing"]
            if same and not (set(wrong) - {"value"} if sum_ else wrong):
                out.append((i, same == 2))
        return out

    # what the other labels and lines are
    def _judge(self):
        asked = [span for line in self.asks for span in _asked_words(self.text, line)]
        for one in self.facts:
            if not one["state"] and _meet(asked, _words(self.text, one["fact"])):
                one["state"] = "asked"
        free = [i for i in range(len(self.lines)) if i not in self.taken and not self._harmless(i)]
        in_text = sorted((n for n, one in enumerate(self.facts)), key=lambda n: (_start(self.text, self.facts[n]["fact"]), n))
        for i in free:
            line = self.lines[i]
            touched = [n for n in in_text if _touch(self.text, self.facts[n]["fact"], line)]
            open_ = [n for n in touched if self.facts[n]["state"] in (None, "unscored")]
            kin = [n for n in open_ if _same(self.facts[n]["fact"], line, self.home)]    # a fault of the thing itself first
            if open_:
                one = self.facts[(kin or open_)[0]]
                if one["state"] != "unscored" and self._narrowed(one["fact"], line):
                    one.update(state="named", lines=[i], why="told of a part only")
                elif one["state"] != "unscored" and self._in_his_words(one["fact"], line):
                    one.update(state="named", lines=[i], why="told in his own words")
                elif one["state"] != "unscored":
                    one.update(state="wrong", lines=[i], why=self._why(one["fact"], line))
            elif self._a_share(line, touched):
                self.seen["near"] += 1
            elif touched or any(_touch(self.text, u, line) for u in self.unclear + self.spare):
                near = [self.facts[n]["fact"] for n in touched if _same(self.facts[n]["fact"], line, self.home)] or \
                    [f for f in self.spare if _touch(self.text, f, line)]
                self.more.append({"line": line, "why": self._why(near[0], line) if near else "a second line on these words"})
            elif line["kind"] != "coverage" and any(_touch(self.text, {"quote": x["quote"]}, line) for x in self.row["not_requests"]):
                self.seen["not_request"] += 1
                self.more.append({"line": line, "why": "he does not ask for it"})
            else:
                self.seen["no_label"] += 1
                self.seen["no_label_hard"] += _is_hard(line)
                self.more.append({"line": line, "why": "no label", "counted": False})
        for one in self.facts:
            if not one["state"] and self._told_with_its_size(one["fact"]):
                one.update(state="right", why="told with its size")
            if not one["state"] and self._a_wish(one["fact"]):
                one.update(state="right" if self._a_thing_of_his_own(one["fact"]) else "named", why="told as a wish")
            if not one["state"]:
                one["state"] = "named" if self._named(one["fact"]) else "left"

    def _why(self, label, line):
        return "another thing" if not _same(label, line, self.home) else ", ".join(differs(label, line, self.levels, self.houses)) or "said twice"

    def _narrowed(self, label, line):
        """Does the line say the label, but of a part in his words? He is told it, and nothing is measured:
        lost to the review, not false. A storey count, a plot and a refusal are not let off."""
        if not line.get("only") or _is_hard(label) or not _same(label, line, self.home):
            return False
        if label.get("only"):                              # his own flat, without the storey it is on
            return not line.get("scope") and differs(label, line, self.levels, self.houses) == ["scope"]
        away = {"scope"} if not line.get("scope") and _stems(line["only"]) & _stems(label.get("scope_quote")) else set()
        return set(differs(label, line, self.levels, self.houses)) - away == {"only"}    # «في الدور الأخير» as a part

    def _a_share(self, line, touched):
        """One more line that only says which part of a fact already told: «مجلسين (رجال ونساء)» with the men's as
        one of the two, or «ميضأة للرجال والنساء» told for each of them."""
        if F.refused(line) or not (line.get("part_of") and line.get("value") in (None, 1) or line.get("only")):
            return False
        for one in (self.facts[n] for n in touched if self.facts[n]["state"] in ("right", "named")):
            fact = one["fact"]
            if line.get("part_of") and fact["kind"] in _COUNTED and not F.refused(fact) and line["kind"] in _COUNTED \
                    and (_same(fact, line, self.home) or {fact.get("role"), line.get("role")} <= {"majlis", "majlis_men", "majlis_women"}):
                return True
            if one["state"] == "named" and self._narrowed(fact, line):
                return True
        return False

    def _in_his_words(self, label, line):
        """Is the thing told under his own word for it, and all else as the label says? «باب تنزيل» for a dock: he
        reads what he wrote, and nothing is measured. A refusal is not let off."""
        if line.get("role") != "other" or label["kind"] not in _COUNTED or _is_hard(label) or F.refused(line):
            return False
        own = {**{k: v for k, v in label.items() if k != "role"}, "kind": line["kind"], "role": "other", "name": line.get("name")}
        return bool(_stems(line.get("name")) & _stems(label["quote"])) and set(differs(own, line, self.levels, self.houses)) <= {"only"}

    def _harmless(self, i):
        """True, and no new demand: a wish, a share of the land on words whose own label is settled, a fact that
        may be left out, and a thing named alone beside its own right size, area or count."""
        line = self.lines[i]
        if line["kind"] == "wish":
            self.seen["wish"] += 1
            return True
        if line["kind"] == "coverage":
            states = [one["state"] for one in self.facts if _touch(self.text, one["fact"], line)]
            return None not in states and bool(states or any(_touch(self.text, f, line) for f in self.unclear + self.spare))
        if line["kind"] == "flats" and not F.refused(line) and not any(k in line for k in ("value", "scope", "only", "when", "bound")) \
                and not any(_touch(self.text, {"quote": x["quote"]}, line) for x in self.row["not_requests"]):
            self.seen["near"] += 1                         # «ارتفاع الدور للشقق»: that he builds flats is no new demand
            return True
        for fact in self.spare:
            if any(i == n for way in [{}, *[w for w in fact.get("or", ()) if isinstance(w, dict)]]
                   for n, _ in self._fits({k: v for k, v in fact.items() if k not in L._MARKS}, way)):
                self.seen["near"] += 1
                return True
        if line["kind"] in ("rooms", "element") and not F.refused(line) and not any(k in line for k in ("value", "side", "when", "bound")):
            for one in self.facts:
                fact = one["fact"]
                bare = {"kind": "rooms", **{k: fact[k] for k in ("role", "name", "scope", "only") if k in fact}}
                if one["state"] == "right" and fact.get("role") and fact["kind"] in ("room_size", "room_area", "capacity", "height", "rooms", "element") \
                        and not F.refused(fact) and _touch(self.text, fact, line) and _same(bare, line, self.home) \
                        and not differs(bare, line, self.levels, self.houses):
                    self.seen["near"] += 1
                    return True
        return False

    def _told_with_its_size(self, fact):
        """«صالة داخلية تاخذ ٣٠ كرسي»: the hall itself, asked for without a number, is in the line that counts the seats."""
        return fact["kind"] in ("rooms", "element") and not F.refused(fact) and not any(k in fact for k in ("value", "side", "when", "bound")) and any(
            line["kind"] in ("room_size", "room_area", "capacity") and not F.refused(line) and line.get("role") == fact.get("role")
            and _touch(self.text, fact, line) for line in self.lines)

    def _named(self, fact):
        """At least half of the label's words stand in what he is told was not read."""
        return self._half_in(fact, [x["quote"].strip("… ") for x in self.reading["mentioned"]])

    def _a_wish(self, fact):
        """«وأقفال ذكية» as a wish: he is told it in his words. A refusal is not let off."""
        return fact["kind"] in ("rooms", "element") and not F.refused(fact) and self._half_in(
            fact, [line["quote"] for line in self.lines if line["kind"] == "wish"])

    @staticmethod
    def _a_thing_of_his_own(fact):
        """A thing ACS has no name for («أقفال ذكية»), said without a number or a place: as a wish he loses no more than
        a search for its name in the plan. A room, «٣ غرف ترجمة في الدور الثاني» or a thing ACS knows is only named."""
        return fact["kind"] == "element" and fact.get("role") == "other" and not any(k in fact for k in ("value", "scope", "side"))

    def _half_in(self, fact, quotes):
        spans = [s for quote in quotes for s in _spans(self.text, quote, "")]
        return any(2 * sum(max(0, min(b, y) - max(a, x)) for x, y in set(spans)) >= b - a for a, b in _words(self.text, fact))

    def type(self):
        """(class or None, why): the building's type, judged when the reading gives one."""
        kind = self.reading and self.reading["type"]
        if not kind:
            return None, ""
        if not L.types_of(self.row):
            return "unscored", "no program id"
        if kind["state"] != "read":
            return "asked", kind["id"]
        return ("right", "") if kind["id"] in L.types_of(self.row) else ("wrong", kind["id"])

    def told(self):
        """How many right facts no row measures."""
        measured = {int(r["id"][5:]) for r in F.rows(self.text, self.reading) if str(r.get("id", "")).startswith("read-") and r["metric"] != F.TOLD}
        return sum(one["state"] == "right" and not any(self.numbers[i] in measured for i in one["lines"]) for one in self.facts)


def _comparable(fact):
    """Is the label in a shape the prompt knows? Another one is never guessed."""
    known = {k: v for k, v in fact.items() if k not in L._MARKS}
    return "shape" not in F.parse(json.dumps({"facts": [known]}))["facts"][0].get("why", ())


# ── all of them ──────────────────────────────────────────────────────────────
def score(items):
    """The numbers of 5.3 over [{"row", "reading", "seconds", "cents", "error"}]. A reading of None with an
    error is a failed one: its facts are left. Without an error the text was never tried."""
    out = {"texts": len(items), "left_out": 0, "read": 0, "failed": 0, "not_read": 0, "facts": 0,
           **dict.fromkeys(CLASSES, 0), "told": 0, "near": 0}
    kinds, scopes, hard = collections.defaultdict(_blank), collections.defaultdict(_blank), dict.fromkeys(HARD, 0)
    extra, seconds = {"not_request": 0, "no_label": 0, "no_label_hard": 0, "wish": 0, "no_type": 0, "unjudged": 0}, []
    for item in items:
        if item["reading"] is None and not item.get("error"):
            out["not_read"] += 1
            continue
        failed = item["reading"] is None
        out["failed" if failed else "read"] += 1
        seconds.append(max(item.get("seconds") or 0, LATE + 1) if failed else item.get("seconds") or 0)
        judged = Judged(item["row"], item["reading"])
        for one in judged.facts:
            fact, state = one["fact"], one["state"]
            out["facts"] += 1
            for part in (out, kinds[fact["kind"]], scopes[fact.get("scope") or "building"]):
                part[state] += 1
            kinds[fact["kind"]]["facts"] += 1
            scopes[fact.get("scope") or "building"]["facts"] += 1
            out["near"] += one["near"]
            extra["unjudged"] += state == "right" and bool(one["why"])
            if state == "wrong":
                _harden(hard, fact, judged.lines[one["lines"][0]])
        for one in judged.more:
            if one.get("counted", True):
                line = one["line"]
                for part in (out, kinds[line["kind"]], scopes[line.get("scope") or "building"]):
                    part["wrong"] += 1
                _harden(hard, line)
        if failed:
            continue
        state, _ = judged.type()
        if state:
            out["facts"] += 1
            kinds["type"]["facts"] += 1
            out[state] += 1
            kinds["type"][state] += 1
        else:
            extra["no_type"] += 1
        out["told"] += judged.told()
        out["near"] += judged.seen["near"]
        for name in ("not_request", "no_label", "no_label_hard", "wish"):
            extra[name] += judged.seen[name]
    return {**out, "by_kind": dict(sorted(kinds.items())), "by_scope": dict(sorted(scopes.items())), "hard": hard, "extra": extra,
            "seconds": {"p50": _rank(seconds, 0.5), "p90": _rank(seconds, 0.9)}, "cents": round(sum(item.get("cents") or 0 for item in items), 4)}


def _blank():
    return {"facts": 0, **dict.fromkeys(CLASSES, 0)}


def _of(sort, fact):
    return fact["kind"] == sort or sort == "ruled_out" and F.refused(fact)


def _harden(hard, *facts):
    """The three sorts where one wrong fact fails the gate: the label's or the line's."""
    for sort in HARD:
        hard[sort] += any(_of(sort, f) for f in facts)


def _is_hard(line):
    return any(_of(sort, line) for sort in HARD)


def _rank(values, share):
    """The least number that ``share`` of the values do not pass."""
    return sorted(values)[math.ceil(share * len(values)) - 1] if values else None


GATE = (("every text tried", lambda s: s["not_read"] == 0), ("wrong at most 1 %", lambda s: s["wrong"] <= 0.01 * s["facts"]),
        ("none wrong in plot, storeys or ruled out", lambda s: not any(s["hard"].values())), ("left at most 2 %", lambda s: s["left"] <= 0.02 * s["facts"]),
        ("right at least 95 %", lambda s: s["right"] >= 0.95 * s["facts"]), ("nine of ten under 25 s", lambda s: (s["seconds"]["p90"] or 0) < LATE))


def gate(scored, false=None):
    """(passed, [what it missed]) of section 7. passed is None while there is no verdict: a text was never tried
    or left out, or a line stands on no label and nobody read it. ``false`` is what the hand reading of those
    lines found: (how many are false, how many of them in plot, storeys or ruled out)."""
    more, worst = false or (0, 0)
    told = {**scored, "wrong": scored["wrong"] + more, "hard": {**scored["hard"], "by hand": worst}}
    missed = [name for name, holds in GATE if not holds(told)]
    if scored["not_read"] or scored["left_out"]:
        return None, missed
    if missed or not scored["facts"]:
        return False, missed
    return (None if scored["extra"]["no_label"] and false is None else True), missed
