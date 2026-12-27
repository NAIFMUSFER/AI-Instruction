# -*- coding: utf-8 -*-
"""Writes own.jsonl: twelve invented descriptions the tools were first tried on."""
import json, os
F = lambda kind, quote, **k: dict(kind=kind, quote=quote, **k)
T = []
def add(i, type_, voice, text, facts, nots=()):
    for f in facts:
        assert f["quote"] in text, (i, f["quote"])
    T.append({"id": "own-%03d" % i, "type": type_, "voice": voice, "text": text, "facts": facts, "not_requests": list(nots)})

add(1, "villa", "dialect", "ابغى فيلا دورين على أرض ٢٠ في ٢٥، الشارع جنوبي. تحت مجلس رجال ٥×٦ وصالة ومطبخ، وفوق ٤ غرف نوم وصالة صغيرة، وكل غرفة لها حمامها. وما أبي قبو.",
    [F("storeys", "دورين", value=2), F("plot", "أرض ٢٠ في ٢٥", w=20, d=25), F("street", "الشارع جنوبي", side="S"),
     F("room_size", "مجلس رجال ٥×٦", role="majlis_men", w=5, d=6, scope="storey:0"), F("rooms", "وصالة ومطبخ", role="living", scope="storey:0", value=1),
     F("rooms", "ومطبخ", role="kitchen", scope="storey:0", value=1), F("rooms", "٤ غرف نوم", role="bedroom", scope="storey:1", value=4),
     F("rooms", "وصالة صغيرة", role="living", scope="storey:1", value=1), F("rooms", "كل غرفة لها حمامها", role="bathroom", scope="storey:1", value=4),
     F("basement", "ما أبي قبو", state="ruled_out")])
add(2, "villa", "formal", "أرغب في تصميم فيلا سكنية من ثلاثة أدوار على قطعة أرض أبعادها 18 × 30 م. بيتي الحالي فيه مسبح لم نستفد منه، فلا أريد مسبحًا في الجديد. المطلوب خمس غرف نوم، ومصعد، وغرفة خادمة، والارتداد الأمامي 4 م.",
    [F("storeys", "ثلاثة أدوار", value=3), F("plot", "أبعادها 18 × 30 م", w=18, d=30), F("element", "فلا أريد مسبحًا", role="pool", state="ruled_out"),
     F("rooms", "خمس غرف نوم", role="bedroom", scope="building", value=5), F("element", "ومصعد", role="lift", state="asked"),
     F("element", "وغرفة خادمة", role="maid_room", state="asked"), F("setback", "الارتداد الأمامي 4 م", side="front", value=4)],
    [{"quote": "بيتي الحالي فيه مسبح", "why": "the present house"}])
add(3, "apartments", "dialect", "عمارة ٤ أدوار، كل دور شقتين، وكل شقة ٣ غرف نوم وحمامين ومطبخ وصالة. أبي مواقف ٨ سيارات ومصعد.",
    [F("storeys", "٤ أدوار", value=4), F("flats", "كل دور شقتين", scope="floor", value=2), F("rooms", "٣ غرف نوم", role="bedroom", scope="flat", value=3),
     F("rooms", "وحمامين", role="bathroom", scope="flat", value=2), F("rooms", "ومطبخ", role="kitchen", scope="flat", value=1),
     F("rooms", "وصالة", role="living", scope="flat", value=1), F("parking", "مواقف ٨ سيارات", scope="building", value=8), F("element", "ومصعد", role="lift", state="asked")])
add(4, "apartments", "list", "النوع: عمارة سكنية\nالأرض: 25 × 30\nالأدوار: أرضي + 3\nالأرضي: 4 محلات تجارية\nالمتكرر: 3 شقق في الدور\nالشقة: غرفتين نوم وصالة ومطبخ وحمامين",
    [F("plot", "الأرض: 25 × 30", w=25, d=30), F("storeys", "أرضي + 3", value=4), F("rooms", "4 محلات تجارية", role="shop", scope="storey:0", value=4),
     F("flats", "3 شقق في الدور", scope="storey:1", value=3), F("flats", "3 شقق في الدور", scope="storey:2", value=3), F("flats", "3 شقق في الدور", scope="storey:3", value=3),
     F("rooms", "غرفتين نوم", role="bedroom", scope="flat", value=2), F("rooms", "وصالة", role="living", scope="flat", value=1),
     F("rooms", "ومطبخ", role="kitchen", scope="flat", value=1), F("rooms", "وحمامين", role="bathroom", scope="flat", value=2)])
add(5, "warehouse", "formal", "مستودع مواد بناء بمساحة 40 × 60 م، ارتفاع صافٍ 9 م، مع 6 أرصفة تحميل على الواجهة الجنوبية، ومكتبين إداريين، ودورتي مياه. المستودع المجاور ارتفاعه 7 م فقط.",
    [F("building", "40 × 60 م", w=40, d=60), F("height", "ارتفاع صافٍ 9 م", what="clear", value=9), F("docks", "6 أرصفة تحميل على الواجهة الجنوبية", value=6, side="S"),
     F("rooms", "ومكتبين إداريين", role="office", scope="building", value=2), F("rooms", "ودورتي مياه", role="wc", scope="building", value=2)],
    [{"quote": "المستودع المجاور ارتفاعه 7 م", "why": "a neighbour"}])
add(6, "office", "formal", "مبنى مكاتب من 5 أدوار، في كل دور 6 مكاتب وقاعة اجتماعات ودورتا مياه، مع قبو لمواقف 20 سيارة ومصعدين.",
    [F("storeys", "5 أدوار", value=5), F("rooms", "في كل دور 6 مكاتب", role="office", scope="floor", value=6), F("rooms", "وقاعة اجتماعات", role="meeting", scope="floor", value=1),
     F("rooms", "ودورتا مياه", role="wc", scope="floor", value=2), F("basement", "مع قبو", state="asked", value=1), F("parking", "لمواقف 20 سيارة", scope="building", value=20),
     F("element", "ومصعدين", role="lift", state="asked", value=2)])
add(7, "school", "form", "نوع المشروع: مدرسة ابتدائية بنات\nعدد الأدوار: 2\nعدد الفصول: 12\nالإدارة: 3 مكاتب\nمختبر واحد ومصلى\nبدون قبو",
    [F("storeys", "عدد الأدوار: 2", value=2), F("rooms", "عدد الفصول: 12", role="classroom", scope="building", value=12), F("rooms", "3 مكاتب", role="office", scope="building", value=3),
     F("rooms", "مختبر واحد", role="lab", scope="building", value=1), F("element", "ومصلى", role="prayer", state="asked"), F("basement", "بدون قبو", state="ruled_out")])
add(8, "villa", "typos", "نبي فله دور واحد وملحق علوي فيه غرفتين وحمام، والارضي فيه مجلس ومقلط وصاله و3 غرف نوم و 4 حمامات. المدخل من الشمال. جاري عنده 5 غرف نوم وانا مابي زيه",
    [F("storeys", "دور واحد", value=1), F("annex", "وملحق علوي", state="asked"), F("rooms", "فيه غرفتين", role="room", scope="annex", value=2), F("rooms", "وحمام", role="bathroom", scope="annex", value=1),
     F("rooms", "مجلس", role="majlis", scope="storey:0", value=1), F("rooms", "ومقلط", role="dining", scope="storey:0", value=1), F("rooms", "وصاله", role="living", scope="storey:0", value=1),
     F("rooms", "و3 غرف نوم", role="bedroom", scope="storey:0", value=3), F("rooms", "4 حمامات", role="bathroom", scope="storey:0", value=4), F("entrance", "المدخل من الشمال", side="N")],
    [{"quote": "جاري عنده 5 غرف نوم", "why": "a neighbour"}])
add(9, "hotel", "formal", "فندق من ستة أدوار يضم 60 غرفة نزلاء، والدور الأرضي للاستقبال ومطعم وقاعة اجتماعات. ارتفاع الدور 3.6 م. يخدم المبنى مصعدان على الأقل.",
    [F("storeys", "ستة أدوار", value=6), F("rooms", "60 غرفة نزلاء", role="guest_room", scope="building", value=60), F("rooms", "ومطعم", role="restaurant", scope="storey:0", value=1),
     F("rooms", "للاستقبال", role="reception", scope="storey:0", value=1), F("rooms", "وقاعة اجتماعات", role="meeting", scope="storey:0", value=1),
     F("height", "ارتفاع الدور 3.6 م", what="floor", value=3.6), F("element", "مصعدان على الأقل", role="lift", state="asked", value=2, bound="min")])
add(10, "duplex", "mixed", "دوبلكس على أرض 300 متر مربع، دورين، ماستر ٥ × ٤.٥ مع ثلاث غرف نوم أخرى، مطبخ لا تقل مساحته عن 18 متر مربع، وحوش خلفي. ميزانيتي 900 ألف.",
    [F("plot", "أرض 300 متر مربع", area=300), F("storeys", "دورين", value=2), F("room_size", "ماستر ٥ × ٤.٥", role="master_bedroom", w=5, d=4.5, scope="building"),
     F("rooms", "ثلاث غرف نوم أخرى", role="bedroom", scope="building", value=3), F("room_area", "مطبخ لا تقل مساحته عن 18 متر مربع", role="kitchen", min=18),
     F("element", "وحوش خلفي", role="back_yard", state="asked")],
    [{"quote": "ميزانيتي 900 ألف", "why": "a price"}])
add(11, "istiraha", "dialect", "استراحة دور واحد، مجلسين واحد للرجال وواحد للحريم، ومسبح ٤ في ٨، وغرفتين نوم، والشارع شرقي عرضه ١٥ متر. لا أبي مصعد ولا أبي ملحق.",
    [F("storeys", "دور واحد", value=1), F("rooms", "مجلسين", role="majlis", scope="building", value=2), F("room_size", "ومسبح ٤ في ٨", role="pool", w=4, d=8, scope="building"),
     F("rooms", "وغرفتين نوم", role="bedroom", scope="building", value=2), F("street", "والشارع شرقي عرضه ١٥ متر", side="E", width=15),
     F("element", "لا أبي مصعد", role="lift", state="ruled_out"), F("annex", "ولا أبي ملحق", state="ruled_out")])
add(12, "apartments", "formal", "عمارة سكنية فيها 12 شقة موزعة على 3 أدوار متكررة فوق دور أرضي للمواقف يتسع لـ 12 سيارة، موقف لكل شقة. كل شقة غرفتا نوم وحمامان.",
    [F("flats", "12 شقة", scope="building", value=12), F("storeys", "3 أدوار متكررة فوق دور أرضي", value=4), F("parking", "لـ 12 سيارة", scope="building", value=12),
     F("rooms", "غرفتا نوم", role="bedroom", scope="flat", value=2), F("rooms", "وحمامان", role="bathroom", scope="flat", value=2)])
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "own.jsonl"), "w", encoding="utf-8") as f:
    for t in T:
        f.write(json.dumps(t, ensure_ascii=False) + "\n")
print(len(T))
