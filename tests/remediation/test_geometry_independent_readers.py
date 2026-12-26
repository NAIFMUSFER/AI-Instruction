"""Required external reader acceptance. No skip when IfcOpenShell is absent.

Test dependency: ifcopenshell==0.9.0.post1 (CI only); production stays unchanged.
IFC uses X/Y plan and Z up; canonical/glTF uses X/Z plan and Y up.
Canonical north is -Z. Both the 2D CAD projection and IFC therefore map canonical
Z to negative Y (north up), and IFC states TrueNorth (0,1). Writing Z as +Y made
the IFC a mirror image of the DXF/SVG/glTF, which no rotation can undo.
"""
import json,tempfile,unittest,sys
from pathlib import Path
import ifcopenshell, ifcopenshell.geom, ifcopenshell.validate
import ifcopenshell.util.element
import ezdxf
from tools.generate_delivery_fixtures import main as generate, fixtures

def existing_apartment():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase9_2'))
    from lib_ad_fixtures import apartment_model
    return apartment_model()

def apartment_reader_fixture():
    """New explicit synthetic design, not facts inferred from old placeholders.

    Reuses the existing two7x9m units and balcony footprints. Each unit now has
    declared rooms, reciprocal doors, lighting and0.2m wall thickness. Only one
    apartment floor is represented; stairs to another floor are not claimed.
    """
    b=existing_apartment(); b['meta']={'type':'residential','name':'Synthetic apartment floor — explicitly authored test variant'}
    b['wall_t']=.2;b['wall_h']=3.05;b['levels']=[{'index':0,'template':'t','elevation':0}]
    old=b['floors']['t']['rooms'];rooms=[]
    def door(edge,offset):return {'edge':edge,'offset':offset,'width':1,'height':2.1,'material':'wood'}
    for i in range(2):
        x=i*7
        rows=[('living','living',[x,0,4,5],[door('N',2),door('E',1.5),door('E',4),door('S',2)]),
              ('kitchen','kitchen',[x+4,0,3,3],[door('W',1.5),door('S',1.5)]),
              ('bath','bathroom',[x+4,3,3,2],[door('W',1),door('N',1.5),door('S',1.5)]),
              ('bed','bedroom',[x,5,4,4],[door('N',2),door('E',2),door('S',3.5)]),
              ('hall','corridor',[x+4,5,3,4],[door('N',1.5),door('W',2)])]
        # Since review 2026-12-01 (#7) a living room or bedroom without a window on an
        # outside wall waits for the owner; each has one here (north, and south clear of the balcony).
        lit={'living':[{'edge':'N','offset':3.4,'width':0.8,'height':1.4,'sill':0.9}],
             'bed':[{'edge':'S','offset':0.9,'width':1.0,'height':1.4,'sill':0.9}]}
        for name,role,rect,doors in rows:
            rooms.append({'id':f'unit{i}_{name}','name':name,'role':role,'rect':rect,'doors':doors,'windows':[dict(w) for w in lit.get(name,[])]})
        balcony=next(r for r in old if r['id']==f'bal{i}');balcony['doors']=[door('N',2)];balcony['windows']=[];rooms.append(balcony)
    for r in rooms:
        r['points']=[{'id':'fixture_light','type':'light','x':r['rect'][2]/2,'z':r['rect'][3]/2}]
        for collection in ('doors','windows','objects'):
            for i,element in enumerate(r.get(collection,[])):
                element['id']=r['id']+'_'+collection+'_'+str(i)
                if collection=='objects':element.update({'y':0,'count':1,'pitch':1,'dir':'x','rot':0})
    b['floors']['t']['rooms']=rooms
    return b


def space_room_id(space):
    """The plan id of an exported space: its ACS_SpaceSource RoomId, or for a roof
    reference the room part of its CanonicalId (LongName is its Arabic name)."""
    import ifcopenshell.util.element
    psets = ifcopenshell.util.element.get_psets(space)
    if 'ACS_SpaceSource' in psets:
        return psets['ACS_SpaceSource']['RoomId']
    return psets['ACS_RoofReference']['CanonicalId'].rsplit('.', 1)[1]

class IndependentGeometryReaders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.root=Path(cls.temp.name)
        cls.models={**fixtures(),'apartment':apartment_reader_fixture()};generate(cls.root,cls.models)
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def test_original_apartment_missing_dimension_is_not_approved(self):
        from acs_plan_lock_binding import PlanLockWorkspace
        from acs_plan_bridge import existing_geometry_verifier
        model=existing_apartment()
        area=sum(r['rect'][2]*r['rect'][3] for l in model['levels'] for r in model['floors'][l['template']]['rooms'])
        ws=PlanLockWorkspace(existing_geometry_verifier)
        rev=ws.propose(model,brief='Original synthetic apartment admission',requirements=[{'id':'area','metric':'building_target_area_m2','expected':area,'source':'requested','evidence':str(area)}],expected_head=None,note='Original unchanged negative fixture')
        review=ws.review(rev.id)
        self.assertFalse(review['can_approve'])
        [found]=[i for i in review['issues'] if i['code']=='DIMENSION_NOT_SPECIFIED']
        self.assertEqual((found['path'],found['severity']),('/wall_t','error'));self.assertIn('سماكات الجدران',found['message'])
    def test_ifc_schema_world_bounds_and_instances(self):
        for name,model in self.models.items():
            f=ifcopenshell.open(str(self.root/(name+'.ifc')))
            logger=ifcopenshell.validate.json_logger();ifcopenshell.validate.validate(f,logger)
            self.assertEqual(logger.statements,[],str(logger.statements))
            self.assertEqual(f.schema,'IFC4')
            # QA E-4 (2026-11-29): the approved IFC carries the walls the sheets draw,
            # each contained in its storey, never the general exporter's placeholder walls.
            walls=f.by_type('IfcWall');self.assertTrue(walls);self.assertFalse(f.by_type('IfcWallStandardCase'))
            held={e.GlobalId for rel in f.by_type('IfcRelContainedInSpatialStructure') for e in rel.RelatedElements}
            self.assertTrue(all(w.GlobalId in held for w in walls))
            spaces=f.by_type('IfcSpace');self.assertEqual(len(spaces),sum(len(model['floors'][l['template']]['rooms']) for l in model['levels']))
            self.assertEqual(len({s.GlobalId for s in spaces}),len(spaces))
            settings=ifcopenshell.geom.settings();settings.set(settings.USE_WORLD_COORDS,True)
            expected=[]
            for l in model['levels']:
                for r in model['floors'][l['template']]['rooms']:
                    x,z,w,d=r['rect'];h=r.get('wall_h',model['wall_h']);y=l.get('elevation',l['index']*model['floor_height'])
                    expected.append((r['id'],[[x,x+w],[-(z+d)+0.0,-z+0.0],[y,y+h]]))
            actual=[]
            for s in spaces:
                shape=ifcopenshell.geom.create_shape(settings,s);v=shape.geometry.verts
                bounds=[[round(min(v[i::3]),6),round(max(v[i::3]),6)] for i in range(3)]
                actual.append((space_room_id(s),bounds))
            self.assertEqual(sorted(actual),sorted(expected))
    def test_explicit_roof_with_non_prefixed_ids_in_ifc_dxf_pdf_and_gltf(self):
        import acs_roof
        from acs_plan_lock_binding import PlanLockWorkspace
        from acs_plan_bridge import existing_geometry_verifier
        from acs_plan_projection import project
        from tools.acs_plan_handoff import compile_approved_baseline
        from tools.acs_plan_ifc_export import export_approved_ifc
        from tools.acs_plan_cad_export import export_approved_cad
        from tools.acs_plan_pdf_export import export_approved_pdf
        from pypdf import PdfReader
        base=fixtures()['villa'];model,report=acs_roof.add_flat_roof_level(base)
        roof=model['levels'][-1];roof.pop('auto')
        rooms=model['floors'][roof['template']]['rooms']
        for i,room in enumerate(rooms):room['id']='declared_deck_'+str(i)
        area=sum(r['rect'][2]*r['rect'][3] for l in base['levels'] for r in base['floors'][l['template']]['rooms'])
        ws=PlanLockWorkspace(existing_geometry_verifier)
        rev=ws.propose(model,brief=f'Synthetic area {area}',requirements=[{'id':'area','metric':'building_target_area_m2','expected':area,'source':'requested','evidence':str(area)}],expected_head=None,note='Explicit roof export acceptance')
        self.assertTrue(ws.review(rev.id)['can_approve'])
        ws.approve(rev.id,expected_head=rev.id,confirmed=True,acknowledge_concept_only=True,actor_label='synthetic-reader')
        out=self.root/'roof-reader';out.mkdir()
        receipt=export_approved_ifc(ws,rev.id,out/'roof.ifc')
        export_approved_cad(ws,rev.id,roof['index'],out/'roof.dxf')
        export_approved_pdf(ws,rev.id,out/'roof.pdf')
        compile_approved_baseline(ws,rev.id,out/'roof.gltf')
        f=ifcopenshell.open(str(out/'roof.ifc'))
        logger=ifcopenshell.validate.json_logger();ifcopenshell.validate.validate(f,logger)
        self.assertEqual(logger.statements,[])
        from test_stair_ifc_reader import physical_ifc_id
        self.assertEqual(len(f.by_type('IfcBuildingStorey')),len(base['levels']))
        self.assertEqual(len(f.by_type('IfcSpace')),sum(len(base['floors'][l['template']]['rooms']) for l in base['levels']))
        self.assertEqual(len(f.by_type('IfcRoof')),0)
        # Area quantities on every occupied space only, never on a roof reference (QA E-4).
        quantities=f.by_type('IfcElementQuantity')
        self.assertEqual(len(quantities),len(f.by_type('IfcSpace')))
        measured={o.GlobalId for rel in f.by_type('IfcRelDefinesByProperties') if rel.RelatingPropertyDefinition.is_a('IfcElementQuantity') for o in rel.RelatedObjects}
        self.assertEqual(measured,{s.GlobalId for s in f.by_type('IfcSpace')})
        self.assertEqual(receipt['ifc_content_scope'],'SPACES_PLAN_ELEMENTS_AND_UNOCCUPIED_ROOF_REFERENCES')
        self.assertEqual(receipt['ifc_manifest']['level_count'],len(base['levels']))
        self.assertEqual(receipt['ifc_manifest']['roof_level_count'],1)
        self.assertEqual(receipt['ifc_manifest']['roof_reference_count'],len(rooms))
        spaces=list(f.by_type('IfcSpatialZone'))
        self.assertEqual(len(spaces),len(rooms))
        relations=f.by_type('IfcRelReferencedInSpatialStructure')
        self.assertEqual(len(relations),1)
        self.assertTrue(relations[0].RelatingStructure.is_a('IfcBuilding'))
        self.assertEqual({s.GlobalId for s in relations[0].RelatedElements},{s.GlobalId for s in spaces})
        contained={s.GlobalId for rel in f.by_type('IfcRelContainedInSpatialStructure') for s in rel.RelatedElements}
        settings=ifcopenshell.geom.settings();settings.set(settings.USE_WORLD_COORDS,True)
        for space in spaces:
            shape=ifcopenshell.geom.create_shape(settings,space);v=shape.geometry.verts
            room=next(r for r in rooms if r['id']==space_room_id(space));x,z,w,d=room['rect']
            source='bld_0.flr_%s.%s.%s'%(roof['index'],roof['template'],room['id'])
            self.assertEqual(space.GlobalId,physical_ifc_id(rev.model_hash,source))
            self.assertNotIn(space.GlobalId,contained)
            self.assertEqual(space.PredefinedType,'USERDEFINED')
            self.assertEqual(space.ObjectType,'ACS_UNOCCUPIED_ROOF_REFERENCE')
            props=ifcopenshell.util.element.get_psets(space)['ACS_RoofReference']
            self.assertEqual(props['LevelKind'],'roof')
            self.assertIs(props['IsOccupied'],False)
            self.assertIs(props['CountsInFloorArea'],False)
            self.assertEqual(props['ReferenceGeometry'],'EXTRUDED_REFERENCE_EXTENT')
            self.assertIs(props['CanonicalHeightDeclared'],True)
            self.assertEqual(props['CanonicalId'],source)
            self.assertEqual(props['CanonicalLevelId'],'bld_0.flr_'+str(roof['index']))
            expected=((x,x+w),(-(z+d),-z),(roof['elevation'],roof['elevation']+.9))
            for axis,(low,high) in enumerate(expected):
                self.assertAlmostEqual(min(v[axis::3]),low,places=6)
                self.assertAlmostEqual(max(v[axis::3]),high,places=6)
        cad=ezdxf.readfile(out/'roof.dxf');self.assertEqual(cad.audit().errors,[])
        polygons=list(cad.modelspace().query('LWPOLYLINE'));self.assertEqual(len(polygons),len(rooms))
        for poly,room in zip(polygons,rooms):
            xy=list(poly.get_points('xy'));xs=[p[0] for p in xy];ys=[p[1] for p in xy]
            self.assertTrue(poly.closed);x,z,w,d=room['rect']
            for actual,expected in zip((min(xs),max(xs),min(ys),max(ys)),(x,x+w,-z-d,-z)):
                self.assertAlmostEqual(actual,expected,places=6)
        text='\n'.join(page.extract_text() or '' for page in PdfReader(out/'roof.pdf').pages)
        self.assertIn('مخطط السطح',text);self.assertNotIn('Roof deck',text)   # round 5: the title is Arabic
        projection=project(rev.revision,roof['index']);self.assertEqual(projection['level_kind'],'roof');self.assertFalse(projection['level_auto'])
        gltf=json.loads((out/'roof.gltf').read_text());metadata=gltf['scenes'][0]['extras']['acs_levels']
        self.assertEqual([l['index'] for l in metadata if l['kind']=='roof'],[roof['index']])
        self.assertEqual(ws.get(rev.id).model_hash,rev.model_hash)

    def test_zero_parapet_roof_preserves_a_planar_reference_without_invented_height(self):
        import acs_roof
        from acs_plan_lock_binding import PlanLockWorkspace
        from acs_plan_bridge import existing_geometry_verifier
        from acs_plan_review import canonical
        from tools.acs_plan_ifc_export import export_approved_ifc
        from test_stair_ifc_reader import physical_ifc_id
        base=fixtures()['villa']; model,report=acs_roof.add_flat_roof_level(base,parapet_h=0)
        roof=model['levels'][-1]; rooms=model['floors'][roof['template']]['rooms']
        self.assertEqual(report['parapet_height_m'],0)
        self.assertTrue(all('wall_h' not in r and r['walls']=='none' for r in rooms))
        self.assertGreaterEqual(len(rooms),2)
        # Exercise an explicitly declared zero beside the helper's legacy
        # absent-height footprint. Both stay planar; only one declares height.
        rooms[0]['wall_h']=0
        before=canonical(model)
        area=sum(r['rect'][2]*r['rect'][3] for l in base['levels'] for r in base['floors'][l['template']]['rooms'])
        ws=PlanLockWorkspace(existing_geometry_verifier)
        rev=ws.propose(model,brief=f'Synthetic area {area}',requirements=[{'id':'area','metric':'building_target_area_m2','expected':area,'source':'requested','evidence':str(area)}],expected_head=None,note='Zero-parapet reference acceptance')
        self.assertTrue(ws.review(rev.id)['can_approve'])
        ws.approve(rev.id,expected_head=rev.id,confirmed=True,acknowledge_concept_only=True,actor_label='synthetic-reader')
        path=self.root/'zero-parapet.ifc'; receipt=export_approved_ifc(ws,rev.id,path)
        parsed=ifcopenshell.open(str(path))
        logger=ifcopenshell.validate.json_logger();ifcopenshell.validate.validate(parsed,logger)
        self.assertEqual(logger.statements,[])
        self.assertEqual(len(parsed.by_type('IfcBuildingStorey')),len(base['levels']))
        zones=parsed.by_type('IfcSpatialZone');self.assertEqual(len(zones),len(rooms))
        self.assertEqual(len(parsed.by_type('IfcFaceBasedSurfaceModel')),len(rooms))
        self.assertEqual(receipt['ifc_manifest']['roof_reference_count'],len(rooms))
        settings=ifcopenshell.geom.settings();settings.set(settings.USE_WORLD_COORDS,True)
        for zone in zones:
            room=next(r for r in rooms if r['id']==space_room_id(zone));x,z,w,d=room['rect']
            self.assertEqual(zone.GlobalId,physical_ifc_id(rev.model_hash,'bld_0.flr_%s.%s.%s'%(roof['index'],roof['template'],room['id'])))
            self.assertEqual(zone.Representation.Representations[0].RepresentationType,'SurfaceModel')
            props=ifcopenshell.util.element.get_psets(zone)['ACS_RoofReference']
            self.assertEqual(props['ReferenceGeometry'],'FOOTPRINT_SURFACE')
            self.assertIs(props['CanonicalHeightDeclared'],'wall_h' in room)
            self.assertIs(props['IsOccupied'],False)
            self.assertIs(props['CountsInFloorArea'],False)
            source='bld_0.flr_%s.%s.%s'%(roof['index'],roof['template'],room['id'])
            metadata=next(r for r in receipt['roof_reference_metadata'] if r['canonical_id']==source)
            self.assertEqual(metadata['reference_geometry'],'FOOTPRINT_SURFACE')
            self.assertIs(metadata['canonical_height_declared'],'wall_h' in room)
            self.assertEqual(receipt['roof_reference_height_policy'],'REFERENCE_EXTENT_ONLY_NOT_STRUCTURAL')
            shape=ifcopenshell.geom.create_shape(settings,zone);vertices=shape.geometry.verts
            self.assertTrue(vertices)
            for axis,(low,high) in enumerate(((x,x+w),(-(z+d),-z),(roof['elevation'],roof['elevation']))):
                self.assertAlmostEqual(min(vertices[axis::3]),low,places=6)
                self.assertAlmostEqual(max(vertices[axis::3]),high,places=6)
        self.assertEqual(canonical(ws.get(rev.id).model),before)
        self.assertEqual(ws.get(rev.id).model_hash,rev.model_hash)

    def test_ifc_dxf_svg_gltf_agree_on_which_room_is_north(self):
        """Asymmetric plan: a bedroom south of the living room must be south in every export."""
        import copy,xml.etree.ElementTree as ET
        from acs_plan_lock_binding import PlanLockWorkspace
        from acs_plan_bridge import existing_geometry_verifier
        from tools.acs_plan_handoff import compile_approved_baseline
        from tools.acs_plan_ifc_export import export_approved_ifc
        from tools.acs_plan_cad_export import export_approved_cad
        model=copy.deepcopy(fixtures()['villa']);model['levels']=model['levels'][:1];del model['floors']['upper']
        rooms=model['floors']['home']['rooms'];door=lambda i,e,o:{'id':i,'edge':e,'offset':o,'width':1.0,'height':2.2,'material':'wood'}
        rooms[0]['doors'].append(door('to_south_bed','S',2))
        rooms.append({'id':'south_bed','name':'غرفة نوم جنوبية','role':'bedroom','rect':[0,8,6,4],'walls':['N','S','W','E'],
                      'doors':[door('from_living','N',2)],'points':[{'id':'light','type':'light','x':3,'z':2}],
                      # a bedroom with no outside window waits for the owner since review 2026-12-01 (#7)
                      'windows':[{'id':'south_bed_w','edge':'S','offset':3,'width':1.2,'height':1.4,'sill':0.9}]})
        area=sum(r['rect'][2]*r['rect'][3] for r in rooms)
        ws=PlanLockWorkspace(existing_geometry_verifier)
        rev=ws.propose(model,brief=f'Synthetic area {area}',requirements=[{'id':'area','metric':'building_target_area_m2','expected':area,'source':'requested','evidence':str(area)}],expected_head=None,note='north agreement')
        self.assertTrue(ws.review(rev.id)['can_approve'],ws.review(rev.id)['issues'])
        ws.approve(rev.id,expected_head=rev.id,confirmed=True,acknowledge_concept_only=True,actor_label='synthetic-reader')
        out=self.root/'north';out.mkdir()
        export_approved_ifc(ws,rev.id,out/'n.ifc');export_approved_cad(ws,rev.id,0,out/'n.dxf')
        export_approved_cad(ws,rev.id,0,out/'n.svg');compile_approved_baseline(ws,rev.id,out/'n.gltf')
        # Northness per room: larger value = further north, in each format's own terms.
        f=ifcopenshell.open(str(out/'n.ifc'))
        norths=[c.TrueNorth for c in f.by_type('IfcGeometricRepresentationContext') if c.TrueNorth is not None]
        self.assertEqual([tuple(n.DirectionRatios) for n in norths],[(0.0,1.0)],'IFC declares +Y as true north')
        settings=ifcopenshell.geom.settings();settings.set(settings.USE_WORLD_COORDS,True)
        ifc={space_room_id(s):sum(ifcopenshell.geom.create_shape(settings,s).geometry.verts[1::3])/len(ifcopenshell.geom.create_shape(settings,s).geometry.verts[1::3]) for s in f.by_type('IfcSpace')}
        cad=ezdxf.readfile(out/'n.dxf');labels={t.dxf.text:t.dxf.insert.y for t in cad.modelspace().query('TEXT')}
        dxf={'living':labels['مجلس العائلة'],'south_bed':labels['غرفة نوم جنوبية']}
        svg={g.findtext('{http://www.w3.org/2000/svg}title'):-float(g.find('{http://www.w3.org/2000/svg}rect').get('y'))
             for g in ET.parse(out/'n.svg').getroot().iter('{http://www.w3.org/2000/svg}g')}
        svg={'living':svg['مجلس العائلة'],'south_bed':svg['غرفة نوم جنوبية']}
        g=json.loads((out/'n.gltf').read_text());zs={}
        for n in g['nodes']:
            parts=(n.get('name') or '').split('|')
            if parts[0]=='FLOOR' or len(parts)<3 or parts[2] not in ('living','south_bed'):continue
            acc=g['accessors'][g['meshes'][n['mesh']]['primitives'][0]['attributes']['POSITION']]
            t=n.get('translation',[0,0,0]);zs.setdefault(parts[2],[]).append(t[2]+(acc['min'][2]+acc['max'][2])/2)
        gltf={k:-sum(v)/len(v) for k,v in zs.items()}  # glTF north is -Z
        for name,values in (('IFC',ifc),('DXF',dxf),('SVG',svg),('glTF',gltf)):
            self.assertGreater(values['living'],values['south_bed'],name+' puts the southern bedroom north of the living room: '+repr(values))
        # The ACS importer maps the file back to canonical axes: corners, not mirrored.
        import acs_bim
        staged=acs_bim.stage_import((out/'n.ifc').read_text(encoding='utf-8'),'n.ifc',{},None,'1970-01-01T00:00:00')
        self.assertTrue(staged['valid'],staged['issues'][:3])
        spaces={e['properties'].get('number'):e['geometry'] for e in staged['staging']['entities'] if e['canonical_kind']=='space'}
        for room in rooms:
            got=spaces[room['id']];x,z,w,d=room['rect']
            for key,value in (('x',x),('z',z),('w',w),('d',d)):self.assertAlmostEqual(got[key],value,places=6)

    def test_dxf_boundaries_match_declared_rectangles(self):
        for name,model in self.models.items():
            for l in model['levels']:
                f=ezdxf.readfile(self.root/(name+f"-F{l['index']}.dxf"));self.assertEqual(f.audit().errors,[])
                polylines=list(f.modelspace().query('LWPOLYLINE'))
                self.assertEqual(len(polylines),len(model['floors'][l['template']]['rooms']))
                expected=sorted((r['rect'][0],-r['rect'][1]-r['rect'][3],r['rect'][2],r['rect'][3]) for r in model['floors'][l['template']]['rooms'])
                actual=[]
                for pl in polylines:
                    self.assertTrue(pl.closed);pts=list(pl.get_points('xy'));xs=[v[0] for v in pts];ys=[v[1] for v in pts]
                    actual.append((min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys)))
                for actual_rect,expected_rect in zip(sorted(actual),expected):
                    for actual_value,expected_value in zip(actual_rect,expected_rect):
                        self.assertAlmostEqual(actual_value,expected_value,places=6)
if __name__=='__main__':unittest.main()
