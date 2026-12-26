"""Required independent reader for one approved computed residential stair case.

CI-only dependency: ifcopenshell==0.9.0.post1. Missing dependency is a hard
import failure, never a skip or an internal-parser substitute. The IFC artifact
contains spaces (with Qto_SpaceBaseQuantities), unoccupied roof reference zones
and, since QA E-4 (2026-11-29), the building elements the approved sheets draw:
walls, doors and windows in their openings, a slab per level and the canonical
U stairs built from their own components. Since the night audit of 2026-12-23 each
roof level is its flat plate (IfcSlab .ROOF.) and parapets (IfcWall .PARAPET.) as the
approved 3D draws them; no other roof BIM (no IfcRoof, layers, slope or drainage).
"""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element
import ifcopenshell.util.placement
import ifcopenshell.util.shape
import ifcopenshell.util.unit
import ifcopenshell.validate

from acs_geometry_contract import exterior_space
from acs_plan_persisted_commands import execute_persisted_plan_command
from acs_plan_review import canonical, digest
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from acs_residential_layout import propose
import acs_workspace_service as workspace_service
from tools.acs_plan_ifc_export import export_approved_ifc
from test_connected_workspace import ACTOR, PROJECT, Runner, command
from test_residential_layout_fallback import program


def physical_ifc_id(model_hash, canonical_id):
    """Independent implementation of the repository's declared identity contract.

    The reader itself supplies schema, placement and solid interpretation; no
    exporter parser or geometry routine is used to inspect the serialized file.
    """
    alphabet = json.loads((ROOT / 'acs_bim.json').read_text())['global_id_alphabet']
    seed = json.dumps({'m': model_hash, 'id': canonical_id, 's': 'IFC4'},
                      ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    value = int(hashlib.sha256(seed.encode('utf-8')).hexdigest()[:32], 16)
    return ''.join(alphabet[(value >> shift) & 63] for shift in range(126, -1, -6))



def space_room_id(space):
    """The plan id of an exported space: its ACS_SpaceSource RoomId, or for a roof
    reference the room part of its CanonicalId (LongName is its Arabic name)."""
    import ifcopenshell.util.element
    psets = ifcopenshell.util.element.get_psets(space)
    if 'ACS_SpaceSource' in psets:
        return psets['ACS_SpaceSource']['RoomId']
    return psets['ACS_RoofReference']['CanonicalId'].rsplit('.', 1)[1]

class ConnectedStairIfcReader(unittest.TestCase):
    def test_approved_fallback_exports_exact_physical_spaces_only(self):
        brief = 'عمارة دورين، كل دور شقتين. جهة الشارع: جنوب'
        requirements = program()
        candidate = propose(brief, requirements)
        self.assertIsNotNone(candidate)
        runner = Runner(candidate)  # Deterministic synthetic reply; no provider.
        with tempfile.TemporaryDirectory(prefix='acs-stair-ifc-reader-') as directory:
            root = Path(directory)
            database = SQLitePlanStore(root / 'plans.sqlite3')
            database.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(database)
            revision_id = workspace_service.generate_and_save(
                store, PROJECT, ACTOR,
                dict(command(), brief=brief, requirements=requirements, max_provider_calls=6),
                runner=runner)
            approved = execute_persisted_plan_command(
                store, PROJECT,
                {'action': 'approve', 'expected_head': revision_id,
                 'confirmed': True, 'acknowledge_concept_only': True},
                actor_id=ACTOR, verifier=workspace_service.existing_geometry_verifier)
            self.assertEqual(approved['baseline'], revision_id)
            # Reopen through the persisted connected adapter before exporting.
            reopened_store = SQLitePlanStoreAdapter(SQLitePlanStore(root / 'plans.sqlite3'))
            workspace = workspace_service.workspace(reopened_store, PROJECT, ACTOR)
            revision = workspace.get(revision_id)
            model = revision.model
            before = canonical(model)
            self.assertEqual(digest(model), revision.model_hash)
            stairs = [o for f in model['floors'].values() for r in f['rooms']
                      for o in r.get('objects', []) if o.get('form') == 'u_return']
            self.assertTrue(stairs, 'the regression must exercise the new canonical stairs')
            self.assertTrue(any('stair_source_template' in level for level in model['levels']))

            path = root / 'approved-spaces.ifc'
            receipt = export_approved_ifc(workspace, revision_id, path)
            self.assertEqual(receipt['ifc_scope'], 'APPROVED_PLAN_ELEMENTS')
            self.assertEqual(receipt['revision_id'], revision_id)
            self.assertEqual(receipt['model_hash'], revision.model_hash)
            self.assertEqual(receipt['artifact_sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
            parsed = ifcopenshell.open(str(path))
            self.assertEqual(parsed.schema, 'IFC4')
            logger = ifcopenshell.validate.json_logger()
            ifcopenshell.validate.validate(parsed, logger)
            self.assertEqual(logger.statements, [], str(logger.statements))
            self.assertEqual(ifcopenshell.util.unit.calculate_unit_scale(parsed), 1.0)

            expected_storeys, expected_spaces, expected_roofs, exterior = {}, {}, {}, {}
            for level in model['levels']:
                elevation = level.get('elevation', level['index'] * model['floor_height'])
                level_source = 'bld_0.flr_' + str(level['index'])
                storey_id = physical_ifc_id(revision.model_hash, 'bld_0.flr_' + str(level['index']))
                is_roof = level.get('kind') == 'roof'
                if not is_roof:
                    expected_storeys[storey_id] = elevation
                for room in model['floors'][level['template']]['rooms']:
                    source = 'bld_0.flr_%s.%s.%s' % (level['index'], level['template'], room['id'])
                    space_id = physical_ifc_id(revision.model_hash, source)
                    self.assertNotIn(space_id, expected_spaces)
                    self.assertNotIn(space_id, expected_roofs)
                    x, z, width, depth = room['rect']
                    height = room.get('wall_h', room.get('height', model['wall_h']))
                    target = expected_roofs if is_roof else expected_spaces
                    exterior[space_id] = exterior_space(room)
                    target[space_id] = (level_source if is_roof else storey_id, room['id'],
                        ((x, x + width), (-(z + depth), -z), (elevation, elevation + height)), source)

            storeys = parsed.by_type('IfcBuildingStorey')
            spaces = parsed.by_type('IfcSpace')
            roof_references = parsed.by_type('IfcSpatialZone')
            self.assertEqual({s.GlobalId for s in storeys}, set(expected_storeys))
            self.assertEqual({s.GlobalId for s in spaces}, set(expected_spaces))
            self.assertEqual({s.GlobalId for s in roof_references}, set(expected_roofs))
            self.assertEqual(receipt['ifc_content_scope'], 'SPACES_PLAN_ELEMENTS_AND_UNOCCUPIED_ROOF_REFERENCES')
            manifest = receipt['ifc_manifest']
            self.assertEqual(manifest['level_count'], len(expected_storeys))
            self.assertEqual(manifest['space_count'], len(expected_spaces))
            self.assertEqual(manifest['roof_level_count'], sum(l.get('kind') == 'roof' for l in model['levels']))
            self.assertEqual(manifest['roof_reference_count'], len(expected_roofs))
            product_counts = Counter(product.is_a() for product in parsed.by_type('IfcProduct'))
            connections = [o for f in model['floors'].values() for r in f['rooms']
                           for o in r.get('objects', []) if o.get('form') == 'u_return']
            occupied = [l for l in model['levels'] if l.get('kind') != 'roof']
            self.assertEqual({k: product_counts[k] for k in ('IfcSite', 'IfcBuilding', 'IfcBuildingStorey',
                                                             'IfcSpace', 'IfcSpatialZone', 'IfcSlab', 'IfcStair')},
                             {'IfcSite': 1, 'IfcBuilding': 1, 'IfcBuildingStorey': len(expected_storeys),
                              'IfcSpace': len(expected_spaces), 'IfcSpatialZone': len(expected_roofs),
                              'IfcSlab': len(model['levels']), 'IfcStair': len(connections)})
            roofs = [l for l in model['levels'] if l.get('kind') == 'roof']
            self.assertEqual(Counter(s.PredefinedType for s in parsed.by_type('IfcSlab')),
                             {'FLOOR': len(occupied), 'ROOF': len(roofs)})
            self.assertEqual((manifest['slab_count'], manifest['roof_slab_count']), (len(model['levels']), len(roofs)))
            self.assertEqual(sum(w.PredefinedType == 'PARAPET' for w in parsed.by_type('IfcWall')),
                             manifest['parapet_count'])
            for entity, key in (('IfcWall', 'wall_count'), ('IfcDoor', 'door_count'),
                                ('IfcWindow', 'window_count'), ('IfcStair', 'stair_count')):
                self.assertGreater(len(parsed.by_type(entity)), 0, entity)
                self.assertEqual(len(parsed.by_type(entity)), manifest[key], entity)
            self.assertEqual(len(parsed.by_type('IfcOpeningElement')), manifest['opening_count'])
            for entity in ('IfcStairFlight', 'IfcRoof', 'IfcWallStandardCase'):
                # The pinned reader can return a tuple. Require zero entities,
                # independent of the concrete empty sequence representation.
                self.assertEqual(len(parsed.by_type(entity)), 0, entity + ' is not exported')
            self.assertTrue(receipt['losses'], 'what the IFC does not carry is stated')
            quantities = {}
            for relation in parsed.by_type('IfcRelDefinesByProperties'):
                if relation.RelatingPropertyDefinition.is_a('IfcElementQuantity'):
                    for space in relation.RelatedObjects:
                        quantities[space.GlobalId] = {q.Name: q[3] for q in relation.RelatingPropertyDefinition.Quantities}
            self.assertEqual(set(quantities), set(expected_spaces), 'area quantities on every occupied space')
            for gid, row in quantities.items():
                self.assertLessEqual(row['NetFloorArea'], row['GrossFloorArea'] + 1e-9)
            for opening in parsed.by_type('IfcOpeningElement'):
                self.assertEqual(len(opening.VoidsElements), 1)
                self.assertTrue(opening.VoidsElements[0].RelatingBuildingElement.is_a('IfcWall'))
                self.assertEqual(len(opening.HasFillings), 1)
            root_ids = [entity.GlobalId for entity in parsed.by_type('IfcRoot')]
            self.assertEqual(len(root_ids), len(set(root_ids)))

            containers = {}
            for relation in parsed.by_type('IfcRelContainedInSpatialStructure'):
                for element in relation.RelatedElements:
                    # IFC4 WR31: a spatial structure element (a space) is never contained.
                    self.assertFalse(element.is_a('IfcSpatialStructureElement'), element.is_a())
                    self.assertNotIn(element.GlobalId, containers)
                    containers[element.GlobalId] = relation.RelatingStructure.GlobalId
            # AE-7: a storey's spaces are its IfcRelAggregates, one parent per space.
            aggregated = {}
            for storey in storeys:
                for relation in storey.IsDecomposedBy:
                    for child in relation.RelatedObjects:
                        self.assertTrue(child.is_a('IfcSpace'), child.is_a())
                        self.assertNotIn(child.GlobalId, aggregated)
                        aggregated[child.GlobalId] = storey.GlobalId
            references = {}
            for relation in parsed.by_type('IfcRelReferencedInSpatialStructure'):
                self.assertTrue(relation.RelatingStructure.is_a('IfcBuilding'))
                for element in relation.RelatedElements:
                    self.assertNotIn(element.GlobalId, references)
                    references[element.GlobalId] = relation.RelatingStructure.GlobalId
            self.assertEqual(set(references), set(expected_roofs))
            settings = ifcopenshell.geom.settings()
            settings.set(settings.USE_WORLD_COORDS, True)
            elevations = {o['stair']['source_level_index']: (o['stair']['source_elevation_m'],
                                                             o['stair']['target_elevation_m']) for o in connections}
            for product in parsed.by_type('IfcElement'):
                if product.is_a('IfcOpeningElement'):
                    continue
                verts = ifcopenshell.geom.create_shape(settings, product).geometry.verts
                self.assertTrue(verts and all(math.isfinite(v) for v in verts), product.Name)
                if product.is_a('IfcStair'):
                    # Built from the U-stair contract's components: from the floor it
                    # leaves to just under the floor it reaches.
                    level = int(product.Name.split('.flr_')[1].split('.')[0])
                    low, high = elevations[level]
                    self.assertAlmostEqual(min(verts[2::3]), low, places=6)
                    self.assertLess(max(verts[2::3]), high)
                    self.assertGreater(max(verts[2::3]), (low + high) / 2)
            for storey in storeys:
                elevation = expected_storeys[storey.GlobalId]
                self.assertAlmostEqual(storey.Elevation, elevation, places=6)
                transform = ifcopenshell.util.placement.get_local_placement(storey.ObjectPlacement)
                self.assertAlmostEqual(float(transform[2, 3]), elevation, places=6)
            for space in list(spaces) + list(roof_references):
                is_roof = space.is_a('IfcSpatialZone')
                storey_id, room_id, bounds, source = (expected_roofs if is_roof else expected_spaces)[space.GlobalId]
                self.assertEqual(space_room_id(space), room_id)
                self.assertNotEqual(space.LongName, room_id, 'LongName is the space\'s readable name, not its id')
                self.assertRegex(space.LongName, '[\u0600-\u06FF]')
                if is_roof:
                    self.assertNotIn(space.GlobalId, containers)
                    self.assertEqual(space.PredefinedType, 'USERDEFINED')
                    self.assertEqual(space.ObjectType, 'ACS_UNOCCUPIED_ROOF_REFERENCE')
                    props = ifcopenshell.util.element.get_psets(space)['ACS_RoofReference']
                    self.assertEqual(props['LevelKind'], 'roof')
                    self.assertIs(props['IsOccupied'], False)
                    self.assertIs(props['CountsInFloorArea'], False)
                    self.assertEqual(props['ReferenceGeometry'], 'EXTRUDED_REFERENCE_EXTENT')
                    self.assertIs(props['CanonicalHeightDeclared'], True)
                    self.assertEqual(props['CanonicalId'], source)
                    self.assertEqual(props['CanonicalLevelId'], storey_id)
                    metadata = next(r for r in receipt['roof_reference_metadata'] if r['canonical_id'] == source)
                    self.assertEqual(metadata['reference_geometry'], props['ReferenceGeometry'])
                    self.assertIs(metadata['canonical_height_declared'], True)
                else:
                    self.assertNotIn(space.GlobalId, containers)
                    self.assertEqual(aggregated[space.GlobalId], storey_id)
                    self.assertEqual([r.RelatingObject.GlobalId for r in space.Decomposes], [storey_id])
                    self.assertEqual(space.PredefinedType,
                                     'EXTERNAL' if exterior[space.GlobalId] else 'INTERNAL')
                shape = ifcopenshell.geom.create_shape(settings, space)
                vertices = shape.geometry.verts
                self.assertTrue(vertices)
                self.assertTrue(all(math.isfinite(v) for v in vertices))
                for axis, (low, high) in enumerate(bounds):
                    self.assertAlmostEqual(min(vertices[axis::3]), low, places=6)
                    self.assertAlmostEqual(max(vertices[axis::3]), high, places=6)

            self.assertEqual(canonical(workspace.get(revision_id).model), before)
            self.assertEqual(workspace.get(revision_id).model_hash, revision.model_hash)
            self.assertEqual(len(runner.calls), 1)
            print(json.dumps({'fixture': 'computed residential fallback with canonical U stairs',
                'scope': receipt['ifc_scope'], 'schema': parsed.schema,
                'reader': 'IfcOpenShell', 'reader_version': ifcopenshell.version,
                'storeys': len(storeys), 'spaces': len(spaces),
                'unoccupied_roof_references': len(roof_references),
                'product_entities': dict(sorted(product_counts.items())),
                'exported_stairs': len(parsed.by_type('IfcStair')), 'canonical_hash_unchanged': True},
                sort_keys=True))


class DesignerWarehouseIfcReader(unittest.TestCase):
    """QA E-4 (2026-11-29) read back by IfcOpenShell: the approved designer
    warehouse's IFC4 validates, every element builds, its open-plan envelope is
    external walls, its stair room is a stair between the two floors, and its
    cold store stands on the +1.20 dock level."""

    def test_the_designer_warehouse_reads_back_whole(self):
        from test_approved_exports_complete import Approved, designer_warehouse
        case = Approved(designer_warehouse(), 'مستودع تبريد')
        try:
            raw, receipt = case.artifact('ifc')
        finally:
            case.close()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'warehouse.ifc'
            path.write_bytes(raw)
            parsed = ifcopenshell.open(str(path))
        logger = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(parsed, logger)
        self.assertEqual(logger.statements, [], str(logger.statements))
        settings = ifcopenshell.geom.settings()
        settings.set(settings.USE_WORLD_COORDS, True)

        def z_range(product):
            verts = ifcopenshell.geom.create_shape(settings, product).geometry.verts
            self.assertTrue(verts and all(math.isfinite(v) for v in verts), product.Name)
            return round(min(verts[2::3]), 6), round(max(verts[2::3]), 6)

        for product in parsed.by_type('IfcElement'):
            if not product.is_a('IfcOpeningElement'):
                z_range(product)
        spaces = {space_room_id(s): s for s in parsed.by_type('IfcSpace')}
        self.assertEqual(z_range(spaces['l0_cold_store']), (1.2, 12.2), 'dock level +1.20, 11 m above its floor')
        self.assertEqual(z_range(spaces['l0_lobby']), (0.15, 3.95))
        external = [w for w in parsed.by_type('IfcWall')
                    if ifcopenshell.util.element.get_psets(w)['Pset_WallCommon']['IsExternal']]
        self.assertTrue(external, 'the envelope is external walls')
        self.assertTrue(any(ifcopenshell.util.element.get_psets(w)['ACS_ElementSource']['Basis']
                            == 'ENVELOPE_OF_OPEN_PLAN' for w in external))
        stairs = parsed.by_type('IfcStair')
        self.assertEqual(len(stairs), 1)
        low, high = z_range(stairs[0])
        self.assertAlmostEqual(low, 0.15, places=6)
        self.assertAlmostEqual(high, 4.15 - 4.0 / 23, places=6, msg='the last tread, one riser under the floor above')
        props = ifcopenshell.util.element.get_psets(stairs[0])['Pset_StairCommon']
        self.assertEqual((props['NumberOfRiser'], props['TreadLength']), (23, 0.279))
        self.assertTrue(receipt['losses'])


class MeasuredSiteIfcReader(unittest.TestCase):
    """World-space checks against the input dimensions, without the site layout helper."""

    def test_perimeter_gaps_and_paint_are_the_only_site_products(self):
        from test_plan_ifc_export import approved_workspace, measured_site_model
        model = measured_site_model()
        model['meta']['acs_plan_source'] = {'north': 'right'}
        model['site']['features'].extend([
            {'kind': 'gate', 'edge': 'S', 'span': [2, 4.5]},
            {'kind': 'gate', 'edge': 'W', 'span': [10, 14]},
        ])
        ws, rev = approved_workspace(model)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'site.ifc'
            receipt = export_approved_ifc(ws, rev.id, path)
            parsed = ifcopenshell.open(str(path))
        logger = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(parsed, logger)
        self.assertEqual(logger.statements, [])
        self.assertEqual(ifcopenshell.util.unit.calculate_unit_scale(parsed), 1.0)
        site, = parsed.by_type('IfcSite')
        relation, = site.ContainsElements
        self.assertEqual(len(relation.RelatedElements), 10)
        context, = parsed.by_type('IfcGeometricRepresentationContext')
        self.assertEqual(context.TrueNorth.DirectionRatios, (1., 0.))
        self.assertEqual(len(parsed.by_type('IfcWall')), receipt['ifc_elements']['wall_count'])
        self.assertFalse(parsed.by_type('IfcDoor') or parsed.by_type('IfcOpeningElement'))
        gaps = ifcopenshell.util.element.get_psets(site)['ACS_BoundaryOpenings']
        self.assertEqual((gaps['Gap01PlanEdge'], gaps['Gap01Centre'], gaps['Gap01Width']), ('N', 5, 6))
        self.assertEqual((gaps['Gap02PlanEdge'], gaps['Gap02Centre'], gaps['Gap02Width']), ('E', 10, 1.5))
        self.assertEqual((gaps['Gap02Name'], gaps['Gap02SourceId']), ('بوابة مشاة', 'entry'))
        self.assertEqual((gaps['Gap03PlanEdge'], gaps['Gap03Centre'], gaps['Gap03Width']), ('S', 3.25, 2.5))
        self.assertEqual((gaps['Gap04PlanEdge'], gaps['Gap04Centre'], gaps['Gap04Width']), ('W', 12, 4))
        settings = ifcopenshell.geom.settings()
        settings.set(settings.USE_WORLD_COORDS, True)

        def bounds(mesh):
            xyz = mesh.verts
            self.assertTrue(xyz and all(math.isfinite(v) for v in xyz))
            return tuple(round(v, 6) for axis in (0, 1, 2)
                         for v in (min(xyz[axis::3]), max(xyz[axis::3])))

        walls, paint = set(), set()
        for product in relation.RelatedElements:
            self.assertEqual(product.ObjectPlacement.PlacementRelTo, site.ObjectPlacement)
            shape = ifcopenshell.geom.create_shape(settings, product)
            if product.is_a('IfcWall'):
                self.assertEqual(product.ObjectType, 'BOUNDARY_WALL')
                self.assertNotRegex(product.Name, '[A-Za-z]')       # «الشمالي», not «N»
                self.assertTrue(ifcopenshell.util.element.get_psets(product)['Pset_WallCommon']['IsExternal'])
                walls.add(bounds(shape.geometry))
            else:
                self.assertTrue(product.is_a('IfcBuildingElementProxy'))
                self.assertEqual(product.ObjectType, 'PARKING_STALL_MARKING')
                self.assertEqual(len(product.Representation.Representations[0].Items), 4)
                self.assertAlmostEqual(ifcopenshell.util.shape.get_volume(shape.geometry),
                                       (2.5 * 5.5 - 2.35 * 5.35) * .006, places=8)
                paint.add(bounds(shape.geometry))
        # IFC Y is -plan Z. All four cuts pass through the full height.
        # Plan N/S own the corners. The plot is at -0.45 m.
        self.assertEqual(walls, {(0, 2, -.2, 0, -.45, 1.95), (8, 20, -.2, 0, -.45, 1.95),
                                 (0, 2, -20, -19.8, -.45, 1.95), (4.5, 20, -20, -19.8, -.45, 1.95),
                                 (0, .2, -10, -.2, -.45, 1.95), (0, .2, -19.8, -14, -.45, 1.95),
                                 (19.8, 20, -9.25, -.2, -.45, 1.95), (19.8, 20, -19.8, -10.75, -.45, 1.95)})
        # The explicit +0.00 pavement carries only the perimeter paint.
        self.assertEqual(paint, {(2.5, 5, -5.8, -.3, 0, .006), (5, 7.5, -5.8, -.3, 0, .006)})


if __name__ == '__main__':
    unittest.main()
