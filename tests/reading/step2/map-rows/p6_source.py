"""P6: the same row under each source_id through every function that reads a source: what holds, what is asked
once, what is told. Then a whole version (PlanWorkspace) with brief:read rows."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from tiny import *
import acs_brief_check as B
import acs_plan_review as R
import acs_designer_workspace as W
import acs_workspace_service as S
from acs_plan_review import PlanWorkspace, PlanError

SOURCES = ("brief:text", "brief:confirmed", "brief:form", B.CHAT_SOURCE, None, "brief:read")
BRIEF = "فيلا دورين بدون قبو، فيها 5 غرف نوم على أرض 20 × 30 م."


def at(words):
    a = BRIEF.index(words)
    return {"evidence": words, "source_span": {"start": a, "end": a + len(words)}}


def R_(rid, metric, expected, words, source, **kw):
    out = {"id": rid, "metric": metric, "source": "requested", "confirmed": True, "expected": expected,
           "label": kw.pop("label", metric), "shown": kw.pop("shown", str(expected)), **at(words), **kw}
    if source is not None:
        out["source_id"] = source
    return out


model = plan([GROUND, FIRST], {"g": beds(1), "u": beds(3)}, floor_height=3.2, kind="office")
print("== one row, bedrooms 5 with 4 drawn, by source")
for s in SOURCES:
    row = R_("r1", "stated_room_count", 5, "5 غرف نوم", s, family="bedroom", label="غرف النوم")
    issues, notes = B.check(model, [row], BRIEF, absent=False)
    asks = [bool(i.get("ask")) for i in issues]
    print("%-16s from_words=%-5s judged_key=%-5s issues=%d ask=%s notes=%d his_words=%r" % (
        s, B.from_words(row), B.judged_key(row, "x") is not None, len(issues), asks, len(notes),
        (B.his_words(row, BRIEF) if B.from_words(row) else None) if hasattr(B, "his_words") else "-"))

print("\n== the judge says «misread» of that finding, by source")
import acs_brief_judge as J
for s in SOURCES:
    row = R_("r1", "stated_room_count", 5, "5 غرف نوم", s, family="bedroom", label="غرف النوم")
    issues, _ = B.check(model, [row], BRIEF, absent=False)
    msg = issues[0]["message"]
    key = B.judged_key(row, msg)
    fkey = B.finding_key(row, issues[0])
    print("%-16s judged_key=%s finding_key==judged_key %s" % (s, None if key is None else key[:12], fkey == key))

print("\n== rows_for: does the text still add rows beside the reading's?")
for s in ("brief:text", "brief:read"):
    rows = [R_("r1", "stated_room_count", 5, "5 غرف نوم", s, family="bedroom", label="غرف النوم")]
    print("%-12s" % s, [(r["metric"], r.get("key"), r.get("source_id")) for r in B.rows_for(rows, BRIEF)])
rows = [{"id": "n", "metric": "stated_none", "source": "requested", "confirmed": True, "expected": 0, "source_id": s,
         "evidence": "", "label": "", "shown": ""} for s in ("brief:read",)]
print("stated_none brief:read ->", [(r["metric"], r.get("key"), r.get("source_id")) for r in B.rows_for(rows, BRIEF)])

print("\n== a storey count of the reading beside the cap its own sentence gives (_cap_asked)")
b2 = "فيلا من دور واحد. لا نريد دور ثاني."
for s in ("brief:text", "brief:read", "brief:form"):
    rows = [{"id": "l", "metric": "level_count", "expected": 3, "source": "requested", "confirmed": True, "source_id": s,
             "evidence": "دور واحد", "label": "عدد الأدوار", "shown": "3"}]
    out = B.with_absent(rows, b2)
    print("%-12s" % s, [(r["metric"], r.get("expected"), r.get("conflict"), r.get("asked_in")) for r in out])

print("\n== plot_conflict: the reading's 20 × 25 beside the pattern's 20 × 30")
for s in SOURCES:
    rows = [R_("w", "site_width_m", 20.0, "20", s), R_("d", "site_depth_m", 25.0, "30", s)]
    print("%-16s" % s, (B.plot_conflict(BRIEF, rows) or "None")[:110])

print("\n== accepted_doubts: what the designer is told")
for s in SOURCES:
    rows = [R_("l", "level_count", 2, "دورين", s, label="عدد الأدوار", shown="")]
    out = W.accepted_doubts([], [], rows)
    print("%-16s held=%s read=%s" % (s, out["held"], out.get("read")))

print("\n== _program (acs_plan_review), level_count 3 with 2 drawn")
for s in SOURCES:
    rows = [R_("l", "level_count", 3, "دورين", s, label="عدد الأدوار", shown="3")]
    got = R._program(model, BRIEF, rows)
    print("%-16s" % s, [(x.get("code"), "ask" if x.get("ask") else "HOLDS") for x in got])

print("\n== a whole version (the doors and stairs passed by a stand-in, so only his words decide): review, then approve")
FULL = "مبنى مكاتب من دورين بدون قبو، فيه 5 غرف نوم على أرض 20 × 30 م."
def at_(words):
    a = FULL.index(words)
    return {"evidence": words, "source_span": {"start": a, "end": a + len(words)}}
fine = lambda m: {"issues": [], "scopes": {"topology": "PASS", "vertical_circulation": "PASS"}}
def version(rows, title, judged=None):
    ws = PlanWorkspace(verifier=fine)
    m = copy.deepcopy(model)
    if judged:
        m["meta"]["acs_brief_judgement"] = judged
    rev = ws.propose(m, brief=FULL, requirements=rows, expected_head=None, note="نسخة")
    rep = ws.review(rev.id)
    mine = [(i["code"], i.get("requirement_id"), "asked" if i.get("ask") else "HOLDS") for i in rep["issues"]]
    told = [(i["code"], i.get("requirement_id")) for i in rep["advisories"] if i.get("requirement_id")]
    keys = [i["ask"]["key"] for i in rep["issues"] if i.get("ask")]
    out = []
    for given in ((), keys):
        try:
            ws.approve(rev.id, expected_head=rev.id, actor_label="me", confirmed=True, acknowledge_concept_only=True, acknowledge_unmet=given)
            out.append("approved")
        except PlanError as e:
            out.append(e.code)
    print("%-34s can_approve=%s issues=%s told=%s\n%36sapprove without the keys: %s; with them: %s" % (title, rep["can_approve"], mine, told, "", *out))
    for i in rep["issues"]:
        if i.get("ask"):
            print(" " * 36 + "said=%r understood=%r drawn=%r" % (i["ask"]["said"], i["ask"]["understood"], i["ask"]["drawn"]))
    return rep
def rows_of(s):
    return [dict(R_("r1", "stated_room_count", 5, "5 غرف نوم", s, family="bedroom", label="غرف النوم"), **at_("5 غرف نوم")),
            dict(R_("l", "level_count", 2, "دورين", s, label="عدد الأدوار", shown="2"), **at_("دورين"))]
for s in ("brief:text", "brief:read", "brief:form", "brief:confirmed"):
    version(rows_of(s), s)
none_read = [{"id": "read-none", "metric": "stated_none", "source": "requested", "source_id": "brief:read", "confirmed": True,
              "expected": 0, "evidence": FULL[:20], "source_span": {"start": 0, "end": 20}, "label": "لا أرقام", "shown": "0"}]
version(none_read, "stated_none brief:read")
version([dict(rows_of("brief:read")[0], source="inferred")], "brief:read, source inferred")
version([dict(rows_of("brief:read")[0], evidence="خمس غرف للنوم", source_span=None)], "brief:read, evidence not his")
version([dict(rows_of("brief:read")[0], source_span={"start": 0, "end": 3})], "brief:read, a wrong span")

print("\n== the same two rows if from_words, judged_key and plot_conflict knew brief:read (patched in memory only)")
real = B.from_words
B.from_words = lambda r: real(r) or r.get("source_id") == "brief:read"
version(rows_of("brief:read"), "brief:read, from_words patched")
rep = version(rows_of("brief:read"), "again")
B.from_words = real

print("\n== evidence that is not in the brief, by source")
for s in ("brief:text", "brief:read"):
    row = dict(R_("l", "level_count", 2, "دورين", s, label="عدد الأدوار", shown="2"), evidence="دورين وملحق")
    row.pop("source_span")
    got = R._program(model, BRIEF, [row])
    print("level_count   %-12s" % s, [(x.get("code"), "ask" if x.get("ask") else "HOLDS") for x in got])
    row = dict(R_("r1", "stated_room_count", 5, "5 غرف نوم", s, family="bedroom", label="غرف النوم"), evidence="خمس غرف للنوم")
    row.pop("source_span")
    try:
        issues, notes = B.check(model, [row], BRIEF, absent=False)
        print("stated count  %-12s" % s, [(i.get("code"), bool(i.get("ask")), (i.get("ask") or {}).get("said")) for i in issues])
    except Exception as e:
        print("stated count  %-12s" % s, type(e).__name__, e)
