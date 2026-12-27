# orders no design can meet: what the start says today, and after B1 taken literally (typed against typed)
import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
HOLD = {'brief:form', 'brief:selected-option', 'brief:program', 'brief:villa-program', 'review:owner', 'designer:building'}
def form(metric, n, said):
    return {'id': 'f_' + metric, 'metric': metric, 'expected': n, 'source': 'requested', 'source_id': 'brief:form', 'confirmed': True, 'evidence': said}
def start(brief, typed=(), **kw):
    try: DW.held_rows(dict({'action': 'design_rows', 'brief': brief}, **({'requirements': list(typed)} if typed else {}), **kw)); return 'starts'
    except PlanError as e: return '%s: %s' % (e.code, str(e)[:230])
def doubts(brief, typed=()):
    d = []; DW.held_rows(dict({'action': 'design_rows', 'brief': brief, 'as_written': True}, **({'requirements': list(typed)} if typed else {})), d); return [c for c, _ in d]
orders = [
 ('rooms larger than the land, all in words', 'فيلا دور واحد على أرض 8 × 10 م، فيها مجلس 6 × 7 م وصالة 6 × 8 م وغرفة نوم رئيسية 5 × 6 م ومطبخ 4 × 5 م.', ()),
 ('the same, land and storeys typed', 'فيلا فيها مجلس 6 × 7 م وصالة 6 × 8 م وغرفة نوم رئيسية 5 × 6 م ومطبخ 4 × 5 م.\nعرض الأرض 8 م\nعمق الأرض 10 م\nعدد الأدوار 1', 'typed'),
 ('two storeys, four large rooms each', 'بيت دورين على أرض 9 × 12 م، مجلس رجال 8 × 9 م ومجلس نساء 8 × 8 م وصالة 9 × 9 م وغرفتين نوم كل وحدة 7 × 7 م.', ()),
 ('setbacks leave nothing', 'فيلا دورين على أرض 10 × 15 م والارتداد 5 م من كل الجهات.', ()),
 ('setbacks leave nothing, land typed', 'فيلا والارتداد 5 م من كل الجهات.\nعرض الأرض 10 م\nعمق الأرض 15 م\nعدد الأدوار 2', 'typed'),
 ('a hall longer than the land', 'مستودع دور واحد على أرض 20 × 25 م وصالة تخزين 30 × 40 م.', ()),
 ('a hall longer than the land, no storeys said', 'مستودع على أرض 20 × 25 م وصالة تخزين 30 × 40 م.', ()),
 ('one room wider than the land', 'استراحة على أرض 10 × 20 م وفيها مجلس 12 × 9 م.', ()),
 ('areas over the land', 'مكتب دور واحد على أرض 10 × 10 م، قاعة اجتماعات 60 م2 وصالة موظفين 80 م2.', ()),
]
import re
for name, b, t in orders:
    typed = []
    if t:
        for m, p in (('site_width_m', r'عرض الأرض (\d+) م'), ('site_depth_m', r'عمق الأرض (\d+) م'), ('level_count', r'عدد الأدوار (\d+)')):
            x = re.search(p, b)
            if x: typed.append(form(m, int(x[1]), x[0]))
    read = D.requirements_for(None, DW.stated_requirements(copy.deepcopy(typed), b) if typed else [], b)
    print('==', name, '|', b.replace('\n', ' / '))
    print('   rows', [(r['metric'], r.get('source_id'), r.get('expected') or r.get('sides'), r.get('sides')) for r in read][:9])
    print('   today, designer :', start(b, typed)); print('   doubts shown for one press today:', doubts(b, typed))
    hold = [r for r in read if r.get('source_id') in HOLD]
    print('   B1 typed-with-typed: fit_refusal ->', DW.fit_refusal(b, hold)); print('   B1 with the setbacks/rooms of the words left out of the text too ->', DW.fit_refusal('', hold))
print('\ntyped 2 storeys + an annex in the words')
b = 'فيلا لعائلة وفيها ملحق علوي بغرفة.\nعدد الأدوار 2'
t = [form('level_count', 2, 'عدد الأدوار 2')]
print(start(b, t)); print(doubts(b, t))
v = json.loads(VILLA)
print([l['name'] for l in v['levels']])
for tt, rows in (('typed 2 and the annex drawn', t), ('the count read from words', [])):
    try:
        st, ws, rep = admit(v, b, rows); print(tt, [(r['metric'], r.get('source_id'), r.get('expected')) for r in json.loads(ws.get(ws.head).requirements_json)], rep['can_approve'], blocks(rep))
    except PlanError as e: print(tt, 'ADMIT', e.code, str(e)[:200])
