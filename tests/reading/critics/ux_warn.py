# -*- coding: utf-8 -*-
"""His own free edit that breaks what he asked for: is he warned today, and after A2 as written?"""
import sys; sys.path.insert(0,'/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
T='فيلا فيها 4 غرف نوم ومسبح.'
st,ws,rep=admit(json.loads(VILLA),T); a=rep
m=json.loads(VILLA); m['site']['features']=[f for f in m['site']['features'] if f.get('role') not in('pool','deck')]
st2,ws2,b=admit(m,T)
print('today :',S.added_findings(a,b))
def a2(r): return dict(r,issues=[i for i in r['issues'] if i['code']!='REQUIREMENT_MISMATCH'],asked=[i for i in r['issues'] if i['code']=='REQUIREMENT_MISMATCH'])
print('A2    :',S.added_findings(a2(a),a2(b)))
print('card today:',[(x['code'],x.get('decision')) for x in S.blocking_list(ws2.get(ws2.head),b,every=True)])
