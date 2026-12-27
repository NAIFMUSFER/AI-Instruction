import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
v = json.loads(VILLA)
base = 'فيلا سكنية لعائلة.'
T = {
 'A old house land': 'فيلا سكنية لعائلة. بيتنا الحالي على أرض 15 × 20 م وقد ضاق بنا.',
 'B old storeys': 'أهدم بيتًا قديمًا كان من دور واحد وأبني فيلا بدورين وملحق علوي.',
 'C relative pool': 'فيلا سكنية لعائلة، مع مسبح صغير. مسبح بيت أخي 6 × 12 م وهو أكبر مما نحتاج.',
 'D current majlis': 'فيلا سكنية لعائلة مع مجلس رجال. مجلسنا الحالي 4 × 5 م ونريد أوسع منه.',
 'E neighbour setback': 'فيلا سكنية لعائلة. الجار ترك ارتداد 7 م من جهتنا.',
 'F visitors parking': 'فيلا سكنية لعائلة. وللضيوف 6 مواقف خارج السور على الشارع.',
 'G neighbour basement': 'فيلا سكنية لعائلة. جارنا بنى بدون ملحق وندم.',
 'H relative bedrooms': 'فيلا سكنية لعائلة. بيت أختي فيه 7 غرف نوم وهذا كثير علينا.',
 'I neighbour wall': 'فيلا سكنية لعائلة. الجار بنى السور بارتفاع 4 م وضايقنا.',
 'J cap neighbour': 'فيلا سكنية لعائلة. البلدية منعت جارنا فبنى بدون دور ثاني.',
 'K old lift': 'فيلا سكنية لعائلة. بيتنا القديم كان بدون مصعد فتعب الوالد.',
 'L entrance neighbour': 'فيلا سكنية لعائلة. مدخل بيت الجار من الشرق.',
 'M bedroom size': 'فيلا سكنية لعائلة. غرفة النوم الرئيسية في شقتنا 3 × 3 م ولا تكفينا.',
 'N stay-in flat': 'فيلا سكنية لعائلة. نسكن الآن في شقة بعمارة.',
 'P two majlis': 'فيلا سكنية لعائلة. عند خالي مسجد وصالة سينما ومسبح ولا نريد شيئًا منها.',
 'Q gates': 'فيلا سكنية لعائلة. بيت أهلي له 3 بوابات سيارات.',
 'R old area': 'فيلا سكنية لعائلة. مساحة أرض بيتنا القديم 300 م².',
 'S kitchen old': 'فيلا سكنية لعائلة. المطبخ في بيتنا الحالي مساحته 9 م² ويخنقنا.',
 'T front old': 'فيلا سكنية لعائلة. ارتداد بيت الجار الأمامي 8 م.',
 'U negated later': 'فيلا سكنية لعائلة. بيت عمي بدون مصعد.',
 'V rent': 'فيلا سكنية لعائلة. نؤجر حاليًا فيلا فيها شقة للسائق.',
 'O budget': 'فيلا سكنية لعائلة. الأرض اشتريناها بمساحة 600 م² وعرض جارنا أرضه 450 م² للبيع.',
}
only = sys.argv[1:]
for k, b in T.items():
    if only and k[0] not in only: continue
    try:
        def judge(model, findings, again=()):    # the best reading possible: every finding it is shown is a misreading
            return {"v": 1, "demands": [{"words": b.split('.')[0], "state": "met"}], "misread": [{"key": f["key"], "said": f["said"], "why": "ليس طلبًا"} for f in findings]}
        _, _, jr = admit(v, b, judge=judge); judged = (jr['can_approve'], [i['code'] for i in jr['issues']])
        st, ws, rep = admit(v, b)
    except PlanError as e: print('==', k, '|', b, '\n   ADMIT', e.code, str(e)[:200]); continue
    rows = json.loads(ws.get(ws.head).requirements_json)
    print('==', k, '|', b, '\n   rows', [(r['metric'], r.get('expected'), r.get('source_id')) for r in rows])
    for i in rep['issues']:
        rid = i.get('requirement_id'); row = next((r for r in BC.current_rows(rows, b) if r.get('id') == rid), None)
        press = None
        if rid:
            try: S.accept_design_value(st, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": ws.head, "requirement_id": rid, "confirmed": True}); press = 'press works'
            except PlanError as e: press = 'press: ' + e.code
        print('   BLOCK', i['code'], (row or {}).get('metric'), '|', str(i.get('message'))[:210], '|', press, '| judge may excuse:', bool(row and BC.judged_key(row)))
    print('   with a perfect judge ->', judged)
    print('   approve ->', approve(ws)[:60] if not any(i.get('requirement_id') for i in rep['issues']) else 'can_approve=%s' % rep['can_approve'])
