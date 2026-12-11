"""Audit G-02 (plan item B2): the building type is read right, asked when unsure, never a house by default.

Before this change «مسجد جامع لـ500 مصلٍ» was read as a house (residential), «قصر أفراح» as
a villa (and its review held it to a dwelling's rules), an istiraha and a bank branch as a
house, and «معرض سيارات مع ورشة» as a factory. The registry (acs_programs.json) now names
these types, «قصر» is a villa word only when «أفراح» or «مناسبات» does not follow it, and the
reading says how sure it is: the winner, its score and the runner-up of another family. A
reading that is not sure is asked about («هل تقصد … أم …؟»); a type the owner chose (a chip,
an answer, the form's «نوع المبنى») always wins and is kept on the saved version.

Offline: no provider, no network. Run:
    ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_audit_building_type_read.py
"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_programs as P  # noqa: E402
import acs_residential_access as RA  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402

FIVE = [('مسجد جامع لـ500 مصلٍ', 'mosque'),
        ('قصر أفراح بقسم رجال وقسم نساء', 'event_hall'),
        ('استراحة بمجلسين ومسبح', 'istiraha'),
        ('فرع بنك مع قسم كبار العملاء', 'bank_branch'),
        ('معرض سيارات مع ورشة', 'auto_showroom')]

# Types read right before this change, which must stay as they were.
KEPT = [('مدرسة فيها 12 فصل ومكتبة وصالة رياضية', 'school'),
        ('مستشفى فيه طوارئ وغرف مرضى وغرفتا عمليات وعيادات', 'hospital'),
        ('فندق من 8 أدوار يحتوي على 40 غرفة نزلاء ولوبي واستقبال ومطعم ومطبخ', 'hotel'),
        ('مبنى مكاتب من 5 أدوار يحتوي على مكاتب مفتوحة وغرف اجتماعات', 'office'),
        ('مطعم فيه صالة طعام ومطبخ ودورات مياه', 'restaurant'),
        ('فيلا دورين فيها مجلس وصالة ومطبخ و4 غرف نوم', 'villa'),
        ('عمارة سكنية 3 أدوار على أرض 20 × 25 م، شقتين في كل دور', 'apartment'),
        ('مستودع 100×60 يحتوي على 6 عمال و2 AMR ورافعة شوكية', 'warehouse'),
        ('مصنع فيه خط إنتاج ومخزن ومكاتب', 'factory'),
        ('عيادة طبية تحتوي على استقبال وصالة انتظار و4 غرف كشف ومختبر وصيدلية', 'clinic')]

ROW = {'id': 'width', 'metric': 'site_width_m', 'expected': 30, 'source': 'requested', 'evidence': '30', 'confirmed': True}


def command(brief, **extra):
    return dict({'action': 'generate', 'job_id': '77777777-7777-4777-8777-777777777777', 'brief': brief,
                 'requirements': [dict(ROW)], 'expected_head': None, 'option': 'A', 'confirmed': True,
                 'max_provider_calls': 3}, **extra)


def one_room(meta):
    return {'meta': meta, 'floors': {'t': {'rooms': [{'id': 'r1', 'rect': [0, 0, 5, 4]}]}},
            'levels': [{'index': 0, 'template': 't'}]}


def node(module, expression):
    """``expression`` of the page module, as the page imports it."""
    out = subprocess.run(['node', '--input-type=module', '-e',
                          "import * as m from './public/app/%s'; console.log(JSON.stringify(%s))" % (module, expression)],
                         cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def starters():
    """The signed-in page's examples."""
    return {s['id']: s for s in node('ui/brief-review.mjs', 'm.briefStarters')}


class VerifiedMisreads(unittest.TestCase):
    def test_the_five_briefs_read_as_the_type_they_name(self):
        for text, want in FIVE:
            with self.subTest(text=text):
                reading = P.read_type(text)
                self.assertEqual((reading['type'], reading['confident']), (want, True), reading)
                self.assertEqual(P.detect_type(text), P.treated_as(want))

    def test_a_wedding_palace_is_not_a_villa_and_its_review_is_not_a_dwellings(self):
        self.assertEqual(P.read_type('قصر للعائلة على أرض 40 × 60')['type'], 'villa')
        for text in ('قصر أفراح', 'قصر الأفراح', 'قصر للمناسبات', 'قصر مناسبات بقسمين'):
            self.assertEqual(P.read_type(text)['type'], 'event_hall', text)
            self.assertEqual(RA.dwelling_kind(one_room({}), text, []), RA.NON_DWELLING, text)
        self.assertEqual(RA.dwelling_kind(one_room({}), 'قصر للعائلة', []), RA.SINGLE_DWELLING)
        self.assertEqual(RA.dwelling_kind(one_room({}), 'مسجد جامع لـ500 مصلٍ', []), RA.NON_DWELLING)

    def test_a_duplex_of_two_units_is_two_dwellings(self):
        # «دوبلكس» names one dwelling; «دوبلكس من وحدتين» names a pair (study apartments-12, -13).
        self.assertEqual(RA.dwelling_kind(one_room({}), 'دوبلكس (بيت شبه متصل) على أرض 12 × 25', []),
                         RA.SINGLE_DWELLING)
        for text in ('دوبلكس من وحدتين متعاكستين جنب بعض', 'دوبلكس وحدتين متعاكستين على أرض ضيقة'):
            self.assertEqual(RA.dwelling_kind(one_room({}), text, []), RA.APARTMENTS, text)

    def test_each_house_and_house_to_house_do_not_name_the_building(self):
        # «كل بيت» and «من بيت لبيت» speak of houses already counted, not of one house
        # (study health-03: a counselling centre beside a hospital, of seven small houses).
        text = 'مركز إرشاد جنب مستشفى، من سبعة بيوت صغيرة كل بيت فيه وظيفة، والسقف يختلف من بيت لبيت'
        self.assertNotEqual(P.read_type(text)['type'], 'residential')
        self.assertEqual(P.read_type('بيت من دورين، كل غرفة بحمام')['type'], 'residential')

    def test_a_type_declared_by_its_new_id_holds_no_dwelling(self):
        for pid in ('mosque', 'event_hall', 'istiraha', 'bank_branch', 'auto_showroom', 'auto_workshop', 'cold_store'):
            self.assertEqual(RA.dwelling_kind(one_room({'type': pid}), '', []), RA.NON_DWELLING, pid)


class NothingReadRightBeforeMoves(unittest.TestCase):
    def test_types_read_right_before_are_read_the_same(self):
        for text, want in KEPT:
            with self.subTest(text=text):
                reading = P.read_type(text)
                self.assertEqual(reading['type'], want, reading)
                self.assertTrue(reading['confident'], reading)

    def test_the_three_ready_examples_keep_their_type(self):
        examples = starters()
        for sid, want in (('apartments', 'apartment'), ('poolvilla', 'villa'), ('foodstore', 'warehouse')):
            reading = P.read_type(examples[sid]['text'])
            self.assertEqual((reading['type'], reading['confident']), (want, True), sid)
            self.assertEqual(P.quick_route(reading['type']), examples[sid]['type'], sid)

    def test_every_typed_example_is_drawn_by_the_generator_it_names(self):
        for sid, starter in starters().items():
            reading = P.read_type(starter['text'])
            if starter['type']:
                self.assertTrue(reading['confident'], sid)
                self.assertEqual(P.quick_route(reading['type']), starter['type'], sid)
            else:
                self.assertIsNone(P.quick_route(reading['type']), sid + ': goes to the designer')

    def test_a_house_is_not_an_inn_and_other_guarded_words(self):
        # «نزل» (an inn) inside «منزل» read every house as a hotel before.
        self.assertEqual(P.read_type('منزل من دورين فيه 4 غرف نوم ومطبخ')['type'], 'residential')
        self.assertEqual(P.read_type('بيت شعبي على أرض 15 × 20')['type'], 'residential')
        self.assertEqual(P.read_type('جامعة فيها كليات وقاعات محاضرات')['type'], 'university')
        self.assertEqual(P.read_type('مصرف مياه الأمطار في فيلا دورين')['type'], 'villa')
        self.assertNotEqual(P.read_type('عمارة سكنية فيها غرفة استراحة للحارس')['type'], 'istiraha')
        self.assertEqual(P.read_type('مستودع تبريد للخضار')['type'], 'cold_store')
        self.assertEqual(P.detect_type('مستودع تبريد للخضار'), 'warehouse', 'the generators keep it a warehouse')


class HowSure(unittest.TestCase):
    def test_a_reading_says_its_winner_score_and_runner_up(self):
        reading = P.read_type('مسجد وقاعة مناسبات')
        self.assertEqual({k: reading[k] for k in ('type', 'score', 'runner_up', 'runner_up_score', 'confident')},
                         {'type': 'event_hall', 'score': 4, 'runner_up': 'mosque', 'runner_up_score': 3, 'confident': True})

    def test_a_tie_or_a_low_score_is_asked_never_a_house(self):
        tie = P.read_type('مبنى متعدد الاستخدامات: محلات تجارية ومكاتب وشقق')
        self.assertFalse(tie['confident'])
        self.assertEqual(P.type_question(tie), 'هل تقصد «متعدد الاستخدامات» أم «عمارة سكنية»؟')
        low = P.read_type('أبغى تصميم على أرض 20 × 30')
        self.assertFalse(low['confident'])
        self.assertEqual(P.type_question(low), 'لم نعرف نوع المبنى من وصفك. هل تقصد «سكني» أم نوعًا آخر؟')
        self.assertEqual(P.type_question(P.read_type(FIVE[0][0])), '')

    def test_villa_and_apartments_are_one_family_and_not_asked_between(self):
        reading = P.read_type('فيلا ومعها عمارة شقق')
        self.assertNotEqual(P.family(reading['runner_up'] or 'office'), 'residential')

    def test_an_explicit_choice_always_wins(self):
        self.assertEqual(P.detect_type('مسجد جامع', 'residential'), 'residential')
        self.assertEqual(P.detect_type('أبغى تصميم على أرض 20 × 30', 'mosque'), 'mosque')
        self.assertEqual(P.detect_type('أي وصف', 'cold_store'), 'warehouse')
        reading = P.read_type('مبنى متعدد الاستخدامات: محلات وشقق', 'apartment')
        self.assertEqual((reading['type'], reading['confident'], reading['explicit']), ('apartment', True, True))

    def test_the_way_each_type_takes(self):
        self.assertEqual([P.quick_route(t) for t in ('apartment', 'villa', 'residential', 'warehouse', 'cold_store')],
                         ['residential', 'residential', 'residential', 'warehouse', 'warehouse'])
        for pid in ('mosque', 'event_hall', 'istiraha', 'bank_branch', 'auto_showroom', 'auto_workshop', 'clinic', 'office'):
            self.assertIsNone(P.quick_route(pid), pid + ' goes to the AI designer')


class TheServerAsksAndKeeps(unittest.TestCase):
    def test_a_tie_in_the_owners_words_is_asked_before_any_paid_call(self):
        brief = 'مبنى متعدد الاستخدامات: محلات تجارية ومكاتب وشقق'
        with self.assertRaises(PlanError) as caught:
            S.generation_command(command(brief))
        self.assertEqual(caught.exception.code, 'TYPE_CHOICE_NEEDED')
        self.assertEqual(str(caught.exception),
                         'هل تقصد «متعدد الاستخدامات» أم «عمارة سكنية»؟ اختر نوع المبنى فوق الوصف ثم أعد الطلب.')
        self.assertEqual(S.generation_command(command(brief, building_type='apartment'))['building_type'], 'apartment')
        # The form's own «نوع المشروع:» line is the form's, not the owner's words.
        with self.assertRaises(PlanError):
            S.generation_command(command(brief + '\n\nنوع المشروع: سكني / عمارة / فيلا'))

    def test_a_request_already_accepted_is_not_asked_again(self):
        brief = 'مبنى متعدد الاستخدامات: محلات تجارية ومكاتب وشقق'
        # A kept version adopted later re-checks its stored request; a resumed job continues one.
        self.assertNotIn('building_type', S.generation_command(command(brief), kept=True))
        self.assertEqual(S.generation_command(command(brief, resume_job_id='88888888-8888-4888-8888-888888888888'))['brief'], brief)

    def test_an_example_that_names_two_types_is_asked_before_the_quick_generator(self):
        showroom = starters()['showroom']['text']
        reading = P.read_type(P.owner_words(showroom))
        self.assertEqual((reading['type'], reading['runner_up'], reading['confident']), ('retail', 'warehouse', False))
        with self.assertRaises(PlanError) as caught:
            S.generation_command(command(showroom))
        self.assertEqual(caught.exception.code, 'TYPE_CHOICE_NEEDED')
        self.assertEqual(node('ui/building-type.mjs', "[m.typeToAsk(%s,null), m.typeToAsk(%s,null,true)?.runner_up]"
                              % (json.dumps(showroom), json.dumps(showroom))), [None, 'warehouse'],
                         'the page asks it before «التالي», as the server would; the designer reads its words')

    def test_an_unknown_type_is_refused(self):
        for bad in ('castle', 3, ''):
            with self.assertRaises(PlanError) as caught:
                S.generation_command(command('عمارة سكنية', building_type=bad))
            self.assertEqual(caught.exception.code, 'INVALID_BUILDING_TYPE')
            self.assertEqual(str(caught.exception), 'اختر نوع المبنى من القائمة.')

    def test_the_chosen_type_reaches_the_planner_and_is_kept_on_the_version(self):
        import acs_plan_bridge
        seen = {}

        def provider(prompt, **kw):
            seen['btype'] = kw.get('btype')
            return {'building': {'site': {'w': 30, 'd': 40}, 'wall_h': 3, 'floor_height': 3.2, 'meta': {},
                                 'levels': [{'index': 0, 'name': 'L0', 'template': 't'}],
                                 'floors': {'t': {'rooms': [{'id': 'r1', 'name': 'قاعة', 'rect': [1, 1, 20, 20]}]}}}}
        with patch.object(acs_plan_bridge, 'generate_candidate', provider):
            out = S.generate_plan_candidate('أبغى مبنى على أرض 30 × 40 م', [dict(ROW)], 'A', 3, building_type='mosque')
        self.assertEqual(seen['btype'], 'mosque')
        self.assertEqual(out['building']['meta']['type'], 'mosque')

    def test_the_checks_read_the_chosen_type(self):
        self.assertEqual(S.brief_type({'brief': 'أبغى مبنى', 'building_type': 'warehouse'}), 'warehouse')
        self.assertEqual(S.brief_type({'brief': 'مسجد جامع'}), 'mosque')
        with self.assertRaises(PlanError) as caught:
            S.plot_rules({'plot': {}, 'brief': 'عمارة سكنية', 'building_type': 'mosque', 'requirements': []})
        self.assertIn(caught.exception.code, {'INVALID_PLOT_RULES', 'INVALID_PLOT'})

    def test_a_stored_cold_store_is_measured_as_a_warehouse(self):
        import acs_plan_scorecard as SC
        self.assertEqual(SC._typology({'meta': {'type': 'cold_store'}}), 'warehouse')
        self.assertEqual(SC._typology({'meta': {'type': 'mosque'}}), 'mosque')


class OneWordList(unittest.TestCase):
    def test_the_review_and_the_visitor_page_read_the_same_words(self):
        words = P.REGISTRY['building_words']
        for word, pid in words['other_use'].items():
            self.assertIsNotNone(P.program(pid), word)
            reading = P.read_type(word)
            if reading['score'] >= 3:
                self.assertEqual(P.family(reading['type']), P.family(pid), word)
        self.assertEqual(RA._HOUSE.pattern, P.words_pattern(P.building_word_stems('house')))
        self.assertEqual(RA._OTHER_USE.pattern, P.words_pattern(P.building_word_stems('other_use')))
        visitor = P.words_pattern(P.building_word_stems('visitor'), r'[\p{L}\p{N}_]')
        self.assertEqual(node('generated/building-words.mjs', '[m.OTHER_BUILDING.source, m.OTHER_BUILDING.flags]'), [visitor, 'iu'])

    def test_the_generated_module_is_what_its_script_writes(self):
        out = subprocess.run([sys.executable, 'tools/build_building_words.py', '--check'], cwd=ROOT,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_whole_words_only(self):
        other = re.compile(P.words_pattern(P.building_word_stems('other_use')), re.I)
        for text in ('جامعة الملك سعود', 'مكتبة في الدور الأرضي', 'مستودعاتي'):
            self.assertEqual(bool(other.search(text)), text == 'مستودعاتي', text)
        for text in ('عيادتي', 'والمسجد', 'للجامع', 'قصر الأفراح'):
            self.assertTrue(other.search(text), text)

    def test_the_new_programs_are_indicative_only(self):
        for pid in ('mosque', 'event_hall', 'istiraha', 'bank_branch', 'auto_showroom', 'auto_workshop', 'cold_store'):
            prog = P.program(pid)
            self.assertTrue(prog['name_ar'] and prog['strong'], pid)
            self.assertFalse(set(prog) - {'id', 'name_ar', 'domain', 'categories', 'strong', 'weak', 'guards', 'treated_as'}, pid)
            self.assertNotIn(pid, P.REGISTRY.get('suggested_spaces', {}), 'no suggested spaces or numbers invented')


if __name__ == '__main__':
    unittest.main(verbosity=2)
