import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from srv_zoning import *
import acs_villa_program as VP
g = m['floors']['G']['rooms']
g += [room('kit', 'المطبخ', 'kitchen', [9.5, 5, 3, 3], [D('S', 1)]), room('st', 'مخزن', 'storage', [9.5, 2, 3, 3], [D('W', 1)]), room('w1', 'غرفة', 'living', [6.5, 2, 3, 6], [D('S', 1)]), room('ens', 'حمام غرفة النوم', 'bathroom', [9, 14, 3, 2], [D('N', 1)])]
for t in ('فيلا سكنية لعائلة.', 'فيلا سكنية لعائلة. بيت أهلي فيه حمام ضيوف عند المدخل، ومطبخه على واجهة خارجية. وفي شقة صاحبي المجلس عند المدخل.'):
    try:
        bl, ad = VP.check(m, t, [])[:2]
        print(t, '\n   BLOCKS', [(x['code'], x['message'][:90]) for x in bl if x['code'] in ('VILLA_GUEST_WC_MISSING', 'VILLA_KITCHEN_INTERIOR', 'VILLA_MAJLIS_FAR')], '\n   advice', [x['code'] for x in ad if x['code'] in ('VILLA_GUEST_WC_MISSING', 'VILLA_KITCHEN_INTERIOR', 'VILLA_MAJLIS_FAR')])
    except TypeError as e: print(e)
