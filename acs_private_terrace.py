"""Check a requested private outdoor sitting area against shared seating.

Use the actual chair footprints, never the whole floor as a proxy for a chair.
Only new ground-floor proposals can gain one short, opaque screen. A sampled
plan view is not a guarantee of privacy or a construction specification.
"""
from copy import deepcopy
from itertools import product
import re

from acs_brief_check import plain
from acs_layout_repair import _protected
from acs_pedestrian_links import _path, _private_floor
from acs_service_path import _collision, _frozen
from acs_service_privacy import (_clear, _DENY, _ERRORS, _ground, _height, _hits,
                                 _LOCK, _near, _NO_EDIT, _POROUS, _samples)
from acs_site_features import _rect, plot_size
from acs_spatial_intent import _NEG, _OPTION


_WANT = re.compile(r"جلسه (?:خارجيه )?خاصه|تراس خاص|\bprivate (?:outdoor seating|patio|terrace)\b")
_SCREEN = re.compile(r"ساتر|سواتر|حاجز|حواجز|مشربي|ستر|جدار|حجب|شاشه|screen|wall|barrier")
_SHARED = re.compile(r"عا[ئي]لي|العا[ئي]له|الاسره|مشترك|\b(?:shared|family)\b")
_WITHDRAW = re.compile(r"\bو?(?:الغ|احذف|حذف|الغي|الغاء|ممنوع|امنع|شيل|ازل|تراجع|استبعد|"
                       r"cancel|delete|remove|omit|exclude|skip|forbid)\b")
_AREA = {"seating", "terrace", "deck", "patio", "paving"}
_CHAIRS = {"sofa", "chair", "armchair", "bench"}
_PANEL = "terrace_privacy_panel"


def _request(brief):
    if not isinstance(brief, str) or len(brief) > 32768:
        return False, False
    text = plain(brief)
    if not _WANT.search(text):
        return False, False
    edit = bool(re.search(r"خصوصيه|ساتر|حجب|privacy|screen", text)) and not _NO_EDIT.search(text)
    for clause in re.split(r"[؛;.!?؟\n]", text):
        if (re.search(r"جلس|تراس|خصوصيه|patio|terrace|privacy|seating", clause) or _SCREEN.search(clause)):
            if _WITHDRAW.search(clause):
                return False, False
            if re.search(r"مفتوح|دون حجب|لا اريد خصوصيه|بدون خصوصيه|open|no privacy|without privacy", clause):
                edit = False
        if _WANT.search(clause):
            if _DENY.search(clause) or _NEG.search(clause) or _OPTION.search(clause) or re.search(r"optional|maybe", clause):
                return False, False
            if _LOCK.search(clause) or _POROUS.search(clause):
                edit = False
        # In "حاجز يمنع الرؤية" the prohibition refers to the view, not the screen.
        if _SCREEN.search(clause) and (_DENY.search(clause) or _POROUS.search(clause)
                                       or _NEG.search(re.sub(r"يمنع (?:الرؤيه|النظر|الكشف)", "", clause))
                                       or re.search(r"ثابت|كما هو|مفتوح|fixed|keep|omit", clause)):
            edit = False
    return True, edit


def _inside(a, b):
    return all(b[i] <= a[i] and a[i]+a[i+2] <= b[i]+b[i+2]+1e-6 for i in (0, 1))


def _zones(features):
    areas = [f for f in features if f.get("kind") in _AREA and _rect(f.get("rect"))
             and min(f["rect"][2:]) >= 1.2 and f.get("shape", "rect") in ("rect", "rectangle")]
    private = [f for f in areas if _WANT.search(plain(f.get("name", "")))]
    if len(private) != 1:
        return
    zone, = private
    seats = [f["rect"] for f in features if f.get("kind") in _CHAIRS and _rect(f.get("rect"))
             and _inside(f["rect"], zone["rect"])]
    shared = [f["rect"] for f in areas if f is not zone and _SHARED.search(plain(f.get("name", "")))
              and re.search(r"جلس|تراس|جلوس|seating|patio|terrace", plain(f.get("name", "")))]
    if not seats or not shared or len(seats)*len(shared) > 16:
        return
    return zone, seats, shared


def _visible(seats, shared, panels):
    return any(not any(_hits(a, b, v) for v in panels)
               for seat in seats for area in shared
               for a in _samples(seat, 2) for b in _samples(area, 3))


def findings(model, brief):
    try:
        if not _request(brief)[0]:
            return []
        ground = _ground(model)
        zones = _zones(ground[3]) if ground else None
        if zones:
            _, seats, shared = zones
            panels = [f["rect"] for f in ground[3] if _height(f)]
            if len(panels) <= 32 and not _visible(seats, shared, panels):
                return []
            if len(panels) <= 32:
                return [dict(code="PRIVATE_TERRACE_SIGHT", severity="advisory",
                             message="قد يُرى من يجلس في الجلسة الخاصة من الجلسة المشتركة، فالسواتر المرسومة لا تحجبها كلها. راجع موضع الساتر وطوله مع إبقاء مدخل الجلسة مفتوحًا.")]
    except _ERRORS:
        pass
    return [dict(code="PRIVATE_TERRACE_UNVERIFIED", severity="advisory",
                 message="لم نستطع التحقق من خصوصية الجلسة الخارجية التي طلبتها. راجع في الرسم موضعها ومقاعدها وما يُرى منها من الجلسات المشتركة.")]


def _ends(r, i):
    return r[i], r[i]+r[i+2]


def _options(area, seats, shared):
    # Project every source/target corner to a separating plane. Intermediate
    # points are inside this interval for axis-aligned rectangles on opposite sides.
    for i, sign in product((0, 1), (-1, 1)):
        j = 1-i
        edge = _ends(area, i)[sign > 0]
        if any(sign*(_ends(r, i)[sign < 0]-edge) < .25 for r in shared):
            continue
        for inset in (.12, .25, .45, .60, .75):
            plane = edge-sign*inset
            if any(sign*(plane-_ends(s, i)[sign > 0]) < .24 for s in seats):
                continue
            coords = [z+(w-z)*(plane-x)/(y-x) for s in seats for g in shared
                      for x, z, y, w in product(_ends(s, i), _ends(s, j), _ends(g, i), _ends(g, j))]
            lo, hi = min(coords)-.12, max(coords)+.12
            a, b = _ends(area, j)
            if (hi-lo > 4 or lo < a-2.5 or hi > b+2.5 or max(lo-a, b-hi) < 1.0):
                continue
            rect = [plane-.05, lo, .10, hi-lo] if not i else [lo, plane-.05, hi-lo, .10]
            yield [round(v, 6) for v in rect]


def _open_end(r, panel, paths):
    """The side path being screened must not itself be the only access."""
    i = int(panel[2] > panel[3])
    j = 1-i
    for path in paths:
        overlap = min(r[i]+r[i+2], path[i]+path[i+2])-max(r[i], path[i])
        if overlap < .9-.001:
            continue
        for side in (0, 1):
            edge = _ends(r, j)[side]
            if (abs(edge-_ends(path, j)[1-side]) < .001
                    and (1-2*side)*(_ends(panel, j)[side]-edge) >= .9):
                return True
    return False


def _editable(model, level, floor, rooms, features):
    meta, site = model.get("meta", {}), model["site"]
    if (meta.get("acs_plan_source") or meta.get("outdoor_sizes")
            or (meta.get("acs_roof") or {}).get("occupied_floor") or level.get("elevation")
            or len(features) >= 200 or any(site.get(k) for k in (
                "objects", "obstacles", "paths", "roads", "garden", "gardens", "gates", "pools",
                "walls", "barriers", "ramps", "slopes", "steps", "polygon", "ground_level_m"))):
        return False
    if any(_protected(x) or _frozen(x) or x.get("locked_features")
           for x in [model, meta, site, level, floor, *rooms, *features]):
        return False
    return not any(not _rect(x.get("rect")) or x.get("id") == _PANEL
                   or any(x.get(k) for k in ("angle", "rotation", "elev", "elevation", "slope",
                                              "level_m", "floor_level", "floor_offset_m"))
                   for x in rooms+features)


def _repair(model, brief):
    ground = _ground(model) if _request(brief)[1] else None
    if not ground or not _editable(model, *ground):
        return model
    _, _, rooms, features = ground
    zones = _zones(features)
    if not zones:
        return model
    zone, seats, shared = zones
    r = zone["rect"]
    # A low seating pad containing distinct loose furniture is an outdoor
    # floor. Do not reinterpret a bench, bare label, or raised platform.
    if zone.get("kind") == "seating":
        if (not _private_floor(zone, features)
                or min(r[2:]) < 2 or not any(f.get("kind") == "table" and _inside(f["rect"], r) for f in features)):
            return model
    if any(_near(f["rect"], r, .5) for f in features
           if f.get("kind") in ("screen", "wall", "privacy_screen", "barrier", "fence", "privacy_wall")):
        return model
    panels = [f["rect"] for f in features if _height(f)]
    if len(panels) >= 32 or not _visible(seats, shared, panels):
        return model
    others = [f for f in features if f is not zone]
    # Preserve an existing approach. A new wall across open ground must not
    # be used to invent access to an otherwise disconnected terrace.
    paths = [f["rect"] for f in others if _path(f) and not _collision(f["rect"], r)]
    if not paths:
        return model
    # Require space on a named privacy border. Do not screen arbitrary
    # terraces or interrupted views merely because one ray is unaccounted for.
    borders = [f["rect"] for f in others if f.get("kind") in ("planting", "planter", "hedge")
               and re.search(r"خصوصيه|privacy", plain(f.get("name", ""))) and _inside(f["rect"], r)]
    if len(borders) != 1:
        return model
    size = plot_size(model["site"])
    setbacks = model["site"].get("setbacks_m", {})
    for rect in _options(r, seats, shared):
        if not _open_end(r, rect, paths):
            continue
        distances = (rect[0], rect[1], size[0]-rect[0]-rect[2], size[1]-rect[1]-rect[3])
        if any(d < setbacks.get(k, .5) for d, k in zip(distances, "WNES")):
            continue
        if not _near(rect, borders[0], .25) or not _clear(model, [rect], others, rooms):
            continue
        # Reserve the window frontage too. No inferred privacy from glazing.
        frontage = [dict(room, doors=room.get("windows") or []) for room in rooms]
        if not _clear(model, [rect], [], frontage) or _visible(seats, shared, [rect]):
            continue
        from acs_self_heal import stamp
        result = deepcopy(model)
        items = result["site"]["features"]
        pad = items[features.index(zone)]
        logs = []
        if pad["kind"] == "seating":
            pad["kind"] = "terrace"
            logs.append(dict(step="terrace", kind="changed", status="applied", room=pad["name"],
                             rule="إظهار أرضية الجلسة", before=r, after=r, from_kind="seating", to_kind="terrace",
                             text="أُظهرت أرضية الجلسة المفروشة في الرسم والمجسّم مع إبقاء الأثاث في مكانه."))
        items.append(dict(kind="screen", id=_PANEL, name="ساتر مصمت للجلسة الخاصة", h=1.8, opaque=True, rect=rect))
        logs.append(dict(step="terrace", kind="added", status="applied", rule="خصوصية الجلسة الخاصة",
                         room=pad["name"], before=None, after=rect,
                         text="اقتُرح ساتر مصمت بارتفاع ١٫٨ م لحجب المقاعد عن الجلسة المشتركة. يلزم تدقيق الحجب والمداخل ميدانيًا."))
        return stamp(result, logs)
    return model


def repair(model, brief):
    try:
        return _repair(model, brief)
    except _ERRORS:
        return model
