# -*- coding: utf-8 -*-
"""Customer walk: 20 invented cases. What the review would ASK, its words, whether it has words to quote."""
import sys, hashlib
sys.path[:0]=['/home/user/wt/fx-out/r1/maps/proofs','/home/user/wt/fx-out/r1/harness']
from srv_base import *
import harm as H, build as B
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanWorkspace
V=json.loads(VILLA)
def villa(f=None):
    m=copy.deepcopy(V)
    if f: f(m)
    return m
def nopool(m): m['site']['features']=[f for f in m['site']['features'] if f.get('role') not in('pool','deck')]
def key(f): return hashlib.sha256(('%s|%s|%s|%s'%(f['code'],f['id'],f.get('room_ref'),f['message'])).encode()).hexdigest()[:16]
def show(name,model,text,neutral):
    n={H.key(x) for x in H.whole(model,neutral)}
    rows=[x for x in H.whole(model,text) if H.key(x) not in n]
    again=[x for x in H.whole(model,text) if H.key(x) not in n]
    print('\n### %s\n    كتب: %s\n    lines: %d  stable: %s  own stops of the building: %d'%(name,text,len(rows),[key(a) for a in rows]==[key(a) for a in again],len(n)))
    for x in rows:
        r=x['row']; print('    - [%s/%s src=%s] quote=%r\n        %s'%(x['code'],x['metric'],r.get('source_id'),x['said'],x['message'][:330]))
if __name__=='__main__':
    N='فيلا'
    show('1 old house land+storey',villa(),'فيلا لعائلتي فيها 4 غرف نوم ومجلس رجال ومجلس نساء. ساكنين الحين في دور واحد على أرض 12 × 18 م وضاق علينا.',N)
    show('2 sister bedrooms',villa(),'فيلا فيها 4 غرف نوم. أختي عندها 7 غرف نوم في بيتها وما تستخدم نصها.',N)
    show('3 uncle no lift',villa(),'فيلا فيها 4 غرف نوم ومصعد للوالدة. بيت عمي بدون مصعد وتعبوا فيه.',N)
    show('4 real: one bedroom missed',villa(),'أبي فيلا فيها خمس غرف نوم ومجلس رجال.',N)
    show('5 real: smaller majlis',villa(),'فيلا فيها 4 غرف نوم ومجلس رجال 8 × 6 م صافي.',N)
    show('6 real: ruled out pool',villa(),'فيلا فيها 4 غرف نوم بدون مسبح عشان الأطفال.',N)
    show('7 real: three storeys',villa(),'فيلا ثلاث أدوار فيها 4 غرف نوم.',N)
    show('8 larger than asked',villa(),'فيلا فيها 3 غرف نوم ومجلس رجال 5 × 4 م.',N)
    show('9 many at once',villa(),'فيلا ثلاث أدوار فيها 6 غرف نوم و9 حمامات وغرفة سائق ومكتب وغرفة ألعاب ومخزن ومجلس رجال 8 × 6 م ومطبخ 6 × 5 م وصالة 9 × 8 م، ومواقف 4 سيارات، بدون مسبح.',N)
    show('10 fence and gates',villa(),'فيلا فيها 4 غرف نوم، وأبي سور حول الأرض وبوابتين للسيارات، ومواقف 4 سيارات.',N)
    show('11 no basement / no annex',villa(),'فيلا دورين بدون ملحق فيها 4 غرف نوم.',N)
    show('12 approximate',villa(),'فيلا فيها تقريبًا 5 غرف نوم والمجلس حوالي 8 × 6 م.',N)
    show('13 land really differs',villa(),'فيلا فيها 4 غرف نوم على أرض 25 × 30 م.',N)
    show('14 pool asked',villa(nopool),'فيلا فيها 4 غرف نوم ومسبح.',N)
    show('15 neighbour pool',villa(nopool),'فيلا فيها 4 غرف نوم. الجار عنده مسبح مكشوف ومضايقنا، ما نبي زيه.',N)
