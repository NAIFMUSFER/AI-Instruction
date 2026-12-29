"""A library record can be useful only if it satisfies the owner's current brief."""
import copy
import json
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


class MatchedParts(unittest.TestCase):
    """Only the explicitly requested, measured facts can leave the library."""
    def setUp(self):
        self.requests = []
        self.eid = 'poolvilla'
        self.kitchen = dict(id='private', name='private', role='kitchen', rect=[1,1,4.2,4.2])
        self.dining = dict(id='b', role='dining', rect=[5.2,1,4.2,4.2])
        self.rooms = [self.kitchen, self.dining, dict(id='c', role='majlis', rect=[1,7,5.2,4.7])]
        self.model = dict(meta=dict(type='villa'), site=dict(w=25,d=30), wall_t=.2,
                          levels=[dict(template='a',index=0)], floors={'a':dict(rooms=self.rooms)})
        self.exact = dict(role='kitchen', clear_m=[4,4])

    def _request(self, method, path):
        self.requests.append((method, path))
        return [dict(id=self.eid, model=self.model)]

    def parts(self, text, **kw):
        return L.matched_parts(self, dict(brief=text), **kw)

    def test_explicit_dimensions_are_clear_and_independent(self):
        self.assertEqual(self.parts('فيلا، مطبخ 4 × 4 م، استوديو تسجيل، مجلس 4.5×5'), [self.exact])
        self.assertEqual(self.parts('فيلا، مطبخ 4.2×4.2، مجلس 5×4.5'), [dict(role='majlis', clear_m=[5,4.5])])
        self.assertEqual(self.parts('فيلا، مطبخ 4×4، مجلس 20×5، مطبخ 5×4'), [])

    def test_a_door_does_not_turn_a_room_measurement_into_a_range(self):
        source = 'صمم فيلا سكنية في الرياض، مجلس رجال 5 × 4.5 م وباب مباشر بين المجلس وغرفة الطعام، مطبخ ٤×٤، وباب بين المطبخ والغسيل'
        req = dict(action='design', brief=source, building_type='residential')
        self.assertEqual(L._part_request(req)['kind'], 'villa')
        ctx = json.loads(L.design_context(self, req).splitlines()[-1])
        self.assertEqual(ctx['label_comparison']['scope'], 'الرياض')
        self.assertEqual(ctx['label_comparison']['labels'], ['kitchen', 'majlis'])
        self.assertCountEqual(ctx['riyadh_components'], [self.exact, dict(role='majlis', clear_m=[5,4.5])])
        self.assertEqual(len(self.requests), 1)
        self.assertIsNone(L.design_context(self, dict(req, building_type='apartment')))
        self.assertIsNone(L.design_context(self, dict(req, brief=source + '، بدون مجلس ولا مطبخ')))
        self.assertEqual(len(self.requests), 1)

    def test_retreat_uses_only_matching_measures_and_never_borrows_a_villa_graph(self):
        text = ('استراحة عائلية\n* مطبخ ٤×٤ م.\n* جزيرة وسطية إذا سمحت المساحة.\n'
                '* غرفة طعام ٤×٤ م.\n* باب بين المطبخ وغرفة الطعام.\n* مجلس ضيوف ٦×٧ م.')
        result = self.context(text)
        self.assertEqual(set(result), {'riyadh_components'})
        self.assertCountEqual(result['riyadh_components'], [self.exact, dict(role='dining', clear_m=[4,4])])
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(self.context('استراحة، مطبخ، مجلس، باب بين المطبخ والمجلس'))
        self.assertEqual(len(self.requests), 1)

    def test_door_exceptions_do_not_cancel_limits_or_opt_outs(self):
        for words in ('مطبخ ٤×٤، مطبخ بين ٤ و٥ م', 'مطبخ ٤×٤، بدون مطبخ',
                      'مطبخ ٤×٤، مطبخ أو مكتب', 'مطبخ ٤×٤، ألغ المطبخ',
                      'مطبخ ٤×٤، باب بين المطبخ والمجلس، لا أريد مطبخ',
                      'مطبخ ٤×٤، عرضه لا يزيد على ٣ م', 'مطبخ ٤×٤، بلاش منه'):
            with self.subTest(words=words):
                self.assertEqual(self.context('صمم فيلا سكنية في الرياض، ' + words), {})
        self.assertFalse(self.requests)

    def test_optional_dimensions_read_one_owned_riyadh_example(self):
        for enabled in ('0','1'):
            with patch.dict(os.environ, ACS_DESIGN_REFERENCES=enabled):
                self.requests.clear()
                self.assertEqual(self.parts('فيلا، مطبخ ومجلس'), [dict(self.exact,optional=True),
                                 dict(role='majlis',clear_m=[5,4.5],optional=True)])
                self.assertEqual(self.requests, [('GET','/rest/v1/acs_ready_examples?select=id,model&id=eq.poolvilla&limit=1')])

    def test_wrong_identity_site_or_programme(self):
        text = 'عمارة سكنية، مطبخ'
        self.assertEqual(self.parts(text), [])
        self.eid = 'apartments'
        self.model['meta']['type'] = 'apartment'
        self.assertEqual(self.parts(text), [])
        self.model['site'] = dict(w=20,d=25)
        self.model['meta']['type'] = 'villa'
        self.assertEqual(self.parts(text), [])
        self.model['meta']['type'] = 'apartment'
        self.assertEqual(self.parts(text), [dict(self.exact,optional=True)])
        self.assertTrue(self.requests[-1][1].endswith('&id=eq.apartments&limit=1'))

    def test_negation_uncertainty_and_unsourced_programmes(self):
        for t in ['فيلا، مطبخ 4×4، لا أريد مطبخًا','فيلا، مطبخ، ما أبي المطابخ',
                  'فيلا، غرفة نوم 4×4، بدون غرف نوم','فيلا، مطبخ، ألغ فكرة المطبخ',
                  'فيلا، مطبخ أكبر من 4×4','فيلا، مطبخ مستقبلا','فيلا، مطبخ 4×4؟',
                  'فيلا، المطبخ لا يجاور غرفة الطعام','مستودع، مطبخ','مطبخ 4×4']:
            with self.subTest(t=t):
                self.assertEqual(self.parts(t), [])
                self.assertFalse(self.requests)

    def test_retractions_ranges_and_continuations_do_not_use_defaults(self):
        for words in ('مطبخ 4×4، المطبخ ملغي', 'مطبخ، استغن عن المطبخ', 'مطبخ من 4×4 إلى 5×5',
                      'مطبخ، عرضه لا يزيد على 3 م', 'مطبخ، مساحته 8 م²', 'مطبخ، 3×4', 'مطبخ، ألغِه',
                      'على أرض 3×5، مطبخ'):
            with self.subTest(words=words):
                self.assertEqual(self.parts('فيلا، '+words), [])
        self.assertEqual(self.parts('فيلا، مطبخ، 3×4، مجلس 5×4.5'), [dict(role='majlis', clear_m=[5,4.5])])

    def test_a_change_recovery_upload_or_negated_flats_never_seed_a_fresh_design(self):
        for attr in [dict(action='edit'),dict(expected_head=12),dict(revision_id='v5'),
                     dict(reference_revision_id='v1'),dict(resume_job_id='x'),dict(source_mode='copy')]:
            self.assertEqual(L.matched_parts(self,dict(brief='فيلا، مطبخ',**attr)), [])
        for text in ['عدل مخططي، فيلا، مطبخ', 'تعديل على فيلا، مطبخ', 'مبنى سكني بدون شقق، مطبخ',
                     'مبنى سكني عائلي، مطبخ']:
            self.assertEqual(self.parts(text), [])
        self.assertFalse(self.requests)
        self.eid = 'apartments'
        self.model['site'] = dict(w=20,d=25)
        self.model['meta']['type'] = 'apartment'
        for desc in ('مبنى سكني فيه ٣ شقق','مبنى سكني من 3 أدوار وكل دور فيه شقتان','بيت سكني بشقتين',
                     'مبنى سكني من دورين شقتان في الدور، لا تجعل الشقق مكشوفة'):
            self.assertEqual(self.parts(desc+'، مطبخ'), [dict(self.exact,optional=True)])

    def test_measured_wall_same_unit_and_level(self):
        text = 'فيلا، المطبخ ملاصق لغرفة الطعام'
        self.assertEqual(self.parts(text), [dict(role='kitchen',shared_wall_with='dining')])
        for change in [dict(rect=[5.2,5.2,4.2,4.2]),dict(rect=[5.21,1,4.2,4.2]),
                       dict(unit_id='other'),dict(walls=[]),dict(walls=['N','S','E'])]:
            self.rooms[1] = dict(self.dining,**change)
            self.assertEqual(self.parts(text), [])
        self.rooms.pop(1)
        self.model['floors']['b'] = dict(rooms=[self.dining])
        self.model['levels'].append(dict(template='b', index=1))
        self.assertEqual(self.parts(text), [])

    def test_trusted_catalogue_can_mix_with_one_read_and_survive_its_failure(self):
        other = dict(role='majlis', clear_m=[5,4.4])
        catalog = [dict(other, label='private',source_id=77), other, dict(role='private',clear_m=[4,4])]
        text = 'فيلا، مطبخ 4×4، مجلس 5×4.4'
        self.assertCountEqual(self.parts(text,catalog=catalog), [other,self.exact])
        self.assertEqual(len(self.requests), 1)
        with patch.object(self, '_request', side_effect=OSError):
            self.assertEqual(self.parts(text,catalog=catalog), [other])
            self.assertEqual(self.parts(text), [])
        self.assertEqual(L.matched_parts(self,dict(brief=text,catalog=catalog)), [self.exact])
        self.assertEqual(self.parts('فيلا، مجلس 4.4×5',catalog=catalog), [])
        self.assertEqual(self.parts('فيلا، مجلس 5×4.4، بدون مجلس',catalog=catalog), [])

    def test_catalogue_allowlist_and_relation_direction(self):
        catalog = [dict(role='kitchen',shared_wall_with='dining',raw='private'),
                   dict(role='kitchen', clear_m=[4,True]), dict(role='kitchen',clear_m=[4,999]),
                   dict(role='kitchen',clear_m=[4,float('nan')]), {'role':[]}, None]
        self.assertEqual(self.parts('فيلا، غرفة الطعام بجوار المطبخ',catalog=catalog),
                         [dict(role='dining',shared_wall_with='kitchen')])
        self.assertFalse(self.requests)
        self.assertEqual(L.matched_parts(None,dict(brief='فيلا، مطبخ'),catalog=catalog), [])
        for attr in [dict(building_type='apartment'),dict(source_id='x'),dict(doubts={'size':1}),
                     dict(requirements=[dict(confirmed=False)])]:
            self.assertEqual(L.matched_parts(self,dict(brief='فيلا، مطبخ',**attr),catalog=[self.exact]), [])


    def context(self, brief, **options):
        ref = L.design_context(self, dict(brief=brief, **options))
        if not ref:
            return {}
        self.assertNotIn('private', ref)
        return json.loads(ref.splitlines()[-1])

    def test_comparison_scope_includes_every_city_even_without_labels(self):
        import acs_brief_check as B
        index = json.loads(Path(L.__file__).with_name('acs_saudi_context.json').read_text(encoding='utf-8'))
        cities = index['cities']
        self.assertGreaterEqual(len(cities), 25)
        for name in cities:
            self.assertEqual(L._comparison_scope(B.plain('فيلا في '+name+'، مطبخ'), cities), name)
        for text, city in [('مكة', 'مكة المكرمة'),('المدينة', 'المدينة المنورة'),
                           ('بجده', 'جدة'),('للرياض', 'الرياض'),('جيزان', 'جازان'),
                           ('Makkah', 'مكة المكرمة'),('Jeddah', 'جدة')]:
            self.assertEqual(L._comparison_scope(B.plain(text), cities), city)
        for pair in ['جدة والرياض','الرياض وجدة','مكة وبجدة','بريدة وللرياض','مكة والمدينة','جدة أو الرياض']:
            self.assertEqual(self.context('فيلا في '+pair+'، مطبخ ومجلس'), {})
        self.assertFalse(self.requests)

    def test_no_riyadh_default_when_the_owner_gives_an_unindexed_location(self):
        import acs_brief_check as B
        for place in ('في حائل', 'بنجران', 'في بلجرشي', 'في ساحل مجهول', 'في الجبيل',
                      '، الموقع: مكان جديد', '، حي غير معروف', 'في الرياض أو عرعر'):
            text = 'فيلا ' + place + '، مطبخ'
            self.assertIsNone(L._comparison_scope(B.plain(text), ()), text)
            self.assertEqual(self.context(text), {})
            self.assertEqual(self.parts(text), [])
        self.assertFalse(self.requests)
        self.assertIsNone(L._comparison_scope('villa in unknowncity', ()))
        self.assertEqual(L._comparison_scope(B.plain('فيلا في وسط الأرض، مطبخ'), ()), '')
        self.assertEqual(self.context('فيلا، مطبخ')['label_comparison']['scope'], 'Saudi Arabia')

    def test_only_explicit_labels_and_one_valid_read_with_mixed_requests(self):
        text = 'فيلا في الرياض، مطبخ 4×4، مجلس 6×6، غرفة لاختبار العدسات، بدون حمام'
        request = dict(action='design',brief=text)
        before = copy.deepcopy(request)
        ref = L.design_context(self, request)
        self.assertEqual(request, before)
        data = json.loads(ref.splitlines()[-1])
        self.assertEqual(data['riyadh_components'], [self.exact])
        labels = data['label_comparison']
        self.assertEqual(labels['scope'], 'الرياض')
        self.assertEqual(labels['labels'], ['kitchen','majlis'])
        self.assertGreaterEqual(labels['mentions_in_pdfs'], 3)
        self.assertEqual(set(labels), {'scope','labels','mentions_in_pdfs'})
        self.assertNotIn('private', ref)
        self.assertNotIn('العدسات', ref)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.context('فيلا في جدة، مطبخ ومجلس')['label_comparison']['scope'], 'جدة')
        self.assertEqual(len(self.requests), 1)  # No optional Riyadh sizes in another city.

    def test_catalogue_misses_and_non_dimensional_requests_do_not_introduce_rooms(self):
        sample = dict(scope='sa-house-descriptions-v1', cities=['الرياض','جدة','بريدة'], groups=[
            ['الرياض',8,['kitchen','majlis','roof','yard']],['جدة',2,['kitchen']]])
        with patch.object(Path,'read_text',return_value=json.dumps(sample)):
            for city in ('جدة','بريدة','مدينة غير مفهرسة'):
                self.assertEqual(self.context('فيلا في '+city+'، مطبخ'), {})
            labels = self.context('فيلا في الرياض، مطبخ واسع، سطح، بدون حوش، مجلس مستقبلا')
            self.assertEqual(labels, dict(label_comparison=dict(scope='الرياض',labels=['kitchen','roof'],
                                                              mentions_in_pdfs=8)))
            self.assertFalse(self.requests)
            self.assertEqual(self.context('مبنى سكني بشقتين، مطبخ'), {})
            self.assertTrue(self.requests[-1][1].endswith('&id=eq.apartments&limit=1'))

    def test_ambiguous_and_withdrawn_words_cannot_seed_either_source(self):
        for options in [dict(action='chat_edit'),dict(action='repair'),dict(expected_head='v1'),
                        dict(requirements=[dict(confirmed=False)]),dict(requirements=[{}]),
                        dict(source_id='plan'),dict(doubts={'said':['shape']})]:
            self.assertEqual(self.context('فيلا في الرياض، مطبخ',**options), {})
        for words in ('مطبخ، لا أريده','مطبخ، ما أبيه','مطبخ، ألغِه','مطبخ، بلاش منه',
                      'مطبخ، مو لازم','مطبخ، بدونه','تأسيس مطبخ فقط','مطبخ، لا أريده الآن',
                      'بدون مطبخ ولا مجلس','مجلس مستقبلا','مطبخ أو مكتب','مطبخ، مساحته 4 م²'):
            with self.subTest(words=words):
                self.assertEqual(self.context('فيلا في الرياض، '+words), {})
        self.assertFalse(self.requests)

    def test_bare_joins_can_match_labels_without_guessing_sizes_for_custom_rooms(self):
        for text, city, names in [
                ('أريد فيلا في الرياض، مطبخ ومجلس وصالة ومسبح وغرفة تجارب بصرية',
                 'الرياض', {'kitchen','majlis','living'}),
                ('اريد فيلا بجدة مجلس ومطبخ، وغرفة تصوير','جدة', {'kitchen','majlis'})]:
            with self.subTest(city=city):
                data = self.context(text)
                self.assertEqual(set(data), {'label_comparison'})
                self.assertEqual(data['label_comparison']['scope'], city)
                self.assertEqual(set(data['label_comparison']['labels']), names)
        self.assertFalse(self.requests)
        flat = 'عمارة سكنية في الرياض شقتين بكل دور ومجلس ومطبخ'
        req = L._part_request(dict(brief=flat))
        self.assertEqual(req['kind'], 'apartment')
        self.assertEqual(req['labels'], {'kitchen', 'majlis'})
        self.assertEqual(req['roles'], set())
        for text in ('فيلا بجدة بدون مطبخ ومجلس','فيلا بجدة مطبخ أو مجلس','فيلا بجدة صفر مطبخ ومجلس',
                     'فيلا بجدة لا أريد مجلس ومطبخ','فيلا بجدة 2 مطبخ ومجلس',
                     'فيلا، الشقة الأمامية مجلس ومطبخ، الشقة الخلفية بدون مجلس'):
            self.assertEqual(self.context(text), {})

    def test_independent_read_failures_retain_only_verified_facts(self):
        brief = 'فيلا في الرياض، مطبخ 4×4'
        with patch.object(Path, 'read_text', side_effect=OSError):
            self.assertEqual(self.context(brief), {'riyadh_components':[self.exact]})
        with patch.object(self, '_request', side_effect=OSError):
            data = self.context(brief)
            self.assertEqual(set(data), {'label_comparison'})
            self.assertEqual(data['label_comparison']['labels'], ['kitchen'])
            with patch.object(Path, 'read_text', return_value='{'):
                self.assertEqual(self.context(brief), {})

    def test_late_constraints_and_retractions_do_not_seed_either_source(self):
        for phrase in ('لا أحتاج إليه', 'استغنيت عنه', 'لم أعد أريده', 'تراجعت عنه',
                       'لا أريد أن يكون فيه مطبخ', 'لا يزيد عرضه عن 3 م', 'يجب ألا تتجاوز مساحته 10 م²',
                       'لكن بحد أقصى 3 × 4 متر', 'بشرط أن يكون عرضه 7 م', 'بحد أدنى 40 م²', 'إن أمكن'):
            with self.subTest(phrase=phrase):
                self.assertEqual(self.context('فيلا في الرياض، مطبخ، '+phrase), {})
        self.assertEqual(self.context('فيلا في الرياض، مطبخ وهمي للتصوير فقط'), {})
        self.assertFalse(self.requests)
        # Other independent, measured demands remain available verbatim.
        brief = 'فيلا في الرياض، مطبخ، لم أعد أريده، مجلس 5×4.5 م، استوديو خاص'
        matched = self.context(brief)
        self.assertEqual(matched['riyadh_components'], [dict(role='majlis', clear_m=[5,4.5])])
        self.assertEqual(matched['label_comparison']['labels'], ['majlis'])
        self.assertEqual(self.parts('فيلا، مطبخ، بمقاس ٤×٤ م'), [self.exact])
        self.assertEqual(self.parts('فيلا، مطبخ 4×4، بمقاس 3×3 م'), [])

    def test_label_threshold_counts_shared_groups_once_in_the_same_city(self):
        groups = [['بريدة', 2, ['kitchen','majlis']], ['بريدة', 1, ['majlis']],
                  ['جدة', 10, ['kitchen','majlis']]]
        roles = {'kitchen','majlis'}
        self.assertEqual(L._saudi_comparisons(groups,'بريدة',roles),
                         dict(scope='بريدة',labels=['majlis'],mentions_in_pdfs=3))
        self.assertIsNone(L._saudi_comparisons(groups,'بريدة',{'kitchen'}))
        self.assertIsNone(L._saudi_comparisons(groups,'الرياض',roles))


if __name__=='__main__':
    unittest.main()
