import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from nb_emul import *
import acs_plot_rules as P
v = json.loads(VILLA)
print('== B4: who reads the mark "user" (plot block typed with nothing, setback only in his words)')
typed = P.validate_input({'streets': ['N']})
b = 'فيلا سكنية لعائلة على أرض 20 × 30 م. الارتداد الأمامي 6 م.'
rows = [r for r in D.requirements_for(v, (), b)]
form = [{'id': 'w', 'metric': 'site_width_m', 'expected': 20, 'source': 'requested', 'source_id': 'brief:form', 'confirmed': True, 'evidence': '20', 'label': 'x'}, {'id': 'd', 'metric': 'site_depth_m', 'expected': 30, 'source': 'requested', 'source_id': 'brief:form', 'confirmed': True, 'evidence': '30', 'label': 'y'}]
res = P.resolve(typed, b, form); print('  sources as resolved today:', res['setback_sources'], res['street_source'])
import acs_brief_reader as R
m = P.stamp(copy.deepcopy(v), res); print('  restored in the boxes on another device (plot_input):', R.plot_input(m['meta']['acs_plot_rules']))
marked = copy.deepcopy(res); marked['setback_sources'] = {k: ('read' if x == 'user' else x) for k, x in marked['setback_sources'].items()}
print('  after B4 (mark read):', R.plot_input(P.stamp(copy.deepcopy(v), marked)['meta']['acs_plot_rules']))
try: print('  summary today', str(P.summary(v, res))[:300]); print('  summary marked', str(P.summary(v, marked))[:300])
except Exception as e: print('  summary', type(e).__name__, e)
print('\n== a plan with no plot block, front setback in his words, two cars drawn: the 24 Dec case')
bb = 'فيلا سكنية لعائلة على شارع شمالي. الارتداد الأمامي 4 م.'
v['site']['features'] = [f for f in v['site']['features'] if f.get('role') != 'parking']
for f in v['floors'].values():
    for r in f['rooms']: r['rect'][1] = round(r['rect'][1] - 1.8, 3)
    for r in f['rooms']:
        for k in ('points',):
            pass
print('  drawn', BC.setbacks(v))
def notes():
    st, ws, rep = admit(v, bb); return [(a['code'], a['message'][:110]) for a in rep['issues'] + (rep.get('advisories') or []) if 'SETBACK' in str(a.get('code')) or 'ENVELOPE' in str(a.get('code')) or str(a.get('code')).startswith('PLOT_')]
print('  today ', notes())
real = P.resolve
def resolve(p, brief, *a, **k):
    out = real(p, brief, *a, **k); given = (p or {}).get('setbacks_m') or {}
    out['setback_sources'] = {s: ('read' if x == 'user' and given.get(s) is None else x) for s, x in out['setback_sources'].items()}
    return out
P.resolve = resolve; print('  marked', notes()); P.resolve = real
print('\n== the approval command: an unknown field of a new page on the old server; a second approval')
import acs_plan_commands as C
st, ws, rep = admit(v, 'فيلا سكنية لعائلة.')
cmd = {'action': 'approve', 'expected_head': ws.head, 'confirmed': True, 'acknowledge_concept_only': True, 'acknowledge_unmet': ['a'*16]}
f = next(getattr(C, n) for n in dir(C) if n.startswith('execute'))
try: r = f(ws, cmd, actor_id='x'); print('  old server, new field:', r['approval']['scope'])
except TypeError as e: import inspect; print(inspect.signature(f)); 
except PlanError as e: print('  refused', e.code)
