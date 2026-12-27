# B2: a typed storey count beside words that say the same and an annex too. The building is right (2 storeys + annex).
import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from eng_orders import *
print('\n#### B2 twin')
v = json.loads(VILLA)
for b in ('فيلا دورين وملحق علوي.', 'فيلا دورين وملحق علوي وغرفة غسيل في السطح.', 'فيلا دورين مع قبو وملحق.'):
    m = copy.deepcopy(v)
    for nm, rows, bb in (('words only (today: the typed 2 is dropped)', [], b), ('typed 2 kept as brief:form (B2)', [form('level_count', 2, 'عدد الأدوار 2')], b + '\nعدد الأدوار 2')):
        d = doubts(bb, rows)
        try: st, ws, rep = admit(m, bb, rows)
        except PlanError as e: print(b, '|', nm, '| doubts', d, '| ADMIT', e.code, str(e)[:160]); continue
        print(b, '|', nm, '| doubts', d, '|', [(r['metric'], r.get('source_id'), r.get('expected')) for r in json.loads(ws.get(ws.head).requirements_json)], '|', rep['can_approve'], blocks(rep))
