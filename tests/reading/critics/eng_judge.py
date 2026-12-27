import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from eng_split import *
import acs_brief_judge as J
v = json.loads(VILLA); b = 'فيلا سكنية لعائلة. المطبخ 6 × 5 م.'
ws, rep, held, ask = look(v, b, show=False); rows = json.loads(ws.get(ws.head).requirements_json); m = ws.get(ws.head).model
row = next(r for r in rows if r['metric'] == 'stated_room_size_m')
print('row', {k: row.get(k) for k in ('metric', 'sides', 'bound', 'basis', 'proposed', 'source_id')})
said = BC.check(m, rows, b)[0][0]['message']
def after(all_rows):
    old = BC._READ_METRICS
    if all_rows: BC._READ_METRICS = old + ('stated_room_size_m', 'stated_room_area_m2', 'stated_plot_m', 'level_count')
    try:
        k = BC.judged_key(row, said); mm = copy.deepcopy(m)
        # the message the judge is shown is the one kept with the key
        for cand in (said, BC._mismatch(row, BC._measure(m, row, set(), b)[1] + BC.STALL_FIX)['message']):
            mm['meta'][BC.JUDGED_KEY] = {'v': 1, 'demands': [], 'misread': [{'key': k, 'said': cand, 'why': 'قصد مساحة المطبخ مع المستودع'}]}
            bl, adv = BC.check(mm, rows, b)
            print('all rows judged' if all_rows else 'today', '| key', bool(k), '| blocking', [x['message'][:80] for x in bl], '| told', [x['message'][:140] for x in adv if 'المطبخ' in x['message']])
    finally: BC._READ_METRICS = old
after(False); after(True)
print('\n#### a pool ruled out in words the patterns miss')
for t in ('والمسبح لا داعي له.', 'المسبح ما له لزوم عندنا.', 'نبي حوش كبير بدل المسبح.', 'شيلوا المسبح من التصميم.', 'لا مسبح.', 'المسبح: لا.', 'من غير مسبح ولا نافورة.', 'ألغوا فكرة المسبح.', 'أكره المسابح في البيوت.', 'المسبح غير مطلوب.'):
    ws, rep, held, ask = look(v, 'فيلا سكنية لعائلة. ' + t, show=False)
    print('«%s»' % t, 'can_approve today', rep['can_approve'], '| asked', len(ask), '| told about the pool', [a['message'][:110] for a in rep.get('advisories') or [] if 'مسبح' in a['message']])
