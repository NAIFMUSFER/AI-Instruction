"""Loading docks a brief states, read by use and summed.

The owner's AI-designer warehouse (2026-12-06, head revision
plan_058ca09e88a4423c81c2daa5e860ec51) asked for «ورصيفان للاستلام ورصيفان
للشحن»: four docks, two for receiving and two for shipping. The brief row read
2 (its two numbers were alike, so one was kept), and the review said «أرصفة
التحميل: طلبتَ 2، وفي التصميم 4» and refused a design that drew all four.

One reader (warehouse_planning.brief_docks) now reads the docks by use for the
review row (acs_brief_check) and for the warehouse's own blocking finding. A
stored row read from a brief is a reading of that brief: where a version is
reviewed, it stands for what the reader reads now, and nothing stored changes.
The fixture is that revision as saved (its stored model and content hashes).

Offline: no network, no paid calls.
Run: python3 tests/remediation/test_dock_count_by_use.py
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import acs_brief_check as B  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import warehouse_planning as W  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_review import PlanError, PlanWorkspace, digest  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402

FIXTURE = HERE / "fixtures" / "brief_check" / "receiving_shipping_docks.json"
WORDS = HERE / "fixtures" / "brief_check" / "dock_words.json"
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
STORED_MODEL_HASH = "43183d4421e3ff6266f70125164655b789d5454bfdd1ab3db33b13e28541ec82"
STORED_CONTENT_HASH = "151c5b7939ba99ed688de89865ca4d6f177ea4e11f7dca9c50be4d537b326d19"
OWNER_WORDS = "رصيفان للاستلام ورصيفان للشحن"
ROW_ID = "brief-dock-count"
FIX = " صحّح التصميم أو غيّر طلبك قبل الاعتماد."    # every blocking row ends so


def saved():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def warehouse(receiving=2, shipping=2, own_use=True, rooms_say_use=True):
    """The owner's warehouse with its two dock groups set to these counts. Without
    ``own_use`` a group's use is its room's; without ``rooms_say_use`` neither its
    room's role nor its name says one."""
    model = copy.deepcopy(saved()["model"])
    for room in model["floors"]["level_0"]["rooms"]:
        for dock in room.get("docks") or []:
            dock["count"] = receiving if dock["use"] == "receiving" else shipping
            if not own_use:
                del dock["use"]
                if not rooms_say_use:
                    room.update(role="loading", name="منطقة الأرصفة")
    return model


def dock_row(rows):
    found = [r for r in rows if r.get("metric") == "stated_dock_count"]
    return found[0] if len(found) == 1 else found or None


def blocking(model, rows, brief):
    return {i["requirement_id"]: i["message"] for i in B.check(model, rows, brief)[0]}


def told(model, rows, brief):
    return {i["requirement_id"]: i["message"] for i in B.check(model, rows, brief)[1]}


def reading(brief):
    found = W.brief_docks(brief)
    return found and (found["total"], found["by_use"])


class Reader(unittest.TestCase):
    """warehouse_planning.brief_docks: counts by use summed, one number per use."""

    def test_the_owners_brief_is_four_docks_two_of_each(self):
        brief = saved()["brief"]
        found = W.brief_docks(brief)
        self.assertEqual((found["total"], found["by_use"]), (4, {"receiving": 2, "shipping": 2}))
        self.assertEqual(brief[found["span"][0]:found["span"][1]], OWNER_WORDS)
        self.assertEqual(W.brief_dock_count(brief), 4)

    def test_docks_of_different_uses_are_summed(self):
        for brief, total, uses in (
                ("3 أرصفة استلام و2 أرصفة شحن", 5, {"receiving": 3, "shipping": 2}),
                ("رصيف استلام واحد ورصيف شحن", 2, {"receiving": 1, "shipping": 1}),
                ("2 receiving docks and 2 shipping docks", 4, {"receiving": 2, "shipping": 2}),
                ("للاستلام رصيفان وللشحن ثلاثة أرصفة", 5, {"receiving": 2, "shipping": 3}),
                ("ثلاثة أرصفة للاستلام و2 للشحن", 5, {"receiving": 3, "shipping": 2}),
                ("رصيفا تفريغ وثلاثة أرصفة صادر", 5, {"receiving": 2, "shipping": 3}),   # the dual before its noun
                ("أضف رصيفًا للاستلام", 1, {"receiving": 1})):
            with self.subTest(brief=brief):
                self.assertEqual(reading(brief), (total, uses))
                self.assertEqual(W.brief_dock_count(brief), total)

    def test_loading_docks_without_a_use_are_one_count(self):
        self.assertEqual(reading("رصيفين تحميل"), (2, {}))
        self.assertEqual(reading("رصيفان للاستلام والشحن"), (2, {}))
        self.assertEqual(reading("6 loading docks"), (6, {}))

    def test_the_same_use_said_twice_is_counted_once_at_its_larger_number(self):
        self.assertEqual(reading("رصيفان للاستلام في الخلف، ورصيفان للاستلام أيضًا"), (2, {"receiving": 2}))
        self.assertEqual(reading("رصيفان للاستلام، و3 أرصفة للاستلام"), (3, {"receiving": 3}))

    def test_a_total_that_is_the_sum_of_its_uses_is_the_same_four(self):
        for brief in ("4 أرصفة: رصيفين للاستلام ورصيفين للشحن", "4 أرصفة تحميل منها 2 للاستلام و2 للشحن"):
            with self.subTest(brief=brief):
                found = W.brief_docks(brief)
                self.assertEqual((found["total"], found["by_use"], found["agrees"]),
                                 (4, {"receiving": 2, "shipping": 2}, True))

    def test_a_total_his_counts_by_use_do_not_make_keeps_both(self):
        found = W.brief_docks("4 أرصفة: رصيف للاستلام ورصيفين للشحن")
        self.assertEqual((found["total"], found["stated_total"], found["by_use"], found["agrees"], found["least"]),
                         (4, 4, {"receiving": 1, "shipping": 2}, False, 3))
        self.assertEqual(W.brief_dock_count("4 أرصفة: رصيف للاستلام ورصيفين للشحن"), 4)

    def test_a_walkway_and_a_dock_he_does_not_want_are_not_docks(self):
        for brief in ("رصيف المشاة", "رصيف المشاة بعرض 2 م", "ممر ورصيف للمشاة", "بدون رصيف شحن"):
            with self.subTest(brief=brief):
                self.assertIsNone(W.brief_docks(brief))
        self.assertEqual(reading("بدون رصيف شحن، ورصيفان للاستلام"), (2, {"receiving": 2}))
        self.assertEqual(reading("لا نحتاج رصيف شحن، ورصيفان للاستلام"), (2, {"receiving": 2}))


class DockWords(unittest.TestCase):
    """Owner's decision (round 6), read alike by every reader of a brief's docks
    (fixtures/brief_check/dock_words.json; test_dock_words.mjs reads the same cases
    with brief-program.mjs and viewer.js): «تحميل وتفريغ» / «تحميل/تفريغ» together
    are a count with no side, «تفريغ» alone is receiving, «تحميل» alone has no side
    unless the brief also gives a receiving count of its own and no shipping count."""

    def test_the_shared_cases(self):
        for case in json.loads(WORDS.read_text(encoding="utf-8"))["cases"]:
            with self.subTest(brief=case["brief"]):
                uses = {use: case[use] for use in W.DOCK_USES if case[use] is not None}
                self.assertEqual(reading(case["brief"]), (case["total"], uses))
                row = dock_row(B.extract(case["brief"]))
                self.assertEqual((row["expected"], row.get("by_use")), (case["total"], uses or None))

    def test_a_receiving_count_inside_a_loading_total_is_part_of_it(self):
        found = W.brief_docks("4 أرصفة تحميل منها 2 للاستلام")
        self.assertEqual((found["total"], found["by_use"], found["agrees"]), (4, {"receiving": 2}, False))
        self.assertEqual(reading("4 أرصفة تحميل منها 2 للاستلام و2 للشحن"), (4, {"receiving": 2, "shipping": 2}))

    def test_loading_doors_beside_receiving_ones_are_the_shipping_side(self):
        self.assertEqual(reading("3 أبواب تحميل"), (3, {}))
        self.assertEqual(reading("رصيفان للاستلام و3 أبواب تحميل"), (5, {"receiving": 2, "shipping": 3}))
        self.assertEqual(reading("3 receiving docks and 2 loading docks"), (5, {"receiving": 3, "shipping": 2}))

    def test_a_design_room_named_for_loading_is_read_the_same_way(self):
        """The design's dock groups (docks_by_use): a room named for loading alone is the
        shipping side beside a receiving room, and any dock otherwise."""
        def named(receiving_room, shipping_room):
            model = warehouse(2, 2, own_use=False)
            for room in model["floors"]["level_0"]["rooms"]:
                if room.get("docks"):
                    room["name"] = receiving_room if room.pop("role") == "receiving" else shipping_room
            return B.docks_by_use(model)
        self.assertEqual(named("أرصفة الاستلام", "أرصفة التحميل"), {"receiving": 2, "shipping": 2})
        self.assertEqual(named("أرصفة التفريغ", "أرصفة التحميل"), {"receiving": 2, "shipping": 2})
        self.assertIsNone(named("أرصفة التحميل والتفريغ", "أرصفة التحميل"))
        self.assertIsNone(named("أرصفة التحميل", "أرصفة التحميل"))


class BriefRow(unittest.TestCase):
    """acs_brief_check: the row holds the total, the counts by use and their words."""

    def test_the_owners_row_is_four_two_for_receiving_and_two_for_shipping(self):
        brief = saved()["brief"]
        row = dock_row(B.extract(brief))
        self.assertEqual((row["expected"], row["by_use"], row["shown"], row["label"]),
                         (4, {"receiving": 2, "shipping": 2}, "4 (2 للاستلام و2 للشحن)", "عدد أرصفة التحميل"))
        span = row["source_span"]
        self.assertEqual((row["evidence"], brief[span["start"]:span["end"]]), (OWNER_WORDS, OWNER_WORDS))

    def test_loading_docks_without_a_use_have_no_counts_by_use(self):
        row = dock_row(B.extract("رصيفين تحميل"))
        self.assertEqual((row["expected"], row["shown"], "by_use" in row), (2, "2", False))

    def test_english_docks_are_read_by_use(self):
        row = dock_row(B.extract("2 receiving docks and 2 shipping docks"))
        self.assertEqual((row["expected"], row["by_use"]), (4, {"receiving": 2, "shipping": 2}))

    def test_a_contradicting_total_is_the_row_and_both_numbers_are_shown(self):
        row = dock_row(B.extract("4 أرصفة: رصيف للاستلام ورصيفين للشحن"))
        self.assertEqual((row["expected"], row["by_use"]), (4, {"receiving": 1, "shipping": 2}))
        self.assertEqual(row["shown"], "4 (وفي وصفك أيضًا 1 للاستلام و2 للشحن، ومجموعها 3)")


class Check(unittest.TestCase):
    """The design is held to the total and, where its groups say their use, to each use."""

    brief = saved()["brief"]

    def rows(self, brief=None):
        return B.extract(brief or self.brief)

    def test_the_owners_design_meets_his_four_docks(self):
        self.assertEqual(blocking(warehouse(), self.rows(), self.brief), {})

    def test_each_use_is_compared_where_the_groups_say_their_use(self):
        want = "أرصفة الاستلام: طلبتَ 2، وفي التصميم 1. أرصفة الشحن: طلبتَ 2، وفي التصميم 3." + FIX
        self.assertEqual(blocking(warehouse(1, 3), self.rows(), self.brief)[ROW_ID], want)
        # No ``use`` on the groups: their rooms (receiving / shipping) say it.
        self.assertEqual(blocking(warehouse(1, 3, own_use=False), self.rows(), self.brief)[ROW_ID], want)
        # Neither: only the total is compared, and four is four.
        self.assertEqual(blocking(warehouse(1, 3, own_use=False, rooms_say_use=False), self.rows(), self.brief), {})

    def test_a_short_total_says_what_he_asked_for_by_use(self):
        self.assertEqual(blocking(warehouse(1, 2), self.rows(), self.brief)[ROW_ID],
                         "أرصفة التحميل: طلبتَ 4 (2 للاستلام و2 للشحن)، وفي التصميم 3." + FIX)

    def test_one_use_stated_is_compared_alone(self):
        brief = "بدون رصيف شحن، ورصيفان للاستلام"
        self.assertEqual(blocking(warehouse(2, 0), self.rows(brief), brief), {})
        self.assertEqual(blocking(warehouse(1, 1), self.rows(brief), brief)[ROW_ID],
                         "أرصفة الاستلام: طلبتَ 2، وفي التصميم 1." + FIX)

    def test_his_own_contradiction_is_told_not_blocking_and_names_both_numbers(self):
        brief = "4 أرصفة: رصيف للاستلام ورصيفين للشحن"
        rows = self.rows(brief)
        self.assertEqual(blocking(warehouse(), rows, brief), {})
        note = [i for i in B.check(warehouse(), rows, brief)[1] if i["requirement_id"] == ROW_ID]
        self.assertEqual([(i["code"], i["severity"]) for i in note], [("BRIEF_NOT_COMPARED", "advisory")])
        self.assertEqual(note[0]["message"],
                         "أرصفة التحميل: عددها في وصفك 4، ومجموع ما ذكرته لكل استخدام 3 (1 للاستلام و2 للشحن)، "
                         "وفي التصميم 4. حدّد العدد الذي تريده؛ هذه ملاحظة لا تمنع الاعتماد.")

    def test_generic_docks_compare_the_total_only(self):
        brief = "رصيفين تحميل"
        self.assertIn("أرصفة التحميل: طلبتَ 2، وفي التصميم 4.", blocking(warehouse(), self.rows(brief), brief)[ROW_ID])
        self.assertEqual(blocking(warehouse(1, 1), self.rows(brief), brief), {})


class StoredRow(unittest.TestCase):
    """The owner's saved revision: its stored dock row read 2; it is approvable now."""

    def setUp(self):
        self.data = saved()

    def test_the_fixture_is_the_saved_revision_with_its_reading_of_that_day(self):
        data = self.data
        self.assertEqual(digest(data["model"]), STORED_MODEL_HASH)
        self.assertEqual(digest({"model": data["model"], "requirements": data["requirements"],
                                 "brief": data["brief"], "locks": []}), STORED_CONTENT_HASH)
        row = dock_row(data["requirements"])
        self.assertEqual((row["expected"], row["evidence"], row["source_id"]), (2, "ورصيفان", "brief:text"))

    def test_the_stored_row_stands_for_the_brief_as_read_now(self):
        stored = copy.deepcopy(self.data["requirements"])
        rows = B.current_rows(stored, self.data["brief"])
        self.assertEqual(stored, self.data["requirements"])                  # nothing stored changes
        row = dock_row(rows)
        self.assertEqual((row["id"], row["expected"], row["by_use"], row["evidence"]),
                         (ROW_ID, 4, {"receiving": 2, "shipping": 2}, OWNER_WORDS))
        self.assertEqual([r for r in rows if r["metric"] != "stated_dock_count"],
                         [r for r in stored if r["metric"] != "stated_dock_count"])

    def test_the_stale_row_has_no_blocking_dock_finding(self):
        data = self.data
        self.assertNotIn(ROW_ID, blocking(data["model"], data["requirements"], data["brief"]))
        self.assertNotIn(ROW_ID, told(data["model"], data["requirements"], data["brief"]))

    def test_the_saved_revision_reviews_as_approvable(self):
        data = self.data
        ws = PlanWorkspace(existing_geometry_verifier)
        rev = ws.propose(data["model"], brief=data["brief"], requirements=data["requirements"],
                         expected_head=None, note="saved")
        self.assertEqual((rev.model_hash, rev.content_hash), (STORED_MODEL_HASH, STORED_CONTENT_HASH))
        review = ws.review(rev.id)
        self.assertNotIn(ROW_ID, {i.get("requirement_id") for i in review["issues"]})
        self.assertEqual(review["scopes"]["program"], "PASS")
        self.assertTrue(review["can_approve"])

    def test_the_persisted_revision_is_shown_and_approved_with_nothing_stored_changed(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        rev = S.workspace(store, PROJECT, ACTOR).propose(
            self.data["model"], brief=self.data["brief"], requirements=self.data["requirements"],
            expected_head=None, note="saved")
        store.save_revision(PROJECT, actor_id=ACTOR, revision=rev, expected_head=None)

        view = S.view(store, PROJECT, ACTOR)
        row = dock_row(view["requirements"])
        self.assertEqual((row["id"], row["expected"], row["shown"]), (ROW_ID, 4, "4 (2 للاستلام و2 للشحن)"))
        self.assertNotIn(ROW_ID, {f.get("requirement_id") for f in view["review_findings"]})

        execute_persisted_plan_command(store, PROJECT, {"action": "approve", "expected_head": rev.id, "confirmed": True,
                                                        "acknowledge_concept_only": True},
                                       actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        after = S.workspace(store, PROJECT, ACTOR)
        self.assertEqual(after.baseline, rev.id)
        kept = after.get(rev.id)
        self.assertEqual((kept.requirements_json, kept.model_hash, kept.content_hash),
                         (rev.requirements_json, STORED_MODEL_HASH, STORED_CONTENT_HASH))

    def test_rows_of_his_decisions_stay_as_he_made_them(self):
        brief = self.data["brief"]
        decided = [dict(dock_row(self.data["requirements"]), source_id="review:owner")]
        self.assertEqual(B.current_rows(decided, brief), decided)
        self.assertIn("أرصفة التحميل: طلبتَ 2، وفي التصميم 4.", blocking(self.data["model"], decided, brief)[ROW_ID])

    def test_a_current_row_is_kept_as_it_is(self):
        brief = self.data["brief"]
        rows = B.extract(brief)
        self.assertIs(dock_row(B.current_rows(rows, brief)), dock_row(rows))

    def test_only_the_briefs_own_words_are_read_again(self):
        brief = (self.data["brief"] + "\n" + B.CHAT_LEAD + " (بدل 10): عدد المواقف: 20، وأضف رصيفين للشحن"
                 + "\nقرار المالك في المراجعة (بدل 650 م²): 3 أرصفة استلام")
        self.assertEqual(dock_row(B.current_rows(self.data["requirements"], brief))["expected"], 4)

    def test_a_brief_that_now_states_no_docks_has_no_dock_row(self):
        stale = [{"id": ROW_ID, "metric": "stated_dock_count", "source": "requested", "source_id": "brief:text",
                  "confirmed": True, "evidence": "رصيف", "expected": 1, "source_span": {"start": 0, "end": 4}}]
        self.assertEqual(B.current_rows(stale, "رصيف المشاة بعرض 2 م"), [])


class ReviewPacket(unittest.TestCase):
    """The step-3 review file (tools/acs_plan_review_packet) lists the rows its own
    review holds: the dock row as the brief reads now, not the stored «2»."""

    def packet(self, model=None):
        from tools.acs_plan_review_packet import build_review_packet
        data = saved()
        ws = PlanWorkspace(existing_geometry_verifier)
        rev = ws.propose(model or data["model"], brief=data["brief"], requirements=data["requirements"],
                         expected_head=None, note="saved")
        return rev, json.loads(build_review_packet(ws, rev.id)["payload_json"])

    def test_the_packet_lists_the_dock_row_as_read_now(self):
        rev, p = self.packet()
        brief = saved()["brief"]
        row = dock_row(p["requirements"])
        span = row["source_span"]
        self.assertEqual((row["id"], row["expected"], row["by_use"], brief[span["start"]:span["end"]]),
                         (ROW_ID, 4, {"receiving": 2, "shipping": 2}, OWNER_WORDS))
        self.assertNotIn(ROW_ID, {i.get("requirement_id") for i in p["review"]["issues"]})
        stored = {r["id"]: r for r in saved()["requirements"]}
        for other in p["requirements"]:
            if other["id"] != ROW_ID:
                self.assertEqual(other["expected"], stored[other["id"]]["expected"])
        self.assertEqual(json.loads(rev.requirements_json), saved()["requirements"])     # nothing stored changes

    def test_a_room_linked_to_the_dock_row_points_at_the_words_read_now(self):
        model = copy.deepcopy(saved()["model"])
        room = next(r for r in model["floors"]["level_0"]["rooms"] if r.get("docks"))
        room["requirement_ids"] = [ROW_ID]
        _, p = self.packet(model)
        row = dock_row(p["requirements"])
        refs = [ref for plan in p["projections"] for item in plan["source_map"] + plan["primitives"]
                for ref in item.get("requirement_refs") or [] if ref["requirement_id"] == ROW_ID]
        self.assertTrue(refs)
        # The browser holds every reference to its packet row (public/plan-review/packet.mjs, refs()).
        for ref in refs:
            self.assertEqual((ref["source"], ref["source_id"], ref["source_span"]),
                             (row["source"], row["source_id"], row["source_span"]))


class ItsOwnWords(unittest.TestCase):
    """Round 6: a dock row of the brief whose number is not what its own words say
    (2, quoting «رصيفان للاستلام ورصيفان للشحن») is held to its words, 4, in the
    review, the view and the review file; nothing stored changes."""

    def rows(self, expected):
        brief = saved()["brief"]
        start = brief.index(OWNER_WORDS)
        row = {"id": "docks-said", "metric": "dock_count", "expected": expected, "source": "requested",
               "source_id": "brief:text", "evidence": OWNER_WORDS, "confirmed": True,
               "source_span": {"start": start, "end": start + len(OWNER_WORDS)}}
        return saved()["requirements"] + [row]

    def test_the_review_holds_the_row_to_its_words(self):
        data = saved()
        ws = PlanWorkspace(existing_geometry_verifier)
        stored = self.rows(2)
        rev = ws.propose(data["model"], brief=data["brief"], requirements=stored, expected_head=None, note="stored")
        held = [r for r in B.current_rows(stored, data["brief"]) if r["id"] == "docks-said"]
        self.assertEqual([(r["expected"], r["evidence"]) for r in held], [(4, OWNER_WORDS)])
        self.assertNotIn("docks-said", {i.get("requirement_id") for i in ws.review(rev.id)["issues"]})
        self.assertTrue(ws.review(rev.id)["can_approve"])
        self.assertEqual(json.loads(rev.requirements_json), stored)

    def test_a_row_its_words_agree_with_is_held_as_it_is(self):
        data = saved()
        ws = PlanWorkspace(existing_geometry_verifier)
        rev = ws.propose(warehouse(1, 2), brief=data["brief"], requirements=self.rows(4), expected_head=None,
                         note="short")
        self.assertIn("docks-said", {i.get("requirement_id") for i in ws.review(rev.id)["issues"]})

    def test_a_row_of_the_owners_decision_is_his_own_words(self):
        stored = [dict(r, source_id="review:owner") if r["id"] == "docks-said" else r for r in self.rows(2)]
        self.assertEqual(B.current_rows(stored, saved()["brief"])[-1]["expected"], 2)


class WarehouseFinding(unittest.TestCase):
    """warehouse_planning.blocking_findings reads the brief's docks summed by use."""

    brief = saved()["brief"]

    def test_three_doors_are_short_of_his_four(self):
        found = W.blocking_findings(warehouse(1, 2), self.brief)
        self.assertEqual([f["code"] for f in found], ["WAREHOUSE_DOCKS_FEWER_THAN_STATED"])
        self.assertIn("في المخطط 3 من أبواب التحميل، والمطلوب 4 كما في الوصف", found[0]["message"])
        self.assertEqual(W.blocking_findings(warehouse(), self.brief), [])

    def test_his_own_contradiction_holds_the_design_to_the_smaller_number(self):
        brief = "مستودع. 4 أرصفة: رصيف للاستلام ورصيفين للشحن"
        self.assertEqual(W.blocking_findings(warehouse(1, 2), brief), [])
        self.assertEqual([f["code"] for f in W.blocking_findings(warehouse(1, 1), brief)],
                         ["WAREHOUSE_DOCKS_FEWER_THAN_STATED"])


class ChatRequest(unittest.TestCase):
    """A chat edit of the docks meets the row as the brief reads now."""

    def setUp(self):
        self.data = saved()

    def follow(self, candidate, text):
        return B.follow_chat_request(warehouse(), candidate, self.data["brief"], self.data["requirements"], text)

    def test_adding_a_receiving_dock_is_one_more_not_one_in_all(self):
        _, rows, changes = self.follow(warehouse(3, 2), "أضف رصيف استلام")
        row = dock_row(rows)
        self.assertEqual((row["id"], row["expected"], row["by_use"], row["shown"], row["source_id"]),
                         (ROW_ID, 5, {"receiving": 3, "shipping": 2}, "5 (3 للاستلام و2 للشحن)", B.CHAT_SOURCE))
        self.assertEqual(changes, [("عدد أرصفة التحميل", "4 (2 للاستلام و2 للشحن)", "5 (3 للاستلام و2 للشحن)")])

    def test_new_counts_by_use_of_the_same_total_are_his_new_request(self):
        _, rows, _ = self.follow(warehouse(3, 1), "اجعل الأرصفة 3 للاستلام و1 للشحن")
        row = dock_row(rows)
        self.assertEqual((row["expected"], row["by_use"], row["shown"]), (4, {"receiving": 3, "shipping": 1},
                                                                        "4 (3 للاستلام و1 للشحن)"))
        self.assertEqual(blocking(warehouse(3, 1), rows, self.data["brief"]), {})

    def test_a_new_total_alone_has_no_counts_by_use(self):
        _, rows, _ = self.follow(warehouse(3, 3), "اجعل الأرصفة 6")
        row = dock_row(rows)
        self.assertEqual((row["expected"], row["shown"], "by_use" in row), (6, "6", False))


class AcceptDesignValue(unittest.TestCase):
    """The owner takes the design's docks in the review: its own split by use."""

    def test_he_takes_the_designs_split(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        brief = saved()["brief"]
        model = warehouse(1, 3)
        rev = S.workspace(store, PROJECT, ACTOR).propose(model, brief=brief, requirements=saved()["requirements"],
                                                         expected_head=None, note="split otherwise")
        store.save_revision(PROJECT, actor_id=ACTOR, revision=rev, expected_head=None)
        finding = next(f for f in S.view(store, PROJECT, ACTOR)["review_findings"] if f.get("requirement_id") == ROW_ID)
        self.assertEqual(finding["message"],
                         "أرصفة الاستلام: طلبتَ 2، وفي التصميم 1. أرصفة الشحن: طلبتَ 2، وفي التصميم 3." + FIX)
        self.assertTrue(finding.get("accept_design_value"))

        head = S.accept_design_value(store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": rev.id,
                                                             "requirement_id": ROW_ID, "confirmed": True})["head"]
        ws = S.workspace(store, PROJECT, ACTOR)
        row = dock_row(json.loads(ws.get(head).requirements_json))
        self.assertEqual((row["expected"], row["by_use"], row["shown"], row["source_id"]),
                         (4, {"receiving": 1, "shipping": 3}, "4 (1 للاستلام و3 للشحن)", "review:owner"))
        self.assertIn("قرار المالك في المراجعة (بدل 4 (2 للاستلام و2 للشحن)): عدد أرصفة التحميل: 4 (1 للاستلام و3 للشحن)",
                      ws.get(head).brief)
        self.assertNotIn(ROW_ID, {i.get("requirement_id") for i in ws.review(head)["issues"]})
        with self.assertRaises(PlanError) as met:
            S.accept_design_value(store, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": head,
                                                          "requirement_id": ROW_ID, "confirmed": True})
        self.assertEqual(met.exception.code, "REQUIREMENT_ALREADY_MET")


if __name__ == "__main__":
    unittest.main()
