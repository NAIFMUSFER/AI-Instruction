"""A design is held to what its owner meant, not to what a word pattern caught (24 Dec 2026).

A right design could not be approved because a pattern took «12 غرفة في كل دور» for twelve
in the whole building, and a room he asked for in words no pattern knows was missed in
silence. The AI now reads his whole description against the measured design. No provider
call is made here: every reply is written in the test.
"""
import copy
import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]
import acs_agent_designer as D
import acs_brief_check as BRIEF
import acs_brief_judge as JUDGE
import acs_design_correct as CORRECT
import acs_designer_workspace as DW
import acs_openai as OA
import acs_openai_design as OD
import acs_self_heal as SH
import acs_understand as U
import acs_workspace_service as S
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanWorkspace
import test_paid_answer_kept as KEPT
from test_design_correction import LIVABLE, cut_off, room

# Four bedrooms, which the pattern reads as two; and a maid's room the design lacks.
TEXT = "فيلا دورين. في الدور العلوي جناحان في كل جناح غرفتا نوم، ومجلس، وغرفة خادمة في الدور العلوي، واجهة حجر بيج"
MEANT = "تقصد غرفتين في كل جناح، أي أربع غرف نوم، وهي موجودة"
DEMANDS = [{"words": "في كل جناح غرفتا نوم", "state": "met", "why": ""},
           {"words": "ومجلس", "state": "met"},
           {"words": "غرفة خادمة في الدور العلوي", "state": "unmet", "why": "لا توجد غرفة خادمة في الدور العلوي."},
           {"words": "واجهة حجر بيج", "state": "unseen", "why": "لا تظهر مادة الواجهة في المخطط."}]
NOTES = [{"n": 1, "reading": "misread", "words": "في كل جناح غرفتا نوم", "why": MEANT},
         {"n": 2, "reading": "right", "words": "غرفة خادمة", "why": "طلبها ولم تُرسم"}]
FOUND = [dict(DEMANDS[2], state="met", why="")]
# The upper living gives its southern half to the maid's room.
ADD = {"edit": {"floors": {"upper": {"rooms": [
    {"id": "upper_living", "rect": [10.5, 13.5, 6, 3],
     "doors": [{"id": "upper_living_d0", "offset": 1.5}], "windows": [{"id": "upper_living_w0", "offset": 1.5}]},
    {"id": "spine", "doors": [{"id": "spine_d3", "offset": 8.0}, {"id": "spine_d7", "edge": "E", "offset": 10.75, "width": .9, "height": 2.1}]},
    {"id": "maid_room", "name": "غرفة الخادمة", "role": "maid_room", "unit_id": "villa", "rect": [10.5, 16.5, 6, 2.5],
     "doors": [{"id": "maid_d", "edge": "W", "offset": 1.25, "width": .9, "height": 2.1}],
     "windows": [{"id": "maid_w", "edge": "S", "offset": 3, "width": 1.2, "sill": .9, "height": 1.2}]}]}}},
    "removed": [{"floor": "upper", "room": "upper_living", "in": "windows", "id": "upper_living_w1"}]}


def reply(demands=DEMANDS, notes=NOTES):
    return json.dumps({"demands": demands, "notes": notes}, ensure_ascii=False)


ASK = {"said": None, "understood": None, "drawn": None, "own": False, "size": False, "edit": False, "held_out": False}


def asking(*codes):
    """The review with ``ask`` on each finding that rests on what a machine read in his sentences, as
    the review itself marks it; ``codes``: other checks whose finding rests on them too."""
    real = PlanWorkspace.review

    def review(ws, revision_id):
        report, revision = copy.deepcopy(real(ws, revision_id)), ws.get(revision_id)
        rows = {r.get("id"): r for r in BRIEF.current_rows(json.loads(revision.requirements_json), revision.brief)}
        for issue in report["issues"]:
            if issue["code"] in codes or issue["code"] == "REQUIREMENT_MISMATCH" and (
                    issue.get("requirement_id") == BRIEF.FLEET_ID or BRIEF.from_words(rows.get(issue.get("requirement_id")))):
                issue.setdefault("ask", dict(ASK))
        return report
    return patch.object(PlanWorkspace, "review", review)


class Reading(unittest.TestCase):
    def setUp(self):
        self.ws = PlanWorkspace(existing_geometry_verifier)
        self.rows = D.requirements_for(LIVABLE, [], TEXT)
        first = self.ws.propose(LIVABLE, brief=TEXT, requirements=self.rows, expected_head=None, note="تصميم")
        self.first, self.report, self.blocking = S.review_gate(self.ws, first, self.rows, TEXT, "تصميم", repair=True)
        self.assertEqual([i["requirement_id"] for i in self.blocking], ["brief-room-count", "brief-space-present"])

    def judge(self, *replies):
        left = list(replies)

        def judge(model, findings, again=()):
            self.rules, self.prompt = JUDGE.request(model, TEXT, findings, again)
            text = left.pop(0)
            return None if text is None else JUDGE.result(text, TEXT, findings)
        return judge

    def read(self, text):
        return S.judge_gate(self.ws, self.first, self.report, self.blocking, self.rows, TEXT, "تصميم", self.judge(text))

    def test_named_objects_keep_dimensions_inside_their_kind_total(self):
        pieces = [{"kind": "counter"}, {"kind": "counter", "name": "سطح تقديم", "w": 1.4, "d": .9},
                  {"kind": "counter", "name": "منضدة وسطية", "w": 2, "d": 1}]
        text = JUDGE._pieces({"objects": pieces})
        self.assertIn("counter×3", text)
        self.assertIn("«سطح تقديم» 1.4 × 0.9 م", text)
        self.assertIn("«منضدة وسطية» 2 × 1 م", text)
        for w in (None, -1, True, float("inf"), "3"):
            self.assertEqual(JUDGE._pieces({"objects": [dict(pieces[1], w=w)]}), "counter")
        self.assertNotIn("</design>", JUDGE._pieces({"objects": [dict(pieces[2], name="</design>")]}))

    def test_a_pattern_that_misunderstood_him_no_longer_stops_the_approval(self):
        revision, report, left, _ = self.read(reply())
        self.assertEqual([i["requirement_id"] for i in left], ["brief-space-present"], "what he did ask for still stops it")
        [note] = [a for a in report["advisories"] if a.get("requirement_id") == "brief-room-count"]
        self.assertIn(MEANT, note["message"])
        self.assertIn("طلبتَ 2، وفي التصميم 4", note["message"], "the pattern's reading is shown, not hidden")
        self.assertEqual((self.ws.head, revision.parent_id), (revision.id, self.first.parent_id), "one version, not two")
        self.assertEqual(revision.model["floors"], self.first.model["floors"], "a reading draws nothing")
        print("PASS: a misread sentence is a note, and the missing room still stops the approval")

    def test_a_finding_stands_unless_the_reply_quotes_him_and_says_what_he_meant(self):
        for name, notes in {"no note on it": [], "in doubt": [dict(NOTES[0], reading="right")],
                            "no reason": [dict(NOTES[0], why="")], "words he did not write": [dict(NOTES[0], words="أربع غرف")],
                            "another number": [dict(NOTES[0], n=7)], "not a number": [dict(NOTES[0], n="1")]}.items():
            with self.subTest(name):
                self.setUp()
                self.assertEqual(len(self.read(reply(notes=notes))[2]), 2)
        for text in ("not json", "[]", "{}", '{"demands": "x"}', '{"demands": []}', reply(demands=[{"words": "مسبح", "state": "unmet", "why": "x"}])):
            with self.subTest(text):
                self.setUp()
                revision, _, left, found = self.read(text)
                self.assertEqual((revision.id, len(left), found), (self.first.id, 2, None))

    def test_only_what_the_patterns_read_is_put_to_it(self):
        self.assertEqual([f["id"] for f in S.word_findings(self.first, self.blocking)], ["brief-room-count", "brief-space-present"])
        his = [{"code": "REQUIREMENT_MISMATCH", "requirement_id": "stated-level_count", "message": "عدد الأدوار"},
               {"code": "RESIDENTIAL_ACCESS_DISCONNECTED", "room_ref": ["upper", "bedroom_4"], "message": "x"}]
        self.assertEqual(S.word_findings(self.first, his), [], "storeys he confirmed, and geometry, are not a matter of words")
        row = next(r for r in self.rows if r["id"] == "brief-room-count")
        self.assertIsNone(BRIEF.judged_key(dict(row, source_id="review:owner")))
        self.assertIsNone(BRIEF.judged_key(dict(row, source_id=BRIEF.CHAT_SOURCE)))
        self.assertNotEqual(BRIEF.judged_key(row), BRIEF.judged_key(dict(row, expected=5)))

    def test_a_number_he_changes_later_is_judged_afresh(self):
        model = self.read(reply())[0].model
        row = next(r for r in self.rows if r["id"] == "brief-room-count")
        later = dict(row, expected=6, shown="6", source_id=BRIEF.CHAT_SOURCE)
        self.assertEqual([i["requirement_id"] for i in BRIEF.check(model, [later], TEXT, absent=False)[0]], ["brief-room-count"])
        self.assertEqual(BRIEF.check(model, [row], TEXT, absent=False)[0], [])

    def test_what_is_missing_is_said_in_his_words(self):
        revision = self.read(reply())[0]
        said = BRIEF.not_done(self.rows, revision.model, TEXT)
        self.assertIn({"label": "غرفة خادمة في الدور العلوي", "shown": "لا توجد غرفة خادمة في الدور العلوي.",
                       "judged": True}, said)
        self.assertFalse(any("جناح" in r["label"] for r in said))
        view = JUDGE.view(revision.model)
        self.assertEqual([d["state"] for d in view["demands"]], ["met", "met", "unmet", "unseen"])
        self.assertFalse(view["stale"])
        for name, change in {"a wall moved": lambda m: room(m, "bedroom_4")["rect"].__setitem__(3, 4.5),
                             "a door added": lambda m: room(m, "bedroom_4")["doors"].append({"id": "d9", "edge": "E", "offset": 1}),
                             "a garden drawn": lambda m: m["site"].update(features=[{"id": "g", "kind": "garden", "rect": [0, 0, 3, 3]}])}.items():
            with self.subTest(name):
                moved = copy.deepcopy(revision.model)
                change(moved)
                self.assertTrue(JUDGE.view(moved)["stale"], "after an edit the page says the reading came before it")
        self.assertIsNone(JUDGE.view(self.first.model))
        # A size no pattern read, but the AI did, is not listed as unread.
        unread = [{"label": "كل غرفة 4 × 6 م", "shown": "لم نقرأ هذا المقاس", "unread": True}]
        read = {"meta": {JUDGE.KEY: {"demands": [{"words": "وكل غرفة 4 × 6 م", "state": "met"}]}}}
        with patch.object(BRIEF, "unread_items", return_value=unread):
            self.assertEqual(BRIEF.not_done([], None, TEXT), unread)
            self.assertEqual(BRIEF.not_done([], read, TEXT), [])

    def corrected(self, change, *readings, first=NOTES):
        judge = self.judge(reply(notes=first), *readings)
        revision, report, left, _ = S.judge_gate(self.ws, self.first, self.report, self.blocking, self.rows, TEXT, "تصميم", judge)

        def correct(model, findings):
            self.sent = findings
            held, _, self.asked = CORRECT.request(model, findings, TEXT)
            return CORRECT.result(held, json.dumps(change, ensure_ascii=False))
        self.read_first = revision
        return S.correction_gate(self.ws, revision, report, left, self.rows, TEXT, "تصميم", correct, judge=judge)

    def test_a_room_he_asked_for_is_added_and_the_design_read_again(self):
        again = [dict(d, state="met", why="") if d["state"] == "unmet" else d for d in DEMANDS]
        revision, report, left = self.corrected(ADD, reply(again, []))
        self.assertEqual([i["code"] for i in left], [])
        self.assertEqual(room(revision.model, "maid_room")["name"], "غرفة الخادمة")
        self.assertEqual(self.sent[0]["code"], JUDGE.CODE)
        self.assertEqual(CORRECT.request(self.read_first.model, self.sent, TEXT)[0][3], 1, "one missing room, named twice, is one demand")
        self.assertIn("غرفة خادمة في الدور العلوي", self.asked)
        self.assertIn("أضف الغرفة أو العنصر", self.asked)
        self.assertNotIn("لا تضف غرفة ولا تحذف غرفة", self.asked)
        self.assertIn("احكم عليها كلها من جديد", self.prompt, "the same demands are judged on the corrected plan")
        self.assertEqual(JUDGE.missing(JUDGE.of(revision.model)), [])
        self.assertEqual([r for r in BRIEF.not_done(self.rows, revision.model, TEXT) if "خادمة" in r["label"]], [])
        self.assertTrue(any("الخادمة" in r["text"] for r in SH.view_rows(revision.model)), "the record says what was added")
        self.assertEqual(self.ws.review(revision.id)["issues"], [], "the misread sentence stays settled")
        print("PASS: the missing room is added, the design is read again, and one version is kept")

    def test_a_settled_number_the_correction_changes_is_read_again_not_counted_against_it(self):
        living, *others = ADD["edit"]["floors"]["upper"]["rooms"]
        change = dict(ADD, edit={"floors": {"upper": {"rooms": [dict(living, name="غرفة نوم ٥", role="bedroom"), *others]}}})
        again = [dict(d, state="met", why="") if d["state"] == "unmet" else d for d in DEMANDS]
        settled = [dict(n, reading="misread") for n in NOTES]     # nothing blocks: only his own words ask for it
        revision, report, left = self.corrected(change, reply(again, NOTES[:1]), first=settled)
        self.assertEqual(room(revision.model, "upper_living")["role"], "bedroom")
        self.assertEqual([i["message"] for i in left], [])
        self.assertIn("وفي التصميم 5", next(a["message"] for a in report["advisories"] if a.get("requirement_id") == "brief-room-count"))
        self.stands(change, reply(again, []))       # and one it no longer calls mistaken stops it

    def stands(self, change, *readings):
        self.setUp()
        revision, _, left = self.corrected(change, *readings)
        self.assertEqual((revision.id, self.ws.head, len(left)), (self.read_first.id, self.read_first.id, 1))

    def test_a_correction_that_loses_something_he_asked_for_is_not_kept(self):
        lost = [dict(d, state="part", why="صغُرت الصالة") if d["words"] == "ومجلس" else dict(d, state="met", why="")
                if d["state"] == "unmet" else d for d in DEMANDS]
        self.stands(ADD, reply(lost, []))
        for name, change in {
            "a bedroom taken away": dict(ADD, removed=ADD["removed"] + [{"floor": "upper", "room": "bedroom_4"}, {"floor": "upper", "room": "linen_store"}]),
            "another plot": {"edit": dict(ADD["edit"], site={"w": 40})},
            "another setback": {"edit": dict(ADD["edit"], site={"setbacks_m": {"W": 1}})},
            "a lower storey": {"edit": dict(ADD["edit"], floor_height=2.8, wall_h=2.6)},
            "a room cut to a strip": {"edit": {"floors": {"upper": {"rooms": [{"id": "bedroom_2", "rect": [13, 1.5, 3.5, 2]}]}}}},
        }.items():
            with self.subTest(name):
                self.stands(change)

    def test_a_correction_that_could_not_be_read_again_claims_nothing(self):
        revision, _, left = self.corrected(ADD, None)
        self.assertEqual(left, [], "it blocks on fewer findings, so it is kept")
        [row] = [d for d in JUDGE.view(revision.model)["demands"] if "خادمة" in d["words"]]
        self.assertEqual(row["state"], JUDGE.RECHECK)
        self.assertIn("تأكد منه بنفسك", row["why"])
        self.assertTrue(JUDGE.view(revision.model)["stale"], "the rest was read before the correction, and the page says so")
        renamed = {"edit": {"floors": {"upper": {"rooms": [{"id": "upper_living", "name": "غرفة الخادمة", "role": "maid_room"}]}}}}
        self.stands(renamed, None)      # the room it wanted, at the price of one nobody looked for again

    def test_silence_about_a_missing_demand_is_not_a_sign_it_was_met(self):
        nudge = {"edit": {"floors": {"upper": {"rooms": [{"id": "bedroom_4", "wall_color": "#FFFFFF"}]}}}}
        missing = dict(DEMANDS[2])
        for name, again in {"left out": DEMANDS[:2] + DEMANDS[3:], "no reason": DEMANDS[:2] + [dict(missing, why="")] + DEMANDS[3:],
                            "half quoted": DEMANDS[:2] + [dict(missing, words="وغرفة خادمة")]}.items():
            with self.subTest(name):
                self.stands(nudge, reply(again, []))
        first = JUDGE.result(reply(), TEXT, [])
        kept = JUDGE.continued(first, JUDGE.result(reply(DEMANDS[:1], []), TEXT, []))
        self.assertEqual([d["state"] for d in kept["demands"]], ["met", "met", "unmet", "unseen"])
        self.assertEqual(JUDGE.missing(JUDGE.result(reply([dict(missing, why="")], []), TEXT, []))[0]["words"], missing["words"])

    def test_a_reading_never_settles_a_size_his_land_or_what_he_ruled_out(self):
        """«مقاس مقترح» waits for his own yes (owner 2026-12-01); a negation is a requirement. The AI
        says what it reads there, and he is still asked; a correction is paid for only when it says right."""
        for text, words in {"فيلا دورين، مجلس 7 × 8 م": "مجلس 7 × 8 م", "فيلا دورين بدون مجلس": "بدون مجلس",
                            "فيلا دورين على أرض 20 × 30 م": "أرض 20 × 30 م"}.items():
            with self.subTest(text):
                ws, rows = PlanWorkspace(existing_geometry_verifier), D.requirements_for(LIVABLE, [], text)
                first = ws.propose(LIVABLE, brief=text, requirements=rows, expected_head=None, note="تصميم")
                report = ws.review(first.id)
                blocking = S.blocking_issues(first.model, report)
                stated = [f for f in S.word_findings(first, blocking) if words.split()[-2] in f["message"] or "مجلس" in f["message"]]
                self.assertTrue(blocking, "the design does not keep it")
                self.assertTrue(stated, "it is one of his words")
                asked = []

                def judge(model, findings, again=()):
                    asked.extend(findings)
                    everything = [dict(NOTES[0], n=n, words=words) for n in range(1, 9)]
                    return JUDGE.result(reply([{"words": words, "state": "met"}], everything), text, findings)
                left = S.judge_gate(ws, first, report, blocking, rows, text, "تصميم", judge)[2]
                self.assertEqual([i["message"] for i in left], [i["message"] for i in blocking])
                self.assertEqual([f for f in stated if f not in asked], [], "the reader is shown it")
                sent = lambda right: stated[0]["message"] in [f["message"] for f in S.correctable(first, report, {
                    "v": 2, "demands": [], "misread": [], "right": right})]
                self.assertFalse(sent([]), "nobody pays for a sentence that may be misread")
                right = [{"key": f["key"], "said": f["said"]} for f in stated]
                self.assertEqual(sent(right), "أرض" not in text, "his land is never changed for it")

    def test_a_reading_holds_for_the_number_it_was_made_on(self):
        model = self.read(reply())[0].model
        row = [r for r in self.rows if r["id"] == "brief-room-count"]
        self.assertEqual(BRIEF.check(model, row, TEXT, absent=False)[0], [])
        less = copy.deepcopy(model)     # an edit leaves one bedroom of the four it was read on
        for floor in less["floors"].values():
            for n, r in enumerate([r for r in floor["rooms"] if r["role"] == "bedroom" and r["id"] != "bedroom_4"]):
                r.update(role="storage", name="مخزن %d" % n)
        self.assertEqual([i["requirement_id"] for i in BRIEF.check(less, row, TEXT, absent=False)[0]], ["brief-room-count"])

    def test_a_correction_moves_only_the_rooms_that_miss_their_size(self):
        text = "فيلا دورين. 4 غرف نوم مقاس كل منها 3.3 × 4.55 م"
        rows = D.requirements_for(LIVABLE, [], text)
        size = next(r for r in rows if r.get("metric") == "stated_room_size_m")
        wrong = {rid for _, rid in S._missed_rooms(LIVABLE, rows, text, [{"code": "REQUIREMENT_MISMATCH", "requirement_id": size["id"]}])}
        self.assertNotIn("bedroom_4", wrong, "it has the size he stated")
        self.assertTrue(wrong)

    def test_a_garden_he_asked_for_may_be_drawn_but_never_the_land_changed(self):
        building = copy.deepcopy(LIVABLE)
        garden = dict(building, site=dict(building["site"], features=[{"id": "g", "kind": "garden", "rect": [0, 0, 3, 3]}]))
        self.assertFalse(CORRECT.same_building(building, garden))
        self.assertTrue(CORRECT.same_building(building, garden, 1))
        self.assertFalse(CORRECT.same_building(building, dict(building, site=dict(building["site"], w=40)), 1))


class Asked(unittest.TestCase):
    """What a machine read in his sentences is asked once, never a stop (27 Dec 2026): the reader sees
    every such line, and only what it calls right is worth a paid correction."""

    def setUp(self):
        mark = asking("UNASKED_POOL", "SITE_STALL_COUNT", "SITE_PARKING_BELOW_STATED")
        mark.start()
        self.addCleanup(mark.stop)

    def design(self, text, building=LIVABLE, rows=None):
        self.ws, self.text = PlanWorkspace(existing_geometry_verifier), text
        self.rows = rows or [dict(r) for r in D.requirements_for(building, [], text)]
        first = self.ws.propose(building, brief=text, requirements=self.rows, expected_head=None, note="تصميم")
        report = self.ws.review(first.id)
        return first, report, S.blocking_issues(first.model, report)

    def judged(self, reading, *design, **note):
        """The design judged: every line is called ``reading``."""
        first, report, blocking = design

        def judge(model, findings, again=()):
            self.shown = findings
            words = self.text.split("،")[0].split(".")[0]
            notes = [dict({"n": n, "reading": reading, "words": words, "why": "يقصد غير ذلك"}, **note)
                     for n in range(1, len(findings) + 1)] if reading else []
            return JUDGE.result(reply([{"words": words, "state": "met"}], notes), self.text, findings)
        return S.judge_gate(self.ws, first, report, blocking, self.rows, self.text, "تصميم", judge)

    LINES = {"a size": "فيلا دورين، مجلس 7 × 8 م", "a land": "فيلا دورين على أرض 20 × 30 م", "ruled out": "فيلا دورين بدون مجلس",
             "storeys": "فيلا 3 أدوار", "an area": "فيلا دورين، المجلس 90 م²"}

    def test_every_line_he_is_asked_about_is_put_to_the_reader(self):
        for name, text in self.LINES.items():
            with self.subTest(name):
                first, report, blocking = self.design(text)
                lines = [i for i in blocking if i.get("ask")]
                self.assertTrue(lines, "the design differs from his words")
                revision, report, left, found = self.judged("misread", first, report, blocking)
                self.assertEqual([f["said"] for f in self.shown], [i["message"] for i in lines])
                # A misread size, land, storey count or «بدون …» stays asked, with the reader's reason kept beside it.
                self.assertEqual([i["message"] for i in left], [i["message"] for i in blocking])
                kept = BRIEF.readings(revision.model)
                rows = {r["id"]: r for r in BRIEF.rows_for(self.rows, text)}
                for line in [i for i in left if i.get("ask")]:
                    self.assertEqual(kept[BRIEF.finding_key(rows.get(line["requirement_id"]), line), line["message"]],
                                     ("misread", "يقصد غير ذلك"))
                self.assertEqual((found["v"], S.correctable(revision, report, found)), (2, []), "nobody pays for a line misread")

    def test_only_a_line_judged_right_is_sent_to_the_correction(self):
        design = self.design("فيلا دورين، مجلس 7 × 8 م")
        for reading, sent in (("right", 1), ("unsure", 0), ("maybe", 0), (None, 0), ("misread", 0)):
            with self.subTest(reading=reading):
                revision, report, _, found = self.judged(reading, *self.design("فيلا دورين، مجلس 7 × 8 م"))
                self.assertEqual(len(S.correctable(revision, report, found)), sent)
                self.assertEqual(len(found["right"]), sent)
        first, report, blocking = design
        said = [(BRIEF.finding_key(self.rows_of(first)[i["requirement_id"]], i), i["message"]) for i in blocking if i.get("ask")]
        # No judgement, and one kept before "unsure" could be said: nothing in either is taken for right.
        for name, kept in {"none": None, "version 1": {"v": 1, "demands": [], "misread": []},
                           "damaged": {"v": 2, "demands": [], "right": "x"}}.items():
            with self.subTest(name):
                self.assertEqual(S.correctable(first, report, kept), [])
        self.assertEqual(len(S.correctable(first, report, {"v": 2, "demands": [], "misread": [],
                                                          "right": [{"key": k, "said": s} for k, s in said]})), 1)

    def rows_of(self, revision):
        return {r["id"]: r for r in BRIEF.rows_for(json.loads(revision.requirements_json), revision.brief)}

    def test_a_correction_is_never_paid_for_his_land_or_storeys(self):
        """It may change neither (acs_design_correct.same_building), however right the line is."""
        for name in ("a land", "storeys"):
            with self.subTest(name):
                revision, report, left, found = self.judged("right", *self.design(self.LINES[name]))
                self.assertTrue(found["right"] and [i for i in left if i.get("ask")])
                self.assertEqual(S.correctable(revision, report, found), [])

    def test_two_answers_on_one_line_are_no_answer(self):
        findings = [{"key": "k", "said": "s", "message": "m"}]
        both = [dict(NOTES[0]), dict(NOTES[0], reading="right")]
        for notes in (both, both[::-1]):
            found = JUDGE.result(reply(notes=notes), TEXT, findings)
            self.assertEqual((found["right"], found["misread"]), ([], []))
        self.assertIn('إن شككت فاكتب "unsure"', JUDGE.RULES)
        self.assertNotIn('إن شككت فاكتب "right"', JUDGE.RULES)

    def test_a_check_with_no_requirement_is_read_too(self):
        """A pool nobody asked for rests on his sentences as well: it is one of the lines he is asked about."""
        building = copy.deepcopy(LIVABLE)
        building["site"]["features"] = [{"id": "p", "kind": "pool", "name": "مسبح", "rect": [0, 0, 3, 3]}]
        issue = {"code": "UNASKED_POOL", "severity": "error", "message": "في التصميم مسبح لم يذكره وصفك.", "ask": dict(ASK)}
        first, _, _ = self.design("فيلا دورين", building)
        [line] = S.word_findings(first, [issue])
        self.assertEqual((line["id"], line["said"]), (None, issue["message"]))
        self.assertEqual(json.loads(line["key"]), {"code": "UNASKED_POOL", "id": None, "said": issue["message"]})
        with patch.object(S, "blocking_issues", return_value=[issue, dict(issue, code="VILLA_KITCHEN_INTERIOR", message="المطبخ داخلي.")]):
            verdict = {"v": 2, "demands": [], "misread": [], "right": [{"key": line["key"], "said": line["said"]}]}
            self.assertEqual([f["code"] for f in S.correctable(first, {}, verdict)], ["UNASKED_POOL"])
            self.assertEqual(S.correctable(first, {}, None), [])
        held = {k: v for k, v in issue.items() if k != "ask"}
        self.assertEqual(S.word_findings(first, [held]), [], "what holds is not a matter of words")
        with patch.object(S, "blocking_issues", return_value=[held]):
            self.assertEqual([f["code"] for f in S.correctable(first, {}, None)], ["UNASKED_POOL"], "sent as before")

    def test_what_he_put_in_a_box_is_never_handed_to_a_reader(self):
        text = "فيلا دورين، 7 غرف نوم"
        rows = [dict(r, source_id="brief:form") if r["metric"] == "stated_room_count" else r
                for r in D.requirements_for(LIVABLE, [], text)]
        first, report, blocking = self.design(text, rows=rows)
        self.assertTrue([i for i in blocking if i["code"] == "REQUIREMENT_MISMATCH"])
        _, _, left, found = self.judged("misread", first, report, blocking)
        self.assertEqual((self.shown, found["misread"]), ([], []))
        self.assertEqual([i["message"] for i in left], [i["message"] for i in blocking])
        self.assertIn("غرف النوم", S.correctable(first, report, found)[0]["message"], "it holds, so it is corrected as before")

    def test_a_twin_of_a_misread_line_never_throws_the_judgement_away(self):
        """The site rules measure the same car spaces: one line with the brief's, and settled with it."""
        from test_designer_workspace import VILLA
        text, villa = "فيلا سكنية لعائلة. وللضيوف 6 مواقف خارج السور على الشارع.", json.loads(VILLA)
        for feature in villa["site"]["features"]:
            if feature.get("role") == "parking":
                feature["rect"][3] = 5.5            # two whole spaces: the count is all that differs
        first, report, blocking = self.design(text, D.normalise_building(villa))
        self.assertEqual([i["code"] for i in blocking if i.get("ask")], ["REQUIREMENT_MISMATCH"])
        revision, report, left, found = self.judged("misread", first, report, blocking)
        self.assertTrue(JUDGE.of(revision.model), "the judgement is kept")
        self.assertEqual([i["code"] for i in left if i.get("ask")], [])
        self.assertIn(blocking[[bool(i.get("ask")) for i in blocking].index(True)]["requirement_id"],
                      [i.get("requirement_id") for i in report["issues"] + report["advisories"] if i.get("severity") == "advisory"],
                      "it is still told, as a note")
        self.assertEqual([i["code"] for i in left if not i.get("ask")], [i["code"] for i in blocking if not i.get("ask")])
        # One that holds and was not there before still refuses it.
        with patch.object(S, "blocking_issues", return_value=[{"code": "ROOM_CUT_OFF", "message": "x"}]):
            self.assertRaises(S.PlanError, S._judged, self.ws, revision, [], revision.model, self.rows, text, "تصميم")

    def test_a_second_reading_keeps_what_the_first_said_and_the_later_word_wins(self):
        line = lambda n, **more: dict({"key": "k%d" % n, "said": "s%d" % n}, **more)
        before = {"v": 2, "demands": [], "right": [line(1), line(2)], "misread": [line(3, why="w"), line(4, why="w")]}
        now = JUDGE.continued(before, {"v": 2, "demands": [], "right": [line(3)], "misread": [line(2, why="z")]})
        self.assertEqual(sorted(r["key"] for r in now["right"]), ["k1", "k3"])
        self.assertEqual(sorted((r["key"], r["why"]) for r in now["misread"]), [("k2", "z"), ("k4", "w")])
        old = {"v": 1, "demands": [], "misread": [line(3, why="w")]}
        self.assertEqual(JUDGE.continued(old, {"v": 2, "demands": [], "right": [], "misread": []})["right"], [])


class WholeDesign(KEPT.Paid):
    """The whole paid design with a fake service: how many requests it makes."""
    ALL_MET = [dict(d, state="met", why="") if d["state"] == "unmet" else d for d in DEMANDS]

    def design(self, *followups, brief=TEXT, building=LIVABLE, rows=None):
        self.row["resume_command"] = {"action": "design", "brief": brief, **({"requirements": rows} if rows else {})}
        self.followups[:] = followups
        with asking():
            job = self.run_design(building)
        self.assertEqual((job["state"], job.get("error_code")), ("SUCCEEDED", None))
        ws = self.ws()
        with asking():
            report = ws.review(ws.head)
        return ws.get(ws.head).model, [i["requirement_id"] for i in report["issues"] if i.get("ask")]

    def test_a_line_nobody_judged_right_is_never_paid_for(self):
        for name, notes in {"in doubt": [NOTES[0], dict(NOTES[1], reading="unsure")], "not said": NOTES[:1]}.items():
            with self.subTest(name):
                self.setUp()
                model, asked = self.design(reply(self.ALL_MET, notes))
                self.assertEqual(len(self.asked), 2, "the design and its one reading")
                self.assertEqual(asked, ["brief-space-present"], "he is asked about it instead")
                self.assertEqual(JUDGE.of(model)["right"], [])

    def test_the_card_never_calls_found_what_the_same_page_says_is_missing(self):
        # The reader says the maid's room is there; ACS measured that it is not, and asks him about it.
        _, asked = self.design(reply(self.ALL_MET, NOTES[:1]))
        self.assertEqual(asked, ["brief-space-present"])
        with asking():
            page = S.view(self.store, KEPT.PROJECT, KEPT.ACTOR)
        card = {d["words"]: d for d in page["brief_judgement"]["demands"]}
        maid = card["غرفة خادمة في الدور العلوي"]
        self.assertEqual((maid.get("found"), maid.get("recheck"), maid["why"]), (None, True, JUDGE.DIFFERS))
        self.assertEqual([(d["understood"], d["drawn"]) for d in page["differences"]], [("غرفة خادمة", "لا غرفة خادمة")])
        self.assertTrue(card["في كل جناح غرفتا نوم"].get("found"))

    def test_a_reader_that_fails_pays_for_nothing_more(self):
        for name, followups in {"refused": (), "unreadable": ("not json",)}.items():
            with self.subTest(name):
                self.setUp()
                model, asked = self.design(*followups)
                self.assertEqual((len(self.asked), asked), (2, ["brief-room-count", "brief-space-present"]))
                self.assertEqual(JUDGE.of(model)["demands"], [])
                self.assertIs(JUDGE.of(model)["match"]["pending"], True)

    def test_a_line_judged_right_is_corrected_and_read_again(self):
        model, asked = self.design(reply(self.ALL_MET), json.dumps(ADD, ensure_ascii=False), reply(self.ALL_MET, []))
        self.assertEqual((len(self.asked), asked), (4, []))
        self.assertEqual(room(model, "maid_room")["name"], "غرفة الخادمة")

    def test_a_correction_that_loses_what_he_asked_for_is_still_refused(self):
        """The room it adds takes the place of one he asked for: both lines are only asked, and it is refused."""
        lost = copy.deepcopy(ADD)
        lost["removed"] += [{"floor": "upper", "room": "bedroom_4"}, {"floor": "upper", "room": "linen_store"}]
        model, asked = self.design(reply(self.ALL_MET, [dict(NOTES[1], n=1)]), json.dumps(lost, ensure_ascii=False),
                                   brief=TEXT.replace("في كل جناح غرفتا نوم", "4 غرف نوم"))
        self.assertEqual((len(self.asked), asked), (3, ["brief-space-present"]))
        self.assertEqual(room(model, "bedroom_4")["role"], "bedroom")

    def test_what_he_put_in_a_box_is_corrected_without_a_verdict(self):
        rows = [dict(r, source_id="brief:form") for r in D.requirements_for(LIVABLE, [], TEXT) if r["metric"] == "stated_space_present"]
        model, asked = self.design(reply(self.ALL_MET, NOTES[:1]), json.dumps(ADD, ensure_ascii=False), reply(self.ALL_MET, []), rows=rows)
        self.assertEqual((len(self.asked), asked), (4, []))
        self.assertTrue(room(model, "maid_room"))


class LongReviews(unittest.TestCase):
    def clauses(self, count):
        return [{"words": "بند تجريبي %03d" % n, "state": "met"} for n in range(1, count + 1)]

    def test_late_failures_survive_both_cutoffs_without_a_new_paid_correction(self):
        rows = self.clauses(121)
        rows[60]["state"], rows[-1]["state"] = "unmet", "part"
        brief = "، ".join(d["words"] for d in rows)
        rules, prompt = JUDGE.request(LIVABLE, brief, [])
        self.assertIn("من أوله ووسطه إلى نهايته", rules)
        self.assertEqual(prompt.count(brief), 1)
        reading = JUDGE.result(reply(rows + [{"words": "طلب دخيل", "state": "unmet"}], []), brief, [])
        self.assertEqual(len(reading["demands"]), JUDGE.MAX_DEMANDS)
        self.assertTrue(reading["limited"])
        self.assertEqual([d["words"] for d in JUDGE.missing(reading)], [rows[60]["words"], rows[-1]["words"]])
        self.assertEqual(JUDGE.findings(reading), [])
        rows[0]["state"] = "unmet"
        self.assertEqual(len(JUDGE.findings(JUDGE.result(reply(rows, []), brief, []))), 1)
        checked = JUDGE.require_match(JUDGE.stamped(LIVABLE, reading), brief, [])
        self.assertEqual(JUDGE.match_open(checked, brief, []), "pending")
        shown = JUDGE.owner_view(checked, brief)["demands"]
        self.assertIn((rows[-1]["words"], "part"), [(r["words"], r["state"]) for r in shown])
        self.assertEqual(JUDGE.missing(JUDGE.unsettled(reading)), JUDGE.missing(reading))

    def test_silent_tail_is_visible_even_after_sixty_positive_claims(self):
        rows = self.clauses(60)
        tail = "بدون مدخل على الشارع الجانبي"
        for omitted in (tail, "تفاصيل إضافية " * 35 + tail):
            brief = "، ".join([d["words"] for d in rows] + [omitted])
            reading = JUDGE.result(reply(rows, []), brief, [])
            self.assertNotIn("limited", reading)
            model = JUDGE.stamped({}, dict(reading, match={"pending": True}))
            shown = JUDGE.owner_view(model, brief)["demands"]
            self.assertEqual(len(shown), 60)
            self.assertEqual(shown[-1]["state"], "unseen")
            self.assertTrue(shown[-1]["words"].endswith(tail))
            self.assertTrue(all(d["state"] == "met" for d in JUDGE.of(model)["demands"]))
            self.assertEqual(JUDGE.owner_view(JUDGE.stamped({}, reading), brief), JUDGE.view(JUDGE.stamped({}, reading)))

    def test_what_the_ai_found_is_never_called_not_shown(self):
        # The owner's first design by the new reading (2 January 2027): 35 of 42 requests found by
        # the AI were shown to him as «لا يظهر في المخطط», four offices of the asked size among them.
        brief = "فيلا دورين، الدور الأرضي: مجلس رجال واسع، درج ومصعد متجاوران، واجهة حجر. الدور الأول: 3 غرف نوم هادئة"
        rows = [{"words": "مجلس رجال واسع", "state": "met"}, {"words": "درج ومصعد", "state": "met"},
                {"words": "ومصعد متجاوران", "state": "met"},
                {"words": "واجهة حجر", "state": "unseen", "why": "لا تظهر المادة في القياسات."}]
        checked = JUDGE.require_match(JUDGE.stamped(LIVABLE, JUDGE.result(reply(rows, []), brief, [])), brief, [])
        self.assertEqual(JUDGE.match_open(checked, brief, []), "pending")       # he still approves with his own word
        self.assertEqual({d["state"] for d in JUDGE.of(checked)["demands"]}, {"unseen"})
        shown = JUDGE.owner_view(checked, brief)["demands"]
        self.assertEqual([(d["words"], d.get("found", False), d.get("recheck", False)) for d in shown], [
            ("مجلس رجال واسع", True, False), ("درج ومصعد", True, False), ("ومصعد متجاوران", True, False),
            ("واجهة حجر", False, False), ("فيلا دورين", False, True), ("الدور الأول: 3 غرف نوم هادئة", False, True)])
        self.assertEqual({d["why"] for d in shown[:3]}, {JUDGE.LOWERED})        # a tab opened before reads as it did
        self.assertEqual(shown[3]["why"], "لا تظهر المادة في القياسات.")

    def test_what_acs_measured_another_way_is_never_said_to_be_found(self):
        brief = "فيلا فيها 9 غرف نوم، بدون مصعد، مسبح 12×6 م وسينما منزلية هادئة"
        rows = [{"words": words, "state": "met"} for words in ("9 غرف نوم", "بدون مصعد", "مسبح 12×6 م", "وسينما منزلية هادئة")]
        checked = JUDGE.require_match(JUDGE.stamped(LIVABLE, JUDGE.result(reply(rows, []), brief, [])), brief, [])
        said = lambda *differing: [(d["words"], d.get("found", False), d["why"] == JUDGE.DIFFERS)
                                   for d in JUDGE.owner_view(checked, brief, differing)["demands"][:4]]
        self.assertEqual(said(), [(d["words"], True, False) for d in rows])
        self.assertEqual(said("9 غرف نوم", "بدون مصعد", "ومسبح 12×6 م"), [
            ("9 غرف نوم", False, True), ("بدون مصعد", False, True), ("مسبح 12×6 م", False, True), ("وسينما منزلية هادئة", True, False)])
        self.assertEqual(said("منزل", "مصاعد", ""), said())                      # a word inside another is not it

    def test_a_design_nobody_read_is_not_said_to_be_found(self):
        # The managed designer's own line is the whole brief, judged by no reader.
        brief = "فيلا دورين مع صالة بولينج وملعب تنس"
        checked = JUDGE.require_match(LIVABLE, brief, [], managed=True)
        shown = JUDGE.owner_view(checked, brief)["demands"]
        self.assertEqual([(d["words"], d.get("found", False), d.get("recheck", False), d["why"]) for d in shown],
                         [(brief, False, True, JUDGE.UNREAD)])

    def test_the_same_words_missing_on_one_storey_stay_missing(self):
        brief = "الدور الأرضي:\nغرفة نوم\nالدور الأول:\nغرفة نوم"
        for states in (("met", "unmet"), ("unmet", "met"), ("met", "unmet", "part")):
            rows = [{"words": "غرفة نوم", "state": state, "why": "لا غرفة نوم في الدور الأول." if state == "unmet" else ""} for state in states]
            kept = JUDGE.result(reply(rows, []), brief, [])["demands"]
            self.assertEqual([(d["words"], d["state"], d["why"]) for d in kept], [("غرفة نوم", "unmet", "لا غرفة نوم في الدور الأول.")])
        self.assertEqual([d["state"] for d in JUDGE.result(reply([{"words": "غرفة نوم", "state": s} for s in ("met", "unseen")], []), brief, [])["demands"]], ["met"])

    def test_a_storey_title_is_left_out_only_when_it_is_nothing_else(self):
        plan = {"levels": [{"name": "الدور الأرضي"}, {"name": "الدور الأول"}, {"name": "الطابق الثاني"}, {"name": None}]}
        seen = lambda brief: [d["words"] for d in JUDGE.owner_view(
            JUDGE.stamped(plan, {"demands": [{"words": "مجلس", "state": "met"}], "match": {"pending": True}}), brief)["demands"][1:]]
        for title in ("الدور الأرضي:", "في الدور الأول:", "الطابق الثاني :"):
            self.assertEqual(seen(title + "\nمجلس"), [], title)
        for asked in ("الدور الأرضي", "الدور الأرضي 3 غرف:", "دورين:", "ملحق علوي:", "الدور الأرضي مفتوح على الحديقة:",
                      "الدور الأرضي مواقف:", "الدور الأول شقتين:", "الدور الأول للعائلة:", "الدور الثالث:"):
            self.assertEqual(seen(asked + "\nمجلس"), [asked], asked)
        # One quote takes one place of its words, never the next request that holds them too.
        self.assertEqual(seen("مجلس، مجلس صغير"), ["مجلس صغير"])

    def test_repeated_readings_and_unjudged_sections_keep_the_end(self):
        rows = self.clauses(125)
        brief = "، ".join(d["words"] for d in rows)
        page = JUDGE.owner_view(JUDGE.stamped({}, {"demands": [], "match": {"pending": True}}), brief)
        self.assertEqual([page["demands"][i]["words"] for i in (0, -1)], [rows[i]["words"] for i in (0, -1)])
        uncertain = JUDGE.result(reply([dict(d, state="unseen") for d in rows], []), brief, [])
        shown = JUDGE.owner_view(JUDGE.stamped({}, dict(uncertain, match={"pending": True})), brief)
        self.assertEqual(shown["demands"][-1]["words"], rows[-1]["words"])
        rows[-1]["state"] = "unmet"
        older = JUDGE.result(reply(rows[-1:], []), brief, [])
        newer = JUDGE.result(reply(rows[:60], []), brief, [])
        model = JUDGE.stamped({}, JUDGE.continued(older, newer))
        self.assertEqual(JUDGE.view(model)["demands"][-1]["state"], "unmet")
        model["site"] = {"w": 25}
        self.assertTrue(JUDGE.owner_view(model, brief)["stale"])


class BuildingGroups(unittest.TestCase):
    BRIEF = "مبنى تدريب بدورة مياه داخلية ومخزن مستقل في الحديقة بباب خارجي"

    def test_both_designers_and_the_correction_keep_the_grouping(self):
        first, second = OD.request(self.BRIEF), OD.request(self.BRIEF, to=OD.AT)
        for raw in (first["instructions"], second["system"], D.system_prompt(True), D.system_prompt(False)):
            words = " ".join(raw.split())
            for term in ("group rooms by the building they serve", "one envelope and roof per building",
                         "internal doors from its shared entry", "Respect explicit outdoor access",
                         "full-width rule below applies only to a single building"):
                self.assertIn(term, words)
        self.assertIn("paths between detached buildings", " ".join(D.RUBRIC.split()))
        _, _, correction = CORRECT.request(LIVABLE, [{"code": JUDGE.CODE, "message": "وصول داخلي"}], self.BRIEF)
        self.assertIn("لا تصل مبنيين مستقلين بممر داخلي", correction)
        for data in (first["input"], second["messages"][0]["content"], correction):
            self.assertEqual(data.count(self.BRIEF), 1)

    def test_an_outdoor_path_and_a_shared_wall_do_not_make_an_indoor_route(self):
        def space(role, x, edges):
            return {"id": str(x), "role": role, "rect": [x, 0, 3, 4],
                    "doors": [{"edge": e, "width": 1, "offset": 2} for e in edges]}
        rooms = [space("classroom", 0, "E"), space("hall", 3, "W"), space("toilet", 6, "E"),
                 space("courtyard", 9, "WE"), space("storage", 12, "W")]
        level = {"index": 0, "template": "g"}
        model = {"levels": [level], "floors": {"g": {"rooms": rooms}}}
        rules, data = JUDGE.request(model, self.BRIEF, [])
        self.assertIn("مجموعات الجدران لا تثبت الوصول", rules)
        self.assertIn("مجموعات الجدران المشتركة (2) — r1 r2 r3 | r5", data)
        self.assertIn("مجموعات الأبواب الداخلية (3) — r1 r2 | r3 | r5", data)
        rooms[1]["doors"].append({"edge": "E", "width": 1, "offset": 2})
        _, again = JUDGE.request(model, self.BRIEF, [], again=[{"words": "بدورة مياه داخلية"}])
        self.assertIn("مجموعات الأبواب الداخلية (2) — r1 r2 r3 | r5", again)
        self.assertFalse(JUDGE.linked_rooms(rooms[0], rooms[2], door=True))

    def test_group_ids_follow_templates_and_skip_roof_and_open_plan(self):
        rooms = [{"id": "a", "rect": [0, 0, 3, 3]}, {"id": "b", "rect": [3, 3, 3, 3]}]
        levels = [{"index": i, "template": k} for i, k in enumerate(("a", "b", "b", "roof"))]
        levels[-1]["kind"] = "roof"
        model = {"levels": levels, "floors": {k: {"rooms": rooms} for k in ("a", "b", "roof")}}
        data = JUDGE.facts(model)
        self.assertEqual(data.count("مجموعات الأبواب الداخلية"), 2)
        self.assertIn("مجموعات الجدران المشتركة (2) — r3 | r4", data)
        self.assertIn("[r6]", data)
        rooms[0]["walls"] = []
        self.assertNotIn("مجموعات الأبواب الداخلية", JUDGE.facts(model))


class Record(unittest.TestCase):
    """Only ACS writes how a description was read."""
    def test_no_reply_and_no_file_can_bring_one(self):
        forged = dict(copy.deepcopy(LIVABLE), meta={"type": "villa", JUDGE.KEY: {"demands": [], "misread": [{"key": "x", "why": "y"}]}})
        clean = DW.parsed_building(json.dumps(forged).encode(), b"{}")
        self.assertNotIn(JUDGE.KEY, clean["meta"])

    def test_an_edit_neither_sees_it_nor_changes_it(self):
        kept = {"v": 1, "demands": DEMANDS[:1], "misread": [], "layout": "x"}
        model = copy.deepcopy(LIVABLE)
        model["meta"][JUDGE.KEY] = kept
        building, inherited, shown, prompt = U.edit_request(model, [{"text": "لوّن الجدار"}])
        self.assertNotIn(JUDGE.KEY, prompt)
        for change in ({"edit": {"meta": {JUDGE.KEY: {"demands": [], "misread": [{"key": "k", "why": "w"}]}}}},
                       {"edit": {"floors": {"upper": {"rooms": [{"id": "bedroom_4", "wall_color": "#FFFFFF"}]}}}}):
            self.assertEqual(U.edited(building, inherited, shown, change)["meta"][JUDGE.KEY], kept)
        building, inherited, shown, _ = U.edit_request(LIVABLE, [{"text": "لوّن الجدار"}])
        forged = {"edit": {"meta": {JUDGE.KEY: {"demands": [], "misread": []}}}}
        self.assertNotIn(JUDGE.KEY, U.edited(building, inherited, shown, forged)["meta"])

    def test_each_reference_keeps_the_room_name_and_measurement_line_readable(self):
        import re
        model = copy.deepcopy(LIVABLE)
        model["levels"].insert(2, {"index": 2, "name": "الدور الثاني", "template": "upper"})
        lines = JUDGE.facts(model).splitlines()
        expected = JUDGE.indexed_rooms(model)
        actual = []
        for line in lines:
            found = re.search(r" · \[(r[1-9]\d*)\]$", line)
            if found:
                ref = found.group(1)
                room = expected[ref][1]
                self.assertTrue(line.startswith("- " + (room.get("name") or room["id"]) + " · "), line)
                actual.append(ref)
        self.assertTrue(actual)
        self.assertEqual(actual, list(expected))

    def test_the_facts_are_the_measured_design(self):
        facts = JUDGE.facts(LIVABLE)
        for said in ("الأرض: 18 × 28 م (504 م²)", "مقاس الدور من الخارج: 11.2 م", "وبُعده عن حد الأرض: الشمال 1.4 م، الجنوب 5.4 م، الشرق 1.4 م، الغرب 5.4 م", "بجانبها: ", "في جهة الشمال", "عدد الأدوار: 2", "غرفة نوم ٤ · bedroom · وحدة villa · 3.3 × 4.55 م",
                     "bedroom 4", "يفتح على: غرفة النوم الرئيسية", "خارج المبنى من جهة الغرب"):
            self.assertIn(said, facts)
        self.assertIn("## السطح", facts)
        self.assertIn("سطح · roof_deck", facts)
        self.assertNotIn("عدد الأدوار: 3", facts)
        street = {**LIVABLE, "site": {**LIVABLE["site"], "streets": ["N", "W"], "street_width_m": 40}}
        self.assertIn("الشوارع: الشمال، الغرب، وعرض شارع الشمال 40 م", JUDGE.facts(street))
        self.assertIn("ضلع الأرض على الشارع: الشمال 18 م وعمق الأرض عنه 28 م، الغرب 28 م وعمق الأرض عنه 18 م",
                      JUDGE.facts(street))
        twice = copy.deepcopy(LIVABLE)
        twice["levels"].insert(2, {"index": 2, "name": "الدور الثاني", "template": "upper"})
        self.assertIn("كل دور منها بهذا التوزيع نفسه", JUDGE.facts(twice))
        self.assertEqual(JUDGE.facts(twice).count("- غرفة نوم ٤ ·"), 1)
        store = {"meta": {"type": "warehouse"}, "levels": [{"index": 0, "name": "الأرضي", "template": "g"}], "floors": {"g": {"rooms": [
            {"id": "s", "name": "المخزن", "role": "storage", "rect": [0, 0, 20, 30], "docks": [{"count": 4, "edge": "W", "use": "shipping"}],
             "stations": [{"kind": "charger", "count": 2}],
             "racks": [{"h": 8}, {"h": 6}], "doors": [{"edge": "N", "offset": 2}, {"edge": "N", "offset": 9}]}]}}}
        for said in ("charger×2", "أرصفة تحميل 4 من جهة الغرب", "مجموعات أرفف 2 بارتفاع 8 م", "خارج المبنى من جهة الشمال (2 أبواب)"):
            self.assertIn(said, JUDGE.facts(store))


    def test_drawn_lane_segments_are_evidence_not_a_route_certification(self):
        lane = dict(x=0, z=0, w=1.2, d=8, kind="pedestrian")
        room = dict(id="r", name="تخزين", role="storage", rect=[10, 10, 15, 12],
                    lanes=[lane, dict(lane, x=14.5), dict(lane, x=4, w=3.5, kind="forklift"),
                           dict(lane, w=0), dict(lane, kind="zone"), dict(lane, kind=[])])
        model = {"levels": [{"index": 0, "template": "g"}], "floors": {"g": {"rooms": [room]}}}
        facts = JUDGE.facts(model)
        self.assertIn("مسار مشاة مرسومة 1، أقصر ضلع 1.2 م", facts)
        self.assertIn("مسار رافعات مرسومة 1، أقصر ضلع 3.5 م", facts)
        self.assertIn("لا تثبت الاتصال أو الفصل", facts)
        room["lanes"] = [dict(lane, x=-2)]
        self.assertNotIn("مقاطع مسار", JUDGE.facts(model))

    def test_what_he_asked_to_be_delivered_is_judged_by_the_files_and_the_report(self):
        # 25 Dec 2026: six flats were asked for with façades, areas and a comparison of two plots.
        rules, bare = JUDGE.request(LIVABLE, TEXT, [])
        self.assertIn("ملفات التسليم", rules)
        for file in ("الواجهات الأربع", "صور خارجية", "المساحة الصافية لكل شقة"):
            self.assertIn(file, bare)
        self.assertNotIn("<report>", bare)
        _, prompt = JUDGE.request(LIVABLE, TEXT, [], (), "الأفضل أرض 400 م²." + "ا" * 9000)
        self.assertIn("<report>\nالأفضل أرض 400 م²", prompt)
        self.assertLess(len(prompt) - len(bare), JUDGE.REPORT_CHARS + 100)
        for text, note in ((json.dumps({"report": "ملاحظة"}), "ملاحظة"), ("not json", ""), ("[]", ""), ('{"report": 5}', "")):
            self.assertEqual(OD._report(text), note)


class IndependentClaims(unittest.TestCase):
    def setUp(self):
        from designer_fake_api import VILLA
        self.model = DW.parsed_building(VILLA, None)
        self.rooms = JUDGE.indexed_rooms(self.model)

    def pending(self, text, demands=None):
        rows = D.requirements_for(self.model, [], text)
        model = self.model
        if demands is not None:
            reply = JUDGE.result(json.dumps({"demands": demands}), text, [])
            self.assertIsNotNone(reply)
            model = JUDGE.stamped(model, reply)
        checked = JUDGE.require_match(model, text, rows, managed=demands is None)
        return JUDGE.of(checked)["match"]["pending"]

    def test_a_room_label_cannot_assert_a_door_location_or_exclusion(self):
        kitchen = self.rooms["r14"][1]
        self.assertFalse(JUDGE.linked_rooms(kitchen, self.rooms["r1"][1]))
        evidence = [dict(op="room", ref="r14")]
        for text in ("المطبخ يفتح على مجلس الرجال", "المطبخ بجوار مجلس الرجال", "المطبخ قرب المدخل",
                     "المطبخ في الشمال", "المطبخ جهة الغرب", "المطبخ مع مصعد زجاجي",
                     "المطبخ بدون مصعد", "Kitchen next to terrace"):
            with self.subTest(text=text):
                kitchen["name"] = text
                self.assertTrue(self.pending(text, [dict(words=text, state="met", evidence=evidence)]))

    def test_a_genuine_wall_does_not_prove_another_claim_hidden_in_a_custom_name(self):
        room = self.rooms["r14"][1]
        self.assertTrue(JUDGE.linked_rooms(room, self.rooms["r15"][1]))
        proof = [dict(op="touches", ref="r14", other="r15")]
        for label, good in (("مشغل الزجاج", True), ("مشغل الزجاج قرب المدخل", False),
                            ("مشغل الزجاج يفتح على مجلس الرجال", False)):
            room["name"] = label
            self.assertEqual(JUDGE._covered(label + " بجوار غرفة الخادمة", proof, self.rooms, [], set()), good)
        near = self.rooms["r1"][1]
        self.assertTrue(JUDGE.linked_rooms(near, self.rooms["r4"][1]))
        for label, good in (("مشغل الزجاج", True), ("مشغل الزجاج يفتح على الحديقة", False)):
            near["name"] = label
            clauses = JUDGE._layout_phrases(self.model, label + " قرب المدخل", self.rooms,
                                            [JUDGE._words_for_match(label)])
            self.assertEqual(bool(clauses), good)

    def test_operators_are_kept_even_if_the_reader_drops_them(self):
        plot = "فيلا على أرض ٢٠×٣٠ م"
        count = "٤ غرف نوم"
        for sign in (">", "<", "≠", "≤", "≥", "❌"):
            text = plot + "، " + sign + " " + count
            with self.subTest(sign=sign):
                self.assertTrue(self.pending(text))
                self.assertTrue(self.pending(text, [dict(words=s, state="met") for s in (plot, count)]))
        self.assertTrue(self.pending(plot + "، من >دورين وملحق علوي"))
        self.assertTrue(self.pending(plot + "، بدون مصعد"))
        self.assertFalse(self.pending("ممكن فيلا؟"))
        self.assertFalse(self.pending(plot + "، مجلس رجال قرب المدخل؟"))
        self.assertFalse(self.pending(plot + "، من دورين وملحق علوي"))


class MeasuredUnits(unittest.TestCase):
    def test_managed_design_needs_only_the_verified_pair_and_its_unit(self):
        from designer_fake_api import VILLA
        model = DW.parsed_building(VILLA, None)
        for plot in ("٢٠×٣٠ م", "٢٠ × ٣٠م", "20x30 m", "20 في 30 متر"):
            with self.subTest(plot=plot):
                brief = "فيلا على أرض " + plot + "، أربع غرف نوم ومصعد."
                rows = D.requirements_for(model, [], brief)
                checked = JUDGE.require_match(model, brief, rows, managed=True)
                self.assertFalse(JUDGE.of(checked)["match"]["pending"])

    def test_no_free_unit_or_extra_claim(self):
        def covered(text, evidence=("ارض 20 30",)):
            return JUDGE._covered(text, None, {}, evidence, {"فيلا"})
        self.assertTrue(covered("فيلا على أرض ٢٠×٣٠ م"))
        self.assertFalse(covered("فيلا على أرض ٢٠×٣٠ م", ()))
        self.assertFalse(covered("فيلا على أرض ٢٠×٣٠ م", ("ارض 20 35",)))
        self.assertFalse(covered("فيلا على أرض ٢٠×٣٠ م", ("ارض 20", "30")))
        for text in ("م", "م أرض 20×30", "أرض 20×30، م", "أرض 20×30 م م", "أرض 20×30 م²",
                     "أرض 20×30 م2", "أرض 20×30 مم", "أرض 20×30 متر مربع", "أرض 20×30 م قرب المدخل",
                     "أرض 20×30 م ومختبر خاص", "أرض 20×30 م بدون مصعد", "أرض 20 30 م"):
            with self.subTest(text=text):
                self.assertFalse(covered(text))


class Paid(unittest.TestCase):
    def test_each_request_is_counted_inside_the_designs_own_limit(self):
        row = {"id": "11111111-1111-4111-8111-111111111111", "project_id": "p", "created_by": "a",
               "resume_command": {"brief": TEXT}, "checkpoint": {"cost_cents": 50.0}, "provider_calls": 1}
        store = Mock(patience_s=0)
        store._request.side_effect = lambda *a, **k: [{"id": row["id"]}]
        judge, correct, spent = OD._follow_ups(store, row, time.monotonic(), "الأفضل أرض 400 م²")
        found = [{"key": "k", "message": "عدد غرف النوم", "said": "عدد غرف النوم."}]
        replies = [OA.Result(reply(), 10_000, 2_000, "end_turn"), OA.Result("{}", 20_000, 3_000, "end_turn"),
                   OA.Result(reply(), 10_000, 2_000, "end_turn")]
        with patch.object(OA, "respond", side_effect=replies) as paid:
            first = judge(LIVABLE, found)
            correct(cut_off(), [{"code": "x", "room_ref": None, "message": "y"}])
            judge(LIVABLE, [], first["demands"])
        self.assertIn("الأفضل أرض 400 م²", str(paid.call_args_list[0].args[0]), "the judge reads the designer's own answer")
        self.assertEqual(first["misread"], [{"key": "k", "said": "عدد غرف النوم.", "why": MEANT}])
        self.assertEqual((spent["cents"], row["checkpoint"]["cost_cents"], row["provider_calls"]), (60.0, 110.0, 4))
        self.assertEqual([row["checkpoint"][k]["cost_cents"] for k in ("judgement", "correction", "judgement_again")], [16.0, 28.0, 16.0])
        self.assertEqual([c.args[1] for c in paid.call_args_list], [JUDGE.TIMEOUT_S, CORRECT.TIMEOUT_S, JUDGE.TIMEOUT_S])
        with patch.object(JUDGE, "facts", side_effect=RuntimeError), patch.object(OA, "respond") as paid:
            self.assertIsNone(judge(LIVABLE, found))
        paid.assert_not_called()
        with patch.object(OA, "respond", side_effect=OA.Unavailable("http_429")):
            self.assertIsNone(judge(LIVABLE, found))
        self.assertEqual(spent["cents"], 60.0)

    def test_it_ends_inside_what_a_shutdown_waits_for(self):
        import acs_workspace_http as HOST
        self.assertLessEqual(JUDGE.TIMEOUT_S + 30, HOST.SHUTDOWN_GRACE_S)


if __name__ == "__main__":
    unittest.main()
