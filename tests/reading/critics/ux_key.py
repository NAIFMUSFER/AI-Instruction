# -*- coding: utf-8 -*-
"""Is a line asked again although nothing about it changed? (key of A1 = code+requirement_id+room_ref+message)"""
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()): 
    from ux_cases import *
def keys(m,t): return {x['said']:(key(x),x['message']) for x in H.whole(m,t)}
T='فيلا فيها 5 غرف نوم وصالة 9 × 8 م ومجلس رجال 8 × 6 م وغرفة سائق بدون مسبح.'
a=keys(villa(),T)
def other(m):       # an edit elsewhere: the upstairs living room is renamed, nothing else
    for r in m['floors']['level_1']['rooms']:
        if r['id']=='level_1_living': r['name']='صالة الأطفال'
def women(m):       # the women's majlis gets a new name
    for r in m['floors']['level_0']['rooms']:
        if r['id']=='level_0_majlis_women': r['name']='مجلس الضيفات'
def pool(m):        # the pool he already accepted is made bigger
    for f in m['site']['features']:
        if f.get('role')=='pool': f['rect'][2]+=0.5
for n,f in (('living renamed',other),('women majlis renamed',women),('pool half a metre longer',pool)):
    b=keys(villa(f),T); print(n,[q for q in a if q not in b or a[q][0]!=b[q][0]], 'of', len(a))
b=keys(villa(),'أبي '+T); print('a word added before (new version of the description)',[q for q in a if q not in b or a[q][0]!=b[q][0]],'of',len(a))
b=keys(villa(),T+' وواجهة حجر الرياض.'); print('a sentence added after',[q for q in a if q not in b or a[q][0]!=b[q][0]],'of',len(a))
