import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_start import *
import acs_brief_frame as BF, acs_design_rules as DR, re
F0 = BF.frame('design', 'مبنى.')
R = lambda b, c=None: DR.text(b, c).split('\n')
def told(k, b, clean, chosen=None):
    """the lines the designer is told for ``b`` that it is not told for ``clean`` (the same request without the aside)."""
    f = lambda t: [x.strip() for x in re.split(r'(?<=\.)\s', BF.frame('design', t)) if x.strip()]
    print('==', k, '|', b)
    print('   frame +', [x[:230] for x in f(b) if x not in f(clean)])
    print('   rules +', [x.strip()[:330] for x in R(b, chosen) if x not in R(clean, chosen)][:9])
    print('   rules -', [x.strip()[:160] for x in R(clean, chosen) if x not in R(b, chosen)][:6])
told('relative bedrooms', 'فيلا لعائلة من دورين. فيلا أختي فيها 7 غرف نوم.', 'فيلا لعائلة من دورين.')
told('neighbour partial wall', 'فيلا لعائلة من دورين. الجار عمل سور جزئي على الشارع فقط ولم يعجبنا.', 'فيلا لعائلة من دورين.')
told('flat we live in', 'فيلا لعائلة من دورين. نسكن الآن في شقة بعمارة فيها 12 شقة.', 'فيلا لعائلة من دورين.')
told('old one storey house', 'بيت شعبي أهدمه وكان من دور واحد، وأبني مكانه فيلا لعائلتي.', 'أبني فيلا لعائلتي.')
told('old house land', 'فيلا لعائلة من دورين. بيتنا الحالي على أرض 15 × 20 م.', 'فيلا لعائلة من دورين.')
told('girls school', 'مدرسة أهلية للبنين من دورين. بجوارها مدرسة بنات فيها 24 فصلًا.', 'مدرسة أهلية للبنين من دورين.')
told('girls residence near a university', 'سكن طالبات من 3 أدوار قرب الجامعة.', 'سكن طالبات من 3 أدوار.')
for b in ('مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان.', 'مخزن أدوية لصيدليات من دور واحد.'):
    print('type of', b, '->', [x.strip()[:200] for x in R(b)][:3])
# the values told as held when he starts as written
b = 'بيت شعبي أهدمه وكان من دور واحد، وأبني مكانه فيلا لعائلتي. بيتنا المؤقت على أرض 15 × 20 م. ما نبي ملحق الآن.'
form, rows = b, []
base = {"action": "design", "brief": b, "requirements": []}
try: print('start', [(r['metric'], r.get('shown'), r.get('expected')) for r in DW.design_command(copy.deepcopy(base))['requirements']])
except PlanError as e: print('start refused', e.code, str(e)[:200])
