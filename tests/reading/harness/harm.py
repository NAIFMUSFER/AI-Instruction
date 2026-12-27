# -*- coding: utf-8 -*-
"""What stops a man today whose building is RIGHT. Nothing here is written by hand about a result:

    python3 harm.py texts.jsonl ...  [--own]      prints the counts and every stop: text id, his words, the message

For each text and the building build.py draws from its labels (it meets every labelled fact):
 1 BEFORE THE START  acs_designer_workspace.held_rows with the page sending nothing («requirements» empty) and
   as_written absent: any acs_plan_review.PlanError is a refusal of the start.
 2 THE DESCRIPTION'S CHECK  the blocking list of acs_brief_check.check(model, rows, brief), its rows read from
   the text alone (acs_agent_designer.requirements_for with nothing stated by the page).
 3 THE WHOLE REVIEW  PlanWorkspace.review + acs_workspace_service.blocking_issues, as the review page and the
   approval use it, of a version that no reading by the AI has judged (no meta.acs_brief_judgement: «unread»).
   The SAME building is reviewed a second time under a neutral description that names its type alone. A finding
   of both is the building's or a rule's of the harness (told apart, counted under «also without his text»);
   one that comes only with his text is laid to the reading of the text.
"""
import collections
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build as B   # noqa: E402
import causes as K  # noqa: E402

NEUTRAL = {"villa": "فيلا", "istiraha": "استراحة", "apartment": "عمارة سكنية", "residential": "مجمع سكني", "hotel": "فندق", "resort": "منتجع", "warehouse": "مستودع",
           "cold_store": "مستودع تبريد", "factory": "مصنع", "auto_workshop": "ورشة سيارات", "office": "مبنى مكاتب", "retail": "محلات تجارية", "restaurant": "مطعم",
           "school": "مدرسة", "mosque": "مسجد", "clinic": "عيادة", "event_hall": "قاعة أفراح", "commercial": "مبنى تجاري"}


def before_start(text):
    """(code, message) of a refusal before the start, or None."""
    import acs_designer_workspace as DW
    from acs_plan_review import PlanError
    try:
        DW.held_rows({"action": "design_rows", "brief": text})
        return None
    except PlanError as exc:
        return getattr(exc, "code", None) or str(exc.args[0]), getattr(exc, "message", None) or str(exc)


def rows_of(model, text):
    import acs_agent_designer as AD
    return AD.requirements_for(model, (), text)


def by_text(model, text):
    """The blocking findings of acs_brief_check.check: [{message, evidence, metric, id}]."""
    import acs_brief_check as BC
    rows = BC.rows_for(rows_of(model, text), text)
    known = {r.get("id"): r for r in rows}
    blocking, _ = BC.check(model, rows_of(model, text), text)
    return [say(i, known) for i in blocking]


def say(issue, known):
    row = known.get(issue.get("requirement_id")) or {}
    return {"code": issue.get("code"), "message": issue.get("message") or "", "metric": row.get("metric"), "said": row.get("evidence") or issue.get("evidence") or "",
            "id": issue.get("requirement_id"), "row": row}


def whole(model, text):
    """The blocking findings of the whole review of an unread version."""
    import acs_brief_check as BC
    import acs_workspace_service as SERVICE
    from acs_plan_bridge import existing_geometry_verifier
    from acs_plan_review import PlanWorkspace
    ws = PlanWorkspace(existing_geometry_verifier)
    rows = rows_of(model, text)
    revision = ws.propose(model, brief=text, requirements=rows, expected_head=None, note="harness")
    report = ws.review(revision.id)
    known = {r.get("id"): r for r in list(rows) + list(BC.rows_for(rows, text))}
    return [say(i, known) for i in SERVICE.blocking_issues(revision.model, report)]


def key(finding):
    """A finding without the numbers and names that the two reviews may word otherwise."""
    return finding["code"], re.sub(r"\s+", " ", finding["message"])[:160]


def stops(r):
    """Every stop of one text that his words cause, each once: [(stage, finding, cause)]."""
    out = []
    if r["start"]:
        f = {"code": r["start"][0], "metric": None, "said": "", "message": r["start"][1]}
        out.append(("START", f, K.cause_of(r["id"], f)))
    seen = {key(f) for f in r["brief"]}
    out += [("CHECK", f, K.cause_of(r["id"], f)) for f in r["brief"]]
    out += [("REVIEW", f, K.cause_of(r["id"], f)) for f in r["reader"] if key(f) not in seen]
    return out


def one(rec):
    """Everything about one text: {built, why, start, brief, review, control}."""
    neutral = lambda m: len(whole(m, NEUTRAL[m["meta"]["type"]]))
    try:
        model, notes = B.build(rec, good=neutral)
    except B.CannotBuild as exc:
        return {"id": rec["id"], "built": False, "why": str(exc)}
    model = B.plain(model)
    out = {"id": rec["id"], "built": True, "notes": notes, "start": before_start(rec["text"]), "model": model}
    out["brief"] = by_text(model, rec["text"])
    out["review"] = whole(model, rec["text"])
    out["control"] = whole(model, NEUTRAL[model["meta"]["type"]])
    both = {key(f) for f in out["control"]}
    out["reader"] = [f for f in out["review"] if key(f) not in both]
    out["own"] = [f for f in out["review"] if key(f) in both]
    return out


if __name__ == "__main__":
    T0 = time.time()
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    results = []
    for rec in B.read(names):
        if "--slow" in sys.argv:
            print(rec["id"], round(time.time() - T0, 1), file=sys.stderr, flush=True)
        try:
            r = one(rec)
        except Exception as exc:                 # said by name, never swallowed
            r = {"id": rec["id"], "built": True, "error": "%s: %s" % (type(exc).__name__, exc)}
        r["rec"] = rec
        results.append(r)
    built = [r for r in results if r["built"] and "error" not in r]
    print("texts: %d   right buildings: %d   left out: %d   failed in the harness: %d" % (
        len(results), len(built), sum(not r["built"] for r in results), sum("error" in r for r in results)))
    print("stopped before the start:          %d" % sum(bool(r["start"]) for r in built))
    print("stopped by the description's check: %d" % sum(bool(r["brief"]) for r in built))
    print("stopped by the whole review:        %d   (by findings that come with his text alone: %d)" % (
        sum(bool(r["review"]) for r in built), sum(bool(r["reader"]) for r in built)))
    for i in [i for i in B.AMEND if any(r["id"] == i for r in results)]:
        print("LABEL ADDED TO by the harness, %s: %s" % (i, B.AMEND[i][1]))
    print("reviews with a finding that stands without his text too (the harness's building or a rule): %d" % sum(bool(r["control"]) for r in built))
    print("stopped anywhere because of his text: %d" % sum(bool(r["start"] or r["brief"] or r["reader"]) for r in built))
    for r in results:
        if not r["built"]:
            print("LEFT OUT %s: %s" % (r["id"], r["why"][:260]))
        elif "error" in r:
            print("FAILED   %s: %s" % (r["id"], r["error"][:260]))
    stopped = [(r, stops(r)) for r in built]
    print("\nCAUSES (each text once under each of its causes; the verdicts are in causes.py)")
    count = collections.Counter(c for _, got in stopped for c in {c for _, _, c in got})
    for c, n in count.most_common():
        words, where, whose = K.CAUSE.get(c, ("NOT READ YET", "", ""))
        ids = [r["id"] for r, got in stopped if any(x[2] == c for x in got)]
        print("%4d  %-13s [%s] %s\n      %s\n      %s" % (n, c, whose, words, where, " ".join(ids)))
    whose = lambda got: {K.CAUSE.get(c, ("", "", "unread"))[2] for _, _, c in got}
    print("texts stopped by a fault of the reading or the measuring (no rule of the product, no fair question): %d" % sum(
        bool(whose(got) & {"reader", "measure", "unread"}) for _, got in stopped))
    print("of them, the words are unclear by the label itself: %s" % " ".join(r["id"] for r, got in stopped if got and r["id"] in K.UNCLEAR and whose(got) & {"reader", "measure"}))
    for r, got in stopped:
        if got:
            print("\n%s | %s" % (r["id"], r["rec"]["text"].replace("\n", " / ")))
            for stage, f, c in got:
                said = "[%s] «%s»" % (f["metric"], f["said"].replace("\n", " / ")) if f["said"] else ""
                print("   %-6s %-13s %s %s: %s" % (stage, c or "NOT READ YET", f["code"], said, f["message"][:300].replace("\n", " / ")))
    if "--own" in sys.argv:
        print("\nFINDINGS THAT STAND WITHOUT HIS TEXT TOO")
        n = collections.Counter(f["code"] for r in built for f in r["control"])
        print(dict(n))
        for r in built:
            for f in r["control"]:
                print("  %s %s: %s" % (r["id"], f["code"], f["message"][:230]))
