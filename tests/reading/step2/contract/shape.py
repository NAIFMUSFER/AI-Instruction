"""The labels of the 330 texts brought to the contract's reply shape (what a perfect answer would be), and the
guards of map-guards run on them. Measures, writes nothing.  ../map-guards/run.sh <this file>"""
import collections, json, pathlib, re, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "map-guards"))
import acs_brief_check as BC
import guards as G, gaps
gaps.fill(G, each_=False)
TEXTS = [json.loads(l) for n in ("home", "flats", "work") for l in open(HERE.parents[1] / "texts" / f"{n}.jsonl", encoding="utf-8")]
MORE_NO = [re.compile(p) for p in (r"(?<!\w)و?دون(?!\w)", r"(?<!\w)و?(?:ال)?استغناء عن(?!\w)", r"(?<!\w)و?مرفوضه?(?!\w)", r"(?<!\w)و?بدل ما(?!\w)")]
_ref = G.refusals.__wrapped__
def refusals(low):
    out = list(_ref(low))
    for p in MORE_NO:
        out += [m.span() for m in p.finditer(low) if not any(a < m.end() and m.start() < b for a, b in out)]
    return tuple(sorted(out))
G.refusals = refusals
GROUND = re.compile(r"(?<!\w)[وب]?(?:ال)?ارض[يى](?!\w)")

def scope_words(rec, f):
    """The words that give the scope of a label, as a quote; None when code cannot find them."""
    s = f.get("scope")
    if s in (None, "building"): return ""
    him = G.said(rec["text"]); low = him.low
    for a, b in G.places(rec["text"], f["quote"]):
        x, y = BC._sentence_of(low, a)
        spans = []
        if s in ("flat", "floor"):
            spans = [m for m in G._marks(low, x, max(y, b)) if m[2] == s]
            head = G._headed(low, a)
            spans += [m for m in G._marks(low, *head)] if head else []
            for p in gaps.each: spans += [(m.start(), m.end()) for m in p.finditer(low, x, max(y, b))]
        elif s.startswith("storey:"):
            for m in re.finditer(r"(?<!\w)[وبلف]{0,2}(?:ال)?(?:(?:دور|طابق)\s+(?:ال)?)?(ارضي|" + BC._ORDINALS + r")(?!\w)", low):
                if G._order(m.group(1)) == int(s[7:]): spans.append(m.span())
        else:
            p = r"(?<!\w)\w{0,3}(?:قبو|بدروم|سرداب|اقبيه)(?!\w)" if s == "basement" else r"(?<!\w)\w{0,3}(?:ملحق|سطح|روف|ملاحق)(?!\w)"
            spans += [m.span() for m in re.finditer(p, low)]
        if spans:
            c = min(spans, key=lambda m: abs(m[0] - a)); return him.words(c[0], c[1])
    return None

def fact(rec, f):
    """One label in the reply's shape."""
    out = {k: v for k, v in f.items() if k not in ("min", "max")}
    if f.get("value") is None and f["kind"] in ("rooms", "flats", "parking", "room_area", "room_size", "building", "plot", "height", "docks"):
        for k in ("min", "max"):
            if f.get(k) is not None: out.update({("area" if f["kind"] in ("plot", "building") else "value"): f[k], "bound": k})
    if f["kind"] == "unclear": return out
    him = G.said(f["quote"]); low = him.low
    if f["kind"] == "storeys":
        v = out.pop("value", None); ground = bool(GROUND.search(low))
        said = {n for _, _, got in G.counts(low) for n in got}
        if v is not None:
            if ground and v > 1: out.update(ground=1, above=v - 1)
            elif ground: out.update(ground=1)
            elif float(v) in said or v in BC._levels_said(low) or any(n == v for _, _, n in BC._found_levels(low, low)): out["total"] = v
            elif float(v - 1) in said: out["above"] = v - 1
            else: out["total"] = v
        return out
    if out.get("bound") == "min" and out.get("value") == 2 and f.get("min") == 2 and G.g2(dict(out)):
        out.pop("value"); out.pop("bound")
    sq = scope_words(rec, f)
    if sq != "": out["scope_quote"] = sq
    return out

G.COUNTS = {**G.COUNTS, "storeys": ("total", "above")}
def g2(f):
    if f["kind"] != "storeys": return G.g2(f)
    low = G.said(f["quote"]).low
    got = {n for _, _, x in G.counts(low) for n in x} | {float(n) for _, _, n in BC._found_levels(low, low)}
    lv = {float(n) for n in BC._levels_said(low)}
    if f.get("ground") and not GROUND.search(low): return True
    if f.get("above"): return float(f["above"]) not in got and float(f["above"] + 1) not in lv
    if f.get("total"): return float(f["total"]) not in got | lv and not (f["total"] == 1 and re.search(r"(?<!\w)\w{0,2}(?:دور|طابق)", low))
    return False

if __name__ == "__main__":
    n, by, cases, nos = 0, collections.Counter(), [], collections.Counter(); asked = set()
    for r in TEXTS:
        fs = [fact(r, f) for f in r["facts"]]
        dup = collections.defaultdict(set)
        for i, (f, lab) in enumerate(zip(fs, r["facts"])):
            n += 1
            if f["kind"] == "unclear":
                if G.g1(r["text"], f): by["G1"] += 1
                continue
            hits = [g for g, h in (("G1", G.g1(r["text"], f)), ("G2", g2(f)), ("G4", G.g4_line(f)), ("G5", G.g5(r["text"], f)), ("G6", G.g6(r["text"], f))) if h]
            if "scope_quote" in f:
                nos["scoped"] += 1
                if f["scope_quote"] is None: nos["no scope words found by this script: " + str(f["scope"]).split(":")[0]] += 1
            for g in hits: by[g] += 1
            if hits: asked.add((r["id"], i)); cases.append((r["id"], hits, {k: v for k, v in f.items() if k != "quote"}, f["quote"]))
            if f["kind"] == "storeys":
                dup["s"].add(f.get("total") or (f.get("ground") or 0) + (f.get("above") or 0))
        if len(dup["s"]) > 1: nos["texts with two different storeys lines"] += 1; print("two storeys", r["id"], dup["s"])
    print(n, dict(by), "asked", len(asked), "%.2f%%" % (100 * len(asked) / n)); print(dict(nos))
    for c in cases: print(c[0], c[1], c[2], "«" + c[3].replace("\n", " / ")[:90] + "»")
