"""The labelled texts of the reading harness, and what a perfect answer to each would be.

A label (corpus/*.jsonl) says what a person asked for in a text. ``facts`` writes it in the shape the
prompt asks of a reply (acs_facts_read.SYSTEM), so that a reading and a label can be compared field by
field, and ``as_reply`` writes the whole perfect answer, which the dry runs are given in place of a
service's. Labels that hold another shape than the prompt's rules are corrected in corrections.py, one by
one, each with its reason. Nothing here is used by the product.

``python3 tests/reading/labels.py PATH…`` names every label that is not in that shape yet, without a word
of its text.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [p for p in (str(HERE.parents[1]), str(HERE)) if p not in sys.path]

import acs_facts as F
import acs_programs as P
from corrections import CORRECTIONS

CORPUS = tuple(HERE / "corpus" / (name + ".jsonl") for name in ("home", "flats", "work"))

# The label's finer name of a building -> the program ids that are a right reading of it. The first one
# whose own word stands in the text is the perfect answer (_type).
TYPES = {
    "villa": ("villa", "residential"), "duplex": ("villa", "residential"), "townhouse": ("villa", "residential"),
    "rest_house": ("istiraha",), "farm_house": ("istiraha", "villa", "residential"),
    "apartment_building": ("apartment", "residential"), "two_flat_floor": ("apartment", "residential"),
    "villa_flats": ("villa", "apartment", "residential"), "furnished_flats": ("apartment", "hotel", "residential"), "workers_housing": ("apartment", "residential"),
    "hotel": ("hotel",), "resort": ("resort", "istiraha"), "compound": ("residential", "villa"),
    "warehouse": ("warehouse", "logistics"), "cold_store": ("cold_store", "warehouse", "logistics"), "factory": ("factory", "industrial"),
    "workshop": ("factory", "industrial"), "car_workshop": ("auto_workshop", "factory"), "office": ("office", "commercial"),
    "shop": ("retail", "commercial"), "car_showroom": ("auto_showroom",), "mall": ("retail", "commercial"),
    "restaurant": ("restaurant",), "cafe": ("restaurant",), "school": ("school",), "nursery": ("school",),
    "mosque": ("mosque",), "clinic": ("clinic",), "event_hall": ("event_hall",), "petrol_station": ("commercial", "retail"),
}
_TRADE = {"shop", "office", "restaurant", "cafe", "showroom"}

# The label's finer name of a thing -> the prompt's own. What is in neither is «other» with his words.
ROLES = {
    "ensuite_bathroom": "bathroom", "master_bathroom": "bathroom", "maid_bathroom": "bathroom", "driver_bathroom": "bathroom",
    "accessible_bathroom": "bathroom", "mashab": "fire_pit", "worker_room": "workers_room", "indoor_parking": "parking",
    "outdoor_parking": "parking", "service_lift": "lift", "stairs": "stair", "central_stair": "stair", "internal_stair": "stair",
    "private_pool": "pool", "kids_pool": "pool", "one_bedroom_flat": "flat", "two_bedroom_flat": "flat", "guard_flat": "flat",
    "townhouse": "villa", "vip_chalet": "chalet", "single_room": "guest_room", "double_room": "guest_room", "open_kitchen": "kitchen",
    "football_pitch": "playground", "separate_entrances": "separate_entrance", "shared_majlis": "majlis", "grocery": "shop",
    "study_room": "study", "manager_office": "office", "canteen": "cafeteria", "ground_tank": "water_tank", "wash_bay": "car_wash",
    "outdoor_seating": "outdoor_sitting", "kids_area": "playground", "stall": "shop",
}
# Words that say a scope and that the code reads no scope in: they stand here as the label's scope_quote.
SCOPE_WORDS = {
    "floor": ("للدور", "الدور الواحد", "per floor"), "upper": ("متكرر", "المتكرر", "المتكررة"),
    "flat": ("كل وحدة", "كل وحده", "لكل وحدة", "كل واحد", "كل واحده", "كل واحدة", "لكل منهما", "كل قسم", "كل بيت", "الوحدة", "الوحده", "وحدة", "وحده", "per unit"),
    "storey:0": ("تحت", "ارضية", "ارضيه", "أسفل", "ground floor"), "storey:1": ("فوق", "علوي", "علوية", "علويه", "العلوي", "العلوية", "first floor"),
}
_SHAPE = ("kind", "quote", "d_quote", "scope", "scope_quote", "only", "part_of", "when", "bound", "name", "each", "role", "about", "w", "d", "area",
          "value", "what", "side", "width", "state", "total", "ground", "above")
_MARKS = ("or", "may", "again")                            # of the harness alone: never in a reply
_COUNTED = ("rooms", "flats", "parking", "docks", "basement", "annex", "element")
_STATED = tuple(name for name, kind in F.KINDS.items() if "state" in kind.get("codes", ()))


def load(path):
    """The rows of a file of labelled texts, their labels corrected. A file that is not of the corpus may
    have its own list beside it, NAME.corrections.json: [[id, place, value, reason], …]."""
    own = Path(path).with_suffix(".corrections.json")
    mine = json.loads(own.read_text(encoding="utf-8")) if own.exists() else None
    with open(path, encoding="utf-8") as lines:
        return [corrected(json.loads(line), mine) for line in lines if line.strip()]


@functools.lru_cache(maxsize=1)
def _corpus():
    out = {}
    for path in CORPUS:
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            out[row["id"]] = row["text"]
    return out


def corrected(row, own=None):
    """The row with its corrections: those of its file's ``own`` list, else those written for the texts of
    the corpus. There another text with the same id gets none."""
    mine = [c for c in (CORRECTIONS if own is None else own) if c[0] == row["id"]]
    if not mine or own is None and _corpus().get(row["id"]) != row["text"]:
        return row
    labels, others = [[dict(f)] for f in row["facts"]], [dict(x) for x in row["not_requests"]]
    more, types = [], row.get("type")
    for _, place, value, _ in mine:
        if place == "+":
            more.append(dict(value))
        elif place == "type":
            types = value
        elif isinstance(place, str):                       # "not 0": the first of not_requests
            others[int(place[4:])] = value and {**others[int(place[4:])], **value}
        elif isinstance(value, dict):
            labels[place] = [_over(labels[place][0], value)]
        else:
            labels[place] = [dict(f) for f in value or ()]
    return {**row, "type": types, "facts": [f for group in labels for f in group] + more, "not_requests": [x for x in others if x]}


def _over(fact, fields):
    return {k: v for k, v in {**fact, **fields}.items() if v is not None}


def types_of(row):
    """Every program id that is a right reading of the row's building."""
    names = row.get("type")
    names = (names,) if isinstance(names, str) else names or ()
    out = [pid for name in names for pid in TYPES.get(name, ())]
    if "apartment_building" in names and any(ROLES.get(f.get("role"), f.get("role")) in _TRADE and not F.refused(f) for f in row["facts"]):
        out.append("mixed_use")                            # flats over shops
    if "compound" in names and any(f["kind"] == "flats" for f in row["facts"]):
        out.append("apartment")
    return list(dict.fromkeys(out))


def home(row):
    """Is the building one people live in? There «غرف» are bedrooms (rule 10)."""
    return any(P.family(pid) in ("residential", "istiraha") for pid in types_of(row)[:1])


# ── a label in the reply's shape ─────────────────────────────────────────────
def facts(row):
    """The labels of a row as the facts a perfect reply holds, in the order of the labels. Three marks are
    the harness's: "or" (other right readings of the same words) and "may" (true, and may be left out), of
    corrections.py, and "again" (a thing named that another fact of the row counts or measures: rule 5)."""
    out = [f for label in row["facts"] for f in _split(_plain(row, label))]
    out += _counts_of_sizes(out)
    for fact in out:
        if _bare(fact) and any(_holds(row["text"], fact, other) for other in out if other is not fact):
            fact["again"] = True
    return out


def _plain(row, label):
    text = row["text"]
    fact = {k: v for k, v in label.items() if v is not None and k not in ("min", "max", "why", "count", "storey", "flat")}
    kind = fact["kind"]
    if kind == "unclear":
        return {"kind": kind, "quote": fact["quote"], "about": fact.get("about", "rooms")}
    for bound in ("min", "max"):
        if label.get(bound) is not None:
            fact.update({"area" if kind in ("plot", "building") else "value": label[bound], "bound": bound})
    if "storey" in label and label["storey"] is not None:
        fact["scope"] = "storey:%d" % label["storey"]
    if label.get("count") is not None:
        fact.update(each=True, count=label["count"])
    if kind == "storeys" and "value" in fact:
        fact.update(_storeys(fact.pop("value"), fact["quote"]))
    if fact.get("value") == 0 and kind in _STATED:
        del fact["value"]
        fact["state"] = "ruled_out"
    if "role" in fact and kind != "entrance":
        fact.update(_role(fact, home(row)))
    fact.update(_one_line(text, fact))
    if fact.get("scope") == "building" and "scope_quote" not in fact:
        del fact["scope"]
    if "scope" in fact and "scope_quote" not in fact:
        fact["scope_quote"] = scope_words(text, fact)
    if kind in _COUNTED and _unsaid(fact):
        fact.pop("value"), fact.pop("bound", None)         # named alone, or a plural: he wrote no number
    return {k: v for k, v in fact.items() if v is not None}


def _unsaid(fact):
    """Is its number the labeller's: «مسبح» as 1, «مخازن» as at least 2?"""
    value, low = fact.get("value"), F.said(fact["quote"]).low
    return (value == 1 or fact.get("bound") == "min" and value == 2) and not F.counts(low) and "g2" in _guards(fact)


def _guards(fact):
    """The guards of the fact by itself, its quote taken as the whole text."""
    alone = {k: v for k, v in fact.items() if k in _SHAPE and k not in ("scope", "scope_quote", "only")}
    return [w.lower() for w in F.guards(fact["quote"], alone)]


def _storeys(value, quote):
    """«أرضي + 3» is ground 1 and above 3, as he wrote it, «دورين» a total of 2, «أرضي» alone ground 1,
    «دورين فوق المحلات» above 2."""
    parts = [{"ground": 1, "above": value - 1}] if value > 1 else [{"ground": 1}]
    named = any("storey:0" in F.scopes_in(word) for word in quote.replace("+", " ").split())
    ways = parts + [{"total": value}] if named else [{"total": value}] + parts
    for way in ways + [{"above": value - 1}] * (value > 1):
        if not F.g2(quote, {"kind": "storeys", "quote": quote, **way}):
            return way
    return {"total": value}


def _role(fact, at_home):
    role = ROLES.get(fact["role"], fact["role"])
    if role == "room" and at_home:
        role = "bedroom"
    if role in F.ROLES:
        return {"role": role}
    low, name = F.said(fact["quote"]), []
    numbers = F.numbers(low.low)
    at = 0
    for word in low.low.split():                           # his own words for it: the first ones that are no number
        at = low.low.index(word, at)
        if any(a < at + len(word) and at < b for a, b, _ in numbers):
            if name:
                break
        elif len(" ".join(name + [word])) <= 40:
            x, y = low.span(at, at + len(word))
            name.append(fact["quote"][x:y])
        at += len(word)
    return {"role": "other", "name": fact.get("name") or " ".join(name).strip("،:.()")}


def _one_line(text, fact):
    """A quote joined over the lines of a list is cut to the one line that says the fact."""
    quote = fact["quote"]
    if "\n" not in quote.strip():
        return {}
    for line in quote.split("\n"):
        one = {**fact, "quote": line.strip(" -•*،.")}
        if one["quote"] and F.places(text, one["quote"]) and not _guards(one):
            return {"quote": one["quote"]}
    return {}


def _split(fact):
    """«3 غرف وصالتين» labelled as one number of 5 is two lines, each with the number he wrote."""
    low, value = F.said(fact["quote"]).low, fact.get("value")
    said = [(a, max(v)) for a, _, v in F.counts(low)] if fact["kind"] in _COUNTED and value else []
    if len(said) < 2 or value in [n for _, n in said] or sum(n for _, n in said) != value:
        return [fact]
    words = fact["quote"].split(" ")
    cuts = [i for i, w in enumerate(words) if i and w.startswith("و") and F.numbers(F.said(" ".join(words[i:])).low)
            and F.numbers(F.said(" ".join(words[:i])).low)]
    if len(cuts) != len(said) - 1:
        return [fact]
    parts = [" ".join(words[a:b]) for a, b in zip([0] + cuts, cuts + [len(words)])]
    return [{**fact, "quote": q, "value": int(n) if n == int(n) else n} for q, (_, n) in zip(parts, said)]


def _counts_of_sizes(known):
    """«3 غرف 4 × 5» says a count too: it belongs to a rooms line, unless a label holds it already."""
    out = []
    for fact in known:
        count = fact.pop("count", None)
        if count is None or any(f["kind"] in ("rooms", "flats") and f.get("role", "flat") == fact["role"] and f.get("scope") == fact.get("scope")
                                and f.get("only") == fact.get("only") for f in known + out):
            continue
        one = {k: fact[k] for k in ("quote", "scope", "scope_quote", "only", "part_of", "role", "name") if k in fact}
        if any(count in values for _, _, values in F.counts(F.said(fact["quote"]).low)):
            out.append({"kind": "rooms", "value": count, **one})
    return out


def _bare(fact):
    return fact["kind"] in ("rooms", "element") and not any(k in fact for k in ("value", "state", "side", "when", "bound", "may"))


def _holds(text, bare, fact):
    """Does ``fact`` count or measure, in the same words, the thing that ``bare`` only names?"""
    numbers = fact["kind"] in ("room_size", "room_area", "capacity", "height") or fact["kind"] in ("rooms", "element") and "value" in fact
    return numbers and not fact.get("part_of") and not fact.get("may") and fact.get("role") == bare["role"] and fact.get("name") == bare.get("name") \
        and all(fact.get(k) == bare.get(k) for k in ("scope", "only")) and F._touches(F.places(text, bare["quote"])[0], F.places(text, fact["quote"]))


def scope_words(text, fact):
    """The words nearest to the quote that say the fact's scope: the fewest that the code reads it in, or
    those of SCOPE_WORDS."""
    scope, him = fact["scope"], F.said(text)
    wanted, more = {"upper": "floor"}.get(scope, scope), {" ".join(F.said(w).low.split()) for w in SCOPE_WORDS.get(scope, ())}
    held = F.places(text, fact["quote"]) or ((0, 0),)
    words, at = [], 0
    for word in him.low.split():
        at = him.low.index(word, at)
        words.append((at, at + len(word)))
        at += len(word)
    best = None
    for i, (a, _) in enumerate(words):
        for size in (1, 2, 3, 4):
            if i + size > len(words):
                break
            b = words[i + size - 1][1]
            said = him.low[a:b].strip("،.:()؛-؟!")
            if "\n" in said:
                break
            if wanted not in F.scopes_in(said) and said not in more and not (said[:1] in "ولب" and said[1:] in more):
                continue
            far = min((x - b if b <= x else a - y + 40 if a >= y else 0) for x, y in held)
            if best is None or (far, size) < best[0]:
                best = ((far, size), a, b)
            break
    if best is None:
        return None
    x, y = him.span(best[1], best[2])
    return text[x:y].strip("،.:()؛-؟! ")


# ── the perfect answer ───────────────────────────────────────────────────────
def _type(row):
    """(program id, his words): the first of its right types whose own word stands in the text, else none.
    Only the program's strong words: its weak ones («حمام»، «مجلس») name rooms."""
    for pid in types_of(row):
        for word in sorted(P.program(pid)["strong"], key=len, reverse=True):
            for a, b in F.places(row["text"], word):
                x, y = F.said(row["text"]).span(a, b)
                return pid, row["text"][x:y]
    return None, ""


def as_reply(row):
    """What a service that reads the text without a fault would answer."""
    pid, words = _type(row)
    known = [{k: v for k, v in f.items() if k in _SHAPE} for f in facts(row) if not f.get("may") and not f.get("again")]
    return {"schema": F.SPEC["schema"], "building_type": pid, "type_quote": words, "facts": known,
            "not_asked": [{"quote": x["quote"], "why": x["why"] if x.get("why") in F.SPEC["why"] else "other"} for x in row["not_requests"]]}


# ── the check of the labels themselves ───────────────────────────────────────
def problems(row):
    """What keeps a label from being a perfect answer: [(its place among facts(row), why)], no word of his."""
    out = []
    if not types_of(row):
        out.append(("type", "no program id"))
    for n, fact in enumerate(facts(row)):
        for place, one in enumerate(_readings(fact)):
            one = {k: v for k, v in one.items() if k in _SHAPE and not (k == "only" and v is True)}
            if place:                                      # another right reading names no words for its scope or its name
                one = {**({"scope_quote": one["quote"]} if "scope" in one else {}), **({"name": one["quote"][:1]} if one.get("role") == "other" else {}), **one}
            read = F.parse(json.dumps({"facts": [one]}))["facts"][0]
            why = read.get("why") or (["G1"] if F.g1(row["text"], {k: v for k, v in read.items() if not place or k != "name"}) else [])
            if why:
                out.append((n, " ".join(why)))
    return out


def _readings(fact):
    """The fact and each of its other right readings, as single facts."""
    base = {k: v for k, v in fact.items() if k not in _MARKS}
    return [base] + [_over(base, fields) for way in fact.get("or", ()) for fields in (way if isinstance(way, list) else [way])]


if __name__ == "__main__":
    for path in sys.argv[1:] or CORPUS:
        for row in load(path):
            for place, why in problems(row):
                print(row["id"], place, why)
