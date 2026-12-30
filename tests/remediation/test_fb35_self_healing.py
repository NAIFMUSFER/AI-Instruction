"""FB-35 · Architectural self-healing: the same free repairs on every path, each one recorded.

    python3 tests/remediation/test_fb35_self_healing.py

D1-63 · the same free repairs and review on every path
- One plan (a two-storey office whose upper lift is drawn 1 m off its place below)
  is given the same free repairs, written as the same record row, whether it comes
  from the quick generator, the designer's admission, a re-import of a designer's
  file, the room editor or a chat edit. Read from the owner's own file (an upload, or
  an earlier reading of it reused) it is his drawing: the same repair is found and
  proposed for his yes, and his rooms are saved as read (GM decision).
- The free repairs run at most REPAIR_ROUNDS rounds per version and stop as soon as a
  round changes nothing. The designer is told the same limit for its own checks, and
  a design that still blocks at its limit is saved as a draft with its review.

D1-65 · a record, not a sentence
- Each repair is one row of the version's record (meta.repairs): what, where (the
  storey and the room in the plan's own words), before and after (clear sizes and
  places), and the rule that asked for it. The page shows it in plain Arabic only.
- A repair that would change a size the owner stated is not applied: it is proposed,
  and applied only on his yes (accept_repair), his decision then carried by his row.
- The non-residential overlap repair writes a row for every room it moves.

D1-66 · a lift drawn off its place below
- A free repair moves it back when nothing stops it; otherwise the finding stays with
  a plain Arabic note naming the room in the way, and the record says why.

Offline: SQLite revision store, faked provider (any call fails the test).
"""
from __future__ import annotations

import copy
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_agent_designer as D  # noqa: E402
import acs_core_align as CA  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_self_heal as SH  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_commands import _OPTIONAL_TYPOLOGY_COMPARISON_ACTIONS  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from test_connected_workspace import ACTOR, PROJECT, Runner, command  # noqa: E402
from review_plans import house, rooms, with_store  # noqa: E402
import test_designer_reimport as REIMPORT  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DESIGN_JOB = '55555555-5555-4555-8555-555555555555'
CHAT_JOB = '66666666-6666-4666-8666-666666666666'
SOURCE = '44444444-4444-4444-8444-444444444444'
# The one repair every path makes: the upper lift back over its place on the ground storey.
SNAP = [('core', 'المصعد', 'الدور الأول', [7.0, 8.0, 2.0, 2.0], [6.0, 8.0, 2.0, 2.0], 'applied')]
SNAP_TEXT = 'نُقل «المصعد» في الدور الأول 1 م نحو الغرب، ولم يتغير مقاسه الصافي (1.8 × 1.8 م).'
# The same repair proposed, not made: said as what would be done.
SNAP_PROPOSED = 'يُنقل «المصعد» في الدور الأول 1 م نحو الغرب، ولا يتغير مقاسه الصافي (1.8 × 1.8 م).'
HIS_DRAWING = 'لم يُطبَّق دون موافقتك: هذا المخطط مقروء من ملفك، فلا يتغير فيه شيء إلا بموافقتك.'
SOURCE_ROW = {'id': SOURCE, 'sha256': 'a' * 64, 'page': 1, 'page_count': 1, 'preview_sha256': 'b' * 64,
              'preview_media_type': 'image/png'}
LATIN = re.compile(r'[A-Za-z]')


def door(did, edge, offset, width=1.0):
    return {'id': did, 'edge': edge, 'offset': offset, 'width': width, 'height': 2.2, 'material': 'wood'}


def storey(lift_x, server=None, way_out=False):
    """``way_out``: the corridor opens to the outside, on the ground storey alone."""
    rooms = [
        {'id': 'office', 'name': 'المكتب', 'role': 'office', 'rect': [0, 0, 10, 6], 'walls': ['N', 'S', 'E', 'W'],
         'doors': [door('d-office', 'S', 5)],
         'windows': [{'id': 'w-office', 'edge': 'N', 'offset': 5, 'width': 1.5, 'height': 1.4, 'sill': 0.9}],
         'points': [{'id': 'p1', 'type': 'light', 'x': 5, 'z': 3}]},
        {'id': 'corridor', 'name': 'الممر', 'role': 'corridor', 'rect': [0, 6, 10, 2], 'walls': ['N', 'S', 'E', 'W'],
         'doors': [door('d-out', 'W', 1)] if way_out else [door('d-office-hall', 'N', 5)],
         'windows': [], 'points': [{'id': 'p2', 'type': 'light', 'x': 5, 'z': 1}]},
        {'id': 'stair', 'name': 'الدرج', 'role': 'stairs', 'core_id': 'stair-core', 'rect': [0, 8, 5, 5],
         'walls': ['N', 'S', 'E', 'W'], 'doors': [door('d-stair', 'N', 2.5)], 'windows': [],
         'stair': {'floor_landing_end': 'N'}, 'points': [{'id': 'p3', 'type': 'light', 'x': 2, 'z': 2}]},
        {'id': 'lift', 'name': 'المصعد', 'role': 'elevator', 'core_id': 'lift-core', 'rect': [lift_x, 8, 2, 2],
         'walls': ['N', 'S', 'E', 'W'], 'doors': [door('d-lift', 'N', 1, 0.9)], 'windows': [],
         'points': [{'id': 'p4', 'type': 'light', 'x': 1, 'z': 1}]},
    ]
    if server:
        rooms.append({'id': 'server', 'name': 'غرفة الخادم', 'role': 'storage', 'rect': [5, 8, server, 2],
                      'walls': ['N', 'S', 'E', 'W'], 'doors': [door('d-server', 'N', 0.5, 0.8)], 'windows': [],
                      'points': [{'id': 'p5', 'type': 'light', 'x': 0.5, 'z': 1}]})
    return {'rooms': rooms}


def office(upper_lift_x=7, taken=False):
    """Two storeys; the ground lift at x=6, the upper one at ``upper_lift_x``. ``taken``:
    the upper storey's «غرفة الخادم» covers part of the lift's place."""
    return {'meta': {'type': 'office', 'name': 'مكاتب'}, 'site': {'w': 20, 'd': 20},
            'floor_height': 3.6, 'wall_h': 3.4, 'wall_t': 0.2,
            'levels': [{'id': 'L0', 'index': 0, 'template': 'ground', 'elevation': 0},
                       {'id': 'L1', 'index': 1, 'template': 'upper', 'elevation': 3.6}],
            'floors': {'ground': storey(6, 1 if taken else None, way_out=True),
                       'upper': storey(upper_lift_x, 1.5 if taken else None)}}


def no_provider(*args, **kwargs):
    raise AssertionError('a free repair never calls the AI provider')


def rows(model):
    return [(r['step'], r['room'], r['storey'], r['before'], r['after'], r['status'])
            for r in (model.get('meta') or {}).get('repairs') or []]


def lift(model, template='upper'):
    return next(r['rect'] for r in model['floors'][template]['rooms'] if r['id'] == 'lift')


class Store(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / 'plans.sqlite3')
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)
        for p in (patch.object(U, 'call_llm', side_effect=no_provider),):
            p.start()
            self.addCleanup(p.stop)

    def ws(self):
        return S.workspace(self.store, PROJECT, ACTOR)

    def saved(self, rid):
        return self.ws().get(rid).model

    def old_head(self, building, requirements=None, brief=None):
        """A version saved as it came (before FB-35, nothing repaired it)."""
        cmd = command()
        ws = self.ws()
        head = ws.propose(building, brief=brief or cmd['brief'], requirements=requirements or cmd['requirements'],
                          expected_head=None, note='نسخة سابقة')
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=head, expected_head=None)
        return head.id

    def assert_proposed(self, rid, reading):
        """The same repair found on the owner's own drawing: proposed, his rooms saved as read."""
        model = self.saved(rid)
        self.assertEqual({t: model['floors'][t] for t in reading['floors']}, reading['floors'], 'his rooms as read')
        self.assertEqual(rows(model), [SNAP[0][:5] + ('proposed',)], 'the same repair, for his yes')
        self.assertFalse(self.ws().review(rid)['can_approve'], 'the finding stays until he says yes')
        shown = S.view(self.store, PROJECT, ACTOR, rid)['repairs']
        self.assertEqual([(r['text'], r['state'], r['why'], r['can_accept']) for r in shown],
                         [(SNAP_PROPOSED, 'ينتظر موافقتك', HIS_DRAWING, True)])
        out = S.accept_repair(self.store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': rid,
                                                           'repair_id': shown[0]['id'], 'confirmed': True})
        self.assertEqual(rows(self.saved(out['revision_id'])), SNAP, 'his yes applies it, said as done')
        self.assertEqual(out['edit_notes'], [SNAP_TEXT])
        self.assertTrue(self.ws().review(out['revision_id'])['can_approve'])

    def assert_snapped(self, rid):
        model = self.saved(rid)
        self.assertEqual(lift(model), lift(model, 'ground'), 'the upper lift stands over its place below')
        self.assertEqual(rows(model), SNAP, 'one row: the same repair on every path')
        self.assertTrue(self.ws().review(rid)['can_approve'], self.ws().review(rid)['issues'])
        shown = S.view(self.store, PROJECT, ACTOR, rid)['repairs']
        self.assertEqual([(r['text'], r['state'], r['room'], r['storey']) for r in shown],
                         [(SNAP_TEXT, 'صُحّح', 'المصعد', 'الدور الأول')])
        self.assertEqual(shown[0]['rule'], 'عمود المصعد أو المنور في الموضع نفسه في كل دور')
        self.assertEqual(shown[0]['before'], 'مقاسه الصافي 1.8 × 1.8 م، موضعه 7 م من الحد الغربي للأرض '
                                             'و8 م من حدها الشمالي (إلى محور جداره)')
        self.assertIn('موضعه 6 م من الحد الغربي', shown[0]['after'])
        for row in shown:
            for key in ('text', 'state', 'rule', 'storey', 'room', 'before', 'after', 'why'):
                self.assertNotRegex(row[key], LATIN, 'plain Arabic only, no ids or codes: ' + row[key])


def shut_office():
    """The office with a safe that stays where it is, inside its only door."""
    model = office(6)
    model['meta']['acs_item_anchor'] = 'centre'
    model['floors']['ground']['rooms'][0]['objects'] = [
        dict(id='safe', kind='cabinet', x=5, z=5.65, w=.9, d=.5, h=1.8, locked=True)]
    return model


SHUT = 'FURNITURE_IN_DOOR_SWING'


class SameChecks(Store):
    """CLAUDE.md, «Same checks for every path»: what stops the first design stops a later one, a
    file read again and an edit of it. A version saved before the check is told and goes on."""

    def judged(self, rid):
        review = self.ws().review(rid)
        told = [n for n in review.get('advisories') or [] if n['code'] == SHUT]
        return [i['code'] for i in review['issues']], told, review['can_approve']

    def assert_stopped(self, rid, said):
        codes, told, can = self.judged(rid)
        self.assertEqual((codes, told, can), ([SHUT], [], False), said)

    def assert_told(self, rid, said):
        codes, told, can = self.judged(rid)
        self.assertEqual((codes, len(told), can), ([], 1, True), said)
        self.assertEqual(told[0]['severity'], 'advisory')
        self.assertTrue(told[0]['message'].endswith('هذه ملاحظة لا تمنع الاعتماد. لتصحيحها اكتب التعديل المطلوب.'))

    def quick(self, head):
        with self.assertRaises(S.PlanNeedsRepair) as stopped:
            S.generate_and_save(self.store, PROJECT, ACTOR, dict(command(), expected_head=head), runner=Runner(shut_office()))
        return stopped.exception.revision_id

    def design(self, head, **more):
        cmd = command()
        return DW.admit(self.store, PROJECT, ACTOR, {'id': DESIGN_JOB, 'expected_head': head, 'checkpoint': {}, 'resume_command': {
            'action': 'design', 'require_match': True, 'brief': cmd['brief'], 'requirements': cmd['requirements'], **more}},
            D.normalise_building(shut_office()))

    def edit(self, head, reply=None):
        class Edit:
            def run(self, target, kwargs, **controls):
                building = copy.deepcopy(reply or kwargs['building'])
                building['floors']['ground']['rooms'][0]['windows'][0]['offset'] = 4
                building['meta'].pop('acs_spatial_review', None)        # a reply writes its own meta
                return building
        with patch('acs_generation_job.default_runner', return_value=Edit()):
            return S.chat_and_save(self.store, PROJECT, ACTOR, {
                'action': 'chat_edit', 'job_id': CHAT_JOB, 'expected_head': head, 'confirmed': True,
                'max_provider_calls': 3, 'notes': [{'text': 'انقل نافذة المكتب في الدور الأرضي'}]})

    def test_the_first_design_and_a_later_one(self):
        for make in (self.quick, self.design):
            with self.subTest(make.__name__):
                first = make(None)
                self.assert_stopped(first, 'the first')
                self.setUp()
                self.assert_stopped(make(self.old_head(office(6))), 'a later one')
                self.setUp()
        first = self.design(None)
        self.setUp()
        self.assert_stopped(self.design(self.old_head(office(6)), reference_revision_id=first), 'drawn from an earlier version')

    def test_an_edit_is_held_to_the_checks_of_the_version_it_changes(self):
        self.assert_stopped(self.edit(self.design(None)), 'the reply did not drop the check')
        self.setUp()
        self.assert_told(self.edit(self.old_head(shut_office())), 'no new hold on an older design')
        self.setUp()
        self.assert_stopped(self.edit(self.old_head(office(6)), shut_office()), 'the edit itself shut the door')

    def test_a_version_saved_before_the_check_is_told_and_an_approved_one_stays(self):
        head = self.old_head(shut_office())
        self.assert_told(head, 'saved before')
        ws = self.ws()
        ws.approve(head, expected_head=head, actor_label='المالك', confirmed=True, acknowledge_concept_only=True)
        review = ws.review(head)
        self.assertEqual((review['can_approve'], review['issues']), (True, []))
        self.assertNotIn(SHUT, [n['code'] for n in review.get('advisories') or []], 'its approved packet is as it was')

    def test_his_own_drawing_is_told(self):
        with patch('acs_plan_sources.read_source', return_value=(SOURCE_ROW, b'synthetic-preview')):
            rid = S.generate_and_save(self.store, PROJECT, ACTOR, dict(
                command(), source_id=SOURCE, source_mode='preserve', building_type='office'), runner=Runner(shut_office()))
        self.assert_told(rid, 'read from his file')


class EveryPath(Store):
    """D1-63: the same plan gets the same repair on every path."""

    def test_quick_generation(self):
        rid = S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=Runner(office()))
        self.assert_snapped(rid)

    def test_the_designers_admission(self):
        cmd = command()
        rid = DW.admit(self.store, PROJECT, ACTOR, {'id': DESIGN_JOB, 'expected_head': None, 'resume_command': {
            'brief': cmd['brief'], 'requirements': cmd['requirements']}}, D.normalise_building(office()))
        self.assert_snapped(rid)

    def test_an_upload_of_his_drawing(self):
        reading = office()
        reading['meta']['repairs'] = [{'text': 'صف كتبه غير ACS', 'status': 'applied'}]
        with patch('acs_plan_sources.read_source', return_value=(SOURCE_ROW, b'synthetic-preview')):
            rid = S.generate_and_save(self.store, PROJECT, ACTOR, dict(
                command(), source_id=SOURCE, source_mode='preserve', building_type='office'),
                runner=Runner(copy.deepcopy(reading)))
        del reading['meta']['repairs']
        self.assertIn('acs_plan_source', self.saved(rid)['meta'], 'still his reading')
        self.assert_proposed(rid, reading)

    def test_the_room_editor(self):
        head = self.old_head(office())
        out = S.edit_geometry(self.store, PROJECT, ACTOR, {'action': 'edit_geometry', 'expected_head': head,
                                                           'room_ref': ['ground', 'office'], 'rect': [0, 0, 10, 6]})
        self.assert_snapped(out['revision_id'])
        self.assertIn(SNAP_TEXT, out['edit_notes'], 'said with the saved edit')

    def test_the_room_he_moves_himself_is_never_moved_back(self):
        head = self.old_head(office())
        out = S.edit_geometry(self.store, PROJECT, ACTOR, {'action': 'edit_geometry', 'expected_head': head,
                                                           'room_ref': ['upper', 'lift'], 'rect': [7.5, 8, 2, 2]})
        model = self.saved(out['revision_id'])
        self.assertEqual(lift(model), [7.5, 8, 2, 2])
        self.assertEqual([(r[0], r[1], r[5]) for r in rows(model)], [('core', 'المصعد', 'not_possible')])
        self.assertIn('وضعته في موضعه هذا بنفسك', model['meta']['repairs'][0]['text'])

    def test_a_chat_edit(self):
        reading = office()
        reading['meta']['repairs'] = [{'text': 'صف من نسخة سابقة', 'status': 'applied'}]
        head = self.old_head(reading)

        class Edit:
            def run(self, target, kwargs, **controls):
                building = copy.deepcopy(kwargs['building'])
                building['floors']['ground']['rooms'][0]['windows'][0]['offset'] = 4
                return building
        with patch('acs_generation_job.default_runner', return_value=Edit()):
            rid = S.chat_and_save(self.store, PROJECT, ACTOR, {
                'action': 'chat_edit', 'job_id': CHAT_JOB, 'expected_head': head, 'confirmed': True,
                'max_provider_calls': 3, 'notes': [{'text': 'انقل نافذة المكتب في الدور الأرضي'}]})
        self.assert_snapped(rid)
        self.assertEqual(self.saved(rid)['floors']['ground']['rooms'][0]['windows'][0]['offset'], 4, 'his edit kept')

    def test_a_reused_reading_of_the_same_file(self):
        cmd = command()
        earlier = self.old_head(office())
        rid = S.admit_prior_reading(self.store, PROJECT, ACTOR, dict(cmd, expected_head=earlier), {
            'same_project': True, 'project_id': PROJECT, 'revision_id': earlier}, note='قراءة سابقة')
        self.assert_proposed(rid, self.saved(earlier))

    def test_a_stair_known_only_by_its_name_in_a_reused_reading(self):
        """The first reading of such a file could be approved and the same file read again was told that no
        stair joins its storeys: the reused reading alone did not write the use (26 Dec 2026)."""
        found = []
        for named in (True, False):
            model = house()
            if not named:
                for template, stair in (('ground', 'stair_g'), ('upper', 'stair_u')):
                    rooms(model, template)[stair].update(id='r77_' + template, role='', core_id=None)
            earlier = self.old_head(model)
            rid = S.admit_prior_reading(self.store, PROJECT, ACTOR, dict(command(), requirements=[], expected_head=earlier), {
                'same_project': True, 'project_id': PROJECT, 'revision_id': earlier}, note='قراءة سابقة')
            found.append(([i['code'] for i in self.ws().review(rid)['issues']],
                          [n for n in self.saved(rid)['meta']['assumptions'] if n.startswith('قرأنا «الدرج»')]))
            self.setUp()
        (known, silent), (unknown, said) = found
        self.assertEqual((unknown, silent, len(said)), (known, [], 1))
        self.assertNotIn('EXIT_COUNT', known)

    def test_a_written_edit_of_another_room_makes_no_stair_of_a_store_under_it(self):
        head = self.old_head(with_store('under_stairs', 'مخزن تحت الدرج', 'other'))

        class Edit:
            def run(self, target, kwargs, **controls):
                building = copy.deepcopy(kwargs['building'])
                rooms(building, 'ground')['living']['windows'][0]['width'] = 1.4
                return building
        with patch('acs_generation_job.default_runner', return_value=Edit()):
            rid = S.chat_and_save(self.store, PROJECT, ACTOR, {
                'action': 'chat_edit', 'job_id': CHAT_JOB, 'expected_head': head, 'confirmed': True,
                'max_provider_calls': 3, 'notes': [{'text': 'عرض نافذة الصالة في الدور الأرضي 1.4 م'}]})
        before, after = self.saved(head), self.saved(rid)
        self.assertEqual(rooms(after, 'ground')['living']['windows'][0]['width'], 1.4)
        for template in ('ground', 'upper'):
            store = 'under_stairs_' + template
            self.assertEqual(rooms(after, template)[store], rooms(before, template)[store])
        self.assertEqual(Counter(i['code'] for i in self.ws().review(rid)['issues']),
                         Counter(i['code'] for i in self.ws().review(head)['issues']))


class Reimport(REIMPORT.Base):
    """D1-63: a designer's kept building.json imported again gets the same repair."""

    def test_a_reimport_of_the_designers_file(self):
        cmd = command()
        self.store.jobs.rows[REIMPORT.JOB] = {
            'id': REIMPORT.JOB, 'project_id': PROJECT, 'created_by': ACTOR, 'state': 'FAILED', 'revision_id': None,
            'error_code': 'AMBIGUOUS_PROVENANCE_TARGET', 'expected_head': None,
            'resume_command': {'action': 'design', 'brief': cmd['brief'], 'requirements': cmd['requirements']},
            'checkpoint': {'kind': 'designer', 'session_id': REIMPORT.SID, 'files': 14},
            'created_at': '2026-12-17T02:25:00+00:00'}
        design = office()
        design['meta']['repairs'] = [{'text': 'صف كتبه المصمم', 'status': 'applied'}]
        self.keep(json.dumps(design, ensure_ascii=False).encode('utf-8'))
        with patch.object(U, 'call_llm', side_effect=no_provider):
            view = self.reimport(confirmed=True, expected_head=None, later_edits=[])
            v1 = view['head']
            model = self.ws().get(v1).model
            self.assertEqual(lift(model), [6.0, 8.0, 2.0, 2.0])
            self.assertEqual(rows(model), SNAP, 'the same row; the one the design wrote is dropped')
            self.assertEqual([r['text'] for r in view['repairs']], [SNAP_TEXT])
            again = self.reimport(confirmed=True, expected_head=v1, later_edits=[])
            self.assertEqual((again.get('unchanged'), len(self.ws().history())), (True, 1),
                             'repaired, the same file repeats the head: nothing is saved')


    def test_a_design_read_again_keeps_the_checks_of_its_first_version(self):
        """Its files are the same: the check that stopped them first stops them again, and one its
        first version was saved before is told again."""
        design = shut_office()
        cmd = command()
        row = {'id': REIMPORT.JOB, 'project_id': PROJECT, 'created_by': ACTOR, 'state': 'SUCCEEDED', 'expected_head': None,
               'resume_command': {'action': 'design', 'require_match': True, 'brief': cmd['brief'],
                                  'requirements': cmd['requirements']},
               'checkpoint': {'kind': 'designer', 'session_id': REIMPORT.SID}, 'created_at': '2026-12-17T02:25:00+00:00'}
        for old in (False, True):
            if old:
                self.setUp()
                ws = self.ws()
                saved = ws.propose(D.normalise_building(copy.deepcopy(design)), brief=cmd['brief'],
                                   requirements=cmd['requirements'], expected_head=None, note='نسخة سابقة')
                self.store.save_revision(PROJECT, actor_id=ACTOR, revision=saved, expected_head=None)
                first = saved.id
            else:
                first = DW.admit(self.store, PROJECT, ACTOR, copy.deepcopy(row), D.normalise_building(copy.deepcopy(design)))
            self.store.jobs.rows[REIMPORT.JOB] = dict(copy.deepcopy(row), revision_id=first)
            self.keep(json.dumps(design, ensure_ascii=False).encode('utf-8'))
            ws = self.ws()
            changed = ws.get(first).model
            changed['floors']['ground']['rooms'][0]['objects'] = []
            edit = ws.propose(changed, brief=cmd['brief'], requirements=cmd['requirements'], expected_head=first, note='تعديل')
            self.store.save_revision(PROJECT, actor_id=ACTOR, revision=edit, expected_head=first)
            later = [e['revision_id'] for e in self.reimport(preview=True)['reimport']['later_edits']]
            again = self.reimport(confirmed=True, expected_head=edit.id, later_edits=later)['head']
            review = self.ws().review(again)
            stops, told = ([x['code'] for x in review.get(k) or [] if x['code'] == SHUT] for k in ('issues', 'advisories'))
            self.assertEqual((stops, told), ([], [SHUT]) if old else ([SHUT], []), 'saved before' if old else 'stopped first')


class Rounds(unittest.TestCase):
    """The free repair rounds are bounded per version; the designer stops at its own limit."""

    def heal(self, start):
        calls = []

        def step(model, requirements=None, brief='', *, locked=(), disclose=True, keep=()):
            calls.append(model['meta']['n'])
            fixed = copy.deepcopy(model)
            fixed['meta']['n'] -= 1
            return fixed, ['خطوة']
        model = {'meta': {'n': start}, 'floors': {'ground': {'rooms': []}}}
        with patch.object(SH, 'steps', lambda: [('void', step)]), \
                patch.object(SH, '_review', lambda m, r, b: +Counter({'PLAN_INTERIOR_VOID': m['meta']['n']})):
            healed, notes, _, used = SH.heal(model, [], 'مخطط')
        return healed['meta']['n'], len(calls), used

    def test_at_most_three_rounds_per_version(self):
        self.assertEqual(SH.REPAIR_ROUNDS, 3)
        self.assertEqual(self.heal(10), (7, 3, 3), 'three rounds, then the draft is saved as it is')

    def test_the_rounds_stop_once_nothing_is_left(self):
        self.assertEqual(self.heal(1), (0, 1, 1))

    def test_the_designer_is_told_the_same_limit(self):
        self.assertEqual(D.REPAIR_ROUNDS, SH.REPAIR_ROUNDS)
        self.assertIn('give\n   this fix-and-check loop at most 3 rounds', D.SYSTEM)
        self.assertIn('list it in checks.json', D.SYSTEM)
        self.assertIn('as a draft with its\n   review', D.SYSTEM)
        self.assertIn('acs_core_align.py', D.CHECK_FILES, 'the free core repair is one of its checks')
        self.assertIn('| acs_core_align |', D.CHECKS_README)
        self.assertEqual(D.MAX_ITERATIONS, 3, 'no budget or cap changed')


class DesignerAtItsLimit(Store):
    def test_a_design_that_still_blocks_at_its_limit_is_saved_as_a_draft_with_its_review(self):
        cmd = command()
        design = D.normalise_building(office(taken=True))
        design['meta']['assumptions'] = [DW.UNCONFIRMED['max_iterations']]
        design['meta'][DW.GRADER_KEY] = DW.grader_verdict('max_iterations')
        rid = DW.admit(self.store, PROJECT, ACTOR, {'id': DESIGN_JOB, 'expected_head': None, 'resume_command': {
            'brief': cmd['brief'], 'requirements': cmd['requirements']}}, design)
        view = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual(view['head'], rid, 'saved, never discarded')
        self.assertEqual([h['state'] for h in view['history']], ['DRAFT'])
        review = self.ws().review(rid)
        self.assertFalse(review['can_approve'], 'never shown as approvable')
        self.assertIn('VERTICAL_CORE_MISMATCH', [i['code'] for i in review['issues']])
        self.assertEqual(view['planning_assumptions'][0], DW.UNCONFIRMED['max_iterations'])
        self.assertEqual([(r['room'], r['status']) for r in view['repairs']], [('المصعد', 'not_possible')])


class Shaft(Store):
    """D1-66: moved back when the rooms allow it, else reported with why."""

    def test_a_lift_whose_place_is_free_is_moved_back_with_what_is_inside(self):
        moved, notes = CA.align_cores(office(), disclose=False)
        self.assertEqual(lift(moved), [6.0, 8.0, 2.0, 2.0])
        lift_room = next(r for r in moved['floors']['upper']['rooms'] if r['id'] == 'lift')
        self.assertEqual((lift_room['doors'], lift_room['points']), (
            [door('d-lift', 'N', 1, 0.9)], [{'id': 'p4', 'type': 'light', 'x': 1, 'z': 1}]), 'placed from its corner')
        self.assertEqual(notes, ['نُقل «المصعد» في الدور الأول 1 م نحو الغرب ليقع فوق موضعه في الدور الأرضي تمامًا، '
                                 'لأن العمود يمرّ خلال البلاطات. لم يتغير مقاسه.'])
        self.assertEqual(lift(office()), [7, 8, 2, 2], 'the model given is never changed')

    def test_a_lift_whose_place_is_taken_stays_and_the_review_says_why(self):
        with self.assertRaises(S.PlanNeedsRepair) as needs:
            S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=Runner(office(taken=True)))
        rid = needs.exception.revision_id
        self.assertEqual(lift(self.saved(rid)), [7, 8, 2, 2], 'not moved over «غرفة الخادم»')
        why = ('«المصعد» في الدور الأول ليس فوق موضعه في الدور الأرضي، ولم يُنقل لأن موضعه في هذا الدور '
               'فيه «غرفة الخادم». انقل أحدهما من محرر الغرف.')
        core = [b['message'] for b in needs.exception.blocking if b['code'] == 'VERTICAL_CORE_MISMATCH']
        self.assertEqual(core, ['عمود المصعد أو الدرج أو المنور يمرّ خلال البلاطات، فيجب أن يكون في الموضع نفسه '
                                'في كل دور. ' + why], 'the blocking finding stays, with why')
        shown = S.view(self.store, PROJECT, ACTOR)['repairs']
        self.assertEqual([(r['text'], r['state'], r['after']) for r in shown], [(why, 'لم يُصحَّح', '')])

    def test_a_stair_is_never_moved_by_itself(self):
        building = office(upper_lift_x=6)
        building['floors']['upper']['rooms'][2]['rect'] = [0.5, 8, 5, 5]
        found = CA.mismatches(building)
        self.assertEqual([(m['name'], m['movable']) for m in found], [('الدرج', False)])
        self.assertIn('انقله من محرر الغرف', found[0]['reason'])
        self.assertEqual(CA.align_cores(building), (building, []))

    def test_the_core_check_is_self_contained_for_the_designer(self):
        out = subprocess.run([sys.executable, '-I', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); '
                              'import acs_core_align; print(sorted(m for m in sys.modules if m.startswith("acs_")))',
                              str(ROOT)], capture_output=True, text=True, timeout=60, check=True)
        self.assertEqual(json.loads(out.stdout.replace("'", '"')), ['acs_core_align', 'acs_geometry_contract', 'acs_storey_names'])
        self.assertTrue({'acs_core_align.py', 'acs_geometry_contract.py', 'acs_storey_names.py'} <= set(D.CHECK_FILES))


class Consent(Store):
    """A repair that would change a clear size he stated waits for his yes."""
    BRIEF = 'موقع بعرض 20 متر، مكتب 9.8 × 5.8 م'
    WORDS = 'مكتب 9.8 × 5.8 م'

    def requirements(self):
        start = self.BRIEF.index(self.WORDS)
        return command()['requirements'] + [{
            'id': 'size-office', 'metric': 'stated_room_size_m', 'family': 'office', 'basis': 'clear',
            'sides': [9.8, 5.8], 'expected': 56.84, 'label': 'المكتب', 'shown': '9.8 × 5.8 م صافٍ',
            'source': 'requested', 'evidence': self.WORDS, 'confirmed': True,
            'source_span': {'start': start, 'end': start + len(self.WORDS)}}]

    @staticmethod
    def narrower(model, requirements=None, brief='', *, locked=(), disclose=True, keep=()):
        """A repair that puts the lift back but takes 0.5 m off the stated office."""
        moved, notes = CA.align_cores(model, disclose=False)
        if not notes:
            return model, []
        for template in ('ground', 'upper'):
            moved['floors'][template]['rooms'][0]['rect'] = [0, 0, 9.5, 6]
        return moved, notes

    def test_a_repair_that_shrinks_a_stated_clear_size_waits_for_his_yes(self):
        with patch.object(SH, 'steps', lambda: [('core', self.narrower)]), self.assertRaises(S.PlanNeedsRepair) as needs:
            S.generate_and_save(self.store, PROJECT, ACTOR, dict(command(), brief=self.BRIEF,
                                                                 requirements=self.requirements()),
                                runner=Runner(office()))
        draft = needs.exception.revision_id
        model = self.saved(draft)
        self.assertEqual((model['floors']['ground']['rooms'][0]['rect'], lift(model)), ([0, 0, 10, 6], [7, 8, 2, 2]),
                         'nothing applied without his yes')
        [held] = S.view(self.store, PROJECT, ACTOR)['repairs']
        self.assertEqual((held['status'], held['state'], held['can_accept']), ('proposed', 'ينتظر موافقتك', True))
        self.assertEqual(held['text'], 'يصير المقاس الصافي لـ«المكتب» في الدور الأرضي والدور الأول 9.3 × 5.8 م '
                                       'بدل 9.8 × 5.8 م. ' + SNAP_PROPOSED, 'said as what would be done')
        self.assertEqual(held['why'], 'لم يُطبَّق دون موافقتك: «المكتب» في الدور الأرضي مقاسه الصافي 9.8 × 5.8 م '
                                      'كما ذكرتَ، وكان سيصير 9.3 × 5.8 م.')
        with self.assertRaises(PlanError) as unconfirmed:
            S.accept_repair(self.store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': draft,
                                                         'repair_id': held['id']})
        self.assertEqual(unconfirmed.exception.code, 'EXPLICIT_CONFIRMATION_REQUIRED')
        out = S.accept_repair(self.store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': draft,
                                                           'repair_id': held['id'], 'confirmed': True})
        new = self.ws().get(out['revision_id'])
        self.assertEqual((new.model['floors']['ground']['rooms'][0]['rect'], lift(new.model)),
                         ([0, 0, 9.5, 6], [6.0, 8.0, 2.0, 2.0]))
        self.assertEqual([(r['status'], r['text']) for r in new.model['meta']['repairs']], [(
            'applied', 'صار المقاس الصافي لـ«المكتب» في الدور الأرضي والدور الأول 9.3 × 5.8 م بعد أن كان 9.8 × 5.8 م. '
            + SNAP_TEXT)], 'said as done, once done')
        row = next(r for r in json.loads(new.requirements_json) if r['id'] == 'size-office')
        self.assertEqual((row['sides'], row['source_id']), ([9.3, 5.8], 'review:owner'), 'his decision, on his row')
        self.assertIn('قرار المالك في المراجعة (بدل 9.8 × 5.8 م صافٍ)', new.brief)
        self.assertTrue(self.ws().review(new.id)['can_approve'], self.ws().review(new.id)['issues'])
        with self.assertRaises(PlanError) as again:
            S.accept_repair(self.store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': new.id,
                                                         'repair_id': held['id'], 'confirmed': True})
        self.assertEqual(again.exception.code, 'REPAIR_NOT_FOUND')
        self.assertIn('accept_repair', _OPTIONAL_TYPOLOGY_COMPARISON_ACTIONS)

    def test_the_page_sends_his_yes_through_the_workspace_route(self):
        import acs_workspace_http as H
        import inspect
        self.assertIn('elif action == "accept_repair":', inspect.getsource(H))


def two_offices():
    """The office whose ground storey is drawn as two offices and a reception, leaving
    2 × 3 m between them that no room covers; the upper lift 1 m off its place below."""
    building = office()
    rooms = building['floors']['ground']['rooms']
    rooms[0] = dict(rooms[0], name='مكتب أ', rect=[0, 0, 4, 6], doors=[door('d-office', 'S', 2)],
                    windows=[{'id': 'w-office', 'edge': 'N', 'offset': 2, 'width': 1.5, 'height': 1.4, 'sill': 0.9}],
                    points=[{'id': 'p1', 'type': 'light', 'x': 2, 'z': 3}])
    rooms[1:1] = [
        {'id': 'office_b', 'name': 'مكتب ب', 'role': 'office', 'rect': [6, 0, 4, 6], 'walls': ['N', 'S', 'E', 'W'],
         'doors': [door('d-ob', 'S', 2)], 'points': [],
         'windows': [{'id': 'w-ob', 'edge': 'N', 'offset': 2, 'width': 1.5, 'height': 1.4, 'sill': 0.9}]},
        {'id': 'reception', 'name': 'الاستقبال', 'role': 'reception', 'rect': [4, 0, 2, 3], 'walls': ['N', 'S', 'E', 'W'],
         'doors': [door('d-rc', 'W', 1.5, 0.9)], 'points': [],
         'windows': [{'id': 'w-rc', 'edge': 'N', 'offset': 1, 'width': 1, 'height': 1.4, 'sill': 0.9}]}]
    return building


class Drawing(Store):
    """GM decision: a plan read from the owner's own file is his stated requirement. Every
    free repair that would change it waits for his yes; the version keeps his rooms as read."""
    STORE = 'يُضاف «مخزن» في الدور الأرضي بمقاس صافٍ 1.8 × 2.8 م. يُضاف باب على الجدار الشمالي لـ«الممر» في الدور الأرضي.'

    def upload(self, reading):
        with patch('acs_plan_sources.read_source', return_value=(SOURCE_ROW, b'synthetic-preview')):
            # «complete»: read as drawn, its missing doors added; a reading the review holds
            # to its voids (a «preserve» transcription shows them as notes only).
            return S.generate_and_save(self.store, PROJECT, ACTOR, dict(
                command(), source_id=SOURCE, source_mode='complete', building_type='office'),
                runner=Runner(copy.deepcopy(reading)))

    def test_a_void_and_a_shaft_off_its_place_are_two_proposals_and_nothing_is_applied(self):
        reading = two_offices()
        rid = self.upload(reading)
        model = self.saved(rid)
        for template, floor in reading['floors'].items():
            self.assertEqual(json.dumps(model['floors'][template]['rooms'], sort_keys=True, ensure_ascii=False),
                             json.dumps(floor['rooms'], sort_keys=True, ensure_ascii=False), 'his rooms, byte for byte')
        review = self.ws().review(rid)
        self.assertFalse(review['can_approve'])
        self.assertTrue({'PLAN_INTERIOR_VOID', 'VERTICAL_CORE_MISMATCH'} <= {i['code'] for i in review['issues']},
                        'saved as his draft with its review')
        shown = S.view(self.store, PROJECT, ACTOR, rid)['repairs']
        self.assertEqual([(r['text'], r['state'], r['why'], r['can_accept']) for r in shown],
                         [(SNAP_PROPOSED, 'ينتظر موافقتك', HIS_DRAWING, True),
                          (self.STORE, 'ينتظر موافقتك', HIS_DRAWING, True)])
        self.assertEqual([(r['room'], r['storey']) for r in shown], [('المصعد', 'الدور الأول'), ('مخزن', 'الدور الأرضي')])
        for row in shown:
            self.assertNotRegex(' '.join(row[k] for k in ('text', 'why', 'rule', 'before', 'after')), LATIN)

        # His yes to one applies that one only; the other still waits for him.
        out = S.accept_repair(self.store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': rid,
                                                           'repair_id': shown[0]['id'], 'confirmed': True})
        one = self.saved(out['revision_id'])
        self.assertEqual((lift(one), one['floors']['ground'], one['floors']['upper']['rooms'][:3]),
                         ([6.0, 8.0, 2.0, 2.0], model['floors']['ground'], model['floors']['upper']['rooms'][:3]))
        left = S.view(self.store, PROJECT, ACTOR, out['revision_id'])['repairs']
        self.assertEqual([(r['text'], r['status'], r['can_accept']) for r in left],
                         [(SNAP_TEXT, 'applied', False), (self.STORE, 'proposed', True)])
        self.assertIn('VERTICAL_CORE_MISMATCH', {i['code'] for i in self.ws().review(rid)['issues']})
        self.assertNotIn('VERTICAL_CORE_MISMATCH', {i['code'] for i in self.ws().review(out['revision_id'])['issues']})

        # And his yes to the other, on the version that kept it.
        two = S.accept_repair(self.store, PROJECT, ACTOR, {'action': 'accept_repair', 'expected_head': out['revision_id'],
                                                           'repair_id': left[1]['id'], 'confirmed': True})
        both = self.saved(two['revision_id'])
        self.assertEqual([r['name'] for r in both['floors']['ground']['rooms']][-1], 'مخزن')
        self.assertTrue(self.ws().review(two['revision_id'])['can_approve'], self.ws().review(two['revision_id'])['issues'])
        self.assertEqual(two['edit_notes'], ['أُضيف «مخزن» في الدور الأرضي بمقاس صافٍ 1.8 × 2.8 م. '
                                             'أُضيف باب على الجدار الشمالي لـ«الممر» في الدور الأرضي.'])

    def test_his_drawing_is_never_ended_needs_repair(self):
        rid = self.upload(two_offices())        # no PlanNeedsRepair: saved as his draft
        self.assertEqual([h['state'] for h in S.view(self.store, PROJECT, ACTOR)['history']], ['DRAFT'])
        self.assertEqual(S.view(self.store, PROJECT, ACTOR)['head'], rid)


class Overlap(unittest.TestCase):
    """D1-65: the non-residential overlap repair writes a row for every room it moves."""

    @staticmethod
    def overlapping():
        def room(rid, name, role, rect):
            return {'id': rid, 'name': name, 'role': role, 'rect': rect, 'walls': ['N', 'S', 'E', 'W']}
        return {'meta': {'type': 'office'}, 'site': {'w': 30, 'd': 30}, 'floor_height': 3.6, 'wall_h': 3.4,
                'wall_t': 0.2, 'levels': [{'id': 'L0', 'index': 0, 'template': 'ground', 'elevation': 0}],
                'floors': {'ground': {'rooms': [room('a', 'قاعة الاجتماعات', 'meeting', [0, 0, 8, 6]),
                                                room('b', 'مكتب المدير', 'office', [4, 2, 6, 5])]}}}

    def test_every_room_the_overlap_repair_moves_is_a_row(self):
        provided = self.overlapping()
        provided['meta']['repairs'] = [{'text': 'صف كتبه المزود', 'status': 'applied'}]
        with patch.object(U, 'call_llm', side_effect=no_provider), \
                patch('acs_plan_bridge.generate_candidate', return_value={'building': provided}):
            out = S.generate_plan_candidate('مبنى مكاتب صغير بدور واحد فيه قاعة اجتماعات ومكتب مدير', [], 'A', 3)
        building = out['building']
        self.assertEqual([r['rect'] for r in building['floors']['ground']['rooms']], [[0, 0, 8, 6], [8, 2, 6, 5]])
        self.assertEqual([(r['step'], r['room'], r['storey'], r['before'], r['after'], r['text'], r['rule'])
                          for r in building['meta']['repairs']],
                         [('overlap', 'مكتب المدير', 'الدور الأرضي', [4.0, 2.0, 6.0, 5.0], [8.0, 2.0, 6.0, 5.0],
                           'نُقل «مكتب المدير» في الدور الأرضي 4 م نحو الشرق، ولم يتغير مقاسه الصافي (5.8 × 4.8 م).',
                           'لا تتداخل غرفتان')], 'the provider\'s row is dropped; the move is written')

    def test_a_whole_building_shifted_as_one_is_one_row(self):
        before = self.overlapping()
        after = copy.deepcopy(before)
        for room in after['floors']['ground']['rooms']:
            room['rect'][1] -= 3
        [row] = SH.rows_for('truck_court', before, after)
        self.assertEqual((row['kind'], row['text']), ('shifted', 'نُقل المبنى كله 3 م نحو الشمال بغرفه كلها، '
                                                                  'ولم يتغير مقاس أي غرفة.'))


PAGE = r"""
const R = await import(process.argv[1]);
const made = [];
const mk = tag => { const n = {tag, children: [], textContent: '', hidden: false, className: '', dataset: {},
  attrs: {}, listeners: {}, setAttribute(k, v) { this.attrs[k] = v; },
  append(...c) { this.children.push(...c); }, replaceChildren(...c) { this.children = c; },
  addEventListener(k, f) { this.listeners[k] = f; },
  querySelector(t) { return this.children.find(c => c.tag === t); }, after(n) { made.push(n); }};
  n.ownerDocument = doc; return n; };
const doc = {createElement: mk, getElementById: id => made.find(n => n.id === id) || null};
const anchor = mk('section');
const accepted = [];
const rows = JSON.parse(process.argv[2]);
const shown = R.fillRepairs(anchor, rows, row => accepted.push(row.id));
const box = made[0];
const items = box.querySelector('ul').children;
items.forEach(li => li.children.filter(c => c.tag === 'button').forEach(b => b.listeners.click()));
console.log(JSON.stringify({shown: shown.length, hidden: box.hidden, title: box.children[0].textContent,
  lead: box.children[1].textContent, lines: items.map(li => li.children.filter(c => c.tag === 'p').map(p => p.textContent)),
  buttons: items.map(li => li.children.filter(c => c.tag === 'button').map(b => b.textContent)), accepted,
  again: R.fillRepairs(anchor, [], null).length, hiddenAfter: box.hidden, boxes: made.length}));
"""


class Page(unittest.TestCase):
    """The record beside the review in the signed-in workspace, run with the page's own code."""

    def test_the_record_is_shown_in_plain_arabic_with_his_yes_on_a_held_repair(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, "node runs the page's own code")
        applied = SH.view_rows(SH.stamp(office(), [dict(r, status='applied') for r in SH.rows_for(
            'core', office(), CA.align_cores(office(), disclose=False)[0])]))
        held = dict(applied[0], id='r2', status='proposed', state='ينتظر موافقتك', can_accept=True,
                    why='لم يُطبَّق دون موافقتك: «المكتب» مقاسه الصافي 9.8 × 5.8 م كما ذكرتَ.')
        module = (ROOT / 'public/app/ui/repair-record.mjs').as_uri()
        out = subprocess.run([node, '--input-type=module', '-e', PAGE, module, json.dumps(applied + [held],
                              ensure_ascii=False)], capture_output=True, text=True, timeout=60, check=True)
        page = json.loads(out.stdout)
        self.assertEqual((page['shown'], page['hidden'], page['boxes']), (2, False, 1))
        self.assertEqual(page['title'], 'تصحيحات ACS المجانية في هذه النسخة')
        self.assertEqual(page['lead'], 'بلا ذكاء اصطناعي ولا تكلفة. ما صُحّح أبقته المراجعة لأنه أنقص ملاحظاتها '
                                       'ولم يُضف غيرها. ما ينتظر موافقتك لا يُطبَّق إلا إذا وافقت عليه.',
                         'it says only what the rows shown are')
        self.assertEqual(page['lines'][0], [
            'صُحّح: ' + SNAP_TEXT,
            'قبل: مقاسه الصافي 1.8 × 1.8 م، موضعه 7 م من الحد الغربي للأرض و8 م من حدها الشمالي (إلى محور جداره)',
            'بعد: مقاسه الصافي 1.8 × 1.8 م، موضعه 6 م من الحد الغربي للأرض و8 م من حدها الشمالي (إلى محور جداره)',
            'القاعدة: عمود المصعد أو المنور في الموضع نفسه في كل دور'])
        self.assertEqual(page['lines'][1][-1], held['why'])
        self.assertEqual(page['buttons'], [[], ['أوافق على هذا التصحيح']])
        self.assertEqual(page['accepted'], ['r2'], 'his yes names the held row only')
        self.assertEqual((page['again'], page['hiddenAfter']), (0, True), 'a version with no repair hides it')
        for line in [page['title'], page['lead']] + [x for item in page['lines'] for x in item]:
            self.assertNotRegex(line.replace('ACS', ''), LATIN, line)



class BedroomDoorJunction(Store):
    """The 20 × 25 villa had a 95 cm leaf split by the landing's end wall."""

    def setUp(self):
        super().setUp()
        import acs_door_junction as junction
        self.junction = junction
        self.leaf = {'id': 'bed-door', 'edge': 'E', 'offset': 1.25, 'width': .95, 'height': 2.2}
        self.bed = {'id': 'bed', 'role': 'bedroom', 'rect': [2, 10, 5.5, 4], 'name': 'غرفة نوم',
                    'doors': [self.leaf], 'windows': []}
        self.hall = {'id': 'landing', 'role': 'lobby', 'rect': [7.5, 11, 3.5, 3], 'doors': [], 'windows': []}
        self.model = {'wall_t': .2, 'levels': [{'index': 0, 'template': 'level'}],
                      'floors': {'level': {'rooms': [self.bed, self.hall]}}}

    def test_prior_reviews_stay_frozen_but_new_designer_drafts_are_repaired(self):
        from acs_plan_bridge import existing_geometry_verifier
        self.model.update(meta={'type': 'villa'}, site={'w': 20, 'd': 25},
                          floor_height=3.2, wall_h=3.0)
        self.hall['doors'] = [dict(self.leaf, id='entry', edge='E', offset=1.5)]
        self.bed['windows'] = [dict(self.leaf, id='window', edge='W', sill=.8, height=1.2)]
        supplied = D.normalise_building(copy.deepcopy(self.model))
        before = existing_geometry_verifier(supplied)
        self.assertNotIn(self.junction.CODE, [i['code'] for i in before['issues'] + before['advisories']])
        fresh = self.junction.start_review(supplied)
        self.assertIn(self.junction.CODE, [i['code'] for i in existing_geometry_verifier(fresh)['issues']])
        self.assertEqual(existing_geometry_verifier(supplied), before)
        self.assertFalse(self.junction.enabled(DW._without_authority(copy.deepcopy(fresh))))
        rid = DW.admit(self.store, PROJECT, ACTOR, {'id': DESIGN_JOB, 'expected_head': None,
                       'resume_command': {'brief': 'فيلا سكنية', 'requirements': []}}, supplied)
        saved = self.saved(rid)
        self.assertTrue(self.junction.enabled(saved))
        self.assertFalse(self.junction.findings(saved))
        self.assertIn('door_junction', [r['step'] for r in SH.rows(saved)])

    def test_unpaired_bedroom_leaf_clears_the_finished_wall_and_stays_on_its_hall(self):
        original = copy.deepcopy(self.model)
        self.assertEqual([r['room_ref'] for r in self.junction.findings(self.model)], [['level', 'bed']])
        fixed, notes = self.junction.slide(self.model, [], '')
        self.assertEqual(self.model, original)
        self.assertEqual(len(notes), 1)
        leaf = fixed['floors']['level']['rooms'][0]['doors'][0]
        self.assertEqual(leaf, dict(self.leaf, offset=1.625))
        self.assertGreater(10 + leaf['offset'] - .95 / 2, 11 + .1)
        self.assertEqual(self.junction.findings(fixed), [])
        self.assertIs(self.junction.slide(fixed, [], '')[0], fixed)

    def test_95cm_leaf_just_clipping_a_20cm_wall_keeps_both_sides_aligned(self):
        self.leaf['offset'] = 1.55
        self.hall['doors'] = [dict(self.leaf, edge='W', id='other', offset=.55)]
        fixed, notes = self.junction.slide(self.model, [], '')
        self.assertEqual(len(notes), 1)
        bed, hall = fixed['floors']['level']['rooms']
        self.assertEqual(10 + bed['doors'][0]['offset'], 11 + hall['doors'][0]['offset'])
        self.assertEqual(hall['doors'][0]['width'], .95)
        self.assertEqual(self.junction.findings(fixed), [])

    def test_no_slide_into_another_opening_furniture_or_a_locked_room(self):
        for name in ('bed', 'landing'):
            self.assertIs(self.junction.slide(self.model, [], '', locked=(('level', name),))[0], self.model)
        self.hall['windows'] = [dict(self.leaf, edge='W', offset=1.2, width=.4)]
        self.assertIs(self.junction.slide(self.model, [], '')[0], self.model)
        self.hall['windows'] = []
        self.bed['objects'] = [dict(kind='desk', x=5.1, z=2, w=.5, d=.5)]
        self.assertIs(self.junction.slide(self.model, [], '')[0], self.model)

    def test_open_passage_open_zone_and_too_short_run(self):
        self.hall['rect'][3] = 1.
        self.assertTrue(self.junction.findings(self.model))
        self.assertIs(self.junction.slide(self.model, [], '')[0], self.model)
        self.leaf['kind'] = 'opening'
        self.assertFalse(self.junction.findings(self.model))
        self.leaf.pop('kind')
        self.hall['walls'] = ['W']
        self.assertFalse(self.junction.findings(self.model))


class DrawnApart(unittest.TestCase):
    """27 Dec 2026: a paid correction that gave a storey its own layout was judged against a plan that still held the
    layout no storey used any more; that fault took the place of the stop it repaired, and the correction was lost."""

    def test_the_layout_no_storey_uses_any_more_is_left_out(self):
        rooms = lambda n: {'rooms': [{'id': 'r%d' % n}]}
        level = lambda i, t: {'index': i, 'template': t}
        before = {'levels': [level(0, 'g'), level(1, 't'), level(2, 't')], 'floors': {'g': rooms(0), 't': rooms(1), 'spare': rooms(2)}}
        both = {'levels': [level(0, 'g'), level(1, 'a'), level(2, 'b')], 'floors': {'g': rooms(0), 'a': rooms(3), 'b': rooms(4)}}
        apart = SH.drawn_apart(before, both)
        self.assertEqual(apart['floors'], {'g': rooms(0), 'spare': rooms(2), 'a': rooms(1), 'b': rooms(1)},
                         'its own storeys as they were, and a spare one that was there before is still told')
        one = {'levels': [level(0, 'g'), level(1, 't'), level(2, 'b')], 'floors': {'g': rooms(0), 't': rooms(1), 'b': rooms(4)}}
        self.assertEqual(set(SH.drawn_apart(before, one)['floors']), {'g', 't', 'b', 'spare'})
        self.assertIn('t', before['floors'], 'the plan given is not touched')


if __name__ == '__main__':
    unittest.main(verbosity=2)
