"""Keep a new design's fenced internal accesses out of the perimeter gate list.

Only normalize an explicitly typed internal gate filling the gap between two
drawn fence segments. Use the existing site accessory vocabulary, so all
readers retain its outline and name without adding water or a perimeter cut.
"""
import re

from acs_site_features import _rect, plot_size

_INNER = re.compile(r"(pool|playground|play_area)(?:_fence)?_gate")
_PERIMETER = re.compile(r"main|street|plot|boundary|external|vehicle|car |رئيس|خارج|سيار|شارع|حد الأرض", re.I)
_LOCATION = ("edge", "side", "x", "z", "offset", "center", "centre", "span", "width", "width_m")
_EPS = .001  # same precision as redundant opening measurements in the site reader


def _inside(item, plot):
    rect = _rect(item.get("rect"))
    if rect:
        x, z, w, d = rect
        # Preserve all potential plot contacts, including the site sheet's tolerance.
        if min(x, z, plot[0] - x - w, plot[1] - z - d) > .35 and w != d:
            return rect


def _joins(rect, fences):
    along = 0 if rect[2] > rect[3] else 1
    across = 1 - along
    start, end = rect[along], rect[along] + rect[along + 2]
    left = right = False
    for side in fences:
        if (side[along + 2] <= side[across + 2]
                or abs(side[across] - rect[across]) > _EPS
                or abs(side[across + 2] - rect[across + 2]) > _EPS):
            continue
        left |= abs(side[along] + side[along + 2] - start) <= _EPS
        right |= abs(side[along] - end) <= _EPS
    return left and right


def normalize_site_gates(building):
    """Only called for new designs. Leave ambiguous or contradictory gates for review."""
    if not isinstance(building, dict):
        return building
    meta = building.get("meta")
    if isinstance(meta, dict) and meta.get("acs_plan_source"):
        return building
    site = building.get("site")
    features = site.get("features") if isinstance(site, dict) else None
    if not isinstance(features, list) or not features or len(features) > 2048:
        return building
    try:
        plot = plot_size(site)
        if not plot:
            return building
        fences = [r for f in features if isinstance(f, dict)
                  and f.get("kind") in ("fence", "pool_fence", "playground_fence", "play_area_fence")
                  and (r := _inside(f, plot))]
        if len(fences) < 2:
            return building
        updated = list(features)
        for i, f in enumerate(features):
            if not isinstance(f, dict) or not isinstance(f.get("kind"), str):
                continue
            match = _INNER.fullmatch(f["kind"].strip().lower().replace("-", "_").replace(" ", "_"))
            if (not match or any(k in f for k in _LOCATION + ("source_kind", "type", "role", "use"))
                    or f.get("locked") or f.get("fixed") or _PERIMETER.search(str(f.get("name") or ""))):
                continue
            rect = _inside(f, plot)
            if rect and _joins(rect, fences):
                updated[i] = dict(f, kind=match[1] + "_door", source_kind=f["kind"])
        if updated != features:
            return dict(building, site=dict(site, features=updated))
    except (ValueError, ArithmeticError):
        pass  # no geometry inference for non-representable numbers
    return building
