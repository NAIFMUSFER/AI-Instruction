"""A villa from the form is a livable Saudi villa, or the review says why not.

Live job bc82d27f (QA project, villa starter, street W, parking in the front
setback) succeeded with no finding and could be approved, yet its upper floor
was one 77 m² room named «غرف النوم» and the house had no bathroom. Villas had
no structured program, nothing forced separate bedrooms or bathrooms, and the
large generic-space check in acs_validate skips any room whose role is bedroom.

Here: the sanitized live model now produces blocking findings, a livable villa
on the same plot passes, and each livability check is exercised on its own.
The generation side is in test_villa_generation.py.
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_validate as V
import acs_villa_program as VP
import acs_plot_rules as P
import acs_workspace_service as S
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from acs_plan_store_reload import load_workspace

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'villa_program'
PROJECT = '11111111-1111-4111-8111-111111111111'
ACTOR = '22222222-2222-4222-8222-222222222222'
# The signed-in form's villa starter (brief-review.mjs), as the QA job sent it.
STARTER = ('أبغى فيلا عائلية في جدة. عرض الأرض ١٨ متر وعمق الأرض ٢٨ متر. عدد الأدوار ٢ شاملة الأرضي.\n'
           'أبغى مجلس الضيوف قريب من المدخل، وصالة الأسرة تطل على الحديقة. خلّ غرف النوم في الدور '
           'العلوي والمطبخ قريب من غرفة الطعام.\n\nنوع المشروع: سكني / عمارة / فيلا')
PLOT = {'streets': ['W'], 'parking': {'placement': 'front_setback'}}


def starter_rows():
    """The rows the QA job confirmed from the starter text (brief-review.mjs)."""
    out = []
    for i, (metric, expected, evidence) in enumerate((('site_width_m', 18, 'عرض الأرض ١٨ متر'),
                                                      ('site_depth_m', 28, 'عمق الأرض ٢٨ متر'),
                                                      ('level_count', 2, 'عدد الأدوار ٢'))):
        start = STARTER.index(evidence)
        out.append({'id': 'brief-%d' % i, 'metric': metric, 'expected': expected, 'source': 'requested',
                    'source_id': 'brief:text', 'evidence': evidence, 'confirmed': True,
                    'source_span': {'start': start, 'end': start + len(evidence)}})
    return out


def fixture(name):
    return json.loads((FIXTURES / (name + '.json')).read_text(encoding='utf-8'))


def review(model, brief, requirements):
    ws = PlanLockWorkspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=brief, requirements=requirements, expected_head=None, note='villa program')
    return ws.review(rev.id)


def codes(items):
    return sorted(i['code'] for i in items)


def with_program(brief, requirements, bedrooms=4, bathrooms=5, ensuite=1):
    """Append the rows the step-01 villa fields send (residential-options.mjs)."""
    rows = [dict(r) for r in requirements]
    for metric, role, expected, label in (('room_count', 'bedroom', bedrooms, 'غرف النوم في الفيلا'),
                                          ('ensuite_bedroom_count', None, ensuite, 'غرف نوم بحمام خاص'),
                                          ('room_count', 'bathroom', bathrooms, 'الحمامات ودورات المياه في الفيلا')):
        evidence = label + ': ' + str(expected)
        start = len(brief) + 1
        brief += '\n' + evidence
        row = {'id': 'villa-' + metric + '-' + (role or 'all'), 'metric': metric, 'expected': expected,
               'source': 'inferred', 'source_id': VP.VILLA_PROGRAM_SOURCE, 'evidence': evidence,
               'source_span': {'start': start, 'end': len(brief)}, 'confirmed': True}
        if role:
            row['role'] = role
        rows.append(row)
    return brief, rows


def room(model, template, rid):
    return next(r for r in model['floors'][template]['rooms'] if r['id'] == rid)


class LiveVilla(unittest.TestCase):
    def setUp(self):
        self.case = fixture('job_bc82d27f')

    def test_the_sanitized_live_model_is_now_blocked(self):
        for brief, rows in ((self.case['brief'], self.case['requirements']), (STARTER, starter_rows())):
            with self.subTest(brief=brief[:20]):
                result = review(self.case['model'], brief, rows)
                self.assertFalse(result['can_approve'])
                self.assertEqual(result['scopes']['dwelling_program'], 'FAIL')
                # FE-1 (2026-12-08): the stair room's door, in the middle of its long side,
                # opens onto the rising flight ACS draws there; upstairs the same door opens
                # over the well of the flight below (audit 25 Dec 2026). Each blocks too.
                self.assertEqual(codes(result['issues']), ['MAJLIS_DINING_ACCESS'] + ['STAIR_DOOR_ON_FLIGHT'] * 2
                                 + ['VILLA_AGGREGATE_ROOM', 'VILLA_NO_BATHROOM'])
                self.assertEqual([i['room_ref'][0] for i in result['issues'] if i['code'] == 'STAIR_DOOR_ON_FLIGHT'],
                                 ['ground', 'upper'])
                merged = next(i for i in result['issues'] if i['code'] == 'VILLA_AGGREGATE_ROOM')
                self.assertEqual(merged['room_ref'], ['upper', 'bedrooms'])
                self.assertIn('«غرف النوم»', merged['message'])
                self.assertIn('77 م²', merged['message'])
                self.assertTrue(all(i['severity'] == 'error' for i in result['issues']))
                # Guest dining is only accessible through family living or kitchen.
                self.assertEqual({k: v for k, v in result['scopes'].items() if v != 'NOT_VERIFIED'},
                                 {'rectangular_geometry': 'PASS', 'program': 'PASS', 'topology': 'PASS',
                                  'vertical_circulation': 'PASS', 'plot_rules': 'PASS', 'dwelling_program': 'FAIL',
                                  'type_rules': 'FAIL'})

    def test_why_the_existing_checks_missed_it(self):
        model = self.case['model']
        bedrooms = room(model, 'upper', 'bedrooms')
        self.assertEqual((bedrooms['name'], bedrooms['role'], bedrooms['rect'][2] * bedrooms['rect'][3]),
                         ('غرف النوم', 'bedroom', 77.0))
        findings, _ = V.validate_building(model)
        self.assertFalse([f for f in findings if 'حيّز عام' in f], 'role bedroom is exempt from the generic-space check')
        self.assertEqual(existing_geometry_verifier(model)['issues'], [])
        self.assertFalse([r for f in model['floors'].values() for r in f['rooms'] if VP.role(r) in VP.BATH_ROLES])

    def test_with_the_confirmed_villa_program_the_counts_fail_too(self):
        brief, rows = with_program(self.case['brief'], self.case['requirements'])
        result = review(self.case['model'], brief, rows)
        mismatched = sorted(i['requirement_id'] for i in result['issues'] if i['code'] == 'REQUIREMENT_MISMATCH')
        self.assertEqual(mismatched, ['villa-ensuite_bedroom_count-all', 'villa-room_count-bathroom',
                                      'villa-room_count-bedroom'])
        self.assertEqual(result['scopes']['program'], 'FAIL')
        self.assertIn('VILLA_AGGREGATE_ROOM', codes(result['issues']))
        self.assertIn('VILLA_NO_BATHROOM', codes(result['issues']))

    def test_the_saved_workspace_shows_arabic_findings_and_refuses_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = SQLitePlanStore(Path(tmp) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            ws = load_workspace(store, PROJECT, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
            ws.propose(self.case['model'], brief=self.case['brief'], requirements=self.case['requirements'],
                       expected_head=None, note='live villa replay')
            store.save_revision(PROJECT, actor_id=ACTOR, revision=ws.get(ws.head), expected_head=None)
            view = S.view(store, PROJECT, ACTOR)
        self.assertFalse(view['authority']['can_approve_concept'])
        blocking = [f for f in view['review_findings'] if f.get('severity') != 'advisory']
        self.assertEqual(codes(blocking), ['MAJLIS_DINING_ACCESS'] + ['STAIR_DOOR_ON_FLIGHT'] * 2
                         + ['VILLA_AGGREGATE_ROOM', 'VILLA_NO_BATHROOM'])
        self.assertTrue(all(any('؀' <= c <= 'ۿ' for c in f['message']) for f in blocking))


class LivableVilla(unittest.TestCase):
    def setUp(self):
        self.case = fixture('villa_livable')

    def check(self, model=None, brief=None, rows=None):
        return review(model or self.case['model'], self.case['brief'] if brief is None else brief,
                      self.case['requirements'] if rows is None else rows)

    def test_the_livable_villa_passes_with_its_program(self):
        result = self.check()
        self.assertTrue(result['can_approve'], result['issues'][:4])
        self.assertEqual(result['scopes']['dwelling_program'], 'PASS')
        # FB-14 (D1-25): its upstairs «حمام ١» stands wholly over the dining room, an advisory note.
        # Its stair, whose width the plan does not state, is drawn with landings as wide as its
        # 1.11 m flights since 2026-12-23 (a 0.89 m floor landing was told here before: FB-12).
        self.assertEqual([(i['code'], i['room_ref']) for i in result['advisories']],
                         [('WET_ROOM_OVER_DRY_ROOM', ['upper', 'bath_1'])])
        self.assertEqual(VP.confirmed_program(self.case['requirements']),
                         {'bedroom': 4, 'bathroom': 5, 'maid_room': 0, 'driver_room': 0, 'ensuite': 1})
        self.assertEqual(VP.ensuite_bedroom_count(self.case['model']), 1)

    def test_an_aggregate_bedroom_blocks(self):
        model = copy.deepcopy(self.case['model'])
        room(model, 'upper', 'bedroom_3').update(name='غرف النوم', rect=[5.5, 9.5, 3.5, 9.5])
        model['floors']['upper']['rooms'].remove(room(model, 'upper', 'bedroom_4'))
        room(model, 'upper', 'spine')['doors'].pop()
        result = self.check(model)
        self.assertIn('VILLA_AGGREGATE_ROOM', codes(result['issues']))
        self.assertIn('REQUIREMENT_MISMATCH', codes(result['issues']), 'three bedrooms, not four')
        self.assertFalse(result['can_approve'])

    @patch.object(VP, 'MASTER_BEDROOM_MAX_M2', 30.0)   # these measure a master as one bedroom was measured before 2026-12-08
    def test_an_oversized_bedroom_blocks_with_the_program_and_advises_without_it(self):
        model = copy.deepcopy(self.case['model'])
        room(model, 'upper', 'master_bedroom')['rect'] = [5.5, 1.5, 5.0, 6.5]   # 32.5 m²
        room(model, 'upper', 'master_bath')['rect'] = [10.5, 1.5, 2.5, 5.5]
        with patch.object(VP, 'BEDROOM_MAX_M2', 30.0):
            found = VP.check(model, self.case['brief'], self.case['requirements'])
            self.assertIn('VILLA_BEDROOM_OVERSIZED', codes(found[0]))
            old = VP.check(model, 'villa', [])
            self.assertIn('VILLA_BEDROOM_OVERSIZED', codes(old[1]), 'an old revision gets advice, not a block')
            room(model, 'upper', 'master_bedroom')['rect'] = [5.5, 1.5, 7.0, 7.0]   # 49 m²: several rooms
            self.assertIn('VILLA_BEDROOM_OVERSIZED', codes(VP.check(model, 'villa', [])[0]))

    @patch.object(VP, 'MASTER_BEDROOM_MAX_M2', 30.0)   # these measure a master as one bedroom was measured before 2026-12-08
    def test_the_oversized_bedroom_advice_names_only_what_is_not_a_room_of_its_own(self):
        """Owner journey 2026-11-30: a master bedroom with its bath and dressing already their own
        rooms beside it was told «واجعل الحمام الخاص وغرفة الملابس فراغين منفصلين»."""
        model = copy.deepcopy(self.case['model'])
        room(model, 'upper', 'master_bedroom')['rect'] = [5.5, 1.5, 5.0, 6.5]   # 32.5 m²
        room(model, 'upper', 'master_bath')['rect'] = [10.5, 1.5, 2.5, 5.5]     # its own bath, beside it

        def advice(m):
            with patch.object(VP, 'BEDROOM_MAX_M2', 30.0):
                found = VP.check(m, 'villa', [])
            return next(f['message'] for f in found[0] + found[1] if f['code'] == 'VILLA_BEDROOM_OVERSIZED')
        self.assertIn('واجعل غرفة الملابس فراغًا منفصلًا', advice(model), 'the bath is already its own room')
        self.assertNotIn('الحمام الخاص', advice(model))
        dressed = copy.deepcopy(model)
        dressed['floors']['upper']['rooms'].append({'id': 'master_dressing', 'name': 'غرفة ملابس', 'role': 'dressing',
                                                    'rect': [5.5, 8.0, 2.0, 1.5], 'doors': [], 'windows': []})
        text = advice(dressed)
        self.assertNotIn('واجعل', text, 'both are already rooms of their own: nothing to separate')
        self.assertTrue(text.rstrip().endswith(')') and 'المعتادة لغرفة النوم الرئيسية. صغّرها.' in text, text)
        self.assertNotIn('قسّمها', text, 'a master bedroom is never told to become several rooms')
        alone = copy.deepcopy(model)
        room(alone, 'upper', 'master_bath')['role'] = 'storage'
        self.assertIn('واجعل الحمام الخاص وغرفة الملابس فراغين منفصلين', advice(alone))

    @patch.object(VP, 'MASTER_BEDROOM_MAX_M2', 30.0)   # these measure a master as one bedroom was measured before 2026-12-08
    def test_a_bedroom_the_owner_sized_is_not_called_oversized(self):
        """Review 2026-12-01 #13 (9a8c6ede): VILLA_BEDROOM_OVERSIZED on the master the owner sized
        4.12 x 7.50 himself. A size the brief writes (rect or clear size, within 0.05 m) is his."""
        model = copy.deepcopy(self.case['model'])
        room(model, 'upper', 'master_bedroom')['rect'] = [5.5, 1.5, 4.52, 7.9]   # 4.32 x 7.70 clear: 33.3 m²
        room(model, 'upper', 'master_bath')['rect'] = [10.02, 1.5, 2.5, 5.5]
        found = lambda brief, rows=(): codes(sum(VP.check(model, brief, list(rows)), []))
        self.assertIn('VILLA_BEDROOM_OVERSIZED', found('villa'))
        self.assertNotIn('VILLA_BEDROOM_OVERSIZED', found('فيلا، ماستر مع ملابس وحمام ٤٫٥٢ × ٧٫٩٠'))
        self.assertNotIn('VILLA_BEDROOM_OVERSIZED', found('villa, master bedroom 7.9 x 4.52'))
        self.assertNotIn('VILLA_BEDROOM_OVERSIZED', found('فيلا، ماستر ٤٫٣٢ × ٧٫٧٠'), 'the clear size, one wall less')
        self.assertIn('VILLA_BEDROOM_OVERSIZED', found('فيلا، ماستر ٤٫٠٠ × ٧٫٥٠'), 'another size: still told')
        self.assertEqual(VP.stated_sizes('مجلس 7.60 × 5.50، طعام ٦٫٨٠ x ٤٫٠٠'), [(7.6, 5.5), (6.8, 4.0)])
        rows = self.case['requirements']
        repair = lambda brief: codes(VP.layout_findings(model, rows, brief))
        with patch.object(VP, 'BEDROOM_MAX_M2', 30.0):
            self.assertIn('VILLA_BEDROOM_OVERSIZED', repair(None), 'the layout repair is told without the brief')
            self.assertNotIn('VILLA_BEDROOM_OVERSIZED', repair('ماستر 4.52 × 7.90'), 'and not with it')

    @patch.object(VP, 'MASTER_BEDROOM_MAX_M2', 30.0)   # these measure a master as one bedroom was measured before 2026-12-08
    def test_a_bedroom_is_measured_between_its_walls(self):
        """Launch QA round 2 (P-101, «إطلاق2-مخطط»): «غرفة نوم ماستر مساحتها 30.96 م²، أكبر من 30 م²» of a
        master the plan and its PDF show 4.10 x 7.00 = 28.70 m² clear. The owner reads and states
        clear sizes, so the clear area is what is compared, and what the note says."""
        model = copy.deepcopy(self.case['model'])
        room(model, 'upper', 'master_bedroom')['rect'] = [5.5, 1.5, 4.3, 7.2]     # 30.96 m² on centrelines
        room(model, 'upper', 'master_bath')['rect'] = [9.8, 1.5, 2.5, 5.5]
        self.assertNotIn('VILLA_BEDROOM_OVERSIZED', codes(sum(VP.check(model, 'villa', []), [])),
                         '4.10 x 7.00 clear is 28.70 m²: under the 30 m² of one bedroom')
        room(model, 'upper', 'master_bedroom')['rect'] = [5.5, 1.5, 4.6, 7.2]     # 4.40 x 7.00 clear: 30.8 m²
        room(model, 'upper', 'master_bath')['rect'] = [10.1, 1.5, 2.5, 5.5]
        text = next(f['message'] for f in sum(VP.check(model, 'villa', []), []) if f['code'] == 'VILLA_BEDROOM_OVERSIZED')
        self.assertIn('مساحتها الصافية 30.8 م²', text)
        self.assertNotIn('33.12', text, 'never the centreline area, unlabelled')

    def test_the_layout_stage_measures_a_bedroom_as_the_review_does(self):
        """Audit 2026-12-25: the layout repair compared the centreline area, the review the clear
        one: a bedroom the review accepts was sent to a paid repair as too large."""
        rows, brief = self.case['requirements'], self.case['brief']
        for rect, name in (([5.5, 1.5, 4.3, 7.2], 'غرفة نوم 2'), ([5.5, 1.5, 4.6, 7.2], 'غرفة نوم 2'),
                           ([5.5, 1.5, 6.2, 6.6], 'غرفة النوم الرئيسية'), ([5.5, 1.5, 7.2, 6.2], 'غرفة النوم الرئيسية')):
            model = copy.deepcopy(self.case['model'])
            bed = room(model, 'upper', 'master_bedroom')
            bed.update(rect=rect, name=name)
            if name == 'غرفة نوم 2':
                bed['id'] = 'bed_2'
            with self.subTest(rect=rect, name=name):
                told = [f for f in sum(VP.check(model, brief, rows), []) if f['code'] == 'VILLA_BEDROOM_OVERSIZED']
                sent = [f for f in VP.layout_findings(model, rows, brief) if f['code'] == 'VILLA_BEDROOM_OVERSIZED']
                self.assertEqual([f['room_ref'] for f in sent], [f['room_ref'] for f in told])
                for f in sent:
                    self.assertIn('مساحتها الصافية ' + VP._fmt(f['area_m2']) + ' م²', told[0]['message'])

    def test_the_planner_is_told_the_limits_the_review_holds(self):
        """It was told 30 m² of the master bedroom, which the review measures against 40."""
        import acs_residential_generation as G
        one, main, least = ('%g' % v for v in (VP.BEDROOM_MAX_M2, VP.MASTER_BEDROOM_MAX_M2, VP.BEDROOM_MIN_M2))
        self.assertIn('حتى ' + main + ' م² صافية، وأي غرفة نوم أخرى حتى ' + one + ' م² صافية', G.VILLA_ROOM_PROGRAM)
        self.assertIn('ولا تقل عن ' + least + ' م² صافية', G.VILLA_ROOM_PROGRAM)
        for text in (G.SINGLE_DWELLING_PLANNING, G.SINGLE_DWELLING_REPAIR):
            words = ' '.join(text.split())
            self.assertRegex(words, 'under ' + least + ' m2 clear.{0,3}at most ' + one + ' m2')
            self.assertRegex(words, 'the largest bedroom, at most ' + main + ' m2')

    def test_a_master_bedroom_is_measured_against_a_master_not_one_bedroom(self):
        """Owner's phone 2026-12-08 («k»): «غرفة نوم أكبر من المعتاد… 31.2 م² أكبر من 30 م²… قسّمها إلى
        غرف أو صغّرها» of «غرفة النوم الرئيسية (ماستر)» 6.0 x 5.2 clear. Shrinking it as told left its
        door on a 0.30 m gap. A master is commonly 30-40 m² clear, and is never told to split."""
        model = copy.deepcopy(self.case['model'])
        master_room = room(model, 'upper', 'master_bedroom')
        master_room['rect'] = [5.5, 1.5, 6.2, 5.4]                                 # 6.0 x 5.2 clear: 31.2 m²
        room(model, 'upper', 'master_bath')['rect'] = [11.7, 1.5, 2.5, 5.5]
        found = lambda: [f for f in sum(VP.check(model, 'villa', []), []) if f['code'] == 'VILLA_BEDROOM_OVERSIZED']
        for name, role_ in (('غرفة النوم الرئيسية (ماستر)', 'bedroom'), ('Master bedroom', 'bedroom'),
                            ('غرفة نوم', 'master_bedroom')):
            master_room['name'], master_room['role'] = name, role_
            master_room['id'] = 'suite' if role_ == 'master_bedroom' or name != 'غرفة نوم' else master_room['id']
            self.assertEqual(found(), [], name)
        master_room.update(id='bed_big', name='غرفة نوم 2', role='bedroom')        # the same size, not a master
        self.assertEqual(len(found()), 1)
        self.assertIn('قسّمها إلى غرف أو صغّرها', found()[0]['message'])
        master_room.update(id='master_bedroom', name='غرفة النوم الرئيسية', rect=[5.5, 1.5, 7.2, 6.2])  # 7.0 x 6.0: 42 m²
        room(model, 'upper', 'master_bath')['rect'] = [12.7, 1.5, 2.5, 5.5]
        text = found()[0]['message']
        self.assertIn('مساحتها الصافية 42 م²، أكبر من 40 م² المعتادة لغرفة النوم الرئيسية. صغّرها', text)
        self.assertNotIn('قسّمها', text)
        self.assertEqual(VP.bed_max({'name': 'غرفة نوم ماستر', 'role': 'bedroom'}), 40.0)
        self.assertEqual(VP.bed_max({'name': 'غرفة نوم 3', 'role': 'bedroom'}), VP.BEDROOM_MAX_M2)

    def test_an_upper_floor_without_a_bathroom(self):
        model = copy.deepcopy(self.case['model'])
        for rid in ('master_bath', 'bath_1', 'bath_2'):
            room(model, 'upper', rid)['role'] = 'storage'
        blocking, advisory = VP.check(model, self.case['brief'], self.case['requirements'])
        floor = next(i for i in blocking if i['code'] == 'VILLA_FLOOR_WITHOUT_BATHROOM')
        self.assertEqual(floor['room_ref'][0], 'upper')
        self.assertIn('الدور الأول', floor['message'])
        self.assertIn('VILLA_FLOOR_WITHOUT_BATHROOM', codes(VP.check(model, 'villa', [])[1]))
        self.assertEqual(VP.ensuite_bedroom_count(model), 0)

    def test_bedrooms_whose_floor_has_only_the_masters_ensuite(self):
        """Live re-verify 2026-12-09 (N1): the upper floor had the master bedroom and its
        en-suite, and bedrooms 2-4 with no bathroom they could reach; the review passed
        «برنامج الفيلا وصلاحية السكن» because the floor had a bathroom."""
        model = copy.deepcopy(self.case['model'])
        for rid in ('bath_1', 'bath_2'):
            room(model, 'upper', rid)['role'] = 'storage'
        blocking, _ = VP.check(model, self.case['brief'], self.case['requirements'])
        found = next(i for i in blocking if i['code'] == 'VILLA_FLOOR_WITHOUT_SHARED_BATHROOM')
        self.assertEqual(found['room_ref'], ['upper', 'bedroom_2'])
        for part in ('و«', 'في الدور الأول بلا حمام تصل إليه',
                     'لا يُدخل إليه إلا من «غرفة النوم الرئيسية»', 'أضف حمامًا مشتركًا يُدخل إليه من الممر'):
            self.assertIn(part, found['message'])
        self.assertNotIn('VILLA_FLOOR_WITHOUT_BATHROOM', codes(blocking))
        result = self.check(model)
        self.assertFalse(result['can_approve'])
        self.assertEqual(result['scopes']['dwelling_program'], 'FAIL')
        # Without the confirmed program it is told, not blocking; the layout repair is told too.
        _, advisory = VP.check(model, 'villa', [])
        self.assertIn('VILLA_FLOOR_WITHOUT_SHARED_BATHROOM', codes(advisory))
        self.assertIn('VILLA_FLOOR_WITHOUT_SHARED_BATHROOM',
                      [f['code'] for f in VP.layout_findings(model, self.case['requirements'])])
        # One bathroom off the corridor serves them all again.
        room(model, 'upper', 'bath_2')['role'] = 'bathroom'
        self.assertNotIn('VILLA_FLOOR_WITHOUT_SHARED_BATHROOM', codes(sum(VP.check(model, 'villa', []), [])))

    def test_a_service_rooms_own_wc_is_not_the_bedrooms_bathroom(self):
        model = copy.deepcopy(self.case['model'])
        for rid in ('bath_1', 'bath_2'):
            room(model, 'upper', rid)['role'] = 'storage'
        # The linen store becomes a driver's room whose WC (bath_1) opens only into it.
        store, bath = room(model, 'upper', 'linen_store'), room(model, 'upper', 'bath_1')
        store.update(role='driver_room', name='غرفة السائق')
        store['doors'].append({'id': 'drv_wc', 'edge': 'N', 'offset': 1.5, 'width': .8, 'height': 2.1})
        bath.update(role='bathroom', name='دورة مياه السائق')
        bath['doors'] = [{'id': 'wc_drv', 'edge': 'S', 'offset': 1.5, 'width': .8, 'height': 2.1}]
        upper = P._rooms(model, 'upper')
        self.assertEqual(VP._only_room(bath, upper)['id'], 'linen_store')
        self.assertEqual(VP.shared_baths([bath], upper), [])
        blocking, _ = VP.check(model, self.case['brief'], self.case['requirements'])
        found = next(i for i in blocking if i['code'] == 'VILLA_FLOOR_WITHOUT_SHARED_BATHROOM')
        self.assertIn('«غرفة السائق»', found['message'])

    def test_a_house_without_any_bathroom_always_blocks(self):
        model = copy.deepcopy(self.case['model'])
        for floor in model['floors'].values():
            for r in floor['rooms']:
                if r.get('role') == 'bathroom':
                    r['role'] = 'storage'
        self.assertEqual(codes(VP.check(model, 'villa', [])[0]), ['VILLA_NO_BATHROOM'])

    def test_the_guest_wc(self):
        model = copy.deepcopy(self.case['model'])
        for rid in ('guest_wc', 'family_bath'):
            room(model, 'ground', rid)['role'] = 'storage'
        blocking, _ = VP.check(model, self.case['brief'], self.case['requirements'])
        self.assertIn('VILLA_GUEST_WC_MISSING', codes(blocking), 'the confirmed bathroom count includes it')
        blocking, advisory = VP.check(model, 'villa', [])
        self.assertNotIn('VILLA_GUEST_WC_MISSING', codes(blocking))
        self.assertIn('VILLA_GUEST_WC_MISSING', codes(advisory))
        blocking, _ = VP.check(model, 'فيلا مع دورة مياه للضيوف', [])
        self.assertIn('VILLA_GUEST_WC_MISSING', codes(blocking), 'the brief asked for it')

    def test_an_ensuite_that_opens_to_the_corridor_is_not_private(self):
        model = copy.deepcopy(self.case['model'])
        bath = room(model, 'upper', 'master_bath')
        bath['doors'].append({'id': 'mb_corridor', 'edge': 'S', 'offset': 2.0, 'width': .8, 'height': 2.1, 'material': 'wood'})
        room(model, 'upper', 'corridor_n')['doors'].append(
            {'id': 'cn_mb', 'edge': 'N', 'offset': 2.0, 'width': .8, 'height': 2.1, 'material': 'wood'})
        self.assertEqual(VP.ensuite_bedroom_count(model), 0)
        result = self.check(model)
        self.assertEqual([i['requirement_id'] for i in result['issues'] if i['code'] == 'REQUIREMENT_MISMATCH'],
                         ['villa-ensuite_bedroom_count-all'])

    def test_kitchen_on_an_interior_wall_and_majlis_far_from_the_entrance(self):
        door = lambda e, o: {'id': e + str(o), 'edge': e, 'offset': o, 'width': .9, 'height': 2.1, 'material': 'wood'}
        r = lambda rid, role, rect, doors: {'id': rid, 'role': role, 'name': rid, 'rect': rect, 'doors': doors,
                                            'windows': [], 'walls': 'all', 'unit_id': 'villa'}
        rooms = [r('hall', 'entrance', [0, 0, 10, 2], [door('W', 1), door('S', 5), door('E', 1)]),
                 r('kitchen', 'kitchen', [3, 2, 4, 4], [door('N', 2)]),
                 r('west', 'living', [0, 2, 3, 10], []), r('east', 'living', [7, 2, 3, 10], []),
                 r('south', 'dining', [3, 6, 4, 6], [door('N', 2)]),
                 r('majlis', 'majlis', [10, 0, 5, 12], [door('W', 11)]),
                 r('wc', 'bathroom', [0, 12, 3, 2], [door('N', 1)])]
        rooms[1]['doors'] = [door('N', 2)]
        b = {'site': {'w': 15, 'd': 14}, 'levels': [{'index': 0, 'template': 'g'}], 'floors': {'g': {'rooms': rooms}}}
        blocking, advisory = VP.check(b, 'فيلا', [])
        self.assertIn('VILLA_KITCHEN_INTERIOR', codes(advisory))
        self.assertIn('VILLA_MAJLIS_FAR', codes(advisory))
        blocking, _ = VP.check(b, 'فيلا، المطبخ على جدار خارجي، والمجلس قريب من المدخل', [])
        self.assertEqual(codes(blocking), ['VILLA_KITCHEN_INTERIOR', 'VILLA_MAJLIS_FAR'])
        # With plot rules the plot check reports the majlis (PLOT_ZONING_MAJLIS_FAR) instead.
        self.assertNotIn('VILLA_MAJLIS_FAR', codes(sum(VP.check(b, 'فيلا', [], plot={'any': 1}), [])))

    def test_aggregate_names_and_roles(self):
        for name in ('غرف النوم', 'الغُرف', 'الحمامات', 'دورات المياه', 'منطقة النوم', 'جناح غرف النوم', 'Bedrooms',
                     'sleeping area'):
            with self.subTest(name=name):
                self.assertTrue(VP.aggregate({'name': name, 'role': 'bedroom'}))
        for name in ('غرفة النوم الرئيسية', 'غرفة نوم ٢', 'حمام مشترك', 'دورة مياه الضيوف', 'مجلس الرجال',
                     'صالة الأسرة', 'Master bedroom', 'جناح الضيوف'):
            with self.subTest(name=name):
                self.assertFalse(VP.aggregate({'name': name, 'role': 'bedroom'}))
        self.assertTrue(VP.aggregate({'name': 'x', 'role': 'bedrooms'}))
        self.assertTrue(VP.aggregate({'name': 'x', 'role': 'غرف نوم'}))


def live_v1():
    """The rooms of the live quick generation of 2026-12-09 07:08Z (N11): its V1 draft on
    7c3c411, read from the saved revision (ids, roles, names and rects; doors left out)."""
    rooms = lambda *rows: [dict(zip(('id', 'role', 'name', 'rect'), r), doors=[], windows=[]) for r in rows]
    ground = rooms(('entrance_lobby', 'lobby', 'بهو المدخل', [1.5, 5.5, 3, 3]),
                   ('majlis', 'majlis', 'المجلس', [4.5, 5.5, 5, 4.25]),
                   ('guest_wc', 'bathroom', 'دورة مياه الضيوف', [1.5, 8.5, 1.8, 2.05]),
                   ('kitchen', 'kitchen', 'المطبخ', [14.3, 5.5, 4.2, 3.7]),
                   ('living', 'living', 'الصالة', [4.5, 9.75, 6.2, 5.2]),
                   ('driver_room', 'driver_room', 'غرفة السائق', [14.3, 9.2, 3, 3.25]),
                   ('driver_wc', 'bathroom', 'دورة مياه السائق', [14.3, 12.45, 1.8, 1.8]),
                   ('stairs_ground', 'stairs', 'الدرج', [9.5, 5.5, 2.3, 4.25]),
                   ('corridor_ground_1', 'corridor', 'ممر الدور الأرضي ١', [10.7, 9.75, 1.1, 5.2]),
                   ('corridor_ground_2', 'corridor', 'ممر الدور الأرضي ٢', [11.8, 5.5, 2.5, 9.45]))
    upper = rooms(('master_bedroom', 'bedroom', 'غرفة النوم الرئيسية', [4.5, 5.5, 3.5, 3]),
                  ('master_bathroom', 'bathroom', 'حمام الغرفة الرئيسية', [8, 5.5, 1.5, 3]),
                  ('bedroom2', 'bedroom', 'غرفة نوم ٢', [1.5, 9.75, 3, 5.2]),
                  ('bedroom3', 'bedroom', 'غرفة نوم ٣', [4.5, 9.75, 3, 5.2]),
                  ('bedroom4', 'bedroom', 'غرفة نوم ٤', [1.5, 5.5, 3, 3]),
                  ('shared_bathroom', 'bathroom', 'الحمام المشترك', [7.5, 9.75, 2, 5.2]),
                  ('corridor_upper', 'corridor', 'ممر الدور العلوي', [1.5, 8.5, 8, 1.25]),
                  ('stairs_upper', 'stairs', 'درج الدور العلوي', [9.5, 5.5, 2.3, 4.25]))
    return {'site': {'w': 20, 'd': 30}, 'wall_t': 0.2, 'floor_height': 3.6,
            'levels': [{'id': 'L0', 'index': 0, 'template': 'ground'}, {'id': 'L1', 'index': 1, 'template': 'upper'}],
            'floors': {'ground': {'rooms': ground}, 'upper': {'rooms': upper}}}


class SmallBedrooms(unittest.TestCase):
    """Live re-verify 2026-12-09 (N11): the master bedroom 3.30 x 2.80 m (9.24 m² clear) beside
    bedrooms of 2.80 x 5.00 m (14 m²), and bedroom 4 of 2.80 x 2.80 m (7.84 m²): the review said
    «لا توجد ملاحظات». Both are now advisory notes, naming the storey; neither blocks approval."""

    def found(self, model=None, brief='villa', rows=()):
        blocking, advisory = VP.check(model or live_v1(), brief, list(rows))
        return blocking, {f['code']: f for f in advisory}

    def test_the_live_v1_gets_two_advisory_notes(self):
        blocking, notes = self.found()
        self.assertEqual(sorted(notes), ['VILLA_BEDROOM_SMALL', 'VILLA_MASTER_SMALLER'])
        self.assertEqual(notes['VILLA_BEDROOM_SMALL']['message'],
                         '[upper/bedroom4] «غرفة نوم ٤» غرفة نوم مساحتها الصافية 7.84 م²، أصغر من 9 م² المفترضة '
                         'حدًّا أدنى لغرفة نوم (سرير وخزانة وممر حولهما). كبّرها على حساب الممر أو غرفة مجاورة. (الدور الأول)')
        self.assertEqual(notes['VILLA_MASTER_SMALLER']['message'],
                         '[upper/master_bedroom] «غرفة النوم الرئيسية» مساحتها الصافية 9.24 م²، أصغر من «غرفة نوم ٢» '
                         '(14 م²). المعتاد أن تكون غرفة النوم الرئيسية أكبر غرف النوم: كبّرها، أو اجعل '
                         'الغرفة الأكبر هي الرئيسية وانقل إليها حمامها الخاص. (الدور الأول)')
        self.assertEqual(notes['VILLA_MASTER_SMALLER']['room_ref'], ['upper', 'master_bedroom'])
        self.assertTrue(all(f['severity'] == 'advisory' for f in notes.values()))
        self.assertFalse({'VILLA_BEDROOM_SMALL', 'VILLA_MASTER_SMALLER'} & set(codes(blocking)))

    def test_never_a_block_even_with_the_confirmed_program(self):
        brief, rows = with_program('فيلا دورين', [], bedrooms=4, bathrooms=4, ensuite=1)
        blocking, notes = self.found(brief=brief, rows=rows)
        self.assertIn('VILLA_MASTER_SMALLER', notes)
        self.assertFalse({'VILLA_BEDROOM_SMALL', 'VILLA_MASTER_SMALLER'} & set(codes(blocking)))
        self.assertNotIn('VILLA_MASTER_SMALLER', codes(VP.layout_findings(live_v1(), rows, brief)),
                         'never a soft layout finding: it buys no paid repair call')

    def test_a_size_the_owner_stated_is_neither_small_nor_compared(self):
        _, notes = self.found(brief='فيلا، ماستر 3.30 × 2.80')
        self.assertNotIn('VILLA_MASTER_SMALLER', notes)
        self.assertIn('VILLA_BEDROOM_SMALL', notes)
        _, notes = self.found(brief='فيلا، غرفة نوم ٤ ٢٫٨٠ × ٢٫٨٠، وغرفتان ٢٫٨ × ٥')
        self.assertEqual(sorted(notes), [], 'bedroom 4 and the larger bedrooms are the owner\'s sizes')

    def test_a_master_that_is_the_largest_or_within_half_a_metre(self):
        model = live_v1()
        room(model, 'upper', 'master_bedroom')['rect'] = [1.5, 9.75, 3, 5.2]
        room(model, 'upper', 'bedroom2')['rect'] = [4.5, 5.5, 3.5, 3]
        self.assertNotIn('VILLA_MASTER_SMALLER', self.found(model)[1])
        model = live_v1()
        room(model, 'upper', 'master_bedroom')['rect'] = [4.5, 5.5, 3.0, 5.1]       # 2.8 x 4.9 = 13.72 m²
        self.assertNotIn('VILLA_MASTER_SMALLER', self.found(model)[1], '0.28 m² less: within the tolerance')
        room(model, 'upper', 'master_bedroom')['rect'] = [4.5, 5.5, 3.0, 4.9]       # 2.8 x 4.7 = 13.16 m²
        self.assertIn('VILLA_MASTER_SMALLER', self.found(model)[1])

    def test_the_larger_bedroom_on_another_storey_is_named_with_its_storey(self):
        model = live_v1()
        model['floors']['ground']['rooms'].append({'id': 'guest_bedroom', 'role': 'bedroom', 'name': 'غرفة نوم الضيوف',
                                                   'rect': [14.3, 14.25, 4.2, 5], 'doors': [], 'windows': []})
        text = self.found(model)[1]['VILLA_MASTER_SMALLER']['message']
        self.assertIn('أصغر من «غرفة نوم الضيوف» (19.2 م² في الدور الأرضي)', text)
        self.assertTrue(text.endswith('(الدور الأول)'), text)


class BathroomLeast(unittest.TestCase):
    """Live re-verify 2026-12-09 (N8): «ماستر بحمامها وثلاث غرف نوم، وحمامين، وغرفة سائق» on two
    storeys was confirmed as 3 bathrooms, the en-suite, the guest WC and the driver's WC. The
    paid draft (8 requests) left bedrooms 2-4 upstairs without a bathroom and the review refused
    it. The program is now refused before any paid call, as the villa form refuses it."""

    def rows(self, bathrooms, levels=2):
        rows = [r for r in starter_rows() if r['metric'] != 'level_count']
        rows.append(dict(starter_rows()[2], expected=levels))
        brief, rows = with_program(STARTER, rows, bedrooms=4, bathrooms=bathrooms)
        rows.append({'id': 'villa-room_count-driver_room', 'metric': 'room_count', 'role': 'driver_room', 'expected': 1,
                     'source': 'inferred', 'source_id': VP.VILLA_PROGRAM_SOURCE, 'evidence': 'غرفة السائق: 1',
                     'confirmed': True})
        return brief, rows

    def command(self, brief, rows):
        return {'action': 'generate', 'job_id': '77777777-7777-4777-8777-777777777777', 'brief': brief,
                'requirements': rows, 'expected_head': None, 'option': 'A', 'confirmed': True,
                'max_provider_calls': 3}

    def test_least_counts_a_shared_bathroom_over_two_storeys(self):
        program = {'bedroom': 4, 'bathroom': 3, 'maid_room': 0, 'driver_room': 1, 'ensuite': 1}
        self.assertEqual(VP.bathroom_least(program, 2), (4, 1))
        self.assertEqual(VP.bathroom_least(program, 1), (3, 0), 'one storey: the guest WC serves them')
        self.assertEqual(VP.bathroom_least(dict(program, bedroom=1), 2), (3, 0), 'only the master')

    def test_the_live_program_is_refused_before_any_paid_call(self):
        brief, rows = self.rows(3)
        message = VP.bathroom_shortfall(rows, 2)
        self.assertIn('(3) أقل من الحد الأدنى لهذا البرنامج (4)', message)
        self.assertIn('وحمام مشترك يُدخل إليه من الممر لغرف النوم الأخرى', message)
        with patch('acs_plan_bridge.generate_candidate', side_effect=AssertionError('no paid call')):
            with self.assertRaises(S.PlanError) as caught:
                S.generation_command(self.command(brief, rows))
        self.assertEqual(caught.exception.code, 'VILLA_BATHROOMS_TOO_FEW')
        self.assertIn('عدّل عدد الحمامات في جدول المتطلبات (وفي الوصف إن ذكرته فيه) ثم أكّده', str(caught.exception))

    def test_enough_bathrooms_pass_and_the_prompt_says_the_shared_ones(self):
        from acs_residential_generation import villa_program_text
        brief, rows = self.rows(5)
        self.assertIsNone(VP.bathroom_shortfall(rows, 2))
        S.generation_command(self.command(brief, rows))
        self.assertIn('والباقي 2 حمام مشترك role=bathroom لغرف النوم التي بلا حمام خاص', villa_program_text(rows))
        brief, rows = self.rows(3, levels=1)
        S.generation_command(self.command(brief, rows))  # one storey: the guest WC serves them
        self.assertNotIn('والباقي', villa_program_text(rows))


class Compatibility(unittest.TestCase):
    def test_apartment_revisions_review_as_before(self):
        case = json.loads((Path(__file__).resolve().parent / 'fixtures' / 'notes_job' / 'job_1b21c5d2.json')
                          .read_text(encoding='utf-8'))
        result = review(case['model'], case['brief'], case['requirements'])
        self.assertNotIn('dwelling_program', result['scopes'])
        # Review 2026-12-01 #8: a revision without plot rules is now measured against the
        # default setbacks and coverage too; those notes are told, never blocking, and are
        # the only notes this apartment gets (it had none before), but for its shared stair:
        # ACS's first default (0.90 m flights, 0.25 m treads), measured since 2026-12-23.
        stair = [a for a in result['advisories'] if a['code'].startswith('STAIR_')]
        self.assertEqual(sorted(a['code'] for a in stair), ['STAIR_MAIN_WIDTH', 'STAIR_ROOM_SHORT'])
        rest = [a for a in result['advisories'] if a not in stair]
        self.assertTrue(rest)
        self.assertEqual({a['code'] for a in rest} - P.DEFAULT_CODES, set())
        self.assertTrue(all(a['message'].startswith(P.DEFAULT_NOTE) for a in rest))
        self.assertTrue(all(a['severity'] == 'advisory' for a in result['advisories']))
        self.assertFalse([i for i in result['issues'] if i['code'].startswith('VILLA_')])

    def test_the_metric_is_unknown_before_openings(self):
        model = copy.deepcopy(fixture('villa_livable')['model'])
        for floor in model['floors'].values():
            for r in floor['rooms']:
                r['doors'] = []
        self.assertIsNone(VP.ensuite_bedroom_count(model))



def with_flat(kitchen=False):
    """The livable villa whose first floor is a rental flat (B10): the owner keeps the
    ground floor (unit «villa»), the shared stair has no unit, and the brief asks for one
    flat («عدد الشقق: 1», as step 01 sends it)."""
    case = fixture('villa_livable')
    model = copy.deepcopy(case['model'])
    for r in model['floors']['upper']['rooms']:
        r['unit_id'] = 'apartment_1'
        if kitchen and r['id'] == 'linen_store':
            r['role'], r['name'] = 'kitchen', 'مطبخ الشقة'
    for t in ('ground', 'upper'):
        for r in model['floors'][t]['rooms']:
            if r['role'] == 'stairs':
                r.pop('unit_id', None)
    brief = case['brief'].split('\nبرنامج الفيلا')[0]
    rows = [r for r in case['requirements'] if (r.get('source_span') or {}).get('end', 0) <= len(brief)]
    evidence = 'الدور الأول شقة للإيجار، عدد الشقق: 1'
    start = len(brief) + 1
    brief += '\n' + evidence
    rows.append({'id': 'units', 'metric': 'unit_count', 'expected': 1, 'confirmed': True, 'source': 'requested',
                 'source_id': 'brief:text', 'evidence': evidence, 'source_span': {'start': start, 'end': len(brief)}})
    return model, brief, rows


def small(flats, owner=True):
    """A ground floor (the owner's, unit «owner») and a first floor of ``flats``:
    {unit id: roles}. Geometry is only what the unit reading needs."""
    def r(i, role, x, z, unit=None):
        out = {'id': i, 'role': role, 'name': i, 'rect': [x, z, 3, 3]}
        if unit:
            out['unit_id'] = unit
        return out
    ground = [r('st', 'stairs', 9, 0)]
    if owner:
        ground += [r('maj', 'majlis', 0, 0, 'owner'), r('kit', 'kitchen', 3, 0, 'owner'),
                   r('bed', 'bedroom', 0, 3, 'owner'), r('wc', 'bathroom', 3, 3, 'owner')]
    upper = [r('st', 'stairs', 9, 0)]
    for n, (unit, roles) in enumerate(flats.items()):
        upper += [r(unit + '_' + role, role, 3 * k, 6 * n + 3, unit) for k, role in enumerate(roles)]
    return {'floors': {'G': {'rooms': ground}, 'F1': {'rooms': upper}},
            'levels': [{'index': 0, 'template': 'G'}, {'index': 1, 'template': 'F1'}]}


class VillaWithUnits(unittest.TestCase):
    """B10 (plans study G-10): «فيلا … والدور الأول شقة للإيجار» is one villa with a flat,
    not an apartment building and not one dwelling. The owner's dwelling gets the villa
    checks, each flat needs a kitchen and a bathroom (MoMAH §4-1-5 (1)), and «عدد الشقق»
    counts the flats, never the owner's own dwelling."""
    BRIEF = 'فيلا دورين والدور الأول شقتين للإيجار'
    FULL = ('living', 'bedroom', 'kitchen', 'bathroom')

    def test_a_flat_without_a_kitchen_blocks_and_one_flat_is_one(self):
        model, brief, rows = with_flat()
        self.assertEqual(VP.owner_unit(model, brief, rows), 'villa')
        result = review(model, brief, rows)
        self.assertEqual(result['scopes']['dwelling_program'], 'FAIL')
        self.assertEqual(result['scopes']['program'], 'PASS', 'the owner\'s dwelling is not a flat')
        flat = [i for i in result['issues'] if i['code'] == 'VILLA_UNIT_INCOMPLETE']
        self.assertEqual(len(flat), 1)
        self.assertIn('الشقة 1 (الدور الأول) بلا مطبخ', flat[0]['message'])
        self.assertIn('البند 4-1-5 (1)', flat[0]['message'])
        self.assertFalse([i for i in result['issues'] if i['code'].startswith('VILLA_') and i is not flat[0]])

    def test_a_flat_with_its_kitchen_passes_the_dwelling_program(self):
        model, brief, rows = with_flat(kitchen=True)
        result = review(model, brief, rows)
        self.assertEqual(result['scopes']['dwelling_program'], 'PASS')
        self.assertEqual(result['scopes']['program'], 'PASS')
        self.assertFalse([i for i in result['issues'] + result['advisories'] if i['code'].startswith('VILLA_UNIT')])
        # a zoning note about the flat names it in Arabic, not by its id
        notes = ' '.join(a['message'] for a in result['advisories'])
        self.assertNotIn('apartment_1', notes)

    def test_the_owner_is_found_by_id_by_loose_bedrooms_or_as_the_extra_unit(self):
        model = small({'apartment_1': self.FULL, 'apartment_2': self.FULL})
        self.assertEqual(VP.owner_unit(model, self.BRIEF), 'owner')
        self.assertEqual(VP.flats_drawn(model, 'owner'), 2)
        for r in model['floors']['G']['rooms']:
            r.pop('unit_id', None)
        self.assertEqual(VP.owner_unit(model, self.BRIEF), '', 'the rooms drawn without a unit')
        three = small({'a': self.FULL, 'b': self.FULL, 'c': self.FULL + ('majlis',)}, owner=False)
        self.assertEqual(VP.owner_unit(three, self.BRIEF), 'c', 'one unit more than the two flats asked: the largest')
        self.assertIsNone(VP.owner_unit(three, 'فيلا مقسومة ٣ شقق'), 'a villa divided into flats has no owner\'s unit')

    def test_missing_elements_fewer_flats_and_no_owner_are_said(self):
        model = small({'apartment_1': self.FULL, 'apartment_2': ('living', 'bedroom', 'bathroom')})
        hard, soft = VP.units_check(model, self.BRIEF, [], 'owner')
        self.assertEqual(codes(hard), ['VILLA_UNIT_INCOMPLETE'])
        self.assertIn('الشقة 2 (الدور الأول) بلا مطبخ', hard[0]['message'])
        self.assertEqual(soft, [])
        model = small({'apartment_1': ('kitchen', 'bathroom')}, owner=False)
        hard, soft = VP.units_check(model, self.BRIEF, [], VP.owner_unit(model, self.BRIEF))
        self.assertEqual(hard, [])
        self.assertEqual(codes(soft), ['VILLA_OWNER_UNIT_MISSING', 'VILLA_UNITS_FEWER', 'VILLA_UNIT_ELEMENTS'])
        fewer = next(i for i in soft if i['code'] == 'VILLA_UNITS_FEWER')['message']
        self.assertIn('في طلبك مسكن المالك وشقتان', fewer)
        self.assertIn('يرسم شقة واحدة فقط. أضف شقة واحدة، لها مطبخ ودورة مياه.', fewer)
        hard, soft = VP.units_check(small({}, owner=True), self.BRIEF, [], 'owner')
        fewer = next(i for i in soft if i['code'] == 'VILLA_UNITS_FEWER')['message']
        self.assertIn('لا يرسم أي شقة. أضف شقتين، لكل منهما مطبخ ودورة مياه.', fewer)

    def test_the_villa_checks_read_only_the_owners_rooms(self):
        # a flat upstairs with its own bedroom and no bathroom on that floor is the flat's
        # matter (VILLA_UNIT_INCOMPLETE), not a villa bedroom floor without a bathroom
        model = small({'apartment_1': ('living', 'bedroom', 'kitchen')})
        hard, soft = VP.check(model, self.BRIEF, [], unit='owner')
        self.assertFalse([i for i in hard + soft if i['code'] == 'VILLA_FLOOR_WITHOUT_BATHROOM'])
        hard, _ = VP.check(model, self.BRIEF, [])
        self.assertFalse(hard)

    def test_the_program_card_counts_flats_without_the_owners_dwelling(self):
        import acs_brief_reader as B
        import acs_floor_program as F
        raw = json.loads((Path(__file__).resolve().parent / 'fixtures' / 'floor_program'
                          / 'corner_duplex_live5.program').read_text(encoding='utf-8'))['program']
        raw = {k: v for k, v in raw.items() if k not in ('checks', 'cannot_do')}
        for level in raw['levels'][:2]:
            level['units'][0]['name'] = 'مسكن المالك'
        raw['levels'][1]['units'][0]['continues_below'] = True
        prog = B.validate_program(raw)
        self.assertEqual(len(F.dwellings(prog)), 2)
        self.assertEqual(F.flat_homes(prog), [[(2, 0)]])
        row = lambda n: [{'id': 'u', 'metric': 'unit_count', 'expected': n, 'confirmed': True}]
        self.assertEqual(F.contradictions(prog, row(1)), [])
        self.assertEqual(F.contradictions(prog, row(2)), ['إجمالي الشقق في المتطلبات 2 والبرنامج المؤكد 1.'])

    def test_the_apartment_parking_count_is_not_a_villas(self):
        # Five flats over the owner's home on 18 x 28 m: the seven stalls (two for the
        # villa, one for each further unit) do not fit the front setback, so the defaults
        # set parking aside; the note counts the villa's stalls, not 1.5 per flat.
        model = copy.deepcopy(fixture('villa_livable')['model'])
        brief = 'فيلا من دورين على أرض ١٨×٢٨ متر، مسكن المالك في الأرضي و5 شقق للإيجار.'
        _, advisory = P.default_check(model, brief, [])
        notes = [a['message'] for a in advisory if a['code'] == 'PLOT_PARKING_SHORTFALL']
        self.assertEqual(len(notes), 1, advisory)
        self.assertIn('تحتاج الفيلا 7 مواقف', notes[0])
        self.assertIn('مسكن المالك و5 شقق', notes[0])
        self.assertIn('البند 1-4 (11)', notes[0])  # FB-09 D1-61: as the Ministry text prints it
        self.assertNotIn('موقف ونصف', notes[0])
        self.assertNotIn('العمارة', notes[0])
        # The same land as an apartment building keeps the 1.5-per-flat count.
        flats = 'عمارة سكنية من دورين على أرض ١٨×٢٨ متر، فيها 6 شقق.'
        rows = [{'id': 'units', 'metric': 'unit_count', 'expected': 6, 'confirmed': True, 'source': 'requested',
                 'source_id': 'brief:text', 'evidence': 'فيها 6 شقق',
                 'source_span': {'start': flats.index('فيها'), 'end': flats.index('فيها') + len('فيها 6 شقق')}}]
        _, advisory = P.default_check(model, flats, rows)
        notes = [a['message'] for a in advisory if a['code'] == 'PLOT_PARKING_SHORTFALL']
        self.assertTrue(notes and 'العمارة' in notes[0], advisory)

if __name__ == '__main__':
    unittest.main()
