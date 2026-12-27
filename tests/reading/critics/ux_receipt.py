import sys; sys.path.insert(0,'/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
import acs_plan_store as ST, sqlite3
st,ws,rep=admit(json.loads(VILLA),'فيلا فيها 4 غرف نوم ومجلس رجال.')
print('issues',blocks(rep),'can',rep['can_approve'])
from acs_plan_persisted_commands import execute_persisted_plan_command as run
import inspect
out=run(st,PROJECT,{'action':'approve','expected_head':ws.head,'confirmed':True,'acknowledge_concept_only':True},actor_id=ACTOR, verifier=S.existing_geometry_verifier)
print('approval keys', sorted(out['approval']))
inner=getattr(st,'store',None) or getattr(st,'_store',None) or st
def find(o,d=0):
    for v in vars(o).values():
        if isinstance(v,ST.SQLitePlanStore): return v
        if hasattr(v,'__dict__') and d<3:
            r=find(v,d+1)
            if r: return r
db=find(st); p=db.path if hasattr(db,'path') else [v for v in vars(db).values() if str(v).endswith('.sqlite3')][0]
con=sqlite3.connect(p); r=con.execute('select revision_id,approval_json from plan_approvals').fetchone(); d=json.loads(r[1]); print('stored keys',sorted(d))
d['accepted_differences']=[{'key':'0'*16,'said':'خمس غرف نوم','drawn':'4'}]
con.execute('update plan_approvals set approval_json=? where revision_id=?',(json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(',',':')),r[0])); con.commit()
w2=S.workspace(st,PROJECT,ACTOR); print('reloads with one more key:',w2.baseline==ws.head, w2.review(w2.head)['can_approve'])
