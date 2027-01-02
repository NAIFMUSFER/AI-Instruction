"""What an AI read in a building description, held to the description's own words.

The AI writes facts, each with the words it rests on (acs_facts.json says which kinds, roles and limits).
This module never reads a description by itself. It
  parse()  takes the AI's reply into one shape, or refuses it;
  check()  asks nine guards of every fact. One that fails becomes a question: it is never corrected or
           dropped. What he wrote and no fact holds is named to him;
  rows()   turns the facts that stand into the rows a plan is checked with (acs_brief_check);
  lines()  makes the list he sees. Every word of it is his own or this code's, never the AI's.
Number words, units, storeys, refusals, scopes, room families and sides belong to acs_brief_check, shares
to acs_plot_rules, docks to warehouse_planning: they are read from there, and acs_facts.json holds only
what they lack.
"""
from __future__ import annotations

import bisect
import functools
import json
import re
from pathlib import Path

import acs_brief_check as BC
import acs_plot_rules as PL
import acs_programs as P
import acs_storey_names as NAMES
import warehouse_planning as WP

SPEC = json.loads(Path(__file__).with_name("acs_facts.json").read_text(encoding="utf-8"))
MARK, VERSION = BC.READ_MARK, SPEC["version"]
KINDS, ROLES, SCOPES = SPEC["kinds"], SPEC["roles"], SPEC["scopes"]
TOLD = "stated_told"          # printed and told to him, never measured
QUOTE = 60                    # characters of his words in a question
QUESTIONS = 3
PLACES = 30                   # a quote repeated more often than this is not looked up again


class FactsError(ValueError):
    """The reply is not one JSON object of facts."""


def vocabulary():
    """The lists the prompt writes out, in file order."""
    return {"types": list(P.PROGRAMS), "whys": list(SPEC["why"]), "roles": list(ROLES)}


@functools.lru_cache(maxsize=1)
def shape():
    """The reply as a JSON schema, for a service that can be held to one (parse still reads whatever comes). One flat
    fact: a service may allow 24 fields that can be left out, and this has fewer. His words of a scope go with it."""
    words, truth, seen = {"type": "string"}, {"type": "boolean"}, {}
    numbers = dict.fromkeys(name for kind in KINDS.values() for part in ("measures", "counts") for name in kind.get(part, ()))
    one = lambda codes: {"type": "string", "enum": list(codes)}
    whole = lambda fields: {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    for kind in KINDS.values():
        for name, codes in kind.get("codes", {}).items():
            seen.setdefault(name, {}).update(dict.fromkeys(codes))
    fact = {"quote": words, "kind": one(KINDS), "role": one([*ROLES, "other", *seen.pop("role")]), "name": words,
            **{name: one(codes) for name, codes in seen.items()}, **{name: {"type": "number"} for name in numbers},
            "d_quote": words, "each": truth,
            "scope": whole({"quote": words, "is": one([*SCOPES, *("storey:%d" % n for n in range(61))])}),
            "only": words, "part_of": truth, "when": one(SPEC["when"]), "bound": one(SPEC["bound"]), "about": one(KINDS)}
    return whole({"schema": one([SPEC["schema"]]), "building_type": {"anyOf": [one(P.PROGRAMS), {"type": "null"}]}, "type_quote": words,
                  "facts": {"type": "array", "items": {**whole(fact), "required": ["quote", "kind"]}},
                  "not_asked": {"type": "array", "items": whole({"quote": words, "why": one(SPEC["why"])})}})


# ── the reply, in one shape ──────────────────────────────────────────────────
_NUMBERS = {name for kind in KINDS.values() for part in ("measures", "counts") for name in kind.get(part, ())}
_FLAGS, _WORDS = ("part_of", "each"), ("only", "scope_quote", "d_quote", "name", "about")
_THINGS = {kind["thing"]: name for name, kind in KINDS.items() if "thing" in kind}
_BAD = object()


def parse(raw):
    """The AI's answer: one JSON object, alone or in one code fence. A fact that is not in the shape of
    its kind keeps its place, with ``why``."""
    body = raw.strip() if isinstance(raw, str) else ""
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", body, re.S)
    try:
        value = json.loads(fenced.group(1) if fenced else body)
    except (ValueError, RecursionError):
        raise FactsError("not one JSON object") from None
    if not isinstance(value, dict) or not isinstance(value.get("facts"), list):
        raise FactsError("not a reply of facts")
    said_type, left = value.get("building_type"), value.get("not_asked")
    return {"schema": SPEC["schema"],
            "building_type": said_type if isinstance(said_type, str) and said_type in P.PROGRAMS else None,
            "type_quote": _words(value.get("type_quote")),
            "facts": [_fact(item) for item in value["facts"]],
            "not_asked": [{"quote": _words(x["quote"]), "why": x["why"] if _one_of(x.get("why"), SPEC["why"]) else "other"}
                          for x in (left if isinstance(left, list) else []) if isinstance(x, dict) and _words(x.get("quote"))]}


_ELSEWHERE = re.compile(r"(?<!\w)[وب]?(?:فوق|تحت|علوي|علويه|سفلي|سفليه)(?!\w)")


def _where_it_stands(text, facts):
    """«مكتبة في الدور الثاني بمساحة 120»: the size said on, in the same sentence, of a room that one line alone names
    is of the room there. «…الأرضي، والمجلس اللي فوق ٥ في ٦» names another place, and «المطبخ الرئيسي» perhaps another room."""
    low = said(text).low
    named = {}
    for f in facts:
        if f["kind"] == "rooms" and not refused(f):
            named.setdefault((f.get("role"), f.get("name")), []).append(f)

    def said_on(room, f):
        own = _own_words(room)
        for a, b in places(text, room["quote"]):
            for x, y in places(text, f["quote"]):
                if x <= a and b <= y:
                    return True                            # one quote holds both
                more = low[b:y]
                if b <= x and not re.search(r"[\n.؛;]", low[b:x]) and not _ELSEWHERE.search(more) and not scopes_in(more) and not (own and own.search(more)):
                    return True
        return False

    def placed(f):
        his = named.get((f.get("role"), f.get("name")), ())
        if f["kind"] not in ("room_size", "room_area") or "scope" in f or "only" in f or len(his) != 1 or "only" in his[0]:
            return f
        one_place = str(his[0].get("scope")).startswith(("storey:", "basement", "annex"))      # not «12 rooms a storey»
        return {**f, "scope": his[0]["scope"], "scope_quote": his[0].get("scope_quote", "")} if one_place and said_on(his[0], f) else f
    return [placed(f) for f in facts]


# «فوق», «في الأعلى», «طابق علوي», «فوق المعرض»: above, and no word that it is so in each storey there.
_ONLY_ABOVE = re.compile(r"\s*[وف]?(?:في\s+)?(?:[بل]?(?:ال)?(?:اعلي|علوي|علويه)|(?:ال|ل)?(?:دور|طابق|طبقه)\s+(?:ال)?علويه?|فوق(?:ه|ها|هم|هن|نا)?(?:\s+(?:ال)\w+)?)\s*")


# «والادوار العلوية ست شقق»: of several storeys, and no word that it is so in each.
_THE_UPPER_ONES = re.compile(r"\s*[وف]?(?:في\s+)?(?:[بل]?(?:ال)?(?:باقي|بقيه)\s+)?[بل]?(?:ال|لل)?(?:ادوار|طوابق)(?:\s+(?:ال)?(?:علويه|عليا|باقيه|ثانيه|اللي\s+فوقه?|الي\s+فوقه?|فوقه?))*\s*|\s*[وف]?(?:اللي|الي)\s+فوقه?\s*")


def _only_above(text, fact):
    if fact.get("scope") != "upper" or not _ONLY_ABOVE.fullmatch(said(fact.get("scope_quote", "")).low):
        return False
    return not any(scope_at(said(text).low, a, b) for a, b in places(text, fact["quote"]))


def _above(text, facts):
    """«4 غرف نوم فوق» of two storeys is the first storey's. Of more it is no number of each of them: several things are
    asked about (g5), and one of them, or a number in a building whose storeys he does not count, stands with his own word."""
    found = [f for f in facts if _only_above(text, f)]
    levels = _levels_known([f for f in facts if f["kind"] == "storeys" and not guards(text, f)]) if found else None

    def stands(f):
        if levels == 2 or levels == 1 and not refused(f):  # of one storey, g7 asks which of the two he means
            return {**f, "scope": "storey:1"}
        if refused(f) or levels and f.get("value", 1) > 1:      # «بدون صالة فوق»: in none of them
            return f
        bare = {k: v for k, v in f.items() if k not in ("scope", "scope_quote")}
        return {**bare, "only": "%s، %s" % (f["only"], f["scope_quote"]) if "only" in f else f["scope_quote"]}
    return [stands(f) if any(f is x for x in found) else f for f in facts]


def _words(value):
    return value.strip() if isinstance(value, str) else ""


def _one_of(value, codes):
    return isinstance(value, str) and value in codes


def _fact(item):
    item = item if isinstance(item, dict) else {}
    if isinstance(item.get("scope"), dict):
        item = {**item, "scope": item["scope"].get("is"), "scope_quote": item["scope"].get("quote")}
    known = _one_of(item.get("kind"), KINDS)
    if known and item["kind"] != "setback" and _one_of(item.get("side"), _NEAR) and _NEAR[item["side"]].search(said(_words(item.get("quote"))).low):
        item = {**item, "side": None}                      # «رصيفين من الخلف»: no compass side, and his quote keeps the words
    if known and item["kind"] == "entrance" and item.get("side") is None and item.get("value") == _doors_of(said(_words(item.get("quote"))).low) != None:
        item = {**item, "value": None}                     # «المداخل اثنين»: _door takes the number from his words
    # A direction belongs to the entrance named in the owner's own quotation.
    # Older readers only knew main/guest and mislabeled a service entrance as main.
    if known and item["kind"] == "entrance" and BC._SERVICE_LABEL.search(BC.plain(_words(item.get("quote")))):
        item = {**item, "role": "service"}
    fact, bad = {"kind": item["kind"] if known else "unclear", "quote": _words(item.get("quote"))}, not known
    for name, value in item.items() if known else ():
        value = None if name in fact or value is None else _field(fact["kind"], name, value)
        if value is _BAD:
            bad = True
        elif value is not None:
            fact[name] = value
    if fact.get("scope") == "building" and "scope_quote" not in fact or (fact["kind"], fact.get("scope")) in _NO_SCOPE:
        fact = {k: v for k, v in fact.items() if k not in ("scope", "scope_quote")}
    if fact["kind"] == "entrance" and "side" not in fact and not bad:
        fact = _door(fact)
    if "name" in fact and not places(fact["quote"], fact["name"]) and _of_his_words(fact["name"], fact["quote"]):
        fact["name"] = re.sub(r"(?s)^(.{1,40})(?!\w).*", r"\1", _FILLER.sub("", fact["quote"])).strip()[:40]   # «فرن» for «فيها فرنين»: his own words name it
    if not fact["quote"]:
        fact["why"] = ["G1"]
    elif bad or _lacks(fact):
        fact["why"] = ["shape"]
    else:
        return _reshape(fact)
    return fact


# The words of a side that is no compass side, whole: «غرفة إمام»، «أجانب»، «مخلفات»، «بواجهة زجاجية» and «جنب المجلس» say none.
_NEAR = {side: re.compile(r"(?<!\w)(?:" + words + r")(?!\w)") for side, words in (
    ("front", r"[وب]?(?:ال)?(?:امامي|اماميه)|(?:من|في)\s+(?:ال)?امام|[وفب]?قدام"),
    ("back", r"[وب]?(?:ال)?(?:خلف|خلفي|خلفيه)|[وفب]?ورا"),
    ("sides", r"[وب]?(?:ال)?(?:جانبين|جانبي|جانبيه|جوانب)"), ("all", r"(?:كل|جميع)\s+(?:الجهات|الجوانب)"))}
_NO_SCOPE = {("height", "floor"), ("coverage", "storey:0")}     # the height of every storey, the share of the land under the ground one


def _door(fact):
    """A door without a compass side: somebody's own («باب للموظفين»، «مدخل الضيوف لحاله»), a number of doors
    («المداخل اثنين»), one for later or of each flat, or else his whole words as a wish («المدخل على شارع ١٥»).
    Where they do say a side, or refuse the door, or give no such number, the fact has lost it."""
    low, more = said(fact["quote"]).low, {k: v for k, v in fact.items() if k not in ("kind", "role")}
    his, doors = _DOORS.search(low), _doors_of(low)
    if _SIDES.search(low) or his and _no_door(low, his) or fact.get("value") not in (None, doors, None if doors else 1):
        return fact
    if not his and numbers(low):
        return fact                                        # «المكتب ٤ في ٥» is no door
    if doors:
        more["value"] = doors
    if his and _own_door(low, fact, doors) and not any(v not in (1.0, doors) for _, _, values in numbers(low) for v in values):
        return {**more, "kind": "element", "role": "separate_entrance"}
    if his and more.keys() & {"value", "when", "scope", "bound"}:
        a, b = said(fact["quote"]).span(his.start("name"), his.end("name"))
        return {**more, "kind": "element", "role": "other", "name": fact["quote"][a:b] if doors or len(fact["quote"]) > 40 else fact["quote"]}
    return {"kind": "wish", "quote": fact["quote"]}


_SIDES = re.compile("|".join(r"(?<!\w)\w{0,3}" + word for word in BC._SIDE_KEY) + r"|(?<!\w)(?:north|south|east|west|(?:ال)?قبل(?:ه|ي)|(?:ال)?بحري)")
_DOORS = re.compile(r"(?<!\w)[وبل]?(?P<name>(?:ال)?(?:مدخل|مداخل|باب|ابواب|بوابه|بوابات|مدخلين|بابين|بوابتين)(?:ه|ها|هم|هن|نا)?)(?!\w)")
_MANY_DOORS = re.compile(r"\s+(?:مداخل|ابواب|بوابات)(?!\w)")
_DOORS_ARE = re.compile(r"(?:مداخل|ابواب|بوابات)(?:ها|هم|نا)?\s*(?:عددها\s*)?[:=]?\s*$")
_TWO_DOORS = re.compile(r"(?<!\w)[وبل]?(?:ال)?(?:مدخلين|بابين|بوابتين)(?!\w)")
_ALONE_WORD = r"(?:ال)?(?:منفصل|مستقل|خاص|لحال|لوحد)(?:ا|ه|هم|ها|ين)?(?!\w)"
_INSIDE = re.compile(r"(?<!\w)(?:ال)?(?:داخلي\w?|داخل|جوا|جوه)(?!\w)")
_ONE_DOOR = re.compile(r"(?<!\w)(?:نفس\w{0,2}|(?:ال)?مشترك\w{0,2}|(?:ال)?موحد|سوا|مع بعض|واحده?)(?!\w)")
_SOMEBODY = (r"(?:و|ال|لل|ل)*(?:ضيوف|ضيف|رجال|رجاجيل|حريم|نسا|نسوان|سيدات|عائل|عايل|عوائل|عوايل|اهل|عيال|خدم|خادم|شغال|عمال|عامل|موظف|ستاف|زوار|زبون|زبا[ئي]ن|عملا|"
             r"مرضي|مريض|مراجع|طلاب|طالب|معلم|مدرسين|مدرسات|سكان|نزلا|مستاجر|سواق|مصلين|مصليات|امام|خطيب|اطبا|دكاتر|مندوب|جمهور|بضاع|بضا[ئي]ع|توريد|شاحن|سيار|اسعاف|طوارئ|طواري|خدمه|خدمات)")
_HIS_DOOR = re.compile(_DOORS.pattern + r"\s+(?:(?:" + _SOMEBODY + r"\w*|يكون|تكون|له|لها|لهم|صغير\w?|كبير\w?|ثاني\w?|خارجي\w?)\s+){0,2}" + _ALONE_WORD)
_DOOR_FOR = re.compile(_DOORS.pattern + r"\s+(?:(?:صغير|كبير|ثاني|خلفي|جانبي|خارجي|واسع|عريض|اخر|اضافي)\w?\s+)?(?P<who>" + _SOMEBODY + r"\w*)")
_THEY_HAVE = re.compile(r"(?P<who>" + _SOMEBODY + r"\w*)\s+(?:يكون\s+)?(?:ل(?:ه|ها|هم)\s+)ب?" + _DOORS.pattern.replace("(?P<name>", "(?:"))
_ITS_DOOR = re.compile(r"(?<!\w)(?:و|ف)?(?:ل\w+|كل \w+)\s+ب?(?:مدخل|باب|بوابت)(?:ه|ها|هم)(?!\w)")      # «وللعيادة مدخلها»، «كل واحد بمدخله»
_NOT_HERE = re.compile(r"(?<!\w)[وف]?(?:ما|لا|مو|مب|مش|محد|ما(?:له|لها|لهم|ن?بي|يب|ي?حتاج)\w*|بدون|بلا|بلاش|دون|ممنوع|no|not|without)(?!\w)")
_LACKS = re.compile(r"(?<!\w)(?:بدون|بلا|دون|من غير|ما (?:يفتح|تفتح|يطل|تطل|يكون|تكون|يمر|تمر|يشوف|يكشف))(?!\w)")


def _no_door(low, his):
    """Is the door itself refused? «باب الحمام ما يفتح على المجلس» and «مدخل بدون عتبة» refuse another thing."""
    return any(m.start() < his.start("name") or not _LACKS.match(low, m.start()) for m in _NOT_HERE.finditer(low)) \
        or bool(re.search(r"(?<!\w)(?:زايد|زايده|بدل|ليه|ليش)(?!\w)", low) or _AFTER.search(low) or _GIVEN_UP.search(low) or _DONT.search(low))


def _own_door(low, fact, doors):
    """A door of somebody's own: «له باب لحاله»، «باب صغير للزباين». «مدخل واحد للضيوف والعائلة» is shared."""
    if _INSIDE.search(low) or _ONE_DOOR.search(low) or len(_DOORS.findall(low)) != 1:
        return False
    if fact.get("role") == "main":
        return False
    alone = _HIS_DOOR.search(low)
    people = {re.sub(r"^(?:و|ال|لل|ل)+", "", w) for w in re.findall(r"(?<!\w)" + _SOMEBODY + r"\w*", low)}
    return bool(alone or "only" in fact and (_ITS_DOOR.search(low) or len(people) == 1 and (_DOOR_FOR.search(low) or _THEY_HAVE.search(low))))


def _doors_of(low):
    """The number that his words give to the doors themselves, or None: «ثلاثة مداخل»، «الأبواب ثلاثة»، «مدخلين»;
    not the street of «المدخل على شارع ١٥» nor the flats of «مدخل واحد لثلاث شقق»."""
    got = {v for a, b, values in counts(low) for v in values if 1 < v == int(v) and (_MANY_DOORS.match(low, b) or _DOORS_ARE.search(low[:a]) and not re.match(r"\s+(?!كبار|صغار|فقط|بس)\w", low[b:]))}
    got |= {2.0} if _TWO_DOORS.search(low) else set()
    if re.search(r"(?<!\w)\w{0,3}(?:كبت|دولاب|ثلاج|سياره|شبابيك)", low):
        return None                                        # «الكبت ثلاث أبواب»
    return int(got.pop()) if len(got) == 1 else None


def _of_his_words(name, quote):
    """«غرفة ترجمة» for «غرفتين ترجمه»: a word of the name stands in his, in another form."""
    low = said(quote).flat
    words = [re.sub(r"(?<=\w{3})ه$", "", w.removeprefix("ال")) for w in said(name).flat.split()]
    return any(len(w) > 1 and w not in ("في", "من", "مع", "او") and re.search(r"(?<!\w)(?:و|ال|لل|ب|ل)*" + re.escape(w), low) for w in words)


_FILLER = re.compile(r"^و?(?:فيها|فيه|فيهم|مع|معها|معه)\s+")


def _field(kind, name, value):
    """The value as the code keeps it, None for a field that says nothing here, _BAD when it is no such value."""
    spec = KINDS[kind]
    if name in spec.get("measures", ()) or name in spec.get("counts", ()):
        whole = name in spec.get("counts", ())
        low, high = spec["counts" if whole else "measures"][name]
        if type(value) not in (int, float) or not low <= value <= high or whole and value != int(value):
            return _BAD
        return int(value) if whole else value
    if name in _NUMBERS:
        return _BAD                                        # «w» of a count: a number that would be lost
    if name in spec.get("codes", ()):
        return value if _one_of(value, spec["codes"][name]) else _BAD
    if name == "role":
        return value if _one_of(value, ROLES) or value == "other" else _BAD
    if name in ("bound", "when"):
        return value if _one_of(value, SPEC[name]) else _BAD
    if name == "scope":
        return value if _one_of(value, SCOPES) or isinstance(value, str) and re.fullmatch(r"storey:[0-9]{1,3}", value) else _BAD
    if name in _FLAGS:
        return _BAD if type(value) is not bool else True if value else None
    if name in _WORDS:
        return _BAD if not isinstance(value, str) or name == "name" and len(value.strip()) > 40 else value.strip() or None
    return None


def _lacks(fact):
    if fact.get("when") == "you_choose":
        return False                                       # «على راحتكم»: he gives no number
    needs = KINDS[fact["kind"]].get("needs", ())
    parts = fact["kind"] == "storeys" and "total" in fact and "above" in fact and fact["total"] != 1 + fact["above"]
    return parts or fact.get("role") == "other" and "name" not in fact or not all(any(n in fact for n in group) for group in needs)


def _reshape(fact):
    """One shape for one sense: «بلا غرفة سائق» is an element refused however the AI wrote it, and a
    kitchen asked for as an element is one of the rooms. The sense never changes."""
    kind, role = fact["kind"], fact.get("role")
    low = said(fact["quote"]).low
    if kind in _NAMED and fact.get("value") == 1 and not counts(low) and (not _pair_of(low) or _ONE.search(low) and not _dual((low.split() or [""])[0])):
        del fact["value"]                                  # a thing named alone: he wrote no number
    if fact.get("value") == 0 and "state" in KINDS[kind].get("codes", ()):
        del fact["value"]
        fact["state"] = "ruled_out"
    if fact.get("state") == "ruled_out":
        if kind == "rooms" and role or "thing" in KINDS[kind]:
            fact.update(kind="element", role=role or KINDS[kind]["thing"])
        own = _OF_ITS_OWN.search(low)                      # «ولا ابي مقلط منفصل» refuses that kind of it alone
        if fact.get("role") == "flat" and not own and refusals(low):
            own = _FOR_RENT.search(low, refusals(low)[0][1])
        if own and "only" not in fact and fact.get("role") != "separate_entrance":
            where = said(fact["quote"]).where
            fact["only"] = fact["quote"][where[own.start()]:where[own.end() - 1] + 1]
    elif kind == "storeys" and "bound" not in fact and fact.get("above") in _named_storeys(low) - _above_said(low):
        fact["bound"] = "min"                              # «والدور الثاني شقتان» names a storey: two above the ground, at least
    elif kind in ("element", "rooms") and role in ROLES:   # «الغرف على راحتكم» names no room
        fact["kind"] = _THINGS.get(role) or ("rooms" if ROLES[role]["room"] else "element")
        if fact["kind"] in _THINGS.values():
            del fact["role"]
    return fact


_NAMED = tuple(name for name, kind in KINDS.items() if "value" in kind.get("counts", ()))
_ONE = re.compile(r"(?<!\w)وحده(?!\w)")                  # «غرفة سواق وحدة مشتركة بين البيتين»
_OF_ITS_OWN = re.compile(r"(?<!\w)(?:ال)?(?:منفصل|مستقل|مشترك)(?:ه|ين|ات)?(?!\w)")
_FOR_RENT = re.compile(r"(?<!\w)لل(?:ايجار|تاجير)(?!\w)")   # «ولا شقق للإيجار»; «عمارة للإيجار بدون مصعد» refuses every lift


def refused(fact):
    return fact.get("state") == "ruled_out" or fact.get("value") == 0


def narrowed(fact):
    """Not a fact of the whole project: his words limit it to a part, or to a scope its kind is not measured in."""
    return bool(fact.get("only")) or not _fits(fact)


def _fits(fact):
    scope, kind = fact.get("scope") or "building", fact["kind"]
    if scope == "room":
        return _ensuite(fact)
    return scope == "building" or {"above": "upper"}.get(scope, scope.split(":")[0]) in KINDS[kind].get("scopes", ())


def _ensuite(fact):
    """«حمام لكل غرفة»: one for each room."""
    return fact["kind"] == "rooms" and fact.get("role") == "bathroom" and fact.get("scope") == "room" and fact.get("value", 1) == 1


# ── his text, folded once, with the place of every character ─────────────────
class Said:
    """``low``: plain letters and one blank a gap (a gap that holds a line break is a line break);
    ``flat``: the same with blanks alone; ``where``: the place in his text of each character."""

    def __init__(self, text):
        self.text = text if isinstance(text, str) else ""
        plain, where = BC.normal(self.text)
        plain = plain.lower() if len(plain.lower()) == len(plain) else plain
        out, self.where = [], []
        for gap in re.finditer(r"\s+|\S+", plain):
            word = gap.group(0)
            word = word if not word.isspace() else "\n" if "\n" in word else " "
            out.append(word)
            self.where += where[gap.start():gap.start() + len(word)]
        self.low, self.where = _numbers_plain("".join(out), self.where)
        self.flat = self.low.replace("\n", " ")

    def span(self, a, b):
        """low[a:b] as a slice of his text."""
        return self.where[a], self.where[b - 1] + 1


# The number words of the dialects, and the storeys named in English, are a closed list, unlike his sentences:
# each is read as the plain word the readers know: «تلات غرف»، «اتناشر»، «تلتميه»، «دورواحد».
_DIALECT = {"تلات": "ثلاث", "تلاته": "ثلاثه", "اتنين": "اثنين", "تنين": "اثنين", "ثنين": "اثنين", "تنتين": "ثنتين", "تمان": "ثمان", "تماني": "ثماني",
            "تمانيه": "ثمانيه", "تلاتين": "ثلاثين", "تمانين": "ثمانين",
            "مائتا": "مئتين", "مئتا": "مئتين", "الفا": "الفين", "تلاف": "الاف", "two floors": "دورين", "three floors": "ثلاث ادوار", "four floors": "اربع ادوار",
            "ground floor": "دور ارضي", "first floor": "دور اول", "second floor": "دور ثاني", "third floor": "دور ثالث", "above ground": "فوق الارض", "ground": "ارضي", "upstairs": "فوق", "فوقاني": "علوي", "فوقانيه": "علويه"}
_STEMS = {"احد|حد": "احد", "اثنا?|اتنا?|ا?طن|[تث]ن(?=ا)": "اثن", "[تث]لا?[تثط]": "ثلث", "ا?ربع": "اربع", "خمس": "خمس", "ست?": "ست", "سبع": "سبع",
          "[تث]ما?ن": "ثمن", "تسع": "تسع"}
_STEM = "(?:" + "|".join(_STEMS) + ")"
_TEENS_OF = {"احد": "احدعش", "اثن": "اثنعش", "ثلث": "ثلطعش", "اربع": "اربعطعش", "خمس": "خمسطعش", "ست": "ستطعش", "سبع": "سبعطعش", "ثمن": "ثمنطعش", "تسع": "تسعطعش"}
_WHOLE_OF = {"ثلث": "ثلاث", "ثمن": "ثمان"}
_DIALECT_SAID = re.compile(r"(?<!\w)(?P<lead>[وف]?(?:ال ?|لل|[بلك])?)(?:(?P<word>" + "|".join(sorted(_DIALECT, key=len, reverse=True)) + ")"
                           r"|(?P<teen>" + _STEM + r")[تط]?(?:ا?عشر?|اشر)|(?P<hundred>(?!سم)" + _STEM + r")(?P<mark>ميه|ميت|مئه|مايه|مائه)"
                           r"|(?P<few>[تث]لت|(?<!كم )(?<!اعرف )[تث]من(?=\s+(?:غرف|اوض|ادوار|طوابق|شقق|محلات|مكاتب|فصول|مواقف|سنين|اسره)))(?=\s+(?!ال|مساح)(?:غرف|اوض|حجر|ادوار|طوابق|شقق|مجالس|محلات|مكاتب|فصول|مواقف|امتار|مطابخ|مخازن|مصاعد|مداخل|ابواب|ملاعب|معارض|دكاكين|فلل|بيوت|اجنحه|عيال|اولاد|اسره|\w{2,}ات)(?!\w|\s+ال))"
                           r"|(?P<head>(?!(?:ال|لل)?واحد)\w{3,}?)(?P<one>واحده?))(?!\w)")


def _stem(words):
    return next(plain for pattern, plain in _STEMS.items() if re.fullmatch(pattern.replace("(?=ا)", ""), words))


def _numbers_plain(low, where):
    """``low`` with those words in their plain form, and the place of each character in his text."""
    out, places_, at = [], [], 0
    for m in _DIALECT_SAID.finditer(low):
        a, b = m.end("lead"), m.end()
        if m.group("word"):
            word = _DIALECT[m.group("word")] if m.group("word") != "الفا" or low[b:].lstrip().startswith("متر") else None      # «مخطط ألفا»
        elif m.group("teen"):
            word = _TEENS_OF.get(_stem(m.group("teen"))) if low[a:b] not in _NO_TEEN else None
        elif m.group("hundred"):
            stem = _stem(m.group("hundred"))
            word = _WHOLE_OF.get(stem, stem) + m.group("mark") if stem not in ("احد", "اثن") else None
        elif m.group("few"):
            word = _WHOLE_OF[_stem(m.group("few"))]
        else:
            word = m.group("head") + " " + m.group("one") if not _LEAD_ONLY.fullmatch(m.group("lead") + m.group("head")) else None
        if not word or word == low[a:b]:
            continue
        out.append(low[at:a] + word)
        cut = len(m.group("head") or "")                   # «دورواحد»: a blank is put in, and every letter keeps its place
        places_ += where[at:a] + (where[a:a + cut] + where[a + cut:a + cut + 1] + where[a + cut:b] if cut else
                                  [where[min(a + i, b - 1)] for i in range(len(word) - 1)] + [where[b - 1]])
        at = b
    return ("".join(out) + low[at:], places_ + where[at:]) if out else (low, where)


_NO_TEEN = {"تنعش", "ثنعش"}                               # «حديقة تنعش المكان»
_LEAD_ONLY = re.compile(r"[وفبلك]*(?:ال|لل)?")


@functools.lru_cache(maxsize=512)
def said(text):
    return Said(text)


def _whole(low, a, b):
    """Whole words: only a joined «و/ب/ل/ال» of his may stand before, and nothing after: «3 غرف» does
    not stand in «13 غرف», nor «حمام» in «حمامين»."""
    before = not low[a].isalnum() or bool(BC._WORD_PREFIX.search(low, max(0, a - 4), a)) or low[a].isdigit() and bool(_JOINED.search(low, max(0, a - 8), a))
    return before and (b >= len(low) or not (low[b - 1].isalnum() and low[b].isalnum()) or low[b].isdigit() and bool(_WHERE.search(low, max(0, b - 5), b)))


# «وفوق٤ غرف»: the number is written onto the word before it. «٣٠٠م٢ غرف» counts no two rooms, and «مواقف2» loses its number
_JOINED, _WHERE = re.compile(r"(?<!\w)(?:[وبف]?(?:فوق|تحت)(?:ه|ها|هم)?|و?فيها?|و?معها?|و?(?:ن|ا)ب[يغ]\w?|و?عند(?:ي|نا))$"), re.compile(r"(?<!\w)[وب]?(?:فوق|تحت)$")


@functools.lru_cache(maxsize=4096)
def places(text, quote):
    """((from, to), …) of the places the quote stands in his text (the first PLACES): the same words, any spacing."""
    him, words = said(text), said(quote).flat.strip()
    out, at = [], 0
    while words and len(out) < PLACES and (at := him.flat.find(words, at)) >= 0:
        if _whole(him.flat, at, at + len(words)):
            out.append((at, at + len(words)))
        at += 1
    return tuple(out)


# ── the numbers his words say ────────────────────────────────────────────────
_NUM, _AREA_UNIT = re.compile(BC.NUM), re.compile(BC._LAND_M2)
_WORDY, _SIDE, _THOUSANDS = re.compile(BC._PLOT_DIM + BC._E), re.compile(BC.SIDE), re.compile(BC._LAND_N)
_DUALS = tuple(re.compile("(?:" + words + ")" + BC._E) for words in
               [d for _, _, d in BC._COUNTED] + [d for _, _, d, _ in BC._MORE_COUNTED if d]
               + [re.search(r"\(\?P<two>([^)]*)\)", BC._UNITS_FLOOR_FIRST.pattern).group(1)])      # «شقتين»
_FIXED = tuple((p, n) for table in (BC._LEVELS_SAID, BC._PARKING) for p, n in table if n is not None) \
    + ((BC._BED_PAIR, 2), (BC._BATH_PAIR, 2))
_PAIR = re.compile(r"(?<![\w.])(?:" + BC.SIDE + ")" + BC._BY + "(?:" + BC.SIDE + ")")      # «5 × 4»، «5 في 4»
_POINT = re.compile(BC._SECTION_HEAD.pattern)              # «4) …»، «2- …» at the head of a line


def _any(words):
    return "(?:" + "|".join(sorted(words, key=len, reverse=True)) + ")"


_MORE = SPEC["numbers"]
_UNITS = {**BC._WORDS, **_MORE["beside_ten"]}
_THREE_UP = {w: n for w, n in BC._WORDS.items() if 3 <= n <= 9 and not w.endswith("ه")}      # «ثلاث» of «ثلاثميه»
_AND = r"\s+و\s*"
_BELOW_100 = ("(?:" + _any(_UNITS) + r"\s+عشره?|" + _any(_MORE["teens"]) + r"ر?|(?:" + _any(_UNITS) + _AND + ")?" + BC._TENS
              + "|" + _any(_UNITS) + ")")
_HUNDREDS = "(?:" + _any(_MORE["two_hundred"]) + "|(?:" + _any(_THREE_UP) + r"\s*)?" + _any(_MORE["hundred"]) + ")"
_BELOW_1000 = "(?:" + _HUNDREDS + "(?:" + _AND + _BELOW_100 + r")?(?!\w)|" + _BELOW_100 + r"(?!\w))"
_BIG = re.compile("(?:(?P<two>" + _any(_MORE["two_thousand"]) + ")|(?:(?P<k>" + _BELOW_1000 + r")\s+)?" + _any(_MORE["thousand"])
                  + r"(?!\w))(?:" + _AND + "(?P<rest>" + _BELOW_1000 + r"))?(?!\w)|(?P<below>" + _BELOW_1000 + ")")
_METRE = re.compile(r"(?:(?P<n>(?<!\d)" + BC.NUM + r"|(?!\d)" + BC._PLOT_DIM + r")\s*" + _any(_MORE["metre"]) + "|(?P<two>" + _any(_MORE["two_metres"])
                    + ")|(?P<one>متر))(?:" + _AND + "(?:(?P<half>" + _any(BC._HALF) + ")|(?P<cm>(?:" + _any(_UNITS) + _AND + ")?" + BC._TENS
                    + r")(?=\s*(?:$|[^\w\s]|و(?!حد|حيد)|في(?!\w)|x|ضرب|من|علي|(?:عرض|طول|ارتفاع|عمق)(?!\w)|سم(?!\w)|سنت|سانت|لكل|بالطول|بالعرض|بس|فقط|تقريب))))?(?!\w)")


def _below_100(words):
    parts = re.split(_AND, words)
    ten = re.fullmatch(r"(\S+)\s+عشره?", words)
    if ten:
        return 10 + _UNITS[ten.group(1)]
    teen = _MORE["teens"].get(words.removesuffix("ر")) or _MORE["teens"].get(words)
    return teen or sum(_UNITS[p] if p in _UNITS else BC._PLOT_TENS[p[:-2]] for p in parts)


def _below_1000(words):
    head = re.match(_HUNDREDS, words)
    if not head:
        return _below_100(words)
    times = 2 if head.group(0) in _MORE["two_hundred"] else next((n for w, n in _THREE_UP.items() if words.startswith(w)), 1)
    rest = re.sub("^" + _AND, "", words[head.end():])
    return 100 * times + (_below_100(rest) if rest else 0)


def _word_starts(low, a):
    return bool(BC._WORD_PREFIX.search(low, max(0, a - 4), a))


_AND_HALF = re.compile(_AND + "(" + _any(BC._HALF) + r")(?!\w)")


def _and_half(low, end, value):
    """(to, values) of a number of words that ends there: «سبعة وعشرين ونص» is 27.5, or 27 and half of another
    thing. «ألف ونص» is 1500: the half is of the last word."""
    half = _AND_HALF.match(low, end)
    if half and re.match(r"\s+(?:من(?:ه|ها)?|(?:ال)?(?:ارض|مساحه))(?!\w)", low[half.end():]):
        return end, (value,)                               # «ألف ونص منها مزرعة»
    unit = next((u for u in (1000, 100) if value >= u and value % u == 0), 1)
    return (half.end(), (value, value + BC._HALF[half.group(1)] * unit)) if half else (end, (value,))


def _big_words(low):
    """«خمسة عشر»، «ثلاثمية وخمسين»، «ألفين»: the number words acs_brief_check gives no value."""
    for m in _BIG.finditer(low):
        if not _word_starts(low, m.start()) or m.group(0) in BC._WORDS:
            continue
        if m.group("below"):
            value = _below_1000(m.group("below"))
        else:
            value = 1000 * (2 if m.group("two") else _below_1000(m.group("k")) if m.group("k") else 1)
            value += _below_1000(m.group("rest")) if m.group("rest") else 0
        yield (m.start(), *_and_half(low, m.end(), float(value)))


def _half_metres(low):
    """«خمسة متر ونص»، «مترين»: the half after the unit, and two metres in one word."""
    for m in _METRE.finditer(low):
        if (m.group("half") or m.group("two") or m.group("cm")) and _word_starts(low, m.start()):
            base = float(2 if m.group("two") else 1 if m.group("one") else BC._plot_value(m.group("n")))
            if m.group("cm") and base >= 10 and not re.match(r"\s*(?:سم|سنت|سانت)", low[m.end():]):
                continue                                   # «ثلاثين متر وعشرين»: two sides, or two things
            if m.group("cm"):                              # «متر وعشرين» is 1.20, or a metre and twenty of another thing
                cm = _below_100(m.group("cm"))
                yield m.start(), m.end(), (base, base + cm / 100, float(cm))
            else:
                yield m.start(), m.end(), (base + BC._HALF.get(m.group("half"), 0),)


_AND_CM = re.compile(r"(?:(?<![\d.])(?P<n>\d{1,3})\s*(?:امتار|مترا|متر|م)|مترين|متران)\s+و\s*(?P<cm>\d{1,2})\s*(?:سم|سنتي?|سانتي?)(?:متر)?(?!\w)"
                     r"(?!\s+(?:ال|لل)?(?:سماك|سمك|رصيف|جدار|سور|حائط))")
_OF_100 = re.compile(r"\s*(?:بال|في\s+ال)(?:ميه|مئه|مايه|مائه)(?!\w)")


def _and_cm(low):
    """«٣ متر و٦٠ سم» is 3.6."""
    yield from ((m.start(), m.end(), (float(m.group("n") or 2) + int(m.group("cm")) / 100,)) for m in _AND_CM.finditer(low))


def _side(words):
    """BC._side of words his line break may part: «5», then «ونص» on the next line."""
    return float(BC._side(words.replace("\n", " ")))


def _digits(low):
    """Digits: «1,200» is one number, «5,75» a side with a decimal comma or two numbers, «م2» none."""
    units = [m.span() for m in _AREA_UNIT.finditer(low)]
    for m in _NUM.finditer(low):
        a, b = m.span()
        thousands, side = _THOUSANDS.match(low, a), _SIDE.match(low, a)
        if any(x < a < y for x, y in units):
            continue
        if "," in thousands.group(0):
            yield a, thousands.end(), (float(thousands.group(0).replace(",", "")),)
            continue
        b = side.end() if side else b
        yield a, b, tuple(sorted({float(m.group(0))} | {float(x) for x in re.findall(BC.NUM, low[a:b])}
                                 | ({_side(side.group(0))} if side else set())))


def _twos(low):
    """«دورين»، «موقفين»، «حمامين»، «شقتين»: a number in the word's own ending, where an owner reads it."""
    for pattern, value in _FIXED:
        yield from ((m.start(), m.end(), (float(value),)) for m in pattern.finditer(low))
    for pattern in _DUALS:                                 # with a joined «و» or «ب» before it
        yield from ((m.start(), m.end(), (2.0,)) for m in pattern.finditer(low) if _word_starts(low, m.start()))
    yield from ((m.start(), m.end(), (2.0,)) for m in BC._BED_BARE.finditer(low) if m.group("two"))


def _small_words(low):
    """«ثلاث»، «خمسة وعشرين»، «خمسة ونص»."""
    for m in _WORDY.finditer(low):
        a, b = m.span()
        if low[a].isdigit() or not _word_starts(low, a):
            continue
        side = _SIDE.match(low, a)
        if side and side.end() > b:
            yield a, side.end(), (_side(side.group(0)),)
        else:
            yield (a, *_and_half(low, b, float(BC._plot_value(m.group(0)))))


@functools.lru_cache(maxsize=2048)
def numbers(low):
    """((from, to, values), …): each number the words ``low`` say, in digits, in words or as a dual.
    ``values`` holds every way to read it (a comma may be a decimal mark or part two numbers)."""
    out, taken = [], bytearray(len(low))
    for m in _OF_100.finditer(low):                        # «٢٥ بالمية» says one number, not two
        taken[m.start():m.end()] = b"\1" * (m.end() - m.start())
    for read in (_and_cm, _half_metres, _big_words, _digits, _twos, _small_words):
        for a, b, values in read(low):
            if not any(taken[a:b]):
                taken[a:b] = b"\1" * (b - a)
                out.append((a, b, values))
    return tuple(sorted(out))


def counts(low):
    """numbers() that count: not a side of a size, nor one a unit follows."""
    pairs = [m.span() for m in _PAIR.finditer(low)]
    return [n for n in numbers(low) if not any(a <= n[0] < b for a, b in pairs)
            and not BC._METRE_AFTER.match(low, n[1]) and not _AREA_UNIT.match(low[n[1]:].lstrip())]


def _list_marks(low):
    """The numbers that only number his lines."""
    return [m.span("mark") for m in _POINT.finditer(low) if m.group("mark") and m.group("mark")[0].isdigit()
            and not low[m.end("mark"):m.end("mark") + 1].isdigit()]


# ── his refusals ─────────────────────────────────────────────────────────────
_ENDS = r"(?=[^\S\n]*(?:$|[^\w\s؟?]|\n|(?:الحين|هالحين|الان|حاليا|دلوقتي?|هلا|هلق|ابدا?|خالص|نهائيا?|بالمره|كلش|اطلاقا|صراحه|بالبيت|بالفيلا)[^\S\n]*(?:$|[^\w\s؟?]|\n|(?<=\s)و)))"
# («المسبح ما يلزمنا له تدفئة» refuses the heating)
_AFTER = re.compile(r"(?<!\w)(?:" + BC.NOT_NEEDED + r"|ما\s?(?:بي|ي|ب|بت)?لزم(?:نا|ني)" + _ENDS + "|" + _any(SPEC["refusals"]["after"]) + r")(?!\w)")     # «المسبح ما له داعي»
_NO_NEED, _NO_NEED_ENDS = re.compile(r"(?<!\w)ما\s?(?:بي|ي|ب|بت)?لزم(?:نا|ني)\s*$"), re.compile(_ENDS)
_RIGHT_BEFORE = re.compile(r"\w*\s*(?:(?:ب?صراحه|والله|اصلا|فعلا|ابدا|حاليا|الحين|عموما)\s+)?")      # «المصعد بصراحة ما بيلزمنا», not «بدنا مصعد، القبو ما بيلزمنا»
_NO = (re.compile(r"(?:^|(?<=\s))(?:" + BC.NEGATION + r"|دون|غير)(?!\w)"), _AFTER,
       re.compile(r"(?<!\w)" + _any(SPEC["refusals"]["before"]).replace(" ", r"\s") + r"(?!\w)"))
_LIMITS = (re.compile(BC._LAND_TOP), re.compile(BC._LAND_LOW), BC._GROUND_AFTER,
           *(re.compile(p.pattern.removesuffix(r"\s*[:=]?\s*$")) for p in (BC._AT_LEAST_BEFORE, PL._AT_MOST_BEFORE)),
           re.compile(BC._ONLY_BEFORE.pattern.removesuffix(r"\Z")),      # «ما نبي إلا أربع» asks for four
           re.compile(r"(?<!\w)غير\s+(?:مت|منت|مست)\w+"))               # «شقتين غير متساويتين» asks for two


@functools.lru_cache(maxsize=2048)
def refusals(low):
    """((from, to), …) of each word that rules something out. «لا يقل عن» limits a number and «3 أدوار
    غير الأرضي» counts storeys: neither refuses a thing."""
    limits, out = [m.span() for p in _LIMITS for m in p.finditer(low)], []
    for p in _NO:
        out += [m.span() for m in p.finditer(low) if not any(a <= m.start() + 1 < b for a, b in limits)
                and not any(a < m.end() and m.start() < b for a, b in out)]
    return tuple(sorted(out))


# ── the scope his words give ─────────────────────────────────────────────────
_NAMED_STOREY = re.compile(r"\s*(?:ال)?(?:ارضي|" + BC._ORDINALS + ")")
_STOREYS = re.compile(r"(?<!\w)[وبلف]{0,2}" + BC._STOREY + "(?P<o>ارضي|" + BC._ORDINALS + r")(?!\w)")
_STOREY_SAID = re.compile(r"(?:دور|طابق)\s+(?:ال)?(?:" + BC._ORDINALS + r")(?!\w)")
_GROUND = re.compile(r"(?<!\w)[وب]?" + BC._STOREY + "ارضي" + BC._E)
_TOP = re.compile(r"(?:دور|طابق)\s+(?:ال)?(?:اخير|اعلي)(?!\w)")
_EACH = [re.compile(p) for p in SPEC["each"]]
_PARTS = (("basement", NAMES.BASEMENT_ASKED), *((key, re.compile(words)) for key, _, words, _ in BC.ABSENT_SPECS if key == "annex"))
_UNDER = re.compile(r"(?:" + NAMES.BASEMENT_NOUN + r")\s*$")


@functools.lru_cache(maxsize=256)
def _marks(low, x, y, wide=False):
    """((from, to, scope), …) of the words between x and y that say of what a number is; None where a storey is named."""
    out = [(m.start(), m.end(), "flat") for m in BC._PER_FLAT.finditer(low, x, y)]
    out += [(m.start(), m.end(), None if _NAMED_STOREY.match(low, m.end()) else "floor") for m in BC._FLAT_FLOOR.finditer(low, x, y)]
    out += [(m.start(), m.end(), "room") for m in BC._EACH_ROOM.finditer(low, x, y)]
    out += [(m.start("o"), m.end(), None) for m in BC._INLINE_FLOOR.finditer(low, x, y)]
    if wide:
        out += [(m.start(), m.end(), "flat") for p in _EACH for m in p.finditer(low, x, y)
                if not any(a <= m.start() < b for a, b, _ in out)]
    return tuple(sorted(out, key=lambda m: m[:2]))


def _head_of_list(low, a):
    """The line over a list («كل شقة:») that holds the place ``a``, as a span, or None."""
    x = low.rfind("\n", 0, a) + 1
    if not BC._BULLET.match(low, x):
        return None
    while x > 0:
        y, x = x - 1, low.rfind("\n", 0, x - 1) + 1
        if not BC._BULLET.match(low, x):
            return x, y
    return None


def _closed(low, mark, a):
    """«حمام لكل غرفة ومطبخ»: the mark follows its own thing, and another begins with «و» before ``a``."""
    before = BC._CLAUSE_END.split(low[:mark[0]])[-1].strip()
    return bool(before) and low.startswith(("ل", "في "), mark[0]) and " و" in low[mark[1]:a + 1]


def _counts_next(low, end):
    """«٦ شقق كل دور شقتين»، «٤ غرف كل غرفة خمسة في ثمانية»: the mark belongs to the number after it."""
    word = re.compile(r"\w*\s*(\w+)").match(low, end)
    return bool(word) and (bool(numbers(word.group(1))) or _dual(word.group(1)))


@functools.lru_cache(maxsize=4096)
def scope_at(low, a, b):
    """"flat", "floor" or "room" («كل شقة»، «كل دور»، «كل غرفة») that his words put on low[a:b]: the last
    mark of its sentence before or in it, else one right after it («شقتين في كل دور»), else the mark of
    the line over its list. None where a storey is named between, or nothing is said."""
    x, y = BC._sentence_of(low, a)
    found = [m for m in _marks(low, x, max(y, b)) if m[0] < b and not _closed(low, m, a)]
    if found:
        return found[-1][2]
    after = [m for m in _marks(low, b, min(len(low), max(b, BC._clause_end(low, b)) + 1)) if m[2]]
    if after and not numbers(low[b:after[0][0]]) and " و" not in low[b:after[0][0]] and not _counts_next(low, after[0][1]):
        return after[0][2]
    head = _head_of_list(low, a)
    found = _marks(low, *head) if head else []
    return found[-1][2] if found else None


def _order(word):
    """0 for «ارضي»، 1 for «اول»."""
    return 0 if word == "ارضي" else next(i for i, stem in enumerate(BC._ORDINAL_STEMS, 1) if word.startswith(stem))


@functools.lru_cache(maxsize=512)
def scopes_in(words):
    """Every scope the code reads in the words an AI gave for one."""
    low = said(words).flat
    if _TOP.search(low):                                   # «في الدور الأخير» names one storey, and no number for it
        return ()
    said_of = {m[2] for m in _marks(low, 0, len(low), wide=True) if m[2]} - ({"room"} if "غرف" not in low else set())
    return tuple(sorted(said_of                            # «كل منها» names no thing: only «كل غرفة» is a room's
                        | {"storey:%d" % _order(m.group("o")) for m in _STOREYS.finditer(low)
                           if re.search("دور|طابق", m.group(0)) or not _UNDER.search(low, 0, m.start())}     # «القبو الثاني»
                        | {key for key, pattern in _PARTS if pattern.search(low)}))


# ── the guards: each says whether a fact must be asked about ─────────────────
def g1(text, fact):
    """Words he did not write."""
    return any(not places(text, words) for words in _quotes(fact)) or bool(fact.get("scope")) and not fact.get("scope_quote") \
        or fact.get("name") is not None and not places(fact["quote"], fact["name"]) and not _names_it(text, fact)


def _names_it(text, fact):
    """«ملعب كورة عشب صناعي ١٥ في ٢٥» quoted from its size on: the name stands before it, with no other number between."""
    low = said(text).low
    return fact["kind"] in ("room_size", "room_area", "height", "capacity") and any(
        b <= x <= b + QUOTE and not numbers(low[b:x]) and not re.search(r"[\n.؛;:]", low[b:x]) and not _another_thing(low[b:y])
        for _, b in places(text, fact["name"]) for x, y in places(text, fact["quote"]))


_BESIDE = re.compile(r"(?<!\w)(?:و(?!اسع|سط)(?!\s*\d)\w{2,}|[وب]?(?:جنب|قدام|ورا|خلف|عند|مقابل|حول|بين)\w*)")


def _another_thing(low):
    """Does something else stand between a name and its number: «ورشة وجنبها مستودع ١٠ في ٢٥»?"""
    first = min((a for a, _, _ in numbers(low)), default=len(low))
    return bool(_BESIDE.search(low[:first])) or any(words.search(low[:first]) for words in _KNOWN.values())


def _quotes(fact):
    return [fact["quote"]] + [fact[k] for k in ("d_quote", "only", "scope_quote") if k in fact]


def g2(text, fact):
    """A number his words do not say. A side said by its own words is looked for there; «4 × 5» is not 5 × 5."""
    if fact["kind"] == "storeys":
        return _storeys_unsaid(text, fact)
    parts = [(fact["quote"], {k: fact[k] for k in _NUMBERS if type(fact.get(k)) in (int, float)})]
    if "d" in fact and "d_quote" in fact:
        parts.append((fact["d_quote"], {"d": parts[0][1].pop("d")}))
    elif "w" in fact and "d" in fact and (pairs := _pairs(said(fact["quote"]).low)):
        sides = [parts[0][1].pop(k) for k in "wd"]         # «دورين ٢٠×١٢»: the sides are in the pair, not beside it
        if all(_unsaid(fact["kind"], pair, sides) for pair in pairs):
            return True
    return any(_unsaid(fact["kind"], words, list(want.values())) for words, want in parts)


def _pairs(low):
    """The words of each «5 × 4», with the half that may follow: «5 في 7 متر ونص»."""
    return [low[m.start():max([m.end()] + [b for a, b, _ in numbers(low) if a < m.end()])] for m in _PAIR.finditer(low)]


_SQUARE = re.compile(r"(?<!مو )(?<!مش )(?<!\w)(?:ال)?مربعه?\s+(?:و?طول\s+)?(?:ال)?(?:ضلع|طول|عرض)\w{0,2}\s")


def _unsaid(kind, quote, wanted):
    low = said(quote).low
    got = _said_for(kind, quote)
    if len(wanted) == 2 and wanted[0] == wanted[1] and _SQUARE.search(low):
        wanted = wanted[:1]                                # «مربعة طول ضلعها ١٨»
    for n in wanted:
        times = sum(n in values or n * 100 in values for _, _, values in numbers(low))
        if wanted.count(n) > max(1, times):
            return True
        if not any(abs(n - v) < 0.005 for v in got) and not (n == 0 and refusals(low)) \
                and not (n == 2 and kind in _NAMED and _dual(low) and not counts(low)) \
                and not (n == 2 and kind == "capacity" and (_FOR_TWO.search(low) or _TWO_BEDS.search(low)) and not numbers(low)):
            return True
    return False


def _said_for(kind, quote):
    """Every number the words say for this kind of fact: a side of a size is no count, a share is no length."""
    low = said(quote).low
    shares = [(m.span(), float(m.group("n"))) for m in PL._PERCENT.finditer(low)] \
        + [((a, b), values[0]) for a, b, values in numbers(low) if _OF_100.match(low, b)]
    if kind == "coverage":
        return {n for _, n in shares}
    found = {v for a, _, values in (counts(low) if kind in _NAMED else numbers(low)) for v in values
             if not any(x <= a < y for (x, y), _ in shares)}
    if kind in _LENGTHS:
        whole = _THOUSANDS.sub(lambda m: m.group(0).replace(",", ""), low)               # «1,200 م²» is not 200
        found |= {float(v) for v in BC._numbers_said(whole)} if not shares else set()    # «850 سم» is 8.5
    if kind in _NAMED and _TWO_DOORS.search(low):
        found.add(2.0)                                     # «مدخلين واحد للرجال وواحد للحريم»
    if kind == "docks":
        docks = WP.brief_docks(quote)
        found |= {float(n) for n in ((docks["total"], docks["stated_total"], *docks["by_use"].values()) if docks else ()) if n}
    elif kind == "setback":
        found |= {float(metres) for _, _, _, metres in BC.setback_words(low)}
    return found


_LENGTHS = tuple(name for name, kind in KINDS.items() if "measures" in kind and name not in ("coverage", "capacity"))
_DUAL_WORD = re.compile(r"(?<!\w)\w{2,}" + _any(_MORE["dual_ends"]) + r"(?!\w)")


# whom or what a room holds, said as two: «لطالبتين», «تكفي حافلتين»; not «لمهندسين», who may be many, nor «لبنتين وولد»
_FOR_TWO = re.compile(r"(?<!\w)(?:ل|(?:[تي]كفي|[تي]ت?سع|توقف)\s+(?:ل\s?)?)(?:طالب|عامل|خادم|خدام|ممرض|شغال|موظف|معلم|مدرس|بن|عايل|عائل|سيار|حافل|شاحن)تين(?!\w)"
                      r"(?!\s+(?:و|او\s)\s?\w)")


_TWO_BEDS = re.compile(r"(?<!\w)[وبل]?(?:سرير|شخص|نزيل|مريض)(?:ين|ان)(?!\w)(?!\s+(?:و|او\s)\s?\w)")


def _dual(low):
    """A word of his that ends as a dual and is no number word itself («مصعدين», not «اربعين»)."""
    return any(not any(a < m.end() and m.start() < b for a, b, _ in numbers(low)) for m in _DUAL_WORD.finditer(low))


_GROUND_ONLY = re.compile(r"(?<!\w)(?:كل\w{0,2}|بس|فقط)\s+(?:شي\s+)?(?:(?:علي|في|ب)\s+)?(?:(?:ال|ب|بال)?دور\s+)?(?:ال)?ارضي(?!\w)|(?<!\w)(?:ال)?ارضي\s+(?:بس|فقط)(?!\w)")
_ALONE = re.compile(r"^\s*و?(?:ال)?(" + BC._ORDINALS + r")\s*$")        # a line's heading: «الأول: شقتين إيجار»
_ONE_ABOVE = re.compile(r"(?<!\w)(?:و|ال|لل|ب)?(?:دور|طابق)\s+(?:ال)?علوي(?!\w)")
# «فوق» alone, and nothing it is over: «واللي فوق»، «وفوقهم شقتين»، «غرف العيال فوق», not «مكتب فوق صالة العرض»
_UPSTAIRS = re.compile(r"(?<!\w)[وب]?(?:فوق(?:ه|ها|هم|نا)(?!\w)(?!\s+(?:ال|لل))|فوق(?!\w)(?!\s+(?!(?:و|كل|ل(?!وبي|يوان))\w|(?:في|مع|علي|عشان|بس|فقط|شقق|شقه|شقتين|غرف|غرفه|غرفتين|اوض|اوضه|اوضتين|جناح|جناحين|مكاتب|سكن|دور|(?!مليون|الف|مت|\w+(?:ين|ون)\s|\d\d)\w+ (?:شقق|شقه|غرف|غرفه|مكاتب|ادوار|طوابق))(?!\w))\w)"
                       r"|(?:ال)?علوي(?:ه)?(?!\w)|(?:ال)?دور\s+(?:ال)?اول(?!\w))")
_TWO_ABOVE = re.compile(r"(?<!\w)[وب]?(?:فوق(?:ه|ها|هم|نا)?\s+(?:دورين|طابقين)|(?:دورين|طابقين)\s+(?:فوق|علوي))")
_THE_UPPER = re.compile(r"(?<!\w)[وب]?(?:العلوي|دور\s+فوق|(?:ال)?فوق)(?!\w)")
_UNDER_IT = re.compile(r"(?<!\w)(?:و|ال)?تحت(?!\w)(?!\s+(?:ال|لل))")
# who or what stands there, or nothing said at all: a tank, a seat or a pool up there is no storey
_LIVED_IN = re.compile(r"(?<!\w)(?:و|ال|لل|ب|ل)*(?:عيال|ولد|اولاد|بنت|بنات|شباب|اهل|عائل|عايل|عوائل|عوايل|ضيوف|حريم|نسا|رجال|والد|امي|ابوي|سكن|سكان|شقه|شقق|شقتين|غرف(?!ه|تين|\s+ال(?!نوم|عيال|اولاد|بنات|ضيوف|عائل|عايل))|غرف(?:ه|تين)\s+(?:ال)?(?:نوم|عيال|ولد|اولاد|بنات|ضيوف|فوق|والد)|نوم|صاله|صالات|مجلس|مجالس|مكتب|مكاتب|"
                       r"عياد|فصول|استوديو|نزلا|مرضي|اداره|موظف|عمال|طلاب|طالبات)")
_THEN_ROOMS = re.compile(r"فوق(?:ه|ها|هم|نا)?\s+(?:\w+\s+)?(?:غرف|اوض|جناح)")
_ONLY_THAT = re.compile(r"(?:(?:و|ف|ال|ب)*(?:فوق(?:ه|ها|هم|نا)?|علوي(?:ه)?|دور|طابق|اول|اللي|هو|يكون|بس|واحد)(?!\w)|[\W_])+")
_ONLY_UP = re.compile(r"\W*[وب]?(?:فوق|(?:ال)?علوي(?:ه)?)\W*")
_ON_ROOF = re.compile(r"(?<!\w)(?:و|ال|لل|ب|ل)*(?:سطح|سطوح|روف|ملحق|خزان|تانك|تنك|مكيف|جلس|غسيل|منشر|مسبح|حوش|حديق|مشب|شوا|رف(?!\w)|رفوف|دولاب|دواليب|خزاين|خزائن|شباك|شبابيك|نافذ|نوافذ|اضاء|ميزانين|معلق|سخان|سرير|الواح|مولد|مضخ|طلمب|كهربا)\w*|فوق\s+بعض|من\s+فوق")
_NEVER_UP = re.compile(r"(?<!\w)[وف]?(?:ما|لا|مو|مب|مش|محد|ما?ن?بي|بدون|بلا|بلاش|دون|من غير|ممنوع|no|not|without)(?!\w)")


def _storeys_over(text, fact, low):
    """«محلات وفوقها أربع أدوار»: over something that stands on the ground. Over a basement or the land they are all."""
    m = _STOREYS_OVER.search(low)
    if not m:
        return False
    before = low[:m.start()] if low[:m.start()].strip() else next(iter(_before(text, fact, 40)), "")
    found = list(_WHAT_IS_BELOW.finditer(before)) or [m for m in [_UNDER_IT.search(before)] if m]
    return bool(found) and not any(p.search(before[found[-1].start():] if len(before) > 25 else before) for p in (_LAND_OR_BASEMENT, _CARS_BELOW))


_LAND_OR_BASEMENT = re.compile(NAMES.BASEMENT_NOUN + r"|تسويه|بيزم|(?<!\w)(?:و|ال|ب|ل|ع)*ارض(?:نا|ها)?(?!\w)")
_CARS_BELOW = re.compile(r"موقف|مواقف|كراج|باركن")


def _on_roof(text, fact, low):
    """«غرفة خادمة فوق» and then «بالسطوح»; and where he is quoted «فوق» alone, what the rest of the clause puts there."""
    full = said(text).low
    bare = bool(_ONLY_THAT.fullmatch(low))
    return _ON_ROOF.search(low) or any(re.match(r"\s+(?:(?:علي|في)\s+)?" + _ON_ROOF.pattern, full[b:]) or bare and (
        _ONLY_UP.fullmatch(low) and not _LIVED_IN.search(full[BC._clause_start(full, a):BC._clause_end(full, b)]) or _ON_ROOF.search(" ".join(full[BC._clause_start(full, a):a].split()[-2:]))
                                       or "فوق" in low and not _UPSTAIRS.search(full, a, BC._clause_end(full, b))) for a, b in places(text, fact["quote"]))


_THE_HOUSE = re.compile(r"(?:و|ال|لل|ب)*(?:بيت|فيلا|فله|منزل|مبني|عماره|مدرسه|حضانه|روضه|مسجد|مطعم|مستوصف|عياده|مكتب|شقه|استراحه|شاليه|يكون|شي|ابي|نبي|ابيه|نبيه|ابيها|نبيها|ابغاه|خلوه|خليه|هو|هي)")


def _above_refused(text, fact, at):
    """«ما نبي دور فوق», the refusal in his quote or before it in the clause."""
    low = said(text).low
    if _NEVER_UP.search(said(fact["quote"]).low[:at]):
        return True
    for a, _ in places(text, fact["quote"]):
        before = low[BC._clause_start(low, a):a]
        last = max((m.end() for m in _NEVER_UP.finditer(before)), default=None)
        if last is not None and len(before[last:].split()) < 6 and not re.search(r"(?<!\w)(?:بس|لكن|انما|و\w+)(?!\w)", before[last:]):
            return True
    return False


_ONE_MORE = re.compile(r"(?<!\w)\w{0,2}(?:زيد|زود|ضيف|علي|اضاف)\w{0,2}\s+(?:دور|طابق)(?!\w)(?!\s+(?:ال)?(?:" + BC._ORDINALS + r")(?!\w))")
_IN_YEARS = re.compile(r"(?<!\w)(?:بعد|خلال|عقب)\s+[^،,.\n]{0,40}?(?:سنه|سنتين|سنين|سنوات|شهر|شهور|اشهر)(?!\w)")
_STOREY_WORD = re.compile(r"(?<!\w)\w{0,3}(?:دور|ادوار|طابق|طوابق|floor)")


def _other_number(low):
    """Is a number there that may count storeys? «وفوقهم شقتين» counts flats, «فوقهم ثلاثة» does not say."""
    return any(_STOREY_WORD.search(low) or not (_dual(low[a:b]) or re.match(r"\s+\w", low[b:]) or re.fullmatch(r"\w+تين", low[a:b])) for a, b, _ in counts(low))


_STOREY_ABOVE = re.compile(r"(?<!كل )(?<!\w)(?:و|ب)?(?:دور\s+فوق(?:ه|ها|هم)?|فوق(?:ه|ها|هم)?\s+دور)(?!\w)")
# «ثلاث أدوار فوق المحلات» stand on a ground storey; what is under «المواقف» he does not say, and «فوق الأرض» counts them all
_OVER_IT = re.compile(r"(?:دور|دورين|ادوار|طابق|طابقين|طوابق)(?:\s+\w+)?\s+فوق\s+ال(?:ارضي|محل|محال|معرض|معارض|مكتب|مكاتب|مطعم|مطاعم|عياد|استقبال|صال|ورش|مستودع|مخزن|مخازن|تجاري|بقال|صيدلي|مقهي|كافيه|سوق|اسواق|لوبي|بهو|شقه|بنك|مدرس|حضان)\w*(?!\s+(?:اللي\s+)?تحت\s+الارض)")
_OVER_LAND = re.compile(r"فوق\s+(?:ال)?(?:ارض(?!ي)|" + NAMES.BASEMENT_NOUN + r"|تسويه|بيزم|ملج)\w*")
_G_PLUS = re.compile(r"(?<!\w)g\s*\+\s*(\d{1,2})(?!\d)")
_STOREYS_OVER = re.compile(r"(?<!\w)[وب]?فوق(?:ه|ها|هم)\s+(?:\w+\s+){0,2}?(?:ادوار|دورين|طوابق|طابقين|دور|طابق)(?!\w)")
_ANOTHER_STOREY = re.compile(r"(?<!\w)(?:و|ال|ب|ل|لل)*(?:اول|ثاني|زائد|ميزانين|هدم|قديم|حالي|فوق|علوي|دورين|ادوار|طابقين|طوابق|(?:دور|طابق)\s+(?:ال)?(?:" + BC._ORDINALS + r"|ثاني|علوي|فوق))")
_GROUND_HOUSE = re.compile(r"(?<!\w)(?:ال)?(?:بيت|فيلا|فله|منزل|مبني|استراحه|شاليه|حوش)\s+ارضي(?!\w)(?!\s*(?:\+|و))")
_ORDINAL = re.compile(r"(?<!\w)(?:و|ب)?(?:ال)?(" + BC._ORDINALS + r")(?!\w)")
_NO_UPPER = re.compile(r"(?:ادوار|دور|طوابق)\s+(?:علوي|علويه|فوق)(?!\w)")
_ONE_STOREY, _TWO_STOREYS = (re.compile(r"(?<!\w)\w{0,2}(?:دور|طابق)" + end + r"(?!\w)") for end in ("", "(?:ين|ان)"))


def _pair_of(low):
    """Is the thing itself said as a pair («مدخلين منفصلين»، «موقف سيارتين»)? «غرفة معلمين» is one room."""
    return _dual((low.split() or [""])[0]) or bool(re.search(r"\wتين(?!\w)", low))


def _storeys_said(low):
    """(the numbers his words give, the totals ACS reads in them)."""
    return ({v for _, _, values in counts(low) for v in values} | ({2.0} if _TWO_STOREYS.search(low) else set()),
            {float(n) for _, _, n in BC._found_levels(low, low)} | {float(n) for n in BC._levels_said(low)})


def _above_said(low):
    """The storeys above the ground one that his words count: «٤ أدوار فوق», «أرضي وأول»."""
    got, totals = _storeys_said(low)
    return got | {n - 1 for n in totals}


def _named_storeys(low):
    return {float(_order(m.group("o"))) for m in _STOREYS.finditer(low)} - {0.0} | {float(_order(m)) for m in _ALONE.findall(low)}


def _before(text, fact, size):
    """What stands before his quote, at each place of it."""
    low = said(text).low
    return [low[max(0, a - size):a] for a, _ in places(text, fact["quote"])]


def _told_above(text, fact, low, n):
    """Is ``n`` the number of the storeys above the ground one? «أربع أدوار، الأرضي محلات» are four in all."""
    if _STOREYS_OVER.search(low) and not _storeys_over(text, fact, low):
        return False                                       # «قبو وفوقه ثلاث أدوار», «أرض ٦٠٠ متر أبي فوقها أربع طوابق»
    if _ABOVE_SAID.search(low) or fact.get("bound") == "min":
        return True
    at = min((a for a, _, values in counts(low) if n in values), default=None)
    ground = _GROUND.search(low) or _UNDER_IT.search(low)
    if at is None or ground and ground.start() < at:
        return True
    return not ground and any(_LOWER_SAID.search(before) for before in _before(text, fact, 90))


_ABOVE_SAID = re.compile(r"فوق|علوي|متكرر|\+|اضاف|زياد|غير\s+(?:ال)?ارضي|upper|above|more")
_LOWER_SAID = re.compile(r"(?<!\w)(?:و|ال|ب)*(?:ارضي|تحت|ميزانين)(?!\w)|فوق")
_WHAT_IS_BELOW = re.compile(r"(?<!\w)(?:و|ال|ب|ل)*(?:ارضي|محل|محال|معرض|معارض|مكتب|مكاتب|مطعم|مطاعم|عياد|استقبال|صال|ورش|مستودع|مخزن|مخازن|تجاري|بقال|صيدلي|مقهي|كافيه|سوق|اسواق|لوبي|بهو|بنك|مدرس|حضان|مجلس|مجالس|شقه)")
_NOT_THAT_MANY = re.compile(r"(?<!\w)(?:مو|مب|مش|ليس|بدون|لا|not|no)\s+$")


def _storeys_unsaid(text, fact):
    """«أرضي + 3» holds ground 1 and above 3, «أرضي وأول» above 1, «دور» alone one storey, «بدورين» two,
    «بدون أدوار علوية» one, and «الدور الثاني» two above the ground when that is the least. The ground
    storey may be named elsewhere: «دور أرضي مواقف، ٤ أدوار فوق المواقف»."""
    low = said(fact["quote"]).low
    got, totals = _storeys_said(low)
    total, above = fact.get("total"), fact.get("above")
    named = _named_storeys(low) if fact.get("bound") == "min" else set()
    if total == 1 and "ground" not in fact and _NO_UPPER.search(low) and refusals(low):
        return False
    if m := _G_PLUS.search(low):
        return (total or 1 + (above or 0)) != 1 + int(m.group(1)) or bool(_NEVER_UP.search(low[:m.start()]) or re.search(r"مسموح|يسمح", low + " ".join(_before(text, fact, 20)))) or _above_refused(text, fact, 0)
    if total and (said_ := [a for a, _, values in counts(low) if total in values]) and all(_NOT_THAT_MANY.search(low[:a]) for a in said_) \
            or total and (befores := _before(text, fact, 8)) and all(_NOT_THAT_MANY.search(before) for before in befores):
        return True                                        # «مو دورين، دور واحد»
    if above == 1 and (up := _ONE_ABOVE.search(low) or _UPSTAIRS.search(low)) and (_above_refused(text, fact, up.start()) or _refused_after(low, up.end())
                                                                                       or any(_refused_after(said(text).low, b) for _, b in places(text, fact["quote"]))):
        return True                                        # «ما نبي دور فوق»
    if above == 1 and _ONE_ABOVE.search(low):
        return "ground" in fact and not _GROUND.search(said(text).low)
    if above == 1 and _TWO_ABOVE.search(low):
        return True                                        # «وفوقهم دورين»
    if above == 1 and _STOREYS_OVER.search(low) and not _storeys_over(text, fact, low) and _LAND_OR_BASEMENT.search(" ".join([low, *_before(text, fact, 40)])):
        return True                                        # «قبو وفوقه دور»: the ground one
    if above == 1 and total is None and not totals - ({1.0} if _GROUND.search(low) else set()) and _UPSTAIRS.search(low) and not _on_roof(text, fact, low) and not _other_number(low) \
            and (_LIVED_IN.search(low) or _THEN_ROOMS.search(low) or _STOREY_ABOVE.search(low) or _GROUND.search(low) or _ONLY_THAT.fullmatch(low)):
        both = (_GROUND.search(low) or _UNDER_IT.search(low)) and _THE_UPPER.search(low)       # «الأرضي لي والعلوي لولدي»
        return fact.get("bound") != "min" and not _STOREY_ABOVE.search(low) and not both     # «والعائلات فوق»: one above at least
    if above == 1 and "when" in fact and (more := _ONE_MORE.search(low)) and not got and not _above_refused(text, fact, more.start()):
        return False                                       # «ممكن بعدين نزيد دور»
    if fact.get("when") in ("later", "optional") and not _storeys_said(_IN_YEARS.sub(" ", low))[0] | totals:
        orders = {float(_order(m)) for m in _ORDINAL.findall(low)}               # «طابق رابع بعد خمس سنوات»
        return not orders or max(orders) not in {total, above, above and above + 1} or bool(_NEVER_UP.search(low))
    if above and _OVER_LAND.search(low):
        return above + 1 not in got | totals               # «ثلاثة أدوار فوق الأرض» are three in all
    if total == 1 and _GROUND_HOUSE.search(low):           # «بيت أرضي», and no other storey anywhere
        return bool(_ANOTHER_STOREY.search(said(text).low))
    if total == 1 and _GROUND_ONLY.search(low) and not _ONE_STOREY.search(_GROUND_ONLY.sub(" ", low)):
        whose = re.search(r"(\w+)\s+(?:كل\w*|بس|فقط)\s", " ".join(before.split("\n")[-1] for before in _before(text, fact, 20)[:1]) + low)
        if whose and not _THE_HOUSE.fullmatch(whose.group(1)) and not re.search(r"(?<!\w)كل\s+(?:شي|حاجه)(?!\w)", low):
            return True                                    # «المواقف كلها في الأرضي»
    if above and total is None and above in got and above + 1 not in totals and not _told_above(text, fact, low, above):
        return True                                        # «عمارة أربع أدوار، الأرضي محلات»
    return "ground" in fact and not _GROUND.search(low) and not (above and (_OVER_IT.search(low) and not re.search(r"ارتفاع|يطلع", low) or _GROUND.search(said(text).low) or _storeys_over(text, fact, low))) \
        or above is not None and above not in got | named and above + 1 not in totals \
        or total is not None and total not in got | totals and not (total == 1 and (_ONE_STOREY.search(low) or _GROUND_ONLY.search(low)))


def g4(text, fact):
    """A thing asked for in words that refuse it, or refused in words that do not."""
    low = said(fact["quote"]).low
    own = _own_words(fact)
    thing = own and own.search(low)                        # «مصعد بدون غرفة ماكينة» does not refuse the lift
    if fact.get("role") == "separate_entrance" and not refused(fact) and (_NO_OTHER_DOOR.search(low) or _ANOTHER_DOOR.search(low) and not _wanted_there(text, fact)):
        return True                                        # «ما نبي باب غير باب الشارع»
    others = _ANOTHER_DOOR.sub(lambda m: m.group(0).replace("غير", "عن "), low) if fact.get("role") == "separate_entrance" else low
    if refused(fact):
        if others != low and not refusals(others):
            return True                                    # «مدخل العيادة غير مدخل السكن» refuses no door
        if any(_BUT_WANTS_ONE.match(said(text).low, a) for a, _ in places(text, fact["quote"])):
            return True                                    # «بيتنا الحالي ما عندنا مصعد ونبي واحد»
        if (m := _NO_NEED.search(low)) and not any(_NO_NEED_ENDS.match(said(text).low, b) for _, b in places(text, fact["quote"])) and m.end() == len(low.rstrip()):
            return True                                    # «المسبح ما يلزمنا» of «المسبح ما يلزمنا له تدفئة»
        return not _refuses(low, thing) and not _none_here(fact, low) and 0.0 not in _said_for(fact["kind"], fact["quote"]) and not _zero(low)
    found = refusals(others) or tuple(m.span() for words in (_HAS_NO, _DONT) for m in words.finditer(low))
    if fact.get("when") == "later" and (m := _NOT_NOW.search(low)):
        if _NEW_NOW.search(m.group(0)) and any(_THEN_REFUSED.match(said(text).low, b) for _, b in places(text, fact["quote"])):
            return True                                    # «المسبح مش لازم دلوقتي ولا أبدا», «.. هلق، شيلوه»
        return bool(_NEVER.search(low)) or any(_NEVER.search(said(text).low, a, b + 14) for a, b in places(text, fact["quote"]))                                      # «ماله داعي الحين، بس اتركوا مكانه»
    if fact["kind"] not in ("storeys", "wish", "unclear") and _refused_beside(text, fact):
        return True                                        # «البيت بدون مسبح», quoted «مسبح»
    if not own and (first := _ITS_NAME.match(low)) and _given_up(low, first):
        return True                                        # «البلكونات شلناها»: a thing we have no words of our own for
    if thing and (_given_up(low, thing) or "when" not in fact and _PUT_OFF.match(low, thing.end())):
        return True                                        # «المسبح شلناه»، «المصعد أجلناه»
    if not found or fact["kind"] in ("storeys", "wish", "unclear") or "bound" in fact:
        return False                                       # «شقتين لا أكثر»: the word is the bound
    if not own and fact.get("when") == "optional" and _NOT_A_MUST.search(low) and not refusals(_NOT_A_MUST.sub(" ", low)) and not _NEVER.search(low) \
            and not any(_NOT_EVEN_THEN.match(said(text).low, b) for _, b in places(text, fact["quote"])):
        return False                                       # «والكافتيريا مو ضرورية»: an «if possible», as he told it
    if not own and (without := _WITHOUT.match(low)):       # «مساحة مفتوحة دون قواطع»: what stands after it is refused
        name = [w.removeprefix("ال") for w in said(fact.get("name") or ROLES.get(fact.get("role"), {}).get("ar", "")).flat.split()]
        return any(w in without.group("after") for w in name) or bool(_DOORS.search(without.group("after"))) \
            or "role" in fact and not any(w in without.group("before") for w in name) and not _A_SPACE.search(without.group("before"))     # «البيت بدون حوش» asks for no garden
    return not thing or found[0][0] < thing.start() or bool(_AFTER.search(low, thing.end())) \
        or any(m[3] in ("ruled", "unclear") for m in BC.ruled_mentions(low))


_ANOTHER_DOOR = re.compile(r"(?<!\w)[وبل]?(?:(?:ال)?(?:مدخل|باب|بوابه)\s+(?:" + _SOMEBODY + r"|(?:ال|لل)(?:عياد|مكتب|مكاتب|سكن|محل|معرض|شقق|شقه|قسم|مطعم|اداره|مدرس|مصلي))\w*|(?:مدخل|باب|بوابت)(?:ه|ها|هم|نا))\s+(?:يكون\s+)?غير\s+(?:عن\s+)?" + _DOORS.pattern.replace("(?P<name>", "(?:"))
_WANTED_SO = re.compile(r"\W*(?:(?:و|ف)?(?:(?:ن|ا|ي|ت)?ب(?:ي|غي|غا|غيت|غينا)|(?:ن|ا|ي|ت)(?:ريد|فضل|حتاج|تمني)|بد(?:ي|نا)|عا(?:ي|و)ز\w*|ودي|ودنا|محتاج\w*|لازم|ضروري|مهم|الاهم|ابيه|ان|انه|يكون|تكون|يصير|خل\w{0,2}|بس|وكمان|كمان|ايضا|بعد|نفسي|شرط|المهم)(?!\w)\W*)*")
_WANTED_ENDS = re.compile(r"\s*(?:$|[.\n؛]|[،,:](?!\s*(?:و|ف)?(?:مو|مب|مش|مهو|موب|لا|ما|ليش|بلاش|شيل\w*|الغ\w*|هذا|كان)(?!\w))|و(?!ما|لا|مو|مب|مش|ند|تعب|كان)|عشان|علشان|لان|للخصوصيه)")


_OWNER = re.compile(r"\w*(?:\s+(?:ال|لل)\w+)?")
_PREFIXES = re.compile(r"(?<!\w)(?:و|لل|ل|ال)+(?=\w{3})")
_ITS_DOOR, _WHOSE = re.compile(r"\w*(?:مدخل|باب|بوابت)(?:ه|ها|هم)(?!\w)"), re.compile(r"(?<!\w)(?:و|ل|لل|ال)*(?:قسم|جناح|دور|جهه|مكتب|محل|معرض|عياده|شقه|ملحق|مجلس|ضيوف|رجال|حريم|نسا)\w*(?:\s+\w+)?\s*$")


def _wanted_there(text, fact):
    """«نبي باب الضيوف غير باب البيت», and not «مو لازم يكون ..», «ليش ..؟», «كنا مسوين ..», «.. فكرة ما تعجبنا»."""
    low, quoted, ends = said(text).low, said(fact["quote"]).low, []
    for a, b in places(text, fact["quote"]):
        door = _ANOTHER_DOOR.search(quoted)
        before = low[BC._clause_start(low, a):a] + quoted[:door.start()]
        if door.group(0).startswith("و") and not refusals(before):
            before = ""                                    # «مكتب استشارات وباب المراجعين غير بابنا»
        elif _ITS_DOOR.match(door.group(0)):
            before = _WHOSE.sub("", before)                # «قسم البنات مدخله غير مدخل الشباب»
        whose, other = re.split(r"(?<!\w)غير(?!\w)", quoted, maxsplit=1)
        his = [w for w in _PREFIXES.sub("", said(fact.get("only") or "").low).split() if w not in whose and w in other]
        ends.append(not his and _WANTED_SO.fullmatch(before) and _WANTED_ENDS.match(quoted, _OWNER.match(quoted, door.end()).end()) and _WANTED_ENDS.match(low, b))
    return bool(ends) and all(ends)


_NO_OTHER_DOOR = re.compile(r"(?<!\w)(?:ما|لا|مو|بدون)\s[^،,.\n]*(?:باب|مدخل)\s+غير(?!\w)")
_NOT_A_MUST = re.compile(r"(?<!\w)(?:غير|مو|مب|مش|موب|مهو|ليس|ليست)\s+(?:ضروري|لازم|شرط|مهم)(?:ه|ين)?(?!\w)(?!\s+(?:ابدا?|خالص|نهائيا?|بالمره|كلش|اطلاقا|[يت]كون|[يت]بقي|كبير|صغير|فيها?|لها?)(?!\w))")
_NOT_EVEN_THEN = re.compile(r"\W*و?(?:(?:ابدا?|خالص|نهائيا?|بالمره|كلش|اطلاقا|[يت]كون|[يت]بقي|كبير\w?|صغير\w?|ما|لا|مال\w+|بلاش)(?!\w)|شيل|الغ|احذف)")
_BUT_WANTS_ONE = re.compile(r"[^\n.]{0,40}?(?<!\w)و(?:ن|ا)?ب[يغ]\w*\s+(?:واحد|وحده|(?:نركب|نضيف|نسوي|نحط|نبني)(?:ه|ها)?(?!\w)(?=\s*(?:$|[^\w\s]|واحد|وحده)))")
_ITS_NAME = re.compile(r"\s*\w+")


def _refused_beside(text, fact):
    """Does a word that rules it out stand right before his quote, or right after it, wherever he writes it?"""
    low, spots = said(text).low, places(text, fact["quote"])
    if fact.get("role") == "separate_entrance":            # «ما نبي مدخل الضيوف غير مدخل العائلة» is no «nothing but»
        low = _ANOTHER_DOOR.sub(lambda m: m.group(0).replace("غير", "عن "), low)

    def ruled(a, b):
        for x, y in refusals(low):
            if y <= a and _BETWEEN.fullmatch(low, y, a) and low[x:y].strip() != "غير" and not (_BUT_FOR.match(low, x) and _MEASURED.search(low[BC._clause_start(low, x):x])):
                return True
        return _refused_after(low, b)
    return bool(spots) and all(ruled(a, b) for a, b in spots)


def _refused_after(low, at):
    """«الدور العلوي ما نبيه», «المصعد ماله داعي», «القبو: لا»: the word that rules it out right after it."""
    at = _SPACE.match(low, at).end()
    m = _GIVEN_UP.match(low, at)
    return bool(_AFTER.match(low, at) or m and not _MOVED.match(low, m.end()) or _NOT_WANTED.match(low, at) or _ANSWER_NO.match(low, at))


_BETWEEN = re.compile(r"[^\S\n]*(?:(?:اي|فيه|فيها|لي|لنا|الي|عندي|عندنا|حتي)[^\S\n]+)*")     # «القبو: لا» and the next line are two answers
_SPACE = re.compile(r"[^\S\n]*")
_ANSWER_NO = re.compile(r"[:؟?][^\S\n]*لا(?!\w)")
_BUT_FOR = re.compile(r"و?ب?دون")
_MEASURED = re.compile(r"مساح|اجمالي|متر|عدد")            # «مساحة البناء دون القبوين»
_NOT_WANTED = re.compile(r"و?(?:ما|لا)\s?(?:ن|ا)?(?:ب[يغ]\w{0,3}|ريد\w{0,2}|حتاج\w{0,2})(?!\w)(?=\s*(?:$|[^\w\s]|و|لان|عشان))")


def _given_up(low, thing, sure=False):
    """Do these words give up that very thing? «نبي قبو والملحق شلناه» gives up another, «شيلوه من الحوش وحطوه
    بالسطح» moves it. ``sure``: and leave no doubt of it («شلناه من الحوش» may)."""
    for m in _GIVEN_UP.finditer(low):
        if _MOVED.match(low, m.end()) or sure and _FROM_THERE.match(low, m.end()):
            continue
        after = m.start() >= thing.end()
        between = low[thing.end():m.start()] if after else low[m.end():thing.start()]
        words = between.split()
        its_own = len(words) == 1 and words[0].startswith("ال") and thing.group(0).lstrip("وبل").startswith("ال")      # «المسبح الخارجي شلناه»
        other = words and (words[-1].startswith("ال") and not its_own) or re.search(r"(?<!\w)وال\w", between) \
            or any(known.search(between) for known in _KNOWN.values())
        if after and not other or m.end() <= thing.start() and all(w in ("فكره", "موضوع", "ال", "عن", "من") for w in words) and not re.search(r"(?:ه|ها|هم)$", m.group(0)):
            return True
    return False


def _of_another(low, thing, a, b):
    """«بدنا مصعد، القبو ما بيلزمنا»: the words at ``a`` refuse what stands beside them."""
    return bool(_NO_NEED.fullmatch(low[a:b])) and not _RIGHT_BEFORE.fullmatch(low, thing.end(), a)


def _refuses(low, thing):
    """Do his words rule something out, and when they name the ``thing`` itself, that one, without a doubt?
    «لا تخلون المسبح مكشوف»، «ما نبي المسبح كبير» and «القبو بدون مواقف» rule out no pool and no basement."""
    if not thing:
        return bool(refusals(low) or _GIVEN_UP.search(low) or _DONT.search(low))
    if _given_up(low, thing, True) or any(
            not _SOMEWHERE.match(low, m.end()) and not _of_another(low, thing, *m.span()) for m in _AFTER.finditer(low, thing.end())):
        return True
    known = low[max(0, thing.start() - 3):thing.start()].endswith("ال") or thing.group(0).startswith("ال")      # «المسبح», the one he has spoken of
    for a, b in [*refusals(low), *(m.span() for m in _DONT.finditer(low))]:
        verb = _DO_NOT.match(low, a) or _DONT.match(low, a)
        end = max(verb.end() if verb else b, thing.end())
        if a > thing.start():
            if not _LACKING.match(low, a) and not _SOMEWHERE.match(low, b) and not _of_another(low, thing, a, b):
                return True                                # not «القبو بدون مواقف», nor «المصعد ما نبيه جنب الغرفة»
        elif not known and a < thing.start() or _THAT_IS_ALL.match(low, end) or _AFTER.match(low, _SPACE.match(low, end).end()):
            return True
    return False


# «كنت أبي مسبح وبطلت», and the few verbs that refuse with «ما» written onto them. «المسبح مايكون مكشوف» refuses no pool
_GIVEN_UP = re.compile(r"(?<!\w)(?<!ما )(?<!لا )(?<!مو )(?<!مب )(?<!مهب )(?<!وب )(?<!منب )(?<!هو )(?<!هي )[وف]?(?:بطلت|بطلنا|هونت|هونا|تنازل(?:ت|نا)?|استغني(?:ت|نا)"
                       r"|ا?ل?غي(?:ت|نا)\w{0,2}|تراجع(?:ت|نا)\s+عن|[نا]لغي\w{0,2}|ملغي\w{0,2}|شل(?:ت|نا)(?:ه|ها|هم)|(?:انس|احذف|الغ|شيل)(?:و|وا)?(?:ه|ها|هم)|انس(?:و|وا|ي)|[تك]?كنسل(?:ت|نا|و|وا)?(?:ه|ها|هم)?|(?:طنش|شيل)(?:و|وا)?(?:ه|ها|هم)|شلنا(?=\s+ال)|بلاها|وقفنا\s+فكره|صرف(?:ت|نا)\s+النظر)(?!\w)|(?<!\w)و?ماي(?:كون\s+(?:فيه|فيها|له|لها)|بي(?:ه|ها|هم|له|لها|لنا|لهم)?|لزم\w{0,2})(?!\w)"
                       r"|(?<!\w)و?ما?\s?(?:(?<=ما )(?:له|لها|لهم)\s+(?:لزمه|لازمه)|(?<=ما)(?:له|لها|لهم)\s+(?:لزمه|لازمه)|لوش\s+(?:لزمه|لازمه|داعي|لزوم))(?!\s+[يت]كون)|(?<!\w)و?ما\s?(?:عاد\s+\w{0,2}ب[يغ]\w*|ت(?:حط|عمل|ضيف)\w*ش)(?!\w)")
_MOVED = re.compile(r"(?:\s*من\s+\w+(?:\s+(?!و)\w+)?)?\s*[،,]?\s*[وف]?(?:بعدين\s+)?(?:رجع\w*(?:ه|ها|هم)|(?:حط|خل|انقل|نقل)\w*(?:ه|ها|هم))(?!\w)(?!\s+(?:مكان|بدال|محل))")
_FROM_THERE = re.compile(r"\s*من\s+(?!(?:ال)?(?:مخطط|تصميم|خطه|حسبه|حساب|مشروع|طلب|قائمه|بيت|فيلا|راس|بال))")
_SOMEWHERE = re.compile(r"\s*(?:جنب|عند|قدام|ورا|خلف|داخل|خارج|برا|بين|مقابل|علي|في|بال\w+|قريب\w?|مكشوف\w?|كبير\w?|صغير\w?|عميق\w?|سور|سقف|شباك|اوضه|غرف\w*)(?!\w)(?!\s+(?:ال)?(?:بيت|فيلا|مبني|مشروع|هالبيت))")
_LACKING = re.compile(r"و?(?:بدون|دون|بلا|من\s+غير|غير)(?!\w)")
_PUT_OFF = re.compile(r"\s*(?:اجل(?:ت|نا)|ماجل|موجل)\w{0,2}(?!\w)")
_DO_NOT = re.compile(r"(?<!\w)و?لا\s+ت(?:حط|سو|ضيف|خل|رسم|عمل|بن)\w{0,4}(?!\w)")
_THAT_IS_ALL = re.compile(r"\s*(?:$|[^\w\s]|و(?!اسع|سط|را)|لان|عشان|لو|ابد|نهائي|ولا|اصلا|خالص|بالمره|الله|رجاء|من فضلك|من\s+(?:ال)?(?:مخطط|تصميم|خطه|حسبه|مشروع|طلب|بيت|فيلا)|لي(?!\w)|لنا(?!\w)|عندي|عندنا)")
_DONT = re.compile(r"(?<!\w)و?لات(?:حط|سو|ضيف|خل|رسم|عمل|بن)\w{0,4}(?!\w)")      # «ولاتحطون بلكونات», one word
_HAS_NO = re.compile(r"(?<!\w)و?ما\s?ل(?:ه|ها|هم)\s+(?!الا(?!\w))")     # «الموظفين ما لهم باب»
_WITHOUT = re.compile(r"(?P<before>\s*\w+(?: \w+)*?) و?(?:بدون|دون|بلا|من غير) (?P<after>.*\w)")
_A_SPACE = re.compile(r"(?<!\w)(?:و|ال|ب)*(?:مساحه|مساحات|منطقه|مكان|ركن|قاعه)(?!\w)")      # what an open room may be called
_NOT_NOW = re.compile(r"(?<!\w)(?:الحين|الان|حاليا|بعدين|لاحقا|مستقبلا)(?!\w)|(?<!\w)(?:مش|مو|مب|ما|لا)\s+\w+\s+(?:\w+\s+)?(?:هالحين|ذلحين|دلوقتي?|هلق)(?!\w)"
                      r"|(?<!\w)[وف]?(?:اترك|خل)\w*\s+(?:له\s+|لها\s+)?مكان(?:ه|ها)?(?:\s+(?:فاضي|محجوز|يمكن|احتياط)\w*|\s*(?:[،,.؛\n]|$))")
_NEW_NOW = re.compile(r"(?:هالحين|ذلحين|دلوقتي?|هلق)$")
# («.. ولا أبدا», «.. شيلوه», «.. مش عايزينه أصلا»; and not «.. دلوقتي، مش عايزين بدروم», of another thing)
_THEN_REFUSED = re.compile(r"\W*(?:ولا\s+(?:ابدا|حتي|في|اي|بعد\w*|عقب|بعمر\w*|بالمستقبل|مستقبلا|لاحقا|(?:ال)?سنه|يوم)|و?(?:شيل|الغ|احذف|كنسل)\w*(?:ه|ها)"
                           r"|و?(?:ما|مو|مش|مب|لا)\s+(?:(?:ن|ا|ي|ت|ب|عا|محتاج)\w+(?:ه|ها)|بد(?:نا|ي)\s+يا(?:ه|ها)))(?!\w)")
_NOW = r"(?:الحين|هالحين|ذلحين|الان|حاليا|دلوقتي?|هلق)"
_NEVER = re.compile(r"(?<!\w)(?:لا\s+" + _NOW + r"\s+ولا(?!\w)|" + _NOW + r"\s+ولا\s+(?:بعد|عقب|لاحقا|قدام|مستقبلا|اي\s+وقت|(?:في|ب)\s?المستقبل))")      # «لا الحين ولا بعدين»


def _none_here(fact, low):
    """«ما عندنا ولادة»: of the very thing he names."""
    m = re.match(r"\s*و?ما\s?عند(?:نا|ي|هم)\s+(?P<thing>.*\w)", low)
    own = m and (_own_words(fact) or fact.get("name") and re.compile(re.escape(said(fact["name"]).flat.strip())))
    return bool(own and own.match(m.group("thing")))


def _zero(low):
    return any(0.0 in values for _, _, values in numbers(low))


def g5(text, fact):
    """«كل دور» or «كل شقة» stands on a number given to the whole building, or his words for the scope say another."""
    if fact.get("only"):
        return None
    low = said(text).low
    found = [scope_at(low, a, b) for a, b in places(text, fact["quote"])]
    if fact.get("scope") == "room" and "جناح" in said(fact.get("scope_quote", "")).low:
        return None                                        # a suite is a room of the hotel and a home of its own
    if fact.get("value", 1) > 1 and not refused(fact) and (_only_above(text, fact) or fact.get("scope") == "upper" and max(_storeys_said(low)[1], default=0) > 2
                                                           and _THE_UPPER_ONES.fullmatch(said(fact.get("scope_quote", "")).low)):
        return "above"                                     # «والشقق ست فوق»: six in all, or in each?
    if fact.get("scope"):                                  # «كل شقة 3 غرف، وكل دور شقتين»: the rooms are not the storey's
        flats = set(found) == {"flat"} and fact["scope"] not in ("flat", "building") and fact["kind"] != "flats"
        if fact["scope"] == "flat" and _ONE_FLAT_EACH.search(said(fact.get("scope_quote", "")).low) and _in_that_flat(text, fact):
            return None                                    # «كل دور شقة وحدة أربع غرف وصالة»
        return _other_scope(fact["scope"], _his_storeys(text, scopes_in(fact.get("scope_quote", "")))) or ("flat" if flats else None)
    counted = fact["kind"] in ("flats", "parking", "element", "building") and any(k in fact for k in ("value", "area", "w"))
    if refused(fact) or not (counted or fact["kind"] == "rooms"):
        return None
    if not found or None in found or found[0] == "flat" and fact["kind"] == "flats" or not _of_each(text, fact, found[0]):
        return None
    return found[0]


_OF_A_HOME = {"room", "bedroom", "master_bedroom", "guest_bedroom", "bathroom", "wc", "living", "majlis", "majlis_men", "majlis_women", "dining", "kitchen", "laundry", "dressing", "maid_room"}
_FLAT_HOLDS = re.compile(r"(?:[\s،,:(]|(?<!\w)(?:وحده|واحده|كامله|مستقله|كبيره|صغيره|واسعه|و?(?:فيها|فيه)|(?:و|ف)?(?:ال)?شقه(?!\w)(?<=الشقه)|من|تتكون|مكونه|عباره|عن|مع"
                         r"|(?:و|ب)*(?:غرف|غرفه|غرفتين|غرفتان|نوم|صاله|صالتين|معيشه|مجلس|مجلسين|مقلط|مطبخ|مطبخين|حمام|حمامين|حمامات|دوره|دورات|دورتين|مياه|بلكونه|ماستر|رئيسيه|غسيل|طعام))(?!\w))*")
_FOR_OTHERS = re.compile(r"\s*(?:(?:و|في|من|علي|كل)\s+)*(?:(?:و|ف|ب|ل|ال)*(?:عمال|سكان|حارس|بواب|سواق|مشترك\w*|عماره|مبني|ارضي|سطح|سطوح|روف|حوش|جيران|كلها|كله|مجموع)(?!\w))")
# «كل دور شقة كبيرة أربع غرف وشقة صغيرة غرفتين»: two flats, and the four rooms are of one of them
_ANOTHER_FLAT = re.compile(r"(?<!\w)(?:و|او\s)\s?(?:ال)?(?:شقه|شقتين|ستوديو|استوديو|ثانيه|تانيه|صغيره)(?!\w)")


def _unnumbered(low):
    for a, b, _ in reversed(numbers(low)):
        low = low[:a] + " " * (b - a) + low[b:]
    return low



def _in_that_flat(text, fact):
    """«كل دور شقة وحدة أربع غرف وصالة», with no other place named between them or right after."""
    low = said(text).low
    return fact["kind"] == "rooms" and fact.get("role") in _OF_A_HOME and any(
        m and _FLAT_HOLDS.fullmatch(_unnumbered(low[m.end():a])) and _FLAT_HOLDS.fullmatch(_unnumbered(low[a:b])) and not _FOR_OTHERS.match(low, b) and not _ANOTHER_FLAT.search(low, b, BC._sentence_of(low, a)[1])
        for a, b in places(text, fact["quote"]) for m in [max((x for x in _ONE_FLAT_EACH.finditer(low, 0, a)), key=lambda x: x.end(), default=None)])


_ONE_FLAT_EACH = re.compile(r"(?<!\w)(?:ب|و)?كل\s+(?:دور|طابق)\s+(?:(?:فيه|عباره عن|يكون|هو)\s+)?شقه(?!\w)")
_SHARED = re.compile(r"(?<!\w)(?:ال)?(?:مشترك|مركزي)")


def _of_each(text, fact, scope):
    """Can his thing stand in every flat, storey or room at all? A lift serves the storeys, a restaurant the
    whole building, and what is told after «مشترك» in a list without a number is shared too."""
    low, role = said(text).low, fact.get("role")
    if role in SPEC["whole"].get(scope, ()) or scope == "room" and fact["kind"] == "rooms" and role not in SPEC["in_a_room"]:
        return False
    a = places(text, fact["quote"])[0][0]
    x, y = BC._sentence_of(low, a)
    marks = [m[1] for m in _marks(low, x, a + 1)]
    return "value" in fact or not _SHARED.search(low, marks[-1] if marks else x, a + len(fact["quote"]))


def _his_storeys(text, found):
    """The scopes with the storeys counted from the ground storey, as ACS counts them."""
    if not _from_one(said(text).low):
        return found
    return tuple("storey:%d" % (int(s[7:]) - 1) if s.startswith("storey:") and s != "storey:0" else s for s in found)


@functools.lru_cache(maxsize=512)
def _from_one(low):
    """«فيلا دورين، الدور الأول مجلس والدور الثاني 4 غرف نوم»: with no ground storey named, and as many
    storeys as the highest he names, his first storey is the one at the street."""
    named = {_order(m.group("o")) for m in _STOREYS.finditer(low)}
    return bool(_STOREY_SAID.search(low)) and not re.search(r"(?<!\w)\w{0,3}ارضي(?!\w)", low) and BC._levels_said(low) == {max(named, default=0)}


def _other_scope(scope, found):
    """The scope his words name instead of ``scope``, or None. Words of a storey fit the storeys above the
    ground and, two or more of them, every storey."""
    storeys = [s for s in found if s == "floor" or s.startswith("storey:")]
    fits = not found or scope in found or scope == "upper" and storeys or scope == "floor" and len(storeys) > 1
    return None if fits else found[0]


def g6(text, fact):
    """A quote joined over two lines of a list."""
    him, found = said(text), places(text, fact["quote"])
    return bool(found) and all("\n" in him.low[a:b] for a, b in found)


_BEFORE = (("min", BC._AT_LEAST_BEFORE), ("max", PL._AT_MOST_BEFORE), ("about", BC._ABOUT_BEFORE))
_COUNTED = r"[^\s\d،,.؛;:]*(?: (?!و)[^\s\d،,.؛;:]+){0,3}?"      # «4 غرف نوم على الأقل»: the thing, then its limit
_AFTERWARDS = tuple((limit, re.compile(_COUNTED + p.pattern.removeprefix("^")))
                    for limit, p in (("min", BC._AT_LEAST_AFTER), ("max", PL._AT_MOST_AFTER), ("about", BC._ABOUT_AFTER)))
_HALF_MORE = re.compile(_AND + _any(BC._HALF) + r"(?!\w)")
_NEXT = re.compile(r"[\n.،,؛;]| و")


def _of_the_one_before(low, at, x):
    """Is the limit at ``at`` the one of a number before it, not of the number at ``x``: «4 غرف نوم على الأقل وحمامين»?"""
    after = (words.match(low, y) for a, y, _ in numbers(low) if at - 60 < a < at for _, words in _AFTERWARDS)
    return any(m and at < m.end() <= x for m in after)


def g8(text, fact):
    """The words of his (from, to) that change the fact and that it leaves out: a limit beside its number,
    «later» or «if possible» after its thing, half a storey, or storeys he wants no more of."""
    if refused(fact):
        return None
    low, bound = said(text).low, fact.get("bound") or ("min" if fact["kind"] == "setback" else None)
    wanted = [fact[k] for k in _NUMBERS if type(fact.get(k)) in (int, float)]
    for a, b in places(text, fact["quote"]):
        for x, y in [(x, y) for x, y, values in numbers(low) if a <= x < b and any(n in values for n in wanted)]:
            for limit, words in _BEFORE:
                m = words.search(low, max(0, x - 40), x)
                if m and bound != limit and not _of_the_one_before(low, m.start(), x):
                    return min(a, m.start()), b
            for limit, words in _AFTERWARDS:
                m = words.match(low, y)
                if m and limit == "min" and low[:m.end()].endswith("فوق") and re.match(r"[ \n]+[\w(]", low[m.end():]):
                    continue                               # «صالتين وفوق خمس غرف»: above, not «or more»
                if m and bound != limit:
                    return a, max(b, m.end())
            if fact["kind"] == "storeys" and not bound and any(a <= at < x for at, _ in refusals(low)):
                return a, b                                # «ما نبي أكثر من 3 أدوار»
        half = fact["kind"] == "storeys" and (_HALF_MORE.search(low, a, b) or _HALF_MORE.match(low, b))
        if half:
            return a, max(b, half.end())
        thing = _own_words(fact)
        at = (thing and thing.search(low, a, b) or re.compile("$").search(low, b, b)).end()
        when = "when" not in fact and next(filter(None, (p.match(_NEXT.split(low[at:at + 30])[0]) for p in (BC._RESERVED, BC._OPTIONAL))), None)
        if when:
            return a, max(b, re.compile(r"\w*").match(low, at + when.end()).end())      # the pattern knows the word's stem
    return None


_KNOWN = {**{key: re.compile(row[1]) for key, row in BC.FAMILIES.items()},
          **{key: re.compile(row[0]) for key, row in BC._PRESENT.items() if row[0] and key != BC.LIFT_SHAFT_KEY and key not in BC.FAMILIES}}
_WORDS_OF = {**_KNOWN, **{key: re.compile(words) for key, _, words, _ in BC.ABSENT_SPECS if key in ("pool", "mezzanine", "basement", "annex")},
             "majlis_men": _KNOWN["majlis"], "majlis_women": _KNOWN["majlis"]}
_HOME_WORDS = re.compile(_any(SPEC["homes"]["words"]))


def _own_words(fact):
    """The words acs_brief_check knows the fact's own thing by, or None."""
    known = fact["role"] in ROLES if "role" in fact else "as" in KINDS[fact["kind"]]
    return _WORDS_OF.get(_key(_selector(fact))) if known else None


_LAND = re.compile(BC._B + "(?:ل(?:ل(?=ارض))?|ع(?!ال))?" + BC._PLOT_WORD + BC._E + r"(?!\s+(?:ال)?(?:جيران|جار))")


def g9(text, fact):
    """His words name another known thing, or another side, than the fact does."""
    low, kind = said(fact["quote"]).low, fact["kind"]
    sides = {code for word, code in BC._SIDE_KEY.items() if re.search(r"(?<!\w)\w{0,3}" + word, low)}
    if fact.get("side") in BC.SIDE_NAME and sides and fact["side"] not in sides:
        return True
    if kind in ("plot", "building"):                       # «ارض 600 متر» is no area of the building
        land, rest = bool(_LAND.search(low)), _LAND.sub(" ", low)
        building = any(map(BC._BUILDING_SAID.match, rest.split() + _bare(rest)))
        return land != building and building == (kind == "plot")
    if kind == "flats":
        return not _homes(low) and not (_SORT.match(said(fact.get("only") or "").low) and _of_a_sort(text, fact)) \
            and any(words.search(low) for words in _KNOWN.values())
    if kind == "capacity" and "role" not in fact:
        return not _HOLDS.search(low)                      # «عمر البيت ٣٠ سنة» holds nobody
    if kind == "height":
        return fact["what"] == "floor" and bool(re.search(r"(?<!\w)(?:ال)?صافي", low))
    if kind == "coverage":                                 # «٤٠ بالمية من الأرض حديقة» is the garden's share
        full = said(text).low
        his = " ".join(full[a:max(b, BC._clause_end(full, b))] for a, b in places(text, fact["quote"]))
        return bool(_OPEN_LAND.search(his)) and not _BUILT.search(his)
    if fact.get("role") in ("bedroom", "guest_room") and _GUARD.search(low):
        return True
    if fact.get("role") == "outdoor_kitchen" and _KITCHEN_OUT.search(low):
        return False                                       # «مطبخ ثاني صغير برا للطبخ الثقيل»
    if fact.get("role") in ("bedroom", "guest_room") and (m := _ROOM_AND.match(low)) and not re.search(r"(?<!\w)لل\w", low) \
            and any(words.match(m.group("next")) for words in _KNOWN.values()):
        return False                                       # «شقة: غرفة وصالة وحمام»
    own = _own_words(fact) if kind in ("rooms", "element", "room_size", "room_area") else None
    if own and not own.search(low) and (fact["role"] in _TOLD_OF and _described(low) or _hall_of(text, fact, own)):
        return False
    if fact.get("role") == "guest_room" and _HOTEL.search(said(text).low) and _KNOWN["bedroom"].search(low) \
            and not any(_FOR_STAFF.search(full[a:BC._clause_end(full, b)]) or _HIS_FLAT.search(full[max(0, a - 25):a]) for full in (said(text).low,) for a, b in places(text, fact["quote"])):
        return False                                       # «غرفتين نوم في الأرضي» of a hotel, not those of its workers
    if fact.get("role") != "living":
        low = _HALL_FOR.sub(" ", low)                      # «صالة بيع» is no living room
    if fact.get("role") == "dining" and "صاله" in low and _EATS.search(said(text).low):
        return False                                       # «صالة رجال» of a restaurant is where they eat
    return bool(own) and not own.search(low) and any(words.search(low) for words in _KNOWN.values())


_HEAD = re.compile(r"\s*[وب]?(?:ال)?(?:غرفه|غرفتين|غرف|اوضه|اوضتين|اوض|حجره|حجرتين|قاعه|قاعتين|مكان|ركن|مساحه|صاله)(?!\w)")


_HOLDS = re.compile(r"(?<!\w)(?:و|ال|لل|ب|ل)*(?:شخص|اشخاص|نفر|فرد|افراد|ناس|طالب|طلاب|تلميذ|طفل|اطفال|موظف|عامل|عمال|ضيف|ضيوف|رجال|رجل|حرمه|حريم|كرسي|كراسي|مقعد|مقاعد|سرير|اسره|مريض|مرضي|مراجع|مصلي|مصلين|زبون|"
                    r"زبا[ئي]ن|عميل|عملا|نزيل|نزلا|سيار|حافل|شاحن|راس|حصان|خيل|خادم|سواق|معلم|مدرس|دكتور|اطبا|معزوم|مدعو|لاعب|متفرج|حاله|حالات|عيال|بنت|بنات|ولد|اولاد|سعه|[تي]ت?سع|[تي]كفي|[تي]وسع|[تي]ستوعب|"
                    r"[تين]ستقبل|[تي]وقف|people|persons?|seats?|beds?|guests?|students?|cars?)")
_TOLD_OF = {"bedroom", "guest_room", "break_room", "staff_room", "workers_room"}     # rooms people describe more than name
_HOTEL = re.compile(r"(?<!\w)(?:\w{0,3}(?:فندق|فنادق|منتجع|موتيل)|(?:و|ب|ل|ال|لل)*نزل(?!\w))")
_HIS_FLAT = re.compile(r"(?<!\w)(?:و|ال|لل|ب|ل)*(?:شقه|شقتي|سكن|بيت|فيلا)(?!\w)")
_FOR_STAFF = re.compile(r"(?<!\w)(?:لل|ل|ال)(?:موظف|عمال|عامل|خدم|حراس|سواق|طاقم|اطبا|مهندس|ممرض|مناوب|مشرف|مدير)\w*")
_REST = re.compile(r"[يتن]+(?:ريح|رتاح|ستريح|جلس|قعد|نام|نتظر)\w*")
_OF_A_ROOM = re.compile(r"(?:ال)?(?:حمام|دوره|دورات|بلكون|شباك|شرف|دريسنق)")


def _described(low):
    """«وأوضة تانية يريّح فيها السواقين»، «الغرفة حول ٢٨ متر مع حمامها»: a room by no name, and the known thing stands
    in what he tells of it. «غرفة غسيل» names it, «غرفة جنب المطبخ للخدامة» says whose it is, «غرفة فيها مضخات» what for."""
    head = _HEAD.match(low)
    first = head and min((m.start() for words in _KNOWN.values() for m in [words.search(low)] if m), default=None)
    if not head or first is None or first < head.end() or re.search(r"(?<!\w)(?:لل?(?!ام|وال|جد)\w{3,}|حق\w{0,2}|تبع\w{0,2}|بتاع\w{0,2}|عشان|علشان|[نا](?:حط|خزن)\w*)(?!\w)", low[head.end():]) or re.search(r"(?<!\w)فيها?(?!\w)", low[first:]):
        return False
    between = low[head.end():first].split()
    if low[first - 1] == "ب" and _OF_A_ROOM.match(low, first) and not set(between) - {"ب", "كبيره", "واسعه", "صغيره", "ثانيه", "وحده", "نوم"}:
        return True                                        # «غرفة بحمامها»
    if set(between) & {"فيها", "فيه", "مع", "معها"}:
        return any(map(_REST.fullmatch, between)) or bool(re.match(r"\w{0,3}" + _OF_A_ROOM.pattern, low[first:]))
    return bool(set(between) & {"حول", "جنب", "عند", "قدام", "ورا", "خلف", "بين", "قريبه"})


def _hall_of(text, fact, own):
    """«صالة ١٤ في ٢٥» of a gym: his word begins the thing's own name, and he has named the thing before."""
    first = said(ROLES[fact["role"]]["ar"]).flat.split()[0] if fact.get("role") in ROLES else ""
    low = said(fact["quote"]).low
    full = said(text).low
    return first == "صاله" and bool(re.match(r"\s*ب?(?:ال)?صاله(?!\w)(?!\s+[^\W\d])", low)) and any(own.search(full[:a]) for a, _ in places(text, fact["quote"]))


_OPEN_LAND = re.compile(r"(?<!\w)\w{0,3}(?:حديق|حدائق|حوش|احواش|فناء|تشجير|مزروع|مسطحات|مواقف|فاضي)")
_BUILT = re.compile(r"(?<!\w)\w{0,3}(?:بنا|بني|مبني|مباني|تغطي|يغطي)")
_KITCHEN_OUT = re.compile(r"مطبخ(?:\s+(?:ال)?(?:ثاني|اخر|صغير|كبير|واسع|وسط|اضافي|تحضيري|رئيسي|شعبي|مستقل|منفصل|يكون|اللي|ذبايح|ذبائح|ولايم|عزايم))*\s+(?:برا|بره|ال?خارج\w*|بالحوش|في\s+الحوش)(?!\w)")
_GUARD = re.compile(r"(?<!\w)\w{0,2}(?:حارس|حراس)(?!\w)")
_SORT = re.compile(r"غرف(?:ه|تين)\s+(?:نوم\s+)?و\s?(?:ال)?صاله(?!\w)(?!\s+(?:ال)?(?:طعام|اكل|استقبال|رياض|مذاكر|كبير|انتظار)\w*)")
_NO_FLATS = re.compile(r"(?<!\w)\w{0,3}(?:فندق(?!ي)|فنادق|نزل|منتجع|استراح|شاليه|سكن(?!ي)|مدرس|مدارس|مستشفي|فيلا|فله)")
_ROOM_AND = re.compile(r"و?(?:ال)?غرفه(?:\s+و|\s*[،,.]\s*و?)(?:ال)?(?P<next>\w+)")
_HALL_FOR = re.compile(r"(?<!\w)\w{0,3}صاله\s+(?!(?:ال|لل)?(?:رجال|حريم|نسا|نسوان|عوا|افراد|معيش|جلوس|عائل|عايل|كبير|صغير|واسع|مفتوح|داخل|خارج|رئيس|علوي|"
                       r"وحده|واحده|تحت|فوق|فيها|تاخذ|تتسع|مع|من|في|و)\w*)\w{3,}")
_EATS = re.compile(r"(?<!\w)\w{0,3}(?:مطعم|مطاعم|مقهي|كافيه|كوفي|برجر|بوفيه)(?!\w)")


def _of_a_sort(text, fact):
    """«20 غرفة وصالة»: a number stands right before the sort of flat, and no hotel, school or villa is spoken of."""
    low = said(text).low
    return not _NO_FLATS.search(low) and any(re.search(r"\d\s*$", low[max(0, m.start() - 3):m.start()]) for a, b in places(text, fact["quote"])
                                             for m in _SORT.finditer(low, a, b + 20) if m.start() < b)


def _homes(low):
    """Does he name a dwelling: a noun BC._PER_FLAT knows after «كل», or one of the few it lacks? «وحدة» itself
    begins with «و»."""
    return any(BC._PER_FLAT.match("كل " + w) or _HOME_WORDS.match(w) for w in _bare(low) + low.split())


def _bare(low):
    """His words without «و», «ال» and the like before them."""
    return [re.sub(r"^[وفبل]?(?:ال|لل)?", "", w) for w in low.split()]


GUARDS = (("G1", g1), ("G2", g2), ("G4", g4), ("G5", g5), ("G6", g6), ("G8", g8), ("G9", g9))


def guards(text, fact):
    """The names of the guards the fact fails, alone."""
    if "why" in fact or fact["kind"] == "unclear":
        return (["G1"] if g1(text, fact) else []) + [w for w in fact.get("why", ["unclear"]) if w != "G1"]
    if fact.get("when") == "you_choose" or fact["kind"] == "wish":
        return ["G1"] if g1(text, fact) else ["G6"] if g6(text, fact) else []
    return [name for name, asks in GUARDS if asks(text, fact)]


def g7(facts):
    """{place: place of the other} of the lines that cannot both be true: two numbers of storeys, two
    areas of the land, a storey above those he counts, one thing asked for and refused in one place."""
    out = {}
    whole = [(i, f) for i, f in facts if not narrowed(f) and "when" not in f]
    for at, (i, f) in enumerate(whole):
        for k, other in whole[at + 1:]:
            if i not in out and k not in out and _clash(f, other):
                out[i], out[k] = k, i
    return out


def _clash(one, two):
    if one["kind"] == two["kind"] == "storeys":
        return _storeys(one) != _storeys(two)
    if one["kind"] == two["kind"] == "plot":
        a, b = _land(one), _land(two)
        return bool(a and b) and abs(a - b) > BC.AREA_TOL * max(a, b)
    for storeys, other in ((one, two), (two, one)):
        if storeys["kind"] == "storeys" and storeys.get("bound") in (None, "max") and str(other.get("scope")).startswith("storey:"):
            return int(other["scope"][7:]) >= _storeys(storeys)
        if storeys["kind"] == "storeys" and storeys.get("bound") in (None, "max") and other.get("scope") == "upper" and not refused(other):
            return _storeys(storeys) < 2                   # «غرفتين في كل دور فوق», of one storey
        if storeys["kind"] in ("basement", "annex") and refused(storeys) and other.get("scope") == storeys["kind"] and not refused(other):
            return True                                    # a cinema in the basement he does not want
    things = [_thing(f) for f in (one, two)]
    return things[0] is not None and things[0] == things[1] and refused(one) != refused(two)


def _thing(fact):
    role = fact.get("role") or KINDS[fact["kind"]].get("thing") or (fact["kind"] if "as" in KINDS[fact["kind"]] else None)
    if fact["kind"] not in _NAMED or role is None:
        return None
    return role, fact.get("name"), fact.get("scope") or "building"


def _storeys(fact):
    """How many storeys: the total he gave, or the ground storey and those above it."""
    return fact["total"] if "total" in fact else 1 + fact.get("above", 0)


def _land(fact):
    return fact["w"] * fact["d"] if "w" in fact and "d" in fact else fact.get("area")


# ── the reading ──────────────────────────────────────────────────────────────
def check(text, reply, building_type=None):
    """The reading of ``text``: every fact as a line that is read or asked about, at most three questions,
    and what he wrote that no fact holds. ``building_type`` is what he chose himself: it wins."""
    kind, asked_type = _type(text, reply, building_type)
    home = bool(kind) and P.family(kind["id"]) == "residential"
    house = {"guest_room": "guest_bedroom"} if home else {"room": "guest_room"} if kind and kind["id"] in ("hotel", "resort") else {}
    facts = _where_it_stands(text, [{**f, "role": house.get(f["role"], f["role"])} if "role" in f else f for f in reply["facts"]])    # «غرف» of a hotel are its guests'
    facts = _above(text, facts)
    whys = [guards(text, f) for f in facts]
    pairs = g7([(i, f) for i, f in enumerate(facts) if not whys[i]])
    for i in pairs:
        whys[i] = ["G7"]
    read = [f for f, why in zip(facts, whys) if not why]
    lines = [{"n": n, "state": "ask" if why else "read", "why": why, "text": _line(text, f, read), "quote": f["quote"],
              "fact": {k: v for k, v in f.items() if k != "why"}, **({} if places(text, f["quote"]) else {"unsaid": True}),
              **({"each": True} if _of_each_one(text, f) else {})}
             for n, (f, why) in enumerate(zip(facts, whys), 1)]                        # ``unsaid``: the AI quotes what he did not write; ``each``: «كل مكتب له حمامه»
    aside = [dict(x) for x in reply["not_asked"] if places(text, x["quote"])]
    return {"schema": "acs.reading/1", "version": VERSION, "type": kind, "lines": lines,
            "questions": _questions(text, lines, pairs, asked_type), "mentioned": _mentioned(text, reply, lines), "aside": aside}


_KINDS_OF_BUILDING = ("residential", "office", "commercial")      # offered where the AI names none of ACS's types: a gym, a charity's seat, a room for his mother


def _type(text, reply, chosen):
    """(the type of the building, its question or None)."""
    chosen = chosen.lower() if isinstance(chosen, str) and P.program(chosen) else None
    said_type, quote = reply["building_type"], reply["type_quote"]
    if not (chosen or said_type):
        return None, {"n": 0, "why": "type_unknown", "quote": "", "text": SPEC["questions"]["type_unknown"],
                      "choices": [{"code": t, "text": P.program(t)["name_ar"]} for t in _KINDS_OF_BUILDING]}
    his = bool(quote) and bool(places(text, quote) or places(text, "هال" + quote.removeprefix("ال")))      # «هالدوبلكس» is «this duplex»
    name, rooms_of = lambda pid: P.program(pid)["name_ar"], lambda pid: P.program(pid)["categories"]
    own = _NOT_THE_TYPE.sub(" ", said(quote).low)          # without who lives in it
    named = P.named_type(own if own != said(quote).low else quote) if his and not _OF_WORK.search(own) else None
    ask, words = None, SPEC["questions"]
    if not chosen and not his:
        ask = (words["type_not_said"].format(name=name(said_type)), _choices("yes", "no"))
    elif chosen and said_type and _another_type(chosen, said_type) and not (named and not _another_type(chosen, named)):
        ask = (words["type" if his else "type_unsaid"].format(name=name(chosen), quote=_cut(quote), text=name(said_type)),
               [{"code": t, "text": name(t)} for t in (chosen, said_type)])
    elif not chosen and named and "mixed" not in (rooms_of(named), rooms_of(said_type)) and rooms_of(named) != rooms_of(said_type):
        ask = (words["type_named"].format(quote=_cut(quote), name=name(said_type), other=name(named)),
               [{"code": t, "text": name(t)} for t in (said_type, named)])         # «عمارة شقق» read as a hotel
    kind = {"id": chosen or said_type, "quote": quote if his else "", "state": "ask" if ask else "read"}
    return kind, ask and {"n": 0, "why": "type", "quote": _cut(kind["quote"]), "text": ask[0], "choices": ask[1]}


# «لطالبات الجامعة» says who lives in it, and «بيت لله» is no home.
_NOT_THE_TYPE = re.compile(r"(?<!\w)ل(?:طالبات|طلاب|طلبه|موظفين|موظفات|موظفي|عمال|معلمين|معلمات|منسوبي|ممرضات|زوار|مرضي|سكان|اهل)\s+ال\w+"
                           r"|(?<!\w)[وبل]?(?:بيت|بيوت)\s+(?:الله|لله)(?!\w)")


# «عمارة مكاتب», «عمارة تجارية»: a building of work, whatever «عمارة» alone is taken for.
_OF_WORK = re.compile(r"(?<!\w)(?:ال)?عمار[هت]\s+(?:كلها\s+|كامله\s+)?(?:ال)?(?:مكاتب|مكتبيه|اداريه|تجاريه|محلات|معارض|عيادات|فندقيه)(?!\w)")


def _another_type(one, other):
    """«بيت» is every home: it is no other type than the villa he chose."""
    return P.treated_as(one) != P.treated_as(other) and not ("residential" in (one, other) and P.family(one) == P.family(other))


# ── the questions ────────────────────────────────────────────────────────────
_ORDER = ("type", "plot", "building", "storeys", "basement", "annex", "flats", "refused", "rooms", "room_size", "room_area",
          "parking", "docks")
_FIRST = ("G1", "G6", "G5", "G4", "G7", "G2", "G8", "G9", "shape", "unclear")


def _questions(text, lines, pairs, asked_type, most=QUESTIONS):
    """At most three, the ones that change most first. Two lines that cannot both be true ask once. A question is only
    what he can answer, and whose answer changes something: of any other doubt the line stands under «نحتاج تأكيدك», and
    is held no more than one he was asked about."""
    out, levels = [(0, 0, asked_type)] if asked_type else [], _levels_known([x["fact"] for x in lines if x["state"] == "read"])
    for line in lines:
        i, fact = line["n"] - 1, line["fact"]
        if line["why"] and not (i in pairs and pairs[i] < i and lines[pairs[i]]["why"]):
            out.append((_rank(fact), line["n"], _question(text, line, lines[pairs[i]] if i in pairs else None, levels)))
    out += [(_rank(line["fact"]), line["n"], {"n": line["n"], "why": why, "quote": _cut(line["quote"]), "choices": [],
                                              "text": SPEC["questions"][why].format(quote=_cut(line["quote"]))}) for why, line in _missing(lines)]
    return [q for _, _, q in sorted(out, key=lambda x: x[:2]) if q][:most]


def _rank(fact):
    what = "refused" if refused(fact) and fact["kind"] not in ("basement", "annex") else fact["kind"]
    return _ORDER.index(what) if what in _ORDER else len(_ORDER)


def _missing(lines):
    """A line that is right and yet not enough: the land with one side, and storeys of parts alone."""
    read = [x for x in lines if x["state"] == "read"]
    land = [x for x in read if x["fact"]["kind"] == "plot" and not narrowed(x["fact"])]
    if land and not any(_land(x["fact"]) for x in land) and len({k for x in land for k in ("w", "d") if k in x["fact"]}) == 1:
        yield "side", land[0]
    storeys = [x for x in lines if x["fact"]["kind"] == "storeys" and x["fact"].get("when") != "you_choose"]
    if storeys and all(x["fact"].get("only") for x in storeys) and storeys[0]["state"] == "read":      # «كل فيلا 3 أدوار» is said of all
        yield "parts", storeys[0]


def _question(text, line, other, levels):
    """The question of a line in doubt, or None when there is nothing he could answer, or nothing would change by it."""
    fact, words, quote = line["fact"], SPEC["questions"], _cut(line["quote"])
    why, his = min(line["why"], key=_FIRST.index), bool(places(text, fact["quote"]))
    if why == "G8":
        x, y = said(text).span(*g8(text, fact))
        quote = _cut(text[x:y])                            # with the word the fact leaves out: «مصعد مستقبلًا»
    out = lambda text, choices, quote=quote: {"n": line["n"], "why": why, "quote": quote, "text": text, "choices": choices}
    yes_no = _choices("yes", "no")
    if fact["kind"] == "unclear":
        why, meant = "unclear", _meanings(fact) if his else {}
        return out(words["unclear"].format(quote=quote), [{"code": c, "text": name} for c, (name, _) in meant.items()]) if meant else None
    if why == "G5":
        found = _places_in_doubt(text, fact, levels)
        found = sorted(found) if all(code.startswith("storey:") for code in found) else found
        names = [_place_asked(text, fact, code, found) for code in found]
        if len(found) < 2:
            return None
        if "above" in found:
            quote = _cut(_with_its_place(text, fact))      # «وفوق خمس غرف نوم»
        ask = "above" if "above" in found else "where" if "building" not in found else "scope" if fact["kind"] in _NAMED and "value" in fact else "scope_of_it"
        return out(words[ask].format(quote=quote, scope=names[0], one=names[0], other=names[-1]), [{"code": c, "text": name} for c, name in zip(found, names)], quote)
    if why == "G4" and "state" in KINDS[fact["kind"]].get("codes", ()):
        name = _several(fact) or _name(text, fact)
        if _a_sentence(fact):                              # «هل تطلب هذا؟» of it can be answered two ways
            return None
        whole = len(name.split()) > 3                      # «هل تريد النساء ما لهم قسم حاليًا أم لا؟» asks nothing
        return out(words["wanted" if whole or not name else "refused"].format(quote=quote, name=name), _choices("asked", "ruled_out"))
    if why == "G7":
        both = [_cut(_with_its_place(text, x["fact"]) if x["fact"]["kind"] != y["fact"]["kind"] in ("storeys", "basement", "annex") else x["quote"])
                for x, y in ((line, other), (other, line))]
        return out(words["two"].format(quote=both[0], other=both[1]),
                   [{"code": "n%d" % x["n"], "text": q, "drops": y["text"]} for x, y, q in zip((line, other), (other, line), both)])
    if _says_no_more(text, line, quote if his else "") or why == "G2" and fact["kind"] == "storeys" and fact.get("bound") == "min":
        return None                                        # «يعلوه مصلى» is two storeys at the least, whatever he answers
    if why == "G6" or not his:
        return out(words["not_said"].format(text=line["text"]), yes_no, quote if his else "")
    return out(words["understood"].format(quote=quote, text=line["text"]), yes_no)


def _with_its_place(text, fact):
    """«دورين» against «الدور الثاني», not against what stands in it; where his words name no storey, «وسينما في القبو» whole."""
    quote, where = fact["quote"], fact.get("scope_quote") or fact["quote"]
    if re.search(r"(?<!\w)\w{0,3}(?:دور|طابق|طبقه|floor)(?!\w)", said(where).low):
        return where
    low = said(text).low
    here = [(a, b, c, d) for a, b in places(text, quote) for c, d in places(text, where)]
    near = [(a, d) for a, b, c, d in here if b <= c and not low[b:c].strip()] + [(c, b) for a, b, c, d in here if d <= a and not low[d:a].strip(" و")]
    if near:
        return text[slice(*said(text).span(*near[0]))]
    first = [low[d:a] for a, _, _, d in here if d <= a and not re.search(r"[.؛;\n؟?]", low[d:a])]      # «وفوق صالة واربع غرف نوم»
    return "%s … %s" % (where.strip(), quote.strip()) if first and len(min(first, key=len)) <= 80 else quote


def _a_sentence(fact):
    """Is the thing he is said to refuse his whole sentence («النساء ما لهم قسم حاليًا»)?"""
    return refused(fact) and len(fact.get("name", "").split()) > 3 and said(fact["name"]).low == said(fact["quote"]).low


def _says_no_more(text, line, quote):
    """Is what was understood only the kind and his own words («الشارع: «على شارعين»»), or a size of a thing without a name?"""
    fact, plain = line["fact"], lambda words: re.findall(r"\w+", said(words).low)
    return "shape" in line["why"] or fact.get("role") == "other" and not _name(text, fact) \
        or line["text"] == KINDS[fact["kind"]]["ar"] or line["text"].endswith(": «%s»" % _cut(line["quote"])) or plain(line["text"]) == plain(quote)


_EITHER = re.compile(r"(?<!\w)(?:او|or)(?!\w)")


def _meanings(fact):
    """{code: (name, fact)} of what words that are not clear can mean: of a land or a building, which area; of a height,
    from where; of storeys, with the ground one or above it. Only where they hold one number and no more."""
    low = said(fact["quote"]).low
    found, out = numbers(low), {}
    if "when" in fact or len(found) != 1 or len(found[0][2]) != 1 or _EITHER.search(low):
        return out
    n = int(found[0][2][0]) if found[0][2][0] == int(found[0][2][0]) else found[0][2][0]
    for code in SPEC["meanings"].get(fact.get("about"), ()):
        spec = SPEC["meant"][code]
        if n >= spec["least"]:
            name = spec["ar"].format(n=BC.storeys_said(n)) if spec["fact"]["kind"] == "storeys" else spec["ar"]
            out[code] = name, {**{k: fact[k] for k in ("quote", "bound", "only") if k in fact}, **spec["fact"], spec["number"]: n}
    return out


def _levels_known(read):
    """The number of storeys of the building, where a line says it and nothing more or less, or None."""
    return next((_storeys(f) for f in read if f["kind"] == "storeys" and not narrowed(f) and not {"bound", "when"} & set(f)), None)


def _places_in_doubt(text, fact, levels):
    """The places his thing may stand in, the one his words name first; one alone when that is settled: a storey the
    building has not, a first storey that is the one at the street, or «كل شقة» where each storey is one flat."""
    code, own, low = g5(text, fact), fact.get("scope"), said(text).low
    if own in (None, "building"):
        rooms = code != "room" or re.search(r"غرف|حجر|اوض|جناح|room", low)      # «ولكل منهما دورات مياه» is of no room
        return [code, "building"] if rooms else ["building"]
    if code in ("above", "building"):
        return [own, code]
    if {own, code} == {"flat", "floor"} and _ONE_FLAT_EACH.search(said(fact.get("scope_quote", "")).low):
        return [own]
    if own.startswith("storey:") and code.startswith("storey:"):
        first, named = "ارضي" not in low and int(code[7:]) - int(own[7:]) == 1, max(_named_storeys(low), default=0)
        if levels and first and named == levels:           # «دورين، الأول حديد والثاني أجهزة»
            return [own]
        return [c for c in (code, own) if not levels or int(c[7:]) < levels] or [code]
    return [code, own]


def _place_asked(text, fact, code, among):
    if code.startswith("storey:") and "building" not in among:
        n, names = int(code[7:]), SPEC["storeys_in_doubt"]
        return names[n] if n < len(names) else "في " + BC.floor_name(n) + " فوق الأرضي"
    return SPEC["answers"][code] if code in ("above", "building") else _scope_name(text, fact, code)


def _choices(*codes):
    return [{"code": c, "text": SPEC["answers"][c]} for c in codes]


def _scope_name(text, fact, code):
    """«لكل دور»، «للدور الأول وحده»."""
    if code.startswith("storey:"):
        name = "ل" + BC.floor_name(int(code[7:])).removeprefix("ال")
        return SPEC["answers"]["storey_above" if code != "storey:0" and _from_one(said(text).low) else "storey"].format(name=name)
    flat = code == "flat" and "شق" in said(fact.get("scope_quote") or text).low
    return SPEC["answers"]["unit" if code == "flat" and not flat else code]


def _cut(words, limit=QUOTE):
    return BC._cut_words(words, limit - 1)                 # with its «…» at most ``limit``


# ── what he wrote that no fact holds ─────────────────────────────────────────
def _held(text, quotes):
    """The places of his text the quotes hold: one said twice holds two."""
    folded = [said(q).flat.strip() for q in quotes]
    return [span for q in dict.fromkeys(folded) for span in places(text, q)[:folded.count(q)]]


def _touches(span, spans):
    return any(x < span[1] and span[0] < y for x, y in spans)


_LOST = ("number", "refusal", "words")


# A clause that is a greeting and nothing else says nothing of his building.
_GREETING = re.compile(r"\W*(?:(?:ال)?سلام\s+عليكم(?:\s+ورحم[هة]\s+الله)?(?:\s+وبركاته)?|بسم\s+الله\s+الرحمن\s+الرحيم|(?:مساء|صباح)\s+الخير\s+(?:جميعا|عليكم))\W*")


def _mentioned(text, reply, lines):
    """What he wrote and no line tells: a number, a refusal or a thing ACS knows, and a clause of three words
    or more that no quote touches. Each is shown in his own words, and in none that a line holds."""
    him = said(text)
    low = him.low
    others = _held(text, [reply["type_quote"]] + [x["quote"] for x in reply["not_asked"]])
    every = _held(text, [q for x in lines for q in _quotes(x["fact"])]) + others
    lost, out = _lost(text, reply["type_quote"], lines, every, others), []
    for a, b in _clauses(him):
        inside, shown = [x for x in lost if a <= x[0] < b], a
        for s, e, why, end in inside:
            if e <= shown:
                continue                                   # shown with the one before it
            start = _word_at(low, s)[0] if end else max([shown] + [y for _, y in every if y <= s])
            end = end or min([b] + [x for x, _ in every if x >= e])
            if why == "refusal" and _AFTER.fullmatch(low, s, e):                 # «المسبح ما له داعي», and never «ما له داعي» alone
                start = start if low[start:s].strip() else max([x for x, _ in every if a <= x < s], default=s)
            elif why == "refusal" and not low[e:end].strip():                    # «بدون قبو», and never «بدون» alone
                held = min([y for x, y in every if x >= e and y <= b], default=b)
                end = min([b] + [x for x, _ in every if x >= held])
            words, shown = _part(him, start, end, s)
            inner = next((x for x, y, _, _ in inside if s < x < shown < y), None)
            if inner:                                      # cut before a number, not inside it
                words, shown = _part(him, start, inner, s)
            out.append({"quote": words, "why": min((w for x, _, w, _ in inside if s <= x < max(shown, e)), key=_LOST.index)})
        if not inside and len(re.findall(r"\w+", low[a:b])) >= 3 and not _touches((a, b), every) and not _GREETING.fullmatch(low, a, b):
            out.append({"quote": _part(him, a, b, a)[0], "why": "words"})
    return list({x["quote"]: x for x in reversed(out)}.values())[::-1]


def _lost(text, type_quote, lines, every, others):
    """[(from, to, why, end)] of what he said and no line tells, in his order. ``end`` is set inside a quote of
    a line, which holds more than the line tells: up to there his words are of the lost thing."""
    low, out, told = said(text).low, [], []
    kept = set(every)
    stands = lambda quotes: [p for q in quotes for p in places(text, q) if p in kept]
    held = [(x, stands(_quotes(x["fact"]))) for x in lines]
    printed = others + [p for x in lines for p in stands(_printed(x))]
    near = lambda span: [x for x, spans in held if _touches(span, spans)] if _touches(span, every) else []
    room = lambda span, walls: min([max(y for _, spans in held for x, y in spans if _touches(span, [(x, y)]))] + [x for x in walls if x > span[0]])
    bullets = _list_marks(low)
    said_numbers = [(a, b, v) for a, b, v in numbers(low) if not _touches((a, b), bullets) and not (v == (1.0,) and low[a:b].isalpha())]
    for a, b, values in said_numbers:                      # «واحد» alone is «a», no count
        if _touches((a, b), printed) or _tells(near((a, b)), values):
            told.append((a, b))
    pairs = [m.span() for m in _PAIR.finditer(low)]
    for span in dict.fromkeys(next((p for p in pairs if _touches(n[:2], [p])), n[:2]) for n in said_numbers if n[:2] not in told):      # «4 في 8» is one
        out.append((*span, "number", room(span, [x for x, _ in told]) if near(span) else None))
    known = [p for p in dict.fromkeys(_WORDS_OF.values()) if not p.search(said(type_quote).low)]      # the building has its own line
    no = refusals(low)
    for a, b in no:
        by, end = near((a, b)), None
        if by:
            end = room((a, b), [x for x, _ in no])
            things, ruled = [p for p in known if p.search(low, b, end)], [_own_words(x["fact"]) for x in by if refused(x["fact"])]
            if any("bound" in x["fact"] for x in by) or any(p in (None, *things) for p in ruled) \
                    or not things and (ruled or any(x["fact"]["kind"] == "storeys" for x in by)):
                continue                                   # it is the line's own: «بدون قبو», «لا يقل عن 3», «بدون أدوار علوية»
        elif (_AFTER.fullmatch(low, a, b) or not _NEXT.split(low[b:b + 30])[0].strip()) and any(refused(x["fact"]) for x in near((a - 2, b))):
            continue                                       # «ما نبي مصعد» ما يحتاج: with no thing after it, it is said once more
        if not _touches((a, b), printed):
            out.append((a, b, "refusal", end))
    mine = [p for p in (_own_words(x["fact"]) for x in lines) if p]
    for m in [m for p in known for m in p.finditer(low)]:
        if not _touches(m.span(), every) and not any(p.search(m.group(0)) for p in mine):
            out.append((*m.span(), "words", None))
    return sorted(out, key=lambda x: (x[0], _LOST.index(x[2])))


def _printed(line):
    """The quotes the list shows word for word."""
    fact = line["fact"]
    whole = line["state"] == "ask" or fact["kind"] in ("wish", "unclear") or fact.get("when") == "you_choose"
    return [q for q in _quotes(fact) if whole and q == fact["quote"] or _cut(q) in line["text"]]


def _tells(lines, values):
    """Do the lines tell a number their quotes hold: one of their own, a storey's, or the two of «غرفتي حارس وسائق»?"""
    counts, own = [], []
    for fact in [x["fact"] for x in lines]:
        counts.append(fact.get("value", 0 if refused(fact) else 1))
        own += [fact[k] for k in _NUMBERS if type(fact.get(k)) in (int, float)] or counts[-1:]
        own += [_storeys(fact), 1] if fact["kind"] == "storeys" and "when" not in fact else []
        own += [int(fact["scope"][7:])] if str(fact.get("scope")).startswith("storey:") else []
    return bool(lines) and any(abs(n * k - v) < 0.005 for n in own + [sum(counts)] for k in (1, 100) for v in values)


def _word_at(low, at):
    """(from, to) of the word the place ``at`` stands in; of no letters when it stands between two."""
    a = b = at
    while a and low[a - 1].isalnum() and low[at:at + 1].isalnum():
        a -= 1
    while a < at <= b < len(low) and low[b].isalnum():
        b += 1
    return a, b


def _part(him, a, b, at):
    """(his words from ``a`` to ``b``, or of long ones the part that holds the place ``at``; where they end). A
    word that a quote begins or ends inside («البيت» of the quote «بيت») is left whole to the quote."""
    a, b = a if him.low[a:a + 1].isdigit() else _word_at(him.low, a)[1], max(_word_at(him.low, b)[0], at + 1)     # «وفوق٤» of the quote «وفوق»
    x, y = him.span(a, b)
    if y - x > QUOTE and him.where[at] - x > QUOTE // 3:
        x = him.text.rfind(" ", x, him.where[at] - QUOTE // 3) + 1 or x
    words = _cut(him.text[x:y])
    return words.strip(" :،,.؛;-–•*+"), bisect.bisect_left(him.where, x + len(words)) if words.endswith("…") else b


def _clauses(him):
    """The spans of his clauses, cut where acs_brief_check cuts a quote of his (BC._ASK_ENDS)."""
    ends = [m.span() for m in BC._ASK_ENDS.finditer(him.low)] + [(len(him.low), len(him.low))]
    at = 0
    for a, b in ends:
        part = him.low[at:a]
        if part.strip():
            yield at + len(part) - len(part.lstrip()), at + len(part.rstrip())
        at = b


# ── a fact as a row, and as a line ───────────────────────────────────────────
def rows(text, reading):
    """The rows a plan is checked with, of the lines that are read. A brief that gives none has the one row
    that says so."""
    lines = [x for x in reading["lines"] if x["state"] == "read"]
    read, out, seen = [x["fact"] for x in lines], [], {}
    for line in lines:
        fact = line["fact"]
        if fact["kind"] in ("wish", "coverage") or fact.get("when") == "you_choose":
            continue
        words = said(fact["quote"]).flat.strip()
        found = places(text, fact["quote"])
        a, b = said(text).span(*found[min(seen.get(words, 0), len(found) - 1)])      # said twice: each line its own place
        seen[words] = seen.get(words, 0) + 1
        what = _row(text, fact, read)
        if what is None or _told(fact, read) or line.get("each") and "value" in fact:
            what = {**({"bound": fact["bound"]} if "bound" in fact else {}), "metric": TOLD, "expected": 1, "label": line["text"], "shown": ""}
        else:
            what.update(_beside(fact, read, what))
        row = {"id": "read-%d" % line["n"], "metric": what.pop("metric"), "source": "requested", "source_id": MARK, "confirmed": True,
               "evidence": text[a:b], "source_span": {"start": a, "end": b}}
        out.append({**row, **what})
    return out or [{**row, "source_id": MARK} for row in BC.none_stated(text)]


def _told(fact, read):
    """Printed and told, never measured: a part of the project, a dwelling's area, a limit on a number that
    another line adds to, and what is for later or only if possible, unless the check can look for the thing."""
    later = SPEC["when"].get(fact.get("when")) and not (fact["kind"] in ("rooms", "element", "basement", "annex") and _present_key(fact))
    return narrowed(fact) or bool(later) or fact["kind"] == "room_area" and fact["role"] in SPEC["homes"]["roles"] \
        or fact.get("bound") == "max" and _more(fact, read)


def _beside(fact, read, row):
    """What the other lines say of this one: «غرفة نوم كبيرة وغرفتين للعيال» is two at the least, «4 غرف +
    ماستر» four besides the master, a storey said by itself is no storey of «كل دور», and one flat described
    alone need not be as «كل شقة»."""
    out = {}
    if "value" in fact and "bound" not in fact and _more(fact, read):
        only = {k: v for k, v in row.items() if k not in ("place", "when", "part_of", "side")}
        out = {"bound": "min", "shown": BC.understood({**only, "source_id": MARK})}       # his number, in words
    if fact["kind"] not in ("rooms", "flats"):
        return out
    scope = fact.get("scope")
    same = lambda f, role: f["kind"] == fact["kind"] and f.get("role") == role and not f.get("part_of")
    for role, other, flag in (("bedroom", "master_bedroom", "master"), ("bathroom", "wc", "wc")):
        if fact.get("role") == role and any(same(f, other) and not narrowed(f) and f.get("scope") == scope for f in read):
            out[flag] = False
    alike = [f for f in read if f["kind"] == fact["kind"] and (f.get("role"), f.get("name")) == (fact.get("role"), fact.get("name"))]
    named = sorted({int(f["scope"][7:]) for f in alike if not f.get("only") and str(f.get("scope")).startswith("storey:")})
    if scope in ("floor", "upper") and named:
        out["except"] = named
    if scope in ("floor", "upper", "flat") and any(f.get("only") for f in alike):
        out["some"] = True
    return out


def _more(fact, read):
    """Does another line count more of the same things where this one counts, with neither inside the other?"""
    if fact["kind"] not in _NAMED or refused(fact) or fact.get("part_of"):
        return False
    scope = fact.get("scope") or "building"
    return any(f is not fact and f["kind"] == fact["kind"] and not refused(f) and not f.get("part_of")
               and scope in ("building", f.get("scope")) and not (f.get("only") and scope in ("floor", "upper", "flat"))
               and _counted_as(f, fact) for f in read)


def _counted_as(one, other):
    """Is a room of ``one`` among those the check counts for ``other``: the same thing, or a guests' bedroom
    among the bedrooms? The masters and the WCs are told apart by their own marks."""
    if (one.get("role"), one.get("name")) == (other.get("role"), other.get("name")):
        return True
    family = _selector(other).get("family") if one.get("role") in ROLES and other.get("role") in ROLES else None
    return family in BC.FAMILIES and family != _selector(one).get("family") \
        and any(BC.in_family({"role": role, "name": ROLES[one["role"]]["ar"]}, family) for role in (one["role"], ""))


def _line(text, fact, read):
    """The fact in his language: the text of its row, or its kind and his own words."""
    kind = KINDS[fact["kind"]]["ar"]
    his = fact["quote"] if places(text, fact["quote"]) else ""
    if fact.get("when") == "you_choose":
        named = lambda: _counted(text, fact, fact["value"])[0] + _bound(fact) if "value" in fact else _several(fact) or _name(text, fact)
        return SPEC["text"]["left_to_us"] + ("«%s»" % _cut(his) if fact["kind"] == "wish" and his else named() if "role" in fact else kind)
    if his and refused(fact) and refusals(said(fact.get("name", "")).low):      # «دون أي باب يربط بينهما»: his words refuse it already
        return _cut(his)
    if "why" not in fact:
        if fact["kind"] == "coverage":
            return "%s %s٪%s" % (kind, BC._f(fact["value"]), _bound(fact))
        row = _row(text, fact, read)
        if row:
            return BC.understood({**row, "source_id": MARK})
    if fact["kind"] in ("wish", "unclear"):
        return his or kind
    if fact["kind"] in ("room_size", "room_area") and "role" in fact:
        kind = (kind + " " + _name(text, fact, the=True)).strip()                # «مقاس الممر: «…»»
    return "%s: «%s»" % (kind, _cut(his)) if his else kind


def _bound(fact):
    return BC.BOUND_SHOWN.get(fact.get("bound"), "")


def _row(text, fact, read):
    """What the fact says as a row, as if nothing narrowed it: metric, where, value and words; None when no
    row can say it (one side alone, a setback without a number, the height of one thing)."""
    what = _MAKERS[fact["kind"]](text, fact, read)
    if what is None:
        return None
    out = {"metric": what.pop("metric")}
    bound, scope = what.pop("bound", fact.get("bound")), fact.get("scope")
    if bound:
        out["bound"] = bound
    if scope and scope.startswith("storey:"):
        out["level"] = int(scope[7:])
    elif fact["kind"] in ("flats", "parking") or scope not in (None, "room", "building"):
        out["scope"] = scope or "building"
    kind = _the_kind_refused(text, fact) if "label" in what else None
    if kind:
        what["label"] = kind
    his = None if kind else fact["only"] if places(text, fact.get("only") or "") else _of_each_one(text, fact)
    place = " ".join(x for x in (_place(text, fact), "(«%s»)" % his if his else "") if x)
    if place:
        out["place"] = place
    out.update(what)
    if SPEC["when"].get(fact.get("when")):
        out["when"] = SPEC["when"][fact["when"]]
    if fact.get("part_of"):
        out["part_of"] = True
    return out


_NO_NAME = re.compile(r"(?<!\w)[وف]?(?:اي|(?:ما)?(?:بي|نبي|ابي|نبغي|نبغا|ابغي|ابغا|بغي|بغينا|نريد|اريد|نحتاج|احتاج|ودنا|ودي|بدنا|بدي|نحب|احب)|يكون|تكون|فيه|فيها|يصير|تصير|any)(?!\w)")


def _the_kind_refused(text, fact):
    """«مكاتب مقفلة», «غرف نوم صغيرة», where he refuses one kind of the thing and not the thing: never «بلا مكتب». What stands
    between his refusal and the kind, in his own words."""
    if not refused(fact) or not fact.get("only") or not places(text, fact["quote"]):
        return None
    him = said(fact["quote"])
    for a, b in places(fact["quote"], fact["only"]):
        start = max([0, *(m.end() for m in _NO_NAME.finditer(him.low[:a])), *(y for x, y in refusals(him.low) if y <= a)])
        start = max([start, *(m.start(1) for m in re.finditer(r"(?<=\w )و(\w{2})", him.low[:a]) if m.start() > start + 1)])      # «بدون مسبح وصالة كبيرة»
        name, own = re.fullmatch(r"\s*(?:و(?=ال))?(\w+(?: \w+){0,3})\s+", him.low[start:a]), _own_words(fact)
        if name and (start or " " not in name.group(1) or own and own.search(name.group(1))):
            x, y = him.span(start + name.start(1), b)
            return re.sub("اً|ًا", "", him.text[x:y + (him.text[y:y + 1] == "ً")])      # «بلا درج داخلي», of «لا نريد درجًا داخليًا»
    return None


def _place(text, fact):
    """The words the scope is printed with."""
    scope, words = fact.get("scope"), fact.get("scope_quote") or ""
    if fact["kind"] == "parking" and scope == "flat" and "شق" in said(words).low:
        return SPEC["text"]["each_flat"]                   # the cars of a flat do not stand in it
    if not scope:
        return ""
    if scope.startswith("storey:"):
        return "في " + BC.floor_name(int(scope[7:]))
    if scope == "flat" and "شق" not in said(words).low:
        return "(«%s»)" % _cut(words) if places(text, words) else SPEC["each_unit"]
    return SPEC["above"] if scope == "above" else SCOPES[scope]


# The name of a thing, and how the check looks for it.
def _selector(fact):
    if fact.get("role") == "other":
        return {"words": [fact["name"]]}
    return (ROLES[fact["role"]] if "role" in fact else KINDS[fact["kind"]])["as"]


def _key(selector):
    return selector.get("family") or selector.get("key")


def _present_key(fact):
    """The name acs_brief_check looks for the thing under in a plan, or None."""
    selector = _selector(fact)
    return selector.get("key") or (selector.get("family") if selector.get("family") in BC._PRESENT else None)


def _name(text, fact, the=False):
    """«مختبر», or «المختبر»; a thing no role names is called by his own word."""
    if fact.get("role") == "other":
        name = fact.get("name", "") if places(text, fact.get("name", "")) else ""      # never «عنصر في المبنى», our word for it
        return "«%s»" % name if the and name else name
    spec = ROLES[fact["role"]] if fact.get("role") in ROLES else KINDS[fact["kind"]]
    his = _called(text, fact)
    return BC.definite(his) if the and his else his or (spec.get("the") or BC.definite(spec["ar"]) if the else spec["ar"])


def _called(text, fact):
    """His own word for a thing whose role is wider than it: a «بوفيه» is no larder and «مراجيح» no pitch. None for the role's own name."""
    his = said(fact["quote"]).low if places(text, fact["quote"]) else ""
    found = next((ar for words, ar in SPEC["called"].get(fact.get("role"), ()) if re.search(r"(?<!\w)[وفبل]?(?:ال|لل)?(?:%s)(?:ها|هم|نا|ين|ان|ات)?(?!\w)" % words, his)), None)
    return found if found != ROLES.get(fact.get("role"), {}).get("ar") else None


def _counted(text, fact, n):
    """(«3 غرف نوم», does acs_brief_check count this thing by itself)."""
    key = _key(_selector(fact))
    spec = ROLES.get(fact.get("role")) or KINDS[fact["kind"]]
    if "forms" in spec and not _called(text, fact):
        return BC.ar_count(n, *spec["forms"]), False
    if key in BC._ASK_COUNTS:
        return BC.counted(n, key), True
    name = _name(text, fact)
    his = said(fact["quote"]) if fact.get("role") == "other" and name and places(text, fact["quote"]) else None
    for a, b, values in numbers(his.low) if his else ():
        if n in values and re.match(r"\s+" + re.escape(said(name).low) + r"(?!\w)", his.low[b:]):      # «أربع دشات», as he wrote it
            return his.text[slice(*his.span(a, b))] + " " + name, False
    return name if any(n in values for _, _, values in numbers(said(name).low)) else SPEC["text"]["how_many"].format(name=name, n=n), False


def _plurals():
    """{role or kind: (how several are printed, his words for them)}."""
    out, own = {}, {"flats": "unit", "parking": "stall", "docks": "dock"}
    for name, spec in [*ROLES.items(), *KINDS.items()]:
        forms = spec.get("forms") or BC._ASK_COUNTS.get(own.get(name) or _key(spec.get("as", {})))
        if forms and name not in out:
            first = forms[2].split()[0]
            words = {said(w).low.strip() for w in (first, *spec.get("many", ()), *(("اوض", "حجر") if first == "غرف" else ()))}
            out[name] = spec.get("plural") or forms[2], re.compile(r"(?<!بين )(?<!من )(?<!في )(?<!فوق )(?<!تحت )(?<!جنب )(?<!عند )(?<!\w)[وفب]?(?:ال|لل|ل)?" + _any(words) + r"(?:ها|هم|هن|نا)?(?!\w)")
    return out


_PLURALS = _plurals()


_EACH_OF = r"(?<!\w)و?((?:ل|ب|في\s+)?كل\s+(?!شي|هم|\d|ما(?!\w)|من(?!\w))\w+"
_EACH_ONE = re.compile(_EACH_OF + r"|(?:each|every)\s+\w+)")


# The same before his words for the thing: «كل غرفتين [بينهم حمام]», and all that «كل واحد له» is followed by up to the next stop:
# «كل محل له حمام و[مستودع]». «صالة تجمع كل العائلة [ومجلس]» says nothing of the majlis.
_EACH_JUST_BEFORE = re.compile(_EACH_OF + r")(?:\s+(?:منهم|منهن|منها))?\s+$")
_LIST_OF_EACH = (r"((?:(?!(?<!\w)\w{0,3}(?:كل|فوق|تحت|دور|ادوار|طابق|طوابق|ارضي|سطح|حوش|قبو|ملحق)(?:ه|ها|هم|هن)?(?!\w))(?!(?<!\w)و(?:ال|لل))[^،,.؛:؟?\n])*)$")
_EACH_HAS = re.compile(_EACH_OF + r")(?:\s+(?:منهم|منهن|منها|من\s+ال\w+))?\s+(?:(?:(?:يكون|تكون)\s+)?(?:له|لها|عنده|عندها|فيه|فيها|معه|معها|يبي|تبي|يبغي|تبغي|ابي|ابغي)(?!\w)|(?=ب(?!ين)\w))" + _LIST_OF_EACH)
_FOR_EACH = re.compile(_EACH_OF.replace("(?:ل|ب|في", "(?:ل|في").replace("+)?كل", "+)كل") + r")\s+(?!و)" + _LIST_OF_EACH)      # «لكل محل حمام و[مستودع]»
_OPENS = re.compile(r"(?:^|[،,.:؛;؟!?\n\-]|(?<!\w)(?:ابغي|ابي|ابا|نبغي|نبي|اريد|نريد|ودي|ودنا|بدي|عايز|محتاج|احتاج|نحتاج))\s*$")      # … not «موقف لكل محل ومصلى»
_FOR_VISITORS = re.compile(r"(?<!\w)(?:لل|ل)(?:زوار|زباين|زبائن|عملاء|متسوقين|مراجعين)(?!\w)")
_A_STOREY = re.compile(r"(?:دور|ادوار|طابق|طوابق|طبقه|شقه|شقق)$")
_ALL_OF = re.compile(r"كل\s+ال\w")                          # «كل العيال» is all of them together
_ALL_OF_IT = re.compile(r"كل\s+ال(?!(?:\w+ات|اقسام|دكاكين|مكاتب|معارض|فصول|بيوت|فلل|اجنحه|غرف|ورش|مباني|عماير|عمائر|شقق|مخازن|مطاعم|مدارس|عنابر)(?!\w))")      # «كل البيت فيه 3 حمامات», not «كل الأقسام فيها حمامين»
_A_ROOM = re.compile(r"(?:غرف|حجر|اوض)\w*$")               # «كل غرفة بحمامها ومجلس»: the majlis is the house's (SPEC["in_a_room"])
_FOR_ALL = re.compile(r"(?<!\w)(?:مشترك\w*|للكل|للجميع|عام|عامه|رئيسيه?|واحده?\s+(?:للكل|للجميع|مشترك\w*))(?!\w)")


def _of_each_one(text, fact):
    """«لكل قسم», of a thing whose line says no «كل» of its own: «كل فصل بحمامه» is never told as one bathroom, nor «كل قسم
    فيه حمامين» as two in all, nor «كل دور مكتبين وكل مكتب له حمامه» as one in each storey."""
    counted = "value" in fact
    if refused(fact) or fact.get("of_all") or fact["kind"] not in ("rooms", "element", "flats", "parking") or fact.get("scope") in ("flat", "room") \
            or counted and fact.get("scope") not in (None, "building"):
        return None
    him = said(fact["quote"])
    if counted and not any(fact["value"] in values and not re.search(r"(?<!\w)كل(?!\w)", him.low[y:]) or fact["value"] in values and re.match(r"[^،,.؛:\n]{0,24}?(?<!\w)ل?كل(?!\w)", him.low[y:])
                           for _, y, values in numbers(him.low)):
        return None                                        # «عيالي الأربعة، كل واحد له حجرة» is four rooms in all
    found = next((m for m in _EACH_ONE.finditer(him.low) if not _A_STOREY.search(m.group(1)) and not (counted and _ALL_OF.search(m.group(1)))), None)
    if not found:
        him = said(text)
        for a, b in places(text, fact["quote"])[:1]:
            if re.match(r"وال|ولل", him.low[a:]) or him.low[max(0, a - 1):a + 2] == "وال":
                continue                                   # «كل غرفة بحمامها والسواق غرفته»: of somebody else
            at = a + 1 if him.low.startswith("و", a) else a
            near = None if at > a else _EACH_JUST_BEFORE.search(him.low, max(0, a - 40), a)
            found = near if near and not _ALL_OF.search(near.group(1)) else _EACH_HAS.search(him.low, max(0, a - 120), at)
            if not found:                                  # «لكل محل حمام ومستودع»: what each has, not «… ومصلى» of them all
                found = _FOR_EACH.search(him.low, max(0, a - 120), at)
                if found and (not found.group(0).startswith("و") and not _OPENS.search(him.low[:found.start()]) or fact.get("role") in ("prayer", "reception", "waiting", "lobby")
                              or _FOR_VISITORS.search(him.low[a:b] + _NEXT.split(him.low[b:b + 40])[0])):
                    found = None
            if found and found is not near and (_ALL_OF_IT.search(found.group(1)) or _A_ROOM.search(found.group(1)) and fact.get("role") not in SPEC["in_a_room"]):
                found = None
            if found and re.search(r"\w$", him.low[:at]) and not re.search(r"(?<!\w)[وب]{1,2}$", him.low[:at]) or found and _FOR_ALL.search(him.low[a:b] + _NEXT.split(him.low[b:b + 40])[0]):
                found = None                               # in the middle of a word, or one thing for all of them
    if not found or _A_STOREY.search(found.group(1)):
        return None
    return him.text[slice(*him.span(*found.span(1)))]


def _several(fact):
    """«محلات», where he says there are several and not how many: a line never tells him «محل» for them. None for one."""
    printed, words = _PLURALS.get(fact.get("role") or fact["kind"] == "flats" and _home_of(fact) or fact["kind"], (None, None))
    return printed if words and "value" not in fact and words.search(said(fact["quote"]).low) else None


def _plot(text, f, read):
    if "w" in f and "d" in f:
        more = "، مساحتها %s م²" % BC._f(f["area"]) if "area" in f else ""
        return {"metric": "stated_plot_m", "expected": round(f["w"] * f["d"], 4), "label": "أبعاد الأرض",
                "shown": BC._pair(f["w"], f["d"]) + more + _bound(f), "sides": [f["w"], f["d"]]}
    if "area" not in f:
        return None
    side = f.get("w", f.get("d"))
    return {"metric": BC.LAND_AREA, "expected": f["area"], "label": "مساحة الأرض",
            "shown": BC._f(f["area"]) + " م²" + _bound(f) + ("، وأحد أضلاعها %s م" % BC._f(side) if side else "")}


def _building(text, f, read):
    sides = {"sides": [f["w"], f["d"]]} if "w" in f and "d" in f else {}
    if not sides and "area" not in f:
        return None
    area = "%s م²" % BC._f(f["area"]) if "area" in f else ""
    if sides or f.get("what") == "footprint":
        shown = "، مساحته ".join(x for x in (BC._pair(f["w"], f["d"]) if sides else "", area) if x)
        return {"metric": "stated_building_m", "expected": round(f["w"] * f["d"], 4) if sides else f["area"],
                "label": "المبنى" if sides else "مساحة المبنى على الأرض", "shown": shown + _bound(f), **sides}
    return {"metric": BC.OTHER_AREA, "expected": f["area"], "label": BC.OTHER_AREA_LABEL["building"], "shown": area + _bound(f), "of": "building"}


def _street(text, f, read):
    side = " من " + BC.SIDE_NAME[f["side"]] if "side" in f else ""
    width = "%s عرضه %s م%s" % ("،" if side else "", BC._f(f["width"]), _bound(f)) if "width" in f else ""
    return {"metric": "stated_street", "expected": 1, "label": "الشارع", "shown": "شارع" + side + width, **{k: f[k] for k in ("side", "width") if k in f}}


def _entrance(text, f, read):
    role = f.get("role", "main")
    return {"metric": "stated_entrance_side", "expected": f["side"], "label": BC.ENTRANCE_LABEL[role], "shown": BC.SIDE_NAME[f["side"]], "role": role}


def _setback(text, f, read):
    if refused(f) or "value" not in f:
        return None
    return {"metric": "stated_setback_m", "expected": f["value"], "label": "الارتداد " + BC.SIDE_AR[f["side"]],
            "shown": BC._f(f["value"]) + " م" + (_bound(f) or BC.BOUND_SHOWN["min"]), "side": f["side"]}


def _levels(text, f, read):
    n = _storeys(f)
    if f.get("bound") == "max":
        return {"metric": BC.LEVEL_MAX_METRIC, "expected": n, "label": BC.LEVEL_MAX_LABEL, "shown": BC.level_max_kept(n)}
    parts = SPEC["text"]["ground_and"].format(n=f["above"]) if f.get("above") and "bound" not in f else ""      # «دوران على الأقل» says no more
    return {"metric": "level_count", "expected": n, "label": KINDS["storeys"]["ar"], "shown": BC.storeys_said(n) + _bound(f) + parts}


def _thing_row(text, f, read):
    """A basement, an annex, a lift, a pool: there, not there, or how many."""
    selector, name, n = dict(_selector(f)), _name(text, f), f.get("value", 1)
    side = {"side": f["side"]} if "side" in f else {}
    if refused(f):
        return {"metric": BC.ABSENT_METRIC, "expected": 0, "label": name, "shown": BC.ABSENT_SHOWN, **selector, **side}
    if f["kind"] == "element" and f["role"] not in ("other",) and not ROLES[f["role"]]["room"] and _present_key(f) not in BC._PRESENT:
        told = _undrawn(f["quote"]) or _undrawn(ROLES[f["role"]]["ar"])
        if told:
            return {**told, "label": _counted(text, f, n)[0] if n > 1 else name, **side}
    counted = _counted(text, f, n)[0] + _bound(f) if n > 1 or f.get("bound") == "max" else _several(f) or "موجود"
    return {"metric": "stated_space_present", "expected": n, "label": name, "shown": counted, **_least(f), **selector, **side}


@functools.lru_cache(maxsize=512)
def _undrawn(quote):
    """What the row of a thing ACS does not draw yet says («قبة»): its key, its name and what is drawn instead."""
    return next(({k: r[k] for k in ("metric", "expected", "label", "shown")} for r in BC.extract(quote) if r["metric"] == BC.FEATURE_METRIC), None)


def _least(f):
    """A thing named without a number: one at the least."""
    return {} if "value" in f else {"bound": "min"}


def _rooms(text, f, read):
    selector, name, n = dict(_selector(f)), _name(text, f), f.get("value", 1)
    if _ensuite(f):
        return {"metric": "ensuite_bedroom_count", "expected": 1, "label": name, "shown": SCOPES["room"], "every": True}
    if SPEC["when"].get(f.get("when")) and _present_key(f):
        return {**_thing_row(text, f, read), "key": _present_key(f)}
    words, own = _counted(text, f, n)
    side = {"side": f["side"]} if "side" in f else {}
    label = ROLES.get(f["role"], {}).get("label") or (BC._PLURAL.get(selector.get("family")) if own else None) or name
    return {"metric": "stated_room_count", "expected": n, "label": label,
            "shown": _several(f) or name if "value" not in f else (str(n) if own else words) + _bound(f), **_least(f), **selector, **side}


_HOMES = {role: ROLES[role].get("forms") or BC._ASK_COUNTS["unit" if role == "flat" else role] for role in SPEC["homes"]["roles"]}
_HOME_SAID = {role: re.compile(r"(?<!\w)\w{0,3}" + _any({said(form).low.split()[0].removesuffix("ان") for form in forms}))
              for role, forms in _HOMES.items()}


def _home_of(fact):
    """The dwelling he names, or None: «٢٤ وحدة»."""
    return next((role for role, words in _HOME_SAID.items() if words.search(said(fact["quote"]).low)), None)


def _flats(text, f, read):
    """Dwellings under the name he gave them: «7 فلل» are not told as flats, and «٢٤ وحدة» names no kind."""
    row, kind = _count("stated_units_per_level")(text, f, read), KINDS["flats"]
    home = _home_of(f)
    if home == "flat" and "value" in f:
        return row
    named = _several(f) or (ROLES[home]["ar"] if home else kind["alone"])
    return {**row, "label": kind["ar" if home == "flat" else "homes"],
            "shown": BC.ar_count(row["expected"], *_HOMES.get(home, kind["forms"])) + _bound(f) if "value" in f else named}


def _count(metric, label=None):
    """Flats, parking places and docks: a number of one kind of thing."""
    def make(text, f, read):
        n, kind = f.get("value", 1), KINDS[f["kind"]]
        side = {"side": f["side"]} if "side" in f else {}
        return {"metric": metric, "expected": n, "label": label or kind["ar"], "shown": str(n) + _bound(f) if "value" in f else _several(f) or kind["alone"],
                **_least(f), **side}
    return make


def _capacity(text, f, read):
    if "role" not in f:
        return None                                        # «لثمانين طفلًا»: of no room, so it is told in his words
    label, whose = "سعة " + _name(text, f, the=True), ""
    if f["role"] == "other":                               # «السعة 45 («موظفونا»)»: a name of his own may be whoever it holds
        label, whose = KINDS["capacity"]["ar"], " (%s)" % _name(text, f, the=True) if _name(text, f) else ""
    return {"metric": "stated_capacity", "expected": f["value"], "label": label, "shown": BC._f(f["value"]) + _bound(f) + whose, **_selector(f)}


def _how_many(f, read):
    """How many rooms a size is said of: with «كل واحدة» or «غرف النوم ما تقل عن 4 في 5», as many as the line that
    counts them, and the least of them where two lines do."""
    if not (f.get("each") or _several(f)):
        return 1
    alike = lambda x: x["kind"] == "rooms" and all(x.get(k) == f.get(k) for k in ("role", "name", "scope", "only"))
    return min((x["value"] for x in read if alike(x) and "value" in x), default=1)


def _room_size(text, f, read):
    if "w" not in f or "d" not in f:
        return None
    size = {"expected": round(f["w"] * f["d"], 4), "sides": [f["w"], f["d"]]}
    if f["role"] == "pool":
        return {"metric": "stated_pool_size_m", "expected": size["expected"], "label": _name(text, f, the=True), "shown": BC._pair(f["w"], f["d"]) + _bound(f),
                "sides": size["sides"]}
    return {"metric": "stated_room_size_m", "expected": size["expected"], "label": ("مقاس " + _name(text, f, the=True)).strip(),
            "shown": BC._pair(f["w"], f["d"]) + " " + BC.BASIS_AR["clear"] + _bound(f), "sides": size["sides"], **_selector(f),
            "count": _how_many(f, read), "basis": "clear"}


def _room_area(text, f, read):
    clear = "" if f["role"] in SPEC["homes"]["roles"] else " " + SPEC["text"]["inside"]
    return {"metric": "stated_room_area_m2", "expected": f["value"], "label": ("مساحة " + _name(text, f, the=True)).strip(),
            "shown": BC._f(f["value"]) + " م²" + clear + _bound(f), **_selector(f), "count": _how_many(f, read), "basis": "clear"}


def _height(text, f, read):
    if f["what"] == "building" or "role" in f:
        return None
    metric, label = {"clear": ("stated_clear_height_m", "الارتفاع الصافي"), "floor": ("stated_floor_height_m", "ارتفاع الدور")}[f["what"]]
    return {"metric": metric, "expected": f["value"], "label": label, "shown": BC._f(f["value"]) + " م" + _bound(f)}


def _no_row(text, f, read):
    return None


_MAKERS = {"plot": _plot, "building": _building, "coverage": _no_row, "street": _street, "entrance": _entrance, "setback": _setback,
           "storeys": _levels, "basement": _thing_row, "annex": _thing_row, "element": _thing_row, "rooms": _rooms,
           "flats": _flats, "parking": _count("stated_parking_count", "عدد المواقف"),
           "docks": _count("stated_dock_count", "عدد أرصفة التحميل"), "capacity": _capacity, "room_size": _room_size,
           "room_area": _room_area, "height": _height, "wish": _no_row, "unclear": _no_row}


# ── the list he sees ─────────────────────────────────────────────────────────
def lines(reading):
    """[{"title", "lines": [{"n", "text", "quote", "change", …}]}]: what was read, what he refused, what goes to
    the designer in his own words, what needs his answer, and what was left out. Empty groups are left out.
    A numbered line says what he may change of it (_possible). A wish whose words stand in the quote of another line is
    told by that one: it is listed again when he drops it. A line in doubt is shown in his words beside its question, and
    without one as it was understood."""
    groups = {code: [] for code in SPEC["titles"]}
    kind = reading["type"]
    if kind:
        groups["ask" if kind["state"] == "ask" else "type"].append({"n": None, "text": _type_name(kind), "quote": kind["quote"]})
    told = [said(words).low for words in [(kind or {}).get("quote", ""), *(x["quote"] for x in reading["lines"] if x["fact"]["kind"] != "wish" and not x.get("unsaid"))]]
    asked = {q["n"] for q in reading["questions"]}
    for line in reading["lines"]:
        fact, invented = line["fact"], line.get("unsaid")
        if fact["kind"] == "wish" and not invented and any(places(words, fact["quote"]) for words in told):
            continue
        if invented and line["text"] == KINDS[fact["kind"]]["ar"]:
            continue                                       # no word of his and nothing understood: there is nothing to show
        group = "ask" if line["state"] == "ask" else "refused" if refused(fact) else KINDS[fact["kind"]]["group"]
        his = group == "ask" and not invented and (line["n"] in asked or "shape" in line["why"] or _a_sentence(fact))
        groups[group].append({"n": line["n"], "text": line["quote"] if his else line["text"],
                              "quote": "" if invented else line["quote"], **_possible(line)})
    for x in reading["mentioned"]:
        groups["mentioned"].append({"n": None, "text": x["quote"], "quote": x["quote"]})
    for x in reading["aside"]:
        groups["aside"].append({"n": None, "text": "%s (%s)" % (x["quote"], SPEC["why"][x["why"]]) if x["why"] != "other" else x["quote"],
                                "quote": x["quote"]})
    return [{"title": SPEC["titles"][code], "lines": found} for code, found in groups.items() if found]


def _type_name(kind):
    """«عمارة سكنية», where he wrote «عمارة» and the type is every home's."""
    block = kind["id"] == "residential" and re.search(r"(?<!\w)\w{0,3}(?:عماره|عماير|عمائر)", said(kind["quote"]).low)
    return SPEC["text"]["flats_block"] if block else P.program(kind["id"])["name_ar"]


# ── his answers and his changes ──────────────────────────────────────────────
class NotHis(ValueError):
    """An answer to no question, or a change no line takes: refused, and nothing starts."""


FIXED, MEANT, NOT_MEANT = "تصحيح مني: ", "توضيح مني: ", "لا أقصد: "
SENTENCE = 300                # characters of one sentence, as a line of his boxes is limited
TYPED = {"storeys": 99, "parking": 500}      # the most he may type on a line: what acs_storey_names names, what a plot rule takes, and
TYPED_MOST = 200              # of all else what a written edit takes (acs_plan_commands); twice his own number when he wrote a larger one


def _possible(line):
    """{"change": what he may do to the line}: drop it always; give a plain count another number («value», with
    the number now and its limits); turn a thing he asks for into one he refuses, or back («state», as it is now)."""
    fact, change, more = line["fact"], ["drop"], {}
    if "shape" in line["why"] or fact["kind"] in ("wish", "unclear") or fact.get("when") == "you_choose" or _ensuite(fact):
        return {"change": change}
    no = refused(fact)
    if "counts" in KINDS[fact["kind"]] and not no and (fact["kind"] in ("storeys", "rooms", "flats", "parking", "docks") or "value" in fact):
        change.append("value")
        now = _storeys(fact) if fact["kind"] == "storeys" else fact.get("value", None if fact["kind"] == "parking" else 1)      # «موقف سيارات» is for many
        more = {"value": None if _several(fact) or line.get("each") and "value" not in fact else now, "min": 1, "max": _most(fact)}
    if fact["kind"] != "setback" and "state" in KINDS[fact["kind"]].get("codes", ()):
        change.append("state")
        more["state"] = "ruled_out" if no else "asked"
    return {"change": change, **more}


def _most(fact):
    """The largest number he may type on the line."""
    limits = KINDS[fact["kind"]]["counts"]
    now = _storeys(fact) if fact["kind"] == "storeys" else fact.get("value", 0)
    return min(limits["total" if fact["kind"] == "storeys" else "value"][1], max(TYPED.get(fact["kind"], TYPED_MOST), 2 * now))


def settled(text, reply, building_type=None, answers=None, changes=None):
    """check(), with what he answered ({n: code}) and changed ({n: {"drop": True} | {"value": N} | {"state": …}}).
    A line he settled is his: it has ``his`` («fixed», «meant», or «placed» when only its place was asked), and no
    guard doubts it again. A line he did not is asked about when it speaks against one of his. ``said`` holds the
    sentences that tell the designer, one a line: [{"n", "text"}], and ``was`` the rows those lines gave before.
    NotHis: no such line, question or choice."""
    answers, changes = dict(answers or {}), dict(changes or {})
    kind, reply, building_type = answers.pop(0, None), dict(reply), building_type
    base = check(text, reply, building_type)
    if kind is not None:
        asked = next((q for q in base["questions"] if q["n"] == 0), None)
        if kind == "no" and (asked is None or kind in _codes(asked)):
            reply.update(building_type=None, type_quote="")
        elif kind == "yes" and (asked is None or kind in _codes(asked)):
            building_type = base["type"] and base["type"]["id"]
        elif P.program(kind) and (asked is None or kind in _codes(asked)):
            building_type = kind
            reply["building_type"] = kind
        else:
            raise NotHis("type")
        base = check(text, reply, building_type)
        base["questions"] = [q for q in base["questions"] if q["n"] != 0]          # asked once: «لا» names no other type
    his = _His(text, base)
    if any(n not in his.numbers for n in (*answers, *changes)):
        raise NotHis("line")
    his.answer(answers)
    for n in sorted(changes):
        his.change(n, changes[n])
        his.answer(answers)
    if answers and (not changes or not all(_ANSWER.fullmatch(str(code)) for code in answers.values())):
        raise NotHis("choice")                             # else a change of his took the question away
    out = his.reading()
    mine = {"read-%d" % (i + 1) for i in {*his.his, *his.gone}}
    out["was"] = [row for row in rows(text, base) if row["id"] in mine] if mine else []
    if kind is not None and out["type"]:
        out["type"] = {**out["type"], "his": True}
    return out


_ANSWER = re.compile("|".join([*SPEC["answers"], *SPEC["meant"]]) + r"|storey:\d+|n\d+")


def _codes(question):
    return {c["code"] for c in question["choices"]}


def _turned(fact, state):
    """The fact as a thing he asks for, or one he refuses, in the place the line names."""
    if refused(fact) == (state == "ruled_out"):
        return dict(fact)
    if state == "ruled_out":
        fact = {k: v for k, v in fact.items() if k not in ("value", "bound", "side", "part_of", "each", "when")}
        role = fact.get("role") or KINDS[fact["kind"]].get("thing")
        if role and fact["kind"] not in ("basement", "annex"):
            fact.update(kind="element", role=role)
        return {**fact, "state": "ruled_out"}
    fact = {k: v for k, v in fact.items() if k != "state" and not (k == "value" and v == 0)}
    role = fact.get("role")
    if role in ROLES:
        fact["kind"] = _THINGS.get(role) or ("rooms" if ROLES[role]["room"] else "element")
        if fact["kind"] in _THINGS.values():
            del fact["role"]
    return fact


class _His:
    """The facts of a reading while his answers and changes are applied to them. A place is the place in the
    reply, from 0, and never changes; a line he drops keeps it."""

    def __init__(self, text, base):
        self.text, self.base = text, base
        self.numbers = {x["n"] for x in base["lines"]}
        self.whys = [[] if x["why"] == ["G7"] else x["why"] for x in base["lines"]]      # G7 is of two lines: found anew each time
        self.facts = [{**x["fact"], "why": x["why"]} if "shape" in x["why"] else dict(x["fact"]) for x in base["lines"]]
        self.first = list(self.facts)
        self.his, self.gone, self.more, self.unread = {}, {}, {}, {}

    # what stands now
    def look(self):
        """(the lines as they stand, {place: place of the other} of those that cannot both be true)."""
        here = [i for i in range(len(self.facts)) if i not in self.gone]
        whys = {i: [] if i in self.his else list(self.whys[i]) for i in here}
        clean, pairs = [i for i in here if not whys[i]], {}
        for i in clean:
            if i not in self.his:
                against = next((k for k in self.his if k not in self.gone and self._against(i, k)), None)
                if against is not None:
                    pairs[i] = against
        pairs.update(g7([(i, self.facts[i]) for i in clean if i not in self.his and i not in pairs]))
        for i in pairs:
            whys[i] = ["G7"]
        read = [self.facts[i] for i in here if not whys[i]]
        out = []
        for i, was in enumerate(self.base["lines"]):
            if i in self.gone:
                out.append({**was, "state": "gone", "why": [], "fact": {"kind": "wish", "quote": ""}})
                continue
            text = was["text"] if "shape" in whys[i] else _line(self.text, self.facts[i], read)
            out.append({**was, "state": "ask" if whys[i] else "read", "why": whys[i], "text": text,
                        "fact": {k: v for k, v in self.facts[i].items() if k != "why"}, **({"his": self.his[i]} if i in self.his else {})})
        return out, pairs

    def _against(self, i, k):
        """Does the line ``i`` speak against his line ``k``: they cannot both be true, or it says once more the
        number he changed?"""
        one, two, was = self.facts[i], self.facts[k], self.first[k]
        if not any(narrowed(f) or "when" in f for f in (one, two)) and _clash(one, two):
            return True
        thing = lambda f: f.get("role") or KINDS[f["kind"]].get("thing")
        where = lambda f: f.get("scope") or "building"
        alike = thing(two) and thing(one) == thing(two) and two.get("name") in (None, one.get("name")) and "when" not in one
        if alike and refused(two) and not refused(one) and where(two) in ("building", where(one)) and two.get("only") in (None, one.get("only")):
            return True                                    # «بلا مجلس», and its size or one part of it stands elsewhere
        if alike and one["kind"] == two["kind"] and not any(narrowed(f) or refused(f) or f.get("part_of") or where(f) != "building" for f in (one, two)):
            total, part = (one, two) if one.get("scope") else (two, one)
            if total.get("scope") and total.get("bound") in (None, "max") and part.get("bound") != "max" \
                    and (part.get("value", 1) > total.get("value", 1) or part.get("scope") and part.get("value") != total.get("value")):
                return True                                # «المجموع 5 غرف نوم», and he now counts 6 of them
        whole = max((j for j in range(i) if self.first[j]["kind"] == one["kind"] and not self.first[j].get("part_of")), default=None)
        if one.get("part_of") and whole == k and not refused(one) and "when" not in one \
                and (refused(two) or "bound" not in two and one.get("value", 1) > two.get("value", 1)):
            return True                                    # «منها مطبخ خارجي»، of kitchens he now refuses
        same = lambda f: [where(f), *(f.get(x) for x in ("kind", "role", "name", "only", "part_of", "value"))]
        return "value" in one and was.get("value") != two.get("value") and same(one) == same(was)

    def open(self, lines, pairs, most=QUESTIONS):
        """The questions still open. A line he changed is named by what it says now."""
        now = [{**x, "quote": x["text"]} if x.get("his") == "fixed" else x for x in lines]
        return _questions(self.text, now, pairs, None, most)

    def answer(self, answers):
        """Takes each answer whose question is open, until none is."""
        while True:
            lines, pairs = self.look()
            questions = {q["n"]: q for q in self.open(lines, pairs, None)}
            n = next((n for n in sorted(answers) if n in questions), None)
            if n is None:
                return
            code = answers.pop(n)
            if code not in _codes(questions[n]):
                raise NotHis("choice")
            self._answered(n - 1, questions[n], code, lines, pairs)

    def _answered(self, i, question, code, lines, pairs):
        why = question["why"]
        fact, others = self.facts[i], [w for w in self.whys[i] if w != why]
        if why == "G7":
            keep = int(code[1:]) - 1
            lost = pairs[i] if keep == i else i
            self.his.pop(lost, None)
            self.gone[lost] = lines[lost]["text"]
            self.his.setdefault(keep, "meant")
        elif code == "no":                                 # what was understood is wrong: his words stay, and stay open
            self.gone[i] = lines[i]["text"]
            words = next((q for q in (question["quote"], fact["quote"]) if places(self.text, q)), None)
            self.unread.update({i: words} if words else {})
        elif code == "yes":
            if "shape" in self.whys[i]:
                self.facts[i] = {"kind": "wish", "quote": fact["quote"]}
            self.his[i] = "meant"
        elif why == "unclear":
            self.facts[i], self.his[i] = _meanings(fact)[code][1], "meant"
        elif code in ("asked", "ruled_out"):
            self.facts[i] = _turned(fact, code)
            self.his[i] = "placed" if others and code == "asked" else "meant"
        else:                                              # where it belongs
            self.facts[i] = {k: v for k, v in fact.items() if k != "scope" and (k != "scope_quote" or code != "building")}
            if code == "building":
                self.facts[i]["of_all"], self.more[i] = True, "، " + SPEC["answers"]["building"]
            else:
                self.facts[i]["scope"] = code
            self.his[i] = "placed" if others else "meant"

    def change(self, n, change):
        i = n - 1
        (what, value), = change.items() if len(change) == 1 else [(None, None)]
        if i in self.gone:                                 # he answered it away: there is nothing left to change
            if what in ("drop", "value", "state"):
                return
            raise NotHis("change")
        lines, _ = self.look()
        line, fact = lines[i], self.facts[i]
        first, whys = (self.first[i], self.whys[i]) if self.first[i]["kind"] != "unclear" else (fact, [])      # what he said he meant by it
        can = _possible({**line, "why": whys, "fact": first})
        if what == "drop" and value is True:
            self.his.pop(i, None)
            self.gone[i] = line["text"]
            return
        if what == "value" and ("value" in can["change"] or can.get("state") == "ruled_out"):      # «بلا مسبح»، then two of them
            if type(value) is not int or not 1 <= value <= _most(_turned(first, "asked")):
                raise NotHis("value")
            fact = _turned(fact, "asked") if refused(fact) else dict(fact)
            if fact["kind"] == "storeys":
                if fact.get("bound") == "min" and "above" in fact:
                    del fact["bound"]                      # «والدور الثاني شقتان» meant two above at the least; now he counts them
                fact = {**{k: v for k, v in fact.items() if k not in ("ground", "above")}, "total": value}
            else:
                fact["value"] = value
            if fact.get("bound") == "about":
                del fact["bound"]
        elif what == "state" and "state" in can["change"] and _one_of(value, ("asked", "ruled_out")):
            fact = _turned(fact, value)
        else:
            raise NotHis("change")
        self.more.pop(i, None)
        self.facts[i], self.his[i] = fact, "fixed"

    # what comes out
    def reading(self):
        lines, pairs = self.look()
        base = self.base
        kinds = [q for q in base["questions"] if q["n"] == 0]
        unread = [{"quote": q, "why": "words"} for q in dict.fromkeys(map(_cut, self.unread.values()))]
        shown = {x["quote"] for x in unread}
        said_so = [{"n": i + 1, "text": words} for i in range(len(lines)) if (words := self._sentence(i, lines))]
        spans, seen = [], {}
        for line in base["lines"]:                         # said twice: each line its own place
            words, found = said(line["quote"]).flat.strip(), places(self.text, line["quote"])
            at = min(seen.get(words, 0), len(found) - 1)
            seen[words] = seen.get(words, 0) + 1
            spans.append(said(self.text).span(*found[at]) if found else None)
        touched = [spans[i] for i in {*self.his, *self.gone} if spans[i]]
        left = [{"n": i + 1, "state": "ask", "why": ["unclear"], "text": words, "quote": words, "fact": {"kind": "unclear", "quote": words},
                 "at": spans[i] if words == base["lines"][i]["quote"] else said(self.text).span(*places(self.text, words)[0])}
                for i, words in self.unread.items()]
        return {**base, "said": said_so, "touched": sorted(touched), "left": left,
                "lines": [{**x, "at": spans[i]} for i, x in enumerate(lines) if x["state"] != "gone"],
                "questions": (kinds + self.open(lines, pairs))[:QUESTIONS],
                "mentioned": [x for x in base["mentioned"] if x["quote"] not in shown] + unread}

    def _sentence(self, i, lines):
        """What the designer is told of the line, in the list's own words, on one line."""
        line, was = lines[i], self.base["lines"][i]
        if i not in self.gone and (i not in self.his or line["fact"]["kind"] == "wish"):
            return None                                    # his own words say it
        found, quote = places(self.text, was["quote"]), self.unread.get(i, was["quote"])
        alike = [x for k, x in enumerate(self.base["lines"]) if k != i and k not in self.gone and x["text"] == was["text"]]
        which = ""
        if found and (alike or i in self.unread) and quote not in was["text"]:      # «محل»، of two of them
            which = " (في قولي «%s»)" % _cut(quote)
        if found and any(said(x["quote"]).flat.strip() == said(was["quote"]).flat.strip() for x in alike):
            nth = [x["n"] for x in self.base["lines"] if said(x["quote"]).flat.strip() == said(was["quote"]).flat.strip()].index(i + 1)
            which = " (في قولي «%s» في المرة %d)" % (_cut(was["quote"]), nth + 1)
        if i in self.gone:
            if alike and not found:
                return None                                # words that are not his: what he did say of it stands
            words = NOT_MEANT + self.gone[i] + which
        else:
            fact = line["fact"]
            wants = refused(self.first[i]) and not refused(fact)
            words = (FIXED if self.his[i] == "fixed" else MEANT) + "أريد: " * wants + line["text"] + self.more.get(i, "") + which
        return _cut(" ".join(words.split()), SENTENCE)


# ── the rows of a design that starts from his list ───────────────────────────
HIS_ROW = "brief:form"        # what he answered or changed holds like a value he typed in a box
OR_NOT = "-not"               # the second row of «هل تريد مسبحًا أم لا؟» left open
BESIDE = "-beside"            # the row of a thing ACS does not draw, in the words of another line
UNTOLD = "لا يقيسه ACS في المخطط؛ راجعه بنفسك"


def start_rows(text, brief, reading):
    """The rows of settled() for ``brief``: ``text``, and after it each sentence of ``said`` on a line of its own. What
    he settled rests on its sentence and is his; what he left standing rests on his words and is only asked about; so
    does a question he left open (_left_open). Every row says that an AI read the brief (``read_by``), so no pattern
    reads it again (acs_brief_check.read_by_ai)."""
    sentences = {x["n"]: x["text"] for x in reading["said"]}
    lines = [x if x["at"] else {**x, "fact": {**x["fact"], "quote": sentences.get(x["n"]) or text[:1]}} for x in reading["lines"]]
    by_n = {"read-%d" % x["n"]: x for x in reading["lines"]}
    street = next((x["fact"]["side"] for x in reading["lines"] if x["state"] == "read" and x["fact"]["kind"] == "street"
                   and x["fact"].get("side") and not narrowed(x["fact"])), None)
    read = [x["fact"] for x in reading["lines"] if x["state"] == "read"]
    found = [(r, by_n.get(r["id"])) for r in rows(brief, {**reading, "lines": lines})]
    drawn_not = {r["expected"] for r, _ in found if r["metric"] == BC.FEATURE_METRIC}
    for x in reading["lines"]:                             # «مسبح مع شلال»: said beside the thing its words are of
        wish = x["fact"]["kind"] == "wish"
        told = _undrawn(x["quote"]) if (wish or "role" in x["fact"]) and x["state"] == "read" and not refused(x["fact"]) else None
        if told and told["expected"] not in drawn_not:
            drawn_not.add(told["expected"])
            found.append(({"id": "read-%d%s" % (x["n"], "" if wish else BESIDE), "source": "requested", "confirmed": True, **told}, x))
    found += [pair for x in [*reading["lines"], *reading["left"]] if x["at"] and (x["state"] == "ask" or x["fact"].get("when") == "you_choose")
              for pair in _left_open(text, brief, x, read)]
    out = []
    for row, line in found:
        if line is None:                                   # the row that says there is none
            out.append({**row, "read_by": MARK})
            continue
        his, sentence = line.get("his") in ("fixed", "meant"), line.get("his") and sentences.get(line["n"])
        a = brief.rfind(sentence) if sentence else line["at"][0]
        b = a + len(sentence) if sentence else line["at"][1]
        row = {**row, "source_id": HIS_ROW if his else MARK, "read_by": MARK, "evidence": brief[a:b], "source_span": {"start": a, "end": b}}
        if row["metric"] == "stated_setback_m" and street:
            row["street"] = street
        out.append(_as_measured(text, row, line, read))
    return [r for r in out if r["metric"] != BC.NONE_STATED] or out


def _left_open(text, brief, line, read):
    """[(row, line)] of a line he was asked about and did not answer: what was read of it, marked ``open``. The plan is
    compared with it, and a difference is asked about once; it never holds. Is a thing asked for or refused: whichever
    the plan does, one of the two rows asks. Words nothing was read of are told. None of words that are not his."""
    fact, why = line["fact"], line["why"]
    if line.get("unsaid"):
        return []
    ours = fact.get("when") == "you_choose"
    if "shape" in why or "G1" in why:
        fact = {"kind": "unclear", "quote": fact["quote"]}
    elif ours and "bound" in fact:                         # a choice he left to us keeps to the limit he gave
        fact = {k: v for k, v in fact.items() if k != "when"}
    elif ours or fact["kind"] == "unclear" and "when" not in fact:
        got, totals = _storeys_said(said(fact["quote"]).low)
        either = bool(totals) and bool(_EITHER.search(said(fact["quote"]).low))
        if either or len(totals) == 1 and not ours:        # «دور أو دورين» is two at the most; «أربعة أدوار» is a number all the same
            most, bound = int(max(totals)), {"bound": "max"} if either else {} if fact.get("about") == "storeys" else {"bound": "min"}
            fact = {"kind": "storeys", "total": most + (either and most + 1 in got), "quote": fact["quote"], **bound}      # «أربعة أدوار متكررة والأرضي مواقف» is four at the least
        elif ours:
            return []
    elif "G5" in why:                                      # «وبكل دور شقتان»: in the place his words name
        found = _places_in_doubt(text, fact, _levels_known(read))
        fact = {**fact, "scope": found[0]}
        if "above" in found:                               # he said neither of the two: his own word, and that many there at the least
            fact = {**{k: v for k, v in fact.items() if k not in ("scope", "scope_quote")}, "only": fact["scope_quote"]}
    both = [(fact, "")]
    if "G4" in why and "state" in KINDS[fact["kind"]].get("codes", ()):
        both.append((_turned(fact, "asked" if refused(fact) else "ruled_out"), OR_NOT))
    out = []
    for one, mark in both:
        x = {**line, "state": "read", "fact": one, "text": _line(text, one, [one])}
        out += [({**row, "id": row["id"] + mark, "open": True}, x) for row in rows(brief, {"lines": [x]})]
    return out


def _as_measured(text, row, line, read):
    """The row as the measures of today can hold it. One they would count wrongly (four bedrooms besides the masters,
    two bathrooms in every flat, a limit no measure knows) is told to him, with what the plan must show of it all the same
    (_sure); one they can only find, not count or place, says so (``unmeasured``)."""
    fact, metric, bound = line["fact"], row["metric"], row.get("bound")
    whole = row.get("scope") in (None, "building") and "level" not in row
    family, key = row.get("family"), row.get("key")
    if metric == "stated_room_count" and key and not family:
        row, metric = {**row, "metric": "stated_space_present"}, "stated_space_present"
    if metric == "stated_space_present":
        can = (key in BC._PRESENT or key in _MAJLIS) and bound != "max"
        more = [word for word, is_so in (("عدده", row["expected"] > 1), ("مكانه", not whole or "side" in row)) if is_so]
        row = {**row, "unmeasured": " و".join(more)} if more else row
    elif metric == "stated_room_count":
        can = (family in BC.FAMILIES or family in BC._WC_FAMILIES or bool(row.get("words"))) and bound != "max" and "scope" not in row \
            and not {"master", "wc", "except", "some"} & set(row)
    elif metric == "stated_room_size_m":
        row = {**row, "family": "majlis"} if key in _MAJLIS and not family else row       # a majlis of that size, whoever it is for
        family = row.get("family")
        can = (family in BC.FAMILIES or BC.named_room(row) is not None) and bound in (None, "min") and "scope" not in row and "wc" not in row
    elif metric == "stated_room_area_m2":
        can = bool(row.get("words")) and bound is None and "scope" not in row
    elif metric == "stated_units_per_level":
        can = row.get("scope") == "floor" and bound is None and not {"except", "some"} & set(row)
    elif metric == "stated_parking_count":
        can = whole and bound in (None, "min")
    elif metric == "stated_dock_count":
        can = whole and bound is None
        row = {**row, "unmeasured": "جهته"} if "side" in row else row
    elif metric == "stated_setback_m":
        can = bound in (None, "min")
    elif metric == "stated_clear_height_m":
        can = whole and bound in (None, "min")
    elif metric == BC.ABSENT_METRIC:                       # refused in the whole building, or in one storey of it
        can, key = row.get("scope") in (None, "building") and not {"side", "when", "master", "wc"} & set(row), key or family
        if key in BC._ABSENT_KIND:
            can, row = can and ("level" not in row or BC._ABSENT_KIND[key] != "storey"), {**row, "key": key}
        elif can and (key in BC.FAMILIES or key in BC._WC_FAMILIES):       # «بلا مطبخ»: none of them is counted
            n = "0" if key in BC._ASK_COUNTS else "بلا " + row["label"]
            row = {**row, "metric": "stated_room_count", "label": BC._PLURAL.get(key) or row["label"], "shown": n}
        else:
            can = False
    elif metric in ("stated_plot_m", "stated_pool_size_m", "level_count"):
        can = bound is None
    else:
        can = metric in (BC.LAND_AREA, BC.OTHER_AREA, BC.FEATURE_METRIC, BC.LEVEL_MAX_METRIC, "stated_capacity", "stated_entrance_side")
    if can:
        return {**row, **_sure(fact, row, read)} if metric in ("stated_capacity", "stated_units_per_level") or row.get("words") else row
    kept = {k: row[k] for k in ("id", "source", "source_id", "read_by", "confirmed", "evidence", "source_span", "open") if k in row}
    what = {**(_row(text, fact, read) or row), "part": True} if metric == TOLD and (narrowed(fact) or line.get("each")) else row
    about = {"about": {k: what[k] for k in ("metric", "key", "family", "words", "level", "scope", "side", "role", "master", "wc", "part") if k in what}} \
        if what["metric"] in BC._FOLLOWED or BC.thing_of(what) else {}      # a written edit of the same thing takes its place
    return {**kept, "metric": "stated_capacity", "expected": 1, "label": _cut(line["text"], 120), "shown": UNTOLD, "told": True, **about,
            **_sure(fact, what, read)}


def _sure(fact, row, read):
    """{"least": what a plan must show of a line that no measure holds in full} (acs_brief_check._lacking): the number in
    each storey or flat it names; of a part («الملحق», «شاليهات VIP»), or of a number that other lines add to, that much in
    the whole building at the least. {} when nothing is sure of it: for later, if possible, about, at the most."""
    metric, n, role = row["metric"], row["expected"], fact.get("role")
    if refused(fact):
        return _none_of(fact, row)
    if fact.get("when") or fact.get("bound") in ("max", "about") and "value" in fact and metric != "stated_capacity":
        return {}
    flats, least = metric == "stated_units_per_level", {"bound": "min"}
    if flats or metric == "stated_room_count" and row.get("family") in BC.FAMILIES:
        place = {k: row[k] for k in ("scope", "level", "except") if k in row}
        if row.get("part") or row.get("some") and not flats:      # one flat described alone need not be as «كل شقة»
            place = {}
        if row.get("master") is False:                     # «4 غرف نوم + ماستر»: five of them in all
            n += sum(f.get("value", 1) for f in read if f["kind"] == "rooms" and f.get("role") == "master_bedroom" and f.get("scope") == fact.get("scope"))
        want = {**{k: row[k] for k in ("metric", "family", "bound") if k in row}, "expected": n, **place,
                **(least if not place or {"master", "wc", "some"} & set(row) else {})}
    elif metric == "level_count":
        # «كل بيت دورين»: with no other word of the storeys, the building has those two and no more.
        over = any(f["kind"] == "storeys" and f.get("scope") != "flat" or str(f.get("scope")).startswith("storey:") and int(f["scope"][7:]) >= n for f in read)
        whole = fact.get("scope") == "flat" and "شق" not in said(fact.get("scope_quote") or "").low and not over
        want = {"metric": metric, "expected": n, **({} if whole else least)}
    elif metric in ("stated_parking_count", "stated_dock_count", "stated_clear_height_m"):
        want = {"metric": metric, "expected": n}
    elif metric == "stated_room_size_m":
        want = {k: row[k] for k in ("metric", "expected", "label", "shown", "sides", "family", "basis", "bound") if k in row}
    elif metric == "stated_room_count" and role in SPEC["homes"]["roles"]:
        want = {"metric": "stated_units_per_level", "expected": n, "words": [ROLES[role]["ar"]], **least}
    else:                                                  # «المصلى يكفي 250»: a plan with no prayer hall is not that
        spec = ROLES.get(role) or KINDS[fact["kind"]]
        key = spec.get("kin") or (_named_like(fact) if role == "other" else _key(spec.get("as") or {}))
        want = {"metric": "stated_space_present", "key": key, "expected": 1, "label": fact["name"] if role == "other" else spec["ar"]}
        if key not in BC._PRESENT and key not in _MAJLIS and key != "basement":
            return {}
    return {"least": want}


def _none_of(fact, row):
    """The same of a thing he refuses that no measure looks for: «كل شقة بدون مجلس», «بدون بلكونات». None of it in the
    place he names. {} where his words limit it otherwise, or where a plan has no word for it."""
    key, roles = row.get("key") or row.get("family"), SPEC["drawn_as"].get(fact.get("role"))
    if fact.get("when") or fact.get("only") or {"side", "master", "wc", "except", "some"} & set(row) or not (key in BC.FAMILIES or roles):
        return {}
    return {"least": {"metric": "stated_room_count", "expected": 0, **({"family": key} if key in BC.FAMILIES else {"roles": roles}),
                      **{k: row[k] for k in ("scope", "level") if k in row}}}


_ROOM_OF = re.compile(r"\s*و?(?:(?:غرفه|صاله|قاعه|مكان|ركن)\s+)?(?:ال|لل|ل)?")


def _named_like(fact):
    """What a plan is searched for instead of a thing no role names: «مصعد طعام صغير» is a lift, at the least."""
    low = said(fact["name"]).low if fact.get("role") == "other" else ""
    for key, (words, _) in BC._PRESENT.items():
        found = words and re.search(words, low)
        if found and _ROOM_OF.fullmatch(low, 0, found.start()):
            return key
    return None


_MAJLIS = ("majlis", *BC._MAJLIS_NAMED)
