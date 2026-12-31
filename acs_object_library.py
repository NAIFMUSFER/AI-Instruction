"""The 3D object library: default sizes of the kinds the approved model draws,
and how an object's kind or Arabic name resolves to one of them.

Moved out of acs_compiler (owner QA 2026-11-30) so the API can complete a
design's missing object sizes (acs_agent_designer.fill_3d_defaults) without
importing the 3D compiler and its browser-mirrored PBR layer: the compiler
imports these names from here, so there is one table. Standard library only.

2026-12-25: the page draws from the same table. tools/build_object_library.py writes it
to public/app/generated/object-library.mjs, and public/app/core/object-kinds.mjs is the
twin of the rules below (which piece a word names, its material, a parking bay's lines, a
ramp's climb). tests/remediation/test_object_library.mjs holds the two to each other.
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
    "rug": (2.40, 1.60, 0.02, "mat"), "curtain": (2.00, 0.10, 2.40, "panel"),
    "shelf": (1.00, 0.40, 2.00, "shelfobj"), "pallet": (1.20, 1.00, 0.15, "pallet"),
    "box": (0.60, 0.40, 0.40, "box"), "crate": (1.10, 1.10, 1.00, "box"),
    "sign": (1.40, 0.06, 0.45, "panel"), "barrier": (1.50, 0.30, 1.05, "box"),
    # A plan's own pieces (PLAN_KINDS): a car's bay is lines on the floor, a shower is its tray,
    # an ablution seat is glazed, and a ramp climbs. They were wooden blocks (audit, 25 Dec 2026).
    "parking": (2.50, 5.50, 0.02, "stall"), "ramp": (3.50, 6.00, 0.30, "ramp"),
    "shower": (0.90, 0.90, 0.10, "box"), "ablution": (0.50, 0.50, 0.45, "box"),
}
# Pieces a plan states and a person does not add from the studio's list of objects.
PLAN_KINDS = ("parking", "ramp", "shower", "ablution")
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

# A design's other words for the same pieces, English in the singular. acs_agent_designer reads
# this table too, where the import completes a size the design left out.
LIBRARY_WORDS = {
    "wc": "toilet", "urinal": "toilet", "toilet seat": "toilet", "basin": "sink", "washbasin": "sink",
    "lavatory": "sink", "handwash": "sink", "shelving": "shelf", "gondola": "shelf", "shelving unit": "shelf", "bookcase": "shelf",
    "bookshelf": "shelf", "workstation": "desk", "couch": "sofa", "settee": "sofa", "bathtub": "bath", "tub": "bath",
    "refrigerator": "fridge", "cooker": "oven", "stove": "oven", "washing": "washer", "washing machine": "washer",
    "dryer": "washer", "carpet": "rug", "mat": "rug", "prayer": "rug", "prayer row": "rug", "prayer line": "rug",
    "stool": "chair", "seat": "chair", "television": "tv", "dining table": "dining",
    "fork lift": "forklift", "reach truck": "reachtruck", "flower bed": "planter", "planting bed": "planter",
    "parking bay": "parking", "parking space": "parking", "parking stall": "parking", "parking spot": "parking",
    "parking slot": "parking", "car park": "parking", "car parking": "parking", "car bay": "parking", "car stall": "parking",
    "car space": "parking", "disabled bay": "parking", "accessible bay": "parking", "shower tray": "shower",
    "ablution seat": "ablution", "ablution stool": "ablution", "ablution unit": "ablution", "ablution station": "ablution",
    "ablution basin": "ablution", "ablution tap": "ablution",
    "رافعة متوازنة": "forklift", "رافعة ريتش": "reachtruck", "ريتش تراك": "reachtruck",
    "موقف": "parking", "مواقف": "parking", "منحدر": "ramp", "سجاد": "rug", "سجاجيد": "rug", "صف صلاة": "rug",
    "صفوف الصلاة": "rug", "صف المصلين": "rug", "صفوف المصلين": "rug", "حوض غسيل": "sink", "حوض استحمام": "bath",
    "حوض زهور": "planter", "حوض زراعة": "planter", "دش": "shower", "كرسي وضوء": "ablution", "مقعد وضوء": "ablution",
    "مقاعد وضوء": "ablution", "ميضأة": "ablution", "مواضئ": "ablution",
    # The words of a home and an office (second check, 25 Dec 2026): sofas, chairs and tables said in the
    # plural, a seat, a kitchen island stood as grey blocks. An Arabic plural is a word of its own.
    "kitchen island": "counter", "freezer": "fridge", "nightstand": "table", "shower cabin": "shower", "shower enclosure": "shower",
    "كنب": "sofa", "كنبات": "sofa", "طقم كنب": "sofa", "أرائك": "sofa", "اريكة": "sofa", "كراسي": "chair", "مقعد": "chair",
    "مقاعد": "chair", "كرسي حمام": "toilet", "كرسي مرحاض": "toilet", "مقعد حمام": "toilet", "مقعد مرحاض": "toilet",
    "طاولات": "table", "كومدينة": "table", "كومدينو": "table", "تسريحة": "table", "طاولات طعام": "dining", "مكاتب": "desk",
    "أسرة": "bed", "اسرة": "bed", "خزائن": "wardrobe", "دواليب": "wardrobe", "خزانة مطبخ": "cabinet", "خزائن مطبخ": "cabinet",
    "دولاب مطبخ": "cabinet", "دواليب مطبخ": "cabinet", "جزيرة مطبخ": "counter", "حوض مطبخ": "sink", "مغاسل": "sink",
    "مراحيض": "toilet", "كابينة دش": "shower", "ثلاجات": "fridge", "فريزر": "fridge", "أفران": "oven", "موقد": "oven",
    "غسالات": "washer", "شاشات": "tv", "ستائر": "curtain", "أرفف": "shelf", "ارفف": "shelf", "بالتات": "pallet",
    "صناديق": "box", "كراتين": "crate", "نخيل": "palm", "حواجز": "barrier", "شاحنات": "truck", "رافعات شوكية": "forklift",
}
# Words that name a piece only when they are its whole name: «رافعة سيارات» is a car lift, no forklift.
ALONE = {"stall": "parking", "رافعة": "forklift", "island": "counter", "جزيرة": "counter"}
# Names whose noun is known and whose piece is another: each is a neutral block of its own size.
NOT_A_KIND = ("hand truck", "pallet truck", "platform truck", "pump truck", "sack truck", "hand dryer", "hair dryer",
              "heat sink", "power plant", "treatment plant", "chiller plant", "cooling plant", "لوحة كهرباء", "لوحة كهربائية",
              "لوحة توزيع", "لوحة تحكم", "لوحة مفاتيح", "عمود إنارة")
# Words after the noun that only tell which one it is: bed_double, sofa_l_shape, stairs_main.
AFTER_THE_NOUN = ("single", "double", "twin", "king", "queen", "main", "left", "right", "small", "large", "big", "round",
                  "corner", "shape", "shaped", "north", "south", "east", "west", "male", "female", "set", "seater")
# What follows these is about the piece, not the piece: «dining table for 8», «desk with chair».
ABOUT_THE_NOUN = ("for", "with", "near", "beside")

# Materials by kind, else by the shape a kind is built as.
OBJ_MAT = {"person": "skin", "robot": "robot", "car": "paint_car", "truck": "paint_car",
           "forklift": "guard", "tree": "leaf", "palm": "leaf", "plant": "leaf",
           "column": "concrete_m", "stairs": "concrete_m", "elevator": "frame",
           "railing": "frame", "shelfobj": "deck", "pallet": "pallet", "panel": "tv", "mat": "fabric",
           "sofa": "furn_soft", "bed": "furn_soft", "chair": "furn", "table": "furn", "box": "furn",
           "sink": "sanitary", "toilet": "sanitary", "bath": "sanitary", "shower": "sanitary", "ablution": "sanitary",
           "stall": "paint_zone", "ramp": "concrete_m"}
NEUTRAL = "neutral"         # a piece of no known kind: a grey block of its own size, never wood
UNSTATED_MAT = "furn"       # what the import writes where a design states no material
STALL_PAINT = "#e8b21c"     # a bay's lines, where the plan states no colour: road yellow, seen on a pale floor
STALL_LINE_M, BAY_WIDTH_M, RAMP_MARK_M = 0.10, 2.50, 0.05

_AR_PREFIX, _AR_SUFFIX = "(?:وال|بال|لل|ال|و|ب|ل)?", "(?:ة|ه|ات|ين|ان|ي)?"
_ARABIC = re.compile("[ء-ي]")
_SPLIT = re.compile(r"[\s_\-/.,،()\[\]:+#]+")
_COUNTED = re.compile("^(?:[0-9٠-٩]+[a-z]?|[a-z])$")          # which one: «2», «1a», «L»
_NUMBERED = re.compile("^(.*[a-zء-ي])[0-9٠-٩]+$")            # chair2


def singular(word):
    """An English word in the singular («shelves» -> «shelf»)."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("ves"):
        return word[:-3] + "f"
    if len(word) > 4 and word.endswith(("ches", "shes", "sses", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _nouns():
    """({English phrase: kind}, [(Arabic pattern, kind)]), the longest first; None: another piece."""
    said = {**{k.replace("_", " "): k for k in OBJ_LIB}, **OBJ_AR, **LIBRARY_WORDS, **dict.fromkeys(NOT_A_KIND)}
    said = {k: v for k, v in said.items() if k not in ALONE}
    arabic = sorted((k for k in said if _ARABIC.search(k)), key=lambda k: (-len(k.split(" ")), -len(k), k))
    return ({k: v for k, v in said.items() if not _ARABIC.search(k)},
            [(re.compile("^" + " ".join(_AR_PREFIX + w + _AR_SUFFIX for w in k.split(" ")) + "(?: |$)"), said[k]) for k in arabic])


_ENGLISH, _ARABIC_NOUNS = _nouns()


def _kind_of(name):
    if name in OBJ_LIB:
        return name
    words = [w for w in (_NUMBERED.sub(r"\1", w) for w in _SPLIT.split(name)) if w]
    if not words:
        return None
    if _ARABIC.search(words[0]):
        words = [w for w in words if not _COUNTED.match(w)]
        text = " ".join(words)
        return next((kind for pattern, kind in _ARABIC_NOUNS if pattern.match(text)), None) or ALONE.get(text)
    words = words[:next((i for i, w in enumerate(words) if i and w in ABOUT_THE_NOUN), len(words))]
    while words:
        for n in range(min(3, len(words)), 0, -1):
            head = words[-n:]
            for last in (head[-1], singular(head[-1])):
                text = " ".join(head[:-1] + [last])
                if text in _ENGLISH:
                    return _ENGLISH[text]
        alone = ALONE.get(singular(words[0])) if len(words) == 1 else None
        if alone or not (_COUNTED.match(words[-1]) or words[-1] in AFTER_THE_NOUN):
            return alone
        words = words[:-1]
    return None


def obj_kind(o):
    """The library's kind of an element, from its kind, else its name; None: unknown.

    The noun of the name decides: the first word of an Arabic name, the last of an English
    one, with the words that only tell which one left out. Any known word inside the name used
    to decide: a visitor's chair was a visitor, a car lift a car (review, 25 Dec 2026).
    None = a neutral block of the element's own size, with its name; nothing is dropped.
    Twin of objKind in public/app/core/object-kinds.mjs."""
    return _kind_of(str(o.get("kind") or o.get("name") or "").strip().lower())


def arabic_name(o, unknown="قطعة أثاث"):
    """What a message calls a piece: its own Arabic name, else the library's one word for its kind."""
    said = next((str(o[k]).strip() for k in ("label", "name") if _ARABIC.search(str(o.get(k) or ""))), "")
    kind = obj_kind(o)
    return said[:60] or next((word for table in (OBJ_AR, LIBRARY_WORDS) for k in (kind, str(kind).split("_")[0])
                              for word, of in table.items() if of == k and _ARABIC.search(word) and " " not in word), unknown)


def obj_material(o, kind):
    """The material an element is drawn in: the one its design states, else its kind's, else
    grey. Twin of objMaterial in public/app/core/object-kinds.mjs."""
    said = o.get("mat")
    if said and said != UNSTATED_MAT:
        return said
    return NEUTRAL if kind not in OBJ_LIB else OBJ_MAT.get(kind) or OBJ_MAT[OBJ_LIB[kind][3]]


def stall_lines(w, d, bays=None):
    """The painted strips [x, z, width, depth] of a car bay w x d about its middle, or of a row
    of ``bays`` side by side in it, divided the way that leaves each nearest a car's width.
    Twin of stallLines in public/app/core/object-kinds.mjs."""
    n = int(bays) if type(bays) in (int, float) and bays == bays // 1 and 1 <= bays <= 200 else 1
    t = min(STALL_LINE_M, w / 4.0, d / 4.0)
    out = [(0.0, -d / 2 + t / 2, w, t), (0.0, d / 2 - t / 2, w, t),
           (-w / 2 + t / 2, 0.0, t, d - 2 * t), (w / 2 - t / 2, 0.0, t, d - 2 * t)]
    across = abs(w / n - BAY_WIDTH_M) <= abs(d / n - BAY_WIDTH_M)
    for i in range(1, n):
        out.append((-w / 2 + w * i / n, 0.0, t, d - 2 * t) if across else (0.0, -d / 2 + d * i / n, w - 2 * t, t))
    return out


_OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}


def _level(value):
    return float(value) if type(value) in (int, float) and abs(value) < 1e6 else None


def ramp_climb(o, h, base_y):
    """(foot, rise, way) of a ramp: from its lower to its higher level where the design states
    both ("from", "to"), else its height from its room's floor. ``way`` is the side it climbs
    towards ("direction", from the one to the other, or away from "down"). Where no way is stated it is only marked on
    the floor: the way up is not invented. Twin of rampClimb in public/app/core/object-kinds.mjs."""
    low, high = _level(o.get("from")), _level(o.get("to"))
    both = low is not None and high is not None
    foot, rise = (min(low, high), abs(high - low)) if both else (base_y, h)
    way, down = str(o.get("direction") or "").strip().upper(), str(o.get("down") or "").strip().upper()
    way = (_OPPOSITE[way] if both and low > high else way) if way in _OPPOSITE else _OPPOSITE.get(down)
    return foot, max(rise, 0.02) if way else min(max(rise, 0.02), RAMP_MARK_M), way
