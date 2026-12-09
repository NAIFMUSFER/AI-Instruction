"""A storey's landing drawn on the lift is moved to free floor without a request.

Live, 2026-12-05, «إطلاق2-شقق-د» (quick generation, job 9d7f3944, finding G-106): the
planner drew the typical storey's «بسطة الدرج» on the lift's own rectangle. That was the
one hard finding; the repair request did not clear it and the job failed after four of
its eight requests, with no computed plan to fall back on (the brief states room sizes).
The ground storey of the same plan has its entrance lobby as a strip along the street
side, and the flats above were drawn around the same strip, left empty. The layout stage
now gives the landing that rectangle for free. The fixture is the layout that job saved.
"""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_api_errors as E  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_residential_generation as R  # noqa: E402
import acs_understand as U  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402

LIVE = ROOT / "tests" / "remediation" / "fixtures" / "launch_round2" / "landing_on_lift_job_9d7f3944.layout"
GROUND, UPPER = "residential_2_ground", "residential_2"
LANDING, LIFT, STAIRS = UPPER + "_landing", UPPER + "_elevator", UPPER + "_stairs"
BRIEF = ("عمارة سكنية ثلاثة أدوار في الرياض على أرض 20 × 25 م، الشارع من الجنوب، شقتان في كل دور، كل شقة: "
         "صالة 5 × 4 م، مطبخ 3.5 × 3 م، ثلاث غرف نوم منها رئيسية 4.5 × 4 م بدورة مياه، دورتا مياه أخريان. "
         "درج مشترك ومصعد.\n\nنوع المشروع: سكني / عمارة / فيلا\nالمدينة: الرياض؛ جهة الشارع: جنوب.")
PLOT = {"land": {"w": 20, "d": 25}, "units": 6, "levels": 3, "schema": "acs.plot-rules/1",
        "parking": {"placement": "none", "required": 0}, "streets": ["S"], "dwelling": "apartments",
        "envelope": [2, 2, 16, 20], "setbacks_m": {"N": 2, "S": 3, "E": 2, "W": 2}, "max_coverage": 0.65,
        "window_min_m": 2, "street_width_m": 15, "landing_entries": False, "zoning_requested": False,
        "building_footprint": None, "unit_area_target_m2": None, "unit_area_tolerance": 0.25,
        "assumptions": []}
NOTE = "نُقل فراغ مشترك رُسم فوق الدرج أو المصعد دون طلب إضافي"
# The live job's confirmed row for the master bedroom, drawn 3.4 x 3.8 m clear in every flat.
MASTER = {"id": "brief-5", "metric": "stated_room_size_m", "expected": 18.0, "confirmed": True, "source": "requested",
          "source_id": "brief:text", "evidence": "غرف نوم منها رئيسية 4.5 × 4", "role": "master_bedroom",
          "family": "bedroom", "master": True, "sides": [4.5, 4], "basis": "clear", "count": 6, "per_unit": 1,
          "label": "مقاس غرفة النوم الرئيسية", "shown": ""}
LOBBY_STRIP = [2.0, 19.0, 16.0, 3.0]
# The live layout's stair room is 2.80 x 1.80 m clear, and the review blocks it. Since N9
# (2026-12-09) the layout stage finds it too, as a soft finding. The building fills its
# 16 x 20 m envelope, so the stair room cannot grow for free, and the finding rides on
# the repair with the stated sizes.
STAIR_SHORT = "STAIR_ROOM_SHORT"


def layout():
    return json.loads(LIVE.read_text(encoding="utf-8"))


def room(model, rid, template=UPPER):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == rid)


def overlaps(model):
    issues, _ = R._geometry(R._canonical_room_roles(copy.deepcopy(model)))
    return [i["path"] for i in issues if i["code"] == "ROOM_OVERLAP"]


def no_call(*a, **kw):
    raise AssertionError("the move is free: no request is sent for it")


def prepare(model, used, limit=8, provider=no_call, requirements=()):
    with patch.object(U, "call_llm", side_effect=provider) as sent:
        out = R.prepare_layout(copy.deepcopy(model), BRIEF, [copy.deepcopy(r) for r in requirements],
                               {"used": used, "limit": limit}, plot=copy.deepcopy(PLOT))
    return out, sent


class TheLandingIsNotTheLift(unittest.TestCase):
    def test_the_live_layout_has_its_landing_on_the_lift(self):
        drawn = layout()
        self.assertEqual(room(drawn, LANDING)["rect"], room(drawn, LIFT)["rect"])
        self.assertEqual(overlaps(drawn), [[UPPER, LANDING, LIFT]], "the one hard finding of the live job")
        self.assertEqual(room(drawn, GROUND + "_lobby", GROUND)["rect"], LOBBY_STRIP)
        self.assertEqual(R._common_on_core(drawn, [(UPPER, LANDING, LIFT)]), [(UPPER, LANDING, LIFT)])
        self.assertEqual([r for r, _ in R._common_rects(drawn, UPPER, LANDING)], [LOBBY_STRIP],
                         "the ground lobby's strip is free floor on the typical storey and touches its stair")
        print("PASS: the live layout's landing is the lift's rectangle; the strip above the lobby is free")

    def test_the_layout_stage_moves_it_for_free(self):
        drawn = layout()
        out, sent = prepare(drawn, used=7)          # one request left: the openings need it, none is spent here
        sent.assert_not_called()
        self.assertEqual(room(out, LANDING)["rect"], LOBBY_STRIP)
        self.assertEqual(overlaps(out), [])
        self.assertEqual(A.issues(out, doors=False), [], "every flat reaches the stair")
        for rid in (LIFT, STAIRS):
            self.assertEqual(room(out, rid)["rect"], room(drawn, rid)["rect"], "the cores never move")
            self.assertEqual(room(out, rid)["rect"], room(out, rid.replace(UPPER, GROUND), GROUND)["rect"])
        # Both flats' entrance rooms and the stair open onto the landing where it now is.
        z = LOBBY_STRIP[1]
        for rid in (UPPER + "_apartment_1_entrance", UPPER + "_apartment_2_entrance", STAIRS):
            r = room(out, rid)["rect"]
            self.assertAlmostEqual(r[1] + r[3], z, msg=rid + " shares the landing's wall")
        notes = [a for a in out["meta"]["assumptions"] if NOTE in a]
        self.assertEqual(len(notes), 1, out["meta"]["assumptions"])
        self.assertIn("«بسطة الدرج» من فوق «مصعد» إلى الفراغ الحر الذي يعلو «بهو المدخل»، بمقاس 15.80 × 2.80 م", notes[0])
        self.assertEqual(room(drawn, LANDING)["rect"], [9.0, 13.5, 2.0, 2.5], "the input is not mutated")
        print("PASS: the landing takes the free strip above the ground lobby, disclosed, with no request")

    def test_a_repair_request_is_no_longer_asked_to_clear_it(self):
        asked = []

        def provider(context, **kw):
            asked.append((json.loads(context), kw.get("stage")))
            return json.dumps({"floors": asked[-1][0]["building"]["floors"]}, ensure_ascii=False)
        out, sent = prepare(layout(), used=4, provider=provider, requirements=[MASTER])
        self.assertEqual([stage for _, stage in asked], ["repair"], "one request, for what the free fixes left")
        context = asked[0][0]
        self.assertEqual({f.get("code") for f in context["findings"]}, {"PROGRAM_ROOM_SIZE_OFF", STAIR_SHORT},
                         "the stated sizes still off ride on that one request; the overlap is not among them")
        sent_landing = next(r for r in context["building"]["floors"][UPPER]["rooms"] if r["id"] == LANDING)
        self.assertEqual(sent_landing["rect"], LOBBY_STRIP)
        self.assertEqual(overlaps(out), [], "a reply that changes nothing keeps the layout: the job goes on")
        print("PASS: with requests left, the repair is asked about %d other findings, not the overlap" % len(context["findings"]))

    def test_a_storey_with_no_free_floor_for_it_is_left_as_it_was(self):
        # A flat's room on the strip above the lobby: nowhere known to put the landing.
        taken = layout()
        taken["floors"][UPPER]["rooms"].append({"id": UPPER + "_apartment_1_store_1", "name": "مخزن", "role": "storage",
                                                "unit_id": "apartment_1", "walls": "full", "rect": [4.0, 19.0, 3.0, 2.0]})
        self.assertEqual(R._common_rects(taken, UPPER, LANDING), [])
        with self.assertRaises(PlanError) as failed:
            prepare(taken, used=8)                   # no request left either: it fails as it did before
        self.assertEqual(failed.exception.code, "ACS_PROVIDER_BUDGET_EXHAUSTED")

    def test_only_a_common_room_lying_on_a_core_is_moved(self):
        drawn = layout()
        clipped = copy.deepcopy(drawn)
        room(clipped, LANDING)["rect"] = [9.0, 18.8, 2.0, 2.0]          # 0.2 m into the stair: the trim's case
        self.assertEqual(overlaps(clipped), [[UPPER, LANDING, STAIRS]])
        self.assertEqual(R._common_on_core(clipped, [(UPPER, LANDING, STAIRS)]), [])
        own = copy.deepcopy(drawn)
        room(own, LANDING).update(unit_id="apartment_1", role="corridor")   # a flat's own room: never moved
        self.assertEqual(R._common_on_core(own, [(UPPER, LANDING, LIFT)]), [])
        self.assertEqual(R._common_on_core(drawn, [(UPPER, STAIRS, LIFT)]), [], "two cores: the repair decides")
        self.assertEqual(R._common_on_core(drawn, [(UPPER, LIFT, LANDING)]), [(UPPER, LANDING, LIFT)], "either order")

    def test_the_ground_lobby_is_never_moved_this_way(self):
        # Its place is on the street; no other storey's room says where that is.
        ground = layout()
        room(ground, LANDING)["rect"] = LOBBY_STRIP[:2] + [4.0, 3.0]            # a free rectangle upstairs
        room(ground, GROUND + "_lobby", GROUND)["rect"] = list(room(ground, GROUND + "_elevator", GROUND)["rect"])
        self.assertEqual(overlaps(ground), [[GROUND, GROUND + "_lobby", GROUND + "_elevator"]])
        self.assertEqual(R._common_rects(ground, GROUND, GROUND + "_lobby"), [])
        with self.assertRaises(PlanError) as failed:
            prepare(ground, used=8)
        self.assertEqual(failed.exception.code, "ACS_PROVIDER_BUDGET_EXHAUSTED")

    def test_a_move_past_the_plot_coverage_is_not_kept(self):
        # A storey whose flats are larger than the ground's: 234 m2 as drawn, 277 m2 with the landing
        # on the strip. Under a 270 m2 limit the move is not kept; under the default 325 m2 it is.
        larger = layout()
        larger["floors"][UPPER]["rooms"].append({"id": UPPER + "_apartment_1_store_1", "name": "مخزن", "role": "storage",
                                                 "unit_id": "apartment_1", "walls": "full", "rect": [8.6, 5.0, 2.0, 6.0]})
        with patch.object(U, "call_llm", side_effect=no_call):
            kept = R.prepare_layout(copy.deepcopy(larger), BRIEF, [], {"used": 8, "limit": 8}, plot=copy.deepcopy(PLOT))
            self.assertEqual(room(kept, LANDING)["rect"], LOBBY_STRIP)
            with self.assertRaises(PlanError) as failed:
                R.prepare_layout(copy.deepcopy(larger), BRIEF, [], {"used": 8, "limit": 8},
                                 plot=dict(copy.deepcopy(PLOT), max_coverage=0.54))
        self.assertEqual(failed.exception.code, "ACS_PROVIDER_BUDGET_EXHAUSTED", "left as drawn: it fails as before")

    def test_the_planner_is_told_the_landing_has_its_own_rectangle(self):
        import acs_plot_rules as P
        self.assertIn("overlaps neither the\nstairs nor the lift", P.PLANNING_ADDENDUM)
        rules = dict(copy.deepcopy(PLOT), street_source="user", setback_sources={s: "default" for s in "NESW"},
                     coverage_source="default", street_width_source="assumed")
        rules["parking"].update(required_source="default")
        self.assertIn("بمستطيل خاص بها لا يتداخل مع مستطيل الدرج ولا المصعد", P.prompt_text(rules, GROUND, UPPER))


class TheLayoutInHandOutlivesAnUnreadRepair(unittest.TestCase):
    """Live, 2026-12-05, the resume of that job after the fix above (job 2ea3245c): the landing
    was moved for free and no hard finding was left. The one repair request, sent for the soft
    findings only, spent its 16,000-token cap on thinking and returned no text; the error went
    up and the job failed with a sound layout in hand."""

    def unread(self, code, asked):
        def provider(context, **kw):
            asked.append((json.loads(context), kw.get("stage")))
            raise E.AcsApiError(code)
        return provider

    def test_the_cap_spent_with_no_text_keeps_the_layout(self):
        asked, saved = [], []
        with patch.object(R, "emit", side_effect=lambda phase, data, **kw: saved.append((phase, data))):
            out, _ = prepare(layout(), used=4, provider=self.unread(E.ACS_UPSTREAM_NO_VISIBLE_OUTPUT, asked),
                             requirements=[MASTER])
        self.assertEqual([stage for _, stage in asked], ["repair"], "one request, not repeated")
        self.assertEqual({f.get("code") for f in asked[0][0]["findings"]}, {"PROGRAM_ROOM_SIZE_OFF", STAIR_SHORT},
                         "only soft findings were asked about")
        self.assertEqual(room(out, LANDING)["rect"], LOBBY_STRIP, "the free move is kept")
        self.assertEqual(overlaps(out), [])
        self.assertEqual(A.issues(out, doors=False), [])
        phase, data = saved[-1]
        self.assertEqual((phase, data["kind"]), ("LAYOUT", "layout"))
        self.assertEqual(data["building"]["floors"], out["floors"], "the kept layout is the one the job saves")
        print("PASS: a repair that spends its cap with no text keeps the layout in hand; the job goes on")

    def test_every_reply_that_cannot_be_read_keeps_it(self):
        self.assertEqual(R.UNREAD_REPLY, {E.ACS_UPSTREAM_NO_VISIBLE_OUTPUT, E.ACS_UPSTREAM_TRUNCATED,
                                          E.ACS_UPSTREAM_EMPTY_RESPONSE, E.ACS_UPSTREAM_INVALID_JSON,
                                          E.ACS_UPSTREAM_TRAILING_JSON})
        for code in sorted(R.UNREAD_REPLY):
            with self.subTest(code=code):
                asked = []
                out, _ = prepare(layout(), used=4, provider=self.unread(code, asked), requirements=[MASTER])
                self.assertEqual(len(asked), 1)
                self.assertEqual(overlaps(out), [])

    def test_text_that_is_not_json_keeps_it_too(self):
        # The same path through the real reader: words where the plan should be.
        out, sent = prepare(layout(), used=4, provider=lambda *a, **kw: "تعذّر التصحيح", requirements=[MASTER])
        self.assertEqual(sent.call_count, 1)
        self.assertEqual(room(out, LANDING)["rect"], LOBBY_STRIP)

    def test_a_provider_that_did_not_answer_still_fails_the_job(self):
        # Not a reply at all: the openings stage would meet the same outage.
        for code in (E.ACS_UPSTREAM_OVERLOADED, E.ACS_UPSTREAM_TIMEOUT, E.ACS_UPSTREAM_BILLING,
                     E.ACS_PROVIDER_BUDGET_EXHAUSTED):
            with self.subTest(code=code), self.assertRaises(E.AcsApiError) as failed:
                prepare(layout(), used=4, provider=self.unread(code, []), requirements=[MASTER])
            self.assertEqual(failed.exception.code, code)

    def test_with_a_hard_finding_left_an_unread_repair_fails_as_before(self):
        # Nowhere to put the landing: the overlap stays, so there is no layout to keep.
        taken = layout()
        taken["floors"][UPPER]["rooms"].append({"id": UPPER + "_apartment_1_store_1", "name": "مخزن", "role": "storage",
                                                "unit_id": "apartment_1", "walls": "full", "rect": [4.0, 19.0, 3.0, 2.0]})
        asked = []
        with self.assertRaises(E.AcsApiError) as failed:
            prepare(taken, used=4, provider=self.unread(E.ACS_UPSTREAM_NO_VISIBLE_OUTPUT, asked))
        self.assertEqual(failed.exception.code, E.ACS_UPSTREAM_NO_VISIBLE_OUTPUT)
        self.assertEqual(len(asked), 1)
        self.assertIn("ROOM_OVERLAP", {f.get("code") for f in asked[0][0]["findings"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
