"""Screen requested pool views at seated height in a new, level site draft.

A canopy and nearby water do not imply a view. Treat opaque enclosures as
drawn, including closed doors. This is a warning about possible obstruction,
never a reason to lower, remove or relocate a barrier or to promise a view.
"""
import re

from acs_brief_check import plain
from acs_service_privacy import _ground, _samples, _hits, _DENY, _ERRORS
from acs_site_features import _rect, measured_site_form
from acs_spatial_intent import _NEG, _OPTION

_VIEW = re.compile(r"(?:جلسه|تراس|مقاعد).{0,64}(?:تطل|مطله?|اطلاله|رؤيه).{0,28}مسبح"
                   r"|\b(?:seating|terrace|patio).{0,50}(?:overlooking|view of|facing).{0,20}pool\b")
_FAMILY = re.compile(r"عائلي|عايلي|العائله|العايله|الاسره|\bfamily\b")
_EXCLUDE = re.compile(r"\bو?(?:احذف|الغ|الغي|الغاء|استبعد|شيل|احجب|optional|maybe|cancel|omit|hide)\b")


def _request(brief):
    if not isinstance(brief, str) or len(brief) > 32768:
        return False
    requested = False
    for phrase in re.split(r"[.؛;\n!?؟]", plain(brief)):
        if not re.search(r"جلسه|تراس|مقاعد|مسبح|\b(?:pool|seating|terrace|patio)\b", phrase):
            continue
        if _EXCLUDE.search(phrase):
            return False
        if _VIEW.search(phrase):
            requested = not (_DENY.search(phrase) or _NEG.search(phrase) or _OPTION.search(phrase))
    return requested


def _obstructed(seat, water, panels):
    # Test the part of each segment low enough to hit the panel. Heights
    # relative to a common grade, with no invented topography.
    eye, surface = 1.20, .06
    for rect, height in panels:
        if height <= surface:
            continue
        t = max(0, (eye-height)/(eye-surface))
        start = [s + (w-s)*t for s, w in zip(seat, water)]
        if _hits(start, water, rect):
            return True
    return False


def findings(model, brief):
    try:
        if not _request(brief):
            return []
        ground = _ground(model)
        if not ground or any(model["site"].get(k) for k in ("slope", "slopes", "terrain")):
            return []
        objects = [f for f in ground[3] if _rect(f.get("rect"))
                   and f.get("shape") in (None, "rect", "rectangle")]
        pools = [f["rect"] for f in objects if f.get("kind") == "pool"]
        areas = [f["rect"] for f in objects if f.get("kind") in ("patio", "deck", "seating", "terrace")
                 and _FAMILY.search(plain(f.get("name") or ""))]
        if len(pools) != 1 or len(areas) != 1:
            return []
        x, z, w, d = areas[0]
        seats = []
        panels = []
        for f in objects:
            rect = f["rect"]
            if f.get("kind") in ("sofa", "chair", "bench", "armchair"):
                a, b, u, v = rect
                if x <= a and z <= b and a+u <= x+w and b+v <= z+d:
                    seats.append((a+u/2, b+v/2))
            form = measured_site_form(f)
            if form and form["site_form"] in ("fence", "leaf", "screen") and not form.get("clear_glass"):
                panels.append((rect, form["height_m"]))
        if not seats or not panels or len(seats)*len(panels) > 512:
            return []
        water = list(_samples(pools[0], 4))
        if any(all(_obstructed(s, p, panels) for p in water) for s in seats):
            return [dict(code="POOL_VIEW_OBSTRUCTED", severity="advisory",
                         message="من يجلس على أحد مقاعد الجلسة العائلية لا يرى ماء المسبح: الحواجز المرسومة تحجبه عن عين الجالس (نحو ١٫٢ م عن الأرض). راجع موضع الجلسة أو مادة الحاجز، مع إبقاء الحماية حول المسبح وبوابته المغلقة.")]
    except _ERRORS:
        pass
    return []
