# -*- coding: utf-8 -*-
# =============================================================================
# acs_validate.py  --  طبقة التحقّق الهندسي + الإصلاح الذاتي
# تفحص Building JSON قبل البناء وتُعيد قائمة مخالفات مفهومة، لتُرسَل للنموذج ليصلحها.
# Model geometry and legacy planning hints only. No regulatory evaluation is
# performed: no authoritative jurisdiction, rule source or version is loaded.
#
# نطاق الفحص (F-51): كان هذا الملفّ يفحص كل قالب طابق **معزولاً** — يمرّ على
# b["floors"] ولا يقرأ b["levels"] إطلاقاً. نتيجة ذلك أن فئتين كاملتين من
# الأعطال كانتا غير مرئيتين بالبناء لا بالمصادفة:
#
#   • كل ما هو **رأسيّ**: عمود درج أو مصعد لا يتطابق بين الأدوار، طابق يشير
#     إلى قالب غير معرَّف، حيّز في الأعلى بلا ما يسنده أسفله. المدقّق كان
#     يعلن «٠ مشاكل» على نموذج فيه ٢٢، أخطرها من هذه الفئة بالضبط.
#   • كل ما هو **طوبولوجيّ**: فراغ لا يوصل إليه باب، باب يفتح على لا شيء،
#     نافذة على جدار داخلي، فتحتان تتراكبان على الحافة نفسها.
#
# الحدّ لم يتغيّر: هندسة وطوبولوجيا فقط. لا عتبة تنظيمية ولا كمّية مطلوبة
# تدخل من هنا — تلك مهامّ مراجعة يكشفها acs_engineering_authority بحالة
# NOT_EVALUATED، ولا تُصنَّع هنا كأخطاء إصلاح.
# =============================================================================

import itertools
import re

import acs_core_align as CA    # stairs, lifts and shafts: what they are, and one place on every storey
import acs_room_shape as RS    # bays and chamfers
from acs_geometry_contract import CAR_WORDS, court, exterior_space, role_words   # what is outdoors
from acs_storey_names import said_name

MIN_ROOM_AREA = 1.0        # م² — أصغر من ذلك غالباً خطأ
SPLIT_AREA = 30.0          # م² — حيّز أكبر من هذا يجب تفتيته لغرف (سكني فقط)
MIN_CORRIDOR_W = 1.2       # م — أقل عرض ممر
OUTLET_H = 0.40            # م
SWITCH_H = 1.20            # م
GENERIC_IDS = ("apt", "apartment", "unit", "flat", "shaqqa", "شقة")
# ما لا يدخله أحد: لا يتطلّب باباً أو إنارة أو كاشف دخان
UNMANNED = ("parapet", "solar", "tank", "condenser", "ac_unit", "سور", "شمسي", "خزان")
# كلمات المعرّف لحيّز خارجي، تُقرأ فقط حين لا يحمل الحيّز استخداماً (مخططات قديمة)
OUTDOOR = UNMANNED + ("balcony", "terrace", "seating", "garden", "yard", "roof_", "بلكونة", "حديقة")
# غلاف المبنى: مستطيل يحيط بكل شيء — يُستثنى من فحص التداخل
ENVELOPE = ("envelope", "shell", "perimeter", "parapet", "building_shell", "غلاف", "سور")

# أقل عرض ممرّات صناعية (م)
IND_AISLE = {"forklift": 3.4, "amr": 1.2, "pedestrian": 1.2, "one_way": 3.0}


def transcribed(b):
    """A plan read from the owner's own file (server-stamped receipt, not provider text).

    Only the doors visible in that file are drawn, so a room without a visible
    door or path is a disclosed review note there, never a blocking error."""
    src = (b.get("meta") or {}).get("acs_plan_source") if isinstance(b, dict) else None
    return isinstance(src, dict) and src.get("mode") in ("preserve", "revise")


def _stated(room):
    """A room's role, or None when it has none that says anything (a plan older than roles)."""
    role = str((room or {}).get("role") or "").strip().lower()
    return None if role in CA.SILENT_ROLES else role


def _said(rid, room=None):
    """What a space is, for the word checks: its role, and its id only where it states none. An
    id is a hidden name: «garden_bedroom» is a bedroom, and one car shade is open under any id
    (audit 2026-12-25)."""
    return _stated(room) or str(rid).lower()


def _is_envelope(rid, room=None):
    return any(k in _said(rid, room) for k in ENVELOPE)


def _enclosed(r):
    """False only for a space that declares no wall on any side."""
    walls = r.get("walls")
    if isinstance(walls, str) and walls.lower() in ("none", "line"):
        return False
    return not (isinstance(walls, list) and not walls)


# A court or light well inside the building, open to the sky («فناء», «منور»).
# Live 2026-12-07: a designer's 2 x 3.8 m light well, onto which both flats'
# kitchens and en-suites open their only windows, was left out of building.json
# and blocked approval as a void no room covers; named as a room it was blocked
# again, for having no door and for the windows onto it. Windows onto it look
# outdoors, and it needs no door (acs_residential_access.OPEN_AIR_ROLES).
# Under a roof or a storey: outdoors only where no wall closes them, and what is over them rests on them.
COVERED_WORDS = CAR_WORDS | {"porch", "portico", "canopy", "garage"}


def _is_outdoor(rid, room=None):
    """Open to the sky, or a thing nobody walks into (a tank, a parapet)."""
    said = _said(rid, room)
    if _stated(room) is None:
        return any(k in said for k in OUTDOOR)
    return (court(room) or exterior_space(room) and not role_words(room)[1] & COVERED_WORDS
            or any(k in said for k in UNMANNED))


def _needs_door(rid, room):
    """A space walls close and people enter: not a car's place, nor a shaft pipes run in."""
    from acs_residential_access import shaft
    said = _said(rid, room)
    return (_enclosed(room) and not _is_outdoor(rid, room) and not room.get("docks") and not shaft(room)
            and not any(k in said for k in CAR_WORDS))


PIPE_CLEAR_M = 0.20        # م — أقل من ذلك بين جدارين لا يمر فيه أنبوب صرف


def _pipe_space(b, room, side):
    """A shaft pipes and ducts run in, by its role or, with none, its name («منور خدمات»), with room
    left between its walls. Nobody stands in one, so MIN_ROOM_AREA is no measure of it: four shafts
    of 0.85 x 0.95 m blocked the approval of a block of flats (28 Dec 2026). A store or a cupboard
    beside one («void_store», «riser_cupboard») is a room like any other."""
    from acs_residential_access import shaft
    meta = b.get("meta") if isinstance(b.get("meta"), dict) else {}
    walls = [RS.wall_t_of(b, room)] + [v for v in (meta.get("interior_wall_t"),) if _finite(v) and v > 0]
    return (shaft(room) and (CA.core_kind(room) == "shaft" or role_words(room)[0] == "void")
            and side - min(walls) >= PIPE_CLEAR_M - 1e-6)


def _whole_flat(rid, room):
    """A whole flat drawn as one room: its role ends in the word («apartment»), or, with no role,
    its id holds it («apt_a»). A dining room of unit_a, or a community hall, is no flat."""
    words = [w for w in re.split(r"[\W\d_]+", _said(rid, room)) if w]
    return bool(set(words[-1:] if _stated(room) else words) & set(GENERIC_IDS))


def _is_open_zone(r):
    """منطقة تشغيلية مفتوحة (مستودع/مصنع): محدّدة بدهان أرضي لا بجدران —
    لا تُطالَب بباب ولا كاشف دخان لكل حيّز، ولها أن تكون كبيرة جداً."""
    return str(r.get("walls", "")).lower() in ("none", "line", "low", "rail") or bool(r.get("role"))


# أدنى تراكب يُعدّ جداراً مشتركاً حقيقياً لا ملامسة ركن (م).
SHARED_EDGE_MIN = 0.60
# تفاوت هندسي: نصف سماكة الجدار المعتادة. تحته رقمٌ لا مسافة.
GEOM_TOL = 0.05
# سقف بلاغات كل فحص على حدة: التقرير للنموذج ليصلح، لا لِيُغرَق.
PER_CHECK_CAP = 8
# The start of the line that names two openings over each other: template, room, wall.
OVERLAP_LINE = "[%s/%s] فتحتان متراكبتان في الجدار %s "


def _finite(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return f == f and f not in (float("inf"), float("-inf"))


def _legs_span(lo, hi, rect, edge, room):
    """[lo, hi] (absolute, along the edge) less the room's chamfer legs on ``edge``."""
    if not RS.has_shape(room):
        return lo, hi
    first, last, _ = RS.legs(room, edge, list(rect))
    origin = rect[0] if edge in ("N", "S") else rect[1]
    return max(lo, origin + first), min(hi, origin + last)


def _shared_edge_shaped(a, b, ra, rb):
    """_shared_edge for rooms with chamfers: a wall the corner cut removed is not shared."""
    ax, az, aw, ad = a
    bx, bz, bw, bd = b
    for ea, eb, touch in (("E", "W", abs(ax + aw - bx) <= GEOM_TOL), ("W", "E", abs(bx + bw - ax) <= GEOM_TOL)):
        if touch:
            lo, hi = _legs_span(max(az, bz), min(az + ad, bz + bd), a, ea, ra)
            lo, hi = _legs_span(lo, hi, b, eb, rb)
            return hi - lo if hi > lo else 0.0
    for ea, eb, touch in (("S", "N", abs(az + ad - bz) <= GEOM_TOL), ("N", "S", abs(bz + bd - az) <= GEOM_TOL)):
        if touch:
            lo, hi = _legs_span(max(ax, bx), min(ax + aw, bx + bw), a, ea, ra)
            lo, hi = _legs_span(lo, hi, b, eb, rb)
            return hi - lo if hi > lo else 0.0
    return 0.0


def _shared_edge(a, b, ra=None, rb=None):
    """هل يتلامس المستطيلان على جدار مشترك بطول كافٍ؟ يعيد الطول أو 0.

    ra / rb: the rooms, when known; a chamfer's legs are left out of the shared wall."""
    if RS.has_shape(ra) or RS.has_shape(rb):
        return _shared_edge_shaped(a, b, ra, rb)
    ax, az, aw, ad = a
    bx, bz, bw, bd = b
    # جدار رأسي (يتشاركان قيمة x)
    if abs(ax + aw - bx) <= GEOM_TOL or abs(bx + bw - ax) <= GEOM_TOL:
        ov = min(az + ad, bz + bd) - max(az, bz)
        return ov if ov > 0 else 0.0
    # جدار أفقي (يتشاركان قيمة z)
    if abs(az + ad - bz) <= GEOM_TOL or abs(bz + bd - az) <= GEOM_TOL:
        ov = min(ax + aw, bx + bw) - max(ax, bx)
        return ov if ov > 0 else 0.0
    return 0.0


def _on_site_boundary(rect, W, D):
    """الحوافّ التي تقع على حدّ الأرض — الأبواب عليها أبواب خارجية مشروعة."""
    x, z, w, d = rect
    out = set()
    if abs(z) <= GEOM_TOL:
        out.add("N")
    if abs(z + d - D) <= GEOM_TOL:
        out.add("S")
    if abs(x) <= GEOM_TOL:
        out.add("W")
    if abs(x + w - W) <= GEOM_TOL:
        out.add("E")
    return out


def _opening_plan(o):
    """أبعاد الفتحة على مسقط الجدار، أو None إن تعذّر فحصها هندسياً."""
    edge = o.get("edge")
    offset, width = o.get("offset", 0), o.get("width", 0.9)
    if edge not in ("N", "S", "E", "W"):
        return None
    if not _finite(offset) or not _finite(width) or float(width) <= 0:
        return None
    return edge, float(offset), float(width)


def _opening_vertical(o, kind):
    """الارتفاع المصرّح به فقط؛ لا نخترع جلسة نافذة أو ارتفاع باب."""
    h = o.get("height")
    sill = 0 if kind == "doors" else o.get("sill")
    if not _finite(h) or not _finite(sill) or float(h) <= 0 or float(sill) < 0:
        return None
    return float(sill), float(sill) + float(h)


def _opening_vertical_overlap(a, b, same_kind):
    # الفحص القديم من المسقط محفوظ لفتحتين من النوع نفسه عند غياب الارتفاع.
    # بين باب ونافذة لا يكفي المسقط: قد تكون النافذة فوق الباب تماماً.
    if a is None or b is None:
        return same_kind
    return a[0] < b[1] - GEOM_TOL and b[0] < a[1] - GEOM_TOL


def _edge_neighbours(rect, edge, others, opening_span=None, room=None, rooms=None):
    """الغرف التي تلامس هذه الحافّة تحديداً — الحافّة المقصودة لا مقابلها.

    الاصطلاح ليس تخميناً: acs_bim.py سطر ٣٣٠ يعرّفه صراحةً
    N=(x,z)→(x+w,z) · S=(x,z+d)→(x+w,z+d) · W على x · E على x+w،
    وهو المصدر الوحيد المعتمد في النظام. نسخةٌ أولى من هذه الدالة قبلت
    الجانبين احتياطاً لاصطلاح ظُنّ غير معلن، فأبلغت عن نوافذ على واجهات
    خارجية لمجرّد أن غرفةً تلامس الجدار **المقابل**. تصحيحه أسقط الإنذارات
    الكاذبة، ولم يُسقط بلاغاً حقيقياً واحداً.

    room / rooms ({id: room}), when known: a chamfer's legs, of this room or of
    the neighbour, are no shared wall."""
    x, z, w, d = rect
    hits = []
    opposite = {"N": "S", "S": "N", "W": "E", "E": "W"}
    shaped = RS.has_shape(room)
    horizontal = edge in ("N", "S")
    for rid, o in others:
        ox, oz, ow, od = o
        # A chamfer can only shorten an edge. Check contact before evaluating
        # either room's chamfers, using the same tolerance and side as before.
        if horizontal:
            touch = abs((oz + od - z) if edge == "N" else (z + d - oz)) <= GEOM_TOL
        else:
            touch = abs((ox + ow - x) if edge == "W" else (x + w - ox)) <= GEOM_TOL
        if not touch:
            continue
        origin, extent, other_origin, other_extent = ((x, w, ox, ow) if horizontal else (z, d, oz, od))
        lo, hi = max(origin, other_origin), min(origin + extent, other_origin + other_extent)
        other = (rooms or {}).get(rid)
        if shaped or RS.has_shape(other):
            lo, hi = _legs_span(lo, hi, rect, edge, room)
            lo, hi = _legs_span(lo, hi, o, opposite[edge], other)
            if hi - lo > GEOM_TOL:
                if opening_span is not None:
                    if min(origin + opening_span[1], hi) - max(origin + opening_span[0], lo) <= GEOM_TOL:
                        continue
                hits.append(rid)
            continue
        if hi - lo > GEOM_TOL:
            if opening_span is not None:
                # الجار الجزئي لا يحوّل بقية الواجهة إلى جدار داخلي.
                lo, hi = opening_span
                aperture_overlap = min(origin + hi, other_origin + other_extent) - max(
                    origin + lo, other_origin)
                if aperture_overlap <= GEOM_TOL:
                    continue
            hits.append(rid)
    return hits


def _drawn_rooms(building):
    """{template: {room id: room}} with every door in both of the rooms it joins
    (acs_residential_access.as_drawn, the reading every check shares): a room whose only
    door is written in the hall beside it has a door. The plan itself is not changed."""
    from acs_residential_access import as_drawn
    try:
        floors = as_drawn(building)["floors"]
    except Exception:           # broken numbers are told below, from the plan as it is written
        floors = building.get("floors")
    return {tmpl: {r.get("id", "?"): r for r in floor.get("rooms") or [] if isinstance(r, dict)}
            for tmpl, floor in (floors or {}).items() if isinstance(floor, dict)}


def _has_door(r):
    """A door of the room's own, or one on its bays or chamfers."""
    return bool(r.get("doors")) or RS.has_feature_door(r)


def _feature_entrance(r):
    """A door on a bay, or on an open chamfer («residual» not solid), opens outside the
    building: a bay stands out of an exterior wall (one into a neighbour is an overlap,
    reported above) and an open chamfer's cut corner is open air."""
    for bay in (r.get("bays") if isinstance(r.get("bays"), list) else []):
        if isinstance(bay, dict) and bay.get("doors"):
            return True
    for ch in (r.get("chamfers") if isinstance(r.get("chamfers"), list) else []):
        if isinstance(ch, dict) and ch.get("doors") and ch.get("residual") != "solid":
            return True
    return False


def room_feature_issues(tmpl, rid, r, b):
    """Arabic findings on a room's bays and chamfers ("[tmpl/rid] ..."), shared with
    acs_plan_review._geometry. A core or envelope space takes no features: a stair or
    lift shaft runs straight through the slabs, and the envelope is the outer line."""
    if not RS.has_shape(r):
        return []
    if CA.core_kind(dict(r, id=rid)) or _is_envelope(rid, r):
        return ["[%s/%s] حيّز نواة أو غلاف لا يأخذ بروزًا ولا شطفًا — احذف البروز والشطف منه."
                % (tmpl, rid)]
    return ["[%s/%s] %s" % (tmpl, rid, f["message"]) for f in RS.check_room(r, RS.wall_t_of(b, r))]


def building_type(b):
    return str((b.get("meta") or {}).get("type", "residential")).lower()


def _overlap(a, b, tol=0.05):
    ax, az, aw, ad = a; bx, bz, bw, bd = b
    return not (ax + aw <= bx + tol or bx + bw <= ax + tol or
                az + ad <= bz + tol or bz + bd <= az + tol)


SUPPORTED_SHARE = 0.5      # an upper room rests on at least half of its area


def _unsupported(levels, floors, tmpl_rects):
    """Check (3): rooms resting on less than half their area, storey by storey.

    Yields (upper, rid, ratio, lower). Silent when the storey below covers under
    60% of the storey above: a partial model, not a finding. The storey entered from
    the street stands on the ground, whatever basement is dug under part of it
    (audit 25 Dec 2026: every room beside a small cellar was «معلّق»)."""
    from acs_residential_access import street_index
    ordered = [lv for lv in sorted(
        (lv for lv in levels if lv.get("template") in floors),
        key=lambda lv: (lv.get("index") if _finite(lv.get("index")) else 0))]
    street = street_index(ordered)
    for i in range(1, len(ordered)):
        if _finite(ordered[i].get("index")) and ordered[i]["index"] <= street:
            continue
        upper = ordered[i].get("template")
        lower = ordered[i - 1].get("template")
        below = tmpl_rects.get(lower, [])
        above = tmpl_rects.get(upper, [])
        if not below or not above or upper == lower:
            continue
        # الحارس الذي أضافته القياسات على ١٦٥ نموذجاً حقيقياً: هذا الفحص سليم
        # فقط إن كان القالب السفلي **بلاطة كاملة**. كثير من النماذج تمثّل
        # طابقاً جزئياً (سيناريو اختبار، أو دوراً لم يُفصَّل بعد)، وحينها كل
        # حيّز في الأعلى يبدو معلّقاً وليس كذلك. القياس: كم من مسقط الأعلى
        # يغطّيه الأسفل إجمالاً. دون ٦٠٪ لا نملك ما يميّز «نموذج ناقص» عن
        # «بروز مقصود» عن «عطل» — والصمت أصدق من ثلاثة احتمالات بلا ترجيح.
        up_area = sum(w * d for _i, (_x, _z, w, d) in above)
        cov_all = 0.0
        for _rid, (x, z, w, d) in above:
            for _bid, (ox, oz, ow, od) in below:
                ix = min(x + w, ox + ow) - max(x, ox)
                iz = min(z + d, oz + od) - max(z, oz)
                if ix > 0 and iz > 0:
                    cov_all += ix * iz
        if up_area <= 0 or cov_all / up_area < 0.60:
            continue
        upper_rooms = {r.get("id", "?"): r for r in (floors.get(upper) or {}).get("rooms") or [] if isinstance(r, dict)}
        for rid, rect in above:
            room = upper_rooms.get(rid)
            if _is_envelope(rid, room) or _is_outdoor(rid, room):
                continue
            x, z, w, d = rect
            # مساحة هذا الحيّز التي يغطّيها أي حيّز أسفله
            covered = 0.0
            for _bid, o in below:
                ox, oz, ow, od = o
                ix = min(x + w, ox + ow) - max(x, ox)
                iz = min(z + d, oz + od) - max(z, oz)
                if ix > 0 and iz > 0:
                    covered += ix * iz
            ratio = covered / (w * d) if w * d > 0 else 1.0
            # Exactly half is supported: a room drawn on a centimetre grid
            # that rests on 8.0 m of its 16.0 m measures 0.4999999999999999
            # in floating point and was reported «معلّق: 50%».
            if ratio < SUPPORTED_SHARE - 1e-6:
                yield upper, rid, ratio, lower


def unsupported_rooms(b):
    """Check (3) alone, for a room layout that has no openings yet."""
    floors = b.get("floors") or {}
    tmpl_rects = {}
    for tmpl, fdef in floors.items():
        tmpl_rects[tmpl] = []
        for r in (fdef.get("rooms", []) or []) if isinstance(fdef, dict) else []:
            rect = r.get("rect") if isinstance(r, dict) else None
            if not rect or len(rect) != 4 or not all(_finite(v) for v in rect):
                continue
            x, z, w, d = [float(v) for v in rect]
            if w > 0 and d > 0:
                tmpl_rects[tmpl].append((r.get("id", "?"), (x, z, w, d)))
    levels = [lv for lv in (b.get("levels") or []) if isinstance(lv, dict)]
    return list(_unsupported(levels, floors, tmpl_rects))


def _position_lines(b, hanging):
    """Checks (2) and (3): a core drawn off its place, and an upper room with nothing under it."""
    return [CA.finding(row) for row in CA.mismatches(b)[:PER_CHECK_CAP]] + [
        "[%s/%s] معلّق: %.0f%% فقط من مسقطه يقع فوق حيّز في الدور "
        "الذي تحته — أعِد وضعه فوق مسقط مبنيّ أو أضِف ما يسنده." % (upper, rid, ratio * 100)
        for upper, rid, ratio, _lower in itertools.islice(hanging, PER_CHECK_CAP)]


def position_findings(b):
    """The lines of validate_building that only moving a room puts right: no door or window does,
    so the openings stage buys no request for them."""
    return _position_lines(b, unsupported_rooms(b))


def _screen_bed(room, model, template):
    """An unoccupied landscape strip holding a single physical screen.
    This does not exempt terraces, circulation or even a partially walled room."""
    if (room.get("role") != "garden" or room.get("walls") != "none" or RS.has_shape(room)
            or any(room.get(k) for k in ("doors", "windows", "points", "furniture", "equipment", "racks", "lanes"))
            or [v.get("index") for v in model.get("levels", []) if isinstance(v, dict)
                and v.get("template") == template] != [0]):
        return False
    items = room.get("objects")
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        return False
    obj = items[0]
    if (obj.get("kind") != "barrier" or obj.get("count", 1) != 1 or obj.get("rot", 0) != 0
            or obj.get("y", 0) != 0 or (model.get("meta") or {}).get("acs_item_anchor") != "centre"
            or any(type(obj.get(k)) not in (int, float) or not _finite(obj[k]) for k in ("x", "z", "w", "d", "h"))):
        return False
    _, _, w, d = map(float, room["rect"])
    return (0 < min(w, d) <= .6 and obj["h"] > 0 and
            all(0 < size <= length and size / 2 <= at <= length - size / 2
                for size, length, at in ((obj["w"], w, obj["x"]), (obj["d"], d, obj["z"]))))


def validate_building(b):
    """يعيد (issues, stats). issues = قائمة نصوص عربية موجّهة للنموذج."""
    issues, stats, _advisories = review_building(b)
    return issues, stats


def review_building(b):
    """(issues, stats, advisories): advisories are review notes that never block."""
    issues = []
    site = b.get("site", {})
    W = float(site.get("w", 0)); D = float(site.get("d", 0))
    if W <= 0 or D <= 0:
        issues.append("site.w و site.d يجب أن يكونا أكبر من صفر.")
        return issues, {}, []

    btype = building_type(b)
    industrial = btype in ("warehouse", "industrial", "factory", "logistics", "مستودع")
    # الوضع الصارم: نلتزم بوصف العميل حرفياً — لا نطالبه بإضافات قياسية،
    # ونكتفي بفحص الهندسة (الحدود، التداخل، الفتحات) دون فرض محتوى.
    strict = bool((b.get("meta") or {}).get("strict"))
    # Review notes that never block a concept: lighting points everywhere, and
    # missing doors/paths on a plan transcribed from the owner's file.
    advisories, transcription = [], transcribed(b)
    stats = {"levels": len(b.get("levels", [])), "rooms": 0, "points": 0}
    if industrial:
        stats["racks"] = stats["lanes"] = stats["stations"] = stats["docks"] = 0

    # يُجمع أثناء المرور لتُستعمل في الفحوص الرأسية والطوبولوجية بعده.
    tmpl_rects = {}          # قالب -> [(rid, rect)]
    tmpl_rooms = {}          # قالب -> {rid: room}
    # Door/light needs describe occupied spaces. A shared template still needs
    # them whenever any physical instance is occupied; names confer no new waiver.
    level_instances = [level for level in (b.get("levels") or []) if isinstance(level, dict)]
    roof_only_templates = {
        level.get("template") for level in level_instances
        if level.get("kind") == "roof"
        and all(other.get("kind") == "roof" for other in level_instances
                if other.get("template") == level.get("template"))
    }

    from acs_residential_access import no_floor, street_index
    occupied = [level for level in level_instances if level.get("kind") != "roof"]
    street = street_index(occupied)
    ground_templates = {level.get("template") for level in occupied
                        if type(level.get("index")) is not int or level["index"] <= street}

    drawn = _drawn_rooms(b)
    for tmpl, fdef in (b.get("floors") or {}).items():
        rooms = fdef.get("rooms", []) or []
        tmpl_rects[tmpl] = []
        tmpl_rooms[tmpl] = {}
        stats["rooms"] += len(rooms)
        if not rooms:
            issues.append("القالب '%s' بلا غرف — أضِف غرفه." % tmpl)
            continue

        rects = []
        for r in rooms:
            rid = r.get("id", "?")
            rect = r.get("rect")
            if not rect or len(rect) != 4:
                issues.append("[%s/%s] rect غير صالح." % (tmpl, rid)); continue
            if not all(_finite(v) for v in rect):
                issues.append("[%s/%s] rect يحوي قيمة غير عددية أو لا نهائية: %s — "
                              "أعِد كتابتها بأربعة أعداد حقيقية [x, z, w, d]."
                              % (tmpl, rid, list(rect)))
                continue
            x, z, w, d = [float(v) for v in rect]
            if w <= 0 or d <= 0:
                issues.append("[%s/%s] عرض أو عمق غير موجب (w=%.2f d=%.2f)."
                              % (tmpl, rid, w, d))
                continue
            if rid in tmpl_rooms[tmpl]:
                issues.append("[%s/%s] المعرّف مكرّر داخل القالب نفسه — "
                              "لكل حيّز معرّف فريد." % (tmpl, rid))
            tmpl_rooms[tmpl][rid] = r
            area = w * d

            shaped = RS.has_shape(r)
            # داخل حدود الأرض
            if x < -0.01 or z < -0.01 or x + w > W + 0.01 or z + d > D + 0.01:
                issues.append("[%s/%s] خارج مسطح البناء (%.1f×%.1f): rect=%s — أعِد وضعها بالداخل."
                              % (tmpl, rid, W, D, [round(v, 2) for v in (x, z, w, d)]))
            elif shaped:
                box = RS.bounds(r)
                if box and (box[0] < -0.01 or box[1] < -0.01 or box[2] > W + 0.01 or box[3] > D + 0.01):
                    issues.append("[%s/%s] بروزها يخرج عن مسطح البناء (%.1f×%.1f): حدود الغرفة مع بروزها "
                                  "من (%.2f، %.2f) إلى (%.2f، %.2f) — قلّل عمق البروز أو أزِح الغرفة."
                                  % (tmpl, rid, W, D, box[0], box[1], box[2], box[3]))
            if shaped:
                issues.extend(room_feature_issues(tmpl, rid, r, b))
            # A deck of the automatic roof is what the storey above leaves open, not a room: a
            # strip of 0.2 m² over a corridor blocked a villa's approval (live 2026-12-24).
            if area < MIN_ROOM_AREA and not _screen_bed(r, b, tmpl) and not (tmpl in roof_only_templates and r.get("role") == "roof_deck"
                                             and r.get("auto") is True) and not _pipe_space(b, r, min(w, d)):
                issues.append("[%s/%s] مساحتها %.1f م² صغيرة جداً." % (tmpl, rid, area))

            openz = industrial and (_is_open_zone(r) or _is_envelope(rid, r))

            if industrial:
                stats["racks"] += len(r.get("racks") or [])
                stats["lanes"] += len(r.get("lanes") or [])
                stats["stations"] += len(r.get("stations") or [])
                stats["docks"] += sum(int(dk.get("count", 1) or 1) for dk in (r.get("docks") or []))

            # تفتيت الأحياز الكبيرة العامة (apt_a ...) — سكني فقط
            # A roof-only template holds the unoccupied roof slab: its decks are
            # derived from the storey below and named after it
            # ("roof_<apartment room id>"), so the id matches "apartment" but
            # there is nothing to split into rooms, and an edit cannot change
            # it (carry_auto_roof rebuilds an automatic roof after every edit).
            if (not industrial) and not strict and area > SPLIT_AREA \
                    and tmpl not in roof_only_templates \
                    and _whole_flat(rid, r):
                issues.append(
                    "[%s/%s] حيّز عام مساحته %.0f م² — قسّمه إلى غرف مسمّاة منفصلة "
                    "(مجلس، صالة، مطبخ، غرف نوم، حمامات، ممر) كلٌّ برُكنها وأبعادها."
                    % (tmpl, rid, area))

            # A porch with no wall on any side (a covered porch under an upper
            # room) is outdoors: no wall to hang a door in, no room to light.
            outdoor = tmpl in roof_only_templates or _is_outdoor(rid, r) or (
                not _enclosed(r) and bool(role_words(r)[1] & COVERED_WORDS))

            # باب لكل غرفة داخلية (عدا الأسوار والمواقف والمناطق المفتوحة)
            if not strict and not _has_door(drawn.get(tmpl, {}).get(rid) or r) and not outdoor and not openz \
                    and _needs_door(rid, r) and (tmpl in ground_templates or not no_floor(r)):
                if transcription:
                    advisories.append({"code": "DOOR_NOT_VISIBLE", "room_ref": [tmpl, rid],
                                       "message": "[%s/%s] لا يظهر لهذا الفراغ باب مرسوم في ملفك." % (tmpl, rid)})
                else:
                    issues.append("[%s/%s] بلا باب — أضِف باباً على حافة مناسبة." % (tmpl, rid))

            pts = r.get("points", []) or []
            stats["points"] += len(pts)
            kinds = [p.get("type") for p in pts]
            if not strict and area >= 3.0 and not outdoor \
                    and not any(k in ("light", "spot") for k in kinds):
                advisories.append({"code": "LIGHTING_NOT_DECLARED", "room_ref": [tmpl, rid],
                                   "message": "[%s/%s] بلا إنارة — لم تُحدَّد نقطة إنارة لهذا الفراغ بعد؛ "
                                              "تُضاف في مرحلة التفاصيل." % (tmpl, rid)})
            # Required fire equipment, aisle widths and electrical heights are
            # unresolved review tasks. Uncited thresholds must not enter the
            # repair prompt as mandatory engineering corrections.

            # النقاط داخل حدود الغرفة
            for p in pts:
                px, pz = float(p.get("x", w / 2)), float(p.get("z", d / 2))
                if px < -0.05 or pz < -0.05 or px > w + 0.05 or pz > d + 0.05:
                    issues.append("[%s/%s] نقطة %s خارج حدود الغرفة (x=%.2f z=%.2f)."
                                  % (tmpl, rid, p.get("type"), px, pz))
                    break

            # الفتحات ضمن طول الحافة
            for kind in ("doors", "windows"):
                for o in (r.get(kind) or []):
                    e = o.get("edge")
                    if e not in ("N", "S", "E", "W"):
                        # The customer reads this; the letters are in what each design service is sent.
                        issues.append("[%s/%s] %s أحد جدران الغرفة الأربعة: الشمالي أو الجنوبي أو الشرقي أو الغربي."
                                      % (tmpl, rid, "باب لم يُحدَّد جداره. اختر له" if kind == "doors"
                                         else "نافذة لم يُحدَّد جدارها. اختر لها"))
                        continue
                    opening = _opening_plan(o)
                    if opening is None:
                        issues.append("[%s/%s] أبعاد فتحة غير صالحة — offset عدد حقيقي، وwidth عدد موجب."
                                      % (tmpl, rid))
                        continue
                    e, off, ow = opening
                    span = w if e in ("N", "S") else d
                    if off - ow / 2 < -0.05 or off + ow / 2 > span + 0.05:
                        issues.append("[%s/%s] %s في الجدار %s خارج حدود الجدار (عرض الفتحة %s م ومركزها على %s م من طرف الجدار، وطول الجدار %s م)."
                                      % (tmpl, rid, "باب" if kind == "doors" else "نافذة", RS.EDGE_AR[e],
                                         RS.fmt(ow), RS.fmt(off), RS.fmt(span)))
                    for field in (("height", "sill") if kind == "windows" else ("height",)):
                        if field in o and (not _finite(o[field]) or
                                           (float(o[field]) <= 0 if field == "height" else float(o[field]) < 0)):
                            issues.append("[%s/%s] البعد الرأسي %s للفتحة غير صالح — "
                                          "الارتفاع موجب والجلسة غير سالبة." % (tmpl, rid, field))
                    vertical = _opening_vertical(o, kind)
                    wall_h = r.get("wall_h") if r.get("wall_h") is not None else b.get("wall_h")
                    # A room that lists its walls (a terrace with two parapets)
                    # has no wall of its own on the other sides: an opening
                    # there sits in the neighbour's wall and is measured with it.
                    own_wall = not isinstance(r.get("walls"), list) or e in r["walls"]
                    if (own_wall and vertical is not None and _finite(wall_h)
                            and vertical[1] > float(wall_h) + GEOM_TOL):
                        issues.append("[%s/%s] الفتحة تتجاوز ارتفاع الجدار المصرّح به "
                                      "(أعلى الفتحة %.2f م، الجدار %.2f م)."
                                      % (tmpl, rid, vertical[1], float(wall_h)))

            tmpl_rects[tmpl].append((rid, (x, z, w, d)))
            # Keep the flag with this room, even when an invalid plan repeats an id.
            if not _is_envelope(rid, r):
                rects.append((rid, (x, z, w, d), r, shaped))

        # التداخل — (الغلاف الخارجي يحتوي بقية الأحياز فنستثنيه)
        seen = 0
        for i, (rid, rect, room, shaped) in enumerate(rects):
            for j in range(i + 1, len(rects)):
                other_id, other_rect, other, other_shaped = rects[j]
                if _overlap(rect, other_rect):
                    issues.append("[%s] تداخل بين '%s' و'%s' — أزِح إحداهما."
                                  % (tmpl, rid, other_id))
                elif (shaped or other_shaped) and (shared := RS.bay_overlap(room, other, GEOM_TOL)) > 0:
                    issues.append("[%s] بروز يتداخل بين '%s' و'%s' (%.2f م²) — قلّل البروز أو أزِح إحدى الغرفتين."
                                  % (tmpl, rid, other_id, shared))
                else:
                    continue
                seen += 1
                if seen >= 12:
                    break
            if seen >= 12:
                break

    # ═════════════════════════════════════════════════════════════════════
    # F-51 · الفحوص التي لا يمكن لقالب واحد معزول أن يراها
    # ═════════════════════════════════════════════════════════════════════
    levels = b.get("levels") or []
    floors = b.get("floors") or {}

    # ── (١) سلامة الإسناد بين الطوابق والقوالب ──────────────────────────
    seen_index = {}
    used_templates = []
    for lv in levels:
        tname = lv.get("template")
        idx = lv.get("index")
        if tname is not None:
            used_templates.append(tname)
            if tname not in floors:
                issues.append(
                    "الطابق %s يشير إلى القالب '%s' وهو غير معرَّف في floors — "
                    "عرّف القالب أو صحّح الإشارة." % (idx if idx is not None else "?", tname))
        if idx is not None:
            if idx in seen_index:
                issues.append("رقم الطابق %s مكرّر (index) — لكل طابق رقم فريد." % idx)
            seen_index[idx] = True
    for tname in floors:
        if levels and tname not in used_templates:
            issues.append("القالب '%s' معرَّف ولا يشير إليه أي طابق — "
                          "اربطه بطابق أو احذفه." % tname)

    # ── (٢) التطابق الرأسي لأعمدة النواة (درج · مصعد · منور) ────────────
    # هذا هو العطل الذي أعلن المدقّق السابق «٠ مشاكل» بوجوده: عمود درج
    # يتحرّك بين دور ودور يجعل البلاطة تُصبّ فوق فراغ الدرج.
    # أي حيّز نواة، وأي نواتين واحدة، ومتى يكون الموضع نفسه: acs_core_align وحدها تقرّر.
    # ── (٣) الإسناد الإنشائي: حيّز في الأعلى بلا ما تحته ────────────────
    issues += _position_lines(b, _unsupported(levels, floors, tmpl_rects))

    # ── (٤) الطوبولوجيا داخل كل قالب: أبواب · نوافذ · وصول ──────────────
    for tname, entries in tmpl_rects.items():
        if not entries:
            continue        # تصادم الفتحات ممكن حتى في قالب بحيّز واحد.
        rooms_of = tmpl_rooms.get(tname, {})
        index = dict(entries)

        # (٤أ) باب يفتح على لا شيء · نافذة على جدار داخلي · فتحتان متراكبتان
        reported_o = 0
        for rid, rect in entries:
            r = rooms_of.get(rid) or {}
            if _is_envelope(rid, r) or _is_outdoor(rid, r):
                continue
            boundary = _on_site_boundary(rect, W, D)
            others = [(o_id, o_rect) for o_id, o_rect in entries if o_id != rid]
            spans = {}
            for kind in ("doors", "windows"):
                for o in (r.get(kind) or []):
                    opening = _opening_plan(o)
                    if opening is None:
                        continue
                    e, off, ow_ = opening
                    lo, hi = off - ow_ / 2.0, off + ow_ / 2.0
                    vertical = _opening_vertical(o, kind)
                    for plo, phi, pkind, pvertical in spans.get(e, []):
                        if (lo < phi - GEOM_TOL and plo < hi - GEOM_TOL
                                and _opening_vertical_overlap(vertical, pvertical, kind == pkind)):
                            issues.append(
                                (OVERLAP_LINE + "(%s عند %.2f و%s عند %.2f) — باعِد بينهما.")
                                % (tname, rid, RS.EDGE_AR[e],
                                   "باب" if kind == "doors" else "نافذة", off,
                                   "باب" if pkind == "doors" else "نافذة",
                                   (plo + phi) / 2.0))
                            reported_o += 1
                            break
                    spans.setdefault(e, []).append((lo, hi, kind, vertical))

                    if reported_o >= PER_CHECK_CAP:
                        continue
                    # A neighbour without any wall (open porch or canopy) is
                    # outdoor space, so a window facing it is on a facade.
                    # So is an open-air terrace or balcony: it is roofless,
                    # and a window onto it is how a room opens to it.
                    nbrs = [n for n in _edge_neighbours(rect, e, others, (lo, hi), r, rooms_of)
                            if _enclosed(rooms_of.get(n) or {}) and not _is_outdoor(n, rooms_of.get(n))]
                    # لا فحص «باب لا يفتح على شيء» هنا. كُتب ثم أُسقط بالقياس:
                    # على ١٦٥ نموذجاً حقيقياً أطلق ٣٣ بلاغاً، كلّها كاذبة. السبب
                    # افتراضٌ لا يصحّ في هذا النظام — أن كل فراغ ممثَّل كغرفة.
                    # في مستودع مولَّد حيّ تشغل الغرف ٨٦٪ من الصندوق المحيط،
                    # والـ١٤٪ الباقية ممرّات وغلاف لا تُمثَّل غرفاً؛ فالباب على
                    # حافّة بلا جار يفتح على ممرّ حقيقي. الإشارة المفيدة التي
                    # كان يُظنّ أنه يحملها — «هذا الحيّز معزول» — يحملها فحص
                    # الوصول أدناه بلا هذا الافتراض: بلاغ واحد في ١٦٥ نموذجاً.
                    if kind == "windows" and nbrs and e not in boundary:
                        issues.append(
                            "[%s/%s] نافذة في الجدار %s وهو جدار داخلي يفصله عن "
                            "«%s» — النوافذ على الواجهات، أو حوّلها إلى فتحة داخلية."
                            % (tname, rid, RS.EDGE_AR[e], said_name(rooms_of.get(nbrs[0]) or {"id": nbrs[0]})))
                        reported_o += 1
                if reported_o >= PER_CHECK_CAP:
                    break
            if reported_o >= PER_CHECK_CAP:
                break

        # (٤ب) الوصول: هل يمكن بلوغ كل حيّز داخلي من مدخل؟
        # المداخل: حيّز فيه باب على حدّ الأرض، أو رصيف تحميل، أو منطقة مفتوحة.
        internal, entrances = [], []
        for rid, rect in entries:
            r = rooms_of.get(rid) or {}
            if _is_envelope(rid, r):
                continue
            if _is_outdoor(rid, r) or _is_open_zone(r) or r.get("docks"):
                entrances.append(rid)
                continue
            internal.append(rid)
            boundary = _on_site_boundary(rect, W, D)
            for o in (r.get("doors") or []):
                if o.get("edge") in boundary:
                    entrances.append(rid)
                    break
            else:
                if RS.has_shape(r) and _feature_entrance(r):
                    entrances.append(rid)
        # بلا مدخل معروف لا يُدّعى انعزال: الغياب ليس دليلاً.
        if entrances and internal:
            adj = {rid: [] for rid, _ in entries}
            for i in range(len(entries)):
                for j in range(i + 1, len(entries)):
                    a_id, a = entries[i]
                    b_id, bb = entries[j]
                    if _shared_edge(a, bb, rooms_of.get(a_id), rooms_of.get(b_id)) >= SHARED_EDGE_MIN:
                        adj[a_id].append(b_id)
                        adj[b_id].append(a_id)
            reach, stack = set(entrances), list(entrances)
            while stack:
                cur = stack.pop()
                for nxt in adj.get(cur, []):
                    if nxt in reach:
                        continue
                    # يُعبَر إلى حيّز إن كان له باب أصلاً — حيّز بلا باب
                    # مرصود سلفاً بفحص «بلا باب» أعلاه.
                    if _has_door(drawn.get(tname, {}).get(nxt) or {}) \
                            or _is_open_zone(rooms_of.get(nxt) or {}):
                        reach.add(nxt)
                        stack.append(nxt)
            unreachable = [rid for rid in internal
                           if rid not in reach and _has_door(drawn.get(tname, {}).get(rid) or {})]
            for rid in unreachable[:PER_CHECK_CAP]:
                text = ("[%s/%s] لا يوصل إليه: أبوابه لا تتّصل بأي مسار يبدأ من مدخل — "
                        "أضِف باباً على حافّة مشتركة مع ممرّ أو حيّز موصول." % (tname, rid))
                if transcription:
                    advisories.append({"code": "PATH_NOT_VISIBLE", "room_ref": [tname, rid], "message": text})
                else:
                    issues.append(text)

    # Regulatory and security quantities remain NOT_EVALUATED. They are
    # disclosed by the authority planner, never manufactured as repair errors.

    stats["advisories"] = len(advisories)
    return issues, stats, advisories


def format_issues(issues, limit=40):
    head = issues[:limit]
    txt = "\n".join("- " + s for s in head)
    if len(issues) > limit:
        txt += "\n- (و %d مخالفة أخرى مشابهة)" % (len(issues) - limit)
    return txt
