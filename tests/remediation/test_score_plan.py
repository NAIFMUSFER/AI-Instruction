"""FB-03: the scoring tool for the generation tests (tools/score_plan.py) on stored plans.

The plans are fixtures saved from live generations and the plans study; their stated
sizes are known, so the clear-size accuracy is known: the villa of job cb1d63bc keeps
its kitchen 4 × 3.5 and hall 6 × 5 exactly; the owner's villa of 2026-12-01 was drawn
on wall centrelines, so every stated clear size is 0.20 m short on both sides.

No network and no provider: the review, the brief check and the measures are local.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_score_plan.py
"""
from __future__ import annotations

import copy
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("ACS_ENV", "test")

import score_plan as S  # noqa: E402

FIXTURES = ROOT / "tests" / "remediation" / "fixtures"
VILLA = FIXTURES / "villa_cut_off_bedroom.json"           # job cb1d63bc, kitchen 4 × 3.5, hall 6 × 5
OWNER_VILLA = FIXTURES / "brief_check" / "owner_villa.json"
WAREHOUSE = FIXTURES / "brief_check" / "baiti_warehouse.json"
LIVABLE = FIXTURES / "villa_program" / "villa_livable.json"   # no blocking note
STUDY = FIXTURES / "study_182" / "models.json"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def offline(test):
    """Run ``test`` with every socket connection refused: the tool calls nothing."""
    def refuse(*_a, **_k):
        raise AssertionError("the scoring tool opened a network connection")

    def wrapped(self):
        with mock.patch.object(socket.socket, "connect", refuse), \
                mock.patch.object(socket, "create_connection", refuse):
            return test(self)
    wrapped.__name__ = test.__name__
    return wrapped


def room(model, room_id):
    return next(r for f in model["floors"].values() for r in f["rooms"] if r["id"] == room_id)


class ClearSize(unittest.TestCase):
    @offline
    def test_a_plan_that_keeps_its_stated_sizes_scores_every_size_exact(self):
        got = S.score(read(VILLA), brief_id="V01")["clear_size"]
        self.assertEqual((got["rows"], got["exact"], got["exact_or_asked"]), (2, 2, 2))
        self.assertEqual((got["exact_share"], got["exact_or_asked_share"]), (1.0, 1.0))
        kitchen = next(i for i in got["items"] if i["label"] == "مقاس المطبخ")
        self.assertEqual(kitchen["stated"], [4, 3.5])
        self.assertEqual(kitchen["rooms"][0]["size"], [4.0, 3.5])
        self.assertEqual(kitchen["rooms"][0]["diff"], [0.0, 0.0])

    @offline
    def test_a_room_drawn_wider_than_stated_is_not_exact_and_its_difference_is_shown(self):
        doc = read(VILLA)
        room(doc["building"], "kitchen")["rect"][2] += 0.30         # 4.30 clear, stated 4
        got = S.score(doc)
        sizes = got["clear_size"]
        kitchen = next(i for i in sizes["items"] if i["label"] == "مقاس المطبخ")
        self.assertFalse(kitchen["exact"])
        self.assertFalse(kitchen["asked"])
        self.assertEqual(kitchen["rooms"][0]["diff"], [0.3, 0.0])
        self.assertEqual((sizes["exact_share"], sizes["exact_or_asked_share"]), (0.5, 0.5))
        row = next(i for i in got["requirement_match"]["items"] if i["label"] == "مقاس المطبخ")
        self.assertEqual(row["state"], "mismatched")

    @offline
    def test_a_proposed_size_shown_for_the_owner_counts_as_asked(self):
        doc = read(VILLA)
        room(doc["building"], "kitchen")["rect"][2] += 0.30
        row = next(r for r in doc["requirements"] if r.get("label") == "مقاس المطبخ")
        row["proposed"], row["proposed_reason"] = [4.3, 3.5], "لم يتسع الدور"
        got = S.score(doc)
        sizes = got["clear_size"]
        self.assertEqual((sizes["exact_share"], sizes["exact_or_asked_share"]), (0.5, 1.0))
        match = next(i for i in got["requirement_match"]["items"] if i["label"] == "مقاس المطبخ")
        self.assertEqual(match["state"], "asked")

    @offline
    def test_sizes_drawn_on_wall_centrelines_are_short_by_the_wall_on_every_side(self):
        got = S.score(read(OWNER_VILLA))["clear_size"]
        self.assertEqual((got["rows"], got["exact"], got["exact_share"]), (6, 0, 0.0))
        for item in got["items"]:
            for drawn in item["rooms"]:
                self.assertEqual(drawn["diff"], [-0.2, -0.2], item["label"])
                self.assertFalse(drawn["within"])

    def test_the_tolerance_is_the_owners_five_centimetres(self):
        self.assertEqual(S.score(read(VILLA))["clear_size"]["tolerance_m"], 0.05)


class Requirements(unittest.TestCase):
    @offline
    def test_rooms_counts_and_plot_of_the_form_are_scored_with_the_brief_numbers(self):
        got = S.score(read(VILLA))["requirement_match"]
        states = {i["id"]: i["state"] for i in got["items"]}
        self.assertEqual(states["brief-5"], "matched")            # 4 bedrooms
        self.assertEqual(states["brief-6"], "matched")            # 3 bathrooms
        self.assertEqual(states["brief-2"], "matched")            # two storeys
        # The en-suite count waits for the doors: not measurable, not a difference.
        self.assertEqual(states["villa-ensuite_bedroom_count-all"], "not_measurable")
        # «بدون غرفة خادمة» is a requirement too (a negation is a requirement),
        # and the design has no maid room.
        self.assertEqual(states["brief-space-absent"], "matched")
        self.assertEqual(got["rows"], 10)
        self.assertEqual(got["share"], round(9 / 10, 3))

    @offline
    def test_a_stated_number_the_design_misses_and_one_not_compared_are_told_apart(self):
        got = S.score(read(WAREHOUSE))["requirement_match"]
        states = {i["id"]: i["state"] for i in got["items"]}
        self.assertEqual(states["brief-dock-count"], "mismatched")
        self.assertEqual(states["brief-clear-height-m"], "noted")


class Notes(unittest.TestCase):
    @offline
    def test_blocking_codes_are_the_canonical_reviews(self):
        """The same review the plans study pins (test_study_corpus baseline): what stops the plan, and
        what the owner is asked about before he approves."""
        for entry in read(STUDY)["models"]:
            notes = S.score({"model": entry["model"], "brief": entry["brief"]})["notes"]
            self.assertEqual(sorted({*notes["blocking_codes"], *notes["asked_codes"]}), entry["baseline"]["errors"], entry["case"])
            self.assertEqual(sorted(notes["asked_codes"]), entry["baseline"].get("asked", []), entry["case"])
            self.assertEqual(notes["can_approve"], entry["baseline"]["can_approve"], entry["case"])
            self.assertEqual(notes["can_approve"], notes["blocking"] == 0, entry["case"])

    @offline
    def test_advisory_notes_are_counted_with_their_language(self):
        notes = S.score(read(VILLA))["notes"]
        self.assertEqual(notes["advisory"], sum(notes["advisory_codes"].values()))
        self.assertLessEqual(notes["advisory_in_arabic"], notes["advisory_with_text"])
        self.assertEqual(notes["blocking"], sum(notes["blocking_codes"].values()))


class Space(unittest.TestCase):
    def apartments(self):
        entry = next(e for e in read(STUDY)["models"] if e["case"] == "apartments-11")
        return {"model": copy.deepcopy(entry["model"]), "brief": entry["brief"]}

    @offline
    def test_equal_flats_have_no_spread_and_a_smaller_flat_shows_by_how_much(self):
        doc = self.apartments()
        self.assertEqual(S.score(doc)["space"]["flat_area_spread_pct"], 0.0)
        typical = doc["model"]["floors"]["typical"]["rooms"]
        flat = sum(r["rect"][2] * r["rect"][3] for r in typical if r.get("unit_id") == "B")
        for r in typical:
            if r["id"] == "b_laundry":
                r["rect"][3] = 1.0                                      # flat B 2.4 m² smaller
        spread = S.score(doc)["space"]["flat_area_spread_pct"]
        self.assertEqual(spread, round(100 * 2.4 / flat, 1))

    @offline
    def test_the_measures_are_proxies_and_name_their_rooms(self):
        got = S.score(read(VILLA))["space"]
        self.assertIn("proxies", got["note"])
        self.assertEqual(got["storeys"], 2)
        self.assertGreater(got["habitable_rooms"], 0)
        self.assertTrue(got["narrowest_room"]["room"])
        self.assertTrue(0 < got["area_use"] <= 1)
        self.assertTrue(0 <= got["circulation_share"] < 1)


def job(state="SUCCEEDED", revision="rev-1", resume=None, measure=True, repairs=0, cost=0.25, unpriced=0):
    row = {"id": "job-1", "state": state, "revision_id": revision if state == "SUCCEEDED" else None,
           "resume_command": {"job_id": "job-1", "resume_job_id": resume} if resume else {"job_id": "job-1"},
           "progress": {"total": 4, "completed": 4}}
    if measure:
        row["progress"]["measure"] = {
            "v": 1, "requests": 3 + repairs, "cost_usd": cost, "unpriced_requests": unpriced,
            "price_basis": "partial" if unpriced else "list",
            "phases": [{"phase": "UNDERSTANDING", "start": "2026-12-15T10:00:00.00Z", "end": "2026-12-15T10:00:20.00Z"},
                       {"phase": "LAYOUT", "start": "2026-12-15T10:00:20.00Z", "end": "2026-12-15T10:01:30.50Z"},
                       {"phase": "SAVING", "start": "2026-12-15T10:01:30.50Z", "end": "2026-12-15T10:01:31.00Z"}],
            "kinds": {"layout": {"requests": 3}, **({"repair": {"requests": repairs}} if repairs else {})}}
    return row


class Jobs(unittest.TestCase):
    @offline
    def test_a_first_job_that_succeeds_with_no_blocking_note_is_a_first_attempt_success(self):
        got = S.score(read(LIVABLE), jobs=[job(repairs=1)])["jobs"]
        self.assertTrue(got["first_attempt_success"])
        self.assertTrue(got["after_repair_success"])
        self.assertEqual(got["ai_repair_requests"], 1)
        self.assertEqual(got["cost_usd"], 0.25)
        self.assertEqual(got["per_job"][0]["phase_seconds"], {"UNDERSTANDING": 20.0, "LAYOUT": 70.5, "SAVING": 0.5})

    @offline
    def test_a_version_with_a_blocking_note_is_no_success_whatever_the_job_says(self):
        got = S.score(read(VILLA), jobs=[job()])["jobs"]
        self.assertFalse(got["first_attempt_success"])
        self.assertFalse(got["after_repair_success"])

    @offline
    def test_a_failed_first_job_resumed_once_counts_after_repair_only(self):
        got = S.score(read(LIVABLE), jobs=[job("FAILED", cost=0.1), job(resume="job-0", cost=0.2)])["jobs"]
        self.assertFalse(got["first_attempt_success"])
        self.assertTrue(got["after_repair_success"])
        self.assertEqual((got["jobs"], got["resumes"]), (2, 1))
        self.assertEqual(got["cost_usd"], 0.3)

    @offline
    def test_a_job_stored_before_the_measure_says_not_recorded(self):
        got = S.score(read(LIVABLE), jobs=[job(measure=False)])["jobs"]
        self.assertEqual(got["ai_repair_requests"], "not recorded")
        self.assertIsNone(got["cost_usd"])
        self.assertEqual(got["per_job"], ["not recorded"])
        self.assertEqual(got["cost_recorded"], "not fully recorded")

    @offline
    def test_a_job_with_an_unpriced_request_has_no_whole_cost(self):
        whole = S.score(read(LIVABLE), jobs=[job(cost=0.25)])["jobs"]
        self.assertEqual((whole["cost_usd"], whole["cost_recorded"], whole["unpriced_requests"]), (0.25, "full", 0))
        got = S.score(read(LIVABLE), jobs=[job(cost=0.25, unpriced=1)])["jobs"]
        self.assertIsNone(got["cost_usd"], "0.25 is the priced part only, not the job's cost")
        self.assertEqual((got["cost_recorded"], got["unpriced_requests"]), ("not fully recorded", 1))
        self.assertEqual((got["per_job"][0]["cost_usd"], got["per_job"][0]["cost_complete"],
                          got["per_job"][0]["price_basis"]), (0.25, False, "partial"))
        resumed = S.score(read(LIVABLE), jobs=[job("FAILED", cost=0.1, unpriced=2), job(resume="job-0", cost=0.2)])
        self.assertIsNone(resumed["jobs"]["cost_usd"])
        self.assertEqual(resumed["jobs"]["unpriced_requests"], 2)
        types = S.by_type([S.score(read(LIVABLE), jobs=[job(cost=0.25)]),
                           S.score(read(LIVABLE), jobs=[job(cost=0.05, unpriced=1)]),
                           S.score(read(LIVABLE), jobs=[job(measure=False)])])["villa"]
        self.assertEqual((types["cost_usd_mean"], types["cost_plans"], types["cost_not_fully_recorded"]),
                         (0.25, 1, 2), "a partial cost never lowers the mean")


class Types(unittest.TestCase):
    def test_the_type_comes_from_the_brief_id_then_the_model(self):
        doc = read(VILLA)
        self.assertEqual(S.score(doc, brief_id="X01")["type"], "conflicting")
        self.assertEqual(S.score(doc, brief_id="U02")["type"], "unusual")
        self.assertEqual(S.score(doc, given_type="hotel", brief_id="V01")["type"], "hotel")
        self.assertEqual(S.score(doc)["type"], "villa")
        self.assertEqual(S.score(read(WAREHOUSE))["type"], "warehouse")
        with self.assertRaises(ValueError):
            S.score(doc, given_type="castle")

    @offline
    def test_a_manifest_is_summed_per_building_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "j.json").write_text(json.dumps(job()), encoding="utf-8")
            (base / "run.json").write_text(json.dumps([
                {"id": "V01", "plan": str(VILLA)},
                {"id": "V02", "plan": str(LIVABLE), "jobs": ["j.json"]},
                {"id": "W01", "plan": str(WAREHOUSE)},
            ]), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(S.main(["--manifest", str(base / "run.json")]), 0)
        got = json.loads(out.getvalue())
        self.assertEqual(sorted(got["by_type"]), ["villa", "warehouse"])
        villa = got["by_type"]["villa"]
        self.assertEqual(villa["plans"], 2)
        self.assertEqual(villa["first_attempt_success"], "1 of 1")
        self.assertEqual(villa["clear_size_rows"], 2)
        self.assertEqual(villa["clear_size_exact_share"], 1.0)
        self.assertEqual([p["id"] for p in got["plans"]], ["V01", "V02", "W01"])

    @offline
    def test_two_runs_print_the_same_bytes(self):
        def run():
            out = io.StringIO()
            with redirect_stdout(out):
                S.main([str(OWNER_VILLA), "--id", "V04", "--type", "villa"])
            return out.getvalue()
        self.assertEqual(run(), run())


if __name__ == "__main__":
    unittest.main()
