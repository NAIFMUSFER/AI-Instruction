import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from eng_split import *
import hashlib
v = json.loads(VILLA); base = 'فيلا سكنية لعائلة. '
def pool(m):
    m = copy.deepcopy(m); m['site'].setdefault('features', []).append({'id': 'pool1', 'kind': 'pool', 'name': 'مسبح', 'rect': [12, 1, 6, 3.5]}); return m
print('land', v['site']['w'], v['site']['d'], 'features', [(f.get('kind'), f.get('name'), f.get('rect')) for f in v['site'].get('features', [])])
B_ = [ # (what is wrong, the building, his words)
 ('pool ruled out, drawn', pool(v), 'بدون مسبح.'),
 ('pool ruled out in dialect, drawn', pool(v), 'ما نبي مسبح ابدا.'),
 ('pool ruled out at the end of a list, drawn', pool(v), 'نبي حديقة ومجلس كبير، والمسبح لا داعي له.'),
 ('pool ruled out by a reason, drawn', pool(v), 'عندي أطفال صغار فلا أريد أي مسبح في البيت.'),
 ('basement asked, none', v, 'مع قبو.'),
 ('lift ruled out, drawn', v, 'بدون مصعد.'),
 ('maid room ruled out, drawn', v, 'بدون غرفة خادمة.'),
 ('annex ruled out, drawn', v, 'بدون ملحق.'),
 ('two storeys only, an annex drawn', v, 'دورين فقط ولا شيء فوقهما.'),
 ('no third storey, drawn', v, 'بدون دور ثالث.'),
 ('kitchen smaller than he wrote', v, 'المطبخ 6 × 5 م.'),
 ('women majlis smaller, a minimum', v, 'مجلس النساء لا يقل عن 8 × 6 م.'),
 ('majlis area', v, 'مجلس الرجال 60 متر مربع.'),
 ('bedrooms: five asked, four drawn', v, 'خمس غرف نوم.'),
 ('every bedroom with its bathroom', v, 'كل غرفة نوم لها حمام خاص، وست غرف نوم.'),
 ('three stalls asked', v, '3 مواقف سيارات داخل الأرض.'),
 ('land larger than drawn', v, 'الأرض 25 × 30 م.'),
 ('guests from the east', v, 'مدخل الضيوف من الشرق.'),
 ('setback of 6 m at the back', v, 'الارتداد الخلفي 12 م.'),
 ('kitchen must be apart from the hall', v, 'المطبخ مغلق ومفصول عن الصالة ولا يفتح عليها.'),
 ('majlis by the entrance and bedrooms far from guests', v, 'غرف النوم بعيدة عن مدخل الضيوف.'),
 ('ceiling height', v, 'ارتفاع الصالة 6 م صافي بدورين مفتوحة.'),
 ('a safe room for the grandmother on the ground floor', v, 'غرفة نوم للجدة في الدور الأرضي.'),
 ('ten stalls written in words', v, 'عشرة مواقف.'),
 ('no windows to the north neighbour', v, 'بدون نوافذ على الجار الشمالي.'),
]
tab = {}
seen = {}
for what, m, t in B_:
    ws, rep, held, ask = look(m, base + t, show=False)
    if rep is None: print('?? ', what); continue
    state = 'HELD' if held else 'ASKED' if ask else 'SILENT'
    tab[state] = tab.get(state, 0) + 1
    rows = json.loads(ws.get(ws.head).requirements_json)
    print('%-6s %-48s «%s» %s' % (state, what, t, [(i['code'], str(i['message'])[:150]) for i in held + ask] or [(r['metric'], r.get('expected')) for r in rows]))
print(tab)
print('\n#### the key of A1 (code + requirement_id + room_ref + message) on two different plans')
def keys(m, t):
    ws, rep, held, ask = look(m, base + t, show=False)
    return {hashlib.sha256((str(i.get('code')) + str(i.get('requirement_id')) + str(i.get('room_ref')) + str(i.get('message'))).encode()).hexdigest()[:16]: i['message'][:90] for i in ask}
small, big = pool(v), pool(v)
big['site']['features'][-1]['rect'] = [2.5, 0.5, 15, 5]; big['floors']['level_1']['rooms'][2]['name'] = 'غرفة نوم أخرى'
print('small pool', keys(small, 'بدون مسبح.')); print('a pool of 75 m2 elsewhere, another plan', keys(big, 'بدون مسبح.'))
