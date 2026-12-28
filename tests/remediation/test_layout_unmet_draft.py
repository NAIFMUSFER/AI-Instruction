"""FB-41 (3): a paid layout that keeps hard findings is saved as a blocked draft.

Live, 15 Dec: four quick generations (0d5f, b1a6, ca3d, d800) failed with
PLAN_LAYOUT_INCOMPLETE after their paid calls, and the layouts they paid for were
discarded. Now:

- prepare_layout raises with the layout that has the fewest hard findings
  (``layout``) and those findings (``unmet``: code, room_ref, requirement, plain Arabic
  message, ``deterministic``); a confirmed storey or plot count no repair can change
  buys no repair call;
- the worker keeps that layout as a draft, with its openings while the budget lasts,
  and records the findings on it (meta.acs_layout_unmet); its review blocks it with one
  LAYOUT_UNMET per finding in plain Arabic (a requirement in the owner's words) until
  its rooms are moved;
- the job's receipt keeps the codes and room refs (progress["unmet"]),
  workspace_job_finished logs them, they cross the worker process, and a failed job
  whose finding is deterministic offers no «استئناف».

Offline: the provider is a stand-in, nothing is paid.
"""
import asyncio
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_generation_job as JOBS  # noqa: E402
import acs_residential_generation as G  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_http as H  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_review import PlanError, PlanWorkspace, layout_unmet_issues  # noqa: E402
import fb41_jobs_fixture as F  # noqa: E402

JOB = "99999999-9999-4999-8999-999999999999"


class Provider:
    """A repair that changes nothing, and openings that draw none."""

    def __init__(self):
        self.stages = []

    def __call__(self, msg, **kwargs):
        self.stages.append(kwargs.get("stage"))
        context = json.loads(msg)
        if kwargs.get("stage") == "repair":
            return json.dumps({"floors": context["building"]["floors"]})
        return json.dumps({"rooms": [{"id": i, "doors": [], "windows": []} for i in context["requested_ids"]]})


def rules_of(brief, requirements, plot, option):
    return S.plot_rules({"plot": plot, "brief": brief, "requirements": requirements, "option": option,
                         "building_type": "residential"})


def unnamed_storey():
    """Job b1a6 (2 storeys typed, a roof room drawn above them) whose words name no storey above the two."""
    building, brief, requirements, plot, option = F.job("b1a6")
    assert "وغرفة الشغالة بالسطح" in brief
    return building, brief.replace("وغرفة الشغالة بالسطح", "وغرفة الشغالة بقربها"), requirements, plot, option


def review(building, brief, requirements):
    ws = PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(building, brief=brief, requirements=requirements, expected_head=None, note="FB-41")
    return ws.review(rev.id)


class Layout(unittest.TestCase):
    def setUp(self):
        self.provider = Provider()
        for p in (patch.object(U, "call_llm", self.provider), patch.object(G, "emit", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)

    def run_job(self, name):
        building, brief, requirements, plot, option = F.job(name) if isinstance(name, str) else name
        with self.assertRaises(PlanError) as ctx:
            G.prepare_layout(building, brief, requirements, {"used": 2, "limit": 12},
                             plot=rules_of(brief, requirements, plot, option))
        return ctx.exception

    def test_a_storey_count_no_repair_can_change_buys_no_repair(self):
        failed = self.run_job(unnamed_storey())
        self.assertEqual(failed.code, "PLAN_LAYOUT_INCOMPLETE")
        self.assertEqual(self.provider.stages, [], "no paid repair for a count it cannot change")
        self.assertEqual([(i["code"], i["metric"], i["deterministic"]) for i in failed.unmet],
                         [("REQUIREMENT_MISMATCH", "level_count", True)])
        self.assertIn("عدد الأدوار", failed.unmet[0]["message"])
        self.assertIsInstance(failed.layout, dict)

    def test_two_storeys_and_the_annex_his_words_name_meet_the_count_he_typed(self):
        """Jobs d800 «فيلا من دورين مع ملحق علوي» and b1a6 «ابي فيلا دورين … وغرفة الشغالة بالسطح»: 2 storeys
        confirmed on the page, drawn as the two and the one above them he wrote about."""
        for name in ("d800", "b1a6"):
            with self.subTest(job=name):
                building, brief, requirements, plot, option = F.job(name)
                self.assertEqual(([r["expected"] for r in requirements if r["metric"] == "level_count"], len(building["levels"])), ([2], 3))
                self.assertNotIn("brief-2", {i.get("requirement_id") for i in review(building, brief, requirements)["issues"]})
                G.prepare_layout(building, brief, requirements, {"used": 2, "limit": 12}, plot=rules_of(brief, requirements, plot, option))

    def test_the_layout_with_the_fewest_findings_is_kept_with_them(self):
        failed = self.run_job("ca3d")
        self.assertEqual(self.provider.stages, ["repair"])
        self.assertEqual({i["code"] for i in failed.unmet}, {"RESIDENTIAL_ACCESS_DISCONNECTED"})
        self.assertIn(["typical", "bedroom_master"], [i.get("room_ref") for i in failed.unmet])
        self.assertFalse(any(i["deterministic"] for i in failed.unmet), "a repair could have joined them")


class Draft(unittest.TestCase):
    def setUp(self):
        self.provider = Provider()
        p = patch.object(U, "call_llm", self.provider)
        p.start()
        self.addCleanup(p.stop)

    def draft(self, name):
        building, brief, requirements, plot, option = F.job(name) if isinstance(name, str) else name
        out = S.generate_plan_candidate(brief, requirements, option or "A", 12, plot=plot, building_type="residential",
                                        resume={"kind": "layout", "building": building})
        return out["building"], brief, requirements

    def test_the_paid_layout_is_saved_as_a_draft_its_review_blocks_naming_each_finding(self):
        building, brief, requirements = self.draft("ca3d")
        kept = building["meta"]["acs_layout_unmet"]["findings"]
        self.assertEqual(len(kept), 7)
        self.assertTrue(any("مسودة غير قابلة للاعتماد" in a for a in building["meta"]["assumptions"]))
        result = review(building, brief, requirements)
        self.assertFalse(result["can_approve"])
        unmet = [i for i in result["issues"] if i["code"] == "LAYOUT_UNMET"]
        self.assertEqual(len(unmet), 7)
        self.assertTrue(all(i["severity"] == "error" for i in unmet))
        self.assertIn("«غرفة النوم الرئيسية» في الدور العلوي", " ".join(i["message"] for i in unmet))
        self.assertFalse(any("[typical/" in i["message"] for i in unmet), "no internal ids in his text")

    def test_a_room_the_plan_checks_name_inside_their_words_is_named_to_him(self):
        # Two rooms over each other: the check writes its room as «[storey/room]» and keeps no
        # other reference; he read «يتداخل مع «الصالة»» without which room does.
        rooms = [{"id": "a", "name": "المجلس", "role": "majlis", "rect": [0, 0, 5, 5]},
                 {"id": "b", "name": "الصالة", "role": "living", "rect": [3, 0, 5, 5]}]
        building = {"site": {"w": 20, "d": 20}, "floors": {"ground": {"rooms": rooms}}, "meta": {},
                    "levels": [{"index": 0, "name": "الدور الأرضي", "template": "ground"}]}
        kept = G.unmet_findings([{"code": "ROOM_OVERLAP", "message": "[ground/a] يتداخل مع «الصالة» — أزِح أحدهما أو صغّره."},
                                 {"code": "ADDITIONAL_ISSUES_OMITTED", "message": "في المخطط ملاحظات أخرى"}], [])
        self.assertEqual([i.get("room_ref") for i in kept], [["ground", "a"], None])
        said = layout_unmet_issues(G.unmet_stamp(building, kept), [])
        self.assertIn("«المجلس» في الدور الأرضي: يتداخل مع «الصالة»", said[0]["message"])

    def test_a_requirement_is_named_in_his_own_words(self):
        building, brief, requirements = self.draft(unnamed_storey())
        self.assertNotIn("repair", self.provider.stages)
        unmet = [i for i in review(building, brief, requirements)["issues"] if i["code"] == "LAYOUT_UNMET"]
        self.assertEqual(len(unmet), 1)
        self.assertIn("لم يتحقق ما طلبته «دورين»", unmet[0]["message"])

    def test_once_its_rooms_move_the_review_measures_it_afresh(self):
        building, brief, requirements = self.draft("ca3d")
        moved = copy.deepcopy(building)
        room = moved["floors"]["typical"]["rooms"][0]
        room["rect"] = [room["rect"][0], room["rect"][1], room["rect"][2] - 0.1, room["rect"][3]]
        self.assertEqual([i for i in review(moved, brief, requirements)["issues"] if i["code"] == "LAYOUT_UNMET"], [])


class Saved(unittest.TestCase):
    """Through generate_and_save: the default roof, stairs and shapes ACS adds on saving
    leave the kept findings standing, and the version is saved, viewable and blocked."""

    def test_the_saved_version_is_a_blocked_draft_and_the_receipt_gets_the_findings(self):
        from test_connected_workspace import ACTOR, PROJECT, Runner, WorkspaceLifecycle
        with patch.object(U, "call_llm", Provider()):
            building, brief, requirements, plot, option = F.job("ca3d")
            draft = S.generate_plan_candidate(brief, requirements, option or "A", 12, plot=plot,
                                              building_type="residential",
                                              resume={"kind": "layout", "building": building})["building"]
        events = []
        fixture = WorkspaceLifecycle()
        fixture.setUp()
        try:
            # FB-15: reviewed before it ends, the kept draft ends «needs repair», saved.
            with self.assertRaises(S.PlanNeedsRepair) as needs:
                S.generate_and_save(fixture.store, PROJECT, ACTOR, {
                    "action": "generate", "job_id": JOB, "brief": brief, "requirements": requirements,
                    "option": option or "A", "confirmed": True, "max_provider_calls": 12, "expected_head": None,
                    "plot": plot, "building_type": "residential"}, runner=Runner(draft), on_progress=events.append)
            view = S.view(fixture.store, PROJECT, ACTOR)
            self.assertEqual(view["revision_id"], needs.exception.revision_id)
            blocking = needs.exception.blocking
        finally:
            fixture.tearDown()
        unmet = [f for f in view["review_findings"] if f["code"] == "LAYOUT_UNMET"]
        self.assertEqual(len(unmet), 7)
        # FB-15: the card's list names each kind of finding first, and the total is kept.
        self.assertIn("LAYOUT_UNMET", {b["code"] for b in blocking})
        held = [b for b in blocking if not b.get("asked")]
        self.assertEqual(len(held), S.BLOCKING_SHOWN)
        # A difference from his words has its own place after them: it does not stop the approval.
        self.assertEqual(blocking[:len(held)], held)
        self.assertGreater(needs.exception.total, len(blocking))
        self.assertFalse(view.get("can_approve", (view.get("review") or {}).get("can_approve")))
        [sent] = [e["unmet"] for e in events if "unmet" in e]
        self.assertEqual({i["code"] for i in sent}, {"RESIDENTIAL_ACCESS_DISCONNECTED"})


class Receipt(unittest.TestCase):
    class Store:
        def __init__(self):
            self.patches = []

        def _request(self, method, path, payload=None, **kwargs):
            self.patches.append(copy.deepcopy(payload))

    class Log:
        def __init__(self):
            self.events = []

        def info(self, event, **fields):
            self.events.append((event, fields))
        warn = error = info

    UNMET = [{"code": "REQUIREMENT_MISMATCH", "requirement_id": "brief-0", "metric": "level_count",
              "message": "عدد الأدوار: طلبتَ 2، وفي التصميم 3.", "deterministic": True},
             {"code": "RESIDENTIAL_ACCESS_DISCONNECTED", "room_ref": ["typical", "bedroom_2"], "deterministic": False}]

    def finish(self, generate):
        store, log = self.Store(), self.Log()
        with patch.object(H.SERVICE, "generate_and_save", generate), patch.object(H, "LOG", log):
            asyncio.run(H.WorkspaceMiddleware(None)._finish(store, "p", "a", {"action": "generate", "job_id": JOB}))
        receipt = next(p for p in reversed(store.patches) if "state" in p)
        finished = next(f for e, f in log.events if e == "workspace_job_finished")
        return receipt, finished

    def test_a_kept_draft_keeps_its_codes_and_room_refs_and_logs_them(self):
        def generate(store, project_id, actor_id, command, *, on_progress=None):
            on_progress({"unmet": self.UNMET})
            return "rev-draft"
        receipt, finished = self.finish(generate)
        self.assertEqual(receipt["state"], "SUCCEEDED")
        self.assertEqual([i["code"] for i in receipt["progress"]["unmet"]],
                         ["REQUIREMENT_MISMATCH", "RESIDENTIAL_ACCESS_DISCONNECTED"])
        self.assertNotIn("message", receipt["progress"]["unmet"][0], "codes and refs, not texts")
        self.assertEqual((finished["unmet_codes"], finished["unmet_rooms"], finished["unmet_deterministic"]),
                         (["REQUIREMENT_MISMATCH", "RESIDENTIAL_ACCESS_DISCONNECTED"], ["typical/bedroom_2"], True))

    def test_a_failed_job_keeps_them_too_and_offers_no_resume_for_a_deterministic_one(self):
        def generate(store, project_id, actor_id, command, *, on_progress=None):
            failed = PlanError("PLAN_LAYOUT_INCOMPLETE", "لم يجتز توزيع الغرف الفحص.")
            failed.unmet = self.UNMET
            raise failed
        receipt, finished = self.finish(generate)
        self.assertEqual((receipt["state"], receipt["error_code"]), ("FAILED", "PLAN_LAYOUT_INCOMPLETE"))
        self.assertEqual(finished["unmet_codes"], ["REQUIREMENT_MISMATCH", "RESIDENTIAL_ACCESS_DISCONNECTED"])
        row = dict(receipt, id=JOB, checkpoint={"kind": "start"}, provider_calls=3,
                   resume_command={"action": "generate"})
        view = H._job_view(row)["job"]
        self.assertEqual((view["can_resume"], view["error_message"]), (False, H.UNMET_DETERMINISTIC_MESSAGE))
        row["progress"]["unmet"] = [i for i in receipt["progress"]["unmet"] if not i["deterministic"]]
        self.assertTrue(H._job_view(row)["job"]["can_resume"], "a finding a repair can clear still resumes")

    def test_they_cross_the_worker_process(self):
        failed = PlanError("PLAN_LAYOUT_INCOMPLETE", "x")
        failed.unmet = self.UNMET
        with self.assertRaises(PlanError) as ctx:
            JOBS._reraise_classified(JOBS._classified_payload(failed))
        self.assertEqual([i["code"] for i in ctx.exception.unmet], ["REQUIREMENT_MISMATCH", "RESIDENTIAL_ACCESS_DISCONNECTED"])
        self.assertNotIn("message", ctx.exception.unmet[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
