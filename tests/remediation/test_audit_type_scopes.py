"""Plan B1 (gap G-01): what the review did not check for this building type.

A hospital's review showed only generic rows, green where they ran, and nothing
said that its exits, bed corridors and access for disabled people were never
checked. acs_type_scopes.json names, for every building type, the checks that
matter for it; acs_plan_review.review() returns them as "type_scope", each row
CHECKED only when one of its check codes ran on that revision ("checks_run").

These tests hold that:
- the JSON covers every program id and names only checks the review records;
- a hospital, a school and an office list their rows; the hospital's (a room
  and a corridor, no ward) are none checked, and the school's and the office's
  exits and corridors are checked since their building type's rules run (B7,
  acs_type_review), while the rows no check looks at stay NOT_CHECKED;
- a villa and a warehouse whose checks ran show those rows checked, and the same
  type whose checks did not run (broken geometry, a type the model does not
  carry) shows them NOT_CHECKED: the type alone never turns a row green;
- every path agrees: the review the generators, uploads and chat edits all go
  through, the workspace state, a child revision, a plan read from a file, and a
  design whose model names no type;
- report.md (the designer's) carries the same section, and the sheets name the type.

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_audit_type_scopes.py
"""
from __future__ import annotations

import copy
import json
import re
import tempfile
import unittest
from pathlib import Path

import acs_designer_workspace as DW
import acs_plan_drafting as D
import acs_programs as P
import acs_report_facts as FACTS
import acs_type_scopes as TS
import acs_workspace_service as S
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_projection import project
from acs_plan_review import PlanWorkspace
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from acs_plan_store_reload import load_workspace

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "villa_program"
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
ARABIC = re.compile("[؀-ۿ]")
LATIN_OR_DIGIT = re.compile("[A-Za-z0-9٠-٩۰-۹]")
# The school and office packs (acs_type_review) measure exits with the escape distance, and corridors.
TYPE_RULES = ("مخارج الطوارئ ومسافة الهروب", "عرض الممرات")


def building(kind=None, rooms=None):
    """One storey, a ward-like room and a corridor with a door out: valid geometry."""
    meta = {} if kind is None else {"type": kind}
    return {"site": {"w": 30, "d": 30}, "floor_height": 3.6, "wall_h": 3.4, "wall_t": 0.2, "meta": meta,
            "levels": [{"index": 0, "template": "g"}],
            "floors": {"g": {"rooms": rooms or [
                {"id": "room_a", "role": "office", "name": "غرفة", "rect": [0, 0, 6, 5],
                 "doors": [{"id": "d1", "edge": "E", "offset": 1, "w": 1.2}]},
                {"id": "hall", "role": "corridor", "name": "ممر", "rect": [6, 0, 2.4, 5],
                 "doors": [{"id": "d2", "edge": "S", "offset": 0.5, "w": 1.2}]}]}}}


def warehouse(kind="warehouse"):
    """A U-flow warehouse (test_warehouse_planning.model), on its site."""
    rows = [("receiving", [0, 40, 40, 18]), ("shipping", [40, 40, 40, 18]), ("storage", [0, 58, 80, 40]),
            ("office", [0, 98, 20, 10]), ("packing", [20, 98, 60, 10])]
    model = {"meta": {"type": kind} if kind else {}, "site": {"w": 80, "d": 120},
             "floor_height": 12.0, "wall_h": 11.0, "wall_t": 0.3,
             "levels": [{"id": "L0", "index": 0, "template": "ground"}],
             "floors": {"ground": {"rooms": [
                 {"id": rid, "name": rid, "role": rid, "rect": list(rect), "walls": "full" if rid == "office" else "none"}
                 for rid, rect in rows]}}}
    return model


def review(model, brief, requirements=(), lock=True):
    ws = PlanLockWorkspace(existing_geometry_verifier) if lock else PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(copy.deepcopy(model), brief=brief, requirements=list(requirements), expected_head=None,
                     note="type scope")
    return ws.review(rev.id)


def statuses(scope):
    return {row["id"]: row["status"] for row in scope["rows"]}


def labels(scope, status="NOT_CHECKED"):
    return [row["label_ar"] for row in scope["rows"] if row["status"] == status]


class TheSpec(unittest.TestCase):
    def test_every_program_has_rows_and_every_row_names_known_checks(self):
        self.assertEqual(set(P.PROGRAMS) - set(TS.SPEC["types"]), set(), "a building type with no rows")
        self.assertIn(TS.UNKNOWN, TS.SPEC["types"])
        for type_id, ids in TS.SPEC["types"].items():
            self.assertTrue(ids, type_id)
            self.assertEqual(len(ids), len(set(ids)), type_id)
            for rid in ids:
                self.assertIn(rid, TS.SPEC["rows"], (type_id, rid))
        used = {rid for ids in TS.SPEC["types"].values() for rid in ids}
        self.assertEqual(set(TS.SPEC["rows"]) - used, set(), "a row no type lists")
        for rid, row in TS.SPEC["rows"].items():
            self.assertLessEqual(set(row["check_codes"]), TS.CHECK_CODES, rid)

    def test_every_word_is_plain_arabic_with_no_number_or_rule(self):
        words = [TS.SPEC["title_ar"], TS.SPEC["line_ar"] % "", TS.SPEC["line_unknown_ar"],
                 TS.SPEC["stamp_ar"] % "", TS.SPEC["stamp_unknown_ar"], *TS.SPEC["status_ar"].values(),
                 TS.SPEC["access_ar"]]
        words += [row["label_ar"] for row in TS.SPEC["rows"].values()]
        words += [said for row in TS.SPEC["rows"].values() for said in (row.get("status_by_code_ar") or {}).values()]
        for text in words:
            self.assertRegex(text, ARABIC)
            self.assertNotRegex(text, LATIN_OR_DIGIT, text)

    def test_the_rows_the_plan_names_for_a_hospital(self):
        hospital = [row["label_ar"] for row in TS.rows("hospital")]
        for label in ("عرض ممرات نقل الأسرّة", "مخارج الطوارئ ومسافة الهروب", "الوصول لذوي الإعاقة"):
            self.assertIn(label, hospital)

    def test_a_row_is_checked_only_when_one_of_its_checks_ran(self):
        model = warehouse()
        nothing = TS.scope(model, "", [])
        self.assertEqual(nothing["type"], "warehouse")
        self.assertEqual(set(statuses(nothing).values()), {"NOT_CHECKED"}, "the type alone turns nothing green")
        # Readiness D1-16 (FB-09): the warehouse notes running check no row by themselves;
        # each row names the topic measured on this plan, and the clear height under the
        # structure is never measured (only the wall height is).
        self.assertEqual(set(statuses(TS.scope(model, "", ["warehouse_planning"])).values()), {"NOT_CHECKED"})
        ran = TS.scope(model, "", ["warehouse_planning", "warehouse_docks", "warehouse_egress"])
        self.assertEqual({k for k, v in statuses(ran).items() if v == "CHECKED"}, {"docks", "warehouse_egress"})
        racks = TS.scope(model, "", ["warehouse_planning", "warehouse_docks", "warehouse_egress", "warehouse_racks"])
        self.assertEqual({k for k, v in statuses(racks).items() if v == "CHECKED"},
                         {"docks", "rack_aisles", "warehouse_egress"})
        self.assertEqual(statuses(racks)["clear_height"], "NOT_CHECKED")
        self.assertEqual(statuses(TS.scope(model, "", ["villa_program", "plot_rules"])), statuses(nothing),
                         "a check of another type turns none of these rows green")
        for type_id in TS.SPEC["types"]:
            for row in TS.scope({"meta": {"type": type_id}}, "", [])["rows"]:
                self.assertEqual((row["status"], row["status_ar"]), ("NOT_CHECKED", "غير مفحوص"), type_id)

    def test_the_type_comes_from_the_model_then_the_brief(self):
        self.assertEqual(TS.building_type({"meta": {"type": "hospital"}}, "فيلا"), "hospital")
        self.assertEqual(TS.building_type({"meta": {}}, "مستشفى من دورين"), "hospital")
        self.assertEqual(TS.building_type({"meta": {"type": "مدرسة ابتدائية"}}, ""), "school")
        self.assertIsNone(TS.building_type({"meta": {}}, DW.PLAN_BRIEF), "an upload's brief names no type")
        unknown = TS.scope({"meta": {}}, DW.PLAN_BRIEF, [])
        self.assertEqual((unknown["type"], unknown["type_ar"], unknown["line_ar"]),
                         (None, "", TS.SPEC["line_unknown_ar"]))
        self.assertEqual([r["id"] for r in unknown["rows"]], TS.SPEC["types"][TS.UNKNOWN])


class ThroughTheReview(unittest.TestCase):
    """review() is what every path calls (generators, uploads, the designer, chat edits)."""

    def check_type(self, kind, brief, name_ar, checked=()):
        result = review(building(kind), brief)
        scope = result["type_scope"]
        self.assertLessEqual(set(result["checks_run"]), TS.CHECK_CODES)
        self.assertEqual((scope["type"], scope["type_ar"], scope["title_ar"]), (kind, name_ar, "ما لم نفحصه لهذا النوع"))
        self.assertEqual(scope["line_ar"], TS.SPEC["line_ar"] % name_ar)
        self.assertEqual([r["id"] for r in scope["rows"]], TS.SPEC["types"][kind])
        self.assertEqual(labels(scope, "CHECKED"), list(checked), "only the rows a check of this type looked at")
        return scope

    def test_a_hospital_lists_what_was_not_checked(self):
        scope = self.check_type("hospital", "مستشفى من دور واحد", "مستشفى")
        for label in ("عرض ممرات نقل الأسرّة", "مخارج الطوارئ ومسافة الهروب", "الوصول لذوي الإعاقة"):
            self.assertIn(label, labels(scope))

    def test_a_school_lists_what_was_not_checked(self):
        scope = self.check_type("school", "مدرسة من دور واحد", "مدرسة", TYPE_RULES)
        self.assertIn("مساحة الفصول لعدد الطلاب", labels(scope))

    def test_an_office_lists_what_was_not_checked(self):
        scope = self.check_type("office", "مبنى مكاتب من دور واحد", "مبنى مكاتب", TYPE_RULES)
        self.assertIn("عدد الموظفين لمساحة المكاتب", labels(scope))

    def test_a_villa_whose_checks_ran_shows_them_checked(self):
        case = json.loads((FIXTURES / "villa_livable.json").read_text(encoding="utf-8"))
        model = copy.deepcopy(case["model"])
        model.setdefault("meta", {})["type"] = "villa"
        result = review(model, case["brief"], case["requirements"])
        self.assertIn("villa_program", result["checks_run"])
        self.assertEqual(statuses(result["type_scope"]),
                         dict({rid: "NOT_CHECKED" for rid in TS.SPEC["types"]["villa"]},
                              villa_program="CHECKED", plot="CHECKED"))
        # The same villa with broken geometry: the villa check never runs, so its row is not checked.
        broken = copy.deepcopy(model)
        first = broken["levels"][0]["template"]
        rooms = broken["floors"][first]["rooms"]
        rooms.append(dict(copy.deepcopy(rooms[0]), id="overlap_copy"))
        result = review(broken, case["brief"], case["requirements"])
        self.assertEqual(result["scopes"]["rectangular_geometry"], "FAIL")
        self.assertNotIn("villa_program", result["checks_run"])
        self.assertEqual(statuses(result["type_scope"])["villa_program"], "NOT_CHECKED")

    def test_a_warehouse_whose_checks_ran_shows_them_checked(self):
        result = review(warehouse(), "مستودع على أرض ٨٠ في ١٢٠ متر")
        self.assertIn("warehouse_planning", result["checks_run"])
        # Readiness D1-16 (FB-09): no rack is drawn and the layout is not a local one, so
        # the rack aisles were not measured; the clear height under the structure never is.
        self.assertEqual(statuses(result["type_scope"]),
                         dict({rid: "NOT_CHECKED" for rid in TS.SPEC["types"]["warehouse"]},
                              docks="CHECKED", warehouse_egress="CHECKED"))
        # Racks drawn with their aisle are measured, and their row reads checked.
        racked = warehouse()
        storage = racked["floors"]["ground"]["rooms"][2]
        storage["racks"] = [{"kind": "pallet", "rect": [2, 2, 60, 1.2], "aisle": 3.2, "h": 8}]
        racked_scope = review(racked, "مستودع على أرض ٨٠ في ١٢٠ متر")["type_scope"]
        self.assertEqual(statuses(racked_scope)["rack_aisles"], "CHECKED")
        self.assertEqual(statuses(racked_scope)["clear_height"], "NOT_CHECKED")

    def test_a_warehouse_only_the_brief_names_is_not_checked_as_one(self):
        # The brief says «مستودع» but the model carries no type: the warehouse checks do not
        # run on it, so its rows stay NOT_CHECKED although the type is read from the brief.
        result = review(warehouse(kind=None), "مستودع على أرض ٨٠ في ١٢٠ متر")
        self.assertNotIn("warehouse_planning", result["checks_run"])
        self.assertEqual(result["type_scope"]["type"], "warehouse")
        self.assertEqual(set(statuses(result["type_scope"]).values()), {"NOT_CHECKED"})


class HonestRows(unittest.TestCase):
    """Readiness D1-16, D1-23 (FB-09): a row reads checked only when its topic was
    computed and the result shown, and a checked row says against what."""

    def test_a_code_kept_in_shadow_checks_no_row(self):
        import acs_type_review as TR
        shadow = set(TR.SPEC["shadow_reasons"])
        for name, row in TR.SPEC["rows"].items():
            codes = set(row["codes"])
            self.assertTrue(codes & TR.SHOWN or codes <= shadow, name)
        self.assertNotIn("EGRESS_DEAD_END", TR.SPEC["rows"]["exits"]["codes"])
        self.assertEqual(TR.SPEC["rows"]["dead_ends"]["codes"], ["EGRESS_DEAD_END"])
        # Readiness FB-10 (D1-64): acs_life_safety measures the dead ends on every type and
        # shows them (advisory); the packs' own count, which fired falsely (B7), is replaced:
        # its findings stay in shadow and check no row.
        self.assertIn("EGRESS_DEAD_END", TR.ADVISORY)
        self.assertIn("EGRESS_DEAD_END", TR.REPLACED)
        for pack in ("school", "office", "hotel", "retail", "mosque", "life_safety"):
            self.assertNotIn("EGRESS_DEAD_END", TR.PACK_CODES[pack], pack)
        everything = TR.checks(building("school"), [p for p in TR.PACK_CODES if p != "dead_ends"])
        self.assertIn("type_exits", everything)
        self.assertNotIn("type_dead_ends", everything)
        self.assertIn("type_dead_ends", TR.checks(building("school"), ["dead_ends"]))

    def test_an_office_reads_its_exits_checked_and_its_dead_ends_not(self):
        result = review(building("office"), "مبنى مكاتب من دور واحد")
        rows = {row["id"]: row for row in result["type_scope"]["rows"]}
        self.assertEqual(rows["exits"]["status"], "CHECKED")
        self.assertEqual(rows["dead_ends"]["status"], "NOT_CHECKED")
        self.assertEqual(rows["dead_ends"]["status_ar"], "غير مفحوص")
        self.assertEqual(rows["exits"]["status_ar"], "فحصته مراجعتنا بحدود تخطيطية مفترضة، لا بكود البناء")
        self.assertNotIn(rows["exits"]["status_ar"], ("مفحوص",), "a checked row says against what")

    def test_the_plot_on_the_ministry_defaults_says_so(self):
        on_defaults = TS.scope({"meta": {"type": "villa"}}, "", ["plot_defaults"])
        on_rules = TS.scope({"meta": {"type": "villa"}}, "", ["plot_rules"])
        plot = lambda scope: next(r for r in scope["rows"] if r["id"] == "plot")
        self.assertEqual(plot(on_defaults)["status_ar"], "فحصته مراجعتنا بالقيم العامة لاشتراطات الوزارة، لا باشتراطات أرضك")
        self.assertEqual(plot(on_rules)["status_ar"], TS.SPEC["status_ar"]["CHECKED"])

    def test_the_rows_d1_19_names_are_listed_not_checked(self):
        for type_id, rows in (("apartment", ("accessibility", "shared_stair", "windows", "dead_ends")),
                              ("villa", ("windows", "heights", "setback_works", "dwelling_parking")),
                              ("warehouse", ("site_traffic", "plot_type", "clear_height"))):
            for rid in rows:
                self.assertIn(rid, TS.SPEC["types"][type_id], (type_id, rid))
                self.assertEqual(TS.SPEC["rows"][rid]["check_codes"], [] if rid != "dead_ends" else ["type_dead_ends"])

    def test_every_review_says_accessibility_was_not_checked(self):
        for type_id in TS.SPEC["types"]:
            scope = TS.scope({"meta": {"type": type_id}}, "", [])
            self.assertEqual(scope["access_ar"], "لم تُفحص متطلبات ذوي الإعاقة", type_id)
            text = FACTS.type_scope_markdown(scope)
            self.assertIn("\nلم تُفحص متطلبات ذوي الإعاقة.\n", text, type_id)


class EveryPathAgrees(unittest.TestCase):
    BRIEF = "مستشفى من دور واحد"

    def test_the_workspace_state_child_revision_and_both_workspaces_agree(self):
        direct = review(building("hospital"), self.BRIEF, lock=False)["type_scope"]
        self.assertEqual(review(building("hospital"), self.BRIEF)["type_scope"], direct)
        with tempfile.TemporaryDirectory() as tmp:
            db = SQLitePlanStore(Path(tmp) / "plans.sqlite3")
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            ws = load_workspace(store, PROJECT, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
            first = ws.propose(building("hospital"), brief=self.BRIEF, requirements=[], expected_head=None,
                               note="generated")
            store.save_revision(PROJECT, actor_id=ACTOR, revision=ws.get(ws.head), expected_head=None)
            view = S.view(store, PROJECT, ACTOR)
            self.assertEqual(view["type_scope"], direct, "the review page reads the review's rows")
            # A chat edit is a child revision with the same brief: the same rows.
            edited = building("hospital")
            edited["floors"]["g"]["rooms"][0]["name"] = "غرفة كشف"
            ws = load_workspace(store, PROJECT, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
            child = ws.propose(edited, brief=self.BRIEF, requirements=[], expected_head=first.id, note="edit")
            store.save_revision(PROJECT, actor_id=ACTOR, revision=ws.get(child.id), expected_head=first.id)
            self.assertEqual(S.view(store, PROJECT, ACTOR, child.id)["type_scope"], direct)

    def test_a_design_whose_model_names_no_type_reads_it_from_its_brief(self):
        # The designer's schema does not require meta.type: the brief names the type.
        self.assertEqual(review(building(), self.BRIEF)["type_scope"]["type"], "hospital")

    def test_a_plan_read_from_the_owners_file_names_no_type_it_was_not_told(self):
        model = building()
        model["meta"]["acs_plan_source"] = {"mode": "preserve"}
        result = review(model, DW.PLAN_BRIEF)
        self.assertTrue(result.get("transcription"))
        scope = result["type_scope"]
        self.assertEqual((scope["type"], scope["line_ar"]), (None, TS.SPEC["line_unknown_ar"]))
        self.assertEqual(set(statuses(scope).values()), {"NOT_CHECKED"})
        self.assertEqual(scope["access_ar"], "لم تُفحص متطلبات ذوي الإعاقة")


class ReportAndSheets(unittest.TestCase):
    def test_report_md_carries_the_section_after_the_checks(self):
        scope = review(building("hospital"), "مستشفى")["type_scope"]
        text = FACTS.type_scope_markdown(scope)
        self.assertTrue(text.startswith("## ما لم نفحصه لهذا النوع\n\nنوع المبنى: مستشفى."))
        self.assertIn("- عرض ممرات نقل الأسرّة — غير مفحوص\n", text)
        self.assertEqual(text.count("\n- "), len(labels(scope)))
        self.assertEqual(FACTS.type_scope_markdown(None), "")
        measured = TS.scope(warehouse(), "", ["warehouse_planning", "warehouse_docks", "warehouse_egress"])
        self.assertEqual(FACTS.type_scope_markdown(measured).count("\n- "), len(labels(measured)),
                         "only the rows not checked are listed")
        self.assertEqual(len(labels(measured)), len(TS.SPEC["types"]["warehouse"]) - 2)
        # Readiness D1-18 (FB-09): the access line closes the section, on every type.
        self.assertTrue(text.endswith("\n\n" + TS.SPEC["access_ar"] + ".\n"), text[-80:])
        checks = FACTS.checks_summary(json.dumps({"checks": [{"module": "acs_validate", "blocking": [], "advisory": []}]}))
        row = {"state": "SUCCEEDED",
               "checkpoint": {"kind": DW.KIND, "session_id": "s", "review": {"checks": checks, "type_scope": scope}}}
        self.assertTrue(DW.is_designer(row))
        served = DW.annotate_report(row, b"# report\n").decode("utf-8")
        self.assertEqual(served, FACTS.checks_markdown(checks) + "\n" + text + "\n---\n\n# report\n")
        # A design saved before B1 has no section, and reads as before.
        del row["checkpoint"]["review"]["type_scope"]
        self.assertEqual(DW.annotate_report(row, b"# report\n").decode("utf-8"),
                         FACTS.checks_markdown(checks) + "\n---\n\n# report\n")

    def test_the_sheet_names_the_building_type_on_its_last_line(self):
        model = building("hospital")
        ws = PlanWorkspace()
        rev = ws.propose(model, brief="مستشفى", requirements=[], expected_head=None, note="sheet")
        p = project(rev, 0)
        draft = D.level_drafting(rev.model, 0, p["primitives"], p["source_map"])
        sheet = D.sheet_for(rev.model)
        ops = D.sheet_ops(draft, sheet, D.Paper(sheet), model=rev.model, page_number=1, page_count=1,
                          revision_id=rev.id, model_hash=rev.model_hash, provenance_hash="p" * 64, schedule=True,
                          brief=rev.brief)
        texts = [op["text"] for op in ops if op["op"] == "text"]
        # Readiness D1-18 (FB-09): the access line under the type line, on every sheet.
        self.assertEqual(texts[-3:], [D.CONCEPT_STAMP_AR, "نوع المبنى: مستشفى", "لم تُفحص متطلبات ذوي الإعاقة"])
        unnamed = D.sheet_ops(draft, sheet, D.Paper(sheet), model=dict(rev.model, meta={}), page_number=1,
                              page_count=1, revision_id=rev.id, model_hash=rev.model_hash, provenance_hash="p" * 64,
                              schedule=True)
        self.assertEqual(unnamed[-2]["text"], "نوع المبنى: غير مذكور")
        self.assertEqual(unnamed[-1]["text"], TS.access_line())
        self.assertEqual(unnamed[:-2], ops[:-2], "only the type line differs")
        self.assertEqual(unnamed[-1]["text"], ops[-1]["text"])


class NoTypeChecks(unittest.TestCase):
    """Readiness FB-01, D1-17: a named type ACS has no check of its own for says so,
    «لا توجد فحوص خاصة بهذا النوع», and its type is still named (never hidden)."""
    NONE = ("resort", "restaurant", "library", "university", "government", "parking", "event_hall", "istiraha",
            "bank_branch", "auto_showroom", "auto_workshop")

    def test_the_types_with_no_check_of_their_own_are_exactly_these(self):
        flagged = sorted(t for t in TS.SPEC["types"] if TS.no_type_checks(t))
        self.assertEqual(flagged, sorted(self.NONE))
        for type_id in (None, "", TS.UNKNOWN, "mosque", "hospital", "clinic", "villa", "warehouse", "not_a_type"):
            self.assertFalse(TS.no_type_checks(type_id), type_id)
        print("PASS: %d types say they have no check of their own, and no other" % len(self.NONE))

    def test_the_review_says_it_and_names_the_type(self):
        for type_id in TS.SPEC["types"]:
            if type_id == TS.UNKNOWN:
                continue
            with self.subTest(type_id):
                scope = TS.scope({"meta": {"type": type_id}}, "", [])
                if type_id in self.NONE:
                    self.assertEqual(scope["no_type_checks_ar"], "لا توجد فحوص خاصة بهذا النوع")
                    self.assertEqual(scope["type"], type_id)
                    self.assertIn(TS.type_name(type_id), scope["line_ar"], "the type is named, not hidden")
                else:
                    self.assertNotIn("no_type_checks_ar", scope)
        self.assertNotIn("no_type_checks_ar", TS.scope({}, "", []), "a type no one named says nothing of it")
        print("PASS: the review says «لا توجد فحوص خاصة بهذا النوع» for those types alone")


class Deployed(unittest.TestCase):
    def test_the_image_copies_the_module_and_its_words(self):
        docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertRegex(docker, r"(?m)^COPY [^\n]*\bacs_type_scopes\.py\b[^\n]*\bacs_type_scopes\.json\b")


if __name__ == "__main__":
    unittest.main(verbosity=2)
