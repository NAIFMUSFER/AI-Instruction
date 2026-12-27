import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
import acs_plot_rules as P, acs_villa_program as VP, acs_type_review as TR
v = json.loads(VILLA); base = 'فيلا سكنية لعائلة. '
# what blocks if every finding resting on a requirement row were taken away (step 1 done only in acs_brief_check.check)
real = BC.check
def quiet(*a, **k):
    out = real(*a, **k); return ([],) + tuple(out[1:]) if isinstance(out, tuple) else out
for t in ('بيت أخي بدون ملحق.', 'بيت الجار بدون دور ثاني.', 'أهدم بيتًا كان من دور واحد.', 'وللضيوف 6 مواقف خارج السور على الشارع.', 'الجار بنى السور بارتفاع 4 م.', 'بيت أهلي له 3 بوابات سيارات.'):
    BC.check = real; _, _, a = admit(v, base + t)
    BC.check = quiet; _, _, b = admit(v, base + t); BC.check = real
    f = lambda r: [(i['code'], i['message'][:100]) for i in r['issues']]
    print('==', t, '\n   today', f(a), '\n   with the row checks silent', f(b))
