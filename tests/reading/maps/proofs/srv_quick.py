import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_start import *
import acs_plot_rules as P
def quick(brief, rows, plot=None, as_written=None, **more):
    c = {"action": "generate", "job_id": "11111111-1111-4111-8111-111111111111", "brief": brief, "requirements": rows, "expected_head": None,
         "option": "A", "confirmed": True, "max_provider_calls": 8, **({"plot": plot} if plot is not None else {}), **({"as_written": as_written} if as_written else {}), **more}
    try: return 'ACCEPTED', S.generation_command(c)
    except PlanError as e: return e.code, str(e)
def show(k, brief, rows, plot=None, **more):
    code, text = quick(brief, rows, plot, **more)
    print('==', k, '|', brief.split('\n')[0], '| boxes', {r['metric']: r['expected'] for r in rows}, 'plot', plot)
    print('   ', code, '|', text[:330] if isinstance(text, str) else '')
    if code not in ('ACCEPTED',):
        c2, t2 = quick(brief, rows, plot, as_written=[t for t in str(text).split('\u0000')], **more)
        print('    with as_written of that sentence ->', c2)
    else:
        r = S.plot_rules(text) if plot is not None else None
        if r: print('    stamped rules: streets', r.get('streets'), 'source', r.get('street_source'), 'width', r.get('street_width_m'), r.get('street_width_source'), '| setbacks', r.get('setbacks_m'), r.get('setback_sources'), '| dwelling', r.get('dwelling') or r.get('kind'), '| envelope', r.get('envelope') or r.get('buildable'))
    return code
show('old house land', *box('فيلا سكنية لعائلة. بيتنا الحالي على أرض 15 × 20 م وقد ضاق بنا.', site_width_m=20, site_depth_m=30, level_count=2))
show('office company', *box('مبنى سكني من دورين لعائلة صاحبها يدير مدرسة أهلية.', site_width_m=20, site_depth_m=30, level_count=2))
show('neighbour setback 9', *box('فيلا سكنية. عمارة الجار ارتدادها 9 م من كل الجهات فخسر نصف أرضه.', site_width_m=20, site_depth_m=30, level_count=2))
b, r = box('فيلا سكنية. عمارة الجار ارتدادها 6 م من كل الجهات فخسر نصف أرضه.', site_width_m=20, site_depth_m=30, level_count=2)
show('neighbour setback 6, land boxes sent', b, r, {})
b, r = box('فيلا سكنية. الشارع الشمالي عرضه 40 م لكن بيتنا يفتح على الشارع الجنوبي.', site_width_m=20, site_depth_m=30, level_count=2)
show('entrance on the south street', b, r, {})
b, r = box('فيلا سكنية والمدخل من الجنوب. جارنا مدخله من الشمال على شارع 12 م.', site_width_m=20, site_depth_m=30, level_count=2)
show('neighbour street', b, r, {})
show('neighbour street, he typed S', b, r, {'streets': ['S']})
b, r = box('فيلا سكنية. وللضيوف 6 مواقف خارج السور على الشارع.', site_width_m=20, site_depth_m=30, level_count=2)
show('visitors stalls against his box 2', b, r, {'parking': {'count': 2}})
b, r = box('فيلا سكنية. ارتداد بيت الجار الأمامي 8 م.', site_width_m=20, site_depth_m=30, level_count=2)
show('neighbour front 8 against his box 4', b, r, {'streets': ['N'], 'setbacks_m': {'N': 4}})
b, r = box('فيلا سكنية. ارتداد بيت الجار الأمامي 16 م.', site_width_m=20, site_depth_m=24, level_count=2)
show('neighbour front 16', b, r, {})
b, r = box('مبنى سكني لعائلة. نسكن الآن في شقة بعمارة ونريد أن نستقل.', site_width_m=20, site_depth_m=30, level_count=2)
show('flat they live in now', b, r, {})
b, r = box('فيلا سكنية لعائلة. نسكن الآن في شقة ضيقة.', site_width_m=20, site_depth_m=30, level_count=2)
show('villa; the flat they live in now', b, r, {})
