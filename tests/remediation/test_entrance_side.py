"""The entrance side the owner states is a requirement, and an edit can move it.

GM decision 07 (2026-12-08): «المدخل من الشمال»، «مدخل العائلة من الشمال»، «المدخل الرئيسي
على الشارع الشرقي»، «باب البيت جهة الجنوب» are the owner's requirement for the side of the
main entrance (for a building of flats, its lobby's), «يدخل ضيف المجلس من الشرق» for the
guests' entrance: a row (stated_entrance_side), read alike by acs_brief_check and the page
(brief-program.mjs), that the review holds the plan's ground entrance door to, that the free
layout mirror and the entrance door step turn to, and that a chat edit («انقل المدخل إلى
الشرق») moves. A brief that states no side gets no row and nothing changes. The plans are
the live G-102 job's (test_entrance_faces_street), laid out and given their door for free.
"""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_brief_check as BC  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_plot_rules as P  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_residential_generation as R  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import test_entrance_faces_street as G102  # noqa: E402  (its fixture, brief, plot and helpers)
from acs_plan_bridge import admit_bound_chat_edit_candidate, existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402

FIXTURES = HERE / "fixtures"
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"
MAIN = "brief-entrance-side"
SUFFIX = " صحّح التصميم أو غيّر طلبك قبل الاعتماد."
# (brief, side, the words the row quotes)
STATED = [
    ("فيلا دورين على أرض 20 × 30 م، المدخل من الشمال.", "N", "المدخل من الشمال"),
    ("فيلا دورين، مدخل العائلة من الشمال، ومجلس للضيوف", "N", "مدخل العائلة من الشمال"),
    ("عمارة سكنية ثلاثة أدوار، المدخل الرئيسي على الشارع الشرقي", "E", "المدخل الرئيسي على الشارع الشرقي"),
    ("عمارة سكنية، والمدخل الرئيسيّ من الشَّرق", "E", "المدخل الرئيسيّ من الشَّرق"),
    ("بيت شعبي، باب البيت جهة الجنوب", "S", "باب البيت جهة الجنوب"),
    ("فيلا، تدخل الأسرة من الغرب عبر ردهة", "W", "تدخل الأسرة من الغرب"),
    ("فيلا بمجلس كبير، والمدخل من الشمال", "N", "المدخل من الشمال"),
    # Study corpus 2026-12-10: «واحد» between the entrance and its side.
    ("مقر مختبرات، ومخازن ومطعم، ومدخل رئيسي واحد من الجنوب، وكتل متطابقة", "S", "مدخل رئيسي واحد من الجنوب"),
]
NOT_STATED = [
    "عمارة سكنية، المدخل على الشارع",                        # the street's side, already handled
    G102.BRIEF,                                              # «الشارع من الجنوب»: a street, not an entrance
    "فيلا، مدخل السيارات من الشمال",                        # the cars' gate
    "فيلا، لا أريد المدخل من الشمال",                       # ruled out
    "فيلا، المدخل من الشمال الشرقي",                        # a corner, not a side
    "فيلا، المدخل من الشمال، والمدخل الرئيسي من الشرق",     # two sides for one entrance: unclear
    "عمارة، مدخل كل شقة من بسطة الدرج",
    "فيلا، المدخل من الخلف",
    "فيلا دورين بمجلس رجال بمدخل مستقل ودورة مياه",
]
GUEST = ("فيلا بمجلس رجال، يدخل ضيف المجلس من الشرق، بينما تدخل الأسرة من الشمال",
         [("main", "N", "تدخل الأسرة من الشمال"), ("guest", "E", "ضيف المجلس من الشرق")])
# 2026-12-08: the guests' side was read from the first guest word over any words, so «مجلس
# كبير يطل من الشمال …، وباب خاص للضيوف من الشرق» put the guest door north, and a comma or
# the family's entrance did not stop it. (brief, the guest door's side, the rows)
GUEST_CLAUSES = [
    ("مجلس كبير يطل من الشمال على الحديقة، وباب خاص للضيوف من الشرق", "E", [("guest", "E", "ضيوف من الشرق")]),
    ("مجلس كبير يطل من الشمال على الحديقة، وباب خاص للضيوف", None, []),
    ("فيلا فيها مجلس رجال كبير، والمدخل من الشمال، وباب خاص للمجلس", None, [("main", "N", "المدخل من الشمال")]),
    ("باب خاص للضيوف، وغرفة نوم من الشرق", None, []),
    ("فيلا مع مجلس وباب خاص للمجلس من الجنوب، والمدخل الرئيسي من الشمال", "S",
     [("main", "N", "المدخل الرئيسي من الشمال"), ("guest", "S", "مجلس من الجنوب")]),
    ("فيلا بمجلس رجال من الغرب وباب خاص للضيوف", "W", [("guest", "W", "مجلس رجال من الغرب")]),
    ("ضيوف المجلس من الشرق، والعائلة من الشمال", "E", [("guest", "E", "ضيوف المجلس من الشرق")]),
]


def entrance_rows(rows):
    return [r for r in rows if isinstance(r, dict) and r.get("metric") == "stated_entrance_side"]


def node(script, payload):
    path = shutil.which("node")
    assert path is not None, "node runs the page's own reader"
    result = subprocess.run([path, "--input-type=module", "-e", script], cwd=ROOT, check=True,
                            input=json.dumps(payload).encode(), stdout=subprocess.PIPE)
    return json.loads(result.stdout)


PAGE = ("import fs from 'node:fs';"
        "import {entranceSides,buildBriefProgram,requirementLabel} from './public/app/core/brief-program.mjs';"
        "const input=JSON.parse(fs.readFileSync(0,'utf8'));const program=buildBriefProgram(input.form);"
        "process.stdout.write(JSON.stringify({rows:input.briefs.map(entranceSides),program,"
        "labels:program.requirements.map(requirementLabel)}));")


def built(brief, plot=G102.PLOT, rows=None):
    """The live G-102 layout through the free layout stage and the free entrance door step
    (no request is sent), for ``brief`` and its rows."""
    rows = entrance_rows(BC.extract(brief)) if rows is None else rows
    with patch.object(U, "call_llm", side_effect=G102.no_call):
        out = R.prepare_layout(G102.layout(), brief, copy.deepcopy(rows), {"used": 0, "limit": 8},
                               plot=copy.deepcopy(plot) if plot else None)
    R._entrance_door(out, plot, A.dwelling_kind(out), BC.stated_side(rows, brief))
    return out


def lobby(model):
    return next(r for r in model["floors"][G102.GROUND]["rooms"] if r["id"] == G102.GROUND + "_lobby")


def lobby_doors(model):
    return [(d["edge"], d["offset"]) for d in lobby(model)["doors"]]


def rows_of(brief):
    return entrance_rows(BC.extract(brief))


def checked(model, brief, rows=None):
    blocking, advisory = BC.check(model, rows_of(brief) if rows is None else rows, brief)
    return [(f["code"], f["requirement_id"], f["message"]) for f in blocking + advisory]


def room(rid, name, role, rect, doors=(), windows=()):
    return {"id": rid, "name": name, "role": role, "rect": rect, "unit_id": "villa", "walls": ["N", "S", "E", "W"],
            "doors": [{"id": "d_%s_%d" % (rid, i), "edge": e, "offset": o, "width": w, "height": 2.1}
                      for i, (e, o, w) in enumerate(doors)],
            "windows": [{"id": "w_%s_%d" % (rid, i), "edge": e, "offset": o, "width": w, "height": 1.2, "sill": 0.9}
                        for i, (e, o, w) in enumerate(windows)],
            "points": []}


def house():
    """A one-storey house: its entrance in the north-west corner (outside walls N and W) with
    its door on the north; the majlis to the south with its guests' door on the south."""
    rooms = [
        room("l0_entrance", "المدخل", "entrance", [0, 0, 3, 3], [("N", 1.5, 1.1), ("E", 1.5, 1.0)]),
        room("l0_living", "صالة", "living", [3, 0, 6, 6], [("W", 1.5, 1.0), ("W", 4.5, 0.9), ("E", 3, 0.9), ("S", 3, 1.0)],
             [("N", 3, 1.5)]),
        room("l0_bed", "غرفة نوم", "bedroom", [0, 3, 3, 3], [("E", 1.5, 0.9)], [("W", 1.5, 1.2)]),
        room("l0_kitchen", "مطبخ", "kitchen", [9, 0, 3, 6], [("W", 3, 0.9)], [("E", 3, 1.2)]),
        room("l0_majlis", "مجلس الرجال", "majlis", [3, 6, 6, 4], [("N", 3, 1.0), ("S", 3, 1.1)], [("E", 2, 1.5)]),
    ]
    return {"meta": {"type": "villa"}, "wall_t": 0.2, "wall_h": 3, "floor_height": 3.2, "site": {"w": 20, "d": 20},
            "levels": [{"id": "L0", "name": "الدور الأرضي", "index": 0, "template": "level_0"}],
            "floors": {"level_0": {"rooms": rooms}}}


class TheOwnerStatesASide(unittest.TestCase):
    def test_service_entrance_is_a_distinct_direction_on_both_readers(self):
        brief = "مدخل رئيسي شمالي، ومدخل خدمة شرقي مستقل"
        rows = rows_of(brief)
        self.assertEqual([(r["role"], r["expected"]) for r in rows], [("main","N"),("service","E")])
        page = node(PAGE, {"briefs":[brief],"form":{"brief":brief,"type":"residential","width":"20","depth":"25","levels":"2","rows":[]}})
        self.assertEqual([(r["role"],r["expected"]) for r in page["rows"][0]], [("main","N"),("service","E")])
        model = house()
        room_ = room("service","ردهة الخدمة","corridor",[12,0,2,3],[("E",1.5,.9)])
        model["floors"]["level_0"]["rooms"].append(room_)
        self.assertEqual(BC.entrance_sides(model,"main"), {"N"})
        self.assertEqual(BC.entrance_sides(model,"service"), {"E"})
        self.assertEqual(BC.stated_side(rows,brief,"service"),"E")
        room_["doors"]=[]
        self.assertIsNone(BC.entrance_sides(model,"service"))

    def test_a_stated_main_side_is_a_row_quoting_his_words(self):
        for brief, side, words in STATED:
            with self.subTest(brief=brief):
                rows = rows_of(brief)
                self.assertEqual(len(rows), 1, rows)
                row = rows[0]
                self.assertEqual((row["id"], row["role"], row["expected"], row["shown"], row["label"]),
                                 (MAIN, "main", side, BC.SIDE_NAME[side], "المدخل الرئيسي"))
                self.assertEqual((row["source"], row["source_id"], row["confirmed"]), ("requested", BC.SOURCE_ID, True))
                self.assertEqual(row["evidence"], words)
                self.assertEqual(brief[row["source_span"]["start"]:row["source_span"]["end"]], words)
                self.assertEqual(BC.stated_side([], brief), side)
                self.assertEqual(BC.stated_side(rows), side, "the row, as the generators read it")
        print("PASS: a main entrance side stated in words is a row quoting them")

    def test_the_guests_entrance_is_its_own_row(self):
        brief, expected = GUEST
        rows = rows_of(brief)
        self.assertEqual([(r["role"], r["expected"], r["evidence"]) for r in rows], expected)
        self.assertEqual([r["id"] for r in rows], [MAIN, MAIN + "-2"])
        self.assertEqual(rows[1]["label"], "مدخل الضيوف")
        self.assertEqual(P.guest_entrance_side(brief), "E", "the side the guest door is placed on")
        self.assertEqual((BC.stated_side(rows), BC.stated_side(rows, role="guest")), ("N", "E"))
        # The live corner duplex brief says both.
        duplex = (FIXTURES / "brief_reader" / "corner_duplex_brief.txt").read_text(encoding="utf-8")
        self.assertEqual([(r["role"], r["expected"], r["evidence"]) for r in rows_of(duplex)],
                         [("main", "N", "تدخل الأسرة من الشمال"), ("service", "W", "باب خدمة غربي"), ("guest", "E", "ضيف المجلس من الشرق")])
        print("PASS: «يدخل ضيف المجلس من الشرق» is the guests' row beside the family's")

    def test_the_guests_side_is_read_from_their_own_words(self):
        for brief, side, expected in GUEST_CLAUSES:
            with self.subTest(brief=brief):
                self.assertEqual(P.guest_entrance_side(brief), side, "the side the guest door is placed on")
                rows = rows_of(brief)
                self.assertEqual([(r["role"], r["expected"], r["evidence"]) for r in rows], expected)
                for row in rows:
                    self.assertEqual(brief[row["source_span"]["start"]:row["source_span"]["end"]], row["evidence"])
        page = node("import fs from 'node:fs';import {guestEntranceSide} from './public/app/core/brief-program.mjs';"
                    "process.stdout.write(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map(guestEntranceSide)));",
                    [b for b, _, _ in GUEST_CLAUSES] + [GUEST[0]])
        self.assertEqual(page, [s for _, s, _ in GUEST_CLAUSES] + ["E"], "the page's twin reads the same side")
        print("PASS: the guests' door is read from their own words, never across a clause or from a view")

    def test_no_side_stated_no_row(self):
        for brief in NOT_STATED:
            with self.subTest(brief=brief):
                self.assertEqual(rows_of(brief), [])
                self.assertIsNone(BC.stated_side([], brief))
        print("PASS: the street alone, the cars' gate, a corner, a negation or two sides make no row")

    def test_the_page_reads_the_same_rows(self):
        briefs = [b for b, _, _ in STATED] + NOT_STATED + [GUEST[0], "فيلا، باب خاص للضيوف من الجنوب",
                                                           "مجلس الضيوف بمدخل خاص من الغرب، ومدخل للعائلة"]
        briefs += [b for b, _, _ in GUEST_CLAUSES]
        form = {"brief": "فيلا سكنية على أرض 20 × 25 م. المدخل من الشمال، ويدخل ضيف المجلس من الشرق.",
                "type": "residential", "width": "20", "depth": "25", "levels": "2", "rows": []}
        page = node(PAGE, {"briefs": briefs, "form": form})
        self.assertEqual(page["rows"], [rows_of(b) for b in briefs], "Python and the page build the same rows")
        program = page["program"]
        sent = entrance_rows(program["requirements"])
        self.assertEqual([(r["id"], r["role"], r["expected"]) for r in sent], [(MAIN, "main", "N"), (MAIN + "-2", "guest", "E")])
        self.assertEqual([label for label, r in zip(page["labels"], program["requirements"]) if r in sent],
                         ["المدخل الرئيسي", "مدخل الضيوف"], "the card names each row")
        for row in sent:
            self.assertEqual(program["brief"][row["source_span"]["start"]:row["source_span"]["end"]], row["evidence"])
        # The server keeps the rows the page sends, and reads the same ones when it sends none.
        others = [r for r in program["requirements"] if r not in sent]
        command = {"brief": program["brief"], "requirements": program["requirements"]}
        self.assertEqual(S.stated_rows(command), S.stated_size_rows(command))
        self.assertEqual(entrance_rows(S.stated_rows({"brief": program["brief"], "requirements": others})), sent)
        print("PASS: the page's rows are Python's, and the server's")


class TheServerAddsTheRow(unittest.TestCase):
    def test_a_residential_brief_gets_its_row_and_nothing_else_changes(self):
        brief = G102.BRIEF + "\nالمدخل من الجنوب"
        rows = S.stated_rows({"brief": brief, "requirements": []})
        self.assertEqual([(r["id"], r["expected"]) for r in entrance_rows(rows)], [(MAIN, "S")])
        taken = [{"id": MAIN, "metric": "unit_count", "expected": 6, "source": "inferred", "confirmed": True}]
        self.assertEqual([r["id"] for r in entrance_rows(S.stated_rows({"brief": brief, "requirements": taken}))],
                         ["read-" + MAIN], "an id the page used is not taken twice")
        for command in ({"brief": G102.BRIEF, "requirements": []},
                        {"brief": brief, "requirements": [], "source_id": "plan:read"},
                        {"brief": "مستودع تبريد، المدخل من الشمال، 4 أرصفة تحميل", "requirements": []}):
            with self.subTest(command=command):
                # FB-06: the designer's rows (the plot, the docks) are added too, and nothing else.
                self.assertEqual([r for r in S.stated_rows(command) if r.get("metric") not in S.DESIGNER_METRICS],
                                 S.stated_size_rows(command))
        print("PASS: the server adds the stated side for a residential brief, and nothing else")


class TheReviewMeasuresIt(unittest.TestCase):
    def test_the_entrance_on_the_stated_side_passes_and_on_another_is_a_mismatch(self):
        south_brief = G102.BRIEF + "\nالمدخل من الجنوب"
        south = built(south_brief)
        self.assertEqual(lobby_doors(south), [("S", 1.6)])
        self.assertEqual(BC.entrance_sides(south, "main", south_brief), {"S"})
        self.assertEqual(checked(south, south_brief), [], "the entrance is where he asked")
        north_brief = G102.BRIEF + "\nالمدخل من الشمال"
        self.assertEqual(checked(south, north_brief),
                         [("REQUIREMENT_MISMATCH", MAIN, "المدخل الرئيسي: طلبتَ الشمال، وفي التصميم الجنوب." + SUFFIX)])
        # The owner may take the design's side instead (accept_design_value).
        row = rows_of(north_brief)[0]
        self.assertEqual((BC.design_value(south, row, north_brief), BC.shown(row, "S")), ("S", "الجنوب"))
        self.assertIn("stated_entrance_side", BC.ACCEPTABLE)
        print("PASS: «طلبتَ الشمال، وفي التصميم الجنوب» blocks; the stated side passes")

    def test_the_owner_may_take_the_designs_side_in_the_review(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        brief = G102.BRIEF + "\nالمدخل من الشمال"
        south = built(G102.BRIEF + "\nالمدخل من الجنوب")
        head = DW.admit(store, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                                "resume_command": {"brief": brief, "action": "design"}}, south)
        found = [f for f in S.view(store, PROJECT, ACTOR)["review_findings"] if f["requirement_id"] == MAIN]
        self.assertEqual([(f["code"], f["message"], f.get("accept_design_value")) for f in found],
                         [("REQUIREMENT_MISMATCH", "المدخل الرئيسي: طلبتَ الشمال، وفي التصميم الجنوب." + SUFFIX, True)])
        result = S.accept_design_value(store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": head,
                                                               "requirement_id": MAIN, "confirmed": True})
        after = S.view(store, PROJECT, ACTOR, result["head"])
        self.assertEqual([f for f in after["review_findings"] if f["requirement_id"] == MAIN], [])
        self.assertTrue(after["brief"].endswith("\nقرار المالك في المراجعة (بدل الشمال): المدخل الرئيسي: الجنوب"))
        print("PASS: «غيّر طلبك إلى ما في التصميم» takes the design's side")

    def test_a_plan_without_an_entrance_door_is_a_note(self):
        brief = G102.BRIEF + "\nالمدخل من الجنوب"
        blocking, advisory = BC.check(G102.layout(), rows_of(brief), brief)
        self.assertEqual(blocking, [])
        self.assertEqual([(f["requirement_id"], f["severity"]) for f in advisory], [(MAIN, "advisory")])
        self.assertIn("المدخل الرئيسي: طلبتَ الجنوب، ولم يجد ACS في التصميم باب مدخل خارجي في الدور الأرضي",
                      advisory[0]["message"])
        print("PASS: no entrance door to measure is said, as other unmeasured rows are")

    def test_a_flat_door_is_not_the_building_entrance(self):
        # The flats' own entrances open onto the lobby; only the common lobby's outside door counts.
        brief = G102.BRIEF + "\nالمدخل من الجنوب"
        model = built(brief)
        lobby(model)["doors"] = [d for d in lobby(model)["doors"] if d["edge"] != "S"]
        self.assertIsNone(BC.entrance_sides(model, "main", brief))
        print("PASS: a building of flats is entered through its lobby, not a flat's door")

    def test_a_duplex_is_entered_through_its_family_entrance(self):
        # The live corner duplex: a lobby for the upper flat beside the duplex's own family entrance.
        model = json.loads((FIXTURES / "floor_program" / "corner_duplex_layout.unrepaired").read_text(encoding="utf-8"))
        brief = (FIXTURES / "brief_reader" / "corner_duplex_brief.txt").read_text(encoding="utf-8")
        self.assertEqual([c for c, _, _ in checked(model, brief)], ["BRIEF_NOT_COMPARED"] * 3,
                         "its layout before the openings: no door to measure yet")
        rooms = {r["id"]: r for r in model["floors"]["level_0"]["rooms"]}
        rooms["level_0_entrance_1"]["doors"] = [{"id": "d_family", "edge": "N", "offset": 1.95, "width": 1.1, "height": 2.1}]
        rooms["level_0_majlis_1"]["doors"] = [{"id": "d_guests", "edge": "E", "offset": 2.4, "width": 1.1, "height": 2.1}]
        rooms["level_0_kitchen_1"]["doors"] = [{"id": "d_service", "name": "باب خدمة", "edge": "W", "offset": 2.1, "width": 1.1, "height": 2.1}]
        self.assertEqual((BC.entrance_sides(model, "main", brief), BC.entrance_sides(model, "guest", brief)), ({"N"}, {"E"}))
        self.assertEqual(checked(model, brief), [])
        rooms["level_0_majlis_1"]["doors"][0]["edge"] = "N"
        self.assertEqual(checked(model, brief),
                         [("REQUIREMENT_MISMATCH", MAIN + "-3", "مدخل الضيوف: طلبتَ الشرق، وفي التصميم الشمال." + SUFFIX)])
        print("PASS: the duplex's family door is its main entrance, the majlis door its guests'")

    def test_the_side_is_read_against_the_north_of_a_read_plan(self):
        brief = G102.BRIEF + "\nالمدخل من الشمال"
        model = built(G102.BRIEF + "\nالمدخل من الجنوب")
        model["meta"]["acs_plan_source"] = {"north": "down"}       # his drawing's north is at its foot
        self.assertEqual(BC.entrance_sides(model, "main", brief), {"N"})
        self.assertEqual(checked(model, brief), [])
        model["meta"]["acs_plan_source"] = {"north": "right"}      # its foot is then east
        self.assertEqual(BC.entrance_sides(model, "main", brief), {"E"})
        print("PASS: a plan read with its north elsewhere is measured on the world's sides")

    def test_the_guests_door_is_the_majlis_outside_door(self):
        brief = "فيلا دور واحد، يدخل ضيف المجلس من الجنوب، والمدخل من الشمال"
        model = house()
        self.assertEqual((BC.entrance_sides(model, "main", brief), BC.entrance_sides(model, "guest", brief)), ({"N"}, {"S"}))
        self.assertEqual(checked(model, brief), [])
        east = "فيلا دور واحد، يدخل ضيف المجلس من الشرق، والمدخل من الشمال"
        self.assertEqual(checked(model, east),
                         [("REQUIREMENT_MISMATCH", MAIN + "-2", "مدخل الضيوف: طلبتَ الشرق، وفي التصميم الجنوب." + SUFFIX)])
        majlis = next(r for r in model["floors"]["level_0"]["rooms"] if r["role"] == "majlis")
        majlis["doors"] = [d for d in majlis["doors"] if d["edge"] != "S"]
        self.assertEqual(checked(model, east)[0][:2], ("BRIEF_NOT_COMPARED", MAIN + "-2"))
        print("PASS: the guests' row is held to the majlis's outside door")


class TheGeneratorsTurnToIt(unittest.TestCase):
    def test_the_free_mirror_turns_the_layout_to_the_stated_side(self):
        drawn = G102.layout()
        self.assertEqual(G102.entrance_sides(drawn), {"N"}, "the planner drew the lobby at the north")
        # A corner plot: a street on either side, so the street alone turns nothing; his word does.
        corner = dict(G102.PLOT, streets=["N", "S"])
        self.assertEqual(built(G102.BRIEF, corner)["floors"][G102.GROUND], built(G102.BRIEF + "\nالمدخل من الشمال",
                                                                                 corner)["floors"][G102.GROUND])
        for plot in (corner, None):
            with self.subTest(plot=plot):
                brief = G102.BRIEF + "\nالمدخل من الجنوب"
                out = built(brief, plot)
                self.assertEqual(G102.rect(out, G102.GROUND + "_lobby"), [8.4, 17.0, 3.2, 5.0])
                self.assertEqual(lobby_doors(out), [("S", 1.6)])
                self.assertEqual(G102.box(out), G102.box(drawn))
                # FB-14: G-102's flats keep their D1-31 bedrooms (behind bedroom 3 or a bathroom) for the review.
                self.assertEqual([i for i in A.issues(out, doors=False) if not (i.get("via_room") or i.get("via_wet"))], [])
                self.assertIn("عُكس توزيع المبنى كله دون طلب إضافي ليكون المدخل الرئيسي من الجنوب كما في وصفك",
                              out["meta"]["assumptions"][0])
                self.assertEqual(checked(out, brief), [])
        print("PASS: the free mirror puts the entrance on the side he states, a corner plot or none")

    def test_his_side_wins_over_the_street_and_no_mirror_is_reported(self):
        # The street is south (G-102's mirror would turn the lobby to it); he wants the north.
        north = built(G102.BRIEF + "\nالمدخل من الشمال")
        self.assertEqual(lobby_doors(north), [("N", 1.6)])
        self.assertFalse(any("عُكس" in a for a in north["meta"]["assumptions"]))
        self.assertEqual(checked(north, G102.BRIEF + "\nالمدخل من الشمال"), [])
        # The east: no mirror puts the lobby there, and the review says so.
        east = built(G102.BRIEF + "\nالمدخل من الشرق")
        self.assertEqual(lobby_doors(east), [("N", 1.6)])
        self.assertEqual(checked(east, G102.BRIEF + "\nالمدخل من الشرق"),
                         [("REQUIREMENT_MISMATCH", MAIN, "المدخل الرئيسي: طلبتَ الشرق، وفي التصميم الشمال." + SUFFIX)])
        print("PASS: his side wins over the street's; where no mirror can, the review reports it")

    def test_a_room_he_places_on_that_axis_keeps_the_layout(self):
        brief = G102.BRIEF + "\nالمدخل من الجنوب"
        kept = built(brief + "\nغرف النوم على الجهة الشمالية")
        self.assertEqual(G102.rect(kept, G102.GROUND + "_lobby"), [8.4, 2.0, 3.2, 5.0], "his bedrooms stay north")
        self.assertEqual(checked(kept, brief + "\nغرف النوم على الجهة الشمالية")[0][:2], ("REQUIREMENT_MISMATCH", MAIN))
        turned = built(brief + "\nالمطبخ في الجهة الغربية")
        self.assertEqual(G102.rect(turned, G102.GROUND + "_lobby"), [8.4, 17.0, 3.2, 5.0], "a north-south turn keeps the west")
        print("PASS: a side he names for a room on the mirror's axis keeps the layout")

    def test_the_entrance_door_turns_to_his_side(self):
        brief = "فيلا دور واحد، المدخل من الغرب"
        model = house()
        self.assertEqual(A.dwelling_kind(model, brief), A.SINGLE_DWELLING)
        self.assertEqual(checked(model, brief)[0][:2], ("REQUIREMENT_MISMATCH", MAIN))
        for want in (None, "N", "E"):
            same = copy.deepcopy(model)
            self.assertFalse(R._entrance_door(same, None, A.SINGLE_DWELLING, want), want)
            self.assertEqual(same, model, "no side stated, already there, or no outside wall there: as drawn")
        self.assertTrue(R._entrance_door(model, None, A.SINGLE_DWELLING, "W"))
        entrance = model["floors"]["level_0"]["rooms"][0]
        self.assertEqual([(d["edge"], d["offset"]) for d in entrance["doors"]], [("W", 1.5), ("E", 1.5)])
        self.assertEqual(model["meta"]["assumptions"], ["نُقل باب الدخول الرئيسي في «المدخل» إلى جداره من جهة الغرب كما في "
                                                        "وصفك؛ راجع موقعه."])
        self.assertEqual(A.issues(model), [])
        self.assertEqual(checked(model, brief), [])
        print("PASS: the free door step moves the entrance door to the outside wall on his side")

    def test_the_openings_stage_is_told_the_side(self):
        class Asked(Exception):
            pass

        def told(brief, rows):
            seen = []

            def provider(text, **kw):
                seen.append(kw.get("system_override"))
                raise Asked()

            with patch.object(U, "call_llm", side_effect=provider):
                with self.assertRaises(Asked):
                    R.detail(G102.layout(), brief, {"used": 0, "limit": 8}, requirements=rows, plot=copy.deepcopy(G102.PLOT))
            return seen[0]

        brief = G102.BRIEF + "\nالمدخل من الجنوب"
        self.assertEqual(told(brief, rows_of(brief)), told(G102.BRIEF, []) + R.ENTRANCE_SIDE_OPENINGS % "S")
        self.assertNotIn("main entrance on side", told(G102.BRIEF, []))
        print("PASS: the openings request names his side only when he states one")

    def test_the_fallback_layouts_face_his_side_where_they_can(self):
        import acs_plot_layout as L
        import acs_residential_layout as RL
        import test_plot_rules as TP
        import test_residential_layout_fallback as TF
        street = "عمارة دورين، كل دور شقتين. جهة الشارع: جنوب"
        self.assertEqual(BC.entrance_sides(RL.propose(street, TF.program()), "main", street), {"S"})
        brief = street + "\nالمدخل من الشمال"
        rows = TF.program() + rows_of(brief)
        b = RL.propose(brief, rows)
        self.assertEqual((BC.entrance_sides(b, "main", brief), checked(b, brief, rows)), ({"N"}, []))
        units = TP.program(levels=2, units=4, per_level=2)
        flats = "عمارة سكنية\nتوزيع الشقق من الأرضي إلى الأعلى: 2، 2."
        for said, side in (("", "N"), ("\nالمدخل من الجنوب", "S"), ("\nالمدخل من الشرق", "N")):
            with self.subTest(said=said):
                brief = flats + said
                rules = P.resolve({"streets": ["N", "S"] if side == "S" or not said else ["N", "E"],
                                   "parking": {"placement": "none"}}, brief, units, "C")
                b = L.propose(brief, units + rows_of(brief), rules)
                self.assertIsNotNone(b, "a stated side never costs the fallback its layout")
                self.assertEqual(BC.entrance_sides(b, "main", brief), {side})
        # A confirmed floor program's fallback: his side where no street is known, or on a corner.
        import acs_floor_layout as FL
        import acs_floor_program as F
        import test_floor_program as TFP
        program = TFP.simple_program()
        confirmed = [r for r in TFP.base_rows() if r["metric"] not in ("building_width_m", "building_depth_m", "unit_count")]
        confirmed = [dict(r, expected=2) if r["metric"] == "level_count" else r for r in confirmed]
        confirmed += [{"id": "units", "metric": "unit_count", "expected": 2, "confirmed": True, "source": "inferred"}]
        confirmed += F.requirement_rows(program)
        for streets, said, side in (([], "", "N"), ([], "\nالمدخل من الجنوب", "S"), (["N", "S"], "\nالمدخل من الجنوب", "S"),
                                    (["N"], "\nالمدخل من الجنوب", "N")):
            with self.subTest(streets=streets, said=said):
                own = copy.deepcopy(program)
                own["site"]["street_sides"] = streets
                brief = TFP.BRIEF + said
                b = FL.propose(own, brief, confirmed + rows_of(brief))
                self.assertEqual(BC.entrance_sides(b, "main", brief), {side})
        print("PASS: the fallback layouts face his side where they can, else the street as before")


def lock_workspace(model, brief, requirements):
    ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
    first = ws.propose(copy.deepcopy(model), brief=brief, requirements=copy.deepcopy(requirements),
                       expected_head=None, note="V1")
    return ws, first


def mismatches(review):
    return [i["message"] for i in review["issues"]
            if i.get("code") == "REQUIREMENT_MISMATCH" and i.get("requirement_id") == MAIN]


class AChatEditMovesIt(unittest.TestCase):
    def test_the_side_asked_for_in_the_chat_is_the_new_row(self):
        brief = G102.BRIEF + "\nالمدخل من الشمال"
        north, south = built(brief), built(G102.BRIEF + "\nالمدخل من الجنوب")
        ws, first = lock_workspace(north, brief, rows_of(brief))
        self.assertEqual(mismatches(ws.review(first.id)), [])
        edited = admit_bound_chat_edit_candidate(ws, [{"text": "انقل المدخل إلى الجنوب"}], expected_head=first.id,
                                                 candidate=copy.deepcopy(south))
        self.assertEqual(mismatches(ws.review(edited.id)), [], "the south entrance he asked for passes")
        row = next(r for r in json.loads(edited.requirements_json) if r["id"] == MAIN)
        self.assertEqual((row["expected"], row["shown"], row["source_id"], row["evidence"]),
                         ("S", "الجنوب", BC.CHAT_SOURCE, "المدخل الرئيسي: الجنوب"))
        self.assertEqual(edited.brief[row["source_span"]["start"]:row["source_span"]["end"]], row["evidence"])
        self.assertTrue(edited.brief.endswith("\n" + BC.CHAT_LEAD + " (بدل الشمال): المدخل الرئيسي: الجنوب"))
        self.assertEqual(edited.model["meta"]["assumptions"][0],
                         "غيّر تعديلك بالكتابة طلبك: المدخل الرئيسي من الشمال إلى الجنوب. تُراجع هذه النسخة على طلبك الجديد.")
        # The new version is held to the new side: the north plan no longer passes it.
        self.assertEqual([m for _, _, m in checked(north, edited.brief, json.loads(edited.requirements_json))],
                         ["المدخل الرئيسي: طلبتَ الجنوب، وفي التصميم الشمال." + SUFFIX])
        self.assertEqual(BC.stated_side(json.loads(edited.requirements_json), edited.brief), "S",
                         "a new generation turns to the side he asked for last")
        print("PASS: «انقل المدخل إلى الجنوب» moves the row, and the new plan is checked against it")

    def test_the_request_words(self):
        brief = G102.BRIEF + "\nالمدخل من الشمال"
        north, south = built(brief), built(G102.BRIEF + "\nالمدخل من الجنوب")
        rows = rows_of(brief)

        def follow(text, rows=rows):
            _, after, changes = BC.follow_chat_request(north, south, brief, rows, text)
            return changes, [(r["role"], r["expected"], r["source_id"]) for r in entrance_rows(after)]

        self.assertEqual(follow("خل المدخل من الجنوب"),
                         ([("المدخل الرئيسي", "الشمال", "الجنوب")], [("main", "S", BC.CHAT_SOURCE)]))
        self.assertEqual(follow("انقل المدخل من الشمال إلى الشرق"),
                         ([("المدخل الرئيسي", "الشمال", "الشرق")], [("main", "E", BC.CHAT_SOURCE)]))
        kept = [("main", "N", BC.SOURCE_ID)]
        self.assertEqual(follow("عالج الملاحظة التالية مع الحفاظ على المتطلبات المؤكدة: انقل المدخل إلى الجنوب"), ([], kept))
        self.assertEqual(follow("كبّر المطبخ إلى 5 × 4 م"), ([], kept))
        self.assertEqual(follow("انقل مدخل الضيوف إلى الشرق"), ([], kept), "the family's row is not the guests'")
        guest_brief, _ = GUEST
        guest_rows = rows_of(guest_brief)
        _, after, changes = BC.follow_chat_request(north, south, guest_brief, guest_rows, "انقل مدخل الضيوف إلى الغرب")
        self.assertEqual(changes, [("مدخل الضيوف", "الشرق", "الغرب")])
        self.assertEqual([(r["role"], r["expected"]) for r in entrance_rows(after)], [("main", "N"), ("guest", "W")])
        print("PASS: «خل المدخل من الجنوب» and «من الشمال إلى الشرق» move it; keeping the requirements does not")


class NoSideNoChange(unittest.TestCase):
    def test_briefs_without_a_side_read_and_review_as_before(self):
        def without(fn, *a):
            with patch.object(BC, "_entrances", lambda reader: None):
                return fn(*a)

        for path in sorted(FIXTURES.rglob("*.json")):
            case = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(case, dict) or not isinstance(case.get("brief"), str):
                continue
            with self.subTest(path=path.name):
                brief = case["brief"]
                self.assertEqual(rows_of(brief), [])
                self.assertEqual(BC.extract(brief), without(BC.extract, brief))
                if isinstance(case.get("model"), dict):
                    rows = case.get("requirements") if isinstance(case.get("requirements"), list) else BC.extract(brief)
                    self.assertEqual(BC.check(case["model"], rows, brief), without(BC.check, case["model"], rows, brief))
        drawn = G102.layout()
        with patch.object(U, "call_llm", side_effect=G102.no_call):
            out = R.prepare_layout(copy.deepcopy(drawn), G102.BRIEF, [], {"used": 0, "limit": 8}, plot=copy.deepcopy(G102.PLOT))
        self.assertTrue(any(G102.NOTE in a for a in out["meta"]["assumptions"]), "G-102's street mirror as before")
        print("PASS: a brief without a stated side gets no row, the same rows and the same review")


if __name__ == "__main__":
    unittest.main(verbosity=1)
