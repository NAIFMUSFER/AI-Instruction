"""Plot rules: buildable envelope, parking and Saudi residential basics, offline.

The failing fixture is the reconstructed 20 × 25 m Riyadh building from the
architect review (100 % coverage, windows on the neighbours' lines, no
parking, lobby and its street door repeated on the upper floors, bedrooms at
the flat door). No provider or network is used: the generation test stubs the
model and checks what the model is told.
"""
import copy
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_plot_rules as P
import acs_plot_layout as L
import acs_understand as U
import acs_workspace_service as S
from acs_plan_review import PlanError, _geometry, _program
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_bridge import existing_geometry_verifier, admit_bound_chat_edit_candidate
from acs_api_errors import ar_count
from acs_provider_budget import consume
from acs_residential_access import detail_issues

FIXTURES = ROOT / 'tests' / 'fixtures' / 'plot_rules'
REVIEW_MODEL = json.loads((FIXTURES / 'riyadh_20x25_review_model.json').read_text(encoding='utf-8'))
REVIEW_REQUIREMENTS = json.loads((FIXTURES / 'riyadh_20x25_review_requirements.json').read_text(encoding='utf-8'))
# The brief of the reviewed generation (offsets match the requirement spans).
REVIEW_BRIEF = ('أبغى عمارة سكنية في الرياض. عرض الأرض ٢٠ متر وعمق الأرض ٢٥ متر. عدد الأدوار ٣ شاملة الأرضي.\n'
                'أبغى شقتين في كل دور، ومدخل كل شقة من بسطة الدرج المشترك. خلّ غرف النوم بعيدة عن مدخل الضيوف.\n\n'
                'نوع المشروع: سكني / عمارة / فيلا\nإجمالي الشقق: 6\nعدد الشقق في كل دور: 2\nإجمالي غرف النوم: 12\n'
                'غرف النوم في كل شقة: 2\nإجمالي الصالات: 6\nالصالات في كل شقة: 1\nإجمالي المطابخ: 6\n'
                'المطابخ في كل شقة: 1\nإجمالي دورات المياه: 12\nدورات المياه في كل شقة: 2\nإجمالي المجالس: 6\n'
                'المجالس في كل شقة: 1\nالخيار المختار: خصوصية الضيوف؛ لكل شقة 2 غرف نوم وصالة ومطبخ و2 دورات مياه و1 مجلس مستقل.\n'
                'توزيع الشقق من الأرضي إلى الأعلى: 2، 2، 2.\nالمدينة: غير محددة؛ جهة الشارع: لا أعرف الآن.')
NO_PARKING = {'streets': ['N'], 'parking': {'placement': 'none'}}


def requirement(rid, metric, expected, role=None):
    row = {'id': rid, 'metric': metric, 'expected': expected, 'confirmed': True, 'source': 'inferred'}
    if role:
        row['role'] = role
    return row


def program(width=20, depth=25, levels=3, units=6, per_level=None, beds=2, baths=2, majlis=1):
    rows = [requirement('w', 'site_width_m', width), requirement('d', 'site_depth_m', depth),
            requirement('l', 'level_count', levels), requirement('u', 'unit_count', units)]
    if per_level is not None:
        rows.append(requirement('pl', 'unit_count_per_level', per_level))
    for role, n in (('bedroom', beds), ('living', 1), ('kitchen', 1), ('bathroom', baths), ('majlis', majlis)):
        rows += [requirement('t-' + role, 'room_count', n * units, role),
                 requirement('u-' + role, 'room_count_per_unit', n, role)]
    return rows


def codes(findings):
    return {f['code'] for f in findings}


def layout_notes(review):
    """The review's advisories less the building type's own (scope type_rules, plan B7)."""
    return [a for a in review['advisories'] if a.get('scope') != 'type_rules']


def inset(faces, h=0.1):
    """QA 2026-12-10 (H1): the setback ends at the exterior wall's outer face, so the
    planners fill the faces box less half the 0.2 m exterior wall on every side."""
    x, z, w, d = faces
    return [round(x + h, 4), round(z + h, 4), round(w - 2 * h, 4), round(d - 2 * h, 4)]


def faces_line(old):
    """The old assumption line of the buildable area, as it now reads (measured to the face)."""
    return (old.replace('المساحة القابلة للبناء:', 'المساحة القابلة للبناء حتى الوجه الخارجي للجدران:', 1)
            + ' الارتداد يُقاس إلى الوجه الخارجي للجدار.')


def renamed(value):
    """FB-09 (D1-61, D1-62): an old block's texts as they now read. Clause numbers are
    written as the Ministry text prints them (1-4 the villas, 2-4 the apartment
    buildings; chapter 4's general items have no section number), and the default
    coverage line names the ratio the same section gives the storeys above the ground."""
    if isinstance(value, dict):
        return {k: renamed(v) for k, v in value.items()}
    if isinstance(value, list):
        return [renamed(v) for v in value]
    if not isinstance(value, str):
        return value
    for kind, sec in ((P.APARTMENTS, '2'), (P.VILLA, '1')):
        d = P.DEFAULTS[kind]
        pct = P._fmt(d['coverage'] * 100)
        value = value.replace('نسبة البناء القصوى ' + pct + '٪ — §4-' + sec + '-4 (1): الدور الأرضي حتى ' + pct
                              + '٪ من مساحة الأرض. طُبّقت على كل الأدوار احتياطًا؛',
                              'نسبة البناء القصوى ' + P.coverage_text(d) + '؛')
    return (value.replace('§4-4 (8) و§4-1-4 (11)', 'البند 8 من الفصل 4 (متطلبات التنظيم المكاني) والبند 1-4 (11)')
            .replace('§4-2-4', 'البند 2-4').replace('§4-1-4', 'البند 1-4'))


class Envelope(unittest.TestCase):
    def test_defaults_are_labelled_assumptions_with_the_cited_clause(self):
        rules = P.resolve(NO_PARKING, 'عمارة سكنية', program(), 'C')
        self.assertEqual(rules['setbacks_m'], {'N': 3.0, 'E': 2.0, 'S': 2.0, 'W': 2.0})
        self.assertEqual(rules['setback_sources'], {s: 'default' for s in P.SIDES})
        self.assertEqual(rules['envelope_faces'], [2.0, 3.0, 16.0, 20.0])
        self.assertEqual(rules['envelope'], [2.1, 3.1, 15.8, 19.8])
        self.assertEqual(rules['envelope_wall_t'], 0.2)
        self.assertEqual(rules['max_coverage'], 0.65)
        self.assertEqual(rules['source']['url'], P.MOMAH_URL)
        text = '\n'.join(rules['assumptions'])
        self.assertIn('افتراض: ارتداد جانبي (الغرب) 2 م', text)
        self.assertIn('البند 2-4 (4)', text)
        self.assertNotIn('§', text)
        self.assertIn('عدّله حسب اشتراطات أمانة منطقتك', text)
        self.assertIn('عرض الشارع 15 م لأنه غير محدد', text)

    def test_unknown_street_side_is_an_assumed_north_not_a_silent_default(self):
        rules = P.resolve({'parking': {'placement': 'none'}}, 'عمارة', program(), 'C')
        self.assertEqual((rules['streets'], rules['street_source']), (['N'], 'assumed'))
        self.assertTrue(any('غير محددة' in a and 'الشمال' in a for a in rules['assumptions']))

    def test_street_width_sets_the_front_setback_and_tall_buildings_widen_side_setbacks(self):
        rules = P.resolve({'streets': ['S'], 'street_width_m': 20, 'parking': {'placement': 'none'}},
                          'عمارة', program(levels=6, units=12), 'C')
        self.assertEqual(rules['setbacks_m']['S'], 4.0)            # 20 / 5
        self.assertEqual(rules['setbacks_m']['N'], 3.0)            # neighbour, more than five floors
        villa = P.resolve({'streets': ['N'], 'street_width_m': 30, 'parking': {'placement': 'none'}},
                          'فيلا سكنية', program(levels=2, units=1), None)
        self.assertEqual((villa['dwelling'], villa['setbacks_m']['N'], villa['setbacks_m']['E']), ('villa', 6.0, 1.5))
        self.assertEqual(villa['max_coverage'], 0.75)
        typed = 'فيلا دورين\n\nنوع المشروع: سكني / عمارة / فيلا'          # the form's category line
        self.assertEqual(P.dwelling(typed, program(levels=2, units=1)[:3]), 'villa')
        self.assertEqual(P.dwelling('عمارة\n\nنوع المشروع: سكني / عمارة / فيلا', []), 'apartments')

    def test_corner_plot_and_user_values_override_defaults(self):
        rules = P.resolve({'streets': ['N', 'E'], 'setbacks_m': {'W': 0, 'S': 1.5}, 'max_coverage': 0.7,
                           'parking': {'placement': 'none'}}, 'عمارة', program(), 'C')
        self.assertEqual(rules['setbacks_m'], {'N': 3.0, 'E': 3.0, 'S': 1.5, 'W': 0.0})
        self.assertEqual(rules['setback_sources']['W'], 'user')
        self.assertEqual(rules['envelope_faces'], [0.0, 3.0, 17.0, 20.5])
        self.assertEqual(rules['envelope'], [0.1, 3.1, 16.8, 20.3])
        self.assertEqual(rules['coverage_source'], 'user')

    def test_coverage_trims_the_rear_of_a_large_plot(self):
        rules = P.resolve(NO_PARKING, 'عمارة', program(width=30, depth=40), 'C')
        x, z, w, d = rules['envelope_faces']
        self.assertEqual((x, z, w), (2.0, 3.0, 26.0))
        self.assertLessEqual(w * d, 0.65 * 30 * 40 + 1e-6)            # the footprint to the outer faces
        self.assertEqual(rules['envelope'], inset(rules['envelope_faces']))
        self.assertTrue(any('قُصّت' in a for a in rules['assumptions']))

    def test_front_setback_parking_deepens_the_front_and_must_fit(self):
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'front_setback'}}, 'عمارة',
                          program(levels=2, units=4, per_level=2), 'C')
        self.assertEqual(rules['envelope_faces'][1], 5.5)                 # the stall row ends at the wall face
        self.assertEqual(rules['envelope'][1], 5.6)
        self.assertEqual(rules['parking']['required'], 6)                      # ceil(1.5 × 4)
        with self.assertRaises(PlanError) as caught:
            P.resolve({'streets': ['N'], 'parking': {'placement': 'front_setback'}}, 'عمارة', program(), 'C')
        self.assertEqual(caught.exception.code, 'PLOT_PARKING_DOES_NOT_FIT')
        self.assertIn('بيلوتي', str(caught.exception))

    def test_pilotis_needs_floors_above_and_a_consistent_program(self):
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'pilotis'}}, 'عمارة',
                          program(levels=3, units=4, per_level=2), 'C')
        self.assertEqual(rules['parking']['capacity_estimate'], 11)
        with self.assertRaises(PlanError) as caught:
            P.resolve({'streets': ['N'], 'parking': {'placement': 'pilotis'}}, 'عمارة',
                      program(levels=3, units=6, per_level=2), 'C')
        self.assertEqual(caught.exception.code, 'PLOT_PILOTIS_PROGRAM_CONFLICT')
        with self.assertRaises(PlanError) as caught:
            P.resolve({'streets': ['N'], 'parking': {'placement': 'pilotis'}}, 'عمارة', program(levels=1, units=2), 'C')
        self.assertEqual(caught.exception.code, 'PLOT_PILOTIS_NEEDS_LEVELS')

    def test_too_small_envelopes_and_buildings_are_explained_before_any_call(self):
        with self.assertRaises(PlanError) as caught:
            P.resolve({'streets': ['N'], 'setbacks_m': {'E': 9, 'W': 9}, 'parking': {'placement': 'none'}},
                      'عمارة', program(), 'C')
        self.assertEqual(caught.exception.code, 'PLOT_ENVELOPE_EMPTY')
        with self.assertRaises(PlanError) as caught:
            P.resolve(NO_PARKING, 'عمارة\nالخيار المختار: x', program(width=12, depth=15, units=9, beds=4, baths=3), 'C')
        self.assertEqual(caught.exception.code, 'PLOT_ENVELOPE_TOO_SMALL')
        self.assertIn('م²', str(caught.exception))
        rows = program() + [requirement('bw', 'building_width_m', 18), requirement('bd', 'building_depth_m', 10)]
        with self.assertRaises(PlanError) as caught:
            P.resolve(NO_PARKING, 'عمارة', rows, 'C')
        self.assertEqual(caught.exception.code, 'PLOT_BUILDING_EXCEEDS_ENVELOPE')
        with self.assertRaises(PlanError) as caught:
            P.resolve(NO_PARKING, 'عمارة', program()[2:], 'C')
        self.assertEqual(caught.exception.code, 'PLOT_SITE_REQUIRED')

    def test_confirmed_building_size_is_anchored_on_the_street_inside_the_envelope(self):
        rows = program() + [requirement('bw', 'building_width_m', 12), requirement('bd', 'building_depth_m', 15)]
        # A stated building size is its outside size: the walls' outer faces (QA 2026-12-10).
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'none'}}, 'عمارة', rows, 'C')
        self.assertEqual(rules['envelope_faces'], [4.0, 3.0, 12.0, 15.0])
        self.assertEqual(rules['envelope'], [4.1, 3.1, 11.8, 14.8])
        rules = P.resolve({'streets': ['E'], 'parking': {'placement': 'none'}}, 'عمارة', rows, 'C')
        self.assertEqual(rules['envelope_faces'], [5.0, 5.0, 12.0, 15.0])
        self.assertEqual(rules['envelope'], [5.1, 5.1, 11.8, 14.8])

    def test_client_plot_blocks_are_strict(self):
        # Three streets were refused here until a plot could front up to four (owner,
        # 2026-12-08); a fifth street, a repeated side and a bad side still are.
        for bad in [{'colour': 'red'}, {'streets': ['N', 'E', 'S', 'W', 'N']}, {'streets': ['N', 'N']}, {'streets': ['up']},
                    {'setbacks_m': {'N': -1}}, {'setbacks_m': {'X': 1}}, {'max_coverage': 1.5},
                    {'parking': {'placement': 'roof'}}, {'parking': {'count': -1}}, {'parking': {'count': 2.5}},
                    {'street_width_m': 'wide'}, {'landing_entries': 'yes'}, []]:
            with self.subTest(bad=bad), self.assertRaises(PlanError) as caught:
                P.validate_input(bad)
            self.assertEqual(caught.exception.code, 'INVALID_PLOT_RULES')

    def test_option_estimate_is_the_card_formula(self):
        self.assertEqual(P.unit_area_estimate('C', REVIEW_REQUIREMENTS, REVIEW_BRIEF), 102)
        self.assertIsNone(P.unit_area_estimate('C', REVIEW_REQUIREMENTS, 'بلا خيار'))
        self.assertEqual(P.unit_area_estimate('A', program(beds=3, baths=3, majlis=0), 'الخيار المختار'), 108)


class SeveralStreets(unittest.TestCase):
    """A plot on one, two, three or four streets, each with its own width (owner, 2026-12-08)."""

    def test_old_plot_blocks_resolve_exactly_as_before(self):
        legacy = json.loads((FIXTURES / 'legacy_street_payloads.json').read_text(encoding='utf-8'))
        self.assertEqual(len(legacy['cases']), 7)
        for case in legacy['cases']:
            with self.subTest(plot=case['plot']):
                rules = P.resolve(case['plot'], case['brief'], program(**case['kw']), 'C')
                # Every key the block had then is unchanged; the per-side widths are new keys.
                # QA 2026-12-10 (H1): the old envelope is now the faces box, the planners'
                # envelope is that box less half the exterior wall, and the buildable-area
                # line says the setback is measured to the wall's outer face.
                old = renamed(case['rules'])
                same = [k for k in old if k not in ('envelope', 'assumptions')]
                self.assertEqual({k: rules[k] for k in same}, {k: old[k] for k in same})
                self.assertEqual(rules['envelope_faces'], old['envelope'])
                self.assertEqual(rules['envelope'], inset(old['envelope']))
                # The night review of 2026-12-24 counts the stalls as Arabic does («18 موقفًا»، «موقفان»).
                counted = [re.sub(r'(?<=الاشتراط الافتراضي )(\d+) مواقف', lambda m: ar_count(int(m[1]), 'موقف واحد', 'موقفان', 'مواقف', 'موقفًا'), line)
                           for line in old['assumptions']]
                self.assertEqual(rules['assumptions'], counted[:-1] + [faces_line(counted[-1])])
                # B10: «villa_units» holds a villa with rental flats' units, None for any other.
                # FB-09 (D1-62): «max_coverage_upper» the default ratio of the storeys above the ground.
                self.assertEqual(set(rules) - set(old), {'street_widths_m', 'street_width_sources', 'envelope_faces',
                                                         'envelope_wall_t', 'villa_units', 'max_coverage_upper'})
                self.assertEqual(rules['max_coverage_upper'],
                                 None if old['coverage_source'] == 'user' else 0.75)
                self.assertIsNone(rules['villa_units'])
                fx, fz, fw, fd = old['envelope']
                ex, ez, ew, ed = rules['envelope']
                f = P._fmt
                was = ('- المساحة القابلة للبناء: x من ' + f(fx) + ' إلى ' + f(fx + fw) + ' وz من ' + f(fz) + ' إلى '
                       + f(fz + fd) + ' (' + f(fw) + ' × ' + f(fd) + ' م). ضع كل غرف كل الأدوار داخلها، ')
                now = ('- المساحة القابلة للبناء حتى الوجه الخارجي للجدران: x من ' + f(fx) + ' إلى ' + f(fx + fw)
                       + ' وz من ' + f(fz) + ' إلى ' + f(fz + fd) + '. مستطيلات الغرف على محاور الجدران، فضع كل غرف '
                       'كل الأدوار داخل x من ' + f(ex) + ' إلى ' + f(ex + ew) + ' وz من ' + f(ez) + ' إلى '
                       + f(ez + ed) + ' (' + f(ew) + ' × ' + f(ed) + ' م، نصف سماكة الجدار الخارجي داخل خط الارتداد)، ')
                self.assertEqual(case['prompt'].count(was), 1)
                self.assertEqual(P.prompt_text(rules), renamed(case['prompt']).replace(was, now))
                self.assertEqual(rules['street_widths_m'][rules['streets'][0]], rules['street_width_m'])

    def test_four_streets_each_set_back_by_its_own_width(self):
        rules = P.resolve({'streets': ['S', 'E', 'N', 'W'], 'street_width_m': 20,
                           'street_widths_m': {'E': 30, 'N': 8}, 'parking': {'placement': 'none'}},
                          'عمارة', program(width=40, depth=40), 'C')
        self.assertEqual(rules['streets'], ['S', 'E', 'N', 'W'])
        self.assertEqual(rules['street_widths_m'], {'S': 20, 'E': 30, 'N': 8, 'W': 15.0})
        self.assertEqual(rules['street_width_sources'], {'S': 'user', 'E': 'user', 'N': 'user', 'W': 'assumed'})
        self.assertEqual((rules['street_width_m'], rules['street_width_source']), (20, 'user'))
        # Front unchanged (max(front min, 20/5)); each other street a fifth of its own width, at least 2 m.
        self.assertEqual(rules['setbacks_m'], {'N': 2.0, 'E': 6.0, 'S': 4.0, 'W': 3.0})
        self.assertEqual(set(rules['setback_sources'].values()), {'default'})
        text = ' '.join(rules['assumptions'])
        self.assertIn('ارتداد على الشارع الثاني (الشرق) 6 م لعرضه 30 م', text)
        self.assertIn('ارتداد على الشارع الثالث (الشمال) 2 م لعرضه 8 م', text)
        self.assertIn('ارتداد على الشارع الرابع (الغرب) 3 م بافتراض عرضه 15 م', text)
        self.assertNotIn('افتراض: عرض الشارع 15', ' '.join(rules['assumptions']))
        prompt = P.prompt_text(rules)
        self.assertIn('- الشارع: الجنوب والشرق والشمال والغرب.', prompt)
        self.assertIn('- المدخل على شارع الجنوب. عرض شارع الشرق 30 م، شارع الشمال 8 م.', prompt)
        told = P.summary({}, rules)   # what the studio is sent (state.plot_rules)
        self.assertEqual((told['street_widths_m'], told['street_source']), (rules['street_widths_m'], 'user'))

    def test_a_stated_side_width_moves_only_its_own_setback(self):
        base = {'streets': ['N', 'E'], 'parking': {'placement': 'none'}}
        assumed = P.resolve(base, 'عمارة', program(), 'C')
        wide = P.resolve(dict(base, street_widths_m={'E': 40}), 'عمارة', program(), 'C')
        self.assertEqual(assumed['setbacks_m']['E'], 3.0)
        self.assertEqual(wide['setbacks_m']['E'], 8.0)
        self.assertEqual({s: wide['setbacks_m'][s] for s in 'NSW'}, {s: assumed['setbacks_m'][s] for s in 'NSW'})
        self.assertEqual(wide['street_width_source'], 'assumed')   # the front's width is still not known
        # A user setback on that side still wins over the width.
        own = P.resolve(dict(base, street_widths_m={'E': 40}, setbacks_m={'E': 1}), 'عمارة', program(), 'C')
        self.assertEqual((own['setbacks_m']['E'], own['setback_sources']['E']), (1.0, 'user'))

    def test_the_front_width_may_come_from_either_field(self):
        one = P.resolve({'streets': ['W'], 'street_width_m': 25, 'parking': {'placement': 'none'}}, 'عمارة', program(), 'C')
        two = P.resolve({'streets': ['W'], 'street_widths_m': {'W': 25}, 'parking': {'placement': 'none'}},
                        'عمارة', program(), 'C')
        self.assertEqual(one, two)
        same = P.validate_input({'streets': ['W'], 'street_width_m': 25, 'street_widths_m': {'W': 25}})
        self.assertEqual((same['street_width_m'], same['street_widths_m']), (25, {'W': 25}))

    def test_per_side_widths_are_strict(self):
        for bad in [{'streets': ['N'], 'street_widths_m': {'E': 12}},          # no street on that side
                    {'street_widths_m': {'N': 12}},                            # no streets at all
                    {'streets': ['N', 'E'], 'street_widths_m': {'E': 3}},      # under 4 m
                    {'streets': ['N', 'E'], 'street_widths_m': {'E': 121}},    # over 120 m
                    {'streets': ['N', 'E'], 'street_widths_m': {'E': 'wide'}},
                    {'streets': ['N', 'E'], 'street_widths_m': {'E': True}},
                    {'streets': ['N', 'E'], 'street_widths_m': [12, 20]},
                    {'streets': ['N'], 'street_width_m': 20, 'street_widths_m': {'N': 30}},   # two front widths
                    {'streets': ['N', 'E', 'S', 'W', 'E']}, {'streets': 'N'}]:
            with self.subTest(bad=bad), self.assertRaises(PlanError) as caught:
                P.validate_input(bad)
            self.assertEqual(caught.exception.code, 'INVALID_PLOT_RULES')
        ok = P.validate_input({'streets': ['N', 'E', 'S'], 'street_widths_m': {'E': 12, 'S': None}})
        self.assertEqual(ok['street_widths_m'], {'N': None, 'E': 12, 'S': None})

    def test_a_confirmed_program_carries_every_street_and_its_width(self):
        prog = {'site': {'street_sides': ['E', 'N', 'S'], 'street_width_m': 20, 'street_widths_m': {'N': 12}}}
        out = P._from_program({'streets': [], 'street_width_m': None, 'street_widths_m': {},
                               'setbacks_m': {s: None for s in P.SIDES}, 'max_coverage': None,
                               'parking': {'placement': 'auto', 'count': None}, 'landing_entries': None}, prog)
        self.assertEqual(out['streets'], ['E', 'N', 'S'])
        self.assertEqual(out['street_widths_m'], {'E': 20, 'N': 12})
        self.assertEqual(out['street_width_m'], 20)

    def test_a_saved_model_with_side_streets_is_measured_on_all_of_them(self):
        self.assertEqual(P._site_streets({'streets': ['N', 'E', 'S', 'W']}), ['N', 'E', 'S', 'W'])
        self.assertEqual(P._site_street_widths({'street_widths_m': {'N': 30, 'E': 20, 'S': 2}}, ['N', 'E', 'S']),
                         {'E': 20})


class FailingReviewFixture(unittest.TestCase):
    """The reviewed Riyadh building must now report B1–B4 and M1–M3."""

    def rules(self, **parking):
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'front_setback', 'count': 6}},
                          REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
        rules['parking'].update(parking)
        return rules

    def test_b1_setbacks_coverage_and_windows_on_the_neighbours_lines(self):
        blocking, _ = P.check(REVIEW_MODEL, self.rules())
        self.assertTrue({'PLOT_OUTSIDE_ENVELOPE', 'PLOT_COVERAGE_EXCEEDED', 'PLOT_OPENING_ON_BOUNDARY'} <= codes(blocking))
        sides = {f['message'] for f in blocking if f['code'] == 'PLOT_OPENING_ON_BOUNDARY'}
        self.assertTrue(any('الغرب' in m for m in sides) and any('الشرق' in m for m in sides))
        coverage = next(f for f in blocking if f['code'] == 'PLOT_COVERAGE_EXCEEDED')
        self.assertIn('100٪', coverage['message'])
        # Night review 2026-12-24: the note said «1 من الفراغات … داخل الارتدادات: bg».
        outside = next(f for f in blocking if f['code'] == 'PLOT_OUTSIDE_ENVELOPE')['message'].split('] ', 1)[1]
        self.assertRegex(outside, r'^(?:فراغ واحد|فراغان|\d+ فراغات|\d+ فراغًا) ')
        self.assertRegex(outside, r'داخل الارتدادات: «[^»]+»')
        one = copy.deepcopy(REVIEW_MODEL)
        for floor in one['floors'].values():
            floor['rooms'] = floor['rooms'][:1]
        self.assertIn('] فراغ واحد ', next(f for f in P.check(one, self.rules())[0] if f['code'] == 'PLOT_OUTSIDE_ENVELOPE')['message'])

    def test_b2_six_flats_with_no_parking(self):
        blocking, _ = P.check(REVIEW_MODEL, self.rules())
        shortfall = next(f for f in blocking if f['code'] == 'PLOT_PARKING_SHORTFALL')
        self.assertIn('6', shortfall['message'])
        self.assertEqual(P.parking_capacity(REVIEW_MODEL, self.rules()), 0)
        _, advisory = P.check(REVIEW_MODEL, self.rules(placement='none', required=0, regulatory_default=9))
        self.assertIn('PLOT_PARKING_NOT_PROVIDED', codes(advisory))
        _, advisory = P.check(REVIEW_MODEL, self.rules(placement='none', required=0, regulatory_default=14))
        self.assertIn('14 موقفًا داخل', next(f for f in advisory if f['code'] == 'PLOT_PARKING_NOT_PROVIDED')['message'])

    def test_stalls_drawn_on_the_site_count_wherever_they_stand(self):
        """Launch QA round 2 (P-102, «إطلاق2-مخطط»): «المواقف المطلوبة 2 ويتسع الارتداد الأمامي
        في هذا المخطط لـ 0 فقط» of an owner's plan that draws its two stalls beside the house.
        Stalls the plan draws at a usable size count; too few of them still block."""
        model = copy.deepcopy(REVIEW_MODEL)
        self.assertIn('PLOT_PARKING_SHORTFALL', codes(P.check(model, self.rules(required=2))[0]))
        site = model.setdefault('site', {})
        site['features'] = list(site.get('features') or []) + [{
            'id': 'parking', 'name': 'موقفا سيارات', 'kind': 'paving', 'use': 'parking', 'rect': [21.6, 23.45, 6.05, 5.5],
            'stalls': 2, 'stall_rects': [[21.6, 23.45, 3.0, 5.5], [24.65, 23.45, 3.0, 5.5]]}]
        self.assertEqual(P._drawn_stalls(model), 2)
        self.assertNotIn('PLOT_PARKING_SHORTFALL', codes(P.check(model, self.rules(required=2))[0]))
        short = next(f for f in P.check(model, self.rules(required=6))[0] if f['code'] == 'PLOT_PARKING_SHORTFALL')
        self.assertIn('لـ 2 فقط', short['message'], 'the two drawn are counted, the six asked are not met')
        self.assertEqual(P._drawn_stalls({'floors': None}), 0, 'a model that cannot be read counts none')

    def test_b3_reversed_guest_family_zoning_blocks_when_the_brief_asked(self):
        blocking, _ = P.check(REVIEW_MODEL, self.rules())
        self.assertTrue({'PLOT_ZONING_MAJLIS_FAR', 'PLOT_ZONING_BEDROOM_AT_ENTRY'} <= codes(blocking))
        bedroom = next(f for f in blocking if f['code'] == 'PLOT_ZONING_BEDROOM_AT_ENTRY')
        self.assertIn('1.82', bedroom['message'])
        quiet = dict(self.rules(), zoning_requested=False)
        blocking, advisory = P.check(REVIEW_MODEL, quiet)
        self.assertFalse(codes(blocking) & {'PLOT_ZONING_MAJLIS_FAR', 'PLOT_ZONING_BEDROOM_AT_ENTRY'})
        self.assertTrue({'PLOT_ZONING_MAJLIS_FAR', 'PLOT_ZONING_BEDROOM_AT_ENTRY'} <= codes(advisory))

    def test_automatic_roof_decks_never_produce_plot_findings(self):
        blocking, advisory = P.check(REVIEW_MODEL, self.rules())
        self.assertEqual(REVIEW_MODEL['levels'][-1]['kind'], 'roof')
        self.assertFalse([f for f in blocking + advisory if (f.get('room_ref') or [''])[0] == 'roof'])

    def test_b4_upper_floor_street_door_opens_onto_the_void(self):
        blocking, advisory = P.check(REVIEW_MODEL, self.rules())
        # Floors 1 and 2 share one layout. The first may stand on an upper street, so its door is asked
        # about, with two free answers; the second's opens onto the air (26 Dec 2026).
        asked, fall = [f for f in blocking if f['code'] == 'PLOT_UPPER_EXTERIOR_DOOR']
        self.assertEqual((asked['answer']['question'], asked['answer']['level_index']), ('upper_street', 1))
        self.assertIn('no', asked['answer'])
        self.assertNotIn('answer', fall)
        # The storey's own words (launch test round 4, L4-2), never «الأدوار 1، 2».
        self.assertIn('(الدور الأول)', asked['message'])
        self.assertIn('(الدور الثاني)', fall['message'])
        self.assertEqual({f['room_ref'][1] for f in (asked, fall)}, {'residential_2_lobby'})
        again = [f['message'] for f in advisory if f['code'] == 'PLOT_UPPER_ENTRANCE_LOBBY']
        self.assertEqual(len(again), 1)
        self.assertIn('(الدور الثاني)', again[0])           # the first storey's waits for the answer

    def test_minor_findings_landing_dead_end_and_flat_area(self):
        blocking, advisory = P.check(REVIEW_MODEL, self.rules())
        self.assertIn('PLOT_ENTRY_NOT_ON_LANDING', codes(blocking))
        entry = next(f for f in blocking if f['code'] == 'PLOT_ENTRY_NOT_ON_LANDING')
        self.assertRegex(entry['message'], r'مدخل الشقة \d+ يفتح على', 'the flat is named in Arabic (QA 2026-11-29)')
        self.assertNotIn('apartment_', entry['message'].split('] ', 1)[-1])
        # Readiness FB-10 (D1-64): the dead-end corridors are measured on every type by
        # acs_life_safety.dead_ends, on a storey that needs two exits (IBC 2015 1020.4); this
        # block's three storeys need one each, so its 17.5 m corridor end is not one.
        import acs_life_safety as LS
        import acs_type_review as TR
        self.assertNotIn('PLOT_DEAD_END_CORRIDOR', codes(blocking) | codes(advisory))
        self.assertEqual(LS.dead_ends(REVIEW_MODEL, residential=True), [])
        self.assertNotIn('EGRESS_DEAD_END', [f['code'] for f in TR.findings(REVIEW_MODEL, REVIEW_BRIEF)[1]])
        area = next(f for f in advisory if f['code'] == 'PLOT_UNIT_AREA_OFF_TARGET')
        self.assertIn('212.5', area['message'])
        self.assertIn('102', area['message'])
        self.assertRegex(area['message'], r'مساحات الشقق: الشقة \d+ نحو ', 'a flat by its name, not its id')
        self.assertEqual(P._unit_name('u2'), 'الشقة 2')
        # flats with letters or sides for ids are told apart, by the name the dwelling review gives them
        self.assertEqual([P._unit_name(u) for u in ('A', 'west', 'owner', 'apt_03')],
                         ['الشقة «A»', 'الشقة الغربية', 'مسكن المالك', 'الشقة 3'])
        self.assertEqual(P._unit_name('west', {'west': 'الشقة الشمالية'}), 'الشقة الشمالية')

    def test_full_review_blocks_approval_with_arabic_messages(self):
        model = copy.deepcopy(REVIEW_MODEL)
        P.stamp(model, self.rules())
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        rev = ws.propose(model, brief=REVIEW_BRIEF, requirements=REVIEW_REQUIREMENTS, expected_head=None, note='مراجعة')
        review = ws.review(rev.id)
        self.assertFalse(review['can_approve'])
        self.assertEqual(review['scopes']['plot_rules'], 'FAIL')
        plot = [i for i in review['issues'] if i['code'].startswith('PLOT_')]
        self.assertTrue(plot and all(any('؀' <= ch <= 'ۿ' for ch in i['message']) for i in plot))
        self.assertTrue(all(a['severity'] == 'advisory' for a in review['advisories']))


class PassingLayouts(unittest.TestCase):
    def test_envelope_fallback_passes_every_plot_check_for_each_frontage(self):
        for street in ('N', 'S'):
            with self.subTest(street=street):
                rules = P.resolve({'streets': [street], 'parking': {'placement': 'none'}},
                                  REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
                b = L.propose(REVIEW_BRIEF, REVIEW_REQUIREMENTS, rules)
                self.assertIsNotNone(b)
                self.assertEqual(P.check(b, rules)[0], [])
                self.assertEqual(detail_issues(b), [])
                templates = [l['template'] for l in b['levels']]
                self.assertEqual(templates, ['residential_2_ground', 'residential_2', 'residential_2'])
                ground = b['floors']['residential_2_ground']['rooms']
                typical = b['floors']['residential_2']['rooms']
                self.assertTrue(any(r['role'] == 'entrance' and not r.get('unit_id') for r in ground))
                self.assertFalse(any(r['role'] == 'entrance' and not r.get('unit_id') for r in typical))
                street_doors = [d for r in ground for d in r['doors'] if d['edge'] == street
                                and P._across(ground, r, d)[0] is None]
                self.assertEqual(len(street_doors), 1)

    def test_fallback_review_is_approvable_and_reports_only_advisories(self):
        rules = P.resolve(NO_PARKING, REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
        b = L.propose(REVIEW_BRIEF, REVIEW_REQUIREMENTS, rules)
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        rev = ws.propose(b, brief=REVIEW_BRIEF, requirements=REVIEW_REQUIREMENTS, expected_head=None, note='بديل')
        review = ws.review(rev.id)
        self.assertEqual([i['code'] for i in review['issues']], [])
        self.assertTrue(review['can_approve'])
        self.assertEqual(review['scopes']['plot_rules'], 'PASS')
        # Review 2026-12-01 (#7): a kitchen without a window is a note (a bedroom, living room or majlis blocks).
        # QA 2026-12-10 (H1): inside the faces box less half the wall each flat is 124.82 m²,
        # within the option's 102 m² ± 25 % (it was 128 m², just over), so no area note now.
        # B7: the dwelling's own planning notes (scope type_rules) are told too, never blocking.
        # FB-12: the block's shared stair is told against the 1.2 m planning value for a stair
        # several dwellings share, a note while that value awaits confirmation (D1-21).
        self.assertEqual(codes(layout_notes(review)),
                         {'PLOT_PARKING_NOT_PROVIDED', 'ROOM_NO_EXTERIOR_WINDOW', 'STAIR_MAIN_WIDTH'})
        self.assertEqual({a['severity'] for a in review['advisories'] if a.get('scope') == 'type_rules'}, {'advisory'})
        flats = {}
        for room in b['floors']['residential_2']['rooms']:
            if room.get('unit_id'):
                flats[room['unit_id']] = flats.get(room['unit_id'], 0) + room['rect'][2] * room['rect'][3]
        self.assertTrue(all(abs(a - 102) <= 102 * P.UNIT_AREA_TOLERANCE for a in flats.values()), flats)
        rooms = {(t, r['id']): r for t, f in b['floors'].items() for r in f['rooms']}
        self.assertEqual({rooms[tuple(a['room_ref'])]['role'] for a in review['advisories']
                          if a['code'] == 'ROOM_NO_EXTERIOR_WINDOW'}, {'kitchen'})

    def test_front_setback_stalls_fit_beside_the_entrance_path(self):
        rows = program(levels=2, units=4, per_level=2)
        brief = 'عمارة سكنية\nتوزيع الشقق من الأرضي إلى الأعلى: 2، 2.'
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'front_setback'}}, brief, rows, 'C')
        b = L.propose(brief, rows, rules)
        self.assertIsNotNone(b)
        stalls = P.stalls(b, rules)
        self.assertEqual(len(stalls), 6)
        self.assertTrue(all(s[1] == 0.0 and s[3] == P.STALL_D for s in stalls))
        self.assertEqual(P.check(b, rules)[0], [])
        summary = P.summary(b, rules)
        self.assertEqual(summary['parking']['stalls'], stalls)
        self.assertEqual((summary['parking']['required'], summary['parking']['capacity']), (6, 6))
        # The dashed line drawn is the setback line, where the walls' outer faces stop.
        self.assertEqual(summary['envelope'], rules['envelope_faces'])

    def test_the_plan_draws_the_requested_stalls_not_the_capacity(self):
        rows = program(levels=2, units=4, per_level=2)
        brief = 'عمارة سكنية\nتوزيع الشقق من الأرضي إلى الأعلى: 2، 2.'
        for count in (0, 1, 2, 4, 6):
            with self.subTest(count=count):
                rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'front_setback', 'count': count}},
                                  brief, rows, 'C')
                b = L.propose(brief, rows, rules)
                self.assertIsNotNone(b)
                every = P.stalls(b, rules)
                drawn = P.requested_stalls(b, rules)
                summary = P.summary(b, rules)['parking']
                # The capacity layout is unchanged; the drawing holds exactly the requested count.
                self.assertEqual(len(every), 6 if count else 0)
                self.assertEqual(len(drawn), count)
                self.assertEqual(summary['stalls'], drawn)
                self.assertEqual(summary['capacity'], len(every))
                self.assertTrue(all(s in every for s in drawn), 'drawn stalls are positions that fit')
                self.assertEqual(P.parking_capacity(b, rules), len(every))
                self.assertNotIn('PLOT_PARKING_SHORTFALL', codes(P.check(b, rules)[0]))

    def test_drawn_stalls_flank_the_entrance_path_in_order(self):
        rows = program(levels=2, units=4, per_level=2)
        brief = 'عمارة سكنية\nتوزيع الشقق من الأرضي إلى الأعلى: 2، 2.'
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'front_setback', 'count': 2}}, brief, rows, 'C')
        b = L.propose(brief, rows, rules)
        every, gap = P._front_row(b, rules)
        drawn = P.requested_stalls(b, rules)
        self.assertEqual(drawn, sorted(drawn), 'kept in the capacity layout order')
        self.assertLess(drawn[0][0] + drawn[0][2], gap)            # one stall on each side of the path
        self.assertGreater(drawn[1][0], gap)
        nearest = sorted(abs(s[0] + s[2] / 2 - gap) for s in every)[:2]
        self.assertEqual(sorted(abs(s[0] + s[2] / 2 - gap) for s in drawn), nearest)

    def test_a_shortfall_draws_what_fits_and_still_blocks(self):
        rows = program(levels=2, units=4, per_level=2)
        brief = 'عمارة سكنية\nتوزيع الشقق من الأرضي إلى الأعلى: 2، 2.'
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'front_setback', 'count': 6}}, brief, rows, 'C')
        b = L.propose(brief, rows, rules)
        more = copy.deepcopy(rules)
        more['parking']['required'] = 9                 # more than the six that fit
        self.assertEqual(P.summary(b, more)['parking']['stalls'], P.stalls(b, more))
        self.assertIn('PLOT_PARKING_SHORTFALL', codes(P.check(b, more)[0]))

    def test_pilotis_ground_floor_holds_the_parking_and_no_flats(self):
        rows = program(levels=3, units=4, per_level=2)
        brief = 'عمارة سكنية\nتوزيع الشقق من الأرضي إلى الأعلى: 2، 2.'
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'pilotis'}}, brief, rows, 'C')
        b = L.propose(brief, rows, rules)
        self.assertIsNotNone(b)
        ground = b['floors'][b['levels'][0]['template']]['rooms']
        self.assertFalse(any(r.get('unit_id') for r in ground))
        self.assertTrue(any(r['role'] == 'parking' for r in ground))
        self.assertGreaterEqual(P.parking_capacity(b, rules), 6)
        self.assertEqual(_program(b, brief, rows), [])          # two flats per residential floor
        self.assertEqual(P.check(b, rules)[0], [])

    def test_landing_entries_pass_on_the_compact_landing(self):
        rules = P.resolve(dict(NO_PARKING, landing_entries=True), 'عمارة', REVIEW_REQUIREMENTS, 'C')
        b = L.propose(REVIEW_BRIEF, REVIEW_REQUIREMENTS, rules)
        blocking, advisory = P.check(b, rules)
        self.assertNotIn('PLOT_ENTRY_NOT_ON_LANDING', codes(blocking))
        self.assertNotIn('PLOT_DEAD_END_CORRIDOR', codes(advisory))

    def test_party_wall_and_short_setback_windows(self):
        rules = P.resolve({'streets': ['N'], 'setbacks_m': {'S': 0, 'E': 1}, 'max_coverage': 1.0,
                           'parking': {'placement': 'none'}},
                          REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
        b = L.propose(REVIEW_BRIEF, REVIEW_REQUIREMENTS, rules)
        self.assertIsNotNone(b)
        blocking, advisory = P.check(b, rules)
        self.assertEqual(blocking, [])                          # no window was put on the party wall
        self.assertIn('PLOT_WINDOW_BELOW_DEFAULT', codes(advisory))
        # The rear wall stands on the boundary: its outer face, not its centreline, is at 25.
        rear = next(r for r in b['floors']['residential_2']['rooms']
                    if abs(r['rect'][1] + r['rect'][3] + P.wall_half(b, r) - 25) < 1e-6 and r['role'] == 'bedroom')
        self.assertFalse(any(w['edge'] == 'S' for w in rear['windows']), 'the fallback put no window on the party wall')
        rear['windows'].append({'id': 'w_party', 'edge': 'S', 'offset': 1, 'width': 1, 'height': 1, 'sill': .9})
        self.assertIn('PLOT_OPENING_ON_BOUNDARY', codes(P.check(b, rules)[0]))
        moved = copy.deepcopy(b)
        for template in moved['floors']:
            for room in moved['floors'][template]['rooms']:
                room['rect'][0] += 0.4                          # 0.6 m from the east line
        self.assertIn('PLOT_WINDOW_TOO_CLOSE', codes(P.check(moved, rules)[0]))

    def test_upper_door_to_a_lower_roof_is_a_terrace_and_to_the_void_blocks(self):
        rules = P.resolve(NO_PARKING, 'عمارة', program(levels=2, units=2), None)
        room = lambda rid, rect, doors: {'id': rid, 'role': 'living', 'rect': rect, 'doors': doors, 'windows': []}
        b = {'site': {'w': 20, 'd': 25}, 'levels': [{'index': 0, 'template': 'g'}, {'index': 1, 'template': 'u'}],
             'floors': {'g': {'rooms': [room('a', [2, 3, 10, 10], [])]},
                        'u': {'rooms': [room('b', [2, 3, 10, 5], [{'edge': 'S', 'offset': 5, 'width': .9},
                                                                    {'edge': 'N', 'offset': 5, 'width': .9}])]}}}
        blocking, advisory = P.check(b, rules)
        self.assertIn('PLOT_UPPER_TERRACE_DOOR', codes(advisory))
        self.assertEqual([f['code'] for f in blocking if f['code'].startswith('PLOT_UPPER')], ['PLOT_UPPER_EXTERIOR_DOOR'])

    def test_review_87_only_the_storey_directly_below_makes_a_terrace(self):
        # Ground reaches past the second floor's door, the first floor does not:
        # the door opens onto the air two storeys up, not onto a terrace.
        door = {'edge': 'E', 'offset': 2, 'width': .9}
        room = lambda rid, w, doors=(): {'id': rid, 'role': 'living', 'rect': [0, 0, w, 6], 'doors': list(doors), 'windows': []}

        def run(ground_w, first_w, second_same_as_first=False):
            b = {'site': {'w': 30, 'd': 30},
                 'levels': [{'index': 0, 'template': 'g'}, {'index': 1, 'template': 'f1'}, {'index': 2, 'template': 'f2'}],
                 'floors': {'g': {'rooms': [room('g', ground_w)]}, 'f1': {'rooms': [room('f1', first_w)]},
                            'f2': {'rooms': [room('f2', 8, [door])]}}}
            if second_same_as_first:
                b['floors']['f1'] = {'rooms': [room('f2', 8, [door])]}
            blocking, advisory = [], []
            blocking.extend(P.fall_findings(b))
            P._upper_notes(b, advisory)
            return blocking, advisory

        blocking, advisory = run(12, 8)
        self.assertEqual([f['code'] for f in blocking], ['PLOT_UPPER_EXTERIOR_DOOR'])
        self.assertEqual(advisory, [])
        blocking, advisory = run(8, 12)
        self.assertEqual(blocking, [])
        self.assertEqual([f['code'] for f in advisory], ['PLOT_UPPER_TERRACE_DOOR'])
        # Floors 1 and 2 share one layout over a wide ground floor: the first floor's
        # door is a terrace door, the second floor's opens onto the air.
        blocking, advisory = run(12, 8, second_same_as_first=True)
        self.assertEqual([f['code'] for f in blocking], ['PLOT_UPPER_EXTERIOR_DOOR'])
        self.assertIn('(الدور الثاني)', blocking[0]['message'])
        self.assertEqual([f['code'] for f in advisory], ['PLOT_UPPER_TERRACE_DOOR'])
        self.assertIn('(الدور الأول)', advisory[0]['message'])

    def test_villa_majlis_with_its_own_street_door_counts_as_next_to_the_entry(self):
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'none'}}, 'فيلا', program(levels=1, units=1), None)
        r = lambda rid, role, rect, doors: {'id': rid, 'role': role, 'rect': rect, 'doors': doors, 'windows': [],
                                            'unit_id': 'villa'}
        door = lambda edge, offset: {'edge': edge, 'offset': offset, 'width': .9}
        b = {'site': {'w': 20, 'd': 25}, 'levels': [{'index': 0, 'template': 'g'}], 'floors': {'g': {'rooms': [
            r('hall', 'entrance', [6, 6, 4, 2], [door('N', 2), door('S', 2)]),
            r('majlis', 'majlis', [10, 6, 5, 5], [door('N', 2.5)]),
            r('bed', 'bedroom', [6, 8, 4, 4], [door('N', 2)])]}}}
        _, advisory = P.check(b, rules)
        self.assertNotIn('PLOT_ZONING_MAJLIS_FAR', codes(advisory))      # the majlis has its own street door
        self.assertIn('PLOT_ZONING_BEDROOM_AT_ENTRY', codes(advisory))   # bedroom door 2 m from the front door


class Compatibility(unittest.TestCase):
    def test_old_revisions_without_plot_rules_are_measured_against_the_defaults_and_told(self):
        """Review 2026-12-01 #8: 12 of 15 live projects had no plot rules, so setbacks,
        coverage and parking were never checked (a villa on its plot lines at 91%). Such a
        revision is still approvable as before, but the default setbacks and coverage are told."""
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        rev = ws.propose(REVIEW_MODEL, brief=REVIEW_BRIEF, requirements=REVIEW_REQUIREMENTS, expected_head=None, note='قديم')
        # Its street door, copied to both upper storeys, opens onto the air there: that is no
        # plot rule, and stops every plan (audit 25 Dec 2026). The first storey's is a question
        # with two free answers; from a new plan the free repair takes both away.
        issues = ws.review(rev.id)['issues']
        self.assertEqual([(i['code'], 'answer' in i) for i in issues],
                         [('PLOT_UPPER_EXTERIOR_DOOR', True), ('PLOT_UPPER_EXTERIOR_DOOR', False)])
        model = copy.deepcopy(REVIEW_MODEL)
        self.assertEqual(len(P.drop_fall_doors(model, lambda: set())), 2)
        rev = ws.propose(model, brief=REVIEW_BRIEF, requirements=REVIEW_REQUIREMENTS, expected_head=rev.id, note='قديم')
        review = ws.review(rev.id)
        self.assertNotIn('plot_rules', review['scopes'])
        self.assertTrue(review['can_approve'], review['issues'])
        self.assertFalse(any(i['code'].startswith('PLOT_') for i in review['issues']))
        # B7: the building type's own notes (scope type_rules) are told apart from these.
        # Its shared stair, ACS's first default (0.90 m flights), is measured since 2026-12-23.
        stair = [a for a in layout_notes(review) if a['code'].startswith('STAIR_')]
        self.assertEqual(sorted(a['code'] for a in stair), ['STAIR_MAIN_WIDTH', 'STAIR_ROOM_SHORT'])
        plot = [a for a in layout_notes(review) if a not in stair]
        told = codes(plot)
        self.assertTrue({'PLOT_OUTSIDE_ENVELOPE', 'PLOT_COVERAGE_EXCEEDED'} <= told, told)
        self.assertEqual(told - P.DEFAULT_CODES, set(), 'only what the plot decides, not the layout notes')
        self.assertTrue(all(a['message'].startswith(P.DEFAULT_NOTE) for a in plot))

    def test_default_plot_check_blocks_only_a_setback_the_owner_stated(self):
        import acs_brief_reader as BRIEF
        model = copy.deepcopy(REVIEW_MODEL)
        model['meta'] = dict(model.get('meta') or {}, type='villa')
        hard, soft = P.default_check(model, 'فيلا', REVIEW_REQUIREMENTS)
        self.assertEqual(hard, [])
        self.assertTrue(soft)
        stated = {'site': {'setbacks_m': {'N': 3, 'E': None, 'S': None, 'W': None}}}
        with patch.object(BRIEF, 'usable', return_value=stated):
            model['meta']['acs_brief_program'] = stated
            hard, _ = P.default_check(model, 'فيلا', REVIEW_REQUIREMENTS)
            self.assertEqual(codes(hard), {'PLOT_SETBACK_VIOLATED'})
            self.assertIn('الشمال', hard[0]['message'])
            traced, _ = P.default_check(model, 'فيلا', REVIEW_REQUIREMENTS, transcription=True)
            self.assertEqual(traced, [], "the owner's own drawing is read as drawn")
        warehouse = dict(model, meta={'type': 'warehouse'})
        self.assertEqual(P.default_check(warehouse, 'مستودع', REVIEW_REQUIREMENTS), ([], []), 'residential rules only')

    def test_a_parking_shortfall_is_told_in_plain_words_never_blocking(self):
        """Live 2026-12-07 (three storeys, two flats a floor, no flat count stated): the
        designer drew 6 stalls; its report said «المطلوب 9 مواقف … النقص 3 مواقف», and the
        review said nothing about it."""
        import acs_agent_designer as D
        brief = ('عمارة سكنية من ٣ أدوار إجمالًا: الأرضي والأول والثاني، بدون قبو، على أرض ٢٠×٢٥ متر، '
                 'في كل دور شقتان، مع درج مركزي وحوش خلفي.')
        source = json.loads((ROOT / 'tests/remediation/fixtures/designer/light_well_flats.building').read_text(encoding='utf-8'))
        building = D.normalise_building(source)
        rows = D.requirements_for(building, [], brief)
        hard, soft = P.default_check(building, brief, rows)
        self.assertEqual(hard, [])
        self.assertEqual(soft, [{'code': 'PLOT_PARKING_SHORTFALL', 'severity': 'advisory', 'message': P.DEFAULT_NOTE
                                 + 'تحتاج العمارة 9 مواقف للسيارات (موقف ونصف لكل شقة × 6 شقق، حسب اشتراطات المباني '
                                 'السكنية لوزارة البلديات والإسكان)، والمرسوم في المخطط 6 مواقف، فينقص 3 مواقف. '
                                 'لا يمنع ذلك الاعتماد؛ راجعه مع الأمانة قبل طلب الترخيص.'}])
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        review = ws.review(ws.propose(building, brief=brief, requirements=rows, expected_head=None, note='V1').id)
        self.assertIn('PLOT_PARKING_SHORTFALL', codes(review['advisories']))
        self.assertNotIn('PLOT_PARKING_SHORTFALL', codes(review['issues']), 'told, never blocking')
        # Nine stalls drawn: nothing to tell. A stated count of flats is the one counted.
        nine = copy.deepcopy(building)
        stalls = next(f for f in nine['site']['features'] if f['kind'] == 'parking')['stalls']
        stalls.extend([[0.0, 6.0, 2.5, 5.5], [2.5, 6.0, 2.5, 5.5], [5.0, 6.0, 2.5, 5.5]])
        self.assertEqual(P.default_check(nine, brief, rows), ([], []))
        twelve = rows + [requirement('u', 'unit_count', 12)]
        self.assertIn('تحتاج العمارة 18 موقفًا للسيارات (موقف ونصف لكل شقة × 12 شقة',
                      P.default_check(building, brief, twelve)[1][0]['message'])

    def test_stamp_never_adds_meta_without_rules_and_removes_provider_blocks(self):
        bare = {'floors': {}}
        self.assertEqual(P.stamp(bare, None), {'floors': {}})
        forged = {'meta': {P.META_KEY: {'envelope': [0, 0, 99, 99]}}}
        self.assertNotIn(P.META_KEY, P.stamp(forged, None)['meta'])

    def test_malformed_stamped_rules_block_instead_of_passing(self):
        blocking, _ = P.check(REVIEW_MODEL, {'schema': P.SCHEMA, 'envelope': 'all'})
        self.assertEqual(codes(blocking), {'PLOT_RULES_INVALID'})

    def test_chat_edits_keep_the_revision_rules_whatever_the_provider_returns(self):
        rules = P.resolve(NO_PARKING, REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
        b = L.propose(REVIEW_BRIEF, REVIEW_REQUIREMENTS, rules)
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        rev = ws.propose(b, brief=REVIEW_BRIEF, requirements=REVIEW_REQUIREMENTS, expected_head=None, note='بديل')
        for change in ('drop', 'forge'):
            with self.subTest(change=change):
                candidate = copy.deepcopy(ws.get(ws.head).model)
                majlis = next(r for f in candidate['floors'].values() for r in f['rooms'] if r.get('role') == 'majlis')
                majlis['name'] = 'مجلس الضيوف ' + change   # the requested rename: a real edit
                if change == 'drop':
                    del candidate['meta'][P.META_KEY]
                else:
                    candidate['meta'][P.META_KEY]['envelope'] = [0, 0, 20, 25]
                edited = admit_bound_chat_edit_candidate(ws, [{'text': 'غيّر اسم المجلس'}],
                                                         expected_head=ws.head, candidate=candidate)
                self.assertEqual(edited.model['meta'][P.META_KEY], rules)


class LandBesideTheBuilding(unittest.TestCase):
    """Review 48: a guest model held the 26.5 × 31.2 m building in its site and nothing of the
    40 × 45 m land; the land rows passed because the building fits, and the default plot check
    said nothing when the default setbacks left too little of the land for the building."""

    @staticmethod
    def model(land=None):
        model = {'meta': {'type': 'residential'}, 'wall_t': 0.2, 'site': {'w': 26.5, 'd': 31.2},
                 'levels': [{'index': 0, 'template': 'L0', 'elevation': 0, 'height': 3.2}],
                 'floors': {'L0': {'rooms': [{'id': 'r1', 'name': 'Hall', 'role': 'living', 'rect': [0, 0, 26.5, 31.2]}]}}}
        if land:
            model['meta']['acs_plot'] = land
        return model

    @staticmethod
    def rows(land_w, land_d):
        brief = 'أرض %s × %s م، مبنى 26.5 × 31.2 م' % (land_w, land_d)
        return brief, [{'id': m, 'metric': m, 'expected': v, 'source': 'requested', 'evidence': str(v)}
                       for m, v in (('site_width_m', land_w), ('site_depth_m', land_d),
                                    ('building_width_m', 26.5), ('building_depth_m', 31.2))]

    def found(self, model, land_w, land_d):
        return [(i['code'], i['requirement_id']) for i in _program(model, *self.rows(land_w, land_d))]

    def test_a_saved_design_without_its_land_is_not_blocked(self):
        # A revision saved before the land was recorded: the building must fit the land
        # stated, as before, and the owner's saved design is not blocked for it.
        self.assertEqual(self.found(self.model(), 40, 45), [])
        self.assertEqual(self.found(self.model(), 26, 45), [('REQUIREMENT_MISMATCH', 'site_width_m')])

    def test_the_land_the_plan_records_is_measured_and_holds_the_building(self):
        self.assertEqual(self.found(self.model({'w': 40, 'd': 45}), 40, 45), [])
        self.assertEqual(self.found(self.model({'w': 40, 'd': 45}), 40, 50), [('REQUIREMENT_MISMATCH', 'site_depth_m')])
        self.assertEqual(self.found(self.model({'w': 26, 'd': 45}), 26, 45), [('REQUIREMENT_MISMATCH', 'site_width_m')],
                         'the building is wider than the land it records')
        self.assertEqual(S.designed_value(self.model({'w': 40, 'd': 45}), 'site_depth_m'), 45)

    def test_a_generation_that_draws_the_building_records_its_land(self):
        rows = [requirement('w', 'site_width_m', 100), requirement('d', 'site_depth_m', 80),
                requirement('bw', 'building_width_m', 60), requirement('bd', 'building_depth_m', 40),
                requirement('l', 'level_count', 1)]
        layout = {'site': {'w': 60, 'd': 40}, 'floor_height': 10, 'wall_h': 10, 'wall_t': 0.2, 'meta': {'type': 'warehouse'},
                  'levels': [{'index': 0, 'template': 'g'}],
                  'floors': {'g': {'rooms': [{'id': 'store', 'name': 'التخزين', 'role': 'storage', 'rect': [0, 0, 40, 40],
                                              'walls': 'none'},
                                             {'id': 'ship', 'name': 'الشحن', 'role': 'shipping', 'rect': [40, 0, 20, 40],
                                              'walls': 'none'}]}}}
        with patch.object(U, 'call_llm') as call:
            out = S.generate_plan_candidate('مستودع على أرض 100 × 80 م، المبنى 60 × 40 م', rows, 'A', 6,
                                            {'kind': 'layout', 'building': layout})
        call.assert_not_called()
        self.assertEqual((out['building']['site'], out['building']['meta']['acs_plot']),
                         ({'w': 60, 'd': 40}, {'w': 100, 'd': 80}))
        self.assertEqual(_program(out['building'], 'مستودع', rows), [])

    def test_a_land_the_defaults_cannot_measure_is_told(self):
        rows = [{'metric': 'site_width_m', 'expected': 26.6}, {'metric': 'site_depth_m', 'expected': 31.3},
                {'metric': 'building_width_m', 'expected': 26.5}, {'metric': 'building_depth_m', 'expected': 31.2},
                {'metric': 'level_count', 'expected': 4}, {'metric': 'unit_count', 'expected': 8}]
        hard, soft = P.default_check(self.model(), 'عمارة سكنية، 4 أدوار، شقتين في كل دور', rows)
        self.assertEqual(hard, [])
        self.assertEqual([(s['code'], s['severity']) for s in soft], [('PLOT_BUILDING_EXCEEDS_ENVELOPE', 'advisory')])
        self.assertEqual(soft[0]['message'], P.DEFAULT_NOTE + 'أبعاد المبنى المؤكدة 26.5 × 31.2 م أكبر من المساحة القابلة '
                         'للبناء بعد الارتدادات 22.6 × 23.94 م. صغّر المبنى أو راجع الارتدادات.')
        # No land stated: nothing to measure and nothing to tell, neither with no site
        # nor with the site that is the confirmed building itself.
        self.assertEqual(P.default_check({**self.model(), 'site': {}}, 'عمارة', rows[2:]), ([], []))
        self.assertEqual(P.default_check(self.model(), 'عمارة سكنية، 4 أدوار، شقتين في كل دور', rows[2:]), ([], []))


class BackYardDoor(unittest.TestCase):
    """Round 6: the brief «… مع درج مركزي وحوش خلفي» got the back yard drawn behind the
    flats (light_well_flats.building, the yard 20 × 3 m at the back) and no ground-floor
    door onto it; the review said nothing. It is now told, never blocking."""

    BRIEF = ('عمارة سكنية من ٣ أدوار إجمالًا: الأرضي والأول والثاني، بدون قبو، على أرض ٢٠×٢٥ متر، '
             'في كل دور شقتان، مع درج مركزي وحوش خلفي.')
    NOTE = {'code': 'PLOT_BACK_YARD_NO_DOOR', 'severity': 'advisory',
            'message': 'طلبتَ حوشًا خلفيًا، ولا يوجد باب من المبنى إليه في الدور الأرضي. '
                       'لا يمنع ذلك الاعتماد؛ أضف بابًا من الدور الأرضي إلى الحوش إن أردت الخروج إليه من الداخل.'}

    @classmethod
    def setUpClass(cls):
        import acs_agent_designer as D
        source = json.loads((ROOT / 'tests/remediation/fixtures/designer/light_well_flats.building').read_text(encoding='utf-8'))
        cls.building = D.normalise_building(source)
        cls.rows = D.requirements_for(cls.building, [], cls.BRIEF)

    def with_door(self, room_id, edge, offset, building=None):
        model = copy.deepcopy(building or self.building)
        room = next(r for r in model['floors']['level_0']['rooms'] if r['id'] == room_id)
        room['doors'].append({'id': 'added_' + edge, 'edge': edge, 'offset': offset, 'width': 0.9, 'height': 2.1})
        return model

    def review(self, model, brief=None):
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        return ws.review(ws.propose(model, brief=brief or self.BRIEF, requirements=self.rows,
                                    expected_head=None, note='V1').id)

    def test_the_review_tells_it_and_never_blocks(self):
        self.assertEqual(P.back_yard_note(self.building, self.BRIEF), [self.NOTE])
        review = self.review(self.building)
        self.assertIn(self.NOTE, review['advisories'])
        self.assertNotIn('PLOT_BACK_YARD_NO_DOOR', codes(review['issues']))
        unasked = self.review(self.building, self.BRIEF.replace('وحوش خلفي', 'ومدخل من الشمال'))
        self.assertNotIn('PLOT_BACK_YARD_NO_DOOR', codes(unasked['advisories']))
        self.assertEqual(review['can_approve'], unasked['can_approve'], 'the note never changes approval')

    def test_a_door_onto_the_drawn_yard_answers_it(self):
        back = self.with_door('level_0_A_hall', 'S', 0.65)   # the corridor's back wall, onto the yard
        self.assertEqual(P.back_yard_note(back, self.BRIEF), [])
        self.assertNotIn('PLOT_BACK_YARD_NO_DOOR', codes(self.review(back)['advisories']))
        side = self.with_door('level_0_A_bed2', 'W', 1.5)    # onto the side path, not the yard
        self.assertEqual(P.back_yard_note(side, self.BRIEF), [self.NOTE])
        front = self.with_door('level_0_A_majlis', 'N', 2.0)  # out to the street side
        self.assertEqual(P.back_yard_note(front, self.BRIEF), [self.NOTE])

    def test_with_no_yard_drawn_the_back_is_the_side_away_from_the_street(self):
        bare = copy.deepcopy(self.building)
        bare['site']['features'] = [f for f in bare['site']['features'] if f['kind'] != 'yard']
        self.assertEqual(P.back_yard_note(bare, self.BRIEF), [self.NOTE])
        self.assertEqual(P.back_yard_note(self.with_door('level_0_A_hall', 'S', 0.65, bare), self.BRIEF), [])
        unknown = copy.deepcopy(bare)
        unknown['site']['streets'] = []
        self.assertEqual(P.back_yard_note(unknown, self.BRIEF), [], 'no yard and no street: the back is not known')

    def test_a_yard_drawn_as_a_floor_space_counts(self):
        model = copy.deepcopy(self.building)
        model['site']['features'] = [f for f in model['site']['features'] if f['kind'] != 'yard']
        model['floors']['level_0']['rooms'].append({'id': 'level_0_yard', 'name': 'الحوش الخلفي', 'role': 'yard',
                                                    'rect': [2.0, 22.0, 16.0, 3.0], 'doors': [], 'windows': []})
        self.assertEqual(P.back_yard_note(model, self.BRIEF), [self.NOTE])
        self.assertEqual(P.back_yard_note(self.with_door('level_0_B_hall', 'S', 0.65, model), self.BRIEF), [])

    def test_the_words_of_the_brief(self):
        for brief in ('أريد حوشًا خلفيًا', 'الحوش الخلفي للعائلة', 'فناء خلفي', 'حوش في الخلف',
                      'حوش خلف البيت', 'a house with a back yard', 'rear yard'):
            self.assertTrue(P.back_yard_requested(brief), brief)
        for brief in ('بدون حوش خلفي', 'لا نريد حوشًا خلفيًا', 'no backyard', 'حوش أمامي', 'عمارة', None):
            self.assertFalse(P.back_yard_requested(brief), brief)
            self.assertEqual(P.back_yard_note(self.building, brief), [])


def command(**extra):
    out = {'action': 'generate', 'job_id': '11111111-1111-4111-8111-111111111111', 'brief': REVIEW_BRIEF,
           'requirements': REVIEW_REQUIREMENTS, 'expected_head': None, 'option': 'C', 'confirmed': True,
           'max_provider_calls': 12}
    out.update(extra)
    return out


class WallFaceSetbacks(unittest.TestCase):
    """Live QA 2026-12-10 (H1): on a 24 m plot with 2 m side setbacks the villa's walls
    stood centred on the setback lines (x 1.90 … 22.10 m to their outer faces) and every
    check passed. A setback ends at the exterior wall's outer face."""

    @staticmethod
    def villa(x0):
        w = (24 - 2 * x0) / 2
        room = lambda rid, role, x: {'id': rid, 'role': role, 'name': rid, 'rect': [x, 6, w, 8],
                                     'walls': ['N', 'S', 'E', 'W'], 'doors': [], 'windows': []}
        return {'wall_t': 0.2, 'site': {'w': 24, 'd': 30}, 'meta': {'type': 'villa'},
                'levels': [{'index': 0, 'template': 'g'}],
                'floors': {'g': {'rooms': [room('living', 'living', x0), room('bed', 'bedroom', round(x0 + w, 4))]}}}

    def rules(self):
        return P.resolve({'streets': ['N'], 'setbacks_m': {'E': 2, 'W': 2}, 'parking': {'placement': 'none'}},
                         'فيلا', program(width=24, depth=30, levels=1, units=1), None)

    def outside(self, building, rules):
        return [f for f in P.check(building, rules)[0] if f['code'] == 'PLOT_OUTSIDE_ENVELOPE']

    def test_walls_centred_on_the_setback_line_cross_it(self):
        rules = self.rules()
        self.assertEqual(rules['envelope_faces'][0::2], [2.0, 20.0])
        self.assertEqual(rules['envelope'][0::2], [2.1, 19.8])
        found = self.outside(self.villa(2.0), rules)
        self.assertEqual(len(found), 1)
        self.assertIn('فراغان تتجاوز جدرانهما الخارجية المساحة القابلة للبناء', found[0]['message'])
        self.assertIn('حتى الوجه الخارجي للجدار', found[0]['message'])
        self.assertEqual(self.outside(self.villa(2.1), rules), [], 'outer faces on the 2 m lines pass')
        # The repair is told the rectangle the room rects must keep to.
        self.assertIn('x >= 2.1', P.repair_instruction(P.envelope_findings(self.villa(2.0), rules)))

    def test_a_version_saved_with_the_old_rules_keeps_its_measure(self):
        rules = self.rules()
        saved = {k: v for k, v in rules.items() if k not in ('envelope_faces', 'envelope_wall_t')}
        saved['envelope'] = list(rules['envelope_faces'])
        self.assertEqual(self.outside(self.villa(2.0), saved), [])

    def test_the_brief_match_measures_to_the_outer_face(self):
        from acs_brief_check import setbacks as open_strips
        self.assertAlmostEqual(open_strips(self.villa(2.0))['W'], 1.9)
        self.assertAlmostEqual(open_strips(self.villa(2.1))['W'], 2.0)
        self.assertAlmostEqual(open_strips(self.villa(2.1))['E'], 2.0)

    def test_a_setback_stated_in_the_brief_blocks_with_the_face_distance(self):
        import acs_brief_reader as BRIEF
        stated = {'site': {'setbacks_m': {'N': None, 'E': 2, 'S': None, 'W': 2}}}
        with patch.object(BRIEF, 'usable', return_value=stated):
            at_line = self.villa(2.0)
            at_line['meta']['acs_brief_program'] = stated
            hard, _ = P.default_check(at_line, 'فيلا', [])
            self.assertEqual(codes(hard), {'PLOT_SETBACK_VIOLATED'})
            self.assertTrue(any('الغرب 1.9 م حتى الوجه الخارجي للجدار، والمذكور في وصفك 2 م' in f['message']
                                for f in hard), hard)
            inside = self.villa(2.1)
            inside['meta']['acs_brief_program'] = stated
            self.assertEqual(P.default_check(inside, 'فيلا', [])[0], [])

    def test_setbacks_only_recorded_on_the_version_keep_the_centreline(self):
        # The ready examples record their planners' setbacks; their walls stand on the lines.
        recorded = self.villa(2.0)
        recorded['site']['setbacks_m'] = {'E': 2, 'W': 2}
        hard, soft = P.default_check(recorded, 'فيلا', [])
        self.assertEqual(hard, [])
        self.assertNotIn('PLOT_OUTSIDE_ENVELOPE', codes(soft))

    def test_the_row_of_cars_acs_assumes_moves_no_stated_line(self):
        """Live 2026-12-24: «الارتدادات: 4 م من الشارعين», both cars drawn in the back yard; the
        review said three rooms 4 m from the street stood inside the setbacks (its line: 5.5 m,
        the depth of a row of cars nobody asked for in front)."""
        at_line = self.villa(2.1)
        for r in at_line['floors']['g']['rooms']:
            r['rect'][1] = 4.1
        at_line['site'].update(streets=['N'], setbacks_m={'N': 4, 'E': 2, 'W': 2, 'S': 2})
        hard, soft = P.default_check(at_line, 'فيلا', [])
        self.assertEqual(hard, [])
        self.assertNotIn('PLOT_OUTSIDE_ENVELOPE', codes(soft))
        # A room over the stated line is still told, with its own severity.
        over = copy.deepcopy(at_line)
        over['floors']['g']['rooms'][0]['rect'][1] = 3.0
        self.assertEqual(codes(P.default_check(over, 'فيلا', [])[0]), {'PLOT_SETBACK_VIOLATED'})
        # Nothing stated: a front yard too shallow for the assumed row is told, until the
        # plan draws its own cars; the default setback is then the line.
        silent = copy.deepcopy(at_line)
        silent['site'].pop('setbacks_m')
        told = lambda b: [f['message'] for f in P.default_check(b, 'فيلا', [])[1] if f['code'] == 'PLOT_OUTSIDE_ENVELOPE']
        self.assertTrue(told(silent))
        silent['site']['features'] = [{'id': 'p', 'kind': 'parking', 'name': 'مواقف', 'rect': [4, 20, 5, 5.5],
                                       'stalls': [[4, 20, 2.5, 5.5], [6.5, 20, 2.5, 5.5]]}]
        self.assertFalse(any('من 5.5' in m for m in told(silent)), told(silent))


class Contract(unittest.TestCase):
    def test_generation_command_accepts_a_plot_block_and_preflights_it(self):
        self.assertEqual(S.generation_command(command(plot=NO_PARKING))['plot'], NO_PARKING)
        self.assertNotIn('plot', S.generation_command(command()))
        with self.assertRaises(PlanError) as caught:
            S.generation_command(command(plot={'streets': ['N'], 'parking': {'placement': 'front_setback'}}))
        self.assertEqual(caught.exception.code, 'PLOT_PARKING_DOES_NOT_FIT')
        with self.assertRaises(PlanError) as caught:
            S.generation_command(command(plot={'streets': ['N'], 'unknown': 1}))
        self.assertEqual(caught.exception.code, 'INVALID_PLOT_RULES')
        with self.assertRaises(PlanError):
            S.generation_command(command(brief='مستودع بعرض 20 متر', plot=NO_PARKING))

    def test_parent_stamps_the_rules_from_the_command_not_from_the_worker(self):
        from test_connected_workspace import WorkspaceLifecycle, Runner, PROJECT, ACTOR
        rules = P.resolve(NO_PARKING, REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
        b = L.propose(REVIEW_BRIEF, REVIEW_REQUIREMENTS, rules)
        b['meta'][P.META_KEY] = dict(rules, envelope=[0, 0, 20, 25])   # a forged worker/provider block
        fixture = WorkspaceLifecycle()
        fixture.setUp()
        try:
            runner = Runner(b)
            rid = S.generate_and_save(fixture.store, PROJECT, ACTOR, command(plot=NO_PARKING), runner=runner)
            self.assertEqual(runner.calls[0][1]['plot'], NO_PARKING)
            view = S.view(fixture.store, PROJECT, ACTOR)
            self.assertEqual(view['head'], rid)
            self.assertEqual(fixture.store.workspace_snapshot(PROJECT, actor_id=ACTOR) and
                             S.workspace(fixture.store, PROJECT, ACTOR).get(rid).model['meta'][P.META_KEY], rules)
            self.assertTrue(view['authority']['can_approve_concept'])
            self.assertEqual(view['plot_rules']['envelope'], rules['envelope_faces'])
            advisories = [f for f in view['review_findings'] if f.get('severity') == 'advisory']
            self.assertTrue(advisories and all(f['message'].startswith('ملاحظة استشارية') for f in advisories))
            for text in rules['assumptions']:
                self.assertIn(text, view['planning_assumptions'])
            # The stamped block travels through approval and every export unchanged.
            from acs_plan_persisted_commands import execute_persisted_plan_command
            import base64
            approved = execute_persisted_plan_command(fixture.store, PROJECT, {
                'action': 'approve', 'expected_head': rid, 'confirmed': True, 'acknowledge_concept_only': True},
                actor_id=ACTOR, verifier=S.existing_geometry_verifier)
            self.assertEqual(approved['baseline'], rid)
            for fmt in ('svg', 'pdf', 'dxf', 'ifc', 'gltf'):
                result = S.artifact(fixture.store, PROJECT, ACTOR,
                                    {'action': 'artifact', 'revision_id': rid, 'format': fmt, 'level_index': 0})
                self.assertTrue(base64.b64decode(result['data_base64']), fmt)
        finally:
            fixture.tearDown()


class GenerationPipeline(unittest.TestCase):
    """The model is stubbed: it answers like a planner that followed the prompt."""

    def setUp(self):
        self.rules = P.resolve(NO_PARKING, REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C')
        self.reference = L.propose(REVIEW_BRIEF, REVIEW_REQUIREMENTS, self.rules)
        self.rooms = {(t, r['id']): r for t, f in self.reference['floors'].items() for r in f['rooms']}
        self.calls = []

    def provider(self, offset=(0.0, 0.0)):
        from acs_workspace_progress import planning_system
        def call(text, **kw):
            consume()
            stage = kw.get('stage')
            self.calls.append({'stage': stage, 'text': text,
                               'system': kw.get('system_override') or planning_system(stage) or ''})
            if stage == 'plan_chunk':
                asked = json.loads(text.split('منطقة):\n', 1)[1].split('\n\n', 1)[0])
                out = []
                for zone in asked:
                    room = copy.deepcopy(self.rooms[(zone['template'], zone['id'])])
                    room['rect'] = [room['rect'][0] - offset[0], room['rect'][1] - offset[1]] + room['rect'][2:]
                    out.append({k: room[k] for k in ('id', 'rect', 'role', 'walls', 'unit_id', 'core_id', 'name')
                                if k in room})
                return json.dumps({'rooms': out}, ensure_ascii=False)
            if stage == 'detail':
                context = json.loads(text)
                return json.dumps({'rooms': [{k: self.rooms[(context['target_template'], rid)][k]
                                              for k in ('id', 'doors', 'windows', 'points')}
                                             for rid in context['requested_ids']]}, ensure_ascii=False)
            raise AssertionError('unexpected stage ' + str(stage))
        return call

    def run_pipeline(self, offset=(0.0, 0.0)):
        with patch.object(U, 'call_llm', side_effect=self.provider(offset)):
            return S.generate_plan_candidate(REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C', 12, plot=NO_PARKING)

    def test_prompt_states_the_envelope_and_the_ground_and_typical_templates(self):
        result = self.run_pipeline()
        chunks = [c for c in self.calls if c['stage'] == 'plan_chunk']
        self.assertTrue(chunks)
        for call in chunks:
            self.assertIn('المساحة القابلة للبناء حتى الوجه الخارجي للجدران: x من 2 إلى 18 وz من 3 إلى 23', call['text'])
            self.assertIn('داخل x من 2.1 إلى 17.9 وz من 3.1 إلى 22.9', call['text'])
            self.assertIn('قالب الدور الأرضي (residential_2_ground) مستقل عن قالب الدور المتكرر (residential_2)', call['text'])
            self.assertIn('اشتراطات الأرض', call['text'])
            self.assertNotIn('لا تضف مصعداً أو ارتدادات أو موقفاً', call['text'])
            self.assertIn('PLOT RULES', call['system'])
        templates = {json.loads(c['text'].split('منطقة):\n', 1)[1].split('\n\n', 1)[0])[0]['template'] for c in chunks}
        self.assertEqual(templates, {'residential_2_ground', 'residential_2'})
        details = [c for c in self.calls if c['stage'] == 'detail']
        self.assertTrue(details and all('context.plot' in c['system'] for c in details))
        self.assertTrue(all(json.loads(c['text'])['plot']['streets'] == ['N'] for c in details))
        building = result['building']
        self.assertEqual(building['meta'][P.META_KEY], self.rules)
        self.assertEqual(building['site'], {'w': 20.0, 'd': 25.0})
        self.assertEqual(P.check(building, self.rules)[0], [])
        self.assertNotEqual(building['meta'].get('acs_layout_method'), 'bounded_plot_envelope_fallback_v1')

    def test_a_layout_drawn_at_the_land_origin_is_moved_into_the_envelope(self):
        result = self.run_pipeline(offset=(2.0, 3.0))
        self.assertFalse(any(c['stage'] == 'repair' for c in self.calls))
        self.assertEqual(P.envelope_findings(result['building'], self.rules), [])
        self.assertTrue(any('نُقل المبنى كله 3.61 م ليقع داخل المساحة القابلة للبناء' in a for a in result['building']['meta']['assumptions']))

    def test_layout_outside_the_envelope_is_repaired_with_the_numbers(self):
        from acs_workspace_progress import planning_system
        bad = copy.deepcopy(self.reference)
        for floor in bad['floors'].values():
            for room in floor['rooms']:
                if abs(room['rect'][0] + room['rect'][2] - 17.9) < 1e-6:   # east wall face on the 18 m line
                    room['rect'][2] += 0.5                            # east rooms cross the side setback
        calls = []
        def provider(text, **kw):
            consume()
            calls.append(kw.get('stage'))
            if kw.get('stage') == 'repair':
                self.assertIn('BUILDABLE ENVELOPE: every room rect must satisfy x >= 2.1, z >= 3.1, x + w <= 17.9, z + d <= 22.9',
                              kw['system_override'])
                self.assertIn('PLOT_OUTSIDE_ENVELOPE', text)
                return json.dumps({'floors': {t: {'rooms': [{k: r[k] for k in ('id', 'name', 'role', 'unit_id', 'core_id', 'rect', 'walls') if k in r}
                                                             for r in f['rooms']]} for t, f in self.reference['floors'].items()}},
                                  ensure_ascii=False)
            context = json.loads(text)
            return json.dumps({'rooms': [{k: self.rooms[(context['target_template'], rid)][k]
                                          for k in ('id', 'doors', 'windows', 'points')} for rid in context['requested_ids']]})
        layout = {'kind': 'layout', 'building': {k: v for k, v in bad.items() if k != 'meta'}}
        layout['building']['meta'] = {'assumptions': []}
        for floor in layout['building']['floors'].values():
            for room in floor['rooms']:
                for key in ('doors', 'windows', 'points'):
                    room.pop(key, None)
        with patch.object(U, 'call_llm', side_effect=provider):
            result = S.generate_plan_candidate(REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C', 12, layout, used_calls=2, plot=NO_PARKING)
        self.assertEqual(calls[0], 'repair')
        self.assertEqual(P.check(result['building'], self.rules)[0], [])

    def test_failed_openings_fall_back_inside_the_envelope(self):
        with patch('acs_residential_generation.detail', side_effect=PlanError('PLAN_DETAIL_INCOMPLETE', 'bad')):
            result = S.generate_plan_candidate(REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C', 12,
                                               {'kind': 'layout', 'building': self.reference}, used_calls=2,
                                               plot=NO_PARKING)
        self.assertEqual(result['building']['meta']['acs_layout_method'], 'bounded_plot_envelope_fallback_v1')
        self.assertEqual(P.check(result['building'], self.rules)[0], [])

    def test_legacy_generation_without_plot_keeps_the_old_program_text(self):
        seen = []
        def provider(text, **kw):
            seen.append(text)
            raise PlanError('STOP', 'stop')
        with patch.object(U, 'call_llm', side_effect=provider), self.assertRaises(PlanError):
            S.generate_plan_candidate(REVIEW_BRIEF, REVIEW_REQUIREMENTS, 'C', 3)
        self.assertIn('لا تضف مصعداً أو ارتدادات أو موقفاً', seen[0])
        self.assertNotIn('اشتراطات الأرض', seen[0])


if __name__ == '__main__':
    unittest.main()
