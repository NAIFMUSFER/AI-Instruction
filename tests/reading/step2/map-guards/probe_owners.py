"""What the product's readers return on short quotes (probe, not a guard)."""
import acs_brief_check as B, warehouse_planning as W
Q=["دورين","دورين وملحق","أرضي + 3","ارضي وثلاث ادوار متكررة","دور أرضي و٤ أدوار متكررة","٥ ادوار","خمسة أدوار","اثنا عشر دور","احد عشر دورا","خمسة عشر دور","١٢ دور","دور ارضي بس","ارضي واول وثاني","ارضي وميزانين واول","G+2","غرفتين نوم","ثلاث غرف","3 غرف","٥ × ٤","5 في 4","5x4","خمسة ونص في أربعة","٥٫٧٥×٥٫٥","5,75 في 5,50","3,500 متر","٣٬٥٠٠ م٢","عشره متر","ثلاثين متر","خمسه وعشرين","ارتفاع 850 سم","60%","٦٠٪","مئة","ميه وعشرين متر","مئتين متر","ثلاثمائة","الف متر","نص","متر ونص","مترين","مصعدين","لسيارتين","موقفين","شقتين في كل دور","بابين تحميل","أربعة أرصفة","بدون قبو","ما ابي مسبح","بلا ملحق","لا نحتاج مصعد","من غير مصعد","ماله داعي سطح","كل شقة","للشقة الواحدة","بكل دور","كل وحدة"]
for q in Q:
    low=B.plain(q)
    row={'_levels_said':B._levels_said(low),'_numbers_said':B._numbers_said(low),'count':[ (m.group(0),B._count(m.group('n'))) for m in B.re.finditer(r'(?<!\w)'+B.COUNT+r'(?!\w)',low)],
     'plotv':[ (m.group(0),B._plot_value(m.group(0))) for m in B.re.finditer(r'(?<!\w)'+B._PLOT_DIM+r'(?!\w)',low)] if hasattr(B,'_PLOT_DIM') else None,
     'extract':[(r.get('metric'),r.get('expected'),r.get('sides'),r.get('family')) for r in B.extract(q)],
     'land':B.land_area(q),'docks':(W.brief_docks(q) or {}).get('total'),
     'neg':[m.group(0) for m in B.re.finditer(B.NEGATION,low)] ,
     'ruled':[m[:4] for m in B.ruled_mentions(low)],
     'perflat':bool(B._PER_FLAT.search(low)),'flatfloor':bool(B._FLAT_FLOOR.search(low))}
    print(q,'|',{k:v for k,v in row.items() if v not in (None,[],set(),False)})
