"""One owner for each plain fact of a building (audit of 25 Dec 2026): what is outdoors,
covered or below ground, the built area, the car stalls, a storey's name, the sides the
streets run along, and which rooms are a stair or a lift. Each was written in several places,
and two outputs of one plan disagreed. The buildings are synthetic (facts_buildings.py).

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_plain_facts.py
"""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/remediation")]

import acs_bim as BIM  # noqa: E402
import acs_designer_draw as DD  # noqa: E402
import acs_plan_drafting as D  # noqa: E402
import acs_report_facts as RF  # noqa: E402
import facts_buildings as FB  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_projection import project  # noqa: E402


def sheets(model):
    """{level index: the drafting facts of its sheet}."""
    ws = PlanLockWorkspace(verifier=lambda m: {"scopes": {"topology": "PASS", "vertical_circulation": "PASS"}, "issues": []})
    rev = ws.propose(copy.deepcopy(model), brief="مخطط", requirements=[], expected_head=None, note="t")
    out = {}
    for level in model["levels"]:
        p = project(rev, level["index"])
        out[level["index"]] = D.level_drafting(rev.model, level["index"], p["primitives"], p["source_map"])
    return out


def built(model):
    """{level index: the report's built area}."""
    return {level["index"]: RF.built_area(model, level, rooms) for level, _, rooms in RF.storeys(model)}


def exterior(model):
    """{(level index, room id): the IFC's word for the space}."""
    exchange = BIM.build_exchange({"id": "t", "model": model}, {})
    return {(s["level_index"], s["number"]): s["exterior"] for s in (exchange["exchange"] or {}).get("spaces", [])}


class OutdoorsAndBuiltArea(unittest.TestCase):
    def test_the_report_and_the_sheets_give_one_built_area(self):
        for kind, make in FB.KINDS.items():
            model = make()
            drawn, said = sheets(model), built(model)
            for index in drawn:
                with self.subTest(kind=kind, storey=index):
                    self.assertAlmostEqual(drawn[index]["gross_area_outer_faces_m2"] or 0.0, said[index], places=2)

    def test_a_car_park_under_the_building_or_the_ground_is_built_and_one_on_the_land_is_not(self):
        flats = built(FB.flats())
        # 25 x 12 m on the walls' lines; the lobby, stair and flats stand over all of it.
        self.assertGreater(flats[0], 300.0)
        self.assertAlmostEqual(flats[0], flats[1], delta=0.03 * flats[1])
        home = FB.home()
        # The basement: 13 x 13 m to the walls' lines, hall and ramp included; half a wall around it.
        self.assertAlmostEqual(built(home)[-1], 13.2 * 13.2, places=2)
        open_land = FB.flats()
        open_land["levels"] = open_land["levels"][:1]                   # nothing stands over the cars now
        self.assertLess(built(open_land)[0], 100.0)

    def test_a_court_is_open_to_the_sky_and_a_recessed_porch_is_under_the_roof(self):
        home = FB.home()
        ground = built(home)[0]
        # Less the 3 x 3 m court at the west side, the dining room's 0.40 m step out, no wall across the porch.
        self.assertAlmostEqual(ground, 13.2 * 13.2 - 3.0 * 2.8 + 4.2 * 0.4 - 1.8 * 0.1, places=2)
        apart = copy.deepcopy(home)                                     # a pool in the angle of a house is not
        porch = next(r for r in apart["floors"]["ground"]["rooms"] if r["id"] == "porch")
        porch["role"] = "pool"
        self.assertLess(built(apart)[0], ground - 4.0)

    def test_the_ifc_and_the_designers_drawings_answer_the_same(self):
        home, flats = exterior(FB.home()), exterior(FB.flats())
        for key in ((-1, "b_cars"), (-1, "b_ramp"), (0, "living"), (0, "kitchen")):
            self.assertFalse(home[key], key)
        for key in ((0, "court"), (0, "porch"), (1, "well"), (1, "balcony")):
            self.assertTrue(home[key], key)
        self.assertFalse(flats[(0, "cars_w")] or flats[(0, "cars_e")])
        design = DD.Design(FB.home())
        basement = next(l for l in design.levels if l["index"] == -1)
        self.assertEqual({r["id"] for r in design.floor(basement).inside}, {"b_cars", "b_ramp", "b_hall", "b_stairs", "b_store"})

    def test_the_page_answers_as_the_server_does(self):
        for kind in ("home", "flats", "mezzanine", "l_plate"):
            project_ = {"id": "t", "model": FB.KINDS[kind]()}
            here = BIM.build_exchange(project_, {"scope": "SPACES_ONLY"})["exchange"]
            page = subprocess.run(["node", str(ROOT / "tests/lib/run.js"), str(ROOT / "tests/remediation/bim_space_precision_parity.js")],
                                  input=json.dumps(project_), capture_output=True, text=True, cwd=ROOT, timeout=60)
            self.assertEqual(page.returncode, 0, page.stderr[-500:])
            self.assertEqual({s["canonical_id"]: s["exterior"] for s in json.loads(page.stdout)["spaces"]},
                             {s["canonical_id"]: s["exterior"] for s in here["spaces"]}, kind)

    def test_the_covered_cars_have_their_own_row_in_the_report(self):
        rows = dict(RF.summary_rows(FB.flats()))
        self.assertIn("منها مواقف السيارات وممراتها في الدور الأرضي", rows)
        self.assertNotIn("منها مواقف السيارات وممراتها في الدور الأول", rows)


if __name__ == "__main__":
    unittest.main()
