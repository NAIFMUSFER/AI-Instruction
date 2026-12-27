import sys, copy, json; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from nb_emul import *
import acs_plot_rules as P, acs_brief_reader as R
form = [{'id': k, 'metric': k, 'expected': n, 'source': 'requested', 'source_id': 'brief:form', 'confirmed': True, 'evidence': str(n), 'label': k} for k, n in (('site_width_m', 20), ('site_depth_m', 30))]
b = 'فيلا سكنية لعائلة على شارع شمالي عرضه 20 م. الارتداد الأمامي 6 م.'
res = P.resolve({}, b, form, brief_words=True)
print('street', res['street_source'], res.get('street_width_sources'), 'setbacks', res['setback_sources'], res['setbacks_m'])
v = json.loads(VILLA)
def look(rules, name):
    m = copy.deepcopy(v); m.setdefault('meta', {})['acs_plot_rules'] = rules
    print(name, '| boxes:', R.plot_input(rules))
    b1, a1 = P.check(m, rules, b) if P.check.__code__.co_argcount >= 3 else P.check(m, rules)
    print('   findings:', sorted({(x.get('code'), x.get('severity')) for x in b1 + a1}))
    try: print('   assumptions:', [str(t)[:120] for t in P.assumptions(rules)])
    except Exception as e: print('   assumptions', type(e).__name__)
look(res, 'today')
mk = copy.deepcopy(res); mk['street_source'] = 'read' if mk['street_source'] == 'user' else mk['street_source']
for k in ('setback_sources', 'street_width_sources'): mk[k] = {s: 'read' if x == 'user' else x for s, x in (mk.get(k) or {}).items()}
look(mk, 'B4 marks')
