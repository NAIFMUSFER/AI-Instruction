#!/usr/bin/env python3
"""The whole journey of a member's design on each text service, rehearsed offline.

The first text service went live on 19 December tested on the design request alone; six
corrections followed in six days, for what comes after it: the written edit, the size of a
real building, the drawings, the messages. Here one stored building goes the whole way as a
member takes it, once for flats on one service and once for a villa on the other:

  the signed-in request → the paid reply → the free repairs and the review → the saved
  version → the drawings, drawn → the list of files and a file opened → a written edit
  answered with its changed part → the second version → its approved files.

Only what is outside ACS is a stand-in: the two services' replies, the bucket (a dict) and
the database (SQLite). Nothing in between is patched; a step that breaks breaks this.
"""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]
import acs_anthropic_text as AT  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_generation_job as JOBS  # noqa: E402
import acs_openai as OA  # noqa: E402
import acs_openai_design as OD  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from plan_determinism import _force_approve  # noqa: E402
import test_designer_workspace as fixture  # noqa: E402

WORKSPACE, ADMIT = S.workspace, DW.admit                     # as they are, before the fixture's stand-ins
PLANS = HERE / "fixtures" / "designer"
FILES = {"building.json", "program.json", "report.md", "checks.json", "plans.pdf", "plans.dxf", "model.glb"}
OUTSIDE = {"view_1.png", "view_2.png", "view_3.png"}


class Rehearsal(unittest.IsolatedAsyncioTestCase):
    design, poll, load = fixture.Http.design, fixture.Http.poll, fixture.Http.load

    def setUp(self):
        fixture.Http.setUp(self)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = SQLitePlanStore(Path(folder.name) / "plans.sqlite3")
        db.create_project(fixture.PROJECT, owner_id=fixture.ACTOR)
        self.plans, self.bucket = SQLitePlanStoreAdapter(db), {}

        def bucket(store, method, name, raw=None, media=None):
            if method == "POST":
                self.bucket[name] = raw
            if name not in self.bucket:
                raise DW.StoredMissing()
            return self.bucket[name]
        for p in (patch.object(S, "workspace", lambda store, project, actor: WORKSPACE(self.plans, project, actor)),
                  patch.object(DW, "admit", lambda store, *a, **k: ADMIT(self.plans, *a, **k)),
                  patch.object(DW, "object_request", bucket),
                  patch.object(OA, "enabled", return_value=True), patch.object(AT, "enabled", return_value=True)):
            p.start()
            self.addCleanup(p.stop)

    async def ask(self, **body):
        return await fixture.call(self.middleware, body)

    async def journey(self, service, stored, brief, edit):
        """``edit``: (what the member writes, the room he means, the change he asks for)."""
        building = json.loads((PLANS / stored).read_text(encoding="utf-8"))
        building["levels"] = [level for level in building["levels"] if not level.get("auto")]    # ACS adds the roof
        building["floors"] = {level["template"]: building["floors"][level["template"]] for level in building["levels"]}
        building["meta"].pop("acs_roof", None)
        asked = []

        def respond(body, *more, **_):
            asked.append(body)
            if len(asked) > 1:                    # what may follow the design is a wish, never a condition
                raise OA.Unavailable("http_429")
            return service.Result(json.dumps({"program": {}, "building": building, "report": "تصميم مقترح."},
                                             ensure_ascii=False), 12000, 34000, "end_turn")
        other = OA if service is AT else AT
        with patch.object(service, "respond", respond), patch.object(other, "respond", side_effect=AssertionError):
            status, body = await self.design(brief=brief)
            self.assertEqual(status, 202, body)
            for _ in range(1200):
                await asyncio.sleep(.1)
                row = self.table.rows[fixture.JOB]
                if row["state"] != "RUNNING":
                    break
        self.assertEqual((row["state"], row.get("error_code")), ("SUCCEEDED", None))
        self.assertFalse(row["checkpoint"].get("files_error"), "the drawings were drawn")
        self.assertEqual(self.api.sent, [], "no third service was asked")

        # What the page shows: the state, every file by name, and nothing that failed unsaid.
        status, body = await self.poll()
        self.assertEqual((status, body["job"]["state"]), (200, "SUCCEEDED"), body)
        status, body = await self.ask(action="designer_files", job_id=fixture.JOB)
        self.assertEqual(status, 200, body)
        listed = {f["filename"]: f for f in body["files"]}
        self.assertGreaterEqual(set(listed), FILES)
        pictures = {name for name in listed if name.endswith(".png")}
        self.assertTrue(OUTSIDE <= pictures or any("الصور الخارجية" in line for line in body["notices"]),
                        "the outside pictures, or a line where he looks that says they are missing")
        self.assertTrue([name for name in pictures if name.startswith("plan_")], pictures)
        for name in ("plans.pdf", "model.glb"):
            title, raw = DW.file(fixture.PROJECT, row, listed[name]["file_id"], None, self.plans)
            self.assertEqual((title, raw[:4]), (name, b"%PDF" if name.endswith("pdf") else b"glTF"))

        # The saved version is the drawn one, with the member's review.
        first = row["revision_id"]
        ws = S.workspace(None, fixture.PROJECT, fixture.ACTOR)
        self.assertEqual(ws.head, first)
        before = ws.get(first).model
        self.assertEqual(json.loads(self.bucket[DW.object_name(fixture.PROJECT, fixture.JOB,
                                                               listed["building.json"]["file_id"])]), before)

        # He writes one change; the service answers with that part alone.
        words, room_id, change = edit
        floor = next(f for f, held in before["floors"].items() if any(r["id"] == room_id for r in held["rooms"]))
        reply = json.dumps({"edit": {"floors": {floor: {"rooms": [dict(id=room_id, **change)]}}}}, ensure_ascii=False)
        env = {"ACS_LLM_PROVIDER": "anthropic", "ACS_LLM_API_KEY": "sk-" + "a" * 32}
        with patch("acs_generation_job.default_runner", return_value=JOBS.JobRunner(executor="thread")), \
                patch.object(OA, "respond", side_effect=[OA.Result(reply, 40000, 400, "end_turn")]), \
                patch.dict(os.environ, env):
            second = S.chat_and_save(self.plans, fixture.PROJECT, fixture.ACTOR, {
                "action": "chat_edit", "job_id": "66666666-6666-4666-8666-666666666666", "expected_head": first,
                "confirmed": True, "max_provider_calls": 3, "notes": [{"text": words}]})
        ws = S.workspace(None, fixture.PROJECT, fixture.ACTOR)
        after = ws.get(second).model
        rooms = lambda model: {(f, r["id"]): r for f, held in model["floors"].items() for r in held["rooms"]}
        self.assertEqual({key: rooms(after)[floor, room_id][key] for key in change}, change)
        self.assertEqual({key for key, r in rooms(after).items() if r != rooms(before).get(key)}, {(floor, room_id)},
                         "nothing else moved")

        # Every file of the version he approves.
        _force_approve(ws, second)
        with patch.object(S, "workspace", lambda *a: ws):
            for kind in ("svg", "dxf", "pdf", "ifc", "gltf"):
                command = {"action": "artifact", "revision_id": second, "format": kind, **({"level_index": 0} if kind in ("svg", "dxf") else {})}
                self.assertTrue(S.artifact(None, fixture.PROJECT, fixture.ACTOR, command)["data_base64"], kind)

    def test_what_the_drawings_leave_out_is_said_beside_the_files(self):
        """It was written in the checks file alone, which only an engineer opens."""
        left_out = "لم نتمكن من رسم الصور الخارجية لهذا التصميم. افتح المجسّم لترى المبنى من الخارج."
        doors = ["لم ندرج في الرسم باب «باب» في غرفة %d: لا يوجد جدار بعرضه كاملًا." % n for n in range(5)]
        checks = {"checks": [{"module": "acs_designer_draw", "function": "openings", "blocking": [], "advisory": [left_out] + doors},
                             {"module": "acs_validate", "blocking": [], "advisory": ["ملاحظة مراجعة"]}]}
        files = {"checks.json": OA.encode(checks), "report.md": "تقرير".encode()}
        review = DW.audit_files({"floors": {}, "levels": []}, lambda name, limit: files.get(name), True, fixture.JOB)
        self.assertEqual(DW.review_notes(review), [left_out] + doors[:2] + [
            "نواقص أخرى في الرسم عددها 3، وتفصيلها في «ملف الفحوص»."], "the review's own remarks stay in the review")

    async def test_flats_on_the_service_that_draws_them(self):
        await self.journey(AT, "light_well_flats.building", "عمارة سكنية من ثلاثة أدوار على أرض 20 × 25 م، في كل دور شقتان",
                           ("سمّ مجلس الشقة أ في الدور الأرضي مجلس الضيوف", "level_0_A_majlis", {"name": "مجلس الضيوف"}))

    async def test_a_villa_on_the_service_that_draws_it(self):
        await self.journey(OA, "villa_kit.building", "فيلا من دورين على أرض 20 × 30 م",
                           ("سمّ مجلس الرجال مجلس الضيوف", "level_0_majlis_1", {"name": "مجلس الضيوف"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
