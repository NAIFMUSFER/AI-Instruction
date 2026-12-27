# -*- coding: utf-8 -*-
from ux_cases import *
def fact(k,q,**f): return dict({'kind':k,'quote':q},**f)
def make(i,t,text,facts): return B.plain(B.build({'id':i,'type':t,'voice':'mixed','text':text,'facts':facts,'not_requests':[]})[0])
A='عمارة سكنية فيها 4 أدوار، في كل دور 3 شقق، وكل شقة فيها غرفتين نوم وصالة ومطبخ وحمامين، ومعها مصعد.'
af=[fact('storeys','4 أدوار',value=4),fact('flats','في كل دور 3 شقق',scope='floor',value=3),fact('rooms','غرفتين نوم',role='bedroom',scope='flat',value=2),fact('rooms','صالة',role='living',scope='flat',value=1),fact('rooms','مطبخ',role='kitchen',scope='flat',value=1),fact('rooms','حمامين',role='bathroom',scope='flat',value=2),fact('element','مصعد',role='lift',state='asked')]
try:
    apt=make('ux-apt','apartment_building',A,af); print('apartment built', apt['site'].get('w'),apt['site'].get('d'),len(apt['levels']))
    N='عمارة سكنية'
    show('A1 right building, sound words',apt,A,N)
    show('A2 investor: 4 flats asked, 3 drawn',apt,'عمارة سكنية للتأجير، 4 أدوار وفي كل دور 4 شقق، وكل شقة فيها غرفتين نوم وصالة ومطبخ وحمامين، ومعها مصعد.',N)
    show('A3 one flat read as the building',apt,'عمارة للتأجير أربعة أدوار، الشقة الواحدة: غرفتين نوم، صالة، مطبخ، حمامين. ومصعد.',N)
    show('A4 old building of his',apt,A+' عمارتي الأولى 3 أدوار وفيها 18 شقة وما لها مصعد.',N)
    show('A5 five storeys asked, four drawn',apt,A.replace('4 أدوار','5 أدوار'),N)
    show('A6 shops asked',apt,A+' والأرضي أبي فيه 3 محلات.',N)
    show('A7 no lift said, lift drawn',apt,A.replace('، ومعها مصعد','، بدون مصعد'),N)
except Exception as e: print('APT',type(e).__name__,e)
exec(open('/home/user/wt/fx-out/r1/maps/proofs/srv_wh.py').read().split("mm = wh(14)")[0].split('import warehouse_planning as W')[1])
w=wh(14)
N='مستودع'
show('W1 two docks sound',w,'مستودع مواد تنظيف فيه رصيفين تحميل.',N)
show('W2 old branch 6 docks',w,'مستودع مواد تنظيف فيه رصيفين تحميل. فرعنا القديم فيه 6 أرصفة تحميل وارتفاعه 6 أمتار.',N)
show('W3 real 4 docks',w,'مستودع مواد تنظيف فيه 4 أرصفة تحميل وارتفاعه الصافي 12 متر.',N)
show('W4 trailers of a neighbour',w,'مستودع مواد تنظيف توزّع بدينات. عند جارنا تريلات تسد الشارع.',N)
show('W5 real trailers',w,'مستودع مواد تنظيف، والبضاعة توصل بتريلات طول 16 متر.',N)
show('W6 guard and offices',w,'مستودع مواد تنظيف فيه رصيفين تحميل ومكتبين وغرفة حارس ودورة مياه.',N)
