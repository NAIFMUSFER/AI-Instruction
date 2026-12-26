"""A room is what its role says, never what English letters inside its id suggest.

Audit of 25 December 2026: the review read words inside the hidden ids. A factory's «production» hall was a
duct shaft (pro-DUCT-ion), so a hall of the same id upstairs was a shaft out of place, and the free repair
moved and enlarged it; «غرفة سلمان» in an uploaded file became a stair («سلم»); one open car shade passed
under one id and was blocked «بلا باب» under another; a bedroom called garden_bedroom needed no door.

Run: PYTHONPATH=.:tests/remediation python3 tests/remediation/test_room_is_its_role.py
"""
import copy
import re
import unittest
from pathlib import Path

import acs_core_align as CA
import acs_plan_sources as PS
import acs_self_heal as SH
import acs_validate as V
from review_plans import building, codes, door, house, messages, review, room, rooms, window

ROOT = Path(__file__).resolve().parents[2]
NOT_CORES = [('production', None), ('products', None), ('product_store', None), ('forklift_charge', None),
             ('hall_a', 'production'), ('charge', 'forklift_charging'), ('lift_lobby', 'lobby'), ('x', 'lift_lobby'),
             ('stair_hall', 'corridor'), ('conduct', None), ('bed_salman', 'bedroom')]
CORES = [('bed_lift', None, 'lift'), ('stairs_1', None, 'stairs'), ('roof_t_stair', None, 'stairs'),
         ('STAIR_1', None, 'stairs'), ('stairwell', None, 'stairs'), ('staircase', None, 'stairs'),
         ('liftcar', None, 'lift'), ('stairs1', None, 'stairs'), ('light_shaft', None, 'shaft'), ('duct_2', None, 'shaft'),
         ('x', 'service_elevator', 'lift'), ('x', 'fire_stair', 'stairs'), ('x', 'lift_shaft', 'lift')]


def with_room(*args, **more):
    """house() with one more room east of its kitchen, on the ground."""
    model = house()
    model['floors']['ground']['rooms'].append(room(*args, **more))
    return model


def factory(hall='production', role='production'):
    """Two production halls of one id, the upper one smaller and elsewhere, about one stair."""
    stair = [0, 12, 6, 5]
    return building([
        (0, 'g', [room(hall, role, [0, 0, 30, 12], door('N', 5, 1.2), door('S', 3), name='صالة الإنتاج'),
                  room('stair_g', 'stairs', stair, door('N', 3), name='الدرج', core_id='s1')]),
        (1, 'u', [room('gallery', 'corridor', [0, 9, 30, 3], door('S', 3), door('N', 15), name='الممر'),
                  room(hall, role, [10, 0, 12, 9], door('S', 5), name='صالة التجميع', windows=[window('N', 5)]),
                  room('stair_u', 'stairs', stair, door('N', 3), name='الدرج', core_id='s1')])], kind='factory')


class Cores(unittest.TestCase):
    def test_words_are_read_whole(self):
        for rid, role in NOT_CORES:
            with self.subTest(id=rid, role=role):
                self.assertIsNone(CA.core_kind({'id': rid, 'role': role} if role else {'id': rid}))
        for rid, role, kind in CORES:
            with self.subTest(id=rid, role=role):
                self.assertEqual(CA.core_kind({'id': rid, 'role': role} if role else {'id': rid}), kind)

    def test_arabic_names_are_read_whole(self):
        for name in ('غرفة سلمان', 'غرفة سلمى', 'مصلى المسلمين', 'بهو الدرج', 'ممر الدرج', 'بهو المصاعد', 'مخزن تحت الدرج',
                     'بسطة الدرج', 'ردهة المصعد', 'مدخل الدرج', 'صالة الدرج', 'حمام تحت الدرج', 'فراغ تحت الدرج', 'تحت الدرج',
                     'مكتب بجوار المصعد', 'غرفة نوم مطلة على المنور', '2- بهو الدرج', 'خزانة الدرج', 'لوبي المصعد',
                     'مكائن المصعد', 'Lift lobby', 'Stair store'):
            with self.subTest(name=name):
                self.assertIsNone(CA.named_core(name))
        for name, kind in (('الدرج', 'stairs'), ('بيت الدرج', 'stairs'), ('سلم', 'stairs'), ('درج الخدمة', 'stairs'),
                           ('المصعد', 'lift'), ('مصعد 2', 'lift'), ('بئر المصعد', 'lift'), ('نواة الدرج', 'stairs'),
                           ('منطقة الدرج', 'stairs'), ('فراغ الدرج', 'stairs'), ('حجرة الدرج', 'stairs'), ('غرفة الدرج', 'stairs'),
                           ('درج السطح', 'stairs'), ('درج المدخل', 'stairs'), ('كابينة المصعد', 'lift'), ('Stair 2', 'stairs')):
            with self.subTest(name=name):
                self.assertEqual(CA.named_core(name), kind)

    def test_a_production_hall_is_neither_blocked_nor_moved(self):
        for hall, role in (('production', 'production'), ('product_store', 'storage'), ('forklift_charge', 'forklift_charging')):
            with self.subTest(hall=hall):
                model = factory(hall, role)
                self.assertEqual(codes(review(model)), codes(review(factory('hall', role))))
                fixed, _, _, _ = SH.heal(copy.deepcopy(model), [], 'مصنع')
                self.assertEqual(rooms(fixed, 'u')[hall]['rect'], [10, 0, 12, 9])

    def test_a_hall_may_have_a_cut_corner(self):
        model = factory()
        rooms(model, 'g')['production']['chamfers'] = [{'corner': 'NE', 'size': 1.0}]
        self.assertFalse([m for m in messages(review(model)) if 'حيّز نواة' in m])

    def test_a_bedroom_named_salman_read_from_a_file_is_no_stair(self):
        for name, stairs in (('غرفة سلمان', 0), ('غرفة سلمى', 0), ('بسطة الدرج', 0), ('بيت الدرج', 1), ('الدرج', 1), ('نواة الدرج', 1)):
            with self.subTest(name=name):
                self.assertEqual(len(PS._stairs([{'id': 'r1', 'name': name, 'rect': [0, 0, 4, 4]}])), stairs)


class Doors(unittest.TestCase):
    """Who needs a door is read from the role and the walls: one verdict under any id."""
    ids = ('level_0_carport_1', 'level_0_parking_1', 'level_0_yard_1', 'level_0_outside_1', 'space_x')

    def doorless(self, model):
        return [m for m in messages(review(model)) if 'بلا باب' in m]

    def test_an_open_space_needs_none(self):
        for role in ('carport', 'garage', 'parking', 'yard', 'patio', 'waiting', 'porch'):
            for rid in self.ids:
                with self.subTest(role=role, id=rid):
                    self.assertEqual(self.doorless(with_room(rid, role, [12, 0, 5, 5], walls='none')), [])

    def test_a_yard_or_a_pipe_shaft_needs_none_whatever_its_id(self):
        for role in ('yard', 'garden', 'patio', 'courtyard', 'light_well', 'shaft', 'duct', 'pipe_shaft', 'riser'):
            for rid in self.ids:
                with self.subTest(role=role, id=rid):
                    self.assertEqual(self.doorless(with_room(rid, role, [12, 0, 2, 5])), [])

    def test_a_closed_room_needs_one_whatever_its_id(self):
        for role in ('bedroom', 'storage', 'garage', 'porch', 'waiting'):
            for rid in self.ids + ('garden_bedroom', 'tank_side_store', 'perimeter_store', 'roof_bedroom'):
                with self.subTest(role=role, id=rid):
                    self.assertTrue(self.doorless(with_room(rid, role, [12, 0, 5, 5])), 'no way in, and nothing said')

    def test_a_tank_is_no_room(self):
        self.assertEqual(self.doorless(with_room('space_x', 'water_tank', [12, 0, 3, 3])), [])

    def test_a_plan_without_roles_is_read_by_its_ids_as_before(self):
        for rid, needs in (('level_0_yard_1', False), ('level_0_parking_1', False), ('level_0_store_1', True)):
            model = with_room(rid, 'x', [12, 0, 5, 5])
            del model['floors']['ground']['rooms'][-1]['role']
            with self.subTest(id=rid):
                self.assertEqual(bool([i for i in V.validate_building(model)[0] if 'بلا باب' in i]), needs)

    def test_a_window_onto_a_yard_is_no_window_onto_a_room(self):
        for role in ('yard', 'garden', 'patio', 'terrace', 'courtyard'):
            with self.subTest(role=role):
                self.assertFalse([m for m in messages(review(with_room('space_x', role, [12, 0, 5, 4]))) if 'جدار داخلي' in m])
        self.assertTrue([m for m in messages(review(with_room('space_x', 'storage', [12, 0, 5, 4], door('E', 2))))
                         if 'جدار داخلي' in m])

    def test_a_dining_room_of_a_flat_is_no_lump_of_rooms(self):
        model = with_room('unit_a_dining', 'dining', [12, 0, 8, 4], door('E', 2), windows=[window('N', 4)])
        self.assertFalse([m for m in messages(review(model)) if 'حيّز عام' in m])
        model = with_room('hall_x', 'community_hall', [12, 0, 8, 4], door('E', 2))
        self.assertFalse([m for m in messages(review(model)) if 'حيّز عام' in m])
        model = with_room('space_x', 'apartment', [12, 0, 8, 4], door('E', 2))
        self.assertTrue([m for m in messages(review(model)) if 'حيّز عام' in m])


class OneOwner(unittest.TestCase):
    def test_no_reader_keeps_words_of_its_own(self):
        """A stair or lift is read by acs_core_align, what is outdoors by acs_geometry_contract."""
        for name in ('acs_validate', 'acs_plan_bridge', 'acs_plan_sources', 'acs_typology_common', 'acs_agent_designer',
                     'acs_layout', 'acs_self_heal'):
            source = (ROOT / (name + '.py')).read_text(encoding='utf-8')
            with self.subTest(module=name):
                self.assertNotRegex(source, r"""['"]duct['"]\s*,|['"]riser['"]\s*,""")
                self.assertNotRegex(source, r"""['"](?:درج|سلم)['"]\s+in\s""")
        validator = (ROOT / 'acs_validate.py').read_text(encoding='utf-8')
        self.assertNotRegex(validator, r'OPEN_AIR_ROLES\s*=')
        for call in re.findall(r'(?<!def )_is_(?:outdoor|envelope)\(([^()]*(?:\([^()]*\))?[^()]*)\)',
                               validator + (ROOT / 'acs_layout.py').read_text(encoding='utf-8')
                               + (ROOT / 'acs_plan_sources.py').read_text(encoding='utf-8')
                               + (ROOT / 'acs_engineering_authority.py').read_text(encoding='utf-8')):
            self.assertIn(',', call, 'the room is asked, not its id alone')


if __name__ == '__main__':
    unittest.main(verbosity=1)
