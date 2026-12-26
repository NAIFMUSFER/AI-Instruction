"""The layout stage asks its repair for what the review will block (2026-12-25).

After the layout, the quick generator only draws doors and windows: no wall moves and no
stair is added. A room below the least size of its use (ROOM_TOO_NARROW) and four storeys of
flats with one stair (EXIT_COUNT) were first found by the review of the finished plan, after
every call was paid for, and the plan came back «غير قابل للاعتماد». Now prepare_layout measures
both by the review's own rules, under its own codes, and sends them with the repair call.
A room whose size the customer stated keeps it: the review asks him, not the repair.

Offline: the provider is a stand-in, nothing is paid. The buildings are synthetic.
"""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_life_safety as LS  # noqa: E402
import acs_residential_generation as G  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_understand as U  # noqa: E402
from acs_provider_budget import consume, limited  # noqa: E402
from acs_residential_access import room_quality  # noqa: E402

BRIEF = 'عمارة سكنية، في كل دور شقة واحدة لها مجلس وصالة ومطبخ وغرفتا نوم وحمام.'
CODES = ('ROOM_TOO_NARROW', 'EXIT_COUNT')


def req(metric, expected, **extra):
    return dict({'id': metric, 'metric': metric, 'expected': expected, 'confirmed': True, 'source': 'inferred'}, **extra)


def r(rid, role, name, rect, unit='apartment_1', **extra):
    out = {'id': rid, 'name': name, 'role': role, 'rect': [round(v, 2) for v in rect], 'walls': ['N', 'S', 'E', 'W']}
    if unit:
        out['unit_id'] = unit
    out.update(extra)
    return out


def storey(majlis, living, second):
    """12 x 12 m: a stair and its landing, one flat about its corridor. The majlis shares its
    strip with the kitchen, and the living room its own with «غرفة نوم 1»; ``second`` puts a
    second stair on the landing's side of the building."""
    return [
        r('stairs', 'stairs', 'الدرج', [2, 2, 2.8, 5.4], None, core_id='stairs_core'),
        r('landing', 'lobby', 'بسطة الدرج', [4.8, 2, 2, 5.4], None),
        r('majlis', 'majlis', 'مجلس', [6.8, 2, majlis, 5.4]),
        r('kitchen', 'kitchen', 'مطبخ', [6.8 + majlis, 2, 7.2 - majlis, 5.4]),
        r('hall', 'corridor', 'ممر الشقة', [2, 7.4, 12, 1.4]),
        r('living', 'living', 'صالة', [2, 8.8, living, 5.2]),
        r('bed1', 'bedroom', 'غرفة نوم 1', [2 + living, 8.8, 7.4 - living, 5.2]),
        r('bed2', 'bedroom', 'غرفة نوم 2', [9.4, 8.8, 2.8, 5.2]),
        r('bath', 'bathroom', 'حمام', [12.2, 8.8, 1.8, 5.2]),
    ] + ([r('stairs2', 'stairs', 'درج الهروب', [4.4, 0, 5.4, 2], None, core_id='stairs_core_2')] if second else [])


def home(levels=2, majlis=4.2, living=4.6, second=False):
    return {'site': {'w': 24, 'd': 24}, 'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': 0.2,
            'levels': [{'id': 'L%d' % i, 'index': i, 'template': 'typical' if i else 'ground'} for i in range(levels)],
            'floors': {t: {'rooms': storey(majlis, living, second)} for t in ('ground', 'typical')}, 'meta': {}}


def prepared(building, brief=BRIEF, answer=None, extra=(), program=None, flats=True):
    """(the layout kept, [(findings, system)] of each repair call); the stand-in answers with
    ``answer``'s floors, or with the same floors."""
    levels, calls = len(building['levels']), []

    def reply(text, **kw):
        consume()
        context = json.loads(text)
        calls.append((context['findings'], kw['system_override']))
        return json.dumps({'floors': (answer or context['building'])['floors']}, ensure_ascii=False)
    requirements = [req('site_width_m', 24), req('site_depth_m', 24), req('level_count', levels)] + (
        [req('unit_count', levels)] if flats else []) + list(extra)
    with patch.object(U, 'call_llm', side_effect=reply), patch.object(G, 'emit', lambda *a, **k: None), limited(12, 1) as budget:
        return G.prepare_layout(copy.deepcopy(building), brief, requirements, budget, program=program), calls


def asked(calls, code):
    return [f for findings, _ in calls for f in findings if f['code'] == code]


def blocked(building):
    """(rooms the review blocks as below their least size, whether it blocks the exits)."""
    small = sorted(i['room_ref'] for i in room_quality(building)[0] if i['code'] == 'ROOM_TOO_NARROW')
    return small, any(i['code'] == 'EXIT_COUNT' for i in TR.review(building, BRIEF)['blocking'])


class LayoutAsksWhatTheReviewBlocks(unittest.TestCase):
    def test_a_room_below_its_least_size_is_asked_of_the_repair(self):
        # 2.90 m on the walls' axes, 2.70 m clear: a majlis is held to 2.80 m.
        small, sound = home(majlis=2.9), home(majlis=3.4)
        self.assertEqual(prepared(sound)[1], [], 'a sound layout buys no call')
        out, calls = prepared(small, answer=sound)
        self.assertEqual(len(calls), 1, 'one repair, inside the ceiling the customer chose')
        self.assertEqual([(f['room_ref'], f['min_width_m'], f['min_area_m2'], f['measured'])
                          for f in asked(calls, 'ROOM_TOO_NARROW')],
                         [([t, 'majlis'], 2.8, 11.2, [2.7, 5.2]) for t in ('ground', 'typical')])
        self.assertIn('ROOM_TOO_NARROW: that room is below the least clear size of its use', calls[0][1])
        self.assertEqual(blocked(out)[0], [], 'the widened majlis is kept')
        # A repair that changes nothing never fails the job: the review names the room.
        out, calls = prepared(small)
        self.assertEqual((len(calls), blocked(out)[0]), (1, [['ground', 'majlis'], ['typical', 'majlis']]))

    def test_a_room_whose_size_the_customer_stated_is_not(self):
        his = {'id': 'size-majlis', 'metric': 'stated_room_size_m', 'expected': 1, 'label': 'مقاس «مجلس»', 'family': 'majlis',
               'sides': [2.7, 5.2], 'basis': 'clear', 'count': 2, 'confirmed': True, 'source': 'requested'}
        out, calls = prepared(home(majlis=2.9), brief=BRIEF + ' المجلس 2.7 × 5.2 م.', extra=[his])
        self.assertEqual(asked(calls, 'ROOM_TOO_NARROW'), [])
        self.assertEqual(out['floors']['ground']['rooms'][2]['rect'][2], 2.9, 'his size is drawn')
        self.assertEqual(blocked(out)[0], [['ground', 'majlis'], ['typical', 'majlis']], 'and the review asks him about it')

    def test_nor_is_one_whose_size_the_floor_program_states(self):
        import acs_brief_reader as B
        import test_floor_program as T
        rooms = [T.room_('majlis', 'مجلس'), T.room_('living', 'صالة'), T.room_('kitchen', 'مطبخ'),
                 T.room_('bedroom', 'غرفة نوم 1'), T.room_('bedroom', 'غرفة نوم 2'), T.room_('bathroom', 'حمام')]

        def program(sizes):
            prog = T.program()
            prog['core']['elevator'] = False
            prog['levels'] = [{'name': name, 'use': 'residential', 'note': None,
                               'units': [{'name': None, 'bedrooms': 2, 'bathrooms': 1,
                                          'rooms': [dict(x, **(sizes if x['role'] == 'majlis' else {})) for x in rooms]}]}
                              for name in ('الدور الأرضي', 'الدور الأول')]
            return B.validate_program(prog)
        refs = lambda calls: [f['room_ref'] for f in asked(calls, 'ROOM_TOO_NARROW')]
        _, calls = prepared(home(majlis=2.9), program=program({}))
        self.assertEqual(refs(calls), [['ground', 'majlis'], ['typical', 'majlis']])
        _, calls = prepared(home(majlis=2.9), program=program({'width_m': 2.7, 'depth_m': 5.2}))
        self.assertEqual(refs(calls), [])

    def test_what_it_asks_is_what_the_review_blocks(self):
        """One owner for each rule: the refs and the codes are the review's own."""
        seen = set()
        for levels in (2, 3, 4, 5):
            for majlis in (2.9, 3.0, 3.4):
                for second in (False, True):
                    building = home(levels, majlis=majlis, second=second)
                    small, exits = blocked(building)
                    with self.subTest(levels=levels, majlis=majlis, second=second):
                        self.assertEqual(sorted(i['room_ref'] for i in G._below_minimum_findings(building, BRIEF, [])), small)
                        self.assertEqual(bool(G._second_stair_findings(building)), exits)
                    seen.add((bool(small), exits))
        self.assertEqual(seen, {(a, b) for a in (True, False) for b in (True, False)}, 'every case was met')

    def test_four_storeys_of_flats_with_one_stair_are_asked_for_the_second(self):
        out, calls = prepared(home(4), answer=home(4, second=True))
        self.assertEqual([(f['levels'], f['needed']) for f in asked(calls, 'EXIT_COUNT')], [([3], 2)])
        self.assertIn(LS.SECOND_STAIR_PROMPT, calls[0][1])
        self.assertFalse(blocked(home(4, second=True))[1])
        _, calls = prepared(home(3))
        self.assertEqual(asked(calls, 'EXIT_COUNT'), [], 'three storeys need one')
        # A villa keeps one stair on every storey (acs_life_safety.exits_needed).
        villa = home(4)
        villa['meta']['type'] = 'villa'
        for floor in villa['floors'].values():
            for room in floor['rooms']:
                room.pop('unit_id', None)
        _, calls = prepared(villa, brief='فيلا من أربعة أدوار لعائلة واحدة.', flats=False)
        self.assertEqual(asked(calls, 'EXIT_COUNT'), [])

    def test_a_free_step_never_takes_a_room_under_its_least_size(self):
        """The living room grew to its largest bedroom by taking the majlis beside it to 2.80 m
        by 3.80 m clear, 10.64 m² where the review asks 11.2, and the plan was blocked for it."""
        rooms = [
            r('stairs', 'stairs', 'الدرج', [2, 2, 2.8, 5.4], None, core_id='stairs_core'),
            r('landing', 'lobby', 'بسطة الدرج', [4.8, 2, 2, 5.4], None),
            r('kitchen', 'kitchen', 'مطبخ', [6.8, 2, 3.4, 5.4]),
            r('bed', 'bedroom', 'غرفة نوم', [10.2, 2, 3.1, 5.4]),
            r('hall', 'corridor', 'ممر الشقة', [2, 7.4, 11.2, 1.4]),
            r('living', 'living', 'صالة', [2, 8.8, 3.6, 4]),
            r('majlis', 'majlis', 'مجلس', [5.6, 8.8, 3.6, 4]),
            r('bath', 'bathroom', 'حمام', [9.2, 8.8, 2, 4]),
        ]
        building = dict(home(1), floors={'ground': {'rooms': rooms}})
        out, _ = prepared(building, brief='عمارة سكنية من دور واحد فيه شقة واحدة.')
        self.assertEqual(blocked(out)[0], [])
        size = {x['id']: x['rect'][2:] for x in out['floors']['ground']['rooms']}
        self.assertEqual(size['majlis'], [3.6, 4], 'the majlis cannot give what the living room lacks: neither moves')


if __name__ == '__main__':
    unittest.main()
