"""Emulates A1-A3 of STEP1.md AS WRITTEN, on the code of /home/user/wt/r1 (nothing there is edited):
review() moves every issue that rests on words into `asked`; can_approve and the program scope ignore it;
service.blocking_issues() returns issues + asked. Everything else is the code as it stands."""
import sys, json, copy, hashlib
sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
import acs_plan_review as PR, acs_plan_voids as V, acs_self_heal as SH
HOLDS = {'brief:form', 'brief:selected-option', 'brief:program', 'brief:villa-program', 'review:owner', 'designer:building'}
CODES = ('UNASKED_', 'SITE_BOUNDARY', 'SITE_GATES', 'SITE_STALL_COUNT', 'WAREHOUSE_DOCKS_FEWER', 'VILLA_MAJLIS_FAR', 'VILLA_GUEST_WC_MISSING', 'VILLA_KITCHEN_INTERIOR', 'PLOT_ZONING_')
_review, _blocking_issues = PR.PlanWorkspace.review, S.blocking_issues
def key(i): return hashlib.sha256('|'.join(str(i.get(k) or '') for k in ('code', 'requirement_id', 'room_ref', 'message')).encode()).hexdigest()[:16]
def review(self, rid):
    rep = _review(self, rid); rev = self.get(rid)
    rows = {r.get('id'): r for r in BC.current_rows(json.loads(rev.requirements_json), rev.brief)}
    def words(i):
        c = str(i.get('code')); q = i.get('requirement_id')
        if c == 'REQUIREMENT_MISMATCH': return (rows.get(q) or {}).get('source_id') not in HOLDS
        return c.startswith(CODES)
    asked = [dict(i, asked=key(i)) for i in rep['issues'] if words(i)]
    if asked:
        kept = [i for i in rep['issues'] if not words(i)]
        rep = dict(rep, issues=kept, asked=asked, scopes=dict(rep['scopes']))
        if not any(i.get('code') == 'REQUIREMENT_MISMATCH' or i.get('scope') == 'program' for i in kept): rep['scopes']['program'] = 'PASS'
        rep['can_approve'] = not kept and all(rep['scopes'][k] == 'PASS' for k in ('rectangular_geometry', 'program', 'topology', 'vertical_circulation'))
    return rep
def both(model, report): return _blocking_issues(model, dict(report, issues=list(report.get('issues') or []) + list(report.get('asked') or [])))
def on():
    PR.PlanWorkspace.review = review; S.blocking_issues = both
def off():
    PR.PlanWorkspace.review = _review; S.blocking_issues = _blocking_issues
