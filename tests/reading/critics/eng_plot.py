import sys; sys.path[:0] = ['/home/user/wt/fx-out/r1/maps/proofs', '/home/user/wt/fx-out/r1/maps/mirror_examples']
from srv_base import *
import acs_plot_rules as PR, acs_villa_program as VP
def form(metric, n): return {'id': 'f_' + metric, 'metric': metric, 'expected': n, 'source': 'requested', 'source_id': 'brief:form', 'confirmed': True, 'evidence': 'x', 'source_span': {'start': 0, 'end': 1}}
flat = 'عمارة سكنية دورين في كل دور شقتين.'
F = [form('site_width_m', 24), form('site_depth_m', 24), form('level_count', 2), form('unit_count', 4)]
def rules(plot, b, rows=F, **k):
    try: return PR.resolve(PR.validate_input(plot), b, rows, brief_words=True, **k)
    except PlanError as e: return 'REFUSED %s %s' % (e.code, str(e)[:170])
a = rules({'streets': ['S'], 'landing_entries': True}, flat)
b = rules({'streets': ['S']}, flat + ' مدخل كل شقة من بسطة الدرج.')
print('landing: ticked box', a['landing_entries'], '| words only', b['landing_entries'], '| anything in the stamped block that tells them apart:', [k for k in a if a[k] != b[k]])
print('\nread setbacks on the quick path')
house = 'فيلا دورين والشارع شمال.'
H = [form('site_width_m', 12), form('site_depth_m', 24), form('level_count', 2)]
for t in (house, house + ' والارتداد 5 م من الشمال.', 'فيلا دورين والشارع شمال، وبيت الجار مرتد 5 م من كل الجهات.', house + ' الارتدادات 5 م من كل جهة.'):
    r = rules({'streets': []}, t, H)
    print(t, '->', r if isinstance(r, str) else {'setbacks': r['setbacks_m'], 'sources': r['setback_sources'], 'streets': r['streets'], 'street_source': r['street_source']})
