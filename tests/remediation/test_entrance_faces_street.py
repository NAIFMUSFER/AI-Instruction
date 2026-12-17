"""An apartment building is entered from its street side.

Live, 2026-12-04, «إطلاق2-شقق-ب» (quick generation, job 43d8751b, finding G-102): the
planner drew the entrance lobby at the back of the building (north) on a plot whose
street is south. The openings stage is told to put the entrance door facing the street,
so it drew it on the lobby's wall to the stair and the job failed after eight paid
requests; once the door stood on the lobby's free wall the review said «باب مدخل العمارة
لا يطل على الشارع (الجنوب)». The layout stage now mirrors such a layout for free. The
fixture is that job's last saved plan; its openings are removed to get the layout the
layout stage saw.
"""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_plot_rules as P  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_residential_generation as R  # noqa: E402
import acs_understand as U  # noqa: E402

LIVE = ROOT / "tests" / "remediation" / "fixtures" / "launch_round2" / "entrance_door_job_43d8751b.json"
GROUND, UPPER = "residential_2_ground", "residential_2"
# The live brief's own words about the plot: the street's side is not a room's side.
BRIEF = ("عمارة سكنية ثلاثة أدوار في الرياض على أرض 20 × 25 م، الشارع من الجنوب، شقتان في كل دور، كل شقة: "
         "صالة 5 × 4 م، مطبخ 3.5 × 3 م، ثلاث غرف نوم منها رئيسية 4.5 × 4 م بدورة مياه. درج مشترك ومصعد.\n\n"
         "نوع المشروع: سكني / عمارة / فيلا\nالمدينة: الرياض؛ جهة الشارع: جنوب.")
PLOT = {"land": {"w": 20, "d": 25}, "units": 6, "levels": 3, "schema": "acs.plot-rules/1",
        "parking": {"placement": "none", "required": 0}, "streets": ["S"], "dwelling": "apartments",
        "envelope": [2, 2, 16, 20], "setbacks_m": {"N": 2, "S": 3, "E": 2, "W": 2}, "max_coverage": 0.65,
        "window_min_m": 2, "street_width_m": 15, "landing_entries": False, "zoning_requested": False,
        "building_footprint": [2, 2, 16, 20], "unit_area_target_m2": None, "unit_area_tolerance": 0.25,
        "assumptions": []}
NOTE = "عُكس توزيع المبنى كله دون طلب إضافي ليطل مدخل العمارة على الشارع (الجنوب)"


def layout():
    """The failed job's plan as the layout stage saw it: rooms and walls, no openings."""
    model = json.loads(LIVE.read_text(encoding="utf-8"))
    for floor in model["floors"].values():
        for room in floor["rooms"]:
            room["doors"], room["windows"], room["points"] = [], [], []
    return model


def rect(model, rid, template=GROUND):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == rid)["rect"]


def box(model):
    rects = [r["rect"] for f in model["floors"].values() for r in f["rooms"]]
    return [min(r[0] for r in rects), min(r[1] for r in rects),
            max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)]


def entrance_sides(model):
    """Sides on which the ground lobby has a door's width of wall that no room touches."""
    rooms = model["floors"][GROUND]["rooms"]
    lobby = next(r for r in rooms if r["id"] == GROUND + "_lobby")
    return {side for side in "NESW"
            if any(hi - lo >= A.ENTRANCE_RUN_M - 1e-6 for lo, hi in A.exterior_runs(lobby, rooms, side))}


def no_call(text, **kw):
    # FB-14 (D1-31): the live flats' bedrooms behind bedroom 3 or a bathroom buy one repair
    # (as in a villa), answered here with the layout unchanged; the mirror itself stays free.
    context = json.loads(text)
    if kw.get("stage") == "repair" and all(i.get("via_room") or i.get("via_wet") for i in context["findings"]):
        return json.dumps({"floors": context["building"]["floors"]})
    raise AssertionError("the mirror is free: no request is sent for it")


class TheEntranceFacesTheStreet(unittest.TestCase):
    def test_the_live_layout_is_entered_from_the_back(self):
        self.assertEqual(entrance_sides(layout()), {"N"})
        self.assertEqual(rect(layout(), GROUND + "_lobby"), [8.4, 2.0, 3.2, 5.0])
        print("PASS: the live layout's lobby has its only free wall on the north, the street is south")

    def test_the_layout_stage_mirrors_it_for_free(self):
        drawn = layout()
        with patch.object(U, "call_llm", side_effect=no_call):
            out = R.prepare_layout(copy.deepcopy(drawn), BRIEF, [], {"used": 0, "limit": 8}, plot=copy.deepcopy(PLOT))
        self.assertEqual(entrance_sides(out), {"S"})
        self.assertEqual(rect(out, GROUND + "_lobby"), [8.4, 17.0, 3.2, 5.0])
        self.assertEqual(rect(out, GROUND + "_stairs"), [8.4, 12.8, 2.6, 4.2])
        self.assertEqual(rect(out, GROUND + "_elevator"), [8.4, 10.6, 2.0, 2.2])
        # Every storey turns with it: the stair and the lift stay stacked.
        self.assertEqual(rect(out, UPPER + "_stairs", UPPER), rect(out, GROUND + "_stairs"))
        self.assertEqual(rect(out, UPPER + "_elevator", UPPER), rect(out, GROUND + "_elevator"))
        self.assertEqual(box(out), box(drawn), "inside the same bounding box: the setbacks are what they were")
        # Same rooms, same sizes.
        for template, floor in drawn["floors"].items():
            before = {r["id"]: r["rect"][2:] for r in floor["rooms"]}
            after = {r["id"]: r["rect"][2:] for r in out["floors"][template]["rooms"]}
            self.assertEqual(before, after)
        self.assertEqual([i for i in A.issues(out, doors=False) if not (i.get("via_room") or i.get("via_wet"))], [])   # FB-14: D1-31 rides on
        self.assertEqual(P.envelope_findings(out, PLOT), [])
        self.assertTrue(any(NOTE in a for a in out["meta"]["assumptions"]), out["meta"].get("assumptions"))
        print("PASS: the layout is mirrored inside its own box, every storey alike, with a note, for no request")

    def test_the_openings_stage_then_has_a_street_wall_for_the_door(self):
        with patch.object(U, "call_llm", side_effect=no_call):
            out = R.prepare_layout(layout(), BRIEF, [], {"used": 0, "limit": 8}, plot=copy.deepcopy(PLOT))
        kind = A.dwelling_kind(out)
        self.assertTrue(R._entrance_door(out, PLOT, kind), "no street door yet: the free step draws one")
        lobby = next(r for r in out["floors"][GROUND]["rooms"] if r["id"] == GROUND + "_lobby")
        self.assertEqual([(d["edge"], d["offset"], d["width"]) for d in lobby["doors"]], [("S", 1.6, 1.1)])
        self.assertTrue(A.opens_outside(lobby, out["floors"][GROUND]["rooms"]))
        print("PASS: on the mirrored layout the entrance door stands on the street wall")

    def test_it_is_left_alone_where_it_already_faces_a_street(self):
        drawn = layout()
        kind = A.dwelling_kind(drawn)
        self.assertIsNone(R._street_mirror(drawn, dict(PLOT, streets=["N"]), kind))
        self.assertIsNone(R._street_mirror(drawn, dict(PLOT, streets=["N", "S"]), kind), "a corner plot: one street is enough")
        turned, side = R._street_mirror(drawn, PLOT, kind)
        self.assertEqual(side, "S")
        self.assertIsNone(R._street_mirror(turned, PLOT, kind), "never turned twice")
        with patch.object(U, "call_llm", side_effect=no_call):
            out = R.prepare_layout(copy.deepcopy(drawn), BRIEF, [], {"used": 0, "limit": 8}, plot=dict(PLOT, streets=["N"]))
        self.assertEqual(out["floors"], drawn["floors"])
        self.assertFalse(any(NOTE[:20] in a for a in (out.get("meta") or {}).get("assumptions", [])))
        print("PASS: a lobby on a street side is not mirrored, and a mirrored layout is not mirrored again")

    def test_it_is_left_alone_where_a_mirror_is_not_the_cure(self):
        drawn = layout()
        kind = A.dwelling_kind(drawn)
        self.assertIsNone(R._street_mirror(drawn, None, kind), "no plot rules: no street is known")
        self.assertIsNone(R._street_mirror(drawn, dict(PLOT, streets=["E"]), kind), "the street is on a side, not opposite")
        self.assertIsNone(R._street_mirror(drawn, dict(PLOT, window_min_m=3), kind),
                          "the back is 2 m from the neighbour: rooms turned to it could not have windows")
        self.assertIsNone(R._street_mirror(drawn, PLOT, A.SINGLE_DWELLING), "a house is entered where its owner drew it")
        with_openings = json.loads(LIVE.read_text(encoding="utf-8"))
        self.assertIsNone(R._street_mirror(with_openings, PLOT, kind), "only a bare layout: openings are never turned")
        yard = copy.deepcopy(drawn)
        yard["site"]["features"] = [{"kind": "garden", "rect": [2, 22, 16, 3]}]
        self.assertIsNone(R._street_mirror(yard, PLOT, kind), "something is drawn on the site")
        out_front = copy.deepcopy(drawn)
        out_front["floors"][GROUND]["rooms"].append({"id": GROUND + "_guard", "name": "غرفة حارس", "role": "other",
                                                     "rect": [2, 22.5, 2, 2], "walls": ["N", "S", "E", "W"]})
        self.assertIsNone(R._street_mirror(out_front, PLOT, kind), "a room out in the front setback belongs to that side")
        pilotis = copy.deepcopy(drawn)
        pilotis["floors"][GROUND]["rooms"][0]["role"] = "parking"
        self.assertIsNone(R._street_mirror(pilotis, PLOT, kind), "parking under the building is entered from the street")
        print("PASS: no mirror without plot rules, for a side street, a tight back, a house, drawn openings, a drawn site or parking")

    def test_a_confirmed_floor_program_keeps_its_rooms_where_they_are(self):
        # A confirmed floor program places each floor's rooms; the mirror is a quick generation's.
        drawn = layout()
        asked = []
        real = R._street_mirror

        def spy(*a, **kw):
            asked.append(1)
            return real(*a, **kw)

        with patch.object(R, "_street_mirror", side_effect=spy), patch.object(U, "call_llm", side_effect=no_call):
            with patch("acs_floor_program.layout_findings", return_value=[]):
                out = R.prepare_layout(copy.deepcopy(drawn), BRIEF, [], {"used": 0, "limit": 8},
                                       plot=copy.deepcopy(PLOT), program={"levels": []})
            self.assertEqual((asked, out["floors"]), ([], drawn["floors"]))
            R.prepare_layout(copy.deepcopy(drawn), BRIEF, [], {"used": 0, "limit": 8}, plot=copy.deepcopy(PLOT))
        # FB-14: once on the layout, once more on the answer of the repair its D1-31 bedrooms buy.
        self.assertEqual(asked, [1, 1], "the quick generation asks for it")
        print("PASS: a confirmed floor program is never mirrored; a quick generation's layout is")

    def test_a_brief_that_names_a_side_for_a_room_is_obeyed(self):
        self.assertFalse(R._brief_places_a_side(BRIEF), "the street's side alone places no room")
        self.assertFalse(R._brief_places_a_side("عمارة على شارعين شمالي وشرقي، شقتان في كل دور"))
        for said in ("المدخل من الخلف", "غرف النوم على الجهة الشمالية", "المطبخ في الجهة الغربية"):
            brief = BRIEF + "\n" + said
            self.assertTrue(R._brief_places_a_side(brief), said)
            drawn = layout()
            with patch.object(U, "call_llm", side_effect=no_call):
                out = R.prepare_layout(copy.deepcopy(drawn), brief, [], {"used": 0, "limit": 8}, plot=copy.deepcopy(PLOT))
            self.assertEqual(out["floors"], drawn["floors"], said)
        print("PASS: a brief that names a side for the entrance or a room keeps the layout as drawn")

    def test_a_mirror_that_would_add_a_finding_is_not_kept(self):
        drawn = layout()
        real = R._street_mirror

        def broken(building, plot, dwelling):
            turned = real(building, plot, dwelling)
            if turned is None:
                return None
            model, side = turned
            lobby = next(r for r in model["floors"][GROUND]["rooms"] if r["id"] == GROUND + "_lobby")
            lobby["rect"][1] += 1.5                    # out of the envelope, over the front setback
            return model, side

        with patch.object(R, "_street_mirror", side_effect=broken):
            with patch.object(U, "call_llm", side_effect=no_call):
                out = R.prepare_layout(copy.deepcopy(drawn), BRIEF, [], {"used": 0, "limit": 8}, plot=copy.deepcopy(PLOT))
        self.assertEqual(out["floors"], drawn["floors"], "kept as drawn")
        self.assertFalse(any(NOTE[:20] in a for a in (out.get("meta") or {}).get("assumptions", [])))
        print("PASS: a mirror that adds a finding is dropped and the layout is kept as drawn")


if __name__ == "__main__":
    unittest.main(verbosity=1)
