"""The review catches what an edit breaks, and edits that change nothing say so.

Live QA 2026-11-29, replayed offline (no provider, no network, temporary stores):

E-5  a chat edit deepened the warehouse loading area from 9.4 m to 12 m, cut the
     cold store back 2.6 m across its whole 27 m width, left 11 x 2.6 m inside
     the building that no room covered and narrowed the cold store's forklift
     door from 3.0 m to 1.4 m; topology stayed PASS and approval was open.
E-9  the room-size editor saved a shrunk clinic room with its window past the
     wall, and accepted sizes that left empty gaps.
R-1  on the site's own apartment example, approval was blocked twice by «مدخل
     الشقة ليس على بسطة الدرج» although both flats open on the stair landing,
     and two paid chat edits reported success while the plan stayed the same.
R-20 one 400 POST /plan/commands at the end of every job: the page asked for a
     revision comparison the server refuses when a revision has no typology.
"""
from __future__ import annotations

import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_plan_integrity as I
import acs_plot_rules as P
import acs_plot_layout as L
import acs_workspace_http as H
import acs_workspace_service as S
from acs_plan_bridge import (CHAT_UNCHANGED_CODE, ChatEditUnchanged, admit_bound_chat_edit_candidate,
                             existing_geometry_verifier)
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_persisted_commands import execute_persisted_plan_command
from acs_plan_review import PlanError
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter

PROJECT = '11111111-1111-4111-8111-111111111111'
ACTOR = '22222222-2222-4222-8222-222222222222'
JOB = '33333333-3333-4333-8333-333333333333'
JOB2 = '44444444-4444-4444-8444-444444444444'


def door(did, edge, offset, width, height=2.2):
    return {'id': did, 'edge': edge, 'offset': offset, 'width': width, 'height': height, 'material': 'steel'}


def room(rid, name, role, rect, doors=(), windows=(), walls='none'):
    return {'id': rid, 'name': name, 'role': role, 'rect': list(rect), 'walls': walls,
            'doors': list(doors), 'windows': list(windows),
            'points': [{'id': rid + '-light', 'type': 'light', 'x': rect[2] / 2, 'z': rect[3] / 2}]}


def cold_store_warehouse():
    """31 x 30 m single-storey warehouse: loading 16 x 9.4 m and the dispatch office
    at the front, the 27 m wide cold store behind them with its anteroom to the
    east (3.0 m forklift door between them), storage at the back."""
    return {'meta': {'type': 'warehouse', 'assumptions': ['مستودع تبريد تجريبي.']},
            'site': {'w': 31, 'd': 30}, 'floor_height': 10, 'wall_h': 9, 'wall_t': 0.3,
            'levels': [{'index': 0, 'template': 'ground'}],
            'floors': {'ground': {'rooms': [
                room('loading', 'منطقة الاستلام والشحن', 'receiving', [0, 0, 16, 9.4]),
                room('dispatch', 'مكتب الإرسال', 'office', [16, 0, 15, 9.4], walls=['N', 'S', 'E', 'W'],
                     doors=[door('dispatch-door', 'W', 4.7, 1.0)]),
                room('cold', 'المخزن المبرد', 'cold_storage', [0, 9.4, 27, 12], walls=['N', 'S', 'E', 'W'],
                     doors=[door('cold-ante', 'E', 2.0, 3.0, 3.0), door('cold-front', 'N', 8.0, 3.0, 3.0)]),
                room('ante', 'غرفة التمهيد', 'anteroom', [27, 9.4, 4, 12], walls=['N', 'S', 'E', 'W'],
                     doors=[door('ante-cold', 'W', 2.0, 3.0, 3.0), door('ante-store', 'S', 2.0, 3.0, 3.0)]),
                room('store', 'التخزين', 'storage', [0, 21.4, 31, 8.6]),
            ]}}}


def chat_edited(base):
    """What the live chat edit did: loading 9.4 -> 12 m deep; the cold store cut
    2.6 m across its whole width; its anteroom door 3.0 -> 1.4 m."""
    out = copy.deepcopy(base)
    rooms = {r['id']: r for r in out['floors']['ground']['rooms']}
    rooms['loading']['rect'] = [0, 0, 16, 12]
    rooms['cold']['rect'] = [0, 12, 27, 9.4]
    rooms['cold']['doors'][0].update(offset=1.0, width=1.4)
    rooms['cold']['doors'][1].update(offset=8.0)
    rooms['ante']['doors'][0].update(offset=3.6, width=1.4)
    out['meta']['assumptions'].append('عُمّقت منطقة الاستلام إلى 12 م، وقُلّص عرض باب المخزن المبرد إلى 1.4 م.')
    return out


def codes(findings):
    return [f['code'] for f in findings]


class E5WarehouseChatEdit(unittest.TestCase):
    def review_of(self, base, candidate):
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        first = ws.propose(base, brief='مستودع تبريد', requirements=[], expected_head=None, note='أساس')
        notes = [{'text': 'عمّق منطقة الاستلام والشحن من 9.4 م إلى 12 م'}]
        edited = admit_bound_chat_edit_candidate(ws, notes, expected_head=first.id, candidate=candidate)
        return ws.review(first.id), ws.review(edited.id)

    def test_the_live_edit_blocks_approval_with_the_gap_and_the_narrowed_door(self):
        before, after = self.review_of(cold_store_warehouse(), chat_edited(cold_store_warehouse()))
        self.assertNotIn(I.GAP_CODE, codes(before['issues']))
        self.assertNotIn(I.DOOR_CODE, codes(before['issues']))
        self.assertEqual(before['scopes']['topology'], 'PASS', before['issues'])
        self.assertFalse(after['can_approve'])
        self.assertEqual(after['scopes']['topology'], 'FAIL')
        gap = next(f for f in after['issues'] if f['code'] == I.GAP_CODE)
        self.assertEqual(gap['severity'], 'error')
        self.assertEqual(gap['room_ref'], ['ground', 'cold'])
        self.assertAlmostEqual(gap['area_m2'], 28.6, places=1)
        for text in ('28.6 م²', '11 × 2.6 م', '«المخزن المبرد»', 'الدور الأرضي', 'x من 16 إلى 27'):
            self.assertIn(text, gap['message'])
        narrowed = [f for f in after['issues'] if f['code'] == I.DOOR_CODE]
        self.assertEqual(len(narrowed), 1, 'one door between two rooms is one finding')
        for text in ('من 3 م إلى 1.4 م', '2.7 م', '«المخزن المبرد»', '«غرفة التمهيد»'):
            self.assertIn(text, narrowed[0]['message'])
        self.assertEqual(narrowed[0]['min_width_m'], 2.7)

    def test_the_intended_edit_passes(self):
        """Deepening the loading area and cutting the cold store only behind it."""
        base = cold_store_warehouse()
        good = copy.deepcopy(base)
        rooms = {r['id']: r for r in good['floors']['ground']['rooms']}
        rooms['loading']['rect'] = [0, 0, 16, 12]
        rooms['dispatch']['rect'] = [16, 0, 15, 9.4]
        rooms['cold']['rect'] = [16, 9.4, 11, 12]          # keeps its anteroom wall and its 3.0 m door
        rooms['cold']['doors'] = [door('cold-ante', 'E', 2.0, 3.0, 3.0)]
        good['floors']['ground']['rooms'].append(room('cold2', 'المخزن المبرد ٢', 'cold_storage', [0, 12, 16, 9.4],
                                                      walls=['N', 'S', 'E', 'W'],
                                                      doors=[door('cold2-front', 'N', 8.0, 3.0, 3.0)]))
        _, after = self.review_of(base, good)
        self.assertFalse({I.GAP_CODE, I.DOOR_CODE, I.VOID_CODE} & set(codes(after['issues'])), after['issues'])

    def test_a_new_option_is_not_measured_against_the_previous_one(self):
        base = cold_store_warehouse()
        other = copy.deepcopy(base)
        for r in other['floors']['ground']['rooms']:
            r['rect'][1] += 0.3 if r['rect'][1] + r['rect'][3] + 0.3 <= 30 else 0
        self.assertFalse(I._lineage(I._rooms(base, 'ground'), I._rooms(other, 'ground')))
        self.assertEqual(I.edit_findings(base, other), [])

    def test_a_widened_or_personnel_door_is_not_a_vehicle_finding(self):
        base = cold_store_warehouse()
        edited = copy.deepcopy(base)
        rooms = {r['id']: r for r in edited['floors']['ground']['rooms']}
        rooms['dispatch']['doors'][0]['width'] = 0.9          # office door 1.0 -> 0.9: a pedestrian door
        rooms['ante']['doors'][1]['width'] = 3.2              # widened
        self.assertEqual(I.edit_findings(base, edited), [])


def clinic():
    """Two clinic rows along a corridor: examination rooms between neighbours."""
    win = {'id': 'w-exam', 'edge': 'N', 'offset': 3.2, 'width': 1.2, 'height': 1.2, 'sill': 0.9}
    corner_win = {'id': 'w-corner', 'edge': 'N', 'offset': 3.2, 'width': 1.2, 'height': 1.2, 'sill': 0.9}
    full = ['N', 'S', 'E', 'W']
    return {'meta': {'type': 'clinic', 'name': 'عيادة تجريبية'}, 'site': {'w': 20, 'd': 12},
            'floor_height': 3.6, 'wall_h': 3.2, 'wall_t': 0.2, 'levels': [{'index': 0, 'template': 'ground'}],
            'floors': {'ground': {'rooms': [
                room('wait', 'الانتظار', 'waiting', [0, 0, 6, 4], walls=full,
                     doors=[door('d-wait', 'S', 3.0, 1.2)]),
                room('exam', 'غرفة الكشف', 'exam', [6, 0, 4, 4], walls=full,
                     doors=[door('d-exam', 'S', 1.0, 0.9)], windows=[win]),
                room('corner', 'غرفة الكشف ٢', 'exam', [10, 0, 4, 4], walls=full,
                     doors=[door('d-corner', 'S', 1.0, 0.9)], windows=[corner_win]),
                room('hall', 'الممر', 'corridor', [0, 4, 14, 1.6], walls=full,
                     doors=[door('d-hall-wait', 'N', 3.0, 1.2), door('d-hall-exam', 'N', 7.0, 0.9),
                            door('d-hall-corner', 'N', 11.0, 0.9), door('d-hall-out', 'W', 0.8, 1.2)]),
                room('back', 'المكاتب', 'office', [0, 5.6, 14, 4], walls=full,
                     doors=[door('d-back', 'N', 7.0, 0.9)]),
            ]}}}


class E9RoomSizeEditor(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db = SQLitePlanStore(Path(self.temp.name) / 'plans.sqlite3')
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)
        from test_connected_workspace import Runner, command
        self.head = S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=Runner(clinic()))

    def tearDown(self):
        self.temp.cleanup()

    def edit(self, rid, rect):
        return S.edit_geometry(self.store, PROJECT, ACTOR, {'action': 'edit_geometry', 'expected_head': self.head,
                                                            'room_ref': ['ground', rid], 'rect': rect})

    def assert_refused(self, rid, rect, *texts):
        history = S.workspace(self.store, PROJECT, ACTOR).history()
        with self.assertRaises(PlanError) as refused:
            self.edit(rid, rect)
        self.assertEqual(refused.exception.code, I.REFUSED_CODE)
        message = str(refused.exception)
        for text in ('لم يُحفظ التعديل ونسختك كما هي', 'مقاسات تعمل') + texts:
            self.assertIn(text, message)
        self.assertEqual(S.workspace(self.store, PROJECT, ACTOR).history(), history, 'nothing is saved')
        return message

    def test_shrinking_between_neighbours_is_refused_with_the_sizes_that_work(self):
        message = self.assert_refused('exam', [6, 0, 3, 4], 'يترك فراغًا داخل المبنى مساحته 4 م²', '«غرفة الكشف ٢»',
                                      '4 × 4 م (المقاس السابق)')
        self.assertIn('وإن أردت هذا المقاس فكبّر', message)

    def test_a_door_left_outside_its_wall_is_refused_with_the_sizes_that_work(self):
        self.assert_refused('hall', [0, 4, 10, 1.6], 'يُخرج الباب عن جداره الشمالي', '11.45 م')

    def test_an_overlap_is_refused(self):
        self.assert_refused('corner', [10, 0, 4, 4.5], 'يتداخل مع «الممر»', '4 × 4 م (المقاس السابق)')

    def test_a_window_slides_back_inside_a_shorter_facade_wall_and_is_stated(self):
        result = self.edit('corner', [10, 0, 3, 4])           # a facade recess at the corner
        ws = S.workspace(self.store, PROJECT, ACTOR)
        saved = next(r for r in ws.get(result['head']).model['floors']['ground']['rooms'] if r['id'] == 'corner')
        window = saved['windows'][0]
        self.assertEqual(saved['rect'], [10, 0, 3, 4])
        self.assertLessEqual(window['offset'] + window['width'] / 2, 3 + 1e-9)
        self.assertIn('نُقلت نافذة الجدار الشمالي', result['edit_notes'][0])
        note = next(r['note'] for r in result['history'] if r['revision_id'] == result['head'])
        self.assertIn('نُقلت نافذة الجدار الشمالي', note, 'the version note states the move')
        messages = ' '.join(i.get('message') or '' for i in ws.review(result['head'])['issues'])
        self.assertNotIn('خارج حدود الجدار', messages)
        self.assertNotIn(I.GAP_CODE, messages)

    def test_a_new_blocking_note_is_said_with_the_saved_version(self):
        with patch.object(S, 'added_findings', return_value=['[ground/exam] ملاحظة جديدة']):
            result = self.edit('back', [0, 5.6, 14, 4.2])
        self.assertEqual(result['edit_warnings'], ['[ground/exam] ملاحظة جديدة'])


class InteriorVoid(unittest.TestCase):
    def test_a_hole_enclosed_by_rooms_blocks_and_a_declared_courtyard_does_not(self):
        full = ['N', 'S', 'E', 'W']
        rooms = [room('n', 'شمال', 'living', [0, 0, 9, 3], walls=full), room('s', 'جنوب', 'bedroom', [0, 6, 9, 3], walls=full),
                 room('w', 'غرب', 'kitchen', [0, 3, 3, 3], walls=full), room('e', 'شرق', 'majlis', [6, 3, 3, 3], walls=full)]
        model = {'meta': {'type': 'villa'}, 'site': {'w': 9, 'd': 9}, 'levels': [{'index': 0, 'template': 'g'}],
                 'floors': {'g': {'rooms': rooms}}}
        found = I.interior_voids(model)
        self.assertEqual(codes(found), [I.VOID_CODE])
        self.assertIn('9 م²', found[0]['message'])
        self.assertIn('3 × 3 م', found[0]['message'])
        declared = copy.deepcopy(model)
        declared['meta']['acs_apartment'] = {'courtyard': {'schema': 'acs.courtyard/1', 'open_to_sky': True,
                                                           'rect_m': [3, 3, 3, 3], 'footprint_void_m': [3, 3, 3, 3]}}
        self.assertEqual(I.interior_voids(declared), [])
        warehouse = copy.deepcopy(model)
        warehouse['meta']['type'] = 'warehouse'
        self.assertEqual(I.interior_voids(warehouse), [], 'open warehouse floor is circulation')

    def test_small_slack_and_wall_thick_strips_are_tolerated(self):
        full = ['N', 'S', 'E', 'W']
        rooms = [room('n', 'شمال', 'living', [0, 0, 9, 3], walls=full), room('s', 'جنوب', 'bedroom', [0, 3.8, 9, 3], walls=full),
                 room('w', 'غرب', 'kitchen', [0, 3, 4.4, 0.8], walls=full), room('e', 'شرق', 'majlis', [4.6, 3, 4.4, 0.8], walls=full)]
        model = {'meta': {}, 'site': {'w': 9, 'd': 7}, 'levels': [{'index': 0, 'template': 'g'}], 'floors': {'g': {'rooms': rooms}}}
        self.assertEqual(I.interior_voids(model), [], '0.2 x 0.8 m is a wall, not a room-sized gap')

    def test_the_real_model_corpus_stays_quiet(self):
        from test_validate_against_real_models import _walk
        import os
        flagged = []
        for dirpath, _dirs, files in os.walk(ROOT / 'tests'):
            for fn in sorted(files):
                if not fn.endswith('.json'):
                    continue
                try:
                    data = json.loads((Path(dirpath) / fn).read_text(encoding='utf-8'))
                except Exception:
                    continue
                for path, model in _walk(data):
                    try:
                        found = I.interior_voids(model)
                    except Exception as exc:   # noqa: BLE001 - the review must never raise
                        self.fail('%s %s: %r' % (fn, path, exc))
                    if found:
                        flagged.append(fn + '::' + path)
        # tests/phase2/fixtures/arch_scen.json «court»: four rooms around an
        # undeclared 3 x 3 m court, a scenario built to have exactly that hole.
        self.assertEqual(flagged, ['arch_scen.json::models.court'])


class R1LandingEntries(unittest.TestCase):
    def rules(self, setback):
        from test_plot_rules import REVIEW_BRIEF, REVIEW_REQUIREMENTS
        plot = {'streets': ['N'], 'parking': {'placement': 'none'}, 'landing_entries': True,
                'setbacks_m': {'E': setback, 'W': setback}, 'max_coverage': 0.8}
        return REVIEW_BRIEF, REVIEW_REQUIREMENTS, P.resolve(plot, REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')

    def test_the_generators_landing_on_a_wide_frontage_is_a_landing(self):
        for setback in (0.5, 1.0, 2.0):
            with self.subTest(setback=setback):
                brief, rows, rules = self.rules(setback)
                building = L.propose(brief, rows, rules)
                self.assertIsNotNone(building, 'the fallback layout passes its own plot check')
                landing = next(r for r in building['floors']['residential_2']['rooms'] if r['role'] == 'lobby')
                blocking, _ = P.check(building, rules)
                self.assertNotIn('PLOT_ENTRY_NOT_ON_LANDING', codes(blocking))
                self.assertEqual(P.opening_findings(building, rules), [])
                if setback < 2:
                    self.assertGreater(max(landing['rect'][2:]), P.LANDING_MAX_M, 'a landing longer than 6 m')

    def test_a_stair_door_on_the_stair_side_or_an_open_side_opens_onto_the_landing(self):
        brief, rows, rules = self.rules(1.0)
        building = L.propose(brief, rows, rules)
        rooms = building['floors']['residential_2']['rooms']
        landing = next(r for r in rooms if r['role'] == 'lobby')
        stairs = next(r for r in rooms if r['role'] == 'stairs')
        side = next(d['edge'] for d in stairs['doors'])
        landing['doors'] = [d for d in landing['doors'] if d['edge'] != {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}[side]]
        self.assertNotIn('PLOT_ENTRY_NOT_ON_LANDING', codes(P.check(building, rules)[0]), 'door on the stair only')
        stairs['doors'] = []
        self.assertIn('PLOT_ENTRY_NOT_ON_LANDING', codes(P.check(building, rules)[0]), 'no way from the stair')
        stairs['walls'] = [s for s in ('N', 'S', 'E', 'W') if s != side]
        self.assertNotIn('PLOT_ENTRY_NOT_ON_LANDING', codes(P.check(building, rules)[0]), 'an open stair side')

    def test_a_long_common_corridor_still_blocks(self):
        from test_plot_rules import REVIEW_BRIEF, REVIEW_MODEL, REVIEW_REQUIREMENTS
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'front_setback', 'count': 6}},
                          REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
        blocking, _ = P.check(REVIEW_MODEL, rules)
        self.assertIn('PLOT_ENTRY_NOT_ON_LANDING', codes(blocking))


def apartment():
    from test_plot_rules import REVIEW_BRIEF, REVIEW_REQUIREMENTS
    rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'none'}, 'landing_entries': True},
                      REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
    return L.propose(REVIEW_BRIEF, REVIEW_REQUIREMENTS, rules)


class R1UnchangedChatEdit(unittest.TestCase):
    def workspace(self):
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        first = ws.propose(apartment(), brief='عمارة', requirements=[], expected_head=None, note='أساس')
        return ws, first

    def test_a_reply_that_is_the_same_plan_saves_nothing_and_gives_the_reason(self):
        ws, first = self.workspace()
        same = copy.deepcopy(first.model)
        same['meta']['assumptions'] = same['meta']['assumptions'] + ['مدخل الشقة على بسطة الدرج بالفعل؛ لم يلزم تعديل.']
        same['meta']['acs_issues'] = 0
        same['_opening_identity'] = {'schema': 'acs.opening-identity/1', 'next': 0}
        for floor in same['floors'].values():
            for r in floor['rooms']:
                for o in r['doors']:
                    o.pop('id', None)
        with self.assertRaises(ChatEditUnchanged) as caught:
            admit_bound_chat_edit_candidate(ws, [{'text': 'اجعل مدخل الشقة على بسطة الدرج'}],
                                            expected_head=first.id, candidate=same)
        self.assertEqual(caught.exception.code, CHAT_UNCHANGED_CODE)
        self.assertIn('لم يتغيّر المخطط', str(caught.exception))
        self.assertIn('مدخل الشقة على بسطة الدرج بالفعل', str(caught.exception))
        self.assertEqual(caught.exception.checkpoint()['reason'], 'مدخل الشقة على بسطة الدرج بالفعل؛ لم يلزم تعديل.')
        self.assertEqual(len(ws.history()), 1, 'no new version')
        self.assertEqual(ws.head, first.id)

    def test_a_plan_id_in_the_reply_is_named_or_left_out(self):
        """Live QA 2026-11-30: the owner read «… من بسطة الدرج المشترك residential_2_landing
        كما هو مطلوب»: a room's raw id. It becomes the room's name, or is left out when
        the reply already names it; a receipt saved before is cleaned when read."""
        ws, first = self.workspace()
        same = copy.deepcopy(first.model)
        same['meta']['assumptions'] = same['meta']['assumptions'] + [
            'لم يُغيَّر شيء: مداخل الشقق أصلاً من بسطة الدرج المشترك residential_2_landing كما هو مطلوب.',
            'نافذة residential_2_apartment_1_kitchen_1 كافية.']
        with self.assertRaises(ChatEditUnchanged) as caught:
            admit_bound_chat_edit_candidate(ws, [{'text': 'اجعل مداخل الشقق من بسطة الدرج'}],
                                            expected_head=first.id, candidate=same)
        reason = caught.exception.checkpoint()['reason']
        self.assertEqual(reason, 'لم يُغيَّر شيء: مداخل الشقق أصلاً من بسطة الدرج المشترك كما هو مطلوب.؛ '
                                 'نافذة «مطبخ 1 — الشقة 1» كافية.')
        self.assertNotIn('residential_2', str(caught.exception))
        row = {'id': JOB, 'state': 'FAILED', 'error_code': CHAT_UNCHANGED_CODE, 'provider_calls': 1,
               'checkpoint': {'kind': 'chat_unchanged',
                              'reason': 'مداخل الشقق أصلاً من بسطة الدرج المشترك residential_2_landing كما هو مطلوب.'}}
        message = H._job_view(row)['job']['error_message']
        self.assertIn('«مداخل الشقق أصلاً من بسطة الدرج المشترك كما هو مطلوب.»', message)
        self.assertNotIn('residential_2_landing', message)

    def test_an_element_or_key_of_the_plan_is_named_by_its_kind(self):
        """Live QA 2026-11-30 (A4-2): the warehouse's assumptions read «وأُزيحت نقاط الإضاءة
        وفراغ وفراغ»، «…/x3 وفراغ/فراغ» and «لاتصال anteroom-فراغ», and kept «z=30.0»: every
        id that was not a room was the room placeholder or was dropped. An element reads as
        its kind of its room, a designer key as what it is, two rooms as the two rooms, and a
        coordinate in words or not at all."""
        from acs_plan_bridge import owner_words
        model = {'floors': {'level_0': {'rooms': [
            {'id': 'l0_cold_store', 'name': 'التخزين المبرّد', 'doors': [{'id': 'd_ante'}, {'id': 'x3'}],
             'lanes': [{'id': 'cross_aisle'}], 'points': [{'id': 'lt_1'}]},
            {'id': 'l0_anteroom', 'name': 'الغرفة العازلة'}]}}}
        lines = [
            'l0_cold_store: نقص عمقه من الشمال بمقدار 2.6 م (يبدأ الآن من z=30.0)، وأُزيحت نقاط الإضاءة '
            'وlabel_at وcross_aisle للحفاظ على مواقعها الوظيفية فوق الرفوف الثابتة.',
            'l0_cold_store/d_ante: قُلّص عرضه إلى 1.4 م ونُقل ليبقى متراكبًا مع l0_anteroom؛ يُنصح بمراجعة '
            'هندسية إضافية لاتصال anteroom-cold_store.',
            'l0_cold_store/x3 وsite_works/st_x3: أُزيح السلم الخارجي المرتبط +2.6 م جنوبًا.',
            'أُضيفت نقطة lt_1 عند x=12.5 على ارتفاع y=3.2']
        self.assertEqual([owner_words(line, model) for line in lines], [
            '«التخزين المبرّد»: نقص عمقه من الشمال بمقدار 2.6 م، وأُزيحت نقاط الإضاءة وموضع اسم الفراغ '
            'والممر العرضي للحفاظ على مواقعها الوظيفية فوق الرفوف الثابتة.',
            'باب «التخزين المبرّد»: قُلّص عرضه إلى 1.4 م ونُقل ليبقى متراكبًا مع «الغرفة العازلة»؛ يُنصح بمراجعة '
            'هندسية إضافية لاتصال «الغرفة العازلة» و«التخزين المبرّد».',
            'باب «التخزين المبرّد» ودرج أعمال الموقع: أُزيح السلم الخارجي المرتبط +2.6 م جنوبًا.',
            'أُضيفت نقطة عند 12.5 م من الطرف الغربي للمخطط على ارتفاع 3.2 م فوق الأرضية'])
        self.assertEqual(owner_words('x-ray and km/h stay', model), 'x-ray and km/h stay', 'plain words are kept')

    def test_a_real_change_is_still_admitted(self):
        ws, first = self.workspace()
        changed = copy.deepcopy(first.model)
        changed['floors']['residential_2']['rooms'][0]['wall_color'] = '#d8c8a8'
        revision = admit_bound_chat_edit_candidate(ws, [{'text': 'لوّن الجدار'}], expected_head=first.id,
                                                   candidate=changed)
        self.assertNotEqual(revision.id, first.id)

    def test_the_job_receipt_tells_the_owner_and_counts_the_paid_requests(self):
        row = {'id': JOB, 'state': 'RUNNING'}

        class Store:
            def _request(self, method, path, payload=None, **kwargs):
                row.update(payload)
        unchanged = ChatEditUnchanged('المدخل على البسطة بالفعل.')

        def chat(*args, on_progress=None):
            on_progress({'phase': 'REVIEW', 'provider_calls': 2})
            raise unchanged
        middleware = H.WorkspaceMiddleware(None)
        with patch.object(H.SERVICE, 'chat_and_save', side_effect=chat):
            asyncio.run(middleware._finish(Store(), PROJECT, ACTOR, {'action': 'chat_edit', 'job_id': JOB}))
        job = H._job_view(json.loads(json.dumps(row)))['job']
        self.assertEqual(job['state'], 'FAILED')
        self.assertIsNone(job['revision_id'])
        self.assertEqual(job['error_code'], CHAT_UNCHANGED_CODE)
        self.assertFalse(job['can_resume'])
        for text in ('لم يتغيّر المخطط', '«المدخل على البسطة بالفعل.»', 'طلبان من رصيد الذكاء الاصطناعي'):
            self.assertIn(text, job['error_message'])
        self.assertLessEqual(len(job['error_message']), 500, 'the page shows messages up to 500 characters')

    def test_the_persisted_chat_path_writes_no_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            from test_connected_workspace import Runner, command
            head = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(apartment()))
            before = S.workspace(store, PROJECT, ACTOR)

            class Same:
                def run(self, target, kwargs, **controls):
                    return copy.deepcopy(kwargs['building'])
            with patch('acs_generation_job.default_runner', return_value=Same()):
                with self.assertRaises(PlanError) as caught:
                    S.chat_and_save(store, PROJECT, ACTOR, {'action': 'chat_edit', 'job_id': JOB2, 'expected_head': head,
                                                           'notes': [{'text': 'أصلح مدخل الشقة'}], 'confirmed': True,
                                                           'max_provider_calls': 3})
            self.assertEqual(caught.exception.code, CHAT_UNCHANGED_CODE)
            self.assertEqual(S.workspace(store, PROJECT, ACTOR).history(), before.history())


class R20TypologyForComparison(unittest.TestCase):
    def test_a_generated_apartment_records_its_typology_and_compares_after_a_chat_edit(self):
        from test_plot_rules import REVIEW_BRIEF, REVIEW_REQUIREMENTS
        building = apartment()
        self.assertNotIn('type', building['meta'], 'the generator itself records none')
        done = [t + ':' + str(i) for t, f in building['floors'].items() for i in range(0, len(f['rooms']), 24)]
        plot = {'streets': ['N'], 'parking': {'placement': 'none'}, 'landing_entries': True}
        with patch('acs_understand.call_llm', side_effect=AssertionError('no provider call')):
            out = S.generate_plan_candidate(REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C', 3, plot=plot,
                                            resume={'kind': 'details', 'building': building, 'done': done})
        self.assertEqual(out['building']['meta']['type'], 'apartment')
        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            from test_connected_workspace import Runner, command
            first = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(out['building']))
            edited = copy.deepcopy(S.workspace(store, PROJECT, ACTOR).get(first).model)
            edited['floors']['residential_2']['rooms'][0]['wall_color'] = '#d8c8a8'

            class Edit:
                def run(self, target, kwargs, **controls):
                    return copy.deepcopy(edited)
            with patch('acs_generation_job.default_runner', return_value=Edit()):
                second = S.chat_and_save(store, PROJECT, ACTOR, {'action': 'chat_edit', 'job_id': JOB2,
                                                                 'expected_head': first, 'notes': [{'text': 'لوّن'}],
                                                                 'confirmed': True, 'max_provider_calls': 3})
            compared = execute_persisted_plan_command(store, PROJECT, {'action': 'compare', 'reference_revision_id': first,
                                                                       'target_revision_id': second},
                                                      actor_id=ACTOR, verifier=S.existing_geometry_verifier)
            self.assertEqual(compared['comparison']['measured']['options'][0]['scorecard']['typology'], 'apartment')

    def test_the_page_asks_for_the_comparison_only_with_one_recorded_type(self):
        source = (ROOT / 'public/app/ui/connected-workspace.mjs').read_text(encoding='utf-8')
        handler = source[source.index('async function handleJob('):source.index("if(job.choice&&job.choice.kind==='generated_version')")]
        self.assertIn("referenceType!=='unknown'", handler)
        self.assertIn('packet?.scorecard?.typology===referenceType', handler)
        self.assertLess(handler.index('const referenceType='), handler.index('await refresh(job.revision_id)'),
                        'the reference type is read before the new version replaces it')


if __name__ == '__main__':
    unittest.main(verbosity=2)
