import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_rows import *
def box(brief, **v):
    """What the page sends for his own boxes: the line it adds to the brief is the row's evidence (brief:form)."""
    names = {'level_count': 'عدد الأدوار: %g', 'site_width_m': 'عرض الأرض: %g م', 'site_depth_m': 'عمق الأرض: %g م'}
    lines = [names[k] % n for k, n in v.items()]
    brief = brief + '\n' + '\n'.join(lines)
    rows = [typed(k, n, l, i) for i, ((k, n), l) in enumerate(zip(v.items(), lines))]
    for r in rows: at = brief.rindex(r['evidence']); r['source_span'] = {'start': at, 'end': at + len(r['evidence'])}
    return brief, rows
def design(brief, rows=(), **more):
    c = {"action": "design", "job_id": "11111111-1111-4111-8111-111111111111", "brief": brief, "expected_head": None, "confirmed": True, "requirements": list(rows), **more}
    try: out = DW.design_command(c); return 'STARTS', out
    except PlanError as e: return 'REFUSED %s | %s' % (e.code, str(e)[:260]), None
def listing(brief, rows=()):
    d = []
    try: DW.held_rows({"action": "design_rows", "brief": brief, "requirements": list(rows), "as_written": True}, d); return d
    except PlanError as e: return [('LISTING REFUSED ' + e.code, str(e)[:200])]
def show(k, brief, rows=()):
    print('==', k, '|', brief.replace('\n', ' // '))
    print('   start:', design(brief, rows)[0])
    d = listing(brief, rows); print('   listing as_written:', [c for c, _ in d])
    if d and not d[0][0].startswith('LISTING'):
        s, out = design(brief, rows, as_written=[t for _, t in d]); print('   start as_written:', s[:120], '| told held:', out and out['doubts']['held'])
if __name__ == '__main__':
    show('typed land against old house', *box('فيلا سكنية لعائلة. بيتنا الحالي على أرض 15 × 20 م وقد ضاق بنا.', site_width_m=20, site_depth_m=30, level_count=2))
    show('typed land against land seen', *box('فيلا سكنية لعائلة. كنا نبحث عن أرض 25 × 30 م.', site_width_m=20, site_depth_m=30))
    show('typed storeys, neighbour annex', *box('فيلا سكنية لعائلة. الجار بنى ملحقًا على السطح ولم يعجبنا شكله.', level_count=2))
    show('offices for a dental company', 'مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان.')
    show('house of a doctor', 'فيلا دورين لطبيب يعمل في مستشفى خاص، على أرض 20 × 30 م.')
    show('villa near', 'أرض تجارية من دورين، كانت مستوصفًا وأهدمناه، ونبني مكانه معرض سيارات.')
    show('neighbour setback refuses', *box('فيلا سكنية من دورين. عمارة الجار ارتدادها 9 م من كل الجهات فخسر نصف أرضه.', site_width_m=20, site_depth_m=30))
    show('rooms seen elsewhere', *box('استراحة من دور واحد. القاعة التي حضرنا فيها الزفاف 30 × 25 م، وأريد شيئًا أصغر بكثير.', site_width_m=20, site_depth_m=30))
    show('two storeys said', 'فيلا دورين، ما نبي دور ثالث الآن لكن نبي الأساسات تتحمله، وملحق فوق السطح.')
    show('typed says 3, prose 1 old', *box('أهدم بيتًا من دور واحد وأبني فيلا أوسع منه.', level_count=3))
