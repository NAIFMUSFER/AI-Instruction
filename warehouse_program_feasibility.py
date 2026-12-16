"""Deterministic warehouse program feasibility before geometric layout.

This module never invents setbacks, code dimensions, building targets, or room
areas. It separates indoor program demand from outdoor site operations and
makes feasibility explicit before expensive/detail generation.
"""
from __future__ import annotations
import math

from acs_geometry_contract import occupied_template_instances

_VALID_SCOPES = frozenset({"indoor", "outdoor"})


def _area(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def _confirmed(requirements, metric):
    values=[r.get("expected") for r in requirements if isinstance(r,dict) and r.get("metric")==metric]
    if len(values)!=1 or type(values[0]) not in (int,float) or not math.isfinite(values[0]):
        return None
    return values[0]


def hard_room_minima(requirements):
    """[(role, m²)] of the confirmed «أقل مساحة للاستخدام» rows, the largest per role, as
    warehouse_soft_area_fit.fit_soft_area holds them."""
    minima, names = {}, {}
    for r in requirements if isinstance(requirements, list) else []:
        if not isinstance(r, dict) or r.get("metric") != "min_space_area_by_role_m2":
            continue
        role, value = r.get("role"), _area(r.get("expected"))
        if not isinstance(role, str) or not role.strip() or value is None:
            continue
        key = role.strip().lower()
        if value >= minima.get(key, -1.0):
            minima[key], names[key] = float(value), role.strip()
    return [(names[k], minima[k]) for k in minima]


def warehouse_requirements_preflight(requirements):
    """Check only arithmetic facts known before any provider/layout call.

    A one-level building target that consumes the entire explicit site cannot be
    treated as a verified buildable envelope. We do not invent a setback or a
    replacement area; the engineer must provide a smaller building target or a
    larger site/buildable envelope. Multi-level projects are not rejected by
    this one-level footprint rule because their footprint is not derivable from
    total floor area alone.
    """
    reqs=requirements if isinstance(requirements,list) else []
    w=_confirmed(reqs,"site_width_m"); d=_confirmed(reqs,"site_depth_m")
    levels=_confirmed(reqs,"level_count"); target=_confirmed(reqs,"building_target_area_m2")
    # FB-07 (D3-16): the rooms' confirmed minima larger than the building's area cannot be
    # drawn. Said here, before any paid step, with the rooms; before, the job failed after
    # its provider calls (warehouse_soft_area_fit, INFEASIBLE_HARD_PROGRAM) with no reason.
    rooms=hard_room_minima(reqs)
    hard=math.fsum(a for _,a in rooms)
    if target is not None and target > 0 and rooms and hard > target + 1e-6:
        return {"status":"INFEASIBLE_HARD_PROGRAM","building_target_m2":target,
                "hard_indoor_area_m2":hard,"rooms":rooms,"may_generate_layout":False}
    if any(v is None for v in (w,d,levels,target)):
        return {"status":"NOT_EVALUATED","may_generate_layout":True}
    site=w*d
    if target > site*levels:
        return {"status":"BUILDING_TARGET_EXCEEDS_THEORETICAL_FLOOR_AREA",
                "site_area_m2":site,"building_target_m2":target,"level_count":levels,
                "may_generate_layout":False}
    if levels == 1 and target >= site:
        return {"status":"BUILDABLE_ENVELOPE_NOT_VERIFIED",
                "site_area_m2":site,"building_target_m2":target,"level_count":levels,
                "unallocated_site_area_m2":max(0.0,site-target),"may_generate_layout":False}
    return {"status":"FEASIBLE_FOR_LAYOUT_PREFLIGHT","site_area_m2":site,
            "building_target_m2":target,"level_count":levels,
            "unallocated_site_area_m2":site-target/levels if levels else None,
            "may_generate_layout":True}


def classify_warehouse_program(program):
    indoor = outdoor = hard_indoor = 0.0
    invalid = []
    for index, item in enumerate(program if isinstance(program, list) else []):
        if not isinstance(item, dict) or item.get("scope") not in _VALID_SCOPES:
            invalid.append(index); continue
        area = _area(item.get("area_m2"))
        if area is None:
            invalid.append(index); continue
        if item["scope"] == "indoor":
            indoor += area
            if item.get("hard") is True:
                hard_indoor += area
        else:
            outdoor += area
    return {"indoor_area_m2": indoor, "outdoor_area_m2": outdoor,
            "hard_indoor_area_m2": hard_indoor, "invalid_indices": invalid}


def generated_indoor_area(building):
    """Sum occupied canonical room rectangles over all physical level instances."""
    if not isinstance(building, dict):
        return None
    templates, warnings = occupied_template_instances(building)
    if warnings or not templates:
        return None
    total = 0.0
    for template in templates:
        floor = building["floors"][template]
        rooms = floor.get("rooms") if isinstance(floor, dict) else None
        if not isinstance(rooms, list):
            return None
        for room in rooms:
            rect = room.get("rect") if isinstance(room, dict) else None
            if (not isinstance(rect, list) or len(rect) != 4
                    or not all(type(v) in (int, float) and math.isfinite(v) for v in rect)
                    or rect[2] <= 0 or rect[3] <= 0):
                return None
            total += rect[2] * rect[3]
    return total if math.isfinite(total) else None


def warehouse_program_feasibility(*, site_area_m2, building_target_m2, program):
    site = _area(site_area_m2)
    target = _area(building_target_m2)
    classified = classify_warehouse_program(program)
    base = {
        "site_area_m2": site,
        "building_target_m2": target,
        "indoor_program_m2": classified["indoor_area_m2"],
        "outdoor_program_m2": classified["outdoor_area_m2"],
        "hard_indoor_area_m2": classified["hard_indoor_area_m2"],
        "invalid_indices": classified["invalid_indices"],
    }
    if classified["invalid_indices"]:
        return {**base, "status":"PROGRAM_NOT_VERIFIED", "indoor_budget_m2":None,
                "adjustment_required":False, "may_generate_layout":False}
    if target is None or target <= 0:
        return {**base, "status":"BUILDABLE_ENVELOPE_NOT_VERIFIED", "indoor_budget_m2":None,
                "adjustment_required":False, "may_generate_layout":False}
    if site is not None and target > site:
        return {**base, "status":"BUILDING_TARGET_EXCEEDS_SITE", "indoor_budget_m2":target,
                "adjustment_required":False, "may_generate_layout":False}
    if classified["hard_indoor_area_m2"] > target:
        return {**base, "status":"INFEASIBLE_HARD_PROGRAM", "indoor_budget_m2":target,
                "adjustment_required":False, "may_generate_layout":False}
    adjustment = classified["indoor_area_m2"] > target
    return {**base, "status":"ADJUSTABLE" if adjustment else "FEASIBLE",
            "indoor_budget_m2":target, "adjustment_required":adjustment,
            "may_generate_layout":True}
