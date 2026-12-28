"""A chat edit that changes how many rooms of a kind there are.

2026-12-08: a villa whose brief says «3 غرف نوم» was edited in the chat with
«أضف غرفة نوم» or «زد غرف النوم إلى ٤». The new version drew the fourth bedroom,
and its review blocked it: «عدد غرف النوم: طلبتَ 3، وفي التصميم 4. صحّح التصميم أو
غيّر طلبك قبل الاعتماد.» Only «اجعلها ٤ غرف نوم» (the count before the kind, as a
brief says it) was read. «أضف غرفتي نوم» was read as two bedrooms in all.

The owner's request is his newer word (acs_brief_check.follow_chat_request):
- a total said after the kind («غرف النوم إلى 4»، «اجعل الحمامات 8») is the new count;
- a step he says («أضف غرفتي نوم») is added to the count before, so a design that
  built another number is still flagged;
- a step he does not say («أضف غرفة نوم») follows the design, only when the design
  moved the way he asked and the version before held his count.
A request to keep the requirements, or one that adds something else to a room
(«أضف نافذة لغرفة النوم»), changes no count.

Offline: no network, no paid calls.
Run: python3 tests/remediation/test_room_count_chat.py
"""
import copy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import acs_brief_check as BC  # noqa: E402
from acs_plan_bridge import admit_bound_chat_edit_candidate, existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402

VILLA = json.loads((HERE / "fixtures" / "geometry" / "owner_villa_plan.json").read_text(encoding="utf-8"))
BRIEF = "فيلا دور أرضي فيها 3 غرف نوم و6 حمامات"
BEDROOMS, BATHROOMS = "عدد غرف النوم", "عدد الحمامات ودورات المياه"
SUFFIX = " صحّح التصميم أو غيّر طلبك قبل الاعتماد."
# Rooms the fixture has that a version can turn into another kind, so the plan stays whole.
TO_BEDROOM = ("level_0_maid_1", "level_0_dressing_1")
TO_BATHROOM = ("level_0_wash_1", "level_0_wash_2")


def turned(bedrooms=0, bathrooms=0, offices=0):
    """The villa (3 bedrooms, 6 bathrooms) with some rooms turned into another kind."""
    model = copy.deepcopy(VILLA)
    rooms = {r["id"]: r for r in model["floors"]["level_0"]["rooms"]}
    for i, rid in enumerate(TO_BEDROOM[:bedrooms]):
        rooms[rid].update(role="bedroom", name="غرفة نوم %d" % (4 + i))
    for i, rid in enumerate(TO_BATHROOM[:bathrooms]):
        rooms[rid].update(role="bathroom", name="حمام %d" % (7 + i))
    for rid in ("level_0_bedroom_2", "level_0_bedroom_1")[:offices]:
        rooms[rid].update(role="office", name="مكتب")
    return model


def follow(candidate, text, brief=BRIEF, before=None):
    return BC.follow_chat_request(before or VILLA, candidate, brief, BC.extract(brief), text)


def mismatches(model, rows, brief):
    blocking, _ = BC.check(model, rows, brief)
    return [f["message"] for f in blocking if f.get("code") == "REQUIREMENT_MISMATCH"]


def counts(rows):
    return {r["family"]: r["expected"] for r in rows if r.get("metric") == "stated_room_count"}


class TheRequestStatesATotal(unittest.TestCase):
    def test_a_count_said_after_the_kind_is_a_total(self):
        for text, family, n in (("زد غرف النوم إلى ٤", "bedroom", 4), ("اجعل غرف النوم ٤", "bedroom", 4),
                                ("اجعل عدد غرف النوم أربع", "bedroom", 4), ("غرف النوم: 4", "bedroom", 4),
                                ("خل غرف النوم خمس", "bedroom", 5), ("زد الحمامات إلى 8", "bathroom", 8),
                                ("اجعل دورات المياه 7", "bathroom", 7), ("اجعل المجالس 2", "majlis", 2)):
            with self.subTest(text=text):
                rows = [r for r in BC.request_rows(text) if r.get("metric") == "stated_room_count"]
                self.assertEqual([(r["family"], r["expected"], r.get("total")) for r in rows], [(family, n, True)])
                self.assertEqual(rows[0]["label"], BC._PLURAL[family])
        print("PASS: «غرف النوم إلى 4»، «اجعل الحمامات 8»: the kind, then his whole new count")

    def test_a_size_or_a_ruled_out_count_is_none(self):
        for text in ("اجعل عرض غرف النوم 4 م", "اجعل غرف النوم 4 × 4", "غرف النوم 4.5 × 4 م", "مساحة غرف النوم 20 م²",
                     "لا تجعل غرف النوم 4", "انقل غرف النوم إلى الدور الأول", "كبّر غرفة النوم إلى 5 × 4"):
            with self.subTest(text=text):
                self.assertEqual([r for r in BC.request_rows(text) if r.get("metric") == "stated_room_count"], [])
        print("PASS: a size, a ruled-out count or a move is no count")


class TheChatFollowsHisCount(unittest.TestCase):
    def test_each_way_he_says_one_more_bedroom(self):
        for text in ("أضف غرفة نوم", "زد غرف النوم إلى ٤", "اجعل غرف النوم ٤", "اجعل عدد غرف النوم أربع",
                     "اجعلها ٤ غرف نوم", "زد غرف النوم لتصبح 4"):
            with self.subTest(text=text):
                candidate = turned(bedrooms=1)
                brief, rows, changes = follow(candidate, text)
                self.assertEqual(changes, [(BEDROOMS, "3", "4")])
                row = next(r for r in rows if r.get("metric") == "stated_room_count" and r["family"] == "bedroom")
                self.assertEqual((row["expected"], row["shown"], row["source_id"], row["evidence"]),
                                 (4, "4", BC.CHAT_SOURCE, BEDROOMS + ": 4"))
                self.assertEqual(brief[row["source_span"]["start"]:row["source_span"]["end"]], row["evidence"])
                self.assertTrue(brief.endswith("\n" + BC.CHAT_LEAD + " (بدل 3): " + BEDROOMS + ": 4"))
                self.assertEqual(mismatches(candidate, rows, brief), [], "the fourth bedroom he asked for passes")
        print("PASS: «أضف غرفة نوم» and «زد غرف النوم إلى ٤» make the count 4, and the design passes")

    def test_one_bedroom_fewer(self):
        candidate = turned(offices=1)
        brief, rows, changes = follow(candidate, "احذف غرفة نوم")
        self.assertEqual(changes, [(BEDROOMS, "3", "2")])
        self.assertEqual(mismatches(candidate, rows, brief), [])

    def test_his_total_stands_whatever_was_built(self):
        candidate = turned(bedrooms=2)
        brief, rows, changes = follow(candidate, "زد غرف النوم إلى ٤")
        self.assertEqual((changes, counts(rows)["bedroom"]), ([(BEDROOMS, "3", "4")], 4))
        self.assertEqual(mismatches(candidate, rows, brief), [BEDROOMS + ": طلبتَ 4، وفي التصميم 5." + SUFFIX])
        print("PASS: «إلى ٤» with five built: the review still says the design has one too many")

    def test_the_step_he_says_is_added_to_the_count_before(self):
        brief, rows, changes = follow(turned(bedrooms=2), "أضف غرفتي نوم")
        self.assertEqual(changes, [(BEDROOMS, "3", "5")], "two more, not two in all")
        self.assertEqual(mismatches(turned(bedrooms=2), rows, brief), [])
        brief, rows, _ = follow(turned(bedrooms=1), "أضف غرفتي نوم")
        self.assertEqual(counts(rows)["bedroom"], 5)
        self.assertEqual(mismatches(turned(bedrooms=1), rows, brief), [BEDROOMS + ": طلبتَ 5، وفي التصميم 4." + SUFFIX])
        print("PASS: «أضف غرفتي نوم» is 3 + 2, and a design with only one more is flagged")

    def test_a_step_he_does_not_say_follows_the_design_that_moved_his_way(self):
        self.assertEqual(follow(turned(bedrooms=2), "أضف غرفة نوم")[2], [(BEDROOMS, "3", "5")])
        candidate = turned(offices=1)
        brief, rows, changes = follow(candidate, "أضف غرفة نوم")
        self.assertEqual(changes, [], "the design went the other way: his count stays")
        self.assertEqual(mismatches(candidate, rows, brief), [BEDROOMS + ": طلبتَ 3، وفي التصميم 2." + SUFFIX])

    def test_bathrooms(self):
        self.assertEqual(follow(turned(bathrooms=1), "أضف حمام")[2], [(BATHROOMS, "6", "7")])
        self.assertEqual(follow(turned(bathrooms=2), "أضف حمامين")[2], [(BATHROOMS, "6", "8")])
        self.assertEqual(follow(turned(bathrooms=2), "زد الحمامات إلى 8")[2], [(BATHROOMS, "6", "8")])
        # «لكل غرفة»: the number is per room, so the design's own count follows.
        self.assertEqual(follow(turned(bathrooms=2), "أضف حمام لكل غرفة نوم إضافية")[2], [(BATHROOMS, "6", "8")])
        print("PASS: «أضف حمام»، «أضف حمامين»، «زد الحمامات إلى 8»")

    def test_each_kind_takes_the_verb_said_before_it(self):
        candidate = turned(bedrooms=1, bathrooms=1)
        brief, rows, changes = follow(candidate, "احذف حمامًا وأضف غرفة نوم")
        self.assertEqual(changes, [(BEDROOMS, "3", "4")], "the bathroom he removed was added: not his count")
        self.assertEqual(mismatches(candidate, rows, brief), [BATHROOMS + ": طلبتَ 6، وفي التصميم 7." + SUFFIX])
        self.assertEqual(follow(candidate, "أضف غرفة نوم وحمامًا")[2], [(BEDROOMS, "3", "4"), (BATHROOMS, "6", "7")])


class NothingElseChanges(unittest.TestCase):
    def test_requests_that_change_no_count(self):
        for text, candidate in (("أضف نافذة لغرفة النوم", turned()),
                                ("أضف غرفة نوم مع الحفاظ على المتطلبات", turned(bedrooms=1)),
                                ("عالج الملاحظة التالية مع الحفاظ على المتطلبات المؤكدة: زد غرف النوم إلى ٤", turned(bedrooms=1)),
                                ("اجعل عرض غرف النوم 4 م", turned(bedrooms=1)),
                                ("اجعل غرفة النوم الرئيسية أكبر", turned(bedrooms=1)),
                                ("انقل غرفة النوم إلى الشرق", turned(bedrooms=1))):
            with self.subTest(text=text):
                brief, rows, changes = follow(candidate, text)
                self.assertEqual((brief, changes), (BRIEF, []))
                self.assertEqual(counts(rows), {"bedroom": 3, "bathroom": 6})
        print("PASS: keeping the requirements, a window, a size or a move changes no count")

    def test_a_version_before_that_missed_his_count_is_not_a_base(self):
        before = turned(offices=1)            # 2 bedrooms against his 3
        self.assertEqual(follow(VILLA, "أضف غرفة نوم", before=before)[2], [])

    def test_a_brief_without_the_count(self):
        brief = "فيلا دور أرضي"
        self.assertEqual(follow(turned(bedrooms=1), "أضف غرفة نوم", brief=brief)[1:], ([r for r in BC.extract(brief)], []))


class FirstInstructionInAnEdit(unittest.TestCase):
    """The initial description did not give the details requested in this edit."""

    def test_new_measures_are_not_limited_to_a_type_of_building(self):
        for brief, request, metric, kind, expected in (
                ("مدرسة", "أريد ١٢ فصلًا", "stated_room_count", "classroom", 12),
                ("مستشفى", "أريد ٢٠ سريرًا", "stated_room_count", "bed", 20),
                ("مبنى إداري", "أحتاج ٤ مكاتب", "stated_room_count", "office", 4),
                ("عمارة", "أريد ٣ شقق في كل دور", "stated_units_per_level", None, 3),
                ("مستودع", "أريد ٥ أرصفة تحميل", "stated_dock_count", None, 5),
                ("مستودع", "اجعل الارتفاع الصافي ٨ م", "stated_clear_height_m", None, 8),
                ("فندق", "أريد ٢٠ موقف", "stated_parking_count", None, 20),
                ("فيلا", "أضف مسبح", "stated_space_present", "pool", 1),
                ("فيلا", "اجعل المطبخ من ٤ × ٥ إلى ٥ × ٦ م", "stated_room_size_m", "kitchen", 30),
                ("متحف", "اجعل المدخل من الشمال", "stated_entrance_side", "main", "N")):
            with self.subTest(request):
                original = BC.none_stated(brief)
                updated, rows, changes = BC.follow_chat_request({}, {}, brief, original, request)
                self.assertEqual(BC.none_stated(brief), original)
                row, = rows
                self.assertEqual((row["metric"], row.get("family") or row.get("key") or row.get("role"),
                                  row["expected"]), (metric, kind, expected))
                self.assertEqual((row["source_id"], row["evidence"]), (BC.CHAT_SOURCE, request))
                start, end = (row["source_span"][key] for key in ("start", "end"))
                self.assertEqual(updated[start:end], request)
                self.assertEqual(changes, [], "there was no previous value to describe as replaced")
                self.assertEqual(BC.current_rows(rows, updated), rows)

    def test_two_new_totals_then_a_correction_do_not_duplicate_or_keep_the_old_count(self):
        brief = "فيلا 🏠 دورين"
        request = "أريد ٤ غرف نوم و٣ حمامات"
        new, rows, _ = follow(VILLA, request, brief=brief)
        self.assertEqual(new.count(request), 1)
        self.assertEqual(counts(rows), {"bedroom": 4, "bathroom": 3})
        ids = [r["id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)))
        held = BC.follow_chat_request(VILLA, VILLA, new, rows, "انقل نافذة الصالة")
        self.assertEqual(held, (new, rows, []))
        latest, now, changes = BC.follow_chat_request(VILLA, VILLA, new, rows, "اجعل غرف النوم ٥")
        self.assertEqual(counts(now), {"bedroom": 5, "bathroom": 3})
        self.assertEqual([r["id"] for r in now], ids)
        self.assertEqual(changes, [(BEDROOMS, "4", "5")])
        self.assertEqual(counts(rows), {"bedroom": 4, "bathroom": 3})
        for row in now:
            span = row["source_span"]
            self.assertEqual(latest[span["start"]:span["end"]], row["evidence"])

    def test_no_guessed_totals_from_steps_scope_landmarks_or_uncertainty(self):
        brief = "فيلا دورين"
        for request in ("أضف غرفتي نوم", "أضف ٣ مواقف", "أضف بابًا قرب المسبح", "أريد مسبح، بدون مسبح",
                        "أريد مكتب قرب ٣ غرف نوم", "أريد موقفان إضافيان", "اجعل غرف النوم ٤ أو ٥",
                        "أريد ٣ غرف نوم، أريد ٤ غرف نوم", "أريد ٤ غرف نوم؟", "لا أريد ٤ غرف نوم",
                        "اجعل غرف النوم ٤ لكل شقة", "أريد ٣ غرف نوم بالشقة الخلفية", "أريد ٣ غرف نوم في الدور الأول",
                        "أريد المطبخ ٤ × ٥ م للشقة الخلفية", "أريد غرفة نوم ٣ × ٣ م في كل شقة",
                        "اجعل غرف النوم ٤ مع الحفاظ على المتطلبات"):
            with self.subTest(request):
                self.assertEqual(follow(VILLA, request, brief=brief), (brief, BC.extract(brief), []))
        for request in ("اجعل غرف النوم ٤ لكل شقة", "اجعل غرف النوم ٤ أو ٥", "أريد ٤ غرف نوم؟"):
            self.assertEqual(follow(VILLA, request), (BRIEF, BC.extract(BRIEF), []))

    def test_an_addition_does_not_turn_a_separate_total_into_a_step(self):
        for text in ("أضف مسبح، أريد ٤ غرف نوم", "أضف مسبح وأريد ٤ غرف نوم"):
            for initial in ("فيلا دورين", BRIEF):
                new, rows, _ = follow(VILLA, text, brief=initial)
                self.assertEqual(counts(rows)["bedroom"], 4)
                self.assertTrue(any(r.get("key") == "pool" for r in rows))
                self.assertTrue(any(BEDROOMS in note for note in mismatches(VILLA, rows, new)))
        _, rows, _ = follow(VILLA, "أضف غرفتي نوم، و٣ حمامات", brief="فيلا دورين")
        self.assertEqual(counts(rows), {})

    def test_unmet_first_request_needs_its_own_approval(self):
        # The candidate changed only the majlis name, leaving four bedrooms.
        model = json.loads((HERE / "fixtures/villa_program/villa_livable.json").read_text(encoding="utf-8"))["model"]
        brief = "فيلا دورين"
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        first = ws.propose(copy.deepcopy(model), brief=brief, requirements=BC.extract(brief), expected_head=None, note="V1")
        self.assertEqual(ws.review(first.id)["issues"], [])
        model["floors"]["ground"]["rooms"][0]["name"] += " الرئيسي"
        request = "اجعل غرف النوم ٥"
        notes = [{"text": request + "\nمعرّف متابعة التعديل: task:0f6f3f3c-1a2b-4c3d-9e8f-0a1b2c3d4e5f"}]
        edited = admit_bound_chat_edit_candidate(ws, notes, expected_head=first.id, candidate=model)
        self.assertEqual(edited.brief, brief + "\n" + BC.CHAT_LEAD + ": " + request)
        self.assertEqual(first.brief, brief)
        issue, = ws.review(edited.id)["issues"]
        self.assertEqual(issue["code"], "REQUIREMENT_MISMATCH")
        self.assertEqual(issue["ask"]["drawn"], "4")
        self.assertTrue(issue["ask"]["edit"])
        self.assertEqual(issue["ask"]["tick"], "أقبل 4 بدل 5")
        approval = dict(expected_head=edited.id, actor_label="QA", confirmed=True, acknowledge_concept_only=True)
        for keys in ([], ["wrong-version"]):
            with self.assertRaises(PlanError) as refused:
                ws.approve(edited.id, acknowledge_unmet=keys, **approval)
            self.assertEqual(refused.exception.code, "UNMET_ACKNOWLEDGEMENT_REQUIRED")
        receipt = ws.approve(edited.id, acknowledge_unmet=[issue["ask"]["key"]], **approval)
        self.assertEqual(receipt.revision_id, edited.id)


class TheNewVersionIsHeldToIt(unittest.TestCase):
    def test_the_bedroom_asked_for_in_the_chat_is_the_new_count(self):
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        rows = BC.extract(BRIEF)
        first = ws.propose(copy.deepcopy(VILLA), brief=BRIEF, requirements=copy.deepcopy(rows),
                           expected_head=None, note="V1")
        issues = [i for i in ws.review(first.id)["issues"] if i.get("code") == "REQUIREMENT_MISMATCH"]
        self.assertEqual(issues, [])
        notes = [{"text": "حوّل غرفة الخادمة إلى غرفة نوم، أضف غرفة نوم\nمعرّف متابعة التعديل: task:0f6f3f3c-1a2b-4c3d-9e8f-0a1b2c3d4e5f"}]
        edited = admit_bound_chat_edit_candidate(ws, notes, expected_head=first.id, candidate=turned(bedrooms=1))
        issues = [i["message"] for i in ws.review(edited.id)["issues"] if i.get("code") == "REQUIREMENT_MISMATCH"]
        self.assertEqual(issues, [], "«طلبتَ 3، وفي التصميم 4» no longer blocks the bedroom he asked for")
        row = next(r for r in json.loads(edited.requirements_json) if r["id"] == "brief-room-count")
        self.assertEqual((row["expected"], row["shown"], row["source_id"], row["evidence"]),
                         (4, "4", BC.CHAT_SOURCE, BEDROOMS + ": 4"))
        self.assertTrue(edited.brief.endswith("\n" + BC.CHAT_LEAD + " (بدل 3): " + BEDROOMS + ": 4"))
        self.assertEqual(edited.model["meta"]["assumptions"][0],
                         "غيّر تعديلك بالكتابة طلبك: عدد غرف النوم من 3 إلى 4. تُراجع هذه النسخة على طلبك الجديد.")
        print("PASS: the new version is held to 4 bedrooms, and the review passes it")



class AValueHeTypedInABox(unittest.TestCase):
    """Reading step 1, B5: a written edit takes the place of a number he typed only when the new plan does what
    the edit says. Else his entry stays, and what was read in the edit is a line he is asked about beside it."""

    def after(self, text, more, source="brief:form"):
        rows = [dict(r, source_id=source) if r.get("metric") == "stated_room_count" else r for r in BC.extract(BRIEF)]
        candidate = turned(bedrooms=more)
        brief, rows, changes = BC.follow_chat_request(VILLA, candidate, BRIEF, rows, text)
        return self.bedrooms(rows), changes, BC.check(candidate, rows, brief)[0], (brief, rows)

    @staticmethod
    def bedrooms(rows):
        return [(r["expected"], r["source_id"]) for r in rows if r.get("label") == BEDROOMS]

    def test_the_plan_keeps_what_he_typed(self):
        kept, changes, found, _ = self.after("خل غرف النوم 5", 0)
        self.assertEqual((kept, changes), ([(3, "brief:form"), (5, BC.CHAT_SOURCE)], []))
        mine = [i for i in found if "غرف النوم" in i["message"]]
        self.assertEqual([i["ask"]["tick"] for i in mine], ["أقبل 3 بدل 5"], "asked once, about the edit alone")

    def test_a_number_the_plan_already_missed_still_holds(self):
        """He typed 5, the plan holds 3, and a written edit to 6 is not done: his 5 still blocks, the 6 is asked."""
        rows = [dict(r, source_id="brief:form", expected=5) if r.get("label") == BEDROOMS else r for r in BC.extract(BRIEF)]
        _, rows, changes = BC.follow_chat_request(VILLA, turned(bedrooms=0), BRIEF, rows, "خل غرف النوم 6")
        self.assertEqual((self.bedrooms(rows), changes), ([(5, "brief:form"), (6, BC.CHAT_SOURCE)], []))

    def test_a_number_he_confirmed_holds_as_one_he_typed(self):
        self.assertEqual(self.after("خل غرف النوم 5", 0, BC.CONFIRMED_ID)[0], [(3, BC.CONFIRMED_ID), (5, BC.CHAT_SOURCE)])

    def test_the_plan_does_what_the_edit_says(self):
        kept, changes, _, _ = self.after("خل غرف النوم 4", 1)
        self.assertEqual((kept, changes), ([(4, BC.CHAT_SOURCE)], [(BEDROOMS, "3", "4")]))

    def test_a_number_only_read_in_his_words_follows_the_edit(self):
        self.assertEqual(self.after("خل غرف النوم 5", 0, "brief:text")[0], [(5, BC.CHAT_SOURCE)])

    def test_the_next_edit_takes_the_place_of_the_line_beside(self):
        brief, rows = self.after("خل غرف النوم 5", 0)[3]
        _, rows, changes = BC.follow_chat_request(VILLA, turned(bedrooms=1), brief, rows, "خل غرف النوم 4")
        self.assertEqual(self.bedrooms(rows), [(4, BC.CHAT_SOURCE)])
        self.assertEqual(changes, [(BEDROOMS, "3", "4")])


if __name__ == "__main__":
    unittest.main(verbosity=1)
