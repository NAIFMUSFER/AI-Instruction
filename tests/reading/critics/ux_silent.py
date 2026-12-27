# -*- coding: utf-8 -*-
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()): 
    from ux_cases2 import *
import acs_workspace_service as SV
def raw(name,m,text):
    ws=PlanWorkspace(existing_geometry_verifier); rows=H.rows_of(m,text)
    r=ws.propose(m,brief=text,requirements=rows,expected_head=None,note='x'); rep=ws.review(r.id)
    print('\n###',name,'|',text); print('  can_approve',rep['can_approve'],'rows',[(x['metric'],x.get('role') or x.get('space'),x['expected'],x.get('source_id')) for x in rows])
    for i in rep['issues']: print('  ISSUE',i['code'],str(i.get('message'))[:200])
    for i in rep.get('advisories') or []: print('  note ',i['code'],str(i.get('message'))[:200])
raw('W3',w,'مستودع مواد تنظيف فيه 4 أرصفة تحميل وارتفاعه الصافي 12 متر.')
raw('W5',w,'مستودع مواد تنظيف، والبضاعة توصل بتريلات طول 16 متر.')
raw('W6',w,'مستودع مواد تنظيف فيه رصيفين تحميل ومكتبين وغرفة حارس ودورة مياه.')
raw('9b',villa(),'فيلا فيها 4 غرف نوم ومكتب وغرفة ألعاب ونادي رياضي وسينما.')
raw('14b',villa(nopool),'فيلا فيها 4 غرف نوم ومسبح.')
