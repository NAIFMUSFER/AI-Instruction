import copy, json, sys, tempfile, uuid
from pathlib import Path
sys.path.insert(0, 'tests/remediation')
import acs_designer_workspace as DW, acs_workspace_service as S, acs_brief_check as BC, acs_agent_designer as D
from acs_plan_review import PlanError
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from test_designer_reimport import Store
from test_workspace_job_lifecycle import ACTOR, PROJECT
from designer_fake_api import VILLA as _V
_m = json.loads(_V)
for _f in _m['site']['features']:
    if _f.get('role') == 'parking': _f['rect'][3] = 5.5      # two whole 2.6 x 5.5 m stalls (the fixture's are 5.3 deep)
VILLA = json.dumps(_m, ensure_ascii=False).encode()
def store():
    d = tempfile.mkdtemp(dir='/home/user/wt/tmp')
    db = SQLitePlanStore(Path(d) / 'p.sqlite3'); db.create_project(PROJECT, owner_id=ACTOR)
    return Store(db)
def admit(building, brief, requirements=(), judge=None, correct=None, **command):
    st = store()
    row = {"id": str(uuid.uuid4()), "project_id": PROJECT, "created_by": ACTOR, "state": "RUNNING", "expected_head": None,
           "resume_command": dict({"action": "design", "brief": brief, "requirements": list(requirements)}, **command),
           "checkpoint": {"kind": "designer", "session_id": "sesn_1"}}
    out = DW.admit(st, PROJECT, ACTOR, row, copy.deepcopy(building), correct=correct, judge=judge)
    ws = S.workspace(st, PROJECT, ACTOR)
    return st, ws, ws.review(ws.head)
def approve(ws):
    try:
        ws.approve(ws.head, expected_head=ws.head, actor_label='x', confirmed=True, acknowledge_concept_only=True); return 'APPROVED'
    except PlanError as e: return 'REFUSED %s %s' % (e.code, str(e)[:120])
def blocks(rep): return [(i.get('code'), i.get('requirement_id'), str(i.get('message'))[:230]) for i in rep['issues']]
