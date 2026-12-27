import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from nb_emul import *
v = json.loads(VILLA); fam = 'فيلا سكنية لعائلة. '
print('== 1. codes that rest on words but carry no requirement_id: does the judge see them, does the paid correction get them')
for t in ('بيت أخي بدون ملحق.', 'للضيوف 6 مواقف خارج السور على الشارع.', 'بيت أهلي له 3 بوابات سيارات.', 'بيتنا الحالي على أرض 15 × 20 م وقد ضاق بنا.', 'مجلس الرجال بعيد عن المدخل.', 'أريد 7 غرف نوم.'):
    b = fam + t
    for name, sw in (('today', off), ('as written', on)):
        sw(); shown, sent = [], []
        def judge(model, findings, again=()):
            shown.append([f['message'][:50] for f in findings])
            return {'v': 1, 'demands': [{'words': fam.strip(), 'state': 'met'}], 'misread': []}
        def correct(model, findings, *a, **k): sent.append([(f.get('code'), f['message'][:60]) for f in findings]); return None
        try: st, ws, rep = admit(v, b, judge=judge, correct=correct)
        except PlanError as e: print(t, name, 'ADMIT', e.code); continue
        its = rep['issues'] + (rep.get('asked') or [])
        print(t, '|', name, '| findings', [(i['code'], bool(i.get('requirement_id'))) for i in its], '| judge shown', shown, '| paid correction got', sent)
print('\n== 2. a version stored with a v1 judgement: the misread note is found by the exact words of the finding')
off(); b = fam + 'بيت أختي فيه 7 غرف نوم وهذا كثير علينا.'
def judge(model, findings, again=()): return {'v': 1, 'demands': [{'words': fam.strip(), 'state': 'met'}], 'misread': [{'key': f['key'], 'said': f['said'], 'why': 'يصف بيت أخته'} for f in findings]}
st, ws, rep = admit(v, b, judge=judge)
print('stored v1, code as it stands: can_approve', rep['can_approve'], [i['message'][:120] for i in rep['issues']])
old = BC._mismatch
def reworded(row, message): i = old(row, message); return dict(i, message=i['message'].replace('قبل الاعتماد', 'إن شئت'))
print('message ends with:', [i['message'][-80:] for i in admit(v, b)[2]['issues']])
BC._mismatch = reworded
rep2 = ws.review(ws.head); print('same stored version, the finding worded otherwise: can_approve', rep2['can_approve'], [i['message'][-60:] for i in rep2['issues']])
BC._mismatch = old
print('\n== 3. approving a version again (retry of the command after a lost answer)')
st, ws, rep = admit(v, fam); print('first', approve(ws), '| second', approve(ws), '| review after approval can_approve', ws.review(ws.head)['can_approve'])
