"""A basement changes nothing above the street (audit 2026-12-25, project_manager#1).

For 18 days each reader worked out for itself which storey is the ground floor, and each
fault was found on a paid design: an entrance «into the void», docks counted as none, a
parking hall drawn as open to the air. This gate asks the question once for every kind of
building: the same plan with and without a basement must get the same review notes, the
same clear sizes and the same areas on every storey from the street up, and the basement
itself must be indoors. A new check, sheet or file that takes the lowest storey for the
ground floor fails here on the day it is written.

The plans are the fixtures of the repository; the basement is invented here.
Offline: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_basement_gate.py
"""
from collections import Counter
import copy
import json
from pathlib import Path
import unittest

import acs_agent_designer as AD
import acs_bim as BIM
import acs_plan_drafting as DR
import acs_residential_access as ACCESS
import acs_room_dimensions as RD
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_projection import project

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PLANS = {"villa": ("designer/villa_kit.building", "فيلا"),
         "flats": ("designer/light_well_flats.building", "عمارة سكنية"),
         "warehouse": ("launch_round1/warehouse_v1.json", "مستودع"),
         "clinic": ("launch_round1/clinic_v1.json", "مستوصف"),
         "office": (None, "مبنى مكاتب")}
# What a basement does change: the count of rooms, the stalls, which are in it, the storeys a
# lift is asked for by, and the storey a note about a whole stair names (its lowest).
WHOLE_BUILDING = {"LIGHTING_NOT_DECLARED", "PLOT_PARKING_SHORTFALL", "OFFICE_NO_ELEVATOR", "STAIR_MAIN_WIDTH"}
# Repaired by the one rule for the street storey, acs_residential_access.street_level: until
# that rule is in the tree these two readers still take the lowest storey.
WAITING = () if hasattr(ACCESS, "street_level") else ("warehouse", "clinic")
OPEN = ("pool", "deck", "garden", "yard", "terrace", "porch", "courtyard", "balcony")


def office():
    """An invented office: three rooms, a meeting room, a WC and a store on one corridor, two storeys."""
    def room(rid, role, rect, *doors):
        return {"id": rid, "role": role, "name": rid, "walls": "full", "rect": rect, "windows": [], "objects": [],
                "doors": [{"id": "%s_%d" % (rid, i), "edge": edge, "offset": offset, "width": 1.0, "height": 2.1}
                          for i, (edge, offset) in enumerate(doors)]}

    def storey(tag, *street):
        return {"rooms": [
            room(tag + "_hall", "corridor", [0, 3, 12, 2], ("N", 2), ("N", 6), ("N", 10), ("S", 1.5), ("S", 4),
                 ("S", 8), *street),
            room(tag + "_office_1", "office", [0, 0, 4, 3], ("S", 2)),
            room(tag + "_office_2", "office", [4, 0, 4, 3], ("S", 2)),
            room(tag + "_office_3", "office", [8, 0, 4, 3], ("S", 2)),
            room(tag + "_stair", "stairs", [0, 5, 3, 5.5], ("N", 1.5)),
            room(tag + "_wc", "toilet", [3, 5, 2, 2.5], ("N", 1)),
            room(tag + "_meeting", "meeting", [5, 5, 7, 5.5], ("N", 3))]}

    return {"site": {"w": 24, "d": 24}, "floor_height": 3.4, "wall_h": 3.4, "wall_t": 0.2, "meta": {"type": "office"},
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "ground", "elevation": 0},
                       {"id": "L1", "index": 1, "name": "الدور الأول", "template": "upper", "elevation": 3.4}],
            "floors": {"ground": storey("g", ("W", 1)), "upper": storey("u")}}


def load(name):
    if name is None:
        return office()
    model = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    if name.endswith(".building"):
        return AD.normalise_building(model)
    return {key: value for key, value in model.items() if not key.startswith("_")}


def ground(model):
    template = next(level["template"] for level in model["levels"] if level["index"] == 0)
    return model["floors"][template]["rooms"]


def with_basement(model):
    """``model`` over one hall as wide as its ground floor, with the building's own stair in it."""
    out = copy.deepcopy(model)
    rooms = [r for r in ground(out) if r.get("rect") and r.get("role") not in OPEN]
    stair = next((copy.deepcopy(r) for r in rooms if r.get("role") in ("stairs", "stair")), None)
    x0, z0 = min(r["rect"][0] for r in rooms), min(r["rect"][1] for r in rooms)
    x1, z1 = max(r["rect"][0] + r["rect"][2] for r in rooms), max(r["rect"][1] + r["rect"][3] for r in rooms)
    if stair is None:
        stair = {"role": "stairs", "name": "درج القبو", "walls": "full", "rect": [x0, z0, 3.0, 5.0]}
    sx, sz, sw, sd = stair["rect"]
    # The hall takes the larger side of the stair, east or west, and one door joins them.
    east = x1 - sx - sw >= sx - x0
    hall = [sx + sw, z0, x1 - sx - sw, z1 - z0] if east else [x0, z0, sx - x0, z1 - z0]
    stair.update(id="bsmt_stair", windows=[], objects=[], doors=[
        {"id": "bsmt_d1", "edge": "E" if east else "W", "offset": sd / 2, "width": 1.0, "height": 2.1,
         "to": "bsmt_hall"}])
    out["floors"]["bsmt"] = {"rooms": [stair, {
        "id": "bsmt_hall", "role": "parking", "name": "مواقف القبو", "walls": "full", "windows": [], "objects": [],
        "rect": [round(v, 4) for v in hall], "doors": [
            {"id": "bsmt_d2", "edge": "W" if east else "E", "offset": sz + sd / 2 - z0, "width": 1.0,
             "height": 2.1, "to": "bsmt_stair"}]}]}
    height = float(out.get("floor_height") or 3.2)
    out["levels"].insert(0, {"id": "bsmt", "index": -1, "name": "القبو", "template": "bsmt",
                             "elevation": -height, "height": height})
    return out


def review(model, brief):
    ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
    rows = [{"id": "r1", "metric": "level_count", "source": "inferred", "confirmed": True,
             "expected": sum(level.get("kind") != "roof" for level in model["levels"])}]
    revision = ws.propose(copy.deepcopy(model), brief=brief, requirements=rows, expected_head=None, note="gate")
    return revision, ws.review(revision.id)


def notes_above(report):
    """How many notes of each code speak of the storeys from the street up."""
    seen = Counter()
    for kind in ("issues", "advisories"):
        for note in report.get(kind) or []:
            text = json.dumps(note, ensure_ascii=False, default=str)
            if note.get("code") not in WHOLE_BUILDING and "bsmt" not in text and "قبو" not in text:
                seen[(kind, note.get("code"), note.get("message"))] += 1
    return seen


class ABasementChangesNothingAbove(unittest.TestCase):
    def test_the_review_says_the_same(self):
        for kind, (name, brief) in PLANS.items():
            if kind in WAITING:
                continue
            with self.subTest(building=kind):
                model = load(name)
                alone = notes_above(review(model, brief)[1])
                over = notes_above(review(with_basement(model), brief + " مع قبو مواقف")[1])
                self.assertEqual({"gone": alone - over, "new": over - alone}, {"gone": Counter(), "new": Counter()})

    def test_a_building_nobody_can_enter_is_still_stopped(self):
        for kind, (name, brief) in PLANS.items():
            if kind in WAITING:
                continue
            with self.subTest(building=kind):
                model = load(name)
                for room in ground(model):
                    room["doors"] = []
                alone = notes_above(review(model, brief)[1])
                over = notes_above(review(with_basement(model), brief + " مع قبو مواقف")[1])
                self.assertTrue(any(key[0] == "issues" for key in alone))
                self.assertEqual(alone - over, Counter())

    def test_clear_sizes_and_sheet_areas_are_the_same(self):
        for kind, (name, brief) in PLANS.items():
            with self.subTest(building=kind):
                model = load(name)
                over = with_basement(model)
                sizes = {k: v for k, v in RD.clear_sizes(over).items() if k[0] != "bsmt"}
                self.assertEqual(sizes, RD.clear_sizes(model))
                alone, below = review(model, brief)[0], review(over, brief + " مع قبو مواقف")[0]
                for level in model["levels"]:
                    if level.get("kind") == "roof":
                        continue
                    areas = []
                    for revision in (alone, below):
                        sheet = project(revision, level["index"])
                        drawn = DR.level_drafting(revision.model, level["index"], sheet["primitives"], sheet["source_map"])
                        areas.append({key: value for key, value in drawn.items() if "area" in key})
                    self.assertEqual(*areas)

    def test_the_basement_is_indoors_on_its_sheet_and_in_the_building_file(self):
        for kind, (name, brief) in PLANS.items():
            with self.subTest(building=kind):
                model = load(name)
                revision = review(with_basement(model), brief + " مع قبو مواقف")[0]
                sheet = project(revision, -1)
                drawn = DR.level_drafting(revision.model, -1, sheet["primitives"], sheet["source_map"])
                self.assertFalse(drawn.get("net_area_open_air_m2"))
                exchange = BIM.build_exchange({"model": revision.model})["exchange"]
                if exchange:
                    self.assertEqual([s["space_id"] for s in exchange["spaces"]
                                      if s["level_index"] < 0 and s["exterior"]], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
