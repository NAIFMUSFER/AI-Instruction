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
from review_plans import building, door, flats, house, review, room, rooms          # noqa: E402
from acs_residential_access import entered_index, exterior_runs                     # noqa: E402
from test_way_in_and_falls import FALL, STREET, on_a_slope, shut, two_entrances             # noqa: E402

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


def flats_with_doors(*own, landing=None):
    """Two flats a storey and no street door below. ``own``: the rooms upstairs with a door to the outside, as (room,
    side, the role it is given or None). ``landing``: the role of the common hall upstairs."""
    model = shut(flats())
    upper = rooms(model, 'upper')
    for rid, side, role in own:
        r = upper[rid]
        lo, hi = next(run for run in exterior_runs(r, model['floors']['upper']['rooms'], side) if run[1] - run[0] >= 1.4)
        r['doors'].append(dict(door(side, (lo + hi) / 2 - r['rect'][side in 'EW'], 1.2), id='own_' + rid))
        r['windows'] = [w for w in r['windows'] if w['edge'] != side]
        if role:
            r.update(role=role, name={'living': 'الصالة العلوية', 'majlis': 'المجلس'}[role])
    if landing:
        upper['u_lobby']['role'] = landing
    return model


def over_a_garden(role, name, walls='full', joined=True, gate=True):
    """The house with no street door below; upstairs a walled space with a gate stands before the hall."""
    model = shut(house())
    for floor in model['floors'].values():
        for r in floor['rooms']:
            r['rect'][1] += 4
    model['site']['d'] = 20
    hall = rooms(model, 'upper')['land']
    hall['windows'] = []
    hall['doors'] += [dict(door('N', 1.5, 1.2), id='way')] if joined else []
    model['floors']['upper']['rooms'].append(room(
        'front', role, [5, 0, 3, 4], *([dict(door('N', 1.5, 1.2), id='gate')] if gate else []), name=name, walls=walls))
    return model


def needed_door():
    """The hall upstairs whose one door is the one onto the air: without it the hall has none at all."""
    plan = two_entrances('corridor', 'الموزع')
    rooms(plan, 'upper')['bed1'].update(role='lobby', name='بهو العائلة', doors=[dict(door('W', 7), id='only')])
    for r in plan['floors']['upper']['rooms']:
        r['doors'] = [d for d in r['doors'] if d.get('id') != 'up' and (r['id'], d['edge']) != ('land', 'W')]
    return plan


def after(plan, words=None, brief=BRIEF):
    """The review of ``plan`` with the answer of its one question kept."""
    asked, = questions(review(plan, brief=brief)['issues'])
    kept = copy.deepcopy(plan)
    assert P.take_street_answer(plan, kept, words or asked['words'], brief)
    return kept, review(kept, brief=brief)


ASKED = {UPPER: dict(plan=two_entrances, level=1, label='نعم، الدور الأول على شارع', words='نعم، الدور الأول على شارع',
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


def counted(expected, metric='level_count', **more):
    """A count the customer confirmed, as the page stores it."""
    return dict({'id': 'r-%s-%s' % (metric, more.get('role')), 'metric': metric, 'expected': expected,
                 'source': 'inferred', 'confirmed': True}, **more)


def seed(store, project, actor, plan, brief=BRIEF, lock=None, needs=()):
    ws = S.workspace(store, project, actor)
    first = ws.propose(identified(plan), brief=brief, expected_head=None, note='V1',
                       requirements=[counted(len(plan['levels'])), *needs])
    store.save_revision(project, actor_id=actor, revision=first, expected_head=None)
    if lock:
        locked = ws.set_room_lock(lock, locked=True, expected_head=first.id)
        store.save_revision(project, actor_id=actor, revision=locked, expected_head=first.id)
        first = locked
    return first.id


@contextlib.contextmanager
def saved(plan, lock=None, **how):
    """(the store that holds ``plan`` as its one version, that version's id), where any request to the AI fails."""
    with tempfile.TemporaryDirectory() as directory, patch('acs_understand.call_llm', refuse_paid), \
            patch('acs_generation_job.default_runner', NoRequest):
        db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        yield store, seed(store, PROJECT, ACTOR, plan, lock=lock, **how)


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
                # «صُحّح: سجّلنا جوابك…» under «تصحيحات ACS المجانية» told him that his own answer was a repair of ours.
                self.assertEqual((new['meta'].get('repairs'), after['repairs']), (None, []), 'no repair of ACS')
                self.assertEqual(after['history'][-1]['note'], 'جواب المالك: ' + case['label'])
                self.assertNotRegex(line, r'[A-Za-z]')
                approval = ws.approve(done['revision_id'], expected_head=done['revision_id'], actor_label=ACTOR,
                                      confirmed=True, acknowledge_concept_only=True)
                self.assertTrue(approval)

    def test_the_version_that_keeps_the_answer_is_the_same_design(self):
        """The page calls a designer's files «قبل تعديلاتك» where the version's plan is another one (plan_version). It
        told him so after the answer that promised him «بالتصميم نفسه». Names left out, a repair of ACS's and another
        note of the plan are no reason either; a change to a room is."""
        for question, case in ASKED.items():
            for bare in (False, True):
                plan = case['plan']()
                plan.setdefault('meta', {}).update(repairs=[{'code': 'X', 'text': 'وسّعنا الباب.'}], assumptions=['ارتفاع الدور 3.2 م.'])
                for level in plan['levels'] if bare else ():
                    level.pop('name', None)
                with self.subTest(question=question, bare=bare), saved(plan) as (store, first):
                    was = S.workspace(store, PROJECT, ACTOR).get(first).model
                    done = press(store, first, question, case['level'])['revision_id']
                    ws = S.workspace(store, PROJECT, ACTOR)
                    self.assertEqual([r['plan_version'] for r in ws.history()], [1, 1])
                    moved = ws.get(done).model
                    room = next(iter(moved['floors'].values()))['rooms'][0]
                    room['name'] = str(room.get('name') or '') + ' الجديدة'
                    ws.propose(moved, expected_head=done, brief=ws.get(done).brief,
                               requirements=json.loads(ws.get(done).requirements_json), note='x')
                    ws.propose(was, expected_head=ws.head, brief=ws.get(done).brief,
                               requirements=json.loads(ws.get(done).requirements_json), note='x')
                    self.assertEqual([r['plan_version'] for r in ws.history()], [1, 1, 3, 1])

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
                # A door onto the air on a storey that is not the street's is closed free, and said.
                self.assertNotIn(FALL, [f['code'] for f in after if f.get('severity') != 'advisory'])
                stray = ['أُزيل باب على الجدار الغربي لـ«غرفة نوم 1» في ' + plain[1 if 'bed1' in first else 2] +
                         (under if 'bed1' in first and level > 1 else '') + '.'] if 'bed1' in first + second else []
                self.assertEqual(([r['text'] for r in S.view(store, PROJECT, ACTOR)['repairs']], done['edit_notes'][1:]), (stray, stray))


class TheAnswerLeadsSomewhere(unittest.TestCase):
    """The checker of this repair, 26 December 2026: the free answer was saved and the same question came back with the
    same button, whose second press was refused: where the flats upstairs have doors of their own, and where the way in
    from the upper street goes through a garden, a terrace or a balcony with a gate."""

    COUNTED = 'الخارجي مدخلًا من الشارع'

    def test_flats_with_doors_of_their_own_are_asked_once(self):
        """Whatever room of an upper flat has the door, he is then told what the storey he named lacks: a door of the
        common hall. He is not asked again, and is not told that a door the review does not count is the entrance."""
        halls = [('u_a_hall', 'S', None), ('u_b_hall', 'S', None)]
        living = [('u_%s_%s' % (u, part), side, None if part == 'living' else 'living')
                  for u, side in (('a', 'W'), ('b', 'E')) for part in ('living', 'bed', 'kitchen')]
        for own in [[one] for one in (*halls, *living, ('u_stair', 'N', None), ('u_a_kitchen', 'S', 'majlis'))] + [halls, living]:
            with self.subTest(own=own):
                plan = flats_with_doors(*own)
                kept, report = after(plan)
                self.assertEqual(questions(report['issues']), [])
                missing, = [i for i in report['issues'] if 'وهو مدخل المبنى' in i['message']]
                self.assertEqual(missing['room_ref'], ['upper', 'u_lobby'])
                self.assertNotRegex(missing['message'], '[؟?]')
                self.assertIn('الدور الأول', missing['message'])
                self.assertIn('الجنوبي', missing['message'], 'the wall that takes the door')
                self.assertNotIn(self.COUNTED, kept['meta']['assumptions'][-1])
        with saved(flats_with_doors(*halls)) as (store, first):
            done = press(store, first, STOREY, 1)
            view = S.view(store, PROJECT, ACTOR)
            self.assertEqual(questions(view['review_findings']), [])
            self.assertFalse(view['authority']['can_approve_concept'])
            warning, = done['edit_warnings']
            self.assertTrue(warning.endswith(' م.'), 'what is still missing is told whole with the version')

    def test_the_landing_upstairs_is_the_entrance_whatever_its_use_is_called(self):
        """The common hall of an upper storey is drawn as a corridor: with its door on the street it lets people in."""
        for landing in ('lobby', 'corridor', 'landing', 'hall'):
            with self.subTest(landing=landing):
                kept, report = after(flats_with_doors(('u_lobby', 'S', None), landing=landing))
                self.assertEqual([i['message'] for i in report['issues']], [])
                self.assertTrue(report['can_approve'])
                self.assertIn(self.COUNTED, kept['meta']['assumptions'][-1])

    def test_a_gate_of_the_space_before_the_hall_is_the_way_in(self):
        for role, name in (('garden', 'الحديقة الأمامية'), ('terrace', 'التراس الأمامي'), ('patio', 'جلسة خارجية'), ('balcony', 'الشرفة'),
                           ('yard', 'الفناء الأمامي')):
            for walls in ('full', ['N', 'S', 'W']):
                with self.subTest(role=role, walls=walls), saved(over_a_garden(role, name, walls)) as (store, first):
                    asked, = questions(S.view(store, PROJECT, ACTOR)['review_findings'])
                    self.assertEqual((asked['question'], asked['level_index']), (STOREY, 1))
                    done = press(store, first, STOREY, 1)
                    view = S.view(store, PROJECT, ACTOR)
                    self.assertEqual(questions(view['review_findings']), [])
                    self.assertTrue(view['authority']['can_approve_concept'], [f['message'] for f in view['review_findings']])
                    self.assertIn(self.COUNTED, done['edit_notes'][0])

    def test_he_is_asked_only_what_his_answer_settles(self):
        """A gate of a garden no door of the house opens onto, and a door onto a space with no floor, let nobody in
        whichever storey meets the street: the note asks for the door, and has no button."""
        for plan in (over_a_garden('garden', 'الحديقة الأمامية', joined=False), over_a_garden('courtyard', 'الحوش')):
            report = review(plan, brief=BRIEF)
            self.assertEqual(questions(report['issues']), [])
            way, = [i for i in report['issues'] if i['code'] == 'NO_EXTERIOR_DOOR']
            self.assertNotIn('؟', way['message'])
            self.assertIn('أضف باب المدخل', way['message'])

    def test_the_other_doors_of_the_storey_he_names_are_told(self):
        """He said which storey meets the street, not that all of its sides do: the door of the bathroom over the
        storey below passed without a word. The entrance is told as an assumption about the ground, and every door on
        another side beside it; neither stops the approval."""
        def told(plan, brief=BRIEF):
            notes = review(plan, brief=brief)['advisories']
            return [(i['code'], i['room_ref']) for i in notes if i['code'] in (STREET, FALL)
                    and 'تأكد من مناسيب الأرض' in i['message']]
        plan = on_a_slope()
        for rid, side, at in (('bath_u', 'E', 1), ('bed1', 'W', 7), ('bed2', 'N', 3)):
            rooms(plan, 'upper')[rid]['doors'].append(dict(door(side, at), id='own_' + rid))
        self.assertEqual(told(plan), [], 'nothing is told while it is asked')
        kept, report = after(plan)
        self.assertTrue(report['can_approve'], [i['message'] for i in report['issues']])
        others = [(FALL, ['upper', 'bath_u']), (FALL, ['upper', 'bed1'])]
        self.assertEqual(sorted(told(kept)), sorted([(STREET, ['upper', 'land']), *others]))
        self.assertEqual(sorted(told(kept, 'فيلا دورين على أرض منحدرة')), sorted([(STREET, ['upper', 'land']), *others]), 'each door once')
        ground = on_a_slope()
        for level, name in zip(ground['levels'], ('التسوية', 'الدور الأرضي')):
            level['name'] = name
        self.assertEqual(told(ground), [], 'the storey called the ground floor is at the ground')

    def test_nobody_comes_in_over_the_edge_of_a_balcony(self):
        """A storey over others, said to be under the street, with a balcony and no gate, is still told it has no way in."""
        plan = over_a_garden('balcony', 'الشرفة', walls='none', gate=False)
        plan['levels'][0]['name'] = 'بيسمنت'
        self.assertEqual(entered_index(plan, plan['levels']), 0)
        self.assertIn('NO_EXTERIOR_DOOR', [i['code'] for i in review(plan, brief=BRIEF)['issues']])


def hall_under_the_street():
    """An events hall of 168 m² with one door, on the storey under the one people come in by."""
    window_w = dict(edge='W', offset=7, width=3, height=1.2, sill=.9)
    plan = building([
        (0, 'ground', [room('lobby', 'lobby', [12, 0, 4, 5], door('S', 2), door('W', 2.5), name='البهو', windows=[dict(window_w, edge='E', offset=2.5, width=1.2)]),
                       room('events', 'hall', [0, 0, 12, 14], door('E', 2.5), name='قاعة المناسبات', windows=[window_w]),
                       room('stair_g', 'stairs', [12, 5, 4, 6], door('N', 2), name='الدرج', core_id='s1')]),
        (1, 'upper', [room('entry', 'lobby', [12, 0, 4, 5], door('N', 2, 1.8), door('S', 2), door('W', 2.5), name='بهو المدخل'),
                      room('office', 'office', [0, 0, 12, 5], door('E', 2.5), name='مكتب مفتوح', windows=[dict(window_w, offset=2.5, width=2)]),
                      room('stair_u', 'stairs', [12, 5, 4, 6], door('N', 2), name='الدرج', core_id='s1')])])
    plan['meta']['type'] = 'commercial'
    return plan


class TheAnswerSettlesTheStreetAlone(unittest.TestCase):
    """The independent checker, 26 December 2026. The answer moves the street up a storey, and what stands under it is
    the same building: a crowded hall there still needs its second way out, and a villa is not told that its guests
    have no bathroom on «الدور الأرضي», where the bathroom is."""

    def told(self, store, code):
        return [f for f in S.view(store, PROJECT, ACTOR)['review_findings'] if f['code'] == code]

    def test_a_crowded_hall_with_one_way_out_is_still_blocked_under_the_street(self):
        brief = 'مبنى تجاري من دورين فيه قاعة مناسبات على أرض منحدرة'
        with saved(hall_under_the_street(), brief=brief) as (store, first):
            before, = self.told(store, 'ROOM_EXITS')
            self.assertIn('«قاعة المناسبات» في الدور الأرضي', before['message'])
            press(store, first, STOREY, 1)
            view = S.view(store, PROJECT, ACTOR)
            self.assertEqual(questions(view['review_findings']), [], 'the question is settled')
            kept, = self.told(store, 'ROOM_EXITS')
            self.assertNotEqual(kept.get('severity'), 'advisory')
            self.assertIn('«قاعة المناسبات» في الدور الأرضي (تحت مستوى الشارع)', kept['message'], 'the storey by its new name')
            self.assertEqual(kept['message'].replace(' (تحت مستوى الشارع)', ''), before['message'], 'its doors did not change')
            self.assertFalse(view['authority']['can_approve_concept'])
        plan, report = after(hall_under_the_street(), brief=brief)
        self.assertIn('ROOM_EXITS', [i['code'] for i in report['issues']])
        rooms(plan, 'ground')['events']['doors'].append(door('W', 12))
        self.assertNotIn('ROOM_EXITS', [i['code'] for i in review(plan, brief=brief)['issues']], 'the second door it asks for')

    def test_a_guest_bathroom_under_the_street_does_not_stop_the_villa(self):
        """With the counts the villa form confirms, and with a brief that asks for the guests' bathroom."""
        def villa():
            plan = on_a_slope()
            bed = rooms(plan, 'upper')['bed1']
            glass = dict(bed['windows'][0], offset=2.0)
            bed.update(rect=[0, 0, 5, 5], windows=[glass])
            plan['floors']['upper']['rooms'].append(room('own_bath', 'bathroom', [0, 5, 5, 4], door('N', 2.5), name='حمام غرفة نوم 1',
                                                         windows=[dict(glass, width=.6)]))
            return plan
        form = (counted(2, 'room_count', role='bedroom'), counted(3, 'room_count', role='bathroom'))
        for plan, how in ((villa(), dict(needs=form)), (on_a_slope(), dict(brief='فيلا دورين مع دورة مياه للضيوف'))):
            with self.subTest(how=how), saved(plan, **how) as (store, first):
                self.assertEqual(self.told(store, 'VILLA_GUEST_WC_MISSING'), [], 'the guests have one before the answer')
                done = press(store, first, STOREY, 1)
                self.assertNotIn('edit_warnings', done)
                view = S.view(store, PROJECT, ACTOR)
                self.assertTrue(view['authority']['can_approve_concept'],
                                [f['message'] for f in view['review_findings'] if f.get('severity') != 'advisory'])
                note, = self.told(store, 'VILLA_GUEST_WC_MISSING')
                self.assertEqual(note.get('severity'), 'advisory')
                self.assertIn('لا توجد دورة مياه للضيوف في الدور الأول (', note['message'], 'the storey that was read')
                self.assertIn('«الحمام» في الدور الأرضي (تحت مستوى الشارع)', note['message'], 'and where the bathroom is')
                self.assertNotRegex(note['message'], r'الدور الأرضي(?! \(تحت)')

    def test_a_villa_with_no_bathroom_for_guests_on_either_storey_still_asks_him_about_it(self):
        plan = on_a_slope()
        rooms(plan, 'ground')['bath'].update(role='storage', name='المخزن')
        with saved(plan, brief='فيلا دورين مع دورة مياه للضيوف') as (store, first):
            before, = self.told(store, 'VILLA_GUEST_WC_MISSING')
            self.assertIn('في الدور الأرضي (', before['message'])
            press(store, first, STOREY, 1)
            note, = self.told(store, 'VILLA_GUEST_WC_MISSING')
            self.assertNotEqual(note.get('severity'), 'advisory')
            self.assertIn('في الدور الأول (', note['message'])
            # It is read in his words, so the plan is approved only by accepting this line.
            shown = S.view(store, PROJECT, ACTOR)
            line, = [d for d in shown['differences'] if d['code'] == 'VILLA_GUEST_WC_MISSING']
            ws = S.workspace(store, PROJECT, ACTOR)
            approve = lambda *keys: ws.approve(ws.head, expected_head=ws.head, actor_label=ACTOR, confirmed=True,
                                               acknowledge_concept_only=True, acknowledge_unmet=keys)
            others = [d['key'] for d in shown['differences'] if d is not line]
            with self.assertRaises(PlanError) as unmet:
                approve(*others)
            self.assertEqual(unmet.exception.code, 'UNMET_ACKNOWLEDGEMENT_REQUIRED')
            self.assertTrue(approve(line['key'], *others).accepted)

    def test_the_notes_about_the_grandparents_name_the_storey_that_was_read(self):
        """Their room is looked for on the storey entered from the street, which is «الدور الأول» after the answer."""
        brief = 'فيلا دورين\nإقامة الأجداد: غرفة في الدور الأرضي قرب حمام مهيأ مع وصول دون درجات.'
        for where, name, words in (('upper', None, 'غرفة نوم للأجداد في الدور الأول.'),
                                   ('ground', 'غرفة نوم الأجداد', 'تقع خارج الدور الأول. انقلها إلى الدور الأول')):
            plan = on_a_slope()
            if name:
                rooms(plan, where)['living'].update(role='bedroom', name=name)
            _, report = after(plan, brief=brief)
            note, = [i['message'] for i in report['advisories'] if i['code'] == 'VILLA_ELDER_ROOM']
            self.assertIn(words, note)
            self.assertNotRegex(note, r'الأرضي(?! \(تحت)')


class TheNoteTheStatusLineQuotes(unittest.TestCase):
    def test_a_long_note_ends_at_a_sentence_or_a_word(self):
        """«…قبل الا لم يُستدعَ مزود ذكاء اصطناعي»: the 400th letter of a note was inside a word."""
        def quoted(message):
            told, = S.added_findings({'issues': []}, {'issues': [{'code': 'X', 'message': message}]})
            self.assertLessEqual(len(told), 400)
            return told
        sentence = 'لا يُدخل إلى الدور الأرضي من الخارج، وعرض الباب 0.7 م. '
        self.assertEqual(quoted((sentence * 9).strip()), (sentence * 7).strip())
        self.assertEqual(quoted('[upper/hall] ' + 'كلمة ' * 200), ('[upper/hall] ' + 'كلمة ' * 77).strip() + '…')
        self.assertEqual(quoted(sentence.strip()), sentence.strip())
        self.assertEqual(quoted('أ' * 500), 'أ' * 399 + '…')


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

    def test_the_version_is_listed_by_the_answer_and_not_by_a_bare_yes(self):
        """The list of versions showed «V2: نعم» for the same answer that the button lists as «جواب المالك: …»."""
        for question, texts in ((UPPER, ('نعم', 'نعم على شارع', ASKED[UPPER]['words'])), (STOREY, (ASKED[STOREY]['words'],))):
            for text in texts:
                with self.subTest(text=text), saved(ASKED[question]['plan']()) as (store, first):
                    rid = write(store, first, text)
                    said, mark = S.view(store, PROJECT, ACTOR)['history'][-1]['note'].split('\n')
                    self.assertEqual(said, 'جواب المالك: ' + ASKED[question]['label'])
                    self.assertEqual(mark, S.FOLLOW_LINE + S.adoption_marker(JOB))
                    self.assertEqual(S.saved_by(S.workspace(store, PROJECT, ACTOR), JOB), rid)

    def test_the_note_carries_the_short_words_that_answer_it_too(self):
        """The page reads them from the note, to show the free confirmation and not the paid one (answerIn)."""
        for question, case in ASKED.items():
            plan = case['plan']()
            answer, = questions(review(plan, brief=BRIEF)['issues'])
            for text in answer['short']:
                self.assertEqual(P.take_street_answer(plan, copy.deepcopy(plan), text, BRIEF), question, text)
            self.assertEqual('نعم' in answer['short'], question == UPPER, '«نعم» does not say which storey')
            with saved(plan) as (store, _):
                self.assertEqual([a['short'] for a in questions(S.view(store, PROJECT, ACTOR)['review_findings'])], [answer['short']])

    def test_the_note_gives_the_words_that_are_the_answer(self):
        for question, case in ASKED.items():
            issue, = [i for i in review(case['plan'](), brief=BRIEF)['issues'] if i.get('answer')]
            self.assertEqual(issue['answer']['words'], case['words'])
            self.assertIn('«' + case['words'] + '»', issue['message'])

    def test_a_text_that_asks_for_more_is_still_an_edit(self):
        """The second question is answered by the note's own words alone: «نعم» does not say which storey."""
        for question, text in ((UPPER, ASKED[UPPER]['words'] + '. أضف بلكونة'), (UPPER, ASKED[UPPER]['words'] + '؟'),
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

        plans = [(question, case['plan']()) for question, case in ASKED.items()] + [
            (STOREY, flats_with_doors(('u_a_hall', 'S', None), ('u_b_hall', 'S', None))), (STOREY, over_a_garden('garden', 'الحديقة الأمامية'))]
        for question, plan in plans:
            with self.subTest(question=question), saved(plan) as (store, first), \
                    patch.object(H.AUTH, 'authorize_asgi', authorize), \
                    patch.object(H.SESSION, 'authenticated_supabase_plan_store', return_value=store):
                body = {'action': 'street_answer', 'expected_head': first, 'question': question, 'level_index': 1}
                asked, = questions(S.view(store, PROJECT, ACTOR)['review_findings'])
                self.assertEqual(asked, questions(review(plan, brief=BRIEF)['issues'])[0], 'all the page needs')
                status, data = await call(body)
                self.assertEqual(status, 200, data)
                self.assertEqual(data['head'], data['revision_id'])
                self.assertNotEqual(data['head'], first)
                self.assertTrue(data['edit_notes'])
                self.assertEqual(questions(S.view(store, PROJECT, ACTOR)['review_findings']), [], 'no second press is offered')
                status, refused = await call(dict(body, expected_head=data['head']))
                self.assertEqual((status, refused['error']['code']), (400, 'REVIEW_QUESTION_NOT_FOUND'), refused)
                status, refused = await call(body)
                self.assertEqual((status, refused['error']['code']), (409, 'STALE_REVISION'), refused)
                self.assertRegex(json.dumps(refused, ensure_ascii=False), 'افتح آخر نسخة')


class TheOtherAnswer(unittest.TestCase):
    """«لا، احذف هذا الباب» beside «نعم»: a version without the door, as free as the yes."""

    LABEL = 'لا، احذف هذا الباب'

    def test_the_door_goes_free_and_the_plan_can_be_approved(self):
        for how in ('press', 'لا', 'لا.', self.LABEL):
            with self.subTest(how=how), saved(two_entrances(), lock=('upper', 'bed1')) as (store, first):
                yes, = questions(S.view(store, PROJECT, ACTOR)['review_findings'])
                self.assertEqual([(a['question'], a['level_index'], a['label']) for a in (yes, yes['no'])],
                                 [(UPPER, 1, ASKED[UPPER]['label']), ('no_upper_street', 1, self.LABEL)])
                if how == 'press':
                    press(store, first, 'no_upper_street', 1)
                else:
                    write(store, first, how)
                view, ws = S.view(store, PROJECT, ACTOR), S.workspace(store, PROJECT, ACTOR)
                old, new = ws.get(first).model, ws.get(view['head']).model
                self.assertEqual(questions(view['review_findings']), [])
                self.assertTrue(view['authority']['can_approve_concept'])
                rooms(old, 'upper')['land']['doors'] = [d for d in rooms(old, 'upper')['land']['doors'] if d['id'] != 'up']
                self.assertEqual((new['floors'], new['levels']), (old['floors'], old['levels']), 'nothing but the door')
                self.assertEqual({tuple(r) for r in ws.get(view['head']).locked_rooms}, {('upper', 'bed1')})
                self.assertEqual(new['meta']['assumptions'][-1],
                                 'سجّلنا جوابك: تم حذف باب «المدخل العلوي» في الجدار الشمالي من الدور الأول، وكان يفتح على الفراغ.')
                self.assertEqual((view['history'][-1]['note'].split('\n')[0], view['repairs']), ('جواب المالك: ' + self.LABEL, []))

    def test_his_no_takes_every_door_it_is_about_and_a_repair_the_bedrooms(self):
        plan = two_entrances('corridor', 'الموزع')
        rooms(plan, 'upper')['bed1'].update(role='lobby', name='بهو العائلة')
        rooms(plan, 'upper')['bed1']['doors'].append(dict(door('W', 7), id='second'))
        rooms(plan, 'upper')['bed2']['doors'].append(dict(door('E', 3.3), id='bedroom'))
        with saved(plan) as (store, first):
            no, again = [a['no'] for a in questions(S.view(store, PROJECT, ACTOR)['review_findings'])]
            self.assertEqual((no, no['label']), (again, 'لا، احذف هذين البابين'))
            self.assertEqual(no['removes'], 'حذف باب «الموزع» في الجدار الشمالي، وباب «بهو العائلة» في الجدار الغربي من الدور الأول')
            said = press(store, first, no['question'], 1)['edit_notes']
            view = S.view(store, PROJECT, ACTOR)
            repair = 'أُزيل باب على الجدار الشرقي لـ«غرفة نوم 2» في الدور الأول.'
            self.assertEqual(said, ['سجّلنا جوابك: تم ' + no['removes'] + '، وكانا يفتحان على الفراغ.', repair])
            self.assertEqual([(r['status'], r['text']) for r in view['repairs']], [('applied', repair)])
            self.assertEqual(doors_of(store, 'up', 'second', 'bedroom'), [])
            self.assertTrue(view['authority']['can_approve_concept'])

    def test_it_is_not_offered_where_the_plan_needs_the_door(self):
        """The hall's one door: without it the hall has none at all. «لا» is then an edit, and the note says what to do."""
        with saved(needed_door()) as (store, first):
            note, = [f for f in S.view(store, PROJECT, ACTOR)['review_findings'] if f['code'] == FALL]
            self.assertNotIn('no', note['answer'])
            self.assertIn('«نعم، الدور الأول على شارع»', note['message'])
            self.assertTrue(note['message'].endswith('وإن لم يكن على شارع، فارسم خلف الباب شرفة بحاجز، أو احذفه.'), note['message'])
            with self.assertRaisesRegex(AssertionError, 'a paid request was made'):
                write(store, first, 'لا')

    def test_a_locked_room_keeps_its_door(self):
        for answer in (lambda store, head: press(store, head, 'no_upper_street', 1), lambda store, head: write(store, head, 'لا')):
            with saved(two_entrances(), lock=('upper', 'land')) as (store, first):
                with self.assertRaises(PlanError) as refused:
                    answer(store, first)
                self.assertRegex(str(refused.exception), '[ء-ي]')
                self.assertEqual((refused.exception.code, S.view(store, PROJECT, ACTOR)['head']), ('LOCK_CONTEXT_CHANGED', first))

    def test_an_edit_refused_as_no_change_says_the_question_is_free_to_answer(self):
        from acs_plan_bridge import ChatEditUnchanged, admit_bound_chat_edit_candidate as admit
        told = ' وفي المراجعة سؤال عن الشارع ينتظر جوابك: أجب عنه من الأزرار تحت ملاحظته، بلا تكلفة.'
        for plan, asks in ((two_entrances(), True), (on_a_slope(), True), (house(), False)):
            with saved(plan) as (store, first), self.assertRaises(ChatEditUnchanged) as refused:
                ws = S.workspace(store, PROJECT, ACTOR)
                admit(ws, [{'text': 'حسّن الموزع'}], expected_head=first, candidate=ws.get(first).model)
            self.assertIs(str(refused.exception).endswith(told), asks)
        for asks in (True, False):
            for reason, outcome in ((None, None), (None, 'unclear'), ('المساحة لا تكفي', 'cannot')):
                same = ChatEditUnchanged(reason, outcome, asks=asks)
                self.assertIs(str(same).endswith(told), asks)
                # The job keeps it, so the card says the same after the page is opened again.
                self.assertEqual(S.unchanged_chat_message({'error_code': same.code, 'checkpoint': same.checkpoint()}), str(same))


WAY_IN = ' وإن أردته مدخلًا من شارع فاطلب في تعديل مكتوب: «أضف بهو مدخل في الدور الأول بابه على الشارع».'
TOLD = 'فيلا دورين، ومدخل مستقل للدور الأول من الشارع العلوي'


def over_the_street_door(drawn=True):
    """The upper hall is the street entrance drawn again: the same name, side and place; or without its door yet."""
    plan = two_entrances(name='المدخل')
    if not drawn:
        rooms(plan, 'upper')['land']['doors'].pop()
    return plan


@contextlib.contextmanager
def arrived(plan, how, brief=BRIEF, correct=None):
    """(the store after ``plan`` came in as the first version, what its job says of it): by the AI designer, the quick
    generator or a file of his, through the server's own way in, with the free repairs. No request to the AI, but the
    designer's one paid correction where ``correct`` stands in for it."""
    class Drawn:
        def run(self, *args, **kwargs):
            return {'building': identified(copy.deepcopy(plan))}
    needs = [counted(len(plan['levels']))]
    with tempfile.TemporaryDirectory() as directory, patch('acs_understand.call_llm', refuse_paid):
        db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
        db.create_project(PROJECT, owner_id=ACTOR)
        store, gate, failed = SQLitePlanStoreAdapter(db), {}, None
        if how == 'quick':
            try:
                S.generate_and_save(store, PROJECT, ACTOR, {
                    'action': 'generate', 'brief': brief, 'requirements': needs, 'option': 'A', 'max_provider_calls': 8,
                    'job_id': JOB, 'expected_head': None, 'confirmed': True}, runner=Drawn())
            except S.PlanNeedsRepair as error:
                failed = error
        else:
            command = {'brief': brief, 'requirements': needs, 'expected_head': None}
            if how == 'file':
                command['source_id'] = str(uuid.UUID(int=5))
            S._admit_generated(store, PROJECT, ACTOR, command, identified(copy.deepcopy(plan)), S.workspace(store, PROJECT, ACTOR),
                               source_receipt={'mode': 'revise'} if how == 'file' else None,
                               on_progress=None, note='V1', fresh_defaults=False, gate=gate, correct=correct)
        yield store, failed


def doors_of(store, *ids):
    """Those of ``ids`` still drawn upstairs in the latest version."""
    ws = S.workspace(store, PROJECT, ACTOR)
    every = [d['id'] for f in ws.get(ws.head).model['floors'].values() for r in f['rooms'] for d in r['doors']]
    return [i for i in ids if i in every]


class TheEntranceDrawnAgainUpstairs(unittest.TestCase):
    """The last checkers, 26 December 2026: it was taken away though he had asked for an upper entrance, without a word;
    and an edit he had paid for, in the very words our note gave him, drew it and was told it was a fall."""

    def test_a_new_design_loses_it_with_the_way_to_have_it_and_never_where_he_asked_for_it(self):
        for how in ('design', 'quick', 'file'):
            for brief in (BRIEF, TOLD, 'فيلا دورين على أرض منحدرة'):
                with self.subTest(how=how, brief=brief), arrived(over_the_street_door(), how, brief) as (store, failed):
                    view = S.view(store, PROJECT, ACTOR)
                    self.assertIsNone(failed)
                    if brief == BRIEF and how != 'file':
                        self.assertEqual((doors_of(store, 'up'), questions(view['review_findings'])), ([], []))
                        self.assertTrue(view['authority']['can_approve_concept'])
                        row, = view['repairs']
                        self.assertEqual(row['text'], 'أُزيل باب على الجدار الشمالي لـ«المدخل» في الدور الأول.' + WAY_IN)
                    else:
                        self.assertEqual((doors_of(store, 'up'), view['repairs']), (['up'], []))
                        self.assertEqual([a['no']['label'] for a in questions(view['review_findings'])], ['لا، احذف هذا الباب'])

    def test_the_door_he_paid_for_in_an_edit_is_asked_about_and_his_yes_is_free(self):
        import acs_generation_job as JOBS
        for brief in (BRIEF, TOLD):
            with self.subTest(brief=brief), saved(over_the_street_door(drawn=False), brief=brief) as (store, first):
                reply = {'edit': {'floors': {'upper': {'rooms': [{'id': 'land', 'doors': [dict(door('N', 1.5, 1.2), id='up')]}]}}}}
                with patch('acs_generation_job.default_runner', return_value=JOBS.JobRunner(executor='thread')), \
                        patch('acs_understand.call_llm', return_value=json.dumps(reply)) as paid:
                    write(store, first, 'أضف بهو مدخل في الدور الأول بابه على الشارع')
                self.assertEqual((paid.call_count, doors_of(store, 'up')), (1, ['up']))
                view = S.view(store, PROJECT, ACTOR)
                self.assertEqual([(a['question'], a['no']['label']) for a in questions(view['review_findings'])], [(UPPER, 'لا، احذف هذا الباب')])
                write(store, view['head'], 'نعم')
                self.assertTrue(S.view(store, PROJECT, ACTOR)['authority']['can_approve_concept'])

    def test_another_room_moved_by_hand_leaves_it_and_the_question(self):
        plan = over_the_street_door()
        rooms(plan, 'upper')['bed2']['doors'].append(dict(door('E', 3.3), id='bedroom'))
        with saved(plan) as (store, first):
            S.edit_geometry(store, PROJECT, ACTOR, {'action': 'edit_geometry', 'expected_head': first, 'room_ref': ['upper', 'bath_u'],
                                                    'rect': [8, 4, 4, 4.8]})
            self.assertEqual(doors_of(store, 'up', 'bedroom'), ['up'], 'the free repairs still take the other')
            self.assertEqual(len(questions(S.view(store, PROJECT, ACTOR)['review_findings'])), 1)


class WhatTheCustomerReadsAfterwards(unittest.TestCase):
    """The last checkers, 26 December 2026: what the note and the answer promise reaches him by every way in."""

    def sitting(self, role='living', name='صالة علوية'):
        plan = house()
        rooms(plan, 'upper')['bed1'].update(role=role, name=name)
        rooms(plan, 'upper')['bed1']['doors'].append(dict(door('W', 7), id='air'))
        return plan

    def test_the_record_of_the_door_taken_from_a_sitting_room_says_how_to_have_an_entrance(self):
        """It was said in a sentence no page shows: 94 of 95 designs had lost it."""
        for role, name, more in (('living', 'صالة علوية', WAY_IN), ('majlis', 'المجلس', WAY_IN), ('bedroom', 'غرفة نوم 1', '')):
            for how in ('design', 'quick', 'file'):
                with self.subTest(role=role, how=how), arrived(self.sitting(role, name), how) as (store, _):
                    row, = S.view(store, PROJECT, ACTOR)['repairs']
                    words = ' باب على الجدار الغربي لـ«' + name + '» في الدور الأول.' + more
                    self.assertEqual(row['text'], ('يُزال' if how == 'file' else 'أُزيل') + words)
                    if how == 'file':
                        head = S.view(store, PROJECT, ACTOR)['head']
                        S.accept_repair(store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': head, 'repair_id': row['id'], 'confirmed': True})
                        self.assertEqual([r['text'] for r in S.view(store, PROJECT, ACTOR)['repairs']], ['أُزيل' + words])

    def test_his_answer_keeps_the_repairs_that_wait_for_his_yes(self):
        """His own drawing: the repair of the bedroom's door was gone once he had answered, and with it the way to approve."""
        def both(shared):
            plan = two_entrances('corridor', 'الموزع')
            if shared:                          # the room whose door is asked about has the other fault too
                plan['levels'].append(dict(plan['levels'][1], id='L2', index=2, elevation=6.4, name='الدور الثاني'))
            else:
                rooms(plan, 'upper')['bed1']['doors'].append(dict(door('W', 7), id='bed'))
            return plan
        for shared in (False, True):
            for answer in (UPPER, 'no_upper_street'):
                with self.subTest(shared=shared, answer=answer), arrived(both(shared), 'file') as (store, _):
                    before = S.view(store, PROJECT, ACTOR)
                    self.assertEqual([r['status'] for r in before['repairs']], ['proposed'])
                    press(store, before['head'], answer, 1)
                    view = S.view(store, PROJECT, ACTOR)
                    if shared and answer != UPPER:          # one layout for both storeys: «لا» took the door from both
                        self.assertEqual(view['repairs'], [])
                    else:
                        row, = view['repairs']
                        storey = 'الدور الأول'                  # named with his answer from then on
                        self.assertEqual((row['status'], row['text']), ('proposed', before['repairs'][0]['text'].replace(
                            storey, storey + ' (على الشارع العلوي)' if answer == UPPER else storey)))
                        S.accept_repair(store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': view['head'],
                                                                'repair_id': row['id'], 'confirmed': True})
                    self.assertTrue(S.view(store, PROJECT, ACTOR)['authority']['can_approve_concept'])

    def test_a_quick_plan_that_waits_for_his_answer_alone_is_saved_and_has_not_failed(self):
        plan = two_entrances('corridor', 'الموزع')
        with arrived(plan, 'quick') as (store, failed):
            self.assertIsNone(failed)
            self.assertEqual(len(questions(S.view(store, PROJECT, ACTOR)['review_findings'])), 1)
        with arrived(needed_door(), 'quick') as (store, failed):          # «لا» is not one press there: a plan to repair
            self.assertIsInstance(failed, S.PlanNeedsRepair)

    def test_the_card_of_a_refused_edit_says_the_question_is_open_after_the_page_is_opened_again(self):
        """The state reads the job by JSON paths, each value as text: the question was not among them."""
        import re
        from acs_plan_bridge import ChatEditUnchanged
        for asks in (True, False):
            refused = ChatEditUnchanged('المساحة لا تكفي', 'cannot', asks=asks)
            job = {'id': JOB, 'state': 'FAILED', 'error_code': refused.code, 'expected_head': 'R1', 'provider_calls': 1,
                   'checkpoint': refused.checkpoint(), 'resume_command': {'action': 'chat_edit'}}

            class Listing:
                def _request(self, method, path, payload=None, **kw):
                    row = {}
                    for field in re.search('select=([^&]*)', path)[1].split(','):
                        alias, _, column = field.rpartition(':')
                        column, _, key = column.partition('->>')
                        value = (job.get(column) or {}).get(key) if key else job.get(column)
                        row[alias or column] = value if not key or value is None or isinstance(value, str) else json.dumps(value)
                    return [row]
            shown = H._last_failed_job(Listing(), PROJECT, ACTOR, 'R1')['error_message']
            self.assertEqual(shown, H._job_view(job)['job']['error_message'], 'as when the edit ended')
            self.assertIs('وفي المراجعة سؤال عن الشارع ينتظر جوابك' in shown, asks)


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
                no = answer.get('no')
                self.assertEqual(set(answer) - {'no'}, {'question', 'level_index', 'label', 'words', 'short', 'change'})
                self.assertEqual(bool(no), answer['question'] == UPPER, 'the other answer is there to press too')
                self.assertIn('زر جوابك', issue['message'])
                self.assertLessEqual(len(issue['message']), 400, 'the job card shows the whole of it')
                for one, parts in ((answer, ('label', 'words', 'change')), (no, ('label', 'words', 'removes'))):
                    for part in parts if one else ():
                        self.assertNotRegex(one[part], r'[A-Za-z؟?]', part)
                    if one:
                        kept = copy.deepcopy(plan)
                        self.assertEqual(P.take_street_answer(plan, kept, one['words'], BRIEF), one['question'])
                        self.assertNotIn(answer, [i.get('answer') for i in review(kept, brief=BRIEF)['issues']], 'pressed, and settled')
        self.assertEqual(seen, set(ASKED), 'both questions were asked here')

    def test_the_question_reads_well_whatever_the_storeys_are_called(self):
        """«وإن كان التسوية فأضف…»، «وإن كان مواقف السيارات…»: the sentence was made for a name that begins with «الدور»."""
        for below, up in (('التسوية', 'الدور الأول'), ('مواقف السيارات', 'الدور الأول'), ('دور الخدمات', 'الاستقبال'), ('الدور الأرضي', 'صالة العرض')):
            plan = on_a_slope()
            for level, name in zip(plan['levels'], (below, up)):
                level['name'] = name
            with self.subTest(below=below, up=up):
                note, = [i['message'] for i in review(plan, brief=BRIEF)['issues'] if i.get('asks')]
                self.assertIn('إن كان المدخل من ' + up + ' فاضغط زر جوابك', note)
                self.assertIn('وإن كان من ' + below + ' فأضف باب المدخل', note)
                self.assertLessEqual(len(note), 400)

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
        """What a paid design is corrected for stays as it was. A job counts a question as his own decision, at no cost,
        where each of its two answers is one press; where one still needs a door drawn or moved, it does not."""
        for question, case, free in ((UPPER, ASKED[UPPER], True), (UPPER, dict(ASKED[UPPER], plan=needed_door), False),
                                     (STOREY, ASKED[STOREY], False)):
            with self.subTest(question=question, free=free), saved(case['plan']()) as (store, first):
                ws = S.workspace(store, PROJECT, ACTOR)
                revision, report = ws.get(first), ws.review(first)
                every = [b for b in S.blocking_list(revision, report, every=True) if b['code'] in (FALL, 'NO_EXTERIOR_DOOR')]
                self.assertEqual([(b.get('decision'), b.get('asks')) for b in every], [(True, None if free else True)])
                self.assertIs(S.only_decisions(every), free)
                self.assertEqual(H.blocking_of({'blocking': every}), [{k: b[k] for k in ('code', 'message', 'decision')} for b in every])
                sent = [i for i in S.correctable(revision, report) if i['code'] in (FALL, 'NO_EXTERIOR_DOOR')]
                self.assertEqual(len(sent), 1 if question == STOREY else 0)
                for item in sent:
                    self.assertTrue(item['message'].startswith('في الدور الأرضي: أضف باب المدخل'), item)

    def test_the_page_gets_the_correction_apart_from_the_way_to_an_entrance(self):
        """A living room's door onto the air: the note also tells him how to have an entrance there, and what the page
        writes in his edit for him is the note without that offer (the page's checker, 26 December 2026)."""
        plan = two_entrances('living', 'صالة علوية')
        with saved(plan) as (store, first):
            note, = [f for f in S.view(store, PROJECT, ACTOR)['review_findings'] if f['code'] == FALL]
            self.assertTrue(note['message'].endswith(WAY_IN), note['message'])
            self.assertIn('احذف هذا الباب، أو انقله', note['change'])
            self.assertNotIn('مدخل', note['change'])
            self.assertNotIn('[', note['change'])

    def test_the_written_edit_is_sent_the_change_and_not_the_question(self):
        for question, case in ASKED.items():
            answer, = questions(review(case['plan'](), brief=BRIEF)['issues'])
            self.assertIn(case['change'], answer['change'])
            self.assertNotRegex(answer['change'], r'[؟?]|على شارع|مستوى الشارع|زر')



def one_layout_twice(bedroom_door=False, dark=False, stair=False, lift=False):
    """Three storeys, the two upper ones of one layout, whose corridor has a door onto the air. ``bedroom_door``: so has
    a bedroom; ``dark``: a bedroom has no window; ``stair``: the stairs stand off the place they have below; ``lift``: a
    lift beside the stairs is drawn 0.3 m wider upstairs."""
    plan = two_entrances('corridor', 'الموزع')
    plan['levels'].append(dict(plan['levels'][1], id='L2', index=2, elevation=6.4, name='الدور الثاني'))
    upper = rooms(plan, 'upper')
    if bedroom_door:
        upper['bed1']['doors'].append(dict(door('W', 7), id='bed'))
    if dark:
        upper['bed2']['windows'] = []
    if stair:
        upper['stair_u']['rect'], upper['bath_u']['rect'] = [5, 4, 3.5, 5], [8.5, 4, 3.5, 5]
    if lift:
        for template, hall, more in (('ground', 'hall', 0), ('upper', 'land', .3)):
            for r in plan['floors'][template]['rooms']:
                if r['rect'][0] >= 8:
                    r['rect'][0] += 2
            own = rooms(plan, template)
            own[hall]['rect'][2] = 5
            own[hall]['doors'].append(door('S', 4))
            plan['floors'][template]['rooms'].append(room('lift_' + template, 'elevator', [8, 4, 2 + more, 5], door('N', 1), name='المصعد', core_id='e1'))
            bath = own['bath' if template == 'ground' else 'bath_u']
            bath['rect'], bath['doors'][0]['offset'] = [10 + more, 4, 4 - more, 5], 2 - more
    return plan


def doors_by_storey(store):
    """{storey: the ids of its doors onto the air}, in the latest version."""
    ws = S.workspace(store, PROJECT, ACTOR)
    model = ws.get(ws.head).model
    return {l['index']: [d['id'] for r in model['floors'][l['template']]['rooms'] for d in r['doors'] if d['id'] in ('up', 'bed')]
            for l in model['levels'] if l.get('kind') != 'roof'}


def take(store):
    """He presses every free control of the review but the question's: each repair that waits, each room he may accept."""
    pressed = []
    while True:
        view = S.view(store, PROJECT, ACTOR)
        repair = next((r for r in view['repairs'] if r['status'] == 'proposed'), None)
        room_ = next((f for f in view['review_findings'] if f.get('accept_room')), None)
        if repair:
            S.accept_repair(store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': view['head'],
                                                    'repair_id': repair['id'], 'confirmed': True})
        elif room_:
            S.accept_room_finding(store, PROJECT, ACTOR, {'action': 'accept_room_finding', 'expected_head': view['head'],
                                                          'room_ref': room_['room_ref'], 'code': room_['code'], 'confirmed': True})
        else:
            return pressed
        pressed.append('repair' if repair else 'room')


class StoreysThatShareOneLayout(unittest.TestCase):
    """The last checker, 26 December 2026. The first storey's door is his to answer for and the same door above goes
    free, on a layout of its own; what the review told once for both storeys was then told twice, so the free step was
    thrown away as one finding more: a villa went to a paid correction, which took the door he was to be asked about."""

    def test_a_new_design_asks_about_the_first_storey_and_pays_nothing_for_the_second(self):
        for more in ({}, {'dark': True}, {'stair': True}, {'dark': True, 'bedroom_door': True}):
            for how in ('design', 'quick'):
                sent = []
                with self.subTest(more=more, how=how), \
                        arrived(one_layout_twice(**more), how, 'فيلا ثلاثة أدوار', lambda model, found: sent.extend(found)) as (store, _):
                    view = S.view(store, PROJECT, ACTOR)
                    self.assertEqual(doors_by_storey(store), {0: [], 1: ['up'], 2: []})
                    self.assertEqual([(a['question'], a['level_index'], a['no']['label']) for a in questions(view['review_findings'])],
                                     [(UPPER, 1, 'لا، احذف هذا الباب')])
                    self.assertIn('أُزيل باب على الجدار الشمالي لـ«الموزع» في الدور الثاني.', [r['text'] for r in view['repairs']])
                    # Off its place below, the stair is a fault of the drawing: what the correction is for, and never the door.
                    self.assertNotIn(FALL, [f['code'] for f in sent])
                    self.assertEqual(bool(sent), how == 'design' and 'stair' in more)

    def test_the_paid_correction_is_not_told_of_the_door_he_is_asked_about_on_any_storey(self):
        """The hall upstairs needs its one door, so nothing is taken free: told of it for the storey above, the
        correction would take it from the layout of both."""
        plan = needed_door()
        plan['levels'].append(dict(plan['levels'][1], id='L2', index=2, elevation=6.4, name='الدور الثاني'))
        with saved(plan) as (store, first):
            ws = S.workspace(store, PROJECT, ACTOR)
            report = ws.review(first)
            self.assertEqual([i.get('asks') for i in report['issues'] if i['code'] == FALL], [True, None])
            self.assertEqual([i for i in S.correctable(ws.get(first), report) if i['code'] == FALL], [])

    def test_his_own_drawing_reaches_approval_with_free_presses_before_and_after_either_answer(self):
        """The repair offered on it was always refused, or none was offered once he had said yes."""
        for more in ({}, {'bedroom_door': True}, {'dark': True, 'bedroom_door': True}, {'stair': True}):
            for answer in (UPPER, 'no_upper_street'):
                for first in ('answer', 'repair'):
                    with self.subTest(more=more, answer=answer, first=first), \
                            arrived(one_layout_twice(**more), 'file', 'فيلا ثلاثة أدوار') as (store, _):
                        if first == 'repair':
                            self.assertEqual(take(store), ['repair'])
                        view = S.view(store, PROJECT, ACTOR)
                        self.assertEqual(len(questions(view['review_findings'])), 1)
                        press(store, view['head'], answer, 1)
                        take(store)
                        self.assertEqual(doors_by_storey(store), {0: [], 1: ['up'] if answer == UPPER else [], 2: []})
                        view = S.view(store, PROJECT, ACTOR)
                        self.assertEqual([f['code'] for f in view['review_findings'] if f['code'] == FALL], [])
                        self.assertEqual(view['authority']['can_approve_concept'], 'stair' not in more)

    def test_a_repair_he_takes_first_leaves_the_other_whole(self):
        """The door's repair draws the third storey apart. The lift's, worked out before it, still named both storeys and
        changed one: the lift stood off its place on the third, with nothing left to press (26 Dec 2026)."""
        for answer in (UPPER, 'no_upper_street'):
            for order in (('باب', 'المصعد'), ('المصعد', 'باب')):
                with self.subTest(answer=answer, order=order), \
                        arrived(one_layout_twice(lift=True), 'file', 'فيلا ثلاثة أدوار') as (store, _):
                    press(store, S.view(store, PROJECT, ACTOR)['head'], answer, 1)
                    for word in order:
                        view = S.view(store, PROJECT, ACTOR)
                        for row in [r for r in view['repairs'] if r['status'] == 'proposed' and word in r['text']]:
                            said = S.accept_repair(store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': view['head'],
                                                                           'repair_id': row['id'], 'confirmed': True})['edit_notes']
                            if word == 'المصعد':
                                self.assertRegex(said[0], '«المصعد» في الدور الأول.* والدور الثاني')
                    ws = S.workspace(store, PROJECT, ACTOR)
                    model = ws.get(ws.head).model
                    self.assertEqual({tuple(r['rect']) for l in model['levels'][:3] for r in model['floors'][l['template']]['rooms']
                                      if r['role'] == 'elevator'}, {(8, 4, 2, 5)})
                    self.assertTrue(S.view(store, PROJECT, ACTOR)['authority']['can_approve_concept'])

    def test_a_plan_saved_before_the_question_is_finished_by_his_answer(self):
        """Three flats of ours that customers may hold: either answer left the same door on the storey above, with nothing
        free to close it, though any edit would have (the last checker, 26 Dec 2026)."""
        gone = 'أُزيل باب على الجدار الشمالي لـ«الموزع» في الدور الثاني.'
        def plan(apart):
            made = one_layout_twice()
            if apart:                               # each storey on a layout of its own, as in our flats
                made['floors']['third'] = copy.deepcopy(made['floors']['upper'])
                made['levels'][2]['template'] = 'third'
            return made
        for answer, words in ((UPPER, 'نعم'), ('no_upper_street', 'لا')):
            for apart in (False, True):
                for way in ('button', 'words'):
                    with self.subTest(answer=answer, apart=apart, way=way), saved(plan(apart)) as (store, head):
                        press(store, head, answer, 1) if way == 'button' else write(store, head, words)
                        view = S.view(store, PROJECT, ACTOR)
                        self.assertEqual(doors_by_storey(store), {0: [], 1: ['up'] if answer == UPPER else [], 2: []})
                        # One layout for both storeys: his «لا» takes the door from both, and says so.
                        self.assertEqual([(r['status'], r['text']) for r in view['repairs']],
                                         [('applied', gone)] if apart or answer == UPPER else [])
                        self.assertTrue(view['authority']['can_approve_concept'])
        with saved(one_layout_twice(), lock=('upper', 'land')) as (store, head):        # a room he locked stays as it is
            press(store, head, UPPER, 1)
            self.assertEqual(doors_by_storey(store), {0: [], 1: ['up'], 2: ['up']})

    def test_a_repair_that_waits_is_offered_once_and_changes_every_storey_it_names(self):
        """A villa saved before the question, its stair a few centimetres narrow beside a bedroom whose size he stated: the
        repair waits for his yes. «نعم» drew the third storey apart, and the repair stood there twice in the same words, the
        first leaving out that storey; with a room locked, his answer took it away (the last checker, 26 Dec 2026)."""
        import acs_self_heal as SH
        size, brief = 'غرفة نوم 4.8 × 8.8', 'فيلا ثلاثة أدوار، غرفة نوم 4.8 × 8.8'
        need = {'id': 'size', 'metric': 'stated_room_size_m', 'family': 'bedroom', 'role': 'bedroom', 'basis': 'clear',
                'count': 1, 'sides': [4.8, 8.8], 'expected': 42.24, 'evidence': size, 'label': 'مقاس الغرفة', 'shown': size,
                'source': 'requested', 'source_id': 'brief:text', 'confirmed': True,
                'source_span': {'start': brief.index(size), 'end': len(brief)}}
        plan = one_layout_twice()
        for template, hall, stair, bath in (('ground', 'hall', 'stair_g', 'bath'), ('upper', 'land', 'stair_u', 'bath_u')):
            own = rooms(plan, template)
            own[stair]['rect'], own[bath]['rect'], own[bath]['doors'][0]['offset'] = [5, 4, 2.1, 5], [7.1, 4, 4.9, 5], 2.9
            for d in own[stair]['doors'] + [d for d in own[hall]['doors'] if d['edge'] == 'S']:
                d['offset'] = 1.1
        with patch.object(SH, 'STEPS', tuple(s for s in SH.STEPS if s != 'fall_door')):    # as it was saved then
            SH.stamp(plan, SH.heal(plan, [need], brief)[2])
        waits = lambda view: [r for r in view['repairs'] if r['status'] == 'proposed']
        for lock in (None, ('upper', 'bed2')):
            with self.subTest(lock=lock), saved(plan, lock=lock, brief=brief, needs=(need,)) as (store, head):
                self.assertEqual(len(waits(S.view(store, PROJECT, ACTOR))), 1)
                press(store, head, UPPER, 1)
                view = S.view(store, PROJECT, ACTOR)
                row, = waits(view)
                self.assertRegex(row['text'], '«الدرج» في الدور الأول.* والدور الثاني')
                self.assertIn('الدور الأول (على الشارع العلوي)', row['text'], 'the storey by the name his answer gave it')
                S.accept_repair(store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': view['head'],
                                                        'repair_id': row['id'], 'confirmed': True})
                view, ws = S.view(store, PROJECT, ACTOR), S.workspace(store, PROJECT, ACTOR)
                model = ws.get(ws.head).model
                self.assertEqual({r['rect'][2] for l in model['levels'][:3] for r in model['floors'][l['template']]['rooms']
                                  if r['role'] == 'stairs'}, {2.13})
                self.assertEqual((waits(view), 'STAIR_ROOM_SHORT' in [f['code'] for f in view['review_findings']]), ([], False))
                # The locked room keeps the layout of both storeys, and with it the door above, until he unlocks it.
                self.assertEqual(view['authority']['can_approve_concept'], lock is None)

    def test_a_bedroom_with_no_window_on_both_storeys_is_one_decision_of_his(self):
        for how in ('design', 'quick'):
            for answer in (UPPER, 'no_upper_street'):
                with self.subTest(how=how, answer=answer), arrived(one_layout_twice(dark=True), how, 'فيلا ثلاثة أدوار') as (store, _):
                    press(store, S.view(store, PROJECT, ACTOR)['head'], answer, 1)
                    self.assertEqual(take(store), ['room'])
                    self.assertTrue(S.view(store, PROJECT, ACTOR)['authority']['can_approve_concept'])

    def test_a_room_he_accepted_is_accepted_on_the_storey_drawn_apart_and_no_other_room_is(self):
        import acs_residential_access as A
        plan = one_layout_twice(dark=True)
        code = 'ROOM_NO_EXTERIOR_WINDOW'
        told = lambda: [i['room_ref'] for i in A.room_quality(plan, {(code, 'upper', 'bed2')})[0] if i['code'] == code]
        plan['floors']['upper__upper'] = copy.deepcopy(plan['floors']['upper'])
        plan['levels'][2]['template'] = 'upper__upper'
        self.assertEqual(told(), [])
        rooms(plan, 'upper__upper')['bed1']['windows'] = []
        self.assertEqual(told(), [['upper__upper', 'bed1']])
        rooms(plan, 'upper__upper')['bed1']['windows'] = [dict(rooms(plan, 'upper')['bed1']['windows'][0])]
        rooms(plan, 'upper__upper')['bed2']['rect'] = [8, 0, 4, 3.9]        # drawn otherwise since: another room to judge
        self.assertEqual(told(), [['upper__upper', 'bed2']])


if __name__ == '__main__':
    unittest.main()
