"""The owner's own numbers against the design (engineering review 2026-12-01, #1 and #11).

The review compared a designer's design with the plot and the floor count only,
and the import wrote the design's own values as its requirement rows, so the
design was compared with itself. Every explicit number of the brief ACS can
measure is now a requested row quoting the brief (acs_brief_check), held
against the design: lengths within 0.05 m, areas within 3 %, counts exact.

Owner 2026-12-01: a room size or area the owner writes is CLEAR internal (between
the finished inside faces of the walls) unless he says it is on the wall
centrelines (or, for an area, that it includes the walls); the design's clear
size is its wall-centre rectangle less half of each bounding wall.

Fixtures: three head revisions of the review (tests/remediation/fixtures/
brief_check), trimmed to rooms, openings and site: the owner's villa (its ten
stated sizes are drawn on the wall centrelines, so each room is 0.20 m short
clear; its two parking bays are 4.88 m deep), the spare-parts warehouse «بيتي»
(its four docks were deleted on import; its areas are stated gross, walls
included) and the cold store (cooled storage 590 m² on centrelines, 580 m² clear,
for «نحو 650 م²», no water tank).

Live QA 2026-12-10 (H1): a stated setback is measured to the outer face of the
wall, not to its centreline. The villa's and the cold store's outer rooms are
drawn on the setback lines, so their walls stand 0.10 m inside each setback:
the brief match now says so, and the same designs with their outer walls drawn
0.10 m inward match.
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_brief_check as B  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_review import PlanError, PlanWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from acs_requirement_metrics import BRIEF_CHECKED, METRICS  # noqa: E402

FIXTURES = HERE / "fixtures" / "brief_check"
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"


def fixture(name):
    return json.loads((FIXTURES / (name + ".json")).read_text(encoding="utf-8"))


def by_metric(rows, metric):
    return [r for r in rows if r["metric"] == metric]


def mismatches(model, rows, brief):
    blocking, _ = B.check(model, rows, brief)
    return {i["requirement_id"]: i["message"] for i in blocking}


def outer_walls_inward(model, sides, by=0.1):
    """The same design with every room on the building's outer edge on each of `sides`
    (N, E, S, W) drawn `by` inward, so the outer face of its wall moves onto the line
    its centreline was on."""
    model = copy.deepcopy(model)
    rooms = [r for f in model["floors"].values() for r in f["rooms"]]
    x0 = min(r["rect"][0] for r in rooms)
    z0 = min(r["rect"][1] for r in rooms)
    x1 = max(r["rect"][0] + r["rect"][2] for r in rooms)
    z1 = max(r["rect"][1] + r["rect"][3] for r in rooms)
    for room in rooms:
        x, z, w, d = room["rect"]
        if "W" in sides and abs(x - x0) < 1e-6:
            x, w = x + by, w - by
        if "N" in sides and abs(z - z0) < 1e-6:
            z, d = z + by, d - by
        if "E" in sides and abs(x + w - x1) < 1e-6:
            w -= by
        if "S" in sides and abs(z + d - z1) < 1e-6:
            d -= by
        room["rect"] = [round(x, 6), round(z, 6), round(w, 6), round(d, 6)]
    return model


VILLA_SETBACK = ("الارتداد من كل الجهات: طلبتَ 2 م على الأقل، وفي التصميم 1.9 م من الشمال، 1.93 م من الشرق، "
                 "1.9 م من الغرب. صحّح التصميم أو غيّر طلبك قبل الاعتماد.")


class SingleRoomSide(unittest.TestCase):
    def setUp(self):
        self.room = {"id": "k", "role": "kitchen", "name": "مطبخ", "rect": [1, 2, 4.9, 3.4], "walls": "full"}
        self.model = {"wall_t": 0.2, "levels": [{"index": 0, "template": "g"}],
                      "floors": {"g": {"rooms": [self.room]}}}

    def issues(self, text):
        return [i for i in B.check(self.model, [], text)[0]
                if i["requirement_id"].startswith("brief-room-side-")]

    def test_the_quick_plan_must_ask_before_a_silent_single_side_change(self):
        brief = "أحتاج مطبخًا عرضه ثلاثة أمتار فقط."
        [issue] = self.issues(brief)
        self.assertEqual(issue["ask"]["said"], "مطبخًا عرضه ثلاثة أمتار")
        self.assertEqual(issue["ask"]["drawn"], "4.7 م")
        self.assertTrue(issue["ask"]["held_out"])
        self.assertIn("3 م", issue["ask"]["understood"])
        self.room["rect"][2] = 3.2
        self.assertFalse(self.issues(brief))

    def test_width_and_depth_are_distinct_and_use_clear_sizes(self):
        self.assertFalse(self.issues("المطبخ بعرض ٤٫٧ م"))
        self.assertFalse(self.issues("مطبخ عمقه 3.2 متر"))
        self.assertFalse(self.issues("المطبخ عرضه ٣٫٢ م"))    # which wall is the width is not said
        self.assertTrue(self.issues("المطبخ عرضه ٣٫٩ م"))
        self.assertTrue(self.issues("مجلس عرضه خمسة أمتار"))
        self.assertFalse(self.issues("مطبخ بعرض 4.65 م"))
        self.assertTrue(self.issues("مطبخ بعرض 4.64 م"))

    def test_a_half_after_the_unit_and_both_sides_are_read(self):
        for words, kept in (("مطبخ عرضه 4 متر ونص", False), ("مطبخ عرضه 3 أمتار وربع", True), ("مطبخ عرضه أربعة ونص م", False),
                            ("مطبخ عرضه 3.2 م وطوله 4.7 م", True), ("مطبخ عرضه 4.7 م وعمقه 3.2 م", True),
                            ("مطبخ عرض 3.2 وطول 4.7 م", True), ("مطبخ عرضه 3.2 م وعمقه 3.2 م", False),
                            ("مطبخ عرضه 4.7 م وعمقه 4.7 م", False), ("مطبخ عرضه 4 م وعمقه 3 م", False)):
            self.assertEqual(not self.issues(words), kept, words)
        [issue] = self.issues("مطبخ عرضه 4 متر ونص")
        self.assertIn("4.5 م", issue["ask"]["understood"])
        self.assertEqual(issue["ask"]["said"], "مطبخ عرضه 4 متر ونص")
        self.assertIn("«مطبخ» 4.7 × 3.2 م", issue["message"])

    def test_a_limit_holds_one_way_and_an_approximate_side_is_a_note(self):
        for words in ("مطبخ بعرض 4 م أو أكثر", "مطبخ بعرض 4 م بحد أدنى", "مطبخ عرضه لا يقل عن 4 م", "مطبخ بعرض 4 م على الأقل",
                      "مطبخ بعرض 4 م أو أقل", "مطبخ بعرض 4 م بحد أقصى", "مطبخ عرضه لا يزيد عن 4 م", "مطبخ بعرض 4 م على الأكثر"):
            self.assertFalse(self.issues(words), words)
        for words, shown in (("مطبخ بعرض 5 م أو أكثر", "5 م على الأقل"), ("مطبخ عرضه لا يقل عن 5 م", "5 م على الأقل"),
                             ("مطبخ بعرض 3 م بحد أقصى", "3 م على الأكثر"), ("مطبخ بعرض 3 م أو أقل", "3 م على الأكثر")):
            [issue] = self.issues(words)
            self.assertIn(shown, issue["ask"]["understood"], words)
        for words in ("مطبخ بعرض 4.5 م تقريبًا", "مطبخ عرضه حوالي 4.5 م"):
            blocking, notes = B.check(self.model, [], words)
            self.assertEqual([i["severity"] for i in blocking + notes if i["requirement_id"].startswith("brief-room-side-")],
                             ["advisory"], words)
        self.assertEqual(B.check(self.model, [], "مطبخ بعرض 4.65 م تقريبًا"), ([], []))
        self.assertTrue(self.issues("مجلس عرضه 5 م تقريبًا"))      # no majlis at all: not a matter of size
        self.assertTrue(self.issues("مطبخ عرضه 5 م تقريبًا وعمقه 4 م"))     # its other side is exact

    def test_skip_openings_negations_areas_pairs_and_other_units(self):
        for words in ("باب المطبخ عرضه متر", "ممر المطبخ بعرض ٢ م", "جزيرة المطبخ عرضها ٢ م",
                      "لا أريد مطبخ بعرض ٤ م", "مطبخ بعرض 3 م × 4 م", "مطبخ بعرض 3 متر مربع",
                      "مطبخ بعرض 3 متر على الأقل", "مطبخ 4 × 3 م"):
            self.assertFalse(self.issues(words), words)

    def test_centimetres_and_open_ends_are_read_as_said(self):
        # Second look, 30 Dec 2026: «3 متر و20 سم» was held to 3 m on a kitchen of exactly 3.20 m.
        for words in ("المطبخ عرضه 3 متر و20 سم", "المطبخ عرضه 3 م و 20 سم", "المطبخ بعرض 320 سم", "المطبخ عرضه 4 م وأكثر",
                      "المطبخ عرضه 4 م فأكثر", "المطبخ عرضه 4 م وأقل", "المطبخ عرضه 4 م وما يزيد", "المطبخ عرضه 6 م أو 7 م",
                      "المطبخ عرضه 6 م - 8 م", "المطبخ عرضه 6 م إلى 8 م"):
            self.assertFalse(self.issues(words), words)
        for words, shown in (("المطبخ عرضه 3 متر و60 سم", "3.6 م"), ("المطبخ بعرض 250 سم", "2.5 م"), ("المطبخ عرضه 6 م وأكثر", "6 م على الأقل")):
            [issue] = self.issues(words)
            self.assertIn(shown, issue["ask"]["understood"], words)

    def test_the_side_said_before_its_room_and_the_length_are_read(self):
        for words, kept in (("عرض المطبخ 8 م", False), ("طول المطبخ 8 م", False), ("المطبخ طوله 8 م", False), ("عرض المطبخ لا يقل عن 8 م", False),
                            ("عرض المطبخ 4.7 م", True), ("طول المطبخ 4.7 م وعرضه 3.2 م", True), ("عرض المطبخ لا يقل عن 4 م", True)):
            self.assertEqual(not self.issues(words), kept, words)
        self.room.update(role="dining", name="غرفة الطعام")
        for words, kept in (("غرفة الطعام عرضها 7 م", False), ("عرض غرفة الطعام 7 م", False), ("غرفة الطعام عرضها 4.7 م", True)):
            self.assertEqual(not self.issues(words), kept, words)

    def test_another_things_measure_beside_a_room_is_not_the_rooms(self):
        for words in ("زد عرض المطبخ 1 م", "زيادة عرض المطبخ 1 م", "عرض باب المطبخ 1 م", "شباك بعرض المطبخ 2 م", "رف على عرض المطبخ 2 م",
                      "بكامل عرض المطبخ 2 م", "لا أريد عرض المطبخ 2 م", "الصالة أكبر من عرض المطبخ 2 م", "طول الأرض 25 م وفيها مطبخ"):
            self.assertFalse(self.issues(words), words)

    def test_a_room_is_read_only_where_it_opens_its_phrase(self):
        # Third look, 31 Dec 2026: «طلبت عرض المطبخ 0.6 م» was said of a counter of 60 cm. No list of a room's things is whole.
        for words in ("طاولة المطبخ طولها 2.4 م", "دواليب المطبخ طولها 3 م", "كاونتر المطبخ بعرض 60 سم", "شباك في المطبخ عرضه 1 م",
                      "باب بين المجلس والمطبخ عرضه 2 م", "باب بين صالة ومطبخ عرضه 2 م", "شباك المجلس والمطبخ عرضه 2 م",
                      "نبي رخام المطبخ عرضه 60 سم", "خلوا باب المطبخ عرضه 1 م", "الدور الأرضي باب المطبخ عرضه 1 م",
                      "مخزن بجانب المطبخ عرضه 2 م", "بيتنا القديم عرض المطبخ 2 م", "مستودع خلف المطبخ عرضه 2 م",
                      "ممر من خلال المطبخ عرضه 1.5 م", "سور المطبخ طوله 12 م", "باب كل مطبخ عرضه 90 سم", "حمام مع مطبخ عرضه 2 م",
                      "شباك المجلس طوله 3 م والمطبخ عرضه 2 م", "الأبواب:\n- المجلس عرض 1.2 م\n- المطبخ عرض 90 سم", "المطبخ\nعرض 20 م للواجهة",
                      "عرض المطبخ 4.9 م شامل الجدران", "جزيرة في نص المطبخ طولها 2 م", "باب 1 المطبخ عرضه 1.2 م", "المطبخ عرضه ثلاثة أمتار وعشرين سم"):
            self.assertFalse(self.issues(words), words)
        for words in ("نبي صالة ومطبخ عرضه 8 م", "أبي 4 غرف نوم ومطبخ عرضه 8 م", "أريد أن يكون عرض المطبخ 8 م", "لازم المطبخ عرضه 8 م",
                      "المجلس 5 × 6 م والمطبخ عرضه 8 م", "في الدور الأرضي المطبخ عرضه 8 م", "المقاسات: المطبخ عرضه 8 م", "- مطبخ عرضه 8 م",
                      "كل مطبخ عرضه 8 م", "شقة مع مطبخ عرضه 8 م", "تتكون من مطبخ عرضه 8 م", "الأبواب: خشب زان. المطبخ عرضه 8 م", "مطبخ عرضه 8 م مع جدار حجر", "مجلس عرضه 5 م مطبخ عرضه 8 م", "باب المطبخ عرضه 1 م والمطبخ عرضه 8 م"):
            self.assertTrue(self.issues(words), words)


class Vocabulary(unittest.TestCase):
    def test_the_checked_metrics_are_registered_and_skipped_by_the_programme_table(self):
        self.assertEqual(BRIEF_CHECKED, set(B.METRICS))
        for metric in B.METRICS:
            self.assertFalse(METRICS[metric]["brief_supported"], metric)

    def test_every_row_quotes_the_brief_and_none_comes_from_a_design(self):
        for name in ("owner_villa", "baiti_warehouse", "cold_store"):
            data = fixture(name)
            rows = B.extract(data["brief"])
            self.assertTrue(rows, name)
            for row in rows:
                self.assertEqual((row["source"], row["source_id"], row["confirmed"]), ("requested", "brief:text", True))
                span = row["source_span"]
                self.assertEqual(data["brief"][span["start"]:span["end"]], row["evidence"], row)
                self.assertTrue(row["label"] and row["shown"], row)
            self.assertEqual(len({r["id"] for r in rows}), len(rows))


class OwnerVilla(unittest.TestCase):
    """«مجلس ٧٫٦٠ × ٥٫٥٠، طعام ٦٫٨٠ × ٤٫٠٠ ...» on 30.10 × 28.48 with 2 m setbacks."""

    def setUp(self):
        self.data = fixture("owner_villa")
        self.rows = B.extract(self.data["brief"])

    def test_all_ten_stated_sizes_are_read(self):
        sizes = by_metric(self.rows, "stated_room_size_m")
        self.assertEqual({r["basis"] for r in sizes}, {"clear"}, "the owner did not say centreline")
        self.assertEqual([(r["family"], r["sides"], r.get("count", 1), bool(r.get("master"))) for r in sizes],
                         [("majlis", [7.6, 5.5], 1, False), ("dining", [6.8, 4.0], 1, False),
                          ("living", [6.0, 7.2], 1, False), ("kitchen", [5.75, 5.5], 1, False),
                          ("bedroom", [4.0, 5.5], 2, False), ("bedroom", [4.12, 7.5], 1, True)])
        plot = by_metric(self.rows, "stated_plot_m")
        self.assertEqual([r["sides"] for r in plot], [[30.1, 28.48]])
        self.assertEqual([(r["side"], r["expected"]) for r in by_metric(self.rows, "stated_setback_m")], [("all", 2.0)])
        stated = sum(r.get("count", 1) for r in sizes) + 2 * len(plot) + len(by_metric(self.rows, "stated_setback_m"))
        self.assertEqual(stated, 10)
        self.assertEqual([r["expected"] for r in by_metric(self.rows, "level_count")], [1])

    def test_the_rooms_drawn_on_centrelines_are_short_clear_and_shown(self):
        found = mismatches(self.data["model"], self.rows, self.data["brief"])
        rooms = {r["id"] for r in by_metric(self.rows, "stated_room_size_m")}
        self.assertEqual(rooms - set(found), set(), "each stated room is 0.20 m short clear")
        kitchen = next(r["id"] for r in self.rows if r.get("family") == "kitchen")
        self.assertEqual(found[kitchen], "مقاس المطبخ: طلبتَ 5.75 × 5.5 م صافٍ بين الوجوه الداخلية للجدران، وفي التصميم "
                         "«مطبخ» 5.55 × 5.3 م صافيًا (5.75 × 5.5 م على المحاور). صحّح التصميم أو غيّر طلبك قبل الاعتماد.")
        land = {r["id"] for r in self.rows if r["metric"] in ("stated_plot_m", "level_count")}
        self.assertEqual(land & set(found), set())
        # H1: the outer walls stand 0.10 m inside the 2 m setback (1.93 m on the east).
        setback = next(r["id"] for r in by_metric(self.rows, "stated_setback_m"))
        self.assertEqual(found[setback], VILLA_SETBACK)
        inward = outer_walls_inward(self.data["model"], "NEW")
        self.assertNotIn(setback, mismatches(inward, self.rows, self.data["brief"]))
        room = next(r for r in self.data["model"]["floors"]["level_0"]["rooms"] if r["role"] == "kitchen")
        self.assertEqual(B.clear_room_size(room, self.data["model"]), (5.55, 5.3))

    def test_said_on_centrelines_all_ten_stated_sizes_match(self):
        brief = self.data["brief"] + "\nالمقاسات المكتوبة على محاور الجدران."
        rows = B.extract(brief)
        self.assertEqual({r["basis"] for r in by_metric(rows, "stated_room_size_m")}, {"centreline"})
        found = mismatches(self.data["model"], rows, brief)
        sized = {r["id"] for r in rows if r["metric"] in ("stated_room_size_m", "stated_plot_m", "stated_setback_m",
                                                          "level_count")}
        self.assertEqual(len(sized), 9)
        # Sizes said on the centrelines do not move a setback off the outer face of the wall (H1).
        setback = next(r["id"] for r in by_metric(rows, "stated_setback_m"))
        self.assertEqual(sized & set(found), {setback}, found)
        self.assertEqual(found[setback], VILLA_SETBACK)
        found = mismatches(outer_walls_inward(self.data["model"], "NEW"), rows, brief)
        sizes = {r["id"] for r in by_metric(rows, "stated_room_size_m")}
        self.assertFalse((sized - sizes) & set(found), found)

    def test_the_parking_bays_shorter_than_the_stall_are_a_mismatch(self):
        # Review #11: two bays of 3 × 4.88 m are drawn; a stall is at least 2.5 × 5.5 m.
        found = mismatches(self.data["model"], self.rows, self.data["brief"])
        parking = by_metric(self.rows, "stated_parking_count")
        self.assertEqual([r["expected"] for r in parking], [2])
        self.assertIn(parking[0]["id"], found)
        self.assertIn("4.88", found[parking[0]["id"]])
        self.assertIn("2.5 × 5.5 م", found[parking[0]["id"]])
        deep = copy.deepcopy(self.data["model"])
        for f in deep["site"]["features"]:
            if f["id"].startswith("parking"):
                f["rect"][3] = 5.5
        self.assertNotIn(parking[0]["id"], mismatches(deep, self.rows, self.data["brief"]))

    def test_a_room_off_by_more_than_five_centimetres_is_a_mismatch(self):
        majlis = next(r["id"] for r in self.rows if r.get("family") == "majlis")
        for delta, expected in ((0.05, False), (0.06, True)):
            model = copy.deepcopy(self.data["model"])
            room = next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "level_0_majlis_1")
            room["rect"][2:] = [round(7.8 + delta, 4), 5.7]      # 7.60 × 5.50 clear, then off by delta
            found = mismatches(model, self.rows, self.data["brief"])
            self.assertEqual(majlis in found, expected, (delta, found))
        self.assertIn("طلبتَ 7.6 × 5.5 م صافٍ", found[majlis])

    def test_a_room_drawn_one_wall_larger_meets_the_clear_size(self):
        model = copy.deepcopy(self.data["model"])
        kitchen = next(r for r in model["floors"]["level_0"]["rooms"] if r["role"] == "kitchen")
        kitchen["rect"][2:] = [5.95, 5.7]
        self.assertEqual(B.clear_room_size(kitchen, model), (5.75, 5.5))
        self.assertNotIn(next(r["id"] for r in self.rows if r.get("family") == "kitchen"),
                         mismatches(model, self.rows, self.data["brief"]))

    def test_the_clear_size_reads_each_wall_from_the_model(self):
        model = copy.deepcopy(self.data["model"])
        kitchen = next(r for r in model["floors"]["level_0"]["rooms"] if r["role"] == "kitchen")
        model["meta"]["interior_wall_t"] = 0.1          # its east and south sides face other rooms
        self.assertEqual(B.clear_room_size(kitchen, model), (5.6, 5.35))
        kitchen["walls"] = ["N", "S", "E"]               # no wall on its west side
        self.assertEqual(B.clear_room_size(kitchen, model), (5.7, 5.35))


class SaidOnce(unittest.TestCase):
    """What no measure holds yet is one note that names every line, not the same note over and over."""

    def told(self, *labels):
        return [dict(id="read-%d" % n, metric="stated_capacity", expected=1, shown="-", label=label, told=True, confirmed=True,
                     source="requested", source_id="brief:read", read_by="brief:read", evidence=label) for n, label in enumerate(labels)]

    def notes(self, *labels):
        return [B._note(row, B._measured({}, row, None, "")[1]) for row in self.told(*labels)]

    def test_every_line_is_named_once_where_the_first_stood(self):
        other = {"code": "SITE_BOUNDARY_ASSUMPTION", "severity": "advisory", "message": "سور"}
        last = {"code": "BRIEF_NOT_COMPARED", "severity": "advisory", "message": "«مسبح» اختياري"}
        notes = self.notes("بهو في الدور الأرضي", "حديقة من الجنوب", "درج")
        said = B.unmeasured_once([other, notes[0], last, *notes[1:]])
        self.assertEqual([said[0], said[2]], [other, last])
        self.assertEqual(len(said), 3)
        self.assertEqual(said[1]["message"], "لا يقيس ACS هذه البنود من وصفك في المخطط بعد؛ راجعها بنفسك: "
                                             "«بهو في الدور الأرضي»، «حديقة من الجنوب»، «درج».")
        self.assertEqual((said[1]["code"], said[1]["severity"]), ("BRIEF_NOT_COMPARED", "advisory"))

    def test_one_line_keeps_its_own_note_and_a_long_list_loses_none(self):
        alone = self.notes("درج")
        self.assertEqual(B.unmeasured_once(alone), alone)
        self.assertIn("طلبتَ «درج». لا يقيس ACS هذا البند", alone[0]["message"])
        self.assertEqual(B.unmeasured_once([]), [])
        names = ["%s رقم %d" % ("بند طويل من الوصف " * 6, n) for n in range(40)]
        said = B.unmeasured_once(self.notes(*names))
        self.assertGreater(len(said), 1)
        self.assertTrue(all(len(n["message"]) <= 1000 for n in said))
        together = " ".join(n["message"] for n in said)
        self.assertTrue(all(together.count("«" + name + "»") == 1 for name in names))

    def test_a_line_he_left_open_is_not_one_of_them(self):
        row = dict(self.told("جلسة")[0], open=True)
        self.assertNotIn("unmeasured", B._note(row, B._measured({}, row, None, "")[1]))


class Baiti(unittest.TestCase):
    """Four docks at 4, 10, 39 and 46 m, thirteen zones with their areas."""

    def setUp(self):
        self.data = fixture("baiti_warehouse")
        self.rows = B.extract(self.data["brief"])

    def test_the_missing_docks_are_a_mismatch(self):
        docks = by_metric(self.rows, "stated_dock_count")
        self.assertEqual([r["expected"] for r in docks], [4])
        found = mismatches(self.data["model"], self.rows, self.data["brief"])
        self.assertEqual(found, {docks[0]["id"]: "أرصفة التحميل: طلبتَ 4، وفي التصميم 0. صحّح التصميم أو غيّر طلبك قبل الاعتماد."})

    def test_the_zone_areas_parking_and_plot_match(self):
        areas = by_metric(self.rows, "stated_room_area_m2")
        self.assertEqual(sorted(r["expected"] for r in areas), [40, 60, 70, 100, 120, 140, 140, 220, 240, 240, 792])
        # «والمساحات إجمالية تشمل الممرات الفرعية والجدران»: measured on the wall centrelines.
        self.assertEqual({r["basis"] for r in areas}, {"centreline"})
        self.assertEqual([r["expected"] for r in by_metric(self.rows, "stated_parking_count")], [8])
        _, notes = B.check(self.data["model"], self.rows, self.data["brief"])
        # «إدارة وخدمات» is several rooms there; the clear height is not modelled: notes, never blocks.
        self.assertEqual({n["code"] for n in notes}, {"BRIEF_NOT_COMPARED"})
        self.assertEqual(len(notes), 2)

    def test_docks_on_the_building_meet_the_row(self):
        model = copy.deepcopy(self.data["model"])
        room = next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "level_0_receiving_1")
        room["docks"] = [{"id": "R", "edge": "S", "offset": 4, "width": 3, "pitch": 6, "count": 2}]
        room = next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "level_0_outbound_1")
        room["docks"] = [{"id": "S", "edge": "S", "offset": 3, "width": 3, "pitch": 7, "count": 2}]
        self.assertEqual(mismatches(model, self.rows, self.data["brief"]), {})


class ColdStore(unittest.TestCase):
    def setUp(self):
        self.data = fixture("cold_store")
        self.rows = B.extract(self.data["brief"])

    def test_the_cooled_storage_and_the_tank(self):
        found = mismatches(self.data["model"], self.rows, self.data["brief"])
        cooled = next(r for r in self.rows if r["metric"] == "stated_room_area_m2" and "مبرّد" in r["label"])
        self.assertEqual(cooled["expected"], 650)
        self.assertEqual(cooled["basis"], "clear")
        self.assertIn("طلبتَ 650 م² صافية", found[cooled["id"]])
        self.assertIn("580.22 م² صافية", found[cooled["id"]])
        tank = next(r for r in self.rows if r.get("key") == "tank")
        self.assertEqual(found[tank["id"]],
                         "ذكرتَ في وصفك «خزان»، ولا يوجد في التصميم فراغ أو عنصر بهذا الاسم. صحّح التصميم أو غيّر طلبك قبل الاعتماد.")
        # The facilities it has are found: the pumps, the prayer room, the server and electrical rooms.
        present = {r["key"] for r in self.rows if r["metric"] == "stated_space_present"}
        self.assertEqual(present, {"tank", "prayer", "server", "electrical", "pumps"})
        self.assertEqual({r["id"] for r in self.rows if r.get("key") in present - {"tank"}} & set(found), set())

    def test_an_area_within_three_percent_matches(self):
        cooled = next(r["id"] for r in self.rows if r["metric"] == "stated_room_area_m2" and "مبرّد" in r["label"])
        for area, expected in ((650 * 0.97 + 0.01, False), (650 * 0.97 - 0.5, True)):
            model = copy.deepcopy(self.data["model"])
            room = next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "l0_cold_store")
            width, depth = B.clear_room_size(room, model)
            room["rect"][3] = round(area / width + (room["rect"][3] - depth), 6)     # this clear area
            self.assertEqual(cooled in mismatches(model, self.rows, self.data["brief"]), expected, area)

    def test_setbacks_are_minimums_read_against_the_street_side(self):
        setbacks = {r["side"]: r["expected"] for r in by_metric(self.rows, "stated_setback_m")}
        self.assertEqual(setbacks, {"front": 6, "back": 3, "sides": 3})
        ids = {r["side"]: r["id"] for r in by_metric(self.rows, "stated_setback_m")}
        # H1: drawn on the setback lines, the outer walls stand 0.10 m inside the front and side setbacks.
        found = mismatches(self.data["model"], self.rows, self.data["brief"])
        self.assertEqual(set(ids.values()) & set(found), {ids["front"], ids["sides"]})
        self.assertIn("5.9 م من الشمال", found[ids["front"]])
        self.assertIn("2.9 م من الشرق، 2.9 م من الغرب", found[ids["sides"]])
        model = outer_walls_inward(self.data["model"], "NEW")
        self.assertFalse(set(ids.values()) & set(mismatches(model, self.rows, self.data["brief"])))
        for floor in model["floors"].values():
            for room in floor["rooms"]:
                room["rect"][1] -= 1.0          # one metre into the 6 m front (north) setback
        found = mismatches(model, self.rows, self.data["brief"])
        self.assertIn("5 م من الشمال", found[ids["front"]])


class Reading(unittest.TestCase):
    def test_what_is_not_stated_or_is_ambiguous_is_not_read(self):
        rows = B.extract("فيلا دور واحد على أرض ٢٠ × ٢٥ م، ثلاث غرف نوم، بدون غرفة خادمة، وموقفي شحن للرافعات.")
        # FB-04: the maid's room he rules out is a row the design must not draw (expected 0).
        self.assertEqual([(r["metric"], r["expected"]) for r in rows],
                         [("stated_plot_m", 500.0), ("level_count", 1), ("stated_room_count", 3),
                          ("stated_space_absent", 0)])
        self.assertEqual((rows[-1]["key"], rows[-1]["evidence"]), ("maid_room", "بدون غرفة خادمة"))
        annex = B.extract("فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م.")
        self.assertFalse(by_metric(annex, "level_count"), "whether the annex is a storey is not said")
        clash = B.extract("ثلاث غرف نوم في الدور الأرضي.\nالمجموع: 4 غرف نوم")
        self.assertFalse(by_metric(clash, "stated_room_count"), "two counts for the same rooms: neither is read")
        per_flat = B.extract("أبغى شقتين في كل دور، لكل شقة 3 غرف نوم.")
        self.assertEqual([(r["metric"], r["expected"]) for r in per_flat], [("stated_units_per_level", 2)])

    def test_the_street_side_is_the_front_setback(self):
        """«الارتداد ٦ م من الشارع» (ACS's own example briefs) was read as 6 m on every
        side, and beside «و٣ م من الجوانب» the front was dropped: «الشارع», «جهة الشارع»
        and «على الشارع» name the front, measured against the street side."""
        def setbacks(text):
            return [(r["side"], r["expected"]) for r in by_metric(B.extract(text), "stated_setback_m")]
        self.assertEqual(setbacks("مستودع على أرض ٣٠ × ٤٠ م، الارتداد ٦ م من الشارع و٣ م من الجوانب والخلف."),
                         [("front", 6.0), ("back", 3.0), ("sides", 3.0)])
        self.assertEqual(setbacks("فيلا على أرض ٢٠ × ٢٥ م، ارتداد ٢ م من جهة الشارع."), [("front", 2.0)])
        self.assertEqual(setbacks("فيلا على أرض ٢٠ × ٢٥ م، ارتداد ٣ م على الشارع و٢ م من الخلف."),
                         [("front", 3.0), ("back", 2.0)])
        [row] = by_metric(B.extract("عيادات، الارتداد ٦ م من الشارع للمواقف."), "stated_setback_m")
        self.assertEqual((row["side"], row["label"], row["evidence"]), ("front", "الارتداد الأمامي", "٦ م من الشارع "))
        # Unchanged: no side said is every side; the front said in other words stays the front.
        self.assertEqual(setbacks("فيلا، الارتداد ٢ م."), [("all", 2.0)])
        self.assertEqual(setbacks("فيلا، ارتداد ٦ م من الأمام و٣ م من الخلف."), [("front", 6.0), ("back", 3.0)])

    def test_a_basement_ruled_out_or_a_stated_total_keeps_the_floor_count(self):
        """Live 2026-12-07: «… ٣ أدوار إجمالًا … بدون قبو» held no floor count, because «قبو»
        was read inside «بدون قبو», and the design could have any number of storeys."""
        owner = ("عمارة سكنية من ٣ أدوار إجمالًا: الأرضي والأول والثاني، بدون قبو، على أرض ٢٠×٢٥ متر، "
                 "في كل دور شقتان، مع درج مركزي وحوش خلفي.")
        [row] = by_metric(B.extract(owner), "level_count")
        self.assertEqual((row["expected"], row["evidence"], row["label"], row["shown"]), (3, "٣ أدوار", "عدد الأدوار", "3"))
        held = {"عمارة ٣ أدوار بلا قبو": 3, "عمارة ٣ أدوار من غير بدروم": 3, "عمارة ٣ أدوار، ما فيه سرداب": 3,
                "عمارة ٣ أدوار، لا قبو ولا ملحق": 3, "عمارة ٣ أدوار بدون قبو أو ملحق": 3, "عمارة ٣ أدوار، ما في ميزانين": 3,
                "عمارة ٣ أدوار ولا يوجد قبو": 3, "إجمالي ٣ أدوار بما فيها القبو": 3, "٣ أدوار إجمالًا مع قبو": 3,
                "عمارة من 4 طوابق بما فيها البدروم": 4, "إجمالي عدد الأدوار ٣ مع الملحق": 3,
                "فيلا دورين، غرفة نوم رئيسية بحمام ملحق": 2,
                # FB-04 round 3 (GM decision 4): an annex left unclear is no storey until he answers
                "فيلا دورين بدون قبو وملحق علوي": 2,
                # FB-05 (D1-39): a basement is below the storeys counted, so the count is held, as
                # the page's reader holds it (test_extra_level_question.mjs) and storeys_drawn counts
                "ثلاثة أدوار وقبو": 3, "عمارة ٣ أدوار. وفيها قبو للمواقف.": 3,
                "عمارة ٣ أدوار غير القبو": 3, "عمارة ٣ أدوار لا تشمل القبو": 3,
                # still not held: the annex may be a storey the count leaves out (FB-41 asks)
                "فيلا دورين وملحق علوي": None, "فيلا دورين وملحق، تصميم شامل": None}
        for brief, count in held.items():
            with self.subTest(brief=brief):
                rows = by_metric(B.extract(brief), "level_count")
                self.assertEqual(rows[0]["expected"] if rows else None, count)
        # the same words as the page's reader (brief-program.mjs statesExtraLevel)
        for text, extra in (("no basement", False), ("3 storeys without a basement", False), ("3 floors and a basement", True),
                            ("3 floors in total including the basement", False), ("فيلا مع ظروف خاصة", False)):
            with self.subTest(text=text):
                self.assertIs(B.extra_level(B.plain(text)), extra)

    def test_a_dwelling_over_two_floors_is_not_the_building_floor_count(self):
        """Review 95: «شقة على دورين» and «يمتد على الدورين الأرضي والأول» name the floors one
        dwelling (a duplex) spans, not how many floors the building has."""
        for brief, count in (("عمارة سكنية فيها شقة على دورين وشقة مستقلة فوقها.", None),
                             ("عمارة سكنية فيها شقة من دورين وشقة فوقها.", None),
                             ("عمارة من ثلاثة أدوار: دوبلكس يمتد على الدورين الأرضي والأول وشقة مستقلة في الثاني.", 3),
                             # the building's own floors are still read
                             ("عمارة سكنية من دورين وفي كل دور شقتان.", 2), ("فيلا من دورين على أرض ٢٠ × ٣٠.", 2),
                             ("فيلا دوبلكس من دورين.", 2)):
            with self.subTest(brief=brief):
                rows = by_metric(B.extract(brief), "level_count")
                self.assertEqual(rows[0]["expected"] if rows else None, count)

    def test_the_saudi_dialect_rules_an_item_out(self):
        """Review 51: «ما أبي مصعد», «ما نحتاج مصعد» and «مو لازم مصعد» were read as a lift
        asked for, and the design was then required to have one."""
        brief = "عمارة سكنية ٤ أدوار، شقتين في كل دور، "
        lift = lambda text: [r for r in by_metric(B.extract(text), "stated_space_present") if r.get("key") == "elevator"]
        for said in ("ما أبي مصعد", "ما أبغى مصعد", "ما نبغى مصعد", "مانبي مصعد", "ما نحتاج مصعد", "مافي مصعد",
                     "مو لازم مصعد", "المصعد مو لازم", "المصعد غير مطلوب", "بدون مصعد"):
            self.assertEqual(lift(brief + said), [], said)
        self.assertEqual(len(lift(brief + "مع مصعد")), 1, "a lift asked for is still read")
        self.assertEqual(len(lift("فيلا مع مصعد")), 1, "«فيلا» does not end in a «لا» that rules the lift out")
        sizes = by_metric(B.extract("فيلا: ما نحتاج مجلس ٥ × ٦ م، مو لازم صالة ٤ × ٥ م، وغرفة نوم ٤ × ٤ م"),
                          "stated_room_size_m")
        self.assertEqual([(r["family"], r["sides"]) for r in sizes], [("bedroom", [4.0, 4.0])])
        for text in ("عمارة ٣ أدوار، مو لازم قبو", "عمارة ٣ أدوار، ما نبغى ملحق", "عمارة ٣ أدوار، ما نحتاج بدروم"):
            self.assertIs(B.extra_level(B.plain(text)), False, text)
            self.assertEqual([r["expected"] for r in by_metric(B.extract(text), "level_count")], [3], text)

    def test_a_floor_header_scopes_its_counts(self):
        brief = "بيت من دورين.\nالدور الأرضي: مجلس وصالة.\nالدور الأول: أربع غرف نوم وصالة."
        rows = by_metric(B.extract(brief), "stated_room_count")
        self.assertEqual([(r["family"], r["expected"], r["level"]) for r in rows], [("bedroom", 4, 1)])

    def test_a_storey_is_counted_from_the_ground_when_there_is_a_basement(self):
        """Live design 2026-12-23: a villa of two storeys and a basement kept all seven stated
        sizes, and the review said none of those rooms was drawn: it took the basement for the
        ground floor, so approval stayed locked. The basement is below the storeys counted."""
        brief = ("فيلا دورين وقبو. جميع المقاسات صافية من الداخل.\nالقبو: مستودع.\n"
                 "الدور الأرضي: مجلس رجال 6 × 5 م، مطبخ 4 × 3.5 م.\nالدور الأول: غرفة نوم رئيسية 5 × 4.5 م.")
        room = lambda rid, role, name, x, z, w, d: {"id": rid, "role": role, "name": name, "rect": [x, z, w + .2, d + .2]}
        floors = {"basement": {"rooms": [room("store", "storage", "مستودع", 0, 0, 10, 5)]},
                  "ground": {"rooms": [room("maj", "majlis", "مجلس رجال", 0, 0, 6, 5), room("kit", "kitchen", "مطبخ", 6.2, 0, 4, 3.5)]},
                  "first": {"rooms": [room("mas", "master_bedroom", "غرفة نوم رئيسية", 0, 0, 5, 4.5)]}}
        design = lambda *levels: {"meta": {"type": "villa"}, "wall_t": .2, "floors": floors, "levels": list(levels)}
        roof = {"id": "R", "kind": "roof", "template": "ground", "index": 2}
        below, ground, first = ({"id": "B1", "name": "القبو", "template": "basement", "index": -1},
                                {"id": "L0", "name": "الدور الأرضي", "template": "ground", "index": 0},
                                {"id": "L1", "name": "الدور الأول", "template": "first", "index": 1})
        rows = B.extract(brief)
        self.assertEqual([(r["family"], r["level"]) for r in by_metric(rows, "stated_room_size_m")],
                         [("majlis", 0), ("kitchen", 0), ("bedroom", 1)])
        # with the basement, without it, and with its number written from 0 as an import may
        for levels in ((below, ground, first, roof), (ground, first, roof),
                       (dict(below, index=0), dict(ground, index=1), dict(first, index=2))):
            self.assertEqual(mismatches(design(*levels), rows, brief), {}, [l["index"] for l in levels])
        # a room truly on another storey than stated is still said
        swapped = design(below, dict(ground, template="first"), dict(first, template="ground"))
        self.assertEqual(len(mismatches(swapped, rows, brief)), 3)
        import acs_floor_program as FP
        self.assertEqual([FP.level_role_count(design(below, ground, first, roof), i, role)
                          for i, role in ((0, "majlis"), (0, "kitchen"), (1, "master_bedroom"), (0, "storage"))], [1, 1, 1, 0])

    def test_a_brief_without_numbers_says_so_in_one_row(self):
        rows = D.requirements_for({}, (), DW.PLAN_BRIEF)
        self.assertEqual([(r["metric"], r["source"], r["source_id"]) for r in rows],
                         [("stated_none", "requested", "brief:text")])
        self.assertEqual(B.check({}, rows, DW.PLAN_BRIEF), ([], []))


def store():
    temp = tempfile.TemporaryDirectory()
    db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
    db.create_project(PROJECT, owner_id=ACTOR)
    return temp, SQLitePlanStoreAdapter(db)


class DesignerImport(unittest.TestCase):
    """A designer's design saved with the rows of its brief, reviewed, and approved only once he accepts what differs."""

    def admit(self, name):
        data = fixture(name)
        self.temp, self.store = store()
        self.addCleanup(self.temp.cleanup)
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": data["brief"], "action": "design"}}
        return DW.admit(self.store, PROJECT, ACTOR, row, D.normalise_building(copy.deepcopy(data["model"])))

    def test_the_cold_store_is_saved_with_its_brief_rows_and_each_difference_is_asked_once(self):
        rid = self.admit("cold_store")
        ws = S.workspace(self.store, PROJECT, ACTOR)
        rows = json.loads(ws.get(rid).requirements_json)
        self.assertNotIn("designer:building", {r.get("source_id") for r in rows})
        self.assertEqual({r["source"] for r in rows}, {"requested"})
        review = ws.review(rid)
        self.assertTrue(review["can_approve"])
        self.assertTrue(review["issues"] and all(i["severity"] == "error" and i["ask"] for i in review["issues"]))
        command = {"action": "approve", "expected_head": rid, "confirmed": True, "acknowledge_concept_only": True}
        with self.assertRaises(PlanError) as refused:
            execute_persisted_plan_command(self.store, PROJECT, command, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        self.assertEqual(refused.exception.code, "UNMET_ACKNOWLEDGEMENT_REQUIRED")
        shown = S.view(self.store, PROJECT, ACTOR)
        findings = shown["review_findings"]
        cooled = next(f for f in findings if f["code"] == "REQUIREMENT_MISMATCH" and "650" in f["message"])
        self.assertIn("طلبتَ 650 م² صافية، وفي التصميم «التخزين المبرّد", cooled["message"])
        self.assertTrue(cooled["accept_design_value"] and cooled["asked"])
        given = [line["key"] for line in shown["differences"]]
        execute_persisted_plan_command(self.store, PROJECT, dict(command, acknowledge_unmet=given), actor_id=ACTOR,
                                       verifier=S.existing_geometry_verifier)
        self.assertEqual([line["key"] for line in S.view(self.store, PROJECT, ACTOR)["accepted_differences"]],
                         [i["ask"]["key"] for i in review["issues"]])

    def test_the_owner_may_take_the_designs_area_instead(self):
        rid = self.admit("cold_store")
        rows = json.loads(S.workspace(self.store, PROJECT, ACTOR).get(rid).requirements_json)
        cooled = next(r for r in rows if r["metric"] == "stated_room_area_m2" and r["expected"] == 650)
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rid,
                                                                   "requirement_id": cooled["id"], "confirmed": True})["head"]
        ws = S.workspace(self.store, PROJECT, ACTOR)
        after = {r["id"]: r for r in json.loads(ws.get(head).requirements_json)}[cooled["id"]]
        self.assertEqual((after["expected"], after["source_id"], after["shown"]), (580.22, "review:owner", "580.22 م² صافية"))
        self.assertIn("قرار المالك في المراجعة (بدل 650 م² صافية)", ws.get(head).brief)
        self.assertNotIn(cooled["id"], {i.get("requirement_id") for i in ws.review(head)["issues"]})
        with self.assertRaises(PlanError) as met:
            S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": head,
                                                                "requirement_id": cooled["id"], "confirmed": True})
        self.assertEqual(met.exception.code, "REQUIREMENT_ALREADY_MET")

    def test_a_design_imported_before_the_rows_is_read_from_its_brief(self):
        # Saved before 2026-12-01: its rows are the design's own plot and floors.
        data = fixture("baiti_warehouse")
        legacy = [{"id": m, "metric": m, "expected": v, "confirmed": True, "source": "inferred",
                   "source_id": "designer:building", "evidence": "%s: %s" % (m, v)}
                  for m, v in (("site_width_m", 80), ("site_depth_m", 100), ("level_count", 1))]
        ws = PlanWorkspace(existing_geometry_verifier)
        rev = ws.propose(data["model"], brief=data["brief"], requirements=legacy, expected_head=None, note="legacy")
        review = ws.review(rev.id)
        self.assertFalse(review["can_approve"])
        self.assertIn("أرصفة التحميل: طلبتَ 4، وفي التصميم 0.", " ".join(i.get("message", "") for i in review["issues"]))


if __name__ == "__main__":
    unittest.main()
