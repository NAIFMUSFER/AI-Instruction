"""Whole warehouse orders through the quick generator, reviewed by ACS itself.

Audit 2026-12-25: more than half of the planner's ordinary replies came back refused by our own
review. Every room was shrunk alone round its own corner, so the building fell apart and never
grew to the area the brief states; the walls stood on the stated setbacks; a stated truck door
was dropped with no word; the rooms of an upper storey opened into the stair; and a roof cut
beside a taller room stood half a micron over it. The planner's replies are faked: no AI call."""
import contextlib
import copy
import io
import math
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_warehouse_planning as T  # noqa: E402
import acs_life_safety as LS  # noqa: E402
import acs_roof  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import warehouse_planning as WP  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402

PROJECT, OWNER = '11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222'
JOB = '33333333-3333-4333-8333-333333333333'
STREET = {'N': 'شمالي', 'S': 'جنوبي', 'E': 'شرقي', 'W': 'غربي'}


def req(metric, value, **more):
    return {'id': metric, 'metric': metric, 'expected': value, 'source': 'requested', 'evidence': str(value),
            'confirmed': True, **more}


def replies(site, storeys):
    """The planner's faked replies: the outline, then the rooms of each storey. A row of a
    storey: (id, role, name, [x, z, w, d], walls, what else the room carries, or None)."""
    levels, zones, chunks = [], [], []
    for n, (template, rows) in enumerate(storeys):
        levels.append({'index': n, 'id': 'L%d' % n, 'template': template})
        rooms = []
        for rid, role, name, rect, walls, more in rows:
            core = {'core_id': 'core_' + role} if role in ('stairs', 'elevator') else {}
            rooms.append({'id': rid, 'role': role, 'name': name, 'rect': [round(v, 3) for v in rect], 'walls': walls,
                          **core, **copy.deepcopy(more or {})})
        zones += [{'id': r['id'], 'role': r['role'], 'template': template} for r in rooms]
        chunks.append({'rooms': rooms})
    return [{'site': {'w': site[0], 'd': site[1]}, 'floor_height': 6.0, 'wall_h': 5.0, 'wall_t': 0.3, 'levels': levels,
             'meta': {'assumptions': []}, 'zones': zones}] + chunks


def generated(brief, site, rows, upper=(), more=(), top=()):
    """(the plan the customer gets, his page of it with ACS's review, what the planner's worker made)."""
    storeys = [('ground', rows)] + ([('upper', upper)] if upper else []) + ([('top', top)] if top else [])
    needs = [req('site_width_m', site[0]), req('site_depth_m', site[1]), req('level_count', len(storeys)), *more]
    kept, T.BRIEF, folder = T.BRIEF, brief, tempfile.mkdtemp()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            # The worker gets what the brief states as well, as from the service.
            made = T.run_worker(replies(site, storeys), S.stated_rows({'brief': brief, 'requirements': needs}))[0]['building']

            class Runner:
                def run(self, *a, **k):
                    return {'building': copy.deepcopy(made), 'provider_calls': 2}

            db = SQLitePlanStore(Path(folder) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=OWNER)
            store = SQLitePlanStoreAdapter(db)
            command = {'action': 'generate', 'job_id': JOB, 'brief': brief, 'requirements': needs, 'expected_head': None,
                       'option': 'A', 'confirmed': True, 'max_provider_calls': 3}
            with contextlib.suppress(S.PlanNeedsRepair):
                S.generate_and_save(store, PROJECT, OWNER, command, runner=Runner())
            saved = S.workspace(store, PROJECT, OWNER)
            return saved.get(saved.head).model, S.view(store, PROJECT, OWNER), made
    finally:
        T.BRIEF = kept
        shutil.rmtree(folder, ignore_errors=True)


def approvable(view):
    return bool(view['authority']['can_approve_concept'])


def why(view):
    """[(code, message)] of what stops the approval."""
    return [(f.get('code'), f.get('message')) for f in view.get('review_findings') or [] if f.get('severity') != 'advisory']


def doors(plan, rid, template='ground'):
    return [d for r in plan['floors'][template]['rooms'] if r['id'] == rid for d in r.get('doors') or []]


def turned(side, along, deep, rows):
    """``rows``, drawn with the street in the north, on a land whose street is on ``side``."""
    edge = {'N': 'NSEW', 'S': 'SNEW', 'W': 'WENS', 'E': 'EWNS'}[side]
    out = []
    for rid, role, name, (a, b, c, e), walls, more in rows:
        rect = {'N': [a, b, c, e], 'S': [a, deep - b - e, c, e], 'W': [b, a, e, c], 'E': [deep - b - e, a, e, c]}[side]
        more = copy.deepcopy(more)
        for key in ('docks', 'truck_doors'):
            for item in (more or {}).get(key) or []:
                item['edge'] = edge['NSEW'.index(item['edge'])]
        out.append((rid, role, name, rect, walls, more))
    return out


def case(seed):
    """One order and the planner's reply to it, its small slips included (a slot between two
    rooms): (brief, land, rows, rows upstairs, requirements, docks, stated area or None)."""
    r = random.Random(4100 + seed)
    kind = r.choice(('hall', 'front', 'cross', 'cold', 'gate', 'walled', 'offices', 'offices'))
    side, along, deep = r.choice('NSEW'), r.choice((40, 48, 60, 75, 90)), r.choice((60, 75, 90, 110))
    stated = r.choice((None, None, 2, 5))
    s = 0.15 + (stated or 0)
    slot = lambda: r.choice((0, 0, 0.02, 0.15, 0.35, 0.6))
    w = along - 2 * s - r.choice((0, 0, 4))
    court = r.choice((36, 30, 24, 20))
    d = max(18.0, min(deep - court - s, r.uniform(22, 60)))
    z = max(court, deep - s - d) if r.random() < 0.5 else court
    front = round(max(8.0, min(16.0, d * 0.3)), 2)
    docks = min(r.choice((1, 2, 4, 6, 9, 12)), int((w - 1) / 3.8))
    dock = lambda n, edge='N': {'docks': [{'edge': edge, 'count': n}]} if n else None
    x, upper, words, faces = s, [], '', 1
    if kind == 'front':
        office = round(min(11.0, w * 0.25), 2)
        docks = min(docks, int((w - office - 1) / 3.8))
        rows = [('off', 'office', 'مكتب الإدارة', [x, z, office, front * 0.6], 'full', None),
                ('wc', 'staff', 'دورات المياه', [x, z + front * 0.6, office, front * 0.4], 'full', None),
                ('rec', 'receiving', 'الاستلام', [x + office + slot(), z, w - office - 0.6, front], 'none', dock(docks)),
                ('sto', 'storage', 'التخزين', [x, z + front + slot(), w, d - front - 0.6], 'none', None)]
    elif kind == 'cross':
        docks, faces = max(2, docks), 2
        z, d = 20.0, max(18.0, deep - 40.0)
        front = round(d * 0.28, 2)
        rows = [('rec', 'receiving', 'الاستلام', [x, z, w, front], 'none', dock(docks - docks // 2)),
                ('sto', 'storage', 'التخزين', [x, z + front + slot(), w, d - 2 * front - 0.6], 'none', None),
                ('shp', 'shipping', 'الشحن', [x, z + d - front, w, front], 'none', dock(docks // 2, 'S'))]
        words = ' الاستلام من جهة والشحن من الجهة المقابلة.'
    elif kind == 'cold':
        third = round(w / 3, 2)
        rows = [('rec', 'receiving', 'صالة الاستلام', [x, z, w, front], 'none', dock(docks)),
                ('cor', 'corridor', 'ممر الرافعات', [x, z + front + slot(), w, 4], 'none', None)]
        rows += [('c%d' % k, role, name, [x + k * third, z + front + 4.6, third - 0.1, d - front - 4.6], 'full', None)
                 for k, (role, name) in enumerate((('cold_storage', 'غرفة تبريد 1'), ('cold_storage', 'غرفة تبريد 2'),
                                                   ('freezer', 'غرفة تجميد')))]
    elif kind == 'gate':
        rows = [('rec', 'receiving', 'الاستلام والشحن', [x, z, w, front], 'none', dock(docks)),
                ('sto', 'storage', 'التخزين', [x, z + front, w, d - front], 'none', None),
                ('gr', 'guard', 'غرفة الحارس', [x, s, 3.2, 3], 'full', None)]
        words = ' غرفة حارس عند البوابة.'
    elif kind == 'walled':
        docks = max(2, docks)
        rows = [('rec', 'receiving', 'الاستلام', [x, z, w * 0.5, front], 'full', dock(docks - docks // 2)),
                ('shp', 'shipping', 'الشحن', [x + w * 0.5 + slot(), z, w * 0.5 - 0.6, front], 'full', dock(docks // 2)),
                ('sto', 'storage', 'التخزين', [x, z + front + slot(), w - 6, d - front - 0.6], 'none', None),
                ('chg', 'charging', 'شحن الرافعات', [x + w - 6, z + front + slot(), 6, (d - front - 0.6) * 0.5], 'full', None),
                ('wc', 'staff', 'دورة مياه', [x + w - 6, z + front + 0.6 + (d - front - 0.6) * 0.5, 6, 4], 'full', None)]
    elif kind == 'offices':
        # A stair along the back wall, a lift and a washroom beside it, and one corridor before them.
        long, y = round(r.uniform(5.6, 7.4), 2), z + d - 4.8
        core = lambda n: [('st%d' % n, 'stairs', 'الدرج', [x, y + 1.8, long, 3.0], 'full', None),
                          ('lf%d' % n, 'elevator', 'المصعد', [x + long, y + 1.8, 2.4, 3.0], 'full', None)]
        rows = [('rec', 'receiving', 'الاستلام والشحن', [x, z, w, front], 'none', dock(docks)),
                ('sto', 'storage', 'التخزين', [x, z + front + slot(), w, d - front - 4.8 - 0.6], 'none', None), *core(0),
                ('way', 'corridor', 'الممر', [x, y, long + 2.4, 1.8], 'none', None),
                ('pk', 'packing', 'التغليف', [x + long + 2.4, y, w - long - 2.4, 4.8], 'none', None)]
        wide = min(16.0, w - long - 4.6)
        upper = [*core(1), ('wc1', 'bathroom', 'دورة مياه', [x + long + 2.4, y + 1.8, 2.2, 3.0], 'full', None),
                 ('co1', 'corridor', 'الممر', [x, y, long + 4.6 + wide, 1.8], 'full', None),
                 ('of1', 'office', 'مكتب الإدارة', [x + long + 4.6, y + 1.8, wide * 0.5, 3.0], 'full', None),
                 ('of2', 'office', 'مكتب الشحن', [x + long + 4.6 + wide * 0.5, y + 1.8, wide * 0.5, 3.0], 'full', None)]
        r.shuffle(upper)
        words = ' ومكاتب في الدور الأول.'
    else:
        rows = [('rec', 'receiving', 'الاستلام والشحن', [x, z, w, front], 'none', dock(docks)),
                ('sto', 'storage', 'التخزين', [x, z + front + slot(), w, d - front - 0.6], 'none', None)]
    total, area = sum(q[3][2] * q[3][3] for q in rows + upper), None
    if r.random() < 0.65:                                # never more than the land holds behind a truck
        most = 0.93 * (along - 2 * s) * (deep - faces * WP.ARTICULATED_TRUCK_M - (2 - faces) * s)
        area = int(min(total * r.choice((0.7, 0.85, 0.95, 1.1, 1.3)), most) // 10 * 10)
    site = (along, deep) if side in 'NS' else (deep, along)
    brief = '%s على أرض %d × %d م، %d دور، الشارع %s، فيه %d أرصفة تحميل.%s' % (
        'مستودع مبرد' if kind == 'cold' else 'مستودع', *site, 2 if upper else 1, STREET[side], docks, words)
    brief += (' مساحة المبنى %d م².' % area if area else '') + (' الارتداد %d م من كل الجهات.' % stated if stated else '')
    more = [req('dock_count', docks)] + ([req('building_target_area_m2', area)] if area else [])
    return brief, site, turned(side, along, deep, rows), turned(side, along, deep, upper), more, docks, area


def slack(plan, template):
    """The pieces the rooms of a storey fall into, those beside each other within 1 mm as one."""
    rooms, left, out = plan['floors'][template]['rooms'], None, []
    left = list(range(len(rooms)))

    def beside(a, b):
        (x, z, w, d), (u, v, s, t) = rooms[a]['rect'], rooms[b]['rect']
        over = (min(x + w, u + s) - max(x, u), min(z + d, v + t) - max(z, v))
        return min(over) >= -1e-3 and max(over) > 0.05
    while left:
        piece, more = [], [left.pop(0)]
        while more:
            at = more.pop()
            piece.append(rooms[at]['id'])
            near = [k for k in left if beside(at, k)]
            left = [k for k in left if k not in near]
            more += near
        out.append(piece)
    return out


class WholeOrders(unittest.TestCase):
    """The planner's ordinary replies, small slips included. Of the first 340 orders of case(),
    180 were refused by our own review before 2026-12-25; none is now."""

    # Seeds that failed on the way here, beside the first 24: the stair's door on the steps before
    # an open floor (34), a corridor's door not written on the stair behind it (55, 108, 289), a
    # roof over the room beside it (232).
    SEEDS = [*range(24), 34, 55, 108, 232, 289]
    made = {}

    def orders(self):
        for seed in self.SEEDS:
            brief, site, rows, upper, more, docks, area = case(seed)
            if seed not in self.made:
                self.made[seed] = generated(brief, site, rows, upper, more)[:2]
            with self.subTest(seed=seed, brief=brief):
                yield (*self.made[seed], brief, docks, area)

    def test_our_own_review_approves_what_the_generator_drew(self):
        for _, view, _, _, _ in self.orders():
            self.assertTrue(approvable(view), why(view))

    def test_the_docks_and_the_area_are_the_stated_ones(self):
        for plan, _, _, docks, area in self.orders():
            self.assertEqual(WP.dock_doors(plan), docks)
            drawn = sum(r['rect'][2] * r['rect'][3] for t in ('ground', 'upper') for r in plan['floors'].get(t, {}).get('rooms', []))
            if area:
                self.assertAlmostEqual(drawn / area, 1.0, delta=0.005)

    def test_a_storey_is_one_piece_and_the_guards_room_stands_clear_of_it(self):
        for plan, _, _, _, _ in self.orders():
            for template in ('ground', 'upper'):
                if template in plan['floors']:
                    pieces = [p for p in slack(plan, template) if p != ['gr']]
                    self.assertEqual(len(pieces), 1, pieces)
            self.assertFalse(WP.overlaid(plan))
            self.assertTrue(WP.clear_apart(plan))

    def test_the_building_keeps_its_land_its_setbacks_and_a_trucks_length_before_its_docks(self):
        from acs_brief_check import setbacks, stated_setbacks
        for plan, _, brief, _, _ in self.orders():
            left, stated = setbacks(plan), stated_setbacks({}, brief, [])
            self.assertEqual(bool(stated), 'الارتداد' in brief)
            for edge in 'NSEW':
                self.assertGreaterEqual(left[edge], stated.get(edge, 0) - 1e-6, (edge, left, stated))
            for room in plan['floors']['ground']['rooms']:
                for dock in room.get('docks') or []:
                    self.assertGreaterEqual(WP.court_depth(room, dock['edge'], plan['site']), WP.ARTICULATED_TRUCK_M - 1e-6)

    def test_every_closed_room_has_a_door_and_the_floor_two_ways_out(self):
        for plan, _, _, _, _ in self.orders():
            for template in ('ground', 'upper'):
                rooms = plan['floors'].get(template, {}).get('rooms', [])
                into = {d.get('to') for r in rooms for d in r.get('doors') or []}
                for room in rooms:
                    if room.get('walls') == 'full':
                        self.assertTrue(room.get('doors') or room['id'] in into, (template, room['id']))
            self.assertGreaterEqual(len(WP.personnel_exits_of(plan['floors']['ground']['rooms'])), 2)

    def test_the_notes_say_once_what_was_changed(self):
        for plan, _, brief, _, _ in self.orders():
            notes = plan['meta']['assumptions']
            self.assertEqual(len(notes), len(set(notes)))
            self.assertLessEqual(len([n for n in notes if n.startswith(('ضُبطت مقاسات', 'نُقل المبنى بكل أدواره'))]), 1)
            self.assertFalse([n for n in notes if n.startswith('تنبيه')], notes)
            if 'الارتداد' in brief:
                self.assertFalse([n for n in notes if 'لم يتضح مقداره أو جهته' in n])


class LandTooSmall(unittest.TestCase):
    def test_doors_that_do_not_fit_on_one_wall_go_to_the_other(self):
        """Seven doors meant for a wall of 12 m were cut to three, and the other wall was not asked."""
        rows = [('rec', 'receiving', 'الاستلام', [3, 36, 12, 10], 'none', {'docks': [{'edge': 'N', 'count': 7}]}),
                ('shp', 'shipping', 'الشحن', [15, 36, 30, 10], 'none', {'docks': [{'edge': 'N', 'count': 1}]}),
                ('sto', 'storage', 'التخزين', [3, 46, 42, 24], 'none', None)]
        plan, view, _ = generated('مستودع على أرض 48 × 75 م، 1 دور، الشارع شمالي، فيه 8 أرصفة تحميل.', (48, 75), rows, (),
                                  [req('dock_count', 8)])
        self.assertEqual(WP.dock_doors(plan), 8)
        self.assertTrue(approvable(view), why(view))

    def test_land_that_holds_not_both_the_area_and_a_truck_is_said(self):
        """The building was drawn at its area with the truck standing in the street."""
        rows = [('rec', 'receiving', 'الاستلام والشحن', [0.15, 14, 54.7, 23], 'none', {'docks': [{'edge': 'W', 'count': 5}]}),
                ('sto', 'storage', 'التخزين', [0.15, 37, 54.7, 52.85], 'none', None)]
        rows = [(i, role, name, [14 if i == 'rec' else 26, 0.15, 12 if i == 'rec' else 28.85, 89.7], walls, more)
                for i, role, name, _, walls, more in rows]
        plan, view, _ = generated('مستودع على أرض 55 × 90 م، 1 دور، الشارع غربي، فيه 5 أرصفة تحميل. مساحة المبنى 4070 م².',
                                  (55, 90), rows, (), [req('dock_count', 5), req('building_target_area_m2', 4070)])
        drawn = sum(r['rect'][2] * r['rect'][3] for r in plan['floors']['ground']['rooms'])
        self.assertTrue(3380 < drawn < 3445, drawn)      # 55 - 16.5 - 0.15 m deep, 89.7 m wide holds 3440 m2
        note, = [a for a in plan['meta']['assumptions'] if 'مساحة المبنى المطلوبة' in a]
        self.assertIn('4070 م²', note)
        self.assertIn('وسّع الأرض أو عدّل المساحة أو أضف دورًا', note)
        self.assertEqual([code for code, _ in why(view)], ['REQUIREMENT_MISMATCH'])
        self.assertFalse(approvable(view))


class TruckDoors(unittest.TestCase):
    def hall(self, words, docks=0, said=None, rows=None):
        """One dock zone and a store on 50 x 80 m; ``said``: the truck doors the planner's reply names."""
        more = {**({'docks': [{'edge': 'N', 'count': docks}]} if docks else {}), **({'truck_doors': said} if said else {})}
        rows = rows or [('rec', 'receiving', 'الاستلام', [5, 38, 40, 11], 'none', more or None),
                        ('sto', 'storage', 'التخزين', [5, 49, 40, 25], 'none', None)]
        plan, view, _ = generated('مستودع على أرض 50 × 80 م، 1 دور، الشارع شمالي. ' + words, (50, 80), rows, (),
                                  [req('dock_count', docks)] if docks else [])
        drawn = [d['width'] for r in plan['floors']['ground']['rooms'] for d in r.get('doors') or [] if d.get('kind') == 'roller']
        return drawn, [a for a in plan['meta']['assumptions'] if 'شاحنات' in a and 'أرصفة' not in a], view, plan

    def test_a_truck_door_the_planner_left_out_is_drawn_from_the_customers_words(self):
        """Audit 2026-12-25: beside 4 docks it was dropped with no word; with none, 3.7 m for his 5 m."""
        for words, docks, drawn in (('فيه 4 أرصفة تحميل وباب شاحنات أرضي بعرض 5 م.', 4, [5]),
                                    ('باب شاحنات رول عرضه 5 م من الشمال، بدون أرصفة تحميل.', 0, [5]),
                                    ('بابان للشاحنات بعرض 4 م، بدون أرصفة.', 0, [4, 4]),
                                    ('وفيه 3 أرصفة تحميل وباب للشاحنات.', 3, [WP.TRUCK_DOOR_W])):
            with self.subTest(words=words):
                got, notes, view, plan = self.hall(words, docks)
                self.assertEqual(got, drawn)
                self.assertEqual(WP.dock_doors(plan), docks)
                self.assertEqual(['(العدد 2)' in a for a in notes if a.startswith('افتراض: باب شاحنات')], [len(drawn) == 2])
                self.assertFalse([a for a in notes if a.startswith('تنبيه')], notes)
                self.assertTrue(approvable(view), why(view))

    def test_a_truck_door_no_wall_takes_as_asked_is_said_in_his_words(self):
        got, notes, _, _ = self.hall('باب شاحنات بعرض 50 م.', 0, [{'edge': 'N', 'width': 50}])
        self.assertEqual(got, [WP.TRUCK_DOOR_W])
        self.assertIn('تنبيه: طلبت «باب شاحنات بعرض 50 م»، والمرسوم باب بعرض 3.7 م. وسّع الواجهة أو عدّل الطلب.', notes)
        got, notes, _, _ = self.hall('فيه باب شاحنات بعرض 5 م.', 0, [{'edge': 'N', 'width': 4}])
        self.assertEqual((got, [a for a in notes if a.startswith('تنبيه')]), ([5], []), 'his width, not the planner\'s')
        b = {'site': {'w': 20.0, 'd': 20.0}, 'wall_h': 6.0, 'wall_t': 0.3, 'levels': [{'id': 'L0', 'index': 0, 'template': 'g'}],
             'floors': {'g': {'rooms': [{'id': 'r', 'role': 'storage', 'name': 'المخزن', 'rect': [9, 9, 3, 3], 'walls': 'none'}]}}}
        out, notes = WP.layout_docks(b, [], [], 'مخزن صغير وله باب شاحنات بعرض 5 م')
        self.assertEqual(WP.vehicle_doors(out), 0)
        self.assertIn('تنبيه: طلبت «باب شاحنات بعرض 5 م»، ولم يُرسم', notes[0])

    def test_a_truck_door_is_never_drawn_in_an_office(self):
        """26 Dec 2026: only the offices had a wall on the side he asked for, and 17 approvable plans of 3,395 had the door in them."""
        rows = [('rec', 'receiving', 'الاستلام', [29, 10, 9, 40], 'none', {'docks': [{'edge': 'W', 'count': 4}]}),
                ('sto', 'storage', 'التخزين', [38, 10, 30, 40], 'none', None), ('off', 'office', 'مكتب الإدارة', [68, 10, 6, 40], 'full', None)]
        for side, edge in (('الشرق', 'E'), ('الشمال', 'N')):
            with self.subTest(side):
                plan, view, _ = generated('مستودع على أرض 80 × 60 م، 1 دور، الشارع غربي، فيه 4 أرصفة تحميل، وباب شاحنات من %s. مساحة المبنى 1800 م².' % side,
                                          (80, 60), rows, (), [req('dock_count', 4, evidence='4'), req('building_target_area_m2', 1800)])
                drawn = [(r['id'], d['edge']) for r in plan['floors']['ground']['rooms'] for d in r.get('doors') or [] if d.get('name') == 'باب شاحنات']
                self.assertEqual(len(drawn), 1, drawn)
                self.assertIn(drawn[0][0], ('rec', 'sto'))
                told = [n for n in plan['meta']['assumptions'] if n.startswith('تنبيه: طلبت «باب شاحنات من %s»' % side)]
                self.assertEqual(len(told), int(drawn[0][1] != edge), told)
                self.assertTrue(approvable(view), why(view))

    def beside(self, words, room, said=None, area=None):
        """[(room, side)] of the truck doors, their warnings and his page: a receiving hall on the north street,
        a store behind it, and ``room`` and the offices along the east side."""
        rows = [('rec', 'receiving', 'الاستلام والشحن', [10, 36, 38, 14], 'none', {'docks': [{'edge': 'N', 'count': 3}]}),
                ('sto', 'storage', 'التخزين', [10, 50, 38, 18], 'none', None), room,
                ('off', 'office', 'مكتب الإدارة', [48, 36, 14, 14], 'full', {'truck_doors': said} if said else None)]
        plan, view, _ = generated('مستودع على أرض 82 × 80 م، 1 دور، الشارع شمالي، فيه 3 أرصفة تحميل%s.%s' % (
            words, ' مساحة المبنى %d م².' % area if area else ''), (82, 80), rows, (),
            [req('dock_count', 3)] + ([req('building_target_area_m2', area)] if area else []))
        return ([(r['id'], d['edge']) for r in plan['floors']['ground']['rooms'] for d in r.get('doors') or []
                 if d.get('name') == 'باب شاحنات'],
                [n for n in plan['meta']['assumptions'] if n.startswith('تنبيه: طلبت «باب')], view)

    def test_a_hall_keeps_its_truck_door_whatever_words_its_name_holds(self):
        """26 Dec 2026: «تخزين الأبواب» holds «بواب», so the store was taken for a doorman's room: its truck door went
        to another side and its area was held. So did a workshop, whose role is that of a service room, a loading way,
        whose role is a corridor's, and a store 4.8 m wide."""
        for role, name, width in (('storage', 'تخزين الأبواب والنوافذ', 14), ('storage', 'تخزين المغاسل والأدوات الصحية', 14),
                                  ('storage', 'تخزين معدات الأمن والسلامة', 14), ('maintenance', 'ورشة صيانة الشاحنات', 14),
                                  ('hall', 'صالة', 14), ('corridor', 'ممر التحميل', 14), ('storage', 'مخزن جانبي', 4.8),
                                  ('maintenance', 'ورشة الأبواب', 14), ('maintenance', 'صالة إنتاج المغاسل', 14),
                                  ('circulation', 'ممر بوابة الشاحنات', 14), ('maintenance', 'مخزن قطع الغيار', 14),
                                  ('maintenance', 'غرفة ورشة الصيانة', 14), ('circulation', 'ممر الشحن', 14)):
            with self.subTest(role=role, name=name):
                got, told, view = self.beside('، وباب شاحنات من الشرق', ('x', role, name, [48, 50, width, 18], 'full', None))
                self.assertEqual((got, told), ([('x', 'E')], []))
                self.assertTrue(approvable(view), why(view))

    def test_no_truck_door_opens_into_a_room_of_people_or_of_plant(self):
        """Beside the offices it went into the electrical room, with no word; and into the office itself where the
        planner's reply put it there. «وسّع الواجهة» helps nobody where no hall stands on that side."""
        for role, name in (('electrical', 'غرفة الكهرباء'), ('prayer', 'مصلى'), ('maintenance', 'غرفة الخدمات'), ('staff', 'دورات المياه')):
            with self.subTest(role=role):
                got, told, view = self.beside('، وباب شاحنات من الشرق', ('x', role, name, [48, 50, 14, 18], 'full', None))
                self.assertEqual((got, told), ([('rec', 'N')], [
                    'تنبيه: طلبت «باب شاحنات من الشرق»، والمرسوم باب بعرض 3.7 م على الواجهة الشمالية، لأن الواجهة الشرقية لا تقع '
                    'عليها صالة تدخلها شاحنة. اطلب صالة على الواجهة الشرقية أو عدّل الطلب.']))
                self.assertTrue(approvable(view), why(view))
        with self.subTest('its side is kept where a store stands there, in words nobody read'):
            got, told, _ = self.beside('، ومدخل للشاحنات من الشرق', ('x', 'storage', 'مخزن جانبي', [48, 50, 14, 18], 'full', None), [{'edge': 'E'}])
            self.assertEqual((got, told), ([('x', 'E')], []))
        with self.subTest('two sides'):
            plan, _, _ = generated('مستودع على أرض 80 × 80 م، 1 دور، الشارع جنوبي، فيه 4 أرصفة تحميل، وبابان للشاحنات، واحد من الشرق وواحد من الغرب.', (80, 80), [
                ('rec', 'receiving', 'الاستلام والشحن', [8, 30, 40, 14], 'none', {'docks': [{'edge': 'S', 'count': 4}]}),
                ('sto', 'storage', 'التخزين', [8, 12, 40, 18], 'none', None), ('off', 'office', 'مكاتب الإدارة', [48, 12, 6, 32], 'full', None),
                ('of2', 'office', 'مكاتب المبيعات', [2, 12, 6, 32], 'full', None)], (), [req('dock_count', 4)])
            told = [n for n in plan['meta']['assumptions'] if n.startswith('تنبيه: طلبت «بابان')]
            self.assertEqual(len(told), 1, plan['meta']['assumptions'])
            self.assertIn('لأن الواجهتين الشرقية والغربية لا تقع عليهما صالة تدخلها شاحنة. اطلب صالة على الواجهتين الشرقية والغربية', told[0])
        for words in ('', '، وباب شاحنات'):
            with self.subTest(planner='office', words=words):
                got, told, _ = self.beside(words, ('x', 'staff', 'استراحة', [48, 50, 14, 18], 'full', None), [{'edge': 'E'}])
                self.assertEqual(([room for room, _ in got], told), (['rec'], []))

    def test_a_guards_room_and_a_washroom_are_known_by_role_or_by_name(self):
        for role, name, wc, guard in (
                ('staff', 'دورات مياه', 1, 0), ('office', 'حمامات العمال', 1, 0), ('warehouse_restroom', 'خدمات', 1, 0),
                ('storage_wc', 'دورة مياه', 1, 0), ('staff', 'غرفة البواب', 0, 1), ('', 'بوابة الدخول', 0, 1),
                ('office', 'غرفة الحارس', 0, 1), ('warehouse_guard', 'غرفة', 0, 1), ('staff', 'مكتب الأمن', 0, 1),
                ('staff', 'غرفة أمن بوابة الشاحنات', 0, 1), ('other', 'غرفة بوابة الشاحنات', 0, 1), ('office', 'غرفة أمن البوابات', 0, 1),
                ('maintenance', 'ورشة الأبواب', 0, 0), ('maintenance', 'غرفة ورشة البوابات', 0, 0), ('storage', 'مخزن معدات الأمن', 0, 0),
                ('circulation', 'بوابة الشاحنات', 0, 0), ('circulation', 'ممر بوابة الشاحنات', 0, 0), ('', 'مخزن المغاسل', 0, 0),
                ('hall', 'صالة الأبواب', 0, 0), ('maintenance', 'صيانة البوابات', 0, 0), ('security_store', 'المعدات', 0, 0),
                ('circulation', 'ممر دورات المياه', 0, 0), ('office', 'المكاتب ودورات المياه', 0, 0)):
            with self.subTest(role=role, name=name):
                room = {'id': 'x', 'role': role, 'name': name, 'rect': [0, 0, 6, 6]}
                self.assertEqual((WP._is_wc(room), WP._is_guard(room)), (bool(wc), bool(guard)))

    def test_rooms_behind_a_corridor_named_for_the_washrooms_open_into_it(self):
        """26 Dec 2026: read as a washroom itself, «ممر دورات المياه» upstairs left both washrooms with no door, and a plan
        approved before was refused."""
        for name in ('ممر دورات المياه', 'ممر الخدمات'):
            with self.subTest(name=name):
                stair = lambda i: ('st%d' % i, 'stairs', 'الدرج', [48, 50, 7, 3.6], ['N', 'S', 'E'], None)
                plan, view, _ = generated('مستودع على أرض 80 × 80 م، 2 دور، الشارع شمالي، فيه 4 أرصفة تحميل. ومكتب ودورات مياه في الدور الأول.', (80, 80), [
                    ('rec', 'receiving', 'الاستلام والشحن', [8, 36, 40, 14], 'none', {'docks': [{'edge': 'N', 'count': 4}]}),
                    ('sto', 'storage', 'التخزين', [8, 50, 40, 18], 'none', None), ('off', 'office', 'مكاتب الاستقبال', [48, 36, 10, 14], 'full', None),
                    stair(0), ('ele', 'electrical', 'غرفة الكهرباء', [55, 50, 3, 3.6], 'full', None),
                    ('x', 'storage', 'مخزن المواد', [48, 53.6, 10, 14.4], 'full', None)], [
                    ('sto2', 'storage', 'تخزين علوي', [8, 50, 40, 18], 'none', None), stair(1), ('of1', 'office', 'مكتب الإدارة', [48, 53.6, 10, 6.4], 'full', None),
                    ('co1', 'circulation', name, [48, 60, 10, 2], 'full', None), ('w1', 'staff', 'دورة مياه الرجال', [48, 62, 5, 6], 'full', None),
                    ('w2', 'staff', 'دورة مياه النساء', [53, 62, 5, 6], 'full', None)], [req('dock_count', 4)])
                self.assertTrue(approvable(view), why(view))
                wash = {r['id']: [d['edge'] for d in r['doors']] for r in plan['floors'][plan['levels'][1]['template']]['rooms'] if r['id'] in ('w1', 'w2')}
                self.assertEqual((len(wash['w1']), wash['w2']), (1, ['N']))

    def test_a_store_of_doors_or_basins_is_fitted_to_the_stated_area(self):
        """The same names kept the store at the size the planner drew: 1,300 m² asked, 1,800 drawn, refused."""
        for role, name in (('storage', 'تخزين الأبواب والنوافذ'), ('storage', 'تخزين المغاسل والأدوات الصحية'), ('maintenance', 'صالة تجميع الأبواب')):
            with self.subTest(name=name):
                rows = [('rec', 'receiving', 'الاستلام والشحن', [10, 36, 44, 14], 'none', {'docks': [{'edge': 'N', 'count': 3}]}),
                        ('sto', role, name, [10, 50, 44, 22], 'none', None),
                        ('off', 'office', 'مكتب الإدارة', [54, 36, 6, 20], 'full', None),
                        ('wc', 'staff', 'دورات المياه', [54, 56, 6, 16], 'full', None)]
                _, view, _ = generated('مستودع على أرض 70 × 90 م، 1 دور، الشارع شمالي، فيه 3 أرصفة تحميل. مساحة المبنى 1300 م².',
                                       (70, 90), rows, (), [req('dock_count', 3), req('building_target_area_m2', 1300)])
                self.assertTrue(approvable(view), why(view))

    def test_a_refused_truck_door_is_not_drawn_and_its_absence_blocks_nothing(self):
        for words in ('بدون باب شاحنات وبدون أرصفة، دخول للأفراد فقط.', 'لا نحتاج أبوابًا للشاحنات ولا أرصفة.'):
            with self.subTest(words=words):
                got, notes, view, _ = self.hall(words)
                self.assertEqual((got, notes), ([], []))
                self.assertTrue(approvable(view), why(view))
        # The planner's reply holds one all the same: his words win (checker, 2026-12-26).
        for words in ('فيه 3 أرصفة تحميل، بدون باب شاحنات.', 'فيه 3 أرصفة تحميل ولا نريد أبوابًا للشاحنات.'):
            with self.subTest(words=words):
                got, notes, view, plan = self.hall(words, 3, [{'edge': 'W', 'width': 5}])
                self.assertEqual((got, notes, WP.dock_doors(plan)), ([], [], 3))
                self.assertTrue(approvable(view), why(view))
        self.assertEqual(self.hall('فيه 3 أرصفة تحميل.', 3, [{'edge': 'W', 'width': 5}])[0], [5], 'his words say nothing of one')

    def test_what_is_said_of_the_truck_door_is_read_from_its_own_clause(self):
        street = 'مستودع على أرض 40 × 60 م، الشارع شمالي. '
        for words, *read in (
                ('أبواب تحميل للشاحنات عدد 4', None), ('باب الأفراد بعيد عن الشاحنات', None), ('بوابة للشاحنات في السور', None),
                ('بدون باب شاحنات', False), ('بدون باب شاحنات من الشمال', None),
                ('بدون أرصفة، وباب شاحنات واحد', ('باب شاحنات', None, None, '', 1)),
                ('3 أبواب للشاحنات 4 × 5.5 م', ('3 أبواب للشاحنات 4 × 5.5 م', 4, 5.5, '', 3)),
                ('باب شاحنات في الجهة الشرقية بعرض 5 م', ('باب شاحنات في الجهة الشرقية بعرض 5 م', 5, None, 'E', 1)),
                ('وباب للشاحنات على الشارع الشمالي عرضه 4.5 متر', ('باب للشاحنات على الشارع الشمالي عرضه 4.5 متر', 4.5, None, 'N', 1)),
                ('باب شاحنات، عرضه 5 م وارتفاعه 5.5 م، ومكتب 4 × 6 م', ('باب شاحنات، عرضه 5 م وارتفاعه 5.5 م', 5, 5.5, '', 1)),
                ('باب بعرض 450 سم للشاحنات', ('باب بعرض 450 سم للشاحنات', 4.5, None, '', 1)),
                ('باب شاحنات بعرض خمسة أمتار', ('باب شاحنات بعرض خمسة أمتار', 5, None, '', 1)),
                ('من الشرق باب شاحنات ومكتب بعرض 7 م', ('باب شاحنات', None, None, 'E', 1)),
                ('باب شاحنات في غرفة الاستلام 5 × 6 م', ('باب شاحنات', None, None, '', 1)),        # the room's size
                ('باب شاحنات على شارع شمالي عرض 20 م', ('باب شاحنات على شارع شمالي', None, None, 'N', 1)),        # the street's
                ('باب شاحنات خلفي', ('باب شاحنات خلفي', None, None, 'S', 1)),
                ('بابان للشاحنات واحد من الشمال وواحد من الشرق', ('بابان للشاحنات واحد من الشمال وواحد من الشرق', None, None, 'NE', 2)),
                ('باب شاحنات من الشمال وباب شاحنات من الغرب بعرض 4 م', ('باب شاحنات من الشمال', None, None, 'N', 1),
                 ('باب شاحنات من الغرب بعرض 4 م', 4, None, 'W', 1)),
                ('فيه باب شاحنات. باب الشاحنات من الشرق بعرض 5 م.', ('باب الشاحنات من الشرق بعرض 5 م', 5, None, 'E', 1))):
            with self.subTest(words=words):
                got = WP.truck_door_said(street + words)
                self.assertEqual([(o['said'], o['width'], o['height'], ''.join(o['sides']), o['many']) for o in got] if got else [got], read)

    def test_the_side_the_size_and_the_number_the_customer_states_are_drawn(self):
        """Each of them was dropped with no word: his side, his width past «على الشارع»، a second door
        beside the planner's one, and the height (checker, 2026-12-26)."""
        for words, docks, said, drawn in (
                ('باب شاحنات في الجهة الشرقية بعرض 5 م، بدون أرصفة.', 0, None, [('E', 5, 4.5)]),
                ('فيه 3 أرصفة تحميل وباب للشاحنات على الشارع الشمالي عرضه 4.5 متر.', 3, None, [('N', 4.5, 4.5)]),
                ('فيه 3 أرصفة تحميل وباب للشاحنات على الشارع الشمالي عرضه 4.5 متر.', 3, [{'edge': 'W', 'width': 4.5}], [('N', 4.5, 4.5)]),
                ('بابان للشاحنات بعرض 5 م، بدون أرصفة.', 0, [{'edge': 'N', 'width': 5}], [('N', 5, 4.5)] * 2),
                ('باب شاحنات واحد، بدون أرصفة.', 0, [{'edge': 'N', 'width': 5}, {'edge': 'W', 'width': 5}], [('N', 5, 4.5)]),
                ('بابان للشاحنات واحد من الشمال وواحد من الغرب، بدون أرصفة.', 0, [{'edge': 'N'}], [('N', 3.7, 4.5), ('W', 3.7, 4.5)]),
                ('باب للشاحنات 4 × 4 م، بدون أرصفة.', 0, None, [('N', 4, 4)])):
            with self.subTest(words=words, said=said):
                _, notes, view, plan = self.hall(words, docks, said)
                self.assertEqual([(d['edge'], d['width'], d['height']) for r in plan['floors']['ground']['rooms']
                                  for d in r.get('doors') or [] if d.get('kind') == 'roller'], drawn)
                self.assertEqual([a for a in notes if a.startswith('تنبيه')], [])
                self.assertEqual(WP.dock_doors(plan), docks)
                self.assertTrue(approvable(view), why(view))

    def test_what_the_walls_do_not_take_is_told_with_what_is_drawn(self):
        for words, docks, told in (
                ('باب رول للشاحنات 4×5 م، بدون أرصفة.', 0,          # the walls are 5 m high
                 'تنبيه: طلبت «باب رول للشاحنات 4×5 م»، والمرسوم باب بعرض 4 م وارتفاع 4.5 م. ارفع جدار الدور أو عدّل الطلب.'),
                ('فيه 9 أرصفة تحميل وباب شاحنات من الشمال بعرض 12 م.', 9,
                 'تنبيه: طلبت «باب شاحنات من الشمال بعرض 12 م»، والمرسوم باب بعرض 12 م على الواجهة الجنوبية. وسّع الواجهة أو عدّل الطلب.')):
            with self.subTest(words=words):
                self.assertEqual([a for a in self.hall(words, docks)[1] if a.startswith('تنبيه')], [told])

    def test_the_planner_may_state_truck_doors_on_any_zone(self):
        """Beside docks, on the store's own wall, the width as the planner states it."""
        rows = [('rec', 'receiving', 'الاستلام', [5, 38, 40, 11], 'none', {'docks': [{'edge': 'N', 'count': 4}]}),
                ('sto', 'storage', 'التخزين', [5, 49, 40, 25], 'none', {'truck_doors': [{'edge': 'E', 'width': 4.5}]})]
        got, notes, view, plan = self.hall('فيه 4 أرصفة تحميل.', 4, rows=rows)
        self.assertEqual(got, [4.5])
        door, = [d for d in doors(plan, 'sto') if d.get('kind') == 'roller']
        self.assertEqual((door['edge'], door['height']), ('E', WP.TRUCK_DOOR_H))
        self.assertEqual(WP.dock_doors(plan), 4)
        self.assertFalse([a for a in notes if a.startswith('تنبيه')], notes)
        self.assertTrue(approvable(view), why(view))

    def test_a_closed_room_with_a_truck_door_keeps_its_door_into_the_building(self):
        """26 Dec 2026: the truck door drawn in a closed receiving hall, or behind a cold room, was read as
        that room's way in, so it got no other: what was unloaded there could not reach the store."""
        hall = [('rec', 'receiving', 'الاستلام', [5, 38, 40, 11], 'full', None),
                ('sto', 'storage', 'التخزين', [5, 49, 40, 25], 'none', None)]
        cold = [('rec', 'receiving', 'صالة الاستلام', [5, 34, 40, 12], 'none', None),
                ('cor', 'corridor', 'الممر', [5, 46, 40, 4], 'none', None),
                ('c1', 'cold_storage', 'غرفة تبريد 1', [5, 50, 20, 14], 'full', None),
                ('c2', 'cold_storage', 'غرفة تبريد 2', [25, 50, 20, 14], 'full', None)]
        for words, docks, rows, shut in (('فيه 2 أرصفة تحميل وباب شاحنات بعرض 5 م.', 2, hall, ['rec']),
                                         ('بدون أرصفة تحميل.', 0, hall, ['rec']),
                                         ('مبرد، فيه 2 أرصفة تحميل وباب شاحنات من الجنوب بعرض 4 م.', 2, cold, ['c1', 'c2'])):
            with self.subTest(words=words, room=shut[0]):
                got, _, view, plan = self.hall(words, docks, rows=copy.deepcopy(rows))
                self.assertEqual(len(got), 1, 'the truck door is drawn')
                self.assertTrue(any(d.get('kind') == 'roller' for rid in shut for d in doors(plan, rid)), 'and stands in a closed room')
                for rid in shut:
                    inside = [d for d in doors(plan, rid) if d.get('kind') != 'roller' and d.get('to') != 'outside']
                    self.assertEqual([d['width'] for d in inside], [WP.ROOM_DOOR_W], rid)
                self.assertTrue(approvable(view), why(view))

    def test_a_warehouse_with_no_docks_gets_one_way_in_for_a_truck(self):
        """No dock and no truck door in the brief: one is drawn and told as our assumption."""
        got, _, view, plan = self.hall('للتخزين الجاف.')
        self.assertEqual(got, [WP.TRUCK_DOOR_W])
        self.assertEqual(len([a for a in plan['meta']['assumptions']
                              if 'لأن المستودع بلا أرصفة تحميل ولا بد أن تدخله شاحنة' in a]), 1)
        self.assertTrue(approvable(view), why(view))


class DoorsUpstairs(unittest.TestCase):
    """The doors of an upper storey followed the order the rooms were listed in: a washroom, a
    store or the lift listed before the corridor opened into the stair, and the review refused
    the building (2026-12-25)."""
    X, Z, L = 2.3, 36.0, 6.0

    def block(self, storey):
        """A corridor, two offices before it; the stair, a washroom and a store behind it."""
        x, z, stair = self.X, self.Z, self.L
        return {'st': ('st%d' % storey, 'stairs', 'الدرج', [x, z + 5.2, stair, 3.0], 'full', None),
                'lf': ('lf%d' % storey, 'elevator', 'المصعد', [x + stair, z + 5.2, 2.0, 3.0], 'full', None),
                'wc': ('wc%d' % storey, 'bathroom', 'دورة مياه', [x + stair + 2, z + 5.2, 1.8, 3.0], 'full', None),
                'ar': ('ar%d' % storey, 'storage', 'الأرشيف', [x + stair + 3.8, z + 5.2, 8.2 - stair, 3.0], 'full', None),
                'co': ('co%d' % storey, 'corridor', 'الممر', [x, z + 3.6, 12, 1.6], 'full', None),
                'o1': ('o1%d' % storey, 'office', 'مكتب الشحن', [x, z, 6, 3.6], 'full', None),
                'o2': ('o2%d' % storey, 'office', 'مكتب الإدارة', [x + 6, z, 6, 3.6], 'full', None)}

    def made(self, order):
        x, z = self.X, self.Z
        halls = [('rec', 'receiving', 'الاستلام والشحن', [x + 12, z, 40, 12], 'none', {'docks': [{'edge': 'N', 'count': 4}]}),
                 ('sto', 'storage', 'التخزين', [x, z + 12, 52, 24], 'none', None),
                 ('sm', 'storage', 'مناولة', [x, z + 8.2, 12, 3.8], 'none', None)]
        return generated('مستودع على أرض 60 × 80 م، 2 دور، الشارع شمالي، فيه 4 أرصفة تحميل، ومكاتب في الدور الأول.',
                         (60, 80), halls + [self.block(0)[k] for k in order], [self.block(1)[k] for k in order],
                         [req('dock_count', 4)])

    def test_the_order_of_the_rooms_changes_no_door(self):
        names, seen = ['st', 'lf', 'wc', 'ar', 'co', 'o1', 'o2'], []
        orders = [names, names[::-1], ['wc', 'st', 'ar', 'o1', 'co', 'lf', 'o2'], ['lf', 'ar', 'st', 'wc', 'o2', 'o1', 'co']]
        for order in orders:
            with self.subTest(order=order):
                plan, view, _ = self.made(order)
                upper = {r['id']: r for r in plan['floors']['upper']['rooms']}
                for room in ('lf1', 'wc1', 'ar1', 'o11', 'o21'):
                    self.assertEqual([d.get('to') for d in upper[room]['doors']], ['co1'], room)
                self.assertIn('st1', [d.get('to') for d in upper['co1']['doors']])
                self.assertFalse([w for w in why(view) if w[0] != 'MISSING_SOURCE_EVIDENCE'])
                # The planner named no shaft here: the stair and the lift are still one on both storeys.
                shafts = [{r['core_id']: r['rect'] for r in plan['floors'][f]['rooms'] if r['role'] in ('stairs', 'elevator')}
                          for f in ('ground', 'upper')]
                self.assertEqual((len(shafts[0]), shafts[0]), (2, shafts[1]))
                seen.append({room: sorted((d['edge'], round(d['offset'], 3), d['width']) for d in r['doors'])
                             for room, r in upper.items()})
        self.assertTrue(all(one == seen[0] for one in seen), seen)

    def test_a_room_with_no_passage_beside_it_still_gets_its_door(self):
        """The stair is the last way in, never the first: a storey of one office beside it keeps one."""
        rows = [('st1', 'stairs', 'الدرج', [2, 60, 3.3, 7], 'full', None), ('o2', 'office', 'مكاتب', [5.3, 60, 16, 7], 'full', None),
                ('wc1', 'bathroom', 'دورة مياه', [21.3, 60, 2, 7], 'full', None)]
        rooms = [dict(id=i, role=role, name=name, rect=rect, walls=walls) for i, role, name, rect, walls, _ in rows]
        for order in (rooms, rooms[::-1]):
            b = {'site': {'w': 40.0, 'd': 70.0}, 'floor_height': 5.0, 'wall_h': 4.5, 'wall_t': 0.3, 'meta': {'type': 'warehouse'},
                 'levels': [{'id': 'L0', 'index': 0, 'template': 'ground', 'elevation': 0.0},
                            {'id': 'L1', 'index': 1, 'template': 'upper', 'elevation': 5.0}],
                 'floors': {'ground': {'rooms': [dict(id='sto', role='storage', name='التخزين', rect=[2, 36, 36, 24], walls='none')]},
                            'upper': {'rooms': copy.deepcopy(order)}}}
            placed = WP.place_openings(b)[0]
            self.assertEqual([d['to'] for d in doors(placed, 'o2', 'upper') if d.get('to')], ['st1'])
            self.assertEqual([d.get('to') for d in doors(placed, 'wc1', 'upper')], ['o2'])


def cut_off(plan, template):
    """The rooms of a storey nobody reaches: from its doors to the outside on the ground, from its
    stair above it, through every door and between open zones side by side."""
    rooms, ground = plan['floors'][template]['rooms'], template == 'ground'
    ids, near = {r['id'] for r in rooms}, {r['id']: set() for r in rooms}
    todo = [r['id'] for r in rooms if (any(d.get('to') == 'outside' for d in r.get('doors') or []) if ground
                                       else r['role'] == 'stairs')]
    for r in rooms:
        for d in r.get('doors') or []:
            if d.get('to') in ids:
                near[r['id']].add(d['to'])
                near[d['to']].add(r['id'])
        for o in rooms:
            if o is not r and r['walls'] == o['walls'] == 'none' and any(hi - lo > 0.8 for _, lo, hi in WP._shared(r, o)):
                near[r['id']].add(o['id'])
    seen = set(todo)
    while todo:
        more = near[todo.pop()] - seen
        seen |= more
        todo += more
    return sorted(ids - seen)


class OneLandingEnd(unittest.TestCase):
    """A stair has its floor landing at one end of its room, the same end on every storey. The doors
    were chosen a storey at a time: the ground door opened into the store behind the stair while the
    corridor above met it at the front, and a corridor that met it in the middle of its long side opened
    onto the steps. Every such building was refused (2026-12-26)."""
    X, Z, W, D = 6.15, 40.0, 40.0, 26.0

    def block(self, kind, n, long, walls='full'):
        """One storey of an office block 12 m wide at the building's west end, its stair ``long`` m long."""
        x, z = self.X, self.Z
        st = lambda a, b, c, d: ('st%d' % n, 'stairs', 'الدرج', [a, b, c, d], 'full', None)
        room = lambda i, role, name, rect: ('%s%d' % (i, n), role, name, rect, 'full', None)
        way = lambda rect: ('co%d' % n, 'corridor', 'الممر', rect, walls, None)
        if kind == 'between':          # a corridor between two offices, the stair closing its end
            return [st(x + 4.5, z + 7, 3, long), way([x + 4.5, z, 3, 7]), room('oa', 'office', 'مكتب الشحن', [x, z, 4.5, 7 + long]),
                    room('ob', 'office', 'مكتب الإدارة', [x + 7.5, z + 3, 4.5, 4 + long]),
                    room('wc', 'bathroom', 'دورة مياه', [x + 7.5, z, 4.5, 3])]
        if kind == 'corner':           # the stair on the outer wall, wider than the corridor before it
            return [st(x, z + 7, 3, long), way([x, z, 2, 7]), room('oa', 'office', 'مكتب الشحن', [x + 2, z, 10, 7]),
                    room('ob', 'office', 'مكتب الإدارة', [x + 3, z + 7, 5.4, long]),
                    room('wc', 'bathroom', 'دورة مياه', [x + 8.4, z + 7, 3.6, long])]
        y = self.Z + self.D - long     # 'side': the corridor meets the stair past the lift, in the middle of its side
        lift = room('lf', 'elevator', 'المصعد', [x + 3.2, y, 2.4, 2.4])
        if not n:
            return [st(x, y, 3.2, long), lift, ('stg', 'storage', 'مخزن صغير', [x + 3.2, y + 2.4, 2.4, long - 2.4], 'full', None),
                    ('pk', 'packing', 'التغليف', [x + 5.6, y, self.W - 5.6, long], 'none', None)]
        return [st(x, y, 3.2, long), lift, way([x + 3.2, y + 2.4, 14, 1.8]), room('oa', 'office', 'مكتب الشحن', [x + 5.6, y, 5, 2.4]),
                room('ob', 'office', 'مكتب الإدارة', [x + 3.2, y + 4.2, 6, long - 4.2])]

    def order(self, kind, side='N', long=6.4, storeys=2, walls='full'):
        x, z, w, d = self.X, self.Z, self.W, self.D
        rows = self.block(kind, 0, long, walls)
        dock = {'docks': [{'edge': 'N', 'count': 4}]}
        if kind == 'side':
            rows += [('rec', 'receiving', 'الاستلام والشحن', [x, z, w, 10], 'none', dock),
                     ('sto', 'storage', 'التخزين', [x, z + 10, w, d - 10 - long], 'none', None)]
        else:
            rows += [('rec', 'receiving', 'الاستلام والشحن', [x + 12, z, w - 12, 10], 'none', dock),
                     ('sto', 'storage', 'التخزين', [x + 12, z + 10, w - 12, d - 10], 'none', None),
                     ('sb', 'storage', 'مخزن خلفي', [x, z + 7 + long, 12, d - 7 - long], 'none', None)]
        land = (52, 72)
        upper = [turned(side, *land, self.block(kind, n, long)) for n in range(1, storeys)]
        site = land if side in 'NS' else land[::-1]
        brief = 'مستودع على أرض %d × %d م، %d دور، الشارع %s، فيه 4 أرصفة تحميل، ومكاتب في الأدوار العلوية.' % (
            *site, storeys, STREET[side])
        return (*generated(brief, site, turned(side, *land, rows), upper[0], [req('dock_count', 4)], *upper[1:]), upper)

    def checked(self, plan, view, storeys):
        from acs_plan_drafting import drawn_room_stairs
        self.assertTrue(approvable(view), why(view))
        ends = [(item['frame']['along_x'], item['frame']['end']) for _, _, item, _ in drawn_room_stairs(plan)]
        self.assertEqual((len(ends), len(set(ends))), (storeys, 1), ends)
        for template in ('ground', 'upper', 'top')[:storeys]:
            self.assertEqual(cut_off(plan, template), [], template)

    def test_the_ground_door_is_at_the_end_the_corridor_upstairs_meets(self):
        for kind in ('between', 'corner'):
            for side, long, storeys, walls in (('N', 6.4, 2, 'full'), ('S', 5.4, 3, 'full'), ('W', 7.0, 2, 'full'),
                                               ('E', 6.0, 3, 'none'), ('S', 6.4, 2, 'none')):
                with self.subTest(kind=kind, side=side, long=long, storeys=storeys, walls=walls):
                    plan, view, _, _ = self.order(kind, side, long, storeys, walls)
                    self.checked(plan, view, storeys)
                    for k, template in enumerate(('ground', 'upper', 'top')[:storeys]):
                        to = {d.get('to') for d in doors(plan, 'st%d' % k, template) + doors(plan, 'co%d' % k, template)}
                        self.assertTrue(to & {'st%d' % k, 'co%d' % k}, 'the stair opens into the corridor')
                        self.assertNotIn('sb', to)

    def test_a_corridor_in_the_middle_of_the_stairs_side_is_carried_to_its_landing(self):
        for side, long in (('N', 6.0), ('S', 7.2), ('W', 6.6), ('E', 6.6)):
            with self.subTest(side=side, long=long):
                plan, view, _, (rows,) = self.order('side', side, long)
                self.checked(plan, view, 2)
                upper = {r['id']: r for r in plan['floors']['upper']['rooms']}
                lobby = upper['stair_lobby']
                self.assertEqual((lobby['role'], lobby['name'], min(lobby['rect'][2:])), ('corridor', 'ردهة الدرج', 1.5))
                self.assertIn('st1', {d.get('to') for d in lobby['doors']})
                self.assertEqual(len(doors(plan, 'st1', 'upper')), 1, 'the stair opens into the strip alone')
                told = [a for a in plan['meta']['assumptions'] if 'ردهة الدرج' in a]
                self.assertIn('أُضيفت «ردهة الدرج» بعرض 1.5 م من «مكتب الإدارة» في الدور الأول، ليصل الممر إلى بسطة الدرج لا إلى '
                              'درجاته؛ راجع مقاس الغرفة.', told)
                self.assertEqual(len(slack(plan, 'upper')), 1)
                # The way out from upstairs is not through the small store alone.
                self.assertIn('outside', {d.get('to') for d in doors(plan, 'st0')})

    def test_the_offices_the_customer_measured_give_no_strip(self):
        """A room's stated least area is kept: the stair then opens into that office at its landing."""
        rows = self.block('side', 1, 6.8)
        rooms = lambda some: [dict(id=i, role=role, name=name, rect=[round(v, 3) for v in rect], walls=walls)
                              for i, role, name, rect, walls, _ in some]
        plan = {'site': {'w': 52.0, 'd': 72.0}, 'floor_height': 6.0, 'wall_h': 5.0, 'wall_t': 0.3, 'meta': {'type': 'warehouse'},
                'levels': [{'id': 'L0', 'index': 0, 'template': 'ground'}, {'id': 'L1', 'index': 1, 'template': 'upper'}],
                'floors': {'ground': {'rooms': rooms(self.block('side', 0, 6.8))}, 'upper': {'rooms': rooms(rows)}}}
        offices = sum(r[3][2] * r[3][3] for r in rows if r[1] == 'office')
        for least, strips in ((offices, 0), (offices - 6, 1), (None, 1)):
            asked = [req('min_space_area_by_role_m2', least, role='office')] if least else []
            placed, notes = WP.place_openings(plan, asked)
            with self.subTest(least=least):
                self.assertEqual(sum(r['id'] == 'stair_lobby' for r in placed['floors']['upper']['rooms']), strips)
                self.assertEqual(sum('ردهة الدرج' in n and n.startswith('أُضيفت') for n in notes), strips)
                self.assertEqual(LS.stair_review(placed)[0], [])
                self.assertEqual(cut_off(placed, 'upper'), [])
                size = lambda b: sum(r['rect'][2] * r['rect'][3] for r in b['floors']['upper']['rooms'])
                self.assertAlmostEqual(size(placed), size(plan), places=6)
        self.assertEqual(sum(r['id'] == 'stair_lobby' for r in plan['floors']['upper']['rooms']), 0, 'the plan given is as it was')


class ExitsOfSeveralHalls(unittest.TestCase):
    """26 Dec 2026: a cold store got the truck doors it asked for, they took its receiving hall's walls, and the exits
    that hall could not hold were never tried in the hall beside it: one exit for 54 people, and the order refused."""

    def test_what_the_first_hall_cannot_hold_goes_to_the_next(self):
        for side in 'NW':
            with self.subTest(side=side):
                site, third = ((70, 90) if side in 'NS' else (90, 70)), 58 / 3.0
                rows = [('rec', 'receiving', 'الاستلام', [6, 20, 29, 9], 'none', {'docks': [{'edge': 'N', 'count': 1}]}),
                        ('shp', 'shipping', 'الشحن', [35, 20, 29, 9], 'none', None),
                        ('cor', 'corridor', 'الممر', [6, 29, 58, 4], 'none', None)] + [
                    ('c%d' % k, 'cold_storage', 'غرفة تبريد %d' % (k + 1), [6 + k * third, 33, third, 35], 'full', None) for k in range(3)]
                brief = ('مستودع مبرد على أرض %d × %d م، 1 دور، الشارع %s، فيه 1 أرصفة تحميل، وبابان للشاحنات. مساحة المبنى 2505 م². '
                         'الارتداد 3 م من كل الجهات.' % (*site, STREET[side]))
                plan, view, _ = generated(brief, site, turned(side, 70, 90, rows), (),
                                          [req('dock_count', 1), req('building_target_area_m2', 2505)])
                self.assertTrue(approvable(view), why(view))
                self.assertEqual(sorted(rid for rid in ('rec', 'shp', 'cor') for d in doors(plan, rid) if d.get('kind') == 'exit'),
                                 ['rec', 'shp'])
                self.assertEqual(sum(d.get('kind') == 'roller' for d in doors(plan, 'rec')), 2, 'and the trucks keep their doors')
                self.assertTrue([a for a in plan['meta']['assumptions'] if 'من «الاستلام» و«الشحن» إلى الخارج' in a])

    def test_a_walk_no_exit_can_shorten_leaves_no_idle_doors(self):
        """A room 100 m deep behind two halls: the second hall's doors would bring nobody nearer."""
        rooms = [{'id': 'a', 'role': 'receiving', 'rect': [0, 0, 30, 12], 'walls': 'none'},
                 {'id': 'b', 'role': 'shipping', 'rect': [30, 0, 20, 12], 'walls': 'none'},
                 {'id': 'c', 'role': 'cold_storage', 'rect': [0, 12, 50, 100], 'walls': 'full',
                  'doors': [{'edge': 'N', 'offset': 15, 'w': 1, 'h': 2.1}]}]
        WP._place_exits(rooms)
        self.assertTrue([d for d in rooms[0]['doors'] if d['kind'] == 'exit'])
        self.assertFalse(rooms[1].get('doors'))

    def test_a_long_closed_receiving_hall_gets_its_own_exit(self):
        """26 Dec 2026: its one door stood in the middle of 85 m of wall, so its corner was further than a person may
        walk to the corridor's exits, and the order was refused."""
        rooms = [{'id': 'rec', 'role': 'receiving', 'rect': [0, 0, 85, 14], 'walls': 'full', 'docks': [{'edge': 'N', 'count': 2, 'offset': 42.5}],
                  'doors': [{'edge': 'S', 'offset': 42.5, 'width': 1, 'height': 2.1}]},
                 {'id': 'cor', 'role': 'corridor', 'rect': [0, 14, 85, 4], 'walls': 'none'}] + [
            {'id': 'c%d' % k, 'role': 'cold_storage', 'rect': [k * 42.5, 18, 42.5, 20], 'walls': 'full',
             'doors': [{'edge': 'N', 'offset': 21.25, 'width': 1, 'height': 2.1}]} for k in (0, 1)]
        WP._place_exits(rooms)
        self.assertTrue(WP._walk_ok(rooms))
        self.assertTrue([d for d in rooms[0]['doors'] if d.get('kind') == 'exit'])
        self.assertLessEqual(len(WP.personnel_exits_of(rooms)), 3, 'and the corridor keeps no door it does not need')


class RoomsThatStandOnEachOther(unittest.TestCase):
    """26 Dec 2026: a reply whose rooms overlap and are larger than the stated area asked one more paid
    request than before, where making the rooms smaller first had cleared them for nothing."""

    @staticmethod
    def order(site, deep, z, over, area):
        """A dock zone, a store that reaches ``over`` metres into it, and three closed rooms: 90% of the land."""
        w = site[0] - 6
        rows = [('rec', 'receiving', 'الاستلام', [3, z, w, 12], 'none', {'docks': [{'edge': 'N', 'count': 2}]}),
                ('sto', 'storage', 'التخزين', [3, z + 12 - over, w - 10, deep - 12 + over], 'none', None),
                ('off', 'office', 'مكتب الإدارة', [w - 7, z + 12, 10, 8], 'full', None),
                ('wc', 'staff', 'دورة مياه', [w - 7, z + 20, 10, 4], 'full', None),
                ('ele', 'electrical', 'غرفة الكهرباء', [w - 7, z + 24, 10, deep - 24], 'full', None)]
        brief = 'مستودع على أرض %d × %d م، 1 دور، الشارع شمالي، فيه 2 أرصفة تحميل، مساحة المبنى %d م².' % (*site, area)
        return brief, site, rows, (), [req('dock_count', 2), req('building_target_area_m2', area)]

    def test_the_free_steps_come_before_the_paid_correction(self):
        """The worker here has the outline and the rooms to give: a third request ends the order."""
        for case, site, deep, z, over, area in (('as drawn they do not fit', (70, 90), 88.6, .2, 2, 3400),
                                                ('and stand past the land', (60, 80), 80.0, .2, 2, 2590),
                                                ('parted by the fit alone', (60, 80), 80.0, .2, .3, 3240)):
            with self.subTest(case=case):
                plan, view, _ = generated(*self.order(site, deep, z, over, area))
                self.assertTrue(WP.clear_apart(plan))
                self.assertTrue(approvable(view), why(view))
                self.assertLess(abs(sum(r['rect'][2] * r['rect'][3] for r in plan['floors']['ground']['rooms']) - area), .01 * area)
                self.assertTrue([a for a in plan['meta']['assumptions'] if a.startswith('ضُبطت مقاسات')], 'the new sizes are told')


    def test_a_reply_too_large_is_made_smaller_as_one_drawing(self):
        """26 Dec 2026: each room was made smaller about its own corner, so the building came out in pieces with open
        strips between them while its note said it stayed one connected building; or it lost the stated area. The second
        way stays where the first cannot part the rooms, and then the note names the rooms that stand apart."""
        for case, side, along, deep, area, rec, sto, off, wc, pieces in (
                ('one building', 'N', 50, 60, 1188, (3, 20, 48.4, 9), (3, 29, 38, 27), (38, 29, 9, 7), (38, 35, 9, 4), 1),
                ('one building', 'W', 70, 60, 1053, (8, 30, 70.2, 13), (8, 42, 47, 14), (53, 42, 9, 6.4), (53, 48, 9, 4), 1),
                ('and its area', 'W', 50, 90, 741, (6, 30, 49.4, 12), (6, 42, 29.4, 14), (35, 42, 9, 6), (35, 48, 9, 4), 1),
                ('in pieces', 'S', 70, 80, 1440, (3, 18, 83.2, 13), (3, 30, 55, 18), (58, 30, 9, 6), (58, 36, 9, 4), 2)):
            with self.subTest(case=case, side=side):
                rows = turned(side, along, deep, [
                    ('rec', 'receiving', 'الاستلام', list(rec), 'full' if along < 70 else 'none', {'docks': [{'edge': 'N', 'count': 2}]}),
                    ('sto', 'storage', 'التخزين', list(sto), 'none', None),
                    ('off', 'office', 'مكتب الإدارة', list(off), 'full', None), ('wc', 'staff', 'دورة مياه', list(wc), 'full', None)])
                site = (along, deep) if side in 'NS' else (deep, along)
                plan, view, _ = generated('مستودع على أرض %d × %d م، 1 دور، الشارع %s، فيه 2 أرصفة تحميل. مساحة المبنى %d م².' % (
                    *site, STREET[side], area), site, rows, (), [req('dock_count', 2), req('building_target_area_m2', area)])
                self.assertTrue(approvable(view), why(view))
                rooms, parts = [r['rect'] for r in plan['floors']['ground']['rooms']], []
                for a, b, c, e in rooms:
                    near = [p for p in parts if any(max(a, x) - min(a + c, x + w) <= .05 and max(b, z) - min(b + e, z + d) <= .05
                                                    for x, z, w, d in p)]
                    parts = [p for p in parts if p not in near] + [sum(near, []) + [(a, b, c, e)]]
                self.assertEqual(min(len(parts), 2), pieces)
                note = next(a for a in plan['meta']['assumptions'] if a.startswith('ضُبطت مقاسات'))
                self.assertEqual('مبنى واحدًا متصلًا، لكي' in note, pieces == 1, note)
                self.assertEqual('وبقية المبنى فراغ مكشوف' in note, pieces > 1, note)


class SpacesOutside(unittest.TestCase):
    """26 Dec 2026: a yard the reply drew before the docks as a room was resized with the halls, took
    the docks' wall from them and was pushed off the land: the whole order failed."""

    @staticmethod
    def order(outside, site=(50, 90), hall=(5, 36, 40, 40), docks=4, area=None, back=None):
        x, z, w, d = hall
        rows = [('rec', 'receiving', 'الاستلام والشحن', [x, z, w, 14], 'none', {'docks': [{'edge': 'N', 'count': docks}]}),
                ('sto', 'storage', 'التخزين', [x, z + 14, w, d - 14], 'none', None)]
        brief = 'مستودع على أرض %d × %d م، 1 دور، الشارع شمالي، فيه %d أرصفة تحميل.' % (*site, docks)
        more = [req('dock_count', docks)] + ([req('building_target_area_m2', area)] if area else [])
        return (brief + (' مساحة المبنى %d م².' % area if area else '') + (' الارتداد %d م من كل الجهات.' % back if back else ''),
                site, rows + [(*row, None) for row in outside], (), more)

    def made(self, *args, **kw):
        plan, view, _ = generated(*self.order(*args, **kw))
        site, rooms = plan['site'], {r['id']: r for r in plan['floors']['ground']['rooms']}
        for item in [*rooms.values(), *(site.get('features') or [])]:
            x, z, w, d = item['rect']
            self.assertTrue(min(x, z, site['w'] - x - w, site['d'] - z - d) >= -1e-3, item)
        return plan, view, rooms, {f['id']: f for f in site.get('features') or []}

    def told(self, plan, *words):
        self.assertTrue([a for a in plan['meta']['assumptions'] if all(w in a for w in words)], plan['meta']['assumptions'])

    def test_open_ground_drawn_as_a_room_is_part_of_the_site(self):
        yard = ('yd', 'yard', 'ساحة خارجية', [5, 24, 40, 12], 'none')
        court = lambda walls: ('tc', 'truck_court', 'ساحة الشاحنات', [6, 1, 60, 35], walls)
        wide = dict(site=(75, 100), hall=(6, 36, 60, 45), docks=8)
        for case, outside, kw in (('a yard, the area stated', yard, dict(area=1600)),
                                  ('a yard and a setback', yard, dict(area=1600, back=5)),
                                  ('a court past the setback', court('none'), dict(wide, back=5)),
                                  ('a court with a wall round it', court('full'), dict(wide, area=2700))):
            with self.subTest(case=case):
                plan, view, rooms, ground = self.made([outside], **kw)
                self.assertTrue(approvable(view), why(view))
                self.assertEqual(sorted(rooms), ['rec', 'sto'])
                self.assertEqual({dk['edge'] for dk in rooms['rec']['docks']}, {'N'}, 'the docks stay on the wall they were asked on')
                self.assertEqual(ground[outside[0]]['name'], outside[2])
                if kw.get('area'):
                    self.assertAlmostEqual(sum(r['rect'][2] * r['rect'][3] for r in rooms.values()), kw['area'], 3)
                self.told(plan, outside[2], 'ضمن عناصر الموقع')
        self.told(plan, 'ولم تُرسم جدران حول «ساحة الشاحنات»')

    def test_ground_with_no_land_left_is_told_and_not_drawn(self):
        plan, view, _, ground = self.made([('yd', 'yard', 'ساحة خلفية', [5, 76, 40, 8], 'none')],
                                          site=(50, 80), hall=(5, 36, 40, 43.8))
        self.assertTrue(approvable(view), why(view))
        self.assertEqual(ground, {})
        self.told(plan, 'لم يبق في الأرض مكان لـ«ساحة خلفية»')

    def test_a_car_park_goes_whole_to_free_land_before_it_is_cut(self):
        """26 Dec 2026: six places drawn 22 x 5.5 m behind the halls were cut to 1 m, or left out, once the halls had
        moved back for the trucks, and the order was refused for its cars. Turned to ``side``."""
        for side, along, deep, hall, area in (('S', 40, 60, (7, 18, 26, 33), None), ('E', 50, 70, (6, 29, 38, 34), 1162),
                                              ('W', 50, 70, (6, 27, 38, 34), None), ('N', 60, 60, (6, 25, 48, 26), 1372)):
            for behind in (True, False):
                with self.subTest(side=side, behind=behind):
                    x, z, w, d = hall
                    cars = [x, min(z + d, deep - 5.6), 22, 5.5] if behind else [x + w, z, 5.5, 22]
                    rows = turned(side, along, deep, [
                        ('rec', 'receiving', 'الاستلام والشحن', [x, z, w, 10], 'none', {'docks': [{'edge': 'N', 'count': 2}]}),
                        ('sto', 'storage', 'التخزين', [x, z + 10, w, d - 10], 'none', None),
                        ('pk', 'parking', 'مواقف السيارات', cars, 'none', None)])
                    site = (along, deep) if side in 'NS' else (deep, along)
                    brief = 'مستودع على أرض %d × %d م، 1 دور، الشارع %s، فيه 2 أرصفة تحميل و6 مواقف سيارات للموظفين.%s' % (
                        *site, STREET[side], ' مساحة المبنى %d م².' % area if area else '')
                    plan, view, _ = generated(brief, site, rows, (), [req('dock_count', 2)] + (
                        [req('building_target_area_m2', area)] if area else []))
                    self.assertTrue(approvable(view), why(view))
                    rooms = {r['id']: r['rect'] for r in plan['floors']['ground']['rooms']}
                    ground = {f['id']: f['rect'] for f in plan['site']['features']}
                    self.assertEqual(sorted(ground['pk'][2:]), [5.5, 22.0])
                    self.assertGreaterEqual(min([WP._apart(ground['pk'], r) for r in rooms.values()]), -1e-3)
                    a, b, c, e = rooms['rec']                            # and no truck stands before its docks on the cars
                    wait = {'N': [a, b - 16, c, 16], 'S': [a, b + e, c, 16], 'W': [a - 16, b, 16, e], 'E': [a + c, b, 16, e]}[side]
                    self.assertGreaterEqual(WP._apart(ground['pk'], wait), -1e-3)
                    if behind or side == 'N':                            # the others keep the place they were drawn at
                        self.told(plan, 'نُقلت «مواقف السيارات» بمقاسها نفسه')

    def test_a_car_park_no_land_holds_whole_is_cut_and_told(self):
        plan, _, _, ground = self.made([('pk', 'car_parking', 'مواقف السيارات', [5, 56, 30, 5.5], 'none')],
                                       site=(40, 58), hall=(1, 18, 38, 38), docks=2)
        self.assertLess(min(ground['pk']['rect'][2:]) if ground else 0, 5.5)
        self.told(plan, '«مواقف السيارات»', 'لتبقى في الأرض الخالية' if ground else 'لم يبق في الأرض مكان')
        self.assertFalse([a for a in plan['meta']['assumptions'] if 'نُقلت' in a])

    def test_a_porch_that_stands_apart_goes_with_the_building(self):
        """26 Dec 2026: a porch drawn 2 m before the dock wall kept its place while the halls grew towards it, so every
        try stood on it and the order was refused for an area the land holds; or the halls moved back for the trucks and
        left it 17 m away. Turned to ``side``."""
        for side, along, deep, hall, area in (('S', 75, 90, (2, 32, 71, 50), 3905), ('N', 60, 90, (6, 22, 48, 36), None)):
            with self.subTest(side=side):
                x, z, w, d = hall
                rows = turned(side, along, deep, [
                    ('rec', 'receiving', 'الاستلام والشحن', [x, z, w, 9], 'none', {'docks': [{'edge': 'N', 'count': 2}]}),
                    ('sto', 'storage', 'التخزين', [x, z + 9, w, d - 9], 'none', None),
                    ('po', 'portico', 'رواق المدخل', [x, z - 5, 10, 3], 'none', None)])
                brief = 'مستودع على أرض %d × %d م، 1 دور، الشارع %s، فيه 2 أرصفة تحميل.%s' % (
                    along, deep, STREET[side], ' مساحة المبنى %d م².' % area if area else '')
                plan, view, _ = generated(brief, (along, deep), rows, (), [req('dock_count', 2)] + (
                    [req('building_target_area_m2', area)] if area else []))
                self.assertTrue(approvable(view), why(view))
                rects = {r['id']: r['rect'] for r in plan['floors']['ground']['rooms']}
                self.assertAlmostEqual(min(WP._apart(rects['po'], rects[i]) for i in ('rec', 'sto')), 2, 2)
                self.assertGreater(min(rects['rec'][1], deep - rects['rec'][1] - 9), 30, 'and the trucks have their room')
                self.assertFalse([a for a in plan['meta']['assumptions'] if 'المبنى الصغير المنفصل' in a], 'it is no building of its own')

    def test_no_window_looks_into_a_canopy_with_walls(self):
        """26 Dec 2026: the closed receiving hall's window stood behind the canopy with two walls the reply drew before
        it, which the review reads as a room, and the order was refused."""
        for canopy, windows in (([5, 31, 32, 5], 1), ([5, 31, 40, 5], 0)):
            with self.subTest(canopy=canopy):
                rooms = [{'id': 'rec', 'role': 'receiving', 'rect': [5, 36, 40, 14], 'walls': 'full'},
                         {'id': 'sto', 'role': 'storage', 'rect': [5, 50, 40, 26], 'walls': 'none'},
                         {'id': 'a', 'role': 'office', 'rect': [0, 36, 5, 14], 'walls': 'full'},
                         {'id': 'b', 'role': 'office', 'rect': [45, 36, 5, 14], 'walls': 'full'},
                         {'id': 'cn', 'role': 'canopy', 'rect': canopy, 'walls': ['E', 'W']}]
                WP._template_openings(rooms, False, [])
                self.assertEqual(len(rooms[0].get('windows') or []), windows)
                self.assertTrue(all(w['offset'] - w['width'] / 2 >= canopy[2] for w in rooms[0].get('windows') or []))

    def test_a_canopy_over_a_hall_or_past_the_land_is_cut(self):
        for case, rect in (('over the hall', [10, 30, 30, 12]), ('past the land', [30, 31, 30, 5])):
            with self.subTest(case=case):
                plan, view, rooms, _ = self.made([('cn', 'canopy', 'مظلة التحميل', rect, 'none')], area=1600)
                self.assertTrue(approvable(view), why(view))
                self.assertTrue(WP.clear_apart(plan))
                self.assertAlmostEqual(sum(r['rect'][2] * r['rect'][3] for r in rooms.values()), 1600, 3)
                # Over the hall it was cut to the front the halls had, which then took the area it left.
                self.told(plan, '«مظلة التحميل» إلى', 'في الأرض الخالية حول المبنى', *(
                    ['صُغّرت', 'لأن بقية الغرف تأخذ مساحة المبنى المطلوبة (1600 م²)'] if case == 'over the hall' else ['قُصّت']))

    def test_a_canopy_past_the_halls_ends_stands_with_the_building(self):
        """26 Dec 2026: a canopy over the docks that stands 1 to 2 m past the hall was stretched to 47 m and pushed the
        halls off the land, so the order failed after its requests or lost the stated area; and the docks under it
        went to another wall, or were not drawn. Drawn with the street in the north, turned to ``side``."""
        for side, along, deep, hall, canopy, docks, area, back in (
                ('S', 70, 70, (8, 16, 54, 32), (6.5, 11, 57, 5), 4, 1900, None),          # past both ends
                ('N', 60, 90, (6, 38, 48, 28), (4.5, 33, 51.5, 5), 3, 1209, None),
                ('W', 40, 80, (6, 38, 28, 32), (4.5, 33, 24, 5), 4, 806, 2),              # past one end, and a setback
                ('E', 60, 90, (6, 38, 48, 28), (4, 33, 52, 5), 3, None, None),            # and no area stated
                ('N', 50, 80, (2, 36, 46, 28), (.5, 32, 49.5, 4), 3, 1674, None),         # as wide as the land
                ('S', 36, 80, (2, 36, 32, 28), (0, 31, 36, 5), 3, 1164, None)):
            for walls in ('none', None):
                with self.subTest(side=side, area=area, walls=walls):
                    x, z, w, d = hall
                    rows = [('rec', 'receiving', 'الاستلام والشحن', [x, z, w, 12], 'none', {'docks': [{'edge': 'N', 'count': docks}]}),
                            ('sto', 'storage', 'التخزين', [x, z + 12, w - 9, d - 12], 'none', None),
                            ('off', 'office', 'مكتب الإدارة', [x + w - 9, z + 12, 9, 6], 'full', None),
                            ('wc', 'staff', 'دورة مياه', [x + w - 9, z + 18, 9, 4], 'full', None),
                            ('ele', 'electrical', 'غرفة الكهرباء', [x + w - 9, z + 22, 9, d - 22], 'full', None),
                            ('cn', 'canopy', 'مظلة التحميل', list(canopy), walls, None)]
                    site = (along, deep) if side in 'NS' else (deep, along)
                    brief = 'مستودع على أرض %d × %d م، 1 دور، الشارع %s، فيه %d أرصفة تحميل ومظلة فوقها.%s%s' % (
                        *site, STREET[side], docks, ' مساحة المبنى %d م².' % area if area else '',
                        ' الارتداد %d م من كل الجهات.' % back if back else '')
                    plan, view, _ = generated(brief, site, turned(side, along, deep, rows), (), [req('dock_count', docks)] + (
                        [req('building_target_area_m2', area)] if area else []))
                    self.assertTrue(approvable(view), why(view))
                    rooms = {r['id']: r for r in plan['floors']['ground']['rooms']}
                    self.assertEqual([(k['edge'], k['count']) for k in rooms['rec']['docks']], [(side, docks)],
                                     'the docks stay under their canopy')
                    axis = 0 if side in 'NS' else 1
                    lo, hi = (min(r['rect'][axis] for i, r in rooms.items() if i != 'cn'),
                              max(r['rect'][axis] + r['rect'][axis + 2] for i, r in rooms.items() if i != 'cn'))
                    at, long = rooms['cn']['rect'][axis], rooms['cn']['rect'][axis + 2]
                    self.assertLessEqual(max(lo - at - max(0, x - canopy[0]), at + long - hi - max(0, canopy[0] + canopy[2] - x - w)), 1e-3,
                                         'and it stands no further past the hall than it was drawn')

    def test_a_canopy_wider_than_the_land_does_not_hold_the_building_back(self):
        model = {'site': {'w': 40, 'd': 60}, 'wall_t': .3, 'meta': {'type': 'warehouse'},
                 'levels': [{'index': 0, 'template': 'g'}], 'floors': {'g': {'rooms': [
                     {'id': 'h', 'role': 'storage', 'name': 'الصالة', 'rect': [3, 5, 36, 20], 'walls': 'none'},
                     {'id': 'cn', 'role': 'canopy', 'name': 'المظلة', 'rect': [1, 25, 41, 4], 'walls': 'none'}]}}}
        halls, aside = WP.ground_apart(model, [])
        placed, _ = WP.place_for_truck_court(halls, [], {'E': 2.0})
        self.assertAlmostEqual(placed['floors']['g']['rooms'][0]['rect'][0], 1.85, 6, 'between its setbacks')
        out, notes = WP.ground_back(placed, aside)
        self.assertEqual([round(v, 3) for v in out['floors']['g']['rooms'][1]['rect']], [0, 25, 40, 4])
        self.assertTrue(any('قُصّت «المظلة»' in n for n in notes), notes)

    def test_a_step_before_the_dock_wall_is_no_slot_in_the_drawing(self):
        """26 Dec 2026: a courtyard, a ramp, a terrace or a porch drawn 0.2 or 0.5 m before the dock wall was pulled
        against it, took the docks from it, and the order was refused. The open ground is drawn in the site; what a
        roof covers stays a room, beside the doors the trucks drive to."""
        for role, name in (('courtyard', 'فناء'), ('ramp', 'منحدر الشاحنات'), ('terrace', 'تراس الموظفين'), ('forecourt', 'ساحة أمامية'),
                           ('porch', 'مظلة المدخل'), ('portico', 'رواق المدخل'), ('arcade', 'رواق جانبي')):
            for step in (.2, .5):
                with self.subTest(role=role, step=step):
                    plan, view, rooms, ground = self.made([('x', role, name, [5, 31 - step, 40, 5], 'none')])
                    self.assertTrue(approvable(view), why(view))
                    self.assertEqual([(d['edge'], d['count']) for d in rooms['rec']['docks']], [('N', 4)])
                    self.assertEqual(rooms['rec']['rect'], [5, 36, 40, 14], 'the halls stay as they were drawn')
                    if role in ('porch', 'portico', 'arcade'):
                        x, z, w, d = rooms['x']['rect']
                        self.assertAlmostEqual(z + d, 36 - step, 6, 'at the distance it was drawn at')
                        first, last = (rooms['rec']['rect'][0] + v for v in (rooms['rec']['docks'][0]['offset'],
                                       rooms['rec']['docks'][0]['offset'] + 3 * rooms['rec']['docks'][0]['pitch']))
                        self.assertTrue(x + w <= first - 1.5 or x >= last + 1.5, 'no truck stands behind it')
                        self.told(plan, 'قُصّت «%s»' % name, 'طريق الشاحنات')
                    else:
                        self.assertEqual(ground['x']['rect'], [5, 31 - step, 40, 5])
                        self.told(plan, name, 'ضمن عناصر الموقع')

    def test_a_long_portico_beside_the_hall_keeps_its_distance(self):
        """26 Dec 2026: a portico 40 m long, 1 or 2 m beside the hall, was taken for a small building of its own and
        pushed onto the hall by the stated setback: the order failed after its two requests."""
        for role, step, back in (('portico', 1, 2), ('arcade', 1, 3), ('forecourt', 2, 3), ('colonnade', 1, 2)):
            for area in (None, 2592):
                with self.subTest(role=role, step=step, area=area):
                    plan, view, rooms, ground = self.made([('x', role, 'رواق جانبي', [0, 54, 7 - step, 40], 'none')], site=(50, 115),
                                                          hall=(7, 38, 36, 72), docks=3, area=area, back=back)
                    self.assertTrue(approvable(view), why(view))
                    self.assertTrue(WP.clear_apart(plan))
                    if role != 'forecourt':
                        x, _, w, _ = rooms['x']['rect']
                        self.assertAlmostEqual(rooms['sto']['rect'][0] - x - w, step, 6)
                        self.assertGreaterEqual(x, back + .15 - 1e-6, 'and stands between the stated setbacks')
                    if area:
                        self.assertAlmostEqual(sum(r['rect'][2] * r['rect'][3] for r in rooms.values()), area, 6)

    def test_what_is_cut_for_a_setback_leaves_the_stated_area_whole(self):
        """26 Dec 2026: a ramp or a portico behind the halls was cut to the setback after the halls had been fitted to the
        rest of the area: «طلبتَ 1296 م²، وفي التصميم 1289.41 م²», and the order was refused."""
        brief, site, rows, _, more = self.order([('x', 'ramp', 'منحدر الشاحنات', [16, 74, 24, 21], 'none')], site=(60, 95),
                                                hall=(12, 38, 36, 36), docks=3, area=1296, back=3)
        rows[:2] = [(*rows[0][:3], [12, 38, 36, 12], *rows[0][4:]), (*rows[1][:3], [12, 50, 27, 24], *rows[1][4:]),
                    ('off', 'office', 'مكتب الإدارة', [39, 50, 9, 6], 'full', None), ('wc', 'staff', 'دورة مياه', [39, 56, 9, 4], 'full', None),
                    ('ele', 'electrical', 'غرفة الكهرباء', [39, 60, 9, 14], 'full', None)]
        plan, view, _ = generated(brief, site, rows, (), more)
        self.assertTrue(approvable(view), why(view))
        self.assertAlmostEqual(sum(r['rect'][2] * r['rect'][3] for r in plan['floors']['ground']['rooms']), 1296, 6)
        for role, step in (('ramp', 0), ('ramp', 1), ('portico', 0), ('portico', 1), ('loggia', 2)):
            for walls in ('none', None):
                with self.subTest(role=role, step=step, walls=walls):
                    behind = [16, 74 + step, 24, 21 - step]
                    plan, view, rooms, ground = self.made([('x', role, 'المساحة الخلفية', behind, walls)], site=(60, 95),
                                                          hall=(12, 38, 36, 36), docks=3, area=1296, back=3)
                    self.assertTrue(approvable(view), why(view))
                    self.assertAlmostEqual(sum(r['rect'][2] * r['rect'][3] for r in rooms.values()), 1296, 6)
                    if role != 'ramp' and 'x' in rooms:
                        x, z, w, d = rooms['x']['rect']
                        self.assertLessEqual(z + d, 95 - 3 - .15 + 1e-6)
                        self.assertAlmostEqual(z - max(r['rect'][1] + r['rect'][3] for i, r in rooms.items() if i != 'x'), step, 6)
                        self.told(plan, '«المساحة الخلفية» إلى %s × %s م' % (WP._fmt(w), WP._fmt(d)))
                        self.told(plan, 'تبلغ مساحة المبنى 1296 م² المطلوبة')     # the stated one, not the halls' share

    def test_spaces_drawn_on_each_other_outside_ask_no_paid_correction(self):
        """26 Dec 2026: a canopy drawn on a courtyard before the docks, on a tight land, asked one paid request more
        than before and then failed. The worker here has two replies: a third request ends the order."""
        for on, rect in (('canopy', [2, 31, 56, 5]), ('porch', [2, 31, 56, 5]), ('ramp', [6, 16, 5, 20]), ('terrace', [2, 31, 56, 5])):
            with self.subTest(on=on):
                plan, view, rooms, ground = self.made([
                    ('y', 'courtyard', 'فناء', [2, .5, 56, 35.5], 'none'), ('o', on, 'المساحة الثانية', rect, 'none'),
                    ('t', 'garden', 'حديقة', [2, .5, 56, 10], 'none')], site=(60, 74), hall=(2, 36, 56, 36), docks=3)
                self.assertTrue(approvable(view), why(view))
                self.assertTrue(WP.clear_apart(plan))
                self.assertEqual([(d['edge'], d['count']) for d in rooms['rec']['docks']], [('N', 3)])

    def test_a_space_a_requirement_counts_stays_a_room(self):
        """It is not drawn in the site, and still no step to it is closed and the halls are not resized with it."""
        order = self.order([('x', 'courtyard', 'فناء', [5, 30.5, 40, 5], 'none')], area=1700)
        for needs in ({'metric': 'space_count_by_role', 'expected': 1}, {'metric': 'min_space_area_by_role_m2', 'expected': 150}):
            with self.subTest(needs=needs['metric']):
                building = {'site': {'w': 50, 'd': 90}, 'wall_t': .3, 'meta': {'type': 'warehouse'},
                            'levels': [{'index': 0, 'template': 'g'}], 'floors': {'g': {'rooms': [
                                {'id': r[0], 'role': r[1], 'name': r[2], 'rect': list(r[3]), 'walls': r[4]} for r in order[2]]}}}
                halls, aside = WP.ground_apart(building, [dict(needs, role='courtyard')])
                self.assertEqual([r['id'] for r in halls['floors']['g']['rooms']], ['rec', 'sto'])
                self.assertEqual(WP.built_area(aside), 200)
                self.assertEqual(WP.indoor_needs([dict(needs, role='courtyard')], aside), [] if 'min' in needs['metric'] else [dict(needs, role='courtyard')])
                out, notes = WP.ground_back(halls, aside)
                self.assertEqual(out['floors']['g']['rooms'][-1]['rect'], [5, 30.5, 40, 5])
                self.assertEqual((out['site'].get('features'), notes), (None, []))

    def test_a_canopy_with_walls_over_the_docks_is_drawn_open(self):
        """Its walls would shut the docks out of the side they were asked on, or everybody out of it."""
        for walls in ('full', ['E', 'W']):
            with self.subTest(walls=walls):
                plan, view, rooms, _ = self.made([('cn', 'canopy', 'مظلة التحميل', [5, 31, 40, 5], walls)], area=1600)
                self.assertTrue(approvable(view), why(view))
                self.assertEqual([(d['edge'], d['count']) for d in rooms['rec']['docks']], [('N', 4)])
                self.assertEqual((rooms['cn']['rect'][3], rooms['cn']['walls']), (5, 'none'))
                self.assertLess(abs(rooms['cn']['rect'][2] - rooms['rec']['rect'][2]), .5 + 1e-6, 'as long as its wall')
                self.assertFalse([a for a in plan['meta']['assumptions'] if 'قُصّت' in a], 'and it is not said to be cut')
                self.told(plan, '«مظلة التحميل» مفتوحة من كل الجهات')

    def test_a_porch_nobody_can_come_into_is_drawn_open(self):
        """Three walls and the hall's own wall on the fourth side: the customer was told to join it to a door."""
        for walls, hall, kept in ((['N', 'E', 'S'], 'full', 'none'), (['N', 'E', 'S'], 'none', ['N', 'E', 'S']), (['E'], 'full', ['E'])):
            with self.subTest(walls=walls, hall=hall):
                brief, site, rows, _, more = self.order([('pr', 'porch', 'مظلة المدخل', [45, 56, 4, 8], walls)], site=(60, 90))
                rows[1] = (*rows[1][:4], hall, None)
                plan, view, _ = generated(brief, site, rows, (), more)
                self.assertTrue(approvable(view), why(view))
                self.assertEqual(next(r for r in plan['floors']['ground']['rooms'] if r['id'] == 'pr')['walls'], kept)
                self.assertEqual(any('مفتوحة من كل الجهات' in a for a in plan['meta']['assumptions']), kept == 'none')

    def test_an_arcade_beside_the_trucks_door_leaves_it_its_whole_width(self):
        """A door 5 m wide lost half a metre of its width behind the arcade's wall: a warehouse with no loading door."""
        brief, site, rows, _, _ = self.order([('po', 'arcade', 'رواق المدخل', [27, 33, 18, 3], ['N', 'E', 'W'])])
        rows[0] = (*rows[0][:5], None)
        brief = brief.replace('فيه 4 أرصفة تحميل', 'بدون أرصفة تحميل، وباب شاحنات بعرض 5 م')
        plan, view, _ = generated(brief, site, rows)
        self.assertTrue(approvable(view), why(view))
        self.assertEqual([(d['edge'], d['width']) for r, d in WP.outside_vehicle_doors(plan['floors']['ground']['rooms'])], [('N', 5.0)])
        self.told(plan, 'قُصّت «رواق المدخل»', 'طريق الشاحنات')

    def test_of_two_yards_drawn_on_each_other_between_the_halls_one_has_the_place(self):
        """The other was moved off the land with the building, and the whole order failed."""
        rows = [('sto', 'storage', 'التخزين', [0.2, 43.8, 35.6, 11], 'none', None),
                ('rec', 'receiving', 'الاستلام', [0.2, 32.8, 10.7, 11], 'none', {'docks': [{'edge': 'N', 'count': 1}]}),
                ('shp', 'shipping', 'الشحن', [25.1, 32.8, 10.7, 11], 'none', {'docks': [{'edge': 'N', 'count': 2}]}),
                ('wy', 'waste_yard', 'ساحة النفايات', [10.9, 32.8, 14.2, 11], 'none', None),
                ('tc', 'truck_court', 'ساحة الشاحنات', [10.9, 32.8, 14.2, 11], ['N', 'E', 'W'], None)]
        plan, view, _ = generated('مستودع مواد غذائية على أرض 36 × 55 م، 1 دور، الشارع شمالي، فيه 3 أرصفة تحميل، وبابان للشاحنات. '
                                  'مساحة المبنى 685 م².', (36, 55), rows, (), [req('dock_count', 3), req('building_target_area_m2', 685)])
        self.assertTrue(approvable(view), why(view))
        self.assertEqual(sorted(r['id'] for r in plan['floors']['ground']['rooms']), ['rec', 'shp', 'sto'])
        self.assertAlmostEqual(sum(r['rect'][2] * r['rect'][3] for r in plan['floors']['ground']['rooms']), 685, 3)
        self.assertEqual([f['id'] for f in plan['site']['features']], ['wy'], 'the open ground between them is no part of the building')
        self.told(plan, 'لم يبق في الأرض مكان لـ«ساحة الشاحنات»')

    def test_a_space_in_the_notch_beside_the_docks_is_outside(self):
        """26 Dec 2026: beside an office that stands before the dock wall, a ramp drawn 0.3 m from the docks was read as
        inside the building: the docks moved to the east wall and the building lost 18% of its area, with no word of it."""
        for role, name in (('ramp', 'منحدر الشاحنات'), ('porch', 'مظلة المدخل'), ('parking', 'مواقف الموظفين'), ('truck_court', 'ساحة الشاحنات')):
            for side in 'NSEW':
                with self.subTest(role=role, side=side):
                    rows = turned(side, 46, 81, [
                        ('rec', 'receiving', 'الاستلام والشحن', [5, 38, 36, 18], 'none', {'docks': [{'edge': 'N', 'count': 3}]}),
                        ('sto', 'storage', 'التخزين', [5, 56, 36, 20], 'none', None), ('off', 'office', 'مكاتب الإدارة', [5, 30, 10, 8], 'full', None),
                        ('x', role, name, [15, 33.7, 26, 4], 'none', None)])
                    land = (46, 81) if side in 'NS' else (81, 46)
                    street = {'N': 'شمالي', 'S': 'جنوبي', 'E': 'شرقي', 'W': 'غربي'}[side]
                    plan, view, _ = generated('مستودع على أرض %d × %d م، 1 دور، الشارع %s، فيه 3 أرصفة تحميل.' % (*land, street), land, rows, (),
                                              [req('dock_count', 3)])
                    self.assertTrue(approvable(view), why(view))
                    rooms = {r['id']: r for r in plan['floors']['ground']['rooms']}
                    self.assertEqual([(d['edge'], d['count']) for d in rooms['rec']['docks']], [(side, 3)])
                    self.assertAlmostEqual(sum(rooms[k]['rect'][2] * rooms[k]['rect'][3] for k in ('rec', 'sto', 'off')), 1448, 1)

    def test_no_exit_is_placed_into_a_court_the_building_stands_round(self):
        """26 Dec 2026: one of the two exits ACS placed opened into the closed yard, and the plan was refused for the walk
        to the other one."""
        rows = [('yd', 'yard', 'ساحة خدمة', [16, 32, 48, 16], None, None),
                ('rec', 'receiving', 'الاستلام والشحن', [8, 24, 64, 8], 'none', {'docks': [{'edge': 'N', 'count': 6}]}),
                ('st1', 'storage', 'التخزين الشرقي', [64, 32, 8, 16], 'none', None), ('st2', 'storage', 'التخزين الغربي', [8, 32, 8, 16], 'none', None),
                ('st3', 'storage', 'التخزين الخلفي', [8, 48, 64, 8], 'none', None)]
        plan, view, _ = generated('مستودع توزيع على أرض 80 × 75 م، 1 دور، الشارع شمالي، فيه 6 أرصفة تحميل.', (80, 75), rows, (), [req('dock_count', 6)])
        self.assertTrue(approvable(view), why(view))
        rooms = plan['floors']['ground']['rooms']
        exits = [d['id'] for r in rooms for d in r.get('doors') or [] if d.get('kind') == 'exit']
        self.assertEqual(sorted(exits), sorted(d['id'] for _, d in WP.personnel_exits_of(rooms) if d.get('kind') == 'exit'))
        self.assertGreaterEqual(len(exits), 2)

    def test_a_porch_drawn_before_the_dock_doors_is_told_as_that(self):
        """The customer was told to widen a land of 200 x 200 m, or to make the building smaller."""
        for land in ((70, 80), (120, 160)):
            with self.subTest(land=land):
                plan, view, rooms, _ = self.made([('pr', 'porch', 'مظلة المدخل', [32, 33.5, 5, 2.5], 'none')], site=land, hall=(10, 36, 50, 32), docks=5)
                self.assertTrue(approvable(view), why(view))
                self.assertNotIn('pr', rooms)
                self.told(plan, 'لم تُرسم «مظلة المدخل»', 'أمام أبواب الشاحنات')
                self.assertFalse([a for a in plan['meta']['assumptions'] if 'وسّع الأرض' in a])

    def test_an_area_missed_by_a_little_is_told_as_missed(self):
        """The note said the building reached the 895 m2 asked for, and the review refused the same plan for 893.6."""
        rows = [('off', 'office', 'مكتب الإدارة', [1, 8, 15.6, 6], 'full', None), ('wc', 'staff', 'دورات المياه', [16.6, 8, 7.8, 6], 'full', None),
                ('sho', 'staff', 'استقبال العملاء', [24.4, 8, 15.6, 6], 'full', None), ('sto', 'storage', 'التخزين', [1, 14, 39, 7], 'none', None),
                ('rec', 'receiving', 'الاستلام والشحن', [1, 21, 39, 7], 'none', {'docks': [{'edge': 'S', 'count': 1}]})]
        plan, view, _ = generated('مستودع على أرض 45 × 45 م، 1 دور، الشارع شمالي، فيه رصيف تحميل واحد. مساحة المبنى 895 م². الارتداد 4 م من كل الجهات.',
                                  (45, 45), rows, (), [req('dock_count', 1), req('building_target_area_m2', 895)])
        area = sum(r['rect'][2] * r['rect'][3] for r in plan['floors']['ground']['rooms'])
        self.assertTrue(.01 < 895 - area < 4, area)
        self.told(plan, 'مساحة المبنى المطلوبة 895 م²')
        self.assertFalse([a for a in plan['meta']['assumptions'] if 'تبلغ مساحة المبنى' in a])
        self.assertIn('REQUIREMENT_MISMATCH', [code for code, _ in why(view)])

    def test_a_confirmed_least_area_never_ends_a_paid_order_in_an_error(self):
        """26 Dec 2026: on tight land the building is made smaller step by step; a step under the least storage area ended
        the order in an error that said 800 m2 do not fit in 1400, after both paid requests."""
        rows = [('rec', 'receiving', 'الاستلام والشحن', [16, 14, 14, 28], 'none', {'docks': [{'edge': 'W', 'count': 2}], 'truck_doors': [{'edge': 'S', 'width': 5}]}),
                ('off', 'office', 'مكاتب الإدارة', [16, 2, 14, 12], 'full', None), ('sto', 'storage', 'التخزين', [30, 2, 20, 40], 'none', None),
                ('cn', 'canopy', 'مظلة التحميل', [11, 14, 5, 28], 'none', None), ('gd', 'garden', 'حديقة', [11, 2, 5, 12], 'none', None)]
        for least in (700, 800):
            with self.subTest(least=least):
                plan, view, _ = generated('مستودع مبرد على أرض 52 × 44 م، دور واحد، الشارع غربي، فيه رصيفا تحميل من الغرب. وباب شاحنات من الجنوب. مساحة المبنى 1400 م². '
                                          'مساحة التخزين لا تقل عن %d م².' % least, (52, 44), rows, (), [
                                              req('dock_count', 2), req('building_target_area_m2', 1400), req('min_space_area_by_role_m2', least, role='storage')])
                area = {r['id']: r['rect'][2] * r['rect'][3] for r in plan['floors']['ground']['rooms']}
                self.assertGreaterEqual(area['sto'], least - 1e-6)
                self.assertTrue(approvable(view), why(view))

    def test_a_space_standing_free_in_a_court_is_fitted_with_the_halls(self):
        """26 Dec 2026: a car park 2 m off every wall of the court the halls stand round kept its size and place while the halls
        were made smaller round it, stood on them, and the order ended in an error after both paid requests."""
        ring = lambda space: [('rec', 'receiving', 'الاستلام والشحن', [35, 6, 14, 46], 'none', {'docks': [{'edge': 'E', 'count': 4}]}),
                              ('se', 'storage', 'التخزين الشرقي', [19, 38, 16, 14], 'none', None), ('sw', 'storage', 'التخزين الغربي', [19, 6, 16, 14], 'none', None),
                              ('sb', 'storage', 'التخزين الخلفي', [5, 6, 14, 46], 'none', None), (*space, 'none', None)]
        for area in (1610, 1900, 1500):
            for space in (('x0', 'parking', 'مواقف داخلية', [21, 22, 12, 14]), ('x0', 'garden', 'حديقة داخلية', [20.5, 21.5, 13, 15])):
                with self.subTest(area=area, space=space[1]):
                    plan, view, _ = generated('مستودع توزيع على أرض 69 × 58 م، دور واحد، الشارع شرقي، فيه 4 أرصفة تحميل. مساحة المبنى %d م².' % area,
                                              (69, 58), ring(space), (), [req('dock_count', 4), req('building_target_area_m2', area)])
                    rooms = {r['id']: r['rect'] for r in plan['floors']['ground']['rooms']}
                    self.assertTrue(approvable(view), why(view))
                    self.assertAlmostEqual(sum(w * d for _, _, w, d in rooms.values()), area, 3)
                    x, z, w, d = rooms['x0']
                    west, east, north, south = rooms['sb'], rooms['rec'], rooms['sw'], rooms['se']
                    for clear in (x - west[0] - west[2], east[0] - x - w, z - north[1] - north[3], south[1] - z - d):
                        self.assertGreaterEqual(clear, 0.9 - 1e-6, 'a way round it stays: %s' % rooms)

    LEAST = {'storage': 1200, 'receiving': 500, 'office': 100}

    def beside(self, area, least, canopy, site=(76, 57)):
        rows = [('rec', 'receiving', 'الاستلام والشحن', [18, 23, 50, 10], 'none', {'docks': [{'edge': 'S', 'count': 2}]}),
                ('off', 'office', 'مكاتب الإدارة', [8, 23, 10, 10], 'full', None), ('sto', 'storage', 'التخزين', [8, 3, 60, 20], 'none', None),
                ('xc', 'canopy', 'مظلة التحميل', canopy, 'none', None)]
        names = {'storage': 'التخزين', 'receiving': 'الاستلام', 'office': 'المكاتب', 'canopy': 'المظلة'}
        plan, view, _ = generated('مستودع على أرض %d × %d م، دور واحد، الشارع جنوبي، فيه رصيفا تحميل. مساحة المبنى %d م².%s' % (
            *site, area, ''.join(' مساحة %s لا تقل عن %d م².' % (names[r], v) for r, v in least.items())), site, rows, (), [
            req('dock_count', 2, evidence='رصيف'), req('building_target_area_m2', area),
            *(req('min_space_area_by_role_m2', v, id='least_' + r, role=r) for r, v in least.items())])
        return plan, view, {r['id']: r for r in plan['floors']['ground']['rooms']}

    def test_a_canopy_takes_what_the_least_areas_leave_of_the_stated_one(self):
        """26 Dec 2026: with least areas of 1800 m2 in a stated 1870, the canopy came back at its 300 m2 and the order was refused."""
        for least in (self.LEAST, {k: v for k, v in self.LEAST.items() if k != 'office'}):      # an office with no least area keeps its own
            with self.subTest(least=sorted(least)):
                plan, view, rooms = self.beside(1870, least, [18, 33, 50, 6])
                self.assertTrue(approvable(view), why(view))
                area = {k: r['rect'][2] * r['rect'][3] for k, r in rooms.items()}
                self.assertAlmostEqual(sum(area.values()), 1870, 3)
                for role, rid in (('storage', 'sto'), ('receiving', 'rec'), ('office', 'off')):
                    self.assertGreaterEqual(area[rid], self.LEAST[role] - 1e-3)
                (x, z, w, d), rec = rooms['xc']['rect'], rooms['rec']
                self.assertAlmostEqual(z, rec['rect'][1] + rec['rect'][3], 3, 'at the dock wall')
                self.assertAlmostEqual(d, 6, 3)
                doors = [rec['rect'][0] + dk['offset'] + n * dk['pitch'] for dk in rec['docks'] for n in range(dk['count'])]
                self.assertTrue(all(x < at < x + w for at in doors), (doors, x, w))
                self.told(plan, 'صُغّرت «مظلة التحميل» إلى', 'أقل المساحات التي أكدتها', '1870')

    def shortened(self, side, count, site, area, least, rows):
        """(the plan, the notes on what was made smaller, {roof: (its distance from the dock wall, the doors under it whole)})."""
        role = {'receiving': 'الاستلام', 'shipping': 'الشحن', 'storage': 'التخزين', 'office': 'المكاتب', 'canopy': 'المظلة'}
        plan, view, _ = generated('مستودع توزيع على أرض %g × %g م، 1 دور، الشارع %s، فيه %d رصيف تحميل. مساحة المبنى %d م².%s' % (
            *site, {'N': 'شمالي', 'E': 'شرقي', 'S': 'جنوبي', 'W': 'غربي'}[side], count, area, ''.join(' مساحة %s لا تقل عن %d م².' % (role[r], v) for r, v in least.items())),
            site, rows, (), [req('dock_count', count, evidence='رصيف'), req('building_target_area_m2', area),
                             *(req('min_space_area_by_role_m2', v, id='least_' + r, role=r) for r, v in least.items())])
        self.assertTrue(approvable(view), why(view))
        rooms, out = plan['floors']['ground']['rooms'], {}
        for x, z, w, d, rid in ((*r['rect'], r['id']) for r in rooms if r['role'] == 'canopy'):
            for hall in (r for r in rooms if r.get('docks')):
                u, v, s, t = hall['rect']
                low, long, first = (x, w, u) if side in 'NS' else (z, d, v)
                gap = {'N': v - z - d, 'S': z - v - t, 'E': x - u - s, 'W': u - x - w}[side]
                doors = [first + k['offset'] + n * k['pitch'] for k in hall['docks'] for n in range(k['count'])]
                if low < first + (s if side in 'NS' else t) and first < low + long:
                    out[rid] = (round(gap, 3), sum(low <= at - 1.2 and at + 1.2 <= low + long for at in doors))
        return plan, [a for a in plan['meta']['assumptions'] if any(word in a for word in ('صُغّرت', 'قُصّت', 'لم تُرسم'))], out

    def test_each_of_two_canopies_stays_over_its_own_docks(self):
        """26 Dec 2026: receiving and shipping apart on one wall, a canopy before each: both were pushed towards the middle of the
        building and stood over no door."""
        rows = [('rec', 'receiving', 'الاستلام', [6, 24, 16, 12], 'none', {'docks': [{'edge': 'N', 'count': 2}]}),
                ('off', 'office', 'مكاتب الإدارة', [22, 24, 26, 12], 'full', None),
                ('shp', 'shipping', 'الشحن', [48, 24, 16, 12], 'none', {'docks': [{'edge': 'N', 'count': 2}]}),
                ('sto', 'storage', 'التخزين', [6, 36, 58, 26], 'none', None),
                ('xa', 'canopy', 'مظلة الاستلام', [6, 18, 16, 6], 'none', None), ('xb', 'canopy', 'مظلة الشحن', [48, 18, 16, 6], 'none', None)]
        for area, doors in ((2250, 1), (2310, 2)):
            with self.subTest(area=area):
                _, notes, over = self.shortened('N', 4, (70, 68), area, {'receiving': 190, 'shipping': 190, 'storage': 1505}, rows)
                self.assertEqual(over, {'xa': (0, doors), 'xb': (0, doors)})
                self.assertEqual(len(notes), 1, notes)
                # 1885 + 192 = 2077: his least areas alone leave them their place; the office, which he gave none, takes it.
                self.assertIn('لأن أقل المساحات التي أكدتها ومقاسات بقية الغرف تأخذ مساحة المبنى المطلوبة (%d م²)' % area, notes[0])

    def test_a_canopy_between_two_offices_keeps_to_the_dock_wall_and_is_told_once(self):
        """26 Dec 2026: it was said to be 4 × 3.5 m and then 3.5 × 3.5 m; a square one stood 1.5 m off the doors."""
        for long, area in ((8, 715), (4, 732)):
            with self.subTest(long=long):
                rows = [('rec', 'receiving', 'الاستلام والشحن', [20, 6, 10, 24], 'none', {'docks': [{'edge': 'E', 'count': 1}]}),
                        ('of1', 'office', 'مكاتب الإدارة', [30, 6, 5, 6 if long == 8 else 10], 'full', None),
                        ('of2', 'office', 'مكتب الشحن', [30, 20, 5, 10], 'full', None), ('sto', 'storage', 'التخزين', [4, 6, 16, 24], 'none', None),
                        ('xc', 'canopy', 'مظلة التحميل', [30, 20 - long, 4, long], 'none', None)]
                plan, notes, over = self.shortened('E', 1, (66, 36), area, {'receiving': 240, 'storage': 380}, rows)
                self.assertEqual(over, {'xc': (0, 1)})
                self.assertEqual(len(notes), 1, notes)
                w, d = next(r['rect'][2:] for r in plan['floors']['ground']['rooms'] if r['id'] == 'xc')
                self.assertIn('«مظلة التحميل» إلى %s × %s م،' % tuple(('%.2f' % v).rstrip('0').rstrip('.') for v in (w, d)), notes[0])

    def test_a_hall_keeps_the_wall_its_docks_need_beside_a_canopy(self):
        """26 Dec 2026: a hall with no least area was counted at a third of its size. The canopy kept 11.5 m of its 14, the two halls
        came to 6 m, and of the four docks he asked for two were drawn: refused, though a shorter canopy leaves them their place."""
        rows = [('rec', 'receiving', 'الاستلام', [8, 34, 14, 10], 'none', {'docks': [{'edge': 'S', 'count': 2}]}),
                ('mid', 'office', 'مكاتب الإدارة', [22, 34, 18, 10], 'full', None),
                ('shp', 'shipping', 'الشحن', [40, 34, 14, 10], 'none', {'docks': [{'edge': 'S', 'count': 2}]}),
                ('sto', 'storage', 'التخزين', [8, 4, 46, 30], 'none', None),
                ('xa', 'canopy', 'مظلة الاستلام', [8, 44, 14, 8], 'none', None), ('xb', 'canopy', 'مظلة الشحن', [40, 44, 14, 8], 'none', None)]
        plan, notes, over = self.shortened('S', 4, (62, 80), 1840, {'storage': 1380, 'office': 180}, rows)
        self.assertEqual(WP.dock_doors(plan), 4)
        self.assertEqual(over, {'xa': (0, 2), 'xb': (0, 2)})
        self.assertEqual(len(notes), 1, notes)

    def test_a_canopy_the_stated_area_holds_whole_is_not_shortened(self):
        """26 Dec 2026: the halls beside it can be shallower than drawn, so 1820 m2 held the canopy whole with its four docks; it was
        shortened to 27.5 m, over two of them, and he was told to ask for a larger building."""
        rows = [('rec', 'receiving', 'الاستلام', [4, 33, 10, 14], 'none', {'docks': [{'edge': 'S', 'count': 2}]}),
                ('mid', 'office', 'مكاتب الإدارة', [14, 33, 18, 14], 'full', None),
                ('shp', 'shipping', 'الشحن', [32, 33, 10, 14], 'none', {'docks': [{'edge': 'S', 'count': 1}]}),
                ('sto', 'storage', 'التخزين', [4, 3, 38, 30], 'none', None), ('xc', 'canopy', 'مظلة التحميل', [4, 47, 38, 8], 'none', None)]
        plan, notes, over = self.shortened('S', 4, (46, 81), 1820, {'storage': 1140}, rows)
        rooms = {r['id']: r for r in plan['floors']['ground']['rooms']}
        self.assertEqual((WP.dock_doors(plan), notes, over), (4, [], {'xc': (0, 2)}))      # the two doors of the last hall
        self.assertGreaterEqual(rooms['xc']['rect'][2], rooms['sto']['rect'][2] - WP.ROOF_STEP_M)

    def test_a_longer_canopy_never_makes_the_plan_worse(self):
        """26 Dec 2026: canopies kept long cost two storeys their stair and their way to the offices, sent trucks off the land, left the
        way between two buildings .8 m wide, left a porch out, and gave the land as the reason where the stated area was."""
        two = [('rec', 'receiving', 'صالة الاستلام', [6, 23, 11, 14], 'none', {'docks': [{'edge': 'S', 'count': 2}]}),
               ('mid', 'office', 'مكاتب المستودع', [17, 26.43, 7.5, 10.57], 'full', None), ('st0', 'stairs', 'الدرج', [17, 23, 7, 3.6], 'full', None),
               ('shp', 'shipping', 'صالة الشحن', [24, 23, 11, 14], 'none', {'docks': [{'edge': 'S', 'count': 2}]}),
               ('sto', 'storage', 'صالة التخزين', [6, 5, 29, 18], 'none', None), ('xc', 'canopy', 'مظلة الأرصفة', [6, 37, 29, 8], None, None)]
        upper = [('st1', 'stairs', 'الدرج', [17, 23, 7, 3.6], 'full', None), ('co1', 'corridor', 'ممر المكاتب', [17, 26.6, 7, 1.8], 'full', None),
                 ('oa1', 'office', 'قاعة الاجتماعات', [17, 28.4, 7, 8.6], 'full', None)]
        with self.subTest('two storeys'):
            plan, view, _ = generated('مستودع على أرض 41 × 57 م، دوران، الشارع جنوبي، فيه 4 أرصفة تحميل ومظلة فوقها. مكاتب في الدور الأول. مساحة المبنى 825 م². '
                                      'مساحة التخزين لا تقل عن 395 م².', (41, 57), two, upper,
                                      [req('dock_count', 4), req('building_target_area_m2', 825), req('min_space_area_by_role_m2', 395, role='storage')])
            self.assertTrue(approvable(view), why(view))
            self.assertTrue(any(r['role'] == 'canopy' for r in plan['floors']['ground']['rooms']))

        hall = lambda i, role, name, rect, docks=0, edge='W': (i, role, name, rect, 'none', {'docks': [{'edge': edge, 'count': docks}]} if docks else None)
        office = lambda rect: ('mid', 'office', 'مكاتب المستودع', rect, 'full', None)
        with self.subTest('trucks'):
            self.shortened('W', 5, (46.4, 38), 990, {'storage': 750}, [     # no canopy is worth the trucks' place on the land
                hall('rec', 'receiving', 'صالة الاستلام', [17, 1, 7, 19], 3), office([17, 20, 7, 8]), hall('shp', 'shipping', 'صالة الشحن', [17, 28, 7, 9], 2),
                hall('sto', 'storage', 'صالة التخزين', [24, 1, 22, 36]), hall('xc', 'canopy', 'مظلة الأرصفة', [10, 1, 7, 36])])
        with self.subTest('porch'):
            plan, _, _ = self.shortened('W', 3, (75, 39), 1145, {'storage': 790}, [   # the porch at the offices' door stays with the canopies
                hall('rec', 'receiving', 'صالة الاستلام', [37, 2, 8, 14], 3), office([37, 16, 8, 8]), hall('shp', 'shipping', 'صالة الشحن', [37, 24, 8, 13], 2),
                hall('sto', 'storage', 'صالة التخزين', [45, 2, 28, 35]), hall('xa', 'canopy', 'مظلة الاستلام', [29, 2, 8, 14]),
                hall('xb', 'canopy', 'مظلة الشحن', [29, 24, 8, 13]), hall('xp', 'porch', 'مظلة المدخل', [34.5, 17, 2.5, 5])])
            self.assertLessEqual({'xa', 'xb', 'xp'}, {r['id'] for r in plan['floors']['ground']['rooms']})
        with self.subTest('two buildings'):
            plan, _, _ = self.shortened('W', 5, (81, 46), 1835, {'storage': 1500}, [     # drawn 4 m wide
                hall('rec', 'receiving', 'صالة الاستلام', [24, 3, 7, 16], 3), office([24, 19, 7, 13]), hall('shp', 'shipping', 'صالة الشحن', [24, 32, 7, 11], 2),
                hall('sto', 'storage', 'صالة التخزين', [31, 3, 22, 40]), hall('st2', 'storage', 'التخزين الثاني', [57, 3, 22, 40]),
                hall('xa', 'canopy', 'مظلة الاستلام', [19, 3, 5, 16]), hall('xb', 'canopy', 'مظلة الشحن', [19, 32, 5, 11]),
                hall('xp', 'porch', 'مظلة المدخل', [21.5, 20, 2.5, 5]), hall('cn', 'canopy', 'مظلة بين المستودعين', [53, 3, 4, 40])])
            self.assertGreater(next(r['rect'][2] for r in plan['floors']['ground']['rooms'] if r['id'] == 'cn'), 3)
        with self.subTest('reason'):
            plan, _, _ = self.shortened('W', 6, (99, 28), 690, {'storage': 130, 'office': 70}, [
                hall('rec', 'receiving', 'صالة الاستلام', [31, 4, 14, 20], 3), hall('sto', 'storage', 'صالة التخزين', [45, 4, 18, 13]), office([45, 17, 18, 7]),
                hall('shp', 'shipping', 'صالة الشحن', [63, 4, 14, 20], 3, 'E'), hall('xa', 'canopy', 'مظلة الاستلام', [23, 4, 8, 20]),
                hall('xb', 'canopy', 'مظلة الشحن', [77, 4, 8, 20])])
            self.told(plan, 'صُغّرت «مظلة الاستلام» إلى', 'لأن بقية الغرف تأخذ مساحة المبنى المطلوبة (690 م²)')
        room = lambda plan, i: next(r['rect'] for r in plan['floors']['ground']['rooms'] if r['id'] == i)
        with self.subTest('a size he stated'):          # 5.7 × 9.7 asked: 7.1 m long beside the longer canopy, 8.14 m beside this one
            plan, _, _ = generated('مستودع أدوية على أرض 34 × 69 م، دور واحد، الشارع شمالي، فيه 4 أرصفة تحميل. ومظلة عند المدخل. مع مظلة تحمي الشاحنات '
                                   'أمام الأرصفة. مكتب 5.7 × 9.7 م. مساحة المبنى 810 م². مساحة التخزين لا تقل عن 545 م².', (34, 69), [
                hall('rec', 'receiving', 'الاستلام والشحن', [10, 35, 20, 10], 4, 'N'), ('off', 'office', 'مكتب الإدارة', [4, 35, 6, 10], 'full', None),
                hall('sto', 'storage', 'التخزين', [4, 45, 26, 21]), hall('xa', 'canopy', 'مظلة الأرصفة', [10, 31, 20, 4]),
                hall('xp', 'porch', 'مظلة المدخل', [4.5, 33, 4, 2])], (),
                [req('dock_count', 4, evidence='4'), req('building_target_area_m2', 810), req('min_space_area_by_role_m2', 545, role='storage')])
            self.assertGreater(room(plan, 'off')[3], 8.2)
        with self.subTest('a hall'):                    # shipping 45 m2 for a longer canopy over the same doors
            plan, _, _ = self.shortened('W', 4, (49, 49), 815, {'storage': 530, 'receiving': 90}, [
                hall('rec', 'receiving', 'صالة الاستلام', [21, 6, 8, 12], 2), office([21, 18, 8, 8]), hall('shp', 'shipping', 'صالة الشحن', [21, 26, 8, 11], 2),
                hall('sto', 'storage', 'صالة التخزين', [29, 6, 18, 31]), hall('xa', 'canopy', 'مظلة الاستلام', [17, 6, 4, 12]),
                hall('xb', 'canopy', 'مظلة الشحن', [17, 26, 4, 11]), hall('xp', 'porch', 'مظلة المدخل', [18.5, 19, 2.5, 5]),
                hall('gc', 'truck_court', 'ساحة الشاحنات', [1, 6, 16, 31]), hall('gp', 'parking', 'مواقف السيارات', [21, 38, 12, 5])])
            self.assertGreater(math.prod(room(plan, 'shp')[2:]), 65)

    def test_a_canopy_drawn_a_step_off_the_wall_still_covers_its_docks(self):
        """26 Dec 2026: one drawn 1 m off the wall over two halls was shortened to stand before the office between them, over no door."""
        rows = [('rec', 'receiving', 'الاستلام', [6, 19, 14, 14], 'none', {'docks': [{'edge': 'S', 'count': 1}]}),
                ('mid', 'office', 'مكاتب الإدارة', [20, 19, 14, 14], 'full', None),
                ('shp', 'shipping', 'الشحن', [34, 19, 16, 14], 'none', {'docks': [{'edge': 'S', 'count': 3}]}),
                ('sto', 'storage', 'التخزين', [6, 3, 44, 16], 'none', None), ('xc', 'canopy', 'مظلة التحميل', [6, 34, 44, 6], 'none', None)]
        _, _, over = self.shortened('S', 4, (56, 63), 1370, {'storage': 700, 'receiving': 195, 'shipping': 220, 'office': 195}, rows)
        self.assertEqual(over, {'xc': (1, 2)})

    def test_a_canopy_is_not_cut_under_its_least_area_by_a_step(self):
        """26 Dec 2026: cut to a whole half metre, two canopies came to 224.22 of the 225 m2 he confirmed, and the order was refused."""
        rows = [('rec', 'receiving', 'الاستلام والشحن', [6, 36, 20, 15], 'none', {'docks': [{'edge': 'N', 'count': 1}]}),
                ('sto', 'storage', 'التخزين الأول', [6, 51, 20, 30], 'none', None), ('st2', 'storage', 'التخزين الثاني', [6, 85, 20, 30], 'none', None),
                ('cn', 'canopy', 'مظلة بين المستودعين', [6, 81, 20, 4], 'none', None), ('xc', 'canopy', 'مظلة التحميل', [6, 28, 20, 8], 'none', None)]
        plan, _, _ = self.shortened('N', 1, (32, 119), 1635, {'storage': 1125, 'receiving': 280, 'canopy': 225}, rows)
        self.assertGreaterEqual(sum(r['rect'][2] * r['rect'][3] for r in plan['floors']['ground']['rooms'] if r['role'] == 'canopy'), 225)

    def test_of_two_canopies_of_one_name_he_is_told_which_is_left_out(self):
        """26 Dec 2026: two notes on «مظلة التحميل», one that it is not drawn and one that it is made shorter."""
        rows = [('rec', 'receiving', 'الاستلام', [30, 3, 12, 16], 'none', {'docks': [{'edge': 'W', 'count': 2}]}),
                ('mid', 'office', 'مكاتب الإدارة', [30, 19, 12, 18], 'full', None),
                ('shp', 'shipping', 'الشحن', [30, 37, 12, 12], 'none', {'docks': [{'edge': 'W', 'count': 1}]}),
                ('sto', 'storage', 'التخزين', [42, 3, 30, 46], 'none', None),
                ('xa', 'canopy', 'مظلة التحميل', [26, 3, 4, 16], 'none', None), ('xb', 'canopy', 'مظلة التحميل', [26, 40, 4, 6], 'none', None)]
        _, notes, over = self.shortened('W', 3, (75, 52), 1945, {'storage': 1380, 'receiving': 190, 'shipping': 140, 'office': 215}, rows)
        self.assertEqual(list(over), ['xa'])
        self.assertEqual([('لم تُرسم «مظلة التحميل» أمام «الشحن»،' in note, 'صُغّرت «مظلة التحميل» إلى' in note) for note in notes],
                         [(True, False), (False, True)])

    def test_a_canopy_with_no_area_left_for_it_is_left_out_and_told(self):
        plan, view, rooms = self.beside(1802, self.LEAST, [18, 33, 50, 6])
        self.assertTrue(approvable(view), why(view))
        self.assertNotIn('xc', rooms)
        self.told(plan, 'لم تُرسم «مظلة التحميل»', 'أقل المساحات التي أكدتها')
        self.assertFalse([a for a in plan['meta']['assumptions'] if 'لم يبق في الأرض مكان' in a])

    def test_a_canopy_is_not_cut_where_the_halls_can_make_room_for_it(self):
        for least in ({}, {'receiving': 300}):
            with self.subTest(least=least):
                plan, view, rooms = self.beside(1870, least, [18, 33, 50, 6])
                self.assertTrue(approvable(view), why(view))
                self.assertGreater(rooms['xc']['rect'][2], 40)
                self.assertFalse([a for a in plan['meta']['assumptions'] if 'صُغّرت' in a])

    def test_a_canopy_keeps_the_least_area_he_confirmed_for_it(self):
        plan, view, rooms = self.beside(1870, dict(self.LEAST, canopy=66), [18, 33, 50, 6])
        self.assertTrue(approvable(view), why(view))
        self.assertGreaterEqual(rooms['xc']['rect'][2] * rooms['xc']['rect'][3], 66 - 1e-3)
        self.assertAlmostEqual(sum(r['rect'][2] * r['rect'][3] for r in rooms.values()), 1870, 3)

    def test_the_note_and_the_review_give_the_same_two_areas(self):
        """26 Dec 2026: the note said «لكي تبلغ مساحة المبنى 1487 م² المطلوبة» where he had asked for 1380 and the review said so."""
        plan, view, _ = self.beside(1720, {k: v for k, v in self.LEAST.items() if k != 'office'}, [18, 33, 50, 6])
        said = [m for _, m in why(view) if m and 'مجموع مساحات فراغات المبنى المستهدف' in m]
        self.assertEqual(len(said), 1, why(view))
        self.told(plan, 'مساحة المبنى المطلوبة 1720 م²، والمرسوم %s م²' % said[0].split('وفي التصميم ')[1].split(' م²')[0])
        self.assertFalse([a for a in plan['meta']['assumptions'] if 'لكي تبلغ مساحة المبنى' in a])

    def test_a_closed_canopy_between_two_halls_is_drawn_open(self):
        rows = [('rec', 'receiving', 'الاستلام والشحن', [4, 24, 36, 8], 'none', {'docks': [{'edge': 'N', 'count': 3}]}),
                ('sto', 'storage', 'التخزين الأول', [4, 32, 36, 32], 'none', None), ('st2', 'storage', 'التخزين الثاني', [4, 88, 36, 34], 'none', None),
                ('of', 'office', 'مكاتب الإدارة', [4, 122, 36, 6], 'full', None), ('cn', 'canopy', 'مظلة بين المستودعين', [4, 64, 36, 24], 'full', None)]
        plan, view, _ = generated('مركز توزيع على أرض 44 × 130 م، دور واحد، الشارع شمالي، فيه 3 أرصفة تحميل. مبنيان متقابلان وبينهما مظلة.', (44, 130), rows, (),
                                  [req('dock_count', 3)])
        self.assertTrue(approvable(view), why(view))
        self.assertEqual([r['walls'] for r in plan['floors']['ground']['rooms'] if r['id'] == 'cn'], ['none'])
        self.told(plan, 'رُسمت «مظلة بين المستودعين» مفتوحة')

    def test_no_exit_is_placed_twice_before_a_closed_canopy(self):
        """Its wall shuts the way: the hall was given eight doors in one place and was still refused."""
        plan, view, rooms, _ = self.made([('cn', 'canopy', 'مظلة التحميل', [6, 31, 60, 5], 'full')],
                                         site=(75, 100), hall=(6, 36, 60, 45), docks=8)
        self.assertTrue(approvable(view), why(view))
        exits = [(d['edge'], d['offset']) for d in rooms['rec']['doors'] if d.get('kind') == 'exit']
        self.assertEqual(len(exits), len(set(exits)))


class RoomsKeepTheirSize(unittest.TestCase):
    """A guard's room of 3.2 x 3 m came back as 40 x 24 m, a stair room of 7.3 x 3.2 m as
    16 x 6 m, and the land left free as a setback was built on (2026-12-25)."""

    @staticmethod
    def order(side, along, deep, court, docks, area=None, words='', d=None, s=5.15):
        """One hall behind one dock zone, a small office, and a guard's room at the gate."""
        w, d = along - 2 * s, d or round(deep - court - s, 2)
        rows = [('rec', 'receiving', 'الاستلام والشحن', [s, court, w, 11], 'none', docks),
                ('sto', 'storage', 'التخزين', [s + 5, court + 11, w - 5, d - 11], 'none', 0),
                ('off', 'office', 'المكتب', [s, court + 11, 5, 6], 'full', 0),
                ('sto2', 'storage', 'تخزين جانبي', [s, court + 17, 5, d - 17], 'none', 0),
                ('gr', 'guard', 'غرفة الحارس', [s, 0.3, 3.2, 3], 'full', 0)]
        site = (along, deep) if side in 'NS' else (deep, along)
        turned = []
        for rid, role, name, (a, b, c, e), walls, n in rows:
            rect = {'N': [a, b, c, e], 'S': [a, deep - b - e, c, e], 'W': [b, a, e, c], 'E': [deep - b - e, a, e, c]}[side]
            turned.append((rid, role, name, [round(v, 3) for v in rect], walls,
                           {'docks': [{'edge': side, 'count': n}]} if n else None))
        brief = 'مستودع على أرض %d × %d م، دور واحد، الشارع %s، فيه %d أرصفة تحميل. غرفة حارس عند البوابة. %s' % (
            *site, {'N': 'شمالي', 'S': 'جنوبي', 'E': 'شرقي', 'W': 'غربي'}[side], docks, words)
        more = [req('dock_count', docks)] + ([req('building_target_area_m2', area)] if area else [])
        return brief + (' مساحة المبنى %d م².' % area if area else ''), site, turned, more

    def test_a_guards_room_at_the_gate_is_never_grown_for_the_trucks(self):
        for side, along, deep, court, docks, area in (('N', 50, 70, 24, 4, None), ('S', 45, 60, 20, 4, 1050),
                                                      ('W', 60, 90, 30, 6, 2300), ('E', 50, 80, 35, 5, 1500)):
            brief, site, rows, more = self.order(side, along, deep, court, docks, area)
            with self.subTest(side=side, brief=brief):
                plan, view, _ = generated(brief, site, rows, (), more)
                was = {r[0]: r[3] for r in rows}
                now = {r['id']: r['rect'] for r in plan['floors']['ground']['rooms']}
                self.assertEqual([round(v, 6) for v in now['gr'][2:]], was['gr'][2:])
                size = lambda r: r[2] * r[3]
                asked = sum(map(size, now.values())) / sum(map(size, was.values()))
                for room, rect in now.items():
                    limit = max(asked, 1 / asked) * (1.25 if room in ('off', 'gr') else 1.7)
                    self.assertLess(max(size(rect) / size(was[room]), size(was[room]) / size(rect)), limit, room)
                self.assertTrue(WP.clear_apart(plan))
                self.assertFalse([w for w in why(view) if w[0] != 'MISSING_SOURCE_EVIDENCE'])

    def test_a_stair_a_lift_and_the_passage_beside_them_keep_their_size(self):
        """The stair room gets the length its stair needs and nothing more, on both storeys."""
        for d, area in ((40, None), (44, 2000)):
            brief = 'مستودع على أرض 50 × 90 م، دورين، الشارع شمالي، فيه 4 أرصفة تحميل، ومكاتب في الدور الأول.%s' % (
                ' مساحة المبنى %d م².' % area if area else '')
            back = 36 + d - 7
            ground = [('rec', 'receiving', 'الاستلام والشحن', [6, 36, 38, 11], 'none', {'docks': [{'edge': 'N', 'count': 4}]}),
                      ('sto', 'storage', 'التخزين', [6, 47, 38, d - 18], 'none', None),
                      ('st0', 'stairs', 'الدرج', [6, back, 7, 3.2], 'full', None),
                      ('lf0', 'elevator', 'المصعد', [6, back + 5, 2.4, 2], 'full', None),
                      ('low', 'storage', 'مخزن تحت المكاتب', [8.4, back + 5, 4.6, 2], 'none', None),
                      ('way', 'corridor', 'الممر', [6, back + 3.2, 7, 1.8], 'none', None),
                      ('pk', 'packing', 'التغليف', [13, back, 31, 7], 'none', None)]
            upper = [('st1', 'stairs', 'الدرج', [6, back, 7, 3.2], 'full', None),
                     ('lf1', 'elevator', 'المصعد', [6, back + 5, 2.4, 2], 'full', None),
                     ('cr1', 'corridor', 'الممر', [6, back + 3.2, 16, 1.8], 'full', None),
                     ('of1', 'office', 'مكتب', [8.4, back + 5, 6, 2], 'full', None),
                     ('of2', 'office', 'مكتب 2', [13, back, 9, 3.2], 'full', None)]
            with self.subTest(d=d, area=area):
                plan, view, _ = generated(brief, (50, 90), ground, upper, [req('dock_count', 4)] + (
                    [req('building_target_area_m2', area)] if area else []))
                now = {r['id']: r['rect'] for t in ('ground', 'upper') for r in plan['floors'][t]['rooms']}
                self.assertEqual(now['st0'], now['st1'])
                self.assertEqual([round(v, 6) for v in now['lf0'][2:]], [2.4, 2])
                self.assertAlmostEqual(now['st1'][3], 3.2, places=6)
                self.assertTrue(7 - 1e-6 <= now['st1'][2] <= 11, now['st1'])
                self.assertLessEqual(now['cr1'][3], 1.8 * 1.35)
                self.assertFalse(LS.stair_review(plan)[0])
                self.assertFalse([w for w in why(view) if w[0] != 'MISSING_SOURCE_EVIDENCE'])

    def test_the_land_left_free_as_a_setback_is_not_built_on(self):
        """«ارتداد 5 أمتار من جميع الجهات» was not read: the building grew over what the planner
        had left for it, under a note that the stated setbacks were kept."""
        brief, site, rows, more = self.order('S', 45, 60, 26.7, 4, words='ارتداد 5 أمتار من جميع الجهات.', d=28)
        plan, _, _ = generated(brief, site, [r for r in rows if r[0] != 'gr'], (), more)
        from acs_brief_check import setbacks, stated_setbacks
        left = setbacks(plan)
        self.assertTrue(all(left[e] >= 5 - 1e-6 for e in 'NEW'), left)
        notes = [a for a in plan['meta']['assumptions'] if 'رتداد' in a]
        if not stated_setbacks({}, brief, []):              # until the words are read, the customer is told
            self.assertEqual(len(notes), 1)
            self.assertIn('لم يتضح مقداره أو جهته', notes[0])
            self.assertIn('الشرقية 5 م', notes[0])

    def test_the_note_of_an_unread_setback_names_the_sides_with_nothing_left(self):
        """A stated area that needs the whole width of the land left the note saying «الشمالية 17.2 م
        والجنوبية 0 م»: the two sides built up to the neighbours were not named."""
        brief, site, rows, more = self.order('N', 90, 55, 20, 1, 3370, words='الارتداد من جميع الجهات 2 م.', s=2.65)
        plan, _, _ = generated(brief, site, rows, (), more)
        from acs_brief_check import setbacks, stated_setbacks
        if stated_setbacks({}, brief, []):                 # the words are read now: the review speaks of them
            return
        left = setbacks(plan)
        note, = [a for a in plan['meta']['assumptions'] if 'لم يتضح مقداره أو جهته' in a]
        self.assertNotIn(' 0 م', note)
        for edge, name in (('N', 'الشمالية'), ('E', 'الشرقية'), ('S', 'الجنوبية'), ('W', 'الغربية')):
            self.assertIn(name, note)
            self.assertEqual(name in note.split('ولا شيء من الجهة ')[1].split('.')[0], left[edge] < 0.05, (left, note))

    def test_a_note_speaks_of_setbacks_only_where_one_was_read(self):
        for words, told in (('', 0), ('بدون ارتداد من أي جهة.', 0), ('الارتداد 5 م من كل الجهات.', 1),
                            ('مع ارتداد مناسب عن الجيران.', 1)):
            with self.subTest(words=words):
                brief, site, rows, more = self.order('N', 50, 80, 35, 4, 1400, words=words)
                plan, _, _ = generated(brief, site, rows, (), more)
                notes = [a for a in plan['meta']['assumptions'] if 'رتداد' in a and 'صغير المنفصل' not in a]
                self.assertEqual(len(notes), told, notes)
                resized = any('ضُبطت مقاسات' in a for a in plan['meta']['assumptions'])
                self.assertFalse(resized and any(a.startswith('نُقل المبنى بكل أدواره') for a in plan['meta']['assumptions']))
                self.assertFalse([a for a in plan['meta']['assumptions'] if ' 0 م' in a])
                if 'كل الجهات' in words:
                    self.assertIn('(5 م من كل الجهات)', notes[0])


class Roof(unittest.TestCase):
    def test_a_roof_cut_beside_an_upper_storey_stands_on_no_room(self):
        """Rounded to six decimals, the cut ran half a micron over the room beside it."""
        long = 9.2453334999
        plan = {'site': {'w': 40.0, 'd': 40.0}, 'floor_height': 4.0, 'wall_h': 3.5, 'wall_t': 0.3,
                'levels': [{'id': 'L0', 'index': 0, 'template': 'g', 'elevation': 0.0}, {'id': 'L1', 'index': 1, 'template': 'u', 'elevation': 4.0}],
                'floors': {'g': {'rooms': [{'id': 'a', 'role': 'storage', 'name': 'المخزن', 'rect': [5, 5, 20, 20], 'walls': 'full'}]},
                           'u': {'rooms': [{'id': 'b', 'role': 'office', 'name': 'المكتب', 'rect': [5, 5, 20, long], 'walls': 'full'}]}}}
        roofed = acs_roof.with_default_roof(plan)[0]
        decks = [r['rect'] for t, f in roofed['floors'].items() if t not in ('g', 'u') for r in f['rooms']]
        low = [r for r in decks if r[1] > 10]
        self.assertTrue(low, decks)
        for rect in low:
            self.assertGreaterEqual(rect[1], 5 + long - 1e-8)


class Slots(unittest.TestCase):
    def test_no_door_opens_onto_a_slot_beside_the_stair(self):
        """An office's street door was drawn onto a gap of 0.3 m before the stair: it leads nowhere."""
        rooms = [{'id': 'off', 'role': 'office', 'name': 'المكتب', 'rect': [0.0, 0.0, 6.0, 5.0], 'walls': 'full'},
                 {'id': 'st0', 'role': 'stairs', 'name': 'الدرج', 'rect': [6.3, 0.0, 3.0, 9.0], 'walls': 'full'},
                 {'id': 'sto', 'role': 'storage', 'name': 'التخزين', 'rect': [0.0, 9.0, 30.0, 20.0], 'walls': 'none'}]
        plan = {'site': {'w': 40.0, 'd': 40.0}, 'floor_height': 6.0, 'wall_h': 5.0, 'wall_t': 0.3, 'meta': {'type': 'warehouse'},
                'levels': [{'id': 'L0', 'index': 0, 'template': 'ground', 'elevation': 0.0}], 'floors': {'ground': {'rooms': rooms}}}
        placed = WP.place_openings(plan)[0]
        out = [d for d in doors(placed, 'off') if d.get('to') == 'outside']
        self.assertTrue(out)
        self.assertNotIn('E', [d['edge'] for d in out])


if __name__ == '__main__':
    unittest.main()
