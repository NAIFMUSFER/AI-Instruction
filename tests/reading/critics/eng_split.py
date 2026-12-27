# the plan's release A simulated on today's review: which blocking lines become "asked" by A1's list, taken literally
import sys, json, copy
sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
WORDS = {None, '', 'brief:text', 'chat:edit'}
CODES = {'WAREHOUSE_DOCKS_FEWER_THAN_STATED', 'VILLA_MAJLIS_FAR', 'VILLA_GUEST_WC_MISSING', 'VILLA_KITCHEN_INTERIOR', 'PLOT_ENTRY_NOT_ON_LANDING', 'WAREHOUSE_COURT_TOO_SHALLOW'}
def src(rows, i): return next((r.get('source_id') for r in rows if r.get('id') == i.get('requirement_id')), 'NOROW')
def asked(i, rows):
    c = i.get('code') or ''
    if i.get('requirement_id') is not None and src(rows, i) in WORDS: return True
    if c.startswith('UNASKED_') and i.get('ruled_out'): return True
    return c in CODES or c.startswith(('SITE_BOUNDARY_', 'SITE_GATES_', 'PLOT_ZONING_')) or c == 'SITE_STALL_COUNT'
def look(model, brief, rows=None, show=True, **kw):
    try: st, ws, rep = admit(model, brief, rows or [], **kw)
    except PlanError as e:
        if show: print('   ADMISSION REFUSED', e.code, str(e)[:200]);
        return None, None, None, None
    rr = json.loads(ws.get(ws.head).requirements_json)
    held = [i for i in rep['issues'] if not asked(i, rr)]; ask = [i for i in rep['issues'] if asked(i, rr)]
    if show:
        print('   today can_approve', rep['can_approve'], '| scopes', {k: v for k, v in (rep.get('scopes') or {}).items() if v != 'PASS'} if isinstance(rep.get('scopes'), dict) else '')
        for n, l in (('HELD ', held), ('ASKED', ask)):
            for i in l: print('   ', n, i.get('code'), '|', i.get('requirement_id') and src(rr, i), '|', str(i.get('message'))[:210].replace('\n', ' / '))
        if rep['issues'] and not held: print('    => after the plan: ONE TICK APPROVES IT')
    return ws, rep, held, ask
