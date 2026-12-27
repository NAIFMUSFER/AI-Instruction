# -*- coding: utf-8 -*-
"""The opposite of harm.py: ONE labelled fact is broken at a time, and the review is asked what it says.

    python3 mirror.py texts.jsonl ...  [--all]       prints the counts by kind of break, and examples (--all: every one)

How a fact is broken: the label alone is changed (a room fewer, a side 0.4 m shorter, a storey more, a pool he ruled
out drawn, the door on the opposite side ...) and build.py draws the whole building again from the changed labels, so
it is as sound as the first one. build.unmet then measures the new building against the TRUE labels: it is used only
when exactly the changed fact is not met; the others are counted as «not broken alone» or «nothing drawn to break».

What the review says of the broken building ABOUT THE BROKEN FACT, with his text, as harm.py asks it (the
description's check and the whole review of an unread version):
  STOPPED   a blocking finding about the fact that the right building does not get
  ADVISED   no such finding, but an advice about the fact that the right building does not get
  BLIND     a blocking finding on the same words that stops the RIGHT building too: it cannot tell them apart
  RULE      nothing about his words, but a rule of building stops it and not the right one, whatever he wrote
  SILENT    none of these
A finding or an advice that the broken building also gets under a neutral text is the building's, not the text's.
«About the fact»: the storey count for storeys, annex and basement; else a word of the finding is a word of his quote
or of the room's name. A new finding on his words that is not about the fact is printed under ASIDE, never counted.
"""
import collections
import copy
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build as B   # noqa: E402
import harm as H    # noqa: E402

OPP = {"N": "S", "S": "N", "E": "W", "W": "E"}
VERDICTS = ("STOPPED", "ADVISED", "BLIND", "RULE", "SILENT")


def breaks(rec):
    """[(index of the fact, the kind of the break, the fact changed)]."""
    out = []
    for i, f in enumerate(rec["facts"]):
        def add(what, **change):
            g = dict(copy.deepcopy(f), **change)
            out.append((i, what, {k: v for k, v in g.items() if v is not None or k not in change}))
        k, v = f["kind"], f.get("value")
        bound = f.get("bound") or ("min" if v is None and f.get("min") is not None else "max" if v is None and f.get("max") is not None else "exact")
        if k == "storeys":
            add("a storey more", value=v + 1)
            if v > 1:
                add("a storey fewer", value=v - 1)
        elif k in ("basement", "annex"):
            word = {"basement": "basement", "annex": "roof annex"}[k]
            if f["state"] == "asked":
                add("the %s he asked for is missing" % word, state="ruled_out", value=None)
            else:
                add("a %s he ruled out is drawn" % word, state="asked")
        elif k == "plot":
            if f.get("w") and f.get("d"):
                add("the land is 3 m wider", w=f["w"] + 3)
            elif f.get("area"):
                add("the land is a fifth smaller", area=round(f["area"] * 0.8, 1))
        elif k == "building":
            if f.get("w") and f.get("d"):
                add("the building is 0.4 m narrower", w=round(f["w"] - 0.4, 2))
            else:
                a = v or f.get("area") or f.get("min") or f.get("max")
                if a:
                    add("the building's ground is a fifth off", value=round(a * (0.8 if bound != "max" else 1.2), 1), bound="exact", area=None, min=None, max=None)
        elif k == "street":
            if f.get("side"):
                add("the street is on the opposite side", side=OPP.get(f["side"], f["side"]))
            if f.get("width"):
                add("the street is 5 m wider", width=f["width"] + 5)
        elif k == "entrance" and f.get("side"):
            add("the entrance is on the opposite side", side=OPP[f["side"]])
        elif k == "setback" and v:
            add("the setback is 1 m short", value=round(max(0, v - 1), 2))
        elif k in ("rooms", "flats"):
            word = "room" if k == "rooms" else "flat"
            n = v if v is not None else f.get("min") if bound == "min" else f.get("max")
            if n is None:
                continue
            if n >= 1 and bound != "max":
                add("a %s fewer" % word if n > 1 else "the only %s of its kind is missing" % word, value=n - 1, bound="exact", min=None, max=None)
            if bound != "min":
                add("a room he ruled out is drawn" if not n else "a %s more than the number he gave" % word if n > 1 or k == "flats" else "a second room of a kind he named once", value=n + 1, bound="exact", min=None, max=None)
        elif k == "parking" and (v or f.get("min")):
            add("a car stall fewer", value=(v or f["min"]) - 1, min=None)
        elif k == "docks":
            n = v if v is not None else f.get("min")
            if n:
                add("a dock fewer", value=n - 1, min=None)
                add("a dock more", value=n + 1, min=None)
            if f.get("side"):
                add("the docks are on the opposite side", side=OPP[f["side"]])
        elif k == "room_size" and f.get("w"):
            add("a room is 0.4 m short on one side", w=round(f["w"] - 0.4, 2))
        elif k == "room_area":
            if bound == "max":
                m = f.get("max") or v
                add("a room's area is a sixth off", value=round(m * 1.17, 1), bound="exact", min=None, max=None)
            elif v or f.get("min"):
                add("a room's area is a sixth off", value=round((v or f["min"]) * 0.83, 1), bound="exact", min=None, max=None)
        elif k == "height" and v:
            add("the %s height is 0.4 m less" % ("clear" if f.get("what") == "clear" else "storey"), value=round(v - 0.4, 2))
        elif k == "element":
            if f["state"] == "asked":
                add("a thing he asked for is missing", state="ruled_out", value=None)
            elif f["state"] == "ruled_out":
                add("a thing he ruled out is drawn", state="asked")
    return out


def same(f, g):
    return all(f.get(k) == g.get(k) for k in ("kind", "quote", "role", "scope", "side", "what", "flat", "storey"))


def broken(rec, i, changed):
    """(model, None) with exactly fact ``i`` not met, or (None, why it cannot be used)."""
    other = dict(rec, facts=[changed if j == i else f for j, f in enumerate(rec["facts"])])
    neutral = lambda m: len(H.whole(m, H.NEUTRAL[m["meta"]["type"]]))
    try:
        model, _ = B.build(other, good=neutral)
    except B.CannotBuild as exc:
        return None, "cannot be drawn: %s" % str(exc)[:160]
    except Exception as exc:
        return None, "the harness fails: %s: %s" % (type(exc).__name__, exc)
    f = rec["facts"][i]
    bad = [g for g, _ in B.unmet(model, rec)]
    if f["kind"] == "street" and changed.get("width") != f.get("width"):
        got = (model["site"].get("street_widths_m") or {}).get(f.get("side")) or model["site"].get("street_width_m")
        if got and abs(got - f["width"]) > 0.01:
            bad.append(f)
    if not any(same(f, g) for g in bad):
        return None, "nothing drawn to break"
    if any(not same(f, g) for g in bad):
        return None, "not broken alone"
    return B.plain(model), None


def row_id(f):
    return f["code"], f["metric"], re.sub(r"\s+", " ", str(f["said"] or "")), "" if f["metric"] else re.sub(r"[\d.]+", "#", f["message"])[:120]


def advice(model, text):
    """[{code, metric, said, message}] of every advice of the whole review and of the description's check."""
    import acs_brief_check as BC
    from acs_plan_bridge import existing_geometry_verifier
    from acs_plan_review import PlanWorkspace
    rows = H.rows_of(model, text)
    known = {r.get("id"): r for r in list(rows) + list(BC.rows_for(rows, text))}
    ws = PlanWorkspace(existing_geometry_verifier)
    revision = ws.propose(model, brief=text, requirements=rows, expected_head=None, note="harness")
    report = ws.review(revision.id)
    _, notes = BC.check(model, rows, text)
    return [H.say(i, known) for i in list(report.get("advisories") or []) + list(notes) if isinstance(i, dict)]


def said_of(model, text):
    return H.by_text(model, text) + H.whole(model, text)


FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", **{c: str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}})
TYPE_CODES = {"UNASKED_STOREY", "VILLA_NO_BATHROOM", "VILLA_UNIT_ELEMENTS", "VILLA_UNIT_INCOMPLETE", "VILLA_OWNER_UNIT_MISSING", "SITE_BOUNDARY_MISSING", "SITE_BOUNDARY_UNWANTED", "SITE_BOUNDARY_MISMATCH"}


def tokens(s):
    out = set()
    for w in re.findall(r"\w+", re.sub(r"[\u064b-\u0652]", "", str(s or "")).translate(FOLD)):
        w = re.sub(r"^[وبل]?(?:ال)?(?=\w{3})", "", w)
        if len(w) > 2:
            out.add(w)
    return out


def about(finding, fact):
    """Whether the finding speaks of the broken fact."""
    if fact["kind"] in ("storeys", "annex", "basement"):
        return finding["metric"] in ("level_count", "level_max") or finding["code"] == "UNASKED_STOREY" or bool(
            str(finding["metric"] or "").startswith("stated_space") and tokens(finding["said"]) & tokens(fact["quote"]))
    if not finding["metric"] and finding["code"] not in TYPE_CODES:
        return False
    name = B.ROOMS.get(fact.get("role"), ("", ""))[1] if fact.get("role") in B.ROOMS else ""
    mine = tokens(fact["quote"]) | tokens(name) | ({"حمام", "دوره", "مياه"} if fact.get("role") in ("bathroom", "wc") else set())
    # «مصعد» is a word of «مصعدين»
    return any(a == b or len(a) > 3 and b.startswith(a) or len(b) > 3 and a.startswith(b) for a in tokens(finding["said"] or finding["message"]) for b in mine)


def ask(model, rec, fact, right_stops, right_advice):
    """(verdict, the finding that gives it, a new finding on his words that is not about the fact)."""
    text, plain = rec["text"], H.NEUTRAL[model["meta"]["type"]]
    control = {H.key(f) for f in H.whole(model, plain)}
    codes = {f["code"] for f in advice(model, plain)}
    everything = said_of(model, text)
    stops = [f for f in everything if H.key(f) not in control]
    new = [f for f in stops if row_id(f) not in right_stops]
    aside = next((f for f in new if not about(f, fact)), None)
    hit = next((f for f in new if about(f, fact)), None)
    if hit:
        return "STOPPED", hit, aside
    hit = next((f for f in advice(model, text) if f["code"] not in codes and row_id(f) not in right_advice and about(f, fact)), None)
    if hit:
        return "ADVISED", hit, aside
    hit = next((f for f in stops if row_id(f) in right_stops and about(f, fact)), None)
    if hit:
        return "BLIND", hit, aside
    hit = next((f for f in everything if H.key(f) in control and row_id(f) not in right_stops), None)
    return ("RULE", hit, aside) if hit else ("SILENT", None, aside)


if __name__ == "__main__":
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    table, unused = collections.defaultdict(collections.Counter), collections.Counter()
    unused_by, lines, codes = collections.defaultdict(collections.Counter), collections.defaultdict(list), collections.defaultdict(collections.Counter)
    texts = 0
    for rec in B.read(names):
        try:
            right, _ = B.build(rec, good=lambda m: len(H.whole(m, H.NEUTRAL[m["meta"]["type"]])))
        except B.CannotBuild:
            continue
        texts += 1
        right = B.plain(right)
        right_stops = {row_id(f) for f in said_of(right, rec["text"])}
        right_advice = {row_id(f) for f in advice(right, rec["text"])}
        for i, what, changed in breaks(rec):
            model, why = broken(rec, i, changed)
            if model is None:
                unused[why.split(":")[0]] += 1
                unused_by[what][why.split(":")[0]] += 1
                if why.startswith("the harness fails"):
                    lines["the harness fails"].append("%s %s %s" % (rec["id"], what, why))
                continue
            fact = rec["facts"][i]
            verdict, f, aside = ask(model, rec, fact, right_stops, right_advice)
            table[what][verdict] += 1
            if f:
                codes[verdict][f["code"] + (" " + f["metric"] if f["metric"] else "")] += 1
            tell = lambda f: "%s: %s" % (f["code"], f["message"].replace("\n", " / ")[:220])
            head = "%s «%s»" % (rec["id"], fact["quote"].replace("\n", " / ")[:80])
            lines[(what, verdict)].append(head + (" -> " + tell(f) if f else ""))
            if aside:
                lines["ASIDE: a new finding on his words that is not about the broken fact"].append("%s (%s, %s) -> %s" % (head, what, verdict, tell(aside)))
    total = collections.Counter()
    for c in table.values():
        total.update(c)
    print("texts with a right building: %d   buildings with exactly one fact broken: %d" % (texts, sum(total.values())))
    print("  ".join("%s %d" % (v, total[v]) for v in VERDICTS))
    print("breaks not used: %s" % dict(unused))
    print("\n%-46s %7s %8s %8s %6s %5s %7s" % ("what is broken", "broken", *VERDICTS))
    for what, c in sorted(table.items(), key=lambda x: -sum(x[1].values())):
        print("%-46s %7d %8d %8d %6d %5d %7d%s" % (what, sum(c.values()), *[c[v] for v in VERDICTS], "   not used: %s" % dict(unused_by[what]) if unused_by[what] else ""))
    for what in unused_by:
        if what not in table:
            print("%-46s %7d   not used: %s" % (what, 0, dict(unused_by[what])))
    print("\nthe findings that decide:")
    for v in VERDICTS:
        if codes[v]:
            print("  %s: %s" % (v, dict(codes[v].most_common(12))))
    show = 10 ** 6 if "--all" in sys.argv else 2
    for k in lines:
        if isinstance(k, str):
            print("\n%s (%d)" % (k, len(lines[k])))
        else:
            print("\n%s: %s (%d)" % (k[0], k[1], len(lines[k])))
        for l in lines[k][:show]:
            print("   " + l)
