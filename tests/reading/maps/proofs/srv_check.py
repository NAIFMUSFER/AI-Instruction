"""A right building against its brief: what the pattern-read rows do (acs_brief_check.check). Texts invented."""
import copy, json, sys
sys.path.insert(0, 'tests/remediation')
import acs_brief_check as BC, acs_agent_designer as D
def room(i, name, role, x, z, w, d, **k): return dict(id=i, name=name, role=role, rect=[x, z, w, d], **k)
def building(levels, site, feats=(), wall_h=3.2, typ='villa', rooms0=(), roomsN=None):
    b = {'meta': {'type': typ, 'name': 'x'}, 'wall_h': wall_h, 'site': {'w': site[0], 'd': site[1], 'features': list(feats)},
         'levels': [], 'floors': {}}
    for i in range(levels):
        t = 'G' if i == 0 else 'F%d' % i
        b['levels'].append({'index': i, 'template': t, 'id': t, 'name': 'الدور %d' % i, 'z': i*wall_h})
        b['floors'][t] = {'rooms': copy.deepcopy(list(rooms0 if i == 0 or roomsN is None else roomsN))}
    return b
def stalls(n, x=0): return [{'kind': 'parking', 'rect': [x + 2.5*i, 0, 2.5, 5.0]} for i in range(n)]
# every site row is x,z,w,d
G = [room('m', 'مجلس رجال', 'majlis', 5, 6, 6, 5), room('l', 'صالة', 'living', 11, 6, 6, 5), room('k', 'مطبخ', 'kitchen', 5, 11, 4, 4),
     room('b1', 'غرفة نوم رئيسية', 'master_bedroom', 9, 11, 4, 4), room('b2', 'غرفة نوم', 'bedroom', 13, 11, 4, 4)]
CASES = [
 ('old house land', 'فيلا من دور واحد. البيت الحالي على أرض 15 × 20 م وهو ضيق علينا، والأرض الجديدة أوسع بكثير.', building(1, (22, 28), rooms0=G)),
 ('land looked at', 'فيلا من دور واحد على أرض مساحتها 616 م². كنا نبحث عن أرض 25 × 30 م.', building(1, (22, 28), rooms0=G)),
 ('friend pool', 'استراحة من دور واحد مع مسبح، رأينا مسبحًا 6 × 12 م عند صديق ولا نحتاج أكبر من نصفه.', building(1, (22, 28), [{'kind': 'pool', 'rect': [6, 18, 3, 7]}], rooms0=G)),
 ('per flat parking', 'عمارة 3 أدوار، في كل دور شقتان، ولكل شقة موقفان.', None),
 ('visitor stalls', 'فيلا دورين مع غرفة سائق وموقفين، وللضيوف 4 مواقف خارج السور على الشارع.', building(2, (22, 28), stalls(2), rooms0=G+[room('d','غرفة سائق','driver_room',17,6,3,3)])),
 ('present majlis', 'فيلا دورين مع مجلس رجال. مجلسنا الحالي 4 × 5 م وصغير جدًا نريد أكبر منه بكثير.', building(2, (22, 28), rooms0=G)),
 ('neighbour setback', 'فيلا من دور أرضي وأول على أرض 18 × 25 م. الجار في الشمال ترك ارتداد 5 م من جهتنا.', building(2, (18, 25), rooms0=[dict(r, rect=[r['rect'][0]-2, r['rect'][1]-2]+r['rect'][2:]) for r in G])),
 ('brother front', 'فيلا من دورين على أرض 20 × 25 م. البلدية تسمح بارتداد 2 م من الجوانب وشقيقي ترك 6 م من الشارع وندم.', building(2, (20, 25), rooms0=[dict(r, rect=[r['rect'][0]-2, r['rect'][1]-3]+r['rect'][2:]) for r in G])),
 ('old clear height', 'مستودع جديد بدل القديم الذي كان ارتفاعه الصافي 12 م، نريد هنا 7 م صافي.', building(1, (60, 60), wall_h=8, typ='warehouse', rooms0=[room('h','صالة التخزين','storage',10,10,30,30)])),
 ('old forklifts', 'مستودع من دور واحد. عندنا 4 رافعات شوكية تعمل في الفرع القديم ولن ننقلها.', building(1, (60, 60), wall_h=8, typ='warehouse', rooms0=[room('h','صالة التخزين','storage',10,10,30,30)])),
 ('old house storeys', 'بيت شعبي أهدمه وكان من دور واحد، وأبني مكانه فيلا من 3 أدوار.', building(3, (22, 28), rooms0=G)),
 ('neighbour entrance', 'فيلا دورين والمدخل من الشرق، جارنا مدخله من الشمال على شارع 12 م.', None),
]
flat = lambda u, x: [room(u+'l','صالة','living',x,6,5,5,unit_id=u), room(u+'b','غرفة نوم','bedroom',x,11,5,4,unit_id=u)]
b = building(3, (30, 30), stalls(12), typ='apartments', rooms0=flat('A', 5)+flat('B', 10)); CASES[3] = CASES[3][:2] + (b,)
only = sys.argv[1:]
for name, brief, model in CASES:
    if model is None or (only and name not in only): continue
    rows = D.requirements_for(model, [], brief)
    try: found = BC.check(model, rows, brief)
    except Exception as e: print(name, 'ERR', type(e).__name__, e); continue
    print('==', name, '|', brief)
    print('  rows:', [(r['metric'], r.get('expected'), r.get('shown'), r.get('source_id')) for r in rows])
    for f in found[0]:
        row = next((r for r in rows if r.get('id') == f.get('requirement_id')), {})
        print('  BLOCK', f.get('metric') or row.get('metric'), '|', f.get('message'), '| accept press:', row.get('metric') in BC.ACCEPTABLE, '| judge key:', BC.judged_key(row) if row else f.get('key'))
    print('  other parts:', [len(x) if hasattr(x, '__len__') else x for x in found[1:]])
