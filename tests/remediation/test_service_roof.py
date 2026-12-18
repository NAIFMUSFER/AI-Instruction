"""QA17 G: the roof stair and service passage do not create an office floor."""
import unittest
import acs_typology_common as C
import acs_typology_office as O


class ServiceRoof(unittest.TestCase):
    def setUp(self):
        self.lv = dict(index=1, template='roof')
        self.rooms = [dict(id='s', name='بيت الدرج', role='stairs', rect=[0,0,3,4]),
                      dict(id='c', name='ممر الخدمة على السطح', role='corridor', rect=[3,0,3,4])]
        self.model = dict(levels=[dict(index=0, template='ground'), self.lv],
                          site=dict(w=32,d=40), floors=dict(ground=dict(rooms=[
                              dict(id='o',name='مكتب',role='office',rect=[0,0,5,5])]),
                              roof=dict(rooms=self.rooms)))

    def test_only_service(self):
        self.assertTrue(C.is_service_roof(self.model, self.lv))
        self.assertEqual(len(C.occupied_levels(self.model)), 2)
        self.assertFalse(any(x['code']=='OFFICE_STOREY_WITHOUT_TOILETS' for part in O.check(self.model) for x in part))

    def test_occupied_annex(self):
        self.rooms.append(dict(id='a', name='مكتب', role='office', rect=[6,0,4,4]))
        self.assertFalse(C.is_service_roof(self.model, self.lv))
        self.assertTrue(any(x['code']=='OFFICE_STOREY_WITHOUT_TOILETS' for part in O.check(self.model) for x in part))

    def test_ground_unknown_invalid(self):
        self.assertFalse(C.is_service_roof(self.model, dict(index=0, template='roof')))
        self.rooms.append({})
        self.assertFalse(C.is_service_roof(self.model, self.lv))


if __name__ == '__main__':
    unittest.main()
