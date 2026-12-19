"""The street and setbacks a brief states reach a quick generation's plot rules.

Live job f5637e48 (2026-12-11): «فيلا دورين على أرض 20 × 30 م، والمدخل من الشمال على
شارع بعرض 15 م. الارتداد 6 م من الشارع و2 م من الجوانب والخلف.» was generated with the
street assumed north and 15 m wide «because it was not given», and setbacks of 3 m at
the front and 1.5 m elsewhere. The brief's words now fill what the plot block and the
confirmed program leave empty, as the owner's values (acs_plot_rules.brief_streets and
_from_brief, through resolve(brief_words=True) from acs_workspace_service.plot_rules).
The member page reads the same cases before the paid step
(public/app/core/plot-rules.mjs briefStreets/briefPlot; test_brief_plot.mjs).

Offline: no network, no paid calls.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_brief_plot.py
"""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_brief_check as brief
import acs_designer_workspace as designer
import acs_programs as programs
import acs_plot_rules as P  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402

CASES = json.loads((HERE / "fixtures" / "plot_rules" / "brief_plot.json").read_text(encoding="utf-8"))
LIVE = ("فيلا دورين على أرض 20 × 30 م، والمدخل من الشمال على شارع بعرض 15 م. "
        "الارتداد 6 م من الشارع و2 م من الجوانب والخلف. بدون قبو.")


def requirement(rid, metric, expected):
    return {"id": rid, "metric": metric, "expected": expected, "confirmed": True, "source": "inferred"}


def villa(width=20, depth=30, levels=2, building=None):
    rows = [requirement("w", "site_width_m", width), requirement("d", "site_depth_m", depth),
            requirement("l", "level_count", levels), requirement("u", "unit_count", 1)]
    if building:
        rows += [requirement("bw", "building_width_m", building[0]), requirement("bd", "building_depth_m", building[1])]
    return rows


def filled(brief, plot=None):
    """What _from_brief leaves, in the fixture's shape (side streets' widths, stated setbacks)."""
    out = P._from_brief(P.validate_input(plot or {}), brief)
    front = out["streets"][0] if out["streets"] else None
    return {"streets": out["streets"], "street_width_m": out["street_width_m"],
            "street_widths_m": {k: v for k, v in (out.get("street_widths_m") or {}).items()
                                if k != front and v is not None},
            "setbacks_m": {k: v for k, v in out["setbacks_m"].items() if v is not None}}


class BriefPlot(unittest.TestCase):
    def test_the_shared_street_cases(self):
        self.assertGreaterEqual(len(CASES["streets"]), 12)
        for case in CASES["streets"]:
            with self.subTest(brief=case["brief"]):
                sides, widths, loose = P.brief_streets(case["brief"])
                self.assertEqual(sides, case["sides"])
                self.assertEqual(widths, {k: float(v) for k, v in case["widths"].items()})
                self.assertEqual(loose, case["loose"])

    def test_the_shared_plot_cases(self):
        self.assertGreaterEqual(len(CASES["plots"]), 7)
        for case in CASES["plots"]:
            with self.subTest(brief=case["brief"], plot=case["plot"]):
                self.assertEqual(filled(case["brief"], case["plot"]), case["expect"])

    def test_the_live_job_is_generated_with_its_own_street_and_setbacks(self):
        rules = S.plot_rules({"plot": {}, "brief": LIVE, "requirements": villa(), "option": None, "program": None})
        self.assertEqual((rules["streets"], rules["street_source"]), (["N"], "user"))
        self.assertEqual((rules["street_width_m"], rules["street_width_source"]), (15.0, "user"))
        self.assertEqual(rules["setbacks_m"], {"N": 6.0, "E": 2.0, "S": 2.0, "W": 2.0})
        self.assertEqual(set(rules["setback_sources"].values()), {"user"})
        said = " ".join(rules["assumptions"])
        self.assertNotIn("جهة الشارع غير محددة", said)
        self.assertNotIn("عرض الشارع 15 م لأنه غير محدد", said)
        # 16 × 22 m to the walls' outer faces on the 20 × 30 m land.
        self.assertIn("16 × 22 م = 352 م²", said)

    def test_the_plot_block_says_first(self):
        rules = P.resolve({"streets": ["S"], "setbacks_m": {"N": 4}}, LIVE, villa(), brief_words=True)
        self.assertEqual(rules["streets"], ["S"])
        # The front is the plot block's street; the brief's 6 m «from the street» goes there.
        self.assertEqual(rules["setbacks_m"], {"N": 4.0, "E": 2.0, "S": 6.0, "W": 2.0})
        self.assertEqual(rules["street_width_source"], "assumed", "a width said of the north street is not the south one's")

    def test_the_confirmed_program_says_before_the_brief(self):
        program = {"site": {"street_sides": ["E"], "street_width_m": 20, "setbacks_m": {"E": 5}}}
        rules = P.resolve({}, LIVE, villa(), program=program, brief_words=True)
        self.assertEqual((rules["streets"], rules["street_width_m"]), (["E"], 20.0))
        self.assertEqual(rules["setbacks_m"], {"N": 2.0, "E": 5.0, "S": 2.0, "W": 2.0})

    def test_a_review_without_plot_rules_measures_as_before(self):
        # The review of a version made without stamped rules keeps its own reading.
        rules = P.resolve({}, LIVE, villa())
        self.assertEqual(rules["street_source"], "assumed")
        self.assertEqual(rules["street_width_source"], "assumed")
        self.assertNotEqual(rules["setbacks_m"], {"N": 6.0, "E": 2.0, "S": 2.0, "W": 2.0})

    def test_a_building_larger_than_the_stated_setbacks_leave_is_refused_before_paying(self):
        brief = "فيلا على أرض 20 × 30 م. الارتداد 4 م من كل الجهات."
        with self.assertRaises(PlanError) as said:
            S.plot_rules({"plot": {"parking": {"placement": "none"}}, "brief": brief,
                          "requirements": villa(building=(14, 20)), "option": None, "program": None})
        self.assertEqual(said.exception.code, "PLOT_BUILDING_EXCEEDS_ENVELOPE")
        # Without the brief's words the default setbacks leave room for it.
        P.resolve({"parking": {"placement": "none"}}, brief, villa(building=(14, 20)))

    def test_no_street_word_no_street(self):
        for brief in ("فيلا على أرض 20 × 30 م", "فيلا، جهة الشارع: لا أعرف الآن",
                      "فيلا. ارتداد الشارع 6 م.", "فيلا على شارعين"):
            with self.subTest(brief=brief):
                self.assertEqual(P.brief_streets(brief)[0], [])


class BusinessBriefs(unittest.TestCase):
    def test_explicit_cold_storage_wins_over_loading_dock(self):
        for text in ("مستودع تبريد أغذية مع رصيف تحميل وغرفة تجميد",
                     "مستودع مبرد فيه رصيف تحميل"):
            self.assertEqual(programs.read_type(text)["type"], "cold_store")
        self.assertEqual(programs.read_type("مستودع عام برصيف تحميل")["type"], "warehouse")

    def test_labelled_rectangle_has_width_first_and_real_evidence(self):
        for text in ("مستودع على أرض مستطيلة عرضها ٣٢ م وعمقها ٤٥ م",
                     "مستودع على أرض عمقها ٤٥ م وعرضها ٣٢ م",
                     "مستودع وأرضي عمقها ٤٥ م، وعرضها ٣٢ م",
                     "🏡 أرضي عرضها ٣٢٠٠ سم وعمقها ٤٥ م",
                     "عرض المبنى ٣٠ م وعمقه ٤٠ م وأرضي عرضها ٣٢ مترًا وعمقها ٤٥٠٠٠ مم"):
            row = brief.brief_plot(text)
            self.assertEqual(row["sides"], [32, 45])
            a = row["source_span"]
            self.assertEqual(row["evidence"], text[a["start"]:a["end"]])
        for text in ("صالة مستطيلة عرضها ٣٢ م وعمقها ٤٥ م", "أرض عرضها ٣٢ م ومخزن عمقه ٤٥ م",
                     "دور أرضي عرضها ٣٢ م وعمقها ٤٥ م", "معارض عرضها ٣٢ م وعمقها ٤٥ م",
                     "الطابق الأرضي عرضه ٣٢ م وعمقه ٤٥ م", "أرضي عرضها ٣٢ م وعمقها ٤٥ م²"):
            self.assertIsNone(brief.brief_plot(text))

    def test_offices_scope_and_approval(self):
        text = ("مبنى مكاتب دورين. الأرضي استقبال وقاعة اجتماعات ومكتبان مغلقان وحمام مهيأ. "
                "الأول مساحة عمل مفتوحة ومكتب مدير.")
        row, = [r for r in brief.extract(text) if r.get("family") == "office"]
        self.assertEqual(row["level"], 0)
        self.assertIn({"label": "عدد المكاتب في الدور الأرضي", "shown": "2"},
                      designer.held_rows({"action": "design_rows", "brief": text}))
        room = {"role": "office", "name": "مكتب", "rect": [0, 0, 5, 5]}
        b = {"levels": [{"index": 0, "template": "g"}, {"index": 1, "template": "f"}],
             "floors": {"g": {"rooms": [room, room]}, "f": {"rooms": [room]}}}
        self.assertEqual(brief._measure(b, row, set(), text), ("ok", "", 2))
        b["floors"]["g"]["rooms"].pop()
        self.assertEqual(brief._measure(b, row, set(), text)[0], "mismatch")
        for s, level in (("مبنى مكاتب فيه مكتبان", None), ("الأول مكتبان", 1),
                         ("الأرضي استقبال، والإجمالي مكتبان", None)):
            r, = [r for r in brief.extract(s) if r.get("family") == "office"]
            self.assertEqual(r.get("level"), level)

    def test_site_apron_alone_is_not_a_loading_door(self):
        row = {"metric": "stated_dock_count", "expected": 1}
        b = {"site": {"features": [{"kind": "dock", "rect": [11, 9, 6, 3]}]}}
        status, message, count = brief._measure(b, row, set(), "")
        self.assertEqual((status, count), ("mismatch", 0))
        self.assertIn("باب تحميل", message)
        self.assertNotIn("باب تحميل", brief._measure({}, row, set(), "")[1])

    def test_single_floor_after_the_plot_or_street(self):
        for text in ("فرع بنك على أرض عرضها ٢٤ م وعمقها ٢٩ م، شارع شرقي ٢٠ م. دور أرضي.",
                     "معرض سيارات على أرض ٣٢ × ٣٨ م والشارع جنوبي بعرض ٣٠ م. دور أرضي بواجهة زجاجية.",
                     "مستودع تبريد على أرض 28 × 38 م، شارع شمالي ٢٤ م. دور أرضي بارتفاع ٦ م."):
            rows = designer.held_rows({"action": "design_rows", "brief": text})
            self.assertIn({"label": "عدد الأدوار", "shown": "1"}, rows)
        for text in ("مبنى على أرض ٢٤ × ٢٩ م. دور أرضي. والدور الأول مكاتب.",
                     "مبنى على أرض ٢٤ × ٢٩ م. للجناح دور أرضي.",
                     "مبنى على أرض ٢٤ × ٢٩ م. دور أرضي ودوران علويان."):
            self.assertFalse([r for r in brief.extract(text) if r["metric"] == "level_count" and r["expected"] == 1])


if __name__ == "__main__":
    unittest.main()
