"""A bedroom gets the bathroom it faces across a corridor's end as its own (owner, 2026-12-08).

Live, on the owner's laptop: draft 3 of a two-storey villa («غرفة نوم رئيسية بحمام خاص»).
«حمام الغرفة الرئيسية» was drawn on the far side of «ممر الدور العلوي أ», facing the master
bedroom across the corridor's last 3 m, and both doors opened onto the corridor. The bathroom
was not private, so the review held the draft with one blocking note (bedrooms with a private
bathroom: 0 of 1), and a chat edit asking for it was refused.

Now, with no provider call:
- a new generation gives the bedroom that bathroom: the bathroom takes the corridor's end up to
  the bedroom's wall and opens from the bedroom, the bedroom's door moves to what is left of
  the corridor, and the review has nothing left to say;
- a saved draft gets the same in one free step («اجعل للغرفة حمامًا خاصًّا»), as a new version;
- nothing changes when the count is met, a room involved is locked or its size is fixed, or
  the change would add any note to the review.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_understand as U
import acs_villa_program as V
import acs_workspace_service as S
import acs_ensuite_repair as E
from acs_ensuite_repair import pull_ensuite
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanError, PlanWorkspace
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter

DRAFT = json.loads((ROOT / 'tests/remediation/fixtures/launch/owner_villa_draft3.layout').read_text(encoding='utf-8'))
PROJECT = '11111111-1111-4111-8111-111111111111'
ACTOR = '22222222-2222-4222-8222-222222222222'
NOTE = ('صار «حمام الغرفة الرئيسية» خاصًّا بـ«غرفة النوم الرئيسية» في الدور العلوي: امتدّ الحمام فوق آخر 3 م '
        'من «ممر الدور العلوي أ» حتى جدار الغرفة فصار مقاسه الصافي 2.8 × 4.3 م، وبابه الآن من الغرفة لا من '
        'الممر، وانتقل باب الغرفة إلى ما بقي من الممر. لم يتغير مقاس غرفة أخرى.')


# FE-1 (2026-12-08): what the draft's stair room holds against approval, before and after the step.
STAIR = [('STAIR_ROOM_SHORT', None)]


def model():
    return copy.deepcopy(DRAFT['model'])


def rooms(building, template='upper'):
    return {r['id']: r for r in building['floors'][template]['rooms']}


def review(building, requirements=None):
    ws = PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(building, brief=DRAFT['brief'], requirements=requirements or DRAFT['requirements'],
                     expected_head=None, note='draft 3')
    return ws.review(rev.id)


def no_provider(*a, **k):
    raise AssertionError('no provider call')


def world(room, point):
    return room['rect'][0] + point['x'], room['rect'][1] + point['z']


def door_span(room, door):
    origin = room['rect'][0] if door['edge'] in ('N', 'S') else room['rect'][1]
    return origin + door['offset'] - door['width'] / 2, origin + door['offset'] + door['width'] / 2


class TheOwnersDraft(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = review(model())
        cls.saved = model()
        cls.out, cls.notes = pull_ensuite(cls.saved, DRAFT['requirements'], DRAFT['brief'])
        cls.after = review(cls.out)

    def test_the_draft_was_held_by_its_en_suite_count_alone(self):
        self.assertFalse(self.before['can_approve'])
        # FE-1 (2026-12-08): the draft's 3.6 m storey has no legal U stair with a floor
        # landing in its 2.8 × 3.8 m clear stair room (it needs 4.05 m), and the stair
        # drawn there runs under the upper stair room's door; both now block as well.
        self.assertEqual([(i['code'], i.get('requirement_id')) for i in self.before['issues']],
                         [('REQUIREMENT_MISMATCH', 'villa-ensuite_bedroom_count-all')] + STAIR)
        self.assertEqual(V.ensuite_bedroom_count(model()), 0)
        print('PASS: draft 3 was held by one programme note (no bedroom with a private bathroom) and its stair')

    def test_the_bathroom_becomes_the_master_bedrooms_own(self):
        self.assertEqual(self.notes, [NOTE])
        self.assertEqual(V.ensuite_bedroom_count(self.out), 1)
        self.assertEqual([(i['code'], i.get('requirement_id')) for i in self.after['issues']], STAIR,
                         'the review has nothing left to say but the stair room (FE-1), which the step does not touch')
        before, after = rooms(model()), rooms(self.out)
        self.assertEqual(after['master_bath']['rect'], [15.5, 9.5, 3.0, 4.5], 'grown across the corridor to the wall')
        self.assertEqual(after['corridor_upper_a']['rect'], [7.0, 9.5, 8.5, 1.5], 'shorter at its east end only')
        changed = {rid for rid in before if before[rid]['rect'] != after[rid]['rect']}
        self.assertEqual(changed, {'master_bath', 'corridor_upper_a'}, 'no other room moves or changes size')
        self.assertEqual(rooms(model(), 'ground'), rooms(self.out, 'ground'), 'the ground storey is untouched')
        print('PASS: the master bathroom takes the corridor end; only the stair room is left to the review')

    def test_the_doors_follow(self):
        after = rooms(self.out)
        bed, bath, cor = after['bedroom1_master'], after['master_bath'], after['corridor_upper_a']
        self.assertEqual([(d['edge'], d['offset']) for d in bath['doors']], [('N', 1.0)], 'one door, where it was')
        self.assertEqual(V.private_bedroom(bath, list(after.values())), bed)
        to_bath = [d for d in bed['doors'] if d['id'].startswith('bedroom1_master_to_master_bath')]
        to_corridor = [d for d in bed['doors'] if d['id'].startswith('bedroom1_master_to_corridor_upper_a')]
        self.assertEqual(len(bed['doors']), 2)
        self.assertEqual(door_span(bed, to_bath[0]), door_span(bath, bath['doors'][0]), 'the two halves meet')
        lo, hi = door_span(bed, to_corridor[0])
        self.assertTrue(13.5 + 0.25 - 1e-6 <= lo and hi <= 15.5 - 0.25 + 1e-6, (lo, hi))
        twin = [d for d in cor['doors'] if d['id'].startswith('corridor_upper_a_to_bedroom1_master')]
        self.assertEqual(door_span(cor, twin[0]), (lo, hi))
        ids = {d['id'] for d in cor['doors']}
        self.assertNotIn('d_ca_mbath', ids)
        self.assertNotIn('d_ca_bm1', ids)
        for kept in ('d_ca_b2', 'd_ca_bath2', 'd_ca_stairs', 'd_corridor_upper_a_to_store'):
            self.assertIn(kept, ids, kept)
        print('PASS: the bathroom opens from the bedroom; the bedroom keeps a door onto the corridor')

    def test_lights_stay_where_they_were_drawn(self):
        before, after = rooms(model()), rooms(self.out)
        for rid in ('master_bath', 'corridor_upper_a'):
            self.assertEqual(world(after[rid], after[rid]['points'][0]), world(before[rid], before[rid]['points'][0]), rid)
        print('PASS: a light point stays in place when its room\'s corner moves')

    def test_the_draft_given_is_kept_and_the_note_is_disclosed(self):
        self.assertEqual(self.saved, DRAFT['model'], 'the model given is never changed')
        self.assertIn(NOTE, self.out['meta']['assumptions'])
        out, notes = pull_ensuite(model(), DRAFT['requirements'], DRAFT['brief'], disclose=False)
        self.assertEqual(notes, [NOTE])
        self.assertNotIn(NOTE, out['meta'].get('assumptions') or [])
        print('PASS: the draft given is kept; the change is disclosed')


class NothingChanges(unittest.TestCase):
    def unchanged(self, building, requirements=None, **kw):
        out, notes = pull_ensuite(building, requirements if requirements is not None else DRAFT['requirements'],
                                  DRAFT['brief'], **kw)
        self.assertEqual(notes, [])
        self.assertIs(out, building)

    def test_when_the_count_is_met_or_not_asked(self):
        met = [dict(r, expected=0) if r['metric'] == 'ensuite_bedroom_count' else r for r in DRAFT['requirements']]
        self.unchanged(model(), met)
        self.unchanged(model(), [r for r in DRAFT['requirements'] if r['metric'] != 'ensuite_bedroom_count'])
        self.unchanged(model(), [])
        print('PASS: nothing changes when no private bathroom is missing')

    def test_when_a_room_involved_is_locked(self):
        for rid in ('master_bath', 'corridor_upper_a', 'bedroom1_master'):
            with self.subTest(rid=rid):
                self.unchanged(model(), locked=[('upper', rid)])
        print('PASS: a locked bedroom, corridor or bathroom is never changed')

    def test_a_master_bedroom_still_waiting_keeps_the_bathroom_for_itself(self):
        # «حمام الغرفة الرئيسية» also faces «غرفة نوم ٣» across the end of «ممر الدور العلوي ج»;
        # with the master locked, it is never given to bedroom 3.
        building = model()
        bath = rooms(building)['master_bath']
        bath['doors'] = [dict(bath['doors'][0], id='d_mbath_cc', edge='S')]
        cc = rooms(building)['corridor_upper_c']
        cc['doors'].append({'id': 'd_cc_mbath', 'edge': 'N', 'width': 0.8, 'height': 2.1, 'offset': 15.0, 'material': 'wood'})
        ca = rooms(building)['corridor_upper_a']
        ca['doors'] = [d for d in ca['doors'] if d['id'] != 'd_ca_mbath']
        self.unchanged(building, locked=[('upper', 'bedroom1_master')])
        print('PASS: the master\'s en-suite is never given to another bedroom while the master waits')

    def test_when_a_confirmed_program_fixes_the_bathrooms_size(self):
        building = model()
        building['meta']['acs_brief_program'] = {'schema': 'acs.brief-program/1'}
        self.unchanged(building)
        print('PASS: a bathroom whose size a confirmed program fixes is not grown')

    def test_when_the_bathroom_has_a_window_onto_the_corridor(self):
        building = model()
        rooms(building)['master_bath']['windows'] = [
            {'id': 'w_mbath_n', 'edge': 'N', 'sill': 1.6, 'width': 0.6, 'height': 0.6, 'offset': 2.2}]
        self.unchanged(building)
        self.assertIsNone(E._apply(copy.deepcopy(building), 'upper', 'bedroom1_master', 'S', 'corridor_upper_a',
                                   'master_bath', 15.5, 18.5, True), 'refused by the window')
        print('PASS: a window would end up inside the bathroom: nothing changes')

    def test_when_the_corridor_left_would_be_too_short(self):
        building = model()
        cor = rooms(building)['corridor_upper_a']
        # The corridor starts 1 m west of the bathroom: only 1 m would be left.
        cor['rect'] = [14.5, 9.5, 4, 1.5]
        cor['doors'] = [d for d in cor['doors'] if d['id'] in ('d_ca_bm1', 'd_ca_mbath')]
        for d in cor['doors']:
            d['offset'] -= 7.5
        cor['points'] = []
        self.unchanged(building)
        self.assertIsNone(E._apply(copy.deepcopy(building), 'upper', 'bedroom1_master', 'S', 'corridor_upper_a',
                                   'master_bath', 15.5, 18.5, True), 'refused by the length left')
        print('PASS: a corridor is never cut below 1.2 m')


class TheFreeStep(unittest.TestCase):
    def test_a_saved_draft_gets_it_as_a_new_version(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(U, 'call_llm', side_effect=no_provider):
            db = SQLitePlanStore(Path(tmp) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            ws = S.workspace(store, PROJECT, ACTOR)
            v3 = ws.propose(model(), brief=DRAFT['brief'], requirements=DRAFT['requirements'], expected_head=None,
                            note='V3')
            store.save_revision(PROJECT, actor_id=ACTOR, revision=v3, expected_head=None)
            before = S.view(store, PROJECT, ACTOR)
            self.assertEqual([f['code'] for f in before['review_findings'] if f.get('severity') != 'advisory'],
                             ['REQUIREMENT_MISMATCH'] + [code for code, _ in STAIR])
            with self.assertRaises(PlanError) as stale:
                S.ensuite_version(store, PROJECT, ACTOR, {'action': 'ensuite_version', 'expected_head': 'plan_other'})
            self.assertEqual(stale.exception.code, 'STALE_REVISION')
            result = S.ensuite_version(store, PROJECT, ACTOR, {'action': 'ensuite_version', 'expected_head': v3.id})
            self.assertNotEqual(result['revision_id'], v3.id, 'a new version')
            self.assertEqual(result['edit_notes'], [NOTE])
            self.assertNotIn('edit_warnings', result)
            after = S.view(store, PROJECT, ACTOR)
            self.assertEqual([f['code'] for f in after['review_findings'] if f.get('severity') != 'advisory'],
                             [code for code, _ in STAIR], 're-checked: only the stair room (FE-1) stops approval')
            kept = S.workspace(store, PROJECT, ACTOR).get(v3.id).model
            self.assertEqual(rooms(kept)['master_bath']['rect'], [15.5, 11, 3, 3], 'V3 is kept as it was')
            new = S.workspace(store, PROJECT, ACTOR).get(after['revision_id']).model
            roof = [lv for lv in new['levels'] if lv.get('kind') == 'roof']
            # One over the top storey, one over the ground floor's kitchen, WC and passage that
            # nothing stands on. Neither the step nor the roofs leave a floor no storey names.
            self.assertEqual([lv.get('auto') for lv in roof], [True, True], 'the automatic roofs are kept')
            self.assertEqual({lv['template'] for lv in new['levels']}, set(new['floors']))
            with self.assertRaises(PlanError) as nothing:
                S.ensuite_version(store, PROJECT, ACTOR, {'action': 'ensuite_version',
                                                          'expected_head': after['revision_id']})
            self.assertEqual(nothing.exception.code, 'PLAN_ENSUITE_NOT_FOUND')
            self.assertIn('لم يتغير شيء', str(nothing.exception))
            # FE-1: the free door step has nowhere to slide the upper stair door (the 1 m of
            # wall it shares with the corridor lies beside a 0.16 m floor landing): it says
            # so and saves nothing; the size finding names the remedy (test_stair_review).
            with self.assertRaises(PlanError) as door:
                S.stair_door_version(store, PROJECT, ACTOR, {'action': 'stair_door_version',
                                                             'expected_head': after['revision_id']})
            self.assertEqual(door.exception.code, 'PLAN_STAIR_DOOR_NOT_MOVED')
            self.assertIn('لم يتغير شيء', str(door.exception))
            self.assertEqual(S.view(store, PROJECT, ACTOR)['revision_id'], after['revision_id'], 'nothing saved')
        print('PASS: «اجعل للغرفة حمامًا خاصًّا» saves a new version free; only the stair room is left')

    def test_the_action_reaches_the_server_and_a_new_generation(self):
        import acs_plan_commands as C
        self.assertIn('ensuite_version', C._OPTIONAL_TYPOLOGY_COMPARISON_ACTIONS)
        http = (ROOT / 'acs_workspace_http.py').read_text(encoding='utf-8')
        self.assertIn('elif action == "ensuite_version":', http)
        self.assertIn('SERVICE.ensuite_version', http)
        service = (ROOT / 'acs_workspace_service.py').read_text(encoding='utf-8')
        voids = service.index('candidate, _ = close_voids(candidate, requirements, brief)')
        ensuite = service.index('candidate, _ = pull_ensuite(candidate, requirements, brief)')
        self.assertLess(voids, ensuite, 'a new generation closes voids first, then pulls the bathroom')
        self.assertLess(ensuite, service.index('_reject_provider_authority_changes({}, candidate)', ensuite))
        print('PASS: the action reaches the server, and a new generation applies the same fix')


if __name__ == '__main__':
    unittest.main(verbosity=2)
