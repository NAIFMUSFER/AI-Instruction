"""Launch test round 3, the review in plain words (L3-7 and L3-13).

L3-7: the review of the villa «قياس-العدة-فيلا-3» (plan_45bf5b7da6f44deea4c413ccb3b4fb05,
its live model transcribed in fixtures/launch_r3/villa_v3_model.json, model hash
checked) gave no built-up area and called its stair missing, though the delivered
sheets print each storey's areas and draw the stair on both floors. The review
packet now carries the sheets' own numbers.

L3-13: a size note named the same master bedroom three times, once per storey.
"""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT, ROOT / 'tools'):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import acs_brief_check as B
import acs_plan_drafting as D
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_review_packet import build_review_packet

VILLA = ROOT / 'tests/remediation/fixtures/launch_r3/villa_v3_model.json'


def villa_packet():
    model = json.loads(VILLA.read_text(encoding='utf-8'))
    ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
    rev = ws.propose(model, brief='فيلا', requirements=[], expected_head=None, note='L3-7')
    return rev, json.loads(build_review_packet(ws, rev.id)['payload_json'])


class FlatsReviewNamesEachUseOnce(unittest.TestCase):
    """Live 2026-12-07 (three storeys, two flats a floor): the check details listed the six
    flats' entrances as «مدخل المبنى: 51.8». The packet keys a flat's own entrance apart
    (flat_entrance) and counts each storey's spaces by the same keys."""

    def test_a_flat_entrance_is_its_own_use_and_the_villa_entrance_is_not(self):
        import acs_agent_designer as AD
        source = (ROOT / 'tests/remediation/fixtures/designer/light_well_flats.building').read_text(encoding='utf-8')
        model = AD.normalise_building(json.loads(source))
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        rev = ws.propose(model, brief='عمارة', requirements=[], expected_head=None, note='V1')
        storeys = json.loads(build_review_packet(ws, rev.id)['payload_json'])['storeys']
        for storey in storeys[:3]:
            self.assertNotIn('entrance', storey['net_area_by_role_m2'])
            self.assertAlmostEqual(storey['net_area_by_role_m2']['flat_entrance'], 17.28, places=2)
            self.assertEqual(storey['space_count_by_role']['flat_entrance'], 2)
            self.assertEqual(storey['space_count_by_role']['lobby'], 1, "the building's entrance hall")
            self.assertEqual(set(storey['space_count_by_role']), set(storey['net_area_by_role_m2']))
        _, villa = villa_packet()
        self.assertNotIn('flat_entrance', villa['storeys'][0]['net_area_by_role_m2'], 'one dwelling: its entrance')


class VillaReviewStatesTheSheetsNumbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rev, cls.payload = villa_packet()

    def test_each_storey_has_the_areas_its_sheet_prints(self):
        storeys = self.payload.get('storeys')
        self.assertIsNotNone(storeys, 'the packet carries the storeys\' areas')
        by_level = {s['level_index']: s for s in storeys}
        self.assertEqual((by_level[0]['gross_area_outer_faces_m2'], by_level[0]['net_area_total_m2']), (206.16, 179.98))
        self.assertEqual((by_level[1]['gross_area_outer_faces_m2'], by_level[1]['net_area_total_m2']), (192.64, 167.58))
        self.assertEqual(by_level[2]['level_kind'], 'roof')
        self.assertIsNone(by_level[2]['gross_area_outer_faces_m2'], 'the roof is not built-up area')
        for projection in self.payload['projections']:
            sheet = D.level_drafting(self.rev.model, projection['level_index'], projection['primitives'],
                                     projection['source_map'])
            row = by_level[projection['level_index']]
            self.assertEqual(row['gross_area_outer_faces_m2'], sheet['gross_area_outer_faces_m2'])
            self.assertEqual(row['net_area_total_m2'], sheet['net_area_total_m2'])
        self.assertAlmostEqual(by_level[0]['net_area_by_role_m2']['entrance'], 13.475,
                               msg='the entrance by its clear size, not its centreline 15.105')
        self.assertAlmostEqual(sum(by_level[0]['net_area_by_role_m2'].values()), 179.98, places=2)

    def test_the_stair_drawn_on_both_floors_is_a_link(self):
        self.assertEqual(self.payload.get('stair_links'), [{
            'from_level_index': 0, 'to_level_index': 1, 'room_id': 'level_0_stairs_1', 'core_id': 'core_stair',
            'risers': 19, 'riser_m': 0.168421, 'tread_m': 0.285, 'flight_width_m': 1.45,
            'from_drafting_standards': True, 'fitted': False}])

    def test_the_engineering_review_itself_is_unchanged(self):
        # The model holds no stair object: the engineering coverage still says so,
        # and no gross area is invented in the scorecard.
        self.assertEqual(self.payload['review']['coverage']['vertical_circulation'],
                         {'geometry': 'MISSING', 'physical_traversal': 'NOT_VERIFIED'})
        metrics = self.payload['scorecard']['metrics']
        self.assertIsNone(metrics['gross_floor_area_m2'])
        self.assertIsNone(metrics['net_floor_area_m2'])


class RepeatedRoomsAreNamedOnce(unittest.TestCase):
    MODEL = {'wall_t': 0.2, 'floor_height': 3.2, 'site': {'w': 30, 'd': 30},
             'levels': [{'index': i, 'template': 'typical'} for i in range(3)],
             'floors': {'typical': {'rooms': [
                 {'id': 'master', 'name': 'غرفة نوم رئيسية', 'role': 'bedroom', 'rect': [0, 0, 3.6, 4.0],
                  'doors': [{'edge': 'S', 'offset': 1, 'width': 0.9}]},
                 {'id': 'living', 'name': 'الصالة', 'role': 'living', 'rect': [3.6, 0, 5, 4]}]}}}

    def test_three_identical_master_bedrooms_are_one_entry_with_their_count(self):
        brief = 'غرفة نوم رئيسية 5 × 6 م'
        blocking, _ = B.check(self.MODEL, B.extract(brief), brief)
        self.assertEqual(len(blocking), 1)
        message = blocking[0]['message']
        self.assertEqual(message.count('«غرفة نوم رئيسية»'), 1, message)
        self.assertIn('3 غرف «غرفة نوم رئيسية» 3.4 × 3.8 م صافيًا (3.6 × 4 م على المحاور)', message)

    def test_a_single_room_reads_as_before(self):
        model = json.loads(json.dumps(self.MODEL))
        model['levels'] = model['levels'][:1]
        brief = 'غرفة نوم رئيسية 5 × 6 م'
        blocking, _ = B.check(model, B.extract(brief), brief)
        self.assertIn('وفي التصميم «غرفة نوم رئيسية» 3.4 × 3.8 م صافيًا (3.6 × 4 م على المحاور).', blocking[0]['message'])

    def test_count_words(self):
        self.assertEqual([B._rooms_count(n) for n in (2, 3, 10, 11)], ['غرفتان', '3 غرف', '10 غرف', '11 غرفة'])


if __name__ == '__main__':
    unittest.main()
