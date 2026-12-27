import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from nb_emul import *
import acs_dwelling_zoning as Z, acs_plot_rules as P, acs_shape_apply as SA
v = json.loads(VILLA); fam = 'فيلا سكنية لعائلة. '
off()
print('== 1. what the designer is told by his own checks in the sandbox (acs_dwelling_zoning.check(b, brief), README: a blocking finding is a defect to fix)')
for t in ('بيت أخي بدون ملحق.', 'بيتنا الحالي بدون ملحق علوي وندمنا.', 'فيلا من دورين مثل بيت جارنا.', 'جارنا بنى دورًا واحدًا فقط.'):
    b, _ = Z.check(copy.deepcopy(v), fam + t); print(' ', t, [(i['code'], str(i.get('message') or i.get('detail') or i)[:160]) for i in b if str(i['code']).startswith('UNASKED')])
print('\n== 2. B4 as written: a read setback marked "read" instead of "user" (consumers compare == "user")')
b = 'فيلا سكنية لعائلة على أرض 20 × 30 م. الارتداد من الشمال 7 م.'
real = P._from_brief
def show(tag):
    st, ws, rep = admit(v, b); 
    print(' ', tag, '| issues', [(i['code'], i['message'][:60]) for i in rep['issues']], '| plot notes', [(a['code'], a['message'][:80]) for a in rep.get('advisories') or [] if str(a.get('code')).startswith('PLOT')][:4])
show('today')
res = P.resolve
def resolve(p, brief, *a, **k):
    out = res(p, brief, *a, **k); typed = p if isinstance(p, dict) else {}
    out['setback_sources'] = {s: ('read' if x == 'user' and (typed.get('setbacks_m') or {}).get(s) is None else x) for s, x in out['setback_sources'].items()}
    return out
P.resolve = resolve; show('B4 marks only'); P.resolve = res
print('\n== 3. a shape (bay) that breaks a words row: does apply_shapes keep it')
for name, sw in (('today', off), ('as written', on)):
    sw(); n0 = SA._notes(v, fam + 'أريد 7 غرف نوم.', D.requirements_for(v, (), fam + 'أريد 7 غرف نوم.'))
    print(' ', name, 'notes seen by the shape step:', [k for k in n0 if k[0] == 'REQUIREMENT_MISMATCH'])
print('\n== 4. the free en-suite step (pull_ensuite) needs the count in _blocking to fall')
import acs_ensuite_repair as E
for name, sw in (('today', off), ('as written', on)):
    sw(); b = fam + 'أريد 7 غرف نوم بحماماتها.'; print(' ', name, 'pull_ensuite base', dict(E._blocking(v, b, D.requirements_for(v, (), b)) or {}))
off()
print('\n== 5. an approved version and the keys')
on(); st, ws, rep = admit(v, fam + 'أريد 7 غرف نوم.')
print('  first', approve(ws)); r = ws.review(ws.head); print('  the approved version still carries asked:', len(r.get('asked') or []), 'approved', ws.approved(ws.head) if hasattr(ws, 'approved') else None)
import acs_plan_store as PS
rc = ws._approval_receipts[ws.head]; print('  receipt fields stored:', sorted(PS.approval_document(rc)))
off()
print('\n== 6. ready example whose stored words the plan misses: opened by whom?')
