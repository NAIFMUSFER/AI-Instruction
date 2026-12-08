"""G-quickgen: outline zones must name a declared storey before any plan call.

Live job 44a7bc7f (2026-12-08): a plain two-storey, four-bedroom villa of 16
zones stopped at its 8-call limit in the outline path. The outline gave each
zone its room kind as ``template`` (majlis, kitchen, bedroom...) over levels
ground_entry/typical_upper, so the planner asked one plan call per room kind
(10 for 16 zones) and would have merged into floors no level shows. No model
or network is used here: the provider is a controlled double.
"""
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_api_errors as E
import acs_plan_chunks as PC
import acs_understand as U
from acs_workspace_progress import resuming

LEVELS = [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "ground_entry"},
          {"id": "L1", "index": 1, "name": "الدور العلوي", "template": "typical_upper"}]
# (id, the room-kind template the live outline gave, the storey it stands on)
VILLA = [("entrance_family", "street_entry", 0), ("entrance_guest", "street_entry", 0),
         ("majlis", "majlis", 0), ("guest_bath", "guest_wc", 0), ("kitchen", "kitchen", 0),
         ("stairs0", "stair_core", 0), ("landing", "stair_landing", 1), ("stairs1", "stair_core", 1),
         ("bedroom_master", "bedroom_master", 1), ("bath_master", "ensuite_bath", 1),
         ("bedroom2", "bedroom", 1), ("bath2", "bathroom", 1), ("bedroom3", "bedroom", 1),
         ("bath3", "bathroom", 1), ("bedroom4", "bedroom", 1), ("bath4", "bathroom", 1)]


def outline(bound, levels=LEVELS):
    zones = [{"id": zid, "role": "room",
              "template": levels[min(storey, len(levels) - 1)]["template"] if bound else kind}
             for zid, kind, storey in VILLA]
    return {"site": {"w": 20, "d": 30}, "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.2,
            "levels": levels, "zones": zones}


class BindZoneTemplates(unittest.TestCase):
    def test_live_outline_asks_one_plan_call_per_room_kind(self):
        zones, _ = PC.normalise_outline(outline(bound=False))
        pending, calls = PC.group_by_template(zones), 0
        while pending:
            _, pending = PC.next_chunk(pending, calls, rate=302)
            calls += 1
        self.assertEqual(calls, 10)   # the defect: 1 outline + 10 plan calls before openings
        _, issues, unbound = PC.bind_zone_templates(zones, outline(bound=False))
        self.assertEqual(len(unbound), 16)
        self.assertEqual(issues[0]["code"], "PLAN_ZONE_TEMPLATE_UNBOUND")
        self.assertEqual(issues[0]["levels"], ["ground_entry", "typical_upper"])

    def test_storey_bound_outline_is_two_plan_calls_and_unchanged(self):
        zones, _ = PC.normalise_outline(outline(bound=True))
        out, issues, unbound = PC.bind_zone_templates(zones, outline(bound=True))
        self.assertIs(out, zones)
        self.assertEqual((issues, unbound), ([], []))
        self.assertEqual(PC.plan_chunks(zones)["chunk_count"], 2)

    def test_single_storey_is_rebound_without_a_call(self):
        sole = [{"id": "L0", "index": 0, "template": "main_floor"}]
        zones, _ = PC.normalise_outline(outline(bound=False, levels=sole))
        out, issues, unbound = PC.bind_zone_templates(zones, {"levels": sole})
        self.assertEqual(unbound, [])
        self.assertEqual({z["template"] for z in out}, {"main_floor"})
        self.assertEqual(issues[0]["code"], "PLAN_SINGLE_LEVEL_TEMPLATE_REBOUND")
        self.assertEqual(PC.plan_chunks(out)["chunk_count"], 1)

    def test_no_declared_levels_is_left_alone(self):
        zones, _ = PC.normalise_outline(outline(bound=False))
        self.assertEqual(PC.bind_zone_templates(zones, {})[1:], ([], []))


class BoundedPlanStoreys(unittest.TestCase):
    def setUp(self):
        self.quiet = contextlib.redirect_stdout(io.StringIO())
        self.quiet.__enter__()
        self.addCleanup(self.quiet.__exit__, None, None, None)

    def run_bounded(self, replies, levels=LEVELS):
        calls = []

        def provider(body, **kw):
            calls.append((kw.get("stage"), kw.get("user_msg") or ""))
            if kw.get("stage") == PC.STAGE_OUTLINE:
                return json.dumps(replies.pop(0))
            ask = json.JSONDecoder().raw_decode(
                body.split("المناطق المطلوب هندستها الآن", 1)[1].split("\n", 1)[1].lstrip())[0]
            return json.dumps({"rooms": [{"id": z["id"], "rect": [i * 3, 0, 3, 4], "role": "bedroom",
                                          "walls": "full"} for i, z in enumerate(ask)]})

        with patch.object(U, "call_llm", side_effect=provider):
            try:
                building = U._plan_bounded("فيلا دورين", btype="residential")
            except E.AcsApiError as err:
                return err, calls
        return building, calls

    def test_one_corrective_outline_then_one_plan_call_per_storey(self):
        building, calls = self.run_bounded([outline(bound=False), outline(bound=True)])
        stages = [stage for stage, _ in calls]
        self.assertEqual(stages, ["outline", "outline", "plan_chunk", "plan_chunk"])
        self.assertNotIn("ردّك السابق", calls[0][1])
        self.assertIn('["ground_entry", "typical_upper"]', calls[1][1])
        self.assertEqual(sorted(building["floors"]), ["ground_entry", "typical_upper"])
        self.assertEqual(sum(len(f["rooms"]) for f in building["floors"].values()), 16)

    def test_still_unbound_stops_before_any_plan_call(self):
        err, calls = self.run_bounded([outline(bound=False), outline(bound=False)])
        self.assertIsInstance(err, E.AcsApiError)
        self.assertEqual(err.code, E.ACS_UPSTREAM_INVALID_JSON)
        self.assertEqual([stage for stage, _ in calls], ["outline", "outline"])

    def test_bound_outline_takes_no_extra_call(self):
        _, calls = self.run_bounded([outline(bound=True)])
        self.assertEqual([stage for stage, _ in calls], ["outline", "plan_chunk", "plan_chunk"])

    def test_single_storey_room_kinds_plan_in_one_call(self):
        sole = [{"id": "L0", "index": 0, "template": "main_floor"}]
        building, calls = self.run_bounded([outline(bound=False, levels=sole)], levels=sole)
        self.assertEqual([stage for stage, _ in calls], ["outline", "plan_chunk"])
        self.assertEqual(list(building["floors"]), ["main_floor"])

    def test_resumed_unbound_checkpoint_spends_no_call(self):
        zones, _ = PC.normalise_outline(outline(bound=False))
        saved = {"kind": "outline", "zones": zones, "envelope": {"site": {"w": 20, "d": 30}, "levels": LEVELS},
                 "issues": [], "results": [], "pending": PC.group_by_template(zones), "rate": None, "index": 0}
        with resuming(saved):
            err, calls = self.run_bounded([])
        self.assertIsInstance(err, E.AcsApiError)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
