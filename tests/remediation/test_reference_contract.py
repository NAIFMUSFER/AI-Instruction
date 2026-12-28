"""A library record can be useful only if it satisfies the owner's current brief."""
import copy
import sys
import os
import tempfile
from unittest.mock import patch
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_design_library as L
from test_design_library import (LibraryStore, VILLA_BRIEF, fixture, row, SQLitePlanStore,
                                 SQLitePlanStoreAdapter, ACTOR, PROJECT, quick_command, Runner, Stop, S)


class ReferenceContract(unittest.TestCase):
    def setUp(self):
        self.villa = L.sanitize(fixture('villa_kit'))['model']

    def offered(self, brief, requirements=None, model=None):
        return L.pick(LibraryStore([row(1)], {1: model or self.villa}), brief, requirements, 1)

    def test_exact_and_paraphrase_keep_a_compatible_record(self):
        for brief in [VILLA_BRIEF, 'أريد فيلا على أرض 20 في 30 متر، دورين، أربع غرف نوم']:
            with self.subTest(brief=brief):
                self.assertEqual([x['id'] for x in self.offered(brief)], [1])

    def test_nearest_is_not_permission_to_conflict(self):
        for brief in ('فيلا من ثلاثة أدوار على أرض 20×30', 'فيلا على أرض 30×20',
                      'فيلا على أرض 20×30 بمدخل من الجنوب', 'فيلا على أرض 20×30 و٦ غرف نوم',
                      'فيلا على أرض 20×30 بدون مجلس', 'فيلا على أرض 20×30 بدون مطبخ',
                      'فيلا على أرض 20×30، غرفة نوم 7×9', 'فيلا ١٧ × ٢٨ دورين',
                      'فيلا على أرض 20×30، حمام سباحة', 'شقق على أرض 20×30',
                      'مستودع 40×60 مع 5 أرصفة تحميل', 'استوديو تسجيل داخل منارة بحرية'):
            with self.subTest(brief=brief):
                self.assertEqual(self.offered(brief), [])

    def test_comparisons_questions_and_approximate_area_are_not_exact(self):
        for words in ["> 4 غرف نوم", "<4 غرف نوم", "4 غرف نوم؟", "4 غرف نوم ❌", "مجلس ومجلس ومجلس"]:
            with self.subTest(words=words):
                self.assertFalse(self.offered("فيلا على أرض 20×30 " + words))
        for area in [599, 601]:
            self.assertFalse(self.offered(f"فيلا على أرض مساحتها {area} متر مربع"))

    def test_warehouse_measures_docks_in_real_geometry(self):
        model = L.sanitize(fixture("baiti_warehouse"))["model"]
        store = LibraryStore([row(1, building_type="industrial", typology="warehouse")], {1: model})
        brief = "مستودع على أرض 80×100 مع "
        self.assertEqual([r["id"] for r in L.pick(store, brief + "أربعة أرصفة تحميل")], [1])
        for text in ["5 أرصفة تحميل", "٨ أرصفة تحميل", "٤ أرصفة تحميل ومهبط طائرات"]:
            self.assertFalse(L.pick(store, brief + text))

    def test_form_constraints_are_checked_not_just_ranked(self):
        for metric, expected in [('level_count', 5), ('site_width_m', 15), ('site_depth_m', 22),
                                 ('dock_count', 5), ('unknown_rule', 5)]:
            requirements=[dict(metric=metric, id='form', confirmed=True, expected=expected)]
            previous=copy.deepcopy(requirements)
            with self.subTest(metric=metric):
                self.assertFalse(self.offered(VILLA_BRIEF, requirements))
                self.assertEqual(requirements,previous)

    def test_index_cannot_vouch_for_changed_geometry(self):
        model=copy.deepcopy(self.villa)
        model['meta']['type']='apartment'
        self.assertEqual(self.offered(VILLA_BRIEF,model=model),[])
        pool=LibraryStore([row(1),row(2)],{1:model,2:self.villa})
        self.assertEqual([r['id'] for r in L.pick(pool,VILLA_BRIEF,None,2)],[2])

    def test_an_unclear_brief_does_not_need_a_template_or_a_database(self):
        store=LibraryStore([row(1)], {1:self.villa})
        for s in ['','فيلا','مبنى مميز', 'فيلا بدون مجلس','فيلا مابي مطبخ', 'فيلا 25 في 35']:
            with self.subTest(brief=s):
                self.assertEqual(L.pick(store,s,None,1),[])
        self.assertFalse(store.requests)

    def test_custom_brief_reaches_generator_verbatim_even_when_references_are_on(self):
        custom = "فيلا على أرض 20×30، استوديو تسجيل بجدار منحني يطل على فناء داخلي"
        runner = Runner()
        with tempfile.TemporaryDirectory() as folder:
            db = SQLitePlanStore(Path(folder) / "p.sqlite3")
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            command = dict(quick_command(), brief=custom)
            with patch.dict(os.environ, {L.SWITCH: "1"}), self.assertRaises(Stop):
                S.generate_and_save(store, PROJECT, ACTOR, command, runner=runner)
        [(target, kwargs)] = runner.calls
        self.assertEqual(target, "acs_workspace_service:generate_plan_candidate")
        self.assertEqual(kwargs["brief"], custom)
        self.assertNotIn("reference", kwargs)

    def test_explicit_type_plot_and_doubts_override_retrieval(self):
        base=dict(brief=VILLA_BRIEF)
        self.assertTrue(L.may_suggest(base))
        for options in [dict(building_type='apartment'),dict(program={'rooms':[]}),
                        dict(plot={'width':40}),dict(doubts={'said':['size']}),
                        dict(source_id='plan'),dict(resume_job_id='prior')]:
            self.assertFalse(L.may_suggest(dict(base,**options)))


if __name__=='__main__':
    unittest.main()
