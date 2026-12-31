"""The street and setbacks a brief states reach a quick generation's plot rules.

Live job f5637e48 (2026-12-11): «فيلا دورين على أرض 20 × 30 م، والمدخل من الشمال على
شارع بعرض 15 م. الارتداد 6 م من الشارع و2 م من الجوانب والخلف.» was generated with the
street assumed north and 15 m wide «because it was not given», and setbacks of 3 m at
the front and 1.5 m elsewhere. The brief's words now fill what the plot block and the
confirmed program leave empty, as the owner's values (acs_plot_rules.brief_streets and
_from_brief, through resolve(brief_words=True) from acs_workspace_service.plot_rules).
The member page reads the same cases before the paid step
(public/app/core/plot-rules.mjs briefStreets/briefPlot; test_brief_plot.mjs). LandArea: a land
given by its area and its upper limit, and the flats of every floor.

Offline: no network, no paid calls.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_brief_plot.py
"""
import json
from pathlib import Path
import sys
import time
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
WORDS = json.loads((HERE / "fixtures" / "brief_check" / "land_and_flats.json").read_text(encoding="utf-8"))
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
    def test_frontage_and_room_dimensions(self):
        text = (HERE.parent / 'fixtures' / 'briefs' / 'west-core-apartment-ar.txt').read_text(encoding='utf-8')
        requirements = brief.extract(text)
        self.assertEqual([r['sides'] for r in requirements if r['metric'] == 'stated_plot_m'], [[30, 25]])
        self.assertFalse(any(r['metric'] == 'stated_plot_area_m2' for r in requirements))
        sizes = [r for r in requirements if r['metric'] == 'stated_room_size_m']
        self.assertEqual([(r['family'], r['count'], r['sides']) for r in sizes], [
            ('majlis', 1, [5, 4.5]), ('living', 1, [5, 5]), ('kitchen', 1, [4, 4]), ('bedroom', 2, [4, 3.5])])
        for r in sizes:
            span = r['source_span']
            self.assertEqual(text[span['start']:span['end']], r['evidence'])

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

    def test_a_box_that_says_otherwise_than_the_words_is_refused_before_paying(self):
        # field_links#2 (audit 25 Dec 2026): 3 m typed over «6 م من الشارع» was built without a word;
        # so were a street, its width, the entrance side, the building ratio and the parking places.
        self.assertGreaterEqual(len(CASES["conflicts"]), 176)
        for case in CASES["conflicts"]:
            plot = P.validate_input(case["plot"])
            found = P.field_conflicts(case["brief"], plot, case.get("front"))
            self.assertEqual([[c["box"], c["label"], c["said"], c["typed"]] for c in found], case["says"], case)
            said = P.fields_conflict(case["brief"], plot) or ""      # the block alone does not say which street he chose
            asked = [c for c in case["says"] if c[0] != "front"]
            self.assertEqual(said.count("تعارض"), len(asked), case)
            for _, label, words, typed in asked:
                self.assertIn("%s: الوصف يذكر %s والحقل %s. صحّح أحدهما قبل البدء." % (label, words, typed), said)
        self.assertEqual(P.field_conflicts("", {"streets": ["N"]}), [])
        self.assertIn("عدد المواقف: الوصف يذكر 6 والحقل 2", P.fields_conflict("عمارة فيها 6 مواقف سيارات", {"parking": {"count": 2}}))
        self.assertIsNone(P.fields_conflict("عمارة فيها 6 مواقف سيارات", {"parking": {"count": 8}}))
        command = {"action": "generate", "job_id": "11111111-1111-4111-8111-111111111111", "brief": LIVE, "requirements": villa(),
                   "expected_head": None, "option": "A", "confirmed": True, "max_provider_calls": 12, "plot": {"setbacks_m": {"N": 3}}}
        with self.assertRaises(S.PlanError) as caught:
            S.generation_command(command)
        self.assertEqual(caught.exception.code, "BRIEF_FIELDS_CONFLICT")
        # Read in the page's confirmation before he started, it is his yes; another one is not.
        said = str(caught.exception)
        start = S.generation_command(dict(command, as_written=[said]))
        self.assertEqual(start["plot"], {"setbacks_m": {"N": 3}})
        self.assertEqual(S.generation_command(start), start, "the job reads the command it was given again")
        with self.assertRaises(S.PlanError) as other:
            S.generation_command(dict(command, as_written=[said], plot={"setbacks_m": {"N": 3}, "max_coverage": 0.9},
                                      brief=LIVE + " نسبة البناء 60%."))
        self.assertIn("نسبة البناء", str(other.exception))
        self.assertNotIn("ارتداد", str(other.exception))
        for bad in (True, [], "نعم", [""], [3]):
            with self.assertRaises(S.PlanError, msg=bad):
                S.generation_command(dict(command, as_written=bad))

    def test_a_number_said_of_a_part_or_as_a_limit_does_not_stop_a_sound_request(self):
        # Checker, 26 Dec 2026: the annex's ratio, the first floor's setback, a minimum and a range
        # were read as the land's own, and «ابدأ توليد هذا الخيار» was refused with a contradiction
        # that was not there. Release 1 accepted each of these.
        land = "فيلا دورين%s على أرض 20 × 30 م، أربع غرف نوم. "
        ways = [(" وملحق علوي", 3, "نسبة بناء الملحق العلوي 50% من السطح.", {"max_coverage": 0.6}),
                (" وملحق علوي", 3, "نسبة بناء الملحق 50% ونسبة البناء 60%.", {"max_coverage": 0.6}),
                ("", 2, "نسبة البناء لا تقل عن 50%.", {"max_coverage": 0.6}),
                ("", 2, "نسبة البناء من 50% إلى 60%.", {"max_coverage": 0.6}),
                ("", 2, "ارتداد الدور الأول 3 م من الأمام.", {"setbacks_m": {"N": 2, "E": 2, "S": 2, "W": 2}}),
                ("", 2, "نسبة البناء 60%.", {"max_coverage": 0.6})]
        for annex, levels, said, plot in ways:
            with self.subTest(said=said):
                command = {"action": "generate", "job_id": "11111111-1111-4111-8111-111111111111", "brief": land % annex + said,
                           "requirements": villa(levels=levels), "expected_head": None, "option": "A", "confirmed": True,
                           "max_provider_calls": 12, "plot": plot, "building_type": "villa"}
                self.assertEqual(S.generation_command(command)["brief"], command["brief"])

    def test_the_page_keeps_no_comparison_of_the_land_of_its_own(self):
        # A copy in core/plot-rules.mjs compared the setbacks alone; the page asks the server for all of them.
        for path in sorted((HERE.parents[1] / "public/app").rglob("*.mjs")):
            self.assertNotRegex(path.read_text(encoding="utf-8"), "setbackConflicts|BRIEF_FIELDS_CONFLICT", str(path))

    def test_one_typed_setback_keeps_the_others_the_words_state(self):
        row = lambda side: {"metric": "stated_setback_m", "side": side, "expected": 2}
        command = {"brief": LIVE, "plot": {"setbacks_m": {"N": 7}}}
        self.assertTrue(S._held_otherwise(row("front"), [], command))
        for side in ("sides", "back", "S"):
            self.assertFalse(S._held_otherwise(row(side), [], command), side)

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

    def test_a_building_larger_than_the_typed_setbacks_leave_is_refused_before_paying(self):
        # Setbacks only read in his words give way to the building he confirmed, and the plan says so
        # (28 Dec 2026: «ارتداد عمارة الجار 9 م» ended a start); typed in the boxes they stop it.
        brief = "فيلا على أرض 20 × 30 م. الارتداد 4 م من كل الجهات."
        command = {"plot": {"parking": {"placement": "none"}}, "brief": brief,
                   "requirements": villa(building=(14, 20)), "option": None, "program": None}
        told = S.plot_rules(command)["assumptions"]
        self.assertIn(P.setbacks_left({"N": 4, "S": 4, "E": 4, "W": 4}), told)
        self.assertTrue(set(P.SETBACK_REFUSALS) >= {"PLOT_BUILDING_EXCEEDS_ENVELOPE"})
        with self.assertRaises(PlanError) as said:
            S.plot_rules(dict(command, plot={"parking": {"placement": "none"}, "setbacks_m": {"N": 4, "S": 4, "E": 4, "W": 4}}))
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


FLATS = ("عمارة سكنية. مساحة الأرض الإجمالية: 300 متر مربع. يحتوي كل طابق على شقتين سكنيتين منفصلتين. "
         "كل شقة مكونة من أربع غرف. توفير مصعد ودرج للأدوار العليا. "
         "يمكن توسيع الأرض إلى 400 متر مربع كحد أقصى.")
BOTH = [{"metric": "site_width_m", "expected": 20}, {"metric": "site_depth_m", "expected": 25}]


def sides(width, depth):
    return [{"metric": "site_width_m", "expected": width}, {"metric": "site_depth_m", "expected": depth}]


class LandArea(unittest.TestCase):
    """2026-12-24: a brief that gives its land by an area («مساحة الأرض: 300 متر مربع») and a limit it
    may grow to reached the review with no row for it, the flats of each floor or the lift."""

    def rows(self, text, metric=brief.LAND_AREA):
        return [r for r in brief.extract(text) if r["metric"] == metric]

    def verdict(self, text, site):
        row, = self.rows(text)
        return brief._measure({"site": site}, row, set(), text)

    def test_the_shared_land_cases(self):
        self.assertGreaterEqual(len([c for c in WORDS["land"] if c["read"]]), 35)
        self.assertGreaterEqual(len([c for c in WORDS["land"] if not c["read"]]), 40)
        for c in WORDS["land"]:
            land = brief.land_area(c["brief"])
            self.assertEqual(land and {k: land[k] for k in ("value", "max", "bound", "evidence")}, c["read"], c["brief"])
            rows = self.rows(c["brief"])
            self.assertEqual(len(rows), 1 if c["read"] else 0, c["brief"])
            for row in rows:            # its evidence is the owner's own characters, and it is no other area too
                span = row["source_span"]
                self.assertEqual(c["brief"][span["start"]:span["end"]], row["evidence"])
                self.assertFalse([r for r in brief.extract(c["brief"]) if r["metric"] == "stated_other_area_m2"
                                  and r["expected"] == row["expected"]], c["brief"])

    def test_what_the_owner_reads(self):
        for text, shown in ((FLATS, "300 م²، ويمكن زيادتها إلى 400 م² كحد أقصى"), ("أرض 300 م²", "300 م²"),
                            ("أرض بين 300 و400 م²", "من 300 إلى 400 م²"), ("مساحة الأرض لا تزيد عن 400 م²", "لا تزيد عن 400 م²"),
                            ("أرض أكثر من 300 م²", "لا تقل عن 300 م²"), ("أرض نحو 300 م²", "نحو 300 م²")):
            row, = self.rows(text)
            self.assertEqual((row["label"], row["shown"]), ("مساحة الأرض", shown))
            self.assertIn({"label": "مساحة الأرض", "shown": shown}, designer.held_rows({"action": "design_rows", "brief": text}))

    def test_the_whole_brief_is_held(self):
        rows = brief.extract(FLATS)
        self.assertEqual([(r["metric"], r["expected"]) for r in rows if r["metric"] in (brief.LAND_AREA, "stated_units_per_level")],
                         [(brief.LAND_AREA, 300), ("stated_units_per_level", 2)])
        self.assertIn("elevator", [r.get("key") for r in rows if r["metric"] == "stated_space_present"])
        self.assertFalse([u for u in brief.unread_items(FLATS, rows) if "متر مربع" in u["label"]])

    def test_the_design_is_held_to_it(self):
        for site in ((15, 20), (20, 20), (16, 22), (17.32, 17.32)):
            self.assertEqual(self.verdict(FLATS, {"w": site[0], "d": site[1]})[0], "ok", site)
        state, message, area = self.verdict(FLATS, {"w": 20, "d": 25})
        self.assertEqual((state, area), ("mismatch", 500))
        self.assertEqual(message, "مساحة الأرض: طلبتَ 300 م²، ويمكن زيادتها إلى 400 م² كحد أقصى، وفي التصميم 500 م² (20 × 25 م).")
        self.assertEqual(self.verdict(FLATS, {"w": 10, "d": 20})[0], "mismatch")
        self.assertEqual(self.verdict("أرض 300 م²", {"w": 20, "d": 20})[0], "mismatch")
        self.assertEqual(self.verdict("أرض 300 م²", {"w": 15.1, "d": 20})[0], "ok")        # 302: inside 1 %
        self.assertEqual(self.verdict("أرض 300 م²", {"w": 15.2, "d": 20})[0], "mismatch")  # 304
        state, message, _ = self.verdict("مساحة الأرض لا تزيد عن 400 م²", {"w": 20, "d": 25})
        self.assertEqual((state, message), ("mismatch", "مساحة الأرض: طلبتَ أن لا تزيد عن 400 م²، وفي التصميم 500 م² (20 × 25 م)."))
        self.assertEqual(self.verdict("مساحة الأرض لا تزيد عن 400 م²", {"w": 10, "d": 20})[0], "ok")
        self.assertEqual(self.verdict("أرض نحو 300 م²", {"w": 20, "d": 20})[0], "note")
        self.assertEqual(self.verdict("أرض 300 م²", {})[0], "note")
        blocked, _ = brief.check({"site": {"w": 20, "d": 25}, "levels": [], "floors": {}}, self.rows(FLATS), FLATS)
        self.assertTrue(blocked[0]["message"].endswith(" صحّح التصميم أو غيّر طلبك قبل الاعتماد."))

    def test_the_sides_stay_the_authority(self):
        self.assertFalse(self.rows("أرض 20 × 15 م، مساحة الأرض 300 م²"))
        self.assertFalse([r for r in brief.extract(FLATS, sides(15, 20)) if r["metric"] == brief.LAND_AREA])
        self.assertFalse([u for u in brief.unread_items(FLATS, sides(15, 20)) if "متر مربع" in u["label"]])
        self.assertIn("أبعاد الأرض", brief.plot_conflict("أرض 20 × 15 م، مساحة الأرض 300 م²", BOTH))

    def test_the_fields_that_contradict_it_are_refused(self):
        self.assertEqual(brief.plot_conflict(FLATS, BOTH),
                         "تعارض بين الوصف والحقول في مساحة الأرض: الوصف يذكر «مساحة الأرض الإجمالية: 300 متر مربع» (حتى 400 م²) "
                         "والحقول عرض الأرض 20 م وعمق الأرض 25 م، أي 500 م². صحّح أحدهما قبل البدء.")
        for text, width, depth in ((FLATS, 15, 20), (FLATS, 20, 20), ("أرض 300 م²", 17.32, 17.32), ("أرض نحو 300 م²", 20, 20),
                                   ("مساحة الأرض لا تزيد عن 400 م²", 10, 20), ("مساحة البناء 300 م²", 20, 25)):
            self.assertIsNone(brief.plot_conflict(text, sides(width, depth)), text)
        self.assertIn("أي 400 م²", brief.plot_conflict("أرض 300 م²", sides(20, 20)))
        self.assertIsNone(brief.plot_conflict(FLATS, BOTH[:1]))        # one side alone has no area

    def test_an_edit_moves_it(self):
        model, rows = {"site": {"w": 15, "d": 20}}, brief.extract(FLATS)
        for asked, metric, value in (("اجعل مساحة الأرض 350 م²", brief.LAND_AREA, 350), ("غيّر مساحة الأرض من 300 م² إلى 350 م²", brief.LAND_AREA, 350),
                                     ("اجعل الأرض 20 × 25 م", "stated_plot_m", 500), ("زد مساحة الأرض 100 م²", brief.LAND_AREA, 300)):
            text, held, _ = brief.follow_chat_request(model, model, FLATS, rows, asked)
            row, = [r for r in held if r["metric"] in (brief.LAND_AREA, "stated_plot_m")]
            self.assertEqual((row["metric"], row["expected"]), (metric, value), asked)
            self.assertEqual(row.get("max"), 400 if value == 300 else None, asked)
            span = row["source_span"]
            self.assertEqual(text[span["start"]:span["end"]], row["evidence"])

    def test_the_quick_path_holds_it_too(self):
        self.assertIn(brief.LAND_AREA, S.DESIGNER_METRICS)
        row = {"metric": brief.LAND_AREA, "expected": 300}
        self.assertFalse(S._held_otherwise(row, BOTH[:1], {}))
        self.assertTrue(S._held_otherwise(row, BOTH, {}))

    def test_the_flats_of_every_floor(self):
        for c in WORDS["flats"]:
            rows = self.rows(c["brief"], "stated_units_per_level")
            self.assertEqual([r["expected"] for r in rows], [c["per_floor"]] if c["per_floor"] else [], c["brief"])

    def test_a_flats_rooms_are_asked_about_never_counted(self):
        for c in WORDS["flat_rooms"]:
            items = [i for i in brief.unclear_items(c["brief"]) if i[0] == "brief-flat-rooms"]
            self.assertEqual([i[1] for i in items], [c["quote"]] if c["quote"] else [], c["brief"])
            if items:
                self.assertFalse([r for r in brief.extract(c["brief"]) if r.get("family") == "bedroom"], c["brief"])
        item, = brief.unclear_items("كل شقة مكونة من أربع غرف")
        self.assertIn("كم منها غرف نوم؟", brief.unclear_question(item))
        _, notes = brief.check({"site": {}, "levels": [], "floors": {}}, [], "كل شقة مكونة من أربع غرف")
        self.assertIn(brief.unclear_note(item), [n["message"] for n in notes])

    def test_a_long_run_of_spaces_costs_nothing(self):
        text = "أرض" + " " * 3000 + "300 م²" + " " * 3000 + "كذا"
        low = brief._Reader(text, False).low
        started = time.perf_counter()
        self.assertEqual(brief._land_spans(low)["value"], 300)
        self.assertLess(time.perf_counter() - started, 1)


if __name__ == "__main__":
    unittest.main()
