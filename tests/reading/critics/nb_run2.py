"""Runs one suite with A1-A3 emulated: python3 nb_run.py <suite.py> [off]"""
import sys, json, hashlib, runpy, os
sys.path.insert(0, os.getcwd()); sys.path.insert(0, 'tests/remediation')
suite = sys.argv[1]; on = len(sys.argv) < 3
import acs_plan_review as PR, acs_plan_lock_binding as LB, acs_brief_check as BC, acs_workspace_service as S
HOLDS = {'brief:form', 'brief:selected-option', 'brief:program', 'brief:villa-program', 'review:owner', 'designer:building'}
_review, _bi, _bl, _appr = PR.PlanWorkspace.review, S.blocking_issues, S.blocking_list, PR.PlanWorkspace.approve
def key(i): return hashlib.sha256('|'.join(str(i.get(k) or '') for k in ('code', 'requirement_id', 'room_ref', 'message')).encode()).hexdigest()[:16]
def review(self, rid):
    rep = _review(self, rid); rev = self.get(rid)
    raw = json.loads(rev.requirements_json)
    rows = {r.get('id'): r for r in BC.rows_for(raw, rev.brief) if isinstance(r, dict)}
    rows.update({r.get('id'): r for r in BC.current_rows(raw, rev.brief) if isinstance(r, dict)})
    def words(i):       # only rows the word reader made: a row a suite writes by hand with no source stays held
        c, q = str(i.get('code')), i.get('requirement_id'); r = rows.get(q)
        if c == 'REQUIREMENT_MISMATCH': return q == BC.FLEET_ID or isinstance(r, dict) and r.get('source_id') in ('brief:text', 'chat:edit')
        return c.startswith(('UNASKED_','SITE_BOUNDARY','SITE_GATES','SITE_STALL_COUNT','WAREHOUSE_DOCKS_FEWER','PLOT_ZONING_','VILLA_MAJLIS_FAR','VILLA_GUEST_WC_MISSING','VILLA_KITCHEN_INTERIOR')) and bool(rev.brief) and not any(isinstance(r, dict) and r.get('source_id') == 'brief:villa-program' for r in raw)
    if on is False: return rep
    asked = [dict(i, asked=key(i)) for i in rep['issues'] if words(i)]
    if not asked: return rep
    kept = [i for i in rep['issues'] if not words(i)]
    rep = dict(rep, issues=kept, asked=asked, scopes=dict(rep['scopes']))
    if not any(i.get('code') == 'REQUIREMENT_MISMATCH' or i.get('scope') == 'program' for i in kept): rep['scopes']['program'] = 'PASS'
    ok = lambda k: rep['scopes'][k] == 'PASS' or rep.get('transcription') and k in ('topology', 'vertical_circulation') and rep['scopes'][k] == 'NOT_VERIFIED'
    rep['can_approve'] = not kept and all(ok(k) for k in ('rectangular_geometry', 'program', 'topology', 'vertical_circulation'))
    return rep
def approve(self, rid, **k):
    if self.review(rid).get('asked') and rid not in self._approvals: raise PR.PlanError('UNMET_ACKNOWLEDGEMENT_REQUIRED', 'x')
    return _appr(self, rid, **k)
if on:
    PR.PlanWorkspace.review, PR.PlanWorkspace.approve = review, approve
    S.blocking_issues = lambda m, r: _bi(m, dict(r, issues=list(r.get('issues') or []) + list(r.get('asked') or [])))
sys.argv = [suite]
runpy.run_path(suite, run_name='__main__')
