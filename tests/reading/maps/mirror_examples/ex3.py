"""The judge, typed values, the plot rules, the second readers, approval and the handed-over file."""
import copy, json
from unittest.mock import patch
import acs_agent_designer as D
import acs_brief_check as BC, acs_brief_judge as JUDGE, acs_self_heal as SH, acs_workspace_service as S
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanWorkspace, PlanError
import review_plans as RP, facts_buildings as FB
from ex1 import rows_of, look, silent, real_check
from ex2 import pool, cellar

def issues(rep): return [(i["code"], i.get("requirement_id")) for i in rep["issues"]]
def fresh(model, brief, rows):
    ws = PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(copy.deepcopy(model), brief=brief, requirements=rows, expected_head=None, note="x")
    rep = ws.review(rev.id)
    return ws, rev, rep, S.blocking_issues(rev.model, rep)

print("== a. which pattern findings the judge can excuse today")
base = {"id": "x", "source_id": "brief:text", "expected": 1, "evidence": "كلام"}
for m in BC.METRICS:
    print("  %-22s judge can excuse: %-5s one press takes the design's value: %s" % (m, BC.judged_key(dict(base, metric=m)) is not None, m in BC.ACCEPTABLE))

print("== b. a real miss of a count, and what each answer of the judge does today")
T = "فيلا دورين فيها خمس غرف نوم ومطبخ وصالة."
rows = rows_of("designer", T)
for label, note in {"right": {"reading": "right", "words": "خمس غرف نوم", "why": "طلبها"},
                    "unsure": {"reading": "unsure", "words": "خمس غرف نوم", "why": "غير واضح"},
                    "misread without his words": {"reading": "misread", "words": "ست غرف", "why": "المقصود غيره"},
                    "misread": {"reading": "misread", "words": "خمس غرف نوم", "why": "المقصود غير ذلك"}, "no note": None}.items():
    ws, rev, rep, blocking = fresh(RP.house(), T, rows)
    reply = json.dumps({"demands": [{"words": "ومطبخ", "state": "met", "why": ""}], "notes": [dict(note, n=1)] if note else []}, ensure_ascii=False)
    r2, rep2, left, found = S.judge_gate(ws, rev, rep, blocking, rows, T, "x", lambda m, f, again=(): JUDGE.result(reply, T, f))
    kept = (r2.model.get("meta") or {}).get(BC.JUDGED_KEY)
    print("  %-26s blocks after: %s  kept on the version: %s" % (label, [i.get("requirement_id") for i in left], {k: (len(v) if isinstance(v, list) else v) for k, v in (kept or {}).items() if k != "layout"}))

print("== c. the judge finds a thing no pattern reads missing: does it stop the approval?")
T2 = "فيلا دورين فيها صالة ومطبخ، ونافذة كبيرة تطل على شجرة النخل القديمة من غرفة الجدة."
rows2 = rows_of("designer", T2)
ws, rev, rep, blocking = fresh(RP.house(), T2, rows2)
print("  patterns read:", [r["metric"] for r in rows2], " blocks:", issues(rep))
reply = json.dumps({"demands": [{"words": "غرفة الجدة", "state": "unmet", "why": "لا توجد غرفة للجدة."}], "notes": []}, ensure_ascii=False)
r2, rep2, left, found = S.judge_gate(ws, rev, rep, blocking, rows2, T2, "x", lambda m, f, again=(): JUDGE.result(reply, T2, f))
print("  judge: unmet «غرفة الجدة»; can_approve:", rep2["can_approve"], " said in not_done:", [i["label"] for i in BC.not_done(rows2, r2.model, T2)],
      " in the review's notes:", any("الجدة" in str(a.get("message")) for a in rep2["advisories"]))
rec = ws.approve(r2.id, expected_head=r2.id, actor_label="x", confirmed=True, acknowledge_concept_only=True)
out = ws.handoff(r2.id)
print("  approved. The receipt names it:", "الجدة" in json.dumps(rec.__dict__, ensure_ascii=False, default=str),
      " the handed-over file says it is missing:", "لا توجد غرفة للجدة" in json.dumps(out, ensure_ascii=False, default=str), " keys:", sorted(out)[:14] if isinstance(out, dict) else type(out))

print("== d. with patterns silent the judge is asked about nothing, and a kept «right» that raises a block is refused")
with patch.object(BC, "check", silent):
    ws, rev, rep, blocking = fresh(RP.house(), T, rows)
    asked = []
    S.judge_gate(ws, rev, rep, blocking, rows, T, "x", lambda m, f, again=(): asked.append(f))
    print("  the real miss is in the notes:", any(a.get("requirement_id") == "brief-room-count" for a in rep["advisories"]), " findings given to the judge:", asked)
key = BC.judged_key(next(r for r in rows if r["metric"] == "stated_room_count"))
def step1(model, *a, **k):
    b, adv = real_check(model, *a, **k)
    right = ((model.get("meta") or {}).get(BC.JUDGED_KEY) or {}).get("right") or []
    hold = [i for i in b if i.get("requirement_id") == "brief-room-count" and key in right]
    return hold, adv + [i for i in b if i not in hold]
with patch.object(BC, "check", step1):
    ws, rev, rep, blocking = fresh(RP.house(), T, rows)
    try:
        S.judge_gate(ws, rev, rep, blocking, rows, T, "x", lambda m, f, again=(): {"demands": [], "misread": [], "right": [key]})
        print("  saved with the judgement")
    except PlanError as e:
        print("  PlanError", e.code)

print("== e. a repair that loses a bedroom he asked for: the guard, today and with patterns silent")
T3 = "فيلا دورين فيها غرفتا نوم ومطبخ وصالة."
rows3 = rows_of("designer", T3)
less = RP.house(); RP.rooms(less, "upper")["bed2"].update(role="storage", name="مخزن")
print("  today :", SH._held_reasons(RP.house(), less, rows3, T3, set()))
with patch.object(BC, "check", silent): print("  silent:", SH._held_reasons(RP.house(), less, rows3, T3, set()))

print("== f. typed values with patterns silent")
def typed(metric, n, line, **more): return dict({"id": "t-" + metric, "metric": metric, "expected": n, "source": "requested", "source_id": "brief:form", "confirmed": True, "evidence": line}, **more)
for metric, n, line, more in [("site_width_m", 20, "عرض الموقع (م): 20", {}), ("site_depth_m", 30, "عمق الموقع (م): 30", {}), ("level_count", 3, "عدد الأدوار: 3", {}),
                        ("room_count", 5, "عدد فراغات الاستخدام (bedroom): 5", {"role": "bedroom"}), ("ensuite_bedroom_count", 2, "غرف نوم بحمام خاص: 2", {}),
                        ("building_width_m", 15, "عرض المبنى (م): 15", {})]:
    brief = "فيلا فيها صالة ومطبخ.\n" + line
    s = brief.index(line)
    r = typed(metric, n, line, source_span={"start": s, "end": s + len(line)}, **more)
    now, ok, _, _ = look(RP.house(), brief, [r], False); then, ok2, _, _ = look(RP.house(), brief, [r], True)
    print("  %-22s today %s | silent %s" % (metric, now, then))

print("== g. plot rules on their own (his typed street, setbacks and parking)")
import acs_plot_rules as PR
for name, plot in {"setbacks 5 m": {"street_side": "N", "setbacks": {"front": 5, "side": 5, "back": 5}}, "parking 3": {"street_side": "N", "parking_count": 3}}.items():
    try:
        m = PR.stamp(copy.deepcopy(RP.house()), PR.resolve(plot, "فيلا دورين فيها صالة ومطبخ.", [typed("site_width_m", 24, "x"), typed("site_depth_m", 16, "y")]))
        then, ok2, _, _ = look(m, "فيلا دورين فيها صالة ومطبخ.", rows_of("designer", "فيلا دورين فيها صالة ومطبخ."), True)
        print("  %-14s silent %s" % (name, then))
    except Exception as e: print("  %-14s %s %s %s" % (name, type(e).__name__, getattr(e, "code", ""), str(e)[:120]))

print("== h. second readers of the description that still block when acs_brief_check is silent")
for name, m, brief in [("basement", cellar(), "فيلا دورين بدون قبو، فيها صالة ومطبخ."), ("wall wanted", RP.house(), "فيلا دورين مع سور حول الأرض بارتفاع 2 م."),
                       ("docks", FB.warehouse(), "مستودع فيه 40 رصيف تحميل."), ("docks none asked", FB.warehouse(), "مستودع تخزين.")]:
    for path in ("designer", "upload"):
        r = rows_of(path, brief)
        now, _, _, _ = look(m, brief, r, False); then, _, _, _ = look(m, brief, r, True)
        print("  %-16s %-8s today %s | silent %s" % (name, path, now, then))
print("== i. a pool he ruled out, uploaded plan: silent review can be approved:", look(pool(RP.house()), "فيلا بدون مسبح.", rows_of("upload", "فيلا بدون مسبح."), True)[1])
