"""Plot rules on a house that keeps its distances; his press; the paths that never call the judge."""
import copy, json
from unittest.mock import patch, Mock
import acs_brief_check as BC, acs_plot_rules as PR, acs_workspace_service as S
from acs_plan_review import PlanError
from acs_plan_bridge import existing_geometry_verifier
import acs_plan_lock_binding as LB
import review_plans as RP
from ex1 import rows_of, look, silent
from ex3 import fresh, typed

def shifted(dx, dz, site):
    m = RP.house()
    m["site"].update(w=site[0], d=site[1])
    for f in m["floors"].values():
        for r in f["rooms"]: r["rect"][0] += dx; r["rect"][1] += dz
    return m
print("\n==== ex5 ====\n== g. plot rules on their own, house 12 x 9 in the middle of 24 x 24")
T = "فيلا دورين فيها صالة ومطبخ."
form = [typed("site_width_m", 24, "x"), typed("site_depth_m", 24, "y")]
home = shifted(6, 7, (24, 24))
P = lambda **k: dict({"streets": ["N"], "setbacks_m": {"N": 3, "S": 2, "E": 2, "W": 2}, "parking": {"placement": "front_setback", "count": 0}}, **k)
for name, plot in {"all kept": P(), "typed street S": P(streets=["S"]), "typed back setback 9": P(setbacks_m={"N": 3, "S": 9, "E": 2, "W": 2}),
                   "typed parking 3": P(parking={"placement": "front_setback", "count": 3}), "typed ratio 20%": P(max_coverage=0.2)}.items():
    try:
        m = PR.stamp(copy.deepcopy(home), PR.resolve(PR.validate_input(plot), T, form))
        got = look(m, T, rows_of("designer", T), True)
        print("  %-22s silent %s told: %s" % (name, got[0:2], [a["code"] for a in got[2]["advisories"] if str(a.get("code")).startswith("PLOT_") and "WINDOW" not in a["code"]]))
    except PlanError as e: print("  %-22s refused before the start: %s %s" % (name, e.code, str(e)[:150]))
print("  setback only in his words, plot form left empty:")
T2 = "فيلا دورين والارتدادات 8 م من كل جهة."
rules = PR.resolve(PR.validate_input({"streets": ["N"]}), T2, form)
m = PR.stamp(copy.deepcopy(home), rules)
print("    quick generator, words read into the plot rules:", {k: (v.get("value"), v.get("source")) if isinstance(v, dict) else v for k, v in (rules.get("setbacks") or rules.get("setbacks_m") or {}).items()})
print("    today", look(m, T2, rows_of("designer", T2), False)[0], "| silent", look(m, T2, rows_of("designer", T2), True)[0])

def bound(model, brief):
    cls = next(c for c in vars(LB).values() if isinstance(c, type) and hasattr(c, "compare_revisions"))
    ws = cls(existing_geometry_verifier)
    rev = ws.propose(copy.deepcopy(model), brief=brief, requirements=rows_of("designer", brief), expected_head=None, note="x")
    rep = ws.review(rev.id)
    return ws, rev, rep, S.blocking_issues(rev.model, rep)
print("== l. his press «take the design's value» once the finding is only a note")
T7 = "فيلا دورين فيها خمس غرف نوم ومطبخ وصالة."
for label, check in {"today": BC.check, "silent": silent}.items():
    ws, rev, rep, blocking = bound(RP.house(), T7)
    with patch.object(S, "workspace", lambda *a, **k: ws), patch.object(BC, "check", check):
        try:
            S.accept_design_value(Mock(), "p", "a", {"action": "accept_design_value", "expected_head": rev.id, "requirement_id": "brief-room-count", "confirmed": True})
            new = ws.get(ws.head)
            print("  %-7s one new version; approvable %s; its text ends with: %s" % (label, ws.review(new.id)["can_approve"], new.brief.splitlines()[-1]))
        except PlanError as e: print("  %-7s PlanError %s" % (label, e.code))
print("== o. five misses in one text: versions and presses to reach approval today")
T8 = "فيلا دورين فيها خمس غرف نوم وأربع حمامات ومجلس ومسبح، والمدخل من الجنوب."
ws, rev, rep, blocking = bound(RP.house(), T8)
print("  blocks:", [(i.get("requirement_id"), i["message"][:70]) for i in blocking])
presses = 0
with patch.object(S, "workspace", lambda *a, **k: ws):
    for _ in range(12):
        left = [i["requirement_id"] for i in S.blocking_issues(ws.get(ws.head).model, ws.review(ws.head)) if i.get("requirement_id")]
        if not left: break
        try: S.accept_design_value(Mock(), "p", "a", {"action": "accept_design_value", "expected_head": ws.head, "requirement_id": left[0], "confirmed": True}); presses += 1
        except PlanError as e: print("  stuck at", left[0], e.code); break
print("  presses (each a new version):", presses, "| approvable:", ws.review(ws.head)["can_approve"])
