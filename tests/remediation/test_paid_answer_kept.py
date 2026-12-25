"""One paid design, from the moment the service answers: nothing of ours may lose it.

Audit 25 Dec 2026: the reply lived only in the running thread until its version was saved, so a
wall 2 mm over its neighbour, two seconds without the database, a note written as a list or a
stopped server threw a finished design away. The reply is kept before anything reads it, one
reader reads it, and everything after it can be done again without a second request.

Offline: the store and the bucket are those of test_designer_reimport, the service is a fake.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_paid_answer_kept.py
"""
import copy
import json
import threading
import types
import unittest
from unittest.mock import patch

import acs_designer_workspace as DW
import acs_openai as OA
import acs_anthropic_text as AT
import acs_openai_design as OD
import acs_supabase_plan_store as PS
import acs_self_heal as SH
import acs_workspace_http as H
import acs_workspace_service as WS
import test_designer_reimport as fixture
from acs_plan_review import PlanError
from acs_plan_store import revision_document
from test_designer_reimport import ACTOR, JOB, PREFIX, PROJECT

PAID = lambda text, stop="end_turn": OA.Result(text, 1000, 20000, stop)
COST = PAID("").micro_usd / 10000
BRIEF = "فيلا من دور واحد على أرض 20 × 25 م"


class Clock(types.SimpleNamespace):
    """The store's clock: a wait passes at once."""

    def __init__(self):
        super().__init__(now=0.0, waits=[])

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds


def villa():
    """A small sound house of one storey: a hall between two bedrooms, a bath and a kitchen."""
    room = lambda rid, name, role, rect, doors=(), windows=(): {
        "id": rid, "name": name, "role": role, "rect": rect,
        "doors": [dict(d, id="%s_d%d" % (rid, i)) for i, d in enumerate(doors)],
        "windows": [dict(w, id="%s_w%d" % (rid, i), height=1.4, sill=0.9) for i, w in enumerate(windows)]}
    door = lambda edge, offset, width=0.9: {"edge": edge, "offset": offset, "width": width, "height": 2.1}
    window = lambda edge, offset, width=1.5: {"edge": edge, "offset": offset, "width": width}
    rooms = [
        room("hall", "الصالة", "living", [4, 4, 5, 10], [door("S", 2, 1.1)], [window("N", 1.5)]),
        room("bed_1", "غرفة نوم 1", "bedroom", [9, 4, 5, 5], [door("W", 2)], [window("E", 1.5)]),
        room("bed_2", "غرفة نوم 2", "bedroom", [9, 9, 5, 5], [door("W", 2)], [window("E", 1.5)]),
        room("kitchen", "المطبخ", "kitchen", [0.5, 4, 3.5, 5], [door("E", 2)], [window("W", 1.5)]),
        room("bath", "دورة مياه", "bathroom", [0.5, 9, 3.5, 5], [door("E", 2)], [window("W", 2, 0.6)])]
    return {"site": {"w": 20, "d": 25, "streets": ["S"]}, "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.2,
            "meta": {"type": "villa", "name": "بيت تجربة", "assumptions": []},
            "levels": [{"index": 0, "template": "ground", "name": "الدور الأرضي"}],
            "floors": {"ground": {"rooms": rooms}}}


def rooms(model, template="ground"):
    return {r["id"]: r for r in model["floors"][template]["rooms"]}


def house():
    """The same house on two storeys, with a stair and two lifts side by side through both, and
    the smallest bath ACS accepts."""
    building = villa()
    building["levels"].append({"index": 1, "template": "upper", "name": "الدور الأول"})
    ground = building["floors"]["ground"]["rooms"]
    room = lambda rid, name, role, rect, edge, **more: {
        "id": rid, "name": name, "role": role, "rect": rect, "windows": [],
        "doors": [{"id": rid + "_d0", "edge": edge, "offset": 0.4, "width": 0.8, "height": 2.1}], **more}
    ground += [room("stair", "الدرج", "stairs", [4, 14, 3, 6], "N", core_id="stair"),
               room("lift_a", "المصعد 1", "elevator", [7, 14, 1.8, 2], "N", core_id="lift_a"),
               room("lift_b", "المصعد 2", "elevator", [8.8, 14, 1.8, 2], "N", core_id="lift_b"),
               room("wc", "دورة مياه الضيوف", "bathroom", [10.6, 14, 1.8, 2.2], "N")]
    building["floors"]["upper"] = {"rooms": copy.deepcopy(ground)}
    for item in rooms(building, "upper").values():
        item["doors"] = [d for d in item["doors"] if (item["id"], d["edge"]) != ("hall", "S")]
    return building


def depot():
    """A small warehouse on its land's two edges: a store, a loading hall and an office."""
    room = lambda rid, name, role, rect, edge, width, height: {
        "id": rid, "name": name, "role": role, "rect": rect, "windows": [],
        "doors": [{"id": rid + "_d0", "edge": edge, "offset": 1, "width": width, "height": height}]}
    return {"site": {"w": 40, "d": 50, "streets": ["S"]}, "floor_height": 9, "wall_h": 8.5, "wall_t": 0.2,
            "meta": {"type": "warehouse", "name": "مستودع تجربة", "assumptions": []},
            "levels": [{"index": 0, "template": "ground", "name": "الدور الأرضي"}],
            "floors": {"ground": {"rooms": [
                room("store", "منطقة التخزين", "storage", [0, 0, 40, 28], "S", 4, 4.5),
                room("loading", "منطقة التحميل", "loading", [0, 28, 32, 8], "S", 4, 4.5),
                room("office", "المكتب", "office", [32, 28, 8, 8], "S", 1, 2.1)]}}}


def crossings(model):
    """What the drawing's own rules refuse in ``model``."""
    return WS._geometry_stops(model)


class Paid(fixture.Base):
    """The whole worker with a fake service; every request after the first is refused unless given."""

    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.asked = []
        self.followups = []
        for patched in (patch.object(PS, "time", self.clock), patch.object(OD, "_draw", self.draw),
                        patch.object(DW, "_settle", side_effect=lambda store, hold, cents: self.settled.append(cents)),
                        patch.object(H.LIB, "enabled", return_value=False)):
            patched.start()
            self.addCleanup(patched.stop)
        self.settled, self.drawn, self.draw_fails = [], [], False
        for held in (OD._HELD, OD._LAST_WORD):
            held.clear()
            self.addCleanup(held.clear)
        self.row = {"id": JOB, "project_id": PROJECT, "created_by": ACTOR, "state": "RUNNING", "expected_head": None,
                    "phase": "LAYOUT", "worker_id": H.WORKER_ID, "resume_command": {"action": "design", "brief": BRIEF},
                    "checkpoint": {"kind": "designer", "session_id": "oai_" + JOB.replace("-", ""),
                                   "provider": OA.PROVIDER, "model": OA.MODEL}}
        self.store.jobs.rows[JOB] = copy.deepcopy(self.row)

    def draw(self, path):
        self.drawn.append(sorted(p.name for p in path.iterdir()))
        if self.draw_fails:
            raise RuntimeError("synthetic drawing failure")
        for name in ("plans.pdf", "plans.dxf", "model.glb"):
            (path / name).write_bytes(b"synthetic " + name.encode())
        (path / "checks.json").write_text("{}")

    def run_design(self, building, to=OA, report="تقرير", program=None, text=None, stop="end_turn"):
        text = text if text is not None else json.dumps(
            {"program": {} if program is None else program, "building": building, "report": report}, ensure_ascii=False)

        def respond(body, timeout):
            self.asked.append(body)
            if len(self.asked) == 1:
                return PAID(text, stop)
            if self.followups:
                return OA.Result(self.followups.pop(0), 10, 1000, "end_turn")
            raise OA.Unavailable("no follow-up in this test")
        row = copy.deepcopy(self.row)
        row["checkpoint"]["provider"] = to.PROVIDER
        with patch.object(to, "respond", respond):
            OD._run(self.store, row, {}, None)
        return self.job

    @property
    def job(self):
        return self.store.jobs.rows[JOB]

    def saved(self):
        ws = self.ws()
        return ws.get(ws.head).model if ws.head else None

    def files(self):
        return sorted(e["filename"] for e in DW.stored_manifest(self.store, PROJECT, JOB) or ())

    def wait(self):
        for job in OD.pending():
            job.result(20)
        for thread in threading.enumerate():
            if thread.name == "acs-redraw":
                thread.join(20)


class Geometry(Paid):
    def overlapping(self, metres):
        building = villa()
        rooms(building)["hall"]["rect"][2] += metres       # over the two bedrooms east of it
        return building

    def test_two_millimetres_never_cost_a_design(self):
        job = self.run_design(self.overlapping(0.002))
        self.assertEqual((job["state"], job.get("error_code")), ("SUCCEEDED", None))
        self.assertEqual(len(self.asked) <= 2, True, "closed without a correction")
        after = rooms(self.saved())
        x, w = after["hall"]["rect"][0], after["hall"]["rect"][2]
        self.assertTrue(all(after[b]["rect"][0] >= x + w - 1e-6 for b in ("bed_1", "bed_2")))
        self.assertEqual([r["step"] for r in SH.rows(self.saved())], ["slip"], "the record says what was changed")

    def blocking(self):
        ws = self.ws()
        return sorted(i["code"] for i in WS.blocking_list(ws.get(ws.head), ws.review(ws.head), every=True))

    def free(self, building):
        """The design saved with no correction to spend: (its row, its model, what its review blocks on)."""
        self.setUp()
        with patch.object(OD, "_follow_ups", lambda *a, **kw: (lambda *x, **k: None, None, {"cents": 0})):
            job = self.run_design(building)
        self.assertEqual((job["state"], job.get("error_code")), ("SUCCEEDED", None))
        self.assertEqual(crossings(self.saved()), [])
        return job, self.saved(), self.blocking()

    def test_a_slip_is_closed_whatever_the_two_rooms_are(self):
        """A stair over the hall, a lift over the stair, two lifts, the smallest bath against a lift: on
        one storey or on both, and none keeps the others from being closed."""
        _, sound, codes = self.free(house())
        shafts = lambda model: [[r["rect"] for r in (rooms(model, t)[core] for t in ("ground", "upper"))]
                                for core in ("stair", "lift_a", "lift_b")]
        self.assertTrue(all(a == b for a, b in shafts(sound)))
        slips = {"stair and hall": [("hall", 3)], "stair and lift": [("stair", 2)], "lift and lift": [("lift_a", 2)],
                 "lift and bath": [("lift_b", 2)], "all": [("hall", 3), ("stair", 2), ("lift_a", 2), ("lift_b", 2)]}
        for name, made in slips.items():
            for metres in (0.002, 0.05):
                for templates in (("ground",), ("upper",), ("ground", "upper")):
                    with self.subTest(slip=name, metres=metres, storeys=templates):
                        building = house()
                        for template in templates:
                            for rid, side in made:
                                rooms(building, template)[rid]["rect"][side] += metres
                        self.assertTrue(crossings(building))
                        _, model, blocking = self.free(building)
                        self.assertEqual(blocking, codes, "nothing new to answer for")
                        self.assertTrue(all(a == b for a, b in shafts(model)), "a shaft keeps one place")
                        self.assertEqual({t: {i: r["rect"] for i, r in rooms(model, t).items()} for t in ("ground", "upper")},
                                         {t: {i: r["rect"] for i, r in rooms(sound, t).items()} for t in ("ground", "upper")},
                                         "back on the line the other walls stand on")
                        self.assertTrue(SH.rows(model), "said in the version's record")

    def test_the_walls_of_a_storey_are_read_once_however_many_slips_it_has(self):
        """A large storey took seconds a slip: its walls were worked out again for each room weighed."""
        import acs_room_dimensions as RD
        from acs_residential_generation import close_slips
        rooms = [{"id": "r%d" % i, "role": "bedroom", "rect": [i % 10 * 4.0, i // 10 * 3.0, 4.0 + 0.002 * (i % 10 != 9), 3.0]}
                 for i in range(60)]
        plan = {"site": {"w": 40, "d": 18}, "floors": {"ground": {"rooms": rooms}}}
        with patch.object(RD, "_classify_walls", wraps=RD._classify_walls) as read:
            closed = close_slips(plan)
        self.assertEqual(read.call_count, 1)
        self.assertEqual([r["rect"] for r in closed["floors"]["ground"]["rooms"]],
                         [[i % 10 * 4.0, i // 10 * 3.0, 4.0, 3.0] for i in range(60)], "all 54 are back on their lines")

    def test_a_wall_just_past_the_land_is_brought_back_to_it(self):
        def west(b, m):
            for r in b["floors"]["ground"]["rooms"]:
                if r["rect"][0] < 1:
                    r["rect"][2] += r["rect"][0] + m
                    r["rect"][0] = -m
        east = lambda room, side, land: lambda b, m: rooms(b)[room]["rect"].__setitem__(side, land - rooms(b)[room]["rect"][side - 2] + m)
        for make, move in ((villa, west), (villa, east("bed_1", 2, 20)), (villa, east("bath", 3, 25)),
                           (depot, west), (depot, east("office", 2, 40)), (depot, east("loading", 3, 50))):
            for metres in (0.002, 0.03):
                with self.subTest(building=make.__name__, metres=metres):
                    building = make()
                    move(building, metres)
                    self.assertEqual({i["code"] for i in crossings(building)}, {"OUTSIDE_SITE"})
                    _, model, _ = self.free(building)
                    self.assertEqual({r["rule"] for r in SH.rows(model)} & {SH.RULES["slip"]}, {SH.RULES["slip"]})

    def test_the_record_never_says_a_size_changed_to_itself(self):
        _, model, _ = self.free(self.overlapping(0.002))
        texts = [r["text"] for r in SH.view_rows(model)]
        self.assertEqual(len(texts), 1, "the hall; the roof over it follows it")
        self.assertIn("«الصالة»", texts[0])
        self.assertIn("سنتيمتر", texts[0])
        self.assertNotIn("بعد أن كان", texts[0])
        _, model, _ = self.free(self.overlapping(0.04))
        self.assertIn("4.8 × 9.8 م بعد أن كان 4.84 × 9.8 م", SH.view_rows(model)[0]["text"])

    def test_a_larger_overlap_is_the_designs_one_correction(self):
        seen = []

        def correct(model, findings):
            seen.append(findings)
            fixed = copy.deepcopy(model)
            rooms(fixed)["hall"]["rect"][2] = 5
            return fixed
        with patch.object(OD, "_follow_ups", lambda *a, **kw: (lambda *x, **k: None, correct, {"cents": 0})):
            job = self.run_design(self.overlapping(0.4))
        self.assertEqual(job["state"], "SUCCEEDED")
        self.assertEqual(rooms(self.saved())["hall"]["rect"][2], 5)
        self.assertEqual(len(seen), 1, "one correction for one design")
        self.assertEqual({f["code"] for f in seen[0]}, {"ROOM_OVERLAP"})
        self.assertTrue(all("hall" in f["room_ref"][1] and f["room_ref"][1] in f["message"] for f in seen[0]), seen[0])

    def test_a_correction_with_a_slip_of_its_own_is_taken(self):
        def correct(model, findings):
            fixed = copy.deepcopy(model)
            rooms(fixed)["bed_1"]["rect"] = [9, 4, 11.003, 5]
            return fixed
        building = villa()
        rooms(building)["bed_1"]["rect"] = [9, 4, 11.4, 5]        # 40 cm past the land
        with patch.object(OD, "_follow_ups", lambda *a, **kw: (lambda *x, **k: None, correct, {"cents": 0})):
            job = self.run_design(building)
        self.assertEqual((job["state"], rooms(self.saved())["bed_1"]["rect"]), ("SUCCEEDED", [9, 4, 11, 5]))

    def test_a_correction_of_what_the_review_blocks_is_not_lost_to_a_slip_either(self):
        """A bedroom without a door crosses nothing: the review blocks it, and the paid correction
        that gives it one also draws its wall two millimetres into the hall."""
        building = villa()
        doors, rooms(building)["bed_1"]["doors"] = rooms(building)["bed_1"]["doors"], []
        asked = []

        def correct(model, findings):
            asked.append([f["code"] for f in findings])
            fixed = copy.deepcopy(model)
            rooms(fixed)["bed_1"].update(rect=[8.998, 4, 5.002, 5], doors=doors)
            return fixed
        with patch.object(OD, "_follow_ups", lambda *a, **kw: (lambda *x, **k: None, correct, {"cents": 0})):
            job = self.run_design(building)
        self.assertEqual((job["state"], len(asked)), ("SUCCEEDED", 1))
        bed = rooms(self.saved())["bed_1"]
        self.assertEqual((bed["rect"], [d["edge"] for d in bed["doors"]]), ([9, 4, 5, 5], ["W"]), "it is in his version")
        # One that is not a plan costs him the correction, never the design.
        for broken in ({"floors": ["x"]}, {"floors": {"ground": []}}, {"floors": {"ground": {"rooms": [{"rect": [float("nan")] * 4}]}}}):
            self.setUp()
            with patch.object(OD, "_follow_ups", lambda *a, **kw: (lambda *x, **k: None, lambda *a: broken, {"cents": 0})):
                self.assertEqual(self.run_design(building)["state"], "SUCCEEDED")

    def test_one_overlap_that_cannot_be_trimmed_leaves_the_others_theirs(self):
        building = house()
        rooms(building)["hall"]["rect"][2] += 0.4                  # over two bedrooms: the generator's limit
        rooms(building)["stair"]["rect"][2] += 0.4                 # over a lift, and no shaft is cut that much
        job = self.run_design(building)
        self.assertEqual((job["state"], job["error_code"]), ("FAILED", "PLAN_GEOMETRY_ROOM_OVERLAP"))
        rooms(building)["stair"]["rect"][2] -= 0.35
        self.free(building)

    def test_with_no_correction_the_generators_own_limit_is_the_last_resort(self):
        self.assertEqual(self.run_design(self.overlapping(0.4))["state"], "SUCCEEDED")
        after = rooms(self.saved())
        self.assertAlmostEqual(after["hall"]["rect"][0] + after["hall"]["rect"][2], after["bed_1"]["rect"][0], 3)
        door = after["bed_1"]["doors"][0]
        self.assertEqual((door["edge"], door["offset"]), ("W", 2), "a wall that slid east keeps its door in place")

    def test_what_stands_in_a_room_whose_corner_moves_stays_in_place(self):
        from acs_residential_generation import _trim_overlaps
        building = villa()
        bed, hall = rooms(building)["bed_1"], rooms(building)["hall"]
        hall["role"] = "stairs"                            # the core never moves: the bedroom gives way
        hall["rect"][2] = 5.3
        bed["windows"].append({"id": "n", "edge": "S", "offset": 1.0, "width": 1.0})
        bed["furniture"] = [{"id": "b", "type": "bed", "x": 2.0, "z": 1.0}]
        out = rooms(_trim_overlaps(building, [("ground", "hall", "bed_1")]))["bed_1"]
        self.assertEqual(out["rect"], [9.3, 4, 4.7, 5])
        self.assertEqual([w["offset"] for w in out["windows"]], [1.5, 0.7])
        self.assertEqual((out["furniture"][0]["x"], out["furniture"][0]["z"]), (1.7, 1.0))
        self.assertIsNone(_trim_overlaps(building, [("ground", "hall", "bed_1")], fixed={("ground", "bed_1")}))

    def test_a_design_that_cannot_be_put_right_is_kept_and_can_be_saved_later_for_nothing(self):
        building = villa()
        rooms(building)["bed_1"]["rect"][0] = 17           # past the land's edge
        job = self.run_design(building)
        self.assertEqual((job["state"], job["error_code"]), ("FAILED", "PLAN_GEOMETRY_OUTSIDE_SITE"))
        self.assertEqual(self.ws().history(), [])
        self.assertIn(PREFIX + OD.ANSWER, self.bucket.objects)
        OD._HELD.clear()                                   # another server reads it
        # Today's importer refuses it again: nothing is offered that cannot work, and a page
        # that asks is refused before he is asked to confirm, with the reason.
        self.assertTrue(DW.recoverable(job))
        self.assertFalse(DW.reimport_ready(self.store, PROJECT, job, ACTOR))
        for command in ({"preview": True}, {"confirmed": True, "expected_head": None}):
            with self.assertRaises(PlanError) as refused:
                self.reimport(**command)
            self.assertEqual(str(refused.exception), WS.geometry_failure_message("PLAN_GEOMETRY_OUTSIDE_SITE"))
        self.assertEqual(self.ws().history(), [])
        self.assertEqual(DW.files(PROJECT, job, store=self.store), [], "nothing was drawn")
        # An importer that puts it right offers it and saves it as the project's version, with its files.
        with patch.object(WS, "_put_right", lambda ws, revision, stops, proposed, correct, locked:
                          (ws.withdraw(revision.id), (proposed(villa()), [], None))[1]):
            self.assertTrue(DW.reimport_ready(self.store, PROJECT, job, ACTOR))
            self.assertEqual(self.reimport(preview=True)["reimport"]["head"], None)
            self.assertEqual(self.ws().history(), [], "asked, and nothing saved")
            view = self.reimport(confirmed=True, expected_head=None)
        self.assertTrue(view["recovered"])
        self.assertEqual(len(self.ws().history()), 1)
        with self.assertRaises(PlanError):
            DW.files(PROJECT, job, store=self.store)       # «نعيد رسم الملفات»: drawn now
        self.wait()
        self.assertIn("plans.pdf", [f["filename"] for f in DW.files(PROJECT, job, store=self.store)])
        self.assertEqual(len([a for a in self.asked if a == {}]), 1, "one paid design in all")


class Store(Paid):
    def away(self, seconds, *, start=0.0):
        """The jobs table answers nothing for ``seconds`` after the paid reply."""
        real, table = self.store.jobs._request, self.store.jobs

        def request(method, path, payload=None, **kwargs):
            if self.asked and self.clock.now < seconds:
                raise PlanError("STORE_UNAVAILABLE", "synthetic pause")
            return real(method, path, payload, **kwargs)
        return patch.object(table, "_request", request)

    def test_a_pause_of_the_database_after_the_reply_is_waited_for(self):
        with self.away(50):
            job = self.run_design(villa())
        self.assertEqual((job["state"], job.get("error_code")), ("SUCCEEDED", None))
        self.assertEqual(job["checkpoint"]["cost_cents"], COST)
        self.assertEqual(len(self.ws().history()), 1)
        self.assertIn("plans.pdf", self.files())

    def test_nothing_waits_before_anything_is_paid(self):
        def away(*args, **kwargs):
            raise PlanError("STORE_UNAVAILABLE", "synthetic pause")
        with patch.object(self.store.jobs, "_request", away), self.assertRaises(PlanError):
            OD._update(self.store, copy.deepcopy(self.row), phase="LAYOUT")
        self.assertLessEqual(sum(self.clock.waits), 3)

    def test_a_longer_outage_leaves_the_job_open_and_the_next_poll_finishes_it(self):
        with patch.object(DW, "admit", side_effect=PlanError("STORE_UNAVAILABLE", "synthetic outage")):
            job = self.run_design(villa())
        self.assertEqual((job["state"], self.ws().history()), ("RUNNING", []))
        OD.DW._LAST.clear()
        again = DW.advance(self.store, PROJECT, ACTOR, copy.deepcopy(job))
        self.assertEqual(again["state"], "RUNNING")
        self.wait()
        self.assertEqual(self.job["state"], "SUCCEEDED")
        self.assertEqual((len(self.ws().history()), len([a for a in self.asked if a == {}])), (1, 1))
        self.assertEqual(self.job["checkpoint"]["cost_cents"], COST)

    def test_an_end_that_could_not_be_written_is_said_at_the_next_poll(self):
        building = villa()
        rooms(building)["bed_1"]["rect"][0] = 17
        with self.away(1e9):
            job = self.run_design(building)
        self.assertEqual(job["state"], "RUNNING")
        DW._LAST.clear()
        ended = DW.advance(self.store, PROJECT, ACTOR, copy.deepcopy(job))
        self.assertEqual((ended["state"], ended["error_code"]), ("FAILED", "PLAN_GEOMETRY_OUTSIDE_SITE"))

    def test_the_reply_is_kept_before_the_job_or_the_design_is_touched(self):
        order = []
        real, bucket = self.store.jobs._request, DW.object_request
        with patch.object(self.store.jobs, "_request", lambda m, *a, **k: (order.append("job " + m), real(m, *a, **k))[1]), \
                patch.object(DW, "object_request", lambda s, m, name, *a: (order.append(m + " " + name[-24:]),
                                                                           bucket(s, m, name, *a))[1]), \
                patch.object(OD, "deliver", side_effect=RuntimeError("synthetic fault of ours")):
            job = self.run_design(villa())
        self.assertEqual(order[0], "POST " + (PREFIX + OD.ANSWER)[-24:])
        self.assertEqual(job["error_code"], "DESIGNER_FAILED")
        self.assertTrue(DW.reimport_ready(self.store, PROJECT, job), "a fault of ours leaves the design to be saved")

    def test_a_job_ended_elsewhere_is_left_as_it_ended(self):
        def end(*args):
            self.job.update(state="FAILED", error_code="SERVER_RESTART")
        with patch.object(OD, "keep_answer", side_effect=end):
            job = self.run_design(villa())
        self.assertEqual((job["state"], job["error_code"], self.ws().history()), ("FAILED", "SERVER_RESTART", []))
        self.assertEqual(self.settled, [COST], "what it cost is still booked")

    def test_the_stores_reads_and_the_versions_write_wait_only_for_paid_work(self):
        self.run_design(villa())
        ws = self.ws()
        revision = ws.get(ws.head)
        doc = revision_document(revision)
        calls, fails = [], {"left": 2, "kept": False}

        def transport(*, method, url, headers, body, timeout):
            calls.append((method, url.rsplit("/", 1)[-1].split("?")[0]))
            if method == "GET":
                return 200, json.dumps([{"project_id": PROJECT, "revision_number": 1, "revision_json": doc,
                                         "approval": None}]).encode()
            if fails["left"]:
                fails["left"] -= 1
                fails["kept"] = True                       # committed, and the answer lost on the way
                raise OSError("synthetic")
            return 409, json.dumps({"message": "ACS_REVISION_EXISTS"}).encode()
        store = PS.SupabasePlanStore("https://x.test", "p" * 40, "t" * 40, actor_id=ACTOR, transport=transport)
        with patch.object(PS, "_write_key", return_value=None):
            with self.assertRaises(PlanError):
                store.save_revision(PROJECT, actor_id=ACTOR, revision=revision, expected_head=None)
            self.assertEqual(len(calls), 1, "a page's own save answers at once")
            fails["left"], store.patience_s = 1, PS.PATIENCE_S
            self.assertEqual(store.save_revision(PROJECT, actor_id=ACTOR, revision=revision, expected_head=None), doc)
        # A different version under the same number is still refused.
        doc = dict(doc, note="another")
        fails["left"] = 1
        with patch.object(PS, "_write_key", return_value=None), self.assertRaises(PlanError) as refused:
            store.save_revision(PROJECT, actor_id=ACTOR, revision=revision, expected_head=None)
        self.assertEqual(refused.exception.code, "REVISION_EXISTS")

    def test_an_answer_over_the_ceiling_is_not_waited_for(self):
        with self.assertRaises(PlanError):
            PS.outlast(lambda: (_ for _ in ()).throw(PS._ResponseTooLarge("STORE_UNAVAILABLE", "x")), 100)
        self.assertEqual(self.clock.waits, [])


class Deploy(Paid):
    """The server is replaced while the design runs, and its grace is over (acs_workspace_http)."""

    def replaced(self, building=None, *, stored=True):
        """The old server lets go after the reply came and before the design is saved; its thread
        dies with it. What the next server finds is the row and Storage alone."""
        class Killed(BaseException):
            pass

        def killed(*args, **kwargs):
            ended.append(OD.let_go(self.store, self.job))
            raise Killed()
        ended, real = [], DW.object_request

        def bucket(store, method, name, *rest):
            if not stored and name.endswith(OD.ANSWER):
                raise PlanError("STORE_UNAVAILABLE", "synthetic: Storage is away")
            return real(store, method, name, *rest)
        with patch.object(OD, "deliver", killed), patch.object(DW, "object_request", bucket), self.assertRaises(Killed):
            self.run_design(building or villa())
        OD._HELD.clear()
        OD._LAST_WORD.clear()
        DW._LAST.clear()
        self.job["worker_id"] = "the-server-before"
        return ended[0]

    def next_look(self):
        DW._LAST.clear()
        DW.advance(self.store, PROJECT, ACTOR, copy.deepcopy(self.job))
        self.wait()
        return self.job

    def test_a_reply_that_came_is_finished_by_the_next_server_at_once_and_for_nothing(self):
        self.assertFalse(self.replaced(), "not an end: the design is there")
        self.assertEqual((self.job["state"], self.ws().history()), ("RUNNING", []))
        with patch.object(OD, "_BORN", OD.time.monotonic()):          # it began this second
            job = self.next_look()
        self.assertEqual((job["state"], job["checkpoint"]["cost_cents"]), ("SUCCEEDED", COST))
        self.assertEqual((len(self.ws().history()), len([a for a in self.asked if a == {}])), (1, 1), "one request in all")
        self.assertIn("plans.pdf", self.files())
        self.assertTrue(DW.counts_as_design(job))

    def test_the_next_server_closes_a_slip_of_a_kept_reply_too(self):
        building = house()
        rooms(building)["stair"]["rect"][2] += 0.002       # into the lift beside it
        rooms(building)["bed_1"]["rect"][2] = 11.002       # past the land
        self.replaced(building)
        job = self.next_look()
        self.assertEqual((job["state"], job.get("error_code")), ("SUCCEEDED", None))
        self.assertEqual(crossings(self.saved()), [])
        self.assertEqual(len([a for a in self.asked if a == {}]), 1, "no second request")

    def test_a_second_deploy_while_a_kept_reply_is_finished_loses_nothing(self):
        """The server that took it over is replaced too, before the version is saved."""
        self.assertFalse(self.replaced())
        ended = []

        def killed(*args, **kwargs):
            ended.extend(OD.let_go(*design) for design in OD.unfinished())
            raise PlanError("STORE_UNAVAILABLE", "synthetic: the server is gone")
        with patch.object(DW, "admit", killed):
            self.next_look()
        self.assertEqual((ended, self.job["state"], self.job.get("error_code")), ([False], "RUNNING", None))
        self.assertIs(self.job["checkpoint"]["handed"], True, "the third server need not wait")
        OD._HELD.clear()
        self.job["worker_id"] = "the-second-server"
        job = self.next_look()
        self.assertEqual((job["state"], job["checkpoint"]["cost_cents"]), ("SUCCEEDED", COST))
        self.assertEqual((len(self.ws().history()), len([a for a in self.asked if a == {}])), (1, 1), "one request in all")
        self.assertIn("plans.pdf", self.files())

    def test_a_reply_that_could_not_be_stored_is_an_end_and_not_a_wait(self):
        self.assertTrue(self.replaced(stored=False))
        self.assertEqual((self.job["state"], self.job["error_code"]), ("FAILED", "SERVER_RESTART"))
        self.assertFalse(DW.counts_as_design(self.job))


class Reply(Paid):
    def test_only_the_building_decides_for_both_services(self):
        building = villa()
        for service in (OA, AT):
            for report, program, said in (("ملاحظة", {"building_type": "villa"}, "ملاحظة"), (["أولًا", "ثانيًا"], {}, "أولًا\n\nثانيًا"),
                                          ({"ملخص": "نص"}, [], "نص"), (None, None, ""), (12, "x", "")):
                text = "```json\n%s\n```" % json.dumps({"building": building, "report": report, "program": program}, ensure_ascii=False)
                raw, kept, note = OD.read_answer(text)
                self.assertEqual((json.loads(raw)["site"], note), (building["site"], said), service.PROVIDER)
                self.assertEqual(kept is not None, isinstance(program, dict))
        for text in ("", "لا أستطيع", "{}", '{"building": []}', '{"report": "x"}'[:9]):
            with self.subTest(text=text), self.assertRaises(PlanError) as refused:
                DW.parsed_building(OD.read_answer(text)[0])
            self.assertEqual(refused.exception.code, "DESIGNER_OUTPUT_INVALID")

    def test_a_design_without_a_note_or_a_program_is_saved_from_either_service(self):
        for service in (OA, AT):
            with self.subTest(service=service.PROVIDER):
                self.setUp()
                text = json.dumps({"building": villa(), "report": ["سطر أول", "سطر ثان"]}, ensure_ascii=False)
                job = self.run_design(None, to=service, text=text)
                self.assertEqual(job["state"], "SUCCEEDED")
                self.assertNotIn("program.json", self.files())
                entry = next(e for e in DW.stored_manifest(self.store, PROJECT, JOB) if e["filename"] == "report.md")
                self.assertIn("سطر ثان", self.bucket.objects[PREFIX + entry["file_id"]][0].decode())

    def test_a_cut_reply_is_not_kept_and_not_read(self):
        job = self.run_design(villa(), stop="max_tokens")
        self.assertEqual(job["error_code"], DW.REPLY_CUT)
        self.assertFalse(DW.reimport_ready(self.store, PROJECT, job))
        self.assertEqual(DW.files(PROJECT, job, store=self.store), [], "none, not «try later»")


class Files(Paid):
    def test_a_design_never_drawn_is_imported_again_from_the_version_it_became(self):
        """Its reply is what the service first wrote; the version has the correction he paid for."""
        self.draw_fails = True
        def correct(model, findings):
            fixed = copy.deepcopy(model)
            rooms(fixed)["bed_1"].update(rect=[9, 4, 4.5, 5], name="غرفة نوم مصححة")
            return fixed
        building = villa()
        rooms(building)["bed_1"]["rect"] = [16, 4, 5, 5]        # a metre past the land
        with patch.object(OD, "_follow_ups", lambda *a, **kw: (lambda *x, **k: None, correct, {"cents": 0})):
            job = self.run_design(building)
        self.assertEqual((job["state"], job["checkpoint"]["files_error"]), ("SUCCEEDED", True))
        self.assertEqual(rooms(self.saved())["bed_1"]["name"], "غرفة نوم مصححة")
        self.assertIsNone(DW.stored_manifest(self.store, PROJECT, JOB))
        self.reimport(confirmed=True, expected_head=self.ws().head)
        after = rooms(self.saved())["bed_1"]
        self.assertEqual((after["name"], after["rect"]), ("غرفة نوم مصححة", [9, 4, 4.5, 5]), "nothing undone")

    def test_files_drawn_later_carry_the_designers_note_and_clear_the_warning(self):
        self.draw_fails = True
        job = self.run_design(villa(), report="سبب اختياري للتوزيع", program={"building_type": "villa"})
        self.assertEqual((job["state"], job["checkpoint"]["files_error"]), ("SUCCEEDED", True))
        self.assertIn("نعيد رسمها دون تكلفة", DW.notices(job)[0])
        self.assertEqual(DW.with_files(self.store, PROJECT, job), job, "no list yet: the mark holds")
        self.draw_fails = False
        OD._HELD.clear()                                   # drawn by another server
        with self.assertRaises(PlanError) as wait:
            DW.files(PROJECT, job, store=self.store)
        self.assertIn("نعيد رسم", str(wait.exception))
        self.wait()
        listed = DW.files(PROJECT, job, store=self.store)
        self.assertLessEqual({"program.json", "report.md", "plans.pdf"}, {f["filename"] for f in listed})
        self.assertNotIn(OD.ANSWER, [f["file_id"] for f in listed])
        report = next(f["file_id"] for f in listed if f["filename"] == "report.md")
        _, data = DW.file(PROJECT, job, report, store=self.store)
        self.assertIn("سبب اختياري للتوزيع", data.decode())
        # The finished row cannot be written: every reader asks the stored list.
        self.assertTrue(self.job["checkpoint"]["files_error"])
        seen = DW.with_files(self.store, PROJECT, self.job)
        self.assertNotIn("files_error", seen["checkpoint"])
        self.assertIn("report", seen["checkpoint"]["review"])
        self.assertFalse(any("ملفات التنزيل" in n for n in DW.notices(seen)))
        self.assertNotIn("ملفات التنزيل", data.decode())
        self.assertEqual(len([a for a in self.asked if a == {}]), 1)

    def test_every_reader_of_the_warning_asks_the_stored_list(self):
        source = (fixture.HERE.parents[1] / "acs_workspace_http.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("DESIGNER.with_files"), 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
