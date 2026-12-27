import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
import acs_plot_rules as P
print('limits', P.ENTRY_MAJLIS_MAX_M, P.ENTRY_BEDROOM_MIN_M)
D = lambda e, o: {"id": "d%s%s" % (e, o), "edge": e, "offset": o, "width": 1.0, "height": 2.1}
room = lambda i, n, role, rect, doors: {"id": i, "name": n, "role": role, "rect": rect, "doors": doors, "windows": []}
# a one-storey house: front door W, a 16 m hall, the majlis at its far end (a layout that breaks no rule of its own)
m = {"meta": {"type": "villa"}, "site": {"w": 24, "d": 20}, "levels": [{"id": "L0", "index": 0, "template": "G"}],
     "floors": {"G": {"rooms": [room('hall', 'المدخل والموزع', 'entrance', [3, 8, 16, 2], [D('W', 1.0)]), room('maj', 'المجلس', 'majlis', [13, 3, 6, 5], [D('S', 5)]),
                                room('bed', 'غرفة نوم', 'bedroom', [9, 10, 5, 4], [D('N', 2.5)]), room('liv', 'الصالة', 'living', [3, 10, 6, 5], [D('N', 3)])]}}}
for t in ('فيلا سكنية لعائلة.', 'فيلا سكنية لعائلة. في شقة صاحبي المجلس عند المدخل ولم يعجبنا.'):
    bl, ad = [], []; P._zoning(m, {'zoning_requested': P.zoning_requested(t), 'dwelling': P.VILLA}, bl, ad)
    print(t, '| hard', P.zoning_requested(t), '| BLOCKS', [(x['code'], x['message'][:110]) for x in bl], '| advice', [x['code'] for x in ad])
