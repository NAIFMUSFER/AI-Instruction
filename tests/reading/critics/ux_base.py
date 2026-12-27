# -*- coding: utf-8 -*-
import sys; sys.path.insert(0,'/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
v=json.loads(VILLA)
if __name__=='__main__':
    print({k:v['site'].get(k) for k in ('w','d','street_side','street_sides')}, [(l['id'],l.get('kind'),l['template'],l.get('name')) for l in v['levels']])
    for t,f in v['floors'].items():
        print(t,[(r['id'],r.get('name'),r.get('role'),r['rect'][2:]) for r in f['rooms']])
    print([(f.get('role'),f.get('kind'),f.get('rect')) for f in v['site']['features']])
