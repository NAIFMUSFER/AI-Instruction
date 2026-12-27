import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
v = json.loads(VILLA)
print(v['meta'].get('type'), v['site'].get('w'), v['site'].get('d'), [l.get('id') for l in v['levels']], [f.get('kind') for f in v['site'].get('features', [])])
for t, f in v['floors'].items(): print(t, [(r['name'], r['rect']) for r in f['rooms']][:14])
st, ws, rep = admit(v, 'فيلا سكنية لعائلة.')
print(rep['can_approve'], blocks(rep)); print(approve(ws))
