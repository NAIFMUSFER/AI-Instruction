import sys, io, contextlib; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
with contextlib.redirect_stdout(io.StringIO()):
    from srv_wh import *
def say(m, b, r=None):
    rr = (r if r is not None else rows(b, m)) + BC.extract(b)
    return [(f['code'], f['severity'], f['message'][:260]) for f in W.blocking_findings(m, b, rr)], [f['message'][:200] for f in BC.check(m, rr, b)[0]]
for court in (14, 20, 27):
    for b in ('مستودع مواد تنظيف.', 'مستودع مواد تنظيف توصّل له تريلات.', 'مستودع مواد تنظيف توزّع بدينات.', 'مستودع مواد تنظيف توزّع بدينات وتوصله تريلات.'):
        print('court %s m |' % court, b, '| truck', W.trucks(b)['kind'], W.trucks(b)['court'], '|', *say(wh(court), b)[0])
print()
for docks, b in ((2, 'مستودع مواد تنظيف فيه 4 أبواب تحميل.'), (2, 'مستودع مواد تنظيف فيه رصيفين تحميل.')):
    print(docks, 'docks |', b, '|', say(wh(36, docks), b))
m = wh(36); 
for r in m['floors']['G']['rooms']: r.pop('docks', None)
for b in ('مستودع مواد تنظيف.', 'مستودع مواد تنظيف فيه 4 أبواب تحميل.', 'مستودع مواد تنظيف بدون أرصفة تحميل.'):
    print('no docks |', b, '|', say(m, b))
low = wh(36, height=4.2)
for b in ('مستودع مواد تنظيف.', 'مستودع مواد تنظيف ارتفاعه الصافي 9 م.', 'مستودع مواد تنظيف لا يقل ارتفاعه الصافي عن 9 م.'):
    print('wall_h 4.2 |', b, '|', say(low, b))
