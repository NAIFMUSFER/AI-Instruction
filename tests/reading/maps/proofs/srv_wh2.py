import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from srv_wh import *
print('ground', W.ground_template(m), 'site_is_building', W.site_is_building(rows('x', m)))
print([ (r['id'], r.get('docks')) for r in W._rooms(m, 'G')])
print(W._court_findings(m, 'مستودع مواد تنظيف.', rows('x', m), False))
