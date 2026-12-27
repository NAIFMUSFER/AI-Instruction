import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
v = json.loads(VILLA); base = 'فيلا سكنية لعائلة. '
for t in ('بيت أخي بدون ملحق.', 'مدخل الضيوف في بيت الجار منفصل من الشرق.', 'بيتنا الحالي على أرض 15 × 20 م وقد ضاق بنا.', 'مجلسنا الحالي 4 × 5 م ونريد أوسع منه.', 'بيت شعبي أهدمه وكان من دور واحد.'):
    b = base + t; sent = []
    st, ws, rep = admit(v, b); f = rep['issues']
    for i in f:
        rid = i.get('requirement_id')
        try: S.accept_design_value(st, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": ws.head, "requirement_id": rid, "confirmed": True}); w = S.workspace(st, PROJECT, ACTOR); r2 = w.review(w.head); p = 'press works, then can approve %s' % r2['can_approve']
        except PlanError as e: p = 'press ' + e.code
        print('==', t, i['code'], rid, '|', p)
    def judge(model, findings, again=()): return {"v": 1, "demands": [{"words": base.strip(), "state": "met"}], "misread": [{"key": x["key"], "said": x["said"], "why": "ليس طلبًا"} for x in findings]}
    def correct(model, findings): sent.append([x['message'][:80] for x in findings]); return None
    admit(v, b, judge=judge, correct=correct); print('   judge excuses all it is shown; still sent to the paid correction:', sent)
