# -*- coding: utf-8 -*-
"""The free button «أنشئ نسخة بالمقاسات الصافية المطلوبة» when the size line is no longer in review()['issues'].
Emulates A2 by moving words' rows from issues to asked in PlanLockWorkspace.review, on the real service command."""
import sys; sys.path.insert(0,'/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
import acs_plan_lock_binding as LB
T='فيلا فيها 4 غرف نوم ومجلس رجال 7 × 5.4 م صافي.'
st,ws,rep=admit(json.loads(VILLA),T); print('now:',[(i['code'],i['message'][:90]) for i in rep['issues']])
def press(st,ws):
    try:
        out=S.clear_sizes_version(st,PROJECT,ACTOR,{'action':'clear_sizes','expected_head':ws.head,'confirmed':True}); return 'version '+str(out.get('head') or out.get('revision_id'))[:12]
    except PlanError as e: return 'REFUSED %s %s'%(e.code,str(e)[:200])
print('press today      ->',press(st,ws))
st,ws,rep=admit(json.loads(VILLA),T)
old=LB.PlanLockWorkspace.review
def review(self,rid):
    r=old(self,rid); r=dict(r); rows={x.get('id'):x for x in json.loads(self.get(rid).requirements_json)}
    r['asked']=[i for i in r['issues'] if i['code']=='REQUIREMENT_MISMATCH']; r['issues']=[i for i in r['issues'] if i not in r['asked']]
    return r
LB.PlanLockWorkspace.review=review
print('press after A2   ->',press(st,ws))
