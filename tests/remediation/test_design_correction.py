"""A new design that its review still blocks is corrected once before it is saved (24 Dec 2026).

A flat came out with a bedroom that did not reach the hall: a sound plan with one wrong
wall, which its owner could not approve. No provider call is made here.
"""
import copy
import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]
import acs_design_correct as CORRECT
import acs_openai as OA
import acs_openai_design as OD
import acs_self_heal as SH
import acs_workspace_service as S
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanError, PlanWorkspace
import test_room_behind_a_wc as villa_fixture

BRIEF = "فيلا دورين وأربع غرف نوم"
LIVABLE = json.loads((villa_fixture.FIXTURES / "villa_livable.json").read_text(encoding="utf-8"))["model"]


def room(model, rid, floor="upper"):
    return next(r for r in model["floors"][floor]["rooms"] if r["id"] == rid)


def cut_off():
    """The villa with bedroom 4 drawn a metre short of the hall: no way in, and a strip of
    floor nobody uses. No free step moves a bedroom's wall."""
    model = copy.deepcopy(LIVABLE)
    room(model, "bedroom_4")["rect"] = [5.5, 14.25, 2.5, 4.75]
    return model


FIX = {"edit": {"floors": {"upper": {"rooms": [{"id": "bedroom_4", "rect": [5.5, 14.25, 3.5, 4.75]}]}}}}


class Gate(unittest.TestCase):
    def setUp(self):
        self.ws = PlanWorkspace(existing_geometry_verifier)
        first = self.ws.propose(cut_off(), brief=BRIEF, requirements=[], expected_head=None, note="تصميم")
        self.first, self.report, self.blocking = S.review_gate(self.ws, first, [], BRIEF, "تصميم", repair=True)
        self.assertTrue(self.blocking, "the free repairs do not move a bedroom's wall")

    def gate(self, correct):
        return S.correction_gate(self.ws, self.first, self.report, self.blocking, [], BRIEF, "تصميم", correct)

    def reply(self, change):
        def correct(model, findings):
            self.findings = findings
            held, self.rules, self.prompt = CORRECT.request(model, findings, BRIEF)
            return CORRECT.result(held, json.dumps(change, ensure_ascii=False))
        return correct

    def stands(self, correct):
        revision, _, left = self.gate(correct)
        self.assertEqual((revision.id, self.ws.head, len(left)), (self.first.id, self.first.id, len(self.blocking)))

    def test_the_corrected_design_is_kept_and_says_what_changed(self):
        revision, report, left = self.gate(self.reply(FIX))
        self.assertEqual(S.correctable(revision, report), [])
        # What is left is his own step: these tests confirm no program.
        self.assertEqual(([i["code"] for i in left], self.ws.head), (["PROGRAM_NOT_CONFIRMED"], revision.id))
        self.assertNotEqual(revision.id, self.first.id)
        self.assertEqual(revision.parent_id, self.first.parent_id, "one version, not two")
        rows = [r for r in SH.view_rows(revision.model) if r["rule"] == SH.RULES[CORRECT.STEP]]
        self.assertTrue(rows)
        self.assertEqual({r["state"] for r in rows}, {"صُحّح"})
        self.assertTrue(any("غرفة نوم ٤" in r["text"] for r in rows), rows)
        self.assertTrue(all(r["asked"] for r in rows), "the page never calls it a free step without AI")
        # Everything the correction did not name is as the designer drew it.
        for rid in ("master_bedroom", "bath_2", "upper_living"):
            self.assertEqual(room(revision.model, rid), room(self.first.model, rid))
        print("PASS: the bedroom reaches the hall again, one version is kept, and the record says what changed")

    def test_the_request_names_the_finding_the_room_and_the_brief(self):
        self.gate(self.reply(FIX))
        self.assertEqual([(f["code"], f["room_ref"]) for f in self.findings],
                         [("RESIDENTIAL_ACCESS_DISCONNECTED", ["upper", "bedroom_4"])])
        self.assertTrue(self.findings[0]["message"] and self.findings[0]["message"] in self.prompt)
        self.assertIn("bedroom_4", self.prompt)
        self.assertIn("<brief>\n" + BRIEF + "\n</brief>", self.prompt)
        self.assertIn("لا تضف غرفة ولا تحذف غرفة", self.prompt)
        self.assertIn("\"removed\"", self.prompt.replace("'", '"'))

    def test_no_correction_or_one_that_does_not_help_leaves_the_design_as_it_was(self):
        self.stands(lambda model, findings: None)
        self.stands(self.reply({"edit": {"floors": {"upper": {"rooms": [{"id": "bedroom_4", "wall_color": "#FFFFFF"}]}}}}))

        def broken(model, findings):
            model = copy.deepcopy(LIVABLE)
            room(model, "bedroom_4")["rect"] = [5.5, 9.5, 3.5, 9.5]       # over bedroom 3
            return model
        self.stands(broken)
        self.stands(lambda model, findings: {"floors": None})
        held, _, _ = CORRECT.request(self.first.model, S.correctable(self.first, self.report), BRIEF)
        for same in ({"edit": {}}, {"edit": {"floors": {"upper": {"rooms": [{"id": "bedroom_4"}]}}}}):
            self.assertIsNone(CORRECT.result(held, json.dumps(same)), "nothing changed: no second reading is paid for")
        print("PASS: a correction that does not help never replaces the paid design")

    def test_a_reply_that_changes_the_building_itself_is_refused(self):
        rooms = lambda *r: {"edit": {"floors": {"upper": {"rooms": list(r)}}}}
        for name, change in {
            "a room removed": dict(FIX, removed=[{"floor": "upper", "room": "linen_store"}]),
            "a room added": rooms({"id": "extra", "name": "مخزن", "role": "storage", "rect": [5.5, 19, 3, 3]}),
            "a room renamed": rooms({"id": "bedroom_4", "name": "مخزن", "role": "storage"}),
            "a room cut to a strip": rooms({"id": "bedroom_4", "rect": [5.5, 14.25, 3.5, 1.5]}),
            "another plot": {"edit": {"site": {"w": 99}}},
            "a garden taken off the land": {"edit": dict(FIX["edit"], site={"features": []})},
            "a lower storey": {"edit": dict(FIX["edit"], floor_height=2.8, wall_h=2.6)},
            "thinner walls": {"edit": dict(FIX["edit"], wall_t=.1)},
            "a whole plan that approves itself": dict(copy.deepcopy(LIVABLE), engineer_approved=True),
            "an approval beside the change": {"edit": dict(FIX["edit"], approval={"by": "x"})},
            "not a change": {"x": 1},
        }.items():
            with self.subTest(name):
                self.stands(self.reply(change))
        held, _, _ = CORRECT.request(self.first.model, [], BRIEF)
        self.assertIsNone(CORRECT.result(held, "not json"))

    def test_the_automatic_roof_follows_the_room_that_moved(self):
        import acs_roof
        plain = cut_off()
        plain["levels"] = [v for v in plain["levels"] if v.get("kind") != "roof"]
        plain["floors"].pop("roof", None)
        self.ws = PlanWorkspace(existing_geometry_verifier)
        first = self.ws.propose(acs_roof.with_default_roof(plain)[0], brief=BRIEF, requirements=[], expected_head=None, note="تصميم")
        self.first, self.report, self.blocking = S.review_gate(self.ws, first, [], BRIEF, "تصميم", repair=True)
        cover = lambda model: room(model, "roof_bedroom_4", "roof")["rect"]
        self.assertEqual(cover(self.first.model), [5.5, 14.25, 2.5, 4.75])
        revision, _, _ = self.gate(self.reply(FIX))
        self.assertEqual(cover(revision.model), [5.5, 14.25, 3.5, 4.75], "no strip of the bedroom is left open to the sky")
        self.assertFalse(any("سطح" in r["text"] for r in SH.view_rows(revision.model)), "the roof is ACS's own, not a correction")

    def test_a_room_whose_size_the_owner_stated_keeps_it(self):
        with patch.object(SH, "_stated_rooms", return_value={("upper", "bedroom_4")}):
            self.stands(self.reply(FIX))
        with patch.object(SH, "_stated_rooms", return_value={("upper", "bedroom_3")}):
            self.assertNotEqual(self.gate(self.reply(FIX))[0].id, self.first.id, "the room beside it may be corrected")

    def test_only_what_a_new_plan_can_settle_is_sent(self):
        his = [{"code": "PROGRAM_NOT_CONFIRMED", "requirement_id": None},
               {"code": "REQUIREMENT_MISMATCH", "requirement_id": "r1", "message": "طلبت خمس غرف، وفي التصميم أربع."},
               {"code": "ROOM_WITHOUT_WINDOW", "message": "غرفة بلا نافذة", "accept": "no_window"}]
        land = [{"code": code, "message": "على الأرض"} for code in ("SITE_ITEM_OVERLAP", "GATE_OVERLAP", "PLOT_PARKING_SHORTFALL")]
        walls = {"code": "ROOM_OVERLAP", "path": ["upper", "bedroom_3", "bedroom_4"]}
        with patch.object(S, "blocking_issues", return_value=his + land + [walls]):
            [only] = S.correctable(self.first, self.report)
        self.assertEqual(only["message"], S.GEOMETRY_MESSAGES["ROOM_OVERLAP"] + " (upper، bedroom_3، bedroom_4)")


class Paid(unittest.TestCase):
    """The request itself: one at most, inside the design's own limit, and counted."""
    def setUp(self):
        self.row = {"id": "11111111-1111-4111-8111-111111111111", "project_id": "p", "created_by": "a",
                    "resume_command": {"brief": BRIEF}, "checkpoint": {"cost_cents": 50.0}, "provider_calls": 1}
        self.store = Mock(patience_s=0)
        self.store._request.side_effect = lambda *a, **k: [{"id": self.row["id"]}]
        self.findings = [{"code": "RESIDENTIAL_ACCESS_DISCONNECTED", "room_ref": ["upper", "bedroom_4"],
                          "message": "[upper/bedroom_4] لا يُوصل إليها إلا عبر غرفة نوم"}]

    def ask(self, reply, started=None):
        _, correct, spent = OD._follow_ups(self.store, self.row, time.monotonic() if started is None else started)
        with patch.object(OA, "respond", side_effect=[reply]) as paid:
            out = correct(cut_off(), self.findings)
        return out, spent["cents"], paid

    def test_its_cost_joins_the_designs(self):
        out, cents, paid = self.ask(OA.Result(json.dumps(FIX), 20_000, 3_000, "end_turn"))
        self.assertEqual(room(out, "bedroom_4")["rect"], [5.5, 14.25, 3.5, 4.75])
        self.assertEqual(cents, 28.0)
        self.assertEqual((self.row["checkpoint"]["cost_cents"], self.row["provider_calls"]), (78.0, 2))
        self.assertEqual(self.row["checkpoint"]["correction"],
                         {"findings": 1, "stop": "end_turn", "cost_cents": 28.0, "input_tokens": 20_000, "output_tokens": 3_000})
        body, limit = paid.call_args.args
        self.assertEqual((body["max_output_tokens"], limit), (CORRECT.OUTPUT_TOKENS, CORRECT.TIMEOUT_S))

    def test_a_refusal_costs_nothing_and_an_unknown_end_is_counted_in_full(self):
        out, cents, _ = self.ask(OA.Unavailable("http_429"))
        self.assertEqual((out, cents, self.row["provider_calls"]), (None, 0, 1))
        out, cents, _ = self.ask(OA.Interrupted())
        self.assertIsNone(out)
        self.assertGreaterEqual(cents, CORRECT.OUTPUT_TOKENS * OA.OUTPUT_USD_M / 10000)
        self.assertEqual(self.row["checkpoint"]["cost_cents"], 50.0 + cents)

    def test_a_fault_in_the_correction_never_loses_the_design(self):
        with patch.object(CORRECT, "request", side_effect=RuntimeError):
            out, cents, paid = self.ask(OA.Result("{}", 1, 1, "end_turn"))
        self.assertEqual((out, cents, paid.called), (None, 0, False))

    def test_a_cut_reply_is_paid_and_not_used(self):
        out, cents, _ = self.ask(OA.Result("", 20_000, CORRECT.OUTPUT_TOKENS, "max_tokens"))
        self.assertEqual((out, cents), (None, (20_000 * OA.INPUT_USD_M + CORRECT.OUTPUT_TOKENS * OA.OUTPUT_USD_M) / 10000))

    def test_it_never_passes_the_designs_limit_or_the_jobs_time(self):
        self.row["checkpoint"]["cost_cents"] = OA.DESIGN_LIMIT_CENTS - 60
        _, _, paid = self.ask(OA.Result("{}", 1, 1, "end_turn"))
        if paid.called:
            body = paid.call_args.args[0]
            most = (len(OA.encode(body)) * OA.INPUT_USD_M + body["max_output_tokens"] * OA.OUTPUT_USD_M) / 10000
            self.assertLessEqual(self.row["checkpoint"]["cost_cents"] - 0.0048 + most, OA.DESIGN_LIMIT_CENTS + .01)
        self.row["checkpoint"]["cost_cents"] = OA.DESIGN_LIMIT_CENTS - 5
        self.assertFalse(self.ask(OA.Result("{}", 1, 1, "end_turn"))[2].called)
        self.row["checkpoint"]["cost_cents"] = 50.0
        late = time.monotonic() - (OD.MAX_AGE - CORRECT.TIMEOUT_S - OD.FINISH_S + 1)
        self.assertFalse(self.ask(OA.Result("{}", 1, 1, "end_turn"), started=late)[2].called)
        self.row["resume_command"]["openai_max_cents"] = 80
        self.assertFalse(self.ask(OA.Result("{}", 1, 1, "end_turn"))[2].called)

    def test_a_server_being_replaced_saves_the_design_first(self):
        import acs_workspace_http as HOST
        self.addCleanup(HOST.reset_drain)
        HOST.begin_drain("test")
        self.assertFalse(self.ask(OA.Result("{}", 1, 1, "end_turn"))[2].called)
        # One already asked ends, with its saving, inside what a shutdown waits for.
        self.assertLessEqual(CORRECT.TIMEOUT_S + 30, HOST.SHUTDOWN_GRACE_S)

    def test_a_cost_that_could_not_be_written_is_in_the_next_write(self):
        self.store._request.side_effect = PlanError("STORE_UNAVAILABLE", "x")
        with patch.object(OD.time, "sleep"):
            out, cents, _ = self.ask(OA.Result(json.dumps(FIX), 20_000, 3_000, "end_turn"))
        self.assertTrue(out)
        self.assertEqual((cents, self.row["checkpoint"]["cost_cents"], self.row["provider_calls"]), (28.0, 78.0, 2))

    def test_the_hold_is_settled_once_at_the_whole_sum(self):
        body = json.dumps({"program": {}, "building": LIVABLE, "report": "مقترح"})
        settled = []

        def admit(store, project, actor, row, building, correct=None, judge=None):
            self.assertEqual(settled, [], "still held while a correction may be asked for")
            correct(cut_off(), self.findings)
            return "plan_saved"
        with patch.object(OA, "respond", side_effect=[OA.Result(body, 1000, 1000, "end_turn"),
                                                      OA.Result(json.dumps(FIX), 1000, 1000, "end_turn")]) as paid, \
                patch.object(OD.DW, "admit", admit), patch.object(OD, "_finish"), \
                patch.object(OD.DW, "_settle", side_effect=lambda store, hold, cents: settled.append(cents)), \
                patch.object(OD, "_render", side_effect=lambda *a: self.assertEqual(settled, [9.6]) or {}):
            OD._run(self.store, self.row, {}, None)
        self.assertEqual((paid.call_count, settled), (2, [9.6]))
        self.assertAlmostEqual(self.row["checkpoint"]["cost_cents"], 9.6)
        # An admission that fails still settles what was paid, once.
        settled.clear()
        with patch.object(OA, "respond", side_effect=[OA.Result(body, 1000, 1000, "end_turn")]), \
                patch.object(OD.DW, "admit", side_effect=PlanError("STALE_REVISION", "x")), patch.object(OD, "_finish"), \
                patch.object(OD.DW, "_settle", side_effect=lambda store, hold, cents: settled.append(cents)):
            OD._run(self.store, self.row, {}, None)
        self.assertEqual(settled, [4.8])


if __name__ == "__main__":
    unittest.main()
