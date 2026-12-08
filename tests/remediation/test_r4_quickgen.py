"""Launch test round 4 (2026-12-05/06): the signed-in quick generation and its review.

On V1 of the round's apartment building (fixtures/launch/r4_apartments_v1.layout, read
from the live project with SQL, no user ids):

* L4-1: six «فراغ داخل المبنى… 4.8 م² لا تغطيه أي غرفة» notes blocked approval. A new
  generation closes such voids for free (joined to a neighbour whose size was not
  stated, or a «مخزن المطبخ» beside the kitchen), and a saved draft gets the same in
  one free step («حوّل الفراغات إلى مخازن»). No stated size changes.
* L4-2: both flats' rooms above the ground storey were «مطبخ»، «صالة» alike, so
  «وسّع المطبخ في الدور الأول» spent a request on a reply asking which one, shown as
  raw JSON; the notes said «الدور 1» where the storey list says «الدور الأول».
* L4-3: «لم يجتز المخطط فحص الهندسة. تفاصيل هذه المحاولة القديمة غير محفوظة».

No provider is called: the provider stub raises if anything reaches it.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_understand as U
import acs_workspace_service as S
from acs_flat_names import flat_name, name_flats
from acs_plan_bridge import chat_unchanged_message, existing_geometry_verifier, plain_reason
from acs_plan_integrity import interior_voids
from acs_plan_review import PlanError, PlanWorkspace
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from acs_plan_voids import close_voids
from acs_storey_names import floor_name, floors_text

V1 = json.loads((ROOT / 'tests/remediation/fixtures/launch/r4_apartments_v1.layout').read_text(encoding='utf-8'))
PROJECT = '11111111-1111-4111-8111-111111111111'
ACTOR = '22222222-2222-4222-8222-222222222222'
GROUND, TYPICAL, TOP = 'residential_2_ground', 'residential_2', 'residential_2__stairs_2'
# The live reply of chat job a9daa457 («وسّع المطبخ في الدور الأول إلى 4 × 3»), as stored.
LIVE_UNCLEAR = ('لم يتضح المقصود بالمطبخ المطلوب توسيعه في الدور الأول لوجود مطبخين بالاسم نفسه، واحد لكل شقة، '
                'فلم يُغيَّر شيء بانتظار تحديد الشقة المقصودة.؛: {"kind": "unclear", "reason": "يوجد مطبخان في الدور المذك…')


def model():
    return copy.deepcopy(V1['model'])


def review(building):
    ws = PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(building, brief=V1['brief'], requirements=V1['requirements'], expected_head=None, note='V1')
    return ws.review(rev.id)


def blocking(result):
    return [i for i in result.get('issues', []) if i.get('severity') != 'advisory']


def rooms(building, template):
    return {r['id']: r for r in building['floors'][template]['rooms']}


def no_provider(text, **kw):
    raise AssertionError('no AI request in this test')


class InteriorVoids(unittest.TestCase):
    """L4-1."""

    def test_v1_as_saved_cannot_be_approved_for_six_voids(self):
        found = blocking(review(model()))
        voids = [i for i in found if i['code'] == 'PLAN_INTERIOR_VOID']
        self.assertEqual(len(voids), 6, [i['code'] for i in found])
        self.assertEqual(len(interior_voids(model())), 6)
        self.assertTrue(all('لا تغطيه أي غرفة' in i['message'] and '4.8 م²' in i['message'] for i in voids),
                        voids[0]['message'])

    def test_every_void_is_closed_and_no_stated_size_changes(self):
        before = model()
        after, notes = close_voids(before, V1['requirements'], V1['brief'])
        self.assertEqual(before, V1['model'], 'the saved version is never changed in place')
        self.assertEqual(interior_voids(after), [])
        self.assertEqual(blocking(review(after)), [], 'nothing left that stops approval')
        # The owner stated the living room (5 × 4) and the kitchen (3.5 × 3) of every flat.
        stated = [r for r in V1['requirements'] if r.get('metric') == 'stated_room_size_m']
        self.assertEqual(sorted(r['family'] for r in stated), ['kitchen', 'living'])
        for template in (GROUND, TYPICAL, TOP):
            old, new = rooms(before, template), rooms(after, template)
            for rid, room in old.items():
                self.assertEqual(new[rid]['rect'], room['rect'], 'no room of %s changes size or place: %s' % (template, rid))
            added = [r for rid, r in new.items() if rid not in old]
            self.assertEqual(sorted((r['role'], r['rect'][2], r['rect'][3]) for r in added), [('storage', 1.5, 3.2)] * 2, template)
            for store in added:
                self.assertTrue(store['name'].startswith('مخزن المطبخ'), store['name'])
                (door,) = store['doors']
                host = next(r for r in new.values() if r['id'] + '_store' == store['id'])
                self.assertTrue(any(d['id'].startswith('d_%s_to_store' % host['id']) for d in host['doors']), host['doors'])
                self.assertEqual(host['role'], 'kitchen', 'the store opens from its kitchen')
        self.assertEqual(len(notes), 4, notes)
        self.assertTrue(all('لم يتغير مقاس أي غرفة' in n for n in notes), notes)
        self.assertIn('في الدور الأول والدور الثاني', notes[2])
        self.assertTrue(any('مخزن المطبخ' in a for a in after['meta'].get('assumptions', [])), 'disclosed in the plan')

    def test_a_new_generation_is_saved_without_voids_and_names_each_flat(self):
        from acs_residential_generation import detail_groups
        saved = model()
        done = [t + ':' + str(i) for t, f in saved['floors'].items() for i, _ in detail_groups(f['rooms'])]
        with patch.object(U, 'call_llm', side_effect=no_provider):
            out = S.generate_plan_candidate(V1['brief'], V1['requirements'], 'A', 8,
                                            resume={'kind': 'details', 'building': saved, 'done': done})
        building = out['building']
        self.assertEqual(out['provider_calls'], 0)
        self.assertEqual(interior_voids(building), [])
        names = [r['name'] for r in building['floors'][TYPICAL]['rooms']]
        for name in ('مطبخ الشقة 1', 'مطبخ الشقة 2', 'صالة الشقة 1', 'غرفة نوم 1 - شقة 2', 'ممر الشقة 1',
                     'مخزن المطبخ - شقة 1', 'الدرج', 'سطحة الدرج'):
            self.assertIn(name, names)
        self.assertNotIn('مطبخ', names, 'no two rooms of the storey share a name')

    def test_a_saved_draft_gets_the_same_in_one_free_step(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(U, 'call_llm', side_effect=no_provider):
            db = SQLitePlanStore(Path(tmp) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            ws = S.workspace(store, PROJECT, ACTOR)
            v1 = ws.propose(model(), brief=V1['brief'], requirements=V1['requirements'], expected_head=None, note='V1')
            store.save_revision(PROJECT, actor_id=ACTOR, revision=v1, expected_head=None)
            before = S.view(store, PROJECT, ACTOR)
            self.assertEqual([f['code'] for f in before['review_findings'] if f.get('severity') != 'advisory'],
                             ['PLAN_INTERIOR_VOID'] * 6)
            with self.assertRaises(PlanError) as stale:
                S.close_voids_version(store, PROJECT, ACTOR, {'action': 'close_voids', 'expected_head': 'plan_other'})
            self.assertEqual(stale.exception.code, 'STALE_REVISION')
            result = S.close_voids_version(store, PROJECT, ACTOR, {'action': 'close_voids', 'expected_head': v1.id})
            self.assertNotEqual(result['revision_id'], v1.id, 'a new version')
            self.assertEqual(len(result['edit_notes']), 4)
            self.assertNotIn('edit_warnings', result)
            after = S.view(store, PROJECT, ACTOR)
            self.assertEqual([f for f in after['review_findings'] if f.get('severity') != 'advisory'], [],
                             're-checked: nothing stops approval')
            self.assertEqual(S.workspace(store, PROJECT, ACTOR).get(v1.id).model, V1['model'], 'V1 is kept as it was')
            with self.assertRaises(PlanError) as nothing:
                S.close_voids_version(store, PROJECT, ACTOR, {'action': 'close_voids', 'expected_head': after['revision_id']})
            self.assertEqual(nothing.exception.code, 'PLAN_VOIDS_NOT_CLOSED')
            self.assertIn('لم يُغلَق أي فراغ', str(nothing.exception))

    def test_a_void_a_door_opens_onto_is_never_made_a_store(self):
        """Live 2026-12-07: a store over a void that a room's door opens onto would put the
        door into a store of another room; it is named «منور» instead."""
        saved = model()
        bath = rooms(saved, GROUND)['residential_2_ground_apartment_1_bathroom_1']
        bath['doors'].append({'id': 'd_bath1_well', 'edge': 'N', 'offset': 1.15, 'width': 0.8, 'height': 2.1})
        out, notes = close_voids(saved, V1['requirements'], V1['brief'])
        well = [r for r in out['floors'][GROUND]['rooms'] if r['rect'] == [5.7, 6.2, 1.5, 3.2]]
        self.assertEqual([(r['name'], r['role']) for r in well], [('منور', 'courtyard')], 'named, never a store')
        self.assertEqual(rooms(out, GROUND)['residential_2_ground_apartment_1_bathroom_1'], bath, 'its door kept')
        self.assertIn('«منور» مفتوحًا للسماء، لأن أبواب «حمام 1 - شقة 1» تفتح عليه؛ فلم يُجعل مخزنًا حتى لا تُسد.',
                      notes[0], 'a door is not closed by a join, so only the store is ruled out')
        self.assertEqual(sum('مخزن المطبخ' in n for n in notes), 3, 'the voids no door or window opens onto still get stores')

    def test_review_64_a_join_that_moves_the_corner_keeps_the_contents_in_place(self):
        """A room east (or south) of the void grows west (north): its corner moves back,
        so what is placed from that corner moves forward as much and stays put."""
        import acs_plan_voids as PV
        world = lambda room, item: (room['rect'][0] + item['x'], room['rect'][1] + item['z'])
        sofa = {'id': 'r', 'rect': [8, 4, 4, 4], 'furniture': [{'name': 'sofa', 'x': 2, 'z': 1, 'w': 1, 'd': 1}]}
        grown = PV._join(sofa, 'E', (4, 4, 4, 4))
        self.assertEqual(world(grown, grown['furniture'][0]), (10, 5), 'the sofa stays at x 10, never jumps to 6')
        for side, room_rect, box in (('E', [8, 4, 4, 4], (4, 4, 4, 4)), ('S', [4, 8, 4, 4], (4, 4, 4, 4))):
            with self.subTest(side=side):
                room = {'id': 'r', 'rect': list(room_rect),
                        'furniture': [{'name': 'sofa', 'x': 2, 'z': 1, 'w': 1, 'd': 1}],
                        'objects': [{'kind': 'plant', 'x': 0.5, 'z': 3, 'count': 2, 'pitch': 1}],
                        'points': [{'type': 'outlet', 'x': 3, 'z': 0.2}]}
                grown = PV._join(room, side, box)
                self.assertEqual(grown['rect'], [4, 4, 8, 4] if side == 'E' else [4, 4, 4, 8])
                for key in PV.PLACED:
                    self.assertEqual(world(grown, grown[key][0]), world(room, room[key][0]), key)
        # An item centred by default, or a rack laid out from the room's box, cannot be
        # kept in place by a shift: the join is refused and the room keeps its corner.
        centred = {'id': 'r', 'rect': [8, 4, 4, 4], 'objects': [{'kind': 'plant', 'z': 1}]}
        self.assertIsNone(PV._join(centred, 'E', (4, 4, 4, 4)))
        racked = {'id': 'r', 'rect': [8, 4, 4, 4], 'racks': [{'kind': 'pallet'}]}
        self.assertIsNone(PV._join(racked, 'E', (4, 4, 4, 4)))
        # Growing away from the corner moves nothing.
        west = {'id': 'r', 'rect': [0, 4, 4, 4], 'furniture': [{'name': 'sofa', 'x': 2, 'z': 1}]}
        self.assertEqual(PV._join(west, 'W', (4, 4, 4, 4))['furniture'], west['furniture'])

    def test_the_action_reaches_the_server(self):
        import acs_plan_commands as C
        self.assertIn('close_voids', C._OPTIONAL_TYPOLOGY_COMPARISON_ACTIONS)
        http = (ROOT / 'acs_workspace_http.py').read_text(encoding='utf-8')
        self.assertIn('elif action == "close_voids":', http)
        self.assertIn('SERVICE.close_voids_version', http)


class ALightWellStaysOpen(unittest.TestCase):
    """Live 2026-12-07 (three storeys, two flats a floor): the designer's 2 x 3.8 m light
    well, onto which both flats' kitchens and en-suites open their only windows, was not in
    building.json. The free «حوّل الفراغات إلى مخازن» found nothing it could close and said
    so wrongly; it must never make it a store, or join it to a room, which would close those
    windows. It names it «منور», open to the sky, on every storey, and no room changes."""
    FIXTURE = ROOT / 'tests/remediation/fixtures/designer/light_well_flats.building'
    BRIEF = ('عمارة سكنية من ٣ أدوار إجمالًا: الأرضي والأول والثاني، بدون قبو، على أرض ٢٠×٢٥ متر، '
             'في كل دور شقتان، مع درج مركزي وحوش خلفي.')
    WELL = [9.0, 11.7, 2.0, 3.8]

    def test_the_one_free_step_names_the_light_well_and_keeps_its_windows(self):
        import acs_agent_designer as D
        import acs_designer_workspace as DW
        building = D.normalise_building(json.loads(self.FIXTURE.read_text(encoding='utf-8')))
        with tempfile.TemporaryDirectory() as tmp, patch.object(U, 'call_llm', side_effect=no_provider):
            db = SQLitePlanStore(Path(tmp) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            # Admitted as the designer's V1 is (with its roof), not through a provider.
            v1_id = DW.admit(store, PROJECT, ACTOR, {'id': '55555555-5555-4555-8555-555555555555',
                                                     'expected_head': None, 'resume_command': {'brief': self.BRIEF}},
                             building)
            v1 = S.workspace(store, PROJECT, ACTOR).get(v1_id)
            before = S.view(store, PROJECT, ACTOR)
            # FE-1 (2026-12-08): the stair room's door reaches past the first riser ACS
            # draws (test_agent_designer.TheLightWellIsARoom); the void step leaves it, and
            # its own free step «انقل باب الدرج إلى البسطة» moves it (below).
            self.assertEqual([f['code'] for f in before['review_findings'] if f.get('severity') != 'advisory'],
                             ['PLAN_INTERIOR_VOID'] * 2 + ['STAIR_DOOR_ON_FLIGHT'] * 2)
            result = S.close_voids_version(store, PROJECT, ACTOR, {'action': 'close_voids', 'expected_head': v1.id})
            self.assertNotIn('edit_warnings', result)
            self.assertEqual(result['edit_notes'], [
                'سُمّي فراغ داخلي 2 × 3.8 م في ' + where + ' «منور» مفتوحًا للسماء، لأن نوافذ «المطبخ» '
                'و«حمام الغرفة الرئيسية» تطل عليه؛ فلم يُجعل مخزنًا ولم يُضم إلى غرفة حتى لا تُسد. '
                'لم يتغير مقاس أي غرفة.' for where in ('الدور الأرضي', 'الدور الأول والدور الثاني')])
            after = S.view(store, PROJECT, ACTOR)
            self.assertEqual([f['code'] for f in after['review_findings'] if f.get('severity') != 'advisory'],
                             ['STAIR_DOOR_ON_FLIGHT'] * 2, 're-checked: only the stair door, no void, stops approval')
            new = S.workspace(store, PROJECT, ACTOR).get(after['revision_id']).model
            old = S.workspace(store, PROJECT, ACTOR).get(v1.id).model
            for template in ('level_0', 'level_1'):
                added = [r for r in new['floors'][template]['rooms']
                         if r['id'] not in {o['id'] for o in old['floors'][template]['rooms']}]
                self.assertEqual([(r['name'], r['role'], r['rect'], r['doors'], r['windows']) for r in added],
                                 [('منور', 'courtyard', self.WELL, [], [])], template)
                self.assertEqual([r for r in new['floors'][template]['rooms'] if r not in added],
                                 old['floors'][template]['rooms'], 'every room, window and door kept')
            roof = next(lv['template'] for lv in new['levels'] if lv.get('kind') == 'roof')
            x, z, w, d = self.WELL
            self.assertEqual([r['id'] for r in new['floors'][roof]['rooms'] if r['rect'][0] < x + w - 1e-6
                              and r['rect'][0] + r['rect'][2] > x + 1e-6 and r['rect'][1] < z + d - 1e-6
                              and r['rect'][1] + r['rect'][3] > z + 1e-6], [], 'no roof deck over it')
            # The door step, free too: the design ends with nothing that stops approval.
            with self.assertRaises(PlanError) as stale:
                S.stair_door_version(store, PROJECT, ACTOR, {'action': 'stair_door_version', 'expected_head': v1.id})
            self.assertEqual(stale.exception.code, 'STALE_REVISION')
            doors = S.stair_door_version(store, PROJECT, ACTOR, {'action': 'stair_door_version',
                                                                 'expected_head': after['revision_id']})
            self.assertNotEqual(doors['revision_id'], after['revision_id'], 'a new version')
            self.assertNotIn('edit_warnings', doors)
            self.assertEqual(doors['edit_notes'], [
                'انتقل باب «الدرج» في ' + where + ' 0.35 م على جداره نفسه، ومعه باب «' + across + '» المقابل، '
                'ليفتح على بسطة الدور لا على درجات القلبة. لم يتغير مقاس أي غرفة.'
                for where, across in (('الدور الأرضي', 'مدخل العمارة'), ('الدور الأول والدور الثاني', 'بهو الدرج'))])
            last = S.view(store, PROJECT, ACTOR)
            self.assertEqual([f['code'] for f in last['review_findings'] if f.get('severity') != 'advisory'], [],
                             're-checked: nothing stops approval')
            moved = S.workspace(store, PROJECT, ACTOR).get(last['revision_id']).model
            for template in ('level_0', 'level_1'):
                self.assertEqual([r['rect'] for r in moved['floors'][template]['rooms']],
                                 [r['rect'] for r in new['floors'][template]['rooms']], 'no room moves')
            self.assertEqual(S.workspace(store, PROJECT, ACTOR).get(after['revision_id']).model, new,
                             'the version before is kept as it was')
            with self.assertRaises(PlanError) as nothing:
                S.stair_door_version(store, PROJECT, ACTOR, {'action': 'stair_door_version',
                                                             'expected_head': last['revision_id']})
            self.assertEqual(nothing.exception.code, 'PLAN_STAIR_DOOR_NOT_MOVED')
            self.assertIn('لم يتغير شيء', str(nothing.exception))


class FlatNames(unittest.TestCase):
    """L4-2: a storey of two flats names each flat's rooms by its flat."""

    def test_the_upper_storeys_name_each_flat_as_the_ground_storey_did(self):
        building = model()
        self.assertGreater(name_flats(building), 0)
        typical = rooms(building, TYPICAL)
        self.assertEqual(typical['residential_2_apartment_1_kitchen_1']['name'], 'مطبخ الشقة 1')
        self.assertEqual(typical['residential_2_apartment_2_living_1']['name'], 'صالة الشقة 2')
        self.assertEqual(typical['residential_2_apartment_2_bedroom_1']['name'], 'غرفة نوم 1 - شقة 2')
        self.assertEqual(typical['residential_2_apartment_1_corridor_1']['name'], 'ممر الشقة 1')
        self.assertEqual(typical['residential_2_stairs']['name'], 'الدرج', 'a room no flat owns keeps its name')
        self.assertEqual([r['name'] for r in building['floors'][GROUND]['rooms']],
                         [r['name'] for r in V1['model']['floors'][GROUND]['rooms']], 'names that say their flat are kept')
        for template in (TYPICAL, TOP):
            names = [r['name'] for r in building['floors'][template]['rooms']]
            self.assertEqual(len(names), len(set(names)), template)

    def test_one_flat_or_a_villa_keeps_its_names(self):
        villa = {'levels': [{'index': 0, 'template': 'g'}],
                 'floors': {'g': {'rooms': [{'id': 'k', 'name': 'مطبخ', 'unit_id': 'villa'}, {'id': 'l', 'name': 'صالة'}]}}}
        self.assertEqual(name_flats(villa), 0)
        self.assertEqual(flat_name('مطبخ الشقة 2', 1), 'مطبخ الشقة 2')


class StoreyWords(unittest.TestCase):
    """L4-2: the notes name a storey as the storey list does («الدور الأول», never «الدور 1»)."""

    def test_floor_names_match_the_storey_list(self):
        self.assertEqual([floor_name(i) for i in (-2, -1, 0, 1, 2, 11, 21)],
                         ['القبو الثاني', 'القبو', 'الدور الأرضي', 'الدور الأول', 'الدور الثاني', 'الدور الحادي عشر',
                          'الدور الحادي والعشرون'])
        self.assertEqual(floors_text([1, 2]), 'الدور الأول والدور الثاني')
        self.assertEqual(floors_text([0, 1, 2]), 'الدور الأرضي، الدور الأول والدور الثاني')

    def test_the_void_notes_say_the_storey_in_words(self):
        messages = [i['message'] for i in blocking(review(model()))]
        self.assertEqual(sorted(m.split(' م) ')[-1].split('.', 1)[0] for m in messages),
                         ['في الدور الأرضي'] * 2 + ['في الدور الأول'] * 2 + ['في الدور الثاني'] * 2)
        self.assertFalse(any('الدور 1' in m or 'الدور 2' in m for m in messages), messages)


class ChatReplies(unittest.TestCase):
    """L4-2: the reply is plain Arabic, never JSON. L4-3: a failed geometry check says what to do."""

    def test_the_live_unclear_reply_reads_as_plain_arabic(self):
        text = plain_reason(LIVE_UNCLEAR)
        self.assertEqual(text, 'لم يتضح المقصود بالمطبخ المطلوب توسيعه في الدور الأول لوجود مطبخين بالاسم نفسه، '
                               'واحد لكل شقة، فلم يُغيَّر شيء بانتظار تحديد الشقة المقصودة.')
        said = chat_unchanged_message(LIVE_UNCLEAR)
        for raw in ('{', '}', '"kind"', 'unclear', '"reason"', '.؛'):
            self.assertNotIn(raw, said)
        self.assertEqual(plain_reason('{"kind": "unclear", "reason": "يوجد مطبخان في الدور الأول، أيهما تقصد؟"}'),
                         'يوجد مطبخان في الدور الأول، أيهما تقصد؟')
        self.assertEqual(plain_reason('{"kind": "unclear", "reason": "يوجد مطبخان في الدور المذك'), 'يوجد مطبخان في الدور المذك…')

    def test_a_failed_geometry_check_says_why_and_what_next(self):
        for text in (S.geometry_failure_message('INVALID_GEOMETRY'),
                     S.chat_failure_message({'kind': 'chat_edit', 'error_code': 'INVALID_GEOMETRY', 'provider_calls': 1})):
            self.assertIn('غرف متداخلة', text)
            self.assertNotIn('القديمة', text)
            self.assertNotIn('غير محفوظة', text)
        self.assertIn('تغيير واحد في كل مرة', S.geometry_failure_message('INVALID_GEOMETRY'))
        self.assertIn('نسختك كما هي', S.chat_failure_message({'kind': 'chat_edit', 'error_code': 'INVALID_GEOMETRY',
                                                               'provider_calls': 1}))


class Packaging(unittest.TestCase):
    """The server image ships what a generation and the review button import."""

    def test_the_image_copy_list_runs_the_void_closer_and_the_flat_names(self):
        import shlex
        import shutil
        import subprocess
        with tempfile.TemporaryDirectory(prefix='acs-image-copy-') as tmp:
            for line in (ROOT / 'Dockerfile').read_text(encoding='utf-8').splitlines():
                words = shlex.split(line, comments=True)
                if not words or words[0] != 'COPY':
                    continue
                for source in words[1:-1]:
                    if source.endswith('.py') or source.endswith('.json'):
                        dest = Path(tmp) / words[-1]
                        if dest.suffix not in ('.py', '.json'):
                            dest = dest / Path(source).name
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(ROOT / source, dest)
            probe = (
                'import json, sys\n'
                'from acs_plan_voids import close_voids\n'
                'from acs_flat_names import name_flats\n'
                'from acs_plan_integrity import interior_voids\n'
                'f = json.loads(sys.stdin.read())\n'
                'm = f["model"]\n'
                'name_flats(m)\n'
                'out, notes = close_voids(m, f["requirements"], f["brief"])\n'
                'assert interior_voids(m) and not interior_voids(out) and len(notes) == 4, notes\n'
                'print("IMAGE: voids closed, flats named")\n')
            run = subprocess.run([sys.executable, '-I', '-c', 'import sys; sys.path.insert(0, %r)\n' % tmp + probe], cwd=tmp,
                                 input=json.dumps(V1), capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr[-1500:])
        self.assertIn('IMAGE: voids closed, flats named', run.stdout)


if __name__ == '__main__':
    unittest.main()
