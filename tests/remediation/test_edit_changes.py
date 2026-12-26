"""A written edit is answered with the parts it changes (FB-17, 2026-12-24).

Live 2026-12-20 (jobs b4ca1539 and 2b406f54): two edits were paid for and refused as
ACS_UPSTREAM_INVALID_JSON. The request asked for the whole plan again and the reply was
411 and 680 tokens long, on a plan of some 30,000 characters: it can only have held the
changed part. The reply is now asked for that way and applied here to the saved plan.

Offline: stand-ins for both providers; no network.
"""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_api_errors as E  # noqa: E402
import acs_edit_changes as C  # noqa: E402
import acs_openai as OA  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from designer_fake_api import VILLA  # noqa: E402
from test_chat_edit_launch import ACTOR, JOB, MARK, PROJECT, _Blk, _Msg, designer_plan, door, fake_anthropic, room  # noqa: E402


def text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def plan():
    """Two storeys on one floor drawing under a roof, with elements that have no id of their own."""
    p = designer_plan()
    rooms = p['floors']['level_0']['rooms']
    rooms[2].update(points=[{'type': 'light', 'x': 1, 'z': 1}, {'type': 'socket', 'x': 0.2, 'z': 3}],
                    objects=[{'id': 'sofa_1', 'kind': 'sofa', 'x': 2, 'z': 2, 'w': 2.4, 'd': 0.9, 'h': 0.8}],
                    windows=[{'id': 'w1', 'edge': 'E', 'offset': 1, 'width': 1.8, 'height': 1.4, 'sill': 0.9}])
    p['floors']['roof'] = {'rooms': [{'id': 'roof_1', 'rect': [3.2, 2.1, 15.6, 16.35], 'role': 'roof', 'auto': True}]}
    p['levels'] = [{'id': 'L0', 'index': 0, 'name': 'الأرضي', 'template': 'level_0'},
                   {'id': 'L1', 'index': 1, 'name': 'الأول', 'template': 'level_0'},
                   {'index': 2, 'kind': 'roof', 'auto': True, 'template': 'roof'}]
    p['site'] = {'w': 30, 'd': 28, 'streets': ['N'],
                 'garden': [{'id': 'pool_1', 'kind': 'pool', 'name': 'مسبح', 'rect': [1, 20, 6, 3]},
                            {'id': 'lawn', 'name': 'حديقة', 'rect': [10, 20, 8, 4]}]}
    p['meta'] = {'type': 'residential', 'units': 1, 'assumptions': ['ارتفاع الدور 3.2 م'], 'acs_roof': {'v': 1}}
    return p


def rooms_reply(*rooms, floor='level_0', **more):
    return dict({'edit': {'floors': {floor: {'rooms': list(rooms)}}}}, **more)


class Apply(unittest.TestCase):
    def setUp(self):
        self.plan = plan()
        self.before = copy.deepcopy(self.plan)

    def tearDown(self):
        self.assertEqual(self.plan, self.before, 'the saved plan is never written on')

    def apply(self, reply):
        self.assertTrue(C.is_changes(reply))
        return C.unnamed(C.apply(C.named(self.plan), reply))

    def refused(self, reply, why):
        with self.assertRaises(C.ChangesError) as caught:
            self.apply(reply)
        self.assertIn(why, str(caught.exception))

    def untouched(self, out, *changed):
        for t, floor in self.before['floors'].items():
            for r in floor['rooms']:
                if r['id'] not in changed:
                    self.assertEqual(json.dumps(room(out, r['id']), ensure_ascii=False),
                                     json.dumps(r, ensure_ascii=False), r['id'])

    def test_a_moved_door_moves_and_nothing_else_does(self):
        out = self.apply(rooms_reply({'id': 'level_0_corridor_1', 'doors': [{'id': 'd2', 'offset': 3.85}]},
                                     {'id': 'level_0_bedroom_1', 'doors': [{'id': 'd1', 'offset': 2.1}]}))
        corridor = room(out, 'level_0_corridor_1')
        self.assertEqual([d['id'] for d in corridor['doors']], ['d1', 'd2', 'd3', 'd4', 'd5', 'd6'])
        self.assertEqual(corridor['doors'][1], door('d2', 'N', 3.85))
        self.assertEqual(room(out, 'level_0_bedroom_1')['doors'], [door('d1', 'S', 2.1)])
        self.untouched(out, 'level_0_corridor_1', 'level_0_bedroom_1')
        self.assertEqual({k: v for k, v in out.items() if k != 'floors'},
                         {k: v for k, v in self.before.items() if k != 'floors'})

    def test_a_list_without_ids_is_written_whole(self):
        out = self.apply(rooms_reply({'id': 'level_0_living_1', 'rect': [6.75, 9.3, 9, 7.45], 'walls': ['N', 'E']}))
        living = room(out, 'level_0_living_1')
        self.assertEqual((living['rect'], living['walls']), ([6.75, 9.3, 9, 7.45], ['N', 'E']))
        self.assertEqual(living['doors'], room(self.before, 'level_0_living_1')['doors'])

    def test_what_has_no_id_is_not_lost_for_not_being_mentioned(self):
        shown = room(C.named(self.plan), 'level_0_living_1')
        names = [p['id'] for p in shown['points']]
        self.assertEqual(len(set(names)), 2)
        out = self.apply(rooms_reply({'id': 'level_0_living_1', 'points': [
            {'id': names[1], 'z': 5}, {'type': 'light', 'x': 4, 'z': 4}]}))
        self.assertEqual(room(out, 'level_0_living_1')['points'], [
            {'type': 'light', 'x': 1, 'z': 1}, {'type': 'socket', 'x': 0.2, 'z': 5}, {'type': 'light', 'x': 4, 'z': 4}])
        self.assertNotIn(C.REF, text(out))
        self.assertEqual(C.unnamed(C.named(self.plan)), self.before)

    def test_nothing_is_removed_unless_it_is_said(self):
        out = self.apply(rooms_reply({'id': 'level_0_living_1', 'doors': [{'id': 'd1', 'offset': 5}]}))
        self.assertEqual(len(room(out, 'level_0_living_1')['doors']), 4)
        out = self.apply({'removed': [{'floor': 'level_0', 'room': 'level_0_living_1', 'in': 'doors', 'id': 'd3'}]})
        self.assertEqual([d['id'] for d in room(out, 'level_0_living_1')['doors']], ['d1', 'd2', 'd4'])
        self.untouched(out, 'level_0_living_1')
        out = self.apply(rooms_reply({'id': 'level_0_living_1', 'windows': []}))
        self.assertEqual(room(out, 'level_0_living_1')['windows'], [], 'an empty list is said')
        out = self.apply({'removed': [{'floor': 'level_0', 'room': 'level_0_lobby_1'}]})
        self.assertEqual(len(out['floors']['level_0']['rooms']), 4)
        out = self.apply(rooms_reply({'id': 'level_0_living_1', 'name': None}))
        self.assertNotIn('name', room(out, 'level_0_living_1'))

    def test_the_site_is_edited_by_element(self):
        out = self.apply({'edit': {'site': {'garden': [{'id': 'lawn', 'rect': [10, 20, 10, 4]},
                                                       {'id': 'play_1', 'name': 'ساحة لعب', 'rect': [1, 24, 5, 3]}]}},
                          'removed': [{'site': 'garden', 'id': 'pool_1'}]})
        self.assertEqual([g['id'] for g in out['site']['garden']], ['lawn', 'play_1'])
        self.assertEqual(out['site']['garden'][0]['rect'], [10, 20, 10, 4])
        self.assertEqual((out['site']['w'], out['site']['streets']), (30, ['N']))

    def test_one_storey_of_a_shared_floor_is_copied_first(self):
        out = self.apply(dict(rooms_reply({'id': 'level_0_living_1', 'wall_color': '#aabbcc'}, floor='level_1'),
                              copies=[{'from': 'level_0', 'to': 'level_1', 'levels': ['L1']}]))
        self.assertEqual([lv['template'] for lv in out['levels']], ['level_0', 'level_1', 'roof'])
        self.assertEqual(out['floors']['level_0'], self.before['floors']['level_0'])
        self.assertEqual(out['floors']['level_1']['rooms'][2]['wall_color'], '#aabbcc')
        self.assertEqual(len(out['floors']['level_1']['rooms']), 5)
        self.refused({'copies': [{'from': 'level_0', 'to': 'roof', 'levels': ['L1']}]}, 'copy')
        self.refused({'copies': [{'from': 'level_0', 'to': 'x', 'levels': ['L7']}]}, 'L7')
        self.refused(rooms_reply({'id': 'level_0_living_1', 'wall_color': '#aabbcc'}, floor='L1'), 'shared')

    def test_levels_keep_the_ones_not_mentioned(self):
        new = {'id': 'store_1', 'rect': [3.2, 2.1, 4, 4], 'role': 'store', 'walls': 'all'}
        out = self.apply({'edit': {'levels': [{'id': 'L2', 'index': 2, 'name': 'الثاني', 'template': 'level_2'},
                                              {'template': 'roof', 'index': 3}],
                                   'floors': {'level_2': {'rooms': [new]}}}})
        self.assertEqual([(lv.get('id'), lv['index'], lv['template']) for lv in out['levels']],
                         [('L0', 0, 'level_0'), ('L1', 1, 'level_0'), ('L2', 2, 'level_2'), (None, 3, 'roof')])
        self.assertEqual(out['floors']['level_2'], {'rooms': [new]})
        out = self.apply({'removed': [{'level': 'L1'}]})
        self.assertEqual([lv.get('id') for lv in out['levels']], ['L0', None])
        self.assertIn('level_0', out['floors'], 'the floor another level stands on is kept')
        self.refused({'edit': {'levels': [{'id': 'L9', 'name': 'x'}]}}, 'level')

    def test_a_storey_moved_to_a_floor_of_its_own_keeps_its_rooms(self):
        """A reply that skips ``copies`` and writes the one room it changed on a new floor."""
        reply = {'edit': {'floors': {'typical__F2': {'rooms': [{'id': 'level_0_living_1', 'rect': [6.75, 9.3, 9, 7.45],
                                                                'wall_color': '#22c55e'}]}},
                          'levels': [{'id': 'L1', 'template': 'typical__F2'}]}}
        out = self.apply(reply)
        self.assertEqual([lv['template'] for lv in out['levels']], ['level_0', 'typical__F2', 'roof'])
        self.assertEqual([r['id'] for r in out['floors']['typical__F2']['rooms']],
                         [r['id'] for r in self.before['floors']['level_0']['rooms']])
        self.assertEqual(out['floors']['typical__F2']['rooms'][2]['wall_color'], '#22c55e')
        self.assertEqual(len(out['floors']['typical__F2']['rooms'][2]['doors']), 4)
        self.untouched(out)
        beside = {'edit': {'floors': reply['edit']['floors']}, 'levels': reply['edit']['levels']}
        self.assertEqual(text(self.apply(beside)), text(out), 'a part told beside the changes is one of them')
        self.refused(dict(reply, levels=[]), 'twice')
        del reply['edit']['levels']
        self.refused(reply, 'typical__F2')
        self.refused({'edit': {'levels': [{'id': 'L1', 'template': 'x'}, {'index': 2, 'template': 'x'}]}}, 'made of two')

    def test_a_storey_made_like_another_leaves_no_floor_behind(self):
        out = self.apply({'edit': {'levels': [{'index': 2, 'template': 'level_0', 'kind': None, 'auto': None}]}})
        self.assertEqual([lv['template'] for lv in out['levels']], ['level_0'] * 3)
        self.assertEqual(list(out['floors']), ['level_0'])

    def test_a_floor_of_no_level_is_removed_whole(self):
        """The review asked the customer to have such a floor deleted, and a reply had no way to say it: he paid for
        an edit that was refused, or that left the floor there with no room (26 Dec 2026)."""
        spare = plan()
        spare['floors']['old'] = {'rooms': [{'id': 'old_a', 'role': 'majlis', 'rect': [0, 0, 4, 4]}, {'id': 'old_b', 'role': 'wc', 'rect': [4, 0, 2, 2]}]}
        kept = text(plan()['floors'])
        for reply in ({'removed': [{'floor': 'old'}]}, {'edit': {'floors': {'old': None}}},
                      {'removed': [{'floor': 'old', 'room': 'old_a'}, {'floor': 'old', 'room': 'old_b'}]}):
            with self.subTest(reply=reply):
                self.assertEqual(text(C.apply(spare, reply)['floors']), kept)
        one = C.apply(spare, {'removed': [{'floor': 'old', 'room': 'old_a'}]})
        self.assertEqual([r['id'] for r in one['floors']['old']['rooms']], ['old_b'])
        both = C.apply(spare, {'removed': [{'floor': 'level_0'}, {'level': 'L0'}, {'level': 'L1'}]})
        self.assertEqual(sorted(both['floors']), ['old', 'roof'], 'the order of the removals does not matter')

    def test_a_shape_is_written_whole(self):
        living = self.plan['floors']['level_0']['rooms'][2]
        living['bays'] = [{'edge': 'N', 'offset': 1, 'width': 2, 'depth': 1}, {'edge': 'E', 'offset': 1, 'width': 2, 'depth': 1}]
        self.before = copy.deepcopy(self.plan)
        self.assertNotIn(C.REF, text(room(C.named(self.plan), 'level_0_living_1')['bays']))
        wider = [{'edge': 'N', 'offset': 1, 'width': 3, 'depth': 1}]
        out = self.apply(rooms_reply({'id': 'level_0_living_1', 'bays': wider}))
        self.assertEqual(room(out, 'level_0_living_1')['bays'], wider)

    def test_an_element_told_without_its_id_is_not_doubled(self):
        out = self.apply(rooms_reply({'id': 'level_0_living_1', 'points': [{'type': 'light', 'x': 1, 'z': 1}, {'type': 'ac', 'x': 2, 'z': 0.2}],
                                      'windows': [{'edge': 'E', 'offset': 1, 'width': 2.4}]}))
        living = room(out, 'level_0_living_1')
        self.assertEqual([p['type'] for p in living['points']], ['light', 'socket', 'ac'])
        self.assertEqual(living['windows'], [{'id': 'w1', 'edge': 'E', 'offset': 1, 'width': 2.4, 'height': 1.4, 'sill': 0.9}])

    def test_the_replys_word_is_added_and_the_servers_is_kept(self):
        for reply in ({'edit': {'meta': {'assumptions': ['وسّعنا الصالة'], 'chat_outcome': {'kind': 'done'}, 'acs_roof': None}}},
                      {'edit': {}, 'assumptions': ['وسّعنا الصالة'], 'chat_outcome': {'kind': 'done'}},
                      {'edit': {}, 'meta': {'assumptions': ['وسّعنا الصالة', 'ارتفاع الدور 3.2 م'], 'chat_outcome': {'kind': 'done'}}}):
            with self.subTest(reply=reply):
                meta = self.apply(reply)['meta']
                self.assertEqual(meta['assumptions'], ['ارتفاع الدور 3.2 م', 'وسّعنا الصالة'])
                self.assertEqual((meta['chat_outcome'], meta['acs_roof'], meta['units']), ({'kind': 'done'}, {'v': 1}, 1))
        self.plan['meta'].update(requirements=['مجلس 5 × 5'], extras=['مصعد'])
        self.before = copy.deepcopy(self.plan)
        meta = self.apply({'edit': {'meta': {'requirements': ['لون المجلس'], 'extras': [], 'added': 'لون الجدران',
                                             'assumptions': 'وسّعنا الصالة'}}})['meta']
        self.assertEqual((meta['requirements'], meta['extras'], meta['added'], meta['assumptions']),
                         (['مجلس 5 × 5', 'لون المجلس'], ['مصعد'], ['لون الجدران'], ['ارتفاع الدور 3.2 م', 'وسّعنا الصالة']))

    def test_what_does_not_fit_the_plan_is_refused_never_guessed(self):
        living = 'level_0_living_1'
        for reply, why in (
                (rooms_reply({'id': 'level_0_kitchen_9', 'name': 'مطبخ'}), 'level_0_kitchen_9'),
                (rooms_reply({'name': 'مطبخ'}), 'no id'),
                (rooms_reply({'id': living, 'doors': [{'id': 'd9', 'offset': 1}]}), 'd9'),
                (rooms_reply({'id': living, 'doors': ['d1']}), 'doors'),
                (rooms_reply({'id': living}, floor='level_9'), 'level_9'),
                (rooms_reply({'id': living, 'rect': 'x'}), 'rect'),
                ({'edit': {'site': {'garden': 'x'}}}, 'garden'),
                ({'edit': {'site': []}}, 'site'),
                ({'edit': {'rooms': []}}, 'rooms'),
                ({'edit': {'wall_t': None}}, 'wall_t'),
                ({'edit': [1]}, 'edit'),
                ({'edit': {}, 'removed': 'd1'}, 'removed'),
                ({'removed': [{'floor': 'level_0', 'room': living, 'in': 'doors', 'id': 'd9'}]}, 'd9'),
                ({'removed': [{'floor': 'level_0', 'room': living, 'in': 'doors'}]}, 'no id'),
                ({'removed': [{'floor': 'level_0', 'room': 'level_0_kitchen_9'}]}, 'level_0_kitchen_9'),
                ({'removed': [{'site': 'garden', 'id': 'x'}]}, 'x'),
                ({'removed': [{'floor': ['level_0'], 'room': living}]}, living),
                ({'removed': [{'floor': ['level_0']}]}, 'level_0'),
                ({'removed': [{'floor': 'level_9'}]}, 'level_9'),
                ({'removed': [{'floor': 'level_0'}]}, 'the floor of a level'),
                ({'edit': {'floors': {'level_0': None}}}, 'the floor of a level'),
                ({'removed': [{'floor': 'level_0', 'room': None}]}, 'None'),
                ({'removed': [{'id': 'd1'}]}, 'nothing')):
            with self.subTest(reply=reply):
                self.refused(reply, why)

    def test_an_id_two_lists_share_needs_its_list(self):
        self.plan['floors']['level_0']['rooms'][2]['windows'][0]['id'] = 'd1'
        self.before = copy.deepcopy(self.plan)
        self.refused({'removed': [{'floor': 'level_0', 'room': 'level_0_living_1', 'id': 'd1'}]}, 'd1')
        out = self.apply({'removed': [{'floor': 'level_0', 'room': 'level_0_living_1', 'in': 'windows', 'id': 'd1'}]})
        self.assertEqual((len(room(out, 'level_0_living_1')['doors']), room(out, 'level_0_living_1')['windows']), (4, []))

    def test_a_whole_plan_is_told_from_changes(self):
        self.assertFalse(C.is_changes(self.plan))
        self.assertFalse(C.is_changes(dict(self.plan, _opening_identity={})))
        self.assertFalse(C.is_changes({}))
        self.assertFalse(C.is_changes([]))
        # A part of the plan sent without the wrapper is still a part of the plan.
        bare = {'floors': {'level_0': {'rooms': [{'id': 'level_0_stair_w', 'doors': [{'id': 'd1', 'width': 1.2}]}]}},
                'meta': {'chat_outcome': {'kind': 'done'}}}
        out = self.apply(bare)
        self.assertEqual(room(out, 'level_0_stair_w')['doors'][0]['width'], 1.2)
        self.untouched(out, 'level_0_stair_w')

    def test_a_real_villa_keeps_every_room_it_was_not_asked_about(self):
        villa = D.normalise_building(json.loads(VILLA))
        for t, floor in villa['floors'].items():
            for r in floor['rooms']:
                out = C.unnamed(C.apply(C.named(villa), rooms_reply({'id': r['id'], 'floor_color': '#cccccc'}, floor=t)))
                r2 = next(x for x in out['floors'][t]['rooms'] if x['id'] == r['id'])
                self.assertEqual({k: v for k, v in r2.items() if k != 'floor_color'},
                                 {k: v for k, v in r.items() if k != 'floor_color'})
                r2.pop('floor_color')
                if 'floor_color' in r:
                    r2['floor_color'] = r['floor_color']
                self.assertEqual(text(out), text(villa))


class Edit(unittest.TestCase):
    """acs_understand.apply_notes, and the job that saves its result."""
    ASK = [{'text': 'اجعل فتحة الدرج الغربي على الصالة فقط'}]
    REPLY = {'edit': {'floors': {'level_0': {'rooms': [
        {'id': 'level_0_stair_w', 'doors': [{'id': 'd1', 'width': 1.2, 'offset': 0.6}]},
        {'id': 'level_0_living_1', 'doors': [door('d5', 'W', 6.95, 1.2)]}]}},
        'meta': {'chat_outcome': {'kind': 'done'}}}}

    def edit(self, reply, base=None):
        with patch.object(U, 'call_llm', return_value=json.dumps(reply, ensure_ascii=False)):
            return U.apply_notes(base or designer_plan(), self.ASK)

    def test_the_changes_are_applied_under_the_same_checks(self):
        out = self.edit(self.REPLY)
        living = room(out, 'level_0_living_1')['doors']
        self.assertEqual([d['id'] for d in living[:4]], ['d1', 'd2', 'd3', 'd4'])
        self.assertNotIn(living[4]['id'], {'d1', 'd2', 'd3', 'd4', 'd5', 'd6'}, 'an ID of its own in the building')
        self.assertEqual(room(out, 'level_0_stair_w')['doors'][0]['width'], 1.2)
        self.assertIn('_opening_identity', out)
        door_without_id = copy.deepcopy(self.REPLY)
        del door_without_id['edit']['floors']['level_0']['rooms'][1]['doors'][0]['id']
        self.assertEqual(len(room(self.edit(door_without_id), 'level_0_living_1')['doors']), 5)

    def test_a_copied_floor_gets_door_ids_of_its_own(self):
        base = plan()
        out = self.edit({'copies': [{'from': 'level_0', 'to': 'level_1', 'levels': ['L1']}],
                         'edit': {'floors': {'level_1': {'rooms': [{'id': 'level_0_living_1', 'wall_color': '#aabbcc'}]}}}}, base)
        first = {o['id'] for r in out['floors']['level_1']['rooms'] for o in r.get('doors') or []}
        ground = {o['id'] for r in out['floors']['level_0']['rooms'] for o in r.get('doors') or []}
        self.assertEqual(len(first), sum(len(r.get('doors') or []) for r in base['floors']['level_0']['rooms']))
        self.assertFalse(first & ground)

    def test_a_reply_that_does_not_fit_is_refused_in_plain_arabic(self):
        for reply in (rooms_reply({'id': 'level_0_kitchen_9', 'name': 'مطبخ'}),
                      {'removed': [{'level': 0}]}, {'removed': [{'level': 0}, {'floor': 'level_0'}]}):      # no storey is left
            with self.subTest(reply=reply):
                with self.assertRaises(E.AcsApiError) as caught:
                    self.edit(reply)
                self.assertEqual(caught.exception.code, E.ACS_UPSTREAM_INVALID_JSON)
                self.assertIn('لم يُطبّق التعديل', str(caught.exception))
                self.assertNotIn('level', str(caught.exception))

    def save(self, call):
        import acs_generation_job as JOBS
        from test_connected_workspace import Runner, command
        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            head = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(designer_plan()))
            before = S.workspace(store, PROJECT, ACTOR).get(head).model
            with patch('acs_generation_job.default_runner', return_value=JOBS.JobRunner(executor='thread')), call:
                saved = S.chat_and_save(store, PROJECT, ACTOR, {
                    'action': 'chat_edit', 'job_id': JOB, 'expected_head': head, 'confirmed': True,
                    'max_provider_calls': 3, 'notes': self.ASK})
            return head, saved, before, S.workspace(store, PROJECT, ACTOR).get(saved).model

    def check_saved(self, head, saved, before, model):
        self.assertNotEqual(saved, head)
        self.assertEqual(len(room(model, 'level_0_living_1')['doors']), 5)
        for rid in ('level_0_bedroom_1', 'level_0_corridor_1', 'level_0_lobby_1'):
            self.assertEqual(room(model, rid), room(before, rid))

    def test_the_provider_of_20_december_now_saves_its_edit(self):
        """The changed part alone, with the wrapper and without it, over that provider's transport."""
        sent = []
        for reply in (self.REPLY, self.REPLY['edit']):

            def respond(body, timeout=480, reply=reply):
                sent.append(body)
                return OA.Result(json.dumps(reply, ensure_ascii=False), 40869, 411, 'end_turn')
            with self.subTest(wrapped=reply is self.REPLY), patch.object(OA, 'enabled', return_value=True), \
                    patch.dict(os.environ, {'ACS_LLM_PROVIDER': 'anthropic', 'ACS_LLM_API_KEY': 'sk-' + 'a' * 32}):
                self.check_saved(*self.save(patch.object(OA, 'respond', side_effect=respond)))
        self.assertEqual(len(sent), 2, 'one request each')
        self.assertIn('لا النموذج كاملًا', sent[0]['instructions'])

    def test_the_other_provider_is_asked_the_same_way(self):
        module, sent = fake_anthropic(lambda n: _Msg([_Blk('text', json.dumps(self.REPLY, ensure_ascii=False))], 'end_turn'))
        env = {'ACS_LLM_PROVIDER': 'anthropic', 'ACS_LLM_BASE_URL': '', 'ACS_LLM_API_KEY': 'sk-' + 'a' * 32,
               'ACS_LLM_MODEL': 'claude-sonnet-5', 'ACS_TEXT_PROVIDER': 'anthropic'}
        with patch.dict(os.environ, env), patch.dict(sys.modules, {'anthropic': module}):
            out = U.apply_notes(designer_plan(), self.ASK)
        self.assertEqual(len(room(out, 'level_0_living_1')['doors']), 5)
        self.assertEqual(room(out, 'level_0_stair_w')['doors'][0]['width'], 1.2)
        self.assertEqual(len(sent), 1)

    def test_the_request_asks_for_the_changes_and_shows_the_plan_once(self):
        asked = []

        def capture(prompt, **kwargs):
            asked.append(prompt)
            return json.dumps(self.REPLY, ensure_ascii=False)
        with patch.object(U, 'call_llm', side_effect=capture):
            U.apply_notes(plan(), self.ASK)
        prompt = asked[0]
        for part in ('أعِد ما يتغيّر فقط', '"removed"', '"copies"', 'عدم الذكر ليس حذفًا', 'edit.meta.assumptions',
                     'مخطط كامل لا يستعمله أي دور في levels {"floor": "<template>"}'):
            self.assertIn(part, prompt)
        self.assertNotIn('وأعِد **النموذج الكامل**', prompt)
        shown = prompt[prompt.index(MARK) + len(MARK):]
        self.assertEqual(json.loads(shown), C.named(json.loads(shown)), 'every element can be named')
        self.assertNotIn('": ', shown, 'no spaces are paid for')
        whole, edit = U.system_prompt('villa'), U.system_prompt('villa', edit=True)
        self.assertIn('أخرج كائن Building JSON كاملاً', whole)
        self.assertNotIn('أخرج كائن Building JSON كاملاً', edit)
        # The rule for one storey of a shared floor is told in the edit's own format.
        self.assertIn(U.COPY_FLOOR_RULE, whole)
        self.assertNotIn('typical__F2', edit)
        self.assertIn('في copies', edit)


if __name__ == '__main__':
    unittest.main(verbosity=1)
