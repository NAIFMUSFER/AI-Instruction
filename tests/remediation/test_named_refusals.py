"""A review that refuses a plan always says why, and one shaft is one shaft on every storey.

Audit of 25 December 2026: a lift added by an edit without its hidden core id, a storey without a stair, or
one door without a height left the review «not verified»: approval was refused with no note at all, and the
other checks of doors and windows were switched off for the whole building. A stair drawn at 15.3 m under
one drawn at 15.300000000000002 m was refused as moved. A parking basement with its own ramp was refused.

Run: PYTHONPATH=.:tests/remediation python3 tests/remediation/test_named_refusals.py
"""
import copy
import math
import re
import unittest
from pathlib import Path
from unittest import mock

import acs_core_align as CA
import acs_self_heal as SH
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanError, _geometry
from acs_stairs import with_default_stairs
from review_plans import codes, door, flats, house, messages, review, room, rooms, window, with_basement, with_store

ROOT = Path(__file__).resolve().parents[2]
LIFT = {'ground': 'lift_g', 'upper': 'lift_u'}


def with_lift(**upper):
    """house() with a lift off the kitchen corner of both storeys, its core never written."""
    model = house()
    for template, rid in LIFT.items():
        own = rooms(model, template)
        host = own['hall' if template == 'ground' else 'land']
        host['rect'] = [5, 0, 3, 4]
        lift = room(rid, 'elevator', [5, -2, 3, 2], door('S', 1.5), name='المصعد')
        host['doors'].append(door('N', 1.5))
        model['floors'][template]['rooms'].append(lift)
    own = rooms(model, 'ground')
    own['hall']['doors'] = [d for d in own['hall']['doors'] if d['edge'] != 'N'] + [door('N', 1.5)]
    own['living']['doors'].append(door('N', 2))              # the street door moves to the living room
    own['living']['role'] = 'living'
    rooms(model, 'upper')[LIFT['upper']].update(upper)
    return model


def garage(*doors, role='parking', name='مواقف القبو', **more):
    return room('park', role, [0, 0, 12, 9], *doors, name=name, **more)


class ARefusalIsNamed(unittest.TestCase):
    def named(self, report):
        """Approval refused: every note has words, in Arabic, with the place."""
        self.assertFalse(report['can_approve'])
        self.assertTrue(report['issues'], 'refused without a word: %s' % report['scopes'])
        for note in report['issues']:
            self.assertTrue(re.search('[ء-ي]', note.get('message') or ''), note)
        return ' '.join(messages(report))

    def test_the_plans_here_are_sound(self):
        self.assertEqual(messages(review(house())), [])
        self.assertTrue(review(house())['can_approve'])
        self.assertTrue(review(flats())['can_approve'])

    def test_a_stair_or_lift_without_its_hidden_id_is_read_by_its_place(self):
        for model in (house(), flats()):
            for floor in model['floors'].values():
                for r in floor['rooms']:
                    r.pop('core_id', None)
            before = copy.deepcopy(model)
            report = review(model)
            self.assertEqual(messages(report), [])
            self.assertTrue(report['can_approve'], report['scopes'])
            self.assertEqual(model, before, 'the review never writes in the plan')
        # Half of it written: the storey below has the id, the one above has none.
        model = house()
        rooms(model, 'upper')['stair_u'].pop('core_id')
        self.assertTrue(review(model)['can_approve'])

    def test_a_storey_without_a_stair_is_told_by_name(self):
        model = house()
        rooms(model, 'ground')['stair_g'].update(role='storage', name='المخزن')
        rooms(model, 'ground')['stair_g'].pop('core_id')
        text = self.named(review(model))
        self.assertIn('لا يصل درج بين الدور الأرضي والدور الأول', text)
        model = house()
        for template, rid in (('ground', 'stair_g'), ('upper', 'stair_u')):
            rooms(model, template)[rid].update(role='storage', name='المخزن')
            rooms(model, template)[rid].pop('core_id')
        self.assertIn('لا يصل درج بين الدور الأرضي والدور الأول', self.named(review(model)))

    def test_one_door_without_a_height_is_told_and_hides_nothing(self):
        model = house()
        kitchen = rooms(model, 'ground')['kitchen']
        kitchen['doors'].append({'id': 'k_new', 'edge': 'E', 'offset': 2.2, 'width': 1.0})     # over the window
        report = review(model)
        text = self.named(report)
        self.assertIn('OPENING_INCOMPLETE', codes(report))
        note = next(i for i in report['issues'] if i['code'] == 'OPENING_INCOMPLETE')
        self.assertEqual(note['room_ref'], ['ground', 'kitchen'])
        self.assertIn('الجدار الشرقي', note['message'])
        self.assertIn('ارتفاع', note['message'])
        self.assertIn('فتحتان متراكبتان', text)
        # And a fault of another room is still told.
        model = house()
        rooms(model, 'ground')['bath']['windows'][0].pop('height')
        rooms(model, 'upper')['bed1']['doors'] = []
        rooms(model, 'upper')['land']['doors'] = [d for d in rooms(model, 'upper')['land']['doors'] if d['edge'] != 'W']
        found = codes(review(model))
        self.assertIn('OPENING_INCOMPLETE', found)
        self.assertIn('RESIDENTIAL_ACCESS_DISCONNECTED', found)

    def test_a_door_without_a_width_or_a_place_is_told_not_guessed(self):
        for value, word in (('width', 'بلا عرض'), ('offset', 'بلا موضع على الجدار')):
            model = house()
            rooms(model, 'ground')['kitchen']['windows'][0].pop(value)
            report = review(model)
            self.assertFalse(report['can_approve'])
            self.assertIn('[ground/kitchen] %s: نافذة الجدار الشرقي.' % word, self.named(report))

    def test_the_example_names_what_is_missing(self):
        """26 Dec 2026: every note ended «مثل «ارتفاع الباب 2.1 م»», whatever the opening lacked."""
        for kind, key, words in (
                ('windows', 'width', '«عرض نافذة الجدار الشرقي في المطبخ 1.2 م»'),
                ('windows', 'height', '«ارتفاع نافذة الجدار الشرقي في المطبخ 1.4 م»'),
                ('windows', 'offset', '«منتصف نافذة الجدار الشرقي في المطبخ على بعد 2 م من طرفه الشمالي»'),
                ('doors', 'height', '«ارتفاع باب الجدار الغربي في المطبخ 2.1 م» كما كُتب لهذا الباب في «المدخل»'),
                ('doors', 'width', '«عرض باب الجدار الغربي في المطبخ 1.1 م» كما كُتب لهذا الباب في «المدخل»'),
                ('doors', 'offset', '«منتصف باب الجدار الغربي في المطبخ على بعد 2 م من طرفه الشمالي» كما كُتب')):
            with self.subTest(kind=kind, key=key):
                model = house()
                rooms(model, 'ground')['hall']['doors'][2]['width'] = 1.1
                rooms(model, 'ground')['kitchen'][kind][0].pop(key)
                note, = [m for m in messages(review(model)) if 'اكتب الناقص' in m]
                self.assertIn('مثل ' + words, note)
        model = house()                                  # a window sill that is no size; a door whose neighbour is silent
        own = rooms(model, 'ground')
        own['kitchen']['windows'][0]['sill'] = None
        own['kitchen']['doors'][0].pop('width')
        own['hall']['doors'][2].pop('width')
        text = ' '.join(messages(review(model)))
        self.assertIn('«أسفل نافذة الجدار الشرقي في المطبخ على ارتفاع 0.9 م عن الأرض»', text)
        self.assertIn('«عرض باب الجدار الغربي في المطبخ 0.9 م»', text)

    def test_a_size_that_is_no_number_is_a_missing_size(self):
        """«0.9» as text or a yes passed the review and was then refused by the drawings."""
        for key, word in (('width', 'بلا عرض'), ('height', 'بلا ارتفاع'), ('offset', 'بلا موضع على الجدار'),
                          ('sill', 'بلا ارتفاع عن الأرض')):
            for value in ('0.9', 'واسع', True, None) + ((0, -1) if key in ('width', 'height') else ()):
                with self.subTest(key=key, value=value):
                    model = house()
                    rooms(model, 'ground')['kitchen']['windows'][0][key] = value
                    report = review(model)
                    self.assertFalse(report['can_approve'])
                    self.assertEqual([(i['code'], i['room_ref']) for i in report['issues']], [('OPENING_INCOMPLETE', ['ground', 'kitchen'])])
                    self.assertIn('[ground/kitchen] %s: نافذة الجدار الشرقي.' % word, self.named(report))

    def test_the_sill_the_drawings_take_is_said_as_an_assumption(self):
        model = house()
        rooms(model, 'ground')['kitchen']['windows'][0].pop('sill')
        report = review(model)
        self.assertTrue(report['can_approve'])
        note, = [m for m in messages(report, 'advisories') if 'نافذة الجدار الشرقي' in m]
        for words in ('[ground/kitchen]', '0.9 م', 'افتراض'):
            self.assertIn(words, note)
        self.assertFalse([m for m in messages(review(house()), 'advisories') if 'افتراض الرسم' in m])

    def test_one_door_with_two_widths_is_told(self):
        model = house()
        rooms(model, 'ground')['kitchen']['doors'][0]['w'] = 2
        note = next(i for i in review(model)['issues'] if i['code'] == 'OPENING_INCOMPLETE')
        self.assertIn('1 م و2 م', note['message'])
        # The same width written twice is one width.
        rooms(model, 'ground')['kitchen']['doors'][0]['w'] = 1
        self.assertTrue(review(model)['can_approve'])

    def test_a_room_without_a_list_of_doors_or_windows_has_none(self):
        model = house()
        stair = rooms(model, 'upper')['stair_u']
        stair.pop('windows')
        self.assertTrue(review(model)['can_approve'])
        stair.pop('doors')                                   # its door is still written on the landing
        self.assertTrue(review(model)['can_approve'])

    def test_no_single_missing_value_refuses_in_silence(self):
        """Every value of every room taken out once: approved, or refused in words."""
        for base in (house(), flats()):
            for template, floor in base['floors'].items():
                for at, r in enumerate(floor['rooms']):
                    cuts = [(k,) for k in ('core_id', 'doors', 'windows', 'walls', 'name', 'role', 'unit_id') if k in r]
                    cuts += [(k, i, f) for k in ('doors', 'windows') for i, o in enumerate(r[k]) for f in o if f != 'id']
                    for cut in cuts:
                        model = copy.deepcopy(base)
                        target = model['floors'][template]['rooms'][at]
                        if len(cut) == 1:
                            target.pop(cut[0])
                        else:
                            target[cut[0]][cut[1]].pop(cut[2])
                        report = review(model)
                        if not report['can_approve']:
                            with self.subTest(room=r['id'], cut=cut):
                                self.named(report)

    def test_the_free_repair_completes_what_an_opening_lacks(self):
        model = house()
        rooms(model, 'ground')['bath']['doors'][0].pop('height')
        rooms(model, 'upper')['bed2']['windows'][0].pop('sill')
        rooms(model, 'upper')['bed2']['windows'][0].pop('height')
        self.assertFalse(review(model)['can_approve'])
        fixed, notes, rows_, _ = SH.heal(model, [], 'مخطط')
        self.assertTrue(any('افتراض' in n for n in fixed['meta']['assumptions']))
        self.assertIn('أُكمل ارتفاع أبواب ونوافذ «الحمام» في الدور الأرضي بالقيم المعتادة.', [r['text'] for r in rows_])
        self.assertTrue(review(fixed)['can_approve'], messages(review(fixed)))
        # A room its owner locked is left as he drew it.
        kept, notes, _, _ = SH.heal(model, [], 'مخطط', locked=[('ground', 'bath'), ('upper', 'bed2')])
        self.assertEqual((kept, notes), (model, []))


class TheOwnersOwnFile(unittest.TestCase):
    def test_what_a_file_does_not_show_stays_a_note(self):
        model = house()
        model['meta']['acs_plan_source'] = {'mode': 'preserve'}
        for floor in model['floors'].values():
            for r in floor['rooms']:
                r.pop('core_id', None)
        report = existing_geometry_verifier(model)
        self.assertEqual(report['scopes']['vertical_circulation'], 'NOT_VERIFIED')
        self.assertEqual(report['issues'], [])


class ACheckThatDidNotRun(unittest.TestCase):
    """A check that could not finish is not a check that passed: the page used to say nothing and offer approval."""

    def failing(self, module, name, model=None, **more):
        with mock.patch.object(module, name, side_effect=ValueError('internal detail')):
            return review(model or house(), **more)

    def test_the_building_types_own_rules(self):
        import acs_type_review
        report = self.failing(acs_type_review, 'review')
        self.assertFalse(report['can_approve'])
        self.assertIn('VERIFICATION_UNAVAILABLE', codes(report))
        text = ' '.join(messages(report))
        self.assertIn('قواعد نوع المبنى', text)
        self.assertIn('حدّث الصفحة', text)
        self.assertNotIn('internal detail', text)

    def test_a_version_approved_before_is_told_only(self):
        import acs_type_review
        report = self.failing(acs_type_review, 'review', approved=True)
        self.assertTrue(report['can_approve'], messages(report))
        self.assertIn('VERIFICATION_UNAVAILABLE', codes(report, 'advisories'))

    def test_the_floor_no_room_covers(self):
        import acs_plan_integrity
        report = self.failing(acs_plan_integrity, 'interior_voids', with_basement(house()))
        self.assertFalse(report['can_approve'])
        self.assertIn('الفراغات المتروكة بين الغرف', ' '.join(messages(report)))

    def test_a_parent_that_cannot_be_measured_hides_nothing_of_the_plan(self):
        import json
        import acs_plan_integrity as PI
        broken = {'floors': {'ground': {'rooms': [{'id': 'hall', 'rect': [0, 0, 'x', 1]}]}}, 'levels': house()['levels']}
        whole = PI.review_findings(json.dumps(house()))
        self.assertEqual(PI.review_findings(json.dumps(house()), json.dumps(broken)), whole)


class OnePlace(unittest.TestCase):
    """The same stair on two storeys: one measure, in acs_core_align, for every reader."""

    def moved(self, by, side=0):
        model = house()
        rect = rooms(model, 'upper')['stair_u']['rect']
        rect[side] = by(rect[side])
        return model

    def test_a_last_bit_is_not_a_move(self):
        for by in (lambda x: math.nextafter(x, 99), lambda x: x + 1e-6, lambda x: x + .004):
            model = self.moved(by)
            self.assertNotIn('VERTICAL_CORE_MISMATCH', codes(review(model)))
            self.assertEqual(CA.mismatches(model), [])

    def test_a_real_move_is_told_once_with_the_storey_the_room_and_what_to_do(self):
        model = self.moved(lambda y: y + .5, side=1)
        told = [i for i in review(model)['issues'] if 'ليس فوق موضعه' in (i.get('message') or '')]
        self.assertEqual([i['code'] for i in told], ['VERTICAL_CORE_MISMATCH'])
        self.assertEqual(told[0]['room_ref'], ['upper', 'stair_u'])
        self.assertIn('«الدرج» في الدور الأول ليس فوق موضعه في الدور الأرضي', told[0]['message'])
        self.assertNotRegex(told[0]['message'], r'rect|stair_|\[\d')

    def test_what_the_review_joins_the_sheets_the_facts_and_the_kit_join(self):
        """The independent checker, 26 December 2026: two stairs a few centimetres apart with no core id were
        approved and drawn as two stairs that lead nowhere, and two exactly over each other with two hidden
        ids were «not joined», told to draw what was drawn."""
        import acs_designer_draw as KIT
        import acs_plan_drafting as DR
        import acs_report_facts as RF

        def ids(*written, by=0.0):
            model = house()
            for (template, rid), core in zip((('ground', 'stair_g'), ('upper', 'stair_u')), written):
                stair = rooms(model, template)[rid]
                stair.pop('core_id') if core is None else stair.update(core_id=core)
            rooms(model, 'upper')['stair_u']['rect'] = [5, 4 + by, 3, 5 - by]
            rooms(model, 'upper')['land']['rect'][3] = 4 + by
            return model
        two = house()                                   # two stairs whose hidden ids are swapped upstairs
        for template, a, b in (('ground', 'a', 'b'), ('upper', 'b', 'a')):
            stair = next(r for r in two['floors'][template]['rooms'] if r['role'] == 'stairs')
            stair['core_id'] = a
            two['floors'][template]['rooms'].append(dict(copy.deepcopy(stair), id='second_' + template, rect=[5, 9, 3, 5],
                                                         doors=[], core_id=b, name='درج 2'))
        for name, model in (('one id', ids('s1', 's1')), ('none', ids(None, None)), ('half', ids(None, 's1')), ('two ids', ids('a', 'b')),
                            ('none, 5 cm', ids(None, None, by=.05)), ('two ids, 5 cm', ids('a', 'b', by=.05)),
                            ('two ids, 10 cm', ids('a', 'b', by=.1)), ('swapped', two)):
            with self.subTest(name):
                found = review(model)
                self.assertNotIn('VERTICAL_CORE_MISMATCH', codes(found))
                if model is not two:
                    self.assertTrue(found['can_approve'], messages(found))
                before = copy.deepcopy(model)
                stairs = {t: [r for r in f['rooms'] if r['role'] == 'stairs'] for t, f in model['floors'].items()}
                for low, high in zip(stairs['ground'], stairs['upper']):
                    self.assertEqual(DR.stair_room_links(model, model['levels'][0], low)['above']['room_id'], high['id'])
                    self.assertEqual(DR.stair_room_links(model, model['levels'][1], high)['below']['room_id'], low['id'])
                self.assertEqual([s['role'] for i in (0, 1) for s in DR.level_drafting(model, i, [], [])['stairs']],
                                 ['up'] * len(stairs['ground']) + ['down'] * len(stairs['upper']))
                self.assertEqual(RF.facts(model)['stairs'], len(stairs['ground']))
                self.assertEqual({f['rise_m'] for f in RF.stair_figures(model) if 'rise_m' in f} - {3.2}, set())
                design = KIT.Design(model)
                self.assertEqual(len(design.stairs(design.levels[0])), len(stairs['ground']))
                self.assertEqual(model, before, 'a reader never writes in the plan')
                CA.tie_cores(model)                     # an edit and an import write one id, for the page's readers
                for low, high in zip(stairs['ground'], stairs['upper']):
                    self.assertEqual(low['core_id'], high['core_id'])
                self.assertEqual(len({r['core_id'] for r in stairs['ground']}), len(stairs['ground']))
                if model is not two:                    # the U stair ACS draws, and one saved before the storeys differed
                    drawn, made, _ = with_default_stairs(before)
                    self.assertEqual(made['generated_connections'], 1, made['unsupported'])
                    self.assertTrue(review(drawn)['can_approve'], messages(review(drawn)))
                    saved, _, _ = with_default_stairs(ids('s1', 's1'))
                    for level, template in zip(saved['levels'], ('ground', 'upper')):
                        rid = 'stair_' + template[0]
                        rooms(saved, level['template'])[rid].update({k: rooms(before, template)[rid].get(k) for k in ('rect', 'core_id')})
                    rooms(saved, saved['levels'][1]['template'])['land']['rect'] = rooms(before, 'upper')['land']['rect']
                    self.assertTrue(review(saved)['can_approve'], messages(review(saved)))

    def test_a_stair_known_only_by_its_name_is_one_stair_for_every_check(self):
        """The core check read «الدرج» as the stair and the exits and ways in said the storey had none:
        a designer's plan, a file read and an edit write its use, once, as an assumption."""
        from acs_agent_designer import normalise_building
        for use in ('درج', 'الدرج', 'سلم', 'other', '', None):
            with self.subTest(use=use):
                model = house()
                for template in ('ground', 'upper'):
                    stair = rooms(model, template)['stair_' + template[0]]
                    stair.update(id='r_' + template, name='الدرج', role=use)
                    stair.pop('core_id', None)
                self.assertFalse(review(model)['can_approve'])          # as it came, two answers in one review
                read = normalise_building(copy.deepcopy(model))
                self.assertEqual([rooms(read, t)['r_' + t]['role'] for t in ('ground', 'upper')], ['stairs'] * 2)
                self.assertTrue(review(read)['can_approve'], messages(review(read)))
                told = [n for n in read['meta']['assumptions'] if '«الدرج»' in n]
                self.assertEqual(len(told), 1, read['meta']['assumptions'])
                self.assertIn('في الدور الأرضي والدور الأول غرفة درج', told[0])
                again = CA.name_cores(copy.deepcopy(read))
                self.assertEqual(again, read)
                kept = CA.name_cores(copy.deepcopy(model), skip={('upper', 'r_upper')})     # a locked room
                self.assertEqual(rooms(kept, 'upper')['r_upper'], rooms(model, 'upper')['r_upper'])
        beside = house()
        for name in ('بهو الدرج', 'مخزن الدرج', 'بسطة الدرج', 'غرفة سلمان'):
            rooms(beside, 'ground')['living'].update(name=name, role='other')
            self.assertEqual(CA.name_cores(copy.deepcopy(beside)), beside, name)

    def test_a_room_is_no_stair_for_the_words_of_its_hidden_id(self):
        """«مخزن تحت الدرج» under the id «under_stairs» was made a stair on both storeys, and a plan that could be
        approved was blocked by its short room and its doors (26 Dec 2026). The name is what the customer reads."""
        import acs_plan_drafting as DR
        from acs_agent_designer import normalise_building
        for rid, name in (('under_stairs', 'مخزن تحت الدرج'), ('stair_electrical', 'غرفة كهرباء'), ('stairs_garden', 'حديقة داخلية'),
                          ('near_lift', 'غرفة قياس'), ('elevator_pit', 'غرفة مكائن المصعد'), ('r9', 'خزانة الدرج')):
            for use in ('other', ''):
                with self.subTest(id=rid, name=name, use=use):
                    model = with_store(rid, name, use)
                    read = normalise_building(copy.deepcopy(model))
                    for template in ('ground', 'upper'):
                        store = rooms(read, template)[rid + '_' + template]
                        self.assertEqual((store.get('role') or '', 'core_id' in store), (use, False))
                    self.assertFalse([n for n in read['meta'].get('assumptions') or [] if 'قرأنا' in n])
                    if use:
                        self.assertTrue(review(read)['can_approve'], messages(review(read)))
                    self.assertEqual([len(DR.level_drafting(read, i, [], [])['stairs']) for i in (0, 1)], [1, 1])
        # Under a name that says nothing the id still says it to the checks, and no use is written from it.
        for name in (None, '', 'غرفة 3'):
            self.assertEqual(CA.core_kind({'id': 'stair_1', 'name': name}), 'stairs', name)
            self.assertEqual(CA.core_kind({'id': 'stair_1', 'name': 'المصعد'}), 'lift')
            unnamed = with_store('stair_b', 'x', 'other')
            for template in ('ground', 'upper'):
                rooms(unnamed, template)['stair_b_' + template]['name'] = name
            self.assertEqual(CA.name_cores(copy.deepcopy(unnamed)), unnamed)

    def test_a_stair_mostly_over_the_one_below_is_told_as_off_its_place(self):
        """Not «there is no stair»: with two hidden ids the customer was told to draw one, over the one he drew."""
        for core in ('s1', 'other', None):
            with self.subTest(core=core):
                model = self.moved(lambda y: y + .5, side=1)
                rooms(model, 'upper')['stair_u'].update(core_id=core)
                told = messages(review(model))
                self.assertEqual(len([m for m in told if '«الدرج» في الدور الأول ليس فوق موضعه في الدور الأرضي' in m]), 1, told)
                self.assertFalse([m for m in told if 'لا يصل درج' in m or 'وحده' in m], told)
        # A lift half a metre off is put back over its place, whatever is written on it.
        model = with_lift(core_id='other')
        lift = rooms(model, 'upper')[LIFT['upper']]
        lift['rect'][1] += .5
        self.assertEqual([(r['room_id'], r['movable']) for r in CA.mismatches(model)], [(LIFT['upper'], True)])
        # No storey holds one core twice, though the hidden id went with the stair that moved.
        model = house()
        old = rooms(model, 'upper')['stair_u']
        model['floors']['upper']['rooms'].append(dict(copy.deepcopy(old), id='new', core_id='s2'))
        old['rect'] = [12, 0, 3, 5]
        self.assertEqual(old['core_id'], rooms(model, 'ground')['stair_g']['core_id'])
        found = {r['room']['id']: r['core'] for r in CA.cores(model)}
        self.assertEqual(found['new'], found['stair_g'])
        self.assertNotEqual(found['stair_u'], found['stair_g'])
        # Two stairs beside each other are two.
        model = self.moved(lambda x: x + 2, side=0)
        rooms(model, 'upper')['stair_u'].pop('core_id')
        self.assertEqual(len({r['core'] for r in CA.cores(model)}), 2)

    def test_a_lift_passed_as_one_shaft_is_opened_as_one(self):
        """The floor plates are cut by the review's «same place», in the model and in its twin on the page."""
        import acs_arch
        for by, opened in ((0, 1), (.05, 1), (.08, 1), (.3, 0)):
            model = with_lift()
            rooms(model, 'upper')[LIFT['upper']]['rect'][1] += by
            arch = acs_arch.compile_architecture(model, 'bld_0')
            voids = [v for v in arch['voids'] if v['footprint_source'] == 'lift_room']
            self.assertEqual((len(voids), len(CA.mismatches(model))), (opened, 1 - opened), by)
        page = (ROOT / 'public/app/core/stairs.mjs').read_text(encoding='utf-8')
        self.assertEqual(float(re.search(r'const PLACE_TOL_M=([0-9.]+);', page).group(1)), CA.PLACE_TOL_M)
        self.assertIn('samePlace(rc,low)', (ROOT / 'public/app/core/disciplines.js').read_text(encoding='utf-8'))

    def test_no_module_keeps_a_rule_of_its_own_for_one_core_on_two_storeys(self):
        self.assertEqual({p.name for p in ROOT.glob('acs_*.py') if re.search(
            r'def _?same_core|core_id[\'"]\)\s*==\s*\w+\.get\([\'"]core_id|core_id[\'"]\) or tuple\(', p.read_text(encoding='utf-8'))}, set())
        for name in ('acs_plan_drafting', 'acs_report_facts', 'acs_residential_generation', 'acs_designer_draw'):
            self.assertRegex((ROOT / (name + '.py')).read_text(encoding='utf-8'), r'from acs_core_align import [^\n]*\bjoined\b', name)

    def test_every_reader_uses_the_one_measure(self):
        import acs_agent_designer
        import acs_typology_common
        import acs_validate
        import inspect
        for module in (acs_validate, acs_typology_common, acs_agent_designer):
            source = inspect.getsource(module)
            self.assertNotIn('CORE_TOL', source, module.__name__)
            self.assertNotRegex(source, r"\['rect'\]\s*(?:!=|==)\s*\w+\['rect'\]", module.__name__)
        self.assertNotRegex(inspect.getsource(existing_geometry_verifier), r"rect\s*(?:!=|==)")


class ABasementForCars(unittest.TestCase):
    def test_its_own_ramp_is_its_way_in(self):
        """A stair down to it is advised, never asked for."""
        for base in (house(), flats()):
            model = with_basement(base, garage(door('S', 6, 5, kind='garage')))
            report = review(model)
            self.assertEqual(messages(report), [])
            self.assertTrue(report['can_approve'], report['scopes'])
            told = [i for i in report['advisories'] if i['code'] == 'BASEMENT_WITHOUT_STAIR']
            self.assertEqual([i['room_ref'] for i in told], [['basement', 'park']])
            self.assertIn('القبو', told[0]['message'])

    def test_no_way_in_and_rooms_people_use_still_need_a_stair(self):
        shut = review(with_basement(house(), garage()))
        self.assertFalse(shut['can_approve'])
        self.assertIn('لا يصل درج بين القبو والدور الأرضي', ' '.join(messages(shut)))
        play = room('play', 'living', [0, 0, 12, 9], door('S', 6), name='صالة القبو', windows=[window('N', 6)])
        lived = review(with_basement(house(), play))
        self.assertIn('لا يصل درج بين القبو والدور الأرضي', ' '.join(messages(lived)))
        store = [garage(door('S', 6, 5), door('E', 2)), room('gym', 'gym', [12, 0, 5, 9], door('W', 2), name='النادي')]
        self.assertIn('لا يصل درج بين القبو والدور الأرضي', ' '.join(messages(review(with_basement(house(), *store)))))


class AMissingStairIsToldOnce(unittest.TestCase):
    """26 Dec 2026: a villa whose stair is drawn on the ground alone read seven notes for it, one to delete that stair."""

    @staticmethod
    def no_stair(model, template, rid):
        rooms(model, template)[rid].update(role='storage', name='المخزن')
        rooms(model, template)[rid].pop('core_id')
        return model

    def test_one_note_names_the_stair_and_the_storey_it_lacks(self):
        report = review(self.no_stair(house(), 'upper', 'stair_u'))
        self.assertEqual(messages(report), ['لا يصل درج بين الدور الأرضي والدور الأول. «الدرج» مرسوم في الدور الأرضي ولا يظهر في الدور '
                                            'الأول: ارسمه في موضعه نفسه في الدور الأول.'])
        self.assertEqual(report['issues'][0]['room_ref'], ['ground', 'stair_g'])
        self.assertEqual([report['scopes'][k] for k in ('topology', 'vertical_circulation')], ['FAIL', 'FAIL'])
        self.assertFalse(report['can_approve'])

    def test_no_stair_at_all_is_one_note_too(self):
        report = review(self.no_stair(self.no_stair(house(), 'upper', 'stair_u'), 'ground', 'stair_g'))
        self.assertEqual(messages(report), ['لا يصل درج بين الدور الأرضي والدور الأول. ارسم درجًا في الموضع نفسه في الدورين.'])

    def test_a_room_the_storeys_own_doors_do_not_reach_is_still_told(self):
        model = self.no_stair(house(), 'upper', 'stair_u')
        own = rooms(model, 'upper')
        shut = next(r for r in own.values() if r['role'] == 'bedroom')
        for r in own.values():
            r['doors'] = [d for d in r['doors'] if r is not shut and not (
                r['id'] == 'land' and d['edge'] == ('W' if shut['rect'][0] < r['rect'][0] else 'E'))]
        report = review(model)
        cut = [i['room_ref'] for i in report['issues'] if i['code'] == 'RESIDENTIAL_ACCESS_DISCONNECTED']
        self.assertIn(['upper', shut['id']], cut)
        self.assertNotIn(['upper', 'land'], cut)

    def test_a_storey_he_ruled_out_gets_no_stair(self):
        """«بدون قبو» was told to take the basement out and to draw a stair down to it."""
        model = with_basement(house())
        asked = ' '.join(messages(review(model)))
        self.assertIn('لا يصل درج بين القبو والدور الأرضي', asked)
        report = review(model, brief='فيلا دورين بدون قبو')
        self.assertEqual(messages(report), ['كتبتَ في وصفك «بدون قبو»، وفي التصميم قبو. صحّح التصميم أو غيّر طلبك قبل الاعتماد.'])
        # Nor is one offered him to a basement cars enter by a ramp of its own.
        report = review(with_basement(house(), garage(door('S', 6, 5, kind='garage'))), brief='فيلا دورين بدون قبو')
        self.assertNotIn('BASEMENT_WITHOUT_STAIR', codes(report) + codes(report, 'advisories'))

    def test_a_storey_he_ruled_out_between_two_others_hides_no_missing_stair(self):
        def between(model):
            model['floors']['mezz'] = {'rooms': [room('desk', 'office', [0, 0, 5, 4], name='مكتب', windows=[window('W', 2)])]}
            model['levels'][1].update(index=2, elevation=6.4)
            model['levels'].insert(1, {'id': 'M', 'index': 1, 'template': 'mezz', 'elevation': 3.2, 'height': 3.2, 'name': 'الميزانين'})
            return model
        said = 'فيلا دورين بدون ميزانين'
        report = review(between(house()), brief=said)
        self.assertIn('كتبتَ في وصفك «بدون ميزانين»، وفي التصميم ميزانين. ', messages(report)[0])
        self.assertNotIn('درج', ' '.join(messages(report)))
        report = review(between(self.no_stair(house(), 'upper', 'stair_u')), brief=said)
        self.assertEqual([m for m in messages(report) if 'درج' in m], [
            'لا يصل درج بين الدور الأرضي والدور الأول. «الدرج» مرسوم في الدور الأرضي ولا يظهر في الدور الأول: '
            'ارسمه في موضعه نفسه في الدور الأول.'])


class AnEdit(unittest.TestCase):
    """What a written edit's reply leaves out is completed when it is admitted, and said."""

    def admitted(self, change):
        from acs_plan_bridge import admit_bound_chat_edit_candidate
        from acs_plan_lock_binding import PlanLockWorkspace
        ws = PlanLockWorkspace(existing_geometry_verifier)
        first = ws.propose(house(), brief='فيلا', requirements=[
            {'id': 'r1', 'metric': 'level_count', 'expected': 2, 'source': 'inferred', 'confirmed': True}],
            expected_head=None, note='x')
        candidate = first.model
        change(candidate)
        revision = admit_bound_chat_edit_candidate(ws, [{'text': 'عدّل'}], expected_head=first.id, candidate=candidate)
        return revision.model, ws.review(revision.id)

    def test_a_new_door_without_its_height(self):
        def change(model):
            rooms(model, 'ground')['living']['doors'].append({'id': 'new', 'edge': 'S', 'offset': 2.5, 'width': 1.0})
        model, report = self.admitted(change)
        new = rooms(model, 'ground')['living']['doors'][-1]
        self.assertEqual(new['height'], 2.1)
        self.assertTrue(any('افتراض' in n for n in model['meta']['assumptions']))
        self.assertTrue(report['can_approve'], messages(report))

    def test_a_new_lift_without_its_hidden_id(self):
        def change(model):
            for template, host in (('ground', 'living'), ('upper', 'bed1')):
                own = rooms(model, template)
                own[host]['rect'] = [0, 2, 5, 7]
                own[host]['doors'] = [door('E', .8)]
                own[host]['windows'] = [window('W', 4, 1.8)]
                near = own['hall' if template == 'ground' else 'land']
                near['doors'] = [d for d in near['doors'] if d['edge'] != 'W'] + [door('W', 2.8), door('W', 1)]
                model['floors'][template]['rooms'].append(
                    {'id': 'lift_' + template, 'role': 'elevator', 'name': 'المصعد', 'rect': [0, 0, 5, 2],
                     'walls': ['N', 'S', 'E', 'W'], 'doors': [door('E', 1)]})
        model, report = self.admitted(change)
        cores = {rooms(model, t)['lift_' + t].get('core_id') for t in ('ground', 'upper')}
        self.assertEqual(len(cores), 1)
        self.assertTrue(next(iter(cores)))
        self.assertNotIn('VERTICAL_CORE_MISMATCH', codes(report))
        self.assertTrue(report['can_approve'], messages(report))


class ThePlansOwnGeometry(unittest.TestCase):
    """An overlap or a room past the land was told by its code alone: no room, no storey, no words."""

    def told(self, change):
        model = house()
        change(model)
        return review(model)['issues']

    def test_an_overlap_names_both_rooms_and_what_to_do(self):
        def move(model):
            room = rooms(model, 'upper')['stair_u']
            room['rect'][2] += 1e-3
        [note] = [i for i in self.told(move) if i['code'] == 'ROOM_OVERLAP']
        names = {r['id']: r.get('name') for r in house()['floors']['upper']['rooms']}
        template, first, second = note['path']
        self.assertTrue(note['message'].startswith('[%s/%s] ' % (template, first)), note['message'])
        self.assertIn('«%s»' % (names[second] or second), note['message'])
        self.assertIn('أزِح', note['message'])

    def test_a_room_past_the_land_is_named(self):
        def move(model):
            room = rooms(model, 'upper')['stair_u']
            room['rect'][0] = model['site']['w'] - 1
        [note] = [i for i in self.told(move) if i['code'] == 'OUTSIDE_SITE']
        self.assertTrue(note['message'].startswith('[upper/stair_u] '), note['message'])
        self.assertIn('حدود الأرض', note['message'])

    def test_one_overlap_is_one_note(self):
        """The last look, 26 December 2026: in a building of flats a door and a window over each other were told
        twice, in two wordings, by the check of the geometry and by the check of the homes."""
        for make, template, rid, side in ((flats, 'ground', 'g_a_bed', 'E'), (house, 'ground', 'kitchen', 'E')):
            model = make()
            own = rooms(model, template)[rid]
            own['doors'] = [dict(own['doors'][0], edge=side, offset=1.5)]
            own['windows'] = [window(side, 1.5)]
            over = [i for i in review(model)['issues'] if 'متراكبتان' in i['message'] or 'متداخلان' in i['message']]
            with self.subTest(building=make.__name__):
                self.assertEqual(len(over), 1, [i['message'] for i in over])
                self.assertIn('الجدار الشرقي', over[0]['message'])
                self.assertIn('عند 1.50', over[0]['message'])
        # A deck outside, which the check of the geometry leaves out, is still told by the check of the homes.
        model = flats()
        model['floors']['ground']['rooms'].append({'id': 'deck', 'role': 'terrace', 'rect': [0, -4, 4, 3],
                                                   'doors': [{'edge': 'N', 'offset': 1.5, 'width': 1, 'height': 2.1}],
                                                   'windows': [window('N', 1.5)]})
        issues = existing_geometry_verifier(model)['issues']
        self.assertEqual([i['room_ref'] for i in issues if i['code'] == 'RESIDENTIAL_OPENING_COLLISION'], [['ground', 'deck']])

    def test_a_wall_is_named_not_lettered(self):
        def openings(model):
            own = rooms(model, 'upper')
            own['stair_u'].setdefault('windows', []).append(window('E', 0))
            for r in own.values():
                r.setdefault('windows', [])
                r['windows'] += [window(edge, 1) for edge in 'NSEW' for _ in (0, 1)]
        found = [m for m in messages({'issues': self.told(openings)}) if 'جدار' in m]
        self.assertTrue([m for m in found if 'خارج حدود الجدار' in m])
        self.assertTrue([m for m in found if 'متراكبتان' in m])
        self.assertTrue([m for m in found if 'جدار داخلي' in m])
        for message in found:
            with self.subTest(message=message):
                self.assertNotRegex(re.sub(r'^\[[^]]*\] ', '', message), '[A-Za-z]')

    def test_no_finding_of_a_broken_plan_is_a_bare_code(self):
        def wreck(model):
            model['levels'][0]['elevation'] = 'x'
            model['floors']['spare'] = {'rooms': []}
            rooms(model, 'upper')['stair_u']['rect'] = [0, 0, 0, 1]
            model.pop('wall_t')
        found = self.told(wreck)
        self.assertGreaterEqual(len(found), 4)
        for note in found:
            with self.subTest(code=note['code']):
                self.assertRegex(note.get('message') or '', '[\u0600-\u06ff]')


    def test_a_storey_and_a_floor_plan_that_do_not_meet_are_named(self):
        """«تعريف الأدوار أو ربطها بالمخططات غير صالح» named no storey and gave nothing to do (26 Dec 2026)."""
        def unbound(model):
            model['levels'][1]['template'] = 'gone'

        def twice(model):
            model['levels'].append(dict(model['levels'][1], id='L9', name='الملحق'))

        def uncounted(model):
            model['levels'][1].update(index=None, name='الملحق')

        def unread(model):
            model['levels'].append('x')

        def spare(model):
            model['floors']['spare'] = {'rooms': [room('spare_a', 'majlis', [0, 0, 4, 4], name='المجلس الشتوي'), dict(room('spare_b', 'wc', [4, 0, 2, 2]), name=' ')]}

        def empty(model):
            model['floors']['spare'] = {'rooms': []}
        for change, code, words in ((unbound, 'INVALID_LEVEL', ('الدور الأول بلا مخطط', 'إضافة غرفه، أو حذف الدور')),
                                    (twice, 'INVALID_LEVEL', ('الملحق يحمل رقم دور آخر، وهو رقم الدور الأول', 'ترتيب الأدوار')),
                                    (uncounted, 'INVALID_LEVEL', ('الملحق بلا رقم', 'فوق دور تسمّيه أو تحته')),
                                    (unread, 'INVALID_LEVEL', ('أحد أدوار المبنى', 'حذفه')),
                                    (spare, 'UNREFERENCED_TEMPLATE', ('«المجلس الشتوي»، «دورة مياه»', 'يُجعل لدور تسمّيه، أو أن يُحذف')),
                                    (empty, 'UNREFERENCED_TEMPLATE', ('مخطط دور فارغ', 'حذفه'))):
            with self.subTest(change.__name__):
                model = house()
                change(model)
                [note] = [i for i in _geometry(model)[0] if i['code'] == code]
                for word in words:
                    self.assertIn(word, note['message'])
                self.assertNotRegex(note['message'], '[A-Za-z]')

    def test_a_storey_with_a_wrong_number_is_one_note(self):
        """Its rooms were told a second time, as a floor plan of no storey, with the offer to delete them (26 Dec 2026)."""
        def number(value):
            def change(model):
                model['levels'][1]['index'] = value
            return change
        for name, change in (('none', number(None)), ('another storey has it', number(0)), ('written as words', number('1'))):
            with self.subTest(number=name):
                model = house()
                change(model)
                self.assertEqual([i['code'] for i in _geometry(model)[0]], ['INVALID_LEVEL'])
        model = house()
        model['levels'].pop(1)                                 # no entry of the list names it
        self.assertEqual([i['code'] for i in _geometry(model)[0]], ['UNREFERENCED_TEMPLATE'])

    def test_what_the_note_on_a_floor_of_no_storey_asks_for_can_be_done(self):
        """Each thing the note tells him to ask for, asked in a written edit: the note is gone after it. The deletion
        it advised could not be written in a reply, and he paid for an edit that was refused (26 Dec 2026)."""
        import json
        from unittest.mock import patch
        import acs_understand as U
        def spare(filled):
            model = U.validate(house())
            model['floors']['old'] = {'rooms': [room('old_a', 'family_living', [0, 0, 4, 4], name='المجلس الشتوي')] if filled else []}
            return model
        told = lambda model: [i['message'] for i in _geometry(model)[0] if i['code'] in ('UNREFERENCED_TEMPLATE', 'EMPTY_TEMPLATE')]
        def edit(model, asked, reply):
            seen = []
            with patch.object(U, 'call_llm', side_effect=lambda prompt, **k: seen.append(prompt) or json.dumps(reply, ensure_ascii=False)):
                out = U.apply_notes(copy.deepcopy(model), [{'text': asked}])
            self.assertIn('{"floor": "<template>"}', seen[0], 'the reply is told how')
            return out
        gone = {'removed': [{'floor': 'old'}]}
        for filled, asked, word, reply in (
                (True, 'احذف مخطط الدور الذي فيه المجلس الشتوي', 'يُحذف', gone), (False, 'احذف مخطط الدور الفارغ', 'حذفه', gone),
                (True, 'اجعله للدور الثاني', 'يُجعل لدور تسمّيه', {'edit': {'levels': [
                    {'id': 'L2', 'index': 2, 'name': 'الدور الثاني', 'template': 'old'}]}})):
            with self.subTest(asked=asked):
                model = spare(filled)
                self.assertIn(word, told(model)[0])
                out = edit(model, asked, reply)
                self.assertEqual(told(out), [])
                self.assertEqual([l['template'] for l in out['levels']], [l['template'] for l in model['levels']] + (['old'] if reply is not gone else []))


class ARefusedEditSaysWhatStoppedIt(unittest.TestCase):
    """A written edit refused for a stair was told «غرف متداخلة» and «جرّب أبعادًا أخرى», after it was paid for."""

    def refused(self, change):
        from types import SimpleNamespace
        from acs_plan_projection import project
        model = with_default_stairs(house())[0]
        change(model)
        with self.assertRaises(PlanError) as caught:
            project(SimpleNamespace(model=model), 0)
        self.assertEqual(caught.exception.code, 'INVALID_GEOMETRY')
        return caught.exception

    def left_behind(self, model):
        model['levels'][1]['elevation'] = 4.0                   # the storey went up and its stair did not

    def crossed(self, model):
        rooms(model, 'upper')['land']['rect'][2] += 1

    def test_the_reason_names_the_storey_and_what_to_do(self):
        for change, words in ((self.left_behind, ('الدرج المرسوم في الدور الأرضي', 'أن يُرسم من جديد')),
                              (self.crossed, ('في الدور الأول: يتداخل مع «', 'صغّره')),
                              (lambda m: m['meta']['acs_stairs'].update(generated_connections=5), ('لا يطابق أدواره', 'من جديد'))):
            said = str(self.refused(change))
            for word in words:
                self.assertIn(word, said)
            self.assertNotRegex(said, r'أبعاد[ًا]* أخرى|[A-Za-z\[]')

    def test_a_direct_command_and_the_job_of_a_paid_edit_say_it(self):
        import asyncio
        import acs_failure_words as W
        import acs_plan_http as DIRECT
        import acs_workspace_http as H
        stopped = self.refused(self.left_behind)
        self.assertEqual(DIRECT.plan_error_message(stopped.code, str(stopped)), str(stopped))
        self.assertIn('STAIR_CONNECTION_STALE', DIRECT._english_detail(stopped), 'the operator reads the code')
        row = {'id': 'j', 'state': 'RUNNING', 'expected_head': 'r', 'resume_command': {'action': 'chat_edit'}}

        class Store:
            def _request(self, method, path, payload=None, **kwargs):
                row.update(payload)

        def chat(*args, on_progress=None):
            on_progress({'phase': 'UNDERSTANDING', 'provider_calls': 1})
            raise stopped
        with mock.patch.object(H.SERVICE, 'chat_and_save', side_effect=chat):
            asyncio.run(H.WorkspaceMiddleware(None)._finish(Store(), 'p', 'a', {'action': 'chat_edit', 'job_id': 'j'}))
        self.assertEqual((row['error_code'], row['checkpoint']), ('INVALID_GEOMETRY', {'kind': 'geometry_refused', 'reason': stopped.reason}))
        listed = {'id': 'j', 'state': 'FAILED', 'error_code': row['error_code'], 'expected_head': 'r', 'provider_calls': 1, 'action': 'chat_edit',
                  'checkpoint_kind': row['checkpoint']['kind'], 'unchanged_reason': row['checkpoint']['reason']}

        class Listing:
            def _request(self, *args, **kwargs):
                return [listed]
        for job in (H._job_view(row)['job'], H._last_failed_job(Listing(), 'p', 'a', 'r')):     # at once, and on another device
            self.assertTrue(job['error_message'].startswith('لم يُطبّق التعديل: ' + stopped.reason + ' نسختك كما هي.'), job['error_message'])
            self.assertNotIn('متداخلة', job['error_message'])
        self.assertIn('غرف متداخلة', W.reason(dict(row, checkpoint=None)), 'a job of before keeps the code alone')

    def test_no_table_tells_him_to_try_other_sizes_for_every_refusal(self):
        from acs_plan_http import PLAN_ERROR_ARABIC
        page = (ROOT / 'public/app/ui/connected-workspace.mjs').read_text(encoding='utf-8')
        self.assertNotIn('أبعادًا أخرى', PLAN_ERROR_ARABIC['INVALID_GEOMETRY'])
        self.assertIn("INVALID_GEOMETRY:'%s'" % PLAN_ERROR_ARABIC['INVALID_GEOMETRY'], page)


class EveryCodeHasATitle(unittest.TestCase):
    """The page shows a note under its code's title: with none it read «ملاحظة تحتاج المراجعة»."""

    def test_each_code_that_can_stop_an_approval_has_one_title(self):
        pages = {path: path.read_text(encoding='utf-8') for path in sorted((ROOT / 'public' / 'app').rglob('*.mjs'))}
        for module in ('acs_validate', 'acs_plan_bridge', 'acs_plan_integrity', 'acs_residential_access', 'acs_door_junction',
                       'acs_life_safety', 'acs_plot_rules', 'acs_plan_review', 'warehouse_planning'):
            source = (ROOT / (module + '.py')).read_text(encoding='utf-8')
            codes = set(re.findall(r"""["']code["']\s*:\s*["']([A-Z][A-Z0-9_]+)["']""", source)) \
                | set(re.findall(r"CODE = '([A-Z_]+)'", source, re.M)) \
                | set(re.findall(r'''\b(?:issue|finding|_note)\(["']([A-Z_]+)["']''', source))
            codes -= set(re.findall(r"'acs_stage_diagnostics', \[\]\)\.append\(\s*\{'code': '([A-Z_]+)'", source))   # a record, no note
            self.assertTrue(codes, module)
            for code in (c for c in codes if '_EDIT_' not in c):     # an edit's refusal has its own words
                with self.subTest(module=module, code=code):
                    self.assertTrue([p for p, text in pages.items() if re.search(r"\b%s ?: ?'[^']*[\u0600-\u06ff]" % code, text)])

    def test_a_title_names_no_storey(self):
        """26 Dec 2026: «لا باب خارجي في الدور الأرضي» stood over a note about «التسوية», and «لا دورة مياه للضيوف في
        الدور الأرضي» over one about «الدور الأول»: the storey is the note's to name, by the name it has in the plan."""
        named = []
        for path in sorted((ROOT / 'public' / 'app').rglob('*.mjs')):
            titles = re.findall(r"\b([A-Z][A-Z0-9]*_[A-Z0-9_]+) ?: ?'([^']*[\u0600-\u06ff][^']*)'", path.read_text(encoding='utf-8'))
            named += [(path.name, code, title) for code, title in titles if re.search('الدور (?:ال)?(?:أرضي|أول|ثاني|ثالث)', title)]
        # The healthcare layout's own rule is about the ground floor itself, and its note says so.
        self.assertEqual([n for n in named if n[1] != 'HC_ENTRANCE_NOT_GROUND'], [])

    def test_a_warehouse_s_notes_reach_the_page_under_their_titles(self):
        """26 Dec 2026: «لا يوجد في المستودع باب للأفراد» was shown as «ملاحظة تحتاج المراجعة»."""
        source = (ROOT / 'warehouse_planning.py').read_text(encoding='utf-8')
        words = (ROOT / 'public/app/ui/review-words.mjs').read_text(encoding='utf-8')
        table = words[words.index('WAREHOUSE_ISSUE_NAMES={'):]
        titles = re.findall(r"(WAREHOUSE_[A-Z_]+):'([^']+)'", table[:table.index('};')])
        self.assertEqual(len({title for _, title in titles}), len(titles), 'no two notes share a title')
        self.assertLessEqual({code for code, _ in titles}, set(re.findall('WAREHOUSE_[A-Z_]+', source)))
        self.assertIn('Object.assign(issueNames, PLOT_ISSUE_NAMES, TYPE_ISSUE_NAMES, WAREHOUSE_ISSUE_NAMES)',
                      (ROOT / 'public/app/ui/plot-rules.mjs').read_text(encoding='utf-8'))

    def test_the_tables_the_review_merges_do_not_overwrite_each_other(self):
        app = ROOT / 'public' / 'app'
        seen = {}
        for name in ('core/residential-program.mjs', 'core/plot-rules.mjs', 'ui/review-words.mjs'):
            for code in set(re.findall(r"^ +([A-Z][A-Z0-9_]+): ?'[^']*[\u0600-\u06ff]", (app / name).read_text(encoding='utf-8'), re.M)):
                self.assertNotIn(code, seen, name)
                seen[code] = name


if __name__ == '__main__':
    unittest.main()
