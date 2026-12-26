# -*- coding: utf-8 -*-
"""The review's two questions about the street, answered with one press (26 December 2026).

«هل الدور الأول على شارع؟» and «أي الدورين على مستوى الشارع؟» stop the approval, and only the customer
knows. Until then he could answer only by a written edit: a paid request to the AI, to answer our own
question. The button under the note, and a written text that is only the answer, now save a new version of
the same plan in which the answer alone is kept, free, and reviewed again. Synthetic buildings; no provider call.
"""
import ast
import asyncio
import contextlib
import copy
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests' / 'remediation')]

import acs_plot_rules as P                                                          # noqa: E402
import acs_workspace_http as H                                                      # noqa: E402
import acs_workspace_service as S                                                   # noqa: E402
from acs_plan_review import PlanError                                               # noqa: E402
from acs_plan_store import SQLitePlanStore                                          # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter                              # noqa: E402
from review_plans import door, flats, house, review, rooms                          # noqa: E402
from acs_residential_access import entered_index                                  # noqa: E402
from test_way_in_and_falls import FALL, on_a_slope, shut, two_entrances             # noqa: E402

PROJECT, ACTOR, JOB = (str(uuid.UUID(int=n)) for n in (1, 2, 3))
UPPER, STOREY = 'upper_street', 'street_storey'
BRIEF = 'فيلا دورين'


def three_storeys(first=(), second=()):
    """Three storeys and no street door below; ``first`` and ``second``: the outside doors of each storey over it,
    by room (the hall's to the north, a bedroom's to the west)."""
    model = shut(house())
    plain = model['floors'].pop('upper')
    for template, doors in (('upper', first), ('second', second)):
        model['floors'][template] = copy.deepcopy(plain)
        for rid in doors:
            r = rooms(model, template)[rid]
            r['doors'].append(dict(door('N', 1.5, 1.2) if rid == 'land' else door('W', 7), id=template + rid))
            r['windows'] = [w for w in r['windows'] if rid != 'land']
    model['levels'].append(dict(model['levels'][1], id='L2', index=2, template='second', elevation=6.4, name='الدور الثاني'))
    return model


ASKED = {UPPER: dict(plan=two_entrances, level=1, label='نعم، الدور الأول على شارع', words='الدور الأول على الشارع العلوي',
                     names=['الدور الأرضي', 'الدور الأول (على الشارع العلوي)'], change='ارسم خلف باب «المدخل العلوي»'),
         STOREY: dict(plan=on_a_slope, level=1, label='الدور الأول هو الذي على مستوى الشارع',
                      words='الدور الأرضي تحت مستوى الشارع، والمدخل من الدور الأول',
                      names=['الدور الأرضي (تحت مستوى الشارع)', 'الدور الأول'], change='أضف باب المدخل')}


def questions(findings):
    return [f['answer'] for f in findings if f.get('answer')]


def refuse_paid(*args, **kwargs):
    raise AssertionError('a paid request was made')


class NoRequest:
    run = refuse_paid


def identified(plan):
    """``plan`` with an id on each opening, as a saved version has it."""
    openings = [o for f in plan['floors'].values() for r in f['rooms'] for o in r.get('doors', []) + r.get('windows', [])]
    for n, opening in enumerate(openings):
        opening.setdefault('id', 'o%d' % n)
    return plan


def seed(store, project, actor, plan, brief=BRIEF, lock=None):
    ws = S.workspace(store, project, actor)
    first = ws.propose(identified(plan), brief=brief, expected_head=None, note='V1', requirements=[
        {'id': 'r1', 'metric': 'level_count', 'expected': len(plan['levels']), 'source': 'inferred', 'confirmed': True}])
    store.save_revision(project, actor_id=actor, revision=first, expected_head=None)
    if lock:
        locked = ws.set_room_lock(lock, locked=True, expected_head=first.id)
        store.save_revision(project, actor_id=actor, revision=locked, expected_head=first.id)
        first = locked
    return first.id


@contextlib.contextmanager
def saved(plan, lock=None):
    """(the store that holds ``plan`` as its one version, that version's id), where any request to the AI fails."""
    with tempfile.TemporaryDirectory() as directory, patch('acs_understand.call_llm', refuse_paid), \
            patch('acs_generation_job.default_runner', NoRequest):
        db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        yield store, seed(store, PROJECT, ACTOR, plan, lock=lock)


def press(store, head, question, level):
    return S.street_answer(store, PROJECT, ACTOR, {'action': 'street_answer', 'expected_head': head,
                                                   'question': question, 'level_index': level})


def write(store, head, *texts):
    return S.chat_and_save(store, PROJECT, ACTOR, {
        'action': 'chat_edit', 'job_id': JOB, 'expected_head': head, 'notes': [{'text': t} for t in texts],
        'confirmed': True, 'max_provider_calls': 3})


class TheButton(unittest.TestCase):

    def test_the_answer_alone_is_saved_free_and_the_plan_can_be_approved(self):
        for question, case in ASKED.items():
            with self.subTest(question=question), saved(case['plan']()) as (store, first):
                before = S.view(store, PROJECT, ACTOR)
                self.assertFalse(before['authority']['can_approve_concept'])
                self.assertEqual([(a['question'], a['level_index'], a['label']) for a in questions(before['review_findings'])],
                                 [(question, case['level'], case['label'])])
                done = press(store, first, question, case['level'])
                after, ws = S.view(store, PROJECT, ACTOR), S.workspace(store, PROJECT, ACTOR)
                self.assertEqual((after['head'], after['revision_id']), (done['revision_id'],) * 2)
                self.assertNotEqual(done['revision_id'], first)
                self.assertEqual(questions(after['review_findings']), [], 'the question is settled')
                self.assertTrue(after['authority']['can_approve_concept'])
                # Only the answer: the names of the storeys, and the line that says it.
                old, new = ws.get(first).model, ws.get(done['revision_id']).model
                self.assertEqual([l['name'] for l in new['levels']], case['names'])
                self.assertEqual(new['floors'], old['floors'], 'no room, door or size changes')
                self.assertEqual([dict(l, name='') for l in new['levels']], [dict(l, name='') for l in old['levels']])
                self.assertEqual([l['name'] for l in old['levels']], ['الدور الأرضي', 'الدور الأول'], 'the version before is kept')
                line, = done['edit_notes']
                self.assertTrue(line.startswith('سجّلنا جوابك في اسم الدور: أصبح «') and line.endswith('الخارجي مدخلًا من الشارع.'), line)
                self.assertIn(line, new['meta']['assumptions'])
                self.assertNotIn('edit_warnings', done)
                self.assertEqual([(r['step'], r['status'], r['text']) for r in new['meta']['repairs']], [('answer', 'applied', line)])
                self.assertEqual([r['text'] for r in after['repairs']['applied']] if isinstance(after['repairs'], dict)
                                 else [r['text'] for r in after['repairs']], [line], 'his record shows it')
                self.assertNotRegex(line, r'[A-Za-z]')
                approval = ws.approve(done['revision_id'], expected_head=done['revision_id'], actor_label=ACTOR,
                                      confirmed=True, acknowledge_concept_only=True)
                self.assertTrue(approval)

    def test_refused_on_an_old_version_and_where_nothing_asks(self):
        for question, case in ASKED.items():
            other = next(q for q in ASKED if q != question)
            with self.subTest(question=question), saved(case['plan']()) as (store, first):
                def code(head, asked, level):
                    with self.assertRaises(PlanError) as refused:
                        press(store, head, asked, level)
                    self.assertRegex(str(refused.exception), '[ء-ي]')
                    self.assertNotRegex(str(refused.exception), '[A-Za-z]')
                    return refused.exception.code
                for asked, level in ((other, 1), (question, 0), (question, True), (question, '1'), (question, None), (None, 1), ([], 1)):
                    self.assertEqual(code(first, asked, level), 'REVIEW_QUESTION_NOT_FOUND')
                self.assertEqual(code(None, question, 1), 'STALE_REVISION')
                with self.assertRaises(PlanError):
                    S.street_answer(store, PROJECT, ACTOR, {'action': 'street_answer', 'expected_head': first, 'question': question,
                                                            'level_index': 1, 'words': 'نعم'})
                self.assertEqual(S.view(store, PROJECT, ACTOR)['head'], first, 'nothing was saved')
                done = press(store, first, question, 1)['revision_id']
                self.assertEqual(code(first, question, 1), 'STALE_REVISION')
                self.assertEqual(code(done, question, 1), 'REVIEW_QUESTION_NOT_FOUND', 'answered once')
                self.assertEqual(S.view(store, PROJECT, ACTOR)['head'], done)

    def test_the_locked_rooms_stay_locked_and_as_they_are(self):
        for question, case in ASKED.items():
            for lock in (('ground', 'kitchen'), ('upper', 'bed1')):
                with self.subTest(question=question, lock=lock), saved(case['plan'](), lock=lock) as (store, first):
                    done = press(store, first, question, 1)['revision_id']
                    ws = S.workspace(store, PROJECT, ACTOR)
                    self.assertEqual({tuple(r) for r in ws.get(done).locked_rooms}, {lock})
                    self.assertEqual(ws.get(done).model['floors'], ws.get(first).model['floors'])

    def test_the_storey_he_named_is_the_one_he_comes_in_by(self):
        """Every storey under it is named, and a bedroom's stray door on one of them does not take its place."""
        under, plain = ' (تحت مستوى الشارع)', ['الدور الأرضي', 'الدور الأول', 'الدور الثاني']
        for first, second, level in ((('land',), (), 1), ((), ('land',), 2), (('bed1',), ('land',), 2), (('land',), ('bed1',), 1)):
            with self.subTest(first=first, second=second), saved(three_storeys(first, second)) as (store, head):
                asked, = questions(S.view(store, PROJECT, ACTOR)['review_findings'])
                self.assertEqual((asked['question'], asked['level_index']), (STOREY, level))
                done = press(store, head, STOREY, level)
                model = S.workspace(store, PROJECT, ACTOR).get(done['revision_id']).model
                self.assertEqual([l['name'] for l in model['levels']], [n + under if i < level else n for i, n in enumerate(plain)])
                self.assertEqual(entered_index(model, model['levels']), level)
                self.assertIn('وعددنا باب ' + plain[level] + ' الخارجي مدخلًا من الشارع.', done['edit_notes'][0])
                after = S.view(store, PROJECT, ACTOR)['review_findings']
                self.assertEqual(questions(after), [])
                self.assertNotIn('NO_EXTERIOR_DOOR', [f['code'] for f in after])
                # A door onto the air on a storey that is not the street's is still told.
                self.assertEqual([f['code'] for f in after if f.get('severity') != 'advisory' and f['code'] == FALL],
                                 [FALL] if 'bed1' in first + second else [])


class TheWrittenAnswer(unittest.TestCase):

    def test_a_text_that_is_only_the_answer_does_what_the_button_does_with_no_request(self):
        for question, texts in ((UPPER, ('نعم', 'نعم.', ASKED[UPPER]['words'])), (STOREY, (ASKED[STOREY]['words'],))):
            with saved(ASKED[question]['plan']()) as (store, first):
                pressed = press(store, first, question, 1)['revision_id']
                button = S.workspace(store, PROJECT, ACTOR).get(pressed).model
            for text in texts:
                with self.subTest(text=text), saved(ASKED[question]['plan']()) as (store, first):
                    rid = write(store, first, text)
                    ws = S.workspace(store, PROJECT, ACTOR)
                    self.assertEqual((ws.head, ws.get(rid).model), (rid, button))
                    self.assertEqual(S.saved_by(ws, JOB), rid, 'the page finds the version of its own edit')
                    with self.assertRaises(PlanError) as late:
                        write(store, first, text)
                    self.assertEqual(late.exception.code, 'STALE_REVISION')

    def test_the_note_gives_the_words_that_are_the_answer(self):
        for question, case in ASKED.items():
            issue, = [i for i in review(case['plan'](), brief=BRIEF)['issues'] if i.get('answer')]
            self.assertEqual(issue['answer']['words'], case['words'])
            self.assertIn('«' + case['words'] + '»', issue['message'])

    def test_a_text_that_asks_for_more_is_still_an_edit(self):
        """The second question is answered by the note's own words alone: «نعم» does not say which storey."""
        for question, text in ((UPPER, 'لا'), (UPPER, ASKED[UPPER]['words'] + '. أضف بلكونة'), (UPPER, ASKED[UPPER]['words'] + '؟'),
                               (STOREY, 'نعم'), (STOREY, 'لا'), (STOREY, ASKED[STOREY]['words'] + ' وأضف بلكونة'),
                               (STOREY, ASKED[STOREY]['words'] + '؟')):
            with self.subTest(text=text), saved(ASKED[question]['plan']()) as (store, first):
                with self.assertRaisesRegex(AssertionError, 'a paid request was made'):
                    write(store, first, text)
                self.assertEqual(S.view(store, PROJECT, ACTOR)['head'], first)

    def test_a_reply_that_settled_it_already_is_left_as_it_is(self):
        """A paid reply that came late, with the storeys named or numbered its own way: nothing is named over it."""
        words, plan = ASKED[STOREY]['words'], on_a_slope()
        reply = copy.deepcopy(plan)
        self.assertTrue(P.take_street_answer(plan, reply, words, BRIEF))
        once = copy.deepcopy(reply)
        self.assertFalse(P.take_street_answer(plan, reply, words, BRIEF))
        self.assertEqual(reply, once)


class TheAction(unittest.IsolatedAsyncioTestCase):

    async def test_the_workspace_route_saves_it(self):
        async def fallback(*args):
            raise AssertionError('unexpected fallback')

        async def authorize(scope, send):
            scope['state']['authenticated_user_id'] = ACTOR
            return True

        async def call(payload):
            events, middleware = [], H.WorkspaceMiddleware(fallback)
            scope = {'type': 'http', 'path': '/v1/projects/' + PROJECT + '/workspace', 'method': 'POST', 'headers': [],
                     'state': {}, 'client': ('127.0.0.1', 1)}

            async def receive():
                return {'type': 'http.request', 'body': json.dumps(payload).encode(), 'more_body': False}

            async def send(message):
                events.append(message)
            await middleware(scope, receive, send)
            return events[0]['status'], json.loads(events[1]['body'])

        for question, case in ASKED.items():
            with self.subTest(question=question), saved(case['plan']()) as (store, first), \
                    patch.object(H.AUTH, 'authorize_asgi', authorize), \
                    patch.object(H.SESSION, 'authenticated_supabase_plan_store', return_value=store):
                body = {'action': 'street_answer', 'expected_head': first, 'question': question, 'level_index': 1}
                status, data = await call(body)
                self.assertEqual(status, 200, data)
                self.assertEqual(data['head'], data['revision_id'])
                self.assertNotEqual(data['head'], first)
                self.assertTrue(data['edit_notes'])
                status, refused = await call(body)
                self.assertEqual((status, refused['error']['code']), (409, 'STALE_REVISION'), refused)
                self.assertRegex(json.dumps(refused, ensure_ascii=False), 'افتح آخر نسخة')


class EveryQuestionHasItsButton(unittest.TestCase):

    def test_every_note_that_asks_carries_its_answer(self):
        """A note marked ``asks`` with no ``answer`` is a question the page has no button for."""
        plans = [two_entrances(), on_a_slope(), three_storeys(('land',)), three_storeys((), ('land',)), on_a_slope(plan=flats, upper='u_lobby', side='S', at=1.5)]
        seen = set()
        for plan in plans:
            for issue in review(plan, brief=BRIEF)['issues']:
                self.assertEqual(issue.get('asks') is True, isinstance(issue.get('answer'), dict), issue)
                if not issue.get('asks'):
                    continue
                answer = issue['answer']
                seen.add(answer['question'])
                self.assertEqual(set(answer), {'question', 'level_index', 'label', 'words', 'change'})
                for part in ('label', 'words', 'change'):
                    self.assertNotRegex(answer[part], r'[A-Za-z؟?]', part)
                self.assertIn('زر جوابك', issue['message'])
                self.assertLessEqual(len(issue['message']), 400, 'the job card shows the whole of it')
                kept = copy.deepcopy(plan)
                self.assertTrue(P.take_street_answer(plan, kept, answer['words'], BRIEF))
                self.assertNotIn(answer, [i.get('answer') for i in review(kept, brief=BRIEF)['issues']], 'pressed, and settled')
        self.assertEqual(seen, set(ASKED), 'both questions were asked here')

    def test_no_module_marks_a_question_without_its_answer(self):
        marked = 0
        for path in sorted(ROOT.glob('*.py')):
            source = path.read_text(encoding='utf-8')
            if "'asks'" not in source and '"asks"' not in source:
                continue
            for node in ast.walk(ast.parse(source)):
                keys = [k.value for k in node.keys if isinstance(k, ast.Constant)] if isinstance(node, ast.Dict) else []
                if 'asks' in keys and path.name != 'acs_workspace_service.py':     # there: the job card's own mark
                    marked += 1
                    self.assertIn('answer', keys, '%s:%d' % (path.name, node.lineno))
        self.assertEqual(marked, 2, 'the two questions of the review')

    def test_only_one_place_names_the_storeys(self):
        """The answer is kept by acs_plot_rules.take_street_answer alone: a copy of what it writes is a second owner."""
        for words in ("' (على الشارع العلوي)'", "' (تحت مستوى الشارع)'", 'سجّلنا جوابك'):
            held = [p.name for p in sorted(ROOT.glob('*.py')) if words in p.read_text(encoding='utf-8')]
            self.assertEqual(held, ['acs_plot_rules.py'], words)

    def test_a_question_is_not_a_yes_and_a_forgotten_door_is_still_corrected(self):
        """What a job says of its draft and what a paid design is corrected for stay as they were."""
        for question, case in ASKED.items():
            with self.subTest(question=question), saved(case['plan']()) as (store, first):
                ws = S.workspace(store, PROJECT, ACTOR)
                revision, report = ws.get(first), ws.review(first)
                every = S.blocking_list(revision, report, every=True)
                self.assertEqual([(b.get('decision'), b.get('asks')) for b in every], [(True, True)])
                self.assertFalse(S.only_decisions(every))
                self.assertEqual(H.blocking_of({'blocking': every}), [{k: b[k] for k in ('code', 'message', 'decision')} for b in every])
                sent = S.correctable(revision, report)
                self.assertEqual(len(sent), 1 if question == STOREY else 0)
                for item in sent:
                    self.assertTrue(item['message'].startswith('في الدور الأرضي: أضف باب المدخل'), item)

    def test_the_written_edit_is_sent_the_change_and_not_the_question(self):
        for question, case in ASKED.items():
            answer, = questions(review(case['plan'](), brief=BRIEF)['issues'])
            self.assertIn(case['change'], answer['change'])
            self.assertNotRegex(answer['change'], r'[؟?]|على شارع|مستوى الشارع|زر')


if __name__ == '__main__':
    unittest.main()
