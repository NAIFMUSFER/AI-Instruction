import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from srv_quick import *
import acs_plot_rules as P, acs_apartment_quality as Q, acs_villa_program as VP
def go(k, text, plot=None, extra=(), **n):
    b, r = box(text, **n); r = r + list(extra); code, out = quick(b, r, plot)
    print('==', k, '|', text, '|', code, out[:200] if isinstance(out, str) else '')
    if code == 'ACCEPTED':
        try: pr = S.plot_rules(out)
        except PlanError as e: print('   plot rules', e.code, str(e)[:200]); pr = None
        print('   rows', [(x['metric'], x.get('expected'), x.get('source_id')) for x in out['requirements']], '| lift named', Q.lift_named(b), 'ruled out', Q.lift_ruled_out(b), 'assumed', Q.lift_assumed(n.get('level_count'), b))
        if pr: print('   rules: dwelling', pr.get('dwelling'), 'landing', pr.get('landing_entries'), 'zoning', pr.get('zoning_requested'), 'guest', {k: v for k, v in pr.items() if 'guest' in k})
    else:
        print('   as_written ->', quick(b, r, plot, as_written=[out])[0])
S20 = dict(site_width_m=20, site_depth_m=30)
go('a friend\'s landing doors', 'عمارة سكنية فيها شقق للإيجار، 6 مواقف. في عمارة صاحبي باب كل شقة على بسطة الدرج ونريد غير ذلك.', {'parking': {'count': 6}}, level_count=4, **S20)
go('zoning of the flat they left', 'عمارة سكنية فيها شقق للإيجار، 6 مواقف. في عمارة صاحبي المجلس عند المدخل ولم يعجبنا.', {'parking': {'count': 6}}, level_count=4, **S20)
go('a friend\'s building without a lift', 'عمارة سكنية فيها شقق للإيجار من 5 أدوار. عمارة صاحبي بدون مصعد والناس تشتكي.', None, level_count=5, **S20)
go('a relative\'s annex', 'فيلا سكنية لعائلة. فيلا خالي من دورين وملحق.', None, level_count=2, **S20)
go('two storeys and an annex, box 2', 'فيلا سكنية لعائلة، وفوقها ملحق علوي.', None, level_count=2, **S20)
go('car showroom beside a hotel', 'فيلا سكنية لعائلة يملك صاحبها فندقًا ومطعمًا.', None, level_count=2, **S20)
go('villa whose owner manages a warehouse', 'سكن لعائلة مدير مستودع.', None, level_count=2, **S20)
go('guest house near a petrol station', 'محلات تجارية من دور واحد مكان محطة وقود قديمة.', None, level_count=1, **S20)
