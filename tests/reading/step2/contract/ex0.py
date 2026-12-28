import acs_brief_check as BC, json, acs_agent_designer as AD
T=["أرضي ١٨ × ٢٥ م على شارع غربي عرضه ١٥ م. عمارة سكنية أرضي و٣ أدوار. 6 غرف نوم على الأقل، والمجلس ٤ × ٥ م. المطبخ لا يقل عن 12 م². مصعد وبدون قبو. الارتداد الأمامي 6 م. 4 مواقف. مكاتب: 3 مكاتب.",
 "مستودع بمساحة 900 م² وارتفاع صافي 9 م و3 أرصفة تحميل ومدخل من الشمال. لا يزيد عن دورين. غرفة سائق. أرض 600 م2. 3 غرف اجتماعات. 3 غرف نوم 4×5"]
for t in T:
    for r in AD.requirements_for({}, (), t):
        print(json.dumps(r,ensure_ascii=False)); print("   =>", BC.understood(r))
print({k:v for k,v in BC._PLURAL.items()}); print({k:v[2] for k,v in BC.FAMILIES.items()})
print(list(BC._ASK_COUNTS)); print(BC._PRESENT.keys()); print(BC._ABSENT_LABEL)
for n in (1,2,3,4,11): print(BC.storeys_said(n), "|", BC.level_max_kept(n))
print(BC.SIDE_NAME, BC.none_row() if hasattr(BC,"none_row") else "")
