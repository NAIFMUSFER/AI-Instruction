# -*- coding: utf-8 -*-
"""A written edit the new plan did not follow: what the review says; and the approval receipt with one more key."""
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()): 
    from ux_cases import *
import acs_brief_check as BC, acs_plan_store as ST, acs_workspace_service as SV
def edit(t,brief,text,cand=None):
    m=villa(); c=cand or villa()
    rows=BC.rows_for(H.rows_of(m,brief),brief)
    b,r,ch=BC.follow_chat_request(m,c,brief,rows,text)
    ws=PlanWorkspace(existing_geometry_verifier); rv=ws.propose(c,brief=b,requirements=r,expected_head=None,note='x'); rep=ws.review(rv.id)
    known={x.get('id'):x for x in r}
    print('\n##',t,'|',text,'\n  changes',ch,'\n  brief added:',b[len(brief):].strip()[:300])
    for i in SV.blocking_issues(rv.model,rep): print('  ISSUE',i['code'],known.get(i.get('requirement_id'),{}).get('source_id'),'| quote',repr(known.get(i.get('requirement_id'),{}).get('evidence'))[:120],'\n     ',i['message'][:260])
    for i in rep.get('advisories') or []:
        if 'تعديل' in str(i.get('message')): print('  note',i['code'],i['message'][:260])
B0='فيلا فيها 4 غرف نوم ومسبح ومجلس رجال.'
edit('beds not raised',B0,'زد غرف النوم إلى 5')
edit('pool not removed',B0,'احذف المسبح، ما عاد نبيه')
edit('majlis not widened',B0,'خل مجلس الرجال 8 × 6 م')
edit('room added not drawn',B0,'أضف غرفة سائق عند المدخل')
edit('window only, not drawn',B0,'كبر شباك المطبخ')
