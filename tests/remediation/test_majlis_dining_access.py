"""Regression tests for guest dining access through actual openings."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import acs_dwelling_zoning as Z  # noqa: E402


def room(i, role, name, x, doors=()):
    return dict(id=i, name=name, role=role, rect=[x, 0, 4, 4], windows=[],
                doors=[dict(edge=e, offset=2, width=1, height=2.1) for e in doors])


def fails(*rooms):
    model = dict(meta={'type': 'villa'}, site={'w': 20, 'd': 20},
                 levels=[dict(id='L0', index=0, template='ground')],
                 floors={'ground': dict(rooms=list(rooms))})
    return any(f['code'] == 'MAJLIS_DINING_ACCESS' for f in Z.zoning_findings(model, 'فيلا')[0])


class MajlisDining(unittest.TestCase):
    def test_shared_wall_needs_a_door(self):
        m = room('m', 'majlis', 'مجلس', 0, 'N')
        self.assertTrue(fails(m, room('d', 'dining', 'صالة الطعام', 4, 'N')))
        self.assertFalse(fails(m, room('d', 'dining', 'صالة الطعام', 4, 'W')))
        self.assertFalse(fails(m, room('d', 'dining', 'طعام العائلة', 4, 'N')))

    def test_guest_lobby_and_private_detours(self):
        m = room('m', 'majlis', 'مجلس', 0, 'NE')
        d = room('d', 'dining', 'مقلط', 8, 'W')
        self.assertFalse(fails(m, room('h', 'lobby', 'بهو الضيوف', 4), d))
        for role, name in [('living', 'صالة العائلة'), ('kitchen', 'مطبخ'),
                           ('corridor', 'ممر العائلة'), ('bedroom', 'غرفة نوم')]:
            self.assertTrue(fails(m, room('h', role, name, 4), d), role)

    def test_recorded_openings_are_not_invented(self):
        rooms = [room('m', 'majlis', 'مجلس', 0, 'N'), room('d', 'dining', 'غرفة الطعام', 4, 'N')]
        self.assertTrue(fails(*rooms))
        model = dict(meta={'type': 'villa', 'acs_plan_source': {'mode': 'preserve'}},
                     site={'w': 20, 'd': 20}, levels=[dict(id='L0', index=0, template='ground')],
                     floors={'ground': dict(rooms=rooms)})
        errors, notes = Z.zoning_findings(model, 'فيلا')
        self.assertNotIn('MAJLIS_DINING_ACCESS', [f['code'] for f in errors])
        self.assertIn('MAJLIS_DINING_ACCESS', [f['code'] for f in notes])

    def test_before_openings_no_false_proof_of_isolation(self):
        self.assertFalse(fails(room('m', 'majlis', 'مجلس', 0), room('d', 'dining', 'مقلط', 8)))


if __name__ == '__main__':
    unittest.main()
