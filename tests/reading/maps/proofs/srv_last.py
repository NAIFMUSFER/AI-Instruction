import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from srv_quick import *
import acs_plot_rules as P, acs_self_heal as SH, acs_type_scopes as TS, acs_dwelling_zoning as Z
v = json.loads(VILLA)
def q(k, text, plot=None, **n):
    b, r = box(text, **n); code, out = quick(b, r, plot); print('==', k, '|', text, '\n   quick:', code, out[:300] if isinstance(out, str) else '', '| as_written ->', quick(b, r, plot, as_written=[out])[0] if code != 'ACCEPTED' else '')
    s, o = design(b, r); print('   designer:', s[:260])
S20 = dict(site_width_m=20, site_depth_m=30)
q('annex at a relative', 'فيلا دورين لعائلتي وملحق خالي على السطح أزعجنا.', level_count=2, **S20)
q('neighbour roof room', 'فيلا دورين لعائلة، والجار عنده غرفة شغالة بالسطح تكشف حوشنا.', level_count=2, **S20)
print('#### the zoning rule made hard by a sentence about another flat')
for t in ('فيلا سكنية لعائلة.', 'فيلا سكنية لعائلة. في شقة صاحبي المجلس عند المدخل ولم يعجبنا.', 'فيلا سكنية لعائلة. نوم الأولاد عند الجيران بعيد عن المدخل.'):
    m = copy.deepcopy(v)
    g = m['floors']['level_0']['rooms']
    # the majlis door moved away from the front door: a planning preference, never a fault
    bl, ad = [], []
    P._zoning(m, {'zoning_requested': P.zoning_requested(t), 'dwelling': P.VILLA}, bl, ad)
    print(t, '| hard', P.zoning_requested(t), '| blocks', [(x['code'], x['message'][:80]) for x in bl], '| advice', [x['code'] for x in ad])
print('#### a written edit on a saved plan')
for b, kind in (('مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان.', None), ('مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان.', 'office')):
    m = copy.deepcopy(v); m['meta'].pop('type', None)
    if kind: m['meta']['type'] = kind
    st = store(); ws = S.workspace(st, PROJECT, ACTOR); r = ws.propose(m, brief=b, requirements=[], expected_head=None, note='x')
    try: S.refuse_closed_head(ws); print(kind, 'edit allowed')
    except PlanError as e: print(kind, 'EDIT REFUSED', e.code, str(e)[:120])
print('#### a free repair held back by a pattern size')
rows = BC.extract('مجلس الرجال في بيت أهلي 6.5 × 5.4 م.')
print([(r['metric'], r['expected']) for r in rows], 'rooms the repairs may not touch without his yes:', SH._stated_rooms(v, rows, 'مجلس الرجال في بيت أهلي 6.5 × 5.4 م.'))
