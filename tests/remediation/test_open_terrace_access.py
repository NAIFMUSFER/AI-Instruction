"""Open terraces and yard-only service rooms in the live owner plan (V1).

The owner's detailed brief, generated live (revision plan_43069357), was held
back by three findings that are not faults:
- the terrace lists only its two 1.2 m parapets (N, E); its door to the living
  room sits on the living room's full wall (S), yet it was measured against
  the parapet height;
- the office window looks onto that roofless terrace, yet the terrace counted
  as an enclosed room;
- the 3.2 m2 pump and filter room opens only to the east yard, as the brief
  asks, yet every room of the flat had to be reached from inside.
The strict cases stay strict: a door in a parapet, a window onto a real room,
a flat's bedroom or large room that opens only to a yard.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanWorkspace
import acs_residential_access as A
import acs_validate as V

LIVE = json.loads((ROOT / 'tests' / 'remediation' / 'fixtures' / 'floor_program' / 'owner_v1_live.json')
                  .read_text(encoding='utf-8'))


def review(model, accepted=()):
    brief, requirements = LIVE['brief'], LIVE['requirements']
    for code, ref in accepted:      # the owner's acceptance in the review (#7)
        brief, requirements, _ = A.accept(brief, requirements, model, code, ref)
    ws = PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=brief, requirements=requirements, expected_head=None, note='t')
    return ws.review(rev.id)


# Review 2026-12-01 (#7): two bedrooms of the live plan have no window: one is an
# inner room, the other has none on its outside wall. They block until the owner
# accepts each («أقبل غرفة بلا نافذة»).
WINDOWLESS = [['level_0', 'level_0_bedroom_2'], ['level_2', 'level_2_bedroom_2']]
# B13 (2026-12-10): its dining room, 8.99 m² clear, is below the Saudi minimum for a
# dining room (11.2 m², «اشتراطات المباني السكنية، البند 4-1-5»): it waits for the owner too.
SMALL = [['level_0', 'level_0_dining_1']]


def room(model, template, rid):
    return next(r for r in model['floors'][template]['rooms'] if r['id'] == rid)


def codes_for(model, rid):
    findings, _ = V.validate_building(model)
    return [f for f in findings if rid in str(f)] + [i for i in A.issues(model) if i['room_ref'][1] == rid]


class LiveOwnerPlan(unittest.TestCase):
    def test_the_live_plan_blocks_guest_dining_windows_width_and_stairs(self):
        # FE-1 (2026-12-08): on the first and second floors the stair room's east door
        # (0.9-1.9 m from its north wall) reaches 0.53 m past the top riser of the flight
        # ACS draws going down from 1.37 m. That blocks; the terrace and the pump room,
        # the subject here, do not.
        model = copy.deepcopy(LIVE['model'])
        held = review(model)
        stair = [('STAIR_DOOR_ON_FLIGHT', [t, t + '_stairs']) for t in ('level_1', 'level_2')]
        held_routes = stair + [('MAJLIS_DINING_ACCESS', ['level_0', 'level_0_majlis_1'])]
        self.assertEqual([(i['code'], i['room_ref']) for i in held['issues']],
                         [('ROOM_TOO_NARROW', ref) for ref in SMALL]
                         + [('ROOM_NO_EXTERIOR_WINDOW', ref) for ref in WINDOWLESS] + held_routes)
        result = review(model, [('ROOM_NO_EXTERIOR_WINDOW', ref) for ref in WINDOWLESS]
                        + [('ROOM_TOO_NARROW', ref) for ref in SMALL])
        self.assertEqual([(i['code'], i['room_ref']) for i in result['issues']], held_routes)
        self.assertFalse(result['can_approve'])
        self.assertEqual(result['scopes']['topology'], 'PASS')
        self.assertEqual(result['scopes']['brief_program'], 'PASS')


class StillStrict(unittest.TestCase):
    def setUp(self):
        self.model = copy.deepcopy(LIVE['model'])

    def test_a_door_in_the_terrace_parapet_is_still_too_tall(self):
        terrace = room(self.model, 'level_2', 'level_2_terrace_1')
        terrace['doors'].append({'id': 'parapet_door', 'edge': 'N', 'width': 1, 'height': 2.2, 'offset': 1,
                                 'material': 'glass'})
        self.assertTrue(any('الفتحة تتجاوز ارتفاع الجدار' in str(f) for f in codes_for(self.model, 'level_2_terrace_1')))

    def test_a_window_onto_an_enclosed_room_is_still_internal(self):
        terrace = room(self.model, 'level_2', 'level_2_terrace_1')
        terrace.update(role='bedroom', walls=['N', 'S', 'E', 'W'], wall_h=None)
        self.assertTrue(any('جدار داخلي' in str(f) for f in codes_for(self.model, 'level_2_office_1')))

    def test_a_bedroom_that_opens_only_to_the_yard_is_still_disconnected(self):
        """In a flat it is refused. In one house it is reached by its own door, and told (26 December 2026)."""
        room(self.model, 'level_0', 'level_0_other_1')['role'] = 'bedroom'
        with A.dwelling_context(LIVE['brief'], None):         # «عمارة سكنية»
            self.assertTrue(any(i['code'] == 'RESIDENTIAL_ACCESS_DISCONNECTED' for i in codes_for(self.model, 'level_0_other_1')
                                if isinstance(i, dict)))
        self.assertFalse([i for i in A.issues(self.model, dwelling=A.SINGLE_DWELLING) if i['room_ref'][1] == 'level_0_other_1'])
        with A.dwelling_context('فيلا', None):
            self.assertIn('إلا من خارج البيت', A.outside_only(self.model)[0]['message'])

    def test_a_large_yard_room_is_still_disconnected(self):
        rooms = self.model['floors']['level_0']['rooms']
        pump = room(self.model, 'level_0', 'level_0_other_1')
        self.assertTrue(A.yard_service(pump, rooms))
        large = dict(pump, rect=[pump['rect'][0], pump['rect'][1], 1.6, 4.4])   # 7 m2: needs a path from the flat
        self.assertFalse(A.yard_service(large, rooms))

    def test_a_yard_service_room_needs_a_door_to_the_outside(self):
        pump = room(self.model, 'level_0', 'level_0_other_1')
        pump['doors'] = []
        self.assertTrue(any(i['room_ref'][1] == 'level_0_other_1' for i in A.issues(self.model)))


if __name__ == '__main__':
    unittest.main()
