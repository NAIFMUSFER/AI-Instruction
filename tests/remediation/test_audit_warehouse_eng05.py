"""Audit ENG-05 (re-verification 2026-12-09): warehouse aisles by the truck named,
ESFR clearance when named, and exit travel walked to the placed exit doors.

Synthetic models only; no network and no paid call.
    ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_audit_warehouse_eng05.py
"""
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_life_safety as LS
import warehouse_planning as WP


def building(rooms, wall_h=11.0, site=(400, 400)):
    return {'meta': {'type': 'warehouse'}, 'site': {'w': site[0], 'd': site[1]},
            'floor_height': wall_h + 1, 'wall_h': wall_h, 'wall_t': 0.3,
            'levels': [{'id': 'L0', 'index': 0, 'template': 'ground'}],
            'floors': {'ground': {'rooms': rooms}}}


def hall(rect, doors=None, **extra):
    return dict({'id': 'hall', 'name': 'الصالة', 'role': 'storage', 'rect': list(rect), 'walls': 'none',
                 'doors': doors or []}, **extra)


def exit_door(edge, offset, n=1):
    return {'id': 'exit_%d' % n, 'edge': edge, 'offset': offset, 'width': 1.0, 'height': 2.1, 'kind': 'exit',
            'to': 'outside'}


def codes(notes):
    return [n['code'] for n in notes]


def note(notes, code):
    return next(n for n in notes if n['code'] == code)


class RackTruck(unittest.TestCase):
    def test_the_truck_the_brief_names(self):
        self.assertEqual(WP.rack_truck('مستودع بممرات VNA ورفوف عالية')['aisle'], WP.VNA_AISLE_MIN)
        self.assertEqual(WP.rack_truck('رافعات ريتش للرفوف')['aisle'], WP.PALLET_AISLE_MIN)
        self.assertEqual(WP.rack_truck('رافعة شوكية موازنة')['aisle'], WP.COUNTERBALANCE_AISLE_MIN)
        generic = WP.rack_truck('مستودع فيه رافعات شوكية')
        self.assertEqual((generic['kind'], generic['aisle']), ('forklift', WP.COUNTERBALANCE_AISLE_MIN))
        self.assertIn('لم يُذكر', generic['name'])          # the assumption is said, not hidden
        none = WP.rack_truck('مستودع تبريد')
        self.assertEqual((none['aisle'], none['stated']), (WP.PALLET_AISLE_MIN, False))
        self.assertEqual(WP.rack_truck(None)['stated'], False)

    def test_the_narrowest_named_truck_serves_the_rack_aisles(self):
        self.assertEqual(WP.rack_truck('رافعات شوكية للساحة ورافعات ريتش بين الرفوف')['kind'], 'reach')
        self.assertEqual(WP.rack_truck('رافعة ريتش ورافعات VNA')['kind'], 'vna')

    def _aisle(self, aisle, brief):
        b = building([hall([0, 0, 60, 40], racks=[{'kind': 'pallet', 'x': 1, 'z': 1, 'w': 20, 'd': 20, 'dir': 'x',
                                                    'aisle': aisle, 'h': 6}])])
        return [n for n in WP.check(b, [], brief) if n['code'] == 'WAREHOUSE_RACK_AISLE_NARROW']

    def test_aisles_are_measured_against_that_truck(self):
        self.assertEqual(self._aisle(2.0, 'مستودع بممرات VNA'), [])
        self.assertEqual(len(self._aisle(1.4, 'مستودع بممرات VNA')), 1)
        self.assertEqual(self._aisle(3.0, 'مستودع'), [])                          # reach bound, unchanged
        flagged = self._aisle(3.0, 'مستودع فيه رافعات شوكية')
        self.assertEqual(len(flagged), 1)
        self.assertIn('3.4', flagged[0]['message'])
        self.assertIn('لم يُذكر', flagged[0]['message'])
        unnamed = self._aisle(2.0, 'مستودع')
        self.assertIn('اذكر نوع الرافعة', unnamed[0]['message'])


class Sprinklers(unittest.TestCase):
    def _clear(self, rack_h, brief):
        b = building([hall([0, 0, 60, 40], racks=[{'kind': 'pallet', 'x': 1, 'z': 1, 'w': 20, 'd': 20, 'dir': 'x',
                                                    'aisle': 3.0, 'h': rack_h}])], wall_h=10.0)
        return [n for n in WP.check(b, [], brief) if n['code'] == 'WAREHOUSE_RACK_SPRINKLER_CLEARANCE']

    def test_esfr_named_needs_0_91(self):
        self.assertTrue(WP.esfr('رشاشات ESFR في السقف'))
        self.assertTrue(WP.esfr('رشاشات الاستجابة السريعة المبكرة'))
        self.assertFalse(WP.esfr('رشاشات عادية'))
        # 9.3 m racks under 10 m: 0.7 m clear passes the standard 0.46 m, not ESFR's 0.91 m.
        self.assertEqual(self._clear(9.3, 'مستودع برشاشات عادية'), [])
        flagged = self._clear(9.3, 'مستودع برشاشات ESFR')
        self.assertEqual(len(flagged), 1)
        self.assertIn('0.91', flagged[0]['message'])
        self.assertIn('المذكورة في الوصف', flagged[0]['message'])

    def test_without_esfr_the_standard_clearance_holds(self):
        self.assertEqual(len(self._clear(9.7, 'مستودع')), 1)
        self.assertEqual(self._clear(9.5, 'مستودع'), [])


class ExitTravel(unittest.TestCase):
    def test_one_far_corner_exit_is_measured_along_the_walk(self):
        # 60 x 100 m: no point is more than 30 m from an outside wall, so the old
        # straight-line bound passed; the one exit at a corner makes a 100+ m walk.
        b = building([hall([0, 0, 60, 100], doors=[exit_door('N', 1.0)])])
        rooms = b['floors']['ground']['rooms']
        self.assertLessEqual(WP.farthest_from_exterior(rooms), 30.5)
        travel, exits = WP.exit_travel(rooms)
        self.assertEqual(len(exits), 1)
        self.assertGreater(travel, 110)
        self.assertLess(travel, 120)                         # the diagonal is 116.6 m
        # Readiness FB-10: the walk is a review finding (blocking_findings) on every
        # path now, not a note of check(); it ends with where its rule comes from.
        self.assertNotIn('WAREHOUSE_EGRESS_DISTANCE', codes(WP.check(b, [], 'مستودع')))
        found = note(WP.blocking_findings(b), 'WAREHOUSE_EGRESS_DISTANCE')
        # One storey with 11 m walls: past 76 m but within 122 m is told, not held.
        self.assertEqual(found['severity'], 'advisory')
        self.assertIn('122', found['message'])
        self.assertIn('مخرج واحد', found['message'])
        self.assertIn(LS.note_ar('WAREHOUSE_EGRESS_DISTANCE'), found['message'])
        self.assertIn('1017.2', LS.RULES['WAREHOUSE_EGRESS_DISTANCE']['source'])

    def test_two_exits_at_opposite_ends_pass(self):
        b = building([hall([0, 0, 60, 100], doors=[exit_door('N', 30.0, 1), exit_door('S', 30.0, 2)])])
        travel, _ = WP.exit_travel(b['floors']['ground']['rooms'])
        self.assertLess(travel, 60)
        self.assertNotIn('WAREHOUSE_EGRESS_DISTANCE', codes(WP.check(b, [], 'مستودع')))
        self.assertNotIn('WAREHOUSE_EGRESS_DISTANCE', codes(WP.blocking_findings(b)))

    def test_a_walled_room_is_left_by_its_door(self):
        office = {'id': 'office', 'name': 'مكتب', 'role': 'office', 'rect': [0, 0, 10, 10], 'walls': 'full',
                  'doors': [{'id': 'd1', 'edge': 'E', 'offset': 9.0, 'width': 0.9}]}
        open_hall = hall([10, 0, 30, 10], doors=[exit_door('E', 5.0)])
        travel, _ = WP.exit_travel([office, open_hall])
        # From the office's far corner (0, 0) to its door (10, 9), then to the exit (40, 5).
        self.assertGreater(travel, 13.4 + 30.2 - 1.5)
        self.assertLess(travel, 13.4 + 30.3 + 3)
        # Without its door the office is closed: only the hall is measured.
        office['doors'] = []
        travel, _ = WP.exit_travel([office, open_hall])
        self.assertLess(travel, 31)

    def test_open_zones_are_crossed_freely(self):
        a = {'id': 'a', 'name': 'استلام', 'role': 'receiving', 'rect': [0, 0, 40, 20], 'walls': 'none'}
        c = hall([0, 20, 40, 60], doors=[exit_door('S', 20.0)])
        travel, _ = WP.exit_travel([a, c])
        self.assertGreater(travel, 79)                       # (0, 0) to (20, 80): 82.5 m
        self.assertLess(travel, 86)

    def test_a_vehicle_door_is_not_an_exit(self):
        b = building([hall([0, 0, 60, 100], doors=[{'id': 'r', 'edge': 'N', 'offset': 30, 'width': 3.0,
                                                    'kind': 'roller'}])])
        self.assertIsNone(WP.exit_travel(b['floors']['ground']['rooms']))

    def test_no_exit_keeps_the_straight_line_lower_bound(self):
        big = building([hall([0, 0, 200, 200])])
        self.assertIsNone(WP.exit_travel(big['floors']['ground']['rooms']))
        self.assertIn('WAREHOUSE_EGRESS_DISTANCE', codes(WP.blocking_findings(big)))

    def test_a_large_floor_is_measured_quickly(self):
        rooms = [hall([0, 0, 240, 160], doors=[exit_door('N', 10.0, 1), exit_door('S', 230.0, 2)])]
        start = time.perf_counter()
        travel, _ = WP.exit_travel(rooms)
        self.assertLess(time.perf_counter() - start, 3.0)
        self.assertGreater(travel, 100)


if __name__ == '__main__':
    unittest.main(verbosity=2)
