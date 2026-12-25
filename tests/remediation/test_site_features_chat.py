"""Outdoor features asked in chat land in model.site, never as rooms; offline.

Live QA 2026-11-29, one bug on both villa paths:
  * quick generator: «أضف مسبحًا ... وحديقة خضراء، في الفناء الخلفي» came back as
    a ROOM «الفناء الخلفي» (17 × 5.5 m, walls none) holding a pool object, palms
    and a planter, outside the buildable envelope;
  * ACS Designer (the owner's case): «أضف مسبح في الحديقة الخلفية، تقريبًا ٤ × ٨ م،
    مع ممشى حوله.» came back as a ROOM «حديقة خلفية - مسبح وممشى» (6.4 × 10.4 m,
    id level_0_pool_yard_1) holding a pool object, with no door to the house.
The plan drew no pool or garden and the versions could not be approved. The
provider is a fixed fake here (the Runner pattern of test_connected_workspace):
no paid call, no network.
"""
from __future__ import annotations

import base64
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

import acs_plot_layout as L
import acs_plot_rules as P
import acs_site_admission as A
import acs_understand as U
import acs_workspace_service as S
from acs_plan_bridge import admit_bound_chat_edit_candidate, existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_persisted_commands import execute_persisted_plan_command
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
import acs_residential_generation as R
import acs_agent_designer as D
import acs_designer_workspace as DW
from designer_fake_api import VILLA
from test_connected_workspace import ACTOR, JOB, PROJECT, Runner, command as generation_command, model
from test_plot_rules import REVIEW_BRIEF, REVIEW_REQUIREMENTS, command as plot_command

POOL_REQUEST = 'أضف مسبحًا بمقاس ٦ × ٣ م وعمق ١.٤ م، وحديقة خضراء، في الفناء الخلفي'
DESIGNER_REQUEST = 'أضف مسبح في الحديقة الخلفية، تقريبًا ٤ × ٨ م، مع ممشى حوله.'
# A deep rear setback leaves a strip behind the envelope, like the QA villa's back yard.
# 5.8 m: with the 3 m front setback the walls' outer faces have 16.2 m, and the envelope
# their centrelines fill 16 m, the depth the plot fallback's two flats need (live QA
# 2026-12-10, H1: a setback is measured to the outer face of the wall).
REAR_YARD_PLOT = {'streets': ['N'], 'parking': {'placement': 'none'}, 'setbacks_m': {'S': 5.8}}
GROUND = 'residential_2_ground'
YARD_NOTE = ('حُوِّل «الفناء الخلفي» (17 × 5.5 م)، وهو فراغ خارجي رُسم غرفةً، إلى حديقة ضمن عناصر الموقع '
             'ليظهر في المخطط والمجسّم ولا يُعامل غرفةً. وأُزيلت النباتات المرسومة داخله لأن الحديقة تُرسم مسطحًا أخضر.')
POOL_NOTE = 'نُقل المسبح المضاف (6 × 3 م) إلى عناصر الموقع ليظهر في المخطط والمجسّم.'
SITE_SIZE = [{'id': 'w', 'metric': 'site_width_m', 'expected': 20, 'confirmed': True, 'source': 'inferred'},
             {'id': 'd', 'metric': 'site_depth_m', 'expected': 30, 'confirmed': True, 'source': 'inferred'}]


def pool_yard(rect=(4.8, 22.4, 10.4, 6.4), walls=None):
    """The designer chat's room: the pool plus a 1.2 m walk, named for the back garden.

    Live it was 6.4 × 10.4 m with a 4 × 8 m pool; the pilot villa's back garden is
    9 m deep, so here it lies the other way, 10.4 × 6.4 m around an 8 × 4 m pool.
    No walls key and no door: the designer's default walls, unconnected."""
    room = {'id': 'level_0_pool_yard_1', 'name': 'حديقة خلفية - مسبح وممشى', 'role': 'garden',
            'rect': list(rect), 'doors': [], 'windows': [],
            'objects': [{'id': 'level_0_pool_yard_1_pool_1', 'kind': 'pool', 'name': 'مسبح', 'x': 5.2, 'z': 3.2,
                         'y': 0, 'w': 8, 'd': 4, 'h': 0.1, 'count': 1, 'pitch': 1.2, 'dir': 'x'}]}
    if walls is not None:
        room['walls'] = walls
    return room


def designer_villa():
    """The pilot's designer villa (approvable once normalised), without its pool and pool deck."""
    building = D.normalise_building(json.loads(VILLA))
    building['site']['features'] = [f for f in building['site']['features'] if f['id'] not in ('pool', 'pool_deck')]
    return building


def backyard(rect=(1.5, 19.25, 17, 5.5)):
    """The room the provider returned in the live QA run, objects in room coordinates."""
    return {'id': 'backyard_yard', 'name': 'الفناء الخلفي', 'role': 'yard', 'walls': 'none',
            'rect': list(rect), 'doors': [], 'windows': [],
            'objects': [
                {'id': 'pool', 'kind': 'pool', 'name': 'مسبح', 'x': 8.5, 'z': 2.75, 'y': 0, 'w': 6, 'd': 3,
                 'h': 0.1, 'depth_m': 1.4, 'count': 1, 'pitch': 1.2, 'dir': 'x'},
                {'id': 'palm-1', 'kind': 'palm', 'name': 'نخلة', 'x': 1, 'z': 1, 'y': 0, 'w': 2.6, 'd': 2.6,
                 'h': 6, 'count': 1, 'pitch': 1.2, 'dir': 'x'},
                {'id': 'planter-1', 'kind': 'planter', 'name': 'حوض نباتات', 'x': 15, 'z': 4.5, 'y': 0,
                 'w': 1.6, 'd': 0.6, 'h': 0.55, 'count': 1, 'pitch': 1.2, 'dir': 'x'}]}


class ChatRunner:
    """Stands in for the isolated chat worker: returns one fixed candidate."""

    def __init__(self, candidate):
        self.candidate, self.calls = candidate, []

    def run(self, target, kwargs, **controls):
        self.calls.append(target)
        if target != 'acs_workspace_service:budgeted_chat_candidate':
            raise AssertionError(target)
        return copy.deepcopy(self.candidate)


def rooms_of(building):
    return [r for f in building['floors'].values() for r in f['rooms']]


def base_head(ws):
    """An approvable head: the synthetic residential model with its generation brief."""
    cmd = generation_command()
    return ws.propose(model(), brief=cmd['brief'], requirements=cmd['requirements'],
                      expected_head=None, note='أساس')


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = SQLitePlanStore(Path(self.temp.name) / 'plans.sqlite3')
        self.db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def chat(self, head, candidate, request=POOL_REQUEST):
        runner = ChatRunner(candidate)
        with patch('acs_generation_job.default_runner', return_value=runner):
            rid = S.chat_and_save(self.store, PROJECT, ACTOR, {
                'action': 'chat_edit', 'job_id': JOB, 'expected_head': head,
                'notes': [{'text': request}], 'confirmed': True, 'max_provider_calls': 3})
        self.assertEqual(runner.calls, ['acs_workspace_service:budgeted_chat_candidate'])
        return rid

    def test_backyard_room_with_a_pool_becomes_site_features_disclosed_and_approvable(self):
        rules = P.resolve(REAR_YARD_PLOT, REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
        generated = L.propose(REVIEW_BRIEF, REVIEW_REQUIREMENTS, rules)
        head = S.generate_and_save(self.store, PROJECT, ACTOR, plot_command(plot=REAR_YARD_PLOT),
                                   runner=Runner(generated))
        # B13 (2026-12-10): this floor cannot hold both flats' majlis at the Saudi minimum
        # (11.2 m² clear) beside their living rooms and bedrooms; the owner accepts them.
        small = [f for f in S.view(self.store, PROJECT, ACTOR)['review_findings']
                 if f['code'] == 'ROOM_TOO_NARROW' and f.get('accept_room')]
        self.assertTrue(small and all('مجلس' in f['message'] for f in small), small)
        for finding in small:
            head = S.accept_room_finding(self.store, PROJECT, ACTOR, {
                'action': 'accept_room_finding', 'expected_head': head, 'room_ref': finding['room_ref'],
                'code': 'ROOM_TOO_NARROW', 'confirmed': True})['head']
        self.assertTrue(S.view(self.store, PROJECT, ACTOR)['authority']['can_approve_concept'])
        before = S.workspace(self.store, PROJECT, ACTOR).get(head).model
        candidate = copy.deepcopy(before)
        candidate['floors'][GROUND]['rooms'].append(backyard())

        # The bug as the auditor saw it: admitted as a room, the version is blocked.
        raw = PlanLockWorkspace(verifier=existing_geometry_verifier)
        blocked = raw.review(raw.propose(candidate, brief=REVIEW_BRIEF, requirements=REVIEW_REQUIREMENTS,
                                         expected_head=None, note='raw').id)
        self.assertFalse(blocked['can_approve'])
        self.assertIn('PLOT_OUTSIDE_ENVELOPE', {i.get('code') for i in blocked['issues']})

        edited = self.chat(head, candidate)
        saved = S.workspace(self.store, PROJECT, ACTOR).get(edited).model
        self.assertNotIn('backyard_yard', {r['id'] for r in rooms_of(saved)})
        self.assertEqual(saved['site'], {'w': 20.0, 'd': 25.0, 'garden': [
            {'id': 'garden_1', 'name': 'الفناء الخلفي', 'kind': 'garden', 'rect': [1.5, 19.25, 17.0, 5.5]},
            {'id': 'pool_1', 'name': 'مسبح', 'kind': 'pool', 'rect': [7.0, 20.5, 6.0, 3.0], 'depth_m': 1.4}]})
        self.assertEqual([A.page_kind(f) for f in saved['site']['garden']], ['green', 'pool'])
        self.assertEqual(saved['meta']['assumptions'].count(YARD_NOTE), 1)
        self.assertEqual(saved['meta']['assumptions'].count(POOL_NOTE), 1)
        self.assertEqual(saved['floors'][GROUND]['rooms'], before['floors'][GROUND]['rooms'])
        view = S.view(self.store, PROJECT, ACTOR)
        self.assertTrue(view['authority']['can_approve_concept'], view['review_findings'])
        self.assertIn(POOL_NOTE, view['planning_assumptions'])

        # A later edit that converts nothing never repeats the disclosure.
        again = copy.deepcopy(saved)
        again['floors'][GROUND]['rooms'][0]['name'] = 'مدخل'
        second = self.chat(edited, again)
        kept = S.workspace(self.store, PROJECT, ACTOR).get(second).model
        self.assertEqual(kept['site'], saved['site'])
        self.assertEqual(kept['meta']['assumptions'].count(POOL_NOTE), 1)

        approved = execute_persisted_plan_command(self.store, PROJECT, {
            'action': 'approve', 'expected_head': second, 'confirmed': True, 'acknowledge_concept_only': True},
            actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        self.assertEqual(approved['baseline'], second)
        for fmt in ('svg', 'gltf'):
            result = S.artifact(self.store, PROJECT, ACTOR,
                                {'action': 'artifact', 'revision_id': second, 'format': fmt, 'level_index': 0})
            self.assertTrue(base64.b64decode(result['data_base64']), fmt)

    def test_designer_villa_pool_yard_room_becomes_a_pool_and_its_walk(self):
        # The pilot villa's own program: two floors and a roof annex (three storeys in its
        # model); the brief is compared with the design since review 2026-12-01 (#1).
        row = {'id': '44444444-4444-4444-8444-444444444444', 'expected_head': None,
               'resume_command': {'brief': 'فيلا دورين وملحق علوي'}}
        v1 = DW.admit(self.store, PROJECT, ACTOR, row, designer_villa())
        self.assertTrue(S.view(self.store, PROJECT, ACTOR)['authority']['can_approve_concept'])
        before = S.workspace(self.store, PROJECT, ACTOR).get(v1).model
        self.assertNotIn('garden', before['site'])
        candidate = copy.deepcopy(before)
        candidate['floors']['level_0']['rooms'].append(pool_yard())

        # What the auditor saw: the pool's yard kept as a room, and V2 blocked until it reached the
        # entrance. A garden is no room to be reached (audit 25 Dec 2026): walled in, it is told.
        raw = PlanLockWorkspace(verifier=existing_geometry_verifier)
        revision = S.workspace(self.store, PROJECT, ACTOR).get(v1)
        kept = raw.review(raw.propose(candidate, brief=revision.brief,
                                      requirements=json.loads(revision.requirements_json),
                                      expected_head=None, note='raw').id)
        yard = ['level_0', 'level_0_pool_yard_1']
        self.assertNotIn(yard, [i.get('room_ref') for i in kept['issues']])
        self.assertEqual([i['message'].split(' في ')[0] for i in kept['advisories'] if i.get('room_ref') == yard
                          and i['code'] == 'RESIDENTIAL_ACCESS_DISCONNECTED'],
                         ['لا باب ولا بوابة إلى «حديقة خلفية - مسبح وممشى»'])

        v2 = self.chat(v1, candidate, DESIGNER_REQUEST)
        saved = S.workspace(self.store, PROJECT, ACTOR).get(v2).model
        self.assertNotIn('level_0_pool_yard_1', {r['id'] for r in rooms_of(saved)})
        self.assertEqual(saved['site']['garden'], [
            {'id': 'pool_1', 'name': 'مسبح', 'kind': 'pool', 'rect': [6.0, 23.6, 8.0, 4.0]}])
        self.assertEqual(saved['site']['paths'], [{'id': 'path_1', 'rect': [4.8, 22.4, 10.4, 6.4]}])
        self.assertEqual(saved['site']['features'], before['site']['features'])
        self.assertEqual(A.page_kind(saved['site']['garden'][0]), 'pool')
        notes = [n for n in saved['meta']['assumptions'] if n not in before['meta']['assumptions']]
        self.assertEqual(notes, [
            'حُوِّل «حديقة خلفية - مسبح وممشى» (10.4 × 6.4 م)، وهو فراغ خارجي رُسم غرفةً، إلى ممشى حول المسبح '
            'ضمن عناصر الموقع ليظهر في المخطط والمجسّم ولا يُعامل غرفةً.',
            'نُقل المسبح المضاف (8 × 4 م) إلى عناصر الموقع ليظهر في المخطط والمجسّم.'])
        self.assertEqual(saved['floors']['level_0']['rooms'], before['floors']['level_0']['rooms'])
        view = S.view(self.store, PROJECT, ACTOR)
        self.assertTrue(view['authority']['can_approve_concept'], view['review_findings'])
        # Open to the air (walls "none") the same room is caught by its name and id as well.
        self.assertEqual(A.lift_outdoor(dict(candidate, floors=dict(candidate['floors'], level_0={
            'rooms': before['floors']['level_0']['rooms'] + [pool_yard(walls='none')]})))['site'], saved['site'])

    def test_generated_backyard_room_moves_to_the_site_before_the_default_roof(self):
        building = model()
        building['floors']['ground']['rooms'].append(backyard((0, 10, 20, 8)))
        rid = S.generate_and_save(self.store, PROJECT, ACTOR, generation_command(), runner=Runner(building))
        saved = S.workspace(self.store, PROJECT, ACTOR).get(rid).model
        self.assertEqual(saved['site']['garden'], [
            {'id': 'garden_1', 'name': 'الفناء الخلفي', 'kind': 'garden', 'rect': [0.0, 10.0, 20.0, 8.0]},
            {'id': 'pool_1', 'name': 'مسبح', 'kind': 'pool', 'rect': [5.5, 11.25, 6.0, 3.0], 'depth_m': 1.4}])
        self.assertEqual({r['id'] for r in saved['floors']['ground']['rooms']}, {'a', 'b'})
        roof = next(l['template'] for l in saved['levels'] if l.get('kind') == 'roof')
        self.assertEqual({r['id'] for r in saved['floors'][roof]['rooms']}, {'roof_a', 'roof_b'})
        self.assertTrue(S.view(self.store, PROJECT, ACTOR)['authority']['can_approve_concept'])


class Rules(unittest.TestCase):
    def test_internal_courtyards_walled_gardens_and_parking_are_untouched(self):
        building = model()
        building['site'] = {'w': 40, 'd': 40}
        palm = {'id': 'palm', 'kind': 'palm', 'name': 'نخلة', 'x': 1, 'z': 1, 'w': 2, 'd': 2}
        building['floors']['ground']['rooms'] += [
            {'id': 'courtyard', 'name': 'فناء داخلي', 'role': 'courtyard', 'walls': ['N', 'S', 'E', 'W'],
             'rect': [0, 10, 6, 6], 'objects': [copy.deepcopy(palm)]},
            {'id': 'inner_garden', 'name': 'حديقة داخلية', 'role': 'garden', 'walls': 'none',
             'rect': [8, 10, 6, 6], 'objects': [copy.deepcopy(palm)]},
            {'id': 'walled_garden', 'name': 'الحديقة', 'role': 'garden', 'walls': 'full',
             'rect': [16, 10, 6, 6]},
            {'id': 'parking', 'name': 'موقف السيارات', 'role': 'parking', 'walls': 'none', 'rect': [24, 10, 6, 6]},
            {'id': 'pool_hall', 'name': 'صالة المسبح', 'role': 'living', 'walls': ['N', 'S', 'E', 'W'],
             'rect': [0, 18, 10, 8], 'objects': [{'kind': 'pool', 'x': 5, 'z': 4, 'w': 6, 'd': 3}]},
            {'id': 'garden_store', 'name': 'مخزن الحديقة', 'role': 'storage', 'walls': 'none',
             'rect': [12, 18, 4, 4], 'objects': [{'kind': 'planter', 'x': 1, 'z': 1, 'w': 1, 'd': 1}]},
            # A walled pool room the house opens onto (a door on the wall it shares with the gym).
            {'id': 'gym', 'name': 'نادي', 'role': 'gym', 'rect': [32, 0, 8, 8],
             'doors': [{'id': 'gym-pool', 'edge': 'S', 'offset': 4, 'width': 1, 'height': 2.1}]},
            {'id': 'pool_room', 'name': 'المسبح', 'role': 'pool', 'rect': [32, 8, 8, 6], 'doors': [],
             'objects': [{'kind': 'pool', 'x': 4, 'z': 3, 'w': 6, 'd': 3}]}]
        # A garden with rooms on all four sides is an internal courtyard, whatever its name.
        ring = {'meta': {'type': 'villa'}, 'site': {'w': 30, 'd': 30},
                'levels': [{'index': 0, 'template': 'g'}],
                'floors': {'g': {'rooms': [
                    {'id': 'n', 'role': 'living', 'rect': [0, 0, 30, 5]},
                    {'id': 's', 'role': 'bedroom', 'rect': [0, 15, 30, 5]},
                    {'id': 'w', 'role': 'kitchen', 'rect': [0, 5, 5, 10]},
                    {'id': 'e', 'role': 'majlis', 'rect': [25, 5, 5, 10]},
                    {'id': 'garden', 'name': 'حديقة', 'role': 'garden', 'walls': 'none', 'rect': [5, 5, 20, 10],
                     'objects': [copy.deepcopy(palm)]}]}}}
        school = model()
        school['meta']['type'] = 'school'
        school['floors']['ground']['rooms'].append(dict(backyard((0, 10, 20, 8)), role='playground'))
        for value in (building, ring, school):
            with self.subTest(value=value['meta']['type']):
                snapshot = copy.deepcopy(value)
                self.assertIs(A.lift_outdoor(value), value)
                self.assertEqual(value, snapshot)

    def test_live_example_pool_room_becomes_the_pool_never_a_garden(self):
        # Live 2026-12-12, project 30f6bdd7: a written edit on the «فيلا بمسبح» ready example
        # («أضف حديقة أمامية بين المواقف والمدخل، ولا تغيّر مقاسات الغرف.») came back unchanged,
        # and this net turned the open-air room «المسبح» (role pool, id level_0_garden_pool,
        # no pool object) into a green «حديقة» by the «garden» in its id: the pool was gone.
        # The three open-air rooms are the example's, as saved live.
        building = model()
        building['site'] = {'w': 25, 'd': 30}
        seating = {'id': 'level_0_seating_shaded', 'name': 'جلسة خارجية مظللة', 'rect': [2, 19.6, 6, 4.4],
                   'role': 'terrace', 'doors': [], 'shade': {'h': 3, 'kind': 'pergola'}, 'walls': 'none',
                   'windows': []}
        deck = {'id': 'level_0_garden_deck', 'name': 'سطح المسبح', 'rect': [8, 19.6, 15, 1.6], 'role': 'deck',
                'doors': [], 'walls': 'none', 'windows': []}
        pool = {'id': 'level_0_garden_pool', 'name': 'المسبح',
                'pool': {'depth_deep_m': 1.8, 'depth_shallow_m': 1.2},
                'rect': [8, 21.2, 13, 4], 'role': 'pool', 'doors': [], 'walls': 'none', 'windows': []}
        building['floors']['ground']['rooms'] += [seating, deck, pool]
        out = A.lift_outdoor(building)
        self.assertEqual(out['site']['garden'], [
            {'id': 'pool_1', 'name': 'المسبح', 'kind': 'pool', 'rect': [8.0, 21.2, 13.0, 4.0], 'depth_m': 1.8}])
        self.assertEqual(A.page_kind(out['site']['garden'][0]), 'pool')
        self.assertFalse(any(g.get('kind') == 'garden' for g in out['site']['garden']))
        self.assertEqual([r['id'] for r in out['floors']['ground']['rooms']],
                         ['a', 'b', 'level_0_seating_shaded', 'level_0_garden_deck'])
        self.assertEqual(out['meta']['assumptions'], [
            'نُقل «المسبح» (13 × 4 م)، وقد رُسم غرفةً مكشوفة، إلى عناصر الموقع مسبحًا بالمقاس والمكان نفسيهما'
            ' ليظهر في المخطط والمجسّم ولا يُعامل غرفةً.'])
        self.assertNotIn('حديقة', ' '.join(out['meta']['assumptions']))
        # The pool the brief check counts survives the move (it reads site pools and pool rooms).
        import acs_brief_check as BC
        for value in (building, out):
            self.assertIn([8.0, 21.2, 13.0, 4.0], [[float(v) for v in r] for r in BC._pools(value)])
        # A pool yard, a pool deck or a pool walk is not the pool itself; an indoor pool keeps its room.
        for room in ({'role': 'pool_yard', 'name': 'ساحة المسبح'}, {'role': 'deck', 'name': 'سطح المسبح'},
                     {'role': 'pool', 'name': 'مسبح وحديقة'}, {'role': 'pool', 'name': 'ممشى المسبح'},
                     {'role': 'pool', 'name': 'مسبح داخلي'}, {'role': 'living', 'name': 'الصالة'}):
            with self.subTest(room=room):
                self.assertFalse(A.pool_itself(room))
        for room in ({'role': 'pool', 'name': 'المسبح'}, {'role': 'swimming_pool', 'name': ''},
                     {'role': '', 'name': 'حوض سباحة'}, {'role': 'other', 'name': 'مسبح الأطفال'}):
            with self.subTest(room=room):
                self.assertTrue(A.pool_itself(room))
        # A pool room's stated depth wins over its deep end; none stated keeps the site default.
        self.assertEqual(A._room_pool_depth({'depth_m': 1.4, 'pool': {'depth_deep_m': 1.8}}), 1.4)
        self.assertEqual(A._room_pool_depth({'pool': {'depth': 1.6}}), 1.6)
        self.assertIsNone(A._room_pool_depth({'pool': {}}))

    def test_an_open_air_pool_room_is_the_pool_whatever_its_id(self):
        # Before 2026-12-25 only the «garden» in the example's id moved it: the same open-air room
        # with the id «pool» stayed a room of the house, with no door to it.
        for room_id, role, name in (('pool', 'pool', 'المسبح'), ('level_0_7', 'swimming_pool', 'مسبح خارجي'),
                                    ('level_0_7', '', 'حوض سباحة')):
            with self.subTest(id=room_id, role=role):
                building = model()
                building['site'] = {'w': 25, 'd': 30}
                building['floors']['ground']['rooms'].append(
                    {'id': room_id, 'name': name, 'role': role, 'rect': [8, 21, 8, 4], 'walls': 'none'})
                out = A.lift_outdoor(building)
                self.assertNotIn(room_id, [r['id'] for r in out['floors']['ground']['rooms']])
                self.assertEqual([(g['kind'], g['rect']) for g in out['site']['garden']],
                                 [('pool', [8.0, 21.0, 8.0, 4.0])])
        # With walls it is a pool hall of the house, and an indoor one stays whatever its walls.
        for room in ({'id': 'pool', 'name': 'المسبح', 'role': 'pool'},
                     {'id': 'pool', 'name': 'مسبح داخلي', 'role': 'pool', 'walls': 'none'}):
            building = model()
            building['site'] = {'w': 25, 'd': 30}
            building['floors']['ground']['rooms'].append(dict(room, rect=[8, 21, 8, 4]))
            self.assertIs(A.lift_outdoor(building), building)

    def test_an_open_indoor_space_never_becomes_a_garden(self):
        # An open living or dining area that looks at the garden is named for it and stays a room.
        for room in ({'id': 'garden_living', 'name': 'صالة تطل على الحديقة', 'role': 'living'},
                     {'id': 'garden_dining', 'name': 'طعام الحديقة', 'role': 'dining'},
                     {'id': 'garden_play', 'name': 'منطقة ألعاب الأطفال', 'role': 'playroom'},
                     {'id': 'garden_hall', 'name': 'ممر الحديقة', 'role': 'corridor'},
                     {'id': 'garden_gym', 'name': 'نادي', 'role': 'gym'},
                     {'id': 'kitchen', 'name': 'مطبخ الحديقة', 'role': 'kitchen'}):
            with self.subTest(room=room['id']):
                building = model()
                building['site'] = {'w': 25, 'd': 30}
                building['floors']['ground']['rooms'].append(dict(room, rect=[8, 21, 8, 4], walls='none'))
                self.assertIs(A.lift_outdoor(building), building)

    def test_a_garden_or_a_pool_moves_to_the_site_whatever_its_outdoor_role_is_called(self):
        # 2026-12-25: with a role off a short list («outdoor_area», «open_area», «recreation»), the back
        # garden stayed a room of the house and the villa could no longer be approved.
        for role in ('yard', 'outdoor', 'outdoor_area', 'outdoor_space', 'outdoor_seating', 'outdoor_living',
                     'open_area', 'green', 'planting', 'amenity', 'recreation', 'leisure', 'play', 'sports', 'site', ''):
            for name, kind in (('الحديقة الخلفية', 'garden'), ('المسبح', 'pool')):
                with self.subTest(role=role, name=name):
                    building = model()
                    building['site'] = {'w': 25, 'd': 30}
                    building['floors']['ground']['rooms'].append(
                        {'id': 'level_0_back', 'name': name, 'role': role, 'rect': [8, 21, 8, 4], 'walls': 'none'})
                    out = A.lift_outdoor(building)
                    self.assertNotIn('level_0_back', [r['id'] for r in out['floors']['ground']['rooms']])
                    self.assertEqual([g['kind'] for g in out['site']['garden']], [kind])

    def test_pool_object_in_a_real_room_moves_at_its_plot_coordinates(self):
        building = model()
        family = {'id': 'family', 'name': 'الصالة', 'role': 'living', 'walls': ['N', 'S', 'E', 'W'],
                  'rect': [2, 10, 12, 8], 'doors': [], 'windows': [], 'objects': [
                      {'id': 'p1', 'kind': 'pool', 'name': 'مسبح', 'x': 7, 'z': 4, 'w': 6, 'd': 3, 'depth': 1.2},
                      {'id': 'sofa', 'kind': 'sofa', 'x': 2, 'z': 2},
                      {'id': 'deck', 'kind': 'deck', 'name': 'سطح المسبح', 'x': 7, 'z': 4, 'w': 8, 'd': 5},
                      {'id': 'ladder', 'kind': 'ladder', 'name': 'سلم المسبح', 'x': 4, 'z': 3, 'w': .5, 'd': .5},
                      {'id': 'indoor', 'kind': 'pool', 'name': 'مسبح داخلي', 'x': 3, 'z': 3, 'w': 2, 'd': 2},
                      {'id': 'unsized', 'kind': 'pool', 'x': 3, 'z': 3},
                      {'id': 'skew', 'kind': 'pool', 'x': 3, 'z': 3, 'w': 2, 'd': 2, 'rot': 45},
                      {'id': 'twins', 'kind': 'pool', 'x': 3, 'z': 3, 'w': 2, 'd': 2, 'count': 2},
                      {'id': 'off-plot', 'kind': 'pool', 'x': 30, 'z': 3, 'w': 2, 'd': 2}]}
        building['floors']['ground']['rooms'].append(family)
        rooms = building['floors']['ground']['rooms']
        rooms[1]['objects'] = [{'id': 'turned', 'kind': 'swimming_pool', 'name': 'المسبح', 'x': 4, 'z': 4,
                                'w': 4, 'd': 2, 'rot': 90, 'depth_m': 1.6}]
        rooms[0]['objects'] = [{'id': 'centred', 'kind': 'مسبح', 'w': 2, 'd': 2}]
        out = A.lift_outdoor(building)
        self.assertEqual(out['site']['garden'], [
            {'id': 'pool_1', 'name': 'مسبح', 'kind': 'pool', 'rect': [3.0, 3.0, 2.0, 2.0]},
            {'id': 'pool_2', 'name': 'المسبح', 'kind': 'pool', 'rect': [13.0, 2.0, 2.0, 4.0], 'depth_m': 1.6},
            {'id': 'pool_3', 'name': 'مسبح', 'kind': 'pool', 'rect': [6.0, 12.5, 6.0, 3.0], 'depth_m': 1.2}])
        kept = {r['id']: r for r in out['floors']['ground']['rooms']}
        self.assertEqual(kept['a']['objects'], [])
        self.assertEqual(kept['b']['objects'], [])
        self.assertEqual([o['id'] for o in kept['family']['objects']],
                         ['sofa', 'deck', 'ladder', 'indoor', 'unsized', 'skew', 'twins', 'off-plot'])
        self.assertEqual({k: v for k, v in kept['family'].items() if k != 'objects'},
                         {k: v for k, v in family.items() if k != 'objects'})
        notes = [n for n in out['meta'].get('assumptions', []) if n.startswith('نُقل المسبح')]
        self.assertEqual(notes, ['نُقل المسبح المضاف (2 × 2 م) إلى عناصر الموقع ليظهر في المخطط والمجسّم.',
                                 'نُقل المسبح المضاف (2 × 4 م) إلى عناصر الموقع ليظهر في المخطط والمجسّم.',
                                 'نُقل المسبح المضاف (6 × 3 م) إلى عناصر الموقع ليظهر في المخطط والمجسّم.'])

        # The chat admission seam applies the same move before saving.
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        head = base_head(ws)
        revision = admit_bound_chat_edit_candidate(ws, [{'text': POOL_REQUEST}], expected_head=head.id,
                                                   candidate=building)
        self.assertEqual(revision.model['site']['garden'], out['site']['garden'])

    def test_review_67_a_basement_pool_stays_indoors(self):
        # The lowest level is a basement (kind, negative index or below grade): its
        # gym's pool is an indoor pool, never moved to the garden.
        def villa(levels):
            return {'meta': {'type': 'villa'}, 'site': {'w': 30, 'd': 30}, 'levels': levels,
                    'floors': {'ground': {'rooms': [{'id': 'living', 'name': 'صالة', 'role': 'living',
                                                     'rect': [0, 0, 10, 10]}]},
                               'basement': {'rooms': [{'id': 'gym', 'name': 'نادي رياضي', 'role': 'gym',
                                                       'rect': [0, 1, 10, 8], 'objects': [
                                                           {'id': 'private_pool', 'kind': 'pool', 'x': 3, 'z': 3,
                                                            'w': 4, 'd': 2, 'depth_m': 1.2}]}]}}}
        ground = {'index': 0, 'template': 'ground', 'elevation': 0}
        for label, levels in (
                ('kind and negative index', [ground, {'index': -1, 'template': 'basement', 'kind': 'basement',
                                                      'elevation': -3.2}]),
                ('index 0 below a ground at index 1', [{'index': 0, 'template': 'basement', 'kind': 'basement',
                                                        'elevation': -3.2}, dict(ground, index=1)]),
                ('elevation alone', [dict(ground, index=1), {'index': 0, 'template': 'basement', 'elevation': -3.2}])):
            with self.subTest(label):
                building = villa(levels)
                self.assertEqual(A.ground_template(building), 'ground')
                self.assertIs(A.lift_outdoor(building), building)
        # Only basements: no floor holds the garden.
        self.assertIsNone(A.ground_template(villa([{'index': -1, 'template': 'basement', 'kind': 'basement'}])))
        # The basement test is the zoning check's, restated (server modules do not import it).
        from acs_dwelling_zoning import level_kind
        building = villa([ground])
        for level in (ground, dict(ground, index=1), {'index': -1, 'template': 'ground'},
                      {'index': 0, 'template': 'ground', 'elevation': -1.0},
                      {'index': 0, 'template': 'ground', 'elevation': -0.9}, {'index': 0, 'template': 'ground', 'id': 'B1'},
                      {'index': 0, 'template': 'ground', 'id': 'lb1'}, {'index': 0, 'template': 'ground', 'name': 'القبو'},
                      {'index': 0, 'template': 'ground', 'name': 'تحت مستوى الأرض'},
                      {'index': 0, 'template': 'ground', 'name': 'Cellar'}, {'index': 0, 'template': 'ground', 'kind': 'Basement'},
                      {'index': 0, 'template': 'ground', 'name': 'الدور الأرضي'}):
            with self.subTest(level=level):
                self.assertEqual(A._basement(level), level_kind(building, level) == 'basement')

    def test_a_walk_asked_around_a_pool_in_a_large_garden_is_a_disclosed_ring(self):
        building = model()
        garden = {'id': 'back', 'name': 'حديقة مع ممشى حول المسبح', 'role': 'garden', 'walls': 'none',
                  'rect': [0, 10, 20, 8], 'objects': [{'kind': 'pool', 'name': 'مسبح', 'x': 10, 'z': 4, 'w': 6, 'd': 3}]}
        building['floors']['ground']['rooms'].append(garden)
        out = A.lift_outdoor(building)
        self.assertEqual(out['site']['garden'], [
            {'id': 'garden_1', 'name': 'حديقة', 'kind': 'garden', 'rect': [0.0, 10.0, 20.0, 8.0]},
            {'id': 'pool_1', 'name': 'مسبح', 'kind': 'pool', 'rect': [7.0, 12.5, 6.0, 3.0]}])
        self.assertEqual(out['site']['paths'], [{'id': 'path_1', 'rect': [5.8, 11.3, 8.4, 5.4]}])
        self.assertIn('افتراض: ممشى حول المسبح بعرض 1.2 م داخل «حديقة مع ممشى حول المسبح» لأن عرضه غير محدد؛ '
                      'عدّله إن لزم.', out['meta']['assumptions'])
        # The page would read the room's own name as a pool, so the green entry is named «حديقة».
        self.assertEqual([A.page_kind(f) for f in out['site']['garden']], ['green', 'pool'])
        # An open room known only by a pool-yard id is a garden too.
        bare = model()
        bare['floors']['ground']['rooms'].append({'id': 'level_0_pool_yard_1', 'name': 'X', 'walls': 'none',
                                                  'rect': [0, 10, 20, 8]})
        self.assertEqual(A.lift_outdoor(bare)['site']['garden'], [
            {'id': 'garden_1', 'name': 'X', 'kind': 'garden', 'rect': [0.0, 10.0, 20.0, 8.0]}])

    def test_a_candidate_already_using_site_garden_is_unchanged(self):
        building = model()
        building['site'].update(
            garden=[{'id': 'pool_1', 'kind': 'pool', 'name': 'مسبح', 'rect': [9.6, 11.4, 5, 3], 'depth_m': 1.4},
                    {'id': 'lawn', 'name': 'حديقة', 'rect': [0, 10, 20, 8]}],
            paths=[{'id': 'walk', 'rect': [8, 8, 2, 2]}],
            gates=[{'id': 'gate', 'name': 'بوابة', 'edge': 'S', 'x': 10, 'width': 3}])
        snapshot = copy.deepcopy(building)
        self.assertIs(A.lift_outdoor(building), building)
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        head = base_head(ws)
        revision = admit_bound_chat_edit_candidate(ws, [{'text': POOL_REQUEST}], expected_head=head.id,
                                                   candidate=building)
        self.assertEqual(revision.model['site'], snapshot['site'])
        self.assertEqual(revision.model['meta'].get('assumptions'), snapshot['meta'].get('assumptions'))
        self.assertEqual(revision.model['floors'], snapshot['floors'])
        self.assertTrue(ws.review(revision.id)['can_approve'])


class Prompts(unittest.TestCase):
    KEYS = ('site.garden', 'site.paths', 'site.gates')

    def test_indoor_corridor_edit_is_distinct_from_a_site_path(self):
        request = 'وسّع الممر الداخلي لغرفة الأجداد وحافظ على السريرين'
        with patch.object(U, 'call_llm', side_effect=RuntimeError('offline')) as call:
            with self.assertRaisesRegex(RuntimeError, 'offline'):
                U.apply_notes(model(), [{'text': request}])
        self.assertEqual(call.call_count, 1)
        self.assertEqual(call.call_args.kwargs['stage'], 'edit')
        prompt = call.call_args.args[0]
        self.assertEqual(prompt.count(request), 1)
        for rule in ('role=corridor', 'ممر خارجي', 'عرض المرور الصافي', 'مجال فتحها',
                     'دون عبور غرفة نوم أخرى', 'عدد الأسرّة', 'bed_single'):
            self.assertIn(rule, prompt)
        system = U.system_prompt('villa')
        self.assertIn('جهة الشارع الفعلية', system)
        self.assertIn('ممر داخلي (role=corridor)', system)
        self.assertIn('الممرات الخارجية', system)

    def test_chat_edit_prompt_and_schema_name_the_site_keys(self):
        sent = []

        def provider(prompt, **kwargs):
            sent.append((prompt, kwargs))
            raise RuntimeError('offline: no provider call')

        with patch.object(U, 'call_llm', side_effect=provider):
            with self.assertRaises(RuntimeError):
                U.apply_notes(model(), [{'text': POOL_REQUEST}])
        self.assertEqual(len(sent), 1)
        prompt, kwargs = sent[0]
        for key in self.KEYS:
            self.assertIn(key, prompt)
        self.assertIn('لا غرفة جديدة ولا عنصراً في objects', prompt)
        self.assertIn('بإحداثيات الأرض', prompt)
        # The chat edit's system prompt is the schema for its building type.
        system = U.system_prompt(kwargs['btype'])
        for key in ('"garden"', '"paths"', '"gates"', 'site.garden', 'site.paths', 'site.gates'):
            self.assertIn(key, system)
        self.assertIn('عناصر الموقع الخارجية ليست غرفاً ولا objects', system)
        self.assertIn('لا غرفاً ولا objects', U.RESIDENTIAL_MASSING_RULE)

    def test_quick_generator_prompt_names_the_site_keys(self):
        for program in (R.ROOM_PROGRAM, R.ROOM_PROGRAM_PLOT):
            self.assertTrue(program.endswith(R.SITE_FEATURES))
        text = ' '.join(R.SITE_FEATURES.split())
        self.assertIn('الممرات الخارجية', text)
        for key in self.KEYS:
            self.assertIn(key, text)
        self.assertIn('لا غرف ولا zones ولا objects', text)
        self.assertIn('بإحداثيات الأرض كمستطيلات الغرف', text)
        self.assertIn('الفناء الداخلي المحاط بالمبنى وحده غرفة', text)
        # What the quick generator actually sends, for a villa with and without plot rules.
        sent = []

        def provider(prompt, **kwargs):
            sent.append(prompt)
            raise RuntimeError('offline: no provider call')

        brief = 'فيلا سكنية من دور واحد فيها مسبح وحديقة خلفية'
        for plot in (None, REAR_YARD_PLOT):
            with patch('acs_plan_bridge.generate_candidate', side_effect=provider):
                with self.assertRaises(RuntimeError):
                    S.generate_plan_candidate(brief, copy.deepcopy(SITE_SIZE), 'A', 3, plot=plot)
        self.assertEqual(len(sent), 2)
        for prompt in sent:
            self.assertIn(R.SITE_FEATURES, prompt)


if __name__ == '__main__':
    unittest.main(verbosity=2)
