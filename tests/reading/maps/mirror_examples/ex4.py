"""Plot rules, an edit after the judgement, a proposed size, his press once a finding is only a note."""
import copy, json
from unittest.mock import patch, Mock
import acs_brief_check as BC, acs_brief_judge as JUDGE, acs_plot_rules as PR, acs_workspace_service as S
from acs_plan_review import PlanError
import review_plans as RP
from ex1 import rows_of, look, silent
from ex3 import fresh, issues, typed

print("\n==== ex4 ====\n== g. plot rules on their own")
T = "فيلا دورين فيها صالة ومطبخ."
form = [typed("site_width_m", 24, "x"), typed("site_depth_m", 16, "y")]
for name, plot in {"streets S (door is N)": {"streets": ["S"]}, "typed setbacks 5 m": {"streets": ["N"], "setbacks_m": {"N": 5, "S": 5, "E": 5, "W": 5}},
                   "typed parking 3": {"streets": ["N"], "parking": {"placement": "front_setback", "count": 3}}, "typed ratio 20%": {"streets": ["N"], "max_coverage": 0.2}}.items():
    try:
        rules = PR.resolve(PR.validate_input(plot), T, form)
        m = PR.stamp(copy.deepcopy(RP.house()), rules)
        print("  %-22s silent %s" % (name, look(m, T, rows_of("designer", T), True)[0]))
    except PlanError as e: print("  %-22s refused before the start: %s %s" % (name, e.code, str(e)[:150]))

print("== j. an edit after the judgement")
T5 = "فيلا دورين فيها خمس غرف نوم ومطبخ وصالة."
rows = rows_of("designer", T5)
ws, rev, rep, blocking = fresh(RP.house(), T5, rows)
reply = json.dumps({"demands": [{"words": "ومطبخ", "state": "met", "why": ""}],
                    "notes": [{"n": 1, "reading": "misread", "words": "خمس غرف نوم", "why": "المقصود غير ذلك"}]}, ensure_ascii=False)
r2, rep2, left, _ = S.judge_gate(ws, rev, rep, blocking, rows, T5, "x", lambda m, f, again=(): JUDGE.result(reply, T5, f))
less = copy.deepcopy(r2.model); RP.rooms(less, "upper")["bed2"].update(role="storage", name="مخزن")
r3 = ws.propose(less, brief=T5, requirements=rows, expected_head=ws.head, note="edit")
print("  judged misread:", issues(rep2), "| after an edit that changes only the count drawn:", issues(ws.review(r3.id)), "| view stale:", JUDGE.view(r3.model)["stale"])

print("== k. a clear size that could not be kept, waiting for his yes")
T6 = "فيلا دورين، الصالة 6 × 8 م."
rows6 = rows_of("designer", T6)
for r in rows6:
    if r["metric"] == "stated_room_size_m": r["proposed"] = [4.8, 8.8]
print("  today ", look(RP.house(), T6, rows6, False)[0], "| silent", look(RP.house(), T6, rows6, True)[0:2])

print("== l. his press «take the design's value» once the finding is only a note")
T7 = "فيلا دورين فيها خمس غرف نوم ومطبخ وصالة."
for label, check in {"today": BC.check, "silent": silent}.items():
    ws, rev, rep, blocking = fresh(RP.house(), T7, rows_of("designer", T7))
    store = Mock()
    with patch.object(S, "workspace", lambda *a, **k: ws), patch.object(BC, "check", check):
        try:
            out = S.accept_design_value(store, "p", "a", {"expected_head": rev.id, "requirement_id": "brief-room-count", "confirmed": True})
            print("  %-7s saved one new version; the brief now ends with: %s" % (label, ws.get(ws.head).brief.splitlines()[-1]))
        except PlanError as e: print("  %-7s PlanError %s" % (label, e.code))

print("== m. approve today, then what is handed over, for a miss nobody shows as blocking")
ws, rev, rep, blocking = fresh(RP.house(), "فيلا دورين سقفها قبة كبيرة.", rows_of("designer", "فيلا دورين سقفها قبة كبيرة."))
rec = ws.approve(rev.id, expected_head=rev.id, actor_label="x", confirmed=True, acknowledge_concept_only=True)
print("  approved with the dome not drawn; receipt fields:", sorted(rec.__dict__) if hasattr(rec, "__dict__") else rec, "| scope:", str(rec.scope)[:140])
print("  notes before it:", len(rep["advisories"]), "the dome is note number", [i for i, a in enumerate(rep["advisories"]) if "قبة" in str(a.get("message"))])
print("== n. which files of the house's version name it")
out = json.dumps(ws.handoff(rev.id), ensure_ascii=False, default=str)
print("  handed-over package holds «قبة»:", "قبة" in out)
