"""Launch test round 1 (2026-12-02): written edits that failed or changed nothing.

P-3  job d775114c (project 5581eca2, head plan_d6badff0…): ACS_UPSTREAM_INVALID_JSON
     after a paid 5-minute call. The designer plan names its openings per room
     («d1», «d2»… in every room); the edit added doors under the next room-local
     name, which the building already used, and the reply was refused whole.
A-3  job 59e89254: an edit of six flats spent its whole output cap thinking at
     the default effort, a second request followed, and the job hit its 14-minute
     deadline. Its card then read «لم يكتمل التوليد السريع» and «راجع وصفك».
C-4/V-1  edits that changed nothing: the reason kept «(N, S, E)», «carport»,
     «site.features»; a room that did not fit was a bare refusal.

Offline: temporary SQLite stores and a stand-in provider; no network.
"""
from __future__ import annotations

import asyncio
import copy
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import acs_api_errors as E
import acs_plan_bridge as B
import acs_understand as U
import acs_workspace_http as H
import acs_workspace_service as S
from acs_plan_review import PlanError
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter

PROJECT = '11111111-1111-4111-8111-111111111111'
ACTOR = '22222222-2222-4222-8222-222222222222'
JOB = '44444444-4444-4444-8444-444444444444'
MARK = '\n\nالنموذج الحالي:\n'


def door(id_, edge, offset, width=0.9):
    return {'id': id_, 'edge': edge, 'offset': offset, 'width': width, 'height': 2.2, 'material': 'wood'}


def designer_plan():
    """The rooms around P-3's edit, as plan_d6badff0… holds them: every room
    names its doors «d1», «d2»… (the same IDs in many rooms)."""
    rooms = [
        {'id': 'level_0_bedroom_1', 'name': 'غرفة نوم', 'rect': [6.8, 2.1, 4.2, 5.2], 'doors': [door('d1', 'S', 3.25)]},
        {'id': 'level_0_corridor_1', 'name': 'ممر', 'rect': [5.05, 7.3, 13.75, 2],
         'doors': [door('d1', 'N', 1.05), door('d2', 'N', 5.0), door('d3', 'E', 1.45), door('d4', 'W', 0.7, 0.8),
                   door('d5', 'S', 0.8, 1.4), door('d6', 'S', 7.8, 4)]},
        {'id': 'level_0_living_1', 'name': 'صالة', 'rect': [6.75, 9.3, 8.2, 7.45],
         'doors': [door('d1', 'N', 6.1, 4), door('d2', 'E', 6.6), door('d3', 'S', 1.275, 2.35), door('d4', 'S', 3.7, 1.2)]},
        {'id': 'level_0_stair_w', 'name': 'درج', 'rect': [3.2, 15.7, 3.55, 2.75], 'doors': [door('d1', 'E', 1.375, 2.55)]},
        {'id': 'level_0_lobby_1', 'name': 'موزع', 'rect': [6.75, 16.75, 2.55, 1.7],
         'doors': [door('d1', 'N', 1.275, 2.35), door('d2', 'S', 1.3, 2.3)]},
    ]
    for room in rooms:
        room.update(walls='all', windows=[], points=[])
    return {'meta': {'type': 'residential', 'assumptions': []}, 'site': {'w': 30, 'd': 28},
            'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': 0.2,
            'levels': [{'index': 0, 'template': 'level_0'}], 'floors': {'level_0': {'rooms': rooms}}}


def provider(change, calls=None):
    """Stands in for the model: the building it was shown, changed."""
    def call(prompt, *args, **kwargs):
        if calls is not None:
            calls.append(kwargs)
        building = json.loads(prompt[prompt.index(MARK) + len(MARK):])
        change(building)
        return json.dumps(building, ensure_ascii=False)
    return call


def ids(model):
    return [(room['id'], op['id']) for floor in model['floors'].values() for room in floor['rooms']
            for kind in ('doors', 'windows') for op in room.get(kind) or []]


def room(model, rid):
    return next(r for f in model['floors'].values() for r in f['rooms'] if r['id'] == rid)


class RoomLocalOpeningIds(unittest.TestCase):
    """P-3: the edit P-3 asked for, written the way the designer names openings."""

    def p3_reply(self, building):
        # «make the west stair open onto the hall only»: its opening narrows to the
        # hall's side, and the hall gets the opening's other face as its fifth door.
        stair = room(building, 'level_0_stair_w')
        stair['doors'][0].update(width=1.2, offset=0.6)
        room(building, 'level_0_living_1')['doors'].append(door('d5', 'W', 6.95, 1.2))
        # «move bedroom 1's door to the middle of its corridor wall»: and the
        # corridor's face of it moves with it.
        room(building, 'level_0_bedroom_1')['doors'][0]['offset'] = 2.1
        room(building, 'level_0_corridor_1')['doors'][1]['offset'] = 3.85
        # The lobby's side of the stair is closed: its door to the hall becomes its third.
        room(building, 'level_0_lobby_1')['doors'].append(door('d3', 'W', 0.85, 0.9))

    def test_an_added_door_under_a_room_local_id_is_kept_with_its_own_id(self):
        base = designer_plan()
        with patch.object(U, 'call_llm', side_effect=provider(self.p3_reply)):
            out = U.apply_notes(copy.deepcopy(base), [{'text': 'اجعل فتحة الدرج الغربي على الصالة فقط'}])
        living = room(out, 'level_0_living_1')['doors']
        self.assertEqual(len(living), 5, 'the new face of the stair opening is kept')
        self.assertEqual([d['id'] for d in living[:4]], ['d1', 'd2', 'd3', 'd4'], 'existing IDs untouched')
        self.assertNotIn(living[4]['id'], {i for _, i in ids(base)}, 'the added door has an ID of its own')
        corridor = room(out, 'level_0_corridor_1')['doors']
        self.assertEqual([d['id'] for d in corridor], ['d1', 'd2', 'd3', 'd4', 'd5', 'd6'])
        self.assertEqual(corridor[1]['offset'], 3.85, 'a moved door keeps its ID')
        lobby = room(out, 'level_0_lobby_1')['doors']
        self.assertEqual([d['id'] for d in lobby[:2]], ['d1', 'd2'])
        self.assertNotIn(lobby[2]['id'], {i for _, i in ids(base)})
        self.assertEqual(room(out, 'level_0_stair_w')['doors'][0]['width'], 1.2)
        self.assertEqual(len({i for _, i in ids(out)} - {i for _, i in ids(base)}), 2)

    def test_a_copy_of_an_existing_door_in_its_own_room_still_fails_closed(self):
        def copy_door(building):
            kitchen = room(building, 'level_0_living_1')
            kitchen['doors'].append(dict(kitchen['doors'][1], offset=1.0))
        with patch.object(U, 'call_llm', side_effect=provider(copy_door)), self.assertRaises(E.AcsApiError) as caught:
            U.apply_notes(designer_plan(), [{'text': 'أضف بابًا'}])
        self.assertEqual(caught.exception.code, E.ACS_UPSTREAM_INVALID_JSON)

    def test_the_whole_job_saves_the_edit(self):
        import acs_generation_job as JOBS
        from test_connected_workspace import Runner, command
        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            # FB-15: the fixture's 30 m plot misses the stated 20 m, so the quick generation
            # ends «needs repair» with the draft saved; the written edit starts from it.
            with self.assertRaises(S.PlanNeedsRepair) as needs:
                S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(designer_plan()))
            head = needs.exception.revision_id
            runner = JOBS.JobRunner(executor='thread')
            with patch('acs_generation_job.default_runner', return_value=runner), \
                    patch.object(U, 'call_llm', side_effect=provider(self.p3_reply)):
                saved = S.chat_and_save(store, PROJECT, ACTOR, {
                    'action': 'chat_edit', 'job_id': JOB, 'expected_head': head, 'confirmed': True,
                    'max_provider_calls': 3, 'notes': [{'text': 'اجعل فتحة الدرج الغربي على الصالة فقط'}]})
            self.assertNotEqual(saved, head)
            model = S.workspace(store, PROJECT, ACTOR).get(saved).model
            self.assertEqual(len(room(model, 'level_0_living_1')['doors']), 5)


class _Blk:
    def __init__(self, kind, text=None):
        self.type, self.text = kind, text


class _Usage:
    input_tokens, output_tokens = 21000, 48000


class _Msg:
    def __init__(self, blocks, stop):
        self.content, self.stop_reason, self.usage = blocks, stop, _Usage()


def fake_anthropic(reply):
    """anthropic 0.40's signature (extra_body, no thinking), recording each request."""
    sent = []

    class _Ctx:
        def __init__(self, msg):
            self.msg = msg

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get_final_message(self):
            return self.msg

    class _Messages:
        def stream(self, *, max_tokens, messages, model, metadata=None, stop_sequences=None, system=None,
                   temperature=None, top_k=None, top_p=None, tool_choice=None, tools=None,
                   extra_headers=None, extra_query=None, extra_body=None, timeout=None):
            sent.append({'model': model, 'extra_body': extra_body})
            return _Ctx(reply(len(sent)))

    class _Client:
        def __init__(self, *, api_key=None, base_url=None, timeout=None):
            self.messages = _Messages()
    module = types.ModuleType('anthropic')
    module.Anthropic, module.__version__ = _Client, '0.40.0'
    return module, sent


class EditAsksLowEffortFirst(unittest.TestCase):
    """A-3: an edit is one request at low effort on an adaptive-thinking model."""

    def test_apply_notes_calls_the_edit_stage(self):
        calls = []
        with patch.object(U, 'call_llm', side_effect=provider(lambda b: None, calls)):
            U.apply_notes(designer_plan(), [{'text': 'لا شيء'}])
        self.assertEqual(calls[0].get('stage'), 'edit')
        self.assertIn('edit', U.LOW_EFFORT_FIRST_STAGES)

    def test_a_thinking_only_reply_is_not_followed_by_a_second_paid_request(self):
        thinking_only = _Msg([_Blk('thinking')], 'max_tokens')
        module, sent = fake_anthropic(lambda n: thinking_only)
        env = {'ACS_LLM_PROVIDER': 'anthropic', 'ACS_LLM_BASE_URL': '', 'ACS_LLM_API_KEY': 'sk-' + 'a' * 32,
               'ACS_LLM_MODEL': 'claude-sonnet-5', 'ACS_UPSTREAM_BACKOFF_S': '0'}
        with patch.dict(sys.modules, {'anthropic': module}), patch.dict(os.environ, env):
            with self.assertRaises(E.AcsApiError):
                U._call_llm_impl('تعديل', max_tokens=48000, truncate=False, user_msg='', stage='edit')
        self.assertEqual(len(sent), 1, 'one paid request, not a second after the first thought out')
        self.assertEqual(sent[0]['extra_body'], {'output_config': {'effort': 'low'}})


class OwnerWords(unittest.TestCase):
    """C-4, V-1: the live no-change reasons, as the owner now reads them."""

    LIVE = [
        'لم تُضَف نافذة ثانية في غرفة كشف 1 لأن جدرانها الثلاثة الأخرى (N, S, E) داخلية وملاصقة لغرف أخرى '
        'والممر، والجدار الخارجي الوحيد (W) يحمل نافذته أصلاً.',
        'لا تغيير لتعليق موقف السيارتين: موقف carport موجود أصلاً في site.features بسقيفة (canopy) ومصطبتين '
        'لسيارتين (stalls) قرب البوابة الشمالية.',
        'الموقف المظلل لسيارتين بجانب الحديقة الأمامية موجود مسبقاً في site.features باسم «موقف مظلل لسيارتين».',
        'افتراض: الارتدادات الجانبية والخلفية 1.5 م — §4-1-4 (4) (قيمة acs_plot_rules الافتراضية).',
    ]

    def test_no_english_letters_or_codes_are_left(self):
        out = [B.owner_words(line) for line in self.LIVE]
        for line in out:
            self.assertIsNone(re.search(r'[A-Za-z]', line), line)
        self.assertIn('(الشمالي والجنوبي والشرقي)', out[0])
        self.assertIn('(الغربي)', out[0])
        self.assertIn('موقف مظلل موجود أصلاً في عناصر الموقع بسقيفة ومصطبتين لسيارتين', out[1])
        self.assertIn('(قيمة جدول اشتراطات الأرض الافتراضية)', out[3])
        self.assertEqual(B.owner_words('x-ray and km/h stay'), 'x-ray and km/h stay', 'plain words are kept')

    def test_the_stall_count_is_not_named_as_the_exit_check(self):
        """Round 5 (2026-12-07): two rows of the report's checks both read «فحص السلامة»:
        acs_life_safety.check (the exits) and acs_life_safety.apartment_parking (the stalls)."""
        exits = B.owner_words('acs_life_safety.check(building): لا ملاحظات.')
        stalls = B.owner_words('acs_life_safety.apartment_parking(12): 18 موقفًا.')
        self.assertEqual((exits, stalls), ('فحص السلامة: لا ملاحظات.', 'حساب المواقف المطلوبة: 18 موقفًا.'))
        self.assertEqual(B.module_word('acs_life_safety.py', '.apartment_parking'), 'حساب المواقف المطلوبة')
        self.assertEqual(B.module_word('acs_life_safety', '.stair_advisories'), 'فحص السلامة', 'any other call: the module')
        self.assertEqual(B.module_word('acs_life_safety'), 'فحص السلامة')

    def test_what_the_reply_found_decides_the_way_on(self):
        self.assertEqual(B.outcome_of(self.LIVE[0]), 'not_possible')
        self.assertEqual(B.outcome_of(self.LIVE[1]), 'already_done')
        self.assertEqual(B.outcome_of('تعذّر توسعة غرفة الأشعة إلى 3×4.3 م صافٍ دون تضييق ممر'), 'no_space')
        self.assertEqual(B.outcome_of('', 'already_done'), 'already_done', 'the reply\'s own word first')

    def test_the_prompt_asks_for_plain_arabic_and_an_outcome(self):
        calls = []

        def capture(prompt, *a, **k):
            calls.append(prompt)
            raise E.AcsApiError(E.ACS_UPSTREAM_EMPTY_RESPONSE)
        with patch.object(U, 'call_llm', side_effect=capture), self.assertRaises(E.AcsApiError):
            U.apply_notes(designer_plan(), [{'text': 'كبّر الصالة'}])
        self.assertIn('بلا أي كلمة إنجليزية', calls[0])
        self.assertIn('chat_outcome', calls[0])
        self.assertIn('proposed_size', calls[0])


def chat_row(code, calls=1, checkpoint=None, state='FAILED'):
    return {'id': JOB, 'state': state, 'error_code': code, 'provider_calls': calls, 'expected_head': 'R1',
            'checkpoint': checkpoint, 'resume_command': {'action': 'chat_edit', 'notes': [{'text': 'x'}]}}


class FailuresSaidAsEdits(unittest.TestCase):
    """P-3, A-3: a failed edit is named an edit, says nothing was saved and what it used."""

    def test_each_failure_names_the_edit_and_what_it_used(self):
        for code in ('ACS_UPSTREAM_INVALID_JSON', 'ACS_UPSTREAM_TRUNCATED', 'ACS_TIMEOUT',
                     'ACS_UPSTREAM_NO_VISIBLE_OUTPUT', 'PROVIDER_OUTCOME_UNKNOWN'):
            with self.subTest(code=code):
                job = H._job_view(chat_row(code, calls=2))['job']
                self.assertEqual(job['kind'], 'chat_edit')
                message = job['error_message']
                self.assertTrue(message and 'التعديل' in message and 'نسختك كما هي' in message, message)
                self.assertIn('طلبان للذكاء الاصطناعي، مجانًا لك في الفترة التجريبية', message)
                self.assertNotIn('المراحل', message, 'an edit keeps no stages')
                self.assertIsNone(re.search(r'[A-Za-z]', message), message)

    def test_a_running_edit_is_followed_as_an_edit(self):
        class Store:
            def _request(self, method, path, payload=None, **kw):
                return [{'id': JOB, 'checkpoint': None, 'created_at': '2026-12-02T03:32:09Z',
                         'resume_command': {'action': 'chat_edit'}}]
        self.assertEqual(H._running_job(Store(), PROJECT)['kind'], 'chat_edit')

    def test_a_reopened_no_change_keeps_its_reason_and_outcome(self):
        class Store:
            def _request(self, method, path, payload=None, **kw):
                self.path = path
                return [{'id': JOB, 'state': 'FAILED', 'error_code': B.CHAT_UNCHANGED_CODE, 'expected_head': 'R1',
                         'provider_calls': 1, 'checkpoint_kind': 'chat_unchanged', 'action': 'chat_edit',
                         'unchanged_reason': 'الموقف موجود أصلاً في site.features.', 'unchanged_outcome': 'already_done'}]
        store = Store()
        job = H._last_failed_job(store, PROJECT, ACTOR, 'R1')
        self.assertIn('unchanged_reason:checkpoint->>reason', store.path)
        self.assertEqual(job['kind'], 'chat_edit')
        self.assertEqual(job['outcome'], 'already_done')
        self.assertIn('«الموقف موجود أصلاً في عناصر الموقع.»', job['error_message'])


class ReopenedProposal(unittest.TestCase):
    def test_a_reopened_project_shows_its_pending_proposal(self):
        proposal = {'room_id': 'a', 'room_name': 'A', 'proposed': [9.0, 9.0], 'requested': [10.0, 9.0], 'before': [7.8, 7.8]}

        class Store:
            def _request(self, method, path, payload=None, **kw):
                self.path = path
                # PostgREST answers a ->> path with the JSON as text.
                return [{'id': JOB, 'state': 'FAILED', 'error_code': B.CHAT_PROPOSED_CODE, 'expected_head': 'R1',
                         'provider_calls': 1, 'checkpoint_kind': 'proposed_size', 'action': 'chat_edit',
                         'proposal': json.dumps(proposal, ensure_ascii=False)}]
        store = Store()
        job = H._last_failed_job(store, PROJECT, ACTOR, 'R1')
        self.assertIn('proposal:checkpoint->>proposal', store.path, 'the building is not read with the state')
        self.assertEqual(job['proposal']['proposed'], [9.0, 9.0])
        self.assertTrue(job['error_message'].startswith('مقاس مقترح لـ«A»'), job['error_message'])


def small_house():
    from test_connected_workspace import model
    return model()


class ProposedSize(unittest.TestCase):
    """C-4: a room that does not fit is offered at the nearest size, saved only when taken."""

    def grown(self, building):
        a = room(building, 'a')
        a['rect'] = [0, 0, 9.2, 9.2]             # «b» starts at x=10: 10 x 9 clear does not fit
        building['meta']['chat_outcome'] = {'kind': 'proposed_size', 'room_id': 'a', 'requested': [10, 9],
                                            'reason': 'الغرفة B ملاصقة من الشرق (E).'}

    def store(self, directory):
        from test_connected_workspace import Runner, command
        db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        return store, S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(small_house()))

    def run_edit(self, store, head):
        grown = self.grown

        class Grow:
            def run(self, target, kwargs, **controls):
                building = copy.deepcopy(kwargs['building'])
                grown(building)
                return building
        with patch('acs_generation_job.default_runner', return_value=Grow()):
            return S.chat_and_save(store, PROJECT, ACTOR, {
                'action': 'chat_edit', 'job_id': JOB, 'expected_head': head, 'confirmed': True,
                'max_provider_calls': 3, 'notes': [{'text': 'كبّر الغرفة A إلى 10 × 9 م صافية'}]})

    def test_the_nearest_size_is_kept_not_saved_and_taken_without_a_new_request(self):
        with tempfile.TemporaryDirectory() as directory:
            store, head = self.store(directory)
            with self.assertRaises(B.ChatEditProposedSize) as caught:
                self.run_edit(store, head)
            self.assertEqual(S.workspace(store, PROJECT, ACTOR).head, head, 'nothing saved before the owner takes it')
            kept = caught.exception.checkpoint()
            self.assertEqual(kept['proposal']['proposed'], [9.0, 9.0], 'measured from the reply, not taken from it')
            self.assertEqual(kept['proposal']['requested'], [10.0, 9.0])
            self.assertNotIn('chat_outcome', kept['building']['meta'], 'the reply\'s note is never saved')
            message = str(caught.exception)
            self.assertTrue(message.startswith('مقاس مقترح لـ«A»: 9 × 9 م صافية بين الجدران، بدل 10 × 9 م'), message)
            self.assertIn('دون طلب جديد للذكاء الاصطناعي', message)
            self.assertIsNone(re.search(r'\((?:E|N|S|W)\)', message))
            row = chat_row(B.CHAT_PROPOSED_CODE, checkpoint=kept)
            row.update(expected_head=head, resume_command={'action': 'chat_edit', 'notes': [{'text': 'كبّر A'}]})
            job = H._job_view(row)['job']
            self.assertEqual(job['proposal'], {'proposed': [9.0, 9.0], 'requested': [10.0, 9.0], 'before': [7.8, 7.8],
                                               'room_name': 'A', 'adopted_revision_id': None})
            self.assertNotIn('building', json.dumps(job), 'no geometry to the page')
            self.assertIn('مقاس مقترح', job['error_message'])
            saved = S.adopt_proposed_size(store, PROJECT, ACTOR, row, head)
            ws = S.workspace(store, PROJECT, ACTOR)
            self.assertEqual(ws.head, saved)
            self.assertEqual(room(ws.get(saved).model, 'a')['rect'], [0, 0, 9.2, 9.2])
            self.assertEqual(S.adopt_proposed_size(store, PROJECT, ACTOR, row, saved), saved, 'the same choice again')
            with self.assertRaises(PlanError) as stale:
                S.adopt_proposed_size(store, PROJECT, ACTOR, dict(row, id='55555555-5555-4555-8555-555555555555'), saved)
            self.assertEqual(stale.exception.code, 'STALE_REVISION')

    def test_the_receipt_keeps_the_proposal(self):
        row = {'id': JOB, 'state': 'RUNNING'}

        class Store:
            def _request(self, method, path, payload=None, **kwargs):
                row.update(payload)
        proposal = B.ChatEditProposedSize(small_house(), {'room_id': 'a', 'room_name': 'A', 'proposed': [9, 9],
                                                           'requested': [10, 9], 'before': [8, 8], 'reason': None})

        def chat(*args, on_progress=None):
            on_progress({'phase': 'UNDERSTANDING', 'provider_calls': 1})
            raise proposal
        with patch.object(H.SERVICE, 'chat_and_save', side_effect=chat):
            asyncio.run(H.WorkspaceMiddleware(None)._finish(Store(), PROJECT, ACTOR, {'action': 'chat_edit', 'job_id': JOB}))
        self.assertEqual(row['error_code'], B.CHAT_PROPOSED_CODE)
        self.assertEqual(row['checkpoint']['kind'], 'proposed_size')
        self.assertEqual(row['checkpoint']['proposal']['proposed'], [9, 9])

    def test_the_room_is_the_one_on_its_own_floor(self):
        """Review 62: with «kitchen» on the ground floor and on the first, a reply that gave
        the first floor's kitchen the nearest size was compared with the ground floor's,
        found no larger, and saved as a new version without the «مقاس مقترح» card."""
        from acs_plan_lock_binding import PlanLockWorkspace

        def kitchen(name):
            return {'id': 'kitchen', 'role': 'kitchen', 'name': name, 'walls': ['N', 'S', 'E', 'W'], 'rect': [2, 2, 4, 4],
                    'doors': [{'id': 'd-' + name, 'edge': 'S', 'offset': 1, 'width': 1, 'height': 2.2, 'material': 'wood'}],
                    'windows': []}
        base = {'meta': {'type': 'residential', 'name': 'Synthetic'}, 'site': {'w': 20, 'd': 20},
                'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': .2,
                'levels': [{'index': 0, 'template': 'ground'}, {'index': 1, 'template': 'upper'}],
                'floors': {'ground': {'rooms': [kitchen('مطبخ الأرضي')]}, 'upper': {'rooms': [kitchen('مطبخ الأول')]}}}
        outcome = {'kind': 'proposed_size', 'room_id': 'kitchen', 'requested': [6.0, 4.0], 'reason': 'المقاس المطلوب لا يتسع.'}
        for floor, name in (('upper', 'مطبخ الأول'), ('ground', 'مطبخ الأرضي')):
            reply = copy.deepcopy(base)
            reply['floors'][floor]['rooms'][0]['rect'] = [2, 2, 5, 4]     # the nearest that fits, not 6 x 4
            proposal = B.proposed_size(base, reply, dict(outcome))
            self.assertEqual((proposal['template'], proposal['room_name'], proposal['proposed'], proposal['before']),
                             (floor, name, [4.8, 3.8], [3.8, 3.8]), floor)
        ws = PlanLockWorkspace(verifier=S.existing_geometry_verifier)
        first = ws.propose(base, brief='b', requirements=[], expected_head=None, note='n')
        reply['floors']['ground']['rooms'][0]['rect'] = [2, 2, 4, 4]
        reply['floors']['upper']['rooms'][0]['rect'] = [2, 2, 5, 4]
        reply['meta']['chat_outcome'] = dict(outcome)
        with self.assertRaises(B.ChatEditProposedSize) as caught:
            B.admit_bound_chat_edit_candidate(ws, [{'text': 'كبّر مطبخ الدور الأول إلى 6 × 4 م'}],
                                              expected_head=first.id, candidate=reply)
        self.assertTrue(str(caught.exception).startswith('مقاس مقترح لـ«مطبخ الأول»: 4.8 × 3.8 م'))
        self.assertEqual(ws.head, first.id, 'nothing saved before the owner takes it')

    def test_a_reply_that_reached_the_size_asked_is_an_ordinary_edit(self):
        before = small_house()
        after = copy.deepcopy(before)
        room(after, 'a')['rect'] = [0, 0, 9.2, 9.2]
        self.assertIsNone(B.proposed_size(before, after, {'room_id': 'a', 'requested': [9, 9]}))
        self.assertIsNone(B.proposed_size(before, before, {'room_id': 'a', 'requested': [10, 9]}), 'no larger: none')


if __name__ == '__main__':
    unittest.main(verbosity=2)
