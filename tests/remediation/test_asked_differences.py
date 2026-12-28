"""A misreading never stops an approval, and a real miss is asked once (reading step 1, release A).

What he put in a box, pressed or decided holds. What a machine read in his sentences is, when the
plan measurably differs, asked about once before he approves: the finding stays in the review's
issues with ``ask`` (what he wrote, what was understood, what the plan has), and the approval takes
its key. Life safety, access, geometry and the rules of building stop the plan as before.

Texts and buildings are invented; nothing is paid and nothing leaves the machine.
"""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_agent_designer as AD  # noqa: E402
import acs_brief_check as B  # noqa: E402
import acs_brief_reader as BR  # noqa: E402
import acs_dwelling_zoning as DZ  # noqa: E402
import acs_plot_rules as P  # noqa: E402
import acs_residential_access as AR  # noqa: E402
import acs_site_features as SF  # noqa: E402
import acs_villa_program as V  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import warehouse_planning as WP  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_review import UNMET_NOT_ACCEPTED, PlanError, PlanWorkspace, holding, valid_accepted  # noqa: E402
from acs_plan_store import SQLitePlanStore, approval_document  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from acs_plan_store_reload import load_workspace  # noqa: E402

PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
FIXTURES = HERE / "fixtures"
HELD_SOURCES = ("brief:form", "brief:selected-option", "review:owner", "designer:building", "brief:villa-program", "someone new")


def fixture(folder, name):
    return json.loads((FIXTURES / folder / (name + ".json")).read_text(encoding="utf-8"))


def house():
    """A villa of two storeys and four bedrooms that ACS's own review approves."""
    return fixture("villa_program", "villa_livable")["model"]


def one_home(model):
    """``model`` typed as a villa, every room marked as the one home it is."""
    model = copy.deepcopy(model)
    model["meta"]["type"] = "villa"
    model["meta"].pop("type_stated", None)
    for floor in model["floors"].values():
        for room in floor["rooms"]:
            room["unit_id"] = "villa"
    return model


def with_storey(model, kind, name, source, stairs=True):
    """``model`` with one storey more: ``source`` drawn again as a basement or a roof annex."""
    model = copy.deepcopy(model)
    rooms = [dict(copy.deepcopy(r), id=kind[0] + "_" + r["id"]) for r in model["floors"][source]["rooms"]
             if stairs or r.get("role") != "stairs"]
    model["floors"][kind] = {"rooms": rooms}
    level = {"index": -1 if kind == "basement" else 2, "template": kind, "name": name, "kind": kind}
    if kind == "basement":
        model["levels"].insert(0, level)
    else:
        model["levels"].insert(2, level)
        model["levels"][3]["index"] = 3
    return model


def rows_of(brief):
    return AD.requirements_for(None, [], brief)


def draft(model, brief, rows=None, workspace=PlanLockWorkspace):
    ws = workspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=brief, requirements=rows_of(brief) if rows is None else rows, expected_head=None, note="t")
    return ws, rev.id


def reviewed(model, brief, rows=None):
    ws, rid = draft(model, brief, rows)
    return ws.review(rid)


def asked(report):
    return [i for i in report["issues"] if i.get("ask")]


def keys(report):
    return [i["ask"]["key"] for i in asked(report)]


def approve(ws, rid, given=(), **more):
    return ws.approve(rid, expected_head=rid, actor_label=ACTOR, confirmed=True, acknowledge_concept_only=True,
                      acknowledge_unmet=given, **more)


def refused(call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except PlanError as exc:
        return exc.code
    return None


MISSED = "فيلا دورين فيها خمس غرف نوم ومسبح"           # four bedrooms are drawn, and no pool


class Mark(unittest.TestCase):
    """What a finding asked about carries, whoever measured it."""

    def test_a_miss_of_his_sentences_is_asked_and_the_same_row_typed_holds(self):
        report = reviewed(house(), MISSED)
        self.assertTrue(report["can_approve"], report["issues"])
        self.assertEqual(report["scopes"]["program"], "PASS")
        self.assertEqual([i["severity"] for i in report["issues"]], ["error", "error"])
        beds = next(i for i in report["issues"] if i["requirement_id"] == "brief-room-count")
        self.assertEqual({k: beds["ask"][k] for k in ("said", "understood", "drawn", "own", "size", "edit", "held_out")},
                         {"said": MISSED, "understood": "5 غرف نوم", "drawn": "4", "own": False, "size": False, "edit": False,
                          "held_out": False})
        self.assertIn("عدد غرف النوم: طلبتَ 5، وفي التصميم 4.", beds["message"], "the message does not change")
        for source in HELD_SOURCES:
            with self.subTest(source=source):
                rows = [dict(r, source_id=source) for r in rows_of(MISSED)]
                held = reviewed(house(), MISSED, rows)
                self.assertFalse(held["can_approve"])
                self.assertEqual((held["scopes"]["program"], asked(held)), ("FAIL", []))

    def test_every_reading_that_can_miss_says_its_two_sides_in_plain_words(self):
        for brief, understood, drawn, tick, flags in (
                ("فيلا ثلاثة أدوار", "3 أدوار", "دوران", "أقبل دورين بدل 3 أدوار", {"own"}),
                ("فيلا دورين على أرض 30 × 40 م", "أرض 30 × 40 م", "18 × 28 م", "أقبل أرضًا 18 × 28 م بدل 30 × 40 م", set()),
                ("فيلا دورين مع غرفة سائق", "غرفة سائق", "لا غرفة سائق", "أقبل التصميم بلا غرفة سائق", set()),
                ("فيلا دورين وبدون مجلس", "بلا مجلس", "مجلس الضيوف", "وجود المجلس يناسبني", {"own", "held_out"}),
                ("فيلا دورين، غرفة النوم الرئيسية 6 × 7 م", "غرفة النوم الرئيسية 6 × 7 م صافيًا", "4.8 × 5.3 م",
                 "أقبل 4.8 × 5.3 م بدل 6 × 7 م", {"size"}),
                ("فيلا دورين مع سور", "سور حول الأرض", "لا سور", "أقبل التصميم بلا سور", set())):
            with self.subTest(brief=brief):
                report = reviewed(house(), brief)
                self.assertTrue(report["can_approve"], report["issues"])
                ask, = [i["ask"] for i in report["issues"]]
                self.assertEqual((ask["understood"], ask["drawn"], ask["tick"]), (understood, drawn, tick))
                self.assertEqual({k for k in ("own", "size", "edit", "held_out") if ask[k]}, flags)
                self.assertTrue(ask["said"] or ask["understood"])
                if ask["said"]:
                    self.assertIn(ask["said"].strip("…"), brief)
                    self.assertLessEqual(len(ask["said"]), 60 + 2)

    def test_a_written_edit_is_marked_and_quotes_no_words_acs_wrote(self):
        brief, rows, *_ = B.follow_chat_request(house(), house(), "فيلا دورين فيها 4 غرف نوم", rows_of("فيلا دورين فيها 4 غرف نوم"),
                                                "خل غرف النوم خمس غرف")
        self.assertIn("chat:edit", {r.get("source_id") for r in rows})
        ask, = [i["ask"] for i in asked(reviewed(house(), brief, rows))]
        self.assertEqual((ask["edit"], ask["own"], ask["said"], ask["drawn"]), (True, True, None, "4"))
        self.assertTrue(ask["understood"])

    def test_his_words_are_quoted_to_the_end_of_what_he_put_in_brackets(self):
        for brief, said in (("فيلا دورين\n- مسبح للأطفال (لا، ألغوه)\n- مجلس", "مسبح للأطفال (لا، ألغوه)"),
                            ("فيلا دورين\n- مسبح للأطفال (لا، ألغوه\n- مجلس)", "مسبح للأطفال (لا"),
                            ("فيلا دورين مع مسبح، ومجلس كبير", "فيلا دورين مع مسبح")):
            with self.subTest(brief=brief):
                line, = [i["ask"] for i in reviewed(house(), brief)["issues"] if i["requirement_id"] == "brief-space-present"]
                self.assertEqual(line["said"], said)

    def test_keys_are_of_this_version_and_this_line(self):
        first = reviewed(house(), MISSED)
        self.assertEqual(len(set(keys(first))), 2)
        self.assertTrue(all(len(k) == 16 and int(k, 16) >= 0 for k in keys(first)))
        self.assertEqual(keys(first), keys(reviewed(house(), MISSED)), "the same version gives the same keys")
        self.assertFalse(set(keys(first)) & set(keys(reviewed(house(), MISSED + " "))), "another version has others")

    def test_the_mark_of_a_list_line_is_not_quoted_as_his_word(self):
        brief = "فيلا فيها:\n- 5 غرف نوم\n- مجلس"
        row = {"id": "x", "source_id": "brief:text", "evidence": "5 غرف نوم"}
        self.assertEqual(B.his_words(brief, row), "5 غرف نوم")
        # The bracket of «2)» is not one he opened: his own bracket is quoted to its end.
        for mark in ("2) ", "(2) ", "٢- ", "2. ", "• "):
            brief = "فيلا فيها:\n%sغرفة سائق (خارجية) مع حمام\n3) مجلس" % mark
            row = {"id": "x", "source_id": "brief:text", "evidence": "غرفة سائق"}
            self.assertEqual(B.his_words(brief, row), "غرفة سائق (خارجية) مع حمام", mark)

    def test_a_count_taken_for_the_whole_building_says_so(self):
        # «في كل دور غرفتا نوم» read as two in all, four drawn: the line hid just the words that explain it.
        row = {"id": "r", "metric": "stated_room_count", "family": "bedroom", "expected": 2, "label": "عدد غرف النوم",
               "source": "requested", "source_id": "brief:text", "evidence": "غرفتا نوم", "confirmed": True}
        ask, = [i["ask"] for i in asked(reviewed(house(), "فيلا، في كل دور غرفتا نوم", [row]))]
        self.assertEqual((ask["understood"], ask["drawn"]), ("غرفتا نوم في المبنى كله", "4"))
        for more in ({"level": 1, "expected": 1}, {"expected": 5}):      # of one storey, or more than is drawn
            got = [i["ask"]["understood"] for i in asked(reviewed(house(), "فيلا، في كل دور غرفتا نوم", [dict(row, **more)]))]
            self.assertFalse([u for u in got if "المبنى كله" in u], got)

    def test_two_lifts_are_not_understood_as_one(self):
        for brief, understood in (("فيلا دورين مع مصعدين", "مصعد، ولم نقرأ العدد"), ("فيلا دورين مع 3 مصاعد", "مصعد، ولم نقرأ العدد"),
                                  ("فيلا دورين مع مصعد", "مصعد"), ("فيلا دورين مع المصعد", "مصعد"),
                                  # A number of something else, on the line above or before it.
                                  ("فيلا سكنية.\nعدد الأدوار 2\nمصعد", "مصعد"), ("فيلا دورين، مساحة البناء 300 مصعد", "مصعد"),
                                  ("فيلا سكنية.\nعدد غرف النوم 4 مصعد", "مصعد")):
            with self.subTest(brief=brief):
                ask, = [i["ask"] for i in asked(reviewed(house(), brief)) if "صعد" in str(i["ask"]["understood"])]
                self.assertEqual(ask["understood"], understood)

    def test_rooms_missing_altogether_are_said_before_their_sizes(self):
        report = reviewed(house(), "فيلا دورين فيها 5 غرف نوم مقاس كل غرفة 6 × 5 م")
        ask, = [i["ask"] for i in asked(report)]
        self.assertRegex(ask["drawn"], r"^4 غرف نوم فقط، من [0-9.]+ × [0-9.]+ م إلى ")
        self.assertEqual((ask["size"], ask["tick"]), (False, "أقبل 4 بدل 5، والمقاسات كما في التصميم"))
        ask, = [i["ask"] for i in asked(reviewed(house(), "فيلا دورين فيها 4 غرف نوم مقاس كل غرفة 6 × 5 م"))]
        self.assertTrue(ask["size"], "all are drawn: a matter of sizes")

    def test_the_storeys_he_typed_are_met_by_the_count_or_with_the_storeys_his_words_name(self):
        annexed = with_storey(house(), "roof_annex", "الملحق العلوي", "upper")
        typed = [{"id": "level-count", "metric": "level_count", "expected": 2, "confirmed": True, "source": "requested",
                  "source_id": "brief:form", "evidence": "دورين"}]
        for brief, model, stops in (("فيلا دورين", house(), 0), ("فيلا دورين وملحق علوي", annexed, 0), ("فيلا دورين", annexed, 1)):
            with self.subTest(brief=brief, storeys=len(model["levels"])):
                span = {"start": brief.index("دورين"), "end": brief.index("دورين") + 5}
                rows = [dict(typed[0], source_span=span)] + [r for r in rows_of(brief) if r["metric"] != "level_count"]
                report = reviewed(model, brief, rows)
                self.assertEqual([i["requirement_id"] for i in holding(report["issues"])], ["level-count"] * stops)
        ask, = [i["ask"] for i in asked(reviewed(annexed, "فيلا دورين"))]
        self.assertEqual((ask["understood"], ask["drawn"]), ("دوران", "دوران وملحق علوي"))


class RulesHold(unittest.TestCase):
    """What a careless mark would have let through (the critics' traps)."""

    def test_a_building_larger_than_its_land_is_never_a_line_to_tick(self):
        for side, plot, row in (("العرض", {"w": 15, "d": 30}, ("site_width_m", 15)), ("العمق", {"w": 20, "d": 20}, ("site_depth_m", 20))):
            model = house()
            model["meta"]["acs_plot"] = plot
            brief = "فيلا على أرض %s م" % row[1]
            rows = [{"id": i, "metric": metric, "expected": n, "source": "requested", "source_id": "brief:text",
                     "evidence": "أرض %s م" % row[1], "confirmed": True} for i, metric, n in (
                         ("land", *row), ("house", row[0].replace("site", "building"), {"w": 18, "d": 28}["w" if "width" in row[0] else "d"]))]
            with self.subTest(side=side):
                report = reviewed(model, brief, rows)
                self.assertEqual((asked(report), report["can_approve"]), ([], False), report["issues"])

    def test_a_basement_that_may_stay_is_told_to_have_no_stair(self):
        model = with_storey(house(), "basement", "القبو", "ground", stairs=False)
        model["floors"]["basement"]["rooms"] = [{
            "id": "cars", "name": "مواقف سيارات", "role": "parking", "rect": [0, 0, 6.2, 11.0], "walls": ["N", "S", "E", "W"],
            "doors": [{"id": "ramp", "edge": "S", "offset": 1, "width": 3.5, "height": 2.4, "material": "metal"}], "windows": [], "points": []}]
        told = {}
        for brief in ("فيلا دورين", "فيلا دورين بدون قبو"):
            report = reviewed(model, brief)
            told[brief] = "BASEMENT_WITHOUT_STAIR" in {a.get("code") for a in report["advisories"]}
        self.assertEqual(told, {"فيلا دورين": True, "فيلا دورين بدون قبو": True})
        held = [dict(r, source_id="review:owner") for r in rows_of("فيلا دورين بدون قبو")]
        self.assertNotIn("BASEMENT_WITHOUT_STAIR", {a.get("code") for a in reviewed(model, "فيلا دورين بدون قبو", held)["advisories"]},
                         "one that has to go gets no advice to add a stair")

    def test_flats_read_in_his_words_never_leave_a_villa_unchecked(self):
        # The plan is one house by its own type, drawn as one home: its way in is checked whatever his words
        # name, so flats read in them (a neighbour's building, a later plan) are asked about and never stop it.
        words = ("فيلا سكنية.", "مبنى سكني.", "عمارة سكنية.", "فيلا سكنية بجانب عمارة شقق.",
                 "فيلا سكنية قريبة من عمارة فيها شقتان في كل دور.", "فيلا سكنية، وأفكر لاحقًا أن أجعل في كل دور شقتين للأولاد.")
        model = one_home(house())
        rooms = model["floors"]["ground"]["rooms"]
        kitchen = next(r for r in rooms if r["role"] == "kitchen")
        side, start, end = AR.entrance_wall(kitchen, rooms)[:3]
        kitchen["doors"].append({"id": "yard_door", "edge": side, "offset": round(start + 0.7 - kitchen["rect"][0 if side in "NS" else 1], 2),
                                 "width": 0.9, "height": 2.1})
        shut = copy.deepcopy(model)     # the kitchen's own door to the yard is left, and no way in from the street
        hall = next(r for r in shut["floors"]["ground"]["rooms"] if r["role"] == "entrance")
        street, = [d for d in hall["doors"] if hall["id"] not in AR.ways_in(
            [dict(r, doors=[x for x in r["doors"] if x is not d]) if r is hall else r for r in shut["floors"]["ground"]["rooms"]])]
        hall["doors"].remove(street)
        for brief in words:
            with self.subTest(brief=brief):
                sound, closed = reviewed(model, brief), reviewed(shut, brief)
                self.assertEqual((holding(sound["issues"]), sound["can_approve"]), ([], True))
                self.assertEqual(len(asked(sound)), 1 if "في كل دور" in brief else 0)
                self.assertEqual(([i["code"] for i in holding(closed["issues"])], closed["can_approve"]),
                                 (["RESIDENTIAL_ACCESS_DISCONNECTED"], False))
        # Rooms marked as several homes in a plan typed as one house: which entrance is whose is not checked there.
        several = copy.deepcopy(model)
        for room in several["floors"]["upper"]["rooms"]:
            room["unit_id"] = "b"
        self.assertFalse(AR.one_house_drawn(several))
        report = reviewed(several, "في كل دور 4 شقق")
        self.assertIn("stated_units_per_level", {r["metric"] for r in rows_of("في كل دور 4 شقق")})
        self.assertNotIn("brief-units-per-level", [i["requirement_id"] for i in asked(report)])

    def test_one_home_is_known_by_its_type_or_by_its_one_mark(self):
        model, bare = one_home(house()), one_home(house())
        for room in (r for f in bare["floors"].values() for r in f["rooms"]):
            room.pop("unit_id")
        self.assertTrue(AR.one_house_drawn(model) and AR.one_house_drawn(bare))
        for kind, marked, unmarked in (("residential", True, False), (None, True, False), ("apartment", False, False), ("shop", False, False)):
            with self.subTest(kind=kind):
                model["meta"]["type"] = bare["meta"]["type"] = kind
                self.assertEqual((AR.one_house_drawn(model), AR.one_house_drawn(bare)), (marked, unmarked))
        # The family's own rooms beside a flat that is marked: two homes, each by its own rule.
        bare["meta"]["type"] = "villa"
        for room in bare["floors"]["upper"]["rooms"]:
            room["unit_id"] = "flat"
        self.assertFalse(AR.one_house_drawn(bare))

    def test_a_storey_ruled_out_with_no_stair_keeps_its_stair_stop(self):
        for kind, name, source, brief in (("roof_annex", "الملحق العلوي", "upper", "فيلا دورين بدون ملحق"),
                                          ("basement", "القبو", "ground", "فيلا دورين بدون قبو")):
            with self.subTest(kind=kind):
                report = reviewed(with_storey(house(), kind, name, source, stairs=False), brief)
                self.assertFalse(report["can_approve"])
                ruled = next(i for i in asked(report) if i["requirement_id"] == "brief-space-absent")
                self.assertTrue(ruled["ask"]["held_out"] and ruled["ask"]["own"])
                self.assertIn("vertical_circulation", {i.get("scope") for i in holding(report["issues"])}
                              | {k for k, v in report["scopes"].items() if v == "FAIL"})
                self.assertTrue(any(i.get("code") != "REQUIREMENT_MISMATCH" for i in holding(report["issues"])))

    def test_a_missing_thing_given_with_its_size_is_one_line(self):
        found = reviewed(house(), "فيلا دورين مع مسبح 4 × 8 م")["issues"]
        self.assertEqual([(i["ask"]["understood"], i["ask"]["drawn"]) for i in found], [("مسبح 4 × 8 م", "لا مسبح")])

    def test_a_storey_ruled_out_is_said_once(self):
        report = reviewed(with_storey(house(), "roof_annex", "الملحق العلوي", "upper"), "فيلا دورين بدون ملحق")
        self.assertNotIn("UNASKED_ANNEX", {i["code"] for i in report["issues"]})
        self.assertEqual(sum(bool(i.get("ask")) and i["ask"]["held_out"] for i in report["issues"]), 1)

    def test_a_wall_through_the_building_is_never_asked_about(self):
        from test_site_access_contract import sample
        model = sample()
        model["floors"]["home"]["rooms"][0]["rect"] = [12, 14, 8, 8]
        found = {f["code"]: f for f in SF.access_findings(model["site"], "فيلا مع سور وبوابتين للمشاة وبوابة سيارات", model=model)}
        self.assertIn("SITE_BOUNDARY_ROOM", found)
        self.assertNotIn("ask", found["SITE_BOUNDARY_ROOM"])

    def test_what_he_answered_on_the_page_about_the_wall_and_the_gates_holds(self):
        from test_site_access_contract import sample
        site, bare = sample()["site"], dict(sample()["site"], boundary_wall=False)
        for where, line, code in ((site, "حدود الأرض: أريد حدود الأرض مفتوحة بدون سور.", "SITE_BOUNDARY_UNWANTED"),
                                  (site, "حدود الأرض: أريد سورًا جزئيًا.", "SITE_BOUNDARY_PARTIAL_FULL"),
                                  (bare, "حدود الأرض: أريد سورًا على حدود الأرض مع بوابات عند المداخل.", "SITE_BOUNDARY_MISSING"),
                                  (site, "ارتفاع السور: 3 م.", "SITE_BOUNDARY_MISMATCH"),
                                  (site, "بوابات السيارات: 2", "SITE_GATES_CAR"),
                                  (site, "بوابات السيارات: بدون بوابة سيارات.", "SITE_GATES_CAR"),
                                  (site, "بوابات المشاة: بوابة مشاة واحدة.", "SITE_GATES_PEDESTRIAN")):
            with self.subTest(line=line):
                for brief, holds in ((line, True), (line.split(": ", 1)[1], False)):
                    if not holds and code in ("SITE_BOUNDARY_MISMATCH", "SITE_GATES_CAR") and brief[0].isdigit():
                        brief = {"SITE_GATES_CAR": "أبي بوابتين للسيارات", "SITE_BOUNDARY_MISMATCH": "سور بارتفاع 3 م"}[code]
                    found = [f for f in SF.access_findings(where, "فيلا\n" + brief) if f["code"] == code and f["severity"] == "error"]
                    self.assertEqual(len(found), 1, brief)
                    self.assertEqual("ask" not in found[0], holds, brief)
                    if not holds:
                        self.assertTrue(found[0]["ask"]["understood"] and found[0]["ask"]["drawn"])

    def test_the_landing_box_holds_and_the_same_words_are_asked_about(self):
        import test_plot_rules as T
        program = T.REVIEW_REQUIREMENTS
        words = "عمارة، ومدخل كل شقة على بسطة الدرج"
        box = P.resolve(dict(T.NO_PARKING, landing_entries=True), "عمارة", program, "C")
        read = P.resolve(dict(T.NO_PARKING), words, program, "C")
        both = P.resolve(dict(T.NO_PARKING, landing_entries=True), words, program, "C")
        self.assertEqual([r.get("landing_source") for r in (box, read, both)], [None, "words", None])
        self.assertTrue(box["landing_entries"] and read["landing_entries"])
        # Sent back by the page with the next request, his words do not become a box he ticked.
        self.assertEqual([BR.plot_input(r)["landing_entries"] for r in (box, read, both)], [True, False, True])
        corridor = {"floors": {"g": {"rooms": []}, "up": {"rooms": [
            {"id": "st", "name": "درج", "role": "stairs", "rect": [0, 0, 3, 6], "doors": [{"edge": "E", "offset": 1, "width": 1}]},
            {"id": "co", "name": "ممر", "role": "corridor", "rect": [3, 0, 2, 16], "doors": []},
            {"id": "en", "name": "مدخل الشقة", "role": "entrance", "unit_id": "a", "rect": [5, 12, 3, 4],
             "doors": [{"edge": "W", "offset": 1, "width": 1}]}]}},
            "levels": [{"index": 0, "template": "g"}, {"index": 1, "template": "up"}]}
        for rules, asks in ((box, False), (read, True), (both, False), ({k: v for k, v in read.items() if k != "landing_source"}, False)):
            found = []
            P._landing(corridor, rules, found, [])
            self.assertEqual([(f["code"], "ask" in f) for f in found], [("PLOT_ENTRY_NOT_ON_LANDING", asks)])

    def test_the_guest_wc_of_the_villa_table_holds_and_the_same_words_are_asked_about(self):
        case = fixture("villa_program", "villa_livable")
        model = case["model"]
        model["floors"]["ground"]["rooms"] = [r for r in model["floors"]["ground"]["rooms"] if r.get("role") != "bathroom"]
        held = [f for f in V.check(model, case["brief"], case["requirements"], plot={})[0] if f["code"] == "VILLA_GUEST_WC_MISSING"]
        self.assertEqual([("ask" in f) for f in held], [False])
        found = [f for f in V.check(model, "فيلا دورين ودورة مياه للضيوف", [], plot={})[0] if f["code"] == "VILLA_GUEST_WC_MISSING"]
        self.assertEqual([f["ask"]["drawn"] for f in found], ["لا يوجد"])

    def test_docks_and_forklifts_typed_on_the_page_hold(self):
        store = {"floors": {"g": {"rooms": [{"id": "s", "name": "تخزين", "role": "storage", "rect": [0, 0, 40, 30],
                                             "docks": [{"edge": "S", "offset": 4, "width": 4, "count": 1}]}]}},
                 "levels": [{"index": 0, "template": "g"}], "site": {"w": 60, "d": 60}, "meta": {"type": "warehouse"},
                 "equipment": []}
        for brief, holds in (("مستودع مبرد\nعدد الرافعات: 3", True), ("مستودع مبرد فيه 3 رافعات", False)):
            found = [B._fleet_check(store, brief)]
            self.assertEqual([("ask" in f) for f in found], [not holds], brief)
        docks = [f for f in WP._dock_findings(store, "مستودع فيه 4 أرصفة تحميل", [], False)
                 if f["code"] == "WAREHOUSE_DOCKS_FEWER_THAN_STATED"]
        self.assertEqual([(f["ask"]["understood"], f["ask"]["drawn"]) for f in docks], [("4 أرصفة تحميل", "1")])

    def test_two_checks_of_one_thing_are_one_line_and_the_typed_one_wins(self):
        brief = "فيلا دورين مع 6 مواقف"
        report = reviewed(house(), brief)
        self.assertEqual(len([i for i in report["issues"] if i.get("ask") and "مواقف" in str(i["ask"]["understood"])]), 1,
                         [i["code"] for i in report["issues"]])
        rows = [dict(r, source_id="brief:form") if r["metric"] == "stated_parking_count" else r for r in rows_of(brief)]
        held = reviewed(house(), brief, rows)
        self.assertEqual((held["can_approve"], [i["requirement_id"] for i in held["issues"]]), (False, ["brief-parking-count"]))


class Approval(unittest.TestCase):
    def test_he_approves_by_accepting_every_line_once(self):
        for workspace in (PlanWorkspace, PlanLockWorkspace):
            with self.subTest(workspace.__name__):
                ws, rid = draft(house(), MISSED, workspace=workspace)
                first, second = keys(ws.review(rid))
                with self.assertRaises(PlanError) as said:
                    approve(ws, rid)
                self.assertEqual((said.exception.code, str(said.exception)), ("UNMET_ACKNOWLEDGEMENT_REQUIRED", UNMET_NOT_ACCEPTED))
                self.assertEqual(refused(approve, ws, rid, [first]), "UNMET_ACKNOWLEDGEMENT_REQUIRED")
                self.assertEqual(refused(approve, ws, rid, ["f" * 16, second]), "UNMET_ACKNOWLEDGEMENT_REQUIRED")
                self.assertFalse(ws.approved(rid))
                receipt = approve(ws, rid, [second, "not one of them", first])
                self.assertEqual([(line["understood"], line["drawn"]) for line in receipt.accepted], [("5 غرف نوم", "4"), ("مسبح", "لا مسبح")])
                self.assertTrue(valid_accepted(receipt.accepted))
                self.assertEqual(approve(ws, rid), receipt, "an approved version is approved again without the keys")

    def test_the_text_of_the_refusal(self):
        self.assertEqual(UNMET_NOT_ACCEPTED, "لم يُعتمد المخطط بعد: فيه فروق عن وصفك لم تضع علامة أمامها. حدّث الصفحة، ثم "
                                             "اقرأها في «اعتماد المخطط» وضع علامة أمامها.")

    def test_a_plan_that_does_not_stand_is_refused_first(self):
        model = with_storey(house(), "roof_annex", "الملحق العلوي", "upper", stairs=False)
        ws, rid = draft(model, "فيلا دورين بدون ملحق")
        self.assertTrue(keys(ws.review(rid)))
        self.assertEqual(refused(approve, ws, rid), "PLAN_NOT_READY")
        self.assertEqual(refused(approve, ws, rid, keys(ws.review(rid))), "PLAN_NOT_READY")

    def test_a_plan_with_nothing_to_ask_leaves_the_receipt_as_it_was(self):
        ws, rid = draft(house(), "فيلا دورين")
        self.assertEqual(ws.review(rid)["issues"], [])
        receipt = approve(ws, rid)
        self.assertEqual(receipt.accepted, ())
        self.assertNotIn("accepted", approval_document(receipt))


class Stored(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)

    def save(self, brief, model=None, rows=None):
        ws, rid = draft(model or house(), brief, rows)
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=ws.get(rid), expected_head=None)
        return ws, rid

    def command(self, rid, **more):
        return execute_persisted_plan_command(
            self.store, PROJECT, dict({"action": "approve", "expected_head": rid, "confirmed": True, "acknowledge_concept_only": True},
                                      **more), actor_id=ACTOR, verifier=S.existing_geometry_verifier)


class Kept(Stored):
    """The receipt in the stores and back, with and without what he accepted."""

    def test_the_command_the_store_and_the_loader_keep_what_he_accepted(self):
        ws, rid = self.save(MISSED)
        given = keys(ws.review(rid))
        self.assertEqual(refused(self.command, rid), "UNMET_ACKNOWLEDGEMENT_REQUIRED")
        for wrong in ("text", {"a": 1}, [1], ["x" * 65], given * 65):
            self.assertEqual(refused(self.command, rid, acknowledge_unmet=wrong), "INVALID_PLAN_COMMAND")
        result = self.command(rid, acknowledge_unmet=given)
        accepted = result["approval"]["accepted"]
        self.assertEqual([line["key"] for line in accepted], given)
        self.assertEqual(set(accepted[0]), {"key", "said", "understood", "drawn"})
        snapshot = self.store.workspace_snapshot(PROJECT, actor_id=ACTOR)
        self.assertEqual(snapshot["approvals"][0]["accepted"], accepted)
        loaded = load_workspace(self.store, PROJECT, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        self.assertEqual(loaded.accepted(rid), accepted)
        shown = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual((shown["differences"], shown["accepted_differences"]), ([], accepted))
        # Approved twice: the same receipt, whether or not the page sends the keys again.
        again = self.command(rid)
        self.assertEqual(again["approval"], result["approval"])

    def test_a_receipt_with_nothing_accepted_is_stored_byte_for_byte_as_before(self):
        ws, rid = self.save("فيلا دورين")
        result = self.command(rid, acknowledge_unmet=[])
        self.assertNotIn("accepted", result["approval"])
        kept, = self.store.workspace_snapshot(PROJECT, actor_id=ACTOR)["approvals"]
        self.assertEqual(set(kept), {"schema", "revision_id", "revision_content_hash", "bound_content_hash", "model_hash",
                                     "semantic_lock_manifest_hash", "semantic_lock_count", "actor_label", "approved_at", "scope"})
        self.assertNotIn("accepted_differences", S.view(self.store, PROJECT, ACTOR))

    def test_a_malformed_list_is_refused(self):
        ws, rid = draft(house(), MISSED)
        doc = approval_document(approve(ws, rid, keys(ws.review(rid))))
        from acs_plan_store import _validate_approval_shape
        _validate_approval_shape(doc)
        line = doc["accepted"][0]
        for bad in (None, "x", [1], [dict(line, more=1)], [{"key": "a"}], [dict(line, drawn="م" * 201)], [dict(line, key="")], [line] * 129):
            self.assertEqual(refused(_validate_approval_shape, dict(doc, accepted=bad)), "INVALID_STORED_APPROVAL", str(bad)[:40])

    def test_supabase_keeps_both_kinds_of_receipt(self):
        from acs_supabase_plan_store import SupabasePlanStore
        for brief in (MISSED, "فيلا دورين"):
            with self.subTest(brief=brief):
                ws, rid = draft(house(), brief)
                receipt = approve(ws, rid, keys(ws.review(rid)))
                doc, sent = approval_document(receipt), []

                def transport(**call):
                    sent.append(json.loads(call["body"]))
                    return 200, json.dumps(sent[-1]["p_approval"]).encode()
                store = SupabasePlanStore("https://example.supabase.co", "sb_publishable_test", "token", actor_id=ACTOR, transport=transport)
                self.assertEqual(store.save_approval(PROJECT, actor_id=ACTOR, approval=receipt, expected_head=rid), doc)
                self.assertEqual(sent[0]["p_approval"].get("accepted"), [dict(a) for a in receipt.accepted] or None)
                from acs_plan_store import revision_document
                revision = revision_document(ws.get(rid))
                item = {k: revision[k] for k in ("revision_id", "number", "parent_id", "content_hash", "bound_content_hash")}
                row = {"project_id": PROJECT, "revision_json": revision, "approval": {"approval_json": doc}}
                self.assertEqual(SupabasePlanStore._revision_row(PROJECT, [row], item), (revision, doc))


class View(Stored):
    """``differences`` is what the page draws and what the approval needs."""

    def test_the_differences_are_complete_and_their_keys_approve(self):
        _, rid = self.save("فيلا ثلاثة أدوار فيها خمس غرف نوم ومسبح وبدون مجلس، غرفة النوم الرئيسية 6 × 7 م")
        shown = S.view(self.store, PROJECT, ACTOR)
        self.assertTrue(shown["authority"]["can_approve_concept"])
        lines = shown["differences"]
        self.assertEqual([(l["group"], l["understood"], l["drawn"], l["tick"]) for l in lines], [
            ("own", "3 أدوار", "دوران", "أقبل دورين بدل 3 أدوار"),
            ("own", "بلا مجلس", "مجلس الضيوف", "وجود المجلس يناسبني"),
            ("common", "5 غرف نوم على الأقل", "4", None),
            ("common", "مسبح", "لا مسبح", None),
            ("sizes", "غرفة النوم الرئيسية 6 × 7 م صافيًا", "4.8 × 5.3 م", None)])
        self.assertEqual(set(lines[0]), {"key", "code", "requirement_id", "room_ref", "said", "understood", "drawn", "group", "tick",
                                         "why", "judged", "edit", "accept_design_value", "room_size", "change"})
        self.assertEqual([(l["why"], l["judged"], l["edit"]) for l in lines], [(None, None, False)] * 5)
        self.assertEqual((lines[4]["room_size"], lines[4]["accept_design_value"]), ("short", True))
        findings = [f for f in shown["review_findings"] if f.get("severity") != "advisory"]
        self.assertEqual([f.get("asked") for f in findings], [True] * 5)
        self.assertTrue(self.command(rid, acknowledge_unmet=[l["key"] for l in lines])["approval"])

    def test_only_the_head_draft_has_differences(self):
        ws, rid = self.save(MISSED)
        after = ws.propose(house(), brief=MISSED + "\nوشكرًا", requirements=rows_of(MISSED + "\nوشكرًا"), expected_head=rid, note="2")
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=after, expected_head=rid)
        self.assertEqual(S.view(self.store, PROJECT, ACTOR, rid)["differences"], [])
        self.assertEqual(len(S.view(self.store, PROJECT, ACTOR, after.id)["differences"]), 2)

    def test_he_may_still_change_the_request_or_the_size_instead_of_accepting(self):
        _, rid = self.save("فيلا دورين، غرفة النوم الرئيسية 6 × 7 م")
        confirmed = {"expected_head": rid, "confirmed": True}
        rid = S.clear_sizes_version(self.store, PROJECT, ACTOR, dict(confirmed, action="clear_sizes"))["head"]
        line, = S.view(self.store, PROJECT, ACTOR)["differences"]
        self.assertEqual((line["group"], line["room_size"], line["accept_design_value"]), ("sizes", "proposed", True))
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rid,
                                                                  "requirement_id": line["requirement_id"], "confirmed": True})["head"]
        self.assertEqual(S.view(self.store, PROJECT, ACTOR)["differences"], [])
        self.assertTrue(self.command(head)["approval"])

    def test_taking_the_design_where_a_room_is_missing_leaves_nothing_to_repair(self):
        _, rid = self.save("فيلا دورين فيها 5 غرف نوم مقاس كل غرفة 6 × 5 م")
        line, = S.view(self.store, PROJECT, ACTOR)["differences"]
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rid,
                                                                  "requirement_id": line["requirement_id"], "confirmed": True})["head"]
        shown = S.view(self.store, PROJECT, ACTOR)
        self.assertTrue(shown["authority"]["can_approve_concept"], shown["review_findings"])
        self.assertTrue(self.command(head, acknowledge_unmet=[l["key"] for l in shown["differences"]])["approval"])

    def test_the_master_is_not_counted_again_among_the_other_bedrooms(self):
        # 4 bedrooms are drawn: the master, and three others where he asked for four.
        self.save("فيلا دورين، غرفة نوم رئيسية 5 × 4 م و4 غرف نوم مقاس كل غرفة 6 × 5 م")
        lines = S.view(self.store, PROJECT, ACTOR)["differences"]
        line, = [l for l in lines if "4 غرف نوم" in l["understood"]]
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "requirement_id": line["requirement_id"],
                                                                  "expected_head": S.view(self.store, PROJECT, ACTOR)["head"], "confirmed": True})["head"]
        shown = S.view(self.store, PROJECT, ACTOR)
        row, = [r for r in shown["requirements"] if r["id"] == line["requirement_id"]]
        self.assertEqual((row["count"], row["source_id"]), (3, "review:owner"))
        self.assertIn("والعدد 3 بدل 4", shown["brief"], "the decision he made says that the number changed")
        self.assertTrue(shown["authority"]["can_approve_concept"], shown["review_findings"])
        self.assertTrue(self.command(head, acknowledge_unmet=[l["key"] for l in shown["differences"]])["approval"])

    def test_a_room_that_is_not_drawn_is_offered_no_larger_size(self):
        self.save("فيلا دورين، غرفة سائق 3 × 4 م")
        line, = S.view(self.store, PROJECT, ACTOR)["differences"]
        self.assertEqual((line["drawn"], line["room_size"]), ("لا غرفة سائق", None))

    def test_a_repair_in_writing_asks_for_what_he_wants_and_nothing_else(self):
        _, rid = self.save("فيلا دورين فيها 5 غرف نوم مقاس كل غرفة 6 × 5 م، وبدون مجلس، ومصعدين")
        shown = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual({l["understood"]: l["change"] for l in shown["differences"]}, {
            "5 غرف نوم، مقاس كل منها 6 × 5 م صافيًا": "المطلوب: 5 غرف نوم، مقاس كل منها 6 × 5 م صافيًا.",
            "بلا مجلس": "المطلوب: بلا مجلس.", "مصعد، ولم نقرأ العدد": "المطلوب: مصعد، والعدد كما كتبته في وصفي."})
        ws = S.workspace(self.store, PROJECT, ACTOR)
        card = S.blocking_list(ws.get(rid), ws.review(rid))
        self.assertEqual({c["asked"] for c in card}, {True})
        for item in card:           # listed under «لا تمنع الاعتماد»: no order to repair before the approval
            self.assertNotIn("قبل الاعتماد", item["message"])
            self.assertRegex(item["message"], "^كتبتَ: «.+ في التصميم: ")

    def judged(self, brief, **states):
        """The house reviewed with a judgement kept on it: {state: requirement id}."""
        model, rows = house(), rows_of(brief)
        by_id = {r["id"]: r for r in B.rows_for(rows, brief)}
        kept = {state: [{"key": B.finding_key(by_id.get(i["requirement_id"]), i), "said": i["message"], "why": "المقصود الدور العلوي"}
                        for i in reviewed(model, brief)["issues"] if i["requirement_id"] == rid] for state, rid in states.items()}
        model["meta"][B.JUDGED_KEY] = dict({"schema": "2"}, **kept)
        self.save(brief, model, rows)
        return S.view(self.store, PROJECT, ACTOR)

    def test_what_the_ai_read_the_same_way_gets_a_tick_of_its_own(self):
        lines = self.judged(MISSED, right="brief-space-present")["differences"]
        self.assertEqual([(l["group"], l["judged"], l["tick"]) for l in lines],
                         [("own", "right", "أقبل التصميم بلا مسبح"), ("common", None, None)])
        self.assertEqual(lines[0]["why"], "قرأها الذكاء الاصطناعي كما قرأناها، فالأرجح أنها طلبك.")

    def test_what_the_ai_read_another_way_stays_asked_last_with_its_reason(self):
        brief = "فيلا دورين على أرض 30 × 40 م ومسبح"
        lines = self.judged(brief, misread="brief-plot-m")["differences"]
        self.assertEqual([(l["requirement_id"], l["judged"]) for l in lines], [("brief-space-present", None), ("brief-plot-m", "misread")])
        self.assertEqual(lines[1]["why"], "قرأ الذكاء الاصطناعي وصفك كاملًا، ويرى أن المقصود غير ذلك: المقصود الدور العلوي.")

    def test_a_misread_judgement_never_excuses_what_he_typed(self):
        rows = [dict(r, source_id="brief:form") for r in rows_of(MISSED)]
        model = house()
        by_id = {r["id"]: r for r in rows}
        model["meta"][B.JUDGED_KEY] = {"schema": "2", "misread": [
            {"key": B.finding_key(by_id[i["requirement_id"]], i), "said": i["message"], "why": "غير ذلك"} for i in reviewed(house(), MISSED, rows)["issues"]]}
        self.assertFalse(reviewed(model, MISSED, rows)["can_approve"])


class NothingElseMoved(unittest.TestCase):
    """The readers of the review's issues see an asked difference as they saw it before."""

    def test_the_report_of_the_design_does_not_say_it_stops_the_approval(self):
        import acs_report_facts as RF
        report = reviewed(house(), MISSED)
        got = RF.checks_summary(json.dumps([{"module": "acs_brief_check", "blocking": report["issues"], "advisory": []}]))["checks"][0]
        self.assertEqual((got["blocking"], got["advisory"], len(asked(report))), (0, 2, 2))
        self.assertIn(["advisory", "كتبتَ: «%s». فهمنا: 5 غرف نوم. في التصميم: 4." % MISSED], got["open"])

    def test_the_free_repairs_still_see_it(self):
        import acs_plan_voids as VOIDS
        import acs_setback_line as LINE
        import acs_shape_apply as SHAPE
        from test_setback_line import BRIEF, offices
        # The bay window and the closing of gaps weigh a step by this count of the review's notes.
        for blocking in (VOIDS._blocking, SHAPE._blocking):
            self.assertEqual(blocking(house(), MISSED, rows_of(MISSED)), {"REQUIREMENT_MISMATCH": 2})
        self.assertTrue(any("غرف النوم" in str(note) for note in SHAPE._notes(house(), MISSED, rows_of(MISSED))))
        rows = B.extract(BRIEF)
        lines = lambda model: [f["ask"]["understood"] for f in B.check(model, rows, BRIEF)[0] if "الارتداد" in f["message"]]
        self.assertEqual(lines(offices()), ["الارتداد الأمامي 6 م على الأقل", "الارتداد الجانبي 3 م على الأقل", "الارتداد الخلفي 3 م على الأقل"])
        self.assertEqual(lines(LINE.pull_in(offices(), rows, BRIEF, disclose=False)[0]), [])

    def test_the_job_card_and_the_added_findings_still_count_it(self):
        report = reviewed(house(), MISSED)
        self.assertEqual(len(S.blocking_issues(house(), report)), 2)
        self.assertEqual(len(S.added_findings(reviewed(house(), "فيلا دورين"), report)), 2)
        self.assertEqual(S.added_findings(report, report), [])

    def test_a_design_with_a_difference_is_no_reference(self):
        import acs_design_library as LIB
        from unittest.mock import patch
        for issues, good in (([], True), ([{"code": "REQUIREMENT_MISMATCH", "severity": "error", "ask": {}}], False)):
            LIB._CHECKED.clear()
            with patch.object(PlanWorkspace, "review", lambda *_: {"can_approve": True, "issues": issues}), \
                    patch("acs_validate.validate_building", lambda model: ([], [])):
                self.assertEqual(LIB.passes_checks(house()), good)
        LIB._CHECKED.clear()


if __name__ == "__main__":
    unittest.main()
