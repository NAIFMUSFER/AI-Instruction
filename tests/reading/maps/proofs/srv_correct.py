import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
v = json.loads(VILLA); base = 'فيلا سكنية لعائلة. '
for t in ('مجلسنا الحالي 4 × 5 م ونريد أوسع منه.', 'بيتنا الحالي على أرض 15 × 20 م وقد ضاق بنا.', 'الجار ترك ارتداد 7 م من جهتنا.', 'بيت أخي بدون ملحق.', 'الجار بنى السور بارتفاع 4 م.', 'بيت أختي فيه 7 غرف نوم.', 'مدخل الضيوف في بيت الجار منفصل من الشرق.'):
    b = base + t; sent = []
    def judge(model, findings, again=()): return {"v": 1, "demands": [{"words": base.strip(), "state": "met"}], "misread": []}   # it answers "right" to all, as rule 5 tells it when in doubt
    def correct(*a, **k): sent.append((a, k)); return None
    _, _, rep = admit(v, b, judge=judge, correct=correct)
    print('==', t, '| paid correction asked:', bool(sent))
    for a, k in sent:
        for x in list(a) + list(k.values()):
            if isinstance(x, list): print('   ', [(f.get('code'), f.get('message', '')[:170]) for f in x if isinstance(f, dict)])
