"""A building of another use is not a dwelling (launch test 2026-12-02).

The dental clinic the launch tester designed (V1 of «إطلاق-عيادة») had every room
in one unit ("opd"), so the review read it as a house and blocked its approval
with «المسكن بلا حمام»: its men's, women's and accessible toilets are not house
bathrooms. A clinic, warehouse or office is reviewed without the villa program
and without the apartment rules; a villa whose brief names an office or a store
room is still a villa.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import acs_apartment_quality as AQ
import acs_residential_access as R
from test_villa_program import review

BRIEF = ('عيادة أسنان دور أرضي واحد على مساحة 18 × 22 م: استقبال وانتظار منفصل للرجال والنساء، أربع غرف '
         'كشف كل غرفة 3.5 × 4 م، غرفة أشعة، غرفة تعقيم، مختبر صغير، مكتب مدير، دورات مياه للمراجعين منها '
         'دورة مياه لذوي الإعاقة، مخزن، مدخل رئيسي بمنحدر لذوي الإعاقة، ومخرج طوارئ.')
# The clinic's ground floor as the designer drew it: (id, name, rect, role, doors, windows).
# A door: (id, edge, width, offset[, kind]); a window: (edge, width, offset, sill, height).
ROOMS = [
    ('waiting_men', 'انتظار الرجال', [2.0, 3.0, 3.35, 4.0], 'waiting',
     [('d_lobby', 'E', 1.0, 1.025), ('d_wc', 'S', 0.9, 0.925)], [('N', 1.6, 1.675, 0.9, 1.4), ('W', 1.4, 2.0, 0.9, 1.4)]),
    ('entrance_1', 'بهو المدخل', [5.35, 3.0, 7.25, 2.05], 'entrance',
     [('d_main', 'N', 1.8, 3.625, 'sliding'), ('d_men', 'W', 1.0, 1.025), ('d_women', 'E', 1.0, 1.025),
      ('o_reception', 'S', 1.8, 1.3, 'opening'), ('o_corridor', 'S', 1.8, 3.625, 'opening')],
     [('N', 1.4, 1.2, 0.8, 1.6), ('N', 1.4, 6.05, 0.8, 1.6)]),
    ('waiting_women', 'انتظار النساء', [12.6, 3.0, 3.4, 4.0], 'waiting',
     [('d_lobby', 'W', 1.0, 1.025), ('d_wc', 'S', 0.9, 1.7)], [('N', 1.6, 1.7, 1.2, 1.0), ('E', 1.4, 2.0, 1.2, 1.0)]),
    ('reception_1', 'الاستقبال', [5.35, 5.05, 2.6, 4.5], 'reception',
     [('o_counter', 'N', 1.8, 1.3, 'opening'), ('d_corridor', 'E', 0.9, 3.55), ('d_store', 'W', 0.9, 3.25)], []),
    ('corridor_main', 'الممر الرئيسي', [7.95, 5.05, 2.05, 8.7], 'corridor',
     [('o_lobby', 'N', 1.8, 1.025, 'opening'), ('d_reception', 'W', 0.9, 3.55), ('d_xray', 'E', 1.0, 2.25),
      ('o_clinics', 'S', 1.8, 1.025, 'opening')], []),
    ('xray_1', 'غرفة الأشعة', [10.0, 5.05, 2.6, 4.5], 'xray_room', [('d_corridor', 'W', 1.0, 2.25)], []),
    ('wc_men', 'دورة مياه الرجال', [2.0, 7.0, 1.85, 2.55], 'public_toilet',
     [('d_waiting', 'N', 0.9, 0.925)], [('W', 0.6, 1.6, 1.8, 0.6)]),
    ('store_1', 'المخزن', [3.85, 7.0, 1.5, 2.55], 'store', [('d_reception', 'E', 0.9, 1.3)], []),
    ('wc_women', 'دورة مياه النساء', [12.6, 7.0, 3.4, 2.55], 'public_toilet',
     [('d_waiting', 'N', 0.9, 1.7)], [('E', 0.6, 1.3, 1.8, 0.6)]),
    ('exam_1', 'غرفة كشف 1', [2.0, 9.55, 3.7, 4.2], 'exam_room',
     [('d_corridor', 'S', 1.0, 2.75)], [('W', 1.6, 2.1, 0.9, 1.4)]),
    ('soiled_1', 'غرفة اللوازم المتسخة', [5.7, 9.55, 2.25, 4.2], 'soiled_utility', [('d_corridor', 'S', 0.9, 1.125)], []),
    ('lab_1', 'المختبر', [10.0, 9.55, 2.3, 4.2], 'lab', [('d_corridor', 'S', 0.9, 1.15)], []),
    ('exam_4', 'غرفة كشف 4', [12.3, 9.55, 3.7, 4.2], 'exam_room',
     [('d_corridor', 'S', 1.0, 1.3)], [('E', 1.6, 2.1, 0.9, 1.4)]),
    ('waste_1', 'غرفة النفايات الطبية', [2.0, 13.75, 1.8, 2.05], 'waste_hold',
     [('d_corridor', 'E', 1.0, 1.025), ('d_outside', 'W', 1.0, 1.025)], []),
    ('corridor_clinics', 'ممر العيادات', [3.8, 13.75, 12.2, 2.05], 'corridor',
     [('d_waste', 'W', 1.0, 1.025), ('d_exam1', 'N', 1.0, 0.95), ('d_soiled', 'N', 0.9, 3.025),
      ('o_main', 'N', 1.8, 5.175, 'opening'), ('d_lab', 'N', 0.9, 7.35), ('d_exam4', 'N', 1.0, 9.8),
      ('d_exam2', 'S', 1.0, 0.95), ('d_exam3', 'S', 1.0, 3.75), ('d_wc', 'S', 1.0, 6.575),
      ('d_steril', 'S', 0.9, 8.65), ('d_office', 'S', 0.9, 10.975), ('d_exit', 'E', 1.2, 1.025)], []),
    ('exam_2', 'غرفة كشف 2', [2.0, 15.8, 3.7, 4.2], 'exam_room',
     [('d_corridor', 'N', 1.0, 2.75)], [('S', 1.6, 1.85, 0.9, 1.4), ('W', 1.2, 2.1, 0.9, 1.4)]),
    ('exam_3', 'غرفة كشف 3', [5.7, 15.8, 3.7, 4.2], 'exam_room',
     [('d_corridor', 'N', 1.0, 1.85)], [('S', 1.6, 1.85, 0.9, 1.4)]),
    ('wc_accessible', 'دورة مياه لذوي الإعاقة', [9.4, 15.8, 1.95, 4.2], 'accessible_toilet',
     [('d_corridor', 'N', 1.0, 0.975, 'sliding')], [('S', 0.6, 0.975, 1.8, 0.6)]),
    ('sterilization_1', 'غرفة التعقيم', [11.35, 15.8, 2.2, 4.2], 'clean_utility',
     [('d_corridor', 'N', 0.9, 1.1)], [('S', 1.0, 1.1, 1.1, 1.0)]),
    ('office_1', 'مكتب المدير', [13.55, 15.8, 2.45, 4.2], 'office',
     [('d_corridor', 'N', 0.9, 1.225)], [('S', 1.2, 1.225, 0.9, 1.4), ('E', 1.4, 2.1, 0.9, 1.4)]),
]


def clinic(meta_type='clinic'):
    rooms = []
    for rid, name, rect, role, doors, windows in ROOMS:
        rooms.append({'id': 'level_0_' + rid, 'name': name, 'rect': list(rect), 'role': role, 'unit_id': 'opd',
                      'doors': [dict({'id': d[0], 'edge': d[1], 'width': d[2], 'offset': d[3], 'height': 2.1},
                                     **({'kind': d[4]} if len(d) > 4 else {})) for d in doors],
                      'windows': [{'id': 'w%d' % i, 'edge': w[0], 'width': w[1], 'offset': w[2], 'sill': w[3],
                                   'height': w[4]} for i, w in enumerate(windows)]})
    meta = {'name': 'عيادة أسنان - دور أرضي', 'north': '-z', 'units': 'm'}
    if meta_type:
        meta['type'] = meta['typology'] = meta_type
    return {'meta': meta, 'site': {'w': 18.0, 'd': 22.0, 'streets': ['N']},
            'levels': [{'id': 'L0', 'name': 'الدور الأرضي', 'index': 0, 'template': 'level_0', 'elevation': 0.0}],
            'floors': {'level_0': {'rooms': rooms}}, 'wall_h': 3.4, 'wall_t': 0.2, 'slab_t': 0.2, 'floor_height': 3.6}


ROWS = [{'id': 'brief-level-count', 'label': 'عدد الأدوار', 'metric': 'level_count', 'expected': 1,
         'source': 'requested', 'source_id': 'brief:text', 'evidence': 'دور أرضي واحد', 'confirmed': True,
         'source_span': {'start': 12, 'end': 25}}]


class NonDwelling(unittest.TestCase):
    def test_the_launch_clinic_is_not_a_house(self):
        for meta_type in ('clinic', None):
            with self.subTest(meta_type=meta_type):
                building = clinic(meta_type)
                self.assertEqual(R.dwelling_kind(building, BRIEF, ROWS), R.NON_DWELLING)
                result = review(building, BRIEF, ROWS)
                self.assertNotIn('dwelling_program', result['scopes'])
                found = [i['code'] for i in result['issues'] + result['advisories']]
                self.assertFalse([c for c in found if c.startswith('VILLA_')], found)
                self.assertFalse(AQ.applies(building, BRIEF, ROWS), 'no apartment rules either')

    def test_other_uses_by_type_or_brief(self):
        one = {'levels': [{'index': 0, 'template': 'g'}],
               'floors': {'g': {'rooms': [{'id': 'a', 'unit_id': 'u', 'role': 'store'}]}}}
        for kind in ('warehouse', 'office', 'polyclinic', 'hotel', 'مستودع'):
            self.assertEqual(R.dwelling_kind(dict(one, meta={'type': kind}), '', []), R.NON_DWELLING, kind)
        for brief in ('مستودع تخزين جاف 60 × 40 م وأربعة أبواب تحميل', 'مبنى إداري من ثلاثة أدوار',
                      'مستشفى عام 120 سريرًا'):
            self.assertEqual(R.dwelling_kind(dict(one, meta={}), brief, []), R.NON_DWELLING, brief)

    def test_dwellings_stay_dwellings(self):
        one = {'meta': {}, 'levels': [{'index': 0, 'template': 'g'}],
               'floors': {'g': {'rooms': [{'id': 'a', 'unit_id': 'u', 'role': 'bedroom'}]}}}
        # A villa's office or store room never makes it another use; a declared dwelling type wins.
        self.assertEqual(R.dwelling_kind(one, 'فيلا دورين فيها مكتب ومستودع ومجلس', []), R.SINGLE_DWELLING)
        self.assertEqual(R.dwelling_kind(dict(one, meta={'type': 'villa'}), 'عيادة منزلية', []), R.SINGLE_DWELLING)
        self.assertEqual(R.dwelling_kind(dict(one, meta={'type': 'residential'}), 'عيادة', []), R.SINGLE_DWELLING)
        self.assertEqual(R.dwelling_kind(one, 'عمارة سكنية فيها مكاتب في الدور الأرضي', []), R.APARTMENTS)
        self.assertEqual(R.dwelling_kind(one, '', []), R.SINGLE_DWELLING)


if __name__ == '__main__':
    unittest.main(verbosity=2)
