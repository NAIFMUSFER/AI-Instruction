import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
v = json.loads(VILLA); b = 'فيلا سكنية لعائلة. وللضيوف 6 مواقف خارج السور على الشارع.'
real = S.word_findings; orig = S._judged
def spy(ws, revision, blocking, model, requirements, brief, note):
    first = ws.withdraw(revision.id); trial = ws.propose(model, brief=brief, requirements=requirements, expected_head=first.parent_id, note=note)
    rep = ws.review(trial.id); print('after the judgement:', [(i['code'], i['message'][:140], i.get('requirement_id')) for i in S.blocking_issues(trial.model, rep)])
    raise PlanError('JUDGEMENT_CHANGES_REVIEW', 'spy')
S._judged = spy
def judge(model, findings, again=()): return {"v": 1, "demands": [{"words": b.split('.')[0], "state": "met"}], "misread": [{"key": f["key"], "said": f["said"], "why": "ليس طلبًا"} for f in findings]}
_, _, r = admit(v, b, judge=judge); print('saved with:', [(i['code'], i['message'][:120]) for i in r['issues']], 'judgement kept:', 'acs_brief_judgement' in str(r)[:9999])
from acs_site_features import access_findings
for t in ('فيلا. وللضيوف 6 مواقف خارج السور.', 'فيلا. بيت أهلي له 3 بوابات سيارات.', 'فيلا. الجار بنى السور بارتفاع 4 م.', 'فيلا. الجار ترك أرضه بدون سور من جهتنا.', 'فيلا. لا أدري هل نحتاج سورًا.'):
    print(t, [(f.get('code'), f.get('level'), f['message'][:100]) for f in access_findings(v['site'], t, model=v)])
