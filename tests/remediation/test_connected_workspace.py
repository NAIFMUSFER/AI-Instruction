"""Connected lifecycle on temporary stores; no production identity or provider."""
from __future__ import annotations
import asyncio
import base64
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_workspace_service as S
import acs_workspace_http as H
from acs_plan_review import PlanError
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from acs_plan_persisted_commands import execute_persisted_plan_command
from acs_provider_budget import limited, consume

PROJECT = '11111111-1111-4111-8111-111111111111'
ACTOR = '22222222-2222-4222-8222-222222222222'
JOB = '33333333-3333-4333-8333-333333333333'


def model(kind='residential'):
    return {'meta': {'type': kind, 'name': 'Synthetic acceptance'},
        'site': {'w': 20, 'd': 20}, 'floor_height': 4, 'wall_h': 3.8, 'wall_t': .2,
        'levels': [{'index': 0, 'template': 'ground'}],
        'floors': {'ground': {'rooms': [
            {'id': 'a', 'role': 'storage' if kind == 'warehouse' else 'living', 'name': 'A', 'walls': 'none',
             'rect': [0, 0, 8, 8], 'doors': [] if kind=='warehouse' else [{'id':'d-a','edge':'S','offset':2,'width':1,'height':2.2,'material':'wood'}], 'windows': [],
             'points': [{'id':'light-a','type':'light','x':4,'z':4}]},
            {'id': 'b', 'role': 'staging' if kind == 'warehouse' else 'bedroom', 'name': 'B', 'walls': 'none',
             'rect': [10, 0, 8, 8], 'doors': [] if kind=='warehouse' else [{'id':'d-b','edge':'S','offset':2,'width':1,'height':2.2,'material':'wood'}], 'windows': [],
             'points': [{'id':'light-b','type':'light','x':4,'z':4}]},
        ]}}}


def approvable(kind='residential'):
    """model(kind), and for a warehouse a staff exit on the storage's west wall: FB-01's
    interim exit gate holds approval of a warehouse with no personnel exit
    (WAREHOUSE_NO_PERSONNEL_EXIT). model() itself keeps no door, which the local
    overlap placement needs."""
    building = model(kind)
    if kind == 'warehouse':
        building['floors']['ground']['rooms'][0]['doors'] = [
            {'id': 'exit-a', 'edge': 'W', 'offset': 2, 'width': 1, 'height': 2.2, 'material': 'steel'}]
    return building


def command():
    return {'action': 'generate', 'job_id': JOB, 'brief': 'موقع بعرض 20 متر',
            'requirements': [{'id': 'width', 'metric': 'site_width_m', 'expected': 20, 'source': 'requested', 'evidence': '20', 'confirmed': True}],
            'expected_head': None, 'option': 'A', 'confirmed': True, 'max_provider_calls': 3}


def stair_core_model():
    """Dimensioned synthetic core; a room name alone supplies no stair geometry."""
    building = model()
    building.update(floor_height=3.2, wall_h=3.0)
    building['meta']['assumptions'] = ['Synthetic core dimensions; conceptual review only.']
    for room in building['floors']['ground']['rooms']:
        room['walls'] = []      # open floor to the stair, not a hall whose outline the sheets wall in
    building['floors']['ground']['rooms'].append({
        'id': 'stair-core', 'name': 'الدرج', 'role': 'stairs', 'core_id': 'vertical-core',
        # 5 x 5 m: the comfortable default stair (2.1 x 4.7 m) fits it (review 2026-12-01 #6).
        # Against room A, whose door meets its own: upstairs a gap there would be a fall.
        'rect': [0, 8, 5, 5], 'walls': ['N', 'S', 'E', 'W'],
        'doors': [{'id': 'stair-entry', 'edge': 'N', 'offset': 2, 'width': 1, 'height': 2.2}],
        'windows': [], 'points': [{'id': 'stair-light', 'type': 'light', 'x': 2, 'z': 2}],
    })
    building['floors']['upper'] = copy.deepcopy(building['floors']['ground'])
    building['levels'] = [
        {'id': 'level-ground', 'index': 0, 'template': 'ground', 'elevation': 0},
        {'id': 'level-upper', 'index': 1, 'template': 'upper', 'elevation': 3.2},
    ]
    return building


class Runner:
    def __init__(self, building):
        self.building, self.calls = building, []

    def run(self, target, kwargs, **controls):
        self.calls.append((target, kwargs, controls))
        return {'building': copy.deepcopy(self.building), 'provider_calls': 1}


class ReadingStore(SQLitePlanStoreAdapter):
    """The SQLite store with the two PostgREST tables a repeated reading looks in
    (acs_plan_sources, acs_workspace_jobs), as the owner's own RLS shows them."""

    def __init__(self, db):
        super().__init__(db)
        self.sources, self.jobs = [], []

    def _request(self, method, path, payload=None, **kwargs):
        assert method == 'GET', (method, path)
        from urllib.parse import unquote
        path = unquote(path)
        def value(key):
            import re
            return re.search(r'[?&]' + key + r'=([^&]*)', path).group(1)
        if path.startswith('/rest/v1/acs_plan_sources'):
            if 'id=eq.' in path:
                return [r for r in self.sources if r['project_id'] == value('project_id').split('.', 1)[1]
                        and r['id'] == value('id').split('.', 1)[1]]
            shas = value('sha256')[4:-1].split(',')
            return [{k: r[k] for k in ('id', 'project_id', 'sha256', 'page')} for r in self.sources if r['sha256'] in shas]
        if path.startswith('/rest/v1/acs_workspace_jobs'):
            projects = value('project_id')[4:-1].split(',')
            return [copy.deepcopy(j) for j in sorted(self.jobs, key=lambda j: j['created_at'], reverse=True)
                    if j['project_id'] in projects and j['created_by'] == value('created_by').split('.', 1)[1]
                    and j['state'] == 'SUCCEEDED']
        raise AssertionError(path)


class TheSameFileIsReadOnce(unittest.TestCase):
    """Review 2026-12-01 #12: IMG_0972.png was read by two paid runs in two projects, and the
    readings differed by up to 1.2 m (one held a 115 m2 courtyard). A file the owner's earlier
    read took for the same request is not read again unless he asks."""
    OTHER = '66666666-6666-4666-8666-666666666666'
    SOURCE_A, SOURCE_B = '44444444-4444-4444-8444-444444444444', '77777777-7777-4777-8777-777777777777'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db = SQLitePlanStore(Path(self.temp.name) / 'plans.sqlite3')
        for project in (PROJECT, self.OTHER):
            db.create_project(project, owner_id=ACTOR)
        self.store = ReadingStore(db)
        row = {'sha256': 'a' * 64, 'page': 1, 'page_count': 1, 'preview_sha256': 'b' * 64,
               'preview_media_type': 'image/png', 'media_type': 'image/png', 'name': 'IMG_0972.png',
               'created_by': ACTOR}
        self.store.sources = [dict(row, id=self.SOURCE_A, project_id=self.OTHER),
                              dict(row, id=self.SOURCE_B, project_id=PROJECT)]

    def tearDown(self):
        self.temp.cleanup()

    def read(self, project, source, job, runner, **extra):
        rows = {r['id']: r for r in self.store.sources}
        # An upload names its type first, from the page's type picker (FB-01 re-review).
        command = dict(globals()['command'](), job_id=job, source_id=source, source_mode='preserve',
                       building_type='villa', **extra)
        with patch('acs_plan_sources.read_source', side_effect=lambda st, p, sid, part='original': (rows[sid], b'png')):
            rid = S.generate_and_save(self.store, project, ACTOR, command, runner=runner)
        self.store.jobs.append({'id': job, 'project_id': project, 'created_by': ACTOR, 'state': 'SUCCEEDED',
                                'revision_id': rid, 'resume_command': command, 'checkpoint': {'kind': 'start'},
                                'created_at': '2026-11-30T12:%02d:00Z' % len(self.store.jobs)})
        return rid

    def test_a_second_read_of_the_same_file_takes_the_first_reading_free(self):
        import acs_plan_sources as PS
        first = Runner(model())
        earlier = self.read(self.OTHER, self.SOURCE_A, '88888888-8888-4888-8888-888888888888', first)
        again = Runner(model('warehouse'))      # what a second paid read would have returned
        rid = self.read(PROJECT, self.SOURCE_B, JOB, again)
        self.assertEqual(again.calls, [], 'no provider call')
        saved = S.workspace(self.store, PROJECT, ACTOR).get(rid)
        kept = S.workspace(self.store, self.OTHER, ACTOR).get(earlier).model
        self.assertEqual(saved.model['floors'], kept['floors'], 'the same rooms, to the centimetre')
        self.assertTrue(saved.note.startswith(PS.REUSED_READING))
        self.assertTrue(saved.model['meta']['assumptions'][0].startswith(PS.REUSED_READING + ': قُرئ هذا الملف نفسه في مشروع آخر لك'))
        self.assertEqual(saved.model['meta']['acs_plan_source']['id'], self.SOURCE_B, "this project's own source")
        # Asked to read again, or another request: a new read.
        self.read(PROJECT, self.SOURCE_B, '99999999-9999-4999-8999-999999999999', again, reread=True,
                  expected_head=rid)
        self.assertEqual(len(again.calls), 1)
        self.read(PROJECT, self.SOURCE_B, 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', again, expected_head=self.store.jobs[-1]['revision_id'],
                  source_read={'north': 'down'})
        self.assertEqual(len(again.calls), 2, 'the north is part of the reading')
        with self.assertRaises(PlanError):
            S.generation_command(dict(command(), reread=True))   # only with a saved plan

    def test_unavailable_read_history_does_not_start_paid_read(self):
        runner = Runner(model())
        request = self.store._request

        def history_down(method, path, *args, **kwargs):
            if path.startswith('/rest/v1/acs_workspace_jobs?'):
                raise TimeoutError('synthetic timeout')
            return request(method, path, *args, **kwargs)
        with patch.object(self.store, '_request', history_down):
            with self.assertRaises(PlanError) as refused:
                self.read(PROJECT, self.SOURCE_B, JOB, runner)
        self.assertEqual(refused.exception.code, "STORE_UNAVAILABLE")
        self.assertEqual(runner.calls, [])

    def test_lost_receipt_of_free_reuse_never_starts_another_paid_read(self):
        import acs_plan_sources as PS
        runner = Runner(model())
        self.read(self.OTHER, self.SOURCE_A, '88888888-8888-4888-8888-888888888888', Runner(model()))
        save = self.store.save_revision

        def lost_reply(*args, **kwargs):
            save(*args, **kwargs)
            raise PlanError("STORE_UNAVAILABLE", "synthetic lost response")

        with patch.object(self.store, 'save_revision', lost_reply):
            with self.assertRaises(PlanError) as refused:
                self.read(PROJECT, self.SOURCE_B, JOB, runner)
        self.assertEqual(refused.exception.code, "STORE_UNAVAILABLE")
        self.assertEqual(runner.calls, [])
        self.assertIsNotNone(S.workspace(self.store, PROJECT, ACTOR).head)
        with patch.object(PS, 'prior_reading', return_value={'same_project': True}), \
                patch.object(S, 'admit_prior_reading', side_effect=refused.exception):
            with self.assertRaises(PlanError):
                H._reuse_design_reading(self.store, PROJECT, ACTOR, {}, {}, JOB, 'f' * 64)

    def test_a_design_from_a_file_read_before_opens_no_session(self):
        import acs_plan_sources as PS
        import acs_designer_workspace as DW
        # What he typed in a box beside the plan is his entry in a design read before too (27 Dec 2026).
        lines = ['المجموع 6 غرف نوم.']
        stored = {'action': 'design', 'job_id': '88888888-8888-4888-8888-888888888888',
                  'brief': DW.PLAN_BRIEF + '\n' + lines[0],
                  'expected_head': None, 'confirmed': True, 'source_id': self.SOURCE_A, 'source_mode': 'preserve',
                  'building_type': 'villa'}
        first = Runner(model())
        earlier = S.generate_and_save(self.store, self.OTHER, ACTOR, dict(command(), job_id=stored['job_id']), runner=first)
        self.store.jobs.append({'id': stored['job_id'], 'project_id': self.OTHER, 'created_by': ACTOR, 'state': 'SUCCEEDED',
                                'revision_id': earlier, 'resume_command': stored,
                                'checkpoint': {'kind': 'designer', 'session_id': 'sesn_0000000001'},
                                'created_at': '2026-11-30T12:20:29Z'})
        mine = DW.design_command(dict(stored, job_id=JOB, source_id=self.SOURCE_B, typed_lines=lines))
        inserted, patched = [], []
        with patch.object(H, '_insert_job', lambda store, project, row: inserted.append(row) or [row]), \
                patch.object(self.store, '_request', side_effect=lambda m, p, payload=None, **k:
                             patched.append(payload) if m == 'PATCH' else ReadingStore._request(self.store, m, p, payload)):
            row = H._reuse_design_reading(self.store, PROJECT, ACTOR, mine, DW.plan_options(mine), JOB, 'f' * 64)
        self.assertEqual((row['state'], row['checkpoint']['session_id']), ('SUCCEEDED', None))
        self.assertEqual(row['checkpoint']['reused_reading']['job_id'], stored['job_id'])
        self.assertEqual(patched[0]['state'], 'SUCCEEDED')
        view = H._job_view(row)['job']
        self.assertEqual((view['kind'], view['files']), ('design', False))
        self.assertTrue(view['notices'][0].startswith(PS.REUSED_READING), view['notices'])
        saved = S.workspace(self.store, PROJECT, ACTOR).get(row['revision_id'])
        self.assertEqual([(r['metric'], r['source_id']) for r in json.loads(saved.requirements_json)],
                         [('stated_room_count', 'brief:form')])
        saved = saved.model
        self.assertEqual(saved['floors'], S.workspace(self.store, self.OTHER, ACTOR).get(earlier).model['floors'])
        with self.assertRaises(PlanError):
            DW.design_command(dict(stored, job_id=JOB, source_id=None, reread=True))


class WorkspaceLifecycle(unittest.TestCase):
    def test_local_placement_preserves_sizes_data_and_spends_no_provider_calls(self):
        from acs_plan_overlap_repair import repair_overlap
        import acs_understand as U
        original = model('warehouse')
        rooms = original['floors']['ground']['rooms']
        for r in rooms: r['points'] = []
        rooms[1]['rect'][:2] = [2, 0]
        before = copy.deepcopy(original)
        with limited(1) as budget, patch.object(U, 'call_llm') as provider:
            consume()
            fixed = repair_overlap(original, 'مستودع', budget)
            again = repair_overlap(original, 'مستودع', budget)
            provider.assert_not_called()
            self.assertEqual(budget['used'], 1)
        self.assertEqual(fixed, again)
        self.assertEqual(S._geometry(fixed)[0], [])
        for old, new in zip(rooms, fixed['floors']['ground']['rooms']):
            self.assertEqual(old['rect'][2:], new['rect'][2:])
            new['rect'][:2] = old['rect'][:2]
        self.assertEqual(fixed, original)
        self.assertEqual(original, before)

    def test_local_placement_rejects_oversubscribed_generated_area(self):
        from acs_plan_overlap_repair import repair_overlap
        import acs_understand as U
        original = model('warehouse')
        for r in original['floors']['ground']['rooms']:
            r['points'] = []
            r['rect'] = [0, 0, 20, 20]
        with limited(6) as budget, patch.object(U, 'call_llm') as provider:
            with self.assertRaises(PlanError) as caught:
                repair_overlap(original, 'مستودع', budget)
            self.assertEqual(caught.exception.code, 'PLAN_GEOMETRY_AREA_EXCEEDS_SITE')
            self.assertIn('ولّدها النظام', S.geometry_failure_message(caught.exception.code))
            provider.assert_not_called()

    def test_local_placement_handles_24_zones_and_respects_scope(self):
        from acs_plan_overlap_repair import repair_overlap, place_nonoverlapping
        import acs_understand as U
        original = model('warehouse')
        original['site'] = {'w':100,'d':150}
        original['floors']['ground']['rooms'] = [
            {'id':str(i),'role':'storage','rect':[0,0,20,20],'walls':'none'} for i in range(24)]
        with limited(6) as budget, patch.object(U,'call_llm') as provider:
            fixed = repair_overlap(original, 'مستودع', budget)
            provider.assert_not_called()
        self.assertEqual(len(fixed['floors']['ground']['rooms']),24)
        self.assertEqual(S._geometry(fixed)[0],[])
        original['levels'].append({'index':1,'template':'ground'})
        self.assertIsNone(place_nonoverlapping(original))
        original['levels'].pop()
        original['floors']['ground']['rooms'][0]['points'] = [{'x':1,'z':1}]
        with limited(6) as budget, patch.object(U,'call_llm') as provider:
            self.assertEqual(repair_overlap(original,'مستودع',budget),original)
            provider.assert_not_called()

    @patch("acs_plan_overlap_repair.place_nonoverlapping", return_value=None)
    def test_overlap_repair_is_position_only_bounded_and_validated(self, placement):
        from acs_plan_overlap_repair import repair_overlap
        import acs_understand as U
        original = model('warehouse')
        for r in original['floors']['ground']['rooms']:
            r['points'] = []
        original['floors']['ground']['rooms'][1]['rect'][:2] = [2, 0]
        saved = copy.deepcopy(original)
        good = {'positions': [{'template':'ground','id':'a','x':0,'z':0},
                              {'template':'ground','id':'b','x':10,'z':0}]}
        def call(reply):
            def run(*args, **kwargs):
                consume()
                return json.dumps(reply)
            return run
        with limited(2) as budget, patch.object(U, 'call_llm', side_effect=call(good)) as provider:
            consume()  # initial planning already spent one approved call
            fixed = repair_overlap(original, 'مستودع صناعي', budget)
            self.assertEqual(budget['used'], 2)
            self.assertEqual(provider.call_count, 1)
            self.assertEqual(S._geometry(fixed)[0], [])
            restored = copy.deepcopy(fixed)
            restored['floors']['ground']['rooms'][1]['rect'][:2] = [2, 0]
            self.assertEqual(restored, original)
        self.assertEqual(original, saved)
        with limited(1) as budget, patch.object(U, 'call_llm') as provider:
            consume()
            self.assertEqual(repair_overlap(original, 'مستودع', budget), original)
            provider.assert_not_called()
        for bad in [ {'positions':good['positions'][:1]},
                     {'positions':good['positions']+[good['positions'][0]]},
                     {'positions':[dict(good['positions'][0], id='foreign'),good['positions'][1]]},
                     {'positions':[dict(good['positions'][0], width=1),good['positions'][1]]} ]:
            with limited(2) as budget, patch.object(U, 'call_llm', side_effect=call(bad)):
                with self.assertRaises(PlanError): repair_overlap(original, 'مستودع', budget)
        for x in [2, 50]:
            invalid = copy.deepcopy(good); invalid['positions'][1]['x'] = x
            with limited(2) as budget, patch.object(U, 'call_llm', side_effect=call(invalid)) as provider:
                self.assertEqual(repair_overlap(original, 'مستودع', budget), original)
                self.assertEqual(provider.call_count, 1)
        for candidate in [model('warehouse'), dict(original, site={'w':1,'d':1})]:
            with limited(2) as budget, patch.object(U, 'call_llm') as provider:
                self.assertEqual(repair_overlap(candidate, 'مستودع', budget), candidate)
                provider.assert_not_called()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = SQLitePlanStore(Path(self.temp.name) / 'plans.sqlite3')
        self.db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def generate(self, kind='residential'):
        runner = Runner(model(kind))
        rid = S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=runner)
        self.assertEqual(set(runner.calls[0][1]), {'brief', 'requirements', 'option', 'max_provider_calls'})
        # A polled background job: its own deadline, not the HTTP request's 840 s.
        from acs_generation_job import WORKSPACE_JOB_TIMEOUT_S
        self.assertEqual(runner.calls[0][2].get('timeout_s'), WORKSPACE_JOB_TIMEOUT_S)
        self.assertGreaterEqual(WORKSPACE_JOB_TIMEOUT_S, 1800)
        return rid

    def test_free_boundary_draft_retains_rooms_and_checks_gates(self):
        from acs_site_features import access_layout
        from test_site_access_contract import sample
        base = sample()
        base['site'] = {'w':20, 'd':25, 'streets':['E'], 'features':[{'kind':'path','id':'walk','rect':[17,3,3,1.4]},
                {'kind':'truck_court','id':'delivery','rect':[16,10,4,9]}], 'boundary_wall':False}
        first = S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=Runner(base))
        orig = S.workspace(self.store,PROJECT,ACTOR).get(first).model
        ped = dict(edge='E',start=3,width=1.4,use='person')
        car = dict(edge='E',start=12,width=5,use='vehicle')
        cmd = dict(action='add_boundary',height=2.4,expected_head=first,confirmed=True,gates=[ped,car])
        def save(**kw):
            return S.add_boundary(self.store,PROJECT,ACTOR,dict(cmd,**kw))
        for kwargs in [dict(gates=[]),dict(gates=[car]),dict(gates=[ped]),
                       dict(gates=[ped,dict(car,use='person')]),dict(gates=[ped,dict(car,start=5,width=2)]),
                       dict(confirmed=False),dict(height=True),dict(height=7),
                       dict(gates=[ped,ped]),dict(gates=[dict(car,start=23)]),dict(gates=[dict(ped,fake=1)])]:
            with self.assertRaises(S.PlanError):
                save(**kwargs)
            self.assertEqual(S.workspace(self.store,PROJECT,ACTOR).head,first)
        result=save()
        ws=S.workspace(self.store,PROJECT,ACTOR)
        self.assertNotEqual(ws.head,first)
        self.assertEqual(result["head"],ws.head)
        self.assertEqual(ws.get(first).model,orig)
        new=ws.get(ws.head).model
        self.assertEqual(new["floors"],orig["floors"])
        layout=access_layout(new["site"])
        self.assertEqual([len(layout["walls"]),len(layout["gates"]),layout["height_m"]],[6,2,2.4])
        self.assertFalse(ws.approved(ws.head))
        for head in (first,ws.head):
            with self.assertRaises(S.PlanError):
                save(expected_head=head)

    def test_fresh_generation_stairs_are_canonical_before_approval_without_extra_provider_work(self):
        original = stair_core_model()
        runner = Runner(original)
        with patch('acs_understand.call_llm') as provider:
            rid = S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=runner)
            provider.assert_not_called()
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(runner.calls[0][0], 'acs_workspace_service:generate_plan_candidate')
        self.assertEqual(original, stair_core_model(), 'admission must not mutate the provider fixture')
        ws = S.workspace(self.store, PROJECT, ACTOR)
        revision = ws.get(rid)
        built = revision.model
        stairs = [obj for floor in built['floors'].values() for room in floor['rooms']
                  for obj in room.get('objects', []) if obj.get('kind') == 'stairs']
        self.assertTrue(stairs, 'fresh generated core must contain explicit canonical stair geometry')
        self.assertTrue(all(obj.get('form') == 'u_return' and obj.get('id') for obj in stairs))
        self.assertTrue(all(all(type(obj.get(key)) in (int, float) for key in ('x', 'y', 'z', 'w', 'd', 'h')) for obj in stairs))
        for template in ('ground', 'upper'):
            for before, after in zip(original['floors'][template]['rooms'], built['floors'][template]['rooms']):
                for key, value in before.items():
                    self.assertEqual(after[key], value, 'default stairs preserve existing room facts: '+key)
        self.assertEqual(json.loads(revision.requirements_json), command()['requirements'])
        self.assertEqual(built['meta']['assumptions'], original['meta']['assumptions'])
        self.assertTrue(built['meta'].get('acs_stairs'), 'default geometry has canonical provenance')
        review = ws.review(rid)
        self.assertEqual(review['coverage']['vertical_circulation']['physical_traversal'], 'NOT_VERIFIED')
        self.assertTrue(review['can_approve'], review['issues'])
        approved = execute_persisted_plan_command(self.store, PROJECT,
            {'action': 'approve', 'expected_head': rid, 'confirmed': True, 'acknowledge_concept_only': True},
            actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        self.assertEqual(approved['baseline'], rid)
        reopened = S.workspace(SQLitePlanStoreAdapter(SQLitePlanStore(Path(self.temp.name)/'plans.sqlite3')), PROJECT, ACTOR)
        handoff = reopened.handoff(rid)
        self.assertEqual(handoff['building'], built)
        self.assertEqual(handoff['baseline']['model_hash'], revision.model_hash)
        self.assertEqual(reopened.get(rid).model_hash, revision.model_hash)
        self.assertEqual(len(runner.calls), 1, 'save, review, approval and reopen never rerun generation')

    def test_source_generation_never_applies_stair_defaults_or_rewrites_imported_objects(self):
        source = '44444444-4444-4444-8444-444444444444'
        row = {'id': source, 'sha256': 'a'*64, 'page': 1, 'page_count': 1,
               'preview_sha256': 'b'*64, 'preview_media_type': 'image/png'}
        for mode in ('preserve', 'revise'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                db = SQLitePlanStore(Path(directory)/'plans.sqlite3');db.create_project(PROJECT, owner_id=ACTOR)
                store = SQLitePlanStoreAdapter(db)
                original = stair_core_model()
                original['floors']['ground']['rooms'][0]['objects'] = [
                    {'id': 'authored-chair', 'kind': 'chair', 'x': 1, 'y': 0, 'z': 1, 'w': .5, 'd': .5, 'h': .8}]
                runner = Runner(original)
                with patch('acs_stairs.with_default_stairs') as helper, patch('acs_plan_sources.read_source', return_value=(row,b'synthetic-preview')):
                    rid = S.generate_and_save(store, PROJECT, ACTOR,
                        dict(command(), source_id=source, source_mode=mode, building_type='villa'), runner=runner)
                    helper.assert_not_called()
                saved = S.workspace(store, PROJECT, ACTOR).get(rid).model
                for template in ('ground', 'upper'):
                    self.assertEqual(saved['floors'][template], original['floors'][template])
                self.assertNotIn('acs_stairs', saved['meta'])
                self.assertEqual(saved['meta']['acs_plan_source']['mode'], mode)
                self.assertEqual(len(runner.calls), 1)
                self.assertEqual(runner.calls[0][0], 'acs_plan_sources:candidate')

    def test_fresh_provider_cannot_claim_system_stair_report_provenance_or_lineage(self):
        import acs_stairs
        cases = []
        forged = stair_core_model()
        forged['meta']['acs_stairs'] = {'schema':'acs.stairs/1', 'source':'system_default',
            'generated_connections':999, 'physical_traversal':'VERIFIED'}
        cases.append(('forged-report', forged))
        null_report = stair_core_model();null_report['meta']['acs_stairs'] = None
        cases.append(('reserved-null-report', null_report))
        for alias in ('kind', 'name'):
            candidate = stair_core_model()
            candidate['floors']['ground']['rooms'][-1]['objects'] = [
                {'id':'provider-stair', alias:'stairs' if alias=='kind' else 'درج',
                 'x':2,'y':0,'z':2,'w':1,'d':3,'h':3.2,
                 'stair_provenance':{'source':'system_default','source_room_id':'stair-core'}}]
            cases.append((alias+'-object-provenance', candidate))
        for field in ('stair_source_template', 'stair_template_instance'):
            candidate = stair_core_model();candidate['levels'][1][field] = 'ground'
            cases.append((field, candidate))
        for name, candidate in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                db = SQLitePlanStore(Path(directory)/'plans.sqlite3');db.create_project(PROJECT, owner_id=ACTOR)
                store = SQLitePlanStoreAdapter(db);runner = Runner(candidate)
                with patch('acs_stairs.with_default_stairs', wraps=acs_stairs.with_default_stairs) as helper:
                    with self.assertRaises(PlanError) as rejected:
                        S.generate_and_save(store, PROJECT, ACTOR, command(), runner=runner)
                    self.assertEqual(rejected.exception.code, 'PROVIDER_AUTHORITY_FIELD')
                    helper.assert_not_called()
                ws = S.workspace(store, PROJECT, ACTOR)
                self.assertIsNone(ws.head);self.assertEqual(ws.history(), [])
                self.assertEqual(len(runner.calls), 1, 'a rejected attribution never triggers a paid retry')

    def test_fresh_authored_stair_objects_without_system_claims_are_preserved(self):
        for alias in ('kind', 'name'):
            with self.subTest(alias=alias), tempfile.TemporaryDirectory() as directory:
                db = SQLitePlanStore(Path(directory)/'plans.sqlite3');db.create_project(PROJECT, owner_id=ACTOR)
                store = SQLitePlanStoreAdapter(db)
                candidate = stair_core_model()
                authored = {'id':'authored-stair',alias:'stairs' if alias=='kind' else 'درج',
                            'x':2,'y':0,'z':2,'w':1,'d':3,'h':3.2}
                candidate['floors']['ground']['rooms'][-1]['objects'] = [authored]
                runner = Runner(candidate)
                rid = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=runner)
                ws = S.workspace(store, PROJECT, ACTOR)
                built = ws.get(rid).model
                self.assertEqual(built['floors']['ground']['rooms'][-1]['objects'], [authored])
                self.assertFalse(built['floors']['upper']['rooms'][-1].get('objects'))
                self.assertEqual(ws.review(rid)['coverage']['vertical_circulation']['physical_traversal'], 'NOT_VERIFIED')
                self.assertEqual(len(runner.calls), 1)

    def test_fresh_malformed_rooms_keep_canonical_admission_error_without_writing(self):
        malformed = stair_core_model();malformed['floors']['ground']['rooms'] = [None]
        runner = Runner(malformed)
        with self.assertRaises(PlanError) as rejected:
            S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=runner)
        self.assertEqual(rejected.exception.code, 'AMBIGUOUS_ROOM_ID')
        ws = S.workspace(self.store, PROJECT, ACTOR)
        self.assertIsNone(ws.head);self.assertEqual(ws.history(), [])
        self.assertEqual(len(runner.calls), 1)

    def test_fresh_stair_resource_limit_rejects_compact_model_without_retry_or_write(self):
        import acs_stairs
        candidate = stair_core_model()
        rooms = candidate['floors']['ground']['rooms']
        core = rooms.pop()
        for index in range(3):
            room = copy.deepcopy(core)
            room['id'] = 'stair-core-'+str(index);room['core_id'] = 'vertical-core-'+str(index)
            room['rect'][0] = index*6
            room['doors'][0]['id'] += '-'+str(index);room['points'][0]['id'] += '-'+str(index)
            rooms.append(room)
        del candidate['floors']['upper']
        candidate['levels'] = [{'index':index, 'template':'ground', 'elevation':round(index*3.2,6)} for index in range(45)]
        # Small provider payload, but 3 cores across 44 transitions would author
        # 132 connections. The real helper must bound that work before cloning.
        self.assertLess(len(S.canonical(candidate).encode('utf-8')), 10_000)
        original = copy.deepcopy(candidate);runner = Runner(candidate)
        with patch('acs_stairs.with_default_stairs', wraps=acs_stairs.with_default_stairs) as helper:
            with self.assertRaises(PlanError) as rejected:
                S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=runner)
            helper.assert_called_once()
        self.assertEqual(rejected.exception.code, 'STAIR_RESOURCE_LIMIT')
        self.assertIn('قلّل', str(rejected.exception))
        self.assertIn('الأدوار', str(rejected.exception))
        self.assertIn('نوى', str(rejected.exception))
        receipt = H._job_view({'id':JOB, 'state':'FAILED', 'error_code':rejected.exception.code})['job']
        self.assertEqual(receipt['error_message'], str(rejected.exception), 'async polling retains the actionable Arabic error')
        self.assertEqual(candidate, original)
        ws = S.workspace(self.store, PROJECT, ACTOR)
        self.assertIsNone(ws.head);self.assertIsNone(ws.baseline);self.assertEqual(ws.history(), [])
        self.assertEqual(len(runner.calls), 1, 'resource admission must not retry the paid operation')

    def test_existing_system_stair_objects_and_lineage_survive_nonfresh_paths(self):
        original = stair_core_model()
        original['levels'][1]['template'] = 'ground';del original['floors']['upper']
        first = S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=Runner(original))
        trusted = S.workspace(self.store, PROJECT, ACTOR).get(first).model
        self.assertTrue(any('stair_source_template' in level for level in trusted['levels']))
        runner = Runner(trusted)
        with patch('acs_stairs.with_default_stairs') as helper:
            rid = S.generate_and_save(self.store, PROJECT, ACTOR, dict(command(),expected_head=first), runner=runner)
            helper.assert_not_called()
        self.assertEqual(S.workspace(self.store, PROJECT, ACTOR).get(rid).model, trusted)
        self.assertEqual(len(runner.calls), 1)
        source = '44444444-4444-4444-8444-444444444444'
        row = {'id':source,'sha256':'a'*64,'page':1,'page_count':1,
               'preview_sha256':'b'*64,'preview_media_type':'image/png'}
        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory)/'plans.sqlite3');db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db);runner = Runner(trusted)
            with patch('acs_stairs.with_default_stairs') as helper, patch('acs_plan_sources.read_source',return_value=(row,b'synthetic-preview')):
                rid = S.generate_and_save(store, PROJECT, ACTOR, dict(command(),source_id=source,source_mode='preserve',building_type='villa'),runner=runner)
                helper.assert_not_called()
            saved = S.workspace(store, PROJECT, ACTOR).get(rid).model
            self.assertEqual(saved['floors'], trusted['floors'])
            self.assertEqual(saved['levels'], trusted['levels'])
            self.assertEqual(saved['meta']['acs_stairs'], trusted['meta']['acs_stairs'])
            self.assertEqual(len(runner.calls), 1)

    def test_regeneration_does_not_add_stairs_or_change_existing_room_and_semantic_locks(self):
        import acs_roof
        for scope in ('unlocked', 'room', 'semantic'):
            with self.subTest(scope=scope), tempfile.TemporaryDirectory() as directory:
                db = SQLitePlanStore(Path(directory)/'plans.sqlite3');db.create_project(PROJECT, owner_id=ACTOR)
                store = SQLitePlanStoreAdapter(db)
                original, _, _ = acs_roof.with_default_roof(stair_core_model())
                ws = S.workspace(store, PROJECT, ACTOR)
                seeded = ws.propose(original, brief=command()['brief'], requirements=command()['requirements'],
                                    expected_head=None, note='Synthetic existing project without stair objects')
                store.save_revision(PROJECT, actor_id=ACTOR, revision=seeded, expected_head=None)
                def persisted(body):
                    return execute_persisted_plan_command(store, PROJECT, body, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
                persisted({'action':'approve','expected_head':seeded.id,'confirmed':True,'acknowledge_concept_only':True})
                head = seeded.id
                if scope == 'room':
                    head = persisted({'action':'set_room_lock','expected_head':head,'room_ref':['ground','stair-core'],'locked':True})['head']
                elif scope == 'semantic':
                    head = persisted({'action':'replace_semantic_locks','expected_head':head,
                        'selectors':[{'kind':'element','template':'ground','room_id':'stair-core','collection':'points',
                                      'element_id':'stair-light','properties':['x','z']}], 'note':'Synthetic core light lock'})['head']
                before = S.workspace(store, PROJECT, ACTOR).get(head)
                runner = Runner(before.model)
                with patch('acs_stairs.with_default_stairs') as helper:
                    rid = S.generate_and_save(store, PROJECT, ACTOR, dict(command(),expected_head=head), runner=runner)
                    helper.assert_not_called()
                after = S.workspace(store, PROJECT, ACTOR)
                self.assertEqual(after.get(rid).model, before.model)
                self.assertEqual(after.get(rid).locked_rooms, before.locked_rooms)
                self.assertEqual(after.get(rid).semantic_lock_manifest, before.semantic_lock_manifest)
                self.assertEqual(after.baseline, seeded.id)
                self.assertEqual(after.get(head).model, before.model)
                self.assertEqual(len(runner.calls), 1)
                if scope != 'unlocked':
                    changed = copy.deepcopy(before.model)
                    core = changed['floors']['ground']['rooms'][-1]
                    if scope == 'room':core['rect'][2] -= .1
                    else:core['points'][0]['x'] += .1
                    history = after.history()
                    with patch('acs_stairs.with_default_stairs') as helper, self.assertRaises(PlanError) as blocked:
                        S.generate_and_save(store, PROJECT, ACTOR, dict(command(),expected_head=rid), runner=Runner(changed))
                    helper.assert_not_called()
                    self.assertEqual(blocked.exception.code, 'LOCK_VIOLATION')
                    self.assertEqual(S.workspace(store, PROJECT, ACTOR).history(), history)

    def test_initial_generation_losing_head_race_never_applies_stair_defaults_or_appends(self):
        winner = []
        class RacingRunner(Runner):
            def run(inner, target, kwargs, **controls):
                ws = S.workspace(self.store, PROJECT, ACTOR)
                revision = ws.propose(model(), brief=command()['brief'], requirements=command()['requirements'],
                                      expected_head=None, note='Synthetic competing first revision')
                self.store.save_revision(PROJECT, actor_id=ACTOR, revision=revision, expected_head=None)
                winner.append(revision.id)
                return super().run(target, kwargs, **controls)
        runner = RacingRunner(stair_core_model())
        with patch('acs_stairs.with_default_stairs') as helper, self.assertRaises(PlanError) as stale:
            S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=runner)
        helper.assert_not_called()
        # Owner decision: the lost race keeps the paid proposal for an explicit choice.
        self.assertEqual(stale.exception.code, 'GENERATION_CONFLICT')
        self.assertEqual(stale.exception.building, stair_core_model())
        ws = S.workspace(self.store, PROJECT, ACTOR)
        self.assertEqual(ws.head, winner[0]);self.assertEqual(len(ws.history()), 1)
        self.assertEqual(ws.get(ws.head).model, model())
        self.assertEqual(len(runner.calls), 1)

    def test_resumed_initial_generation_keeps_checkpoint_objects_without_stair_defaults(self):
        original = stair_core_model()
        checkpoint = {'kind': 'outline', 'marker': 'synthetic-saved-checkpoint'}
        prior = {'resume_command': command(), 'checkpoint': checkpoint, 'provider_calls': 1}
        runner = Runner(original)
        with patch('acs_stairs.with_default_stairs') as helper, patch.object(H, '_read_job', return_value=prior):
            rid = S.generate_and_save(self.store, PROJECT, ACTOR,
                dict(command(), resume_job_id='55555555-5555-4555-8555-555555555555'), runner=runner)
            helper.assert_not_called()
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(runner.calls[0][1]['resume'], checkpoint)
        self.assertEqual(runner.calls[0][1]['used_calls'], 1)
        revision = S.workspace(self.store, PROJECT, ACTOR).get(rid)
        for template in ('ground', 'upper'):
            self.assertEqual(revision.model['floors'][template], original['floors'][template])
        self.assertNotIn('acs_stairs', revision.model['meta'])
        self.assertEqual(json.loads(revision.requirements_json), command()['requirements'])

    def test_residential_and_warehouse_save_review_lock_approve_export_reopen(self):
        for kind in ['residential', 'warehouse']:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                db = SQLitePlanStore(Path(directory) / 'plans.sqlite3');db.create_project(PROJECT, owner_id=ACTOR)
                store = SQLitePlanStoreAdapter(db)
                rid = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(approvable(kind)))
                self.assertTrue(S.view(store, PROJECT, ACTOR)['authority']['can_approve_concept'])
                with self.assertRaises(PlanError) as caught:
                    S.artifact(store, PROJECT, ACTOR, {'action':'artifact','revision_id':rid,'format':'gltf'})
                self.assertEqual(caught.exception.code, 'APPROVAL_REQUIRED')
                locked = execute_persisted_plan_command(store, PROJECT, {'action':'set_room_lock','expected_head':rid,'room_ref':['ground','a'],'locked':True}, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
                head = locked['head']
                with self.assertRaises(PlanError):
                    S.edit_geometry(store, PROJECT, ACTOR, {'action':'edit_geometry','expected_head':head,'room_ref':['ground','a'],'rect':[0,0,7,8]})
                approved = execute_persisted_plan_command(store, PROJECT, {'action':'approve','expected_head':head,'confirmed':True,'acknowledge_concept_only':True}, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
                self.assertEqual(approved['baseline'], head)
                for fmt in ['svg', 'dxf', 'pdf', 'ifc', 'gltf', 'obj']:
                    result=S.artifact(store, PROJECT, ACTOR, {'action':'artifact','revision_id':head,'format':fmt,'level_index':0})
                    self.assertTrue(base64.b64decode(result['data_base64']))
                    self.assertEqual(result['receipt']['revision_id'],head)
                    self.assertEqual(result['receipt']['provider_calls'],0)
                edited=S.edit_geometry(store,PROJECT,ACTOR,{'action':'edit_geometry','expected_head':head,'room_ref':['ground','b'],'rect':[10,0,7,8]})
                self.assertNotEqual(edited['head'],head)
                reloaded=SQLitePlanStoreAdapter(SQLitePlanStore(Path(directory)/'plans.sqlite3'))
                reopened=S.view(reloaded,PROJECT,ACTOR)
                self.assertEqual(reopened['head'],edited['head']);self.assertEqual(reopened['baseline'],head)
                old=S.artifact(reloaded,PROJECT,ACTOR,{'action':'artifact','revision_id':head,'format':'svg','level_index':0})
                self.assertEqual(old['receipt']['revision_id'],head)

    def test_a_version_without_door_materials_is_completed_as_a_new_version_whose_3d_builds(self):
        """Owner 2026-11-29: a designer villa saved before door defaults existed was
        approved, and its 3D was refused (DOWNSTREAM_GEOMETRY_NOT_SPECIFIED) with no
        way out. complete_openings saves the stated defaults as a new version."""
        building = model()
        rooms = building['floors']['ground']['rooms']
        rooms[0]['doors'][0].pop('material')
        rooms[1]['windows'] = [{'id': 'w-b', 'edge': 'N', 'offset': 3, 'width': 1.2}]
        rid = S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=Runner(building))
        def approve(head):
            return execute_persisted_plan_command(self.store, PROJECT, {'action': 'approve', 'expected_head': head, 'confirmed': True,
                                                  'acknowledge_concept_only': True}, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        approve(rid)
        with self.assertRaises(PlanError) as refused:
            S.artifact(self.store, PROJECT, ACTOR, {'action': 'artifact', 'revision_id': rid, 'format': 'gltf'})
        self.assertEqual(refused.exception.code, 'DOWNSTREAM_GEOMETRY_NOT_SPECIFIED')
        with self.assertRaises(PlanError) as stale:
            S.complete_openings(self.store, PROJECT, ACTOR, {'action': 'complete_openings', 'expected_head': 'plan_old'})
        self.assertEqual(stale.exception.code, 'STALE_REVISION')
        result = S.complete_openings(self.store, PROJECT, ACTOR, {'action': 'complete_openings', 'expected_head': rid})
        self.assertEqual(result['completed_openings'], {'door': 1, 'window': 1})
        head = result['head']
        self.assertNotEqual(head, rid)
        ws = S.workspace(self.store, PROJECT, ACTOR)
        done = {r['id']: r for r in ws.get(head).model['floors']['ground']['rooms']}
        self.assertEqual((done['a']['doors'][0]['material'], done['a']['doors'][0]['height']), ('wood', 2.2), 'a stated height is kept')
        self.assertEqual((done['b']['doors'][0]['material'], done['b']['windows'][0]['sill'], done['b']['windows'][0]['height']), ('wood', 0.9, 1.4))
        assumptions = ws.get(head).model['meta']['assumptions']
        self.assertIn('لم تكن محدّدة في النسخة السابقة مادة أو ارتفاع باب واحد، فاعتُبرت المادة خشبية (والزجاجية زجاجًا) والارتفاع 2.1 م افتراضيًا.', assumptions)
        self.assertIn('لم تكن محدّدة في النسخة السابقة ارتفاع الحافة السفلية أو ارتفاع نافذة واحدة، فاعتُبرت الحافة 0.9 م والارتفاع 1.4 م افتراضيًا.', assumptions)
        self.assertNotIn('material', ws.get(rid).model['floors']['ground']['rooms'][0]['doors'][0], 'the approved version is unchanged')
        self.assertEqual(S.view(self.store, PROJECT, ACTOR)['baseline'], rid, 'the new version waits for its own approval')
        approve(head)
        built = S.artifact(self.store, PROJECT, ACTOR, {'action': 'artifact', 'revision_id': head, 'format': 'gltf'})
        self.assertTrue(base64.b64decode(built['data_base64']))
        with self.assertRaises(PlanError) as nothing:
            S.complete_openings(self.store, PROJECT, ACTOR, {'action': 'complete_openings', 'expected_head': head})
        self.assertEqual(nothing.exception.code, 'INVALID_GEOMETRY')
        self.assertEqual(S.workspace(self.store, PROJECT, ACTOR).head, head, 'nothing to complete saves nothing')

    def test_a_saved_version_with_incomplete_elements_is_completed_and_its_approved_3d_builds(self):
        """Live QA 2026-11-29: designer versions saved today, after the door
        defaults, were still refused (DOWNSTREAM_GEOMETRY_NOT_SPECIFIED): a
        warehouse's steps object with only kind and name, and a clinic's furniture
        without name or material. «إكمال قيم المجسّم» (action complete_openings)
        saves a new version that completes or removes them; its approved 3D builds."""
        steps = approvable('warehouse')
        steps['floors']['ground']['rooms'][1]['objects'] = [{'id': 'steps-1', 'kind': 'steps', 'name': 'درجات المنسوب'}]
        furnished = model()
        furnished['floors']['ground']['rooms'][0]['furniture'] = [{'id': 'desk-1', 'x': 2, 'z': 2, 'w': 1.6, 'd': 0.6, 'h': 1.1}]
        cases = [
            ('warehouse', steps, 'Approved object geometry is missing x,z,y,w,d,h,count,pitch,dir at ground/b/objects/0',
             {'removed': {'objects': 1}, 'filled': {}}),
            ('furniture', furnished, 'Approved furniture geometry is missing name,mat at ground/a/furniture/0',
             {'removed': {}, 'filled': {'furniture': 1}}),
        ]
        for label, building, refusal, counts in cases:
            with self.subTest(label), tempfile.TemporaryDirectory() as directory:
                db = SQLitePlanStore(Path(directory) / 'plans.sqlite3'); db.create_project(PROJECT, owner_id=ACTOR)
                store = SQLitePlanStoreAdapter(db)
                rid = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(building))

                def approve(head):
                    return execute_persisted_plan_command(store, PROJECT, {'action': 'approve', 'expected_head': head, 'confirmed': True,
                                                          'acknowledge_concept_only': True}, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
                approve(rid)
                with self.assertRaises(PlanError) as refused:
                    S.artifact(store, PROJECT, ACTOR, {'action': 'artifact', 'revision_id': rid, 'format': 'gltf'})
                self.assertEqual((refused.exception.code, str(refused.exception)), ('DOWNSTREAM_GEOMETRY_NOT_SPECIFIED', refusal),
                                 'the live refusal, reproduced')
                result = S.complete_openings(store, PROJECT, ACTOR, {'action': 'complete_openings', 'expected_head': rid})
                done = result['completed_3d']
                self.assertEqual(({k: v for k, v in done['removed'].items() if v}, {k: v for k, v in done['filled'].items() if v}),
                                 (counts['removed'], counts['filled']))
                head = result['head']
                ws = S.workspace(store, PROJECT, ACTOR)
                rooms = {r['id']: r for r in ws.get(head).model['floors']['ground']['rooms']}
                notes = ws.get(head).model['meta']['assumptions']
                if label == 'warehouse':
                    self.assertEqual(rooms['b']['objects'], [], 'a steps object without position or size is removed')
                    self.assertIn('لم تكن محدّدة في النسخة السابقة موضع بعض العناصر أو أبعادها، أو لم تكن قيمها صالحة للمجسّم، '
                                  'فأُزيلت من هذه النسخة: عناصر الفراغات 1.', notes)
                else:
                    item = rooms['a']['furniture'][0]
                    self.assertEqual((item['name'], item['mat'], item['w']), ('قطعة أثاث', 'furn', 1.6), 'its size is kept')
                    self.assertIn('لم تكن محدّدة في النسخة السابقة اسم قطعة واحدة من الأثاث أو مادتها أو بعض أبعادها، فسُمّيت بنوعها '
                                  '(أو «قطعة أثاث») واعتُبرت مادتها مادة أثاث محايدة وأبعادها الناقصة مقاسات نوعها '
                                  'القياسية في مكتبة المجسّم افتراضيًا.', notes)
                self.assertEqual(ws.get(rid).model['floors']['ground']['rooms'], building['floors']['ground']['rooms'],
                                 'the approved version is unchanged')
                self.assertEqual(S.view(store, PROJECT, ACTOR)['baseline'], rid, 'the new version waits for its own approval')
                approve(head)
                built = json.loads(base64.b64decode(S.artifact(store, PROJECT, ACTOR,
                                                               {'action': 'artifact', 'revision_id': head, 'format': 'gltf'})['data_base64']))
                self.assertEqual(built['extras']['acs_plan_baseline']['revision_id'], head, 'its own approved 3D')
                with self.assertRaises(PlanError) as nothing:
                    S.complete_openings(store, PROJECT, ACTOR, {'action': 'complete_openings', 'expected_head': head})
                self.assertEqual(nothing.exception.code, 'INVALID_GEOMETRY', 'a second press saves nothing')

    def test_every_generated_building_gets_the_default_roof_and_it_follows_edits(self):
        for kind in ['residential', 'warehouse']:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                db = SQLitePlanStore(Path(directory) / 'plans.sqlite3');db.create_project(PROJECT, owner_id=ACTOR)
                store = SQLitePlanStoreAdapter(db)
                rid = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(approvable(kind)))
                built = S.workspace(store, PROJECT, ACTOR).get(rid).model
                roofs = [level for level in built['levels'] if level.get('kind') == 'roof']
                self.assertEqual(len(roofs), 1)
                self.assertIs(roofs[0].get('auto'), True)
                self.assertEqual(built['meta']['acs_roof']['source'], 'system_default')
                # The provider fixture declared no roof: it is a system default, not provider output.
                self.assertFalse([level for level in model(kind)['levels'] if level.get('kind') == 'roof'])
                self.assertTrue(S.view(store, PROJECT, ACTOR)['authority']['can_approve_concept'])
                approved = execute_persisted_plan_command(store, PROJECT, {'action':'approve','expected_head':rid,'confirmed':True,'acknowledge_concept_only':True}, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
                self.assertEqual(approved['baseline'], rid)
                for fmt in ['svg', 'dxf', 'pdf', 'ifc']:
                    result = S.artifact(store, PROJECT, ACTOR, {'action':'artifact','revision_id':rid,'format':fmt,'level_index':roofs[0]['index']})
                    self.assertTrue(base64.b64decode(result['data_base64']), fmt)
                gltf = json.loads(base64.b64decode(S.artifact(store, PROJECT, ACTOR, {'action':'artifact','revision_id':rid,'format':'gltf'})['data_base64']))
                key = 'F%d' % roofs[0]['index']
                self.assertTrue([n for n in gltf['nodes'] if n.get('name', '').startswith('WALL|' + key + '|roof_')])
                storeys = [level for level in built['levels'] if level.get('kind') != 'roof']
                top = max(storeys, key=lambda level: level['index'])
                target = built['floors'][top['template']]['rooms'][-1]
                rect = [target['rect'][0], target['rect'][1], target['rect'][2] - 0.5, target['rect'][3]]
                with self.assertRaises(PlanError):
                    S.edit_geometry(store, PROJECT, ACTOR, {'action':'edit_geometry','expected_head':rid,'room_ref':[roofs[0]['template'], 'roof_' + target['id']],'rect':rect})
                edited = S.edit_geometry(store, PROJECT, ACTOR, {'action':'edit_geometry','expected_head':rid,'room_ref':[top['template'], target['id']],'rect':rect})
                after = S.workspace(store, PROJECT, ACTOR).get(edited['head']).model
                deck = next(r for r in after['floors'][roofs[0]['template']]['rooms'] if r['id'] == 'roof_' + target['id'])
                self.assertEqual(deck['rect'], rect)
                self.assertEqual(len([level for level in after['levels'] if level.get('kind') == 'roof']), 1)
                # FB-15: a regeneration is reviewed before it ends; model('warehouse') has no
                # staff exit, so its draft would end «needs repair». The approvable fixture
                # keeps this test on the roof (needs repair: test_fb15_quickgen_honest).
                again = S.generate_and_save(store, PROJECT, ACTOR, dict(command(), expected_head=edited['head']), runner=Runner(approvable(kind)))
                regenerated = S.workspace(store, PROJECT, ACTOR).get(again).model
                self.assertEqual(len([level for level in regenerated['levels'] if level.get('kind') == 'roof']), 1)
                # The owner can remove the default roof; later generations respect that, and it can be restored.
                with self.assertRaises(PlanError):
                    S.set_roof(store, PROJECT, ACTOR, {'action':'set_roof','expected_head':again,'enabled':True})
                removed = S.set_roof(store, PROJECT, ACTOR, {'action':'set_roof','expected_head':again,'enabled':False})
                bare = S.workspace(store, PROJECT, ACTOR).get(removed['head']).model
                self.assertFalse([level for level in bare['levels'] if level.get('kind') == 'roof'])
                self.assertIs(bare['meta']['acs_roof']['removed_by_user'], True)
                with self.assertRaises(PlanError):
                    S.set_roof(store, PROJECT, ACTOR, {'action':'set_roof','expected_head':removed['head'],'enabled':False})
                third = S.generate_and_save(store, PROJECT, ACTOR, dict(command(), expected_head=removed['head']), runner=Runner(approvable(kind)))
                kept = S.workspace(store, PROJECT, ACTOR).get(third).model
                self.assertFalse([level for level in kept['levels'] if level.get('kind') == 'roof'])
                self.assertIs(kept['meta']['acs_roof']['removed_by_user'], True)
                restored = S.set_roof(store, PROJECT, ACTOR, {'action':'set_roof','expected_head':third,'enabled':True})
                back = S.workspace(store, PROJECT, ACTOR).get(restored['head']).model
                self.assertEqual(len([level for level in back['levels'] if level.get('kind') == 'roof' and level.get('auto') is True]), 1)
                self.assertEqual(back['meta']['acs_roof']['source'], 'system_default')
                first_room = back['floors'][top['template']]['rooms'][0]
                locked = execute_persisted_plan_command(store, PROJECT, {'action':'set_room_lock','expected_head':restored['head'],'room_ref':[top['template'], first_room['id']],'locked':True}, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
                with self.assertRaises(PlanError) as refused:
                    S.set_roof(store, PROJECT, ACTOR, {'action':'set_roof','expected_head':locked['head'],'enabled':False})
                self.assertEqual(refused.exception.code, 'LOCK_CONTEXT_CHANGED')

    def test_browser_source_then_two_unit_option_remains_approvable_through_roof_and_locks(self):
        # The real desktop browser keeps a two-unit choice when switching from
        # source reading (base requirements) to a selected residential option.
        from connected_workspace_browser_server import FixtureRunner
        import acs_roof
        brief='🏡 مشروع سكني تجريبي؛ عرض الموقع ٢٠ متر؛ عمق الموقع ٢٠ متر؛ عدد الأدوار ١'
        requirements=[]
        def add(metric, expected, role=None):
            nonlocal brief
            evidence=metric+(' '+role if role else '')+': '+str(expected)
            start=len(brief)+1;brief+='\n'+evidence
            requirements.append({'id':'r'+str(len(requirements)), 'metric':metric,
                'expected':expected, **({'role':role} if role else {}),
                'source':'inferred', 'source_id':'brief:selected-option',
                'evidence':evidence, 'source_span':{'start':start,'end':len(brief)}, 'confirmed':True})
        for metric, number in [('site_width_m',20),('site_depth_m',20),('level_count',1)]:add(metric,number)
        source='44444444-4444-4444-8444-444444444444'
        source_command=dict(command(),brief=brief,requirements=copy.deepcopy(requirements),source_id=source,source_mode='preserve',
                            building_type='apartment')
        counts={'generation':0,'chat':0};runner=FixtureRunner(counts,delay_seconds=0)
        row={'id':source,'sha256':'a'*64,'page':2,'page_count':2,'preview_sha256':'b'*64,'preview_media_type':'image/png'}
        with patch('acs_plan_sources.read_source',return_value=(row,b'synthetic-preview')):
            first=S.generate_and_save(self.store,PROJECT,ACTOR,source_command,runner=runner)
        self.assertTrue(S.view(self.store,PROJECT,ACTOR)['authority']['can_approve_concept'])
        def persisted(body):
            return execute_persisted_plan_command(self.store,PROJECT,body,actor_id=ACTOR,verifier=S.existing_geometry_verifier)
        # A plan read from the owner's file is approved as a transcription of it.
        persisted({'action':'approve','expected_head':first,'confirmed':True,'acknowledge_concept_only':True,'acknowledge_transcription':True})
        removed=S.set_roof(self.store,PROJECT,ACTOR,{'action':'set_roof','expected_head':first,'enabled':False})['head']
        add('unit_count',2)
        for role, number in [('bedroom',2),('living',1),('kitchen',1),('bathroom',2),('majlis',0)]:
            add('room_count',number*2,role);add('room_count_per_unit',number,role)
        next_command=dict(command(),brief=brief,requirements=requirements,expected_head=removed)
        generated=S.generate_and_save(self.store,PROJECT,ACTOR,next_command,runner=runner)
        view=S.view(self.store,PROJECT,ACTOR)
        self.assertTrue(view['authority']['can_approve_concept'],view['review_findings'])
        self.assertEqual(len(view['requirements']),14)
        built=S.workspace(self.store,PROJECT,ACTOR).get(generated).model
        self.assertTrue(acs_roof.roof_removed_by_user(built));self.assertFalse(acs_roof.has_roof_level(built))
        rooms={r['id']:r for r in built['floors']['ground']['rooms']}
        self.assertEqual({r.get('unit_id') for r in rooms.values() if r.get('unit_id')},{'apartment_1','apartment_2'})
        self.assertEqual(rooms['a']['points'][0]['id'],'light-a')
        self.assertEqual(rooms['b']['points'][0]['id'],'light-b')
        restored=S.set_roof(self.store,PROJECT,ACTOR,{'action':'set_roof','expected_head':generated,'enabled':True})['head']
        locked=persisted({'action':'replace_semantic_locks','expected_head':restored,
            'selectors':[{'kind':'element','template':'ground','room_id':'a','collection':'points',
                          'element_id':'light-a','properties':['x','z']}], 'note':'Synthetic light position lock'})['head']
        locked=persisted({'action':'set_room_lock','expected_head':locked,'room_ref':['ground','a'],'locked':True})['head']
        history=S.workspace(self.store,PROJECT,ACTOR).history()
        with self.assertRaises(PlanError) as refused:
            S.set_roof(self.store,PROJECT,ACTOR,{'action':'set_roof','expected_head':locked,'enabled':False})
        self.assertEqual(refused.exception.code,'LOCK_CONTEXT_CHANGED')
        self.assertEqual(S.workspace(self.store,PROJECT,ACTOR).history(),history)
        self.assertTrue(S.view(self.store,PROJECT,ACTOR)['authority']['can_approve_concept'])
        persisted({'action':'approve','expected_head':locked,'confirmed':True,'acknowledge_concept_only':True})
        artifact=S.artifact(self.store,PROJECT,ACTOR,{'action':'artifact','revision_id':locked,'format':'gltf'})
        self.assertTrue(base64.b64decode(artifact['data_base64']))
        with patch('acs_generation_job.default_runner',return_value=runner):
            edited=S.chat_and_save(self.store,PROJECT,ACTOR,{'action':'chat_edit','job_id':JOB,
                'expected_head':locked,'notes':[{'text':'غيّر عرض الفراغ B مع تثبيت الفراغ المقفل.'}],
                'confirmed':True,'max_provider_calls':3})
        after=S.workspace(self.store,PROJECT,ACTOR)
        changed={r['id']:r for r in after.get(edited).model['floors']['ground']['rooms']}
        self.assertEqual(changed['b']['rect'][2],6)
        self.assertEqual(changed['a'],rooms['a'])
        self.assertEqual(after.baseline,locked)
        self.assertTrue(S.view(self.store,PROJECT,ACTOR)['authority']['can_approve_concept'])
        self.assertEqual(counts,{'generation':2,'chat':1})

    def test_removed_roof_preference_rejects_provider_roof_without_retry_or_write(self):
        import acs_roof
        class CountedRunner(Runner):
            def run(self, target, kwargs, **controls):
                with limited(kwargs['max_provider_calls']) as budget:
                    consume()  # One synthetic paid operation, no external provider.
                    result = super().run(target, kwargs, **controls)
                    self.charged_calls = getattr(self, 'charged_calls', 0) + budget['used']
                    return result
        for kind in ('residential', 'warehouse'):
            for provider_auto in (False, True):
                with self.subTest(kind=kind, provider_auto=provider_auto), tempfile.TemporaryDirectory() as directory:
                    db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
                    db.create_project(PROJECT, owner_id=ACTOR)
                    store = SQLitePlanStoreAdapter(db)
                    first = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(approvable(kind)))
                    removed = S.set_roof(store, PROJECT, ACTOR,
                        {'action':'set_roof', 'expected_head':first, 'enabled':False})['head']
                    execute_persisted_plan_command(store, PROJECT,
                        {'action':'approve', 'expected_head':removed, 'confirmed':True,
                         'acknowledge_concept_only':True}, actor_id=ACTOR,
                        verifier=S.existing_geometry_verifier)
                    before = S.workspace(store, PROJECT, ACTOR)
                    saved_model = copy.deepcopy(before.get(removed).model)
                    history = before.history()
                    candidate, _ = acs_roof.add_flat_roof_level(model(kind))
                    next(level for level in candidate['levels'] if level.get('kind') == 'roof')['auto'] = provider_auto
                    original_candidate = copy.deepcopy(candidate)
                    runner = CountedRunner(candidate)
                    with self.assertRaises(PlanError) as caught:
                        S.generate_and_save(store, PROJECT, ACTOR,
                            dict(command(), expected_head=removed), runner=runner)
                    self.assertEqual(caught.exception.code, 'ROOF_PREFERENCE_CONFLICT')
                    self.assertIn('إزالة السطح', str(caught.exception))
                    self.assertEqual(len(runner.calls), 1, 'No second provider operation may repair this preference conflict')
                    self.assertEqual(runner.charged_calls, 1)
                    self.assertEqual(runner.calls[0][1]['max_provider_calls'], command()['max_provider_calls'])
                    self.assertEqual(candidate, original_candidate)
                    reopened = S.workspace(store, PROJECT, ACTOR)
                    self.assertEqual(reopened.head, removed)
                    self.assertEqual(reopened.baseline, removed)
                    self.assertEqual(reopened.history(), history)
                    self.assertEqual(reopened.get(removed).model, saved_model)
                    self.assertIs(saved_model['meta']['acs_roof']['removed_by_user'], True)
                    self.assertFalse(acs_roof.has_roof_level(saved_model))

    def test_all_chat_admission_paths_surface_roof_conflict_as_plan_error(self):
        import acs_roof
        import acs_plan_bridge as bridge
        import acs_understand as provider
        first = self.generate()
        removed = S.set_roof(self.store, PROJECT, ACTOR,
                            {'action':'set_roof', 'expected_head':first, 'enabled':False})['head']
        execute_persisted_plan_command(self.store, PROJECT,
            {'action':'approve', 'expected_head':removed, 'confirmed':True,
             'acknowledge_concept_only':True}, actor_id=ACTOR,
            verifier=S.existing_geometry_verifier)
        candidate, _ = acs_roof.add_flat_roof_level(model())
        notes = [{'text':'عدّل ترتيب الفراغات دون إعادة السطح'}]
        for entry in ('legacy', 'bound', 'provider_free'):
            with self.subTest(entry=entry):
                ws = S.workspace(self.store, PROJECT, ACTOR)
                history, saved = ws.history(), ws.get(removed).model
                def reply(*args, **kwargs):
                    consume()
                    return copy.deepcopy(candidate)
                with limited(3) as budget, patch.object(provider, 'apply_notes', side_effect=reply) as call:
                    with self.assertRaises(PlanError) as caught:
                        if entry == 'legacy':
                            bridge.propose_chat_edit(ws, notes, expected_head=removed)
                        elif entry == 'bound':
                            bridge.propose_bound_chat_edit(ws, notes, expected_head=removed)
                        else:
                            bridge.admit_bound_chat_edit_candidate(ws, notes,
                                expected_head=removed, candidate=candidate)
                    self.assertEqual(caught.exception.code, 'ROOF_PREFERENCE_CONFLICT')
                    self.assertIn('إزالة السطح', str(caught.exception))
                    self.assertEqual(call.call_count, 0 if entry == 'provider_free' else 1)
                    self.assertEqual(budget['used'], 0 if entry == 'provider_free' else 1)
                self.assertEqual(ws.head, removed)
                self.assertEqual(ws.baseline, removed)
                self.assertEqual(ws.history(), history)
                self.assertEqual(ws.get(removed).model, saved)

    def test_local_room_edit_keeps_roof_removal_without_provider_work(self):
        import acs_roof
        import acs_understand as provider
        first = self.generate()
        removed = S.set_roof(self.store, PROJECT, ACTOR,
                            {'action':'set_roof', 'expected_head':first, 'enabled':False})['head']
        with patch.object(provider, 'apply_notes') as call:
            edited = S.edit_geometry(self.store, PROJECT, ACTOR,
                {'action':'edit_geometry', 'expected_head':removed,
                 'room_ref':['ground','b'], 'rect':[10,0,7,8]})['head']
            call.assert_not_called()
        saved = S.workspace(self.store, PROJECT, ACTOR).get(edited).model
        self.assertTrue(acs_roof.roof_removed_by_user(saved))
        self.assertFalse(acs_roof.has_roof_level(saved))
        self.assertEqual(saved['floors']['ground']['rooms'][1]['rect'], [10,0,7,8])

    def test_occupied_roof_like_template_keeps_the_removal_preference(self):
        import acs_roof
        first = self.generate()
        removed = S.set_roof(self.store, PROJECT, ACTOR,
                            {'action':'set_roof', 'expected_head':first, 'enabled':False})['head']
        candidate = model()
        candidate['levels'][0]['template'] = 'roof_office'
        candidate['floors']['roof_office'] = candidate['floors'].pop('ground')
        runner = Runner(candidate)
        generated = S.generate_and_save(self.store, PROJECT, ACTOR,
                                       dict(command(), expected_head=removed), runner=runner)
        saved = S.workspace(self.store, PROJECT, ACTOR).get(generated).model
        self.assertEqual(len(runner.calls), 1)
        self.assertIs(saved['meta']['acs_roof']['removed_by_user'], True)
        self.assertFalse(acs_roof.has_roof_level(saved))
        self.assertEqual(saved['levels'], candidate['levels'])
        self.assertEqual(saved['floors'], candidate['floors'])

    def test_unchanged_authored_head_roof_is_not_stripped_or_reclassified(self):
        import acs_roof
        authored, _ = acs_roof.add_flat_roof_level(model())
        roof = next(level for level in authored['levels'] if level.get('kind') == 'roof')
        roof['auto'] = False
        for room in authored['floors'][roof['template']]['rooms']:
            room['auto'] = False
        ws = S.workspace(self.store, PROJECT, ACTOR)
        revision = ws.propose(authored, brief=command()['brief'], requirements=command()['requirements'],
                              expected_head=None, note='Synthetic owner-authored roof')
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=revision, expected_head=None)
        runner = Runner(authored)
        new_head = S.generate_and_save(self.store, PROJECT, ACTOR,
                                      dict(command(), expected_head=revision.id), runner=runner)
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(S.workspace(self.store, PROJECT, ACTOR).get(new_head).model, authored)
        self.assertEqual(S.workspace(self.store, PROJECT, ACTOR).get(revision.id).model, authored)

    def test_changed_head_during_generation_does_not_overwrite_winner(self):
        first = self.generate()
        next_command = dict(command(), expected_head=first)
        class RacingRunner(Runner):
            def run(inner, target, kwargs, **controls):
                S.edit_geometry(self.store,PROJECT,ACTOR,{'action':'edit_geometry','expected_head':first,'room_ref':['ground','b'],'rect':[10,0,7,8]})
                return super().run(target,kwargs,**controls)
        with self.assertRaises(PlanError) as caught:
            S.generate_and_save(self.store,PROJECT,ACTOR,next_command,runner=RacingRunner(model()))
        # Kept as a separate generated version (owner decision), never saved over the edit.
        self.assertEqual(caught.exception.code,'GENERATION_CONFLICT')
        self.assertEqual(caught.exception.building,model())
        self.assertEqual(len(S.view(self.store,PROJECT,ACTOR)['history']),2)

    def test_invalid_generated_geometry_names_reason_without_saving_or_retrying(self):
        first = self.generate()
        cases = []
        overlap = model();overlap['floors']['ground']['rooms'][1]['rect']=[1,1,8,8]
        cases.append((overlap,'ROOM_OVERLAP'))
        outside = model();outside['floors']['ground']['rooms'][1]['rect']=[19,0,8,8]
        cases.append((outside,'OUTSIDE_SITE'))
        unresolved = model();unresolved['floors']['ground']['rooms'][0]['acs_unresolved']=True
        cases.append((unresolved,'UNRESOLVED_SPACE'))
        for building, reason in cases:
            with self.subTest(reason=reason):
                runner=Runner(building)
                with self.assertRaises(PlanError) as caught:
                    S.generate_and_save(self.store,PROJECT,ACTOR,dict(command(),expected_head=first),runner=runner)
                self.assertEqual(caught.exception.code,'PLAN_GEOMETRY_'+reason)
                self.assertEqual(len(runner.calls),1)
                reopened=S.view(self.store,PROJECT,ACTOR)
                self.assertEqual(reopened['head'],first)
                self.assertEqual(len(reopened['history']),1)

    def test_refused_resize_names_the_room_it_meets_and_saves_nothing(self):
        """QA 2026-11-29: «لم يُحفظ التعديل: الأبعاد الجديدة تُحدث تداخلًا…» named no room.
        The room-size preflight (acs_plan_integrity.room_edit) names the room edited,
        the room it meets or the plot's bounds, and offers sizes that work."""
        first = self.generate()
        for rect, words in (([6, 0, 8, 8], ('«B»', 'يتداخل مع «A»', 'مقاسات تعمل')),
                            ([15, 0, 8, 8], ('«B»', 'يخرج عن حدود الأرض (20 × 20 م)'))):
            with self.subTest(rect=rect):
                with self.assertRaises(PlanError) as caught:
                    S.edit_geometry(self.store, PROJECT, ACTOR, {'action': 'edit_geometry', 'expected_head': first,
                                                                 'room_ref': ['ground', 'b'], 'rect': rect})
                self.assertEqual(caught.exception.code, 'ROOM_EDIT_REFUSED')
                for word in words:
                    self.assertIn(word, str(caught.exception))
                self.assertEqual(len(S.view(self.store, PROJECT, ACTOR)['history']), 1, 'nothing is saved')
        edited = S.edit_geometry(self.store, PROJECT, ACTOR, {'action': 'edit_geometry', 'expected_head': first,
                                                              'room_ref': ['ground', 'b'], 'rect': [10, 0, 7, 8]})
        self.assertNotEqual(edited['head'], first, 'a resize that fits still saves')

    def test_browser_program_unicode_evidence_survives_cloud_reload_and_review(self):
        # Real shipped producer + real Python consumer: JS offsets must count
        # Unicode code points, including emoji, rather than UTF-16 code units.
        source = """
          import {buildBriefProgram} from './public/app/core/brief-program.mjs';
          console.log(JSON.stringify(buildBriefProgram({
            brief:'🏡 موقع سكني؛ عرض الموقع ٢٠ متر؛ عمق الموقع ٢٠ متر؛ عدد الأدوار ١؛ 1 bedroom',
            type:'residential',width:'20',depth:'20',levels:'1',
            rows:[{metric:'room_count',role:'bedroom',expected:'1'}]
          })));
        """
        program=json.loads(subprocess.check_output(['node','--input-type=module','-e',source],cwd=Path(__file__).resolve().parents[2],text=True))
        runner=Runner(model())
        rid=S.generate_and_save(self.store,PROJECT,ACTOR,{**command(),**program},runner=runner)
        reopened=SQLitePlanStoreAdapter(SQLitePlanStore(Path(self.temp.name)/'plans.sqlite3'))
        view=S.view(reopened,PROJECT,ACTOR)
        self.assertEqual(view['revision_id'],rid)
        self.assertEqual(view['requirements'],program['requirements'])
        self.assertTrue(view['authority']['can_approve_concept'])
        for r in view['requirements']:
            self.assertEqual(view['brief'][r['source_span']['start']:r['source_span']['end']],r['evidence'])

    def test_stale_source_span_is_rejected_before_provider_execution(self):
        cmd=command();cmd['requirements'][0]['source_span']={'start':0,'end':2}
        runner=Runner(model())
        with self.assertRaises(PlanError) as caught:
            S.generate_and_save(self.store,PROJECT,ACTOR,cmd,runner=runner)
        self.assertEqual(caught.exception.code,'INVALID_PROVENANCE')
        self.assertEqual(runner.calls,[])

    def test_other_actor_cannot_read_or_export(self):
        rid=self.generate()
        with self.assertRaises(PlanError): S.view(self.store,PROJECT,'other-actor')
        with self.assertRaises(PlanError): S.artifact(self.store,PROJECT,'other-actor',{'action':'artifact','revision_id':rid,'format':'review'})

    def test_the_model_tools_read_the_approved_version_s_own_model_and_never_a_draft(self):
        """Owner 2026-12-02: the visitor's model tools (layers, section, sun study,
        exports) open on a signed-in customer's own approved version. The page gets
        that version's exact model with a receipt it can check; a draft, another
        account and the worker boundary are refused as for every approved file, and
        reading it saves nothing."""
        rid=self.generate()
        with self.assertRaises(PlanError) as draft:
            S.artifact(self.store,PROJECT,ACTOR,{'action':'artifact','revision_id':rid,'format':'model'})
        self.assertEqual(draft.exception.code,'APPROVAL_REQUIRED')
        self.assertEqual(S.artifact_from_snapshot(self.store.workspace_snapshot(PROJECT,actor_id=ACTOR),
                         {'action':'artifact','revision_id':rid,'format':'model'})['artifact_error']['code'],'APPROVAL_REQUIRED')
        approved=execute_persisted_plan_command(self.store,PROJECT,{'action':'approve','expected_head':rid,'confirmed':True,
                                                'acknowledge_concept_only':True},actor_id=ACTOR,verifier=S.existing_geometry_verifier)
        self.assertEqual(approved['baseline'],rid)
        before=S.view(self.store,PROJECT,ACTOR)
        result=S.artifact(self.store,PROJECT,ACTOR,{'action':'artifact','revision_id':rid,'format':'model'})
        raw=base64.b64decode(result['data_base64'])
        revision=S.workspace(self.store,PROJECT,ACTOR).get(rid)
        self.assertEqual(json.loads(raw),revision.model,'the exact model of the approved version')
        receipt=result['receipt']
        self.assertEqual([result['revision_id'],result['mime'],result['filename']],[rid,'application/json','acs-approved-model.json'])
        self.assertEqual([receipt['revision_id'],receipt['model_hash'],receipt['content_hash']],[rid,revision.model_hash,revision.content_hash])
        self.assertEqual([receipt['artifact_bytes'],receipt['artifact_sha256']],[len(raw),hashlib.sha256(raw).hexdigest()])
        self.assertEqual(receipt['artifact_sha256'],revision.model_hash,'the file is the canonical model the hash was taken of')
        self.assertEqual([receipt['provider_calls'],receipt['read_only']],[0,True])
        after=S.view(self.store,PROJECT,ACTOR)
        self.assertEqual([after['head'],after['history']],[before['head'],before['history']],'reading the model saves no version')
        with self.assertRaises(PlanError): S.artifact(self.store,PROJECT,'other-actor',{'action':'artifact','revision_id':rid,'format':'model'})
        worker=S.artifact_from_snapshot(self.store.workspace_snapshot(PROJECT,actor_id=ACTOR),{'action':'artifact','revision_id':rid,'format':'model'})
        self.assertEqual(base64.b64decode(worker['data_base64']),raw,'the same bytes through the isolated worker')

    def test_approved_3d_is_delivered_in_either_file_layout_of_the_same_version(self):
        """Owner brief 2026-12-05: the approved glTF is compact by default; the page
        asks for the legacy layout once when its loader could not read it. Both are
        the same approved version, part for part; no other value is taken, and no
        other format takes one."""
        rid=self.generate()
        execute_persisted_plan_command(self.store,PROJECT,{'action':'approve','expected_head':rid,'confirmed':True,
                                       'acknowledge_concept_only':True},actor_id=ACTOR,verifier=S.existing_geometry_verifier)
        ask=lambda **extra:S.artifact(self.store,PROJECT,ACTOR,{'action':'artifact','revision_id':rid,'format':'gltf',**extra})
        files={}
        for name,extra in (('default',{}),('compact',{'layout':'compact'}),('legacy',{'layout':'legacy'})):
            result=ask(**extra);raw=base64.b64decode(result['data_base64'])
            self.assertEqual([result['receipt']['artifact_bytes'],result['receipt']['artifact_sha256']],[len(raw),hashlib.sha256(raw).hexdigest()])
            self.assertEqual([result['revision_id'],result['receipt']['revision_id'],result['mime']],[rid,rid,'model/gltf+json'])
            files[name]=(json.loads(raw),result['receipt'])
        self.assertEqual(files['default'][0],files['compact'][0],'compact is what the page gets unasked')
        compact,legacy=files['compact'][0],files['legacy'][0]
        self.assertEqual(len(legacy['bufferViews']),4*len(legacy['nodes']));self.assertLessEqual(len(compact['bufferViews']),5)
        self.assertEqual([compact[key] for key in ('nodes','materials','scenes','extras')],[legacy[key] for key in ('nodes','materials','scenes','extras')])
        same=lambda receipt:{key:value for key,value in receipt.items() if key not in ('artifact_bytes','artifact_sha256','compiler_buffer_bytes')}
        self.assertEqual(same(files['compact'][1]),same(files['legacy'][1]),'one approval, one receipt but the file')
        self.assertLess(files['compact'][1]['artifact_bytes'],.75*files['legacy'][1]['artifact_bytes'])
        for bad in ({'layout':'draco'},{'layout':''},{'layout':['legacy']},{'layout':'legacy','format':'ifc'},{'layout':'legacy','format':'model'}):
            with self.assertRaises(PlanError) as refused:ask(**bad)
            self.assertEqual(refused.exception.code,'INVALID_FORMAT',bad)
        snapshot=self.store.workspace_snapshot(PROJECT,actor_id=ACTOR)
        worker=S.artifact_from_snapshot(snapshot,{'action':'artifact','revision_id':rid,'format':'gltf','layout':'legacy'})
        self.assertEqual(json.loads(base64.b64decode(worker['data_base64']))['accessors'],legacy['accessors'],'the same layout through the isolated worker')
        self.assertEqual(S.artifact_from_snapshot(snapshot,{'action':'artifact','revision_id':rid,'format':'gltf','layout':'draco'})['artifact_error']['code'],'INVALID_FORMAT')
        with patch('acs_generation_job.default_runner') as factory:
            factory.return_value.run.return_value=worker
            S.isolated_artifact(self.store,PROJECT,ACTOR,{'action':'artifact','revision_id':rid,'format':'gltf','layout':'legacy'})
            self.assertEqual(factory.return_value.run.call_args[0][1]['command']['layout'],'legacy','the layout reaches the worker')

    def test_artifact_validation_survives_worker_boundary(self):
        rid=self.generate()
        snapshot=self.store.workspace_snapshot(PROJECT,actor_id=ACTOR)
        result=S.artifact_from_snapshot(snapshot,{'action':'artifact','revision_id':rid,'format':'gltf'})
        self.assertEqual(result['artifact_error']['code'],'APPROVAL_REQUIRED')
        with patch('acs_generation_job.default_runner') as factory:
            factory.return_value.run.return_value=result
            with self.assertRaises(PlanError) as caught:
                S.isolated_artifact(self.store,PROJECT,ACTOR,{'action':'artifact','revision_id':rid,'format':'gltf'})
        self.assertEqual(caught.exception.code,'APPROVAL_REQUIRED')

    def test_client_model_and_approval_fields_are_rejected_before_worker(self):
        for key in ['model','building','actor_id','approval_receipt','project_id']:
            with self.subTest(key=key), self.assertRaises(PlanError): S.generation_command(dict(command(),**{key:{}}))

    def test_a_description_over_the_quick_limit_is_told_its_numbers(self):
        # Owner 2026-11-30: «ضمن الحد المسموح» named no limit. The refusal states the
        # description's length and the quick generator's limit, before any call.
        with self.assertRaises(PlanError) as caught:
            S.generation_command(dict(command(),brief='ب'*60001))
        self.assertEqual((caught.exception.code,str(caught.exception)),
                         ('DESCRIPTION_TOO_LONG','الوصف \u200e60001 حرف، والحد \u200e60000 حرف للتوليد السريع. اختصره ثم أرسله.'))
        with self.assertRaises(PlanError) as caught:
            S.generation_command(dict(command(),brief='   '))
        self.assertEqual((caught.exception.code,str(caught.exception)),('DESCRIPTION_REQUIRED','اكتب وصف المشروع أولًا.'))
        self.assertEqual(S.generation_command(dict(command(),brief=' '+'ب'*60000+' '))['brief'].strip(),'ب'*60000)

    def test_provider_budget_stops_before_an_additional_request(self):
        import acs_api_errors as E
        with limited(2) as budget:
            consume();consume()
            with self.assertRaises(E.AcsApiError): consume()
            self.assertEqual(budget['used'],2)
        consume()  # no change to legacy calls outside the explicit worker budget

    def test_exhausted_budget_is_terminal_before_unresolved_chunk_fallback(self):
        import acs_understand as U
        import acs_api_errors as E
        import acs_generation_job as J
        results=[];stages=[]
        chunk={'index':0,'count':1,'chunk_count':2,'template':'ground','budget':100}
        with limited(1) as budget:
            consume()
            with patch.object(U,'_plan_spatial_context',return_value={}), patch.object(U,'_plan_chunk',side_effect=lambda *a,**kw: consume()) as provider:
                with self.assertRaises(E.AcsApiError) as caught:
                    U._plan_chunk_split('synthetic',chunk,{},None,'residential',results,stages)
            self.assertEqual(budget['used'],1)
        self.assertEqual(caught.exception.code,E.ACS_PROVIDER_BUDGET_EXHAUSTED)
        self.assertFalse(caught.exception.retryable)
        self.assertEqual(provider.call_count,1)
        self.assertEqual(results,[])
        with self.assertRaises(E.AcsApiError) as transported:
            J._reraise_classified(J._classified_payload(caught.exception))
        self.assertEqual(transported.exception.code,E.ACS_PROVIDER_BUDGET_EXHAUSTED)
        self.assertIn('طلبات الذكاء الاصطناعي',S.geometry_failure_message(transported.exception.code))

    def test_declared_opening_dimensions_are_accepted_but_conflicts_are_not(self):
        from acs_plan_bridge import existing_geometry_verifier
        building=model();room=building['floors']['ground']['rooms'][0];room.pop('walls')
        room['doors']=[{'id':'entry','edge':'S','offset':2,'width':1,'height':2.2,'material':'wood'}]
        self.assertEqual(existing_geometry_verifier(building)['scopes']['topology'],'PASS')
        room['doors'][0]['w']=2
        report=existing_geometry_verifier(building)
        self.assertEqual(report['scopes']['topology'],'FAIL')
        self.assertIn(('OPENING_INCOMPLETE',['ground',room['id']]),[(i['code'],i['room_ref']) for i in report['issues']])
        self.assertIn('باب الجدار الجنوبي له عرضان: 1 م و2 م',report['issues'][0]['message'])


class JobsHTTP(unittest.IsolatedAsyncioTestCase):
    async def test_geometry_reason_survives_receipt_reload_without_raw_provider_details(self):
        row={'id':JOB,'state':'RUNNING'}
        class Store:
            def _request(self,method,path,payload=None,**kwargs):
                self_case.assertEqual(method,'PATCH');row.update(payload)
        self_case=self
        middleware=H.WorkspaceMiddleware(None)
        with patch.object(H.SERVICE,'generate_and_save',side_effect=PlanError('PLAN_GEOMETRY_ROOM_OVERLAP','private provider content')):
            await middleware._finish(Store(),PROJECT,ACTOR,command())
        receipt=H._job_view(json.loads(json.dumps(row)))['job']
        self.assertEqual(receipt['state'],'FAILED')
        self.assertIn('متداخلة',receipt['error_message'])
        self.assertNotIn('private',json.dumps(row))
        self.assertNotIn('private',json.dumps(receipt))
        # A code nobody worded says so in Arabic, never null (audit 25 Dec 2026: service1#1).
        self.assertEqual(H._job_view({'id':JOB,'state':'FAILED','error_code':'unknown'})['job']['error_message'],H.WORDS.GENERAL)
        # Launch test round 4 (L4-3): a plain reason and a way on, never «المحاولة القديمة».
        geometry=H._job_view({'id':JOB,'state':'FAILED','error_code':'INVALID_GEOMETRY'})['job']['error_message']
        self.assertIn('غرف متداخلة',geometry);self.assertIn('لم تتغير نسختك',geometry);self.assertIn('تغيير واحد',geometry)
        self.assertNotIn('القديمة',geometry)

    async def test_auth_runs_before_body_and_duplicate_job_only_starts_once(self):
        jobs={};started=[];gate=asyncio.Event()
        class Store:
            def _request(self, method,path,payload=None,**kwargs):
                if method=='GET':return list(jobs.values())
                if method=='POST':
                    if payload['id'] in jobs:return []
                    jobs[payload['id']]=dict(payload);return [dict(payload)]
                if method=='PATCH':jobs[JOB].update(payload)
        store=Store()
        async def execute(*args):
            started.append(1);await gate.wait();return 'plan_saved'
        async def fallback(*args):raise AssertionError('unexpected fallback')
        middleware=H.WorkspaceMiddleware(fallback)
        async def authorize(scope,send):scope['state']['authenticated_user_id']=ACTOR;return True
        async def call(payload):
            scope={'type':'http','path':'/v1/projects/'+PROJECT+'/workspace','method':'POST','headers':[],'state':{},'client':('127.0.0.1',1)}
            events=[]
            async def receive():
                self.assertEqual(scope['state']['authenticated_user_id'],ACTOR)
                return {'type':'http.request','body':json.dumps(payload).encode(),'more_body':False}
            async def send(msg):events.append(msg)
            await middleware(scope,receive,send)
            return json.loads(events[1]['body'])
        async def finish(*args):
            started.append(1);await gate.wait()
        with patch.object(H.AUTH,'authorize_asgi',authorize),patch.object(H.SESSION,'authenticated_supabase_plan_store',return_value=store),patch.object(H.SERVICE,'workspace',return_value=type('W',(),{'head':None})()),patch.object(middleware,'_finish',finish):
            result=await call(command());await asyncio.sleep(0)
            duplicate=await call(command());await asyncio.sleep(0)
            self.assertEqual(result['job']['id'],duplicate['job']['id']);self.assertEqual(len(started),1)
            self.assertEqual(H._job_view(dict(jobs[JOB],worker_id='other-replica'))['job']['state'],'RUNNING')
            gate.set();await asyncio.gather(*middleware.tasks)


if __name__=='__main__':unittest.main(verbosity=2)
