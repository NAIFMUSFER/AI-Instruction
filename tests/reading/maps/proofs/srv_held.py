import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_start import *
show('old one-storey house, one doubt', 'أهدم بيتًا شعبيًا كان من دور واحد، وأبني مكانه فيلا لعائلتي مع ملحق. أرضنا في حي جديد مقاسها 20 × 30 م، وبيتنا المؤقت على أرض 15 × 20 م.')
show('old one-storey house, new two', 'كان عندنا بيت من دور واحد وبعناه. نريد فيلا لعائلة فيها ملحق فوق السطح.')
show('old one storey + neighbour setbacks', 'أهدم بيتًا شعبيًا كان من دور واحد، وأبني مكانه فيلا لعائلتي على أرض 20 × 30 م. عمارة الجار ارتدادها 9 م من كل الجهات.')
show('old storey + old land', 'أهدم بيتًا شعبيًا كان من دور واحد على أرض 15 × 20 م، وأبني مكانه فيلا لعائلتي على أرض 20 × 30 م.')
print('##### held_to_its_words')
def one(k, brief, metric, n, evidence, source='brief:form'):
    at = brief.index(evidence); row = {"id": "a", "metric": metric, "label": "x", "expected": n, "shown": str(n), "source": "requested", "source_id": source, "confirmed": True, "evidence": evidence, "source_span": {"start": at, "end": at + len(evidence)}}
    print(k, '| typed', n, '->', (BC.held_to_its_words(row) or {}).get('expected', 'DROPPED'))
for m, n, ev in (('level_count', 3, 'عدد الأدوار: 3'), ('level_count', 3, 'عدد الأدوار: 3 (دور واحد منها قبو)'), ('level_count', 2, 'عدد الأدوار: 2 + ملحق'), ('site_width_m', 20, 'عرض الأرض: 20 م'), ('dock_count', 4, 'عدد الأرصفة: 4')):
    one(ev, 'فيلا. ' + ev, m, n, ev)
one('words', 'نبي ثلاثة أدوار، وبيت أخي من دورين', 'level_count', 3, 'نبي ثلاثة أدوار، وبيت أخي من دورين', 'brief:text')
one('words', 'فيلا أخي من دورين', 'level_count', 3, 'فيلا أخي من دورين', 'brief:text')
