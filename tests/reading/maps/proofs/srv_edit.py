import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_start import *
v = json.loads(VILLA)
def mk(brief, row_specs):
    """rows as the page sends what he typed in the table: brief:form, with the line it adds to the brief."""
    rows = []
    for spec in row_specs:
        line = spec['evidence']; brief += '\n' + line
        rows.append(dict({"confirmed": True, "source": "requested", "source_id": "brief:form", "unit": "m", "scope": "building"}, **spec, source_span={"start": len(brief) - len(line), "end": len(brief)}))
    return brief, rows
size = lambda fam, label, a, b: {"id": "r-" + fam, "metric": "stated_room_size_m", "family": fam, "label": "مقاس " + label, "expected": round(a*b, 2), "sides": [a, b], "count": 1, "shown": "%g × %g م" % (a, b), "evidence": "مقاس %s %g × %g م" % (label, a, b)}
KIT = size('kitchen', 'المطبخ', 4.7, 3.2)
pk = {"id": "r-park", "metric": "stated_parking_count", "label": "المواقف", "expected": 2, "shown": "2", "evidence": "عدد المواقف: 2"}
def edit(k, rows, text, model=v):
    brief, rows = mk('فيلا سكنية لعائلة.', rows)
    b, after, changes = BC.follow_chat_request(model, model, brief, rows, text)
    print('==', k, '|', text); print('   before', [(r['metric'], r.get('shown'), r['source_id']) for r in rows])
    print('   after ', [(r['metric'], r.get('shown') or r.get('expected'), r['source_id'], 'judge may excuse' if BC.judged_key(r) else 'judge may not') for r in after])
    print('   line added:', b[len(brief):].strip().replace('\n', ' // ')[:260])
    bl = BC.check(model, after, b)[0]; print('   blocks now:', [f['message'][:150] for f in bl], '| before the edit:', [f['message'][:90] for f in BC.check(model, rows, brief)[0]])
edit('kitchen at his parents', [KIT], 'انقل باب المطبخ إلى الجدار الآخر، فمطبخ بيت أهلي 3 × 3 م وبابه كان يضايقنا.')
edit('parking at the neighbour', [pk], 'غيّر لون الأرضية أمام الموقفين، الجار عنده 4 مواقف كلها مبلطة.')
edit('no lift at a friend', [], 'كبّر الصالة. بيت صديقي بدون مصعد وصالته واسعة.')
edit('old basement', [], 'وسّع غرفة الغسيل. بيتنا القديم بدون قبو وكانت غرفة الغسيل ضيقة.')
edit('no third storey', [{"id": "lv", "metric": "level_count", "label": "عدد الأدوار", "expected": 3, "shown": "3", "evidence": "عدد الأدوار: 3"}], 'حرّك الدرج قليلًا. فيلا أخي بدون دور ثالث ودرجها أوسع.')
edit('move only', [KIT], 'اجعل نافذة المطبخ أعرض.')
print('######## second batch')
print([f for f in v['site'].get('features', []) if 'موقف' in str(f) or 'park' in str(f).lower()][:3])
LV = {"id": "lv", "metric": "level_count", "label": "عدد الأدوار", "expected": 3, "shown": "3", "evidence": "عدد الأدوار: 3"}
edit('kitchen at his parents 2', [KIT], 'في بيت أهلي مطبخ 3 × 3 م ضيق، فاجعل نافذة مطبخنا أعرض.')
edit('typed storeys replaced by his brother\'s cap', [LV], 'حرّك الدرج قليلًا. فيلا أخي بدون دور ثاني ودرجها أوسع.')
edit('typed plot', [{"id": "pl", "metric": "stated_plot_m", "label": "أبعاد الأرض", "expected": 600, "sides": [20, 30], "shown": "20 × 30 م", "evidence": "أبعاد الأرض: 20 × 30 م"}], 'أضف نافذة للصالة. الجار اشترى أرض 25 × 30 م وفتح نوافذه علينا.')
