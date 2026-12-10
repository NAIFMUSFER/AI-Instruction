"""A chat edit that resizes rooms keeps them inside the building and its building line.

Phone QA 2026-12-08, replayed offline (no provider, no network; the reply is stubbed):

FV-2  villa: «كبّر المطبخ إلى ٤٫٥ × ٣٫٥» on the approved V3 saved V4 with the kitchen
      exactly 4.5 × 3.5 clear by pushing its outer wall 0.5 m past the east building
      line: its window 1 m from the neighbour against 1.5 m. The review told it only as
      «للعلم» with «تنبيه بقيم افتراضية (لم تُحدَّد اشتراطات الأرض لهذه النسخة)», though
      the version records 1.5 m setbacks (site.setbacks_m, listed in its assumptions).
FA-2  apartment: an edit asked to resize the kitchen and the hall; it skipped the kitchen
      without a word and pushed the hall outside the building.

Product rule: «If the requested clear size cannot fit within the building footprint,
show the proposed size and ask for approval before reducing it.»
"""
from __future__ import annotations

import asyncio
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import acs_plan_bridge as B
import acs_plot_rules as P
import acs_workspace_http as H
import acs_workspace_service as S
from acs_plan_lock_binding import PlanLockWorkspace

PROJECT = '11111111-1111-4111-8111-111111111111'
ACTOR = '22222222-2222-4222-8222-222222222222'
JOB = '33333333-3333-4333-8333-333333333333'
BRIEF = 'فيلا سكنية من دور واحد على أرض ٢٠ × ٣٠ م، الشارع من الشمال، والارتدادات ١٫٥ م من الجوانب والخلف و٣ م من الشارع.'
KITCHEN = 'كبّر المطبخ إلى ٤٫٥ × ٣٫٥'
SETBACKS = {'N': 3, 'E': 1.5, 'S': 1.5, 'W': 1.5}
EAST_LINE = 20 - 1.5


def door(did, edge, offset, width=0.9):
    return {'id': did, 'edge': edge, 'offset': offset, 'width': width, 'height': 2.2}


def window(wid, edge, offset, width=1.2):
    return {'id': wid, 'edge': edge, 'offset': offset, 'width': width, 'height': 1.2, 'sill': 0.9}


def room(rid, name, role, rect, doors=(), windows=()):
    return {'id': rid, 'name': name, 'role': role, 'rect': list(rect), 'walls': ['N', 'S', 'E', 'W'],
            'doors': list(doors), 'windows': list(windows),
            'points': [{'id': rid + '-light', 'type': 'light', 'x': rect[2] / 2, 'z': rect[3] / 2}]}


def villa(setbacks=True):
    """One storey on a 20 × 30 m plot, the street north; walls 0.2 m, so a room's clear
    size is its rect less 0.2 m. The kitchen (4 × 3.2 m clear) and the bedroom below it
    reach the east building line (x = 18.5) with their windows 1.5 m from the neighbour."""
    site = {'w': 20, 'd': 30, 'streets': ['N']}
    meta = {'type': 'residential', 'name': 'فيلا'}
    if setbacks:
        # As the ACS Designer records them: on the site, and in the version's assumptions.
        site['setbacks_m'] = dict(SETBACKS)
        meta['assumptions'] = ['الارتدادات ١٫٥ م من الجوانب والخلف و٣ م من الشارع.']
    return {'meta': meta, 'site': site, 'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': 0.2,
            'levels': [{'id': 'l0', 'index': 0, 'template': 'ground', 'elevation': 0}],
            'floors': {'ground': {'rooms': [
                room('majlis', 'المجلس', 'majlis', [1.5, 6, 6, 6],
                     [door('d-entry', 'N', 3, 1.2), door('d-mj', 'E', 3)], [window('w-mj', 'W', 3)]),
                room('living', 'الصالة', 'living', [7.5, 6, 6.8, 6],
                     [door('d-lm', 'W', 3), door('d-lk', 'E', 1.7), door('d-lb', 'E', 4.7)], [window('w-lv', 'S', 3.4)]),
                room('kitchen', 'المطبخ', 'kitchen', [14.3, 6, 4.2, 3.4], [door('d-k', 'W', 1.7)], [window('w-k', 'E', 1.7)]),
                room('bedroom', 'غرفة النوم', 'bedroom', [14.3, 9.4, 4.2, 2.6], [door('d-b', 'W', 1.3)], [window('w-b', 'E', 1.3)]),
            ]}}}


def rooms_of(model):
    return {r['id']: r for r in model['floors']['ground']['rooms']}


def start(setbacks=True):
    ws = PlanLockWorkspace(verifier=B.existing_geometry_verifier)
    return ws, ws.propose(villa(setbacks), brief=BRIEF, requirements=[], expected_head=None, note='V3')


def edit(ws, head, text, reply):
    return B.admit_bound_chat_edit_candidate(ws, [{'text': text}], expected_head=head.id, candidate=reply)


def kitchen_grown_past_the_line(model):
    """The QA reply: the kitchen 4.5 × 3.5 m clear, its outer wall 0.5 m past the line,
    and 0.3 m deeper into the bedroom (which shrank to keep its door and window)."""
    reply = copy.deepcopy(model)
    rooms = rooms_of(reply)
    rooms['kitchen']['rect'] = [14.3, 6, 4.7, 3.7]
    rooms['kitchen']['points'][0]['x'] = 2.35
    rooms['bedroom']['rect'] = [14.3, 9.7, 4.2, 2.3]
    rooms['bedroom']['doors'][0]['offset'] = 1.0
    rooms['bedroom']['windows'][0]['offset'] = 1.15
    return reply


def codes(items):
    return {item.get('code') for item in items}


class ResizeKeepsTheBuildingLine(unittest.TestCase):
    def test_a_kitchen_grown_past_the_line_is_offered_cut_back_never_saved(self):
        ws, head = start()
        with self.assertRaises(B.ChatEditProposedSize) as caught:
            edit(ws, head, KITCHEN, kitchen_grown_past_the_line(head.model))
        self.assertEqual(ws.head, head.id, 'nothing saved before the owner says yes')
        kept = caught.exception.checkpoint()
        proposal = kept['proposal']
        self.assertEqual((proposal['room_id'], proposal['proposed'], proposal['before'], proposal['requested']),
                         ('kitchen', [4.0, 3.5], [4.0, 3.2], [4.5, 3.5]))
        message = str(caught.exception)
        self.assertTrue(message.startswith('مقاس مقترح لـ«المطبخ»: 4 × 3.5 م صافية بين الجدران، بدل 4.5 × 3.5 م'), message)
        self.assertIn('خط البناء', message)
        kitchen = rooms_of(kept['building'])['kitchen']
        self.assertEqual(kitchen['rect'], [14.3, 6, 4.2, 3.7], 'its outer wall back on the line, the depth kept')
        self.assertEqual(kitchen['windows'][0]['offset'], 1.7)
        self.assertLessEqual(kitchen['points'][0]['x'], 4.2)
        # Taken: saved as the proposal shows it, without a new AI request, inside the line.
        notes = [{'text': KITCHEN + '\nمقاس مقترح وافق عليه المالك · job'}]
        saved = B.admit_bound_chat_edit_candidate(ws, notes, expected_head=head.id, candidate=kept['building'])
        self.assertEqual(rooms_of(saved.model)['kitchen']['rect'], [14.3, 6, 4.2, 3.7])
        review = ws.review(saved.id)
        self.assertFalse(codes(review['issues'] + review['advisories'])
                         & {'PLOT_SETBACK_VIOLATED', 'PLOT_WINDOW_TOO_CLOSE', 'PLOT_OUTSIDE_ENVELOPE'})

    def test_a_kitchen_that_only_pushed_its_outer_wall_is_refused_with_the_size_that_fits(self):
        ws, head = start()
        reply = copy.deepcopy(head.model)
        rooms_of(reply)['kitchen']['rect'] = [14.3, 6, 4.7, 3.4]
        with self.assertRaises(B.ChatEditOutsideFootprint) as caught:
            edit(ws, head, KITCHEN, reply)
        self.assertEqual(ws.head, head.id)
        refused = caught.exception
        self.assertEqual(refused.code, B.FOOTPRINT_CODE)
        message = str(refused)
        for part in ('خط البناء', '«المطبخ» بمقاس 4.5 × 3.5 م', 'مقاسها الحالي 4 × 3.2 م', 'فلم تُحفظ نسخة جديدة'):
            self.assertIn(part, message)
        self.assertLessEqual(len(message), 500)
        # The job's receipt keeps the words; the page reads them with «no_space» as the way on.
        kept = refused.checkpoint()
        row = {'id': JOB, 'state': 'FAILED', 'error_code': B.FOOTPRINT_CODE, 'checkpoint': kept, 'provider_calls': 1,
               'expected_head': head.id, 'resume_command': {'action': 'chat_edit', 'notes': [{'text': KITCHEN}]}}
        job = H._job_view(row)['job']
        self.assertTrue(job['error_message'].startswith(message), job['error_message'])
        self.assertEqual(job['outcome'], 'no_space')
        self.assertTrue(S.chat_failure_message(dict(row, checkpoint=None)).startswith('لا يتسع ما طلبته داخل حدود المبنى'))

    def test_the_receipt_keeps_the_refusal(self):
        row = {'id': JOB, 'state': 'RUNNING'}

        class Store:
            def _request(self, method, path, payload=None, **kwargs):
                row.update(payload)

        def chat(*args, on_progress=None):
            on_progress({'phase': 'UNDERSTANDING', 'provider_calls': 1})
            raise B.ChatEditOutsideFootprint('لا يتسع ما طلبته داخل خط البناء (الارتداد): «المطبخ».')
        with patch.object(H.SERVICE, 'chat_and_save', side_effect=chat):
            asyncio.run(H.WorkspaceMiddleware(None)._finish(Store(), PROJECT, ACTOR, {'action': 'chat_edit', 'job_id': JOB}))
        self.assertEqual(row['error_code'], B.FOOTPRINT_CODE)
        self.assertEqual(row['checkpoint'], {'kind': 'chat_unchanged', 'outcome': 'no_space',
                                             'reason': 'لا يتسع ما طلبته داخل خط البناء (الارتداد): «المطبخ».'})

    def test_a_hall_pushed_outside_the_building_and_a_skipped_kitchen_are_both_told(self):
        """FA-2: the reply left the kitchen as it was and reached the hall's size by
        pushing its wall out of the building (inside the plot's building line)."""
        ws, head = start()
        reply = copy.deepcopy(head.model)
        rooms_of(reply)['living']['rect'] = [7.5, 6, 6.8, 6.6]
        with self.assertRaises(B.ChatEditOutsideFootprint) as caught:
            edit(ws, head, 'كبّر المطبخ إلى ٤٫٥ × ٣٫٥ م والصالة إلى ٦٫٦ × ٦٫٤ م', reply)
        self.assertEqual(ws.head, head.id)
        message = str(caught.exception)
        self.assertIn('داخل حدود المبنى', message)
        self.assertIn('«الصالة» بمقاس 6.6 × 6.4 م', message)
        self.assertIn('وفي الرد كذلك: مقاس «المطبخ» بقي 4 × 3.2 م كما كان، لا 4.5 × 3.5 م التي طلبتها؛ لم يغيّره الرد', message)

    def test_a_two_room_edit_that_skips_one_says_which_and_why(self):
        ws, head = start()
        reply = copy.deepcopy(head.model)
        rooms = rooms_of(reply)
        rooms['majlis']['rect'] = [1.5, 6, 5.6, 6]          # the hall grows into the majlis
        rooms['living']['rect'] = [7.1, 6, 7.2, 6]
        reply['meta']['chat_outcome'] = {'kind': 'done', 'reason': 'لا يتسع المطبخ دون تصغير غرفة النوم.'}
        saved = edit(ws, head, 'كبّر المطبخ إلى ٤٫٥ × ٣٫٥ م والصالة إلى ٧ × ٥٫٨ م', reply)
        notes = saved.model['meta']['assumptions']
        self.assertTrue(notes[0].startswith(B.CHAT_PARTIAL_LEAD), notes)
        self.assertIn('مقاس «المطبخ» بقي 4 × 3.2 م كما كان، لا 4.5 × 3.5 م التي طلبتها؛ لم يغيّره الرد', notes[0])
        self.assertIn('وذكر الرد: «لا يتسع المطبخ دون تصغير غرفة النوم.»', notes[0])
        self.assertNotIn('الصالة', notes[0], 'the hall was done')
        # The next edit that does it all leaves no stale line behind.
        again = copy.deepcopy(saved.model)
        again['meta'].pop('chat_outcome', None)
        rooms = rooms_of(again)
        rooms['kitchen']['rect'] = [14.3, 6, 4.2, 3.7]
        rooms['bedroom']['rect'] = [14.3, 9.7, 4.2, 2.3]
        rooms['bedroom']['doors'][0]['offset'] = 1.0
        rooms['bedroom']['windows'][0]['offset'] = 1.15
        later = edit(ws, saved, 'كبّر المطبخ إلى ٤ × ٣٫٥ م', again)
        self.assertFalse(any(a.startswith(B.CHAT_PARTIAL_LEAD) for a in later.model['meta']['assumptions']))

    def test_a_proposal_names_the_rooms_of_the_request_the_reply_skipped(self):
        ws, head = start()
        with self.assertRaises(B.ChatEditProposedSize) as caught:
            edit(ws, head, 'كبّر المطبخ إلى ٤٫٥ × ٣٫٥ م والصالة إلى ٧ × ٥٫٨ م', kitchen_grown_past_the_line(head.model))
        self.assertEqual(caught.exception.proposal['room_id'], 'kitchen')
        self.assertIn('لم يُنفَّذ كل طلبك: مقاس «الصالة» بقي 6.6 × 5.8 م كما كان، لا 7 × 5.8 م', str(caught.exception))

    def test_a_resize_inside_the_building_is_saved_as_before(self):
        ws, head = start()
        reply = kitchen_grown_past_the_line(head.model)
        rooms_of(reply)['kitchen']['rect'] = [14.3, 6, 4.2, 3.7]
        saved = edit(ws, head, 'كبّر المطبخ إلى ٤ × ٣٫٥ م', reply)
        self.assertEqual(rooms_of(saved.model)['kitchen']['rect'], [14.3, 6, 4.2, 3.7])
        self.assertFalse(any(a.startswith(B.CHAT_PARTIAL_LEAD) for a in saved.model['meta']['assumptions']))

    def test_building_outward_is_his_to_ask_never_past_the_line(self):
        ws, head = start()
        reply = copy.deepcopy(head.model)
        rooms_of(reply)['living']['rect'] = [7.5, 6, 6.8, 6.6]
        saved = edit(ws, head, 'كبّر الصالة للخارج إلى ٦٫٦ × ٦٫٤ م', reply)
        self.assertEqual(rooms_of(saved.model)['living']['rect'], [7.5, 6, 6.8, 6.6])
        reply = copy.deepcopy(head.model)
        rooms_of(reply)['kitchen']['rect'] = [14.3, 6, 4.7, 3.4]
        with self.assertRaises(B.ChatEditOutsideFootprint):
            edit(ws, saved, 'كبّر المطبخ للخارج إلى ٤٫٥ × ٣٫٢ م', reply)


class StatedSetbacksKeepTheirSeverity(unittest.TestCase):
    def moved_east(self, model, drop_setbacks):
        """An edit that is not a resize moves the kitchen and the bedroom 0.5 m east
        (past the line), the hall widening behind them; the reply drops the setbacks."""
        reply = copy.deepcopy(model)
        if drop_setbacks:
            reply['site'].pop('setbacks_m', None)
        rooms = rooms_of(reply)
        rooms['living']['rect'] = [7.5, 6, 7.3, 6]
        rooms['kitchen']['rect'] = [14.8, 6, 4.2, 3.4]
        rooms['bedroom']['rect'] = [14.8, 9.4, 4.2, 2.6]
        return reply

    def test_a_recorded_setback_an_edit_crosses_blocks_without_the_default_note(self):
        ws, head = start()
        saved = edit(ws, head, 'انقل الجدار الشرقي للصالة نصف متر نحو الشرق مع المطبخ وغرفة النوم',
                     self.moved_east(head.model, drop_setbacks=True))
        self.assertEqual(saved.model['site']['setbacks_m'], SETBACKS, 'the version keeps its plot data')
        review = ws.review(saved.id)
        blocking = {i['code']: i for i in review['issues']}
        self.assertIn('PLOT_SETBACK_VIOLATED', blocking)
        self.assertIn('PLOT_WINDOW_TOO_CLOSE', blocking)
        self.assertIn('الارتداد من جهة الشرق 1 م، والمذكور في بيانات الأرض لهذه النسخة 1.5 م',
                      blocking['PLOT_SETBACK_VIOLATED']['message'])
        self.assertIn('تبعد 1 م فقط عن حد الجار من جهة الشرق (الحد الأدنى 1.5 م)', blocking['PLOT_WINDOW_TOO_CLOSE']['message'])
        for item in review['issues'] + review['advisories']:
            self.assertFalse(str(item.get('message') or '').startswith(P.DEFAULT_NOTE), item)

    def test_the_default_note_stays_when_nothing_is_stated(self):
        ws, head = start(setbacks=False)
        saved = edit(ws, head, 'انقل الجدار الشرقي للصالة نصف متر نحو الشرق مع المطبخ وغرفة النوم',
                     self.moved_east(head.model, drop_setbacks=False))
        self.assertNotIn('setbacks_m', saved.model['site'])
        review = ws.review(saved.id)
        self.assertNotIn('PLOT_WINDOW_TOO_CLOSE', codes(review['issues']))
        told = [i for i in review['advisories'] if i['code'] == 'PLOT_WINDOW_TOO_CLOSE']
        self.assertTrue(told and told[0]['message'].startswith(P.DEFAULT_NOTE), review['advisories'])

    def test_an_edit_carries_the_versions_plot_data(self):
        before = villa()
        before['meta']['acs_plot'] = {'land': {'w': 20, 'd': 30}}
        reply = copy.deepcopy(before)
        reply['site']['setbacks_m'] = {'N': 0, 'E': 0, 'S': 0, 'W': 0}
        reply['meta'].pop('acs_plot')
        out = P.carry(before, reply)
        self.assertEqual(out['site']['setbacks_m'], SETBACKS)
        self.assertEqual(out['meta']['acs_plot'], {'land': {'w': 20, 'd': 30}})
        bare = villa(setbacks=False)
        out = P.carry(bare, copy.deepcopy(reply))
        self.assertNotIn('setbacks_m', out['site'], 'a reply cannot state setbacks the version never had')
        self.assertNotIn('acs_plot', out['meta'])


PLOT_LINE = 'المساحة القابلة للبناء: x من 1.5 إلى 18.5 م وz من 3 إلى 28.5 م (17 × 25.5 م = 433.5 م²).'


class UnchangedResizeGetsASizeInOurWords(unittest.TestCase):
    """Live re-verify 2026-12-09 (N4): «كبّر المطبخ إلى ٩ × ٧» came back unchanged and the
    owner read «وذكر في رده: «المساحة القابلة للبناء: x من 1.5 إلى 18.5 م وz من … ।؛ لا يمكن
    تكبير المطبخ … وحا…»»: the plot rules' own note written back with «।», cut mid-word, and
    no size. Now ACS offers the size the building line allows, or says in its own words why
    none fits."""

    def unchanged(self, model, line='لا يمكن تكبير المطبخ لأن الغرف المجاورة تحيط به من جهتين.'):
        reply = copy.deepcopy(model)
        meta = reply['meta']
        meta['assumptions'] = [a + '।' if a == PLOT_LINE else a for a in meta.get('assumptions') or []] + [line]
        meta['chat_outcome'] = {'kind': 'proposed_size', 'reason': line}
        return reply

    def villa_with_plot_line(self, **site):
        model = villa()
        model['meta']['assumptions'].append(PLOT_LINE)
        model['site'].update(site)
        ws = PlanLockWorkspace(verifier=B.existing_geometry_verifier)
        return ws, ws.propose(model, brief=BRIEF, requirements=[], expected_head=None, note='V1')

    def test_a_size_the_reply_would_not_do_is_offered_as_far_as_the_line_allows(self):
        ws, head = self.villa_with_plot_line()
        with self.assertRaises(B.ChatEditProposedSize) as caught:
            edit(ws, head, 'كبّر المطبخ إلى ٩ × ٧', self.unchanged(head.model))
        self.assertEqual(ws.head, head.id, 'nothing saved before the owner says yes')
        kept = caught.exception.checkpoint()
        proposal = kept['proposal']
        # The east wall is on the building line: the width stays; the depth grows southward.
        self.assertEqual((proposal['room_id'], proposal['proposed'], proposal['before'], proposal['requested']),
                         ('kitchen', [4.0, 7.0], [4.0, 3.2], [9.0, 7.0]))
        message = str(caught.exception)
        self.assertTrue(message.startswith('مقاس مقترح لـ«المطبخ»: 4 × 7 م صافية بين الجدران، بدل 9 × 7 م'), message)
        for part in ('لم يغيّر رد الذكاء الاصطناعي المخطط', 'هذا أكبر ما يتسع له', 'خط البناء', 'دون أن تصغر'):
            self.assertIn(part, message)
        for raw in ('x من', '।', 'وذكر في رده'):
            self.assertNotIn(raw, message)
        building = kept['building']
        self.assertEqual(B._clear(rooms_of(building)['kitchen'], building), [4.0, 7.0])
        for rid, was in rooms_of(head.model).items():           # no room shrinks
            now = rooms_of(building)[rid]['rect']
            self.assertGreaterEqual(now[2] * now[3], was['rect'][2] * was['rect'][3] - 1e-6, rid)
        self.assertTrue(any('بمدّ المبنى نحو الخارج' in a for a in building['meta']['assumptions']))
        # Taken: saved as offered, without a new AI request, inside the building line.
        notes = [{'text': 'كبّر المطبخ إلى ٩ × ٧\nمقاس مقترح وافق عليه المالك · job'}]
        saved = B.admit_bound_chat_edit_candidate(ws, notes, expected_head=head.id, candidate=building)
        self.assertEqual(B._clear(rooms_of(saved.model)['kitchen'], saved.model), [4.0, 7.0])
        review = ws.review(saved.id)
        self.assertFalse(codes(review['issues'] + review['advisories'])
                         & {'PLOT_SETBACK_VIOLATED', 'PLOT_WINDOW_TOO_CLOSE', 'PLOT_OUTSIDE_ENVELOPE', 'ROOM_OVERLAP'})

    def test_an_offered_size_he_takes_is_saved_as_offered_on_either_line(self):
        """Live QA 2026-12-10 (H1): the building line now keeps the outer face of the wall
        inside the setback. The villa above is drawn as versions were before, its outer
        walls' centrelines on the line: the size offered was cut back again when he took
        it («3.9 × 7»). A version drawn to the outer face keeps the face on the line."""
        for drawn_to_face in (False, True):
            ws = PlanLockWorkspace(verifier=B.existing_geometry_verifier)
            model = villa()
            model['meta']['assumptions'].append(PLOT_LINE)
            if drawn_to_face:
                rooms = rooms_of(model)
                rooms['majlis']['rect'] = [1.6, 6, 5.9, 6]
                for rid in ('kitchen', 'bedroom'):
                    rooms[rid]['rect'][2] = 4.1
            head = ws.propose(model, brief=BRIEF, requirements=[], expected_head=None, note='V1')
            with self.assertRaises(B.ChatEditProposedSize) as caught:
                edit(ws, head, 'كبّر المطبخ إلى ٩ × ٧', self.unchanged(head.model))
            building = caught.exception.checkpoint()['building']
            west, east = (1.6, 18.4) if drawn_to_face else (1.5, EAST_LINE)
            for rid, item in rooms_of(building).items():
                self.assertGreaterEqual(item['rect'][0], west - 1e-6, (drawn_to_face, rid))
                self.assertLessEqual(item['rect'][0] + item['rect'][2], east + 1e-6, (drawn_to_face, rid))
            notes = [{'text': 'كبّر المطبخ إلى ٩ × ٧\nمقاس مقترح وافق عليه المالك · job'}]
            saved = B.admit_bound_chat_edit_candidate(ws, notes, expected_head=head.id, candidate=building)
            self.assertEqual({rid: r['rect'] for rid, r in rooms_of(saved.model).items()},
                             {rid: r['rect'] for rid, r in rooms_of(building).items()}, drawn_to_face)

    def test_the_size_asked_when_it_fits_by_building_outward(self):
        ws, head = self.villa_with_plot_line()
        with self.assertRaises(B.ChatEditProposedSize) as caught:
            edit(ws, head, 'اجعل المطبخ ٤ × ٥ م', self.unchanged(head.model))
        self.assertEqual(caught.exception.checkpoint()['proposal']['proposed'], [4.0, 5.0])
        message = str(caught.exception)
        self.assertTrue(message.startswith('مقاس مقترح لـ«المطبخ»: 4 × 5 م صافية بين الجدران.'), message)
        self.assertNotIn('بدل', message)
        self.assertIn('يتسع بالمقاس الذي طلبته إذا امتد المبنى نحو الخارج', message)

    def test_nothing_that_fits_is_said_in_our_words_with_the_size_it_keeps(self):
        # The building fills its building line: N 6 m and S 1.5 m on a 13.5 m deep plot.
        ws, head = self.villa_with_plot_line(d=13.5, setbacks_m=dict(SETBACKS, N=6))
        with self.assertRaises(B.ChatEditOutsideFootprint) as caught:
            edit(ws, head, 'كبّر المطبخ إلى ٩ × ٧', self.unchanged(head.model))
        self.assertEqual(ws.head, head.id)
        message = str(caught.exception)
        for part in ('«المطبخ» بمقاس 9 × 7 م', 'مقاسها الحالي 4 × 3.2 م', 'لم يغيّر رد الذكاء الاصطناعي المخطط',
                     'فلم تُحفظ نسخة جديدة', 'اطلب مقاسًا أصغر'):
            self.assertIn(part, message)
        for raw in ('x من', '।', 'وذكر في رده'):
            self.assertNotIn(raw, message)
        self.assertEqual(caught.exception.checkpoint()['outcome'], 'no_space')

    def test_a_size_already_kept_is_an_ordinary_unchanged_reply(self):
        ws, head = self.villa_with_plot_line()
        reply = self.unchanged(head.model, 'المطبخ بالمقاس المطلوب بالفعل.')
        reply['meta']['chat_outcome'] = {'kind': 'already_done', 'reason': 'المطبخ بالمقاس المطلوب بالفعل.'}
        with self.assertRaises(B.ChatEditUnchanged) as caught:
            edit(ws, head, 'اجعل المطبخ ٤ × ٣٫٢ م', reply)
        self.assertEqual(caught.exception.code, B.CHAT_UNCHANGED_CODE)
        self.assertEqual(caught.exception.outcome, 'already_done')

    def test_a_plot_note_written_back_is_not_the_replys_reason(self):
        ws, head = self.villa_with_plot_line()
        with self.assertRaises(B.ChatEditUnchanged) as caught:
            edit(ws, head, 'كبّر المطبخ قليلًا', self.unchanged(head.model))
        message = str(caught.exception)
        self.assertIn('وذكر في رده: «لا يمكن تكبير المطبخ لأن الغرف المجاورة تحيط به من جهتين.».', message)
        self.assertNotIn('..', message)
        for raw in ('x من', '।', 'المساحة القابلة للبناء'):
            self.assertNotIn(raw, message)

    def test_a_receipt_kept_before_the_fix_reads_cleanly(self):
        kept = ('المساحة القابلة للبناء: x من 1.5 إلى 18.5 م وz من 5.5 إلى 28.5 م (17 × 23 م = 391 م²، 65.17٪ من '
                'الأرض)।؛ لا يمكن تكبير المطبخ إلى المقاس المطلوب لأن الغرف المجاورة له من الجهتين الشرقية والجنوبية وحا…')
        self.assertEqual(len(kept), 200)
        row = {'id': JOB, 'error_code': B.CHAT_UNCHANGED_CODE, 'provider_calls': 1,
               'checkpoint': {'kind': 'chat_unchanged', 'outcome': 'no_space', 'reason': kept}}
        message = S.unchanged_chat_message(row)
        self.assertIn('«لا يمكن تكبير المطبخ إلى المقاس المطلوب لأن الغرف المجاورة له من الجهتين الشرقية '
                      'والجنوبية…»', message)
        for raw in ('x من', '।', 'وحا'):
            self.assertNotIn(raw, message)

    def test_a_long_reason_is_cut_on_a_word(self):
        text = 'لا يتسع المطبخ ' + 'لأن الغرف المجاورة تحيط به ' * 12
        cut = B.clip_reason(text)
        self.assertLessEqual(len(cut), 200)
        self.assertTrue(cut.endswith('…'))
        self.assertTrue(text.startswith(cut[:-1]) and text[len(cut) - 1] == ' ', cut)


if __name__ == '__main__':
    unittest.main()
