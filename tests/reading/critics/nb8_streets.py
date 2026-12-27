import sys, copy, json, subprocess; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from nb_emul import *
import acs_plot_rules as P, inspect
form = [{'id': k, 'metric': k, 'expected': n, 'source': 'requested', 'source_id': 'brief:form', 'confirmed': True, 'evidence': str(n), 'label': k} for k, n in (('site_width_m', 20), ('site_depth_m', 30))]
b = 'فيلا سكنية لعائلة على شارع شمالي عرضه 20 م وشارع غربي عرضه 12 م. الارتداد الأمامي 6 م.'
res = P.resolve({}, b, form, brief_words=True)
mk = copy.deepcopy(res); mk['street_source'] = 'read'
for k in ('setback_sources', 'street_width_sources'): mk[k] = {s: 'read' if x == 'user' else x for s, x in (mk.get(k) or {}).items()}
print(res['streets'], res['street_widths_m'], res['street_width_sources'])
src = open('acs_plot_rules.py').read().splitlines(); fn = next(l for l in reversed(src[:1204]) if l.startswith('def ')); name = fn.split('def ')[1].split('(')[0]; print('1204 is in', fn)
import difflib
f = getattr(P, name); print(inspect.signature(f))
try:
    a, c = [str(f(r)) for r in (res, mk)]; print('told to the generator, lines lost/changed:'); print('\n'.join(d for d in difflib.unified_diff(a.splitlines(), c.splitlines(), lineterm='', n=0))[:900])
except Exception as e: print(type(e).__name__, e)
json.dump({'today': res, 'marked': mk}, open('/home/user/wt/tmp/nb8.json', 'w'), ensure_ascii=False)
