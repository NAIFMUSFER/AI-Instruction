import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from nb_emul import *
from acs_plot_rules import wall_half
v = json.loads(VILLA)
has, half = BC.setbacks(v), wall_half(v)
print('setbacks drawn', has, 'half wall', half)
side = {'N': 'الشمال', 'S': 'الجنوب', 'E': 'الشرق', 'W': 'الغرب'}
for s in 'NSEW':
    n = round(has[s] + half, 3)
    b = 'فيلا سكنية لعائلة. الارتداد من %s %g م.' % (side[s], n)
    for name, sw in (('today', off), ('A1-A3', on)):
        sw()
        rows = D.requirements_for(v, (), b)
        base = SH._review(v, rows, b)
        out = SH.heal(copy.deepcopy(v), rows, b)
        st, ws, rep = admit(v, b)
        print(s, n, name, '| heal base', dict(base or {}), '| rows', [(r.get('step'), r.get('status')) for r in out[2]], '| after admit issues', [i['code'] for i in rep['issues']], 'asked', [i['message'][:90] for i in rep.get('asked') or []])
off()
