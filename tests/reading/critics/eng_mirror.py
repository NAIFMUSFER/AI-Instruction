# mirror.py's own breaks, each judged after the plan's A1 list taken literally: does a held stop become a tick, which codes, which keys repeat
import sys, os, json, collections, hashlib, time, re
sys.path[:0] = ['/home/user/wt/fx-out/r1/harness', '/home/user/wt/fx-out/r1/critics']
import build as B, harm as H, mirror as M
import acs_brief_check as BC, acs_workspace_service as SERVICE
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanWorkspace
WORDS = {None, '', 'brief:text', 'chat:edit'}
CODES = {'WAREHOUSE_DOCKS_FEWER_THAN_STATED', 'VILLA_MAJLIS_FAR', 'VILLA_GUEST_WC_MISSING', 'VILLA_KITCHEN_INTERIOR', 'PLOT_ENTRY_NOT_ON_LANDING', 'WAREHOUSE_COURT_TOO_SHALLOW'}
def split(model, text):
    ws = PlanWorkspace(existing_geometry_verifier); rows = H.rows_of(model, text)
    rev = ws.propose(model, brief=text, requirements=rows, expected_head=None, note='h'); rep = ws.review(rev.id)
    known = {r.get('id'): r for r in list(rows) + list(BC.rows_for(rows, text))}
    held, asked = [], []
    for i in SERVICE.blocking_issues(rev.model, rep):
        c = i.get('code') or ''; r = known.get(i.get('requirement_id'))
        w = (i.get('requirement_id') is not None and (r is None or r.get('source_id') in WORDS)) or (c.startswith('UNASKED_') and i.get('ruled_out')) \
            or c in CODES or c.startswith(('SITE_BOUNDARY_', 'SITE_GATES_', 'PLOT_ZONING_')) or c == 'SITE_STALL_COUNT'
        (asked if w else held).append(dict(i, metric=(r or {}).get('metric'), said=(r or {}).get('evidence')))
    return held, asked, rep
def k(i): return hashlib.sha256(json.dumps([i.get('code'), i.get('requirement_id'), i.get('room_ref'), i.get('message')], ensure_ascii=False).encode()).hexdigest()[:16]
if __name__ == '__main__':
    t0 = time.time(); names = [a for a in sys.argv[1:] if not a.startswith('--')]
    step = int(next((a[7:] for a in sys.argv if a.startswith('--step=')), 1))
    tab, codes, keys, geo, none = collections.Counter(), collections.Counter(), collections.defaultdict(dict), [], []
    n = 0
    for rec in list(B.read(names))[::step]:
        try: right, _ = B.build(rec, good=lambda m: len(H.whole(m, H.NEUTRAL[m['meta']['type']])))
        except (B.CannotBuild, KeyError): continue
        n += 1
        for i, what, changed in M.breaks(rec):
            model, why = M.broken(rec, i, changed)
            if model is None: continue
            held, asked, rep = split(model, rec['text'])
            tab[('held' if held else 'one tick' if asked else 'nothing said', what)] += 1
            for a in asked:
                codes[(a['code'], a['metric'])] += 1
                keys[(rec['id'], k(a))][hashlib.sha256(json.dumps(model['floors'], sort_keys=True).encode()).hexdigest()] = (what, a)
                if not re.search(r'\d', a['message']): none.append((rec['id'], a['code'], a['message'][:150]))
                if a['code'] not in ('REQUIREMENT_MISMATCH',): geo.append((rec['id'], what, a['code'], a['message'][:170]))
            for h in held: codes[('HELD ' + h['code'], h['metric'])] += 1
    print('texts', n, 'seconds', round(time.time() - t0))
    tot = collections.Counter()
    for (v, w), c in tab.items(): tot[v] += c
    print(dict(tot)); print()
    for (c, m), x in codes.most_common(60): print(x, c, m)
    print('\nasked lines that are not a requirement row:')
    for g in sorted(set(geo)): print('  ', g)
    same = {kk: v for kk, v in keys.items() if len(v) > 1}
    print('\nkeys', len(keys), '| the same key on two or more different buildings of one text:', len(same))
    for kk, v in list(same.items())[:8]: print('  ', kk, [(w, a['code'], a['message'][:120]) for w, a in list(v.values())[:3]])
    print('\nasked lines with no number in the message:', len(none), 'different', len(set(none)))
    for g in sorted(set(none))[:14]: print('  ', g)
