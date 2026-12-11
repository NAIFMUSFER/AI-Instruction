"""Layout saved by live job f5637e48 (2026-12-11, a two-storey villa on 20 × 30 m, quick
generation from the members' page): outline + two plan chunks, then one repair and
PLAN_LAYOUT_INCOMPLETE. Kept as Python, not a .json file under tests/, so the real-model
corpus scans do not count this deliberately defective layout.

Its faults: the ground living room runs 0.25 m into the stair room, the upper storey has
no corridor (six rooms touch neither the landing nor each other's way to it), and the
driver's room is reached only through the guests' WC.
"""
import copy
import json

LIVE_JOB = json.loads(r'''
{
 "building": {
  "meta": {
   "acs_plan_contract": "acs.plan-chunks/1.0.0"
  },
  "site": {
   "d": 30.0,
   "w": 20.0
  },
  "floors": {
   "upper": {
    "rooms": [
     {
      "id": "landing_up",
      "name": "بسطة الدرج",
      "rect": [
       9.68,
       8.6,
       2.0,
       4.25
      ],
      "role": "lobby",
      "walls": "all",
      "wall_h": 3.6,
      "unit_id": "villa1"
     },
     {
      "id": "stairs_up",
      "name": "درج",
      "rect": [
       7.55,
       8.6,
       2.13,
       4.25
      ],
      "role": "stairs",
      "walls": "all",
      "wall_h": 3.6,
      "core_id": "core_main",
      "unit_id": "villa1"
     },
     {
      "id": "bedroom_master",
      "name": "غرفة النوم الرئيسية",
      "rect": [
       1.6,
       5.6,
       5.0,
       4.5
      ],
      "role": "bedroom",
      "walls": "all",
      "wall_h": 3.6,
      "unit_id": "villa1"
     },
     {
      "id": "bathroom_master",
      "name": "حمام الرئيسية",
      "rect": [
       6.6,
       5.6,
       2.0,
       2.4
      ],
      "role": "bathroom",
      "walls": "all",
      "wall_h": 3.6,
      "unit_id": "villa1"
     },
     {
      "id": "bedroom_2",
      "name": "غرفة نوم ٢",
      "rect": [
       1.6,
       10.1,
       4.0,
       4.0
      ],
      "role": "bedroom",
      "walls": "all",
      "wall_h": 3.6,
      "unit_id": "villa1"
     },
     {
      "id": "bedroom_3",
      "name": "غرفة نوم ٣",
      "rect": [
       1.6,
       14.1,
       4.0,
       4.0
      ],
      "role": "bedroom",
      "walls": "all",
      "wall_h": 3.6,
      "unit_id": "villa1"
     },
     {
      "id": "bedroom_4",
      "name": "غرفة نوم ٤",
      "rect": [
       1.6,
       18.1,
       4.0,
       4.0
      ],
      "role": "bedroom",
      "walls": "all",
      "wall_h": 3.6,
      "unit_id": "villa1"
     },
     {
      "id": "bathroom_shared",
      "name": "الحمام المشترك",
      "rect": [
       5.6,
       18.1,
       2.0,
       2.4
      ],
      "role": "bathroom",
      "walls": "all",
      "wall_h": 3.6,
      "unit_id": "villa1"
     }
    ]
   },
   "ground": {
    "rooms": [
     {
      "id": "entry_lobby",
      "name": "بهو المدخل",
      "rect": [
       7.55,
       5.6,
       4.0,
       3.0
      ],
      "role": "lobby",
      "walls": "all",
      "unit_id": "villa1"
     },
     {
      "id": "majlis_hall",
      "name": "المجلس",
      "rect": [
       1.6,
       5.6,
       5.95,
       5.7
      ],
      "role": "majlis",
      "walls": "all",
      "unit_id": "villa1"
     },
     {
      "id": "living_hall",
      "name": "الصالة",
      "rect": [
       1.6,
       11.3,
       6.2,
       5.2
      ],
      "role": "living",
      "walls": "all",
      "unit_id": "villa1"
     },
     {
      "id": "kitchen_main",
      "name": "المطبخ",
      "rect": [
       1.6,
       16.5,
       4.2,
       3.7
      ],
      "role": "kitchen",
      "walls": "all",
      "unit_id": "villa1"
     },
     {
      "id": "wc_guest",
      "name": "دورة مياه الضيوف",
      "rect": [
       11.55,
       5.6,
       1.8,
       2.4
      ],
      "role": "bathroom",
      "walls": "all",
      "unit_id": "villa1"
     },
     {
      "id": "driver_room1",
      "name": "غرفة السائق",
      "rect": [
       13.35,
       5.6,
       3.0,
       3.0
      ],
      "role": "driver_room",
      "walls": "all",
      "unit_id": "villa1"
     },
     {
      "id": "wc_driver",
      "name": "دورة مياه السائق",
      "rect": [
       16.35,
       5.6,
       1.6,
       1.8
      ],
      "role": "bathroom",
      "walls": "all",
      "unit_id": "villa1"
     },
     {
      "id": "stairs_gf",
      "name": "الدرج",
      "rect": [
       7.55,
       8.6,
       2.13,
       4.25
      ],
      "role": "stairs",
      "walls": "all",
      "core_id": "core_main",
      "unit_id": "villa1"
     }
    ]
   }
  },
  "levels": [
   {
    "id": "L0",
    "name": "الدور الأرضي",
    "index": 0,
    "template": "ground"
   },
   {
    "id": "L1",
    "name": "الدور الأول",
    "index": 1,
    "template": "upper"
   }
  ],
  "wall_h": 3.6,
  "wall_t": 0.2,
  "floor_height": 3.6,
  "_opening_identity": {
   "next": 0,
   "schema": "acs.opening-identity/1"
  }
 },
 "plot": {
  "parking": {
   "placement": "front_setback"
  },
  "streets": [],
  "setbacks_m": {},
  "landing_entries": false
 },
 "brief": "فيلا دورين على أرض 20 × 30 م، والمدخل من الشمال على شارع بعرض 15 م. الارتداد 6 م من الشارع و2 م من الجوانب والخلف. بدون قبو. مجلس رجال 5.75 × 5.50 م قرب المدخل، والمجلس بزاوية دائرية. صالة 6 × 5 م، والصالة بجدار مائل على الحديقة. مطبخ 4 × 3.5 م ومقلط، وغرفة نوم ماستر بحمامها وثلاث غرف نوم، وثلاثة حمامات، وغرفة سائق. مسبح 8 × 4 م في الحديقة الخلفية، ومواقف لسيارتين أمام الفيلا.\n\nنوع المشروع: سكني / عمارة / فيلا\nبرنامج الفيلا: 4 غرف نوم، منها غرفة نوم رئيسية بحمام خاص؛ 4 حمامات ودورات مياه منها دورة مياه للضيوف والحمام الخاص ودورة مياه لكل غرفة خدمة وحمام مشترك لغرف النوم الأخرى؛ بدون غرفة خادمة؛ غرفة سائق.\nغرف نوم بحمام خاص: 1\nغرفة السائق: 1\nتصور الفيلا المختار: بيت عائلي مدمج — أقل مساحة مبنية لنفس عدد الغرف، فتبقى مساحة أكبر للحديقة والمواقف.\nالمدينة: غير محددة؛ جهة الشارع: لا أعرف الآن.",
 "requirements": [
  {
   "id": "brief-0",
   "metric": "site_width_m",
   "source": "inferred",
   "evidence": "أرض 20 × 30 م",
   "expected": 20,
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 28,
    "start": 15
   }
  },
  {
   "id": "brief-1",
   "metric": "site_depth_m",
   "source": "inferred",
   "evidence": "أرض 20 × 30 م",
   "expected": 30,
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 28,
    "start": 15
   }
  },
  {
   "id": "brief-2",
   "metric": "level_count",
   "source": "requested",
   "evidence": "دورين",
   "expected": 2,
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 10,
    "start": 5
   }
  },
  {
   "id": "brief-3",
   "role": "majlis",
   "basis": "clear",
   "count": 1,
   "label": "مقاس المجلس",
   "shown": "5.75 × 5.5 م صافٍ بين الوجوه الداخلية للجدران",
   "sides": [
    5.75,
    5.5
   ],
   "family": "majlis",
   "metric": "stated_room_size_m",
   "source": "requested",
   "evidence": "مجلس رجال 5.75 × 5.50",
   "expected": 31.63,
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 146,
    "start": 125
   }
  },
  {
   "id": "brief-4",
   "role": "living",
   "basis": "clear",
   "count": 1,
   "label": "مقاس الصالة",
   "shown": "6 × 5 م صافٍ بين الوجوه الداخلية للجدران",
   "sides": [
    6,
    5
   ],
   "family": "living",
   "metric": "stated_room_size_m",
   "source": "requested",
   "evidence": "صالة 6 × 5",
   "expected": 30,
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 194,
    "start": 184
   }
  },
  {
   "id": "brief-5",
   "role": "kitchen",
   "basis": "clear",
   "count": 1,
   "label": "مقاس المطبخ",
   "shown": "4 × 3.5 م صافٍ بين الوجوه الداخلية للجدران",
   "sides": [
    4,
    3.5
   ],
   "family": "kitchen",
   "metric": "stated_room_size_m",
   "source": "requested",
   "evidence": "مطبخ 4 × 3.5",
   "expected": 14,
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 242,
    "start": 230
   }
  },
  {
   "id": "brief-6",
   "role": "bedroom",
   "metric": "room_count",
   "source": "requested",
   "evidence": "وغرفة نوم ماستر بحمامها وثلاث غرف نوم",
   "expected": 4,
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 289,
    "start": 252
   }
  },
  {
   "id": "brief-7",
   "role": "bathroom",
   "metric": "room_count",
   "source": "requested",
   "evidence": "بحمامها وثلاث غرف نوم، وثلاثة حمامات",
   "expected": 4,
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 304,
    "start": 268
   }
  },
  {
   "id": "brief-entrance-side",
   "role": "main",
   "label": "المدخل الرئيسي",
   "shown": "الشمال",
   "metric": "stated_entrance_side",
   "source": "requested",
   "evidence": "المدخل من الشمال",
   "expected": "N",
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 47,
    "start": 31
   }
  },
  {
   "id": "brief-shape",
   "label": "المجلس بزاوية دائرية",
   "shown": "يُرسم بجدران مستقيمة — الشكل المنحني أو المائل غير مدعوم بعد",
   "metric": "stated_shape",
   "source": "requested",
   "evidence": "المجلس بزاوية دائرية",
   "expected": "curved",
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 182,
    "start": 162
   }
  },
  {
   "id": "brief-shape-2",
   "label": "الصالة بجدار مائل",
   "shown": "يُرسم بجدران مستقيمة — الشكل المنحني أو المائل غير مدعوم بعد",
   "metric": "stated_shape",
   "source": "requested",
   "evidence": "الصالة بجدار مائل",
   "expected": "angled",
   "confirmed": true,
   "source_id": "brief:text",
   "source_span": {
    "end": 216,
    "start": 199
   }
  },
  {
   "id": "villa-ensuite_bedroom_count-all",
   "metric": "ensuite_bedroom_count",
   "source": "inferred",
   "evidence": "غرف نوم بحمام خاص: 1",
   "expected": 1,
   "confirmed": true,
   "source_id": "brief:villa-program",
   "source_span": {
    "end": 633,
    "start": 613
   }
  },
  {
   "id": "villa-room_count-driver_room",
   "role": "driver_room",
   "metric": "room_count",
   "source": "inferred",
   "evidence": "غرفة السائق: 1",
   "expected": 1,
   "confirmed": true,
   "source_id": "brief:villa-program",
   "source_span": {
    "end": 648,
    "start": 634
   }
  }
 ]
}''')


def live_job():
    """(building, brief, requirements, plot block) of the live job, a fresh copy each time."""
    data = copy.deepcopy(LIVE_JOB)
    return data["building"], data["brief"], data["requirements"], data["plot"]
