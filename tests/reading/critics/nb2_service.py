import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from nb_emul import *
v = json.loads(VILLA); fam = 'فيلا سكنية لعائلة. '
rooms = [(t, r['id'], r.get('name'), r.get('type'), r['rect']) for t, f in v['floors'].items() for r in f['rooms']]
print('rooms', [(x[0], x[1], x[2], x[4]) for x in rooms][:40])
def show(rep): return 'can_approve=%s issues=%s asked=%s' % (rep['can_approve'], [(i['code'], i.get('requirement_id')) for i in rep['issues']], [(i['code'], i.get('requirement_id'), i['message'][:70]) for i in rep.get('asked') or []])
print('\n== 1. what the page is given (view) for a design that misses a size, a setback, a storey he ruled out')
for t in ('المطبخ 6 × 7 م.', 'أريد 7 غرف نوم.', 'بدون ملحق علوي.', 'الارتداد الأمامي 9 م.'):
    for name, sw in (('today', off), ('as written', on)):
        sw(); st, ws, rep = admit(v, fam + t)
        vw = S.view(st, PROJECT, ACTOR)
        nf = [f for f in vw['review_findings'] if f.get('severity') != 'advisory']
        print(t, '|', name, '|', show(rep)[:300], '\n     review_findings that are not advisory:', [(f['code'], [k for k in ('accept_design_value', 'room_size', 'accept_room', 'answer') if f.get(k)]) for f in nf], '| packet can_approve_concept', vw.get('authority', {}).get('can_approve_concept'))
print('\n== 2. clear_sizes_version for a size he wrote')
for name, sw in (('today', off), ('as written', on)):
    sw(); st, ws, rep = admit(v, fam + 'المطبخ 6 × 7 م.')
    try: r = S.clear_sizes_version(st, PROJECT, ACTOR, {'action': 'clear_sizes_version', 'expected_head': ws.head, 'confirmed': True}); out = 'made a version'
    except PlanError as e: out = e.code + ' ' + str(e)[:90]
    except Exception as e: out = type(e).__name__ + str(e)[:100]
    print(name, out)
print('\n== 3. an edit that loses what he wrote: added_findings / edit_warnings')
for name, sw in (('today', off), ('as written', on)):
    sw(); b = fam + 'أريد مسبح.'
    st, ws, rep = admit(v, b); a = ws.review(ws.head)
    m = ws.get(ws.head).model
    m['site']['features'] = [f for f in m['site'].get('features', []) if f.get('role') != 'pool' and f.get('type') != 'pool']
    rev = ws.propose(m, brief=b, requirements=json.loads(ws.get(ws.head).requirements_json), expected_head=ws.head, note='x')
    z = ws.review(rev.id)
    print(name, 'before', show(a)[:120], '| after', show(z)[:220], '| edit_warnings', S.added_findings(a, z))
off()
