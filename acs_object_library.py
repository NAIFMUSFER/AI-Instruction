"""The 3D object library: default sizes of the kinds the approved model draws,
and how an object's kind or Arabic name resolves to one of them.

Moved out of acs_compiler (owner QA 2026-11-30) so the API can complete a
design's missing object sizes (acs_agent_designer.fill_3d_defaults) without
importing the 3D compiler and its browser-mirrored PBR layer: the compiler
imports these names from here, so there is one table. Standard library only.
"""
import re

OBJ_LIB = {
    # kind: (w, d, h, shape) — الأبعاد افتراضية يغلبها ما يذكره العميل
    "person": (0.50, 0.35, 1.72, "person"), "worker": (0.52, 0.36, 1.74, "person"),
    "visitor": (0.50, 0.35, 1.70, "person"), "engineer": (0.52, 0.36, 1.75, "person"),
    "child": (0.36, 0.26, 1.20, "person"),
    "robot": (0.75, 0.55, 0.35, "robot"), "amr": (0.80, 0.60, 0.32, "robot"),
    "cobot": (0.40, 0.40, 1.30, "robot"),
    "forklift": (1.20, 2.20, 2.30, "forklift"), "reachtruck": (1.10, 2.40, 2.60, "forklift"),
    "car": (1.85, 4.55, 1.45, "car"), "van": (2.00, 5.40, 2.20, "car"),
    "truck": (2.55, 12.0, 4.00, "truck"), "trailer": (2.55, 13.6, 4.10, "truck"),
    "stairs": (1.20, 4.20, 3.20, "stairs"), "elevator": (2.10, 2.30, 3.20, "elevator"),
    "column": (0.45, 0.45, 3.20, "column"), "railing": (3.00, 0.06, 1.10, "railing"),
    "tree": (2.40, 2.40, 4.50, "tree"), "palm": (2.60, 2.60, 6.00, "palm"),
    "plant": (0.60, 0.60, 1.20, "plant"), "planter": (1.60, 0.60, 0.55, "box"),
    "sofa": (2.20, 0.90, 0.80, "sofa"), "armchair": (0.90, 0.85, 0.80, "sofa"),
    "bed": (1.90, 2.10, 0.55, "bed"), "bed_single": (1.05, 2.05, 0.50, "bed"),
    "table": (1.60, 0.90, 0.75, "table"), "dining": (2.20, 1.10, 0.76, "table"),
    "desk": (1.50, 0.75, 0.75, "table"), "chair": (0.48, 0.50, 0.90, "chair"),
    "wardrobe": (2.00, 0.60, 2.30, "box"), "cabinet": (1.20, 0.55, 0.90, "box"),
    "fridge": (0.75, 0.70, 1.85, "box"), "oven": (0.60, 0.60, 0.90, "box"),
    "washer": (0.60, 0.60, 0.85, "box"), "sink": (0.60, 0.50, 0.90, "box"),
    "toilet": (0.40, 0.70, 0.80, "box"), "bath": (1.70, 0.75, 0.55, "box"),
    "counter": (2.40, 0.65, 0.90, "box"), "tv": (1.30, 0.08, 0.75, "panel"),
    "rug": (2.40, 1.60, 0.02, "panel"), "curtain": (2.00, 0.10, 2.40, "panel"),
    "shelf": (1.00, 0.40, 2.00, "shelfobj"), "pallet": (1.20, 1.00, 0.15, "pallet"),
    "box": (0.60, 0.40, 0.40, "box"), "crate": (1.10, 1.10, 1.00, "box"),
    "sign": (1.40, 0.06, 0.45, "panel"), "barrier": (1.50, 0.30, 1.05, "box"),
}
OBJ_AR = {
    "شخص": "person", "رجل": "person", "امرأة": "person", "عامل": "worker", "موظف": "worker",
    "زائر": "visitor", "مهندس": "engineer", "طفل": "child", "أشخاص": "person", "بشر": "person",
    "روبوت": "robot", "ربوت": "robot", "آلي": "robot", "رافعة": "forklift", "رافعة شوكية": "forklift",
    "سيارة": "car", "سيارات": "car", "مركبة": "car", "فان": "van", "شاحنة": "truck", "مقطورة": "trailer",
    "درج": "stairs", "سلم": "stairs", "مصعد": "elevator", "عمود": "column", "أعمدة": "column",
    "درابزين": "railing", "حاجز": "barrier", "شجرة": "tree", "أشجار": "tree", "نخلة": "palm",
    "نبات": "plant", "نباتات": "plant", "حوض نباتات": "planter", "كنبة": "sofa", "أريكة": "sofa",
    "كرسي": "chair", "سرير": "bed", "طاولة": "table", "مكتب": "desk", "طاولة طعام": "dining",
    "خزانة": "wardrobe", "دولاب": "wardrobe", "ثلاجة": "fridge", "فرن": "oven", "غسالة": "washer",
    "مغسلة": "sink", "مرحاض": "toilet", "بانيو": "bath", "مغطس": "bath", "شاشة": "tv", "تلفزيون": "tv",
    "سجادة": "rug", "ستارة": "curtain", "رف": "shelf", "رفوف": "shelf", "بالتة": "pallet",
    "صندوق": "box", "كرتون": "crate", "لوحة": "sign", "كاونتر": "counter",
}

_AR_OBJ_KEYS = sorted(OBJ_AR.keys(), key=len, reverse=True)
_EN_OBJ_KEYS = sorted(OBJ_LIB.keys(), key=len, reverse=True)
_AL_RANGE = "ء-ي"

def _obj_word_in(hay, key):
    """مطابقة بحدود الكلمة (تطابق frontend _wordIn): «رف» لا تطابق «أعرفه»."""
    k = re.escape(key)
    pat = ("(^|[^%s\\w])(?:ال|بال|لل|وال|و|ب|ل)?%s(?:ة|ه|ات|ين|ان|ي)?([^%s\\w]|$)"
           % (_AL_RANGE, k, _AL_RANGE))
    return re.search(pat, " " + hay + " ") is not None

def obj_kind(o):
    """يحلّ نوع العنصر: مباشر بالإنجليزية، ثم مرادف عربي بحدود الكلمة، ثم مفتاح إنجليزي.
    None = مجهول → يُبنى صندوقاً بأبعاده واسمه (لا يُسقَط)."""
    raw = str(o.get("kind") or o.get("name") or "").strip().lower()
    if raw in OBJ_LIB:
        return raw
    for k in _AR_OBJ_KEYS:
        if _obj_word_in(raw, k.lower()):
            return OBJ_AR[k]
    for k in _EN_OBJ_KEYS:
        if _obj_word_in(raw, k):
            return k
    return None
