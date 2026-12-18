"""QA17 E: a recessed open truck court must not hide the shipping frontage."""
import unittest
import warehouse_planning as wp


class DockYard(unittest.TestCase):
    def test_shipping_recess(self):
        zone = dict(id='shipping', role='shipping', rect=[30, 51.3, 19.9, 12], walls='none',
                    docks=[dict(edge='S', count=2, offset=8, pitch=4, width=3, height=3)])
        yard = dict(id='yard', role='truck_court', rect=[30, 63.3, 19.9, 7.1], walls='none')
        rooms = [zone, yard]
        model = dict(meta=dict(type='warehouse'), site=dict(w=60, d=80), wall_h=10.5, floor_height=11,
                     levels=[dict(index=0, template='ground')], floors=dict(ground=dict(rooms=rooms)))
        codes = {n['code'] for n in wp.check(model, [])}
        self.assertNotIn('WAREHOUSE_DOCK_ON_INTERIOR_WALL', codes)
        self.assertIn('WAREHOUSE_TRUCK_COURT_SHALLOW', codes)
        self.assertEqual(wp.exterior_runs(zone, rooms, 'S'), [])  # no new personnel exits
        for role, walls in [('shipping', 'none'), ('truck_court', 'full'), ('walkway', 'none')]:
            yard.update(role=role, walls=walls)
            self.assertIn('WAREHOUSE_DOCK_ON_INTERIOR_WALL', {n['code'] for n in wp.check(model, [])})


if __name__ == '__main__':
    unittest.main()
