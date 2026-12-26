"""One owner for each plain fact of a building (audit of 25 Dec 2026): what is outdoors,
covered or below ground, the built area, the car stalls, a storey's name, the sides the
streets run along, and which rooms are a stair or a lift. Each was written in several places,
and two outputs of one plan disagreed. The buildings are synthetic (facts_buildings.py).

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_plain_facts.py
"""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/remediation")]

import acs_bim as BIM  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_brief_judge as J  # noqa: E402
import acs_designer_draw as DD  # noqa: E402
import acs_life_safety as LS  # noqa: E402
import acs_plan_drafting as D  # noqa: E402
import acs_plot_rules as P  # noqa: E402
import acs_report_facts as RF  # noqa: E402
import acs_shape_apply as SA  # noqa: E402
import acs_site_features as SITE  # noqa: E402
import acs_storey_names as NAMES  # noqa: E402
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

    def test_the_storeys_add_up_to_the_total_printed_under_them(self):
        plate = json.loads((ROOT / "tests/remediation/fixtures/plate/l_shaped_footprint.json").read_text(encoding="utf-8"))
        for model in (plate, *(make() for make in FB.KINDS.values())):
            said = {what: float(value.split(" م²")[0].replace(",", "")) for what, value in RF.summary_rows(model) if what.startswith("المساحة المبنية في")}
            total = said.pop("المساحة المبنية في كل الأدوار", None)
            if total is not None:
                self.assertAlmostEqual(total, sum(said.values()), places=6)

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


def parked(model):
    """[(the label, the surface's name)] of the car stalls on the ground sheet."""
    return [(f["parking_label"], f["name"]) for f in ((sheets(model)[0].get("site") or {}).get("features") or [])
            if f.get("parking_label")]


def said_stalls(label, before):
    """How many stalls a label of the sheet stands for: «6 مواقف», «موقفان», «موقف 7»."""
    if label.startswith(D.PARKING_WORD):
        return {"موقفان": 2}.get(label, 1)
    return int(re.match(r"\d+", label).group())


class NetArea(unittest.TestCase):
    """What a room's bay adds and a cut corner takes away is in every sum of net areas."""

    def test_a_flat_with_a_bay_counts_what_the_bay_adds(self):
        model = FB.flats()
        plain = dict(RF.flats(model))
        living = next(r for r in model["floors"]["typical"]["rooms"] if r["id"] == "w_living")
        living["bays"] = [{"id": "bay", "edge": "S", "kind": "polygon3", "offset": 6.0, "width": 3.0, "depth": 0.8}]
        listed = next(r for l in RF.facts(model)["levels"] for r in l["rooms"] if r["name"] == living["name"])
        added = listed["area_total"] - listed["area"]
        self.assertGreater(added, 1)
        for name, areas in RF.flats(model):
            self.assertAlmostEqual(sum(areas), sum(plain[name]) + added, places=1)


class CarStalls(unittest.TestCase):
    # On the land of the shed: six staff stalls, one for a disabled driver and one 4 m long; two truck bays.
    def test_a_truck_bay_and_a_driveway_keep_their_own_names(self):
        for make in (FB.warehouse, FB.factory):
            model = make()
            self.assertEqual([name for _, name in parked(model)], ["مواقف سيارات الموظفين", "موقف لذوي الإعاقة", "موقف قصير"])
            labels = {f["name"]: f["label"] for f in sheets(model)[0]["site"]["features"]}
            self.assertEqual(labels["انتظار شاحنات"], "انتظار شاحنات")
            self.assertEqual(labels["ممر دخول الشاحنات"], "ممر دخول الشاحنات")

    def test_the_stalls_are_numbered_through_the_land(self):
        self.assertEqual([label for label, _ in parked(FB.warehouse())], ["6 مواقف", "موقف 7", "موقف 8"])

    def test_every_output_counts_the_same_stalls(self):
        for kind, land, building in (("warehouse", 8, 0), ("factory", 8, 0), ("flats", 4, 4), ("l_plate", 4, 0), ("home", 0, 3), ("stalls_below", 0, 10)):
            with self.subTest(kind=kind):
                model = FB.KINDS[kind]()
                rows, judged = dict(RF.summary_rows(model)), J.facts(model)
                told = lambda row: int((re.match(r"\d+", rows.get(row) or "0") or re.match("0", "0")).group())
                self.assertEqual((told("المواقف على الأرض"), told("المواقف داخل المبنى")), (land, building))
                self.assertEqual(sum(said_stalls(label, 0) for label, _ in parked(model)), land)
                self.assertEqual("عدد المواقف على الأرض: %d" % land in judged, bool(land))
                self.assertEqual("عدد المواقف داخل المبنى: %d" % building in judged, bool(building))
                self.assertGreaterEqual(BC._stalls(model)[0], land + building)

    def test_the_stalls_drawn_in_a_basement_are_the_ones_counted(self):
        # The hall is 18 x 16 m: its area alone would take more than the ten that are drawn.
        model = FB.stalls_below()
        self.assertEqual(dict(RF.summary_rows(model))["المواقف داخل المبنى"], "10")
        self.assertNotIn("غير مقسمة", J.facts(model))
        self.assertEqual((BC._stalls(model), P._drawn_stalls(model)), ((10, 10, []), 10))
        cars = next(r for r in model["floors"]["below"]["rooms"] if r["id"] == "cars")
        for objects, count in (([{"kind": "parking", "bays": 4, "x": 6, "z": 3, "w": 10, "d": 5.5}], (4, 4, [])),
                               ([{"kind": "parking", "rect": [1, 1, 2.5, 5.5]}, {"kind": "parking", "rect": [5, 1, 2.5, 4.5]}], (2, 1, [(2.5, 4.5)])),
                               ([{"kind": "truck_parking", "bays": 1, "x": 4, "z": 8, "w": 3.5, "d": 12}], (0, 0, []))):
            cars["objects"] = objects
            self.assertEqual(BC._stalls(model), count, objects)
        cars["objects"] = [{"kind": "stall", "name": "كشك", "x": 4, "z": 4, "w": 3, "d": 5.5}]
        for role, name, count in (("parking", "مواقف", 1), ("market", "سوق", 0), ("truck_parking", "انتظار شاحنات", 0)):
            cars.update(role=role, name=name)
            self.assertEqual(SITE.car_stalls(model)["drawn"], count, role)

    def reviews(self, model, asked):
        """[(severity, words)] of the brief check and of the site check, for a number of stalls asked for."""
        brief = "مبنى فيه %d مواقف سيارات" % asked
        blocking, notes = BC.check(copy.deepcopy(model), BC.extract(brief), brief)
        said = [f for f in blocking + notes if "المواقف" in f["message"]]
        site = [f for f in SITE.access_findings(model["site"], brief, model=copy.deepcopy(model)) if f["code"] == "SITE_STALL_COUNT"]
        return [[(f["severity"], f["message"]) for f in found] for found in (said, site)]

    def test_a_number_asked_for_is_held_to_the_stalls_drawn(self):
        model = FB.stalls_below()
        self.assertEqual(self.reviews(model, 10), [[], []])
        self.assertEqual(self.reviews(model, 8), [[], [("advisory", "المواقف: طلبتَ 8، وفي التصميم 10. احذف الزائد إن لم تكن تريده.")]])
        for asked in (12, 20, 60):                      # with room for some of them in the hall, and for none
            short = [("error", "المواقف: طلبتَ %d، وفي التصميم 10 في القبو. صحّح التصميم أو غيّر طلبك قبل الاعتماد." % asked)]
            self.assertEqual(self.reviews(model, asked), [short, short])
        cars = next(r for r in FB.stalls_below()["floors"]["below"]["rooms"] if r["id"] == "cars")
        small = copy.deepcopy(model)
        next(r for r in small["floors"]["below"]["rooms"] if r["id"] == "cars")["objects"] = [dict(cars["objects"][2], d=4.5, count=3, pitch=2.5)]
        self.assertIn("وفي التصميم 3 في القبو، يصلح منها 0؛ أقل مقاس للموقف 2.5 × 5.5 م، والمرسوم 2.5 × 4.5 م.", self.reviews(small, 3)[0][0][1])
        ws = PlanLockWorkspace(verifier=lambda m: {"scopes": {}, "issues": []})
        brief = "مبنى فيه 12 مواقف سيارات"
        rev = ws.propose(model, brief=brief, requirements=BC.extract(brief), expected_head=None, note="t")
        said = [i["message"] for i in ws.review(rev.id)["issues"] if "المواقف: طلبتَ" in i.get("message", "")]
        self.assertEqual(said, [short[0][1].replace("60", "12")], "one shortage is said once")

    def test_a_car_park_nobody_divided_is_never_said_to_be_stalls(self):
        model = FB.flats()                              # 4 on the land, 4 stated, and 120 m2 not divided
        self.assertEqual(self.reviews(model, 8), [[], []])
        for found in self.reviews(model, 12):
            (severity, words), = found
            self.assertEqual(severity, "advisory")
            for part in ("طلبتَ 12", "8 (4 على الأرض و4 في الدور الأرضي)", "120 م² في «مواقف الضيوف» (الدور الأرضي)", "يفترض ACS"):
                self.assertIn(part, words)
        for found in self.reviews(model, 60):
            (severity, words), = found
            self.assertEqual(severity, "error")
            self.assertIn("وفي التصميم 8 (4 على الأرض و4 في الدور الأرضي)", words)
            self.assertIn("120 م² في «مواقف الضيوف» (الدور الأرضي) لا تتسع للباقي", words)
        model["site"]["features"] = []
        model["floors"]["ground"]["rooms"] = [r for r in model["floors"]["ground"]["rooms"] if r["id"] != "cars_w"]
        for asked, severity in ((8, "advisory"), (60, "error")):
            for ((level, words),) in self.reviews(model, asked):
                self.assertEqual(level, severity)
                self.assertNotIn("وفي التصميم", words)
        self.assertEqual(P.drawn_stalls_words(model), "مساحة وقوف 120 م² غير مقسمة إلى مواقف")
        self.assertEqual(P.drawn_stalls_words(FB.flats()), "8 مواقف، ومساحة وقوف 120 م² غير مقسمة إلى مواقف")

    def test_the_designers_plan_draws_a_row_of_things_as_the_3d_builds_it(self):
        floor = next(f for f in map(DD.Design(FB.stalls_below()).floor, DD.Design(FB.stalls_below()).levels) if f.rooms[0]["id"] == "cars")
        self.assertEqual(len(list(DD.item_boxes(floor, floor.rooms[0], "objects"))), 11)      # ten stalls and a sign

    def test_a_car_park_not_divided_into_stalls_is_told_by_its_area(self):
        # cars_e is 10 x 12 m with no stall drawn or stated: no count is made up for it.
        self.assertEqual(dict(RF.summary_rows(FB.flats()))["المواقف داخل المبنى"], "4، ومساحة وقوف 120 م² غير مقسمة إلى مواقف")

    def test_the_strip_beside_the_stair_is_no_stall_of_its_own(self):
        """The two parts of the car park under a building of flats are one floor: «والمرسوم منها 1» was told of a
        strip of 9.8 x 4.6 m where nobody drew a stall (26 Dec 2026)."""
        def told(part, **more):
            model = FB.flats()
            model["site"]["features"] = []
            keep = [r for r in model["floors"]["ground"]["rooms"] if r["role"] != "parking"]
            parts = [dict(id="p1", rect=[2.1, 6.7, 14.8, 16.2]), dict(id="p2", rect=part, **more)]
            model["floors"]["ground"]["rooms"] = keep + [dict({"role": "parking", "name": "مواقف تحت المبنى", "walls": "none",
                                                               "doors": [], "windows": []}, **p) for p in parts]
            found = SITE.car_stalls(model)
            return found["drawn"], found["holds"], round(found["undivided_m2"], 2), P.drawn_stalls_words(model)
        strip, hall = [2.1, 2.1, 9.8, 4.6], 14.8 * 16.2
        area = "مساحة وقوف %s م² غير مقسمة إلى مواقف"
        self.assertEqual(told(strip), (0, 13, round(hall + 9.8 * 4.6, 2), area % "284.84"))
        for case in (([2.1, 1.1, 9.8, 4.6], {}), (strip, {"walls": ["N", "S", "E", "W"]}), (strip, {"bays": 1}),
                     (strip, {"stalls": [[2.2, 2.1, 2.5, 5.5]]})):      # apart, behind walls, stated, drawn
            self.assertEqual(told(case[0], **case[1])[::2], (1, 239.76), case)

    def test_stalls_drawn_too_short_are_not_said_to_be_missing(self):
        self.assertEqual(P.drawn_stalls_words(FB.warehouse()), "8 مواقف، يصلح منها 7 مواقف (مقاس الموقف 2.5 × 5.5 م)")
        self.assertEqual(P.drawn_stalls_words(FB.mezzanine()), "لا شيء")
        canopy = SITE.stall_count({"stalls": [], "bays": None, "rect": [12, 1, 5.2, 5.3]})      # two cars wide, short
        self.assertEqual((canopy["drawn"], canopy["usable"], canopy["short"]), (2, 0, [(5.2, 5.3)]))
        flats = FB.flats()
        flats["floors"]["ground"]["rooms"] = [r for r in flats["floors"]["ground"]["rooms"] if r["role"] != "parking"]
        flats["site"]["features"] = [{"id": "p%d" % i, "kind": "parking", "name": "موقف", "rect": [2 + 3 * i, 18, 3, 4.9]}
                                     for i in range(4)]
        self.assertEqual(BC._stalls(flats)[:2], (4, 0))
        self.assertEqual(P.drawn_stalls_words(flats), "4 مواقف أصغر من مقاس الموقف 2.5 × 5.5 م")
        note = P._parking_note(flats, [{"id": "u", "metric": "unit_count", "expected": 4}])[0]["message"]
        self.assertIn("والمرسوم في المخطط 4 مواقف أصغر من مقاس الموقف", note)
        self.assertNotIn("لا شيء", note)

    def test_the_site_check_counts_the_stalls_the_brief_check_counts(self):
        land = {"w": 20.0, "d": 24.0}
        two = [{"id": "p%d" % i, "kind": "parking", "name": "موقف", "rect": [2.0 + 3 * i, 18, 3, 5.5]} for i in range(2)]
        one = {"id": "p", "kind": "parking", "name": "مواقف السيارات", "rect": [2, 18, 6, 5.5], "bays": 2}
        codes = lambda features, brief="فيلا مع موقفين للسيارات", **model: [
            f["code"] for f in SITE.access_findings(dict(land, features=features), brief, model=model or None)]
        self.assertNotIn("SITE_STALL_COUNT", codes(two))
        self.assertNotIn("SITE_STALL_COUNT", codes([one]))
        self.assertIn("SITE_STALL_COUNT", codes(two, "فيلا مع 3 مواقف"))
        self.assertIn("SITE_STALL_COUNT", codes([one], "فيلا مع 3 مواقف"))
        self.assertIn("SITE_STALL_COUNT", codes(two + [dict(two[0], id="again")]), "a stall on another is no stall")
        # The stalls under the building count too.
        flats = FB.flats()
        self.assertNotIn("SITE_STALL_COUNT", [f["code"] for f in SITE.access_findings(
            flats["site"], "عمارة مع 8 مواقف", model=flats)])

    def test_measured_stalls_are_drawn_whether_or_not_the_wall_was_decided(self):
        model = FB.l_plate()
        model["site"]["features"][0]["stalls"] = [[16 + 2.5 * i, 18, 2.5, 5] for i in range(4)]
        self.assertNotIn("boundary_wall", model["site"])
        self.assertEqual(len(sheets(model)[0]["site"]["access"]["stalls"]), 4)

    def test_a_car_park_is_paved_and_named_whatever_word_the_design_uses(self):
        for item in ({"kind": "garage", "name": "كراج"}, {"kind": "carport", "name": "مظلة سيارتين", "bays": 2},
                     {"name": "مواقف الزوار"}, {"kind": "paving", "use": "parking", "name": "ساحة أمامية"}):
            plan = SITE.site_plan({"w": 20, "d": 20, "features": [dict(item, id="a", rect=[1, 1, 6, 5.5])]})
            self.assertEqual([(f["kind"], f.get("parking")) for f in plan], [("paving", True)], item)
        for item in ({"kind": "paving", "name": "ممر المواقف"}, {"kind": "driveway", "name": "مدخل المواقف"},
                     {"kind": "parking", "name": "مواقف الشاحنات"}):
            site = {"w": 20, "d": 20, "features": [dict(item, id="a", rect=[1, 1, 6, 5.5])]}
            self.assertEqual((SITE.parking(site), SITE.site_plan(site)[0].get("parking")), ([], None), item)


class StreetSides(unittest.TestCase):
    # Every way a design has written the streets of its land.
    WAYS = ({"streets": ["N"], "street_width_m": 15}, {"streets": [{"side": "N", "width": 15}]},
            {"streets": [{"edge": "north", "width_m": 15}]}, {"street": "N", "street_width": 15}, {"street_side": "n", "street_width_m": 15},
            {"street_sides": ["N"], "street_widths_m": {"N": 15}})

    def test_every_reader_finds_the_street_however_it_is_written(self):
        for way in self.WAYS:
            with self.subTest(way=way):
                model = FB.home()
                for key in ("streets", "street_width_m"):
                    model["site"].pop(key, None)
                model["site"].update(way)
                design = DD.Design(copy.deepcopy(model))
                self.assertEqual((design.streets(), design.street_width("N")), (["N"], 15.0))
                self.assertEqual(P._site_streets(model["site"]), ["N"])
                self.assertEqual(SA._street_sides(model), ["N"])
                self.assertEqual(BC._street(model, "فيلا"), "N")
                self.assertIn("الشوارع: الشمال، وعرض شارع الشمال 15 م", J.facts(model))
                self.assertEqual(BC.setback_sides({"metric": "stated_setback_m", "side": "front"}, model), ["N"])

    def test_a_word_that_is_no_side_is_no_street(self):
        for value in ("none", "نعم", ["no"], [None], 4, {"side": "?"}):
            self.assertEqual(SITE.street_sides({"streets": value}), [], value)

    def test_the_page_finds_the_same_streets(self):
        script = ("import {siteStreets} from './public/app/core/site-streets.mjs';"
                  "import {statedStreets} from './public/app/render/street-band.mjs';"
                  "import {streetSides} from './public/app/ui/approved-viewer.mjs';"
                  "import {arrivalOpenings} from './public/app/ui/member-studio-panel.mjs';"
                  "import fs from 'node:fs';const sites=JSON.parse(fs.readFileSync(0,'utf8'));"
                  "process.stdout.write(JSON.stringify(sites.map(site=>({own:siteStreets(site),"
                  "band:statedStreets({site}).map(s=>[s.side,s.width]),front:streetSides(site,[]),"
                  "gates:arrivalOpenings({...site,w:20,d:20,features:[{kind:'driveway',rect:[2,0,4,6]}]}).length}))));")
        page = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(self.WAYS), capture_output=True,
                              text=True, cwd=ROOT, timeout=60)
        self.assertEqual(page.returncode, 0, page.stderr[-800:])
        for way, found in zip(self.WAYS, json.loads(page.stdout)):
            self.assertEqual(found, {"own": ["N"], "band": [["N", 15]], "front": ["N"], "gates": 1}, way)


def ifc_names(model):
    """({storey name}, [(space name, its long name)]) read out of the IFC file."""
    from acs_plan_ifc_export import export_approved_ifc
    ws, rid = FB.approved(model)
    with tempfile.TemporaryDirectory() as out:
        path = Path(out) / "a.ifc"
        export_approved_ifc(ws, rid, path)
        text = path.read_text(encoding="utf-8")
    text = re.sub(r"\\X2\\([0-9A-F]+)\\X0\\", lambda m: bytes.fromhex(m[1]).decode("utf-16-be"), text)
    storeys = re.findall(r"=IFCBUILDINGSTOREY\('[^']*',#\d+,'([^']*)'", text)
    return storeys, re.findall(r"=IFCSPACE\('[^']*',#\d+,'([^']*)',(?:\$|'[^']*'),(?:\$|'[^']*'),#\d+,(?:\$|#\d+),'([^']*)'", text)


class StoreyNames(unittest.TestCase):
    """One storey, one name: the design's own Arabic name, else its number."""

    def said(self, model):
        """{level index: the name}, after every output has been asked and has agreed."""
        levels = [l for l in sorted(model["levels"], key=lambda l: l["index"]) if l.get("kind") != "roof"]
        ws, rid = FB.approved(model)
        titles = [D.level_title_ar(l, l["index"], model["levels"]).removeprefix("مخطط ") for l in levels]
        report = [row[0].removeprefix("المساحة المبنية في ") for row in RF.summary_rows(model)
                  if row[0].startswith("المساحة المبنية في ") and not row[0].endswith("كل الأدوار")]
        storeys, spaces = ifc_names(model)
        page = [project(ws.get(rid).revision, l["index"]).get("level_name") for l in levels]
        kit = [l["name"] for l in DD.Design(copy.deepcopy(model)).levels]
        self.assertEqual(titles, [name for _, name in sorted(zip([l["index"] for l in levels], report))])
        self.assertEqual(titles, storeys)
        self.assertEqual(titles, sorted(kit, key=titles.index))
        self.assertEqual({long.rsplit(" – ", 1)[1] for _, long in spaces}, set(titles))
        self.assertEqual(titles, [name or NAMES.floor_name(l["index"]) for name, l in zip(page, levels)])
        self.assertEqual(titles, [NAMES.floors_text([l["index"]], model) for l in levels])
        return dict(zip([l["index"] for l in levels], titles))

    def test_a_storey_with_a_name_of_its_own_keeps_it_in_every_output(self):
        self.assertEqual(self.said(FB.mezzanine()), {0: "الدور الأرضي", 1: "الميزانين"})
        self.assertEqual(self.said(FB.l_plate()), {-2: "القبو السفلي", -1: "القبو العلوي", 0: "الدور الأرضي"})
        self.assertEqual(self.said(FB.home()), {-1: "القبو", 0: "الدور الأرضي", 1: "الدور الأول"})

    def test_a_storey_named_by_its_number_in_other_letters_or_like_another_is_said_by_its_number(self):
        for names in (("B1", "GF", "L1"), ("القبو 1", "الأرضي", "دور 1"), (None, None, None), ("الدور المتكرر",) * 3, ("مخطط القبو", " ", 7),
                      ("دور", "الدور", "طابق"), ("القبو", "الطابق", "مخطط الدور")):
            model = FB.home()
            for level, name in zip(sorted(model["levels"], key=lambda l: l["index"]), names):
                level["name"] = name
            with self.subTest(names=names):
                self.assertEqual(self.said(model), {-1: "القبو", 0: "الدور الأرضي", 1: "الدور الأول"})

    def test_a_note_about_a_basement_never_counts_below_zero(self):
        model = FB.home()
        model["levels"] = [dict(l, name="B1") if l["index"] == -1 else l for l in model["levels"]]
        for floor in model["floors"].values():
            next(r for r in floor["rooms"] if r["role"] == "stairs")["rect"] = [8, 11, 3, 3.4]      # too short for its flights
        blocking, _ = LS.stair_review(model)
        said = [i["message"] for i in blocking if i["room_ref"][1] == "b_stairs"]
        self.assertTrue(said and all("في القبو" in m and "-1" not in m for m in said), said)

    def test_the_street_storey_has_one_owner(self):
        import acs_life_safety as L
        import acs_residential_access as A
        import acs_typology_common as T
        for reader in (A, T):
            self.assertIs(reader.street_index, NAMES.street_index)
        # The exit checks count from it through acs_residential_access.street_storey, not by a reading of their own.
        for row in ([-2, -1, 0, 1], [0, 1, 2], [1, 2]):
            model = {"meta": {"type": "office"}, "levels": [{"index": i, "template": "t%d" % i} for i in row], "floors": {
                "t%d" % i: {"rooms": [{"id": "r", "role": "office", "rect": [0, 0, 6, 6], "doors": [{"edge": "N", "offset": 3, "width": 1}]}]}
                for i in row}}
            street = NAMES.street_index(model["levels"])
            self.assertEqual(A.street_storey(model), street, row)
            self.assertEqual([at + street for at, _, _ in L._storeys(model)], [i for i in row if i >= street], row)
        self.assertEqual([NAMES.street_index([{"index": i} for i in row]) for row in ([-2, -1, 0, 1], [1, 2], [-3, -2], [])], [0, 1, -3, 0])

    def test_the_page_names_a_designs_storeys_as_the_sheets_do(self):
        listed = [make()["levels"] for make in FB.KINDS.values()]
        listed += [[{"index": i, "name": n} for i, n in enumerate(names)] for names in
                   (("مخطط الملحق", "دور 1", "B1"), ("متكرر", "متكرر", "الروف"), ("الأرضي", "الأول", " الدور  الثاني "), (None, 4, ""),
                    ("الدور", "طابق", "الطابق"), ("الدور الأول", "دور", "الطابق الثاني"))]
        script = ("import {storeyTitle} from './public/app/core/plan-labels.mjs';import fs from 'node:fs';"
                  "process.stdout.write(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map(list=>list.map(l=>storeyTitle(l,list)))));")
        page = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(listed), capture_output=True,
                              text=True, cwd=ROOT, timeout=60)
        self.assertEqual(page.returncode, 0, page.stderr[-800:])
        self.assertEqual(json.loads(page.stdout), [[NAMES.storey_name(l, levels) for l in levels] for levels in listed])


def parts(model):
    """What every file draws of the building: {file: how many of each thing}, the notes of
    its review and the report's rows. Nothing here names a role."""
    from collections import Counter
    import ezdxf
    from acs_plan_cad_export import export_approved_cad
    from acs_plan_handoff import compile_approved_baseline
    from acs_plan_ifc_export import export_approved_ifc
    ws, rid = FB.approved(model)
    review = ws.review(rid)
    said = {"review": sorted((i["code"], str(i.get("room_ref"))) for i in review["issues"] + (review.get("advisories") or [])),
            "report": RF.summary_rows(model)}
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        export_approved_cad(ws, rid, "all", folder / "a.dxf")
        export_approved_ifc(ws, rid, folder / "a.ifc")
        compile_approved_baseline(ws, rid, folder / "a.gltf")
        DD.write_dxf(DD.Design(copy.deepcopy(model)), str(folder / "k.dxf"))
        for name in ("a.dxf", "k.dxf"):
            doc = ezdxf.readfile(str(folder / name))
            spaces = [doc.modelspace(), *(b for b in doc.blocks if not b.name.startswith("*"))]
            said[name] = Counter((e.dxftype(), e.dxf.layer) for space in spaces for e in space)
        said["a.ifc"] = Counter(re.findall(r"=(IFC\w+)\(", (folder / "a.ifc").read_text(encoding="utf-8")))
        said["a.gltf"] = [n.get("name") for n in json.loads((folder / "a.gltf").read_text(encoding="utf-8"))["nodes"]]
    return said


def renamed(model, **words):
    """The building with its stairs' and lifts' roles written in other words."""
    model = copy.deepcopy(model)
    for floor in model["floors"].values():
        for room in floor["rooms"]:
            room["role"] = words.get(room["role"], room["role"])
    return model


class StairAndLiftWords(unittest.TestCase):
    """A stair or a lift is one whatever its role calls it, in every file and note."""

    def test_the_word_a_design_uses_changes_no_file_and_no_note(self):
        for make, words in ((FB.home, dict(stairs="staircase")), (FB.home, dict(stairs="Stairs")),
                            (FB.flats, dict(stairs="fire_stair", elevator="service_elevator")),
                            (FB.flats, dict(stairs="Stair-Core", elevator="Lift")),
                            (FB.flats, dict(elevator="bed_lift"))):
            plain, other = parts(make()), parts(renamed(make(), **words))
            for said in plain:
                with self.subTest(building=make.__name__, words=words, said=said):
                    self.assertEqual(other[said], plain[said])

    def test_a_building_with_a_car_lift_alone_still_has_no_lift_for_people(self):
        import acs_typology_office as O
        def missing(role):
            model = FB.office()
            levels = sorted(model["levels"], key=lambda l: l["index"])
            model["levels"] = levels + [dict(levels[-1], index=levels[-1]["index"] + k) for k in (1, 2)]
            for floor in model["floors"].values():
                floor["rooms"].append({"id": "lift_%d" % len(floor["rooms"]), "name": "مصعد", "role": role,
                                       "rect": [60, 60, 2, 2], "core_id": "lift", "doors": [], "windows": [], "walls": "all"})
            return "OFFICE_NO_ELEVATOR" in {f["code"] for found in O.check(model) for f in found}
        self.assertEqual({role: missing(role) for role in ("storage", "car_lift", "service_elevator", "Lift")},
                         {"storage": True, "car_lift": True, "service_elevator": False, "Lift": False})

    def test_a_forklift_is_no_lift(self):
        import acs_arch
        import acs_relations
        for name, kind in (("forklift", None), ("رافعة شوكية forklift", None), ("lift", "ELEVATOR_SHAFT"),
                           ("elevator_shaft", "ELEVATOR_SHAFT"), ("مصعد بضائع", "ELEVATOR_SHAFT")):
            with self.subTest(name=name):
                self.assertEqual(acs_arch._core_kind({"kind": name}), kind)
                self.assertEqual(acs_relations._kind_of({"kind": name}), "elevator" if kind else None)

    def test_the_page_reads_the_words_as_the_server_does(self):
        import acs_geometry_contract as GC
        roles = ["stairs", "stair", "Staircase", "fire stair", "fire-stair", "stair_core", "stairs_2", "stairwell", "elevator",
                 "lift", "Service Lift", "elevator_shaft", "lift_room", "bed_lift", "goods_lift", "car_lift", "forklift",
                 "lift_lobby", "stair_lobby", "shaft", "core", "storage", "", None, 7]
        things = ["forklift", "lift", "goods lift", "service_elevator", "مصعد", "shoplift", "درج"]
        script = ("import {stairRoom,liftRoom,liftThing} from './public/app/core/stairs.mjs';import fs from 'node:fs';"
                  "const [roles,things]=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify("
                  "[roles.map(role=>[stairRoom({role}),liftRoom({role})]),things.map(liftThing)]));")
        page = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps([roles, things]),
                              capture_output=True, text=True, cwd=ROOT, timeout=60)
        self.assertEqual(page.returncode, 0, page.stderr[-800:])
        here = [[GC.stair_room({"role": r}), GC.lift_room({"role": r})] for r in roles]
        self.assertEqual(json.loads(page.stdout), [here, [GC.lift_thing(t) for t in things]])
        self.assertEqual([r for r, (stair, _) in zip(roles, here) if stair], roles[:8])
        self.assertEqual([r for r, (_, lift) in zip(roles, here) if lift], roles[8:16])


class DesignersPictures(unittest.TestCase):
    """The designer's own pictures, model and site plan say of the land what the approved
    files say, and nothing under the ground is seen from outside."""

    def seen(self, model):
        """[(title, the boxes a picture shows)] of the outside pictures, and the design."""
        design, shots, draw = DD.Design(copy.deepcopy(model)), [], DD.render_view
        def shot(built, eye, target, path, hide=(), title=None, **_):
            shots.append((title, [b for b in built.boxes if b[0] not in hide]))
            return {"faces": 1, "covered": 1.0}
        DD.render_view = shot
        try:
            DD.render_views(design, DD.build_model(design), "unused")
        finally:
            DD.render_view = draw
        return design, shots

    def test_a_basement_does_not_hang_below_the_land(self):
        for make in (FB.home, FB.l_plate):
            design, shots = self.seen(make())
            below = {l["node"] for l in design.levels if l["index"] < 0}
            for title, boxes in shots:
                with self.subTest(building=make.__name__, picture=title):
                    self.assertEqual([b for b in boxes if b[0] in below and b[3] < design.ground - 1e-6], [])
                    self.assertTrue([b for b in boxes if b[0] == "L0"])

    def test_the_part_of_a_half_basement_above_the_yard_is_still_seen(self):
        model = FB.home()
        for level in model["levels"]:
            level["elevation"] = {-1: -1.5, 0: 2.0, 1: 5.5}[level["index"]]
        design, shots = self.seen(model)
        walls = [b for b in shots[0][1] if b[0] == "B1" and b[1] == "wall_ext"]
        self.assertTrue(walls and min(b[3] for b in walls) >= design.ground - 1e-6 and max(b[6] for b in walls) > 1.0, walls)

    def test_the_view_from_above_is_named_by_the_storey_it_shows(self):
        for storeys, shown in (((0, 1), "الدور الأول"), ((-1, 0, 1), "الدور الأرضي")):     # a basement counted 1 is under it, as in the plan ACS keeps
            model = FB.home()
            model["levels"] = [l for l in model["levels"] if l["index"] in storeys]
            lowest = min(storeys)
            for level in model["levels"]:
                level.update(index=level["index"] - lowest + 1, name=None)
            with self.subTest(storeys=storeys):
                self.assertIn(shown, self.seen(model)[1][2][0])

    def test_the_land_has_one_surface_in_the_designers_model_and_the_approved_one(self):
        surface = {"water": "pool", "grass": "green", "deck": "deck", "paving": "paving", "asphalt": "paving"}
        for said in ({"kind": "pool"}, {"role": "pool"}, {"role": "pool_deck"}, {"kind": "planting"}, {"kind": "landscape"},
                     {"role": "garden"}, {"type": "surface", "role": "pool"}, {"name": "حديقة"}, {"name": "مسبح"},
                     {"role": "parking"}, {"kind": "path", "name": "ممر المسبح"}, {"use": "driveway"}):
            model = FB.home()
            model["site"]["features"] = [{"id": "f1", "rect": [16, 18, 3, 4], **said}]
            built = DD.build_model(DD.Design(copy.deepcopy(model)))
            drawn = {surface.get(b[1]) for b in built.boxes if b[0] == "SITE" and b[2:5:2] == (16, 18)}
            with self.subTest(said=said):
                self.assertEqual(drawn, {f["kind"] for f in SITE.site_features(model["site"])})
        # A word nobody knows stays plain ground: a wall written over the whole plot is no lawn.
        model["site"]["features"] = [{"kind": "boundary_wall", "rect": [0, 0, 20, 24]}]
        built = DD.build_model(DD.Design(copy.deepcopy(model)))
        self.assertNotIn("grass", {b[1] for b in built.boxes})


if __name__ == "__main__":
    unittest.main()
