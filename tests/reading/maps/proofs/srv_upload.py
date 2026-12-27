import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_start import *
v = json.loads(VILLA)
T = ['هذا مخطط فيلتنا، اقرأه كما هو. بيت عمي بدون مصعد.', 'هذا مخطط فيلتنا كما هو. فيلا أخي بدون دور ثاني.', 'اقرأ المخطط كما هو. مجلسنا الحالي 4 × 5 م وبيت أختي فيه 7 غرف نوم.', 'اقرأ المخطط كما هو. الجار ترك ارتداد 7 م من جهتنا.', 'مخطط فيلا كما هو، فيها مصعد ومجلس. البيت القديم بدون مجلس.']
for b in T:
    print('==', b)
    for label, c in (('uploaded', {"brief": b, "requirements": [], "source_id": "s1", "source_mode": "preserve"}), ('quick', {"brief": b, "requirements": []})):
        rows = S.stated_rows(c)
        f = BC.check(v, rows, b)[0]
        print('  ', label, [(r['metric'], r.get('key'), r.get('expected'), r.get('source_id')) for r in rows], '| blocks:', [x['message'][:110] for x in f])
# a version saved earlier with no row at all: the review adds the row itself
st = store(); ws = S.workspace(st, PROJECT, ACTOR)
b = T[0]; r = ws.propose(v, brief=b, requirements=[], expected_head=None, note='x')
rep = ws.review(r.id); print('stored rows []: can_approve', rep['can_approve'], [(i['code'], i['message'][:90]) for i in rep['issues']])
