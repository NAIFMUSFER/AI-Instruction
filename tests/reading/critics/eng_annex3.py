import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from eng_split import *
v = json.loads(VILLA)
base = 'فيلا سكنية لعائلة.'
m = copy.deepcopy(v)
f = m['floors']['level_2']['rooms']
f[:] = [r for r in f if r['role'] != 'stairs']
for r in f: r['doors'] = [d for d in r['doors'] if d.get('to') != 'stair_1_l2']
for b in (base, base + ' بدون ملحق.', base + ' دورين بدون ملحق.', base + ' دورين فقط.'):
    print('== annex reached by the LIFT alone |', b); ws, rep, held, ask = look(m, b)
    print('   scopes', rep and {k: rep['scopes'][k] for k in ('rectangular_geometry', 'program', 'topology', 'vertical_circulation')})
    print('   exits/advice', [(a['code'], str(a.get('message'))[:140]) for a in rep.get('advisories') or [] if 'درج' in str(a.get('message')) or 'مخرج' in str(a.get('message'))])
