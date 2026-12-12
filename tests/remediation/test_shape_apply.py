"""Room shapes stage 4: ACS draws the curved and angled walls the owner asks for.

Owner 2026-12-12 («نعم» to changing how the project is built so curved and angled walls are
really drawn): a shape the brief or a written edit gives a room is drawn by ACS itself,
after the plan is drawn and before it is saved, on every path that saves a new plan (the
quick generator, the designer, a written edit): a curved wall or façade as a semicircular
bay on an outside wall of its room, an angled wall or a cut corner as a chamfer where two
outside walls meet (else a bay with two angled walls), a bay window as a three-sided bay
with its window (acs_shape_apply). Each is placed only where it touches no other room, no
door and not the plot's edge, and only where the review finds nothing new; its size is said
as ACS's assumption. A shape that fits nowhere is said in the review, never dropped. A room
the owner locked is never changed, and a plan read from his file keeps its own walls.
"""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_brief_check as BC  # noqa: E402
import acs_room_shape as RS  # noqa: E402
import acs_shape_apply as SA  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import admit_bound_chat_edit_candidate  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from test_brief_shape_words import ACTOR, PROJECT, SHAPED_VILLA, VILLA, house, latin, lock_workspace, room  # noqa: E402

V3 = HERE / "fixtures" / "launch_r3" / "villa_v3_model.json"


def rooms_with_shapes(model):
    return {(t, r["id"]): (r.get("bays") or [], r.get("chamfers") or [])
            for t, f in model["floors"].items() for r in f["rooms"] if r.get("bays") or r.get("chamfers")}


def room_of(model, rid, template="level_0"):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == rid)


def node(script, payload):
    path = shutil.which("node")
    assert path is not None, "node runs the page's own reader"
    result = subprocess.run([path, "--input-type=module", "-e", script], cwd=ROOT, check=True,
                            input=json.dumps(payload).encode(), stdout=subprocess.PIPE)
    return json.loads(result.stdout)


PAGE = ("import fs from 'node:fs';"
        "import {statedShapes,notDone,shapeDrawn,PART_SHOWN} from './public/app/core/brief-program.mjs';"
        "const input=JSON.parse(fs.readFileSync(0,'utf8'));"
        "process.stdout.write(JSON.stringify({drawn:input.cases.map(c=>shapeDrawn(...c)),part:PART_SHOWN,"
        "lists:input.briefs.map(b=>[notDone(statedShapes(b)),notDone(statedShapes(b),{drawing:true})])}));")


class WhatACSDraws(unittest.TestCase):
    CASES = [
        # (brief, [(label, drawn, part)])
        ("مجلس بواجهة نصف دائرية", [("مجلس بواجهة نصف دائرية", "curve", None)]),
        ("اجعل المجلس دائري", [("المجلس دائري", "curve", True)]),
        ("جدار مائل في الصالة", [("جدار مائل", "chamfer", None)]),
        ("زاوية مشطوفة في الصالة", [("زاوية مشطوفة", "chamfer", None)]),
        ("مجلس رجال بشباك بارز", [("مجلس رجال بشباك بارز", "window", None)]),
        ("a villa with a curved facade", [("curved facade", "curve", None)]),
        ("a bay window in the living room", [("bay window", "window", None)]),
        ("فيلا بدرج حلزوني", [("درج حلزوني", None, None)]),
        ("مسبح بيضاوي في الحديقة", [("مسبح بيضاوي", None, None)]),
        ("غرفة مثمنة للضيوف", [("غرفة مثمنة", None, None)]),
        ("مستودع بسقف مائل", [("سقف مائل", None, None)]),
        ("أرض مثلثة مساحتها 600 م2", [("أرض مثلثة", None, None)]),
        ("بيت بشرفة مقوسة", [("شرفة مقوسة", None, None)]),
    ]

    def test_each_row_says_what_acs_draws(self):
        for brief, want in self.CASES:
            with self.subTest(brief=brief):
                rows = [r for r in BC.extract(brief) if r["metric"] == BC.SHAPE_METRIC]
                self.assertEqual([(r["label"], r.get("drawn"), r.get("part")) for r in rows], want)
                for row in rows:
                    self.assertEqual(row["shown"], BC.PLOT_SHAPE_SHOWN if row.get("kind") == "plot" else BC.SHAPE_SHOWN,
                                     "the visitor's free draft still draws it straight and says so")
        print("PASS: a curved wall, a cut corner and a bay window are drawn; a spiral, an oval, an octagon are not")

    def test_the_page_reads_the_same(self):
        cases = [["مجلس", ["دائري"], "curved"], ["واجهه", ["منحنيه"], "curved"], ["شباك", ["بارز"], "angled"],
                 ["زاويه", ["مشطوفه"], "angled"], ["زاويه", ["دائريه"], "curved"], ["مدخل", ["مقوس"], "curved"],
                 ["مدخل", ["دائري"], "curved"], ["درج", ["حلزوني"], "curved"], ["غرفه", ["مثمنه"], "polygon"],
                 ["room", ["round"], "curved"], ["window", ["bay"], "angled"], ["مجلس", ["دائري", "بيضاوي"], "curved"]]
        briefs = [b for b, _ in self.CASES] + [SHAPED_VILLA, VILLA + "، مجلس دائري، وصالة مثمنة"]
        page = node(PAGE, {"cases": cases, "briefs": briefs})
        self.assertEqual(page["drawn"], [list(BC.shape_drawn(*c)) for c in cases])
        self.assertEqual(page["part"], BC.PART_SHOWN)
        for brief, (before, drawing) in zip(briefs, page["lists"]):
            rows = BC.extract(brief)
            with self.subTest(brief=brief):
                self.assertEqual(before, BC.not_done(rows), "the visitor's draft: drawn straight")
                self.assertEqual(drawing, BC.not_done(rows, drawing=True), "the signed-in confirmation")
        self.assertEqual(page["lists"][-1][1], [{"label": "مجلس دائري", "shown": BC.PART_SHOWN},
                                                {"label": "صالة مثمنة", "shown": BC.SHAPE_SHOWN}])
        print("PASS: the page reads what ACS draws as the server does, and lists the same before a run")


class TheShapeIsDrawnWhereItFits(unittest.TestCase):
    def test_a_curved_majlis_is_drawn_and_said(self):
        rows, plan = BC.extract(SHAPED_VILLA), house()
        kept = copy.deepcopy(plan)
        model, notes = SA.apply_shapes(plan, rows, SHAPED_VILLA)
        self.assertEqual(plan, kept, "the model given is never changed")
        self.assertEqual(list(rooms_with_shapes(model)), [("level_0", "l0_majlis")])
        majlis = room_of(model, "l0_majlis")
        bay = majlis["bays"][0]
        self.assertEqual((bay["kind"], bay["edge"], bay["depth"]), ("semicircle", "E", 1.5))
        self.assertEqual(majlis["windows"], [], "the window on that wall moved into the bay")
        self.assertEqual([w["facet"] for w in bay["windows"]], [0])
        self.assertEqual(RS.check_room(majlis, 0.2), [])
        self.assertEqual(majlis["rect"], room_of(kept, "l0_majlis")["rect"], "its clear size is kept")
        self.assertEqual(notes, ["رُسم ما طلبتَه «مجلس بواجهة نصف دائرية» في «مجلس الرجال» في الدور الأرضي: بُني على "
                                 "جداره الشرقي بروز نصف دائري عرضه الصافي 3 م وعمقه 1.5 م. المقاس افترضه ACS لأنك لم "
                                 "تذكره، ويمكنك تعديله بالكتابة."])
        self.assertEqual(model["meta"]["assumptions"][-1:], notes)
        self.assertEqual(latin(notes[0]), [])
        # The living room's only outside wall is on the plot's edge: its angled wall is said.
        blocking, advisory = BC.check(model, rows, SHAPED_VILLA)
        self.assertEqual(blocking, [])
        self.assertEqual([a["message"] for a in advisory if a["code"] == BC.SHAPE_CODE],
                         ["طلبتَ «جدار مائل»، ولم يتّسع المخطط لرسمه على جدار خارجي دون أن يمسّ غرفة أخرى أو "
                          "بابًا أو موقفًا، أو يخرج عن المساحة القابلة للبناء، فرُسم هذا الجزء بجدران مستقيمة."])
        self.assertEqual(BC.not_done(rows, model, SHAPED_VILLA), [{"label": "جدار مائل", "shown": BC.UNPLACED_SHOWN}])
        self.assertEqual(SA._blocking(model, SHAPED_VILLA, rows), SA._blocking(plan, SHAPED_VILLA, rows),
                         "the review finds nothing new")
        print("PASS: «مجلس بواجهة نصف دائرية» gets a curved bay on its outside wall; the wall that did not fit is said")

    def test_a_bay_window_a_round_room_and_an_unnamed_facade(self):
        for brief, rid, kind, notes_left in (
                (VILLA + "، مجلس رجال بشباك بارز", "l0_majlis", "polygon3", []),
                (VILLA + "، اجعل المجلس دائري", "l0_majlis", "semicircle",
                 [{"label": "المجلس دائري", "shown": BC.PART_SHOWN}]),
                (VILLA + "، فيلا بواجهة منحنية", "l0_majlis", "semicircle", [])):
            with self.subTest(brief=brief):
                rows = BC.extract(brief)
                model, notes = SA.apply_shapes(house(), rows, brief)
                self.assertEqual(len(notes), 1)
                self.assertEqual([b["kind"] for b in room_of(model, rid)["bays"]], [kind])
                self.assertTrue(room_of(model, rid)["bays"][0]["windows"], "a bay has its window")
                self.assertEqual(BC.check(model, rows, brief)[0], [])
                self.assertEqual(BC.not_done(rows, model, brief), notes_left)
        print("PASS: a bay window, a round majlis (in part) and an unnamed curved façade are drawn")

    def test_the_room_he_names_by_name_takes_it(self):
        # Two majlis rooms (live check on the ready villa, 2026-12-12): «مجلس النساء دائري»
        # was drawn on «مجلس الرجال», the larger one. The words that tell their names apart
        # pick the room; «المجلس» alone still takes the first that fits.
        def two_majlis():
            plan = house()
            plan["floors"]["level_0"]["rooms"].append(
                room("l0_majlis_2", "مجلس النساء", "majlis", [9, 6, 4, 4], [("W", 2, 1.0)], [("S", 2, 1.2)]))
            return plan
        for brief, rid in ((VILLA + "، اجعل مجلس النساء دائري", "l0_majlis_2"),
                           (VILLA + "، اجعل جدار مجلس النساء منحنيًا", "l0_majlis_2"),
                           (VILLA + "، مجلس للنساء بواجهة نصف دائرية", "l0_majlis_2"),
                           (VILLA + "، اجعل مجلس الرجال دائري", "l0_majlis")):
            with self.subTest(brief=brief):
                rows = BC.extract(brief)
                model, notes = SA.apply_shapes(two_majlis(), rows, brief)
                self.assertEqual([r for _, r in rooms_with_shapes(model)], [rid])
                self.assertIn("في «%s»" % room_of(model, rid)["name"], notes[0])
                self.assertTrue(BC.shape_placed(model, rows[-1], brief))
        rows = BC.extract(VILLA + "، اجعل مجلس النساء دائري")
        self.assertEqual([r["id"] for _, r in BC.shape_hosts(two_majlis(), rows[-1], VILLA + "، اجعل مجلس النساء دائري")],
                         ["l0_majlis_2"], "the men's majlis is not where she asked")
        model, notes = SA.apply_shapes(two_majlis(), BC.extract(VILLA + "، اجعل المجلس دائري"), VILLA + "، اجعل المجلس دائري")
        self.assertEqual(len(notes), 1, "«المجلس» alone is drawn in one of them")
        print("PASS: «مجلس النساء دائري» is drawn in «مجلس النساء», not in the larger «مجلس الرجال»")

    def test_a_bay_keeps_a_stated_setback(self):
        # The majlis is the house's east end once the kitchen is gone: its bay is the building's edge.
        plan = house()
        plan["floors"]["level_0"]["rooms"] = [r for r in plan["floors"]["level_0"]["rooms"] if r["id"] != "l0_kitchen"]
        self.assertAlmostEqual(BC.setbacks(plan)["E"], 10.9)
        brief = VILLA + "، مجلس بواجهة نصف دائرية"
        model, _ = SA.apply_shapes(plan, BC.extract(brief), brief)
        self.assertEqual(room_of(model, "l0_majlis")["bays"][0]["edge"], "E")
        self.assertAlmostEqual(BC.setbacks(model)["E"], 9.4, msg="a setback is measured to the bay's outer face")
        brief = VILLA + "، والارتداد 10 م من الشرق، مجلس بواجهة نصف دائرية"
        rows = BC.extract(brief)
        model, notes = SA.apply_shapes(plan, rows, brief)
        self.assertEqual(len(notes), 1)
        self.assertEqual(room_of(model, "l0_majlis")["bays"][0]["edge"], "S", "the east wall would cross the 10 m")
        self.assertGreaterEqual(BC.setbacks(model)["E"], 10)
        self.assertEqual(BC.check(model, rows, brief)[0], [])
        # A written edit on a project whose stored requirements predate the setback row:
        # the brief's own words still hold the bay back.
        said = "اجعل واجهة المجلس نصف دائرية"
        edit_rows = [r for r in BC.extract(said) if r.get("metric") == BC.SHAPE_METRIC]
        model, _ = SA.apply_shapes(plan, edit_rows, said, brief=brief, requirements=[])
        self.assertNotEqual(room_of(model, "l0_majlis")["bays"][0]["edge"], "E")
        self.assertGreaterEqual(BC.setbacks(model)["E"], 10)
        # A side the plan already falls short of is never narrowed further.
        short = VILLA + "، والارتداد 12 م من الشرق، مجلس بواجهة نصف دائرية"
        model, _ = SA.apply_shapes(plan, BC.extract(short), short)
        self.assertAlmostEqual(BC.setbacks(model)["E"], 10.9)
        print("PASS: a bay never enters a setback the brief states; it is drawn on another outside wall")

    def test_a_bay_is_never_drawn_over_parking_or_into_a_new_review_note(self):
        # Live 2026-12-12 («اجعل المجلس دائري» on the ready villa): the bay took 0.9 m of a
        # parking stall in the front strip and the review said so only «للعلم».
        brief = VILLA + "، مجلس بواجهة نصف دائرية"
        stall = {"id": "parking_1", "kind": "paving", "name": "موقف سيارة 1", "rect": [9, 6, 2.5, 5.5]}
        plan = house()
        plan["site"]["features"] = [stall]
        model, notes = SA.apply_shapes(plan, BC.extract(brief), brief)
        self.assertEqual(len(notes), 1)
        majlis = room_of(model, "l0_majlis")
        self.assertNotEqual(majlis["bays"][0]["edge"], "E", "the east wall faces the stall")
        self.assertEqual(SA._overlap(RS.bounds(majlis), [9, 6, 11.5, 11.5]), 0)
        # Planting is no bar: the bay stands on the garden as it would on open ground.
        plan["site"]["features"] = [dict(stall, id="green_1", kind="green", name="حديقة")]
        model, _ = SA.apply_shapes(plan, BC.extract(brief), brief)
        east, rect = room_of(model, "l0_majlis"), room_of(house(), "l0_majlis")
        self.assertEqual(east["bays"][0]["edge"], "E")
        self.assertFalse(SA._site_ok({"site": {"w": 20, "d": 20, "features": [stall]}}, east, rect))
        # A stall the room's own rectangle already stands on is not the bay's doing.
        self.assertTrue(SA._site_ok({"site": {"w": 20, "d": 20, "features": [dict(stall, rect=[8, 6, 3, 5])]}},
                                    east, rect))
        # A note the review adds, blocking or «للعلم», keeps the plan as it was.
        real = SA._notes

        def louder(candidate, *a):
            found = real(candidate, *a)
            if found is not None and rooms_with_shapes(candidate):
                found[("PLOT_OUTSIDE_ENVELOPE", "للعلم: فراغ خارج المساحة القابلة للبناء")] += 1
            return found
        with patch.object(SA, "_notes", louder):
            model, notes = SA.apply_shapes(house(), BC.extract(brief), brief)
        self.assertEqual((notes, rooms_with_shapes(model)), ([], {}))
        print("PASS: a bay keeps off parking and paths, stands on planting, and adds no review note")

    def test_it_is_drawn_once(self):
        rows = BC.extract(SHAPED_VILLA)
        once, _ = SA.apply_shapes(house(), rows, SHAPED_VILLA)
        twice, notes = SA.apply_shapes(once, rows, SHAPED_VILLA)
        self.assertIs(twice, once)
        self.assertEqual(notes, [])
        again, _ = SA.apply_shapes(house(), rows, SHAPED_VILLA)
        self.assertEqual(again, once, "the same plan and words give the same shape")
        print("PASS: a shape already drawn is not drawn again, and the same request draws the same shape")

    def test_nothing_to_draw_returns_the_plan_as_it_was(self):
        plan = house()
        for brief in (VILLA, VILLA + "، صالة مثمنة، ودرج حلزوني", VILLA + "، أرض مثلثة"):
            with self.subTest(brief=brief):
                model, notes = SA.apply_shapes(plan, BC.extract(brief), brief)
                self.assertIs(model, plan)
                self.assertEqual(notes, [])
        print("PASS: a brief with nothing ACS draws leaves the plan as it was")

    def test_a_locked_room_is_never_changed(self):
        rows = BC.extract(SHAPED_VILLA)
        model, notes = SA.apply_shapes(house(), rows, SHAPED_VILLA, locked=[("level_0", "l0_majlis")])
        self.assertEqual((rooms_with_shapes(model), notes), ({}, []))
        print("PASS: the owner's locked room keeps its walls; the review says the shape was not drawn")

    def test_a_larger_villa_takes_three_shapes_quickly(self):
        brief = "فيلا دورين، مجلس رجال بواجهة نصف دائرية، وغرفة النوم الرئيسية بشباك بارز، وزاوية مشطوفة في الصالة"
        rows, plan = BC.extract(brief), json.loads(V3.read_text(encoding="utf-8"))
        started = time.monotonic()
        model, notes = SA.apply_shapes(plan, rows, brief)
        self.assertLess(time.monotonic() - started, 10, "a few checks of the plan, not a search")
        self.assertEqual(len(notes), 2)
        self.assertEqual(sorted(rooms_with_shapes(model)), [("level_1", "level_1_bedroom_1"), ("level_1", "level_1_living_1")])
        # The majlis's one free wall faces the 1.5 m west setback the plot's data states:
        # a bay there would narrow it, so the curved façade is said, not drawn.
        self.assertEqual(plan["site"]["setbacks_m"]["W"], 1.5)
        self.assertEqual(BC.not_done(rows, model, brief), [{"label": "مجلس رجال بواجهة نصف دائرية", "shown": BC.UNPLACED_SHOWN}])
        self.assertTrue(SA._no_worse(SA._notes(plan, brief, rows), SA._notes(model, brief, rows)),
                        "the review finds nothing new")
        for (template, rid), (bays, chamfers) in rooms_with_shapes(model).items():
            self.assertEqual(RS.check_room(room_of(model, rid, template), RS.wall_t_of(model, room_of(model, rid, template))), [])
        print("PASS: a two-storey villa takes a master bay window and an angled living room; "
              "the curved majlis that would cross the plot's setback is said")


class EveryPathThatSavesAPlan(unittest.TestCase):
    def store(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        return SQLitePlanStoreAdapter(db)

    def admitted(self, command):
        store = self.store()
        ws = S.workspace(store, PROJECT, ACTOR)
        rid = S._admit_generated(store, PROJECT, ACTOR, command, house(), ws, source_receipt=None, on_progress=None,
                                 note="V1", fresh_defaults=False)
        return S.workspace(store, PROJECT, ACTOR).get(rid).model

    def test_a_generated_plan_gets_it_and_a_plan_read_from_a_file_keeps_its_walls(self):
        rows = BC.extract(SHAPED_VILLA)
        model = self.admitted({"brief": SHAPED_VILLA, "requirements": rows, "expected_head": None})
        self.assertEqual(list(rooms_with_shapes(model)), [("level_0", "l0_majlis")])
        with patch.object(SA, "apply_shapes", side_effect=AssertionError("not for a plan read from a file")):
            read = self.admitted({"brief": SHAPED_VILLA, "requirements": rows, "expected_head": None,
                                  "source_id": "plan:read"})
        self.assertEqual(rooms_with_shapes(read), {})
        print("PASS: a generated or designed plan gets the shape; a plan read from his file keeps its own walls")

    def test_a_written_edit_draws_it_and_keeps_the_locks(self):
        ws, first = lock_workspace(house(), VILLA, BC.extract(VILLA))
        edited = admit_bound_chat_edit_candidate(ws, [{"text": "أضف شباك بارز للمجلس"}], expected_head=first.id,
                                                 candidate=house())
        self.assertEqual([b["kind"] for b in room_of(edited.model, "l0_majlis")["bays"]], ["polygon3"])
        self.assertTrue(ws.review(edited.id)["can_approve"])
        # A request with no shape in it changes nothing of the walls.
        moved = house()
        room_of(moved, "l0_kitchen")["windows"][0]["offset"] = 2.0
        plain = admit_bound_chat_edit_candidate(ws, [{"text": "حرّك نافذة المطبخ"}], expected_head=edited.id,
                                                candidate=moved)
        self.assertEqual(rooms_with_shapes(plain.model), {})
        print("PASS: «أضف شباك بارز للمجلس» is drawn by ACS on a written edit")


if __name__ == "__main__":
    unittest.main(verbosity=1)
