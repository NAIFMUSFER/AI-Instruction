#!/usr/bin/env python3
"""«فهمنا من وصفك» on the server: what a line of the list can be changed to, his answers and changes applied to the
stored reading, and the full design that starts from it. With the switch at 0 nothing of it exists. Offline: the
services are fakes, the texts are invented, and no request is ever sent."""
import asyncio
import copy
import functools
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT), str(Path(__file__).resolve().parent)) if p not in sys.path]
if __name__ == "__main__":
    os.environ.setdefault("ACS_ENV", "test")
    os.environ.pop("ACS_READING_FACTS", None)

import acs_agent_designer as D
import acs_brief_check as BC
import acs_brief_frame as FRAME
import acs_brief_judge as JUDGE
import acs_designer_workspace as DW
import acs_facts as FACTS
import acs_facts_read as FR
import acs_openai as OA
import acs_plot_rules as PL
import acs_workspace_http as H
import acs_workspace_service as S
import test_designer_workspace as fixture
import test_openai_design as one_request
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_persisted_commands import execute_persisted_plan_command
from acs_plan_review import PlanError
from acs_plan_store import SQLitePlanStore
from test_designer_reimport import Store
from test_workspace_job_lifecycle import ACTOR, PROJECT, JobsTable, call

JOB = fixture.JOB
READ_JOB = "66666666-6666-4666-8666-000000000001"
OTHER = "99999999-9999-4999-8999-999999999999"
ON, OFF = {"ACS_READING_FACTS": "1"}, {"ACS_READING_FACTS": "0"}

# Four bedrooms are drawn in the villa of the fixture, on 18 × 28 m, with no pool and no lift.
TEXT = "فيلا من دورين على أرض 18 في 28 متر\nفيها 6 غرف نوم ومجلس ومسبح ومصعد\nبدون قبو"
REPLY = {"schema": "acs.facts/1", "building_type": "villa", "type_quote": "فيلا", "not_asked": [], "facts": [
    {"quote": "دورين", "kind": "storeys", "total": 2},
    {"quote": "أرض 18 في 28 متر", "kind": "plot", "w": 18, "d": 28},
    {"quote": "6 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 6},
    {"quote": "ومجلس", "kind": "rooms", "role": "majlis"},
    {"quote": "ومسبح", "kind": "element", "role": "pool", "state": "asked"},
    {"quote": "ومصعد", "kind": "element", "role": "lift", "state": "asked"},
    {"quote": "بدون قبو", "kind": "basement", "state": "ruled_out"}]}
STOREYS, LAND, BEDS, MAJLIS, POOL, LIFT, BASEMENT = "1234567"
FIXTURES = ROOT / "tests/remediation/fixtures"
VILLA = json.loads((FIXTURES / "villa_program/villa_livable.json").read_text(encoding="utf-8"))["model"]


def parsed(reply):
    return FACTS.parse(json.dumps(reply, ensure_ascii=False))


def kept(text=TEXT, reply=REPLY, building_type=None):
    """A finished reading, as acs_facts_read.of_job gives it."""
    return {"brief": text, "building_type": building_type, "reply": parsed(reply)}


EXAMPLE = kept(FR.EXAMPLE, FR.EXAMPLE_REPLY)
# The villa as it is drawn; what a test writes after it is what the plan does not have.
HOUSE = "فيلا من دورين على أرض 18 في 28 متر\nفيها 4 غرف نوم"


def read(more, *facts, house=3):
    """A finished reading of the villa with ``more`` written after it: lines 1 to 3 are true of the plan, ``facts`` come after."""
    base = [{"quote": "دورين", "kind": "storeys", "total": 2}, {"quote": "أرض 18 في 28 متر", "kind": "plot", "w": 18, "d": 28},
            {"quote": "4 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 4}]
    return kept(HOUSE + "\n" + more, dict(REPLY, facts=base[:house] + list(facts)))


def storey(n, quote):
    return {"scope": {"quote": quote, "is": "storey:%d" % n}}


def start(changes=None, answers=None, stored=None, **more):
    """The checked start of a full design that names a reading."""
    stored = stored or kept()
    return DW.design_command(dict({"action": "design", "job_id": JOB, "brief": stored["brief"], "expected_head": None, "confirmed": True,
                                   "reading": {"job_id": READ_JOB, "answers": answers or {}, "changes": changes or {}}}, **more), stored)


def refusal(run, *args, **kwargs):
    try:
        run(*args, **kwargs)
    except PlanError as exc:
        return exc.code, str(exc)
    return None


def listed(found):
    return {line["n"]: line for group in FACTS.lines(found) for line in group["lines"]}


def said(command):
    """What stands after his own words in the brief the designer is sent."""
    return command["brief"][len(TEXT):].strip().split("\n")


def row(command, n):
    return next((r for r in command["requirements"] if r["id"] == "read-%s" % n), None)


class Table(JobsTable):
    """The jobs table, and the two questions asked of it about a reading."""

    def __init__(self, stored=None, **more):
        super().__init__()
        if stored:
            asked = {"action": "read_brief", "facts": True, "brief": stored["brief"], **({"building_type": stored["building_type"]} if stored["building_type"] else {})}
            self.rows[READ_JOB] = dict({"id": READ_JOB, "project_id": PROJECT, "created_by": ACTOR, "state": "SUCCEEDED", "resume_command": asked,
                                        "created_at": "2026-12-30T10:00:00+00:00", "checkpoint": FR.receipt(
                                            asked, stored["reply"], FACTS.check(stored["brief"], stored["reply"]))}, **more)
        self.asked_for_a_reading, self.member = 0, True

    def _request(self, method, path, payload=None, **kwargs):
        if method == "GET" and path.startswith("/rest/v1/acs_projects?"):
            return [{"id": PROJECT}] if self.member else []
        if method == "GET" and "checkpoint->>kind=eq." + FR.KIND in path:
            self.asked_for_a_reading += 1
            asked = dict(part.split("=eq.", 1) for part in path.split("?", 1)[1].split("&") if "=eq." in part)
            kind, key = asked.pop("checkpoint->>kind"), asked.pop("checkpoint->>key", None)
            return [copy.deepcopy(r) for r in self.rows.values() if all(r.get(k) == v for k, v in asked.items())
                    and (r.get("checkpoint") or {}).get("kind") == kind and key in (None, r["checkpoint"]["key"])][:1]
        return super()._request(method, path, payload, **kwargs)


# ── what a line can be changed to, and what it then says ─────────────────────
class Lines(unittest.TestCase):
    def test_what_each_line_can_be_changed_to(self):
        lines = listed(FACTS.check(EXAMPLE["brief"], EXAMPLE["reply"]))
        count = lambda now, low, high, *more: dict({"change": ["drop", "value", *("state",) * bool(more)], "value": now, "min": low, "max": high},
                                                   **({"state": more[0]} if more else {}))
        self.assertEqual({n: {k: v for k, v in line.items() if k in ("change", "value", "min", "max", "state")} for n, line in lines.items() if n}, {
            1: count(2, 1, 99), 2: {"change": ["drop"]}, 3: count(1, 1, 200, "asked"), 4: {"change": ["drop"]},
            5: count(1, 1, 200, "asked"), 6: count(2, 1, 200, "asked"), 7: count(1, 1, 200, "asked"), 8: count(4, 1, 200, "asked"),
            9: count(1, 1, 200, "asked"), 10: count(1, 1, 200, "asked"), 11: {"change": ["drop", "state"], "state": "asked"},
            12: {"change": ["drop", "state"], "state": "ruled_out"}})

    def test_a_change_is_the_line_and_its_question_goes(self):
        found = FACTS.settled(TEXT, parsed(REPLY), None, {}, {3: {"value": 4}, 5: {"drop": True}, 6: {"state": "ruled_out"}, 7: {"state": "asked"}})
        lines = listed(found)
        self.assertEqual({n: lines[n]["text"] for n in (3, 6, 7)}, {3: "4 غرف نوم", 6: "بلا مصعد", 7: "قبو"})
        self.assertNotIn(5, lines)
        self.assertEqual([x["text"] for x in found["said"]], ["تصحيح مني: 4 غرف نوم", "لا أقصد: مسبح", "تصحيح مني: بلا مصعد", "تصحيح مني: أريد: قبو"])
        self.assertEqual(found["questions"], [])
        self.assertEqual({n: (lines[n].get("value"), lines[n].get("state")) for n in (3, 6)}, {3: (4, "asked"), 6: (None, "ruled_out")})

    def test_what_he_cannot_have_meant_is_refused(self):
        for answers, changes in (({}, {99: {"drop": True}}), ({}, {3: {"value": 0}}), ({}, {3: {"value": 10001}}), ({}, {3: {"value": True}}),
                                 ({}, {3: {"value": "4"}}), ({}, {3: {}}), ({}, {3: {"value": 4, "drop": True}}), ({}, {3: {"drop": False}}),
                                 ({}, {2: {"value": 4}}), ({}, {5: {"state": "maybe"}}), ({}, {5: {"more": 1}}), ({3: "yes"}, {}), ({99: "yes"}, {})):
            with self.subTest(answers=answers, changes=changes), self.assertRaises(FACTS.NotHis):
                FACTS.settled(TEXT, parsed(REPLY), None, answers, changes)

    def test_a_line_that_speaks_against_his_is_asked_about_and_never_two_numbers(self):
        """He refuses the kitchens; «واحد منهم خارجي» still asks for one. Nothing holds it until he says."""
        found = FACTS.settled(EXAMPLE["brief"], EXAMPLE["reply"], None, {}, {6: {"state": "ruled_out"}})
        question, = found["questions"]
        self.assertEqual((question["n"], question["why"], question["text"]), (7, "G7", "كتبتَ «واحد منهم خارجي» وكتبتَ «بلا مطبخ في الدور الأرضي». أيهما تريد؟"))
        rows = {r["id"]: r for r in FACTS.start_rows(EXAMPLE["brief"], "\n".join([EXAMPLE["brief"], *(x["text"] for x in found["said"])]), found)}
        self.assertEqual((rows["read-7"]["open"], rows["read-7"]["source_id"]), (True, "brief:read"))
        # His answer keeps one of the two and takes the other away.
        code = next(c["code"] for c in question["choices"] if "بلا مطبخ" in c["text"])
        found = FACTS.settled(EXAMPLE["brief"], EXAMPLE["reply"], None, {7: code}, {6: {"state": "ruled_out"}})
        self.assertEqual((found["questions"], 7 in listed(found), listed(found)[6]["text"]), ([], False, "بلا مطبخ في الدور الأرضي"))

    def test_the_same_presses_twice_give_the_same_list(self):
        presses = ({}, {3: {"value": 5}, 6: {"drop": True}})
        self.assertEqual(FACTS.settled(TEXT, parsed(REPLY), None, *presses), FACTS.settled(TEXT, parsed(REPLY), None, *copy.deepcopy(presses)))


# ── the start: his sentences, his rows, and what he left standing ────────────
class Start(unittest.TestCase):
    def test_a_line_he_changed_is_his_and_the_designer_reads_it(self):
        command = start({BEDS: {"value": 4}, POOL: {"drop": True}, LIFT: {"state": "ruled_out"}, STOREYS: {"value": 3}})
        self.assertTrue(command["brief"].startswith(TEXT + "\n"), "his own words stand as he wrote them")
        self.assertEqual(said(command), ["تصحيح مني: 3 أدوار", "تصحيح مني: 4 غرف نوم", "لا أقصد: مسبح", "تصحيح مني: بلا مصعد"])
        self.assertEqual(command["typed_lines"], said(command))
        self.assertNotIn("reading", command, "the page's presses are applied, not stored")
        held = {n: (row(command, n)["metric"], row(command, n)["expected"], row(command, n)["evidence"]) for n in (STOREYS, BEDS)}
        self.assertEqual(held, {STOREYS: ("level_count", 3, "تصحيح مني: 3 أدوار"), BEDS: ("stated_room_count", 4, "تصحيح مني: 4 غرف نوم")})
        for n in (STOREYS, BEDS, LIFT):
            self.assertEqual((row(command, n)["source_id"], BC.from_words(row(command, n))), ("brief:form", False), n)
        for n in (LAND, MAJLIS, BASEMENT):
            self.assertEqual((row(command, n)["source_id"], BC.from_words(row(command, n))), (BC.READ_MARK, True), n)
        self.assertIsNone(row(command, POOL))
        for r in command["requirements"]:
            self.assertEqual((r["read_by"], command["brief"][r["source_span"]["start"]:r["source_span"]["end"]]), (BC.READ_MARK, r["evidence"]))
        self.assertEqual(json.dumps(command["requirements"], ensure_ascii=False).count('"expected": 6'), 0, "the old number is in no row")

    def test_both_designers_read_his_sentences(self):
        command = start({BEDS: {"value": 4}})
        told = FRAME.frame("design", command["brief"], FRAME.stale_answer(command["doubts"])) + FRAME.as_written(command["doubts"])
        self.assertIn("تصحيح مني: 4 غرف نوم", told)
        self.assertIn("كتبها المالك بعد أن راجع القائمة: خذ بها، واترك ما يخالفها في أول الوصف", told)
        self.assertNotIn("6 غرف نوم", FRAME.frame("design", command["brief"], FRAME.stale_answer(command["doubts"])))

    def test_the_words_must_be_the_ones_that_were_read(self):
        stale = ("READING_STALE", "تغيّر وصفك بعد قراءته. نقرؤه من جديد قبل التصميم.")
        for brief in (TEXT + "ا", TEXT.replace("6", "5"), TEXT + "\nوأريد مواقف", "\n" + TEXT):
            with self.subTest(brief):
                self.assertEqual(refusal(start, brief=brief), stale)
        # What the page adds for his boxes and his type stands after the words, and is not another description.
        for brief, more in ((TEXT + "\nنوع المبنى: فيلا سكنية", {}), (TEXT + "\nالمجموع 5 غرف نوم.", {"typed_lines": ["المجموع 5 غرف نوم."]})):
            with self.subTest(brief):
                self.assertTrue(start(brief=brief, **more)["brief"].startswith(brief))

    def test_a_box_against_a_line_is_never_a_refusal(self):
        box = "المجموع 5 غرف نوم."
        command = start(brief=TEXT + "\n" + box, typed_lines=[box])
        beds = [r for r in command["requirements"] if r.get("family") == "bedroom"]
        self.assertEqual([(r["expected"], r["source_id"], r.get("open")) for r in beds], [(5, "brief:form", None), (6, "brief:read", True)],
                         "the box holds; his sentence of another number is asked about once")
        # He then changed the same line on the list: that is his later word.
        command = start({BEDS: {"value": 4}}, brief=TEXT + "\n" + box, typed_lines=[box])
        beds = [r for r in command["requirements"] if r.get("family") == "bedroom"]
        self.assertEqual([(r["expected"], r["evidence"]) for r in beds], [(4, "تصحيح مني: 4 غرف نوم")])

    def test_an_open_question_never_stops_the_start(self):
        """Nothing is held for it, the designer is told that it is open, and what his words say is asked about after the design."""
        import test_facts_read as read
        stored = {"brief": read.TEXT, "building_type": None, "reply": parsed(read.REPLY)}
        question, = FACTS.check(stored["brief"], stored["reply"])["questions"]
        command = start(stored=stored)
        left = row(command, question["n"])
        self.assertEqual((left["open"], left["source_id"], left["metric"], left["expected"]), (True, "brief:read", "stated_units_per_level", 2))
        self.assertIn(question["text"], command["doubts"]["said"])
        self.assertIn(question["text"], FRAME.as_written(command["doubts"]))
        answered = start(answers={str(question["n"]): "floor"}, stored=stored)
        self.assertEqual((row(answered, question["n"])["source_id"], row(answered, question["n"])["metric"]), ("brief:form", "stated_units_per_level"))
        self.assertEqual(answered["doubts"]["said"], [])
        self.assertIn("توضيح مني: ", answered["brief"])

    def test_the_type_he_answered_is_the_type_of_the_design(self):
        question = FACTS.check(TEXT, parsed(REPLY), "warehouse")["questions"][0]
        self.assertEqual((question["n"], [c["code"] for c in question["choices"]]), (0, ["warehouse", "villa"]))
        self.assertEqual(start(answers={"0": "villa"}, building_type="warehouse")["building_type"], "villa")
        self.assertEqual(start(building_type="warehouse")["building_type"], "warehouse")

    def test_the_type_on_the_list_is_the_type_of_the_design(self):
        # A word rule takes the first for a factory, and does not know the second: what he read on the list is what is designed.
        typed = lambda text, kind, quote: start(stored=kept(text, dict(REPLY, building_type=kind, type_quote=quote, facts=[])))["building_type"]
        self.assertEqual(typed("نبغى مصلى لعمال المصنع، يكفي 200 مصلٍّ، وله ميضأة ودورات مياه.", "mosque", "مصلى"), "mosque")
        self.assertEqual(typed("نفكر في مقر لجمعية الحي من دورين، استقبال تحت ومكاتب الموظفين فوق.", "office", "مقر لجمعية الحي"), "office")
        # «بيت» is a wide word: the home he names beside it keeps its own rules. Shops with flats over them keep both.
        self.assertEqual(typed("أبغى بيت العمر، فيلا من دورين على أرض 20 في 30.", "residential", "بيت العمر"), "villa")
        self.assertEqual(typed("عمارة سكنية من ثلاثة أدوار فوق المحلات، وكل دور شقتين.", "mixed_use", "عمارة سكنية من ثلاثة أدوار فوق المحلات"), "mixed_use")
        # And a type he chose over the description, or answered on the list, stands as it is.
        words = kept("أبغى بيت العمر، فيلا من دورين على أرض 20 في 30.", dict(REPLY, building_type="residential", type_quote="بيت العمر", facts=[]))
        self.assertEqual(start(stored=words, building_type="residential")["building_type"], "residential")
        shops = kept("تحت محلات وفوق شقق في عمارة من أربعة أدوار.", dict(REPLY, building_type=None, type_quote="", facts=[]))
        self.assertEqual(start(answers={"0": "commercial"}, stored=shops)["building_type"], "commercial")

    def test_a_building_the_ai_has_no_name_for_is_asked_about_once_on_the_list(self):
        gym = kept("أبغى نادي رياضي لأهل الحي: صالة أجهزة تحت، وصالة كاراتيه فوقها.", dict(REPLY, building_type=None, type_quote="", facts=[]))
        asked = FACTS.check(gym["brief"], gym["reply"])["questions"]
        self.assertEqual([(q["n"], q["why"], [c["code"] for c in q["choices"]]) for q in asked], [(0, "type_unknown", ["residential", "office", "commercial"])])
        answered = start(answers={"0": "commercial"}, stored=gym)
        self.assertEqual((answered["building_type"], answered["doubts"]["said"]), ("commercial", []))
        self.assertEqual(settle(gym, {0: "commercial"})["questions"], [])
        left = start(stored=gym)                     # left to the designer: nothing is decided for him, and it is told as open
        self.assertEqual((left.get("building_type"), left["doubts"]["said"]), (None, [asked[0]["text"]]))
        self.assertEqual(refusal(start, answers={"0": "villa"}, stored=gym)[0], "INVALID_PLAN_COMMAND")
        # «لا» to a type he never named: no second question in its place.
        guessed = kept(gym["brief"], dict(REPLY, building_type="school", type_quote="", facts=[]))
        self.assertEqual([c["code"] for c in FACTS.check(guessed["brief"], guessed["reply"])["questions"][0]["choices"]], ["yes", "no"])
        self.assertEqual(settle(guessed, {0: "no"})["questions"], [])
        self.assertNotIn("building_type", start(answers={"0": "no"}, stored=guessed))

    def test_a_building_of_a_closed_type_is_told_with_its_list(self):
        # No word of a clinic is in it: the word rule lets it through, and the reading is the first to know.
        words = "زوجتي طبيبة جلدية وتبغى مكان لها من دورين، أربع غرف كشف وانتظار."
        reply = dict(REPLY, building_type="clinic", type_quote="زوجتي طبيبة جلدية", facts=[{"quote": "دورين", "kind": "storeys", "total": 2}])
        checked = lambda chosen=None, **more: FR.checked(words, json.dumps(dict(reply, **more), ensure_ascii=False), chosen)[1]
        told = FR.shown({"reading": checked()})["closed"]
        self.assertTrue(told.startswith("فهمنا من وصفك أنك تطلب تصميم عيادة («زوجتي طبيبة جلدية»)، وهذا النوع غير متاح"), told)
        self.assertNotIn("لم يُرسل", told, "one request was sent: its words were read")
        self.assertNotIn("closed", FR.shown({"reading": checked("office")}), "another type he chose is his")
        self.assertNotIn("closed", FR.shown({"reading": checked(type_quote="")}), "not in his words: he is asked")
        # So for a start of such a list, and for his answer to that question.
        self.assertEqual(refusal(start, stored=kept(words, reply)), ("TRIAL_TYPE_CLOSED", told))
        unsaid = kept(words, dict(reply, type_quote=""))
        sent = {"action": "answer_reading", "reading": {"job_id": READ_JOB, "answers": {"0": "yes"}, "changes": {}}}
        self.assertEqual(refusal(FR.answered, sent, unsaid)[0], "TRIAL_TYPE_CLOSED")
        self.assertEqual(FR.answered(dict(sent, reading=dict(sent["reading"], answers={"0": "no"})), unsaid)["questions"], [])

    def test_a_storey_of_clinics_in_an_open_building_is_closed_and_one_clinic_is_not(self):
        room = lambda quote, role="clinic_room", **more: dict({"quote": quote, "kind": "rooms", "role": role}, **more)
        def told(words, kind, quote, *facts):
            reply = dict(REPLY, building_type=kind, type_quote=quote, facts=list(facts))
            return FR.checked(words, json.dumps(reply, ensure_ascii=False))[1].get("closed"), reply
        words = "مبنى تجاري 3 أدوار، معرض تحت وفوقه عيادات ومختبر"
        closed, reply = told(words, "commercial", "مبنى تجاري", room("معرض", "showroom"), room("عيادات"), room("ومختبر", "lab"))
        self.assertIn("عيادات", closed)
        self.assertEqual(refusal(start, stored=kept(words, reply)), ("TRIAL_TYPE_CLOSED", closed), "nothing starts")
        self.assertTrue(told("عمارة تجارية: محلات تحت وعيادات في الأول ومكاتب فوق", "mixed_use", "عمارة تجارية",
                             room("محلات", "shop"), room("وعيادات"), room("ومكاتب", "office"))[0])
        for words, kind, quote, *facts in (
                ("مقر شركة من دورين فيه مكاتب وعيادة للموظفين", "office", "مقر شركة", room("مكاتب", "office"), room("وعيادة")),
                ("مدرسة فيها 12 فصل وعيادة وغرفتين كشف", "school", "مدرسة", room("12 فصل", "classroom", value=12), room("وعيادة"), room("وغرفتين كشف", value=2)),
                ("فيلا دورين وفيها غرفة علاج طبيعي للوالد", "villa", "فيلا", room("غرفة علاج طبيعي", "other", name="غرفة علاج طبيعي")),
                ("مبنى مكاتب بدون عيادات", "office", "مبنى مكاتب", room("بدون عيادات", state="ruled_out")),
                ("مبنى تجاري فيه مختبر أسنان ومكاتب", "commercial", "مبنى تجاري", room("مختبر أسنان", "lab"), room("ومكاتب", "office"))):
            with self.subTest(words):
                self.assertIsNone(told(words, kind, quote, *facts)[0])

    def test_a_description_with_no_line_is_still_marked(self):
        empty = {"schema": "acs.facts/1", "building_type": None, "type_quote": "", "facts": [], "not_asked": []}
        command = start(stored=kept("بيت جميل لعائلتي في أطراف المدينة", empty))
        self.assertEqual([r["metric"] for r in command["requirements"]], [BC.NONE_STATED])
        self.assertTrue(BC.read_by_ai(command["requirements"]))

    def test_what_is_not_a_reading_is_refused(self):
        for changes in ({"99": {"drop": True}}, {BEDS: {"value": 10001}}, {"x": {"drop": True}}, {BEDS: 4}, {str(n): {"drop": True} for n in range(1, 62)}):
            with self.subTest(changes=str(changes)[:40]):
                self.assertEqual(refusal(start, changes)[0], "INVALID_PLAN_COMMAND")
        for reading in (None, [], {}, {"job_id": "x"}, {"job_id": READ_JOB, "more": 1}, {"job_id": READ_JOB, "answers": []}):
            with self.subTest(reading=reading):
                self.assertEqual(refusal(start, reading=reading)[0], "INVALID_PLAN_COMMAND")

    def test_a_brief_that_grows_too_long_says_so(self):
        long = TEXT + "\n" + "كلمة " * 3990
        stored = kept(long)
        self.assertEqual(refusal(start, {BEDS: {"value": 4}}, stored=stored)[0], "DESCRIPTION_TOO_LONG")


# ── the requests of the page ─────────────────────────────────────────────────
class Site(one_request.Design):
    """The product's own middleware over a jobs table that holds one finished reading."""

    def setUp(self):
        super().setUp()
        switch = patch.dict(os.environ, ON)
        switch.start()
        self.addCleanup(switch.stop)
        self.table = Table(kept())

    def reading(self, changes=None, answers=None, job=READ_JOB):
        return {"job_id": job, "answers": answers or {}, "changes": changes or {}}

    async def answer(self, **more):
        def never(*a, **k):
            raise AssertionError("a press on the list starts, holds and asks nothing")
        with patch.object(H.SPEND, "reserve", never), patch.object(H, "_insert_job", never), patch.object(OA, "respond", never), \
                patch.object(D, "Client", never):
            return await call(self.middleware, dict({"action": "answer_reading", "reading": self.reading()}, **more))


for _name in [n for n in dir(one_request.Design) if n.startswith("test_")]:
    setattr(Site, _name, None)              # they run where they live


class Free(Site):
    """answer_reading: the list as it stands, applied by the server alone."""

    async def test_the_list_as_it_stands(self):
        status, body = await self.answer()
        self.assertEqual((status, set(body)), (200, {"ok", "facts", "questions"}))
        self.assertEqual(body["facts"], FACTS.lines(FACTS.check(TEXT, parsed(REPLY))))
        status, body = await self.answer(reading=self.reading({BEDS: {"value": 4}, POOL: {"drop": True}}))
        texts = {line["n"]: line["text"] for group in body["facts"] for line in group["lines"]}
        self.assertEqual((status, texts[3], 5 in texts, body["questions"]), (200, "4 غرف نوم", False, []))
        self.assertEqual((list(self.table.rows), H.SPEND.MEMORY.rows), ([READ_JOB], {}), "no job, no hold")

    async def test_whose_reading_it_is(self):
        for name, table in (("not found", Table()), ("another account's", Table(kept(), created_by=OTHER)), ("another project's", Table(kept(), project_id=OTHER)),
                            ("not finished", Table(kept(), state="RUNNING")), ("another kind", Table(kept(), checkpoint={"kind": "designer"}))):
            with self.subTest(name):
                self.table = table
                for status, body in (await self.answer(), await self.design(brief=TEXT, reading=self.reading())):
                    self.assertEqual((status, body["error"]["code"], body["error"]["message"]), (400, "READING_STALE", FR.STALE))
                self.assertNotIn(JOB, self.table.rows)
        self.table = Table(kept())
        with patch.object(FR, "PROMPT_VERSION", "older"):
            self.assertEqual((await self.answer())[1]["error"]["code"], "READING_STALE", "read by rules that have changed since")

    async def test_who_left_the_project_reads_nothing_of_it(self):
        self.table.member = False
        status, body = await self.answer()
        self.assertEqual((body["error"]["code"], self.table.asked_for_a_reading), ("PROJECT_ACCESS_DENIED", 0), status)

    async def test_what_is_refused_starts_nothing(self):
        for reading in (self.reading({"99": {"drop": True}}), self.reading({BEDS: {"value": 0}}), self.reading(answers={BEDS: "yes"}),
                        self.reading({str(n): {"drop": True} for n in range(1, 62)}), self.reading(job="x"), None, "x"):
            for status, body in (await self.answer(reading=reading), await self.design(brief=TEXT, reading=reading)):
                self.assertEqual((status, body["error"]["code"], body["error"]["message"]), (400, "INVALID_PLAN_COMMAND", FR.NOT_TAKEN), reading)
        self.assertEqual((await self.answer(nonsense=1))[1]["error"]["code"], "INVALID_PLAN_COMMAND")
        self.assertEqual((list(self.table.rows), H.SPEND.MEMORY.rows), ([READ_JOB], {}))

    async def test_the_type_he_chose_is_checked_with_it(self):
        _, body = await self.answer(building_type="warehouse")
        self.assertEqual(body["questions"][0]["n"], 0)
        _, body = await self.answer(building_type="warehouse", reading=self.reading(answers={"0": "villa"}))
        self.assertEqual(body["questions"], [])
        self.assertEqual((await self.answer(building_type="castle"))[1]["error"]["code"], "INVALID_BUILDING_TYPE")


class Started(Site):
    """The start over the site, to what the designer is sent and what is stored."""

    async def test_the_managed_designer_is_sent_his_sentences(self):
        status, body = await self.design(brief=TEXT, reading=self.reading({BEDS: {"value": 4}}))
        self.assertEqual(status, 202, body)
        await asyncio.gather(*list(self.middleware.tasks))
        command = self.table.rows[JOB]["resume_command"]
        self.assertEqual((said(command), row(command, BEDS)["expected"], "reading" in command), (["تصحيح مني: 4 غرف نوم"], 4, False))
        task = self.api.posted("/v1/sessions")[0]["initial_events"][0]["description"]
        self.assertIn("تصحيح مني: 4 غرف نوم", task)
        self.assertIn("خذ بها، واترك ما يخالفها في أول الوصف", task)
        # The same start sent again (a lost answer): the same job, one session.
        status, again = await self.design(brief=TEXT, reading=self.reading({BEDS: {"value": 4}}))
        self.assertEqual((again["job"]["id"], len(self.api.posted("/v1/sessions"))), (JOB, 1), again)

    async def test_the_one_request_designer_is_sent_them_too(self):
        sent = []
        reply = OA.Result(fixture.VILLA.decode(), 1000, 500, "end_turn")
        real = OA.respond
        with self.route("openai"), patch.object(OA, "payload", side_effect=lambda *a, _real=OA.payload, **k: sent.append(a) or _real(*a, **k)):
            stored = await self.run_job(reply, brief=TEXT, reading=self.reading({BEDS: {"value": 4}}))
        self.assertIs(OA.respond, real)
        self.assertEqual(said(stored["resume_command"]), ["تصحيح مني: 4 غرف نوم"])
        self.assertIn("تصحيح مني: 4 غرف نوم", "".join(str(part) for part in sent[0]))

    async def test_the_state_says_that_the_list_exists(self):
        with patch.object(S, "view", lambda *a: {"ok": True, "head": None}):
            for env, there in ((ON, True), (OFF, False)):
                with patch.dict(os.environ, env):
                    _, body = await call(self.middleware, {"action": "state"})
                self.assertEqual(body.get("reading_facts", False), there)
                self.assertEqual("reading_facts" in body, there)


class Off(Site):
    """The switch at 0, or anything but 1: what the server answered and stored before this list."""

    SWITCH = (None, "", "0", "true", "2", " 1")

    def switched(self, value):
        env = {} if value is None else {"ACS_READING_FACTS": value}
        held = patch.dict(os.environ, env)
        held.start()
        self.addCleanup(held.stop)
        if value is None:
            os.environ.pop("ACS_READING_FACTS", None)

    async def test_nothing_of_it_exists(self):
        """The codes of a field and a command nobody knows; whose list was open when it was closed is told so."""
        for value in self.SWITCH:
            with self.subTest(value):
                self.switched(value)
                for answer, like in ((await self.answer(), await call(self.middleware, {"action": "nonsense"})),
                                     (await self.design(brief=TEXT, reading=self.reading({BEDS: {"value": 4}})), await self.design(brief=TEXT, nonsense=1))):
                    self.assertEqual((answer[0], answer[1]["error"]["code"]), (like[0], like[1]["error"]["code"]))
                    self.assertEqual(answer[1]["error"]["message"], FR.CLOSED)
        self.assertEqual((list(self.table.rows), self.table.asked_for_a_reading, H.SPEND.MEMORY.rows), ([READ_JOB], 0, {}))

    async def test_a_start_stores_what_it_stored(self):
        """The same with the switch at 1: without «reading» a start is today's."""
        stored = []
        for env in (OFF, ON):
            self.table = Table()
            H.SPEND.MEMORY.reset()
            with patch.dict(os.environ, env):
                status, body = await self.design(brief=TEXT)
                self.assertEqual(status, 202, body)
                await asyncio.gather(*list(self.middleware.tasks))
            job = self.table.rows[JOB]
            self.assertEqual({k: job["resume_command"][k] for k in ("action", "brief", "confirmed", "expected_head", "job_id")},
                             {"action": "design", "brief": TEXT, "confirmed": True, "expected_head": None, "job_id": JOB})
            self.assertNotIn(FR.KIND, json.dumps(job))
            stored.append({k: job[k] for k in ("resume_command", "input_hash", "expected_head", "state")})
        self.assertEqual(stored[0], stored[1])
        self.assertEqual(set(stored[0]["resume_command"]) & {"reading", "typed_lines"}, set())

    def test_no_request_says_that_an_ai_read_the_words(self):
        """The mark is the server's: a hand-made request that wore it would silence every rule about his words, and the
        plan would be approved without its differences. With the switch at 1 as well, for a start without «reading»."""
        plain = {"id": "his-levels", "metric": "level_count", "operator": "eq", "expected": 2, "unit": "count", "scope": "building",
                 "level": None, "source": "requested", "confirmed": True, "source_id": "owner:form", "evidence": "دورين"}
        forged = [{"source_id": BC.READ_MARK}, {"read_by": BC.READ_MARK}, {"told": True}, {"unmeasured": "عدده"}, {"street": "N"},
                  {"about": {"metric": "stated_room_count", "family": "bedroom"}, "told": True}]
        start = {"action": "design", "job_id": JOB, "brief": TEXT, "expected_head": None, "confirmed": True}
        quick = {"action": "generate", "job_id": JOB, "brief": TEXT, "expected_head": None, "confirmed": True, "option": "A",
                 "max_provider_calls": 6, "building_type": "villa"}

        def held(command, check, rows):
            """The rows a plan of this request is held to."""
            for _ in range(8):                       # each doubt is said once, as on the page
                try:
                    out = check(command)
                    break
                except PlanError as doubt:
                    command = dict(command, as_written=[*command.get("as_written", ()), str(doubt)])
            said = [(r["metric"], r.get("family") or r.get("key"), r["expected"]) for r in rows(out)]
            self.assertFalse(BC.read_by_ai(rows(out)))
            return said
        for env in (OFF, ON):
            with patch.dict(os.environ, env):
                for command, check, rows in (
                        (start, DW.design_command, lambda out: D.requirements_for(None, out["requirements"], out["brief"], out.get("typed_lines") or ())),
                        (quick, S.generation_command, S.stated_rows)):
                    honest = held(dict(command, requirements=[plain]), check, rows)
                    self.assertGreater(len(honest), 4)
                    for mark in forged:
                        with self.subTest(command["action"], mark=mark):
                            self.assertEqual(held(dict(command, requirements=[{**plain, **mark}]), check, rows), honest)

    def test_the_rows_of_a_start_are_read_as_they_were(self):
        rows = D.requirements_for(None, [], TEXT)
        self.assertEqual([(r["metric"], r["expected"], r["source_id"]) for r in rows], [
            ("stated_plot_m", 504.0, "brief:text"), ("level_count", 2, "brief:text"), ("stated_room_count", 6, "brief:text"),
            ("stated_space_present", 1, "brief:text"), ("stated_space_present", 1, "brief:text"), ("stated_space_absent", 0, "brief:text")])
        self.assertEqual([r for r in rows if "read_by" in r], [])
        self.assertFalse(BC.read_by_ai(rows))


# ── what reads the version later ─────────────────────────────────────────────
class Saved(unittest.TestCase):
    """The villa of the fixture, saved by the design's own import. The switch is closed again here: what was started
    from a list stays what it is."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = Store(db)

    def ws(self):
        return S.workspace(self.store, PROJECT, ACTOR)

    def saved(self, command, building=VILLA):
        """(the version, its job) of a design that came back with ``building``."""
        job = {"id": JOB, "project_id": PROJECT, "created_by": ACTOR, "state": "SUCCEEDED", "expected_head": None, "resume_command": command,
               "checkpoint": {"kind": "designer", "session_id": "sesn_0000000001"}, "created_at": "2026-12-30T10:00:00+00:00"}
        job["revision_id"] = DW.admit(self.store, PROJECT, ACTOR, job, D.normalise_building(copy.deepcopy(building)))
        self.store.jobs.rows[JOB] = job
        return job["revision_id"], job

    def stops(self, rid):
        """{the row: is it asked, or does it hold} of what stands between the version and its approval."""
        return {i.get("requirement_id"): "asked" if i.get("ask") else "holds" for i in self.ws().review(rid)["issues"]}

    def approve(self, rid, given=()):
        return execute_persisted_plan_command(self.store, PROJECT, {
            "action": "approve", "expected_head": rid, "confirmed": True, "acknowledge_concept_only": True, "acknowledge_unmet": list(given)},
            actor_id=ACTOR, verifier=S.existing_geometry_verifier)

    def code(self, run, *args, **kwargs):
        found = refusal(run, *args, **kwargs)
        return found and found[0]


class Later(Saved):
    """Its review, its page, its approval, its edits and its second import."""

    def test_the_corrected_number_is_the_one_that_is_reviewed(self):
        rid, job = self.saved(start({BEDS: {"value": 4}, POOL: {"drop": True}, LIFT: {"state": "ruled_out"}}))
        self.assertEqual(self.stops(rid), {}, "four bedrooms, no pool and no lift are what he settled and what is drawn")
        shown = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual((shown["differences"], shown["authority"]["can_approve_concept"]), ([], True))
        self.assertEqual({r["id"]: r["expected"] for r in shown["requirements"]}["read-" + BEDS], 4)
        self.assertNotIn("6 غرف نوم", json.dumps(shown["review_findings"], ensure_ascii=False))
        self.assertTrue(self.approve(rid)["approval"])

    def test_his_line_holds_and_a_line_left_standing_is_asked_once(self):
        rid, _ = self.saved(start({BEDS: {"value": 5}}))
        self.assertEqual(self.stops(rid), {"read-" + BEDS: "holds", "read-" + POOL: "asked", "read-" + LIFT: "asked"})
        lines = {l["requirement_id"]: l["key"] for l in S.view(self.store, PROJECT, ACTOR)["differences"]}
        self.assertEqual(self.code(self.approve, rid, lines.values()), "PLAN_NOT_READY")
        # The way out: he takes what the design has, and the two he never pressed are accepted by their ticks.
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rid,
                                                                  "requirement_id": "read-" + BEDS, "confirmed": True})["head"]
        self.assertEqual(self.stops(head), {"read-" + POOL: "asked", "read-" + LIFT: "asked"})
        self.assertTrue(BC.read_by_ai(json.loads(self.ws().get(head).requirements_json)))
        self.assertEqual(self.code(self.approve, head), "UNMET_ACKNOWLEDGEMENT_REQUIRED")
        lines = [l["key"] for l in S.view(self.store, PROJECT, ACTOR)["differences"]]
        self.assertTrue(self.approve(head, lines)["approval"])

    def test_a_written_edit_takes_the_place_of_the_line_and_no_other(self):
        from acs_plan_bridge import admit_bound_chat_edit_candidate
        rid, _ = self.saved(start({BEDS: {"value": 5}, POOL: {"drop": True}, LIFT: {"drop": True}}))
        ws = self.ws()
        model = copy.deepcopy(ws.get(rid).model)
        next(iter(model["floors"].values()))["rooms"][0]["name"] += " الجديد"
        after = admit_bound_chat_edit_candidate(ws, [{"text": "اجعل عدد غرف النوم 4"}], expected_head=rid, candidate=says(model, (1, 4, "غرف النوم 4")))
        rows = json.loads(after.requirements_json)
        beds = [r for r in rows if r.get("family") == "bedroom"]
        self.assertEqual([(r["expected"], r["source_id"]) for r in beds], [(4, "chat:edit")])
        self.assertTrue(BC.read_by_ai(rows))
        self.assertEqual([i for i in ws.review(after.id)["issues"]], [], "neither his first words nor the line he changed come back")

    def test_what_was_not_done_and_a_second_import_follow_the_list(self):
        rid, job = self.saved(start({BEDS: {"value": 5}, POOL: {"drop": True}}))
        self.assertNotIn("6", json.dumps(DW.not_done_items(job), ensure_ascii=False))
        rows = D.requirements_for(D.normalise_building(copy.deepcopy(VILLA)), job["resume_command"]["requirements"], job["resume_command"]["brief"])
        self.assertEqual(rows, job["resume_command"]["requirements"], "imported again, or recovered after a deploy: the same rows")
        self.assertEqual([r for r in json.loads(self.ws().get(rid).requirements_json)], rows)

    def test_the_judge_is_told_which_words_are_the_last(self):
        command = start({BEDS: {"value": 4}})
        told = lambda brief: json.dumps(JUDGE.request(VILLA, brief, command["requirements"]), ensure_ascii=False)
        self.assertIn("تصحيح مني", told(command["brief"]).replace(command["brief"], ""))
        self.assertNotIn("تصحيح مني", told(TEXT))


class Differences(Saved):
    def shown(self, command, building=VILLA):
        """[(what was understood, what is drawn, is it asked or does it hold)] of his page."""
        rid, _ = self.saved(command, building)
        stops = self.stops(rid)
        return [(l["understood"], l["drawn"], stops[l["requirement_id"]]) for l in S.view(self.store, PROJECT, ACTOR)["differences"]]

    def notes(self, rid, rows=("read-4",)):
        return [n["message"] for n in self.ws().review(rid)["advisories"] if n.get("requirement_id") in rows]


class Refused(Differences):
    """What he does not want is measured like what he wants: a refused room that is drawn is shown to him, and stops what he
    pressed. Before, it was a note («لا يقيس ACS هذا البند») and the plan was approved without a word about it."""

    def test_every_refused_room_that_is_drawn_is_a_difference(self):
        """One by one, each kind of room the villa has."""
        drawn = {"dining": "بدون غرفة طعام", "majlis": "بدون مجلس", "kitchen": "بدون مطبخ", "living": "بدون صالة", "bathroom": "بدون حمامات"}
        for role, words in drawn.items():
            with self.subTest(role=role):
                self.setUp()
                one, = self.shown(start(stored=read(words, {"quote": words, "kind": "rooms", "role": role, "state": "ruled_out"})))
                self.assertEqual(one[2], "asked")
                self.assertTrue(one[0].startswith("بلا "), one)

    def test_a_kind_acs_can_find_is_never_only_told(self):
        """The ones the villa lacks too: a maid's room, a driver's room, a laundry, a gym, an outdoor kitchen…"""
        for role, spec in FACTS.ROLES.items():
            words = "بدون " + spec["ar"]
            fact = {"quote": words, "kind": "rooms" if spec["room"] else "element", "role": role, "state": "ruled_out"}
            found = row(start(stored=read(words, fact, house=2)), 3)
            if found is None:
                self.assertEqual(role, "guest_room")       # «غرفة ضيوف» of a home is asked about by itself
                continue
            key = spec["as"].get("family") or spec["as"].get("key")
            measured = key in BC._ABSENT_KIND or key in {*BC.FAMILIES, *BC._WC_FAMILIES} and not {"master", "wc"} & set(spec["as"])
            self.assertEqual("told" not in found, measured, role)
            self.assertEqual(found["expected"], 0 if measured else 1, role)

    def test_a_room_refused_in_one_storey_is_looked_for_there_alone(self):
        words = "بدون مجلس في الدور %s"
        for name, n, stands in (("الأول", 1, []), ("الأرضي", 0, [("بلا مجلس في الدور الأرضي", "asked")])):
            with self.subTest(storey=n):
                self.setUp()
                place = "في الدور " + name
                found = self.shown(start(stored=read(words % name, {"quote": words % name, "kind": "rooms", "role": "majlis", "state": "ruled_out",
                                                                    **storey(n, place)})))
                self.assertEqual([(x[0], x[2]) for x in found], stands)
        words = "بدون حمام في الدور الأول"
        self.setUp()
        (said, _, how), = self.shown(start(stored=read(words, {"quote": words, "kind": "rooms", "role": "bathroom", "state": "ruled_out",
                                                                **storey(1, "في الدور الأول")})))
        self.assertEqual((said, how), ("بلا حمامات في الدور الأول", "asked"))

    def test_what_he_pressed_away_holds(self):
        """«لا أريده» on the dining room: the plan has one, so it is not approved as it is."""
        command = start({"4": {"state": "ruled_out"}}, stored=read("وغرفة طعام", {"quote": "وغرفة طعام", "kind": "rooms", "role": "dining"}))
        self.assertEqual(command["brief"].split("\n")[-1], "تصحيح مني: بلا غرفة طعام")
        rid, _ = self.saved(command)
        self.assertEqual(self.stops(rid), {"read-4": "holds"})
        self.assertEqual(self.code(self.approve, rid), "PLAN_NOT_READY")
        message, = [i["message"] for i in self.ws().review(rid)["issues"]]
        self.assertTrue(message.startswith("طلبتَ «بلا غرفة طعام»، وفي التصميم "), message)


def says(model, *told):
    """``model`` as the edit's reply hands it back, with what it says he asks for his lines: (line, number, his words)."""
    lines = [{"line": line, "quote": quote, **(dict([ask]) if isinstance(ask, tuple) else {"to": ask})} for line, ask, quote in told]
    model.setdefault("meta", {})["chat_outcome"] = {"kind": "done", "lines": lines}
    return model


class AtLeast(Differences):
    """A line no measure of today holds in full («3 غرف نوم في كل شقة»، «5 أدوار للمكاتب») is not left as a note when the plan
    lacks what is sure of it: today's start, which reads the same words by its patterns, shows that difference."""
    # Three storeys of one flat each: three bedrooms and a kitchen in the first, four in the second, two in the third.
    FLATS = json.loads((FIXTURES / "floor_program/owner_v1_live.json").read_text(encoding="utf-8"))
    FLATS = FLATS.get("model", FLATS)
    STORE = json.loads((FIXTURES / "launch_r1/warehouse_docks.json").read_text(encoding="utf-8"))
    STORE = STORE.get("model", STORE)

    def of(self, building, words, *facts):
        self.setUp()
        text = "مبنى على أرض 18 في 28 متر\n" + words
        return self.shown(start(stored=kept(text, dict(REPLY, building_type=None, type_quote="", facts=list(facts)))), building)

    def drawn(self, *args):
        return [(drawn, how) for _, drawn, how in self.of(*args)]

    def test_a_number_in_every_flat_is_counted_in_each(self):
        flat = {"scope": {"quote": "في كل شقة", "is": "flat"}}
        beds = lambda n: ("%d غرف نوم في كل شقة" % n, {"quote": "%d غرف نوم" % n, "kind": "rooms", "role": "bedroom", "value": n, **flat})
        self.assertEqual(self.drawn(self.FLATS, *beds(3)), [("2 في شقة واحدة، 4 في شقة واحدة", "asked")])
        self.assertEqual(self.drawn(self.FLATS, "مطبخ في كل شقة", {"quote": "مطبخ", "kind": "rooms", "role": "kitchen", **flat}), [])
        # A plan that marks no flat holds that many in the whole building at the least, or it is asked.
        self.assertEqual(self.drawn(self.STORE, *beds(3)), [("لا يوجد", "asked")])

    def test_a_number_that_each_one_has_is_no_total(self):
        baths = {"quote": "حمامين", "kind": "rooms", "role": "bathroom", "value": 2}
        self.assertEqual(self.drawn(self.FLATS, "كل قسم فيه حمامين", baths), [], "more of them in all is what he asked for")
        self.assertEqual(len(self.drawn(self.FLATS, "فيها حمامين", baths)), 1, "two in all is two")
        none = copy.deepcopy(self.FLATS)
        for floor in none["floors"].values():
            floor["rooms"] = [r for r in floor["rooms"] if not BC.in_family(r, "bathroom")]
        self.assertEqual(self.drawn(none, "كل قسم فيه حمامين", baths), [("لا يوجد", "asked")])

    def test_the_rooms_above_are_counted_together(self):
        """«وفوق 5 غرف نوم» in three storeys: in all of them together where he said so; where he did not answer, that many at the least."""
        text, facts = "3 أدوار، وفوق 5 غرف نوم", ({"quote": "3 أدوار", "kind": "storeys", "total": 3},
                                                {"quote": "5 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 5, "scope": {"quote": "وفوق", "is": "upper"}})
        def told(answers, *beds):
            self.setUp()
            plan = copy.deepcopy(self.FLATS)
            for floor, n in zip(plan["floors"].values(), beds):
                mine = [r for r in floor["rooms"] if r.get("unit_id") and r["role"] not in ("kitchen", "corridor", "bathroom")]
                for i, room in enumerate(mine):
                    room.update(role="bedroom" if i < n else "store", name="غرفة نوم" if i < n else "مخزن")
            rows = start(stored=kept(text, dict(REPLY, building_type=None, type_quote="", facts=list(facts))), answers=answers)
            rid, _ = self.saved(rows, plan)
            return [(re.search("وفي التصميم (.*?)\\.", i["message"]).group(1), bool(i.get("ask"))) for i in self.ws().review(rid)["issues"] if i.get("requirement_id") == "read-2"]
        for answers, beds, said in (({"2": "above"}, (1, 3, 2), []), ({"2": "above"}, (1, 2, 2), [("4 في الأدوار فوق الأرضي", False)]), ({"2": "above"}, (1, 3, 3), [("6 في الأدوار فوق الأرضي", False)]),
                                    ({"2": "upper"}, (1, 3, 2), [("3 في الدور الأول، 2 في الدور الثاني", False)]), ({}, (1, 3, 2), []), ({}, (0, 1, 2), [("3", True)])):
            with self.subTest(answers=answers, bedrooms=beds):
                self.assertEqual(told(answers, *beds), said)

    def ways(self, words, fact, changed, edit, edited, *told):
        """(what stands in the way of a line he changed on the list, what does after he takes the design's value, and after
        his written edit, whose new plan is ``edited``)."""
        from acs_plan_bridge import admit_bound_chat_edit_candidate
        text = "مبنى على أرض 18 في 28 متر\n" + words
        stored = kept(text, dict(REPLY, building_type=None, type_quote="", facts=[fact]))
        self.setUp()
        rid, _ = self.saved(start({"1": changed} if changed else {}, stored=stored), self.FLATS)
        before = self.stops(rid).get("read-1")
        item, = [f for f in S.view(self.store, PROJECT, ACTOR)["review_findings"] if f.get("requirement_id") == "read-1"]
        self.assertTrue(item["accept_design_value"], "the page shows its button")
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rid,
                                                                  "requirement_id": "read-1", "confirmed": True})["head"]
        taken = self.stops(head).get("read-1")
        self.assertRegex(self.ws().get(head).brief, "قرار المالك في المراجعة \\(بدل («|30)")
        self.setUp()
        rid, _ = self.saved(start({"1": changed} if changed else {}, stored=stored), self.FLATS)
        model = copy.deepcopy(self.ws().get(rid).model)
        edited(model)
        ws = self.ws()
        after = admit_bound_chat_edit_candidate(ws, [{"text": edit}], expected_head=rid, candidate=says(model, *told))
        row, = [r for r in json.loads(after.requirements_json) if r["id"] == "read-1"]
        return before, taken, [i.get("message") for i in ws.review(after.id)["issues"] if i.get("requirement_id") == "read-1"], row

    @staticmethod
    def beds(n):
        """Each flat of the plan brought to ``n`` bedrooms, by the names and roles of its rooms."""
        def change(model):
            for floor in model["floors"].values():
                rooms = [r for r in floor["rooms"] if r.get("unit_id") or BC.in_family(r, "bedroom")]
                for room in [r for r in rooms if BC.in_family(r, "bedroom")][n:]:
                    room.update(role="store", name="مخزن")
                missing = n - len([r for r in rooms if BC.in_family(r, "bedroom")])
                spare = [r for r in rooms if r.get("unit_id") and not BC.in_family(r, "bedroom") and r["role"] not in ("kitchen", "majlis", "living", "corridor")]
                for room in sorted(spare, key=lambda r: not BC.in_family(r, "store"))[:max(0, missing)]:
                    room.update(role="bedroom", name="غرفة نوم")
        return change

    def test_a_number_of_each_flat_he_corrected_has_its_ways_out(self):
        """He sets it to five on the list and the design has other numbers: it holds, until he takes the design's or writes another."""
        words, fact = "3 غرف نوم في كل شقة", {"quote": "3 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 3, "scope": {"quote": "في كل شقة", "is": "flat"}}
        before, taken, left, row = self.ways(words, fact, {"value": 5}, "خل كل شقة غرفتين نوم", self.beds(2), (1, 2, "غرفتين نوم"))
        self.assertEqual((before, taken, left), ("holds", None, []))
        self.assertEqual((row["label"], row["least"]["expected"], row["source_id"]), ("غرفتا نوم في كل شقة", 2, "chat:edit"))
        # The edit says a number the plan does not have, or its number is of another thing: the line stays as he set it.
        for edit, *told in (("خل كل شقة 3 غرف نوم", (1, 3, "3 غرف نوم")), ("كبّر غرف النوم في كل شقة إلى 2 في 4",), ("كبّر غرفة النوم 2",), ("خل الحمامات 2 في كل شقة",)):
            with self.subTest(edit=edit):
                _, _, left, row = self.ways(words, fact, {"value": 5}, edit, self.beds(2), *told)
                self.assertEqual((len(left), row["least"]["expected"], row["source_id"]), (1, 5, "brief:form"))

    def test_stalls_he_corrected_have_the_same_ways_out(self):
        fact = {"quote": "موقفين", "kind": "parking", "value": 2}
        def drop(model):
            model.setdefault("site", {})["features"] = []
        before, taken, left, row = self.ways("موقفين", fact, {"value": 30}, "لون الجدران أبيض", drop)
        self.assertEqual((before, taken, len(left), row["expected"]), ("holds", None, 1, 30))

    def after_he_took(self, words, fact, changed, edit, edited, *told):
        """(what the review says of a line he settled by the design's value, and the line) after his written edit."""
        from acs_plan_bridge import admit_bound_chat_edit_candidate
        text = "مبنى على أرض 18 في 28 متر\n" + words
        stored = kept(text, dict(REPLY, building_type=None, type_quote="", facts=[fact]))
        self.setUp()
        rid, _ = self.saved(start({"1": changed}, stored=stored), self.FLATS)
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rid, "requirement_id": "read-1", "confirmed": True})["head"]
        ws = self.ws()
        self.note = ws.get(head).note
        model = copy.deepcopy(ws.get(head).model)
        edited(model)
        after = admit_bound_chat_edit_candidate(ws, [{"text": edit}], expected_head=head, candidate=says(model, *told))
        row, = [r for r in json.loads(after.requirements_json) if r["id"] == "read-1"]
        return [i.get("message") for i in ws.review(after.id)["issues"] if i.get("requirement_id") == "read-1"], row

    def test_what_he_took_is_still_compared(self):
        """Taking the design's three is three from then on: an edit that loses one is told, and his newer word counts again."""
        words, fact = "4 غرف نوم في كل شقة", {"quote": "4 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 4, "scope": {"quote": "في كل شقة", "is": "flat"}}
        said = lambda *of: self.after_he_took(words, fact, {"value": 5}, *of)
        repaint = lambda model: next(iter(model["floors"].values()))["rooms"][0].update(finish="أبيض")
        left, row = said("لون الجدران أبيض", repaint)
        self.assertEqual((left, row["source_id"]), ([], "review:owner"))
        self.assertEqual(self.note.count("كما في التصميم") + self.note.count("ما في التصميم"), 1, self.note)
        left, row = said("وسّع المطبخ", self.beds(1))
        self.assertEqual(len(left), 1)
        self.assertRegex(left[0], "^طلبتَ «5 غرف نوم في كل شقة» وقبلتَ في المراجعة «[^»]+»، وفي التصميم الآن 1 في ")
        left, row = said("خل كل شقة 5 غرف نوم", repaint, (1, 5, "5 غرف نوم"))
        self.assertEqual((len(left), row["label"], row["least"]["expected"]), (1, "5 غرف نوم في كل شقة", 5))
        left, row = said("خل كل شقة غرفتين نوم", self.beds(2), (1, 2, "غرفتين نوم"))
        self.assertEqual((left, row["label"], row["least"]["expected"]), ([], "غرفتا نوم في كل شقة", 2))
        left, row = said("ليش غرف النوم 3؟", repaint, (1, "same", "غرف النوم 3"))
        self.assertEqual((left, row["least"]["expected"]), ([], 5))
        for edit, n, *told in (("خل المواقف 4", 4, (1, 4, "المواقف 4")), ("أضف موقفين", 2, (1, ("by", 2), "موقفين")), ("أبعد المواقف عن الباب 3 متر", 0)):
            with self.subTest(edit=edit):
                drop = lambda model: model.setdefault("site", {}).update(features=[])
                left, row = self.after_he_took("موقفين", {"quote": "موقفين", "kind": "parking", "value": 2}, {"value": 30}, edit, drop, *told)
                self.assertEqual((row["expected"], len(left)), (n, int(n > 0)))

    def test_the_edits_own_answer_says_what_he_settled_on(self):
        """A change of mind, whatever its words: the AI that makes the edit says the number, and the code finds it in his sentence."""
        flat = "خل كل شقة 3 غرف نوم"
        for edit, ask, quote, now, kept_at in (
                (flat + "، لا خلوها 5 يا بشمهندس", 5, "لا خلوها 5", 5, 5), (flat + "، هونت خلوها خمس يا شباب", 5, "خلوها خمس", 3, 5), (flat + " والوالد يبيها 5", 5, "والوالد يبيها 5", 5, 5),
                (flat + "، لا خلاص خلوها زي ما هي", "same", "خلوها زي ما هي", 4, 4), (flat + " وعيالي 5", 3, "3 غرف نوم", 3, 3), (flat + " وارفعوا السور إلى 3", 3, "3 غرف نوم", 3, 3),
                ("خل كل شقة غرفة نوم وحدة", 1, "غرفة نوم وحدة", 1, 1), ("احذف غرفة نوم من كل شقة", ("by", -1), "احذف غرفة نوم", 3, 3), ("زيدوها وحدة", ("by", 1), "زيدوها وحدة", 5, 5)):
            with self.subTest(edit):
                self.assertEqual(self.followed(edit, 4, now, (1, ask, quote)), kept_at)
                self.assertEqual(BC.edit_notes(self.after.brief), [])
        # One flat of them alone: his line stays, and the review compares it with what is drawn.
        self.assertEqual(self.followed("أضف غرفة نوم في الشقة الأولى", 4, 4, (1, "part", "غرفة نوم في الشقة الأولى")), 4)
        self.assertEqual(BC.edit_notes(self.after.brief), [])

    def test_an_answer_his_words_do_not_hold_turns_nothing(self):
        flat = "خل كل شقة 3 غرف نوم"
        for told in ([(1, 4, "3 غرف نوم"), (1, 3, "3 غرف نوم")], [(1, 5, "3 غرف نوم")], [(1, 3, "ثلاث غرف للعيال")], [(1, 3, "")], [(1, True, "3 غرف نوم")], [(1, 3.0, "3 غرف نوم")], [(1, "3", "3 غرف نوم")],
                     [(1, ("by", 5), "3 غرف نوم")], [(1, ("by", 0), "3 غرف نوم")], [(1, 0, "3 غرف نوم")], [(1, None, "3 غرف نوم")], [(7, 3, "3 غرف نوم")], []):
            with self.subTest(told=told):
                self.assertEqual(self.followed(flat, 4, 3, *told), 4)
                self.assertIn("لم يتضح العدد", BC.edit_notes(self.after.brief)[0])
        # It spoils nothing of an edit that says nothing of his number, and «بدون» alone makes it none.
        self.assertEqual(self.followed("وسّع المطبخ", 4, 4), 4)
        self.assertEqual(BC.edit_notes(self.after.brief), [])
        # Words the reply gives to one line leave no note at another of the same kind; the ones it passes over do.
        self.setUp()
        bed = lambda n, quote, at: {"quote": "%d غرف نوم" % n, "kind": "rooms", "role": "bedroom", "value": n, **storey(at, quote)}
        text = "مبنى على أرض 18 في 28 متر\nفي الدور الأرضي 3 غرف نوم وفي الدور الأول 4 غرف نوم"
        rid, _ = self.saved(start({}, stored=kept(text, dict(REPLY, building_type=None, type_quote="", facts=[bed(3, "في الدور الأرضي", 0), bed(4, "في الدور الأول", 1)]))), self.FLATS)
        revision = self.ws().get(rid)
        def notes(edit, *told):
            plan = copy.deepcopy(revision.model)
            lines = says(plan, *told)["meta"].pop("chat_outcome")["lines"]
            return BC.edit_notes(BC.follow_chat_request(revision.model, plan, revision.brief, json.loads(revision.requirements_json), edit, lines)[0])
        self.assertEqual(notes("خل الدور الأول خمس غرف نوم", (2, 5, "خل الدور الأول خمس غرف نوم")), [])
        self.assertIn("3 غرف نوم", notes("الأول خمس غرف نوم والأرضي 4 غرف نوم", (2, 5, "الأول خمس غرف نوم"))[0])
        asks = lambda edit, ask, quote: BC._he_asks([{"line": 1, "to": ask, "quote": quote}], 1, edit)
        self.assertEqual([asks("خل الشقق بدون مجالس", 0, "بدون مجالس"), asks("المجالس ما لها داعي", 0, "المجالس ما لها داعي"), asks("خل 3 مجالس", 0, "3 مجالس"), asks("نرغب أن تكون الغرف خمسًا", 5, "الغرف خمسًا")],
                         [("to", 0, False), ("to", 0, False), False, ("to", 5, True)])      # False: no number of his own words, the plan has to show it

    def test_the_edit_is_shown_his_lines(self):
        """Only a version whose description an AI read has lines; any other edit is asked as it always was."""
        import acs_understand as U
        from acs_plan_bridge import with_his_lines
        text = "مبنى على أرض 18 في 28 متر\nموقفين\n4 غرف نوم في كل شقة"
        facts = [{"quote": "4 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 4, "scope": {"quote": "في كل شقة", "is": "flat"}}, {"quote": "موقفين", "kind": "parking", "value": 2}]
        self.setUp()
        rid, _ = self.saved(start({}, stored=kept(text, dict(REPLY, building_type=None, type_quote="", facts=facts))), self.FLATS)
        revision = self.ws().get(rid)
        notes = with_his_lines([{"text": "لون"}, {"text": "خل المواقف 4"}], revision)
        self.assertEqual([n.get("his_lines") for n in notes], [None, ["4 غرف نوم في كل شقة", "موقفان للسيارات"]])
        prompt = U.edit_request(revision.model, notes)[3]
        self.assertIn("1. 4 غرف نوم في كل شقة\n2. موقفان للسيارات\n", prompt)
        self.assertEqual(prompt.replace(U._his_lines_rule(notes[-1]["his_lines"]), ""), U.edit_request(revision.model, [{"text": "لون"}, {"text": "خل المواقف 4"}])[3])
        rows = [dict(r, source_id="brief:text", read_by=None) for r in json.loads(revision.requirements_json)]
        self.assertEqual(BC.his_lines(rows, text), [])
        # The whole job: the worker is given the lines, its answer turns one, and nothing of the answer is saved with the plan.
        given = []
        def run(target, kwargs, **_):
            given.append(kwargs["notes"])
            plan = copy.deepcopy(kwargs["building"])
            plan["floors"][next(iter(plan["floors"]))]["rooms"][0]["name"] += " جديدة"
            return says(plan, (2, 4, "المواقف 4"))
        command = {"action": "chat_edit", "job_id": "44444444-4444-4444-8444-444444444444", "expected_head": rid, "notes": [{"text": "خل المواقف 4"}], "confirmed": True, "max_provider_calls": 1}
        with patch("acs_generation_job.default_runner", return_value=type("Runner", (), {"run": staticmethod(run)})):
            head = S.chat_and_save(self.store, PROJECT, ACTOR, command)
        after = self.ws().get(head)
        self.assertEqual(given[0][-1]["his_lines"], ["4 غرف نوم في كل شقة", "موقفان للسيارات"])
        self.assertEqual([(r["label"], r["expected"]) for r in json.loads(after.requirements_json) if r["metric"] == "stated_parking_count"], [("عدد المواقف", 4)])
        self.assertNotIn("chat_outcome", after.model["meta"])

    def test_he_is_told_why_his_line_did_not_turn(self):
        """Never in silence: a number in doubt, or one the new plan does not have, is a note in his review."""
        flat = "خل كل شقة 3 غرف نوم"
        for edit, was, now, kept_at, note, *told in (
                (flat + " والدور الأخير 4", 4, 3, 4, "لم يتضح العدد", (1, None, "3 غرف نوم والدور الأخير 4")), ("أضف غرفتين نوم لكل شقة", 4, 4, 4, "لم نجد ذلك في التصميم الجديد", (1, ("by", 2), "غرفتين نوم")),
                (flat, 4, 3, 3, None, (1, 3, "3 غرف نوم")), ("وسّع المطبخ", 4, 4, 4, None), (flat, 4, 3, 4, "لم يتضح العدد")):      # the last: the reply passes over what he said
            with self.subTest(edit, told=told):
                self.assertEqual(self.followed(edit, was, now, *told), kept_at)
                notes = BC.edit_notes(self.after.brief)
                self.assertEqual(len(notes), int(note is not None))
                if note:
                    self.assertIn(note, notes[0])
                    self.assertIn("«%s»" % edit, notes[0])
                    self.assertIn("«4 غرف نوم في كل شقة»", notes[0])

    def test_a_plain_order_is_his_newer_word_though_the_plan_did_not_do_it(self):
        flat, three = "خل كل شقة 3 غرف نوم", (1, 3, "كل شقة 3 غرف نوم")
        self.assertEqual(self.followed(flat, 4, 4, three), 3)
        self.assertRegex(" ".join(i["message"] for i in self.review), "طلبتَ «3 غرف نوم في كل شقة»، وفي التصميم 4")
        # What he pressed on the list holds until the plan does it.
        self.assertEqual(self.followed(flat, 4, 4, three, changes={"1": {"value": 5}}), 5)
        self.assertIn("لم نجد ذلك في التصميم الجديد", BC.edit_notes(self.after.brief)[0])
        self.assertEqual(self.followed(flat, 4, 3, three, changes={"1": {"value": 5}}), 3)
        self.assertEqual(BC.edit_notes(self.after.brief), [])

    def flats_of(self, *homes):
        """FLATS with that many flats in its storeys, one after the other."""
        plan = copy.deepcopy(self.FLATS)
        for (key, floor), n in zip(plan["floors"].items(), homes):
            for i, room in enumerate(r for r in floor["rooms"] if r.get("unit_id")):
                room["unit_id"] = "%s_%d" % (key, i % n + 1)
        return plan

    def test_a_number_of_flats_has_its_way_back_and_its_edit(self):
        from acs_plan_bridge import admit_bound_chat_edit_candidate
        text = "مبنى على أرض 18 في 28 متر\n3 شقق في كل دور"
        stored = kept(text, dict(REPLY, building_type=None, type_quote="", facts=[{"quote": "3 شقق", "kind": "flats", "value": 3, "scope": {"quote": "في كل دور", "is": "floor"}}]))
        edited = lambda ws, head, words, plan, *told: admit_bound_chat_edit_candidate(ws, [{"text": words}], expected_head=head, candidate=says(plan, *told))
        line = lambda version: next(r for r in json.loads(version.requirements_json) if r["id"] == "read-1")
        left = lambda ws, rid: [i["message"] for i in ws.review(rid)["issues"] if str(i.get("requirement_id", "")).startswith(("read-1", "chat"))]
        # He pressed four, and the storeys of the design have one, two and two: one press takes them, and they are compared from then on.
        self.setUp()
        rid, _ = self.saved(start({"1": {"value": 4}}, stored=stored), self.flats_of(1, 2, 2))
        self.assertEqual(len(left(self.ws(), rid)), 1)
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rid, "requirement_id": "read-1", "confirmed": True})["head"]
        ws = self.ws()
        self.assertEqual(left(ws, head), [])
        after = edited(ws, head, "وسّع المطبخ", self.flats_of(1, 1, 2))
        self.assertRegex(left(ws, after.id)[0], "^طلبتَ «4 شقق في كل دور» وقبلتَ في المراجعة «[^»]+»، وفي التصميم الآن 1 في الدور الأرضي، 1 في الدور الأول، 2 في ")
        # His written edit gives the line, its words and its number together, once.
        for words, was, now, told, answer in (("خل كل دور شقتين", 3, 2, "شقتان في كل دور", 2), ("خل كل دور شقة وحدة", 3, 1, "شقة واحدة في كل دور", 1), ("أضف شقة في كل دور", 3, 4, "4 شقق في كل دور", ("by", 1))):
            with self.subTest(words):
                self.setUp()
                rid, _ = self.saved(start({}, stored=stored), self.flats_of(was, was, was))
                ws = self.ws()
                after = edited(ws, rid, words, self.flats_of(now, now, now), (1, answer, words))
                self.assertEqual((left(ws, after.id), line(after)["label"], line(after)["expected"], line(after)["least"]["expected"]), ([], told, now, now))
                self.assertEqual(after.brief.count("طلبك في التعديل بالكتابة"), 1)

    def test_a_size_beside_the_number_is_kept(self):
        from acs_plan_bridge import admit_bound_chat_edit_candidate
        text, fact = "مبنى على أرض 18 في 28 متر\n4 غرف نوم في كل شقة", {"quote": "4 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 4, "scope": {"quote": "في كل شقة", "is": "flat"}}
        rid, _ = self.saved(start({}, stored=kept(text, dict(REPLY, building_type=None, type_quote="", facts=[fact]))), self.FLATS)
        ws = self.ws()
        model = copy.deepcopy(ws.get(rid).model)
        self.beds(3)(model)
        after = admit_bound_chat_edit_candidate(ws, [{"text": "خل كل شقة 3 غرف نوم، وخل غرف النوم 6×5 متر"}], expected_head=rid, candidate=says(model, (1, 3, "3 غرف نوم")))
        rows = json.loads(after.requirements_json)
        self.assertEqual([r["label"] for r in rows if r["id"] == "read-1"], ["3 غرف نوم في كل شقة"])
        self.assertEqual([r["sides"] for r in rows if r.get("metric") == "stated_room_size_m"], [[6, 5]])

    IN_FLAT, BEDS, BATHS = ({"scope": {"quote": "في كل شقة", "is": "flat"}}, {"quote": "4 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 4, "scope": {"quote": "في كل شقة", "is": "flat"}},
                            {"quote": "حمامين", "kind": "rooms", "role": "bathroom", "value": 2, "scope": {"quote": "في كل شقة", "is": "flat"}})
    TWO = "4 غرف نوم في كل شقة\nحمامين في كل شقة"

    def listed(self, words, *facts, **more):
        """A saved version of a description an AI read: its id."""
        self.setUp()
        text = "مبنى على أرض 18 في 28 متر\n" + words
        rid, _ = self.saved(start(more.get("changes") or {}, stored=kept(text, dict(REPLY, building_type=None, type_quote="", facts=list(facts)))), more.get("building") or self.FLATS)
        return rid

    def lines(self, revision):
        return BC.his_lines(json.loads(revision.requirements_json), revision.brief)

    def edit(self, rid, text, *told, change=None, said=None):
        """(his lines, the notes) after a written edit whose reply says ``told`` of them, or whose meta.chat_outcome is ``said``."""
        from acs_plan_bridge import admit_bound_chat_edit_candidate, with_his_lines
        ws = self.ws()
        model = copy.deepcopy(ws.get(rid).model)
        if change != "none":
            next(iter(model["floors"].values()))["rooms"][0].update(finish="أبيض")
            (change or (lambda model: None))(model)
        model = says(model, *told)
        if said is not None:
            model["meta"]["chat_outcome"] = said
        model = BC.with_answers_named(model, with_his_lines([{"text": text}], ws.get(rid)))
        self.after = admit_bound_chat_edit_candidate(ws, [{"text": text}], expected_head=rid, candidate=model)
        self.review = ws.review(self.after.id)["issues"]
        return self.lines(self.after), BC.edit_notes(self.after.brief)

    def test_a_line_of_the_design_s_number_keeps_its_name(self):
        """What he took is shown to the edit with its thing named, or the edit cannot tell which line it is."""
        rid = self.listed(self.TWO, dict(self.BEDS, value=4), self.BATHS, changes={"1": {"value": 5}})
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rid, "requirement_id": "read-1", "confirmed": True})["head"]
        self.assertEqual(self.lines(self.ws().get(head)), ["5 غرف نوم في كل شقة (ثم قُبل ما في التصميم: 2 في شقة واحدة، 3 في شقة واحدة، 4 في شقة واحدة)", "حمامان في كل شقة"])
        self.assertEqual(self.edit(head, "خل كل شقة غرفتين نوم", (1, 2, "غرفتين نوم"), change=self.beds(2)), (["غرفتا نوم في كل شقة", "حمامان في كل شقة"], []))

    def test_an_edit_after_a_note_still_finds_every_line(self):
        """2 January 2027: the next edit takes the note out of the brief, and every line written after it pointed at other
        letters, so each later edit was asked for, paid for and lost (INVALID_PROVENANCE)."""
        from acs_plan_projection import _requirements
        def stands(revision):
            rows, _ = _requirements(revision)              # what every saved version is held to
            self.assertTrue([r for r in rows if r.get("source_span")])
        painted = lambda colour: lambda model: next(iter(model["floors"].values()))["rooms"][0].update(finish=colour)
        decided = lambda head: S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": head, "requirement_id": "read-1", "confirmed": True})["head"]
        for first, decides in (("أضف غرفة نوم لكل شقة", True), ("أضف غرفة نوم لكل شقة وخل المجلس دائري", False), ("أضف غرفة نوم لكل شقة وخل المجلس دائري", True)):
            with self.subTest(first=first, decides=decides):
                rid = self.listed("4 غرف نوم في كل شقة\nمطبخين في كل شقة", self.BEDS, {"quote": "مطبخين", "kind": "rooms", "role": "kitchen", "value": 2, **self.IN_FLAT})
                _, notes = self.edit(rid, first, (1, ("by", 1), "أضف غرفة نوم"))
                self.assertIn("ولم نجد ذلك في التصميم الجديد", notes[0])
                stands(self.after)
                self.store.save_revision(PROJECT, actor_id=ACTOR, revision=self.after, expected_head=rid)
                head = decided(self.after.id) if decides else self.after.id
                was = self.lines(self.ws().get(head))
                self.assertEqual(self.edit(head, "غير لون المطبخ", change=painted("أزرق")), (was, []))
                stands(self.after)
                # The plan's own number is enough for him: the same plan, and his line follows.
                self.assertEqual(self.edit(head, "مطبخ واحد يكفي", (2, 1, "مطبخ واحد يكفي"), change="none"), ([was[0], "مطبخ واحد في كل شقة"], []))
                stands(self.after)

    def test_a_line_that_only_moved_is_no_new_line(self):
        """«4 غرف نوم تكفي» on a plan that has 4: his line follows, whatever a line after the note of an earlier edit lacks."""
        for note in ("", "\n" + BC.CHAT_UNCLEAR + "طلبتَ في تعديلك «أضف غرفة نوم»، ولم نجد ذلك في التصميم الجديد."):
            with self.subTest(note=bool(note)):
                brief = "فيلا فيها 6 غرف نوم" + note + "\nقرار المالك في المراجعة (بدل 1): المجالس: 3"
                def row(i, said, family, n, **more):
                    at = brief.index(said)
                    return {"id": i, "metric": "stated_room_count", "family": family, "expected": n, "shown": str(n), "label": said, "source": "requested", "source_id": BC.READ_MARK,
                            "read_by": BC.READ_MARK, "confirmed": True, "evidence": said, "source_span": {"start": at, "end": at + len(said)}, **more}
                rows = [row("read-1", "6 غرف نوم", "bedroom", 6), row("read-2", "المجالس: 3", "majlis", 3, source_id="review:owner")]
                lines = BC.his_lines(rows, brief)
                after = BC.settles_as_drawn(VILLA, brief, rows, "4 غرف نوم تكفي", [{"line": 1, "to": 4, "quote": "4 غرف نوم تكفي", "of": lines[0]}])
                self.assertIsNotNone(after)
                self.assertEqual(BC.his_lines(after[1], after[0]), ["4 غرف نوم", lines[1]])

    def test_what_he_refused_once_more_is_a_new_line(self):
        """«بدون مجلس», then «أبي 4 مجالس», then «بدون مجلس» on a plan that comes back unchanged: saved where none is drawn,
        and no done edit where one is (the independent look of 2 January 2027)."""
        from acs_plan_bridge import ChatEditUnchanged
        painted = lambda model: next(iter(model["floors"].values()))["rooms"][0].update(finish="أزرق")
        for drawn in (False, True):
            with self.subTest(drawn=drawn):
                villa = copy.deepcopy(VILLA)
                for floor in villa["floors"].values():
                    floor["rooms"] = [r for r in floor["rooms"] if drawn or not BC.in_family(r, "majlis")]
                n = 6 if drawn else 4
                head = self.listed("%d غرف نوم\n3 مجالس" % n, {"quote": "%d غرف نوم" % n, "kind": "rooms", "role": "bedroom", "value": n},
                                   {"quote": "3 مجالس", "kind": "rooms", "role": "majlis", "value": 3}, building=villa)
                for text, change in (("بدون مجلس", None), ("أبي 4 مجالس", painted)):
                    self.edit(head, text, (1, "same", "%d غرف نوم" % n), change=change)
                    self.store.save_revision(PROJECT, actor_id=ACTOR, revision=self.after, expected_head=head)
                    head = self.after.id
                last = lambda: self.edit(head, "بدون مجلس، و4 غرف نوم تكفي", (1, 4, "4 غرف نوم تكفي"), change="none")
                if drawn:
                    self.assertRaises(ChatEditUnchanged, last)
                else:
                    last()
                    self.assertEqual(self.lines(self.after), ["4 غرف نوم"])
                    note = next(a for a in self.after.model["meta"]["assumptions"] if a.startswith("غيّر تعديلك بالكتابة طلبك: "))
                    self.assertIn("بدون المجلس", note)
                    self.assertNotIn("لا يُرسم", note)

    def test_a_change_of_his_request_is_said_as_he_would(self):
        from acs_plan_bridge import _followed_words
        self.assertEqual([_followed_words(*change) for change in (
            ("المسبح", "موجود", BC.ABSENT_ASKED), ("المسبح", BC.ABSENT_ASKED, "موجود"),
            ("غرفة طعام", BC.ABSENT_ASKED, "موجود — 4 × 5 م (افتراض — عدّله)"), ("العدد", "«6 غرف نوم»", "«4 غرف نوم»"))],
            ["بدون المسبح", "مع المسبح", "مع غرفة طعام — 4 × 5 م (افتراض — عدّله)", "العدد من «6 غرف نوم» إلى «4 غرف نوم»"])

    def test_a_line_read_from_a_note_keeps_no_place(self):
        note = "\n" + BC.CHAT_UNCLEAR + "طلبتَ في تعديلك «بدون مسبح»، ولم يتضح."
        brief = "فيلا فيها مجلس" + note + "\nطلبك في التعديل بالكتابة: المجلس دائري" + note + "\nمصعد"
        row = lambda said, at=0: {"id": said, "evidence": said, "source_span": {"start": brief.index(said, at), "end": brief.index(said, at) + len(said)}}
        rows, kept_brief = BC._without_notes([row("مجلس"), row("مسبح"), row("المجلس دائري"), row("مصعد"), {"id": "typed"}, "x"], brief)
        self.assertEqual(kept_brief, "فيلا فيها مجلس\nطلبك في التعديل بالكتابة: المجلس دائري\nمصعد")
        self.assertEqual([kept_brief[r["source_span"]["start"]:r["source_span"]["end"]] for r in rows if isinstance(r, dict) and "source_span" in r], ["مجلس", "المجلس دائري", "مصعد"])
        self.assertEqual(rows[1], {"id": "مسبح", "evidence": "مسبح"})
        self.assertEqual(rows[4:], [{"id": "typed"}, "x"])

    def test_two_lines_told_alike_are_shown_with_his_words(self):
        beds = lambda n, quote: {"quote": quote, "kind": "rooms", "role": "bedroom", "value": n}
        rid = self.listed("الشقة الشمالية 3 غرف نوم، والشقة الجنوبية 4 غرف نوم", beds(3, "3 غرف نوم"), beds(4, "4 غرف نوم"))
        shown = self.lines(self.ws().get(rid))
        self.assertEqual(len(set(shown)), 2)
        for line, his in zip(shown, ("الشمالية", "الجنوبية")):
            self.assertIn(his, line)

    def test_a_kept_edit_turns_the_line_it_was_given_for(self):
        """Its save came late and the list has other lines now: the answer goes by its line, not by the number the line had."""
        other = self.listed("حمامين في كل شقة\n" + self.TWO.split("\n")[0], self.BATHS, self.BEDS)
        now = self.ws().get(other)
        self.assertEqual(self.lines(now), ["حمامان في كل شقة", "4 غرف نوم في كل شقة"])
        def turned(of, *told):
            plan = says(copy.deepcopy(now.model), *told)
            answers = BC.with_answers_named(plan, [{"text": "", "his_lines": of}])["meta"]["chat_outcome"]["lines"]
            answers = BC.answers_of(json.loads(json.dumps(answers)))      # as the job's checkpoint gives them back
            brief, rows, _ = BC.follow_chat_request(now.model, now.model, now.brief, json.loads(now.requirements_json), "خلها 3 في كل شقة", answers)
            return BC.his_lines(rows, brief), BC.edit_notes(brief)
        ask = (1, 3, "خلها 3 في كل شقة")
        self.assertEqual(turned(["4 غرف نوم في كل شقة", "حمامان في كل شقة"], ask), (["حمامان في كل شقة", "3 غرف نوم في كل شقة"], []))
        lines, notes = turned(["4 مكاتب", "حمامان في كل شقة"], ask)       # its line is on the list no more
        self.assertEqual((lines, len(notes)), (["حمامان في كل شقة", "4 غرف نوم في كل شقة"], 1))

    def test_an_answer_for_another_line_turns_nothing(self):
        rid = self.listed(self.TWO, self.BEDS, self.BATHS)
        flat = "خل كل شقة 3 غرف نوم"
        for edit, *told in ((flat, (2, 3, "كل شقة 3 غرف نوم")), (flat + " و4 حمامات", (1, 4, "3 غرف نوم و4 حمامات"), (2, 3, "3 غرف نوم و4 حمامات")), (flat + " وارفع السور إلى 5 متر", (1, 5, "3 غرف نوم"))):
            with self.subTest(edit, told=told):
                lines, notes = self.edit(rid, edit, *told, change=self.beds(3))
                self.assertEqual(lines, ["4 غرف نوم في كل شقة", "حمامان في كل شقة"])
                self.assertEqual(len(notes), 1, "said once, whatever the number of lines")
                self.assertIn("«4 غرف نوم في كل شقة»", notes[0])

    def test_a_number_to_add_is_no_total(self):
        rid = self.listed(self.TWO, self.BEDS, self.BATHS, building=self.brought(4))
        lines, notes = self.edit(rid, "أضف غرفة نوم لكل شقة", (1, 1, "أضف غرفة نوم لكل شقة"), change=self.beds(5))
        self.assertEqual((lines[0], len(notes)), ("4 غرف نوم في كل شقة", 1))
        self.assertEqual(self.edit(rid, "أضف غرفة نوم لكل شقة", (1, ("by", 1), "أضف غرفة نوم"), change=self.beds(5)), (["5 غرف نوم في كل شقة", "حمامان في كل شقة"], []))

    def brought(self, n):
        plan = copy.deepcopy(self.FLATS)
        self.beds(n)(plan)
        return plan

    def test_what_the_answer_settled_is_not_taken_for_a_refusal(self):
        """«احذف غرفة نوم من كل شقة» takes one away, not the bedrooms."""
        rid = self.listed(self.TWO, self.BEDS, self.BATHS, building=self.brought(4))
        for edit, ask, now, line in (("احذف غرفة نوم من كل شقة", ("by", -1), 3, "3 غرف نوم في كل شقة"), ("لا تحذف أي غرفة نوم", "same", 4, "4 غرف نوم في كل شقة")):
            with self.subTest(edit):
                lines, notes = self.edit(rid, edit, (1, ask, edit), change=self.beds(now))
                self.assertEqual((lines, notes), ([line, "حمامان في كل شقة"], []))
                self.assertEqual([i["message"] for i in self.review if i.get("requirement_id") == "read-1"], [])

    def test_no_note_where_he_gave_no_number(self):
        """A reply without the key, a size, the line ACS writes under his words: none of it is a number he gave."""
        rid = self.listed(self.TWO, self.BEDS, self.BATHS)
        for edit in ("كبّر غرفة النوم الرئيسية إلى 5 في 6", "وسّع الحمام 50 سم", "لوّن غرف النوم أبيض\nمعرّف متابعة التعديل: task:3f2b8c1e-7a4d-4e19-9c53-1b0d6a8e2f74"):
            for said in ({"kind": "done"}, {"kind": "done", "lines": []}):
                with self.subTest(edit, said=said):
                    self.assertEqual(self.edit(rid, edit, said=said), (["4 غرف نوم في كل شقة", "حمامان في كل شقة"], []))

    def test_his_words_in_other_letters_are_his(self):
        rid = self.listed(self.TWO, self.BEDS, self.BATHS)
        for edit, quote in (("خل كل شقة ٣ غرف نوم", "كل شقة 3 غرف نوم"), ("أبغى كل شقة 3 غرف نوم", "ابغى كل شقة 3 غرف نوم"), ("خل «كل شقة» 3 غرف نوم.", "كل شقة 3 غرف نوم"),
                            ("خل كل شقة\n3 غرف نوم", "خل كل شقة 3 غرف نوم"), ("خل الغرف في كل شقة أصغر شوي وعددها 3", "الغرف في كل شقة … عددها 3")):
            with self.subTest(edit):
                self.assertEqual(self.edit(rid, edit, (1, 3, quote), change=self.beds(3)), (["3 غرف نوم في كل شقة", "حمامان في كل شقة"], []))

    def test_a_word_that_only_begins_like_an_order_is_none(self):
        """«الغرف» begins as «الغِ» and «فكرت» as «فك»: a right answer is not refused for them."""
        rid = self.listed(self.TWO, self.BEDS, self.BATHS, building=self.brought(4))
        for edit, quote in (("خل الغرف 5 في كل شقة", "الغرف 5 في كل شقة"), ("فكرت فيها وخلوا الغرف 5 بكل شقة", "خلوا الغرف 5 بكل شقة"), ("كل الشقق ابيها 5 غرف", "كل الشقق ابيها 5 غرف"),
                            ("شلون لو كل شقة 5 غرف نوم؟ تمام سووها", "كل شقة 5 غرف نوم"), ("لا تزيد غرف النوم عن 5 بكل شقة", "لا تزيد غرف النوم عن 5"), ("شيلوا الباب الثاني ونبي 5 غرف نوم بكل شقة", "نبي 5 غرف نوم بكل شقة")):
            with self.subTest(edit):
                self.assertEqual(self.edit(rid, edit, (1, 5, quote), change=self.beds(5)), (["5 غرف نوم في كل شقة", "حمامان في كل شقة"], []))
        # As many as they are, said of their place or colour: nothing changes and nothing is told.
        self.assertEqual(self.edit(rid, "الحمامين في كل شقة خلوهم على الشارع"), (["4 غرف نوم في كل شقة", "حمامان في كل شقة"], []))

    def test_the_next_one_is_a_number_too(self):
        rid = self.listed(self.TWO, self.BEDS, self.BATHS)
        for ask in (3, ("by", 1)):
            with self.subTest(ask=ask):
                self.assertEqual(BC._he_asks([dict({"line": 2, "quote": "حمام ثالث في كل شقة"}, **(dict([ask]) if isinstance(ask, tuple) else {"to": ask}))], 2, "ابي حمام ثالث في كل شقة"), (*(ask if isinstance(ask, tuple) else ("to", 3)), True))
        asks = lambda edit, to: BC._he_asks([{"line": 1, "to": to, "quote": edit}], 1, edit)
        self.assertEqual([asks("شيلوا المجلس الثالث", 2), asks("كبروا مجلس الدور الثالث", 3), asks("نبي نلغي المجالس", 0), asks("بدي صالة وحدة، التنتين كتير", 1)], [("to", 2, False), False, ("to", 0, False), ("to", 1, True)])
        self.assertEqual(self.lines(self.ws().get(rid)), ["4 غرف نوم في كل شقة", "حمامان في كل شقة"])

    def test_a_turned_line_keeps_what_bounds_it(self):
        office = lambda n, quote: {"quote": quote, "kind": "rooms", "role": "office", "value": n}
        rid = self.listed("4 مكاتب للإدارة و6 مكاتب للموظفين", office(4, "4 مكاتب للإدارة"), office(6, "6 مكاتب للموظفين"))
        self.assertEqual(self.lines(self.ws().get(rid)), ["4 مكاتب للإدارة", "6 مكاتب للموظفين"])
        self.assertEqual(self.edit(rid, "خل مكاتب الموظفين 8", (2, 8, "مكاتب الموظفين 8")), (["4 مكاتب للإدارة", "8 مكاتب للموظفين"], []))
        rid = self.listed("غرفة نوم رئيسية في كل شقة", {"quote": "غرفة نوم رئيسية", "kind": "rooms", "role": "master_bedroom", "value": 1, **self.IN_FLAT})
        was = self.lines(self.ws().get(rid))
        lines, notes = self.edit(rid, "خل كل شقة غرفتين رئيسية", (1, 2, "غرفتين رئيسية"))
        self.assertEqual((len(was), len(lines), notes), (1, 1, []))
        self.assertIn("رئيسيت", lines[0])
        rid = self.listed("4 غرف نوم على الأقل في كل شقة", dict(self.BEDS, bound="min"))
        self.assertEqual(self.edit(rid, "خل كل شقة 5 غرف نوم على الأقل", (1, 5, "5 غرف نوم على الأقل"), change=self.beds(5))[0], ["5 غرف نوم على الأقل في كل شقة"])

    def test_a_majlis_for_one_side_is_taken_back_alone(self):
        majlis = lambda quote: {"quote": quote, "kind": "rooms", "role": "majlis", "value": 1, **self.IN_FLAT}
        rid = self.listed("مجلس رجال ومجلس نساء في كل شقة", majlis("مجلس رجال"), majlis("مجلس نساء"))
        self.assertEqual(self.lines(self.ws().get(rid)), ["مجلس رجال في كل شقة", "مجلس نساء في كل شقة"])
        lines, notes = self.edit(rid, "ما نبي مجلس نساء", (2, 0, "ما نبي مجلس نساء"))
        self.assertEqual((lines, notes), (["مجلس رجال في كل شقة"], []))

    def test_he_agrees_with_what_is_drawn(self):
        """«خلاص 3 تكفي» on a plan that has three: nothing to draw, and his line follows him. Anything else unchanged is refused as it was."""
        from acs_plan_bridge import ChatEditUnchanged
        first = self.listed(self.TWO, self.BEDS, self.BATHS, building=self.brought(3))
        self.edit(first, "لوّن المدخل أبيض")                 # an edit draws the roofs the design left to ACS: from here on an unchanged reply is one
        before, rid = self.after, self.after.id
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=before, expected_head=first)
        self.assertEqual(self.edit(rid, "خلاص 3 غرف نوم تكفي", (1, 3, "3 غرف نوم تكفي"), change="none"), (["3 غرف نوم في كل شقة", "حمامان في كل شقة"], []))
        self.assertEqual(self.after.model["floors"], before.model["floors"])
        for edit, *told in (("خل كل شقة 5 غرف نوم", (1, 5, "5 غرف نوم")), ("وسّع المطبخ",), ("أضف غرفة نوم", (1, ("by", 1), "أضف غرفة نوم"))):
            with self.subTest(edit), self.assertRaises(ChatEditUnchanged):
                self.edit(rid, edit, *told, change="none")

    def test_a_size_he_takes_later_keeps_his_numbers(self):
        """The edit asked for a size and a number: the size waits for his yes, and his number is told then too."""
        from acs_plan_bridge import ChatEditProposedSize
        offer = ChatEditProposedSize({"floors": {}, "meta": {"kind": "apartment"}}, {"room_name": "المطبخ", "asked": [6, 3], "proposed": [4, 3], "template": "level_0", "room_id": "k"})
        told = [{"line": 1, "to": 3, "quote": "3 غرف نوم", "of": "4 غرف نوم في كل شقة"}]
        self.assertEqual(offer.answered(told).checkpoint()["building"]["meta"], {"kind": "apartment", "chat_outcome": {"kind": "done", "lines": told}})
        self.assertNotIn("chat_outcome", ChatEditProposedSize({"floors": {}, "meta": {}}, offer.proposal).answered(None).checkpoint()["building"]["meta"])

    def test_the_number_is_of_the_thing_beside_it(self):
        rid = self.listed(self.TWO, self.BEDS, self.BATHS)
        was, five = self.lines(self.ws().get(rid)), "5 غرف نوم في كل شقة"
        for text in ("خل الغرف 5", "عدد الغرف 5", "زيد الغرف إلى 5", "الشقق 5 غرف", "5 غرف كل غرفة بحمام", "5 غرف في الشقة", "احذف المكتب لتصبح غرف النوم 5"):
            with self.subTest(text):
                self.assertEqual(self.edit(rid, text, (1, 5, text), change=self.beds(5)), ([five, was[1]], []))
        # As he wrote them, whether the plan has them yet or not.
        for text, n, line in (("الحمامات 3 بعدد الغرف", 3, "3 حمامات في كل شقة"), ("الحمامات 3 للشقة", 3, "3 حمامات في كل شقة"), ("حمام بدل حمامين", 1, "حمام واحد في كل شقة")):
            with self.subTest(text):
                self.assertEqual(self.edit(rid, text, (2, n, text)), ([was[0], line], []))
        for text, n, line in (("لا تزيد الغرف عن 3", 3, "3 غرف نوم في كل شقة"), ("3 غرف نوم بدون زيادة", 3, "3 غرف نوم في كل شقة"), ("خل غرف النوم 2", 2, "غرفتا نوم في كل شقة")):
            with self.subTest(text):
                self.assertEqual(self.edit(rid, text, (1, n, text)), ([line, was[1]], []))
        self.assertEqual(self.edit(rid, "خل الغرف والحمامات 3", (1, 3, "الغرف والحمامات 3"), (2, 3, "الغرف والحمامات 3")), (["3 غرف نوم في كل شقة", "3 حمامات في كل شقة"], []))
        # The number of another line, and one to add written as a total.
        for text, *told in (("خل الحمامات 3", (1, 3, "الحمامات 3")), ("غيّر البلاط وخل الحمامات 3", (1, 3, "وخل الحمامات 3")), ("خل الحمامات 3",), ("أضف غرفة نوم لكل شقة", (1, 1, "أضف غرفة نوم"))):
            with self.subTest(text):
                lines, notes = self.edit(rid, text, *told)
                self.assertEqual((lines, len(notes)), (was, 1))
                self.assertIn("لم يتضح العدد", notes[0])
                self.assertEqual("حمامان في كل شقة" in notes[0], "حمام" in text)

    def test_none_of_a_thing_is_what_the_plan_shows(self):
        """No list of words knows every way to say it: the plan has none of it left, or it has."""
        rid = self.listed("مجلس في كل شقة\n4 غرف نوم في كل شقة", {"quote": "مجلس", "kind": "rooms", "role": "majlis", "value": 1, **self.IN_FLAT}, self.BEDS)
        was = self.lines(self.ws().get(rid))

        def gone(model):
            for room in (r for f in model["floors"].values() for r in f["rooms"] if BC.in_family(r, "majlis")):
                room.update(role="store", name="مخزن")
        for text in ("المجلس ماله داعي", "كنسل المجلس", "حوّل المجلس إلى مخزن", "مابي مجلس", "نشيل المجلس"):
            with self.subTest(text):
                self.assertEqual(self.edit(rid, text, (1, 0, text), change=gone), (["بلا مجالس في كل شقة", was[1]], []))
                lines, notes = self.edit(rid, text, (1, 0, text))
                self.assertEqual((lines, len(notes)), (was, 1))
                self.assertIn("ولم نجد ذلك في التصميم الجديد", notes[0])

    def test_bedrooms_beside_a_master_keep_his_own_number(self):
        """«غرفة نوم رئيسية و3 غرف نوم»: four in the plan, and three is the number he speaks of."""
        master = {"quote": "غرفة نوم رئيسية", "kind": "rooms", "role": "master_bedroom", "value": 1, **self.IN_FLAT}
        three = dict(self.BEDS, quote="3 غرف نوم", value=3)
        four = copy.deepcopy(self.FLATS)
        self.beds(4)(four)
        rid = self.listed("غرفة نوم رئيسية في كل شقة\n3 غرف نوم في كل شقة", master, three, building=four)
        self.assertEqual(self.lines(self.ws().get(rid)), ["غرفة نوم رئيسية في كل شقة", "3 غرف نوم في كل شقة"])
        held = lambda: [r["least"]["expected"] for r in json.loads(self.after.requirements_json) if isinstance(r.get("least"), dict)]
        review = lambda: [i["message"] for i in self.review if "غرف نوم" in i["message"] and "طلبتَ «" in i["message"]]
        for text, told, drawn, line, least in (("خل غرف النوم 4", (2, 4, "غرف النوم 4"), 5, "4 غرف نوم في كل شقة", [1, 5]), ("أضف غرفة نوم لكل شقة", (2, ("by", 1), "أضف غرفة نوم"), 5, "4 غرف نوم في كل شقة", [1, 5]),
                                               ("احذف غرفة نوم من كل شقة", (2, ("by", -1), "احذف غرفة نوم"), 3, "غرفتا نوم في كل شقة", [1, 3]), ("خل غرفتين نوم والماستر", (2, 2, "غرفتين نوم"), 3, "غرفتا نوم في كل شقة", [1, 3])):
            with self.subTest(text):
                self.assertEqual((self.edit(rid, text, told, change=self.beds(drawn)), held(), review()), ((["غرفة نوم رئيسية في كل شقة", line], []), least, []))
        self.assertEqual(self.edit(rid, "خل غرف النوم 4", (2, 4, "غرف النوم 4")), (["غرفة نوم رئيسية في كل شقة", "4 غرف نوم في كل شقة"], []))
        self.assertIn("4 مع الرئيسية", review()[0])
        # «مع الماستر»: five in all, and the plan has five.
        self.assertEqual((self.edit(rid, "خلها 5 غرف نوم مع الماستر", (2, 5, "5 غرف نوم مع الماستر"), change=self.beds(5)), held(), review()), ((["غرفة نوم رئيسية في كل شقة", "4 غرف نوم في كل شقة"], []), [1, 5], []))
        # One more of the master ones, and his three stay three.
        self.assertEqual(self.edit(rid, "خل كل شقة غرفتين رئيسية", (1, 2, "غرفتين رئيسية"), change=self.beds(5))[0], ["غرفتا نوم رئيسيتان في كل شقة", "3 غرف نوم في كل شقة"])
        self.assertEqual(held(), [2, 5])

    def test_a_line_of_a_part_outlives_the_new_number(self):
        """«4 حمامات، منها حمام للضيوف» then «أضف حمام»: five, and one of them is still the guests'."""
        room = lambda role, n, quote, **more: {"quote": quote, "kind": "rooms", "role": role, "value": n, **more}
        cases = (("4 حمامات، منها حمام للضيوف", (room("bathroom", 4, "4 حمامات"), room("bathroom", 1, "حمام للضيوف", only="للضيوف")), "خل الحمامات 5", "5 حمامات", "حمام للضيوف"),
                 ("5 غرف نوم، منها غرفتين للبنات", (room("bedroom", 5, "5 غرف نوم"), room("bedroom", 2, "غرفتين للبنات", only="للبنات")), "خل غرف النوم 6", "6 غرف نوم", "غرفتين للبنات"),
                 ("3 مجالس، مجلس للنساء في الدور الأول", (room("majlis", 3, "3 مجالس"), room("majlis", 1, "مجلس للنساء", only="للنساء", **storey(1, "في الدور الأول"))), "خل المجالس 2", "2 مجالس", "مجلس للنساء"),
                 ("غرفة رئيسية في الدور الأرضي و4 غرف نوم", (room("master_bedroom", 1, "غرفة رئيسية", **storey(0, "في الدور الأرضي")), room("bedroom", 4, "4 غرف نوم")), "خل غرف النوم 5", "5 غرف نوم", "غرفة رئيسية"))
        for words, facts, text, whole, part in cases:
            with self.subTest(text, words=words):
                rid = self.listed(words, *facts)
                line = next(n for n, fact in enumerate(facts, 1) if fact["quote"] not in part)
                self.edit(rid, text, (line, int(whole[0]), text))
                rows = json.loads(self.after.requirements_json)
                self.assertEqual([r["evidence"] for r in rows if r.get("told") is True and not (r.get("about") or {}).get("open")], [part], [r.get("evidence") for r in rows])
                self.assertEqual([r["expected"] for r in rows if r["metric"] == "stated_room_count"], [int(whole[0])])
        # None of the whole thing takes its parts along; none of a part leaves the others.
        rid = self.listed("3 مجالس، منها مجلس للنساء", room("majlis", 3, "3 مجالس"), room("majlis", 1, "مجلس للنساء", only="للنساء"))

        def gone(model):
            for one in (r for f in model["floors"].values() for r in f["rooms"] if BC.in_family(r, "majlis")):
                one.update(role="store", name="مخزن")
        for told in (((1, 0, "ما أبي مجالس"),), ((1, 0, "ما أبي مجالس"), (2, 0, "ما أبي مجالس"))):
            with self.subTest(told=len(told)):
                self.edit(rid, "ما أبي مجالس", *told, change=gone)
                self.assertEqual([(r["metric"], r["expected"]) for r in json.loads(self.after.requirements_json) if "مجلس" in str(r.get("label")) or "مجالس" in str(r.get("label"))], [("stated_room_count", 0)])

    def parked(self, n, model=None):
        """``n`` stalls in front of the building: of the fixture, or as the change of an edit."""
        def change(plan):
            site = plan.setdefault("site", {})
            site["paths"] = [p for p in site.get("paths") or [] if p.get("kind") != "parking"] + [
                {"id": "pk_%d" % i, "kind": "parking", "name": "موقف %d" % i, "rect": [0.3 + 2.6 * i, 0.2, 2.5, 5.5], "count": 1} for i in range(n)]
        if model is None:
            return change
        plan = copy.deepcopy(model)
        change(plan)
        return plan

    def test_a_toilet_of_visitors_or_staff_stands_on_the_list(self):
        """Counted, and no family of rooms of its own: every written edit of such a project failed before its request."""
        room = lambda role, n, quote, **more: {"quote": quote, "kind": "rooms", "role": role, "value": n, **more}
        for words, fact in (("6 مكاتب ودورة مياه للزوار", room("visitor_wc", 1, "دورة مياه للزوار")),
                            ("6 مكاتب ودورتين مياه للموظفين", room("staff_wc", 2, "دورتين مياه للموظفين")),
                            ("6 مكاتب ودورة مياه للموظفين في الدور الأرضي", room("staff_wc", 1, "دورة مياه للموظفين", **storey(0, "في الدور الأرضي")))):
            with self.subTest(words):
                rid = self.listed(words, room("office", 6, "6 مكاتب"), fact)
                lines = self.lines(self.ws().get(rid))
                self.assertEqual(lines[0], "6 مكاتب")
                self.assertEqual(self.edit(rid, "لون المطبخ أبيض"), (lines, []))

    def test_stalls_of_a_place_follow_the_reply(self):
        """«8 مواقف في الدور الأرضي» then «خلها 6 مواقف»: the line turns; passed over, he is told, and never two numbers of one thing."""
        stall = lambda n, quote, **more: {"quote": quote, "kind": "parking", "value": n, **more}
        down, ground = {"scope": {"quote": "في القبو", "is": "basement"}}, storey(0, "في الدور الأرضي")
        each = {"scope": {"quote": "لكل شقة", "is": "flat"}}
        cases = (("8 مواقف في الدور الأرضي", [stall(8, "8 مواقف", **ground)], 8, "خلها 6 مواقف", (1, 6), 6, ["6 مواقف سيارات في الدور الأرضي"]),
                 ("12 موقف في القبو", [stall(12, "12 موقف", **down)], 12, "خلها 8 مواقف في القبو", (1, 8), 8, ["8 مواقف سيارات في القبو"]),
                 ("12 موقف في القبو", [stall(12, "12 موقف", **down)], 12, "شيل موقف", (1, ("by", -1)), 11, ["11 موقف سيارة في القبو"]),
                 ("20 موقف، منها 12 في القبو", [stall(20, "20 موقف"), stall(12, "12 في القبو", **down)], 20, "خل المواقف 25", (1, 25), 25, ["25 موقف سيارة", "12 موقف سيارة في القبو"]),
                 ("20 موقف، منها 12 في القبو", [stall(20, "20 موقف"), stall(12, "12 في القبو", **down)], 20, "بدون مواقف", (1, 0), 0, ["بلا مواقف سيارات"]),
                 ("موقفين للضيوف", [stall(2, "موقفين للضيوف", only="للضيوف")], 6, "خل مواقف الضيوف 3", (1, 3), 7, ["3 مواقف سيارات («للضيوف»)"]),
                 ("موقفين لكل شقة", [stall(2, "موقفين", **each)], 6, "خل لكل شقة 3 مواقف", (1, 3), 9, ["3 مواقف سيارات لكل شقة"]))
        for words, facts, had, text, (line, asks), drawn, after in cases:
            with self.subTest(text, words=words):
                rid = self.listed(words, *facts, building=self.parked(had, self.FLATS))
                self.assertEqual(self.edit(rid, text, (line, asks, text), change=self.parked(drawn)), (after, []))
        rid = self.listed("8 مواقف في الدور الأرضي", stall(8, "8 مواقف", **ground), building=self.parked(8, self.FLATS))
        lines, notes = self.edit(rid, "خلها 6 مواقف", change=self.parked(6))
        self.assertEqual((lines, len(notes)), (["8 مواقف سيارات في الدور الأرضي"], 1), "the reply passed over it: said, and no second number beside it")

    def test_his_newer_size_takes_the_place_of_the_older_one(self):
        """«صالة العائلة 5 في 6» then «خل صالة العائلة 3 في 4»: one size of it, and another room's stays."""
        size = lambda role, w, d, quote, **more: {"quote": quote, "kind": "room_size", "role": role, "w": w, "d": d, **more}
        for words, fact, text, n in (("صالة العائلة 5 في 6", size("living", 5, 6, "صالة العائلة 5 في 6", only="العائلة"), "خل صالة العائلة 3 في 4", 1),
                                     ("مجلس الرجال 5 في 7", size("majlis", 5, 7, "مجلس الرجال 5 في 7", only="الرجال"), "خل مجلس الرجال 3 في 4", 1),
                                     ("مجلس الرجال 5 في 7", size("majlis", 5, 7, "مجلس الرجال 5 في 7", only="الرجال"), "خل مجلس النساء 3 في 4", 2)):
            with self.subTest(text, words=words):
                self.edit(self.listed(words, fact), text)
                found = [str(r.get("label")) + str(r.get("shown")) for r in json.loads(self.after.requirements_json) if "×" in str(r.get("label")) + str(r.get("shown")) and "أرض" not in str(r.get("label"))]
                self.assertEqual(len(found), n, found)

    def sizes(self):
        """{the room: its size} of the sizes his lines ask for now."""
        said = (str(r.get("label")) + " " + str(r.get("shown")) for r in json.loads(self.after.requirements_json) if "site_" not in str(r.get("metric")) and "plot" not in str(r.get("metric")))
        return [re.sub(r"\s+", " ", x) for x in said if "×" in x]

    def test_the_size_of_one_room_leaves_the_others_of_its_kind_theirs(self):
        """«خل غرفة نوم البنات 3 في 4»: the girls' room turns; the other bedrooms and the boys' room keep their sizes, whichever he edits first."""
        size = lambda w, d, quote, **more: {"quote": quote, "kind": "room_size", "role": "bedroom", "w": w, "d": d, **more}
        every, girls = size(3.5, 3.5, "غرف النوم 3.5 في 3.5"), size(3.5, 4, "غرفة نوم البنات 3.5 في 4", only="البنات")
        boys = size(4, 4, "غرفة نوم الأولاد 4 في 4", only="الأولاد")
        rid = self.listed("غرف النوم 3.5 في 3.5 وغرفة نوم البنات 3.5 في 4", every, girls)
        self.assertEqual(self.edit(rid, "خل غرفة نوم البنات 3 في 4")[1], [])
        self.assertTrue([x for x in self.sizes() if "3.5 × 3.5" in x] and [x for x in self.sizes() if "3 × 4" in x and "البنات" in x], self.sizes())
        rid = self.listed("غرفة نوم البنات 3.5 في 4 وغرفة نوم الأولاد 4 في 4", girls, boys)
        for text, his, hers in (("خل غرفة نوم البنات 3 في 4", "4 × 4", "3 × 4"), ("خل غرفة نوم الأولاد 3 في 3", "3 × 3", "3 × 4")):
            self.edit(rid, text, change=self.parked(len(text) % 7 + 1))
            self.store.save_revision(PROJECT, actor_id=ACTOR, revision=self.after, expected_head=rid)
            rid = self.after.id
            self.assertTrue([x for x in self.sizes() if hers in x and "البنات" in x] and [x for x in self.sizes() if his in x and "الأولاد" in x], (text, self.sizes()))
            self.assertEqual(len(self.sizes()), 2, self.sizes())

    def test_the_stalls_of_each_flat_stand_beside_every_total(self):
        """«20 موقف، موقفين لكل شقة»: a new total, or one more in all, is no word about each flat's."""
        stall = lambda n, quote, **more: {"quote": quote, "kind": "parking", "value": n, **more}
        each = {"scope": {"quote": "لكل شقة", "is": "flat"}}
        two, all_of_it = stall(2, "موقفين لكل شقة", **each), stall(20, "20 موقف")
        per, guests = "موقفان للسيارات لكل شقة", stall(2, "موقفين للضيوف", only="للضيوف")
        for words, facts, had, text, told, drawn, after in (
                ("20 موقف، موقفين لكل شقة", [all_of_it, two], 20, "خلها 25 موقف", [(1, 25)], 25, ["25 موقف سيارة", per]),
                ("20 موقف، موقفين لكل شقة", [all_of_it, two], 20, "أضف موقف", [(1, ("by", 1))], 21, ["21 موقف سيارة", per]),
                ("20 موقف، موقفين لكل شقة", [all_of_it, two], 20, "أضف موقف لكل شقة", [(2, ("by", 1))], 23, ["23 موقف سيارة", "3 مواقف سيارات لكل شقة"]),
                ("20 موقف، موقفين لكل شقة", [all_of_it, two], 20, "بدون مواقف", [(1, 0), (2, 0)], 0, ["بلا مواقف سيارات"]),
                # No line counts every stall: his total is a line of its own, and the reply was right to pass over this one.
                ("موقفين لكل شقة", [two], 6, "أبي 12 موقف سيارات", [(1, "same")], 12, [per, "12 موقف سيارة"]),
                ("موقفين لكل شقة", [two], 6, "أبي 12 موقف سيارات", [(0, 12)], 12, [per, "12 موقف سيارة"]),
                ("موقفين للضيوف", [guests], 2, "أبي 6 مواقف سيارات", [(1, "same")], 6, ["موقفان للسيارات («للضيوف»)", "أبي 6 مواقف سيارات"])):
            with self.subTest(text, words=words, told=told):
                rid = self.listed(words, *facts, building=self.parked(had, self.FLATS))
                lines, notes = self.edit(rid, text, *[(line, ask, text) for line, ask in told], change=self.parked(drawn))
                self.assertEqual((sorted(lines), notes), (sorted(after), []))
        ground = stall(8, "8 مواقف في الدور الأرضي", **storey(0, "في الدور الأرضي"))
        for words, fact, line, text, told in (("موقفين لكل شقة", two, per, "خل لكل شقة 3 مواقف", (0, 3, "3 مواقف")),
                                              ("8 مواقف في الدور الأرضي", ground, "8 مواقف سيارات في الدور الأرضي", "أبي 4 مواقف في القبو", (1, "same", "أبي 4 مواقف في القبو"))):
            with self.subTest(text):
                rid = self.listed(words, fact, building=self.parked(6, self.FLATS))
                lines, notes = self.edit(rid, text, told, change=self.parked(9))
                self.assertEqual((lines, len(notes)), ([line], 1), "a number of his that no line took: he is told")

    def test_a_step_in_a_place_is_held_to_the_plan(self):
        """«أضف موقفين في القبو»، «بدون مواقف»: no stall of a plan names its place, and one that has no more, or as many, did not do it."""
        down = {"quote": "20 موقف", "kind": "parking", "value": 20, "scope": {"quote": "في القبو", "is": "basement"}}
        words, line = "20 موقف في القبو", "20 موقف سيارة في القبو"
        for text, ask, drawn, after in (("أضف موقفين", ("by", 2), 22, "22 موقف سيارة في القبو"), ("أضف موقفين", ("by", 2), 20, None), ("شيل موقف", ("by", -1), 20, None),
                                        ("شيل موقف", ("by", -1), 19, "19 موقف سيارة في القبو"), ("بدون مواقف", 0, 20, None), ("بدون مواقف", 0, 0, "بلا مواقف سيارات في القبو")):
            with self.subTest(text, drawn=drawn):
                rid = self.listed(words, down, building=self.parked(20, self.FLATS))
                lines, notes = self.edit(rid, text, (1, ask, text), change=self.parked(drawn))
                self.assertEqual((lines, len(notes)), ([after or line], int(after is None)), notes)
        # None left, and some again: the line he refused turns, and no total stands beside «بلا مواقف».
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=self.after, expected_head=rid)
        self.assertEqual(self.edit(self.after.id, "خلها 5 مواقف", (1, 5, "5 مواقف"), change=self.parked(5)), (["5 مواقف سيارات في القبو"], []))

    def test_a_number_of_stalls_that_no_line_takes_is_told(self):
        """Beside «موقفين لكل شقة» or «موقفين للضيوف» only an edit that is the number of all stalls and nothing else gets a line of its own."""
        stall = lambda quote, **more: {"quote": quote, "kind": "parking", "value": 2, **more}
        for words, fact, line in (("موقفين لكل شقة", stall("موقفين لكل شقة", scope={"quote": "لكل شقة", "is": "flat"}), "موقفان للسيارات لكل شقة"),
                                  ("موقفين للضيوف", stall("موقفين للضيوف", only="للضيوف"), "موقفان للسيارات («للضيوف»)")):
            rid = self.listed(words, fact, building=self.parked(6, self.FLATS))
            for text in ("أضف 3 مواقف", "أضف 4 مواقف للزوار", "خصص 3 مواقف للموظفين", "خل 3 مواقف مظللة", "أبي 4 مواقف في القبو", "خل 12 موقف، 8 في الأرضي و4 في القبو",
                         "أبي 12 موقف سيارات و4 للزوار", "نبي 3 مواقف أو 4"):
                for told in ([], [(1, "same", text)]):
                    with self.subTest(text, words=words, told=told):
                        lines, notes = self.edit(rid, text, *told, change=self.parked(12))
                        self.assertEqual((lines, len(notes)), ([line], 1), notes)

    def test_a_total_after_no_stalls_in_a_place_is_a_line(self):
        down = {"quote": "8 مواقف في القبو", "kind": "parking", "value": 8, "scope": {"quote": "في القبو", "is": "basement"}}
        rid = self.listed("8 مواقف في القبو", down, building=self.parked(8, self.FLATS))
        none = ["بلا مواقف سيارات في القبو"]
        self.assertEqual(self.edit(rid, "بدون مواقف", (1, 0, "بدون مواقف"), change=self.parked(0)), (none, []))
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=self.after, expected_head=rid)
        rid = self.after.id
        for told in ([], [(1, "same", "أبي 6 مواقف سيارات")]):
            with self.subTest(told=told):
                lines, notes = self.edit(rid, "أبي 6 مواقف سيارات", *told, change=self.parked(6))
                self.assertEqual((lines, notes), (none + ["أبي 6 مواقف سيارات"], []))

    def test_no_wrong_total_of_stalls_is_written(self):
        """Beside «موقفين لكل شقة» a total he did not give, or one under what his flats need, is no line: he is asked."""
        rid = self.listed("موقفين لكل شقة", {"quote": "موقفين لكل شقة", "kind": "parking", "value": 2, "scope": {"quote": "لكل شقة", "is": "flat"}}, building=self.parked(6, self.FLATS))
        for text, drawn, total in (("أبي خمسة عشر موقف سيارات", 15, "15 موقف سيارة"), ("أبي ثلاثة عشر موقف", 13, "13 موقف سيارة"), ("أبي 3 مواقف", 3, None),
                                   ("أبي مئة وعشرة مواقف", 10, None)):
            for told in ([], [(1, "same", text)]):
                with self.subTest(text, told=told):
                    lines, notes = self.edit(rid, text, *told, change=self.parked(drawn))
                    self.assertEqual((lines, len(notes)), (["موقفان للسيارات لكل شقة"] + [total] * bool(total), int(not total)), notes)

    def test_one_line_does_not_answer_for_two_numbers(self):
        """«أبي 4 مخازن و4 مواقف سيارات»: the stalls get their line, and the note says a number of his has none."""
        rid = self.listed("موقفين لكل شقة", {"quote": "موقفين لكل شقة", "kind": "parking", "value": 2, "scope": {"quote": "لكل شقة", "is": "flat"}}, building=self.parked(6, self.FLATS))
        text, none = "أبي 4 حمامات و3 أرصفة", lambda n, quote: (0, n, quote)
        self.assertEqual(self.edit(rid, text, none(4, "4 حمامات"), none(3, "3 أرصفة"))[1], [])
        text = "أبي 3 حمامات و3 مخازن"
        for told in ([none(3, "3 حمامات"), none(3, "3 مخازن")], [none(3, "3 مخازن")]):
            with self.subTest(told=told):
                lines, notes = self.edit(rid, text, *told)
                self.assertEqual(len(notes), 1, (lines, notes))
        # Two of a thing is a number too: «ومخزنين» has no line, and the reply named the bathrooms alone.
        for text, told in (("أبي حمامين ومخزنين", none(2, "حمامين")), ("أبي 3 حمامات ومخزنين", none(3, "3 حمامات"))):
            with self.subTest(text):
                lines, notes = self.edit(rid, text, told)
                self.assertEqual((len(lines), len(notes)), (2, 1), (lines, notes))

    def test_no_stalls_in_a_place_and_a_newer_word(self):
        down, ground = {"scope": {"quote": "في القبو", "is": "basement"}}, storey(0, "في الدور الأرضي")
        stall = lambda quote, **more: {"quote": quote, "kind": "parking", "value": 8, **more}
        total = "أبي 6 مواقف سيارات"
        for words, where, refused, after in (
                ("8 مواقف في الدور الأرضي", ground, "بدون مواقف", [total]),      # he named no place: the six may stand there
                ("8 مواقف في الدور الأرضي", ground, "بدون مواقف في الدور الأرضي", ["بلا مواقف سيارات في الدور الأرضي", total]),
                ("8 مواقف في الدور الأرضي", ground, "بدون مواقف بالأرضي", ["بلا مواقف سيارات في الدور الأرضي", total]),
                ("8 مواقف في القبو", down, "بدون مواقف", ["بلا مواقف سيارات في القبو", total])):
            with self.subTest(words, refused=refused):
                rid = self.listed(words, stall(words, **where), building=self.parked(8, self.FLATS))
                self.edit(rid, refused, (1, 0, refused), change=self.parked(0))
                self.store.save_revision(PROJECT, actor_id=ACTOR, revision=self.after, expected_head=rid)
                self.assertEqual(self.edit(self.after.id, total, change=self.parked(6)), (after, []))
        # A line that stands at none has no part: a wrong «part» is asked about.
        rid = self.listed(words, stall(words, **where), building=self.parked(8, self.FLATS))
        self.edit(rid, "بدون مواقف", (1, 0, "بدون مواقف"), change=self.parked(0))
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=self.after, expected_head=rid)
        rid = self.after.id
        lines, notes = self.edit(rid, "خلها 14 موقف", (1, "part", "خلها 14 موقف"), change=self.parked(14))
        self.assertEqual(len(notes), 1, lines)

    def test_none_in_the_basement_where_the_plan_has_none(self):
        """The plan drew all his basement's stalls on the land: «بدون مواقف في القبو» is his word, and nothing is missing in the plan."""
        down = {"quote": "12 موقف في القبو", "kind": "parking", "value": 12, "scope": {"quote": "في القبو", "is": "basement"}}
        rid = self.listed("12 موقف في القبو", down, building=self.parked(12, self.FLATS))
        text = "بدون مواقف في القبو"
        self.assertEqual(self.edit(rid, text, (1, 0, text)), (["بلا مواقف سيارات في القبو"], []))
        lines, notes = self.edit(rid, "بدون مواقف", (1, 0, "بدون مواقف"))      # every stall, and the plan still has twelve
        self.assertEqual((lines, len(notes)), (["12 موقف سيارة في القبو"], 1))

        def below(plan):
            self.parked(8)(plan)
            for i, path in enumerate(p for p in plan["site"]["paths"] if p.get("kind") == "parking"):
                path["name"] = "موقف القبو %d" % i
        plan = copy.deepcopy(self.FLATS)
        below(plan)
        rid = self.listed("8 مواقف في الدور الأرضي", {"quote": "8 مواقف في الدور الأرضي", "kind": "parking", "value": 8, **storey(0, "في الدور الأرضي")}, building=plan)
        for text in ("بدون مواقف في الدور الأرضي", "بدون مواقف بالأرضي", "لا مواقف للأرضي"):
            with self.subTest(text):
                self.assertEqual(self.edit(rid, text, (1, 0, text)), (["بلا مواقف سيارات في الدور الأرضي"], []))

    def test_stalls_that_change_places_turn_their_lines(self):
        """«انقل موقفين من الأرضي إلى القبو»: as many stalls in all, and fewer of one place and more of the other."""
        stall = lambda n, quote, **more: {"quote": quote, "kind": "parking", "value": n, **more}
        down, ground = {"scope": {"quote": "في القبو", "is": "basement"}}, storey(0, "في الدور الأرضي")

        def split(below, above):
            def change(plan):
                self.parked(below + above)(plan)
                for i, path in enumerate(p for p in plan["site"]["paths"] if p.get("kind") == "parking"):
                    path["name"] = "%s %d" % ("موقف القبو" if i < below else "موقف الأرضي", i)
            return change
        plan = copy.deepcopy(self.FLATS)
        split(12, 8)(plan)
        rid = self.listed("12 موقف في القبو و8 مواقف في الدور الأرضي", stall(12, "12 موقف في القبو", **down), stall(8, "8 مواقف في الدور الأرضي", **ground), building=plan)
        text, both = "انقل موقفين من الدور الأرضي إلى القبو", ["12 موقف سيارة في القبو", "8 مواقف سيارات في الدور الأرضي"]
        told = [(1, ("by", 2), text), (2, ("by", -2), text)]
        self.assertEqual(self.edit(rid, text, *told, change=split(14, 6)), (["14 موقف سيارة في القبو", "6 مواقف سيارات في الدور الأرضي"], []))
        lines, notes = self.edit(rid, text, *told, change=split(12, 8))
        self.assertEqual((lines, len(notes)), (both, 1), "the plan moved none")
        # «part» is the answer for some of a line: the line stays, and nothing was unclear.
        self.assertEqual(self.edit(rid, "خل 3 مواقف من القبو للضيوف", (1, "part", "3 مواقف من القبو"), change=split(12, 8)), (both, []))

    def test_one_stall_of_each_flat_is_counted_on(self):
        """«موقف لكل شقة» then «خل لكل شقة موقفين»: «موقفان للسيارات لكل شقة», not «…، والعدد الآن 2»."""
        rid = self.listed("موقف لكل شقة", {"quote": "موقف", "kind": "parking", "value": 1, "scope": {"quote": "لكل شقة", "is": "flat"}}, building=self.parked(3, self.FLATS))
        self.assertEqual(self.lines(self.ws().get(rid)), ["موقف سيارات لكل شقة"])
        self.assertEqual(self.edit(rid, "خل لكل شقة موقفين", (1, 2, "موقفين"), change=self.parked(6)), (["موقفان للسيارات لكل شقة"], []))

    def test_a_toilet_of_a_storey_outlives_the_number_of_bathrooms(self):
        """«4 حمامات، ودورة مياه للضيوف في الدور الأرضي» then «خل الحمامات 5»: the toilet of the ground storey is still asked for."""
        rid = self.listed("4 حمامات، ودورة مياه للضيوف في الدور الأرضي", {"quote": "4 حمامات", "kind": "rooms", "role": "bathroom", "value": 4},
                          {"quote": "دورة مياه للضيوف", "kind": "rooms", "role": "wc", "value": 1, **storey(0, "في الدور الأرضي")})
        was = self.lines(self.ws().get(rid))
        self.assertEqual(self.edit(rid, "خل الحمامات 5", (1, 5, "خل الحمامات 5")), (["5 حمامات", was[1]], []))

    def test_each_number_has_a_thing_of_its_own(self):
        """One sentence, two things and one number: both lines follow, whether the reply cut his words or not."""
        rid = self.listed(self.TWO, self.BEDS, self.BATHS)
        was = self.lines(self.ws().get(rid))
        for text, beds, baths in (("كل شقة غرفتين وحمامين", "غرفتا نوم في كل شقة", "حمامان في كل شقة"), ("خلها 3 غرف و3 حمامات", "3 غرف نوم في كل شقة", "3 حمامات في كل شقة")):
            n = 3 if "3" in text else 2
            with self.subTest(text):
                self.assertEqual(self.edit(rid, text, (1, n, text), (2, n, text)), ([beds, baths], []))
        # The rooms' number is no bathrooms', and a place in a row is no number of them.
        for text, line, n in (("الغرف 5 والحمامات 3", 2, 5), ("خل الغرف 7", 2, 7), ("كبّر غرفة النوم الثالثة", 1, 3)):
            with self.subTest(text):
                lines, notes = self.edit(rid, text, (line, n, text))
                self.assertEqual((lines[line - 1], len(notes)), (was[line - 1], 1))
                self.assertIn("لم يتضح العدد", notes[0])
        self.assertEqual(self.edit(rid, "أضف حمام ثالث", (2, 3, "حمام ثالث"))[0], [was[0], "3 حمامات في كل شقة"])

    def test_what_the_reply_could_not_do_is_told(self):
        """«خلاص 3 تكفي وكبّر المجلس», and the reply left the plan: the reason is his, not a version of the one half."""
        from acs_plan_bridge import ChatEditUnchanged
        first = self.listed("4 غرف نوم في كل شقة", self.BEDS, building=self.brought(3))
        self.edit(first, "لوّن المدخل أبيض")                 # the first edit draws the roofs the design left to ACS
        rid = self.after.id
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=self.after, expected_head=first)
        lines = [{"line": 1, "to": 3, "quote": "3 غرف نوم"}]
        self.assertEqual(self.edit(rid, "خلاص 3 غرف نوم تكفي", said={"kind": "already_done", "lines": lines}, change="none"), (["3 غرف نوم في كل شقة"], []))
        for kind in ("not_possible", "unclear"):
            with self.subTest(kind), self.assertRaises(ChatEditUnchanged):
                self.edit(rid, "خلاص 3 غرف نوم تكفي وكبّر المجلس", said={"kind": kind, "reason": "لا توجد مساحة", "lines": lines}, change="none")

    def test_his_words_are_said_of_all_of_them(self):
        beds = lambda quote: {"quote": quote, "kind": "rooms", "role": "bedroom", "value": 2}
        rid = self.listed("غرفتين للبنات وغرفتين للأولاد", beds("غرفتين للبنات"), beds("غرفتين للأولاد"))
        self.assertEqual(self.lines(self.ws().get(rid)), ["غرفتا نوم للبنات", "غرفتا نوم للأولاد"])
        for quote, role, line in (("حمامين واحد للضيوف وواحد داخل الماستر", "bathroom", "حمامان"), ("مجلسين واحد للرجال وواحد للنساء", "majlis", "مجلسان"), ("مكتبين للموظفين على الشارع", "office", "مكتبان للموظفين")):
            with self.subTest(quote):
                rid = self.listed(quote, {"quote": quote, "kind": "rooms", "role": role, "value": 2})
                self.assertEqual(self.lines(self.ws().get(rid)), [line])

    def test_an_answer_of_any_shape_breaks_nothing(self):
        rid = self.listed(self.TWO, self.BEDS, self.BATHS)
        many = [{"line": 1, "to": 3, "quote": "x" * 5000}] * 500
        for lines in ([None], ["3"], [[]], [{}], [{"line": "1", "to": {"a": [1]}, "quote": ["كل"]}], [{"line": 1, "to": 10 ** 300, "quote": "كل"}], [{"line": -1, "to": 3}], [{"line": 1, "by": "-"}],
                      [{"line": 1, "to": True, "by": False, "quote": 7}], many):
            with self.subTest(str(lines)[:60]):
                self.assertEqual(self.edit(rid, "خل كل شقة 3 غرف نوم", said={"kind": "done", "lines": lines}, change=self.beds(3))[0], ["4 غرف نوم في كل شقة", "حمامان في كل شقة"])
        self.assertEqual(self.edit(rid, "خل كل شقة 3 غرف نوم", said={"lines": [{"line": "1", "to": 3, "quote": "3 غرف نوم"}]}, change=self.beds(3))[0][0], "3 غرف نوم في كل شقة")

    def followed(self, edit, was, now, *told, **more):
        """The line «4 غرف نوم في كل شقة» after his written edit, where the flats had ``was`` bedrooms and have ``now``."""
        from acs_plan_bridge import admit_bound_chat_edit_candidate
        text = "مبنى على أرض 18 في 28 متر\n4 غرف نوم في كل شقة"
        fact = {"quote": "4 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 4, "scope": {"quote": "في كل شقة", "is": "flat"}}
        before = copy.deepcopy(self.FLATS)
        self.beds(was)(before)
        self.setUp()
        rid, _ = self.saved(start(more.get("changes") or {}, stored=kept(text, dict(REPLY, building_type=None, type_quote="", facts=[fact]))), before)
        ws = self.ws()
        model = copy.deepcopy(ws.get(rid).model)
        self.beds(now)(model)
        next(iter(model["floors"].values()))["rooms"][0].update(finish="أبيض")
        after = admit_bound_chat_edit_candidate(ws, [{"text": edit}], expected_head=rid, candidate=says(model, *told))
        rows = [r for r in json.loads(after.requirements_json) if r["id"] != "read-2"]
        self.after, self.review = after, ws.review(after.id)["issues"]
        self.assertEqual([r["id"] for r in rows], ["read-1"], "no second line beside it")
        return rows[0]["least"]["expected"]

    def test_what_no_flat_may_have_is_looked_for_in_each(self):
        flat = {"scope": {"quote": "كل شقة", "is": "flat"}}
        none = lambda quote, role, kind="rooms", **more: {"quote": quote, "kind": kind, "role": role, "state": "ruled_out", **more}
        self.assertEqual(self.of(self.FLATS, "كل شقة بدون مطبخ", none("بدون مطبخ", "kitchen", **flat)), [("بلا مطبخ في كل شقة", "3 منها في 3 شقق", "asked")])
        self.assertEqual(self.of(self.FLATS, "كل شقة بدون غرفة غسيل", none("بدون غرفة غسيل", "laundry", **flat)), [("بلا غرفة غسيل في كل شقة", "2 منها في شقتين", "asked")])
        self.assertEqual(self.of(self.FLATS, "كل شقة بدون غرفة سائق", none("بدون غرفة سائق", "driver_room", **flat)), [])
        # One outside the flats is no difference.
        outside = copy.deepcopy(self.FLATS)
        room = next(r for r in next(iter(outside["floors"].values()))["rooms"] if r.get("unit_id"))
        room.update(role="driver_room", name="غرفة السائق")
        self.assertEqual(self.drawn(outside, "كل شقة بدون غرفة سائق", none("بدون غرفة سائق", "driver_room", **flat)), [("1 منها في شقة واحدة", "asked")])
        room.pop("unit_id")
        self.assertEqual(self.drawn(outside, "كل شقة بدون غرفة سائق", none("بدون غرفة سائق", "driver_room", **flat)), [])

    def test_a_balcony_he_refuses_is_looked_for(self):
        fact = {"quote": "بدون بلكونات", "kind": "element", "role": "balcony", "state": "ruled_out"}
        self.assertEqual(self.drawn(VILLA, "بدون بلكونات", fact), [])
        out = copy.deepcopy(VILLA)
        next(iter(out["floors"].values()))["rooms"][0].update(role="balcony", name="بلكونة")
        self.assertEqual(self.drawn(out, "بدون بلكونات", fact), [("1 منها", "asked")])

    def test_a_number_in_every_storey_is_counted_in_each(self):
        floor, upper = ({"scope": {"quote": q, "is": code}} for q, code in (("في كل دور", "floor"), ("فوق", "upper")))
        beds = {"kind": "rooms", "role": "bedroom", "value": 4}
        self.assertEqual(self.drawn(VILLA, "4 غرف نوم فوق", {"quote": "4 غرف نوم", **beds, **upper}), [])
        self.assertEqual(self.drawn(VILLA, "4 غرف نوم في كل دور", {"quote": "4 غرف نوم", **beds, **floor}), [("لا يوجد في الدور الأرضي", "asked")])
        each = {"scope": {"quote": "في كل دور فوق", "is": "upper"}}
        self.assertEqual(self.drawn(self.FLATS, "شقتين في كل دور فوق", {"quote": "شقتين", "kind": "flats", "value": 2, **each}),
                         [("1 في الدور الأول، 1 في الدور الثاني", "asked")])

    def test_one_home_over_all_the_storeys_is_no_flat_in_each(self):
        each = {"scope": {"quote": "كل دور", "is": "floor"}, "kind": "flats", "value": 1, "quote": "شقة واحدة"}
        text = "كل دور شقة واحدة"
        line, = FACTS.start_rows(text, text, settle(kept(text, dict(REPLY, building_type=None, type_quote="", facts=[each]))))
        house = copy.deepcopy(self.FLATS)
        for floor in list(house["floors"].values())[1:]:      # one kitchen, in the ground storey
            floor["rooms"] = [r for r in floor["rooms"] if not BC.in_family(r, "kitchen")]
        self.assertEqual(BC._measured(self.FLATS, line, set(), text)[0], "ok")
        for one_home in (house, VILLA):                        # the villa's home is its owner's
            self.assertEqual(BC._measured(one_home, line, set(), text)[:2], ("mismatch", "طلبتَ «شقة واحدة في كل دور»، وفي التصميم 1 في المبنى كله."))
        ground = copy.deepcopy(VILLA)
        ground["floors"] = dict(list(ground["floors"].items())[:1])
        ground["levels"] = [lv for lv in ground["levels"] if lv["template"] in ground["floors"]]
        self.assertEqual(BC._measured(ground, line, set(), text)[0], "ok", "one storey, one home")

    def test_a_size_said_of_all_the_rooms_is_asked_of_each(self):
        size = {"quote": "غرف النوم ما تقل عن 4 في 5", "kind": "room_size", "role": "bedroom", "w": 4, "d": 5, "bound": "min"}
        (said, drawn, how), = self.of(VILLA, size["quote"] + " وهي أربع غرف", size, {"quote": "أربع غرف", "kind": "rooms", "role": "bedroom", "value": 4})
        self.assertIn("4 غرف نوم", said, "one of the four is that large, and he asked for all of them")
        self.assertEqual(how, "asked")

    def test_a_number_other_lines_add_to_is_the_least_of_the_whole(self):
        four, master = {"quote": "4 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 4}, {"quote": "وماستر", "kind": "rooms", "role": "master_bedroom"}
        self.assertEqual(self.of(VILLA, "4 غرف نوم وماستر", four, master), [("4 غرف نوم", "4 مع الرئيسية", "asked")])
        self.assertEqual(self.of(VILLA, "3 غرف نوم وماستر", {**four, "quote": "3 غرف نوم", "value": 3}, master), [])

    def test_a_thing_of_a_part_is_looked_for_in_the_whole_plan(self):
        """In the annex, or of one part of his project: a plan with none of it at all does not have it there either."""
        annex = {"scope": {"quote": "في الملحق", "is": "annex"}}
        for words, fact in (("غرفة خادمة في الملحق", {"quote": "غرفة خادمة", "kind": "rooms", "role": "maid_room", **annex}),
                            ("مسبح خاص في شاليه العائلة", {"quote": "مسبح خاص", "kind": "element", "role": "pool", "only": "شاليه العائلة"}),
                            ("مصلى نساء", {"quote": "مصلى نساء", "kind": "rooms", "role": "women_prayer"}),
                            ("مصعد طعام", {"quote": "مصعد طعام", "kind": "element", "role": "other", "name": "مصعد طعام"}),
                            ("موقفين لكل شقة", {"quote": "موقفين", "kind": "parking", "value": 2, "scope": {"quote": "لكل شقة", "is": "flat"}})):
            with self.subTest(words=words):
                self.assertEqual(self.drawn(VILLA, words, fact), [("لا يوجد", "asked")])
        self.assertEqual(self.drawn(self.FLATS, "مصعد طعام", {"quote": "مصعد طعام", "kind": "element", "role": "other", "name": "مصعد طعام"}), [])

    def test_the_storeys_of_a_part_are_the_least_of_the_building(self):
        storeys = lambda n, **more: {"quote": "%d أدوار" % n, "kind": "storeys", "total": n, **more}
        self.assertEqual(self.drawn(VILLA, "مكاتب 4 أدوار", storeys(4, only="مكاتب")), [("دوران", "asked")])
        self.assertEqual(self.drawn(self.FLATS, "مكاتب 3 أدوار", storeys(3, only="مكاتب")), [])
        # «كل بيت دورين» and no other word of the storeys: a plan of three is not that.
        each = {"quote": "دورين", "kind": "storeys", "total": 2, "scope": {"quote": "كل بيت", "is": "flat"}}
        self.assertEqual(self.drawn(self.FLATS, "كل بيت دورين", each), [("3 أدوار", "asked")])
        self.assertEqual(self.drawn(VILLA, "كل بيت دورين", each), [])

    def test_a_room_no_plan_of_work_has_is_asked_about(self):
        """Read as that room, not matched as a word: a store with no gym is asked about like a villa with none."""
        for role, words in (("gym", "صالة رياضة"), ("maid_room", "غرفة خادمة"), ("coffee_corner", "ركن قهوة")):
            with self.subTest(role=role):
                self.assertEqual(self.drawn(self.STORE, words, {"quote": words, "kind": "rooms", "role": role}), [("لا يوجد", "asked")])

    def test_a_basement_asked_for_and_not_drawn_is_asked_about(self):
        fact = {"quote": "قبو", "kind": "basement"}
        self.assertEqual(self.of(VILLA, "مع قبو", fact), [("قبو", "لا يوجد", "asked")])
        below = copy.deepcopy(VILLA)
        below["levels"].insert(0, {**below["levels"][0], "id": "B1", "name": "القبو", "elevation": -3.2})
        row = next(r for r in start(stored=read("مع قبو", fact))["requirements"] if r["label"] == "قبو")
        self.assertEqual([BC._measured(m, row, set(), "مع قبو")[0] for m in (VILLA, below)], ["mismatch", "note"])

    def test_what_holds_people_is_looked_for(self):
        """«المصلى يكفي 250»: how many it holds is not measured, and a plan with no prayer hall holds none."""
        fact = {"quote": "المصلى يكفي 250 شخص", "kind": "capacity", "role": "prayer", "value": 250}
        self.assertEqual(self.of(VILLA, "المصلى يكفي 250 شخص", fact), [("سعة المصلى 250", "لا يوجد", "asked")])

    def test_a_room_called_by_his_own_words_is_looked_for_as_the_one_it_is(self):
        """«غرفة للغسيل» under no role is a laundry all the same; «مغسلة أموات» is not."""
        other = lambda quote, kind="rooms", **more: (quote, {"quote": quote, "kind": kind, "role": "other", "name": quote, **more})
        self.assertEqual(self.drawn(self.STORE, *other("غرفة للغسيل")), [("لا يوجد", "asked")])
        self.assertEqual(self.drawn(self.STORE, *other("غرفة غسيل وكوي", "element")), [("لا يوجد", "asked")])
        self.assertEqual(self.of(self.STORE, *other("مغسلة أموات")), [])

    def test_a_size_of_a_hall_no_measure_finds_by_name_is_kept_by_some_room(self):
        hall = lambda w, d: ("صالة عرض %d × %d" % (w, d), {"quote": "صالة عرض %d × %d" % (w, d), "kind": "room_size", "role": "showroom", "w": w, "d": d})
        self.assertEqual(self.drawn(self.STORE, *hall(70, 40)), [("أكبر فراغ 60 × 40 م", "asked")])
        self.assertEqual(self.drawn(self.STORE, *hall(40, 60)), [])

    def test_homes_called_by_another_name_are_counted_as_homes(self):
        rooms = lambda n: ("%d استوديوهات" % n, {"quote": "%d استوديوهات" % n, "kind": "rooms", "role": "studio", "value": n})
        self.assertEqual(self.drawn(self.FLATS, *rooms(3)), [])
        self.assertEqual(self.drawn(self.FLATS, *rooms(5)), [("3", "asked")])

    def test_storeys_named_beside_something_unclear_are_the_least_of_the_building(self):
        words = "اربع ادوار متكررة والارضي مواقف"
        said = [x for x in self.of(VILLA, words, {"quote": words, "kind": "unclear", "about": "rooms"}) if "أدوار" in x[0]]
        self.assertEqual([x[1:] for x in said], [("دوران", "asked")])

    def test_a_thing_acs_does_not_draw_is_named_by_its_line(self):
        """«بارتفاع دورين» is his whole quote: that ACS draws no such space is said all the same."""
        rid, _ = self.saved(start(stored=read("استقبال بارتفاع دورين", {"quote": "بارتفاع دورين", "kind": "element", "role": "double_height"})))
        self.assertIn("ولا يرسم ACS بعد", self.notes(rid)[0])

    def test_what_is_not_sure_is_still_only_told(self):
        """At the most, about, later: a plan without it may be what he meant."""
        for more in ({"value": 6, "bound": "max"}, {"value": 6, "bound": "about"}):
            words = "6 غرف نوم على الأكثر" if more["bound"] == "max" else "حوالي 6 غرف نوم"
            self.assertEqual(self.of(self.STORE, words + " في كل شقة", {"quote": words, "kind": "rooms", "role": "bedroom", **more,
                                                                        "scope": {"quote": "في كل شقة", "is": "flat"}}), [])
        self.assertEqual(self.of(VILLA, "مصعد لاحقًا", {"quote": "مصعد لاحقًا", "kind": "element", "role": "lift", "when": "later"}), [])

    def test_a_thing_acs_does_not_draw_is_said_beside_the_line_it_stands_in(self):
        """«مسبح مع شلال»: the pool is looked for, and the waterfall is said to be undrawn."""
        words = "مسبح مع شلال واستقبال بارتفاع دورين"
        facts = {"quote": "مسبح مع شلال", "kind": "element", "role": "pool"}, {"quote": "استقبال بارتفاع دورين", "kind": "rooms", "role": "reception"}
        rid, job = self.saved(start(stored=read(words, *facts)))
        self.assertEqual(self.stops(rid), {"read-4": "asked"})
        self.assertEqual(len(self.notes(rid, ("read-4-beside", "read-5-beside"))), 2)
        labels = [card["label"] for card in DW.not_done_items(job)]
        self.assertTrue(any("شلال" in label for label in labels), labels)

    def test_flats_beside_a_villa_are_still_looked_for(self):
        """The notes of a villa with flats rest on the number of flats; a line only told has it as well."""
        rows = FACTS.start_rows(*(2 * ("فيلا مع شقتين للإيجار في الملحق",)), FACTS.settled("فيلا مع شقتين للإيجار في الملحق", parsed(dict(
            REPLY, type_quote="فيلا", facts=[{"quote": "شقتين", "kind": "flats", "value": 2, "scope": {"quote": "في الملحق", "is": "annex"}}]))))
        self.assertEqual(PL.villa_units("فيلا مع شقتين للإيجار في الملحق", rows)["flats"], 2)


class Edited(Differences):
    """A written edit takes the place of what the list said of the same thing, whichever way the list wrote it."""

    def after(self, words, facts, ask, changes=None):
        """[(label, expected, whose)] of the rows of a room or a thing after the edit ``ask``, and its changes."""
        command = start(changes, stored=read(words, *facts))
        model = D.normalise_building(copy.deepcopy(VILLA))
        _, rows, said_so = BC.follow_chat_request(model, model, command["brief"], command["requirements"], ask)
        self.assertTrue(BC.read_by_ai(rows))
        return [(r["label"], r["expected"], r["source_id"]) for r in rows if r["id"] not in ("read-1", "read-2", "read-3")], [x[0] for x in said_so]

    def test_a_room_removed_in_writing_is_not_demanded_any_more(self):
        """Each room and thing the list can ask for, by its name."""
        for role, name, ask in (("maid_room", "غرفة خادمة", "احذف غرفة الخادمة"), ("majlis", "مجلس", "بدون مجلس"), ("dining", "غرفة طعام", "احذف غرفة الطعام"),
                                ("laundry", "غرفة غسيل", "احذف غرفة الغسيل"), ("driver_room", "غرفة سائق", "احذف غرفة السائق"),
                                ("gym", "صالة رياضة", "احذف صالة الرياضة"), ("pool", "مسبح", "احذف المسبح"), ("lift", "مصعد", "احذف المصعد")):
            fact = {"quote": name, "kind": "rooms" if FACTS.ROLES[role]["room"] else "element", "role": role}
            for more in ({}, storey(0, "في الأرضي"), {"value": 2, "bound": "max"}):
                with self.subTest(role=role, more=more):
                    words = name + " في الأرضي" * bool("scope" in more) + " 2 على الأكثر" * bool("bound" in more)
                    rows, said_so = self.after(words, [{**fact, **more}], ask)
                    self.assertEqual([(n, who) for _, n, who in rows], [(0, "chat:edit")], rows)
                    self.assertEqual(len(said_so), 1)

    def test_every_line_of_the_room_goes_with_it(self):
        facts = [{"quote": "مجلس رجال", "kind": "rooms", "role": "majlis_men"}, {"quote": "مجلس نساء", "kind": "rooms", "role": "majlis_women"},
                 {"quote": "مسبح", "kind": "element", "role": "pool"}]
        rows, _ = self.after("مجلس رجال ومجلس نساء ومسبح", facts, "بدون مجلس")
        self.assertEqual([(n, who) for _, n, who in rows], [(0, "chat:edit"), (1, "brief:read")])
        self.assertEqual(rows[1][0], "مسبح")

    def test_a_room_added_in_writing_takes_its_refusal_away(self):
        """Refused in his words, pressed away on the list, or refused only for later: the newer word is that he wants it."""
        no = {"quote": "بدون غرفة طعام", "kind": "rooms", "role": "dining", "state": "ruled_out"}
        want = {"quote": "غرفة طعام", "kind": "rooms", "role": "dining"}
        for words, fact, changes in (("بدون غرفة طعام", no, None), ("غرفة طعام", want, {"4": {"state": "ruled_out"}})):
            with self.subTest(words=words, changes=changes):
                rows, _ = self.after(words, [fact], "أضف غرفة طعام", changes)
                self.assertEqual([(n, who) for _, n, who in rows], [(1, "chat:edit")], rows)
        # Refused in the first storey alone, and added: the refusal there stands, unless he names that storey.
        words = "بدون غرفة طعام في الدور الأول"
        there = {**no, "quote": words, **storey(1, "في الدور الأول")}
        rows, _ = self.after(words, [there], "أضف غرفة طعام")
        self.assertEqual([(n, who) for _, n, who in rows], [(0, "brief:read"), (1, "chat:edit")])
        rows, _ = self.after(words, [there], "أضف غرفة طعام في الدور الأول")
        self.assertNotIn((0, "brief:read"), [(n, who) for _, n, who in rows])

    def test_a_line_that_was_only_told_gives_way_to_the_same_room_alone(self):
        facts = [{"quote": "مسبحين على الأكثر", "kind": "element", "role": "pool", "value": 2, "bound": "max"}, {"quote": "مصعدين على الأكثر", "kind": "element", "role": "lift", "value": 2, "bound": "max"}]
        rows, _ = self.after("مسبحين على الأكثر ومصعدين على الأكثر", facts, "أضف مسبح")
        self.assertEqual([(label, who) for label, _, who in rows], [("مصعدان على الأكثر", "brief:read"), ("مسبح", "chat:edit")])


class LeftOpen(Differences):
    """A question he left open starts the design all the same, and its plan is held against his words: a difference is asked
    about once. Before, nothing of it was said again, and a plan of two storeys passed for «أربعة أدوار»."""
    FOUR = "فيلا أربعة أدوار على أرض 18 في 28 متر"

    def four(self, **more):
        reply = dict(REPLY, facts=[{"quote": "أربعة أدوار", "kind": "unclear", "about": "storeys"}, REPLY["facts"][1]])
        return start(stored=kept(self.FOUR, reply), **more)

    def test_a_number_he_was_asked_about_is_asked_once_more_after_the_design(self):
        command = self.four()
        self.assertEqual(command["doubts"]["said"], ["كتبتَ «أربعة أدوار». ما المقصود؟"])
        rid, _ = self.saved(command)
        line, = S.view(self.store, PROJECT, ACTOR)["differences"]
        self.assertEqual((line["said"], line["understood"], line["drawn"], self.stops(rid)), (self.FOUR, "4 أدوار", "دوران", {"read-1": "asked"}))
        self.assertEqual(self.code(self.approve, rid), "UNMET_ACKNOWLEDGEMENT_REQUIRED")
        self.assertTrue(self.approve(rid, [line["key"]])["approval"])

    def test_a_plan_that_does_what_his_words_say_asks_nothing(self):
        words = "دورين فيها 3 غرف"
        facts = {"quote": "دورين", "kind": "unclear", "about": "storeys"}
        self.assertEqual(self.shown(start(stored=kept("فيلا " + words, dict(REPLY, facts=[facts])))), [])

    def test_one_or_two_storeys_is_two_at_the_most(self):
        """«اللي تشوفونه» leaves the choice to us, inside what he said; three storeys are not inside it."""
        for words, more in (("دور أو دورين", {"kind": "unclear", "about": "storeys"}), ("دور أو دورين، اللي تشوفونه", {"kind": "storeys", "when": "you_choose"})):
            for building, shown in ((VILLA, []), (AtLeast.FLATS, [("دوران على الأكثر (الأرضي والأول)", "3 أدوار", "asked")])):
                with self.subTest(words, storeys=len(building["floors"])):
                    self.setUp()
                    self.assertEqual(self.shown(start(stored=kept("مبنى " + words, dict(REPLY, building_type=None, type_quote="", facts=[dict(quote=words, **more)]))), building), shown)
        for words, most in (("ثلاثة أدوار أو أربعة", 4), ("دور أو دورين فيها 4 غرف", 2)):
            with self.subTest(words):
                stored = kept(words, dict(REPLY, building_type=None, type_quote="", facts=[{"quote": words, "kind": "unclear", "about": "storeys"}]))
                line, = FACTS.start_rows(words, words, settle(stored))
                self.assertEqual((line["metric"], line["expected"]), (BC.LEVEL_MAX_METRIC, most))

    def test_what_is_ours_to_choose_keeps_to_its_limit(self):
        shops = {"quote": "محلين على الأقل والباقي عليكم", "kind": "rooms", "role": "shop", "value": 2, "when": "you_choose"}
        (said, _, how), = self.shown(start(stored=read(shops["quote"], dict(shops, bound="min"))))
        self.assertEqual((said, how), ("محلان على الأقل", "asked"))
        self.setUp()
        self.assertEqual(self.shown(start(stored=read("محلين أو اللي تشوفونه", dict(shops, quote="محلين أو اللي تشوفونه")))), [], "no limit, nothing to ask")

    def test_wanted_or_refused_is_asked_whatever_the_plan_does(self):
        """The reading says that he wants it, his words beside it say no. He is never left without a word."""
        for role, kind, words, said in (("pool", "element", "ومسبح ما نبيه", "مسبح"), ("dining", "rooms", "وغرفة طعام ما نبيها", "بلا غرفة طعام")):
            with self.subTest(role=role):
                self.setUp()
                stored = read(words, {"quote": words.split(" ما")[0], "kind": kind, "role": role, "state": "asked"})
                question, = FACTS.check(stored["brief"], stored["reply"])["questions"]
                self.assertEqual(question["why"], "G4")
                one, = self.shown(start(stored=stored))
                self.assertEqual((one[0], one[2]), (said, "asked"))

    def test_words_with_nothing_to_compare_are_told(self):
        words = "كل واحد من العيال له غرفه"
        rid, _ = self.saved(start(stored=read(words, {"quote": words, "kind": "unclear", "about": "rooms"})))
        note, = self.notes(rid)
        self.assertTrue(note.startswith("كتبتَ «%s»، ولم يتضح لنا المقصود" % words), note)
        self.assertEqual(self.stops(rid), {})

    def test_what_is_not_in_his_words_is_no_requirement(self):
        """«لم نجد في وصفك جملة تقول: مطبخ خارجي»، left open: he never said it, so nothing is asked of the plan for it."""
        command = start(stored=read("ومجلس", {"quote": "مطبخ خارجي", "kind": "rooms", "role": "outdoor_kitchen"}))
        self.assertEqual((row(command, 4), len(command["doubts"]["said"])), (None, 1))


def settle(stored, answers=None, changes=None):
    return FACTS.settled(stored["brief"], stored["reply"], None, answers, changes)


class Said(unittest.TestCase):
    """What the designer is told of each line he settled is what he did to it: no more, and not without its place."""

    def test_a_refusal_keeps_the_place_of_its_line(self):
        """A bathroom of the first storey, bedrooms of each flat, parking of each flat: refused there, and nowhere else."""
        flat = {"scope": {"quote": "في كل شقة", "is": "flat"}}
        for words, fact, told in (
                ("حمام في الدور الأول", {"kind": "rooms", "role": "bathroom", **storey(1, "في الدور الأول")}, "بلا حمام في الدور الأول"),
                ("مجلس في الدور الأرضي", {"kind": "rooms", "role": "majlis", **storey(0, "في الدور الأرضي")}, "بلا مجلس في الدور الأرضي"),
                ("3 غرف نوم في كل شقة", {"kind": "rooms", "role": "bedroom", "value": 3, **flat}, "بلا غرفة نوم في كل شقة"),
                ("مجلس في مبنى أ", {"kind": "rooms", "role": "majlis", "only": "مبنى أ"}, "بلا مجلس في مبنى أ"),
                ("غرفة غسيل", {"kind": "rooms", "role": "laundry"}, "بلا غرفة غسيل")):
            with self.subTest(words=words):
                found = settle(read(words, {"quote": words, **fact}), changes={4: {"state": "ruled_out"}})
                self.assertEqual([x["text"] for x in found["said"]], ["تصحيح مني: " + told])
        rows = start({"4": {"state": "ruled_out"}}, stored=read("حمام في الدور الأول", {"quote": "حمام في الدور الأول", "kind": "rooms",
                                                                                        "role": "bathroom", **storey(1, "في الدور الأول")}))
        self.assertEqual((row(rows, 4)["level"], row(rows, 4)["expected"], row(rows, 4)["family"]), (1, 0, "bathroom"))

    def test_his_no_is_told_and_his_words_stay_open(self):
        """«وفهمنا: غرفتا نوم. هل هذا صحيح؟» — «لا». The same when the question quotes more than the line: «مصعد مستقبلا»."""
        for written, quote, fact, understood in (("مع 3 أجنحة", "3 أجنحة", {"kind": "rooms", "role": "bedroom", "value": 2}, "غرفتا نوم"),
                                                 ("مصعد مستقبلا", "مصعد", {"kind": "element", "role": "lift"}, "مصعد")):
            with self.subTest(written=written):
                stored = read(written, {"quote": quote, **fact})
                question, = FACTS.check(stored["brief"], stored["reply"])["questions"]
                self.assertEqual((question["n"], [c["code"] for c in question["choices"]]), (4, ["yes", "no"]))
                command, words = start(answers={"4": "no"}, stored=stored), question["quote"]
                self.assertEqual(command["doubts"]["held"], ["لا أقصد: %s (في قولي «%s»)" % (understood, words)])
                self.assertIn(command["doubts"]["held"][0], command["brief"].split("\n"))
                self.assertEqual(command["doubts"]["said"], ["«%s»" % words], "what he did mean is still to be settled")
                left = row(command, 4)
                self.assertEqual((left["told"], left["open"], left["evidence"]), (True, True, words), "and it is said after the design")

    def test_no_to_a_line_that_is_not_his_takes_nothing_he_said_away(self):
        facts = [{"quote": "غرفة سينما", "kind": "rooms", "role": "cinema"}, {"quote": "مطبخ خارجي", "kind": "rooms", "role": "outdoor_kitchen"}]
        found = settle(read("وغرفة سينما", *facts), {5: "no"})
        self.assertEqual([x["text"] for x in found["said"]], ["لا أقصد: مطبخ خارجي"])
        self.assertEqual(found["left"], [])
        # The same name invented once more: the line he did write is not spoken against.
        found = settle(read("وغرفة سينما", facts[0], {**facts[0], "quote": "صالة أفلام"}), {5: "no"})
        self.assertEqual((found["said"], [x["n"] for x in found["lines"]]), ([], [1, 2, 3, 4]))

    def test_of_two_lines_with_the_same_text_the_sentence_says_which(self):
        words = "محل للحلاقة ومحل للورد"
        facts = [{"quote": "محل للحلاقة", "kind": "rooms", "role": "shop"}, {"quote": "محل للورد", "kind": "rooms", "role": "shop"}]
        said_of = lambda changes, *more: [x["text"] for x in settle(read(words, *(more or facts)), changes=changes)["said"]]
        self.assertEqual(said_of({5: {"drop": True}}), ["لا أقصد: محل (في قولي «محل للورد»)"])
        self.assertEqual(said_of({4: {"value": 2}}), ["تصحيح مني: محلان (في قولي «محل للحلاقة»)"])
        self.assertEqual(said_of({4: {"drop": True}, 5: {"drop": True}}), ["لا أقصد: محل", "لا أقصد: محل"])
        twice = [{"quote": "محل", "kind": "rooms", "role": "shop"}] * 2
        self.assertEqual(said_of({5: {"drop": True}}, *twice), ["لا أقصد: محل (في قولي «محل» في المرة 2)"])

    def test_one_block_says_nothing_of_another(self):
        """The office of block «أ» is refused; the office of block «ب» is another office, and a question of neither."""
        words = "مكتب في مبنى أ ومكتب في مبنى ب"
        facts = [{"quote": "مكتب في مبنى " + x, "kind": "rooms", "role": "office", "only": "مبنى " + x} for x in "أب"]
        found = settle(read(words, *facts), changes={4: {"state": "ruled_out"}})
        self.assertEqual(([q["text"] for q in found["questions"]], [x["state"] for x in found["lines"]]), ([], ["read"] * 5))
        # Refused everywhere, the office of a block is asked about.
        facts[0] = {"quote": "مكتب", "kind": "rooms", "role": "office"}
        found = settle(read(words, *facts), changes={4: {"state": "ruled_out"}})
        self.assertEqual([(q["n"], q["why"]) for q in found["questions"]], [(5, "G7")])

    def test_his_number_over_the_total_he_wrote_is_asked_about(self):
        """He counts 6 bedrooms on the list; «المجموع 5 غرف نوم» still stands. Both can not hold."""
        words = "المجموع 5 غرف نوم"
        total = {"quote": words, "kind": "rooms", "role": "bedroom", "value": 5, "scope": {"quote": "المجموع", "is": "building"}}
        stored = read(words, total)
        self.assertEqual(settle(stored)["questions"], [], "four of five are no contradiction")
        for changes, asks in (({3: {"value": 6}}, 4), ({4: {"value": 3}}, 3), ({3: {"value": 5}}, None), ({4: {"value": 8}}, None), ({3: {"value": 2}}, None)):
            with self.subTest(changes=changes):
                found = settle(stored, changes=changes)
                self.assertEqual([(q["n"], q["why"]) for q in found["questions"]], [(asks, "G7")] if asks else [])

    def test_a_wish_acs_does_not_draw_is_said_after_the_design(self):
        """«الأرض منحدرة»: the card says what is drawn instead, as it does without the list."""
        words = "الأرض منحدرة"
        command = start(stored=read(words, {"quote": words, "kind": "wish"}))
        today = [r for r in BC.extract(words) if r["metric"] == BC.FEATURE_METRIC]
        found = row(command, 4)
        self.assertEqual([(r["expected"], r["label"], r["shown"]) for r in today], [(found["expected"], found["label"], found["shown"])])
        self.assertEqual((found["metric"], found["source_id"], found["evidence"]), (BC.FEATURE_METRIC, "brief:read", words))


def boxed(text, *values):
    """(the description with his boxes' lines, their rows) as the page sends them."""
    names = {"site_width_m": "عرض الأرض", "site_depth_m": "عمق الأرض", "level_count": "عدد الأدوار"}
    rows = []
    for metric, value in values:
        line = "%s: %d" % (names[metric], value)
        text += "\n" + line
        rows.append({"id": "box-" + metric, "metric": metric, "expected": value, "source": "requested", "source_id": "brief:form", "confirmed": True,
                     "evidence": line, "source_span": {"start": len(text) - len(line), "end": len(text)}})
    return text, rows


def list_of(text, *facts, answers=None, changes=None, kind=None, quote=""):
    """(the reading, its lines by number, its groups by title) of an invented text."""
    stored = kept(text, dict(REPLY, building_type=kind, type_quote=quote, facts=list(facts)))
    found = settle(stored, answers, changes)
    found["questions"] = [q for q in found["questions"] if q["why"] != "type_unknown"]      # a few words of a description name no building
    return found, listed(found), {g["title"]: [x["text"] for x in g["lines"]] for g in FACTS.lines(found)}


class Words(Differences):
    """What the list says to a customer: never «one» of what he gave no number of, no line like a program's, nothing twice."""

    def test_several_without_a_number_are_never_one(self):
        ground = {"scope": {"quote": "في الأرضي", "is": "storey:0"}}
        for text, fact, said in (("محلات في الأرضي", dict(quote="محلات", kind="rooms", role="shop", **ground), "محلات في الدور الأرضي"),
                                 ("ومواقف قدام", dict(quote="ومواقف قدام", kind="parking"), "مواقف سيارات"),
                                 ("والسيارات توقف قدام", dict(quote="والسيارات توقف قدام", kind="parking"), "موقف سيارات"),
                                 ("مكاتب فوق", dict(quote="مكاتب فوق", kind="rooms", role="office"), "مكاتب"),
                                 ("كل دور شقق", dict(quote="شقق", kind="flats", scope={"quote": "كل دور", "is": "floor"}), "شقق في كل دور"),
                                 ("أوض للعيال", dict(quote="أوض للعيال", kind="rooms", role="bedroom"), "غرف نوم"),
                                 ("كل فصل بحمامه", dict(quote="كل فصل بحمامه", kind="rooms", role="bathroom"), "حمام («كل فصل»)")):
            with self.subTest(text):
                found, lines, _ = list_of(text, fact)
                self.assertEqual((lines[1]["text"], lines[1]["value"], lines[1]["min"], found["lines"][0]["state"]), (said, None, 1, "read"))
        for text, role, said in (("ومحل", "shop", "محل"), ("مكتب بين المحلات", "office", "مكتب"), ("حمام للمكاتب", "bathroom", "حمام")):
            with self.subTest(text):
                self.assertEqual([(x["text"], x["value"]) for x in list_of(text, {"quote": text, "kind": "rooms", "role": role})[1].values()], [(said, 1)])
        shops = {"quote": "محلات", "kind": "rooms", "role": "shop"}
        self.assertEqual(list_of("محلات", shops, changes={1: {"value": 3}})[1][1]["text"], "3 محلات", "he may still give the number")

    def test_and_the_plan_without_them_is_not_told_to_lack_one(self):
        for words, fact, said in (("ومحلات", {"kind": "rooms", "role": "shop"}, "محلات"), ("ومواقف", {"kind": "parking"}, "مواقف سيارات"),
                                  ("وأرصفة تحميل", {"kind": "docks"}, "أرصفة تحميل")):
            with self.subTest(words):
                self.setUp()
                rid, _ = self.saved(start(stored=read(words, dict(fact, quote=words))))
                issue, = [x["message"] for x in self.ws().review(rid)["issues"] if x.get("requirement_id") == "read-4"]
                self.assertIn("«%s»" % said, issue)
                self.assertNotRegex(issue.split("صحّح")[0], r"\d")
                self.assertEqual(self.stops(rid), {"read-4": "asked"})
        self.assertEqual(AtLeast.drawn(self, AtLeast.STORE, "وأرصفة تحميل", {"quote": "وأرصفة تحميل", "kind": "docks"}), [], "the store has four")

    of = AtLeast.of

    def test_no_line_reads_like_a_program_s(self):
        for text, fact, said in (("ممر عرضه مترين", {"kind": "room_size", "role": "corridor", "w": 2}, "مقاس الممر: «ممر عرضه مترين»"),
                                 ("أربع دشات", {"kind": "element", "role": "other", "name": "دشات", "value": 4}, "أربع دشات"),
                                 ("مختبرين", {"kind": "rooms", "role": "lab", "value": 2}, "مختبران"),
                                 ("عددنا 45 موظف", {"kind": "capacity", "role": "other", "name": "موظف", "value": 45}, "السعة 45 («موظف»)"),
                                 ("أربعة محلات على كيفكم", {"kind": "rooms", "role": "shop", "value": 4, "when": "you_choose"}, "تركتَ لنا: 4 محلات"),
                                 ("دون أي باب بين البيتين", {"kind": "element", "role": "other", "name": "دون أي باب بين البيتين", "state": "ruled_out"}, "دون أي باب بين البيتين"),
                                 ("المجلس 5 في 7", {"kind": "room_size", "role": "majlis", "w": 5, "d": 7}, "المجلس 5 × 7 م من الداخل"),
                                 ("كل شقة لها موقف واحد", {"kind": "parking", "value": 1, "scope": {"quote": "كل شقة", "is": "flat"}}, "موقف سيارة واحد لكل شقة"),
                                 ("والدور الثاني مفتوح", {"kind": "storeys", "ground": 1, "above": 2, "bound": "min"}, "3 أدوار على الأقل")):
            with self.subTest(text):
                self.assertEqual(list_of(text, dict({"quote": text}, **fact))[0]["lines"][0]["text"], said)

    def test_a_bare_above_is_never_told_as_each_storey(self):
        above, ground = lambda quote: {"scope": {"quote": quote, "is": "upper"}}, lambda n: {"quote": "%d أدوار" % n, "kind": "storeys", "total": n}
        beds = lambda quote, **more: dict({"quote": "4 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 4}, **above(quote), **more)
        hall = lambda quote, **more: dict({"quote": "وصالة", "kind": "rooms", "role": "living"}, **above(quote), **more)
        tried = lambda text, n, fact: [(x["text"], x["state"]) for x in list_of(("%d " % n if n else "") + text, *([ground(n)] if n else []), fact)[0]["lines"][bool(n):]]
        for text, n, fact, said in (("أدوار، 4 غرف نوم فوق", 2, beds("فوق"), ("4 غرف نوم في الدور الأول", "read")),
                                    ("أدوار، 4 غرف نوم في الأعلى", 2, beds("في الأعلى"), ("4 غرف نوم في الدور الأول", "read")),
                                    ("أدوار، وصالة فوق", 4, hall("فوق"), ("صالة («فوق»)", "read")),
                                    ("4 غرف نوم فوق", None, beds("فوق"), ("4 غرف نوم («فوق»)", "read")),
                                    ("أدوار، 4 غرف نوم في كل دور فوق", 4, beds("في كل دور فوق"), ("4 غرف نوم في كل دور فوق الأرضي", "read")),
                                    ("أدوار، كل دور 4 غرف نوم فوق", 4, beds("فوق"), ("4 غرف نوم في كل دور فوق الأرضي", "read")),
                                    ("أدوار، 4 غرف نوم في المتكرر", 4, beds("في المتكرر"), ("4 غرف نوم في كل دور فوق الأرضي", "read"))):
            with self.subTest(text, storeys=n):
                self.assertEqual(tried(text, n, fact), [said])
        # Several things, in a building of several storeys above: in each, or in all? He is asked, and his answer stands.
        text, facts = "4 أدوار، 4 غرف نوم فوق", (ground(4), beds("فوق"))
        found, _, _ = list_of(text, *facts)
        asked, = found["questions"]
        self.assertEqual(([c["code"] for c in asked["choices"]], found["lines"][1]["state"]), (["upper", "above"], "ask"))
        for code, said in (("upper", "4 غرف نوم في كل دور فوق الأرضي"), ("above", "4 غرف نوم فوق الأرضي بالمجموع")):
            self.assertEqual([(x["text"], x["state"]) for x in list_of(text, *facts, answers={2: code})[0]["lines"][1:]], [(said, "read")])
        # A refusal is of every storey there; of one storey nothing stands above, and he is asked which he means.
        no = {"quote": "بدون صالة", "state": "ruled_out"}
        self.assertEqual(tried("أدوار، بدون صالة فوق", 4, dict(hall("فوق"), **no)), [("بلا صالة في كل دور فوق الأرضي", "read")])
        self.assertEqual(tried("أدوار، بدون صالة فوق", 1, dict(hall("فوق"), **no)), [("بلا صالة في كل دور فوق الأرضي", "read")])
        found, _, _ = list_of("1 أدوار، وصالة فوق", ground(1), hall("فوق"))
        self.assertEqual([(q["why"], [c["text"] for c in q["choices"]]) for q in found["questions"]], [("G7", ["1 أدوار", "وصالة فوق"])])

    def test_what_each_one_has_is_never_told_as_one(self):
        bath = lambda quote, **more: dict({"quote": quote, "kind": "rooms", "role": "bathroom"}, **more)
        floor = {"scope": {"quote": "كل دور", "is": "floor"}}
        for text, fact, said in (("كل دور مكتبين وكل مكتب له حمامه", bath("وكل مكتب له حمامه", **floor), "حمام في كل دور («كل مكتب»)"),
                                 ("كل دور مكتبين وكل مكتب له حمامه", bath("كل دور مكتبين وكل مكتب له حمامه", **floor), "حمام في كل دور («كل مكتب»)"),
                                 ("كل واحد له غرفة بحمامها", bath("غرفة بحمامها"), "حمام («كل واحد»)"),
                                 ("أربع غرف كل غرفتين بينهم حمام", bath("بينهم حمام"), "حمام («كل غرفتين»)")):
            with self.subTest(text):
                found, lines, _ = list_of(text, fact)
                self.assertEqual((found["lines"][0]["text"], lines[1]["value"]), (said, None))
        for text, fact, said in (("غرفة نوم رئيسية بحمامها", bath("بحمامها"), "حمام"), ("وفي كل دور حمام واحد", bath("حمام واحد", value=1, **floor), "حمام واحد في كل دور"),
                                 ("وفي كل دور حمام", bath("حمام", **floor), "حمام في كل دور"), ("كل شي على ذوقكم، وحمام للضيوف", bath("وحمام للضيوف"), "حمام")):
            with self.subTest(text):
                self.assertEqual(list_of(text, fact)[1][1]["text"], said)

    def test_all_that_each_one_has_is_of_each_one(self):
        """«كل محل له حمام ومستودع صغير»: the store is of each shop as well, and so are a number, a flat and a stall; what is of them all is not."""
        room = lambda quote, role, **more: dict({"quote": quote, "kind": "rooms", "role": role}, **more)
        for text, fact, said, number in (
                ("كل محل له حمام ومستودع صغير", room("ومستودع صغير", "store"), "مخزن («كل محل»)", None),
                ("كل قسم فيه مجلس وصالة وغرفتين نوم ومطبخ", room("ومطبخ", "kitchen"), "مطبخ («كل قسم»)", None),
                ("كل قسم فيه حمامين", room("حمامين", "bathroom", value=2), "حمامان («كل قسم»)", 2),
                ("حمامين لكل قسم", room("حمامين لكل قسم", "bathroom", value=2), "حمامان («لكل قسم»)", 2),
                ("كل واحد له شقة وموقف", {"quote": "شقة", "kind": "flats"}, "شقة («كل واحد»)", None),
                ("كل واحد له شقة وموقف", {"quote": "وموقف", "kind": "parking"}, "موقف سيارات («كل واحد»)", None),
                ("لكل محل حمام ومستودع", room("ومستودع", "store"), "مخزن («لكل محل»)", None),
                ("كل معرض يكون فيه مكتب وحمامين", room("وحمامين", "bathroom", value=2), "حمامان («كل معرض»)", 2),
                ("كل واحد من الأولاد له غرفة وحمام", room("وحمام", "bathroom"), "حمام («كل واحد»)", None),
                ("كل الوحدات فيها حمام ومطبخ", room("ومطبخ", "kitchen"), "مطبخ («كل الوحدات»)", None),
                # Not of each one: a thing for all of them, one in another sentence or above, one of somebody else, a number that is the total.
                ("موقف لكل محل تجاري ومصلى", room("ومصلى", "prayer"), "مصلى", None),
                ("حمام لكل مكتب كبير ومطبخ", room("ومطبخ", "kitchen"), "مطبخ", 1),
                ("لكل محل مدخل من الشارع وحمامين للزوار", room("وحمامين للزوار", "bathroom", value=2), "حمامان", 2),
                ("كل محل له حمام ومصلى مشترك", room("ومصلى مشترك", "prayer"), "مصلى", None),
                ("كل محل له حمام، ومواقف قدام", {"quote": "ومواقف قدام", "kind": "parking"}, "مواقف سيارات", None),
                ("كل محل له حمام وفوقه 3 مكاتب", room("3 مكاتب", "office", value=3), "3 مكاتب", 3),
                ("كل غرفة بحمامها والسواق غرفته عند الباب", room("والسواق غرفته", "driver_room"), "غرفة سائق", 1),
                ("4 غرف نوم كل غرفة بحمامها وصالتين ومجلس", room("وصالتين", "living", value=2), "صالتان", 2),
                ("4 غرف نوم كل غرفة بحمامها وصالتين ومجلس", room("ومجلس", "majlis"), "مجلس", 1),
                ("كل غرفة فيها حمام ومسبح", {"quote": "ومسبح", "kind": "element", "role": "pool"}, "مسبح", None),
                ("كل البيت فيه 3 حمامات", room("3 حمامات", "bathroom", value=3), "3 حمامات", 3),
                ("كل المساحة لها 6 مواقف", {"quote": "6 مواقف", "kind": "parking", "value": 6}, "6 مواقف سيارات", 6),
                ("عيالي الأربعة، كل واحد له حجرة", room("عيالي الأربعة، كل واحد له حجرة", "bedroom", value=4), "4 غرف نوم", 4),
                ("صالة كبيرة تجمع كل العائلة ومجلس رجال", room("ومجلس رجال", "majlis_men"), "مجلس رجال", 1),
                ("5 غرف نوم لكل العيال", room("5 غرف نوم لكل العيال", "bedroom", value=5), "5 غرف نوم", 5)):
            with self.subTest(text, thing=said):
                line = list_of(text, fact)[1][1]
                self.assertEqual(line["text"], said)
                if number is not None:
                    self.assertEqual(line["value"], number)

    def test_his_answer_ends_the_doubt_of_each(self):
        """«كل غرفة بحمامها و4 مواقف»: once he says the stalls are the whole building's, no line and no sentence says «كل غرفة» of them."""
        for thing, fact, one in (("4 مواقف سيارات", {"kind": "parking", "value": 4}, "4 مواقف سيارات"), ("غرفة ملابس", {"kind": "rooms", "role": "dressing"}, "غرفة ملابس")):
            text = "فيلا 4 غرف نوم كل غرفة بحمامها و%s" % thing
            asked, = list_of(text, {"quote": thing, **fact})[0]["questions"]
            self.assertEqual([c["code"] for c in asked["choices"]], ["room", "building"])
            for code, line, told in (("building", one, "%s، للمبنى كله" % one), ("room", "%s لكل غرفة" % one, "%s لكل غرفة" % one)):
                with self.subTest(thing, answer=code):
                    found, lines, _ = list_of(text, {"quote": thing, **fact}, answers={asked["n"]: code})
                    self.assertEqual((lines[1]["text"], [x["text"] for x in found["said"]]), (line, ["توضيح مني: " + told]))

    def test_the_storeys_above_together_or_each(self):
        """«والادوار العلوية ست شقق»: six in all or in each? He is asked where there are several, and both answers are true to «فوق»."""
        storeys = lambda n: {"quote": "%d أدوار" % n, "kind": "storeys", "total": n}
        flats = lambda quote: {"quote": "6 شقق", "kind": "flats", "value": 6, "scope": {"quote": quote, "is": "upper"}}
        for where in ("والأدوار العلوية", "والأدوار اللي فوق", "وباقي الأدوار", "واللي فوقه", "وفوق"):
            with self.subTest(where):
                text = "4 أدوار، الأرضي مواقف %s 6 شقق" % where
                found, _, _ = list_of(text, storeys(4), flats(where))
                asked, = found["questions"]
                self.assertEqual((asked["text"], [c["code"] for c in asked["choices"]]),
                                 ("كتبتَ «%s 6 شقق». هل هذا العدد لكل دور فوق الأرضي، أم هو المجموع فوق الأرضي؟" % where, ["upper", "above"]))
                self.assertEqual(list_of(text, storeys(4), flats(where), answers={2: "above"})[1][2]["text"], "6 شقق فوق الأرضي بالمجموع")
        for where in ("وكل دور فوق الأرضي", "والأدوار المتكررة"):
            with self.subTest(where):
                self.assertEqual(list_of("4 أدوار، %s 6 شقق" % where, storeys(4), flats(where))[1][2]["text"], "6 شقق في كل دور فوق الأرضي")

    def test_a_question_between_two_lines_says_where_and_what_goes(self):
        text = "1 أدوار، تحت مجلس، وفوق 4 غرف نوم وصالة"
        above = {"scope": {"quote": "وفوق", "is": "upper"}}
        storeys, beds = {"quote": "1 أدوار", "kind": "storeys", "total": 1}, {"quote": "4 غرف نوم", "kind": "rooms", "role": "bedroom", "value": 4, **above}
        asked, = list_of(text, storeys, beds)[0]["questions"]
        self.assertEqual([c["text"] for c in asked["choices"]], ["1 أدوار", "وفوق 4 غرف نوم"])
        self.assertEqual([c["drops"] for c in asked["choices"]], ["4 غرف نوم في الدور الأول", "دور واحد"])
        asked, = list_of(text, storeys, {"quote": "وصالة", "kind": "rooms", "role": "living", **above})[0]["questions"]
        self.assertEqual(asked["choices"][1]["text"], "وفوق … وصالة")

    def test_above_after_a_number_is_a_place(self):
        """«وصالتين وفوق خمس غرف» is not «two halls or more»."""
        halls = {"quote": "وصالتين", "kind": "rooms", "role": "living", "value": 2}
        self.assertEqual(list_of("تحت مجلس وصالتين وفوق خمس غرف نوم", halls)[0]["lines"][0]["state"], "read")
        self.assertEqual(list_of("مواقف 10 وفوق", {"quote": "مواقف 10", "kind": "parking", "value": 10})[0]["lines"][0]["why"], ["G8"])

    def test_a_refused_kind_is_told_in_his_words(self):
        for text, role, only, said in (("ما نبي غرف نوم صغيرة", "bedroom", "صغيرة", "بلا غرف نوم صغيرة"), ("بدون غرفة خادمة على السطح", "maid_room", "على السطح", "بلا غرفة خادمة على السطح"),
                                       ("بدون صالة طعام مفتوحة", "dining", "مفتوحة", "بلا صالة طعام مفتوحة"), ("بدون دورات مياه مشتركة", "bathroom", "مشتركة", "بلا دورات مياه مشتركة"),
                                       ("بدون درج مكشوف", "stair", "مكشوف", "بلا درج مكشوف"), ("لا نريد درجًا داخليًا", "stair", "داخليًا", "بلا درج داخلي"),
                                       ("بدون مسبح وصالة كبيرة", "living", "كبيرة", "بلا صالة كبيرة"), ("مابي أي مكاتب مقفلة", "office", "مقفلة", "بلا مكاتب مقفلة")):
            with self.subTest(text):
                self.assertEqual(list_of(text, {"quote": text, "kind": "element", "role": role, "state": "ruled_out", "only": only})[1][1]["text"], said)

    def test_a_thing_keeps_the_name_he_gave_it(self):
        for text, role, more, said in (("وبوفيه صغير", "pantry", {}, "بوفيه"), ("وغرفة مؤن", "pantry", {}, "غرفة مؤن"), ("ومطبخ تحضيري", "pantry", {}, "مطبخ تحضيري"),
                                       ("ألعاب للأطفال", "playground", {}, "منطقة ألعاب"), ("ومراجيح", "playground", {}, "مراجيح"), ("وملعب كرة", "playground", {}, "ملعب"),
                                       ("3 ملاعب", "playground", {"value": 3}, "3 ملاعب"), ("لا أريد مكاتب مقفلة", "office", {"state": "ruled_out", "only": "مقفلة"}, "بلا مكاتب مقفلة"),
                                       ("لا أريد مكاتب", "office", {"state": "ruled_out"}, "بلا مكتب"), ("لمكاتب الإدارة", "office", {}, "مكاتب"), ("3 غرف تعقيم", "other", {"name": "غرف تعقيم", "value": 3}, "3 غرف تعقيم")):
            with self.subTest(text):
                self.assertEqual(list_of(text, dict({"quote": text, "kind": "element" if role in ("playground", "other") or "state" in more else "rooms", "role": role}, **more))[1][1]["text"], said)
        text, steamers = "3 غرف تعقيم", {"quote": "3 غرف تعقيم", "kind": "element", "role": "other", "name": "غرف تعقيم", "value": 3}
        self.assertEqual(list_of(text, steamers, changes={1: {"value": 5}})[1][1]["text"], "غرف تعقيم، العدد 5", "his words no longer say the number")

    def test_what_stands_where_nothing_is_any_more_is_asked(self):
        storeys, flats = {"quote": "3 أدوار", "kind": "storeys", "total": 3}, {"quote": "شقتين", "kind": "flats", "value": 2, "scope": {"quote": "في كل دور فوق الأرضي", "is": "upper"}}
        text = "3 أدوار، شقتين في كل دور فوق الأرضي"
        asks = lambda *args, **more: [(q["why"], [c["text"] for c in q["choices"]]) for q in list_of(*args, **more)[0]["questions"]]
        self.assertEqual(asks(text, storeys, flats), [])
        self.assertEqual(asks(text, storeys, flats, changes={1: {"value": 2}}), [])
        self.assertEqual(asks(text, storeys, flats, changes={1: {"value": 1}}), [("G7", ["في كل دور فوق الأرضي", "دور واحد"])])
        cellar, cinema = {"quote": "وقبو", "kind": "basement"}, {"quote": "وسينما", "kind": "rooms", "role": "cinema", "scope": {"quote": "في القبو", "is": "basement"}}
        self.assertEqual(asks("وقبو، وسينما في القبو", cellar, cinema), [])
        self.assertEqual(asks("وقبو، وسينما في القبو", cellar, cinema, changes={1: {"state": "ruled_out"}}), [("G7", ["وسينما في القبو", "بلا قبو"])])
        self.assertEqual(asks("وقبو، وسينما في الأول", cellar, dict(cinema, scope={"quote": "في الأول", "is": "storey:1"}), changes={1: {"state": "ruled_out"}}), [])

    def test_the_type_he_wrote_is_not_asked_about(self):
        storeys = {"quote": "دورين", "kind": "storeys", "total": 2}
        for text, kind, quote, asked in (("عمارة مكاتب دورين", "office", "عمارة مكاتب", 0), ("عمارة تجارية دورين", "commercial", "عمارة تجارية", 0),
                                         ("هالدوبلكس دورين", "villa", "الدوبلكس", 0), ("عمارة شقق دورين", "hotel", "عمارة شقق", 1), ("عمارة سكنية دورين", "office", "عمارة سكنية", 1)):
            with self.subTest(text, kind=kind):
                self.assertEqual(len(list_of(text, storeys, kind=kind, quote=quote)[0]["questions"]), asked)

    def test_the_names_of_the_groups_and_of_what_is_left_out(self):
        text = "عمارة في بيت أهلي مسبح والأولاد ثلاثة وأبي لون أبيض"
        stored = dict(REPLY, building_type="residential", type_quote="عمارة", facts=[{"quote": "وأبي لون أبيض", "kind": "wish"}],
                      not_asked=[{"quote": "في بيت أهلي مسبح", "why": "present_house"}, {"quote": "والأولاد ثلاثة", "why": "people"}])
        groups = {g["title"]: [x["text"] for x in g["lines"]] for g in FACTS.lines(settle(kept(text, stored)))}
        self.assertEqual(groups, {"نوع المبنى": ["عمارة سكنية"], "يصل إلى المصمم كما كتبتَه، ولا نفحصه آليًا": ["وأبي لون أبيض"],
                                  "قرأناه ولم نعدّه طلبًا": ["في بيت أهلي مسبح (وضعك الحالي)", "والأولاد ثلاثة (عن الناس)"]})

    def test_a_number_no_building_has_is_refused(self):
        for words, value, most in (("4 غرف نوم", 4, 200), ("300 غرفة نوم", 300, 600)):
            fact = {"quote": words, "kind": "rooms", "role": "bedroom", "value": value}
            with self.subTest(words):
                self.assertEqual(list_of(words, fact)[1][1]["max"], most)
                self.assertEqual(list_of(words, fact, changes={1: {"value": most}})[1][1]["value"], most)
                with self.assertRaises(FACTS.NotHis):
                    list_of(words, fact, changes={1: {"value": most + 1}})
        storeys = {"quote": "دورين", "kind": "storeys", "total": 2}
        self.assertEqual(list_of("دورين", storeys)[1][1]["max"], 99)

    def test_a_wish_another_line_tells_is_not_listed_twice(self):
        text = "ومسبح صغير داخلي، وديكور هادئ، ومسبح صغير داخلي جنب الصالة"
        pool, wish = {"quote": "ومسبح صغير داخلي", "kind": "element", "role": "pool"}, {"quote": "مسبح صغير", "kind": "wish"}
        rest = {"quote": "وديكور هادئ", "kind": "wish"}, {"quote": "صغير داخلي جنب الصالة", "kind": "wish"}
        title = FACTS.SPEC["titles"]["wishes"]
        self.assertEqual(list_of(text, pool, wish, *rest)[2][title], ["وديكور هادئ", "صغير داخلي جنب الصالة"], "one that says more stays")
        self.assertEqual(list_of(text, pool, wish, *rest, changes={1: {"drop": True}})[2][title], ["مسبح صغير", "وديكور هادئ", "صغير داخلي جنب الصالة"])


class WorthAsking(Differences):
    """A question is only what he can answer, and whose answer changes something. Without one the line stands under
    «نحتاج تأكيدك», and is held no more than before."""
    ASK = "نحتاج تأكيدك"

    def test_what_has_no_answer_is_not_asked(self):
        floor, second = {"scope": {"quote": "كل دور شقة", "is": "flat"}}, {"scope": {"quote": "والثاني", "is": "storey:1"}}
        two = {"quote": "دورين", "kind": "storeys", "total": 2}
        for text, facts in (("أرض على شارعين", [{"quote": "على شارعين", "kind": "street"}]),
                            ("محتارين بين مكتب وغرفة ضيوف", [{"quote": "محتارين بين مكتب وغرفة ضيوف", "kind": "unclear", "about": "rooms"}]),
                            ("الدور الثاني: لا يوجد", [{"quote": "الدور الثاني: لا يوجد", "kind": "unclear", "about": "storeys"}]),
                            ("والدور الثاني بعد سنة", [{"quote": "والدور الثاني بعد سنة", "kind": "unclear", "about": "storeys", "when": "later"}]),
                            ("دور أو دورين", [{"quote": "دور أو دورين", "kind": "unclear", "about": "storeys"}]),
                            ("الضيوف مالهم مدخل لحالهم حاليا", [dict(quote="الضيوف مالهم مدخل لحالهم حاليا", name="الضيوف مالهم مدخل لحالهم حاليا", kind="element", role="other", state="ruled_out")]),
                            ("يعلوه سكن للحارس", [{"quote": "يعلوه سكن للحارس", "kind": "storeys", "above": 1, "bound": "min"}]),
                            ("كل دور شقة مساحتها 200 متر ومجلس", [dict(quote="ومجلس", kind="rooms", role="majlis", **floor)]),
                            ("ديوانيتين ولكل منهما مغاسل", [{"quote": "ولكل منهما مغاسل", "kind": "rooms", "role": "bathroom"}]),
                            ("دورين، الأول مجلس والثاني جيم", [two, dict(quote="جيم", kind="rooms", role="gym", **second)]),
                            ("فيها غرفة كبيرة. مترين في ثلاثة", [{"quote": "مترين في ثلاثة", "kind": "room_size", "role": "other", "name": "غرفة الكاميرات", "w": 2, "d": 3}])):
            with self.subTest(text):
                found, lines, groups = list_of(text, *facts)
                last = found["lines"][-1]
                self.assertEqual((found["questions"], last["state"]), ([], "ask"))
                self.assertEqual(len(groups[self.ASK]), 1, "and the line is there all the same")
                rows = [r for r in FACTS.start_rows(text, text, found) if r["id"].startswith("read-%d" % last["n"])]
                self.assertTrue(rows and all(r.get("open") for r in rows), "what is in doubt is never held")

    def test_what_a_word_of_the_type_names_by_the_way_is_no_question(self):
        for text, quote, kind in (("نبني بيت لله في الحي", "بيت لله", "mosque"), ("مبنى لطالبات الجامعة", "مبنى لطالبات الجامعة", "residential")):
            with self.subTest(text):
                found = list_of(text, kind=kind, quote=quote)[0]
                self.assertEqual((found["questions"], found["type"]["state"]), ([], "read"))
        found = list_of("أبغى دورين", {"quote": "دورين", "kind": "storeys", "total": 2}, kind="villa", quote="")[0]
        self.assertEqual(found["questions"][0]["text"], "لم تذكر نوع المبنى، وفهمنا أنه فيلا. هل هذا صحيح؟")

    def test_a_number_that_can_mean_two_things_has_its_answers(self):
        for text, about, more, code, said, metric, answers in (
                ("المساحة 300 متر وما أبي أزيد", "building", {"bound": "max"}, "footprint", "مساحة المبنى على الأرض 300 م² على الأكثر", "stated_capacity",
                 ["مساحة الأرض", "مساحة المبنى على الأرض", "مجموع مساحات الأدوار"]),
                ("على ٣٠٠ متر", "plot", {}, "land_area", "أرض مساحتها 300 م²", "stated_plot_area_m2", ["مساحة الأرض", "مساحة المبنى على الأرض", "مجموع مساحات الأدوار"]),
                ("الارتفاع ستة أمتار", "height", {}, "clear_height", "ارتفاع صافٍ 6 م", "stated_clear_height_m",
                 ["من الأرضية إلى السقف من الداخل", "ارتفاع الدور كاملًا", "ارتفاع المبنى كله من الخارج"]),
                ("أربعة أدوار", "storeys", {}, "over_ground", "5 أدوار (أرضي + 4)", "level_count", ["4 أدوار مع الأرضي", "4 أدوار فوق الأرضي"])):
            fact = dict({"quote": text, "kind": "unclear", "about": about}, **more)
            with self.subTest(text):
                question, = list_of(text, fact)[0]["questions"]
                self.assertEqual((question["text"], [c["text"] for c in question["choices"]]), ("كتبتَ «%s». ما المقصود؟" % text, answers))
                found, lines, _ = list_of(text, fact, answers={1: code})
                self.assertEqual((lines[1]["text"], found["questions"], [x["text"] for x in found["said"]]), (said, [], ["توضيح مني: " + said]))
                brief = text + "\n" + found["said"][0]["text"]
                row, = [r for r in FACTS.start_rows(text, brief, found) if r["id"] == "read-1"]
                self.assertEqual((row["source_id"], row.get("open"), row["metric"]), (FACTS.HIS_ROW, None, metric))
        storeys = {"quote": "أربعة أدوار", "kind": "unclear", "about": "storeys"}
        self.assertEqual(list_of("أربعة أدوار", storeys, answers={1: "with_ground"}, changes={1: {"value": 3}})[1][1]["text"], "3 أدوار",
                         "and the line he made clear can be changed like any other")
        with self.assertRaises(FACTS.NotHis):
            list_of("أربعة أدوار", storeys, answers={1: "footprint"})

    def test_a_question_says_what_it_asks(self):
        whole = "النساء والأطفال لا يدخلون من هنا"
        for text, fact, said in ((whole, {"kind": "element", "role": "other", "name": whole, "state": "asked"}, "كتبتَ «%s». هل تطلب هذا في التصميم؟" % whole),
                                 ("محلات ما أدري عنها", {"kind": "element", "role": "shop", "state": "ruled_out"}, "كتبتَ «محلات ما أدري عنها». هل تريد محلات أم لا؟")):
            with self.subTest(text):
                question, = list_of(text, dict({"quote": text}, **fact))[0]["questions"]
                self.assertEqual((question["text"], [c["code"] for c in question["choices"]]), (said, ["asked", "ruled_out"]))
        name = {"quote": "ثلاثة في أربعة", "kind": "room_size", "role": "store", "name": "غرفة العدة", "w": 3, "d": 4}
        question, = list_of("وغرفة للعدة. ثلاثة في أربعة", name)[0]["questions"]
        self.assertEqual(question["text"], "كتبتَ «ثلاثة في أربعة»، وفهمنا: المخزن 3 × 4 م من الداخل. هل هذا صحيح؟", "his sentence is there: never «لم نجد»")

    def test_a_line_without_a_question_says_what_was_understood(self):
        text = "كل دور شقة مساحتها 200 متر ومجلس"
        _, lines, _ = list_of(text, dict(quote="ومجلس", kind="rooms", role="majlis", scope={"quote": "كل دور شقة", "is": "flat"}))
        self.assertEqual((lines[1]["text"], lines[1]["quote"]), ("مجلس في كل شقة", "ومجلس"))
        whole = "الضيوف مالهم مدخل لحالهم حاليا"
        self.assertEqual(list_of(whole, dict(quote=whole, name=whole, kind="element", role="other", state="ruled_out"))[1][1]["text"], whole, "never «بلا» before a sentence")

    def test_nobody_is_told_that_he_did_not_answer_what_he_was_not_asked(self):
        words = "محتارين بين مكتب وغرفة ضيوف"
        command = start(stored=read(words, {"quote": words, "kind": "unclear", "about": "rooms"}, {"quote": "سينما منزلية", "kind": "unclear", "about": "rooms"}))
        self.assertEqual(command["doubts"]["said"], ["«%s»" % words], "and the designer reads no words that are not his")
        rid, _ = self.saved(command)
        note, = self.notes(rid)
        self.assertNotIn("جواب", note)


class Boxes(Differences):
    """What he typed in a box holds, the designer is told so, and a line he settled on the list is his later word."""

    def from_boxes(self, values, *facts, **more):
        text, rows = boxed(HOUSE, *values)
        return start(stored=kept(text, dict(REPLY, facts=REPLY["facts"][:2] + list(facts))), requirements=rows, **more)

    def test_the_designer_is_told_the_box_and_not_that_the_point_is_open(self):
        command = self.from_boxes([("level_count", 3)], {"quote": "عدد الأدوار: 3", "kind": "storeys", "total": 3})
        self.assertEqual((command["doubts"]["held"], command["doubts"]["said"]), (["عدد الأدوار: 3"], []))
        self.assertEqual([(r["expected"], r["source_id"]) for r in command["requirements"] if r["metric"] == "level_count"], [(3, "brief:form"), (2, "brief:read")])
        # The plan has two storeys, as his sentence says and not as his box does.
        self.assertEqual(self.stops(self.saved(command)[0]), {"box-level_count": "holds"})
        # Both boxes of the land as well, and one of them alone.
        for values in ([("site_width_m", 20), ("site_depth_m", 30)], [("site_width_m", 20)]):
            told = self.from_boxes(values)["doubts"]["held"]
            self.assertEqual(told, [line for line in ("عرض الأرض: 20 م", "عمق الأرض: 30 م")[:len(values)]])

    def test_the_land_he_settled_takes_the_place_of_both_boxes(self):
        typed = {"quote": "عرض الأرض: 20", "d_quote": "عمق الأرض: 30", "kind": "plot", "w": 20, "d": 30}
        values = [("site_width_m", 20), ("site_depth_m", 30)]
        command = self.from_boxes(values, typed, answers={"2": "n2"})
        self.assertEqual(command["doubts"]["held"], ["توضيح مني: أرض 18 × 28 م", "لا أقصد: أرض 20 × 30 م"])
        self.assertEqual(self.stops(self.saved(command)[0]), {}, "the plan stands on the land he chose")
        # The same when the two boxes were read as two lines, and when his boxes stand in no line at all.
        two = [{"quote": "عرض الأرض: 20", "kind": "plot", "w": 20}, {"quote": "عمق الأرض: 30", "kind": "plot", "d": 30}]
        for facts, changes in ((two, {"3": {"drop": True}}), ([typed], {"3": {"drop": True}})):
            with self.subTest(facts=facts):
                command = self.from_boxes(values, *facts, changes=changes)
                self.assertNotIn("عرض الأرض: 20 م", command["doubts"]["held"])
        # The box's own number chosen: it holds once, as his answer.
        command = self.from_boxes(values, typed, answers={"2": "n3"})
        self.assertEqual([r["metric"] for r in command["requirements"] if r["source_id"] == "brief:form"], ["stated_plot_m"])
        self.assertEqual(command["requirements"][-1]["sides"], [20, 30])

    def test_a_line_he_dropped_leaves_a_box_of_another_number(self):
        command = self.from_boxes([("level_count", 3)], changes={"1": {"drop": True}})
        self.assertEqual([(r["expected"], r["source_id"]) for r in command["requirements"] if r["metric"] == "level_count"], [(3, "brief:form")])


# Each reads one thing out of the description by a pattern.
READERS = [(BC, n) for n in ("extract", "absent_rows", "cap_rows", "unread_items", "unread_exclusions", "left_unread", "qualified_items",
                             "ruled_out", "land_area")]


class Silent(Saved):
    """No pattern reads the description of a version an AI read, on any later path."""

    def calls(self, run):
        """{reader: how often it was given his own words} while ``run`` runs."""
        seen = {}

        def counted(name, real, *args, **kwargs):
            if any(isinstance(a, str) and "أرض 18 في 28 متر" in a for a in (*args, *kwargs.values())):
                seen[name] = seen.get(name, 0) + 1
            return real(*args, **kwargs)
        held = [patch.object(owner, name, functools.partial(counted, name, getattr(owner, name))) for owner, name in READERS]
        for p in held:
            p.start()
        try:
            run()
        finally:
            for p in held:
                p.stop()
        return seen

    def journey(self, command):
        def run():
            rid, job = self.saved(command)
            self.ws().review(rid)
            S.view(self.store, PROJECT, ACTOR)
            refusal(self.approve, rid)
            DW.not_done_items(job)
            DW.reimport_ready(self.store, PROJECT, job, ACTOR)
            line = next((l for l in S.view(self.store, PROJECT, ACTOR)["differences"] if l["accept_design_value"]), None)
            if line:
                S.accept_design_value(self.store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rid, "confirmed": True,
                                                                   "requirement_id": line["requirement_id"]})
                S.view(self.store, PROJECT, ACTOR)
        return self.calls(run)

    def test_no_reader_is_called_with_his_words(self):
        self.assertEqual(self.journey(start({BEDS: {"value": 5}})), {})

    def test_and_every_one_of_them_reads_an_ordinary_version(self):
        ordinary = {"action": "design", "job_id": JOB, "brief": TEXT, "expected_head": None, "confirmed": True}
        self.assertEqual(sorted(set(n for _, n in READERS) - set(self.journey(DW.design_command(ordinary)))), [], "a reader nobody calls proves nothing")

    def test_the_plot_rules_and_the_older_rows_stay_silent(self):
        """What the journey above does not reach with this villa, each called as its caller does."""
        rows, plot = start({BEDS: {"value": 5}})["requirements"], {"parking": {"placement": "none"}}
        command = {"action": "design", "brief": TEXT, "requirements": rows}
        for run, silent in ((lambda r: refusal(PL.resolve, plot, TEXT, r, brief_words=True), "_from_brief"),
                            (lambda r: S.stated_rows(dict(command, requirements=r)), "extract"),
                            (lambda r: S.stated_size_rows(dict(command, requirements=r)), None)):
            asked = []
            real = PL._from_brief
            with patch.object(PL, "_from_brief", lambda p, brief: asked.append("_from_brief") or real(p, brief)):
                self.assertEqual(self.calls(lambda: run(rows)), {})
                self.assertEqual(asked, [])
                read = self.calls(lambda: run([]))
            self.assertTrue(silent is None or silent in read or silent in asked, "an ordinary version is read as before")
        self.assertEqual((S.stated_rows(command), S.stated_size_rows(command), BC.with_absent(rows, TEXT), BC.current_rows(rows, TEXT)), (rows,) * 4)

    def test_the_start_itself_reads_only_what_he_typed_in_boxes(self):
        self.assertEqual(self.calls(lambda: start({BEDS: {"value": 5}})), {})

    def test_words_that_no_row_holds_change_nothing_in_the_review(self):
        """The same version under his words and under the same words unreadable: one review."""
        rich = TEXT + ("\nأريد مدخلا مستقلا للضيوف من جهة الشرق ودورة مياه للضيوف قرب المجلس ومطبخ له نافذة على الخارج."
                       "\nالارتداد الأمامي 9 متر، ونسبة البناء 20%، وموقفان مظللان، وسور بارتفاع 5 متر، وفناء خلفي."
                       "\nغرف النوم بعيدة عن المجلس، وغرفة النوم الرئيسية 9 في 9، وبدون صالة، وارتفاع السقف 7 متر.")
        rows = start(stored=kept(rich))["requirements"]
        keep = {i for r in rows for i in range(r["source_span"]["start"], r["source_span"]["end"])}
        masked = "".join(c if i in keep or c in " \n" else "ـ" for i, c in enumerate(rich))
        reports = []
        for brief in (rich, masked):
            ws = PlanLockWorkspace(S.existing_geometry_verifier)
            model = D.normalise_building(copy.deepcopy(VILLA))
            model["meta"]["type"] = "villa"
            report = ws.review(ws.propose(model, brief=brief, requirements=rows, expected_head=None, note="1").id)
            reports.append([sorted((i.get("code"), i.get("severity"), bool(i.get("ask")), i.get("message")) for i in report[k]) for k in ("issues", "advisories")])
        self.assertEqual(reports[0], reports[1])


if __name__ == "__main__":
    unittest.main(verbosity=1)
