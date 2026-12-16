"""SVG XML + DXF round-trip evidence. Does not claim native AutoCAD testing."""
import io
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from acs_plan_review import PlanError, PlanWorkspace
import acs_plan_projection as C
from test_plan_review import model, BRIEF, program, verified
import ezdxf  # mandatory for this dedicated suite; do not silently skip it


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.ws = PlanWorkspace()
        self.rev = self.ws.propose(model(), brief=BRIEF, requirements=program(),
                                   expected_head=None, note='projection fixture')

    def test_draft_projection_is_not_approval(self):
        p = C.project(self.rev, 0)
        self.assertEqual(p['scope'], 'SPACE_BOUNDARIES_ONLY')
        self.assertFalse(p['construction_approved'])
        self.assertIn('doors', p['not_projected'])
        self.assertIsNone(self.ws.baseline)

    def test_projection_preserves_source_coordinates(self):
        p = C.project(self.rev, 0)['primitives'][0]
        self.assertEqual(p['rect_xz_m'], [0, 0, 4, 4])
        self.assertEqual(p['cad_polygon_xy_m'], [[0, 0], [4, 0], [4, -4], [0, -4]])
        self.assertEqual(p['space_rect_area_m2'], 16)

    def test_floor_instance_ids_are_distinct_and_stable(self):
        first = C.project(self.rev, 0)['primitives']
        second = C.project(self.rev, 1)['primitives']
        self.assertNotEqual(first[0]['source_id'], second[0]['source_id'])
        self.assertEqual(first, C.project(self.rev, 0)['primitives'])

    def test_explicit_requirement_links_are_carried_without_guessing(self):
        m = model()
        m['floors']['g']['rooms'][0]['requirement_ids'] = ['beds']
        reqs = program()
        rev = self.ws.propose(m, brief=BRIEF, requirements=reqs,
                              expected_head=self.ws.head, note='link bedroom requirement')
        projected = C.project(rev, 0)
        bed, hall, stair = projected['primitives']
        self.assertEqual(bed['requirement_refs'], [
            {'requirement_id': 'beds', 'source': 'requested', 'source_id': None}])
        self.assertEqual(hall['requirement_refs'], [])
        self.assertEqual(stair['requirement_refs'], [])
        self.assertEqual(projected['requirements_hash'], C.digest(reqs))
        self.assertEqual(projected['provenance_schema'], C.PROVENANCE_SCHEMA)
        self.assertFalse(any('evidence' in ref for ref in bed['requirement_refs']))

    def test_external_requirement_source_id_is_preserved_not_fabricated(self):
        m = model()
        m['floors']['g']['rooms'][0]['requirement_ids'] = ['beds']
        reqs = program()
        reqs[2]['source_id'] = 'brief:user:span-3'
        rev = self.ws.propose(m, brief=BRIEF, requirements=reqs,
                              expected_head=self.ws.head, note='source identity')
        ref = C.project(rev, 0)['primitives'][0]['requirement_refs'][0]
        self.assertEqual(ref['source_id'], 'brief:user:span-3')

    def test_unknown_or_ambiguous_requirement_links_fail_closed(self):
        for links in (['missing'], ['beds', 'beds'], 'beds'):
            with self.subTest(links=links):
                m = model(); m['floors']['g']['rooms'][0]['requirement_ids'] = links
                before = self.ws.head
                with self.assertRaises(PlanError) as got:
                    self.ws.propose(m, brief=BRIEF, requirements=program(),
                                    expected_head=before, note='bad provenance fixture')
                self.assertEqual(got.exception.code, 'INVALID_PROVENANCE_LINK')
                self.assertEqual(self.ws.head, before)

    def test_svg_contains_actual_dimensions_and_scope(self):
        text = C.to_svg(self.rev, 0)
        svg = ET.fromstring(text)
        self.assertEqual(svg.attrib['role'], 'img')
        self.assertIn('4 × 4 م', text)   # round 5: the room read aloud in Arabic
        # Round 5: the description a screen reader reads is Arabic; it still says the
        # sheet is not for construction.
        self.assertIn('ليست للتنفيذ', svg.find('{*}desc').text)
        self.assertNotIn('Not construction documents', text)
        self.assertEqual(len(svg.findall('{*}g')), 3)   # one group per room: bedroom, hall, stair

    def test_svg_model_text_is_escaped_and_xml_controls_removed(self):
        m = model(); m['floors']['g']['rooms'][0]['name'] = '<script>alert(1)</script>\x00مجلس'
        rev = self.ws.propose(m, brief=BRIEF, requirements=program(), expected_head=self.ws.head, note='label')
        text = C.to_svg(rev, 0)
        root = ET.fromstring(text)
        self.assertFalse(root.findall('.//{*}script'))
        self.assertIn('&lt;script&gt;', text)
        self.assertIn('مجلس', text)
        self.assertNotIn('\x00', text)

    def test_dxf_roundtrip_declares_meters_and_version(self):
        result = C.to_dxf(self.rev, 0)
        doc = ezdxf.read(io.StringIO(result['dxf_text']))
        self.assertEqual(doc.units, 6)
        self.assertEqual(doc.dxfversion, 'AC1024')
        self.assertFalse(doc.audit().has_errors)
        self.assertFalse(result['native_dwg'])
        self.assertFalse(result['autocad_verified'])

    def test_dxf_polygons_match_projection_and_roundtrip_provenance(self):
        result = C.to_dxf(self.rev, 0)
        doc = ezdxf.read(io.StringIO(result['dxf_text']))
        entities = list(doc.modelspace().query('LWPOLYLINE'))
        self.assertEqual(len(entities), 3)   # one closed polygon per room: bedroom, hall, stair
        for entity, primitive in zip(entities, result['manifest']['primitives']):
            self.assertTrue(entity.closed)
            self.assertEqual([list(v) for v in entity.get_points('xy')], primitive['cad_polygon_xy_m'])
            self.assertEqual(entity.get_xdata('ACS_PLAN')[0].value, primitive['source_id'])
            self.assertEqual(entity.get_xdata('ACS_PLAN')[2].value, self.rev.model_hash)
            self.assertEqual(entity.get_xdata('ACS_PLAN')[3].value,
                             result['manifest']['requirements_hash'])

    def test_dxf_labels_preserve_arabic(self):
        m = model(); m['floors']['g']['rooms'][0]['name'] = 'غرفة النوم'
        rev = self.ws.propose(m, brief=BRIEF, requirements=program(), expected_head=self.ws.head, note='label')
        doc = ezdxf.read(io.StringIO(C.to_dxf(rev, 0)['dxf_text']))
        self.assertIn('غرفة النوم', [e.dxf.text for e in doc.modelspace().query('TEXT')])

    def test_unknown_floor_never_falls_back_to_first_floor(self):
        for index in (10, None, '0', True):
            with self.assertRaises(PlanError): C.project(self.rev, index)

    def test_no_export_on_invalid_geometry(self):
        m = model(); m['floors']['g']['rooms'][0]['rect'][0] = 20
        rev = self.ws.propose(m, brief=BRIEF, requirements=program(), expected_head=self.ws.head, note='invalid fixture')
        with self.assertRaises(PlanError): C.to_dxf(rev, 0)
        with self.assertRaises(PlanError): C.to_svg(rev, 0)

    def test_missing_dxf_library_is_reported_not_silent_conversion(self):
        with patch.dict(sys.modules, {'ezdxf': None}):
            with self.assertRaises(PlanError) as got: C.to_dxf(self.rev, 0)
        self.assertEqual(got.exception.code, 'CAD_DEPENDENCY_UNAVAILABLE')

    def test_projection_does_not_modify_source(self):
        before = self.rev.model_json
        C.to_svg(self.rev, 0); C.to_dxf(self.rev, 0)
        self.assertEqual(self.rev.model_json, before)
        self.assertEqual(self.rev.model, model())

    def test_review_47_a_draft_sheet_says_draft_and_only_its_own_approval_says_approved(self):
        """Review 47: every sheet said it was drawn «من النموذج المعتمد» (the description a
        screen reader reads and the title block), a draft's too: a Revision carries no
        approval. A sheet says «المعتمد» only when it is given this revision's approval (the
        workspace's Approval or its handoff baseline); without one, or with another
        revision's, it says it is drawn from a draft not approved yet."""
        approved_line = 'مخطط معماري مفاهيمي من النموذج المعتمد'
        draft_line = 'مخطط معماري مفاهيمي من مسودة لم تُعتمد بعد'

        def svg(text):
            root = ET.fromstring(text)
            return root.find('{*}desc').text, [t.text for t in root.iterfind('.//{*}text')]

        def dxf(result):
            return [e.dxf.text for e in ezdxf.read(io.StringIO(result['dxf_text'])).modelspace().query('TEXT')]

        ws = PlanWorkspace(verified)
        rev = ws.propose(model(), brief=BRIEF, requirements=program(), expected_head=None, note='draft')
        levels = len(rev.model['levels'])

        def says_draft(approval):
            desc, texts = svg(C.to_svg(rev, 0, approval))
            self.assertIn('من مسودة لم تُعتمد بعد', desc)
            self.assertNotIn('المعتمد', desc)
            self.assertEqual((texts.count(draft_line), texts.count(approved_line)), (1, 0))
            desc, texts = svg(C.render_svg_set(rev, approval)['svg_text'])
            self.assertIn('وهي مسودة لم تُعتمد بعد', desc)
            self.assertNotIn('المعتمد', desc)
            self.assertEqual((texts.count(draft_line), texts.count(approved_line)), (levels, 0))
            texts = dxf(C.to_dxf(rev, 0, approval))
            self.assertEqual((texts.count(draft_line), texts.count(approved_line)), (1, 0))
            texts = dxf(C.to_dxf_set(rev, approval))
            self.assertEqual((texts.count(draft_line), texts.count(approved_line)), (levels, 0))

        says_draft(None)
        approval = ws.approve(rev.id, expected_head=rev.id, actor_label='reviewer',
                              confirmed=True, acknowledge_concept_only=True)
        baseline = ws.handoff(rev.id)['baseline']
        for receipt in (approval, baseline):
            desc, texts = svg(C.to_svg(rev, 0, receipt))
            self.assertIn('من النموذج المعتمد', desc)
            self.assertNotIn('مسودة', desc)
            self.assertEqual((texts.count(draft_line), texts.count(approved_line)), (0, 1))
            desc, texts = svg(C.render_svg_set(rev, receipt)['svg_text'])
            self.assertNotIn('مسودة', desc)
            self.assertEqual((texts.count(draft_line), texts.count(approved_line)), (0, levels))
            texts = dxf(C.to_dxf(rev, 0, receipt))
            self.assertEqual((texts.count(draft_line), texts.count(approved_line)), (0, 1))
            texts = dxf(C.to_dxf_set(rev, receipt))
            self.assertEqual((texts.count(draft_line), texts.count(approved_line)), (0, levels))
        # Another revision's approval, or a receipt whose content no longer matches, is no approval.
        other = ws.propose(model(), brief=BRIEF + ' ', requirements=program(), expected_head=rev.id, note='later')
        self.assertTrue(C.is_approved(rev, baseline))
        self.assertFalse(C.is_approved(other, baseline))
        self.assertFalse(C.is_approved(rev, dict(baseline, content_hash='0' * 64)))
        self.assertFalse(C.is_approved(rev, {'revision_id': rev.id}))
        says_draft(dict(baseline, revision_id=other.id))


if __name__ == '__main__':
    unittest.main(verbosity=2)
