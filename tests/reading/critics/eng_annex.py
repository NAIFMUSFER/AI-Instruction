import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from eng_split import *
v = json.loads(VILLA)
base = 'فيلا سكنية لعائلة.'
no = copy.deepcopy(v)
no['floors']['level_2']['rooms'] = [r for r in no['floors']['level_2']['rooms'] if r['role'] not in ('stairs', 'elevator')]
land = next(r for r in no['floors']['level_2']['rooms'] if r['id'] == 'level_2_landing')
for t, m in (('annex with its stair', v), ('annex with NO stair and no lift', no)):
    for b in (base, base + ' بدون ملحق.'):
        print('==', t, '|', b); look(m, b)
# the same as a basement he ruled out, drawn with no way down
bas = copy.deepcopy(v)
bas['floors']['level_b'] = {'rooms': [{'id': 'b_store', 'name': 'مستودع القبو', 'role': 'storage', 'rect': [8.8, 6, 6, 5], 'doors': [{'edge': 'S', 'offset': 2, 'width': 1.0, 'height': 2.1}], 'windows': []},
                                      {'id': 'b_hall', 'name': 'موزع القبو', 'role': 'corridor', 'rect': [8.8, 11, 6, 2], 'doors': [], 'windows': []}]}
bas['levels'].insert(0, {'id': 'LB', 'index': -1, 'name': 'القبو', 'template': 'level_b', 'elevation': -3.4})
for b in (base, base + ' بدون قبو.'):
    print('== basement with NO stair |', b); look(bas, b)
