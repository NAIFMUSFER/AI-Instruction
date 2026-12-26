# -*- coding: utf-8 -*-
"""A locked room holds that room, not every other request (audit 25-12, service1#0).

The lock compared the whole plan beside its floors, and with it what the server itself writes
there. A written edit writes those records on its way, so on a plan with one locked room the
first edit of ANY other room was refused after it was paid for, and so was every retry. The
lock now compares what can move or resize a locked room. A whole new design cannot keep a
locked room, so it is refused before it starts, free, and names the room."""
import copy
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
os.environ.setdefault("ACS_ENV", "test")

import acs_cpu_pool as CPU  # noqa: E402
import acs_generation_job as JOBS  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_http as H  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_review import PlanError, PlanWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from test_designer_workspace import Http  # noqa: E402
from test_workspace_job_lifecycle import call  # noqa: E402
from test_connected_workspace import command  # noqa: E402

PROJECT, ACTOR = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
FIXTURES = Path(__file__).parent / "fixtures"
PLANS = {"villa": FIXTURES / "villa_program/villa_livable.json", "warehouse": FIXTURES / "launch_round1/warehouse_v1.json",
         "small villa": FIXTURES / "villa_cut_off_bedroom.json"}


def plan(name):
    found = json.loads(PLANS[name].read_text(encoding="utf-8"))
    return found if "levels" in found else found.get("building") or found["model"]


def locked_plan(name):
    """(a saved version whose first room is locked, its template, that room, another room)."""
    model = plan(name)
    template = model["levels"][0]["template"]
    rooms = model["floors"][template]["rooms"]
    ws = PlanWorkspace()
    ws.propose(model, brief="مشروع", requirements=[], expected_head=None, note="V1")
    ws.set_room_lock((template, rooms[0]["id"]), locked=True, expected_head=ws.head)
    return ws, template, rooms[0]["id"], rooms[-1]["id"]


class APaidEditOfAnotherRoom(unittest.TestCase):
    def saved(self, name, element=False):
        """One locked room of a saved plan, or with ``element`` one locked door of its stair and one window."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        model = plan(name)
        for room in [r for f in model["floors"].values() for r in f["rooms"] if element]:
            room.pop("core_id", None)       # the edit writes it on a stair, not on one that holds a locked door
        ws = S.workspace(store, PROJECT, ACTOR)
        store.save_revision(PROJECT, actor_id=ACTOR, expected_head=None, revision=ws.propose(
            model, brief="مشروع", requirements=[], expected_head=None, note="V1"))
        template = model["levels"][0]["template"]
        rooms = model["floors"][template]["rooms"]
        if element:
            pick = lambda kind, role=None: next((r, r[kind][0]) for r in rooms if r.get(kind) and role in (None, r["role"]))
            held = [("doors", *pick("doors", "stairs" if name == "villa" else None)), ("windows", *pick("windows"))]
            execute_persisted_plan_command(store, PROJECT, {"action": "replace_semantic_locks", "note": "قفل",
                "expected_head": S.workspace(store, PROJECT, ACTOR).head, "selectors": [
                    {"kind": "element", "template": template, "room_id": r["id"], "collection": kind,
                     "element_id": item["id"]} for kind, r, item in held]}, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
            free = next(r for r in rooms if not any(r is h[1] for h in held))
            return store, template, held, free["id"]
        execute_persisted_plan_command(store, PROJECT, {"action": "set_room_lock", "locked": True,
            "expected_head": S.workspace(store, PROJECT, ACTOR).head, "room_ref": [template, rooms[0]["id"]]},
            actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        return store, template, rooms[0]["id"], rooms[-1]["id"]

    def edit(self, store, reply):
        """(the code it ended with, the paid requests), the provider answering ``reply``."""
        paid, runner = [], JOBS.JobRunner(executor="thread")
        with patch.object(JOBS, "default_runner", lambda: runner), patch.object(
                U, "call_llm", side_effect=lambda *a, **k: paid.append(1) or json.dumps(reply, ensure_ascii=False)):
            try:
                S.chat_and_save(store, PROJECT, ACTOR, {
                    "action": "chat_edit", "job_id": str(uuid.uuid4()), "confirmed": True, "max_provider_calls": 3,
                    "expected_head": S.workspace(store, PROJECT, ACTOR).head, "notes": [{"text": "غيّر اسم غرفة"}]})
                return "SAVED", len(paid)
            except PlanError as exc:
                return exc.code, len(paid)

    def test_it_is_saved_and_the_locked_room_is_as_it_was(self):
        for name in PLANS:
            with self.subTest(name):
                store, template, kept, other = self.saved(name)
                before = S.workspace(store, PROJECT, ACTOR)
                room = next(r for r in before.get(before.head).model["floors"][template]["rooms"] if r["id"] == kept)
                rename = lambda text: {"floors": {template: {"rooms": [{"id": other, "name": text}]}}}
                self.assertEqual(self.edit(store, {"edit": rename("مخزن المؤونة")}), ("SAVED", 1), "the first edit")
                told = dict(rename("مستودع"), meta={"assumptions": ["وضعنا الرفوف على الجدار الشمالي"]})
                self.assertEqual(self.edit(store, {"edit": told}), ("SAVED", 1), "an edit that states an assumption")
                after = S.workspace(store, PROJECT, ACTOR)
                self.assertEqual(after.get(after.head).locked_rooms, ((template, kept),), "the lock stays")
                self.assertEqual(next(r for r in after.get(after.head).model["floors"][template]["rooms"]
                                      if r["id"] == kept), room)

    def test_one_locked_door_or_window_holds_that_and_no_other_room(self):
        """Every edit redraws the automatic roof, and the storeys were compared with it (26 Dec 2026)."""
        for name in ("villa", "warehouse"):
            with self.subTest(name):
                store, template, held, other = self.saved(name, element=True)
                rename = lambda text: {"edit": {"floors": {template: {"rooms": [{"id": other, "name": text}]}}}}
                self.assertEqual(self.edit(store, rename("مخزن المؤونة")), ("SAVED", 1), "the first edit")
                self.assertEqual(self.edit(store, rename("مستودع")), ("SAVED", 1), "the next one")
                after = S.workspace(store, PROJECT, ACTOR)
                head = after.get(after.head)
                self.assertEqual(head.semantic_lock_count, 2, "the locks stay")
                rooms = {r["id"]: r for r in head.model["floors"][template]["rooms"]}
                for kind, room, item in held:
                    self.assertIn(item, rooms[room["id"]][kind])
                kind, room, item = held[1]
                wider = {"edit": {"floors": {template: {"rooms": [{"id": room["id"], kind: [
                    dict(w, width=w["width"] - .1) if w["id"] == item["id"] else w for w in room[kind]]}]}}}}
                self.assertEqual(self.edit(store, wider)[0], "LOCK_VIOLATION")

    def test_an_edit_of_the_locked_room_itself_is_still_refused(self):
        store, template, kept, _ = self.saved("villa")
        reply = {"edit": {"floors": {template: {"rooms": [{"id": kept, "name": "اسم آخر"}]}}}}
        self.assertEqual(self.edit(store, reply)[0], "LOCK_VIOLATION")


class WhatALockHolds(unittest.TestCase):
    def test_what_the_server_writes_and_what_stands_on_the_land_are_free(self):
        for name, change in {
            "the identity record": lambda m: m.update(_opening_identity={"schema": "x", "next": 0}),
            "the notes": lambda m: m["meta"].update(acs_issues=2, assumptions=["افتراض"], repairs=[{"step": "x"}]),
            "a pool in the garden": lambda m: m["site"].setdefault("features", []).append({"type": "pool", "rect": [0, 0, 1, 1]}),
            "a storey's name": lambda m: m["levels"][0].update(name="الدور الأول (على الشارع العلوي)"),
        }.items():
            with self.subTest(name):
                ws, _, _, _ = locked_plan("villa")
                model = ws.get(ws.head).model
                change(model)
                ws.propose(model, brief="مشروع", requirements=[], expected_head=ws.head, note="V2")

    def test_what_can_move_or_resize_the_room_is_held(self):
        for name, change in {
            "the land": lambda m: m["site"].update(w=m["site"]["w"] + 1),
            "a storey": lambda m: m["levels"].append(dict(m["levels"][0], index=9)),
            "a storey's elevation": lambda m: m["levels"][0].update(elevation=0.5),
            "the wall thickness": lambda m: m.update(wall_t=0.4),
            "the inside wall thickness": lambda m: m["meta"].update(interior_wall_t=0.4),
            "the height": lambda m: m.update(wall_h=9),
            "a part this code does not know": lambda m: m.update(other_part={"x": 1}),
        }.items():
            with self.subTest(name):
                ws, _, _, _ = locked_plan("villa")
                model = ws.get(ws.head).model
                change(model)
                with self.assertRaises(PlanError) as caught:
                    ws.propose(model, brief="مشروع", requirements=[], expected_head=ws.head, note="V2")
                self.assertEqual(caught.exception.code, "LOCK_CONTEXT_CHANGED")


class AWholeNewDesignIsRefusedBeforeItIsPaid(Http):
    async def test_the_quick_generator_and_the_designer_name_the_locked_room_and_start_nothing(self):
        ws, _, _, _ = locked_plan("villa")
        for action in ("generate", "design"):
            with self.subTest(action), patch.object(H.SERVICE, "workspace", return_value=ws):
                if action == "design":
                    status, answer = await self.design(expected_head=ws.head)
                else:
                    status, answer = await call(self.middleware, dict(command(), expected_head=ws.head))
                self.assertEqual((status, answer["error"]["code"]), (400, "LOCK_VIOLATION"), answer)
                room = plan("villa")["floors"][plan("villa")["levels"][0]["template"]]["rooms"][0]
                self.assertIn("«%s» (الدور الأرضي)" % room["name"], answer["error"]["message"])
                self.assertIn("لم يُحتسب عليك شيء", answer["error"]["message"])
                self.assertEqual((self.table.rows, self.api.sent, self.limiter.calls), ({}, [], []))

    async def test_without_a_lock_nothing_is_asked(self):
        self.assertIsNone(S.refuse_locked_head(SimpleNamespace(head=None)))
        ws = PlanWorkspace()
        ws.propose(copy.deepcopy(plan("villa")), brief="مشروع", requirements=[], expected_head=None, note="V1")
        self.assertIsNone(S.refuse_locked_head(ws))


if __name__ == "__main__":
    for inherited in dir(Http):                  # run by their own file
        if inherited.startswith("test_"):
            setattr(AWholeNewDesignIsRefusedBeforeItIsPaid, inherited, None)
    del Http, CPU
    unittest.main(verbosity=1)
