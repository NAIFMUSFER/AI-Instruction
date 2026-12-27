import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from nb_emul import *
# a wide description: how many asked lines can one design carry, and what the caps do to them
v = json.loads(VILLA)
b = 'فيلا سكنية لعائلة. المطبخ 6 × 7 م. الصالة 9 × 9 م. مجلس الرجال 9 × 9 م. مجلس النساء 9 × 9 م. غرفة النوم الرئيسية 9 × 9 م. أريد 7 غرف نوم و 12 حمامًا. مسبح 5 × 12 م. الارتداد الأمامي 9 م. سينما ومسجد ونادي رياضي وغرفة سائق. 6 مواقف. ارتفاع السور 5 م. مصعدين.'
on(); st, ws, rep = admit(v, b)
print('asked', len(rep.get('asked') or []), 'left in issues', [(i['code'], i['message'][:60]) for i in rep['issues']])
for i in rep.get('asked') or []: print('  ', i['asked'], i.get('requirement_id'), i['message'][:150])
S_list = S.blocking_list(ws.get(ws.head), rep, every=True)
print('decision marks (blocking_list as it stands):', [(x['message'][:40], x.get('decision')) for x in S_list])
off()
