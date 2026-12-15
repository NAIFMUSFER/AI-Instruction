"""What the owner rules out is a requirement (FB-04, readiness issues D1-01, D1-02, D1-80, S0-03).

Owner rule: a negation is a requirement. «فيلا دورين، مابي مسبح» held a pool, «ما ودي
بمصعد» a lift and «مابي قبو» a basement: the Saudi ways of saying no («مابي»، «مابغى»،
«ماله داعي»، «مو لازم»، «بلاش»، «مسبح لا»، «الغ»، «شيل»…) were read as asking. Now one
negation pattern is shared by every Python reader (acs_brief_check.NEGATION, NOT_NEEDED) and
mirrored by the page (public/app/core/brief-program.mjs); every element, room or storey the
brief rules out is a row «لا يُرسم — كما في وصفك» (stated_space_absent, expected 0), and the
review blocks a design that draws it, on every path (the designer, the quick generator, a
written edit, a plan read from a file), naming the owner's own words.

The phrases are tests/remediation/fixtures/brief_check/negation_phrases.json: the 62 Saudi
spellings of readiness study A22, the negation and scope cases of A15, the positive forms
(«لا بد من مصعد»، «لازم مصعد»، «ما يكون بدون مصعد»، «ودي مصعد»، «أبي مصعد») and the D1-80
scope cases. test_negation_parity.mjs holds the page's reader to the same file.

Offline: temporary SQLite stores and stand-in providers; no network, no paid call.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_agent_designer as AD  # noqa: E402
import acs_apartment_quality as AQ  # noqa: E402
import acs_brief_check as B  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_dwelling_zoning as DZ  # noqa: E402
import acs_plot_rules as P  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_review import PlanError, PlanWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402

FIXTURE = HERE / "fixtures" / "brief_check" / "negation_phrases.json"
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"
EDIT_JOB = "44444444-4444-4444-8444-444444444444"


def rows_of(brief, metric):
    return [r for r in B.extract(brief) if r.get("metric") == metric]


def keys(brief, metric):
    return sorted(r.get("key") for r in rows_of(brief, metric))


# ── the phrases ───────────────────────────────────────────────────────────────

class Phrases(unittest.TestCase):
    def test_the_fixture_holds_every_phrase_of_the_studies(self):
        groups = [c["group"] for c in CASES]
        self.assertEqual(groups.count("A22 basement") + groups.count("A22 lift"), 62)
        self.assertEqual(sum(g == "A15 negations" for g in groups), 48)
        self.assertEqual(sum(g.startswith("A15 negation-") for g in groups), 30 + 14 + 33 + 12)
        self.assertEqual(sum(g == "positive" for g in groups), 15)

    def test_each_phrase_is_read_as_the_owner_meant_it(self):
        for case in CASES:
            brief = case["brief"]
            with self.subTest(case["id"], brief=brief):
                absent = rows_of(brief, B.ABSENT_METRIC)
                present = keys(brief, "stated_space_present")
                self.assertEqual(sorted(r["key"] for r in absent), case["absent"])
                self.assertTrue(set(case["present"]) <= set(present), present)
                self.assertFalse(set(case["absent"]) & set(present), "a ruled-out item is not asked for")
                for row in absent:
                    # The row quotes the owner's own words and is held on every path.
                    self.assertIn(row["evidence"], brief)
                    self.assertEqual((row["expected"], row["shown"], row["source"]), (0, B.ABSENT_SHOWN, "requested"))
                    self.assertTrue(B.every_path(row))
                low = B.plain(brief)
                if "asks_basement" in case:
                    self.assertEqual(DZ.asks_for(brief, DZ._BASEMENT), case["asks_basement"])
                if "extra_level" in case:
                    self.assertEqual(B.extra_level(low), case["extra_level"])
                if "level_count" in case:
                    self.assertEqual([r["expected"] for r in rows_of(brief, "level_count")], [case["level_count"]])
                if "lift_ruled_out" in case:
                    self.assertEqual(AQ.lift_ruled_out(brief), case["lift_ruled_out"])
                for family, w, d in case.get("sizes", []):
                    self.assertIn([w, d], [r["sides"] for r in rows_of(brief, "stated_room_size_m")
                                           if r.get("family") == family])
                if "pool_size" in case:
                    self.assertEqual([r["sides"] for r in rows_of(brief, "stated_pool_size_m")], [case["pool_size"]])
                if "bedrooms" in case:
                    self.assertEqual([r["expected"] for r in rows_of(brief, "stated_room_count")
                                      if r.get("family") == "bedroom"], [case["bedrooms"]])
                for key, when in case.get("when", {}).items():
                    self.assertEqual([r.get("when") for r in rows_of(brief, "stated_space_present")
                                      if r.get("key") == key], [when])
                for key in case["absent"]:
                    self.assertIsNotNone(B.ruled_out(brief, key))

    def test_the_lift_negations_need_no_lift_in_the_floor_program(self):
        for case in CASES:
            if case.get("lift_ruled_out"):
                with self.subTest(case["id"]):
                    self.assertTrue(AQ.lift_ruled_out(case["brief"]))
        self.assertFalse(AQ.lift_ruled_out("عمارة سكنية ٤ أدوار، لا بد من مصعد"))
        self.assertFalse(AQ.lift_ruled_out("عمارة سكنية ٤ أدوار، نبي مصعد"))

    def test_a_change_word_after_the_negation_is_no_negation(self):
        # «بدون تغيير المسبح» keeps the pool; «لا تشيل المصعد» keeps the lift.
        for brief, key in (("فيلا فيها مسبح، بدون تغيير المسبح", "pool"),
                           ("فيلا فيها مصعد، لا تشيل المصعد", "elevator")):
            with self.subTest(brief):
                self.assertEqual(keys(brief, B.ABSENT_METRIC), [])
                self.assertIn(key, keys(brief, "stated_space_present"))

    def test_a_thing_said_both_ways_is_no_row_either_way(self):
        # Asked and ruled out in one brief: the owner is asked, nothing is decided for him.
        brief = "فيلا دورين مع مسبح، بدون مسبح"
        self.assertEqual(keys(brief, B.ABSENT_METRIC), [])


# ── D1-80: the negation ends at «و» and a new noun with a size ────────────────

class Scope(unittest.TestCase):
    BRIEF = "فيلا دورين، بدون قبو ومجلس 6 × 5"

    def test_the_basement_is_ruled_out_and_the_majlis_keeps_its_size(self):
        rows = B.extract(self.BRIEF)
        self.assertEqual([(r["key"], r["evidence"]) for r in rows if r["metric"] == B.ABSENT_METRIC],
                         [("basement", "بدون قبو")])
        self.assertEqual([(r["family"], r["sides"]) for r in rows if r["metric"] == "stated_room_size_m"],
                         [("majlis", [6.0, 5.0])])
        self.assertEqual([r["expected"] for r in rows if r["metric"] == "level_count"], [2])

    def test_every_path_holds_both_rows(self):
        designer = AD.requirements_for(None, [], self.BRIEF)
        quick = S.stated_rows({"brief": self.BRIEF, "requirements": []})
        for rows in (designer, quick):
            self.assertIn(("stated_room_size_m", "majlis"), {(r["metric"], r.get("family")) for r in rows})
            self.assertIn((B.ABSENT_METRIC, "basement"), {(r["metric"], r.get("key")) for r in rows})

    def test_the_cases_that_were_right_stay_right(self):
        for brief in ("فيلا دورين، بدون قبو. مجلس رجال 5.75 × 5.50 م", "فيلا دورين بدون قبو\nمجلس 6 × 5",
                      "فيلا دورين، بدون قبو، مجلس 6 × 5"):
            with self.subTest(brief):
                self.assertEqual(len(rows_of(brief, "stated_room_size_m")), 1)
                self.assertEqual(keys(brief, B.ABSENT_METRIC), ["basement"])


# ── the review: a drawn thing the brief rules out blocks ──────────────────────

def room(i, name, role, x, y, w, d):
    return {"id": "r%d" % i, "name": name, "role": role, "rect": [x, y, w, d]}


def villa(basement=False, pool=False, lift=False):
    """The A15 end-to-end villa: two storeys, a pool in its garden, a lift or a basement when asked."""
    g = [room(1, "مجلس", "majlis", 0, 0, 6, 5), room(2, "مطبخ", "kitchen", 6, 0, 4, 4),
         room(3, "صالة", "living", 0, 5, 6, 5), room(4, "حمام", "bathroom", 6, 4, 2, 2)]
    if lift:
        g.append(room(9, "مصعد", "elevator", 8, 4, 2, 2))
    f = [room(5, "غرفة نوم 1", "bedroom", 0, 0, 4, 4), room(6, "غرفة نوم 2", "bedroom", 4, 0, 4, 4),
         room(7, "حمام", "bathroom", 8, 0, 2, 2)]
    m = {"site": {"w": 20, "d": 30}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.5,
         "floors": {"ground": {"rooms": g}, "first": {"rooms": f}},
         "levels": [{"id": "L0", "name": "الدور الأرضي", "template": "ground", "index": 0, "elevation": 0},
                    {"id": "L1", "name": "الدور الأول", "template": "first", "index": 1, "elevation": 3.5}]}
    if pool:
        g.append(room(8, "مسبح", "pool", 0, 12, 4, 8))
    if basement:
        m["floors"]["basement"] = {"rooms": [room(20, "مستودع", "storage", 0, 0, 5, 5),
                                             room(21, "غرفة ألعاب", "living", 5, 0, 5, 5)]}
        m["levels"].insert(0, {"id": "B1", "name": "القبو", "kind": "basement", "template": "basement",
                               "index": -1, "elevation": -3.2})
    return m


def blocks(model, brief):
    rows = AD.requirements_for(None, [], brief)
    return B.check(model, rows, brief)


class EndToEnd(unittest.TestCase):
    """The A15 end-to-end cases, as product behaviour."""

    def test_a_villa_without_the_thing_passes(self):
        for brief in ("فيلا دورين، مابي مسبح", "فيلا دورين، بدون مسبح", "فيلا دورين، ما ودي بمسبح",
                      "فيلا دورين، المسبح ما له داعي", "فيلا دورين، مابي مصعد", "فيلا دورين، بدون مصعد",
                      "فيلا دورين، مسبح لا"):
            with self.subTest(brief):
                self.assertEqual(blocks(villa(), brief)[0], [])

    def test_a_pool_asked_and_not_drawn_still_blocks(self):
        blocking, _ = blocks(villa(), "فيلا دورين مع مسبح")
        self.assertEqual(len(blocking), 1)

    def test_a_drawn_pool_or_lift_the_brief_rules_out_blocks_in_his_words(self):
        for brief, model, words in (("فيلا دورين، مابي مسبح", villa(pool=True), "مابي مسبح"),
                                    ("فيلا دورين، بدون مسبح", villa(pool=True), "بدون مسبح"),
                                    ("فيلا دورين، ما ودي بمسبح", villa(pool=True), "ما ودي بمسبح"),
                                    ("فيلا دورين، المسبح ما له داعي", villa(pool=True), "المسبح ما له داعي"),
                                    ("فيلا دورين، مسبح لا", villa(pool=True), "مسبح لا"),
                                    ("فيلا دورين، مابي مصعد", villa(lift=True), "مابي مصعد"),
                                    ("فيلا دورين، بدون مصعد", villa(lift=True), "بدون مصعد")):
            with self.subTest(brief):
                blocking, _ = blocks(model, brief)
                self.assertEqual(len(blocking), 1)
                message = blocking[0]["message"]
                self.assertIn("كتبتَ في وصفك «%s»" % words, message)
                self.assertIn("صحّح التصميم أو غيّر طلبك قبل الاعتماد", message)
                self.assertNotRegex(message, r"[A-Za-z_]{3,}", "plain Arabic, no codes")

    def test_a_drawn_basement_blocks_when_the_brief_rules_it_out(self):
        for brief in ("فيلا دورين، بدون قبو", "فيلا دورين، لا أريد قبو", "فيلا دورين، مابي قبو",
                      "فيلا دورين، مابغى قبو", "فيلا دورين، مانبي قبو", "فيلا دورين، مو لازم قبو",
                      "فيلا دورين، القبو غير مطلوب", "فيلا دورين، القبو مو ضروري", "فيلا دورين، ممنوع القبو",
                      "فيلا دورين، ما له داعي القبو", "فيلا دورين، قبو لا", "فيلا دورين، استغنينا عن القبو"):
            with self.subTest(brief):
                model = villa(basement=True)
                blocking, _ = blocks(model, brief)
                self.assertEqual(len(blocking), 1)
                self.assertIn("قبو (B1)", blocking[0]["message"])
                self.assertIn("كتبتَ في وصفك «", blocking[0]["message"])
                # The type review's UNASKED_BASEMENT names his words and blocks too.
                found = [f for f in DZ.storey_findings(model, brief) if f["code"] == "UNASKED_BASEMENT"]
                self.assertEqual([(f["ruled_out"], f["blocking"]) for f in found], [("basement", True)])
                typed = TR.review(model, brief)
                self.assertIn("UNASKED_BASEMENT", {i["code"] for i in typed["blocking"]})

    def test_a_villa_drawn_with_a_basement_and_mabi_qabu_is_refused_by_the_review(self):
        brief = "فيلا دورين، مابي قبو"
        ws = PlanWorkspace(existing_geometry_verifier)
        rev = ws.propose(villa(basement=True), brief=brief, requirements=AD.requirements_for(None, [], brief),
                         expected_head=None, note="FB-04")
        review = ws.review(rev.id)
        self.assertFalse(review["can_approve"])
        said = [i for i in review["issues"] if "«مابي قبو»" in str(i.get("message"))]
        self.assertEqual(len(said), 1, "said once: the type rule is not said a second time")
        self.assertNotIn("ruled_out", said[0])

    def test_a_basement_asked_for_or_not_mentioned_is_not_refused_by_the_brief(self):
        model = villa(basement=True)
        self.assertEqual(blocks(model, "فيلا دورين مع قبو")[0], [])
        self.assertEqual([f for f in DZ.storey_findings(model, "فيلا دورين مع قبو") if f["code"] == "UNASKED_BASEMENT"], [])
        # Silence stays what it was: the type review's advisory note, an assumption to show.
        silent = "فيلا دورين"
        self.assertEqual(blocks(model, silent)[0], [])
        found = [f for f in DZ.storey_findings(model, silent) if f["code"] == "UNASKED_BASEMENT"]
        self.assertEqual(len(found), 1)
        self.assertNotIn("ruled_out", found[0])
        typed = TR.review(model, silent)
        self.assertNotIn("UNASKED_BASEMENT", {i["code"] for i in typed["blocking"]})
        self.assertIn("UNASKED_BASEMENT", {i["code"] for i in typed["advisory"]})

    def test_the_storeys_are_found_as_the_type_review_finds_them(self):
        annex = villa()
        annex["floors"]["roof"] = {"rooms": [room(30, "غرفة نوم السائق", "bedroom", 0, 0, 4, 4)]}
        annex["levels"].append({"id": "R", "name": "الملحق العلوي", "template": "roof", "index": 2, "elevation": 7})
        bare_roof = villa()
        bare_roof["floors"]["roof"] = {"rooms": [room(31, "خزان", "tank", 0, 0, 2, 2)]}
        bare_roof["levels"].append({"id": "RF", "name": "السطح", "kind": "roof", "template": "roof", "index": 2})
        mezzanine = villa()
        mezzanine["floors"]["mezz"] = {"rooms": [room(32, "مكتب", "office", 0, 0, 4, 4)]}
        mezzanine["levels"].append({"id": "M", "name": "ميزانين", "template": "mezz", "index": 1, "elevation": 2})
        for model in (villa(), villa(basement=True), annex, bare_roof, mezzanine):
            for level in model["levels"]:
                with self.subTest(level=level["id"]):
                    theirs = DZ.level_kind(model, level)
                    self.assertEqual(B.storey_kind(model, level), theirs if theirs != "storey" else None)
        self.assertEqual(B.absent_found(annex, "annex"), "ملحق (R)")
        self.assertIsNone(B.absent_found(bare_roof, "annex"))
        self.assertEqual(B.absent_found(mezzanine, "mezzanine"), "ميزانين (M)")


# ── every path ────────────────────────────────────────────────────────────────

POOL_BRIEF = "فيلا دورين، بدون مسبح"
# The quick generator's synthetic plan (test_connected_workspace): a site 20 m wide, one storey.
QUICK_BRIEF = "موقع بعرض 20 متر، بدون مسبح"


def pool_said(items):
    return [i for i in items if "«بدون مسبح»" in str(i.get("message"))]


def workspace_model(pool=False):
    """The connected workspace's synthetic plan (test_connected_workspace.model), a pool beside it."""
    from test_connected_workspace import model
    building = model()
    if pool:
        building["floors"]["ground"]["rooms"].append(
            {"id": "pool", "role": "pool", "name": "مسبح", "walls": "none", "rect": [0, 10, 4, 8],
             "doors": [], "windows": [], "points": []})
    return building


def generate_command(brief, job=JOB):
    return {"action": "generate", "job_id": job, "brief": brief, "expected_head": None,
            "requirements": [{"id": "width", "metric": "site_width_m", "expected": 20, "source": "requested",
                              "evidence": "20", "confirmed": True}],
            "option": "A", "confirmed": True, "max_provider_calls": 3}


class EveryPath(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db = SQLitePlanStore(Path(self.temp.name) / "plans.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)

    def tearDown(self):
        self.temp.cleanup()

    def refused(self, rid):
        ws = S.workspace(self.store, PROJECT, ACTOR)
        review = ws.review(rid)
        self.assertFalse(review["can_approve"])
        said = pool_said(review["issues"])
        self.assertEqual(len(said), 1, review["issues"])
        self.assertEqual(said[0]["code"], "REQUIREMENT_MISMATCH")
        self.assertIn("كتبتَ في وصفك «بدون مسبح»، وفي التصميم مسبح", said[0]["message"])
        shown = pool_said(S.view(self.store, PROJECT, ACTOR)["review_findings"])
        self.assertEqual(len(shown), 1)
        return said[0]

    def test_the_designer_path(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": POOL_BRIEF, "action": "design"}}
        rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(villa(pool=True)))
        rows = json.loads(S.workspace(self.store, PROJECT, ACTOR).get(rid).requirements_json)
        self.assertIn((B.ABSENT_METRIC, "pool", "بدون مسبح"), {(r["metric"], r.get("key"), r.get("evidence")) for r in rows})
        self.refused(rid)

    def test_the_designer_path_without_a_pool_is_not_refused_for_it(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": POOL_BRIEF, "action": "design"}}
        rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(villa()))
        self.assertEqual(pool_said(S.workspace(self.store, PROJECT, ACTOR).review(rid)["issues"]), [])

    def test_the_quick_generator(self):
        from test_connected_workspace import Runner
        rid = S.generate_and_save(self.store, PROJECT, ACTOR, generate_command(QUICK_BRIEF),
                                  runner=Runner(workspace_model(pool=True)))
        rows = json.loads(S.workspace(self.store, PROJECT, ACTOR).get(rid).requirements_json)
        self.assertIn((B.ABSENT_METRIC, "pool"), {(r["metric"], r.get("key")) for r in rows})
        self.refused(rid)

    def test_a_written_edit_that_draws_it(self):
        import acs_generation_job as JOBS
        import acs_understand as U
        from test_connected_workspace import Runner
        head = S.generate_and_save(self.store, PROJECT, ACTOR, generate_command(QUICK_BRIEF),
                                   runner=Runner(workspace_model()))
        self.assertEqual(pool_said(S.workspace(self.store, PROJECT, ACTOR).review(head)["issues"]), [],
                         "no pool drawn, nothing said about it")
        mark = "\n\nالنموذج الحالي:\n"

        def provider(prompt, *args, **kwargs):
            building = json.loads(prompt[prompt.index(mark) + len(mark):])
            building["floors"]["ground"]["rooms"].append(
                {"id": "pool", "role": "pool", "name": "مسبح", "walls": "none", "rect": [0, 10, 4, 8],
                 "doors": [], "windows": [], "points": []})
            return json.dumps(building, ensure_ascii=False)
        runner = JOBS.JobRunner(executor="thread")
        with patch("acs_generation_job.default_runner", return_value=runner), \
                patch.object(U, "call_llm", side_effect=provider):
            saved = S.chat_and_save(self.store, PROJECT, ACTOR, {
                "action": "chat_edit", "job_id": EDIT_JOB, "expected_head": head, "confirmed": True,
                "max_provider_calls": 3, "notes": [{"text": "أضف غرفة جلوس خارجية في الحديقة"}]})
        self.assertNotEqual(saved, head)
        self.refused(saved)

    def test_a_plan_read_from_a_file(self):
        import acs_plan_sources as SRC
        from test_connected_workspace import Runner
        from test_plan_read_transcription import command, fixture, picture, read, row
        case = fixture("a_cad_ground")
        case["brief"] += "\n\nبدون مسبح"     # after the brief: its rows' spans still quote it
        building = copy.deepcopy(case["read"])
        # The owner's drawing shows a pool where the recorded read has its last ground room.
        last = next(iter(building["floors"].values()))["rooms"][-1]
        last.update(name="مسبح", role="pool")
        result, _ = read(case, "preserve", building)
        self.assertTrue(any(r.get("role") == "pool" or r.get("name") == "مسبح"
                            for f in result["building"]["floors"].values() for r in f["rooms"]))
        with patch.object(SRC, "read_source", return_value=(row(), picture())):
            rid = S.generate_and_save(self.store, PROJECT, ACTOR, command(case, "preserve"),
                                      runner=Runner(result["building"]))
        rows = json.loads(S.workspace(self.store, PROJECT, ACTOR).get(rid).requirements_json)
        self.assertIn((B.ABSENT_METRIC, "pool"), {(r["metric"], r.get("key")) for r in rows})
        self.refused(rid)

    def test_the_owner_may_keep_what_was_drawn(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": POOL_BRIEF, "action": "design"}}
        rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(villa(pool=True)))
        said = self.refused(rid)
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {
            "action": "accept_design_value", "expected_head": rid, "requirement_id": said["requirement_id"],
            "confirmed": True})["head"]
        ws = S.workspace(self.store, PROJECT, ACTOR)
        after = {r["id"]: r for r in json.loads(ws.get(head).requirements_json)}[said["requirement_id"]]
        self.assertEqual((after["expected"], after["source_id"]), (1, "review:owner"))
        self.assertEqual(pool_said(ws.review(head)["issues"]), [])
        self.assertIn("قرار المالك في المراجعة (بدل لا يُرسم — كما في وصفك)", ws.get(head).brief)


# ── a written edit that rules something out, or asks for it back ─────────────

class ChatRequests(unittest.TestCase):
    def follow(self, brief, text):
        rows = AD.requirements_for(None, [], brief)
        return B.follow_chat_request(villa(), villa(), brief, rows, text)

    def test_remove_the_pool_becomes_a_row_the_design_must_meet(self):
        brief, rows, changes = self.follow("فيلا دورين مع مسبح", "احذف المسبح")
        pool = [r for r in rows if r.get("key") == "pool"]
        self.assertEqual([(r["metric"], r["expected"], r["source_id"]) for r in pool], [(B.ABSENT_METRIC, 0, "chat:edit")])
        self.assertEqual(len(changes), 1)
        self.assertIn("طلبك في التعديل بالكتابة", brief)
        blocking, _ = B.check(villa(pool=True), rows, brief)
        self.assertIn("طلبتَ في تعديلك ألّا يكون في التصميم مسبح، وفيه مسبح.", " ".join(b["message"] for b in blocking))

    def test_take_out_the_lift_please(self):
        _, rows, _ = self.follow("فيلا دورين مع مصعد", "شيل المصعد لو سمحت")
        self.assertEqual([r["metric"] for r in rows if r.get("key") == "elevator"], [B.ABSENT_METRIC])

    def test_add_a_basement_lifts_the_rule(self):
        brief, rows, changes = self.follow("فيلا دورين، بدون قبو", "أضف قبو")
        basement = [r for r in rows if r.get("key") == "basement"]
        self.assertEqual([(r["metric"], r["expected"]) for r in basement], [(B.ABSENT_METRIC, 1)])
        self.assertEqual(B.check(villa(basement=True), rows, brief)[0], [])

    def test_what_keeps_or_counts_is_no_ruling_out(self):
        for brief, text in (("فيلا دورين مع مسبح", "بدون تغيير المسبح، كبّر المطبخ إلى 5 × 4"),
                            ("فيلا دورين مع مصعد", "لا تشيل المصعد"),
                            ("فيلا دورين فيها 5 غرف نوم", "احذف غرفتي نوم")):
            with self.subTest(text):
                _, rows, _ = self.follow(brief, text)
                self.assertEqual([r for r in rows if r.get("metric") == B.ABSENT_METRIC], [])


# ── S0-03: a ruled-out basement is not offered for the parking ───────────────

class NoBasementParking(unittest.TestCase):
    PLOT = {"streets": ["N"], "parking": {"placement": "front_setback"}}

    def shortfall(self, brief):
        from test_plot_rules import program
        with self.assertRaises(PlanError) as caught:
            P.resolve(self.PLOT, brief, program(), "C")
        self.assertEqual(caught.exception.code, "PLOT_PARKING_DOES_NOT_FIT")
        return str(caught.exception)

    def test_the_basement_is_not_offered_when_the_brief_rules_it_out(self):
        for brief, words in (("عمارة سكنية، بدون قبو", "بدون قبو"), ("عمارة سكنية، مابي قبو", "مابي قبو"),
                             ("عمارة سكنية، القبو ماله داعي", "القبو ماله داعي")):
            with self.subTest(brief):
                said = self.shortfall(brief)
                self.assertNotIn("«في قبو»", said)
                self.assertIn("«%s»" % P.NO_BASEMENT_CHOICE, said)
                self.assertIn("لا نقترح القبو لأن وصفك يقول «%s»" % words, said)

    def test_the_question_is_unchanged_otherwise(self):
        self.assertIn("«تحت المبنى» (بيلوتي) أو «في قبو».", self.shortfall("عمارة"))
        self.assertIn("«في قبو»", self.shortfall("عمارة سكنية مع قبو"))

    def test_no_parking_drawn_says_why_no_basement_is_proposed(self):
        from test_plot_rules import NO_PARKING, program
        said = [a for a in P.resolve(NO_PARKING, "عمارة سكنية، بدون قبو", program(), "C")["assumptions"] if "موقف" in a]
        self.assertTrue(any("لا نقترح القبو لأن وصفك يقول «بدون قبو»" in a and "في قبو" not in a for a in said))
        plain = [a for a in P.resolve(NO_PARKING, "عمارة", program(), "C")["assumptions"] if "موقف" in a]
        self.assertTrue(any("وفّرها في قبو أو حل آخر قبل الترخيص." in a for a in plain))

    def test_the_answers_are_not_changed(self):
        from test_plot_rules import NO_PARKING, program
        before = P.resolve(NO_PARKING, "عمارة", program(), "C")
        after = P.resolve(NO_PARKING, "عمارة سكنية، بدون قبو", program(), "C")
        for key in ("parking", "envelope", "envelope_faces", "setbacks_m"):
            self.assertEqual(before[key], after[key], key)


if __name__ == "__main__":
    unittest.main()
