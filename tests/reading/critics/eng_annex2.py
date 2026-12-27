import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/critics')
from eng_split import *
v = json.loads(VILLA)
base = 'فيلا سكنية لعائلة.'
m = copy.deepcopy(v)
rs = m['floors']['level_2']['rooms']
print(json.dumps([r for r in rs if r['role'] in ('stairs', 'elevator', 'corridor')], ensure_ascii=False)[:1500])
rs[:] = [r for r in rs if r['role'] != 'elevator']
st = next(r for r in rs if r['role'] == 'stairs')
st['rect'] = [st['rect'][0] - 2.6, st['rect'][1]] + st['rect'][2:]     # the annex's stair does not stand over the villa's stair
st['name'] = 'درج الملحق'
for k in ('core_id',): st.pop(k, None)
land = next(r for r in rs if r['id'] == 'level_2_landing')
for b in (base, base + ' بدون ملحق.'):
    print('== annex, its stair 2.6 m beside the villa stair |', b); ws, rep, held, ask = look(m, b)
    print('   scopes', rep and rep['scopes'])
