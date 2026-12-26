"""A written edit that adds or removes a storey leaves every other storey where it stood.

Audit of 25 December 2026: a villa over a basement was asked for one more storey. The saved
version had its basement above the ground: the count of the storeys refused a number below
zero and gave the basement the next free one. A removed storey left the ones above it in the
air. The storeys are counted again in one place now (acs_edit_changes.restack), whichever
way the reply was written, and a storey below the ground keeps its number everywhere.

26 December 2026: every test above drew its own stair rooms, and ACS draws the stairs of a quick
plan itself (acs_stairs.with_default_stairs). Such a stair kept the storeys it was drawn for, so
the same edits were refused after they were paid for: 34 of 34 on nine villas, 21 of 21 on three
saved plans. The stairs are drawn again for the storeys in one place too (acs_stairs.redraw_stairs).

Offline: a stand-in for the provider, temporary stores, no network.
Run: PYTHONPATH=.:tests/remediation python3 tests/remediation/test_edit_keeps_storeys.py
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
import acs_edit_changes as C  # noqa: E402
import acs_plan_chunks as PC  # noqa: E402
import acs_stairs as ST  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from test_chat_edit_launch import ACTOR, JOB, PROJECT  # noqa: E402

NOTE = [{'text': 'عدّل عدد أدوار الفيلا'}]


def room(rid, role, rect, *doors, name, windows=(), **more):
    put = lambda items, kind: [{'id': '%s_%s%d' % (rid, kind, i), 'edge': e, 'offset': o, 'width': w, 'height': h, **k}
                               for i, (e, o, w, h, k) in enumerate(items)]
    return dict({'id': rid, 'role': role, 'name': name, 'rect': list(rect), 'walls': 'all', 'points': [],
                 'doors': put([(e, o, 1.0, 2.1, {'material': 'wood'}) for e, o in doors], 'd'),
                 'windows': put([(e, o, 1.4, 1.4, {'sill': .9}) for e, o in windows], 'w')}, **more)


def upstairs(tag):
    return [room(tag + '_land', 'corridor', [5, 0, 3, 4], ('W', 2), ('E', 2), ('S', 1.5), name='الموزع', windows=[('N', 1.5)]),
            room(tag + '_bed1', 'bedroom', [0, 0, 5, 9.5], ('E', 2), name='غرفة النوم', windows=[('W', 4)]),
            room(tag + '_bed2', 'bedroom', [8, 0, 4, 5.5], ('W', 2), ('S', 2), name='غرفة الأطفال', windows=[('E', 2)]),
            room(tag + '_bath', 'bathroom', [8, 5.5, 4, 4], ('N', 2), name='الحمام', windows=[('E', 2)]),
            room(tag + '_stair', 'stairs', [5, 4, 3, 5.5], ('N', 1.5), name='الدرج', core_id='s1')]


def villa(storeys=2, basement=True, heights=True):
    """A villa of ``storeys`` storeys, over a basement hall for its stores."""
    ground = [room('hall', 'entrance', [5, 0, 3, 4], ('N', 1.5), ('W', 2), ('E', 2), ('S', 1.5), name='المدخل'),
              room('living', 'living', [0, 0, 5, 9.5], ('E', 2), name='الصالة', windows=[('W', 4)]),
              room('kitchen', 'kitchen', [8, 0, 4, 5.5], ('W', 2), ('S', 2), name='المطبخ', windows=[('E', 2)]),
              room('wc', 'bathroom', [8, 5.5, 4, 4], ('N', 2), name='الحمام', windows=[('E', 2)]),
              room('stair_g', 'stairs', [5, 4, 3, 5.5], ('N', 1.5), name='الدرج', core_id='s1')]
    below = [room('store', 'storage', [0, 0, 5, 9.5], ('E', 4.7), name='مستودع القبو'),
             room('stair_b', 'stairs', [5, 4, 3, 5.5], ('W', .7), name='الدرج', core_id='s1')]
    listed = ([(-1, 'below', 'القبو', below)] if basement else []) + [(0, 'ground', 'الدور الأرضي', ground)]
    names = ('الدور الأول', 'الدور الثاني', 'الدور الثالث')
    listed += [(n, 'up%d' % n, names[n - 1], upstairs('u%d' % n)) for n in range(1, storeys)]
    levels = [dict({'id': 'L%d' % n, 'index': n, 'template': t, 'name': name}, **({'elevation': round(3.2 * n, 2)} if heights else {}))
              for n, t, name, _ in listed]
    return {'meta': {'type': 'villa', 'assumptions': []}, 'site': {'w': 20, 'd': 22, 'streets': ['N']},
            'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': 0.2, 'levels': levels,
            'floors': {t: {'rooms': rooms} for _, t, _, rooms in listed}}


def edited(plan, reply):
    """``plan`` after the written edit the provider answers with ``reply`` (changes, or a function of the whole plan)."""
    from test_chat_edit_launch import provider
    answer = provider(reply) if callable(reply) else lambda *a, **k: json.dumps(reply, ensure_ascii=False)
    with patch.object(U, 'call_llm', side_effect=answer):
        return U.apply_notes(plan, NOTE)


def stack(plan):
    return [(lv['id'], lv['index'], lv.get('elevation')) for lv in sorted(plan['levels'], key=lambda lv: lv['index'])]


def another(n, template='up1', **more):
    """A new storey drawn like ``template``: its rooms, and the level that uses them."""
    rooms = copy.deepcopy(next(f['rooms'] for t, f in villa()['floors'].items() if t == template))
    for r in rooms:
        r['id'] = 'new_' + r['id']
        for op in r['doors'] + r['windows']:
            op['id'] = 'new_' + op['id']
    return {'edit': {'levels': [dict({'id': 'LN', 'index': n, 'template': 'new', 'name': 'الدور الجديد'}, **more)],
                     'floors': {'new': {'rooms': rooms}}}}


class Counted(unittest.TestCase):
    """The numbers alone (acs_plan_chunks.normalise_levels): a storey under the ground is one."""

    def test_a_number_below_zero_is_a_basement_and_is_kept(self):
        levels = villa(3)['levels']
        out, issues = PC.normalise_levels(copy.deepcopy(levels))
        self.assertEqual([(lv['id'], lv['index']) for lv in out], [(lv['id'], lv['index']) for lv in levels])
        self.assertEqual(issues, [])

    def test_storeys_told_by_their_height_alone_put_the_basement_below(self):
        levels = [{k: v for k, v in lv.items() if k != 'index'} for lv in reversed(villa(2)['levels'])]
        out, _ = PC.normalise_levels(levels)
        self.assertEqual([(lv['id'], lv['index']) for lv in out], [('L-1', -1), ('L0', 0), ('L1', 1)])


class Restack(unittest.TestCase):
    def test_a_storey_added_on_top_leaves_the_basement_below(self):
        out = edited(villa(2), another(2, elevation=6.4))
        self.assertEqual(stack(out), [('L-1', -1, -3.2), ('L0', 0, 0), ('L1', 1, 3.2), ('LN', 2, 6.4)])
        self.assertEqual(out['floors']['below'], U.validate(villa(2))['floors']['below'])

    def test_a_storey_put_between_two_lifts_the_ones_above(self):
        for told in ({'elevation': 3.2}, {}):
            out = edited(villa(3), another(1, **told))
            self.assertEqual(stack(out), [('L-1', -1, -3.2), ('L0', 0, 0), ('LN', 1, 3.2), ('L1', 2, 6.4), ('L2', 3, 9.6)], told)

    def test_a_storey_removed_brings_down_the_ones_above(self):
        out = edited(villa(4), {'removed': [{'level': 'L1'}]})
        self.assertEqual(stack(out), [('L-1', -1, -3.2), ('L0', 0, 0), ('L2', 1, 3.2), ('L3', 2, 6.4)])
        self.assertNotIn('up1', out['floors'])

    def test_a_basement_added_or_removed_leaves_the_ground_storey_on_the_ground(self):
        out = edited(villa(2, basement=False), another(-1, 'below', elevation=-3.2))
        self.assertEqual(stack(out), [('LN', -1, -3.2), ('L0', 0, 0), ('L1', 1, 3.2)])
        out = edited(villa(2), {'removed': [{'level': 'L-1'}]})
        self.assertEqual(stack(out), [('L0', 0, 0), ('L1', 1, 3.2)])

    def test_a_basement_the_reply_numbers_zero_goes_under_the_ground(self):
        """2026-12-26: by its name alone, or by its height, it took the ground's number and lifted the
        villa 3.2 m; the edit then ended in an English error."""
        for n in (0, 1, 2, 3):
            for told in ({'name': 'القبو'}, {'kind': 'basement'}, {'name': 'بدروم', 'elevation': -3.2}):
                out = edited(villa(2, basement=False), another(n, 'below', **told))
                self.assertEqual(stack(out), [('LN', -1, -3.2), ('L0', 0, 0), ('L1', 1, 3.2)], (n, told))

    def test_a_second_basement_goes_under_the_first(self):
        for n in (-1, -2):
            out = edited(villa(2), another(n, 'below', elevation=-6.4))
            self.assertEqual(stack(out), [('LN', -2, -6.4), ('L-1', -1, -3.2), ('L0', 0, 0), ('L1', 1, 3.2)], n)

    def test_a_house_entered_from_the_storey_under_its_ground_floor_stays_on_its_street(self):
        """The last look, 26 December 2026: the storeys were counted from the name «الدور الأرضي», so a house entered
        from «التسوية» stood 3.2 m over its yard once that storey was removed, and sank 6.4 m when one was added."""
        import acs_residential_access as A
        door = {'id': 'u1_land_d9', 'edge': 'N', 'offset': 1.5, 'width': 1.2, 'height': 2.1, 'material': 'wood'}
        opened = lambda t, tag: {'floors': {t: {'rooms': [{'id': tag + '_land', 'doors': upstairs(tag)[0]['doors'] + [dict(door)]}]}}}
        for low in ('التسوية', 'المواقف', 'الدور النصف أرضي', 'الديوانية'):
            for own in (False, True):
                plan = villa(3, basement=False)
                for level, name in zip(plan['levels'], (low, 'الدور الأرضي', 'الدور الأول')):
                    level['name'] = name
                plan = own_stairs(plan) if own else plan
                for name, reply, left in (
                        ('the lowest removed, a door given to the next', {'removed': [{'level': 'L0'}], 'edit': opened('up1', 'u1')}, ['L1', 'L2']),
                        ('its ground floor removed', {'removed': [{'level': 'L1'}]}, ['L0', 'L2']),
                        ('the top removed', {'removed': [{'level': 'L2'}]}, ['L0', 'L1']),
                        ('one between', another(1, name='دور الضيوف', elevation=3.2), ['L0', 'LN', 'L1', 'L2']),
                        ('one on top', another(3, name='الدور الثاني', elevation=9.6), ['L0', 'L1', 'L2', 'LN'])):
                    with self.subTest(low=low, own_stairs=own, edit=name):
                        out = edited(plan, reply)
                        self.assertEqual([(i, n, round(z, 2)) for i, n, z in stack(out)], [(i, n, round(3.2 * n, 2)) for n, i in enumerate(left)])
                        self.assertEqual((A.entry_findings(out), A.street_storey(out)), ([], 0))

    def test_a_ground_floor_renamed_under_the_street_stays_where_it_is(self):
        """«الدور الأرضي (تحت مستوى الشارع الخلفي)»: the new name alone put the house 3.2 m lower, and the paid edit
        was refused for a house with no way in."""
        import acs_residential_access as A
        for name in ('الدور الأرضي (تحت مستوى الشارع الخلفي)', 'الدور الأرضي تحت الشارع بنصف متر', 'الدور الأرضي (تحت مستوى الشارع بمتر)'):
            for plan in (villa(2, basement=False), own_stairs(villa(2, basement=False)), villa(2)):
                with self.subTest(name=name, storeys=len(plan['levels'])):
                    out = edited(plan, {'edit': {'levels': [{'id': 'L0', 'name': name}]}})
                    self.assertEqual(stack(out), stack(plan))
                    self.assertEqual((A.entry_findings(out), A.street_storey(out)), ([], 0))

    def test_storeys_of_other_heights_keep_them(self):
        plan = villa(3)
        for lv, z in zip(plan['levels'], (-4, 0, 4.5, 7.7)):
            lv['elevation'] = z
        self.assertEqual(stack(edited(plan, {'removed': [{'level': 'L1'}]})), [('L-1', -1, -4), ('L0', 0, 0), ('L2', 1, 4.5)])
        self.assertEqual(stack(edited(plan, another(3, elevation=10.9)))[-2:], [('L2', 2, 7.7), ('LN', 3, 10.9)])

    def test_storeys_without_heights_are_counted_and_given_none(self):
        out = edited(villa(3, heights=False), {'removed': [{'level': 'L1'}]})
        self.assertEqual(stack(out), [('L-1', -1, None), ('L0', 0, None), ('L2', 1, None)])

    def test_two_storeys_added_one_with_its_height_and_one_without(self):
        """26 December 2026: the reply was paid for and lost to an error inside (KeyError 'elevation')."""
        before = villa()
        for order in ((None, 9.6), (9.6, None)):
            plan = copy.deepcopy(before)
            for n, z in zip((2, 3), order):
                plan["floors"]["up%d" % n] = {"rooms": upstairs("u%d" % n)}
                plan["levels"].append(dict({"id": "L%d" % n, "index": n, "template": "up%d" % n, "name": "الدور الجديد"},
                                           **({} if z is None else {"elevation": z})))
            with self.subTest(order=order):
                levels = C.restack(before, plan)["levels"]
                self.assertEqual(sorted((lv["index"], lv["elevation"]) for lv in levels),
                                 [(-1, -3.2), (0, 0.0), (1, 3.2), (2, 6.4), (3, 9.6)])

    def test_a_reply_that_writes_the_whole_plan_is_counted_the_same(self):
        def without_the_first(building):
            building['levels'] = [lv for lv in building['levels'] if lv['id'] != 'L1']
            building['floors'].pop('up1')
        self.assertEqual(stack(edited(villa(3), without_the_first)), [('L-1', -1, -3.2), ('L0', 0, 0), ('L2', 1, 3.2)])

    def test_the_roof_stays_on_top(self):
        import acs_roof
        plan = acs_roof.with_default_roof(villa(2))[0]
        out = edited(plan, another(2, elevation=6.4))
        self.assertEqual([lv.get('kind') for lv in sorted(out['levels'], key=lambda lv: lv['index'])], [None] * 4 + ['roof'])
        self.assertEqual([lv['index'] for lv in out['levels']], sorted(lv['index'] for lv in out['levels']))

    def test_a_name_that_counts_its_storey_counts_it_anew(self):
        """«احذف الدور الأول» left a house of «الدور الأرضي» and «الدور الثاني» (26 Dec 2026)."""
        for names, left in ((("الدور الأول", "الدور الثاني"), "الدور الأول"), (("الأول", "الثاني"), "الأول"),
                            (("الطابق الأول", "الطابق الثاني (إداري)"), "الطابق الأول (إداري)"), (("دور أول", "دور ثاني"), "دور أول"),
                            (("دور 1", "دور 2"), "دور 1"), (("الدور ١", "الدور ٢ (إداري)"), "الدور ١ (إداري)"), (("الدور الأول", "الملحق العلوي"), "الملحق العلوي"),
                            (("الميزانين", "الدور الأول"), "الدور الأول")):
            for written in (False, True):
                with self.subTest(names=names, the_reply_counted_them_itself=written):
                    plan = villa(3)
                    for level in plan['levels']:
                        level['name'] = {1: names[0], 2: names[1]}.get(level['index'], level['name'])
                    reply = {'removed': [{'level': 'L1'}]}
                    if written:
                        reply['edit'] = {'levels': [{'id': 'L2', 'index': 1, 'elevation': 3.2}]}
                    self.assertEqual([(l['index'], l['name']) for l in edited(plan, reply)['levels']],
                                     [(-1, 'القبو'), (0, 'الدور الأرضي'), (1, left)])
        from acs_storey_names import recount
        self.assertEqual(recount([('الدور ١١', 11, 10), ('الدور ١٠', 10, 9), ('طابق ۲', 2, 3), ('الدور ٢١', 2, 1)]),
                         ['الدور ١٠', 'الدور ٩', 'طابق ۳', 'الدور ٢٠'])
        for names in (('الدور الجديد', 'الدور الثاني'), ('الميزانين', 'الدور الأول')):
            with self.subTest(added=names[0]):
                self.assertEqual([l['name'] for l in edited(villa(2), another(1, name=names[0]))['levels']], ['القبو', 'الدور الأرضي', *names])
        self.assertEqual(edited(villa(3), {'removed': [{'level': 'L1'}], 'edit': {'levels': [{'id': 'L2', 'name': 'جناح الضيوف'}]}})['levels'][-1]['name'], 'جناح الضيوف')
        # No number counts the ground floor: a short name stays as it was written.
        self.assertEqual(recount([('الدور الأول', 1, 0), ('الأول', 1, 0), ('الدور ١', 1, 0), ('الدور الثاني', 2, 1)]),
                         ['الدور الأرضي', 'الأول', 'الدور ١', 'الدور الأول'])

    def test_an_edit_that_leaves_the_storeys_changes_no_number(self):
        plan = villa(2)
        plan['levels'] = [lv for lv in plan['levels'] if lv['index'] != 0]     # numbers the owner's file came with
        plan['floors'].pop('ground')
        out = edited(plan, {'edit': {'levels': [{'id': 'L1', 'name': 'دور النوم'}]}})
        self.assertEqual(stack(out), [('L-1', -1, -3.2), ('L1', 1, 3.2)])
        self.assertIs(C.restack(plan, plan), plan)


def basement():
    """A basement whose stair stands under the villa's own, its door in the same wall."""
    reply = another(-1, 'below', elevation=-3.2, name='القبو')
    rooms = reply['edit']['floors']['new']['rooms']
    rooms[0]['doors'][0]['offset'] = 2
    rooms[1]['doors'][0].update(edge='N', offset=1.5)
    rooms.append(room('new_lobby', 'corridor', [5, 0, 3, 4], ('W', 2), ('S', 1.5), name='موزع القبو'))
    return reply


def parking(*more):
    """A basement for cars, entered by a ramp of its own."""
    return {'edit': {'levels': [{'id': 'LB', 'index': -1, 'template': 'cars', 'name': 'القبو', 'elevation': -3.2}],
                     'floors': {'cars': {'rooms': [room('cars', 'parking', [0, 0, 5, 9.5], ('N', 2.5), name='مواقف القبو'), *more]}}}}


def own_stairs(plan):
    """``plan`` with the stairs ACS draws itself, as the quick generator saves it."""
    out = ST.with_default_stairs(U.validate(copy.deepcopy(plan)))[0]
    assert out['meta']['acs_stairs']['generated_connections'] == len(plan['levels']) - 1, out['meta']['acs_stairs']
    return out


def from_its_rooms(plan):
    """``plan`` as the version customers used before saved it: its stair rooms name no core, ACS drew no stair, and the
    sheets show the one each stair room holds."""
    out = U.validate(copy.deepcopy(plan))
    for f in out['floors'].values():
        for r in f['rooms']:
            r.pop('core_id', None)
    first = next(r['id'] for r in out['floors'][out['levels'][0]['template']]['rooms'] if r['role'] == 'stairs')
    out['meta']['acs_stairs'] = {
        'schema': ST.SCHEMA, 'source': 'system_default', 'generated_connections': 0, 'physical_traversal': 'NOT_VERIFIED',
        'unsupported': [{'core_id': None, 'room_id': first, 'code': 'STAIR_CORE_ID_NOT_SPECIFIED'}],
        'not_verified': ['structure', 'guards', 'headroom', 'accessibility', 'fire escape', 'code compliance']}
    ST.validate_stair_report(out)
    return out


def two_stairs(plan):
    """``plan`` (a plan, or a reply that adds storeys) with a second stair room beside the first, on every floor."""
    for t, f in plan.get('edit', plan)['floors'].items():
        f['rooms'].append(room(t + '_service', 'stairs', [14, 4, 3, 5.5], ('N', 1.5), name='درج الخدمة', core_id='s2'))
    return plan


def shared_floor():
    """A saved plan of three storeys drawn from one floor, its stairs drawn by ACS (a test fixture)."""
    return json.loads((HERE / 'fixtures/notes_job/job_1b21c5d2.json').read_text(encoding='utf-8'))['model']


def stairs(plan, own=True):
    """[(from storey, its height, to storey, its height)] of the stairs drawn as objects, ACS's own or the others."""
    return sorted((s['source_level_index'], s['source_elevation_m'], s['target_level_index'], s['target_elevation_m'])
                  for f in plan['floors'].values() for r in f['rooms'] for o in r.get('objects') or []
                  if o.get('form') == 'u_return' and (o.get('stair_provenance', {}).get('source') == 'system_default') == own
                  for s in [o['stair']])


def said(plan):
    return [a for a in plan['meta'].get('assumptions') or [] if a.startswith(ST.EDIT_LEAD)]


def widths(plan):
    """[(from storey, clear width of its flights)] of ACS's own stairs."""
    return sorted((o['stair']['source_level_index'], o['stair']['flight_width_m']) for f in plan['floors'].values() for r in f['rooms']
                  for o in r.get('objects') or [] if ST._own_stair(o))


def on_the_sheets(plan):
    """{storey: (what its stair is drawn from, its clear width)} of the stairs that go up on the sheets."""
    from acs_plan_drafting import drawn_room_stairs
    return {level['index']: (item['basis'], item['flight_width_m']) for level, _, item, _ in drawn_room_stairs(plan)
            if item and item['connects']['above'] is not None}


def drawn_by_the_reply(reply, h=3.2, flight=1.2):
    """``reply`` with a stair of its own in the stair room it adds, unmarked: the quick generator's prompt gives the form."""
    level, = reply['edit']['levels']
    stair = next(r for r in reply['edit']['floors'][level['template']]['rooms'] if r['role'] == 'stairs')
    stair['objects'] = [{'id': 'st_new', 'kind': 'stairs', 'form': 'u_return', 'x': 1.5, 'z': 2.65, 'y': 0, 'w': 2 * flight + .1, 'd': 5.1,
                         'h': h, 'rot': 0, 'count': 1, 'pitch': 1, 'dir': 'x', 'stair': {
                             'schema': 'acs.stair/1', 'source_level_index': level['index'], 'target_level_index': level['index'] + 1,
                             'source_elevation_m': level['elevation'], 'target_elevation_m': round(level['elevation'] + h, 2),
                             'flight_width_m': flight, 'gap_m': .1, 'tread_m': .3, 'risers_per_flight': 10, 'entry_landing_m': 1.2,
                             'mid_landing_m': 1.2, 'landing_thickness_m': .15}}]
    return reply


def resized(plan, *more, floor='ground', rid='stair_g', **sizes):
    """The reply that gives ACS's stair of one room other measures (None: takes it out), with what ``more`` changes."""
    old = next(o for r in plan['floors'][floor]['rooms'] if r['id'] == rid for o in r['objects'] if ST._own_stair(o))
    new = copy.deepcopy(old)
    s = new['stair']
    s.update({k: v for k, v in sizes.items() if v is not None})
    new.update(w=round(2 * s['flight_width_m'] + s['gap_m'], 6),
               d=round(s['entry_landing_m'] + (s['risers_per_flight'] - 1) * s['tread_m'] + s['mid_landing_m'], 6))
    reply = {'edit': {'floors': {floor: {'rooms': [{'id': rid, 'objects': [] if None in sizes.values() else [new]}]}}}}
    for other in more:
        reply['edit']['levels'] = [*reply['edit'].get('levels', []), *other['edit'].get('levels', [])]
        for t, f in other['edit']['floors'].items():
            reply['edit']['floors'].setdefault(t, {'rooms': []})['rooms'].extend(f['rooms'])
    return reply


class StairsAcsDrew(unittest.TestCase):
    """The stairs ACS drew itself are drawn again for the storeys an edit leaves (acs_stairs.redraw_stairs)."""
    WIDER = 'الدرج الصاعد من الدور الأرضي ومن الدور الأول كان بعرض 0.90 م، ورُسم بعرض 1.20 م لأنه كان أضيق مما نرسمه من أنفسنا.'

    def joined(self, plan, notes=()):
        """Every storey has ACS's stair to the next one, at the numbers and heights the storeys have now."""
        rows = [(lv['index'], z) for lv, z in ST._levels(plan)]
        self.assertEqual(stairs(plan), [a + b for a, b in zip(rows, rows[1:])])
        ST.validate_stair_report(plan)
        self.assertEqual(plan['meta']['acs_stairs']['generated_connections'], len(rows) - 1)
        self.assertEqual(said(plan), [ST.EDIT_LEAD + note for note in notes])
        return [n for n, _ in rows]

    def test_each_edit_of_the_storeys_leaves_a_stair_between_every_two(self):
        import acs_roof
        whole = lambda at: lambda b: (b.update(levels=[lv for lv in b['levels'] if lv['index'] != at]),
                                      b['floors'].pop('up%d' % at if at else 'ground'))
        for roofed in (False, True):
            for n in (2, 3, 4):
                plan = own_stairs(villa(n, basement=False))
                if roofed:
                    plan = acs_roof.with_default_roof(plan)[0]
                for name, reply, left in [
                        ('one on top', another(n, elevation=round(3.2 * n, 2)), range(n + 1)),
                        ('one between', another(1, elevation=3.2), range(n + 1)),
                        ('one between, told by its number', another(1), range(n + 1)),
                        ('a basement', basement(), range(-1, n))] + [
                        (kind + ' without storey %d' % at, reply, range(n - 1)) for at in range(n) if n > 2
                        for kind, reply in (('changes', {'removed': [{'level': 'L%d' % at}]}), ('whole plan', whole(at)))]:
                    with self.subTest(storeys=n, roof=roofed, edit=name):
                        out = edited(plan, reply)
                        self.assertEqual(self.joined(out), list(left))
                        self.assertEqual([k for k in plan['meta'] if k not in out['meta']], [])

    def test_a_basement_saved_as_storey_two_is_put_under_the_ground_with_its_stair(self):
        """A plan saved before the storeys were counted: its stair said «2 to 0», and the count moved the storey alone."""
        plan = own_stairs(edited(villa(2, basement=False), basement()))
        for lv in plan['levels']:
            if lv['index'] == -1:
                lv['index'] = 2
        for f in plan['floors'].values():
            for r in f['rooms']:
                for o in r.get('objects') or []:
                    if o['stair']['source_level_index'] == -1:
                        o['stair']['source_level_index'] = 2
        reply = another(3, elevation=6.4)
        reply['edit']['levels'][0]['id'] = 'LT'
        reply['edit']['floors'] = {'more': reply['edit']['floors'].pop('new')}
        reply['edit']['levels'][0]['template'] = 'more'
        self.assertEqual(self.joined(edited(plan, reply)), [-1, 0, 1, 2])

    def test_storeys_drawn_from_one_floor(self):
        plan = shared_floor()
        first, second = 'residential_2__stairs_1', 'residential_2__stairs_2'
        for level, left in (('L0', [first, second]), ('L1', ['residential_2', second]), ('L2', ['residential_2', first])):
            out = edited(plan, {'removed': [{'level': level}]})
            self.assertEqual(self.joined(out), [0, 1])
            self.assertEqual([lv['template'] for lv in out['levels'] if lv.get('kind') != 'roof'], left)
            ST.template_scope_aliases(out)

        def between(b):
            b['floors']['more'] = copy.deepcopy(b['floors'][first])
            for i, r in enumerate(b['floors']['more']['rooms']):
                r.update(id='more_%d' % i, objects=[], **{k: [dict(o, id='more_%d_%s%d' % (i, k, j)) for j, o in enumerate(r.get(k) or [])]
                                                         for k in ('doors', 'windows')})
            for lv in b['levels']:
                lv['index'] += lv['index'] > 1
            b['levels'].append({'id': 'LM', 'index': 2, 'template': 'more', 'name': 'الدور الجديد'})
        out = edited(plan, between)
        self.assertEqual(self.joined(out, [self.WIDER]), [0, 1, 2, 3])
        self.assertEqual([lv['template'] for lv in out['levels']], ['residential_2', first, 'more', second, 'roof'])

    def test_one_storey_of_a_shared_floor_changed_alone(self):
        """«لوّن صالة الدور الأول» is answered with a floor of its own, as the request says, and a new room on one
        storey is no longer the floor it was copied from: both were refused after they were paid for."""
        plan, floor = shared_floor(), 'residential_2__stairs_1'
        coloured = {'copies': [{'from': floor, 'to': 'first', 'levels': [1]}],
                    'edit': {'floors': {'first': {'rooms': [{'id': 'residential_2_apartment_1_living_1', 'wall_color': '#aabbcc'}]}}}}
        divided = {'edit': {'floors': {floor: {'rooms': [
            {'id': 'residential_2_apartment_1_bedroom_2', 'rect': [0, 19.5, 4.7, 5.5]},
            room('dressing', 'dressing', [4.7, 19.5, 2, 5.5], ('W', 1), name='غرفة ملابس')]}}}}
        for name, reply in (('a floor of its own', coloured), ('one room more', divided)):
            with self.subTest(name):
                out = edited(plan, reply)
                self.assertEqual(self.joined(out), [0, 1, 2])
                ST.template_scope_aliases(out)

    def test_an_edit_that_leaves_the_storeys_changes_nothing_of_the_stairs(self):
        for plan in (own_stairs(villa(3, basement=False)), shared_floor()):
            level = plan['levels'][1]
            at = plan['floors'][level['template']]['rooms'][0]['id']
            out = edited(plan, {'edit': {'floors': {level['template']: {'rooms': [{'id': at, 'name': 'صالة العائلة'}]}}}})
            next(r for r in out['floors'][level['template']]['rooms'] if r['id'] == at)['name'] = plan['floors'][level['template']]['rooms'][0]['name']
            self.assertEqual((out['levels'], out['floors'], out['meta']['acs_stairs']), (plan['levels'], plan['floors'], plan['meta']['acs_stairs']))
            self.assertIs(ST.redraw_stairs(plan, out), out)

    def test_a_stair_room_that_takes_no_stair_is_said_with_its_storeys(self):
        plan = own_stairs(villa(2, basement=False))
        door = another(-1, 'below', elevation=-3.2, name='القبو')          # its door in another wall
        none = copy.deepcopy(door)
        none['edit']['floors']['new']['rooms'].pop()
        aside = another(2, elevation=6.4)
        aside['edit']['floors']['new']['rooms'][-1]['rect'] = [9, 4, 3, 5.5]
        for name, reply, words in (
                ('a door in another wall', door, ('باب غرفة الدرج في القبو أو في الدور الأرضي', 'بابًا واحدًا في الجدار نفسه من الدورين')),
                ('no stair room', none, ('لا يصل درج بين القبو والدور الأرضي', 'غرفة درج في الموضع نفسه')),
                ('beside the one below', aside, ('لا يصل درج بين الدور الأول والدور الجديد', 'غرفة درج في الموضع نفسه')),
                ('a storey too high', another(2, elevation=7.2), ('الارتفاع بين الدور الأول والدور الجديد', 'من 2.4 إلى 3.6 م'))):
            with self.subTest(name):
                out = edited(plan, reply)
                self.assertEqual(len(said(out)), 1, said(out))
                for word in words:
                    self.assertIn(word, said(out)[0])
                ST.validate_stair_report(out)
                # The last look, 26 Dec 2026: the next edit, of a colour or a room's name, took the note away.
                for change in ({'id': 'living', 'name': 'صالة العائلة'}, {'id': 'living', 'wall_color': '#aabbcc'}):
                    later = edited(out, {'edit': {'floors': {'ground': {'rooms': [change]}}}})
                    self.assertEqual(said(later), said(out))
                    self.assertIs(ST.redraw_stairs(out, later), later)
                self.assertEqual(said(edited(later, {'removed': [{'level': 'LN'}]})), [], 'the storey it speaks of is gone')
                again = edited(later, {'removed': [{'level': 'LN'}], 'edit': {'levels': [
                    {'id': 'LT', 'index': 2, 'template': 'up9', 'name': 'الدور الثاني', 'elevation': 6.4}], 'floors': {'up9': {'rooms': upstairs('u9')}}}})
                self.assertEqual((said(again), len(stairs(again))), ([], 2))
        roofless = edited(own_stairs(villa(2, basement=False)), aside)
        more = {'edit': {'levels': [{'id': 'LT', 'index': 3, 'template': 'up9', 'name': 'الدور الثالث'}], 'floors': {'up9': {'rooms': upstairs('u9')}}}}
        self.assertIn('لا يصل درج بين الدور الأول والدور الجديد', ' '.join(said(edited(roofless, more))), 'said anew: it still holds')

    def test_the_stairs_under_a_storey_that_takes_none_are_said_too(self):
        """An added storey ACS's stair does not reach leaves the whole core to be drawn from its rooms: the sound 1.0 m
        stair of the two storeys below was replaced, and no note said so (26 Dec 2026)."""
        from acs_plan_drafting import drawn_room_stairs
        for name, plan, reply, pairs in (
                ('a storey too high', villa(2, basement=False), another(2, elevation=7.2), 'بين الدور الأرضي والدور الأول'),
                ('a basement with its door in another wall', villa(3, basement=False), another(-1, 'below', elevation=-3.2, name='القبو'),
                 'بين الدور الأرضي والدور الأول، وبين الدور الأول والدور الثاني')):
            with self.subTest(name):
                out = edited(own_stairs(plan), reply)
                self.assertIn('أُعيد أيضًا رسم الدرج %s بقدر ما تتسع غرفته' % pairs, said(out)[0])
                self.assertEqual({item['basis'] for level, room, item, _ in drawn_room_stairs(out) if item}, {'STAIR_ROOM'})
        aside = another(2, elevation=6.4)                           # a stair room elsewhere: the stair under it stays as it was
        aside['edit']['floors']['new']['rooms'][-1]['rect'] = [9, 4, 3, 5.5]
        out = edited(own_stairs(villa(2, basement=False)), aside)
        self.assertEqual((widths(out), on_the_sheets(out)), ([(0, 1.0)], {0: ('STAIR_CONTRACT', 1.0)}))
        self.assertEqual(said(out), [ST.EDIT_LEAD + ST._STOPPED['STAIR_CORE_ALIGNMENT_CHANGED'].format(a='الدور الأول', b='الدور الجديد')])
        plan = villa(2, basement=False)                             # none of ACS's own below: nothing was replaced
        next(r for r in plan['floors']['up1']['rooms'] if r['id'] == 'u1_stair')['rect'] = [9, 4, 3, 5.5]
        plan = ST.with_default_stairs(U.validate(plan))[0]
        self.assertNotIn('أُعيد أيضًا', ' '.join(said(edited(plan, another(2, elevation=6.4)))))

    def test_the_stairs_over_a_basement_with_no_stair_room_are_kept(self):
        """The last look, 26 Dec 2026: a basement for cars, entered by its ramp, was asked for a stair room, and the
        sound stair between the two storeys over it, which nobody touched, was drawn anew at another width."""
        shape = lambda plan: [(r['id'], r['objects']) for f in plan['floors'].values() for r in f['rooms'] if r.get('objects')]
        dry = another(-1, 'below', elevation=-3.2, name='القبو')
        dry['edit']['floors']['new']['rooms'].pop()
        for name, reply, asked in (('for cars, with a ramp', parking(), 0), ('for stores', dry, 1)):
            for shared in (False, True):
                with self.subTest(basement=name, one_floor_for_every_storey=shared):
                    plan = shared_floor() if shared else own_stairs(villa(3, basement=False))
                    out = edited(plan, reply)
                    self.assertEqual((stairs(out), shape(out)), (stairs(plan), shape(plan)))
                    self.assertEqual([lv['index'] for lv in out['levels']], sorted(lv['index'] for lv in out['levels']))
                    self.assertEqual(len(said(out)), asked)
                    self.assertNotIn('أُعيد أيضًا', ' '.join(said(out)))
                    ST.validate_stair_report(out)
                    top = edited(out, {'removed': [{'level': 'L2'}]})
                    self.assertEqual((stairs(top), len(said(top))), (stairs(plan)[:1], asked))
        self.assertEqual({o['stair']['flight_width_m'] for _, rows in shape(shared_floor()) for o in rows}, {.9}, 'drawn by an older rule')
        added = edited(shared_floor(), {'edit': {'levels': [{'id': 'LT', 'index': 3, 'template': 'more', 'name': 'الدور الثالث', 'elevation': 9.6}],
                                                 'floors': {'more': {'rooms': [dict({k: v for k, v in r.items() if k != 'objects'}, id='t_' + r['id'], **{
                                                     k: [dict(o, id='t_%s_%s%d' % (r['id'], k, i)) for i, o in enumerate(r.get(k) or [])] for k in ('doors', 'windows')})
                                                     for r in shared_floor()['floors']['residential_2']['rooms']]}}}})
        self.assertEqual((self.joined(added, [self.WIDER]), {o['stair']['flight_width_m'] for _, rows in shape(added) for o in rows}), ([0, 1, 2, 3], {1.2}),
                         'a core with a stair more is drawn whole: its flights meet on landings of one depth')
        plan = own_stairs(villa(2, basement=False))
        out = edited(plan, parking(room('lobby', 'corridor', [5, 0, 3, 4], ('W', 2), name='موزع القبو')))
        given = edited(out, {'edit': {'floors': {'cars': {'rooms': [
            {'id': 'lobby', 'doors': [{'id': 'l9', 'edge': 'S', 'offset': 1.5, 'width': 1.0, 'height': 2.1, 'material': 'wood'}]},
            room('stair_b', 'stairs', [5, 4, 3, 5.5], ('N', 1.5), name='الدرج', core_id='s1')]}}}})
        self.assertEqual(self.joined(given), [-1, 0, 1], 'a stair room given to it later has its stair')

    def test_a_stair_room_put_right_later_is_given_its_stairs(self):
        """The note asks him for one stair room in both storeys; the edit that did it left them without ACS's stairs."""
        aside = another(2, elevation=6.4)
        aside['edit']['floors']['new']['rooms'][-1]['rect'] = [9, 4, 3, 5.5]
        rooms = lambda floor, *rows: {'edit': {'floors': {floor: {'rooms': list(rows)}}}}
        out = edited(own_stairs(villa(2, basement=False)), aside)
        for reply in (rooms('ground', {'id': 'living', 'name': 'صالة العائلة'}), rooms('new', {'id': 'new_u1_stair', 'rect': [9, 4, 3, 5.4]})):
            left = edited(out, reply)                               # another room, and a stair room no better: nothing moves
            self.assertEqual((stairs(left), left['meta']['acs_stairs'], said(left)), ([(0, 0.0, 1, 3.2)], out['meta']['acs_stairs'], said(out)))
            self.assertIs(ST.redraw_stairs(out, left), left)
            out = left
        self.assertEqual(self.joined(edited(out, rooms('new', {'id': 'new_u1_stair', 'rect': [5, 4, 3, 5.5]}))), [0, 1, 2])

    def test_one_edit_says_each_two_storeys_once(self):
        """The checker of this repair, 26 December 2026: «لا يصل درج بين الدور الأرضي والدور الأول … أُعيد أيضًا رسم الدرج
        بين الدور الأرضي والدور الأول», of the same two storeys, in one note."""
        higher = lambda n: {'edit': {'levels': [{'id': 'L1', 'elevation': 4.0}, {'id': 'L2', 'elevation': 7.2}][:n - 1]}}
        longer = lambda n: {'edit': {'floors': {'ground': {'rooms': [{'id': 'stair_g', 'rect': [5, 4, 3, 6]}]}}}}
        for name, reply, words, again in (('a higher ground floor', higher, 'الارتفاع بين الدور الأرضي والدور الأول', 1),
                                          ('one stair room made longer', longer, 'لم نرسم من أنفسنا درجًا بين الدور الأرضي والدور الأول', 0)):
            for storeys in (2, 3):
                with self.subTest(name, storeys=storeys):
                    out = edited(own_stairs(villa(storeys, basement=False)), reply(storeys))
                    note, = said(out)
                    self.assertIn(words, note)
                    self.assertEqual(note.count('بين الدور الأرضي والدور الأول'), 1, note)
                    self.assertEqual(note.count('أُعيد أيضًا رسم الدرج بين الدور الأول والدور الثاني بقدر'), again * (storeys - 2), note)
                    self.assertEqual(note.count('أُعيد'), again * (storeys - 2), note)
                    self.assertIn(0, on_the_sheets(out), 'the sheets draw one there: the note does not say that none is')
                    self.assertEqual(widths(out), [] if again else [(1, 1.0)][:storeys - 2], 'the stair over it stays as it was')

    def test_a_kept_note_calls_the_storeys_by_their_present_names(self):
        """The same checker: the storey was renamed «دور الضيوف», and the note went on speaking of «الدور الجديد»."""
        aside = another(2, elevation=6.4)
        aside['edit']['floors']['new']['rooms'][-1]['rect'] = [9, 4, 3, 5.5]
        named = lambda **names: {'edit': {'levels': [{'id': i, 'name': n} for i, n in names.items()]}}
        out = edited(own_stairs(villa(2, basement=False)), aside)
        first, = said(out)
        self.assertIn('بين الدور الأول والدور الجديد', first)
        for names, now in (({'LN': 'دور الضيوف'}, ('دور الضيوف', 'الدور الأول')), ({'LN': 'الدور الأول', 'L1': 'الدور الأول العائلي'}, ('الدور الأول', 'الدور الأول العائلي'))):
            with self.subTest(names=names):
                renamed = edited(out, named(**names))
                self.assertEqual(said(renamed), [first.replace('الدور الأول', '#').replace('الدور الجديد', now[0]).replace('#', now[1])])
                self.assertEqual(said(edited(renamed, {'edit': {'floors': {'ground': {'rooms': [{'id': 'living', 'wall_color': '#aabbcc'}]}}}})), said(renamed))

    def drawn(self, n, **more):
        """A villa of ``n`` storeys whose stairs the customer drew himself."""
        plan = own_stairs(villa(n, basement=False, **more))
        plan['meta'].pop('acs_stairs')
        for f in plan['floors'].values():
            for r in f['rooms']:
                for o in r.get('objects') or []:
                    o.pop('stair_provenance')
        return plan

    def test_a_stair_that_is_not_acs_s_stays_and_follows_its_storey(self):
        plan = self.drawn(3)
        shape = lambda p: sorted((o['id'], o['x'], o['z'], o['w'], o['d']) for f in p['floors'].values() for r in f['rooms'] for o in r.get('objects') or [])
        out = edited(plan, basement())
        self.assertEqual((stairs(out, own=False), stairs(out), shape(out)), ([(0, 0, 1, 3.2), (1, 3.2, 2, 6.4)], [], shape(plan)))
        out = edited(plan, {'removed': [{'level': 'L2'}]})
        self.assertEqual(stairs(out, own=False), [(0, 0, 1, 3.2)])
        self.assertIn('أزلنا الدرج المرسوم في الدور الأول', said(out)[0])
        self.assertEqual(said(edited(out, {'edit': {'floors': {'ground': {'rooms': [{'id': 'living', 'wall_color': '#aabbcc'}]}}}})), said(out))

    def test_a_stair_that_is_not_acs_s_goes_on_up_to_a_storey_put_over_the_one_it_reaches(self):
        """The same checker: with stairs the customer drew himself, a storey added between two, or on top, or two that
        changed places, left one storey with no stair up to it, could be approved, and nobody was told."""
        from acs_plan_drafting import drawn_room_stairs
        swapped = {'edit': {'levels': [{'id': 'L1', 'index': 2, 'elevation': 6.4}, {'id': 'L2', 'index': 1, 'elevation': 3.2}]}}
        for name, n, reply, new in (('between two', 3, another(1, elevation=3.2), 'بين الدور الجديد والدور الثاني'),
                                    ('on top', 2, another(2, elevation=6.4), 'بين الدور الأول والدور الجديد'),
                                    ('higher than the others', 2, another(2, elevation=6.8), 'بين الدور الأول والدور الجديد'),
                                    ('two changed places', 3, swapped, 'بين الدور الأول والدور الثاني')):
            with self.subTest(name):
                plan = self.drawn(n)
                out = edited(plan, reply)
                rows = [(lv['index'], z) for lv, z in ST._levels(out)]
                self.assertEqual((stairs(out, own=False), stairs(out)), ([a + b for a, b in zip(rows, rows[1:])], []))
                self.assertEqual(len(ST.stair_connections(out)), len(rows) - 1)
                self.assertEqual([lv['index'] for lv, _, item, _ in drawn_room_stairs(out) if item and item['connects']['above'] is not None], [n for n, _ in rows[:-1]])
                note = 'رُسم %s درج مثل الدرج المرسوم تحته، فراجع مقاسه قبل الاعتماد.' % new
                self.assertEqual([a[len(ST.EDIT_LEAD):] for a in said(out)][-1], note)
                self.assertEqual(len(said(out)), 1 + (reply is swapped))
                self.assertEqual(edited(out, {'edit': {'floors': {'ground': {'rooms': [{'id': 'living', 'wall_color': '#aabbcc'}]}}}})['meta']['assumptions'], out['meta']['assumptions'])
        lacking = self.drawn(3)                                     # his plan had no stair there: not ours to add
        next(r for r in lacking['floors']['up1']['rooms'] if r['id'] == 'u1_stair')['objects'] = []
        out = edited(lacking, basement())
        self.assertEqual((stairs(out, own=False), said(out)), ([(0, 0, 1, 3.2)], []))

    def test_a_storey_his_own_stair_cannot_go_on_to_is_told_until_it_can(self):
        """A door in another wall of the stair room above: the review passes the two rooms, and no stair was drawn."""
        other = another(2, elevation=6.4)
        room_, = [r for r in other['edit']['floors']['new']['rooms'] if r['role'] == 'stairs']
        room_['doors'][0].update(edge='W', offset=1.0)
        out = edited(self.drawn(2), other)
        self.assertEqual(stairs(out, own=False), [(0, 0, 1, 3.2)])
        self.assertEqual(said(out), [ST.EDIT_LEAD + 'لا يصل درج بين الدور الأول والدور الجديد. اطلب بتعديل مكتوب أن يُرسم الدرج بين الدورين من جديد.'])
        doors = lambda edge, offset: {'edit': {'floors': {'new': {'rooms': [{'id': 'new_u1_stair', 'doors': [dict(room_['doors'][0], edge=edge, offset=offset)]}]}}}}
        self.assertEqual(said(edited(out, doors('W', 1.2))), said(out), 'it still holds')
        put_right = edited(out, doors('N', 1.5))
        self.assertEqual((stairs(put_right, own=False), len(said(put_right))), ([(0, 0, 1, 3.2), (1, 3.2, 2, 6.4)], 1))
        self.assertIn('رُسم بين الدور الأول والدور الجديد درج', said(put_right)[0])

    def test_a_storey_one_of_two_stairs_reaches_is_not_called_unreached(self):
        """Two stair rooms: one stair goes on up, the door of the other is in another wall."""
        def beside(rooms):
            own = next(r for r in rooms if r['role'] == 'stairs')
            rooms.append(dict(copy.deepcopy(own), id=own['id'] + '_b', core_id='s2', rect=[14, *own['rect'][1:]], doors=[dict(own['doors'][0], id=own['id'] + '_b0')]))
            return rooms
        plan = villa(2, basement=False)
        for f in plan['floors'].values():
            beside(f['rooms'])
        plan = ST.with_default_stairs(U.validate(plan))[0]
        plan['meta'].pop('acs_stairs')
        for f in plan['floors'].values():
            for r in f['rooms']:
                for o in r.get('objects') or []:
                    o.pop('stair_provenance')
        self.assertEqual(stairs(plan, own=False), [(0, 0, 1, 3.2)] * 2)
        for edge, offset, reached in (('N', 1.5, 2), ('W', 1.0, 1)):
            with self.subTest(edge):
                added = another(2, elevation=6.4)
                beside(added['edit']['floors']['new']['rooms'])[-1]['doors'][0].update(edge=edge, offset=offset)
                out = edited(plan, added)
                self.assertEqual(stairs(out, own=False), [(0, 0, 1, 3.2)] * 2 + [(1, 3.2, 2, 6.4)] * reached)
                self.assertEqual(said(out), [ST.EDIT_LEAD + 'رُسم بين الدور الأول والدور الجديد درج مثل الدرج المرسوم تحته، فراجع مقاسه قبل الاعتماد.'])


    def test_a_stair_the_reply_draws_for_its_own_storey_leaves_the_house_its_stair(self):
        """Round three, 26 Dec 2026: «أضف قبو», the reply drew the basement's stair itself, and the villa was left with no
        stair between its two storeys, on the sheets and in the files; the note said it had been drawn again."""
        for name, plan, reply, own in (
                ('a basement', 2, basement(), [(0, 1.0)]),
                ('a storey between', 3, another(1, elevation=3.2), [(0, 1.0), (2, 1.0)]),
                ('a storey between two', 2, another(1, elevation=3.2), [(0, 1.0)]),
                ('a storey on top', 2, another(2, elevation=6.4), [(0, 1.0)])):
            with self.subTest(name):
                reply = drawn_by_the_reply(reply)
                if name == 'a storey on top':                       # the reply draws the stair under it: there is none over it
                    new = reply['edit']['floors']['new']['rooms'][-1].pop('objects')[0]
                    new['stair'].update(source_level_index=1, target_level_index=2, source_elevation_m=3.2, target_elevation_m=6.4)
                    reply['edit']['floors']['up1'] = {'rooms': [{'id': 'u1_stair', 'objects': [new]}]}
                out = edited(own_stairs(villa(plan, basement=False)), reply)
                self.assertEqual(widths(out), own)
                rows = [(lv['index'], z) for lv, z in ST._levels(out)]
                self.assertEqual(sorted(stairs(out) + stairs(out, own=False)), [a + b for a, b in zip(rows, rows[1:])])
                self.assertEqual({n: basis for n, (basis, _) in on_the_sheets(out).items()}, {n: 'STAIR_CONTRACT' for n, _ in rows[:-1]})
                self.assertEqual(said(out), [], 'nothing was lost and nothing drawn again')
                ST.validate_stair_report(out)

    def test_a_stair_the_reply_draws_in_the_room_of_acs_s_takes_its_place(self):
        """«وسّع الدرج», answered with a stair under another id: both stood in one room, and the sheets drew the old one."""
        plan = own_stairs(villa(3, basement=False))
        wide = dict(resized(plan, flight_width_m=1.2, entry_landing_m=1.2, mid_landing_m=1.2)['edit']['floors']['ground']['rooms'][0]['objects'][0],
                    id='st_wide', z=2.65)
        wide.pop('stair_provenance')
        out = edited(plan, {'edit': {'floors': {'ground': {'rooms': [{'id': 'stair_g', 'objects': [wide]}]}}}})
        self.assertEqual((widths(out), stairs(out, own=False), said(out)), ([(1, 1.0)], [(0, 0.0, 1, 3.2)], []))
        self.assertEqual(on_the_sheets(out), {0: ('STAIR_CONTRACT', 1.2), 1: ('STAIR_CONTRACT', 1.0)})
        ST.validate_stair_report(out)
        self.assertEqual(edited(out, {'edit': {'floors': {'ground': {'rooms': [{'id': 'living', 'name': 'صالة العائلة'}]}}}})['floors']['up1'],
                         out['floors']['up1'], 'nothing more to draw')

    def test_the_width_he_asked_for_stays_when_a_storey_is_added(self):
        """Round three, 26 Dec 2026: flights of 1.20 m, asked for and drawn, were 1.00 m again after «أضف دور», or where
        both were asked for at once; nothing said so."""
        for storeys in (2, 3):
            plan = own_stairs(villa(storeys, basement=False))
            wide = edited(plan, resized(plan, flight_width_m=1.2))
            self.assertEqual((widths(wide)[0], said(wide)), ((0, 1.2), []))
            for name, from_, reply in (('then a storey on top', wide, another(storeys, elevation=round(3.2 * storeys, 2))),
                                       ('then a basement', wide, basement()),
                                       ('with a storey on top', plan, resized(plan, another(storeys, elevation=round(3.2 * storeys, 2)), flight_width_m=1.2))):
                with self.subTest(name, storeys=storeys):
                    out = edited(from_, reply)
                    self.assertEqual(self.joined(out), sorted(lv['index'] for lv in out['levels']))
                    self.assertEqual(dict(widths(out))[0], 1.2)
                    # The added storey takes the measures of the stair next to it.
                    beside = {'then a basement': (-1, 1.2)}.get(name, (storeys - 1, 1.2 if storeys == 2 else 1.0))
                    self.assertIn(beside, widths(out))
                    self.assertEqual({n: w for n, (_, w) in on_the_sheets(out).items()}, dict(widths(out)))
        plan = own_stairs(villa(2, basement=False))
        higher = edited(edited(plan, resized(plan, flight_width_m=1.2)), {'edit': {'levels': [{'id': 'L1', 'elevation': 3.6}]}})
        self.assertEqual((widths(higher), said(higher)), ([(0, 1.2)], []), 'more steps, the same width')

    def test_a_measure_that_does_not_fit_is_named(self):
        """The width he had is said with the one it has now, and one the edit asked for and ACS could not draw is said too."""
        plan = own_stairs(villa(2, basement=False))
        wide = edited(plan, resized(plan, flight_width_m=1.2))
        small = lambda rid: {'rooms': [{'id': rid, 'rect': [5.3, 4, 2.4, 5.5], 'doors': [{'id': rid + '_d0', 'offset': 1.2}]}]}
        out = edited(wide, {'edit': {'floors': {'ground': small('stair_g'), 'up1': small('u1_stair')}}})
        self.assertEqual((widths(out), said(out)), ([(0, 1.0)], [
            ST.EDIT_LEAD + 'الدرج الصاعد من الدور الأرضي كان بعرض 1.20 م، ورُسم بعرض 1.00 م لأن غرفته لا تتسع له كما كان.']))
        refused = 'بقي الدرج بين الدور الأرضي والدور الأول بعرض 1.00 م: المقاس المطلوب لا تتسع له غرفته، أو لا يلتقي ببابيها في الدورين.'
        for more in ((), (another(2, elevation=6.4),)):
            out = edited(plan, resized(plan, *more, flight_width_m=1.6))
            self.assertEqual((widths(out), said(out)), ([(n, 1.0) for n in range(1 + len(more))], [ST.EDIT_LEAD + refused]))
        out = edited(plan, resized(plan, another(2, elevation=6.4), flight_width_m=.8))
        self.assertEqual((widths(out), said(out)), ([(0, 1.0), (1, 1.0)], [
            ST.EDIT_LEAD + 'بقي الدرج بين الدور الأرضي والدور الأول بعرض 1.00 م: المقاس المطلوب أضيق مما نرسمه من أنفسنا.']))

    def test_the_width_the_sheets_showed_stays_when_acs_first_draws_the_stairs(self):
        """The last look at the second release, 26 Dec 2026: a design saved before ACS drew stairs for a room that names
        no core showed 1.35 m on every sheet, taken from the room; its first edit of a storey drew them at 1.00 m, or at
        0.91 m in a shorter room, and nothing said so."""
        shorter = villa(2, basement=False)
        for f in shorter['floors'].values():
            f['rooms'][-1]['rect'][3] = 4.6
        over = another(2, elevation=6.4)
        over['edit']['floors']['new']['rooms'][-1]['rect'][3] = 4.6
        for name, plan, reply, storeys, wide in (
                ('a storey on top', villa(2, basement=False), another(2, elevation=6.4), [0, 1, 2], 1.35),
                ('a basement', villa(2, basement=False), basement(), [-1, 0, 1], 1.35),
                ('a storey taken away', villa(3, basement=False), {'removed': [{'level': 'L1'}]}, [0, 1], 1.35),
                ('a shorter stair room', shorter, over, [0, 1, 2], 1.18)):
            with self.subTest(name):
                saved = from_its_rooms(plan)
                self.assertEqual(set(on_the_sheets(saved).values()), {('STAIR_ROOM', wide)})
                out = edited(saved, reply)
                self.assertEqual(self.joined(out), storeys)
                self.assertEqual(widths(out), [(n, wide) for n in storeys[:-1]])
                self.assertEqual(on_the_sheets(out), {n: ('STAIR_CONTRACT', wide) for n in storeys[:-1]})
        fresh = ST.with_default_stairs(U.validate(villa(2, basement=False)))[0]
        self.assertEqual(widths(fresh), [(0, 1.0)], 'a new plan keeps the usual measures of ACS')

    def test_a_width_the_sheets_showed_and_the_stair_cannot_have_is_told(self):
        """The door of its room is not in the middle, or the room or the storey is another now: the note gives both widths."""
        aside, over = villa(2, basement=False), another(2, elevation=6.4)
        for f in [*aside['floors'].values(), *over['edit']['floors'].values()]:
            f['rooms'][-1]['doors'][0]['offset'] = 1.3
        small = lambda rid: {'rooms': [{'id': rid, 'rect': [5.3, 4, 2.4, 5.5], 'doors': [{'id': rid + '_d0', 'offset': 1.2}]}]}
        for name, plan, reply, now in (
                ('the door', aside, over, 1.0),
                ('the room', villa(2, basement=False), {'edit': {'floors': {'ground': small('stair_g'), 'up1': small('u1_stair')}}}, 1.05),
                ('the height', villa(2, basement=False), {'edit': {'levels': [{'id': 'L1', 'elevation': 3.6}]}}, 1.17)):
            with self.subTest(name):
                saved = from_its_rooms(plan)
                self.assertEqual(on_the_sheets(saved), {0: ('STAIR_ROOM', 1.35)})
                out = edited(saved, reply)
                self.assertEqual((widths(out)[0], said(out)), ((0, now), [
                    ST.EDIT_LEAD + 'أصبح الدرج بين الدور الأرضي والدور الأول بعرض %.2f م بعد أن كان 1.35 م، واطلب بتعديل مكتوب العرض الذي تريده.' % now]))

        out = edited(from_its_rooms(villa(3, basement=False)), {'edit': {'levels': [{'id': 'L1', 'elevation': 3.6}, {'id': 'L2', 'elevation': 6.8}]}})
        self.assertEqual((widths(out), said(out)), ([(0, 1.17), (1, 1.17)], [
            ST.EDIT_LEAD + 'أصبح الدرج بين الدور الأرضي والدور الأول، وبين الدور الأول والدور الثاني بعرض 1.17 م بعد أن كان 1.35 م، '
            'واطلب بتعديل مكتوب العرض الذي تريده.']), 'a stair no wider than the landing it starts on')

    def test_a_width_the_edit_names_goes_before_the_one_the_sheets_showed(self):
        """The width he names is drawn; one the room does not hold, or under the least ACS draws, is told, never dropped."""
        why = 'رُسم الدرج بين الدور الأرضي والدور الأول بعرض %.2f م: المقاس المطلوب '
        for asked, now, note in ((1.2, 1.2, ()), (1.05, 1.05, ()),
                                 (1.6, 1.35, (why % 1.35 + 'لا تتسع له غرفته، أو لا يلتقي ببابيها في الدورين.',)),
                                 (.7, 1.0, (why % 1.0 + 'أضيق مما نرسمه من أنفسنا.',))):
            with self.subTest(asked=asked):
                reply = another(2, elevation=6.4)
                reply['edit']['floors'].update({t: {'rooms': [{'id': r, 'stair': {'flight_width_m': asked}}]}
                                                for t, r in (('ground', 'stair_g'), ('up1', 'u1_stair'))})
                out = edited(from_its_rooms(villa(2, basement=False)), reply)
                self.joined(out, note)
                self.assertEqual(widths(out), [(0, now), (1, now)])

    def test_two_stairs_between_the_same_storeys_are_said_once(self):
        """The same look: «أُعيد أيضًا رسم الدرج بين الدور الأرضي والدور الأول، وبين الدور الأرضي والدور الأول»."""
        ground_first, first_second = 'بين الدور الأرضي والدور الأول', 'بين الدور الأول والدور الثاني'
        both = 'أُعيد أيضًا رسم الدرجين %s بقدر ما تتسع غرفتاهما، فراجع مقاسيهما قبل الاعتماد.'
        for storeys, pairs in ((2, ground_first), (3, ground_first + '، و' + first_second)):
            with self.subTest(storeys=storeys):
                plan = ST.with_default_stairs(U.validate(two_stairs(villa(storeys, basement=False))))[0]
                high = two_stairs(another(storeys, elevation=round(3.2 * storeys + .8, 2)))
                note, = said(edited(plan, high))
                self.assertTrue(note.endswith(both % pairs), note)
        plan = from_its_rooms(two_stairs(villa(2, basement=False)))
        note, = said(edited(plan, {'edit': {'levels': [{'id': 'L1', 'elevation': 3.6}]}}))
        self.assertEqual(note, ST.EDIT_LEAD + 'أصبح كل درج ' + ground_first + ' بعرض 1.17 م بعد أن كان 1.35 م، واطلب بتعديل مكتوب العرض الذي تريده.')

    def test_a_storey_another_stair_reaches_is_not_called_unreached(self):
        """Round three, 26 Dec 2026: two stairs, the main one drawn up to the new storey, and the note said that no stair
        reaches it, and asked for an edit. The stair that stops is named, and nothing is asked."""
        def served(rooms, tag):
            rooms.append(room(tag + '_service', 'stairs', [14, 4, 3, 5.5], ('N', 1.5), name='درج الخدمة', core_id='s2'))
        plan = villa(2, basement=False)
        for t, f in plan['floors'].items():
            served(f['rooms'], t)
        plan = ST.with_default_stairs(U.validate(plan))[0]
        self.assertEqual(stairs(plan), [(0, 0.0, 1, 3.2)] * 2)
        out = edited(plan, another(2, elevation=6.4))
        self.assertEqual(stairs(out), [(0, 0.0, 1, 3.2)] * 2 + [(1, 3.2, 2, 6.4)])
        self.assertEqual(said(out), [ST.EDIT_LEAD + 'درج الخدمة في الدور الأول لا يصل إلى الدور الجديد، ويصل إليه درج آخر.'])
        both = another(2, elevation=6.4)
        served(both['edit']['floors']['new']['rooms'], 'new')
        out = edited(plan, both)
        self.assertEqual((stairs(out), said(out)), ([(0, 0.0, 1, 3.2)] * 2 + [(1, 3.2, 2, 6.4)] * 2, []))

    def test_what_the_reply_did_to_a_stair_of_acs_s_is_kept_or_told(self):
        """Round three, 26 Dec 2026: a tread of 28 cm, or the stair taken out, was undone without a word."""
        plan = own_stairs(villa(2, basement=False))
        out = edited(plan, resized(plan, tread_m=.28))
        tread = lambda plan: [o['stair']['tread_m'] for f in plan['floors'].values() for r in f['rooms'] for o in r.get('objects') or []]
        self.assertEqual((tread(out), said(out)), ([.28], []))
        self.assertEqual(tread(edited(out, another(2, elevation=6.4))), [.28, .28])
        renamed = {'edit': {'floors': {'ground': {'rooms': [{'id': 'living', 'name': 'صالة العائلة'}]}}}}
        out = edited(plan, resized(plan, renamed, stair=None))
        self.assertEqual((widths(out), said(out)), ([(0, 1.0)], [
            ST.EDIT_LEAD + 'أبقينا الدرج بين الدور الأرضي والدور الأول، إذ لا يصل بينهما درج غيره.']))


class OnePlace(unittest.TestCase):
    def test_every_written_change_passes_the_one_count(self):
        """An edit and the correction of a new design apply a reply in one function, which counts the storeys."""
        root = HERE.parents[1]
        source = {p.name: p.read_text(encoding='utf-8') for p in root.glob('acs_*.py')}
        self.assertEqual([name for name, text in sorted(source.items()) if 'CHANGES.apply(' in text], ['acs_understand.py'])
        self.assertEqual([name for name, text in sorted(source.items()) if '.restack(' in text], ['acs_understand.py'])
        self.assertIn('U.edited(', source['acs_design_correct.py'])
        self.assertEqual([name for name, text in sorted(source.items()) if 'redraw_stairs(' in text], ['acs_stairs.py', 'acs_understand.py'])


class Saved(unittest.TestCase):
    """The whole path: the plan is saved, edited in writing, saved again and reviewed."""

    def journey(self, plan, reply, files=None):
        import acs_generation_job as JOBS
        from test_connected_workspace import Runner, command
        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            head = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(plan))
            ws = S.workspace(store, PROJECT, ACTOR)
            self.assertTrue(ws.review(head)['can_approve'], ws.review(head)['issues'])
            with patch('acs_generation_job.default_runner', return_value=JOBS.JobRunner(executor='thread')), \
                    patch.object(U, 'call_llm', side_effect=lambda *a, **k: json.dumps(reply, ensure_ascii=False)):
                saved = S.chat_and_save(store, PROJECT, ACTOR, {
                    'action': 'chat_edit', 'job_id': JOB, 'expected_head': head, 'confirmed': True,
                    'max_provider_calls': 3, 'notes': NOTE})
            ws = S.workspace(store, PROJECT, ACTOR)
            answer = ws.get(saved).model, ws.review(saved)
            if files:
                files(ws, saved, Path(directory))
            return answer

    def test_three_edits_of_the_storeys_end_in_a_plan_that_can_be_approved(self):
        for name, plan, reply, storeys in (
                ('one more on top', villa(2), another(2, elevation=6.4), ['below', 'ground', 'up1', 'new']),
                ('the first one removed', villa(3), {'removed': [{'level': 'L1'}]}, ['below', 'ground', 'up2']),
                ('a basement added', villa(2, basement=False), another(-1, 'below', elevation=-3.2), ['new', 'ground', 'up1']),
                ('a basement numbered 0', villa(2, basement=False), another(0, 'below', name='القبو'), ['new', 'ground', 'up1'])):
            with self.subTest(name):
                model, review = self.journey(plan, reply)
                occupied = [lv for lv in sorted(model['levels'], key=lambda lv: lv['index']) if lv.get('kind') != 'roof']
                self.assertEqual([lv['template'] for lv in occupied], storeys)
                self.assertEqual([lv['index'] for lv in occupied], list(range(-1, 3))[:len(storeys)])
                self.assertEqual([round(lv['elevation'] / 3.2, 3) for lv in occupied], [lv['index'] for lv in occupied])
                self.assertTrue(review['can_approve'], [i.get('message') for i in review['issues']])

    def test_the_sheets_and_the_3d_draw_a_stair_to_the_storey_added_on_top(self):
        """The files drew the flight the plan had before, and none up to the new storey; nothing said so."""
        from acs_plan_drafting import drawn_room_stairs
        for name, plan, reply, storeys in (
                ('one more on top', villa(2, basement=False), another(2, elevation=6.4), 3),
                ('the first one removed', villa(3, basement=False), {'removed': [{'level': 'L1'}]}, 2),
                ('a basement', villa(2, basement=False), basement(), 3)):
            with self.subTest(name):
                model, review = self.journey(plan, reply)
                self.assertTrue(review['can_approve'], [i.get('message') for i in review['issues']])
                up = [level['index'] for level, _, item, _ in drawn_room_stairs(model) if item and item['connects']['above'] is not None]
                self.assertEqual(up, [lv['index'] for lv in sorted(model['levels'], key=lambda lv: lv['index']) if lv.get('kind') != 'roof'][:-1])
                self.assertEqual(len(stairs(model)), storeys - 1)

    def test_the_ifc_file_holds_every_stair_beside_one_the_reply_drew(self):
        """«أضف قبو» with a stair of the reply's own: the file held one stair for three storeys."""
        sys.path.insert(0, str(HERE.parents[1] / 'tools'))
        from acs_plan_ifc_export import export_approved_ifc
        from plan_determinism import _force_approve
        held = []

        def files(ws, saved, folder):
            _force_approve(ws, saved)
            export_approved_ifc(ws, saved, folder / 'plan.ifc')
            held.append((folder / 'plan.ifc').read_text(encoding='utf-8').count('=IFCSTAIR('))
        _, review = self.journey(villa(2, basement=False), drawn_by_the_reply(basement()), files)
        self.assertTrue(review['can_approve'], [i.get('message') for i in review['issues']])
        self.assertEqual(held, [2])

    def test_a_stair_left_as_it_was_is_told_in_acs_s_own_words(self):
        """Round three, 26 Dec 2026: «احذف الدرج», and the card said that the AI had returned the same plan; it had not:
        ACS drew the stair again."""
        from acs_plan_bridge import ChatEditUnchanged
        plan = own_stairs(villa(2, basement=False))
        for name, reply, words in (
                ('taken out', resized(plan, stair=None), 'أبقينا الدرج بين الدور الأرضي والدور الأول، إذ لا يصل بينهما درج غيره.'),
                ('too wide', resized(plan, flight_width_m=1.6),
                 'بقي الدرج بين الدور الأرضي والدور الأول بعرض 1.00 م: المقاس المطلوب لا تتسع له غرفته، أو لا يلتقي ببابيها في الدورين.')):
            with self.subTest(name):
                with self.assertRaises(ChatEditUnchanged) as caught:
                    self.journey(villa(2, basement=False), reply)
                told = 'لم يتغيّر المخطط، فلم نحسب طلبك منفّذًا. ' + words
                self.assertEqual(str(caught.exception), told)
                row = {'error_code': caught.exception.code, 'checkpoint': caught.exception.checkpoint()}
                self.assertEqual(S.unchanged_chat_message(row), told, 'the page reads it from the saved job')


if __name__ == '__main__':
    unittest.main()
