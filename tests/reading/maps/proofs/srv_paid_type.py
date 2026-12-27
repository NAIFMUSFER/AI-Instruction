import sys, traceback; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_start import *
b = 'مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان.'
v = json.loads(VILLA); v['meta'].pop('type', None)
s, out = design(b, building_type='office'); print('start:', s, '| resume_command building_type =', out.get('building_type'))
try: admit(v, b, building_type='office'); print('saved')
except PlanError as e:
    print(e.code); print('\n'.join(l.strip().split('\n')[0] for l in traceback.format_tb(e.__traceback__)[-4:]))
b2 = b + '\nنوع المبنى: مكاتب'
for bb in (b2, b + '\nنوع المبنى: مبنى مكاتب'):
    for kind in (None, 'مكاتب'):
        v = json.loads(VILLA); v['meta'].pop('type', None)
        if kind: v['meta']['type'] = kind
        try: st, ws, rep = admit(v, bb, building_type='office'); print(repr(bb[-22:]), kind, 'saved'); S.refuse_closed_head(ws); print('  edit allowed')
        except PlanError as e: print(repr(bb[-22:]), kind, e.code)
