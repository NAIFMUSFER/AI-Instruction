"""P9: the ways in. Which pattern rows are still added beside rows of the reading, before a design starts and when it is
imported; what the start refuses; and what _said_once does with two scopes of one kind."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tiny import *
import acs_brief_check as B
import acs_agent_designer as D
import acs_designer_workspace as W
import acs_workspace_service as S
import acs_plan_review as R

BRIEF = "عمارة شقق دورين بدون قبو على أرض 20 × 30 م، ارتداد أمامي 4 م، كل شقة فيها مطبخ 3 × 4 م و3 حمامات."
span = lambda w: {"evidence": w, "source_span": {"start": BRIEF.index(w), "end": BRIEF.index(w) + len(w)}}
read = [dict(row("level_count", 2, id="read-1", source_id="brief:read"), **span("دورين")),
        dict(size("kitchen", 3, 4, id="read-2", source_id="brief:read"), **span("مطبخ 3 × 4 م"))]
brief_of = lambda rows: [(r["metric"], r.get("key") or r.get("family") or r.get("side"), r.get("source_id")) for r in rows]

print("== requirements_for (the designer's import), stated = the reading's rows")
for r_ in brief_of(D.requirements_for(None, read, BRIEF)):
    print("   ", r_)
print("== stated_rows (the quick generator), requirements = the reading's rows")
for r_ in brief_of(S.stated_rows({"brief": BRIEF, "requirements": read, "building_type": "apartments"})):
    print("   ", r_)
print("== the same when the reading leaves one stated_none row")
none = [dict(row("stated_none", 0, id="read-none", source_id="brief:read"), **span("عمارة شقق"))]
for r_ in brief_of(D.requirements_for(None, none, BRIEF)):
    print("   ", r_)

print("\n== stated_requirements: what a design's start accepts")
for title, rows in (("level_count brief:read", read[:1]), ("a room size brief:read", read[1:]), ("site_width_m brief:read 25 beside «20 × 30»", [
        dict(row("site_width_m", 25, source_id="brief:read"), **span("20"))])):
    doubts = []
    try:
        kept = W.stated_requirements(rows, BRIEF, doubts)
        print("%-45s kept %s doubts %s" % (title, brief_of(kept), [d[0] for d in doubts]))
    except Exception as e:
        print("%-45s refused %s" % (title, getattr(e, "code", e)))

print("\n== held_to_its_words: a number the pattern reads otherwise in the same words")
r1 = dict(row("level_count", 4, id="x"), evidence="أرضي + 3")
r2 = dict(row("level_count", 3, id="x"), evidence="أرضي + 3")
for s in ("brief:text", "brief:read"):
    print("%-11s 4 from «أرضي + 3» -> %s; 3 -> %s" % (s, *[(B.held_to_its_words(dict(r, source_id=s)) or {}).get("expected") for r in (r1, r2)]))

print("\n== _said_once: «4 bedrooms» in each flat and in the building are one line to it")
rows = [count("bedroom", 4, id="a", source_id="brief:text"), dict(count("bedroom", 4, id="b", source_id="brief:text"), scope="flat")]
issues = [{"code": "REQUIREMENT_MISMATCH", "requirement_id": x, "message": x, "severity": "error",
           "ask": B.ask("4 غرف نوم", d)} for x, d in (("a", "8"), ("b", "2"))]
print([i["requirement_id"] for i in R._said_once(issues, rows)])
