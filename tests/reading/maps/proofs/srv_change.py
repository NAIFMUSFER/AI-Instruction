import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
v = json.loads(VILLA); base = 'فيلا سكنية لعائلة. '
def rooms(m): return {(t, r['id']): r for t, f in m['floors'].items() for r in f['rooms']}
_, w0, _ = admit(v, base); plain = rooms(w0.get(w0.head).model)
for t in ('مجلس بيت أخي جداره الخارجي منحني وأعجب الضيوف.', 'في بيت عمي صالة بجدار مائل ولا نحبه.', 'خالي عمل نافذة بارزة في غرفة النوم.', 'غرفة النوم الرئيسية في شقتنا 6 × 5 م.', 'مطبخ أهلي 5.2 × 4 م.', 'مجلسنا الحالي 7 × 6 م.'):
    corr = []
    def correct(*a, **k): corr.append((a, k)); return None
    try: _, ws, rep = admit(v, base + t)
    except PlanError as e: print('==', t, 'ADMIT', e.code, str(e)[:150]); continue
    m = ws.get(ws.head).model; now = rooms(m)
    diff = [(k, {x: now[k].get(x) for x in now[k] if now[k].get(x) != plain.get(k, {}).get(x)}) for k in now if now[k] != plain.get(k)]
    rows = json.loads(ws.get(ws.head).requirements_json)
    print('==', t, '| rows', [(r['metric'], r.get('expected'), r.get('proposed')) for r in rows], '\n   can approve', rep['can_approve'], [x[2][:140] for x in blocks(rep)][:2])
    print('   rooms changed:', json.dumps(diff, ensure_ascii=False)[:420])
    a0 = set(w0.get(w0.head).model['meta'].get('assumptions') or []); print('   new assumption lines:', [x[:200] for x in (m['meta'].get('assumptions') or []) if x not in a0][:3])
