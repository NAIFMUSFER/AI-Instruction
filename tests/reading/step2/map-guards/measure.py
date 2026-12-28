"""The six guards on the 330 invented texts, their labels as the AI's perfect answer: false alarms with their causes,
and planted faults. Prints the tables; writes nothing.   ./run.sh <this file> > table.txt"""
import collections
import json
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import causes as C                                              # noqa: E402
import gaps                                                     # noqa: E402
import guards as G                                              # noqa: E402

TEXTS = [json.loads(line) for name in ("home", "flats", "work")
         for line in open(HERE.parents[1] / "texts" / f"{name}.jsonl", encoding="utf-8")]
show = lambda s: "«" + s.replace("\n", " ⏎ ") + "»"
short = lambda f: " ".join(f"{k}={v}" for k, v in f.items() if k not in ("quote",))


def false_alarms(title, contract=False):
    """Every guard on the true answer. contract: the label's storeys as the contract gives them (ground, above)."""
    n, lines, texts = 0, collections.defaultdict(list), collections.defaultdict(set)
    for r in TEXTS:
        for i, f in enumerate(r["facts"]):
            n += 1
            if contract and f["kind"] == "storeys":
                f = in_parts(f)
            for g in G.line_guards(r["text"], f):
                lines[g].append((r["id"], str(i), f))
                texts[g].add(r["id"])
    named = {"G3": [(r["id"], a, b, r) for r in TEXTS for a, b in G.g3(r["text"], r["facts"])],
             "G4": [(r["id"], a, b, r) for r in TEXTS for a, b in G.g4(r["text"], r["facts"])]}
    print(f"\n## {title}: {n} true lines in {len(TEXTS)} texts")
    print(f"{'guard':32}{'true lines made a question':>28}{'share':>9}{'texts':>7}")
    for g, what in (("G1", "quote stands"), ("G2", "number in quote"), ("G4", "refusal in quote"), ("G5", "whole beside «كل»"),
                    ("G6", "one list line")):
        print(f"{g + ' ' + what:32}{len(lines[g]):>28}{len(lines[g]) / n:>9.2%}{len(texts[g]):>7}")
    any_ = {(a, b) for g in lines for a, b, _ in lines[g]}
    print(f"{'any':32}{len(any_):>28}{len(any_) / n:>9.2%}{len({a for a, _ in any_}):>7}")
    print(f"{'G3 numbers named to him':32}{len(named['G3']):>28}{'':>9}{len({x[0] for x in named['G3']}):>7}")
    print(f"{'G4 refusals named to him':32}{len(named['G4']):>28}{'':>9}{len({x[0] for x in named['G4']}):>7}")
    return lines, named


def n_true():
    return sum(f["kind"] != "unclear" for r in TEXTS for f in r["facts"])


def in_parts(f):
    """«أرضي + 3» as the contract gives it: ground 1 where a ground floor is said, above = the number copied."""
    if not G.g2(f):
        return f
    low = G.said(f["quote"]).low
    ground = bool(re.search(r"(?<!\w)[وب]?(?:ال)?ارض[يى](?!\w)", low))
    if f["value"] == 1:
        return {**{k: v for k, v in f.items() if k != "value"}, **({"ground": 1} if G.GROUND.search(low) else {})}
    return {**{k: v for k, v in f.items() if k != "value"}, "above": f["value"] - 1, **({"ground": 1} if ground and G.GROUND.search(low) else {})}


def explain(lines, named):
    """Each alarm with its cause."""
    out = collections.defaultdict(list)
    closers = {}
    for name, kw in (("gap: number word with no value (11-19, hundreds, thousands, «ثنتين»)", dict(halves_=False, dual_=False)),
                     ("gap: «ونص» after the unit, «مترين»", dict(words_=False, dual_=False)),
                     ("gap: a dual with no owner («مصعدين»)", dict(words_=False, halves_=False))):
        undo = gaps.fill(G, **kw)
        for rid, i, f in lines["G2"]:
            if not G.g2(f):
                closers.setdefault((rid, i), name)
        undo()
    for rid, i, f in lines["G2"]:
        cause = C.G2.get((rid, i)) or closers.get((rid, i))
        assert cause, ("G2 with no cause", rid, i, f)
        out["G2", cause].append(f"{rid} {short(f)} {show(f['quote'])}")
    for rid, i, f in lines["G1"]:
        out["G1", C.G1[rid]].append(f"{rid} {show(f['quote'])}")
    for rid, i, f in lines["G6"]:
        out["G6", C.G6].append(f"{rid} {short(f)} {show(f['quote'])}")
    for rid, i, f in lines["G4"]:
        out["G4 line", C.G4L[rid]].append(f"{rid} {short(f)} {show(f['quote'])}")
    for rid, i, f in lines["G5"]:
        out["G5", C.G5[rid]].append(f"{rid} {short(f)} {show(f['quote'])}")
    for rid, a, b, r in named["G3"]:
        him = G.said(r["text"])
        nr = any(p < b and a < q for x in r["not_requests"] for p, q in G.places(r["text"], x["quote"]))
        cause = C.NOT_ASKED if nr else C.G3[rid, him.words(a, b)]
        out["G3 named", cause].append(f"{rid} {show(him.text[him.where[max(0, a - 20)]:him.where[min(len(him.low) - 1, b + 15)]])}")
    for rid, a, b, r in named["G4"]:
        him = G.said(r["text"])
        out["G4 named", C.G4[rid]].append(f"{rid} {show(him.text[him.where[max(0, a - 12)]:him.where[min(len(him.low) - 1, b + 28)]])}")
    print("\n## Every alarm on the true answer, by cause")
    for (g, cause), cases in sorted(out.items(), key=lambda x: (x[0][0], -len(x[1]))):
        print(f"\n{g} | {len(cases)} | {cause}")
        for c in cases:
            print("    " + c)


# ── planted faults ──────────────────────────────────────────────────────────
FIELDS = ("value", "min", "max", "w", "d", "area", "width", "count")


def faults():
    """(fault, text, the answer with one fault in it, the faulty line or None, the true line it came from)"""
    rnd = random.Random(20261228)
    quotes = collections.defaultdict(list)
    for r in TEXTS:
        for f in r["facts"]:
            quotes[f["kind"]].append(f["quote"])
    for r in TEXTS:
        text, facts, him = r["text"], r["facts"], G.said(r["text"])
        said_here = sorted({v for _, _, got in G.numbers(him.low) for v in got if v != 1})
        for i, f in enumerate(facts):
            if f["kind"] == "unclear" or G.line_guards(text, f):
                continue                                        # its true line is a question already
            put = lambda new: (text, facts[:i] + ([new] if new else []) + facts[i + 1:], new, f)
            other = next(q for q in rnd.sample(quotes[f["kind"]], 60 if len(quotes[f["kind"]]) > 60 else len(quotes[f["kind"]]))
                         if not G.places(text, q)) if len(quotes[f["kind"]]) > 1 else None
            if other:
                yield ("1a invented quote (another text's)", *put({**f, "quote": other}))
            words = f["quote"].split()
            if len(words) > 2 and not G.places(text, " ".join(words[:1] + words[2:])):
                yield ("1b his quote with a word left out", *put({**f, "quote": " ".join(words[:1] + words[2:])}))
            for k in FIELDS:
                if type(f.get(k)) in (int, float) and f[k]:
                    yield ("2a changed number (+1)", *put({**f, k: f[k] + 1}))
                    if f[k] > 1:
                        yield ("2b changed number (−1)", *put({**f, k: f[k] - 1}))
                    far = [v for v in said_here if v != f[k] and v not in [f.get(x) for x in FIELDS]]
                    if far:
                        v = rnd.choice(far)
                        yield ("2c another number of his", *put({**f, k: int(v) if v == int(v) else v}))
            if G.needed(f) and G.numbers(G.said(f["quote"]).low) and not G.refused(f):
                yield ("3a left-out fact with a number said", *put(None))
            elif not G.refused(f) and not G.refusals(G.said(f["quote"]).low):
                yield ("3b left-out fact with no number said", *put(None))
            if G.refused(f):
                yield ("4a left-out refusal", *put(None))
                if f.get("state"):
                    yield ("4b refusal returned as asked", *put({**f, "state": "asked"}))
            elif f.get("state") == "asked":
                yield ("4c asked returned as ruled out", *put({**f, "state": "ruled_out"}))
            if f["kind"] in ("rooms", "flats", "parking", "element") and G.needed(f):
                scope = f.get("scope") or "building"
                if scope in ("flat", "floor"):
                    yield ("5a lost scope: each flat or floor -> building", *put({**f, "scope": "building"}))
                elif scope.startswith("storey:"):
                    yield ("5b lost scope: a named storey -> building", *put({**f, "scope": "building"}))
                elif scope == "building":
                    yield ("5c widened scope: building -> each flat", *put({**f, "scope": "flat"}))
                    yield ("5d widened scope: building -> each floor", *put({**f, "scope": "floor"}))
        lines = sorted(((p[0][0], p[0][1], f) for f in facts if f["kind"] != "unclear" and (p := G.places(text, f["quote"]))
                        and "\n" not in him.low[p[0][0]:p[0][1]]), key=lambda x: x[:2])
        for (a, b, f), (x, y, g) in zip(lines, lines[1:]):
            if x >= b and him.low[b:x].count("\n") == 1:         # neighbours on two lines of his
                rest = [h for h in facts if h is not f]
                whole = him.text[him.where[a]:him.where[y - 1] + 1]
                new = {**f, "quote": whole}
                yield ("6a quote joined across two list lines", text, rest + [new], new, f)
                new = {**f, "quote": whole.replace("\n", " ")}
                yield ("6b the same, the line break made a blank", text, rest + [new], new, f)
        for x in r["not_requests"]:
            got = G.numbers(G.said(x["quote"]).low)
            if got and G.places(text, x["quote"]):
                v = got[0][2][0]
                new = {"kind": "rooms", "role": "bedroom", "scope": "building", "value": int(v) if v == int(v) else v, "quote": x["quote"]}
                yield ("7 taken from not_requests", text, facts + [new], new, None)


def catches():
    table = collections.defaultdict(collections.Counter)
    missed = collections.defaultdict(list)
    base = {}
    for fault, text, answer, new, true in faults():
        row = table[fault]
        row["planted"] += 1
        hits = set(G.line_guards(text, new)) if new else set()
        if text not in base:
            facts = next(r["facts"] for r in TEXTS if r["text"] == text)
            base[text] = (set(G.g3(text, facts)), set(G.g4(text, facts)))
        if set(G.g3(text, answer)) - base[text][0]:
            hits.add("G3")
        if set(G.g4(text, answer)) - base[text][1]:
            hits.add("G4")
        for g in hits:
            row[g] += 1
        row["any"] += bool(hits)
        if new and G.g5_wide(text, new) and not (true and G.g5_wide(text, true)):
            row["wide"] += 1
        if not hits:
            missed[fault].append(f"{short(new or true)} {show((new or true)['quote'])}")
    return table, missed


def print_table(table, title):
    print(f"\n## {title}")
    print(f"{'planted fault':52}{'n':>6}" + "".join(f"{g:>7}" for g in ("G1", "G2", "G3", "G4", "G5", "G6")) + f"{'any':>7}{'share':>8}{'(wide)':>8}")
    for fault in sorted(table):
        t = table[fault]
        print(f"{fault:52}{t['planted']:>6}" + "".join(f"{t[g]:>7}" for g in ("G1", "G2", "G3", "G4", "G5", "G6"))
              + f"{t['any']:>7}{t['any'] / t['planted']:>8.1%}{t['wide']:>8}")
    print("A fault is planted only on a line that passes all guards when true. G3 and G4 count what they NAME anew.\n"
          "(wide) = g5_wide, not in the design: a per-flat, per-floor or named-storey line whose place has no such word.")


if __name__ == "__main__":
    lines, named = false_alarms("A. The prototype on the product's own tables")
    table, missed = catches()
    print_table(table, "A. Planted faults, the product's own tables")
    undo = gaps.fill(G)
    left, _ = false_alarms("B. If the three gaps were closed (gaps.py) and storeys came as parts", contract=True)
    why = collections.Counter(C.G2.get((rid, i), "?") for rid, i, _ in left["G2"])
    print("G2 is left with: " + "; ".join(f"{n} {w}" for w, n in why.most_common()))
    print_table(catches()[0], "B. Planted faults, the three gaps closed")
    undo()
    print("\n## G5: what a wider scope table buys and costs (a number said of a flat or a floor, given to the whole building)")
    lost = [(r["text"], {**f, "scope": "building"}) for r in TEXTS for f in r["facts"]
            if f["kind"] in ("rooms", "flats", "parking", "element") and f.get("scope") in ("flat", "floor") and G.needed(f)]
    for name, on in (("BC._PER_FLAT, _FLAT_FLOOR, _EACH_ROOM (the product)", False), ("and «كل» + any noun, «الواحد», «الشقة», «شقة ١» (gaps.each)", True)):
        undo = gaps.fill(G, each_=on)
        false = sum(G.g5(r["text"], f) for r in TEXTS for f in r["facts"] if f["kind"] != "unclear")
        print(f"{name:62} caught {sum(G.g5(t, f) for t, f in lost):>4} of {len(lost)}   true lines asked about {false:>3} of {n_true()}")
        undo()
    wide = sum(G.g5_wide(r["text"], f) for r in TEXTS for f in r["facts"])
    scoped = sum(f["kind"] in G.SCOPED and f.get("scope") not in (None, "building", "basement", "annex") for r in TEXTS for f in r["facts"])
    print(f"\ng5_wide on the true answer: {wide} of {scoped} true scoped lines would become a question: unusable without scope_quote")
    bare = collections.Counter()
    for r in TEXTS:
        low = G.said(r["text"]).low
        for f in r["facts"]:
            if f["kind"] in G.SCOPED and f.get("scope") in ("flat", "floor"):
                bare[f["scope"], any(m[2] == f["scope"] for m in G._marks(low, 0, len(low)))] += 1
    print("The product's scope words stand somewhere in his text for " + ", ".join(
        f"{bare[s, True]} of {bare[s, True] + bare[s, False]} true «{s}» lines" for s in ("flat", "floor")))
    explain(lines, named)
    left_out = collections.Counter()
    for fault, text, answer, new, f in faults():
        if fault.startswith("3a") and not set(G.g3(text, answer)) - set(G.g3(text, answer + [f])):
            low, q = G.said(text).low, G.said(f["quote"]).low
            others = G.held(text, answer)
            ones = all(v == (1.0,) and q[a:b].isalpha() for a, b, v in G.numbers(q))
            same = any(x < b and a < y for a, b in G.places(text, f["quote"]) for x, y in others)
            left_out["only the word «واحد/وحده»" if ones else "its words stand in another line's quote" if same else "other"] += 1
    print("\n3a, a numbered fact left out and not named: " + "; ".join(f"{n} {w}" for w, n in left_out.most_common()))
    print("\n## What got past every guard (first 12 of each fault, A)")
    for fault in sorted(missed):
        if table[fault]["any"] / table[fault]["planted"] > 0.02:
            print(f"\n{fault} | {len(missed[fault])}")
            for m in missed[fault][:12]:
                print("    " + m)
