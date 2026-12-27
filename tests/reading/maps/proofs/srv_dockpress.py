import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from srv_wh import *
b = 'مستودع مواد تنظيف توزّع بلوري. مستودعنا القديم كان فيه 6 أرصفة تحميل.'
r = BC.extract(b)[0]; print(r['metric'], 'designed value', S.designed_value(m, r['metric'], r, b), 'acceptable', r['metric'] in BC.ACCEPTABLE, 'judge', bool(BC.judged_key(r)))
