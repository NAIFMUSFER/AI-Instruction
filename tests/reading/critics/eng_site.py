import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from eng_split import *
v = json.loads(VILLA); base = 'فيلا سكنية لعائلة.'
print({k: x for k, x in v['site'].items() if k != 'features'})
def site(gates=(), **k):
    m = copy.deepcopy(v); m['site'].update(k); m['site'].setdefault('features', []).extend(copy.deepcopy(list(gates))); return m
W, Dp = v['site']['w'], v['site']['d']
g_car = {'id': 'g1', 'kind': 'gate', 'name': 'بوابة سيارات', 'edge': 'S', 'offset': 5, 'width': 4}; g_ped = {'id': 'g2', 'kind': 'gate', 'name': 'بوابة مشاة', 'edge': 'S', 'offset': 10, 'width': 1.2}
cases = [
 ('a wall drawn, no gate at all', site(boundary_wall=True, boundary_wall_h=2.5)),
 ('a wall drawn with a gate at the corner / outside the land', site(boundary_wall=True, boundary_wall_h=2.5, gates=[dict(g_car, offset=W)])),
 ('a wall and its gates', site(boundary_wall=True, boundary_wall_h=2.5, gates=[g_car, g_ped])),
 ('the wall through the house', None),
]
m = site(boundary_wall=True, boundary_wall_h=2.5, gates=[g_car, g_ped])
for r in m['floors']['level_0']['rooms']: pass
shift = min(r['rect'][0] for r in m['floors']['level_0']['rooms'])
for t in m['floors'].values():
    for r in t['rooms']: r['rect'][0] = round(r['rect'][0] - shift, 3)
cases[3] = ('the house pushed onto the land line, the wall through it', m)
for name, mm in cases:
    for b in (base, base + ' مع سور حول الأرض.', base + ' مع سور حول الأرض بارتفاع 3 م.')[:3 if name == 'a wall and its gates' else 2]:
        print('==', name, '|', b); look(mm, b)
