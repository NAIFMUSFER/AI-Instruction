import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
v = json.loads(VILLA)
print([(l['id'], l.get('name'), l.get('index'), l.get('elevation')) for l in v['levels']])
base = 'فيلا سكنية لعائلة. '
# the same villa with a basement he asked for by a word the reader misses, and a neighbour's sentence that rules one out
w = copy.deepcopy(v)
import acs_dwelling_zoning as Z, acs_type_review as TR, acs_plot_rules as P, acs_residential_access as RA, acs_villa_program as VP
for t in ('الجار بنى بدون ملحق علوي وندم.', 'بيت أخي بدون ملحق.', 'شرط الجار أن يبني بدون ملحق.', 'بيت الجار بدون دور ثالث.', 'الجار ما عنده ملحق.', 'أخي نصحني: لا تحط ملحق، لكني أريده.'):
    b = base + t
    try: st, ws, rep = admit(v, b)
    except PlanError as e: print('==', t, 'ADMIT', e.code, str(e)[:150]); continue
    rows = json.loads(ws.get(ws.head).requirements_json)
    print('==', t, '| rows', [(r['metric'], r.get('key'), r.get('expected')) for r in rows], '| can approve', rep['can_approve'], blocks(rep)[:2])
print('#### hard rules read from words')
for t in ('فيلا أخي فيها مجلس مفصول عن قسم العائلة ولم يعجبنا.', 'في شقتنا الآن صالة الدرج مفتوحة على الدور ونكره ذلك.', 'مدخل الضيوف في بيت الجار منفصل من الشرق.', 'بيت أهلي مطبخه على واجهة خارجية.', 'بيت أهلي فيه حمام ضيوف عند المدخل.', 'خالتي عندها 6 غرف نوم و6 حمامات ولا نحتاج ذلك.', 'في فيلا الجيران لكل غرفة نوم حمام خاص.'):
    b = base + t
    print('==', t, '| zoning', bool(P.zoning_requested(b)), '| landing', bool(P.landing_requested(b)), '| guest wc', bool(VP.guest_wc_requested(b)), '| kitchen', bool(VP.kitchen_exterior_requested(b)), '| kind', RA.dwelling_kind(v, b) if hasattr(RA, 'dwelling_kind') else None)
    try: st, ws, rep = admit(v, b); print('   ', [(r['metric'], r.get('expected')) for r in json.loads(ws.get(ws.head).requirements_json)], rep['can_approve'], blocks(rep)[:3])
    except PlanError as e: print('   ADMIT', e.code, str(e)[:150])
