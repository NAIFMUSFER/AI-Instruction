import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
import warehouse_planning as W
def wh(court, docks=2, height=7.5):
    """50 x 60 land, a 40 x 30 one-storey warehouse with its dock wall to the south, ``court`` metres of yard in front."""
    room = lambda i, n, r, role, **k: dict({"id": i, "name": n, "role": role, "rect": [r[0] + 5, r[1] + 8, r[2], r[3]], "doors": [], "windows": []}, **k)
    bw, bd = 40, 30
    rooms = [room('hall', 'صالة التخزين', [0, 0, bw, bd - 8], 'storage', doors=[{"edge": "N", "offset": 5, "width": 1.0, "height": 2.1}, {"edge": "N", "offset": 35, "width": 1.0, "height": 2.1}], windows=[]),
             room('load', 'منطقة التحميل', [0, bd - 8, bw, 8], 'loading', docks=[{"edge": "S", "count": docks, "offset": 10, "width": 3.0, "height": 3.0, "pitch": 5}] if docks > 1 else [{"edge": "S", "count": 1, "offset": 10, "width": 3.0, "height": 3.0}],
                  doors=[{"edge": "S", "offset": 2, "width": 1.0, "height": 2.1}])]
    return {"meta": {"type": "warehouse", "name": "مستودع"}, "wall_h": height, "site": {"w": 50, "d": court + bd + 8},
            "levels": [{"id": "L0", "index": 0, "template": "G", "elevation": 0}], "floors": {"G": {"rooms": rooms}}}
def rows(brief, m):
    out = []
    for k, n in (('site_width_m', m['site']['w']), ('site_depth_m', m['site']['d'])):
        out.append({"id": k, "metric": k, "expected": n, "source": "requested", "source_id": "brief:form", "confirmed": True, "evidence": k, "source_span": {"start": 0, "end": 1}})
    return out
mm = wh(14); print('is warehouse', W.is_warehouse(mm), 'site', W._site(mm), 'court', W.court_depth(mm['floors']['G']['rooms'][1], 'S', W._site(mm)), 'site_is_building', W.site_is_building(rows('x', mm)))
print('lengths', W.ARTICULATED_TRUCK_M, W.RIGID_TRUCK_M)
m = wh(14)
for b in ('مستودع مواد تنظيف توزّع بدينات.', 'مستودع مواد تنظيف توزّع بدينات. عند جارنا تريلات تسد الشارع.', 'مستودع مواد تنظيف.', 'مستودع مواد تنظيف توزّع بلوري. مستودعنا القديم كان فيه 6 أرصفة تحميل.', 'مستودع مواد تنظيف توزّع بدينات. ولدى الجار 3 أبواب شاحنات.'):
    r = rows(b, m) + BC.extract(b)
    print('==', b); print('   truck', W.trucks(b)['kind'], '| read rows', [(x['metric'], x['expected']) for x in BC.extract(b)])
    print('   warehouse blocks', [(f['code'], f['severity'], f['message'][:150]) for f in W.blocking_findings(m, b, r)])
    print('   brief check blocks', [f['message'][:130] for f in BC.check(m, r, b)[0]])
