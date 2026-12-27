# -*- coding: utf-8 -*-
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()): 
    from ux_silent import *
T='مستودع مواد تنظيف على أرض 40 × 60 م، ارتفاعه الصافي 8 متر، وفيه 3 أرصفة تحميل ومكتبين ودورة مياه.'
F=[fact('plot','أرض 40 × 60 م',w=40,d=60),fact('height','ارتفاعه الصافي 8 متر',what='clear',value=8),fact('docks','3 أرصفة تحميل',value=3),fact('rooms','مكتبين',role='office',scope='building',value=2),fact('rooms','دورة مياه',role='bathroom',scope='building',value=1)]
W1=make('ux-wh','warehouse',T,F); N='مستودع'
show('W1 right',W1,T,N)
show('W2 old branch',W1,T+' فرعنا القديم فيه 6 أرصفة تحميل وارتفاعه 6 أمتار.',N)
show('W3 real 5 docks, 10 m',W1,T.replace('3 أرصفة','5 أرصفة').replace('8 متر','10 متر'),N)
show('W4 neighbour trailers',W1,T+' عند جارنا تريلات تسد الشارع.',N)
show('W5 real trailers',W1,T+' البضاعة توصل بتريلات طول 16 متر.',N)
show('W6 guard + mezzanine ruled out',W1,T+' وغرفة حارس، وما أبي ميزانين.',N)
show('W7 10 pickups',W1,T+' عندنا 10 دينات توقف داخل السور.',N)
