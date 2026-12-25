"""FB-41 (2): a stair or lift a little short of its landing is closed for free.

Live job 0d5f (15 Dec): a five-storey block whose typical storey's lift ended 0.20 m
short of its landing. That one RESIDENTIAL_ACCESS_DISCONNECTED bought a repair call,
the repair did not close it, and the job failed with PLAN_LAYOUT_INCOMPLETE. Now a gap of
up to CORE_GAP_MAX_M (0.3 m) between a stair or lift and the room it faces is closed in
prepare_layout's free fixes (settle): the core is shifted onto it, or lengthened to it,
on every storey alike so it stays on one axis, and the change is disclosed.

Offline: the provider is a stand-in that fails the test if it is called.
"""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_residential_generation as G  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_residential_access import issues as access_issues, dwelling_kind  # noqa: E402
import fb41_jobs_fixture as F  # noqa: E402


def rules_of(brief, requirements, plot, option):
    return S.plot_rules({"plot": plot, "brief": brief, "requirements": requirements, "option": option,
                         "building_type": "residential"})


def cores(building, role):
    return {t: r["rect"] for t, f in building["floors"].items() for r in f["rooms"] if r.get("role") == role}


class Paid(Exception):
    pass


def no_call(*a, **k):
    raise Paid("a provider call was made")


class Job0d5f(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(U, "call_llm", no_call), patch.object(G, "emit", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_the_lift_meets_its_landing_with_no_finding_and_no_call(self):
        building, brief, requirements, plot, option = F.job("0d5f")
        rules = rules_of(brief, requirements, plot, option)
        before = cores(building, "elevator")
        self.assertEqual(before["typical"], [9.9, 3.1, 2.0, 2.0])
        # FB-14 (D1-31): this layout reaches each flat's second bedroom only through the master
        # bath or bedroom, so one repair is bought for those two (as in a villa), none for the gap.
        asked = []

        def unchanged(context, **kw):
            asked.append(json.loads(context)["findings"])
            return json.dumps({"floors": json.loads(context)["building"]["floors"]})
        with patch.object(U, "call_llm", unchanged):
            out = G.prepare_layout(copy.deepcopy(building), brief, requirements, {"used": 2, "limit": 12}, plot=rules)
        self.assertEqual([sorted(i["room_ref"][1] for i in found if "room_ref" in i) for found in asked],
                         [["apt-A-bed1", "apt-B-bed1"]])
        # Its fourth storey of flats has one stair where the review asks for two (2026-12-25).
        self.assertEqual([[i["code"] for i in found if "room_ref" not in i] for found in asked], [["EXIT_COUNT"]])
        lifts = cores(out, "elevator")
        self.assertEqual(len({tuple(r) for r in lifts.values()}), 1, "the lift stays on one axis on every storey")
        lift = lifts["typical"]
        landing = next(r["rect"] for r in out["floors"]["typical"]["rooms"] if r["id"] == "landing-typ")
        self.assertAlmostEqual(lift[1] + lift[3], landing[1], places=6, msg="no gap left")
        kind = dwelling_kind(out, brief, requirements)
        self.assertEqual([i["room_ref"][1] for i in access_issues(out, doors=False, dwelling=kind)
                          if i.get("code") == "RESIDENTIAL_ACCESS_DISCONNECTED"], ["apt-A-bed1", "apt-B-bed1"])
        notes = " ".join(out["meta"].get("assumptions") or [])
        self.assertIn("أُغلقت فجوة صغيرة بين المصعد وما يوصل إليه", notes)
        self.assertNotIn("النواة", notes)
        self.assertIn("0.20 م", notes)


class Moves(unittest.TestCase):
    def storey(self, gap):
        return {"floors": {"t": {"rooms": [
            {"id": "lift", "role": "elevator", "rect": [0, 0, 2, 2], "core_id": "c"},
            {"id": "hall", "role": "lobby", "rect": [0, 2 + gap, 6, 2]}]}},
            "levels": [{"id": "L0", "index": 0, "template": "t"}]}

    def test_a_gap_up_to_the_limit_offers_a_shift_and_a_lengthening(self):
        moves = G._core_gap_moves(self.storey(0.25), "t", "lift")
        self.assertEqual([(m[0], m[1]) for m in moves], [([0, 0.25, 2, 2], "shift"), ([0, 0, 2, 2.25], "grow")])

    def test_a_wider_gap_or_a_room_that_is_not_a_core_is_left(self):
        self.assertEqual(G._core_gap_moves(self.storey(0.35), "t", "lift"), [])
        self.assertEqual(G._core_gap_moves(self.storey(0.2), "t", "hall"), [])

    def test_the_core_moves_on_every_storey_it_stands_alike(self):
        b = self.storey(0.2)
        b["floors"]["u"] = copy.deepcopy(b["floors"]["t"])
        b["levels"].append({"id": "L1", "index": 1, "template": "u"})
        moved = G._with_core_rect(b, "u", "lift", [0, 0.2, 2, 2])
        self.assertEqual(cores(moved, "elevator"), {"t": [0, 0.2, 2, 2], "u": [0, 0.2, 2, 2]})
        b["floors"]["t"]["rooms"].append({"id": "shaft", "role": "storage", "rect": [0, 2.0, 2, 0.2]})
        self.assertIsNone(G._with_core_rect(b, "u", "lift", [0, 0.2, 2, 2]), "never over another room")


if __name__ == "__main__":
    unittest.main(verbosity=2)
